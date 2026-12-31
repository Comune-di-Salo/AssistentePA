# Project Snapshot (`PROJECT_SNAPSHOT.md`)

> Fonte di verità operativa compatta sullo stato corrente del repository. Aggiornata automaticamente prima di ogni commit da `scripts/generate_snapshot.py`.

<!-- SNAPSHOT_GIT_START -->
- **Ultimo aggiornamento:** `2026-12-31 00:07 UTC`
- **Branch attivo:** `dev`
- **Versione app (`desktop/` + `modern-react/package.json`):** `0.15.15-beta.1 (beta)`
- **Policy SharePoint (`version.json`):** `min_required_version=0.15.14-beta.1, schema_version=2`
- **Stato Git (`git status --short`):**
  - `D .agents/skills/release-protocol/SKILL.md`
  - ` M .antigravityrules`
  - ` M AGENTS.md`
  - ` M PROJECT_MAP.md`
  - `?? .agents/skills/git-release-workflow/`
  - `?? docs/CONSISTENCY_GUARD.md`
  - `?? docs/DESIGN.md`
  - `?? docs/EXCEPTIONS.md`
  - `?? docs/PROJECT_SNAPSHOT.md`
  - `?? docs/ROADMAP.md`
  - `?? scripts/generate_snapshot.py`
- **Ultimi commit:**
  - `b05b9e0 fix(ui,test): risolve TS2349 e collisione testo nel test MandatoryUpdateModal`
  - `4937723 fix(calendar): compatibilità PermissionError/ValueError e test on-demand per CI`
  - `256eb77 feat(update,calendar): export on-demand, verifica post-scrittura e aggiornamento obbligatorio una tantum (v0.15.15-beta.1)`
  - `6d2a48f fix(calendar): rimuove riferimento spaces non definito in _build_anc_doc_spec (v0.15.14-beta.3)`
  - `784e277 fix(ui): allinea accessibilità opzione Altro in MultiSpaceCombobox (v0.15.14-beta.2)`
- **Ultimi tag:** `v0.15.9`, `v0.15.8-beta.4`, `v0.15.8`, `v0.15.7`, `v0.15.7-beta.1`
<!-- SNAPSHOT_GIT_END -->

## Profilo Progetto
- **Nome:** Assistente PA (Comune di Salò)
- **Tipologia:** App desktop locale Windows x64 per uffici della Pubblica Amministrazione (con storage condiviso su SharePoint)
- **Stack tecnologico:** Python 3.13 (`server.py`, `engine/`, PyMuPDF, ONNX OCR/NER, Ghostscript PDF/A-2b, `google-genai`) + React 19 / TypeScript 5.9 / Vite 7 (`modern-react/`) + Electron 44 / Inno Setup (`desktop/`, `installer.iss`)

## Stato Moduli / Funzionalità
- **Funzioni (`FUNZIONI`, persistenza `keep-alive`):** Trasparenza PA (`TrasparenzaWorkspace.tsx`), Manifestazioni + Calendario condiviso SharePoint + Statistiche (`ManifestazioniWorkspace.tsx`, `CalendarTool.tsx`, `CalendarStatsTool.tsx`), Affidamenti/Spazi/Palestre in sviluppo (`AffidamentiWorkspace.tsx`).
- **Strumenti standalone (`STRUMENTI`):** PDF/A-2b & Oscuramento PII (`PDFTools.tsx`), Edit PDF / AcroForm / PagoPA (`EditPdfTool.tsx`), OCR ibrido locale + `.p7m` (`OcrTool.tsx`), QR Code Generator (`QRCodeTool.tsx`).
- **Infrastruttura condivisa:** `engine/core/` (`schemas.py`, `p7m.py`, `ai_adapter.py`), sicurezza avvio SharePoint (`engine/startup_safety.py`, `StartupSafetyModals.tsx`), auto-updater GitHub (`desktop/updater.cjs`).

## Decisioni Architetturali e Regole Attive
- Governance centrale in `AGENTS.md` e `docs/CONSISTENCY_GUARD.md` (con fast path per fix banali/locali).
- Flusso Git e release gestito da `.agents/skills/git-release-workflow/SKILL.md` + `docs/skills/release_protocol.md`.
- Design system e registro asset in `docs/DESIGN.md` (token `:root` in `modern-react/src/style.css`, icone via `desktop/build/generate_icon.py`).
- Skill di dominio in `.agents/skills/` e manuali operativi in `docs/skills/`.

## Eccezioni Approvate
- `EXC-001` (versione app nei `package.json`, `version.json` per policy SharePoint), `EXC-002` (token in `style.css` + debito CSS legacy), `EXC-003` (icone Windows via `desktop/build/generate_icon.py`), `EXC-004` (menu `ask_question` 3 opzioni release), `EXC-005` (italiano per `CHANGELOG.md`/UI/docs PA). Vedi `docs/EXCEPTIONS.md`.

## Problemi Aperti / Prossimo Step
- Consolidare allineamento governance su `dev` e verificare prima del prossimo commit/rilascio.

## Mappa Essenziale File
- Vedi `PROJECT_MAP.md` (≤ 120 righe).
