"""Production entry point shared by both FastAPI services."""

import hashlib
import hmac
import os
from pathlib import Path

from starlette.requests import Request
from starlette.responses import Response

from api.main import api

verifier = bytes.fromhex(Path("/run/secrets/dashboard_verifier").read_text().strip())
origin = f'https://{os.environ["SERVER_IP"]}:5173'


@api.middleware("http")
async def require_login(request: Request, call_next):
    # TLS terminates at Traefik. Keep redirects on the authenticated HTTPS origin.
    if request.headers.get("host") == origin.removeprefix("https://"):
        request.scope["scheme"] = "https"
    path = request.scope["path"].removeprefix(request.scope.get("root_path", ""))
    # Only minimal health responses are available to internal clients without login.
    if request.method == "GET" and path in (
        "/",
        "/cache/",
        "/pihole/",
        "/docker/",
        "/docker/container/reverse_proxy/",
        "/docker/container/dashboard/",
    ):
        return await call_next(request)
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "basic" or not hmac.compare_digest(
        hashlib.sha256(value.encode()).digest(), verifier
    ):
        return Response(
            status_code=401, headers={"WWW-Authenticate": 'Basic realm="Homelab"'}
        )
    if path == "/_auth":
        return Response(status_code=204)
    request.scope["headers"] = [
        (key, value)
        for key, value in request.scope["headers"]
        if key != b"authorization"
    ]
    if request.headers.get("origin", origin) != origin or (
        request.method not in ("GET", "HEAD")
        and request.headers.get("origin") != origin
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response
