import asyncio
import os
import re
from ipaddress import ip_address
from pathlib import Path

from starlette.applications import Starlette
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.production import api_headers
from app.config import Settings
from app.main import create_app as create_backend

RENDER_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com")
ASSET_PATH = re.compile(r"/assets/[^/]+-[A-Za-z0-9_-]{8}\.[a-zA-Z0-9]+")
MAX_REQUEST_BODY = 256 * 1024
STATIC_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "object-src 'none'; form-action 'self'"
)


def edge_client(headers: Headers, peer: tuple[str, int] | None) -> tuple[str, int] | None:
    # Render Free accepts public ingress through Cloudflare and has no inbound private network.
    # Cloudflare rejects public callers supplying this header. Caller-controlled XFF is ignored.
    addresses = headers.getlist("cf-connecting-ip")
    if len(addresses) == 1 and "%" not in addresses[0]:
        try:
            return str(ip_address(addresses[0])), 0
        except ValueError:
            pass
    return peer


async def read_body(receive: Receive) -> bytes:
    body = bytearray()
    async with asyncio.timeout(30):
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                raise ClientDisconnect
            chunk = event.get("body", b"")
            if len(body) + len(chunk) > MAX_REQUEST_BODY:
                raise HTTPException(413, "Request body exceeds 256 KiB.")
            body.extend(chunk)
            if not event.get("more_body"):
                return bytes(body)


def create_app() -> ASGIApp:
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
    if os.environ.get("RENDER") != "true" or not RENDER_HOST.fullmatch(host):
        raise RuntimeError("The Render entrypoint needs the platform's onrender.com hostname.")
    settings = Settings(allowed_origins=(f"https://{host}",))
    if not settings.production or settings.db_sslmode != "verify-full" or settings.password_workers != 1:
        raise RuntimeError("Render requires production mode, verify-full database TLS and one password worker.")

    api = create_backend(settings)
    static = Starlette(routes=[
        Mount("/", app=StaticFiles(directory=Path(__file__).resolve().parent / "static", html=True)),
    ])
    expected_host = host.encode("ascii")

    async def render_app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await api(scope, receive, send)
            return

        hosts = [value.lower() for key, value in scope["headers"] if key == b"host"]
        if hosts != [expected_host]:
            await JSONResponse({"detail": "Invalid request host."}, 400, headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
            })(scope, receive, send)
            return

        # Render redirects HTTP before the request reaches this port and terminates public TLS.
        # No Forwarded or X-Forwarded-* header can set the ASGI scheme, host or client address.
        secure_scope = dict(scope, scheme="https", client=edge_client(Headers(scope=scope), scope.get("client")))
        path = scope["path"]
        if path == "/api" or path.startswith("/api/"):
            if scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
                await api(secure_scope, receive, send)
                return
            body: bytes | None
            try:
                body = await read_body(receive)
            except ClientDisconnect:
                return
            except (HTTPException, TimeoutError) as error:
                status, detail = (error.status_code, error.detail) if isinstance(error, HTTPException) else (
                    408, "The request body did not arrive in time.",
                )
                await JSONResponse({"detail": detail}, status, headers=api_headers(Request(secure_scope), settings))(
                    secure_scope, receive, send,
                )
                return

            async def replay_body() -> Message:
                nonlocal body
                if body is None:
                    return await receive()
                event = {"type": "http.request", "body": body, "more_body": False}
                body = None
                return event

            await api(secure_scope, replay_body, send)
            return

        headers = api_headers(Request(secure_scope), settings)
        headers["Content-Security-Policy"] = STATIC_CSP
        headers["Cross-Origin-Opener-Policy"] = "same-origin"

        async def send_static(message: Message) -> None:
            if message["type"] == "http.response.start":
                if message["status"] in {200, 206, 304}:
                    headers["Cache-Control"] = (
                        "public, max-age=31536000, immutable" if ASSET_PATH.fullmatch(path) else "no-cache"
                    )
                MutableHeaders(scope=message).update(headers)
            await send(message)

        await static(secure_scope, receive, send_static)

    return render_app
