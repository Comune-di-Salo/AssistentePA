# -*- coding: utf-8 -*-
"""OCR locale per scansioni PDF basato sulla pipeline docmd di Rizzo PII (PaddleOCR ONNX, CPU)."""
from __future__ import annotations

import hashlib
import os
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

import pymupdf as fitz

import config_store

PRESETS = ("fast", "balanced", "accurate")
MODES = ("auto", "force", "off")
DEFAULT_PRESET = "balanced"
DEFAULT_MODE = "auto"

MIN_NATIVE_ALNUM = 20

_CACHE_DOCS = 8
_lock = threading.Lock()
_cache_lock = threading.Lock()
_pipelines: dict = {}
_cache: "OrderedDict[str, dict]" = OrderedDict()

_REQUIRED = {
    "fast": ("PP-DocLayout-M", "PP-OCRv6_tiny_det", "PP-OCRv6_tiny_rec"),
    "balanced": ("PP-DocLayout-M", "PP-OCRv6_small_det", "PP-OCRv6_small_rec"),
    "accurate": ("PP-DocLayout_plus-L", "PP-OCRv6_small_det", "PP-OCRv6_small_rec"),
}


def _candidate_dirs() -> list[Path]:
    cands: list[Path] = []
    for env_key in ("PDF_SUITE_OCR_MODELS", "PII_OCR_MODELS"):
        val = os.environ.get(env_key, "").strip()
        if val:
            cands.append(Path(val))
    cands.append(config_store.get_models_dir() / "ocr")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(Path(meipass) / "ocr_models")
    repo_root = Path(__file__).resolve().parents[1]
    cands.append(repo_root / "models" / "ocr")
    # Supporto sviluppo locale se rizzo-pii è affiancato in C:\dev\rizzo-pii
    cands.append(repo_root.parent / "rizzo-pii" / "models" / "ocr")
    return cands


def models_dir() -> Path:
    for cand in _candidate_dirs():
        if cand.is_dir() and any((cand / m / "inference.onnx").is_file() for m in ("PP-OCRv6_small_det", "PP-OCRv6_tiny_det")):
            return cand
    return config_store.get_models_dir() / "ocr"


def _has(name: str, root: Path | None = None) -> bool:
    base = root or models_dir()
    return (base / name / "inference.onnx").is_file()


def _runtime_ok() -> bool:
    try:
        import cv2  # noqa: F401
        import onnxruntime  # noqa: F401
        import pyclipper  # noqa: F401
        import yaml  # noqa: F401
        return True
    except Exception:
        return False


def _resolve_models(preset: str, root: Path | None = None) -> dict:
    base = root or models_dir()
    layout, det, rec = _REQUIRED[preset]
    if layout == "PP-DocLayout-M" and not _has(layout, base) and _has("PP-DocLayout_plus-L", base):
        layout = "PP-DocLayout_plus-L"
    missing = [m for m in (layout, det, rec) if not _has(m, base)]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return {"layout": layout, "det": det, "rec": rec}


def available_presets() -> list[str]:
    if not _runtime_ok():
        return []
    root = models_dir()
    out = []
    for p in PRESETS:
        try:
            _resolve_models(p, root)
            out.append(p)
        except FileNotFoundError:
            pass
    return out


def normalize_preset(preset) -> str:
    p = str(preset or "").strip().lower()
    avail = available_presets()
    if p in avail:
        return p
    if DEFAULT_PRESET in avail:
        return DEFAULT_PRESET
    return avail[0] if avail else DEFAULT_PRESET


def normalize_mode(mode) -> str:
    m = str(mode or "").strip().lower()
    if m in ("0", "false", "no", "none"):
        return "off"
    if m in ("1", "true", "yes", "si", "sì", "always", "all"):
        return "force"
    return m if m in MODES else DEFAULT_MODE


def unload_pipelines() -> None:
    """Rilascia tutte le sessioni ONNX OCR caricate in memoria (necessario su Windows prima di rimuovere i file)."""
    import gc
    with _lock:
        with _cache_lock:
            _pipelines.clear()
            _cache.clear()
    gc.collect()


def status() -> dict:
    avail = available_presets()
    return {
        "available": bool(avail),
        "runtimeOk": _runtime_ok(),
        "presets": avail,
        "loaded": sorted(_pipelines),
        "modelsDir": str(models_dir()),
        "engine": "PaddleOCR PP-OCRv6 + PP-DocLayout (ONNX Runtime, CPU)",
    }


def get_pipeline(preset: str = DEFAULT_PRESET):
    preset = normalize_preset(preset)
    with _cache_lock:
        pipe = _pipelines.get(preset)
    if pipe is not None:
        return pipe
    from docmd import DocPipeline
    root = models_dir()
    m = _resolve_models(preset, root)
    with _lock:
        with _cache_lock:
            pipe = _pipelines.get(preset)
        if pipe is not None:
            return pipe
        pipe = DocPipeline(
            root,
            preset=preset,
            layout_model=m["layout"],
            det_model=m["det"],
            rec_model=m["rec"],
            keep_page_furniture=True,
            read_figure_text=True,
            figure_markers=False,
            min_rec_score=0.4,
        )
        with _cache_lock:
            _pipelines[preset] = pipe
        return pipe


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _alnum(s: str) -> int:
    return sum(ch.isalnum() for ch in s or "")


def page_needs_ocr(page) -> bool:
    try:
        return _alnum(page.get_text()) < MIN_NATIVE_ALNUM
    except Exception:
        return True


def pages_to_ocr(doc, mode: str) -> list[int]:
    mode = normalize_mode(mode)
    if mode == "off":
        return []
    if mode == "force":
        return list(range(doc.page_count))
    return [i for i in range(doc.page_count) if page_needs_ocr(doc[i])]


def _page_dpi(page) -> int:
    try:
        area = abs(page.rect)
        best = None
        for info in page.get_image_info():
            r = fitz.Rect(info["bbox"]) & page.rect
            if r.is_empty or abs(r) < 0.4 * area:
                continue
            native = info["width"] / max(fitz.Rect(info["bbox"]).width, 1) * 72
            if best is None or native > best:
                best = native
        if best:
            return int(max(100, min(250, round(best))))
    except Exception:
        pass
    return 200


def _render(page, dpi: int):
    import numpy as np
    pix = page.get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csRGB)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    return img[:, :, ::-1].copy()


def _affine_to_page(img_shape, angle: float, dpi: int, rotated_shape):
    import cv2
    import numpy as np
    h, w = img_shape[:2]
    s = 72.0 / dpi
    if not angle:
        return [s, 0.0, 0.0, 0.0, s, 0.0]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    nh, nw = rotated_shape[:2]
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    inv = cv2.invertAffineTransform(m)
    a = np.vstack([inv, [0, 0, 1]])
    a = np.diag([s, s, 1.0]) @ a
    return [float(x) for x in a[:2].ravel()]


def _apply(aff, box):
    a, b, c, d, e, f = aff
    xs, ys = [], []
    for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])):
        xs.append(a * x + b * y + c)
        ys.append(d * x + e * y + f)
    return [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)]


def ocr_page(page, preset: str, page_no: int = 0) -> dict:
    pipe = get_pipeline(preset)
    dpi = _page_dpi(page)
    img = _render(page, dpi)
    with _lock:
        res = pipe.process_page(img, page_no)
    aff = _affine_to_page(img.shape, res.angle, dpi, res.image.shape)
    lines = []
    for ln in res.lines:
        lines.append({
            "text": ln.text,
            "score": round(float(ln.score), 3),
            "box": _apply(aff, ln.box),
            "chars": [_apply(aff, b) for b in ln.char_boxes] if ln.char_boxes else None,
        })
    seals = [_apply(aff, b.box) for b in res.blocks if b.label == "seal"]
    table_blocks = [b for b in res.blocks if b.label == "table"]
    tables = [b.content for b in table_blocks if b.content]
    return {
        "page": page_no,
        "dpi": dpi,
        "angle": round(float(res.angle), 3),
        "text": res.markdown.strip(),
        "lines": lines,
        "seals": seals,
        "table_count": len(table_blocks),
        "tables": tables,
        "size": [round(page.rect.width, 2), round(page.rect.height, 2)],
        "timings": {k: round(v, 3) for k, v in res.timings.items()},
    }


def _cache_get(key: str, page: int):
    with _cache_lock:
        d = _cache.get(key)
        if d is None:
            return None
        _cache.move_to_end(key)
        return d.get(page)


def _cache_put(key: str, page: int, value: dict):
    with _cache_lock:
        d = _cache.setdefault(key, {})
        d[page] = value
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_DOCS:
            _cache.popitem(last=False)


def ocr_pdf(pdf_bytes: bytes, mode: str = DEFAULT_MODE, preset=None) -> dict:
    mode = normalize_mode(mode)
    preset = normalize_preset(preset)
    key = f"{sha(pdf_bytes)}:{preset}"
    t0 = time.perf_counter()
    avail = bool(available_presets())
    out = {
        "pages": {},
        "ocr_pages": [],
        "mode": mode,
        "preset": preset,
        "available": avail,
    }
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("PDF protetto da password")
        out["n_pages"] = doc.page_count
        todo = pages_to_ocr(doc, mode)
        out["ocr_pages"] = todo
        if todo and not avail:
            out["elapsed"] = 0.0
            return out
        for i in todo:
            res = _cache_get(key, i)
            if res is None:
                res = ocr_page(doc[i], preset, i)
                _cache_put(key, i, res)
            out["pages"][i] = res
    out["elapsed"] = round(time.perf_counter() - t0, 3)
    return out
