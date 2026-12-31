# PROJECT_MAP — Assistente PA

> Indice ad alto livello del repository (limite massimo: 120 righe). I dettagli operativi e architetturali risiedono in `docs/skills/`.

## Stack tecnico e comandi rapidi
- **Backend (`server.py`, `engine/`)**: Python 3.13 (HTTP locale `127.0.0.1`), `pymupdf`, `onnxruntime`, `openpyxl`, `google-genai`, `qrcode`, Ghostscript.
- **Frontend (`modern-react/`)**: React 19, TypeScript 5.9, Vite 7, Vitest 3, `jszip`.
- **Desktop (`desktop/`)**: Electron 44, `electron-builder` (Windows x64) + `installer.iss`.
- **Check rapidi**: `python scripts/health_check.py` | `pytest -q` | `npm --prefix modern-react exec -- tsc --noEmit` | `npm --prefix modern-react run build` | `npm --prefix modern-react run test:ui`.

## Mappa file per area funzionale

### a) Avvio Desktop, server locale e configurazione
- `desktop/main.cjs` — finestra Electron, avvio backend locale, single-instance.
- `desktop/preload.cjs` — bridge IPC preload (`pdfsuite:*`).
- `desktop/updater.cjs` — auto-aggiornamento GitHub (canali `stable`/`beta`).
- `desktop/set-app-name.cjs` — allineamento nome applicazione in fase di build.
- `desktop/package.json` — metadati desktop e configurazione `electron-builder`.
- `version.json`, `installer.iss` — policy `min_required_version` e script installer Windows.
- `server.py` — server HTTP locale ed endpoint `/api/*`.
- `engine/config_store.py` — configurazione locale PC, profilo operatore, preferenze Dashboard, chiavi API e catalogo modelli.

### b) Routing, sidebar, sicurezza avvio e Dashboard Home
- `modern-react/src/App.tsx` — shell principale, routing `Screen` e gestione `STRUMENTI` / `FUNZIONI`.
- `modern-react/src/RoleKeepAliveHost.tsx` — registro `OFFICE_FUNCTIONS` e wrapper `keep-alive` per le Funzioni.
- `modern-react/src/StartupSafetyModals.tsx` — modali blocco versione, percorsi mancanti e archiviazione legacy.
- `modern-react/src/OperatorProfileModal.tsx` — modale configurazione profilo operatore locale.
- `modern-react/src/DashboardHome.tsx`, `modern-react/src/dashboardConfig.ts` — Dashboard Home personalizzabile e alert `DashboardAlert`.
- `modern-react/src/types.ts` — tipi TypeScript condivisi tra UI e API.
- `modern-react/src/style.css`, `modern-react/src/workspace.css`, `modern-react/src/dashboard.css`, `modern-react/src/tools.css`, `modern-react/src/edit-pdf.css` — fogli stile dell'interfaccia.

### c) Workspace Funzioni (`FUNZIONI`)
- `modern-react/src/TrasparenzaWorkspace.tsx`, `modern-react/src/MarkdownView.tsx` — workspace Funzione Trasparenza PA e renderer Markdown.
- `modern-react/src/ManifestazioniWorkspace.tsx` — workspace Funzione Manifestazioni (alert, Calendario e Statistiche in `keep-alive`).
- `modern-react/src/AffidamentiWorkspace.tsx` — workspace per Funzioni in sviluppo (Affidamenti / Spazi / Palestre).

### d) PDF/A, Edit PDF, AcroForm, PagoPA e Oscuramento
- `engine/document_tools.py` — conversione PDF/A-2b, conversione DOCX→PDF, validazione VeraPDF e `redact_pdf()`.
- `engine/pdf_editor.py`, `engine/pdf_acroform.py`, `engine/pdf_pagopa.py` — editing pagine, rilevamento AcroForm e auto-split PagoPA.
- `engine/motore_pdf.py`, `engine/motore_moduli.py` — estrazione testo/coordinate PagoPA e analisi geometrica moduli.
- `engine/pii_engine.py`, `engine/pii_detectors.py` — motore rilevamento dati personali e regex/checksum PII.
- `modern-react/src/PDFTools.tsx`, `modern-react/src/EditPdfTool.tsx`, `modern-react/src/fileSave.tsx` — UI strumenti PDF/A, Oscura dati, Edit PDF e salvataggio file.
- `engine/references/` — modulistica PDF di riferimento per riconoscimento documenti.

### e) OCR ONNX locale, NER e Assistente AI
- `engine/pii_ocr.py`, `engine/docmd/` (`pipeline.py`, `layout.py`, `text.py`, `table.py`, `formula.py`, `reading_order.py`, `common.py`) — OCR e analisi layout 100% locale su CPU/ONNX.
- `engine/ocr_tools.py`, `modern-react/src/OcrTool.tsx` — pipeline OCR ibrida (PDF ricercabile, DOCX OOXML, `.p7m`) e relativa UI.
- `engine/pii_onnx.py` — classificatore NER ONNX locale (`OnnxTokenClassifier`).
- `engine/trasparenza_assistant.py`, `engine/prompts/normativa_trasparenza_pa.md` — assistente normativo multi-provider e prompt di sistema.

### f) Calendario condiviso, Statistiche e QR Code
- `engine/calendar_tools.py`, `engine/startup_safety.py` — storage JSON per evento su SharePoint, audit, sync e controlli di sicurezza avvio.
- `engine/calendar_importers.py` — importazione eventi da file strutturati, PDF, DOCX e `.p7m`.
- `engine/calendar_exporters.py`, `engine/calendar_export_layout.py` — export multi-formato e layout doppia finestra (6 mesi + `YYYY/`).
- `engine/calendar_space_reports.py`, `engine/calendar_stats_report.py` — report per sale (Centro Sociale / Provveditori) e report statistici.
- `modern-react/src/CalendarTool.tsx` — UI principale Calendario condiviso.
- `modern-react/src/CalendarAlertsPanel.tsx`, `modern-react/src/calendarAlerts.ts` — calcolo e pannello alert sugli eventi.
- `modern-react/src/CalendarCustomFilterModal.tsx`, `modern-react/src/calendarCustomFilters.ts` — filtri personalizzati del Calendario.
- `modern-react/src/CalendarExportBanner.tsx`, `modern-react/src/CalendarDownloadModal.tsx` — banner stato export e modale download.
- `modern-react/src/CalendarStatsTool.tsx`, `modern-react/src/CalendarStatsCharts.tsx`, `modern-react/src/calendarStats.ts` — UI e calcoli Statistiche (sola lettura).
- `engine/qr_tools.py`, `modern-react/src/QRCodeTool.tsx`, `engine/assets/comune_salo_logo.png` — generatore QR Code e asset logo comunale.

### g) Infrastruttura condivisa (`engine/core/`), script, CI e test
- `engine/core/schemas.py`, `engine/core/__init__.py` — contratti dati condivisi e anagrafica ufficiale 27 sale.
- `engine/core/p7m.py` — sbustamento centralizzato `.p7m` / `.pdf.p7m`.
- `engine/core/ai_adapter.py` — adapter AI compatto multi-provider con cache SHA-256 su disco.
- `scripts/health_check.py` — smoke test rapido (< 2s) di sintassi, governance, contratti, `.p7m` e adapter AI.
- `scripts/generate_snapshot.py` — rigenera lo stato Git/versioni in `docs/PROJECT_SNAPSHOT.md` prima dei commit.
- `tests/`, `modern-react/tests/`, `modern-react/vitest.config.ts` — suite test unitari Python (`pytest`) e test UI React (`vitest`).
- `.github/workflows/release.yml` — workflow CI/CD build installer e pubblicazione release GitHub (`dev` = beta, `main` = stable).
- `AGENTS.md`, `.antigravityrules` (stub), `.agents/skills/` (`git-release-workflow`, `pdf-engine`, `calendar-sync`, `ai-orchestrator`) — governance permanente e skill native.
- `docs/CONSISTENCY_GUARD.md`, `docs/EXCEPTIONS.md`, `docs/DESIGN.md`, `docs/PROJECT_SNAPSHOT.md`, `docs/ROADMAP.md` — guard pre-azione, eccezioni, design system, snapshot generato e roadmap.

## Indice Skill Operative (`docs/skills/`)
- [docs/skills/architecture.md](docs/skills/architecture.md) — **Quando leggerlo**: modifiche a architettura a layer, navigazione `STRUMENTI`/`FUNZIONI`, persistenza `keep-alive` (`RoleKeepAliveHost`), Dashboard Home, sicurezza avvio o `engine/core/`.
- [docs/skills/pdf_engine.md](docs/skills/pdf_engine.md) — **Quando leggerlo**: modifiche a moduli PDF, `.p7m`, OCR ONNX/ibrido, NER ONNX, conversione PDF/A-2b/DOCX, validazione VeraPDF, oscuramento PII, AcroForm o PagoPA.
- [docs/skills/ai_orchestrator.md](docs/skills/ai_orchestrator.md) — **Quando leggerlo**: aggiunta o modifica di chiamate AI, prompt, selezione modelli compatti, fallback/retry multi-provider o caching SHA-256.
- [docs/skills/calendar_sync.md](docs/skills/calendar_sync.md) — **Quando leggerlo**: modifiche a Calendario SharePoint, schema `.json` eventi/audit, doppia finestra export, report sale, cestino/backup, alert o Statistiche.
- [docs/skills/release_protocol.md](docs/skills/release_protocol.md) — **Quando leggerlo**: prima di qualsiasi commit, push, rilascio (`"committa"` / `"commit"` / `"aggiorna"` / `"aggiorna github"`), bump versione, aggiornamento `README.md`/`CHANGELOG.md` o modifiche a `min_required_version` e migrazioni SharePoint.
