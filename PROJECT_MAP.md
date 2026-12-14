# PROJECT_MAP — Assistente PA

## Stack tecnico e dipendenze chiave
- **Backend (`server.py`, `engine/`)**: Python 3.13 (server HTTP locale `127.0.0.1`), `pymupdf` (`fitz`), `opencv-python-headless`, `numpy`, `onnxruntime`, `tokenizers`, `pyclipper`, `openpyxl`, `google-genai`, `qrcode`, `Pillow`, Ghostscript (PDF/A-2b).
- **Frontend (`modern-react/`)**: React 19, TypeScript 5.9, Vite 7, Vitest 3, `jszip`.
- **Desktop (`desktop/`)**: Electron 44, `electron-builder` (Windows x64).

## Check rapido sintassi / build / test
- Python sintassi & smoke test: `python scripts/health_check.py` ; `python -m py_compile server.py engine/*.py engine/core/*.py engine/docmd/*.py`
- Frontend typecheck & build: `npm --prefix modern-react exec -- tsc --noEmit` ; `npm --prefix modern-react run build`
- Test rapidi: `pytest -q` ; `npm --prefix modern-react run test:ui`

## Mappa file per area funzionale

### a) Configurazione finestra / avvio app
- `desktop/main.cjs` — `BrowserWindow`, spawn backend, single-instance, `app.whenReady()`
- `desktop/preload.cjs` — bridge IPC preload (`pdfsuite:*`)
- `desktop/updater.cjs`, `version.json` — canali stabile/beta, `min_required_version` e auto-aggiornamento GitHub
- `desktop/package.json` — metadati app, dipendenze Electron e config `electron-builder`
- `server.py` — avvio server HTTP locale e routing endpoint `/api/*`
- `engine/config_store.py` — configurazione locale utente, profilo operatore PC, chiavi API e catalogo modelli

### b) Routing, sidebar e menu di navigazione
- `modern-react/src/App.tsx`, `modern-react/src/StartupSafetyModals.tsx` — tipo `Screen`, `route()`, sidebar, modali sicurezza avvio e operatore
- `modern-react/src/types.ts` — tipi condivisi (`OfficeRole`, `PdfaInspection`, `PiiSuggestResponse`, `CalendarEvent`, ecc.)
- `modern-react/src/style.css`, `modern-react/src/workspace.css` — stili layout, rail e workspace

### c) Dashboard Home e workspace ruoli
- `modern-react/src/DashboardHome.tsx`, `modern-react/src/dashboardConfig.ts`, `modern-react/src/dashboard.css` — Dashboard Home personalizzabile per macro-funzioni e alert `DashboardAlert`
- `modern-react/src/App.tsx` — `renderHome()`, `goHome()`, `enterRole()`
- `modern-react/src/TrasparenzaWorkspace.tsx` — workspace ruolo Trasparenza PA
- `modern-react/src/AffidamentiWorkspace.tsx` — workspace ruoli Affidamenti / Spazi / Palestre / Manifestazioni

### d) Modulo "Converti in PDF/A", DOCX -> PDF e validazione VeraPDF
- `engine/document_tools.py` — `convert_pdfa()`, `convert_docx_to_pdf_bytes()` (Word COM + fallback LibreOffice), `_validate_pdfa_verapdf()` (con fallback `_preflight_pdfa()`)
- `modern-react/src/PDFTools.tsx` — UI lineare (`tool="pdfa"`: conversione -> lista file con Download dedicato) e `tool="redact"`, `modern-react/src/fileSave.tsx`, `modern-react/src/tools.css`
- `server.py` — endpoint `/api/upload` (PDF, `.p7m`, `.docx`) e `/api/pdfa`

### e) Moduli PDF attuali
- **Edit PDF**: `engine/pdf_editor.py` + `engine/pdf_acroform.py` + `engine/pdf_pagopa.py` + `modern-react/src/EditPdfTool.tsx` + `/api/edit-pdf/*` (multi-upload PDF/`.p7m`/`.docx`, AcroForm 2-livelli, PagoPA auto-split, miniature DnD, PDF/A-2b)
- **Oscura dati**: `engine/document_tools.py` (`redact_pdf`), `engine/pii_engine.py`, `engine/pii_detectors.py` + `modern-react/src/PDFTools.tsx` (`tool="redact"`)

### f) Motore OCR ONNX e chiamate API AI interne
- **OCR ONNX**: `engine/pii_ocr.py` + `engine/docmd/` (`pipeline.py`, `layout.py`, `text.py`, `table.py`, `formula.py`, `reading_order.py`, `common.py`)
- **Strumento OCR ibrido**: `engine/ocr_tools.py` + `modern-react/src/OcrTool.tsx` + `/api/ocr/*` (PDF ricercabile, DOCX OOXML, `.p7m`, fallback AI)
- **NER ONNX locale**: `engine/pii_onnx.py` (`OnnxTokenClassifier`)
- **API AI interne**: `engine/trasparenza_assistant.py` (orchestrazione multi-provider), `engine/prompts/normativa_trasparenza_pa.md`, `engine/config_store.py`

### g) Modulo Calendario e altri strumenti
- **UI Calendario** (viste `next30`/`table`/`list`/`month`, impostazioni, sale, import/export/download, audit/filtro autore): `modern-react/src/CalendarTool.tsx`, `modern-react/src/CalendarDownloadModal.tsx`, `modern-react/src/OperatorProfileModal.tsx`
- **Motore & Sync Calendario** (JSON per evento con `created_by`/`updated_by`, doppia finestra export, anagrafica sale, cestino 30 gg): `engine/calendar_tools.py`, `engine/startup_safety.py` (validazione percorsi, blocco versione, migrazione idempotente, `_archivio_obsoleti/`)
- **Import / Export / Report sale**: `engine/calendar_importers.py`, `engine/calendar_exporters.py`, `engine/calendar_space_reports.py`
- **QR Code Generator**: `engine/qr_tools.py` + `modern-react/src/QRCodeTool.tsx`

### h) Infrastruttura condivisa (`engine/core/` & `scripts/`)
- `engine/core/schemas.py`, `engine/core/__init__.py` — contratti dati (`CalendarEvent`, `RoomConfig`, `DashboardAlert`, `AcroFormField`, `OcrPageResult`)
- `engine/core/p7m.py` — sbustamento trasparente `.p7m` / `.pdf.p7m` (DER, BER indefinito, PEM, Base64)
- `engine/core/ai_adapter.py` — adapter AI compatto con cache SHA-256 su disco e fallback semantici
- `scripts/health_check.py`, `tests/test_core_infrastructure.py`, `tests/test_ocr_tools.py`, `tests/test_startup_safety.py` — smoke test (<2s) e test unitari `core/`, OCR e sicurezza avvio

### i) Governance rilasci e Skill di dominio (`docs/skills/`)
- `AGENTS.md`, `.agents/skills/*/SKILL.md` — workspace rule always-on e skill native Antigravity (auto-caricate a ogni sessione)
- `docs/skills/release_protocol.md` — standard obbligatorio rilasci, mappa versioni, `README.md`, anti-skip CI, menu 3 opzioni, `min_required_version`, migrazioni e `_archivio_obsoleti/`
- `docs/skills/calendar_sync.md`, `docs/skills/pdf_engine.md`, `docs/skills/ai_orchestrator.md` — skill operative di dominio
