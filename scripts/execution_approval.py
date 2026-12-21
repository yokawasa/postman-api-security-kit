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
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit

import yaml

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


def build_request(package: Path, profile: Path, *, expires_minutes: int = 30) -> dict:
    if not 1 <= expires_minutes <= 1440:
        raise ApprovalError("Validity must be 1..1440 minutes")
    assert_profile_target(package, profile)
    now = datetime.now(timezone.utc)
    return {
        "version": VERSION,
        "package_hashes": package_fingerprint(package),
        "reviewed_profile_sha256": sha256_file(profile),
        "target_origin": package_target(package),
        "allowed_methods": ["GET"],
        "authorized_fixture_scope": "operator-reviewed isolated BOLA fixtures",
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
        "version", "package_hashes", "reviewed_profile_sha256", "target_origin", "allowed_methods",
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
    if (not isinstance(digest, str) or len(digest) != 64 or
            any(c not in "0123456789abcdef" for c in digest)):
        raise ApprovalError("Invalid reviewed profile digest")
    if canonical_origin(request["target_origin"]) != request["target_origin"]:
        raise ApprovalError("Non-canonical target origin")
    if request["allowed_methods"] != ["GET"]:
        raise ApprovalError("Only the reviewed GET BOLA scenario is supported")
    if request["authorized_fixture_scope"] != "operator-reviewed isolated BOLA fixtures":
        raise ApprovalError("Unreviewed fixture scope")
    if not isinstance(request["nonce"], str) or len(request["nonce"]) != 32 or not all(
        c in "0123456789abcdef" for c in request["nonce"]
    ):
        raise ApprovalError("Invalid approval nonce")
    start = _parse_utc(request["issued_at"])
    end = _parse_utc(request["expires_at"])
    if end <= start or end - start > timedelta(days=1):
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


def verify(package: Path, profile: Path, approval: dict, public_pem: bytes, *, now: datetime | None = None) -> dict:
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
    if request["reviewed_profile_sha256"] != sha256_file(profile):
        raise ApprovalError("Reviewed profile was modified after approval")
    assert_profile_target(package, profile)
    if request["package_hashes"] != package_fingerprint(package):
        raise ApprovalError("Package was modified after approval")
    if request["target_origin"] != package_target(package):
        raise ApprovalError("Target differs from approved origin")
    return request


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
    req.add_argument("--output", type=Path, required=True)
    sign = subs.add_parser("sign", help="Run ONLY in an isolated human-controlled signing environment")
    sign.add_argument("--request", type=Path, required=True)
    sign.add_argument("--private-key", type=Path, required=True)
    sign.add_argument("--output", type=Path, required=True)
    ver = subs.add_parser("verify")
    ver.add_argument("--package", type=Path, required=True)
    ver.add_argument("--profile", type=Path, required=True)
    ver.add_argument("--approval", type=Path, required=True)
    ver.add_argument("--trusted-public-key", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "request":
            data = build_request(args.package, args.profile)
        elif args.action == "sign":
            data = sign_request(_json(args.request), args.private_key.read_bytes())
        else:
            verify(args.package, args.profile, _json(args.approval), args.trusted_public_key.read_bytes())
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
