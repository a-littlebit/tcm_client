import io

import pytest
from PIL import Image

from tcm_client.archive import ImageRejected, store_image


def _jpeg(size=(640, 480), color=(190, 110, 110), **save_kwargs) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="JPEG", **save_kwargs)
    return buffer.getvalue()


def test_normalizes_orientation_and_dimensions(tmp_path):
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6          # 需要顺时针转 90°
    Image.new("RGB", (640, 480), (190, 110, 110)).save(
        buffer, format="JPEG", exif=exif
    )

    stored = store_image(buffer.getvalue(), tmp_path)

    assert (stored.width, stored.height) == (480, 640)
    assert stored.path.exists()
    assert stored.reused is False


def test_strips_exif_and_is_stable(tmp_path):
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "TestCam"          # Make
    exif[0x0110] = "TestModel"
    Image.new("RGB", (640, 480), (190, 110, 110)).save(
        buffer, format="JPEG", exif=exif
    )
    raw = buffer.getvalue()

    first = store_image(raw, tmp_path)
    second = store_image(raw, tmp_path)

    assert first.sha256 == second.sha256
    assert second.reused is True
    assert Image.open(first.path).getexif().get(0x010F) is None


def test_reads_capture_time_from_exif(tmp_path):
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[0x9003] = "2026:11:20 09:30:00"   # DateTimeOriginal
    Image.new("RGB", (640, 480), (190, 110, 110)).save(
        buffer, format="JPEG", exif=exif
    )

    stored = store_image(buffer.getvalue(), tmp_path)

    assert stored.captured_at.startswith("2026-11-20T09:30:00")
    assert stored.captured_at_source == "exif"


def test_rejects_unreadable_bytes(tmp_path):
    with pytest.raises(ImageRejected) as excinfo:
        store_image(b"not an image", tmp_path)

    assert excinfo.value.code == "image_unreadable"


def test_rejects_too_small_image(tmp_path):
    with pytest.raises(ImageRejected) as excinfo:
        store_image(_jpeg(size=(200, 200)), tmp_path)

    assert excinfo.value.code == "image_unreadable"


def test_downscales_long_edge(tmp_path):
    stored = store_image(_jpeg(size=(4000, 3000)), tmp_path)

    assert max(stored.width, stored.height) == 2048
