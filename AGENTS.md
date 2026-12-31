---
description: Regole operative permanenti di Assistente PA, governance allineata al template, protocollo di rilascio obbligatorio e trigger skill di dominio.
---

# Project Rules — Assistente PA (`AGENTS.md`)

> Single source of truth per le regole operative del repository `Assistente PA`. `.antigravityrules` è mantenuto solo come puntatore minimo di compatibilità verso questo file.

## 0. Primary Guard (Non-Negotiable)
Prima di modifiche architetturali, multi-file, ambigue o che toccano file di governance (e prima di eseguire comandi mutanti fuori da edit banali), segui rigorosamente **`docs/CONSISTENCY_GUARD.md`** (cross-check mirato a due livelli, Prompt Critique Gate, stop su ambiguità e scetticismo tra eccezioni puntuali e modifiche a regole generali). Per fix banali e localizzati si applica il **fast path** definito lì.

## 1. Mandatory Rule-Change & Exception Notice
Ogni volta che modifichi un file di governance (`AGENTS.md`, `.antigravityrules`, `docs/CONSISTENCY_GUARD.md`, `docs/EXCEPTIONS.md`, `docs/DESIGN.md`, `.agents/skills/git-release-workflow/SKILL.md`), annuncialo esplicitamente in **cima** alla risposta:
- **`[RULE UPDATED]`** `<file path>` — sintesi su una riga della regola generale modificata.
- **`[EXCEPTION RECORDED]`** `<ID in docs/EXCEPTIONS.md>` — ambito, regola derogata e conferma che non va mai ripristinata automaticamente.
  - Aggiungi anche il **NotebookLM Reminder** per `docs/EXCEPTIONS.md` definito nella Sezione 6 (con il percorso locale cliccabile `file:///...`).

## 2. Token Efficiency, Focus & Silent Verification
- **Mappa Progetto (`PROJECT_MAP.md`):** prima di cercare file nel repository leggi sempre `PROJECT_MAP.md`. Ogni volta che crei, sposti, rinomini o elimini file, aggiorna `PROJECT_MAP.md` mantenendolo **≤ 120 righe** come solo indice ad alto livello (i dettagli restano in `docs/skills/`).
- **Lettura mirata & diff chirurgici:** non scansionare l'intero repository e non leggere interi file oltre le 300 righe se serve una sola funzione; usa sempre patch/edit parziali invece di riscrivere file interi.
- **Output conciso:** riporta solo il riepilogo essenziale (file modificati, cosa è cambiato, eventuali errori).
- **Verifica silenziosa:** prima di chiudere un task che tocca codice o governance, esegui `python scripts/health_check.py` senza avviare server né stampare log verbosi.

## 3. Domain Skills, Clean Architecture & Function Keep-Alive
- **Skill di dominio obbligatorie:** prima di intervenire su un'area coperta da una skill di workspace (`.agents/skills/` e manuale in `docs/skills/`), leggila e rispettane i vincoli:
  - Architettura a layer, Funzioni/`keep-alive`, routing/Dashboard o `engine/core/` → `docs/skills/architecture.md`
  - Moduli PDF / OCR / `.p7m` / PDF/A / AcroForm / pagoPA → `.agents/skills/pdf-engine/SKILL.md` (`docs/skills/pdf_engine.md`)
  - Calendario condiviso SharePoint / report sale / sicurezza avvio → `.agents/skills/calendar-sync/SKILL.md` (`docs/skills/calendar_sync.md`)
  - Chiamate AI / prompt / adapter / cache SHA-256 → `.agents/skills/ai-orchestrator/SKILL.md` (`docs/skills/ai_orchestrator.md`)
  - Commit, bump versione, tag, `README.md`, `main`/`dev` o schemi SharePoint → `.agents/skills/git-release-workflow/SKILL.md` (`docs/skills/release_protocol.md`)
- **Architettura pulita:** mantieni separati lo strato deterministico puro (`engine/core/` e servizi dedicati), l'adapter AI centralizzato (`engine/core/ai_adapter.py`) e i componenti UI React (`modern-react/src/`).
- **Persistenza `keep-alive` Funzioni, scroll e header azioni:** gli Strumenti standalone (`STRUMENTI`) mantengono il normale `unmount` al cambio scheda; ogni nuova Funzione in `FUNZIONI` deve obbligatoriamente:
  a) essere registrata in `OFFICE_FUNCTIONS` (`modern-react/src/RoleKeepAliveHost.tsx`) e nel wrapper `keep-alive` (CSS `display: none` / `hidden` dopo il primo mount, senza `unmount`);
  b) non interrompere chiamate API o task asincroni in corso al cambio scheda (vietato usare `AbortController` o cleanup distruttivi legati al cambio scheda);
  c) mantenere attivo l'indicatore discreto in sidebar (`onActivityChange`) finché un task in background è in esecuzione;
  d) azzerare sempre lo scroll (`scrollToTop`) a ogni cambio di Funzione, Strumento standalone o sotto-schermata interna;
  e) esporre in alto a destra nella stessa posizione fissa `← Torna a [Funzione]` (nei sotto-strumenti, preservando il `keep-alive`) e `Termina e esci` (con conferma rapida solo se ci sono dati/task attivi, azzerando stato/sessione verso la schermata iniziale pulita).

## 4. Design System & Living Asset Registry
Segui **`docs/DESIGN.md`** per tutte le schermate, Funzioni, Strumenti, modali, banner ed export:
- **Zero valori grafici hardcoded nei `.tsx`:** riusa sempre i token `:root` di `modern-react/src/style.css` (`EXC-002`) e le classi/primitivi condivisi (modali uniformi rif. `CalendarDownloadModal.tsx`, banner `.calBanner`/`.calBannerUnified`/`DashboardAlert`, export PDF/DOCX sempre A4 portrait via moduli di layout condivisi come `engine/calendar_export_layout.py`).
- **Asset protetti & propagazione:** le icone desktop Windows sono generate via `desktop/build/generate_icon.py` (`EXC-003`). Non sovrascrivere mai gli asset marcati come **Protected / Approved** in `docs/DESIGN.md` senza conferma esplicita.

## 5. Language & Versioning Discipline
- Rispondi all'utente nella lingua usata dall'utente.
- **Versione app (`EXC-001`):** la sorgente di verità per versione e canale CI è la coppia sincronizzata `desktop/package.json` + `modern-react/package.json`; `version.json` gestisce la policy di compatibilità SharePoint (`min_required_version`, `schema_version`).
- **Lingua (`EXC-005`):** `CHANGELOG.md` (release notes PA), UI e manuali di dominio in `docs/skills/` restano in italiano.

## 6. Mandatory State & Snapshot Sync
- Mantieni sincronizzati i **due file living manuali**: `PROJECT_MAP.md` (struttura, ≤ 120 righe — aggiorna solo quando cambiano file/cartelle) e `docs/ROADMAP.md` (checkbox e `Session Log` — aggiorna dopo task completati o decisioni architetturali).
- `docs/PROJECT_SNAPSHOT.md` è un file **generato**: aggiornalo con `python scripts/generate_snapshot.py` prima di ogni `git commit`, rilascio o milestone e includilo nello stesso commit. Non riscriverlo a mano dopo edit banali.
- **Mandatory NotebookLM Reminder:** **ogni volta** che rigeneri/aggiorni `docs/PROJECT_SNAPSHOT.md` (dopo modifiche significative o durante un `git commit` locale, beta o stabile) **oppure** aggiungi/aggiorni una voce in `docs/EXCEPTIONS.md`, aggiungi in coda alla risposta una singola riga finale ben visibile per ciascun file aggiornato (evitando duplicati nello stesso turno), includendo sempre il percorso locale cliccabile (`file:///...`):
  - **NotebookLM Reminder (`PROJECT_SNAPSHOT`):** `docs/PROJECT_SNAPSHOT.md è stato aggiornato — ricordati di sostituirlo manualmente nel NotebookLM del progetto.` (`file:///c:/dev/Assistente%20PA/docs/PROJECT_SNAPSHOT.md`)
  - **NotebookLM Reminder (`EXCEPTIONS`):** `docs/EXCEPTIONS.md è stato aggiornato — ricordati di sostituirlo manualmente nel NotebookLM del progetto.` (`file:///c:/dev/Assistente%20PA/docs/EXCEPTIONS.md`)

## 7. Status / Resume Trigger (Read-Only)
Quando l'utente chiede stato del progetto, avanzamento, problemi aperti o ripresa del lavoro:
- **Non** modificare alcun file.
- Ispeziona `docs/PROJECT_SNAPSHOT.md`, `docs/ROADMAP.md`, `PROJECT_MAP.md`, `desktop/package.json`, `version.json` e `git status`.
- Sintetizza fase corrente, stato branch/commit, problemi aperti e prossimi passi.

## 8. Git & Release Workflow
Usa **`.agents/skills/git-release-workflow/SKILL.md`** (e `docs/skills/release_protocol.md`) come unica fonte di verità per commit, push, rilascio beta/stabile, hotfix e compatibilità SharePoint. Su **`"committa"`**, **`"commit"`**, **`"aggiorna"`** o **`"aggiorna github"`**, fermati sempre prima di qualsiasi comando Git e proponi le 3 opzioni di rilascio tramite `ask_question` (`EXC-004`).
