#!/usr/bin/env python3
"""Run a generated security Collection and record execution separately from coverage.

Postman CLI remains the actual test runner. JUnit provides assertion
counts and named outcomes, not as evidence of framework compliance. No secrets or response bodies
are copied into the summary. This tool never prints subprocess output.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

import xml.etree.ElementTree as ET


MAX_JUNIT_BYTES = 10 * 1024 * 1024


class ExecutionError(ValueError):
    """Unsafe, missing, or inconsistent execution inputs."""


def required_runtime_keys(collection: dict) -> set[str]:
    """Read the generator's required-variable declarations; union all requests."""
    required = set()
    try:
        for folder in collection["item"]:
            for item in folder["item"]:
                scripts = [event["script"]["exec"] for event in item["event"]
                           if event["listen"] == "prerequest"]
                if len(scripts) != 1:
                    raise ValueError("Expected one pre-request script")
                declaration = scripts[0][0]
                prefix = "const required = "
                if not declaration.startswith(prefix) or not declaration.endswith(";"):
                    raise ValueError("Missing required-variable declaration")
                keys = json.loads(declaration[len(prefix):-1])
                if (not isinstance(keys, list) or "base_url" not in keys or
                        not all(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]*", key)
                                for key in keys)):
                    raise ValueError("Invalid required-variable declaration")
                required.update(keys)
        if not required:
            raise ValueError("No required variables")
        return required
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
        raise ExecutionError("Invalid Collection runtime requirements") from exc


def inspect_package(package: Path) -> tuple[dict, dict]:
    try:
        manifest = json.loads((package / "coverage-manifest.json").read_text(encoding="utf-8"))
        collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
        environment = json.loads((package / "security.environment.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExecutionError(f"Invalid generated package: {exc}") from exc
    if not isinstance(manifest, dict) or not isinstance(collection, dict) or not isinstance(environment, dict):
        raise ExecutionError("Generated package objects must be JSON objects")
    scenarios = manifest.get("generated_scenarios")
    requests = manifest.get("generated_requests")
    if not isinstance(scenarios, int) or isinstance(scenarios, bool) or scenarios < 1:
        raise ExecutionError("No generated scenarios: inspect coverage-manifest.json for blocked tests")
    if not isinstance(requests, int) or isinstance(requests, bool) or requests < 1:
        raise ExecutionError("Manifest has no generated requests")
    if scenarios != len(collection.get("item", [])):
        raise ExecutionError("Manifest scenario count differs from Collection")
    if not isinstance(environment.get("values"), list):
        raise ExecutionError("Missing environment values")
    values = {}
    seen = set()
    for entry in environment["values"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("key"), str):
            raise ExecutionError("Invalid environment variable entry")
        key = entry["key"]
        if key in seen:
            raise ExecutionError("Duplicate environment variable key")
        seen.add(key)
        if entry.get("enabled", True) is True:
            values[key] = entry.get("value")
    required = required_runtime_keys(collection)
    missing = sorted(k for k in required if not isinstance(values.get(k), str) or not values[k].strip())
    if missing:
        raise ExecutionError("Required runtime environment values missing: " + ", ".join(missing))
    from security_profile import ROLE_TEMPLATE, FIELD_TEMPLATES
    for folder in collection["item"]:
        paired = folder.get("name", "").split(" — ")[0] in FIELD_TEMPLATES | {ROLE_TEMPLATE}
        if paired or len(folder["item"]) == 3:
            keys = required_runtime_keys({"item": [folder]})
            tokens = [values[k].strip() for k in keys if k.startswith("actor_") and k.endswith("_token")]
            if paired:
                if len(tokens) != 2 or len(set(tokens)) != 2:
                    raise ExecutionError("Paired read requires two distinct actor tokens")
            elif len(tokens) != 3 or len(set(tokens)) != 3:
                raise ExecutionError("Shared reads require three distinct actor tokens")
    for key in required:
        if key.startswith("list_") and key.endswith("_ids"):
            try:
                ids = json.loads(values[key])
            except (ValueError, RecursionError) as exc:
                raise ExecutionError("Expected a JSON array of list IDs") from exc
            if (not isinstance(ids, list) or not ids
                    or not all(isinstance(i, str) and i.strip() for i in ids)
                    or len(ids) != len(set(ids))):
                raise ExecutionError("List IDs must be nonempty unique strings")
    # Identifiers are substituted into URLs. Restrict them to unreserved
    # characters so a populated environment cannot introduce URL delimiters.
    for key in sorted(required):
        if key.startswith("fixture_") and key.endswith("_id"):
            if not re.fullmatch(r"[A-Za-z0-9._~-]+", values[key]) or values[key] in (".", ".."):
                raise ExecutionError("Unsafe runtime fixture identifier: " + key)
    url = values["base_url"]
    try:
        target = urlsplit(url)
    except ValueError as exc:
        raise ExecutionError("base_url must be an HTTP(S) address") from exc
    if target.scheme not in ("http", "https") or not target.hostname:
        raise ExecutionError("base_url must be an HTTP(S) address")
    print("WARNING: Confirm that the environment base_url and all Collection requests "
          "still target your authorized environment; package edits can change the target.",
          file=sys.stderr)
    return manifest, collection


def _verify_demo_only(package: Path, collection: dict) -> None:
    """Permit only clearly synthetic loopback fixtures in unsigned demo mode.

    This is an accidental-misconfiguration guard, not an isolation sandbox
    against an agent with unrestricted shell or malicious Postman scripts.
    """
    try:
        environment = json.loads((package / "security.environment.json").read_text())
        values = {x["key"]: x["value"] for x in environment["values"]}
        target = urlsplit(values["base_url"])
        if (target.scheme != "http" or target.hostname != "127.0.0.1" or
                target.username or target.password or target.query or target.fragment or
                target.path not in ("", "/")):
            raise ExecutionError("Demo mode allows only http://127.0.0.1:<port>")
        # Regenerate the trusted fixture Collection and compare the entire
        # executable payload, including pre-request/test JavaScript. A merely
        # loopback URL check would allow malicious pm.sendRequest() scripts.
        from security_profile import ROLE_TEMPLATE
        from generate_postman import generate
        from plan_applicability import parse_yaml
        root = Path(__file__).resolve().parents[1]
        templates = [
            ("examples/security-profile.example.yaml", "examples/openapi/orders.yaml"),
            ("examples/security-profile-query.example.yaml", "examples/openapi/orders-query.yaml"),
            ("examples/security-profile-tenant.example.yaml", "examples/openapi/orders-tenant.yaml"),
        ]
        templates.append(("examples/security-profile-list.example.yaml", "examples/openapi/tenant-list.yaml"))
        for kind in ("detail", "list"):
            templates.append((f"examples/security-profile-field-{kind}.example.yaml", "examples/openapi/field-visibility.yaml"))
        templates.append(("examples/security-profile-role.example.yaml", "examples/openapi/role-read.yaml"))
        trusted = []
        for profile_name, spec_name in templates:
            sample = parse_yaml(root / profile_name)
            if sample["bindings"][0]["decision"] == "filtered" or sample["bindings"][0]["test_id"] == ROLE_TEMPLATE:
                sample["bindings"][0]["isolation_verified"] = True
            sample["target"].update(authorization_confirmed=True, isolated_environment=True)
            for group in ("actors", "resources"):
                for fixture in sample[group].values():
                    fixture["fixture_status"] = "verified"
            trusted.append(generate(parse_yaml(root / spec_name), sample, root)["security.collection.json"])
            if spec_name == "examples/openapi/orders.yaml":
                # The agent tutorial expects a hidden order, never a 403 fallback.
                sample["bindings"][0]["allowed_statuses"] = [404]
                trusted.append(generate(parse_yaml(root / spec_name), sample, root)["security.collection.json"])
            if spec_name == "examples/openapi/orders-tenant.yaml":
                sample["bindings"][0]["shared_reader"] = "same_tenant_peer"
                trusted.append(generate(parse_yaml(root / spec_name), sample, root)["security.collection.json"])
        if collection not in trusted:
            raise ExecutionError("Demo mode requires the unmodified trusted synthetic Collection")
        # Only validate tokens actually used by this trusted Collection;
        # an unrelated environment entry must not select a different check.
        synthetic_tokens = {
            "actor_admin_token": ("demo-admin-token",),
            "actor_member_token": ("demo-member-token",),
            "actor_reader_token": ("demo-peer-token",),
            "actor_tenant_user_token": ("demo-owner-token",),
            "actor_owner_token": ("demo-owner-token", "fake-owner"),
            "actor_non_owner_token": ("demo-peer-token", "fake-peer"),
            "actor_same_tenant_peer_token": ("demo-peer-token",),
            "actor_foreign_tenant_user_token": ("demo-foreign-token",),
        }
        for key in required_runtime_keys(collection):
            if key in synthetic_tokens and values[key] not in synthetic_tokens[key]:
                raise ExecutionError("Demo mode requires a synthetic token: " + key)
        if len(collection.get("item", [])) != 1:
            raise ExecutionError("Demo mode requires one read scenario")
        folder = collection["item"][0]
        requests = folder["item"]
        if len(requests) not in (1, 2, 3) or any(
            item["request"]["method"] != "GET" or
            (item["request"]["url"] not in ("{{base_url}}/admin/report", "{{base_url}}/tenant-orders", "{{base_url}}/order-views",
                                               "{{base_url}}/order-views/{{fixture_orders_id}}") and
             not item["request"]["url"].startswith(("{{base_url}}/orders/", "{{base_url}}/tenant-orders/"))) or
            "://" in item["request"]["url"].replace("{{base_url}}", "")
            for item in requests
        ):
            raise ExecutionError("Demo mode requires the expected synthetic GET requests")
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
        if isinstance(exc, ExecutionError):
            raise
        raise ExecutionError("Invalid synthetic demo package") from exc


def _assert_scoped_requests(collection: dict, allowed_methods: list[str]) -> None:
    """Reject actual request methods or URL forms outside the signed scope."""
    try:
        folders = collection["item"]
        if not isinstance(folders, list) or not folders:
            raise ExecutionError("Collection has no approved requests")
        for folder in folders:
            for item in folder["item"]:
                request = item["request"]
                if request["method"] not in allowed_methods or (
                    not isinstance(request["url"], str) or
                    not request["url"].startswith("{{base_url}}/") or
                    "://" in request["url"].replace("{{base_url}}", "")
                ):
                    raise ExecutionError("Collection request exceeds signed method/target scope")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ExecutionError("Malformed Collection request scope") from exc


def _check_execution_approval(package: Path, collection: dict, *,
                              demo_local: bool = False,
                              approval: Path | None = None,
                              trusted_public_key: Path | None = None,
                              reviewed_profile: Path | None = None,
                              spec: Path | None = None,
                              nonce_store: Path | None = None) -> None:
    """Block network execution until an explicit approved mode is selected."""
    if demo_local:
        if approval is not None or trusted_public_key is not None or reviewed_profile is not None or spec is not None or nonce_store is not None:
            raise ExecutionError("Demo mode cannot be combined with remote approval")
        _verify_demo_only(package, collection)
        return
    if approval is None or trusted_public_key is None or reviewed_profile is None or spec is None or nonce_store is None:
        raise ExecutionError(
            "Independent execution approval required: supply --approval and "
            "--trusted-public-key, or --demo-local for synthetic loopback only"
        )
    try:
        # Keep synthetic demo and --help usable without cryptography installed.
        from execution_approval import ApprovalError, verify, consume_nonce
        signed = json.loads(approval.read_text(encoding="utf-8"))
        approval_request = verify(package, reviewed_profile, spec, signed,
                                  trusted_public_key.read_bytes())
        _assert_scoped_requests(collection, approval_request["allowed_methods"])
        consume_nonce(approval_request, nonce_store)
    except (OSError, json.JSONDecodeError, ImportError) as exc:
        raise ExecutionError("Signing dependency or approval input unavailable") from exc
    except ApprovalError as exc:
        raise ExecutionError("Signed execution approval missing, invalid, expired or mismatched") from exc


def match_assertions(root, manifest):
    """Return statuses in Collection order only for a complete one-to-one match."""
    if root.tag != "testsuites" or any(root.get(k, "0") != "0" for k in ("errors", "skipped")):
        return []
    suites = root.findall("testsuite")
    by_name = {s.get("name"): s for s in suites}
    expected = [(folder["collection_folder"] + " / " + item["name"], item)
                for folder in manifest.get("generation_traceability", []) for item in folder["requests"]]
    if len(suites) != len(by_name) or len(suites) != len(expected):
        return []

    results = []
    for name, item in expected:
        suite = by_name.pop(name, None)
        if suite is None:
            return []
        titles = item["assertions"]
        cases = suite.findall("testcase")
        named = {c.get("name"): c for c in cases}
        if len(named) != len(cases) or len(cases) != len(titles) or set(named) != set(titles):
            return []
        failed = 0
        for title in titles:
            case = named[title]
            if set(case.attrib) - {"name", "time", "classname"}:
                return []
            if len(case) == 0:
                results.append("passed")
            elif len(case) == 1 and case[0].tag == "failure" and case[0].get("type") == "AssertionFailure":
                results.append("failed")
                failed += 1
            else:
                return []
        if (suite.get("tests") != str(len(titles)) or suite.get("failures") != str(failed)
                or suite.get("errors") != "0" or suite.get("skipped", "0") != "0"):
            return []
    return results if len(results) == len(root.findall(".//testcase")) else []


def summarize_junit(path: Path, manifest=None, outcomes=None) -> dict:
    """Parse JUnit, fail closed if no test cases, malformed XML or missing report."""
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_JUNIT_BYTES + 1)
        if len(data) > MAX_JUNIT_BYTES:
            raise ExecutionError("JUnit report exceeds the 10 MiB limit")
        root = ET.fromstring(data)
    except (OSError, ET.ParseError) as exc:
        raise ExecutionError(f"Missing or invalid JUnit report: {exc}") from exc
    if root.tag not in ("testsuite", "testsuites"):
        raise ExecutionError("Unexpected JUnit root")
    cases = root.findall(".//testcase")
    total = len(cases)
    if total == 0:
        raise ExecutionError("No assertion testcases in JUnit report")
    if manifest is not None and outcomes is not None:
        try:
            outcomes.extend(match_assertions(root, manifest))
        except (KeyError, TypeError, AttributeError):
            pass  # Missing or malformed trace. Keep aggregate counts only.
    failed = sum(c.find("failure") is not None for c in cases)
    errors = sum(c.find("error") is not None for c in cases)
    skipped = sum(c.find("skipped") is not None for c in cases)
    passed = total - failed - errors - skipped
    return {"total": total, "passed": passed, "failed": failed,
            "errors": errors, "skipped": skipped}


def artifact_digest(manifest, collection):
    """Correlate a run with generated artifacts, excluding all environment values."""
    data = json.dumps([manifest, collection], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def summary(package_manifest: dict, exit_code: int, assertion_counts: dict | None,
            reason: str | None = None) -> dict:
    # Assertions and catalog scenarios have different denominators.
    generated = package_manifest["generated_scenarios"]
    catalog = package_manifest["total_catalog_tests"]
    verdict = ("passed" if exit_code == 0 and assertion_counts is not None
               and assertion_counts["failed"] == 0 and assertion_counts["errors"] == 0
               and assertion_counts["skipped"] == 0 else "failed")
    if assertion_counts is None:
        verdict = "incomplete"
    return {
        "format_version": "0.1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "catalog_version": package_manifest["catalog_version"],
        "catalog_total": catalog,
        "generated_scenarios": generated,
        "generated_requests": package_manifest["generated_requests"],
        "executed_assertions": assertion_counts,
        "cli_exit_code": exit_code,
        "execution_status": verdict,
        "report_error": reason,
        "coverage": {
            "generated_scenarios_over_catalog": {
                "numerator": generated, "denominator": catalog,
                "note": "Generation fraction, not vulnerability coverage or framework compliance."
            },
            "executed_scenarios": None,
            "note": "Scenario-level execution coverage is unknown from JUnit alone."
        },
        "disclaimer": "Passing assertions do not establish full API security or OWASP compliance."
    }


def execute(package: Path, output: Path, postman: str = "postman",
            timeout: int = 120, *, demo_local: bool = False,
            approval: Path | None = None,
            trusted_public_key: Path | None = None,
            reviewed_profile: Path | None = None,
            spec: Path | None = None,
            nonce_store: Path | None = None) -> tuple[int, dict]:
    manifest, collection = inspect_package(package)
    if output.exists():
        raise ExecutionError(f"Output exists: {output}")
    # Use a private immutable-for-the-run snapshot instead of executing files
    # in an agent-writable directory after checking their hashes.
    with tempfile.TemporaryDirectory(prefix="api-security-approved-") as scratch:
        stage = Path(scratch)
        for filename in ("security.collection.json", "security.environment.json", "coverage-manifest.json"):
            shutil.copyfile(package / filename, stage / filename)
        checked_manifest, checked_collection = inspect_package(stage)
        _check_execution_approval(stage, checked_collection, demo_local=demo_local,
                                  approval=approval, trusted_public_key=trusted_public_key,
                                  reviewed_profile=reviewed_profile, spec=spec,
                                  nonce_store=nonce_store)
        output.mkdir(parents=True, mode=0o700)
        junit = output / "postman-junit.xml"
        command = [postman, "collection", "run", str(stage / "security.collection.json"),
                   "-e", str(stage / "security.environment.json"),
                   "--no-report-events", "--ignore-redirects", "-r", "junit",
                   "--reporter-junit-export", str(junit.resolve())]
        cli_code = -1
        failure = None
        try:
            result = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
            cli_code = result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            failure = f"Postman CLI failed to launch or finish: {type(exc).__name__}"
        assertions = None
        outcomes = []
        try:
            assertions = summarize_junit(junit, checked_manifest, outcomes)
        except ExecutionError as exc:
            failure = "; ".join(filter(None, (failure, str(exc))))
        report = summary(checked_manifest, cli_code, assertions, failure)
        if outcomes and not failure and cli_code == int("failed" in outcomes):
            report["assertion_outcomes"] = outcomes
        elif assertions is not None and not failure and checked_manifest.get("generation_traceability"):
            report["attribution_note"] = ("Assertion results could not be matched to individual requests. "
                                          "Rule results remain unknown.")
        report["generation_sha256"] = artifact_digest(checked_manifest, checked_collection)
        (output / "security-execution.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return (0 if report["execution_status"] == "passed" else 1), report


def format_execution_summary(report: dict) -> str:
    """Human-readable counts without implying scenario-level execution evidence."""
    lines = [
        f"Execution: {report['execution_status']}",
        f"Defined catalog tests: {report['catalog_total']}",
        f"Generated scenarios: {report['generated_scenarios']} "
        f"({report['generated_requests']} requests)",
        "Executed/passed catalog scenarios: unknown (JUnit assertions are not scenario evidence)",
    ]
    counts = report["executed_assertions"]
    if counts is None:
        lines.append("Assertion results: unknown (no usable JUnit report)")
    else:
        lines.append(f"JUnit assertions: {counts['total']} reported, {counts['passed']} passed, "
                     f"{counts['failed']} failed, {counts['errors']} errors, {counts['skipped']} skipped")
        if counts["failed"] or counts["errors"]:
            lines.append("Inspect failed assertions and fixture validity; failures need investigation.")
        if counts["skipped"]:
            lines.append("Skipped assertions did not establish the expected security behavior.")
    if report.get("attribution_note"):
        lines.append(report["attribution_note"])
    lines.append(report["disclaimer"])
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Execute generated security tests with Postman CLI")
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--postman", default="postman", help="Path to Postman CLI")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--demo-local", action="store_true", help="Synthetic loopback demonstration only")
    parser.add_argument("--approval", type=Path, help="Operator-signed target/package approval")
    parser.add_argument("--trusted-public-key", type=Path, help="Trusted verifier key from an isolated executor")
    parser.add_argument("--profile", type=Path, help="Exact human-reviewed Security Profile")
    parser.add_argument("--spec", type=Path, help="Exact reviewed OpenAPI specification")
    parser.add_argument("--nonce-store", type=Path, help="Trusted persistent directory for single-use approvals")
    args = parser.parse_args(argv)
    try:
        if args.timeout < 1 or args.timeout > 3600:
            raise ExecutionError("timeout must be in 1..3600 seconds")
        code, report = execute(args.package, args.output, args.postman, args.timeout,
                               demo_local=args.demo_local, approval=args.approval,
                               trusted_public_key=args.trusted_public_key,
                               reviewed_profile=args.profile, spec=args.spec,
                               nonce_store=args.nonce_store)
        print(format_execution_summary(report))
        print(f"CLI exit code: {report['cli_exit_code']}")
        if report["report_error"]:
            print("Report error: " + report["report_error"], file=sys.stderr)
        print(f"Summary: {args.output / 'security-execution.json'}")
        return code
    except (ExecutionError, OSError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
