"""客户端装配：本地路由在前，反代兜底，最后才是静态产物。"""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from . import __version__
from .archive import ImageRejected, store_image
from .config import ClientSettings
from .errors import ApiError, install_handlers

logger = logging.getLogger("tcm_client")


def create_app(settings: ClientSettings | None = None, *, engine=None,
               transport=None) -> FastAPI:
    from .proxy import Upstream
    from .tongue import LocalTongueEngine, model_versions

    resolved = settings or ClientSettings()
    selected = engine or LocalTongueEngine(resolved.resolved_tongue_dir)
    upstream = Upstream(resolved.remote_base,
                        connect_timeout=resolved.connect_timeout,
                        transport=transport)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved.ensure_dirs()
        if resolved.warmup and hasattr(selected, "warmup"):
            threading.Thread(target=_warm, args=(selected,), daemon=True).start()
        try:
            yield
        finally:
            await upstream.aclose()

    app = FastAPI(title="中医舌象客户端", version=__version__, lifespan=lifespan)
    app.state.settings = resolved
    app.state.engine = selected
    app.state.upstream = upstream
    install_handlers(app)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict:
        ok, reason, message = selected.available()
        return {
            "status": "ok",
            "version": __version__,
            "backend": "client",
            "upstream": {"url": resolved.remote_base,
                         "reachable": await upstream.ping()},
            "tongue": {"available": ok, "reason": reason or None,
                       "message": message},
        }

    @app.get("/api/v1/capabilities", tags=["ops"])
    async def capabilities() -> dict:
        ok, reason, message = selected.available()
        return {
            "backend": "client",
            "tongue": {
                "available": ok,
                "reason": reason or None,
                "message": message,
                "schema_version": "tongue_atoms.v1",
                "archive": ok,
                "models": model_versions() if ok else None,
            },
        }

    ALLOWED_IMAGE_TYPES = {
        "image/jpeg": "JPG",
        "image/jpg": "JPG",
        "image/png": "PNG",
        "image/webp": "WebP",
        "image/bmp": "BMP",
    }

    @app.post("/api/v1/tongue/analyze", tags=["tongue"])
    async def analyze_tongue(file: UploadFile = File(...)) -> dict:
        ok, reason, message = selected.available()
        if not ok:
            raise ApiError(503, "tongue_unavailable",
                           message or "舌象模型不可用", {"reason": reason})

        content_type = (file.content_type or "").lower()
        if content_type not in ALLOWED_IMAGE_TYPES:
            raise ApiError(415, "unsupported_media_type",
                           "只支持 JPG / PNG / WebP / BMP；HEIC 请先转成 JPG")

        raw = await file.read()
        if len(raw) > resolved.max_upload_bytes:
            raise ApiError(413, "image_too_large", "图片超过 15MB，请压缩或重拍")
        if not raw:
            raise ApiError(422, "image_unreadable", "空文件")

        try:
            stored = store_image(raw, resolved.tongue_images)
        except ImageRejected as exc:
            raise ApiError(422, exc.code, exc.message) from exc

        try:
            payload = await run_in_threadpool(selected.analyze, str(stored.path))
        except Exception as exc:
            logger.exception("舌象识别失败")
            raise ApiError(500, "inference_failed",
                           f"舌象识别失败：{type(exc).__name__}") from exc

        result = dict(payload)
        result["image"] = stored.as_payload()
        return result

    @app.api_route(
        "/api/v1/{path:path}",
        methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        include_in_schema=False,
    )
    async def proxy_api(path: str, request: Request):
        body = await request.body()
        if len(body) > resolved.max_body_bytes:
            raise ApiError(413, "payload_too_large", "请求体过大")
        return await upstream.forward(request, body)

    index = resolved.web_index
    if index is not None:
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles

        assets = resolved.web_dir / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            root = resolved.web_dir.resolve()
            candidate = (root / full_path).resolve()
            if full_path and candidate.is_file() and root in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(index)

    return app


def _warm(engine) -> None:
    try:
        engine.warmup()
    except Exception:
        logger.warning("舌象预热失败，首次识别会慢一些", exc_info=True)
