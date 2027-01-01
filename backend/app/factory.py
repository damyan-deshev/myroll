from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.adventure_import import MAX_ADVENTURE_UPLOAD_BYTES
from backend.app.api.errors import install_error_handlers
from backend.app.api.routes import router
from backend.app.api.pack_routes import router as pack_router
from backend.app.api.routes_llm import router as llm_router
from backend.app.settings import Settings, get_settings
from backend.app.api.llm.codex_runtime import register_settings as register_auth_storage_settings


UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CROSS_SITE_REJECTION = {
    "error": {
        "code": "cross_site_request_rejected",
        "message": "Cross-site unsafe requests are not allowed",
    }
}
ADVENTURE_MULTIPART_UPLOAD_BYTES = MAX_ADVENTURE_UPLOAD_BYTES + 64 * 1024
ADVENTURE_UPLOAD_TOO_LARGE = {
    "error": {
        "code": "adventure_upload_too_large",
        "message": "Adventure import file is too large",
    }
}


def _is_adventure_upload_request(method: str, path: str) -> bool:
    return (
        method.upper() == "POST"
        and path.startswith("/api/campaigns/")
        and path.endswith("/adventure-sources/import-upload")
    )


class AdventureUploadBodyLimitMiddleware:
    def __init__(self, app):  # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send):  # noqa: ANN001
        if scope.get("type") != "http" or not _is_adventure_upload_request(
            str(scope.get("method") or ""),
            str(scope.get("path") or ""),
        ):
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin1").lower(): value.decode("latin1")
            for key, value in scope.get("headers", [])
        }
        try:
            content_length = int(headers.get("content-length") or "0")
        except ValueError:
            content_length = 0
        if content_length > ADVENTURE_MULTIPART_UPLOAD_BYTES:
            await JSONResponse(status_code=413, content=ADVENTURE_UPLOAD_TOO_LARGE)(scope, receive, send)
            return

        received = 0
        buffered_messages: list[dict[str, object]] = []
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                buffered_messages.append(message)
                break
            received += len(message.get("body") or b"")
            if received > ADVENTURE_MULTIPART_UPLOAD_BYTES:
                await JSONResponse(status_code=413, content=ADVENTURE_UPLOAD_TOO_LARGE)(scope, receive, send)
                return
            buffered_messages.append(message)
            if not message.get("more_body", False):
                break

        async def replay_receive():  # noqa: ANN202
            if buffered_messages:
                return buffered_messages.pop(0)
            message = await receive()
            return message

        await self.app(scope, replay_receive, send)


def _api_origin(host: str, port: int) -> str | None:
    if not host or host == "0.0.0.0":
        return None
    scheme = "http"
    return f"{scheme}://{host}:{port}"


def _normalize_origin(value: str) -> str:
    parsed = urlsplit(value.strip())
    if not parsed.scheme or not parsed.netloc:
        return value.strip().rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}"


def _allowed_request_origins(settings: Settings) -> set[str]:
    origins = {_normalize_origin(origin) for origin in settings.allowed_origins}
    for host in settings.allowed_hosts:
        origin = _api_origin(host, settings.port)
        if origin:
            origins.add(_normalize_origin(origin))
    return origins


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    register_auth_storage_settings(resolved)
    app = FastAPI(title="Myroll Local Backend", version=resolved.app_version)
    app.state.settings = resolved
    allowed_origins = sorted(_allowed_request_origins(resolved))

    @app.middleware("http")
    async def reject_cross_site_unsafe_requests(request, call_next):  # noqa: ANN001
        if request.method.upper() in UNSAFE_METHODS:
            origin = request.headers.get("origin")
            fetch_site = request.headers.get("sec-fetch-site")
            if origin and _normalize_origin(origin) not in allowed_origins:
                return JSONResponse(status_code=403, content=CROSS_SITE_REJECTION)
            if not origin and fetch_site == "cross-site":
                return JSONResponse(status_code=403, content=CROSS_SITE_REJECTION)
        return await call_next(request)

    app.add_middleware(AdventureUploadBodyLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(resolved.allowed_hosts))
    install_error_handlers(app)
    app.include_router(router)
    app.include_router(pack_router)
    app.include_router(llm_router)
    return app
