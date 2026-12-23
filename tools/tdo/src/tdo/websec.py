"""Host/Origin checks for the DevBench HTTP server (stdlib only).

The DevBench drives an emulator and runs builds, so a web page in the same browser must not reach it:
a foreign Host header means DNS rebinding, a foreign Origin on a state-changing request means CSRF.
Clients that send no Origin (CLI, urllib, MCP clients) are allowed.
"""
from __future__ import annotations

import ipaddress
import json

LOCAL = {"localhost", "127.0.0.1", "::1"}
WILDCARD = {"0.0.0.0", "::", ""}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def host_name(header: str) -> str:
    """The Host header without its port; IPv6 literals lose their brackets."""
    h = header.strip().lower()
    if h.startswith("["):
        return h[1:].split("]", 1)[0]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _is_ip(h: str) -> bool:
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return False


def check(method: str, host_header: str | None, origin: str | None, bind_host: str = "127.0.0.1") -> str | None:
    """None if the request may proceed, else why not."""
    if not host_header:
        return "missing Host header"
    name, bind = host_name(host_header), bind_host.strip("[]").lower()
    # DNS rebinding needs a domain name, so on a wildcard bind any IP literal is fine
    if not (name in LOCAL or (bind not in WILDCARD and name == bind) or (bind in WILDCARD and _is_ip(name))):
        return f"Host {host_header!r} is not allowed"
    if method.upper() not in SAFE_METHODS and origin is not None \
            and origin.lower() != f"http://{host_header.strip().lower()}":
        return f"cross-origin request from {origin!r} refused"
    return None


class Guard:
    """ASGI middleware answering 403 {"error": ...} when check() refuses a request."""

    def __init__(self, app, bind_host: str = "127.0.0.1"):
        self.app, self.bind_host = app, bind_host

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        why = check(scope["method"], h.get("host"), h.get("origin"), self.bind_host)
        if why is None:
            return await self.app(scope, receive, send)
        body = json.dumps({"error": why}).encode()
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
