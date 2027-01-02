#!/usr/bin/env python3
"""Build a disposable local-only Postman package using synthetic demo fixtures.

This script is purposefully separate from the generic generator. It can only
target a loopback service identified as the demo by a static health payload.
This sanity check is not authentication; only use a demo process you started.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_postman import generate, write_package, GenerationError
from plan_applicability import parse_yaml
from skill_workflow import propose
from server import ADMIN_TOKEN, MEMBER_TOKEN, REPORT_MARKER, DEMO_CANARY, DEMO_ORDER_ID, OWNER_TOKEN, PEER_TOKEN, FOREIGN_TENANT_TOKEN


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def assert_demo(port: int, *, order_draft: bool = False) -> str:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    base = f"http://127.0.0.1:{port}"
    try:
        # Loopback health checks must never use ambient proxies or redirects.
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(base + "/health", timeout=3) as response:
            if response.status != 200:
                raise ValueError("Demo health endpoint returned an unexpected status")
            payload = json.loads(response.read(4096).decode("utf-8"))
    except (OSError, URLError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Local demo server is not available: start server.py first") from exc
    if not isinstance(payload, dict) or payload.get("service") != "postman-api-security-kit-demo" or payload.get("mode") not in ("secure", "secure-404", "vulnerable", "overrestricted"):
        raise ValueError("The process on this port is not the local demo API")
    if order_draft and payload["mode"] != "secure-404":
        raise ValueError("Restart the sample API with --mode secure-404 for the order draft.")
    return base


def _tutorial_profile(folder: Path, sample: dict) -> dict:
    actor = {"role": "user", "tenant": "tenant_a"}
    answers = {
        "operation": {"method": "GET", "path": "/orders/{orderId}"},
        "policy": "owner_only", "owner": actor, "peer": actor.copy(),
        "denial_statuses": [404],
    }
    expected = propose(parse_yaml(ROOT / "examples/openapi/orders.yaml"), answers, ROOT)
    # Compare before parsing. Never take a target, credentials or arbitrary YAML
    # from outside the fixed synthetic exercise.
    path = folder / "security-profile.yaml"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Select the draft folder containing security-profile.yaml.")
    reference = yaml.safe_dump(expected, allow_unicode=True, sort_keys=False)
    with path.open(encoding="utf-8") as stream:
        saved = stream.read(len(reference) + 1)
    if saved != reference:
        raise ValueError("Expected the unchanged step 3 order draft (owner only, 404 only).")
    profile = yaml.safe_load(saved)
    # Supply only the local demo's review metadata. Never persist the change.
    for key in ("review_state", "oracle", "isolation_verified"):
        profile["bindings"][0][key] = sample["bindings"][0][key]
    return profile


def prepare(port: int, output: Path, *, query_id: bool = False,
            tenant_id: bool = False, shared_read: bool = False, list_scope: bool = False,
            fields: str | None = None, role_read: bool = False,
            order_draft: Path | None = None) -> dict:
    base = assert_demo(port, order_draft=order_draft is not None)
    tenant_id = tenant_id or shared_read
    if fields not in (None, "detail", "list"):
        raise ValueError("Invalid field scenario")
    if sum((query_id, tenant_id, list_scope, role_read, bool(fields), order_draft is not None)) > 1:
        raise ValueError("Select only one demo scenario")
    profile_name = ("security-profile-role.example.yaml" if role_read else
                    f"security-profile-field-{fields}.example.yaml" if fields else
                    "security-profile-list.example.yaml" if list_scope else
                    "security-profile-tenant.example.yaml" if tenant_id else
                    "security-profile-query.example.yaml" if query_id else
                    "security-profile.example.yaml")
    spec_name = ("role-read.yaml" if role_read else
                 "field-visibility.yaml" if fields else
                 "tenant-list.yaml" if list_scope else
                 "orders-tenant.yaml" if tenant_id else
                 "orders-query.yaml" if query_id else "orders.yaml")
    profile = deepcopy(parse_yaml(ROOT / "examples" / profile_name))
    if list_scope or fields or role_read:
        profile["bindings"][0]["isolation_verified"] = True
    if shared_read:
        profile["bindings"][0]["shared_reader"] = "same_tenant_peer"
    if order_draft is not None:
        profile = _tutorial_profile(order_draft, profile)
    profile["target"].update(
        base_url=base, authorization_confirmed=True, isolated_environment=True,
        notes="Approved exclusively for the operator-started synthetic loopback demonstration."
    )
    for group in ("actors", "resources"):
        for fixture in profile[group].values():
            fixture["fixture_status"] = "verified"
    package = generate(parse_yaml(ROOT / "examples/openapi" / spec_name), profile, ROOT)
    if package["coverage-manifest.json"]["generated_scenarios"] != 1:
        raise ValueError("Expected exactly one demo read scenario")
    environment = deepcopy(package["security.environment.json"])
    values = {
        "base_url": base,
        "actor_tenant_user_token": OWNER_TOKEN,
        "list_orders_tenant": "tenant_a",
        "list_orders_ids": json.dumps([DEMO_ORDER_ID, "order-1002"]),
        "fixture_orders_id": DEMO_ORDER_ID,
        "actor_admin_token": ADMIN_TOKEN,
        "actor_member_token": MEMBER_TOKEN,
        "canary_report": REPORT_MARKER,
        "actor_reader_token": PEER_TOKEN,
        "actor_owner_token": OWNER_TOKEN,
        "actor_non_owner_token": PEER_TOKEN,
        "actor_same_tenant_peer_token": PEER_TOKEN,
        "fixture_owner_resource_id": DEMO_ORDER_ID,
        "canary_owner_resource": DEMO_CANARY,
        "actor_foreign_tenant_user_token": FOREIGN_TENANT_TOKEN,
        "fixture_tenant_resource_id": DEMO_ORDER_ID,
        "canary_tenant_resource": DEMO_CANARY,
    }
    for entry in environment["values"]:
        entry["value"] = values[entry["key"]]
    # Only synthetic demo credentials are stored, never real account tokens.
    package["security.environment.json"] = environment
    write_package(package, output)
    return package["coverage-manifest.json"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a local-only BOLA demonstration Collection")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output", type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--order-draft", type=Path, metavar="FOLDER",
                       help="Generate from the unchanged owner-only 404 tutorial draft")
    group.add_argument("--query-id", action="store_true", help="Use AUTHZ-OBJ-004 query-ID scenario")
    group.add_argument("--tenant-id", action="store_true", help="Use AUTHZ-TENANT-001 cross-tenant scenario")
    group.add_argument("--shared-read", action="store_true", help="Include a same-tenant reader in the tenant demo")
    group.add_argument("--role-read", action="store_true", help="Check administrator and member report access")
    group.add_argument("--fields", choices=("detail", "list"), help="Compare owner and reader fields")
    group.add_argument("--list-scope", action="store_true", help="Check the complete tenant order list")
    args = parser.parse_args()
    try:
        result = prepare(args.port, args.output, query_id=args.query_id,
                         tenant_id=args.tenant_id, shared_read=args.shared_read, list_scope=args.list_scope,
                         fields=args.fields, role_read=args.role_read, order_draft=args.order_draft)
    except (ValueError, GenerationError, OSError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Prepared {result['generated_scenarios']} scenario(s), "
          f"{result['generated_requests']} requests in {args.output}")
    print("For the local demo only. Run via Postman CLI; do not reuse for another target.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
