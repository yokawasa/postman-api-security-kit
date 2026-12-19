#!/usr/bin/env python3
"""Run a generated security Collection and record execution separately from coverage.

Postman CLI remains the actual test runner. JUnit is used only for assertion
counts, not as evidence of framework compliance. No secrets or response bodies
are copied into the summary. This tool never prints subprocess output.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


MAX_JUNIT_BYTES = 10 * 1024 * 1024


class ExecutionError(ValueError):
    """Unsafe, missing, or inconsistent execution inputs."""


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
    values = {x["key"]: x.get("value") for x in environment["values"] if isinstance(x, dict) and "key" in x}
    required = ["base_url", "actor_owner_token", "actor_non_owner_token",
                "fixture_owner_resource_id", "canary_owner_resource"]
    missing = [k for k in required if not isinstance(values.get(k), str) or not values[k].strip()]
    if missing:
        raise ExecutionError("Required runtime environment values missing: " + ", ".join(missing))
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


def summarize_junit(path: Path) -> dict:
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
    failed = sum(c.find("failure") is not None for c in cases)
    errors = sum(c.find("error") is not None for c in cases)
    skipped = sum(c.find("skipped") is not None for c in cases)
    passed = total - failed - errors - skipped
    return {"total": total, "passed": passed, "failed": failed,
            "errors": errors, "skipped": skipped}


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
            timeout: int = 120) -> tuple[int, dict]:
    manifest, _ = inspect_package(package)
    if output.exists():
        raise ExecutionError(f"Output exists: {output}")
    output.mkdir(parents=True, mode=0o700)
    junit = output / "postman-junit.xml"
    command = [postman, "collection", "run", str((package / "security.collection.json").resolve()),
               "-e", str((package / "security.environment.json").resolve()),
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
    try:
        assertions = summarize_junit(junit)
    except ExecutionError as exc:
        failure = "; ".join(filter(None, (failure, str(exc))))
    report = summary(manifest, cli_code, assertions, failure)
    # Do not include run stdout/stderr, response bodies, headers, tokens or JUnit
    # failure messages in the machine-readable aggregate report.
    (output / "security-execution.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    status = 0 if report["execution_status"] == "passed" else 1
    return status, report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Execute generated security tests with Postman CLI")
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--postman", default="postman", help="Path to Postman CLI")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)
    try:
        if args.timeout < 1 or args.timeout > 3600:
            raise ExecutionError("timeout must be in 1..3600 seconds")
        code, report = execute(args.package, args.output, args.postman, args.timeout)
        counts = report["executed_assertions"]
        count_text = f"{counts['passed']}/{counts['total']} assertions" if counts else "no usable assertion report"
        print(f"Execution: {report['execution_status']} ({count_text}); "
              f"generated {report['generated_scenarios']}/{report['catalog_total']} catalog scenarios")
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
