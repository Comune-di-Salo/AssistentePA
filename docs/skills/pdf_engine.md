# Skill: PDF Engine & OCR (`pdf_engine`)

## 1. Convenzioni PyMuPDF (`import pymupdf as fitz`)
- Non modificare mai i file sorgente: lavorare sempre su copie/buffer (`doc.tobytes(garbage=4, deflate=True, clean=True)`).
- Usare sempre l'import `import pymupdf as fitz` (compatibilità PyInstaller).
- Coordinate UI normalizzate `[0, 1]` riferite al rettangolo **visibile** (`page.rect`): convertire in coordinate raw tramite `visible * page.derotation_matrix` prima di `add_redact_annot` o scritture su pagina.
- Per oscuramenti definitivi: `apply_redactions(images=PDF_REDACT_IMAGE_PIXELS, graphics=PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=PDF_REDACT_TEXT_REMOVE)` seguito da `doc.scrub(redactions=False, redact_images=0)`.

## 2. Sbustamento centralizzato `.p7m` / `.pdf.p7m`
- Qualsiasi punto d'ingresso PDF (upload HTTP, anteprime UI, drag-and-drop, conversione PDF/A, OCR, Edit/Oscura PDF, separazione moduli e pagoPA) deve passare da un unico helper centralizzato di sbustamento CAdES/PKCS#7.
- Se l'input è `.p7m`/`.pdf.p7m`: estrarre in memoria il payload PDF originale senza alterare il file firmato su disco e propagare metadato `hasSignatures`/`extractedFromP7m` verso UI e pipeline.
- Rifiutare o segnalare esplicitamente `.p7m` corrotti, cifrati o con payload non-PDF prima di aprire con `fitz.open`.

## 3. Motore OCR ONNX locale (`engine/pii_ocr.py`, `engine/docmd/`, `engine/ocr_tools.py`)
- Esecuzione 100% locale su CPU via ONNX Runtime (PaddleOCR + PP-DocLayout), zero chiamate di rete.
- Attivazione `auto` su pagine scansionate con testo nativo scarso (`alnum < MIN_NATIVE_ALNUM`, soglia `20`); supporta `force` e `off`.
- Preset disponibili: `fast`, `balanced` (default), `accurate`. Usare sempre la cache LRU per documento (`_CACHE_DOCS`) per evitare rielaborazioni.
- **Strumento OCR ibrido (`engine/ocr_tools.py`, `modern-react/src/OcrTool.tsx`, `/api/ocr/*`)**: produce PDF ricercabile e DOCX OOXML da PDF, immagini e `.p7m` con eventuale fallback AI.
- **NER ONNX locale (`engine/pii_onnx.py`)**: classificatore token locale (`OnnxTokenClassifier`) a supporto del rilevamento PII (`engine/pii_engine.py`, `engine/pii_detectors.py`).

## 4. Conversione PDF/A-2b, DOCX -> PDF e validazione VeraPDF (`engine/document_tools.py`)
- Conversione tramite Ghostscript offline (`-dPDFA=2 -dPDFACompatibilityPolicy=2 -sColorConversionStrategy=RGB`) con profilo `srgb.icc` incorporato.
- Conversione `.docx -> PDF` tramite `convert_docx_to_pdf_bytes()` (Word COM con fallback LibreOffice), esposta sugli endpoint `/api/upload` e `/api/pdfa`.
- Su Windows copiare input e profilo in `TemporaryDirectory` usando **solo nomi relativi ASCII** (`cwd=tempdir`) per evitare `UnicodeEncodeError` su path con accenti (es. `Salò`).
- `_preflight_pdfa()` verifica solo `pdfaid:part=2`, `pdfaid:conformance=B` e `OutputIntents` (`validated: False`).
- Per la certificazione ISO completa eseguire il validatore **VeraPDF** (profilo PDF/A-2b) offline sul byte output prima di marcare `validated: True`.

## 5. Edit PDF, coordinate AcroForm e regex PagoPA (`engine/motore_pdf.py`, `engine/pdf_editor.py`, `engine/pdf_acroform.py`, `engine/pdf_pagopa.py`, `engine/motore_moduli.py`, `modern-react/src/EditPdfTool.tsx`)
- Widget AcroForm: leggere/posizionare rettangoli rispetto a `page.rect` deruotato con `page.derotation_matrix` e applicare `need_appearances` / `update()` coerenti.
- Avvisi pagoPA Comune di Salò (modello 2026/2027):
  - Box intestazione: `fitz.Rect(298, 150, 570, 190)` (1 riga non vuota = destinatario).
  - Box sezione inferiore: `fitz.Rect(250, 462, 570, 490)` con regex `(?m)^Destinatario\s+(.+?)\s*$` (deve coincidere con l'intestazione).
  - Codice Fiscale: regex `Cod\.\s*Fiscale\s+([A-Z0-9]{16})` su testo pagina; disambiguare nome/cognome composto tramite `_sigla_cf()`.
