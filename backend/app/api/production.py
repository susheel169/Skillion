from ipaddress import ip_address

from fastapi import Request
from fastapi.responses import JSONResponse

from app.config import Settings

PROBES = {"/api/v1/health", "/api/v1/health/ready"}


def denied_request(request: Request, settings: Settings) -> JSONResponse | None:
    if not settings.production:
        return None

    hosts = request.headers.getlist("host")
    if len(hosts) != 1:
        return JSONResponse({"detail": "Invalid request host."}, status_code=400)
    host = hosts[0].lower()
    # The container checks health directly over loopback. No application or auth routes have this exception.
    if (
        request.method == "GET" and request.url.path in PROBES
        and (host == "127.0.0.1" or host == "127.0.0.1:8000") and request.client is not None
    ):
        try:
            if ip_address(request.client.host).is_loopback:
                return None
        except ValueError:
            pass
    if host != settings.allowed_origins[0].removeprefix("https://"):
        return JSONResponse({"detail": "Invalid request host."}, status_code=400)
    if request.url.scheme != "https":
        return JSONResponse({"detail": "HTTPS is required."}, status_code=400)
    return None


def api_headers(request: Request, settings: Settings) -> dict[str, str]:
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Resource-Policy": "same-origin" if settings.production else "same-site",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    }
    if settings.production and request.url.scheme == "https":
        headers["Strict-Transport-Security"] = "max-age=31536000"
    return headers
