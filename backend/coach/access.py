"""Three access levels, checked before any Coach, Drills or practice request runs.

host    this computer, over loopback. Everything.
paired  a device holding a token issued through a one-time code (see pairing.py).
guest   every other device. Anonymous advice and session-only practice.

A device is never identified by its IP address or by forwarded headers. Those
can only take host access away.
"""
from ipaddress import ip_address
import re
import sqlite3

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.routing import compile_path

from . import pairing

GUEST, PAIRED, HOST = 0, 1, 2
NAMES = ("guest", "paired", "host")
TOKEN_HEADER = "x-coach-device"

# Every route under PREFIXES needs a level here. An unlisted one is host-only,
# and test_coach_pairing.py fails until it is added.
PREFIXES = ("/api/coach", "/api/drills", "/api/practice")
LEVELS = {
    ("GET", "/api/coach/access"): GUEST,
    ("POST", "/api/coach/pair"): GUEST,
    ("POST", "/api/coach/advise"): GUEST,  # the handler refuses guests a named opponent
    ("POST", "/api/coach/advise/quick"): GUEST,
    ("POST", "/api/coach/multiway"): GUEST,
    ("GET", "/api/coach/multiway/settings"): GUEST,
    # Practice answers only to the table key, and only for the device that opened the table.
    ("POST", "/api/practice/table"): GUEST,
    ("GET", "/api/practice/table"): GUEST,
    ("DELETE", "/api/practice/table"): GUEST,
    ("POST", "/api/practice/table/action"): GUEST,
    ("POST", "/api/practice/table/next"): GUEST,
    ("GET", "/api/practice/table/review"): GUEST,
    ("GET", "/api/practice/table/session"): GUEST,
    ("POST", "/api/practice/multiway/table"): GUEST,
    ("GET", "/api/practice/multiway/table"): GUEST,
    ("DELETE", "/api/practice/multiway/table"): GUEST,
    ("POST", "/api/practice/multiway/table/action"): GUEST,
    ("POST", "/api/practice/multiway/table/next"): GUEST,

    ("POST", "/api/coach/hands"): PAIRED,
    ("GET", "/api/coach/opponents"): PAIRED,
    ("GET", "/api/coach/opponent"): PAIRED,
    ("GET", "/api/coach/opponents/{name}"): PAIRED,
    ("GET", "/api/coach/opponent/hands"): PAIRED,
    ("GET", "/api/coach/opponents/{name}/hands"): PAIRED,
    ("GET", "/api/coach/review"): PAIRED,
    ("GET", "/api/drills/stats"): PAIRED,
    ("POST", "/api/drills/start"): PAIRED,
    ("GET", "/api/drills/turns/{spot_id}"): PAIRED,
    ("POST", "/api/drills/{spot_id}/answer"): PAIRED,
    ("GET", "/api/drills/attempts"): PAIRED,
    ("GET", "/api/drills/leaks"): PAIRED,

    ("GET", "/api/coach/storage"): HOST,
    ("GET", "/api/coach/presolve"): HOST,
    ("DELETE", "/api/coach/hands"): HOST,
    ("DELETE", "/api/coach/hands/{hand_id}"): HOST,
    ("DELETE", "/api/coach/opponent"): HOST,
    ("DELETE", "/api/coach/opponents/{name}"): HOST,
    ("GET", "/api/coach/export"): HOST,
    ("POST", "/api/coach/import"): HOST,
    ("GET", "/api/coach/backups"): HOST,
    ("POST", "/api/coach/backups"): HOST,
    ("DELETE", "/api/coach/backups"): HOST,
    ("POST", "/api/coach/backups/{name}/restore"): HOST,
    ("GET", "/api/coach/devices"): HOST,
    ("DELETE", "/api/coach/devices"): HOST,
    ("DELETE", "/api/coach/devices/{device_id}"): HOST,
    ("POST", "/api/coach/devices/code"): HOST,
    ("DELETE", "/api/coach/devices/code"): HOST,
}
_ROUTES = [(method, compile_path(path)[0], level) for (method, path), level in LEVELS.items()]
_LOCAL = r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?"
_HOST = re.compile(r"(localhost|[0-9.]+|\[[0-9a-f:.]+\])(?::[0-9]{1,5})?", re.I)


def required(method, path):
    """The level a request needs. The strictest match wins, and no match means host."""
    return max((level for verb, pattern, level in _ROUTES if verb == method and pattern.match(path)), default=HOST)


def is_host(scope):
    headers = Headers(scope=scope)
    peer = scope.get("client")
    if not peer or any(k in headers for k in ("forwarded", "x-forwarded-for", "x-coach-guest")):
        return False
    # Starlette's in-process transport has no IP or socket.
    if peer[0] == "testclient" and headers.get("host") == "testserver":
        return "origin" not in headers
    if peer[0] not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        return False
    hosts = headers.getlist("host")
    if len(hosts) != 1 or not re.fullmatch(_LOCAL, hosts[0], re.I):
        return False
    return _origin_matches(scope, headers, hosts[0], required=False)


def _origin_matches(scope, headers, host, *, required):
    origins = headers.getlist("origin")
    if not origins:
        return not required
    return len(origins) == 1 and origins[0].lower() == f"{scope['scheme']}://{host.lower()}"


def same_site(scope):
    """Whether this came from a Coach page opened at an IP address.

    A rebinding attack needs a DNS name that it controls, so only an address (or
    localhost) is accepted as Host. Browsers always send Origin with a write.
    """
    headers = Headers(scope=scope)
    hosts = headers.getlist("host")
    match = _HOST.fullmatch(hosts[0]) if len(hosts) == 1 else None
    if match is None:
        return False
    if match[1].lower() != "localhost":
        try:
            ip_address(match[1].strip("[]"))
        except ValueError:
            return False
    return _origin_matches(scope, headers, hosts[0], required=scope["method"] not in ("GET", "HEAD"))


class AccessBoundary:
    """Sets scope["coach_level"], and scope["coach_client"]: "host", a device ID, or None for a guest."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(PREFIXES):
            return await self.app(scope, receive, send)

        async def refuse(status, detail):
            response = JSONResponse({"detail": detail}, status, headers={"Cache-Control": "no-store"})
            await response(scope, receive, send)

        level, client = GUEST, None
        if is_host(scope):
            level, client = HOST, "host"
        else:
            token = Headers(scope=scope).get(TOKEN_HEADER)
            if token is not None and same_site(scope):
                try:
                    client = await run_in_threadpool(pairing.identify, token)
                except (OSError, sqlite3.Error):
                    # Do not report a paired phone as removed because a file was briefly locked.
                    return await refuse(503, "Could not check this device. Try again.")
                level = PAIRED if client is not None else GUEST
        scope["coach_level"], scope["coach_client"] = level, client
        needed = required(scope["method"], scope["path"])
        if level < needed:
            return await refuse(403, "Open Coach on the host computer to do this." if needed == HOST else
                                "This device is not paired with Coach. Pair it to use saved hands and Drills.")

        async def private(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, private)
