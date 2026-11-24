"""客户端装配：本地路由在前，反代兜底，最后才是静态产物。"""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from . import __version__
from .config import ClientSettings
from .errors import ApiError, install_handlers

logger = logging.getLogger("tcm_client")


def create_app(settings: ClientSettings | None = None, *, engine=None,
               transport=None) -> FastAPI:
    from .proxy import Upstream
    from .tongue import LocalTongueEngine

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
