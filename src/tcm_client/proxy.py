"""跨进程 HTTP 出口（占位，Task 2 实现完整流式反代）。"""

from __future__ import annotations


class Upstream:
    def __init__(self, base_url: str, *, connect_timeout: float = 5.0,
                 transport=None) -> None:
        self.base_url = base_url

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None
