"""舌象图片归一化与本地留档。

顺序固定：纠正方向 → 转 RGB → 长边压到 2048 → JPEG q90 → 算 sha256 → 落盘。
转码同时丢掉 EXIF（GPS、设备信息），患者照片不留定位。
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_EDGE = 2048
MIN_EDGE = 320
JPEG_QUALITY = 90

_EXIF_DATETIME_ORIGINAL = 0x9003


class ImageRejected(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class StoredImage:
    sha256: str
    path: Path
    width: int
    height: int
    captured_at: str
    captured_at_source: str
    reused: bool

    def as_payload(self) -> dict:
        return {
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "captured_at": self.captured_at,
            "captured_at_source": self.captured_at_source,
            "archived": True,
        }


def store_image(raw: bytes, directory: Path, *, now: datetime | None = None) -> StoredImage:
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageRejected("image_unreadable", "图片无法解析，请换一张 JPG/PNG") from exc

    captured_at, source = _captured_at(image.getexif(), now)
    image = ImageOps.exif_transpose(image).convert("RGB")

    if min(image.size) < MIN_EDGE:
        raise ImageRejected(
            "image_unreadable",
            f"图片太短（短边 {min(image.size)}px，至少 {MIN_EDGE}px）",
        )
    if max(image.size) > MAX_EDGE:
        ratio = MAX_EDGE / max(image.size)
        image = image.resize(
            (round(image.width * ratio), round(image.height * ratio)),
            Image.LANCZOS,
        )

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{digest}.jpg"
    reused = path.exists()
    if not reused:
        path.write_bytes(data)

    return StoredImage(digest, path, image.width, image.height,
                       captured_at, source, reused)


def _captured_at(exif, now: datetime | None) -> tuple[str, str]:
    fallback = now or datetime.now().astimezone()
    stamp = exif.get(_EXIF_DATETIME_ORIGINAL) if exif else None
    if isinstance(stamp, str):
        try:
            parsed = datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S")
        except ValueError:
            parsed = None
        if parsed is not None:
            local = parsed.replace(tzinfo=fallback.tzinfo)
            return local.isoformat(timespec="seconds"), "exif"
    return fallback.isoformat(timespec="seconds"), "upload_time"
