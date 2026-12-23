"""HTTPS CONNECT relay for a private, per-run Docker network.

Never expose the relay port on the host. Only exact model-provider DNS names
on port 443 are permitted; no HTTP forwarding, content inspection or TLS MITM.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import os
import re
import select
import socket
import sys
import threading

PROVIDERS = {
    "claude-code": frozenset({"api.anthropic.com", "claude.ai", "console.anthropic.com",
                              "platform.claude.com", "auth.anthropic.com"}),
    "codex": frozenset({"chatgpt.com", "api.openai.com", "auth.openai.com"}),
}


def permitted_host(authority: str, client: str) -> str | None:
    if not re.fullmatch(r"[a-zA-Z0-9.-]+:443", authority):
        return None
    host = authority[:-4].lower()
    return host if host in PROVIDERS[client] else None


def connect_public(host: str) -> socket.socket:
    # Resolve once, verify the address and connect by address (not by name again).
    for family, kind, proto, _, address in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            continue
        peer = socket.socket(family, kind, proto)
        peer.settimeout(15)
        try:
            peer.connect(address)
            return peer
        except OSError:
            peer.close()
    raise OSError("No permitted upstream address")


EVENT_LIMIT = 10000
event_count = 0
event_lock = threading.Lock()


def log_event(message):
    """Bound total relay logs before Docker's rotation can discard evidence."""
    global event_count
    with event_lock:
        if event_count >= EVENT_LIMIT:
            if event_count == EVENT_LIMIT:
                print("Relay log limit reached; evidence incomplete", file=sys.stderr, flush=True)
                event_count += 1
            return False
        event_count += 1
        print(message, file=sys.stderr, flush=True)
        return True


class Relay(BaseHTTPRequestHandler):
    timeout = 15  # Bound idle requests before parsing the CONNECT header.
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass  # Never log arbitrary URLs, headers, tokens or response data.

    def do_CONNECT(self):
        host = permitted_host(self.path, os.environ["EVAL_PROVIDER"])
        if host is None:
            log_event("Denied non-provider CONNECT")
            self.send_error(403)
            return
        try:
            peer = connect_public(host)
        except OSError:
            log_event(f"Cannot connect to allowed provider: {host}")
            self.send_error(502)
            return
        with peer:
            if not log_event(f"Allowed CONNECT: {host}"):
                self.send_error(503)
                return
            self.send_response(200, "Connection established")
            self.end_headers()
            self.wfile.flush()
            self.connection.settimeout(180)
            peer.settimeout(180)
            sockets = (self.connection, peer)
            try:
                while True:
                    readable, _, _ = select.select(sockets, [], [], 180)
                    if not readable:
                        break
                    for source in readable:
                        data = source.recv(65536)
                        if not data:
                            return
                        (peer if source is self.connection else self.connection).sendall(data)
            except OSError:
                pass
            finally:
                self.close_connection = True


class LimitedRelayServer(ThreadingHTTPServer):
    """Bound concurrent resolver, request-header and tunnel work."""
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def handle_error(self, request, client_address):
        log_event("Relay request error")

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


if __name__ == "__main__":
    if os.environ.get("EVAL_PROVIDER") not in PROVIDERS:
        raise SystemExit("Select a supported provider")
    bind_ip = str(ipaddress.IPv4Address(os.environ.get("EVAL_BIND_IP", "0.0.0.0")))
    LimitedRelayServer((bind_ip, 3128), Relay).serve_forever()
