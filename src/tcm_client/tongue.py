"""舌象引擎：把 tcm_tongue 包成一个可注入的协议。

不在这里 import torch：模块导入必须轻，测试注入假引擎时完全不需要权重。
"""

from __future__ import annotations

import io
import os
import tempfile
import threading
from pathlib import Path
from typing import Protocol


class TongueEngine(Protocol):
    def available(self) -> tuple[bool, str, str]:
        """返回 (可用?, 原因码, 人类可读原因)。"""

    def analyze(self, image_path: str) -> dict:
        """图片路径 → tongue_atoms.v1 契约 payload。"""


class LocalTongueEngine:
    def __init__(self, tongue_dir: Path | None = None) -> None:
        self.tongue_dir = Path(tongue_dir) if tongue_dir else None
        self._lock = threading.Lock()

    def _module(self):
        import tcm_tongue  # noqa: PLC0415  延迟导入，避免测试与反代路径拉起 torch
        return tcm_tongue

    def available(self) -> tuple[bool, str, str]:
        try:
            module = self._module()
        except Exception as exc:                     # 缺包/缺 torch 都走这里
            return False, "deps_missing", f"无法导入 tcm_tongue：{type(exc).__name__}: {exc}"

        if self.tongue_dir is not None:
            os.environ.setdefault("TCM_TONGUE_DIR", str(self.tongue_dir))

        ok, why = module.available()
        if ok:
            return True, "", ""
        return False, "models_missing", why

    def analyze(self, image_path: str) -> dict:
        with self._lock:                             # torch 推理串行，避免并发抢显存
            return self._module().predict(image_path)

    def warmup(self) -> None:
        """用合成图跑一遍（跳过质量门控），把权重与 CUDA 上下文预热。"""
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (384, 384), (190, 110, 110)).save(buffer, format="JPEG")
        handle, path = tempfile.mkstemp(suffix=".jpg")
        os.close(handle)
        try:
            Path(path).write_bytes(buffer.getvalue())
            with self._lock:
                self._module().predict(path, check_quality=False)
        finally:
            Path(path).unlink(missing_ok=True)


def model_versions() -> dict:
    try:
        from tcm_tongue import MODEL_AXES, MODEL_SHAPE  # noqa: PLC0415
    except Exception:
        return {}
    return {"axes": MODEL_AXES, "shape": MODEL_SHAPE}
