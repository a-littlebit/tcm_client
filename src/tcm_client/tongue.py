"""舌象引擎（占位，Task 4 实现真引擎）。"""

from __future__ import annotations


class LocalTongueEngine:
    def __init__(self, tongue_dir=None) -> None:
        self.tongue_dir = tongue_dir

    def available(self) -> tuple[bool, str, str]:
        return False, "models_missing", "尚未实现"

    def analyze(self, image_path: str) -> dict:
        raise NotImplementedError

    def warmup(self) -> None:
        return None
