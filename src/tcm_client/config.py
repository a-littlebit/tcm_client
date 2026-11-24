"""客户端配置：传输与存储，不含推理参数。"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class ClientSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TCM_CLIENT_", env_file=".env", extra="ignore"
    )

    remote_base: str = "http://127.0.0.1:8000"
    port: int = 8765
    bind_host: str = "127.0.0.1"

    web_dir: Path = Path("./web")
    disable_web: bool = False
    data_dir: Path = Path("./var")

    tongue_dir: Path = Path("../tongue/models")
    tongue_src: Path = Path("../tongue/src")

    max_upload_bytes: int = 15 * 1024 * 1024
    max_body_bytes: int = 8 * 1024 * 1024
    connect_timeout: float = 5.0
    warmup: bool = True

    @property
    def tongue_images(self) -> Path:
        return self.data_dir / "tongue"

    @property
    def resolved_tongue_dir(self) -> Path:
        """TCM_TONGUE_DIR 是舌象库自己的变量，优先于本项目前缀。"""
        return Path(os.environ.get("TCM_TONGUE_DIR") or self.tongue_dir)

    @property
    def web_index(self) -> Path | None:
        if self.disable_web:
            return None
        index = self.web_dir / "index.html"
        return index if index.exists() else None

    def ensure_dirs(self) -> None:
        self.tongue_images.mkdir(parents=True, exist_ok=True)
