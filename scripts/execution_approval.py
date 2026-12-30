#!/usr/bin/env python3
"""Signed, package-bound execution approvals.

The private signing key MUST be held by an operator or approval service in an
execution environment inaccessible to an agent. Signing a request from inside
the same agent-accessible shell provides no independent human provenance.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import stat
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit

import yaml

from generate_postman import generate, SUPPORTED_IDS
from plan_applicability import parse_yaml
from security_profile import ROLE_TEMPLATE, FIELD_TEMPLATES, LIST_TEMPLATE, refine, validate_profile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FILES = ("security.collection.json", "security.environment.json", "coverage-manifest.json")
MAX_FILE_BYTES = 10 * 1024 * 1024
VERSION = "0.1.0"


class ApprovalError(ValueError):
    """Invalid or untrusted execution approval."""


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_file(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            content = stream.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise ApprovalError(f"Cannot read package file {path.name}") from exc
    if len(content) > MAX_FILE_BYTES:
        raise ApprovalError(f"Package file too large: {path.name}")
    return hashlib.sha256(content).hexdigest()


def canonical_origin(url: str) -> str:
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ApprovalError("Target must be an absolute HTTP(S) URL")
        if (parsed.username is not None or parsed.password is not None or
                parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            raise ApprovalError("Target origin cannot contain path, credentials or query")
        if parsed.hostname.endswith(".") or parsed.hostname != parsed.hostname.lower():
            raise ApprovalError("Use a canonical lower-case hostname without a trailing dot")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        host = parsed.hostname
        host = f"[{host}]" if ":" in host else host
        return f"{parsed.scheme}://{host}:{port}"
    except (ValueError, AttributeError) as exc:
        if isinstance(exc, ApprovalError):
            raise
        raise ApprovalError("Invalid target origin") from exc


def package_target(package: Path) -> str:
    try:
        env = json.loads((package / FILES[1]).read_text(encoding="utf-8"))
        values = env["values"]
        targets = [item["value"] for item in values if item.get("key") == "base_url"]
        if len(targets) != 1 or not isinstance(targets[0], str):
            raise ApprovalError("Exactly one base_url is required")
        return canonical_origin(targets[0])
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ApprovalError("Missing or malformed Postman environment") from exc


def package_fingerprint(package: Path) -> dict:
    return {name: sha256_file(package / name) for name in FILES}


def assert_profile_target(package: Path, profile: Path) -> None:
    """Reject a signed profile prepared for a different origin."""
    try:
        data = yaml.safe_load(profile.read_text(encoding="utf-8"))
        claimed_url = data["target"]["base_url"]
        if canonical_origin(claimed_url) != package_target(package):
            raise ApprovalError("Reviewed profile target differs from runtime target")
    except (OSError, yaml.YAMLError, KeyError, TypeError) as exc:
        raise ApprovalError("Invalid reviewed Security Profile") from exc


def approved_readiness(package: Path, profile: Path, spec: Path) -> dict:
    """Fail closed unless the signed policy matches one ready generated read test."""
    root = Path(__file__).resolve().parents[1]
    try:
        contract, policy = parse_yaml(spec), parse_yaml(profile)
        problems = validate_profile(policy, contract, root)
        if problems:
            raise ApprovalError("Invalid reviewed profile: " + "; ".join(problems))
        report = refine(contract, policy, root)
        supported = SUPPORTED_IDS
        filtered_ops = [(b["test_id"], b["operation"]) for b in policy["bindings"] if b["decision"] == "filtered"]
        ready = [(row["test_id"], a) for row in report["results"] if row["test_id"] in supported
                 for a in row["profile_assessments"] if a["status"] == "ready"
                 and (row["test_id"] not in FIELD_TEMPLATES | {LIST_TEMPLATE}
                      or (row["test_id"], a["operation"]) in filtered_ops)]
        manifest = json.loads((package / FILES[2]).read_text(encoding="utf-8"))
        generated = [r for r in manifest["outcomes"]
                     if r["test_id"] in supported and r["status"] == "generated"]
        request_count = 2
        if (any(b["test_id"] == ROLE_TEMPLATE or "shared_reader" in b or b["decision"] == "filtered" for b in policy["bindings"])
                or manifest["generated_requests"] in (1, 3)):
            expected = generate(contract, policy, root)
            collection = json.loads((package / FILES[0]).read_text(encoding="utf-8"))
            if manifest != expected[FILES[2]] or collection != expected[FILES[0]]:
                raise ApprovalError("Generated read package differs from the reviewed profile")
            request_count = expected[FILES[2]]["generated_requests"]
        if (len(ready) != 1 or len(generated) != 1 or
                ready[0][0] != generated[0]["test_id"] or
                ready[0][1]["operation"] != generated[0]["operation"] or
                manifest["generated_scenarios"] != 1 or
                manifest["generated_requests"] != request_count):
            raise ApprovalError("No matching ready BOLA or filtered read profile binding")
        return ready[0][1]["operation"]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ApprovalError):
            raise
        raise ApprovalError("Could not validate reviewed read profile") from exc


def review_summary(package: Path, operation: dict) -> dict:
    """Human-readable signed view, excluding secret values and raw scripts."""
    try:
        collection = json.loads((package / FILES[0]).read_text(encoding="utf-8"))
        folders = collection["item"]
        if len(folders) != 1 or len(folders[0]["item"]) not in (1, 2, 3):
            raise ApprovalError("Only one reviewed read scenario is supported")
        manifest = json.loads((package / FILES[2]).read_text(encoding="utf-8"))
        if len(folders[0]["item"]) != manifest["generated_requests"]:
            raise ApprovalError("Request count differs from manifest")
        role_read = any(t["test_id"] == ROLE_TEMPLATE for t in manifest.get("generation_traceability", []))
        field_ids = [t["test_id"] for t in manifest.get("generation_traceability", [])
                     if t["test_id"] in FIELD_TEMPLATES]
        requests = []
        assertions = 0
        for item in folders[0]["item"]:
            req = item["request"]
            if (req["method"] != "GET" or
                    not isinstance(req["url"], str) or
                    not req["url"].startswith("{{base_url}}/") or
                    "://" in req["url"].replace("{{base_url}}", "")):
                raise ApprovalError("Out-of-scope request in reviewed Collection")
            requests.append({"method": req["method"], "url": req["url"]})
            if role_read or field_ids or len(folders[0]["item"]) != 2:
                requests[-1]["purpose"] = item["name"]
            for event in item.get("event", []):
                if event.get("listen") == "test":
                    assertions += sum(line.count("pm.test(")
                                      for line in event["script"]["exec"])
        if assertions < 3:
            raise ApprovalError("Expected read assertions missing")
        return {**({"field_template": field_ids[0]} if field_ids else {}),
                **({"role_template": ROLE_TEMPLATE} if role_read else {}),
                "target_origin": package_target(package),
                "profile_operation": operation,
                "requests": requests,
                "declared_assertion_count": assertions,
                "notice": "Review exact Collection scripts separately before signing."}
    except (OSError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ApprovalError):
            raise
        raise ApprovalError("Could not summarize Collection") from exc


def fixture_scope(review):
    requests = review.get("requests")
    if isinstance(requests, list) and len(requests) == 1:
        return "operator-reviewed isolated tenant list fixtures"
    if review.get("role_template") == ROLE_TEMPLATE:
        return "operator-reviewed isolated role report fixtures"
    if review.get("field_template") in FIELD_TEMPLATES:
        return "operator-reviewed isolated field visibility fixtures"
    return "operator-reviewed isolated BOLA fixtures"


def build_request(package: Path, profile: Path, spec: Path, *, expires_minutes: int = 10) -> dict:
    if not 1 <= expires_minutes <= 30:
        raise ApprovalError("Validity must be 1..30 minutes")
    assert_profile_target(package, profile)
    operation = approved_readiness(package, profile, spec)
    reviewed = review_summary(package, operation)
    now = datetime.now(timezone.utc)
    return {
        "version": VERSION,
        "package_hashes": package_fingerprint(package),
        "reviewed_profile_sha256": sha256_file(profile),
        "openapi_sha256": sha256_file(spec),
        "review_summary": reviewed,
        "target_origin": package_target(package),
        "allowed_methods": ["GET"],
        "authorized_fixture_scope": fixture_scope(reviewed),
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=expires_minutes)).isoformat(),
        "nonce": secrets.token_hex(16),
    }


def _parse_utc(value: object) -> datetime:
    if not isinstance(value, str):
        raise ApprovalError("Approval time is not a string")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ApprovalError("Invalid approval time") from exc
    if dt.tzinfo is None:
        raise ApprovalError("Approval time must be timezone-aware")
    return dt.astimezone(timezone.utc)


def validate_request(request: dict) -> None:
    if not isinstance(request, dict) or set(request) != {
        "version", "package_hashes", "reviewed_profile_sha256", "openapi_sha256",
        "review_summary", "target_origin", "allowed_methods",
        "authorized_fixture_scope", "issued_at", "expires_at", "nonce"
    }:
        raise ApprovalError("Unexpected approval request fields")
    if request["version"] != VERSION:
        raise ApprovalError("Unsupported approval version")
    hashes = request["package_hashes"]
    if not isinstance(hashes, dict) or set(hashes) != set(FILES) or not all(
        isinstance(v, str) and len(v) == 64 and
        all(c in "0123456789abcdef" for c in v) for v in hashes.values()
    ):
        raise ApprovalError("Invalid package hashes")
    digest = request["reviewed_profile_sha256"]
    spec_digest = request["openapi_sha256"]
    if not isinstance(spec_digest, str) or len(spec_digest) != 64 or any(c not in "0123456789abcdef" for c in spec_digest):
        raise ApprovalError("Invalid OpenAPI digest")
    if not isinstance(request["review_summary"], dict):
        raise ApprovalError("Missing execution review summary")
    if (not isinstance(digest, str) or len(digest) != 64 or
            any(c not in "0123456789abcdef" for c in digest)):
        raise ApprovalError("Invalid reviewed profile digest")
    if canonical_origin(request["target_origin"]) != request["target_origin"]:
        raise ApprovalError("Non-canonical target origin")
    if request["allowed_methods"] != ["GET"]:
        raise ApprovalError("Only the reviewed GET scenario is supported")
    if request["authorized_fixture_scope"] != fixture_scope(request["review_summary"]):
        raise ApprovalError("Unreviewed fixture scope")
    if not isinstance(request["nonce"], str) or len(request["nonce"]) != 32 or not all(
        c in "0123456789abcdef" for c in request["nonce"]
    ):
        raise ApprovalError("Invalid approval nonce")
    start = _parse_utc(request["issued_at"])
    end = _parse_utc(request["expires_at"])
    if end <= start or end - start > timedelta(minutes=30):
        raise ApprovalError("Invalid approval validity interval")


def sign_request(request: dict, private_pem: bytes) -> dict:
    validate_request(request)
    try:
        key = serialization.load_pem_private_key(private_pem, password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ApprovalError("Approval signing key must use Ed25519")
        signature = key.sign(canonical(request))
    except (TypeError, ValueError) as exc:
        raise ApprovalError("Invalid private signing key") from exc
    return {"request": request, "signature": base64.b64encode(signature).decode("ascii")}


def verify(package: Path, profile: Path, spec: Path, approval: dict, public_pem: bytes, *, now: datetime | None = None) -> dict:
    if not isinstance(approval, dict) or set(approval) != {"request", "signature"}:
        raise ApprovalError("Malformed signed approval")
    request = approval["request"]
    validate_request(request)
    try:
        pub = serialization.load_pem_public_key(public_pem)
        if not isinstance(pub, Ed25519PublicKey):
            raise ApprovalError("Trusted key must use Ed25519")
        signature = base64.b64decode(approval["signature"], validate=True)
        pub.verify(signature, canonical(request))
    except (InvalidSignature, TypeError, ValueError) as exc:
        raise ApprovalError("Approval signature invalid or untrusted") from exc
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ApprovalError("Verifier time must include timezone")
    instant = instant.astimezone(timezone.utc)
    if not _parse_utc(request["issued_at"]) <= instant < _parse_utc(request["expires_at"]):
        raise ApprovalError("Approval is not yet valid or has expired")
    if request["openapi_sha256"] != sha256_file(spec):
        raise ApprovalError("OpenAPI changed since approval")
    if request["reviewed_profile_sha256"] != sha256_file(profile):
        raise ApprovalError("Reviewed profile was modified after approval")
    assert_profile_target(package, profile)
    operation = approved_readiness(package, profile, spec)
    if request["review_summary"] != review_summary(package, operation):
        raise ApprovalError("Execution review summary changed")
    if request["package_hashes"] != package_fingerprint(package):
        raise ApprovalError("Package was modified after approval")
    if request["target_origin"] != package_target(package):
        raise ApprovalError("Target differs from approved origin")
    return request


def consume_nonce(request: dict, store: Path) -> None:
    """Single-use approval in a separately controlled, persistent ledger.

    The directory must be owned and writable only by the trusted executor.
    Agents must not be able to remove, alter or select this directory.
    """
    nonce = request["nonce"]
    if not isinstance(nonce, str) or len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce):
        raise ApprovalError("Invalid execution nonce")
    try:
        info = store.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise ApprovalError("Nonce store must be a private trusted directory")
        if info.st_uid != os.geteuid():
            raise ApprovalError("Nonce store must be owned by the executing identity")
        entry = store / nonce
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(entry, flags, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(request["expires_at"] + "\n")
    except FileExistsError as exc:
        raise ApprovalError("Approval nonce already consumed; obtain a fresh signed approval") from exc
    except OSError as exc:
        raise ApprovalError("Trusted nonce store unavailable") from exc


def _json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ApprovalError("Cannot read approval JSON") from exc
    if not isinstance(value, dict):
        raise ApprovalError("Approval must be a JSON object")
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Produce or verify an independent signed execution approval")
    subs = parser.add_subparsers(dest="action", required=True)
    req = subs.add_parser("request", help="Generate an unsigned request for human review")
    req.add_argument("--package", type=Path, required=True)
    req.add_argument("--profile", type=Path, required=True)
    req.add_argument("--spec", type=Path, required=True)
    req.add_argument("--output", type=Path, required=True)
    sign = subs.add_parser("sign", help="Run ONLY in an isolated human-controlled signing environment")
    sign.add_argument("--request", type=Path, required=True)
    sign.add_argument("--private-key", type=Path, required=True)
    sign.add_argument("--output", type=Path, required=True)
    ver = subs.add_parser("verify")
    ver.add_argument("--package", type=Path, required=True)
    ver.add_argument("--profile", type=Path, required=True)
    ver.add_argument("--spec", type=Path, required=True)
    ver.add_argument("--approval", type=Path, required=True)
    ver.add_argument("--trusted-public-key", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "request":
            data = build_request(args.package, args.profile, args.spec)
        elif args.action == "sign":
            data = sign_request(_json(args.request), args.private_key.read_bytes())
        else:
            verify(args.package, args.profile, args.spec, _json(args.approval), args.trusted_public_key.read_bytes())
            print("Signed approval: valid for this exact package and origin")
            return 0
        with args.output.open("x", encoding="utf-8") as file:
            file.write(json.dumps(data, indent=2) + "\n")
        return 0
    except (ApprovalError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
