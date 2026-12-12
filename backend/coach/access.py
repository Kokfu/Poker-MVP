"""Owner access is local to the host. Never promote a client by forwarded IP."""
import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

_LOCAL = r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?"
_PUBLIC = {
    "/api/coach/access", "/api/coach/advise", "/api/coach/advise/quick",
    "/api/coach/multiway", "/api/coach/multiway/settings",
}


def owner(scope):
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
    origins = headers.getlist("origin")
    return not origins or (len(origins) == 1 and origins[0].lower() == f"{scope['scheme']}://{hosts[0].lower()}")


class OwnerBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if not path.startswith(("/api/coach/", "/api/drills/", "/api/practice/")):
            return await self.app(scope, receive, send)
        scope["coach_owner"] = owner(scope)
        if not scope["coach_owner"] and path not in _PUBLIC and not path.startswith("/api/practice/"):
            return await JSONResponse({"detail": "Open Coach on the host computer to access saved data."},
                                      403, headers={"Cache-Control": "no-store"})(scope, receive, send)

        async def private(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, private)
