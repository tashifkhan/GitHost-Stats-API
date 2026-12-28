import hashlib
import json
import re
from collections.abc import Callable
from urllib.parse import urlencode

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from core.cache import decode_body, encode_body, get_json_many, redis_enabled, set_json
from core.config import settings
from core.rate_limit import RateLimitResult, check_rate_limits
from core.runtime import defer


SKIP_PATHS = {"/", "/playground", "/healthz", "/docs", "/redoc", "/openapi.json", "/favicon.ico"}
INVALID_USER_MARKERS = ("user does not exist", "user not found", "not found")


def _client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "anonymous"


def _handle_from_path(path: str) -> str | None:
    """Extract the username from both route shapes.

    ``/{username}/profile`` and ``/f/{host}/{username}/profile`` both rate
    limit on the username so one caller cannot spread load across hosts.
    """
    segments = [s for s in path.strip("/").split("/") if s]
    if not segments:
        return None
    if segments[0] == "f":
        segments = segments[2:]
    elif len(segments) == 1 and (path in SKIP_PATHS or path in SERVED_FILES):
        return None
    if not segments:
        return None
    segment = segments[0]
    if not segment or segment.startswith("."):
        return None
    return segment.lower()


def _query_string(request: Request) -> str:
    # Every parameter is a single value, and FastAPI reads the last one.
    return urlencode(sorted(dict(request.query_params).items()))


def _target_id(request: Request) -> str:
    """The host a request asks for. A user can be missing on one and real on another."""
    segments = [part for part in request.url.path.split("/") if part]
    if segments[0] == "f":
        target = ["host", segments[1]]
    else:
        target = ["query", request.query_params.get("host"), request.query_params.get("base_url")]
    return hashlib.sha256(json.dumps(target).encode()).hexdigest()[:16]


def _cache_key(platform: str, request: Request) -> str:
    raw = f"{request.method}:{request.url.path}:{_query_string(request)}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    version = ":repos-v2" if request.url.path.endswith("/repos") else ""
    return f"cache:v2:{platform}{version}:{digest}"


def _json_payload(body: bytes):
    try:
        return json.loads(body)
    except ValueError:  # includes UnicodeDecodeError
        return None


def _is_invalid_user(status_code: int, payload) -> bool:
    if status_code == 404:
        return True

    if not isinstance(payload, dict):
        return False

    message = str(payload.get("message") or payload.get("detail") or "").lower()
    status = str(payload.get("status") or "").lower()
    return status == "error" and any(marker in message for marker in INVALID_USER_MARKERS)


def _rate_limited_response(result: RateLimitResult) -> JSONResponse:
    headers = {
        "Retry-After": str(result.retry_after),
        "X-RateLimit-Limit": str(result.limit or 0),
        "X-RateLimit-Remaining": str(result.remaining or 0),
        "X-RateLimit-Reset": str(result.reset_at or 0),
    }
    return JSONResponse(
        status_code=429,
        content={
            "status": "error",
            "message": "Rate limit exceeded",
            "retryAfter": result.retry_after,
            "limitedBy": result.limited_by,
        },
        headers=headers,
    )


def _ttl_from_cache_control(headers: dict, default: int) -> int:
    cache_control = headers.get("cache-control") or headers.get("Cache-Control") or ""
    match = re.search(r"max-age=(\d+)", cache_control, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return default


# Root files crawlers and scanners ask for. Matched by exact name, because many
# platforms allow handles with a dot, such as "al.cash" or even "alex.png".
CRAWLER_FILES = frozenset({
    "ads.txt", "app-ads.txt", "humans.txt", "security.txt", "llms-full.txt",
    "manifest.json", "manifest.webmanifest", "site.webmanifest", "browserconfig.xml",
    "crossdomain.xml", "sitemap_index.xml", "sitemap-index.xml", "sitemap.xml.gz",
    "favicon.png", "apple-touch-icon.png", "apple-touch-icon-precomposed.png",
    "index.html", "index.htm", "index.php", "wp-login.php", "wp-config.php", "wp-cron.php",
    "xmlrpc.php", "info.php", "phpinfo.php", "sw.js", "service-worker.js",
    "package.json", "composer.json", "config.json",
})
HANDLES_MAY_HAVE_DOTS = True
# Root files the app has routes for. Add a file here when you add its route.
SERVED_FILES = frozenset({
    "/robots.txt", "/sitemap.xml", "/llms.txt", "/favicon.ico", "/favicon.svg", "/og.png", "/openapi.json",
})
ASSET_CACHE_CONTROL = "public, max-age=3600, s-maxage=86400"


def _is_missing_asset(request: Request) -> bool:
    """True for a root file no route serves, so it never reaches /{username}."""
    path = request.url.path
    name = path.strip("/").lower()
    if not name or "/" in name or path in SERVED_FILES:
        return False
    if name.startswith(".") or name in CRAWLER_FILES:
        return True
    return "." in name and not HANDLES_MAY_HAVE_DOTS


def _missing_asset_response() -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"status": "error", "message": "Not found"},
        headers={"Cache-Control": ASSET_CACHE_CONTROL, "CDN-Cache-Control": ASSET_CACHE_CONTROL},
    )


class CacheRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, platform: str = "githost") -> None:
        super().__init__(app)
        self.platform = platform.lower()

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if _is_missing_asset(request):
            return _missing_asset_response()

        if request.method != "GET" or not redis_enabled() or request.url.path in SKIP_PATHS:
            return await call_next(request)

        handle = _handle_from_path(request.url.path)
        if handle is None:
            return await call_next(request)

        # A cache hit stays free: badges embedded in READMEs arrive from a small
        # pool of shared proxy addresses.
        key = _cache_key(self.platform, request)
        invalid_key = f"invalid:v2:{self.platform}:{_target_id(request)}:{handle}"
        cached, invalid_cached = await get_json_many([key, invalid_key])
        if cached is not None:
            headers = dict(cached.get("headers") or {})
            headers["X-Cache"] = "HIT"
            headers.setdefault("Cache-Control", f"public, max-age={settings.cache_ttl_seconds}")
            return Response(
                content=decode_body(cached["body"]),
                status_code=int(cached["status_code"]),
                headers=headers,
                media_type=cached.get("media_type") or "application/json",
            )

        if invalid_cached is not None:
            limited = await self._check_invalid_limits(request, handle)
            if not limited.allowed:
                return _rate_limited_response(limited)
            return JSONResponse(
                status_code=404,
                content={"status": "error", "message": "User does not exist"},
                headers={"X-Cache": "NEGATIVE-HIT"},
            )

        limited = await self._check_limits(request, handle)
        if not limited.allowed:
            return _rate_limited_response(limited)

        response = await call_next(request)
        body = b"".join([chunk async for chunk in response.body_iterator])

        headers = dict(response.headers)
        headers.pop("content-length", None)
        headers["X-Cache"] = "MISS"

        # No matched route means the path is wrong, not the user.
        invalid_user = "endpoint" in request.scope and _is_invalid_user(
            response.status_code, _json_payload(body)
        )
        if invalid_user:
            await defer(lambda: set_json(invalid_key, {"invalid": True}, settings.invalid_user_cache_ttl_seconds))
        elif response.status_code == 200 and not any(
            directive.strip().lower() in {"no-store", "no-cache", "private"}
            for directive in response.headers.get("cache-control", "").split(",")
        ):
            headers.setdefault("Cache-Control", f"public, max-age={settings.cache_ttl_seconds}")
            ttl = _ttl_from_cache_control(headers, settings.cache_ttl_seconds)
            entry = self._cached_response(response, body)
            await defer(lambda: set_json(key, entry, ttl))

        return Response(
            content=body,
            status_code=response.status_code,
            headers=headers,
            media_type=response.media_type,
            background=response.background,
        )

    async def _check_limits(self, request: Request, handle: str) -> RateLimitResult:
        return await check_rate_limits(
            [
                (f"ip:{self.platform}:{_client_ip(request)}", settings.rate_limit_ip_requests, "ip"),
                (f"handle:{self.platform}:{handle}", settings.rate_limit_handle_requests, "handle"),
            ],
            settings.rate_limit_window_seconds,
        )

    async def _check_invalid_limits(self, request: Request, handle: str) -> RateLimitResult:
        return await check_rate_limits(
            [
                (f"invalid-ip:{self.platform}:{_client_ip(request)}", settings.invalid_rate_limit_ip_requests, "invalid-ip"),
                (f"invalid-handle:{self.platform}:{handle}", settings.invalid_rate_limit_handle_requests, "invalid-handle"),
            ],
            settings.invalid_rate_limit_window_seconds,
        )

    @staticmethod
    def _cached_response(response: Response, body: bytes) -> dict:
        headers = {
            key: value
            for key, value in response.headers.items()
            if key.lower() in {"content-type", "cache-control"}
        }
        return {
            "status_code": response.status_code,
            "headers": headers,
            "media_type": response.media_type or "application/json",
            "body": encode_body(body),
        }
