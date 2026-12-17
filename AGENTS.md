---
description: Regole operative permanenti di Assistente PA, protocollo di rilascio obbligatorio e trigger skill di dominio.
---

# Regole Operative Permanenti — Assistente PA

Queste regole sono sempre attive per tutto il workspace `Assistente PA` (allineate a `.antigravityrules`):

- **REGOLA 0 (STOP SU AMBIGUITÀ)**: Se incontri requisiti ambigui, scelte architetturali dubbie o conflitti nel codice, fermati immediatamente e chiedi conferma all'utente prima di intervenire.

- **REGOLA 1 (MAPPA PROGETTO)**: Prima di cercare file nel repository, leggi sempre `PROJECT_MAP.md`. Ogni volta che crei, sposti, rinomini o elimini un file, aggiorna `PROJECT_MAP.md` mantenendolo sotto le **120 righe** prima di chiudere il turno. `PROJECT_MAP.md` deve restare **solo un indice ad alto livello** (cartelle, file principali, ruolo sintetico di una riga ciascuno e indice finale con link ai file in `docs/skills/`), evitando spiegazioni lunghe o tutorial (che vanno spostati in `docs/skills/`).

- **REGOLA 2 (SKILL DI DOMINIO)**: Prima di intervenire su un'area coperta da una skill di workspace in `.agents/skills/` (e dal relativo manuale in `docs/skills/`), leggila e rispettane i vincoli:
  - Architettura a layer, Funzioni/keep-alive, routing/Dashboard o `engine/core/` → `docs/skills/architecture.md`
  - Moduli PDF / OCR / `.p7m` / PDF/A / AcroForm / pagoPA → `.agents/skills/pdf-engine/SKILL.md` (`docs/skills/pdf_engine.md`)
  - Calendario condiviso SharePoint / report sale / sicurezza avvio → `.agents/skills/calendar-sync/SKILL.md` (`docs/skills/calendar_sync.md`)
  - Chiamate AI / prompt / adapter / cache SHA-256 → `.agents/skills/ai-orchestrator/SKILL.md` (`docs/skills/ai_orchestrator.md`)
  - Commit, bump versione, tag, `README.md`, `main`/`dev` o schemi SharePoint → `.agents/skills/release-protocol/SKILL.md` (`docs/skills/release_protocol.md`)

- **REGOLA 3 (LETTURA MIRATA E DIFF)**: Non leggere interi file sopra le 300 righe se serve una sola funzione; usa sempre patch/edit parziali invece di riscrivere file interi.

- **REGOLA 4 (ARCHITETTURA PULITA)**: Mantieni separati lo strato deterministico puro (`engine/core/` o servizi dedicati), l'adapter AI centralizzato e i componenti UI React (`modern-react/src/`).

- **REGOLA 5 (VERIFICA SILENZIOSA)**: Prima di chiudere un task, esegui `python scripts/health_check.py` (o check statico rapido) senza avviare server né stampare log verbosi.

- **REGOLA 6 (RILASCI, COMMIT E COMPATIBILITÀ — STOP OBBLIGATORIO)**:
  - Prima di qualsiasi commit, push, rilascio o modifica a schemi dati/cartelle condivise SharePoint, carica `.agents/skills/release-protocol/SKILL.md` e `docs/skills/release_protocol.md`.
  - Quando l'utente scrive **`"committa"`**, **`"commit"`**, **`"aggiorna"`** o **`"aggiorna github"`**, **FERMATI PRIMA DI ESEGUIRE QUALSIASI COMANDO GIT**. **Non limitarti a stampare un elenco testuale**: poni obbligatoriamente la domanda *"Cosa vuoi fare?"* tramite **selettore interattivo / opzioni cliccabili a scelta singola** (`ask_question`, `is_multi_select: false`) presentando esattamente queste **4 opzioni numerate**:
    1. **Solo Beta**: aggiorna `README.md` (e `CHANGELOG.md`), committa su `dev` (canale `beta`), incrementa la versione beta (`desktop/package.json` e `modern-react/package.json`), pusha su `origin/dev` e verifica la build su GitHub Actions.
    2. **Allinea Main + Rilascia solo Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata), incrementa la versione stabile su `main`, committa e pusha `origin/main` (`stable`), monitora la build e riporta il working tree locale su `dev`.
    3. **Allinea Main + Rilascia sia Beta che Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata), incrementa le rispettive versioni (`-beta.N` su `dev`, stabile su `main`), committa e pusha sia `origin/dev` (`beta`) sia `origin/main` (`stable`) e verifica le build su GitHub Actions.
    4. **Altro**: permette all'utente di specificare un'istruzione personalizzata di commit/rilascio.
  - Attendi sempre la scelta esplicita dell'utente prima di eseguire operazioni Git.
  - Non usare mai `--force` in nessun comando Git, non toccare mai `main` senza conferma esplicita e ricorda che `dev` / `origin/dev` corrisponde al canale `beta` su GitHub (non esiste un ramo `beta` separato).

- **REGOLA 7 (PERSISTENZA KEEP-ALIVE FUNZIONI)**: Gli **Strumenti standalone** della sezione `STRUMENTI` mantengono il ciclo di vita standard (con `unmount` al cambio scheda). Al contrario, **qualsiasi nuova Funzione aggiunta in futuro** nella sezione `FUNZIONI` deve obbligatoriamente:
  a) essere registrata nel registro di navigazione delle Funzioni (`OFFICE_FUNCTIONS` in `modern-react/src/RoleKeepAliveHost.tsx`) e nel wrapper di persistenza `keep-alive` dedicato alle Funzioni (CSS `display: none` / `hidden` dopo il primo mount, senza `unmount` al cambio scheda);
  b) non interrompere chiamate API o elaborazioni asincrone in corso al cambio scheda (vietato usare `AbortController` o cleanup distruttivi legati al semplice cambio scheda);
  c) mantenere attivo l'indicatore discreto di attività nella barra laterale (`onActivityChange`) finché un task in background è in esecuzione.
