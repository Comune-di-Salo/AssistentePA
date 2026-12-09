"""Test unitari per il motore locale QR Code Generator (engine/qr_tools.py)."""
from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import qr_tools


def _make_sample_logo_png() -> bytes:
    img = Image.new("RGBA", (64, 64), (20, 123, 115, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_status_and_preloaded_logo():
    status = qr_tools.get_qr_status()
    assert status["preloadedLogoAvailable"] is True
    assert status["minQrSize"] == 300
    assert status["maxQrSize"] == 1000
    assert status["defaultQrSize"] == 500
    raw = qr_tools.read_preloaded_logo_bytes()
    assert raw is not None and len(raw) > 1000


def test_normalize_url():
    assert qr_tools.normalize_url("comune.salo.bs.it") == "https://comune.salo.bs.it"
    assert qr_tools.normalize_url("http://example.org/test") == "http://example.org/test"
    assert qr_tools.normalize_url("  https://www.comune.salo.bs.it  ") == "https://www.comune.salo.bs.it"
    try:
        qr_tools.normalize_url("   ")
        raise AssertionError("Atteso ValueError per URL vuoto")
    except ValueError:
        pass


def test_generate_qr_without_and_with_logos():
    png_plain, norm = qr_tools.generate_qr_png("comune.salo.bs.it", qr_size=400, logo_source="none")
    assert norm == "https://comune.salo.bs.it"
    with Image.open(io.BytesIO(png_plain)) as im:
        assert im.format == "PNG"
        assert im.size == (400, 400)

    png_preloaded, _ = qr_tools.generate_qr_png(
        "https://www.comune.salo.bs.it",
        qr_size=500,
        logo_source="preloaded",
        logo_size=110,
    )
    with Image.open(io.BytesIO(png_preloaded)) as im:
        assert im.format == "PNG"
        assert im.size == (500, 500)

    custom_png = _make_sample_logo_png()
    b64 = "data:image/png;base64," + base64.b64encode(custom_png).decode("ascii")
    decoded = qr_tools.decode_base64_image(b64)
    png_custom, _ = qr_tools.generate_qr_png(
        "https://www.comune.salo.bs.it/eventi",
        qr_size=600,
        logo_source="upload",
        logo_size=120,
        custom_logo_bytes=decoded,
    )
    with Image.open(io.BytesIO(png_custom)) as im:
        assert im.format == "PNG"
        assert im.size == (600, 600)


def test_validation_errors():
    for kwargs in (
        {"url": "https://example.org", "qr_size": 200},
        {"url": "https://example.org", "qr_size": 1200},
        {"url": "https://example.org", "logo_size": 10},
        {"url": "https://example.org", "logo_size": 300},
        {"url": "https://example.org", "logo_source": "upload", "custom_logo_bytes": None},
        {"url": "https://example.org/" + ("a" * 3000)},
    ):
        try:
            qr_tools.generate_qr_png(**kwargs)
            raise AssertionError(f"Atteso ValueError per {kwargs}")
        except ValueError:
            pass


if __name__ == "__main__":
    test_status_and_preloaded_logo()
    test_normalize_url()
    test_generate_qr_without_and_with_logos()
    test_validation_errors()
    print("OK test_qr_tools")
