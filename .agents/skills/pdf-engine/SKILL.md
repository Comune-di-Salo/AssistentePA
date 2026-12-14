---
name: pdf-engine
description: >-
  PyMuPDF conventions, centralized .p7m unwrapping, local ONNX OCR, Ghostscript
  PDF/A-2b conversion (Windows ASCII temp paths), VeraPDF validation,
  AcroForm, and PagoPA split rules. Activate when modifying PDF, OCR,
  redaction, PDF/A, AcroForm, or PagoPA modules.
---

# PDF Engine & OCR (`pdf-engine`)

Prima di modificare moduli PDF, OCR, oscuramento dati, PDF/A, AcroForm o PagoPA, leggi la specifica completa:
- [pdf_engine.md](../../../docs/skills/pdf_engine.md)

## Invarianti chiave

1. **PyMuPDF (`import pymupdf as fitz`)**: lavora sempre su copie/buffer senza alterare i file sorgente; converti coordinate UI normalizzate `[0, 1]` sul rettangolo visibile tramite `page.derotation_matrix`; applica redazioni definitive seguite da `doc.scrub(redactions=False, redact_images=0)`.
2. **Sbustamento `.p7m` / `.pdf.p7m` centralizzato**: ogni ingresso PDF (upload, anteprime, PDF/A, OCR, Edit/Oscura PDF, moduli e pagoPA) deve passare da `engine/core/p7m.py` preservando il file firmato su disco e propagando `hasSignatures`/`extractedFromP7m`.
3. **OCR ONNX 100% locale**: `engine/pii_ocr.py` ed `engine/docmd/` girano offline su CPU con cache LRU per documento (`_CACHE_DOCS`).
4. **PDF/A-2b su Windows e VeraPDF**: per Ghostscript copia input e profilo `srgb.icc` in `TemporaryDirectory` usando **solo nomi relativi ASCII** (`cwd=tempdir`) per evitare errori su percorsi con accenti (es. `Salò`); marca `validated: True` solo dopo validazione VeraPDF offline.
5. **AcroForm e PagoPA**: rispetta `page.derotation_matrix` e le coordinate/regex PagoPA Comune di Salò documentate in `docs/skills/pdf_engine.md`.
