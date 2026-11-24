"""唯一的 httpx 出口：把 /api/v1/** 原样、流式地交给推理后端。"""

from __future__ import annotations

import httpx
from fastapi import Request
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

from .errors import ApiError

# RFC 7230 hop-by-hop：转发了反而会破坏连接语义
HOP_BY_HOP = frozenset({
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
})


class Upstream:
    def __init__(self, base_url: str, *, connect_timeout: float = 5.0,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        # 读超时设为 None：SSE 在首 token 之前可能长时间无输出，设了必然误杀；
        # 普通请求的时限由前端负责（axios 20s），浏览器断开即取消这里的任务。
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=connect_timeout, read=None,
                                  write=None, pool=None),
            transport=transport,
        )

    async def ping(self, timeout: float = 1.0) -> bool:
        try:
            response = await self._client.get("/healthz", timeout=timeout)
        except httpx.HTTPError:
            return False
        return response.status_code < 500

    async def aclose(self) -> None:
        await self._client.aclose()

    async def forward(self, request: Request, body: bytes) -> StreamingResponse:
        path = request.url.path
        if request.url.query:
            path = f"{path}?{request.url.query}"
        headers = {
            key: value for key, value in request.headers.items()
            if key.lower() not in HOP_BY_HOP
        }

        outgoing = self._client.build_request(
            request.method, path, headers=headers, content=body
        )
        try:
            response = await self._client.send(outgoing, stream=True)
        except httpx.HTTPError as exc:
            raise ApiError(
                502, "upstream_unreachable",
                f"推理后端不可达：{self.base_url}",
                {"error": type(exc).__name__},
            ) from exc

        out_headers = {
            key: value for key, value in response.headers.items()
            if key.lower() not in HOP_BY_HOP
        }
        return StreamingResponse(
            response.aiter_raw(),
            status_code=response.status_code,
            headers=out_headers,
            background=BackgroundTask(response.aclose),
        )
