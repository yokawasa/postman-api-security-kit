#!/usr/bin/env python3
"""Disposable BOLA demonstration API. Bound exclusively to IPv4 loopback.

Never deploy this server: vulnerable mode intentionally omits an object
authorization check. All tokens and records are synthetic fixtures.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlsplit, parse_qs

ADMIN_TOKEN = "demo-admin-token"
MEMBER_TOKEN = "demo-member-token"
REPORT_MARKER = "SYNTHETIC-REPORT-ONLY"
DEMO_ORDER_ID = "order-1001"
DEMO_CANARY = "DEMO-OWNER-CANARY-DO-NOT-SHARE"
OWNER_TOKEN = "demo-owner-token"
PEER_TOKEN = "demo-peer-token"
FOREIGN_TENANT_TOKEN = "demo-foreign-token"


class DemoHandler(BaseHTTPRequestHandler):
    server_version = "LocalBolaDemo/1.0"

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.fragment:
            self.respond(404, {"error": "not found"})
            return
        if parsed.path == "/health" and not parsed.query:
            self.respond(200, {"service": "postman-api-security-kit-demo",
                               "mode": self.server.demo_mode})
            return
        if parsed.path == "/admin/report" and not parsed.query:
            auth = self.headers.get("Authorization")
            if auth not in (f"Bearer {ADMIN_TOKEN}", f"Bearer {MEMBER_TOKEN}"):
                self.respond(401, {"error": "unauthenticated"})
            elif self.server.demo_mode == "overrestricted" or (
                auth == f"Bearer {MEMBER_TOKEN}" and self.server.demo_mode != "vulnerable"
            ):
                self.respond(403, {"error": "forbidden"})
            else:
                self.respond(200, {"canary": REPORT_MARKER})
            return
        if parsed.path in ("/order-views", f"/order-views/{DEMO_ORDER_ID}") and not parsed.query:
            auth = self.headers.get("Authorization")
            if auth not in (f"Bearer {OWNER_TOKEN}", f"Bearer {PEER_TOKEN}"):
                self.respond(401, {"error": "unauthenticated"})
                return
            listing = parsed.path == "/order-views"
            ids = ["order-1002", DEMO_ORDER_ID] if listing else [DEMO_ORDER_ID]
            rows = [{"id": key, "description": "Synthetic order"} for key in ids]
            if auth == f"Bearer {OWNER_TOKEN}":
                for row in rows:
                    row.update(internalNote="Synthetic note", unitCost=0)
            elif self.server.demo_mode == "vulnerable":
                rows[-1]["internalNote"] = None
            elif self.server.demo_mode == "overrestricted":
                del rows[-1]["description"]
            self.respond(200, rows if listing else rows[0])
            return
        if parsed.path == "/tenant-orders" and not parsed.query:
            if self.headers.get("Authorization") != f"Bearer {OWNER_TOKEN}":
                self.respond(401, {"error": "unauthenticated"})
                return
            records = [{"id": "order-1002", "tenantId": "tenant_a"},
                       {"id": DEMO_ORDER_ID, "tenantId": "tenant_a"}]
            if self.server.demo_mode == "vulnerable":
                records.append({"id": "order-2001", "tenantId": "tenant_b"})
            if self.server.demo_mode == "overrestricted":
                records.pop()
            self.respond(200, records)
            return
        cross_tenant_endpoint = parsed.path == f"/tenant-orders/{DEMO_ORDER_ID}" and not parsed.query
        if parsed.path == "/orders/by-id":
            values = parse_qs(parsed.query, keep_blank_values=True)
            if values != {"orderId": [DEMO_ORDER_ID]}:
                self.respond(404, {"error": "not found"})
                return
        elif cross_tenant_endpoint or (parsed.path == f"/orders/{DEMO_ORDER_ID}" and not parsed.query):
            pass
        else:
            self.respond(404, {"error": "not found"})
            return
        authorization = self.headers.get("Authorization", "")
        if authorization not in (f"Bearer {OWNER_TOKEN}", f"Bearer {PEER_TOKEN}",
                                 f"Bearer {FOREIGN_TENANT_TOKEN}"):
            self.respond(401, {"error": "unauthenticated"})
            return
        if self.server.demo_mode != "vulnerable" and (
            (self.server.demo_mode == "overrestricted" and authorization == f"Bearer {PEER_TOKEN}")
            or (cross_tenant_endpoint and authorization == f"Bearer {FOREIGN_TENANT_TOKEN}")
            or (not cross_tenant_endpoint and authorization != f"Bearer {OWNER_TOKEN}")
        ):
            if self.server.hide_order and parsed.path == f"/orders/{DEMO_ORDER_ID}":
                self.respond(404, {"error": "not found"})
            else:
                self.respond(403, {"error": "forbidden"})
            return
        self.respond(200, {
            "id": DEMO_ORDER_ID,
            "owner": "owner",
            "description": "Synthetic order fixture",
            "canary": DEMO_CANARY,
        })

    def respond(self, code: int, payload: dict | list):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


def create_server(mode: str, port: int = 8765, *, hide_order: bool = False) -> ThreadingHTTPServer:
    if mode not in ("secure", "vulnerable", "overrestricted"):
        raise ValueError("Unknown demo mode")
    if not 0 <= port <= 65535:
        raise ValueError("Invalid port")
    # Never accept a user-supplied bind address. The demo stays on loopback.
    server = ThreadingHTTPServer(("127.0.0.1", port), DemoHandler)
    server.demo_mode = mode
    server.hide_order = hide_order
    return server


def main():
    parser = argparse.ArgumentParser(description="Run a localhost-only BOLA demonstration API")
    parser.add_argument("--mode", choices=("secure", "vulnerable", "overrestricted"), default="secure")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with create_server(args.mode, args.port) as server:
        print(f"Local demo: http://127.0.0.1:{server.server_port} (mode={args.mode})", flush=True)
        try:
            server.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            print("Stopped local demo")


if __name__ == "__main__":
    main()
