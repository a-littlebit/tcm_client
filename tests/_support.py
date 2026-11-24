"""测试共用：假引擎、可控上游、临时设置。"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from tcm_client.app import create_app
from tcm_client.config import ClientSettings

PAYLOAD = {
    "schema_version": "tongue_atoms.v1",
    "atoms": [{"atom_id": "L1-T001", "name": "舌淡", "confidence": 0.81}],
    "status": {"L1-T001": "present", "L1-T002": "absent",
               "L1-T004": "not_assessed"},
    "quality": {"level": "ok", "issues": []},
    "model_versions": {"axes": "v17_tdx", "shape": "v24_shape_only"},
    "elapsed_ms": 42,
}


class FakeEngine:
    def __init__(self, *, ok: bool = True, reason: str = "", message: str = "",
                 payload: dict | None = None) -> None:
        self._ok = ok
        self._reason = reason
        self._message = message
        self.payload = copy.deepcopy(payload or PAYLOAD)
        self.seen: list[str] = []

    def available(self) -> tuple[bool, str, str]:
        return self._ok, self._reason, self._message

    def analyze(self, image_path: str) -> dict:
        self.seen.append(image_path)
        return copy.deepcopy(self.payload)


def json_stream(payload: dict, status: int = 200) -> httpx.Response:
    """构造"未消费"的 JSON 响应：aiter_raw 只吃懒加载流。

    httpx 用 `json=` 直接建出来的 Response 已经把内容读完，
    在 `send(stream=True)` 之后再 `aiter_raw()` 会抛 StreamConsumed。
    """
    body = json.dumps(payload, ensure_ascii=False).encode()

    async def chunks():
        yield body

    return httpx.Response(status, content=chunks(),
                          headers={"content-type": "application/json"})


def ok_upstream(request: httpx.Request) -> httpx.Response:
    return json_stream({"ok": True, "path": request.url.path})


def tiny_jpeg(size=(640, 480)) -> bytes:
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", size, (190, 110, 110)).save(buffer, format="JPEG")
    return buffer.getvalue()


def make_client(tmp_path: Path, *, engine: FakeEngine | None = None,
                handler=ok_upstream, **overrides):
    """返回 (TestClient, settings, engine)。用 with 进入以跑 lifespan。"""
    settings = ClientSettings(
        remote_base="http://upstream.test",
        data_dir=tmp_path / "var",
        web_dir=tmp_path / "web",
        warmup=False,
        **overrides,
    )
    fake = engine or FakeEngine()
    app = create_app(settings, engine=fake, transport=httpx.MockTransport(handler))
    return TestClient(app), settings, fake
