---
description: Regole operative permanenti di Assistente PA, protocollo di rilascio obbligatorio e trigger skill di dominio.
---

# Regole Operative Permanenti — Assistente PA

Queste regole sono sempre attive per tutto il workspace `Assistente PA` (allineate a `.antigravityrules`):

- **REGOLA 0 (STOP SU AMBIGUITÀ)**: Se incontri requisiti ambigui, scelte architetturali dubbie o conflitti nel codice, fermati immediatamente e chiedi conferma all'utente prima di intervenire.

- **REGOLA 1 (MAPPA PROGETTO)**: Prima di cercare file nel repository, leggi sempre `PROJECT_MAP.md`. Ogni volta che crei, sposti, rinomini o elimini un file, aggiorna `PROJECT_MAP.md` mantenendolo sotto le 70 righe prima di chiudere il turno.

- **REGOLA 2 (SKILL DI DOMINIO)**: Prima di intervenire su un'area coperta da una skill di workspace in `.agents/skills/` (e dal relativo manuale in `docs/skills/`), leggila e rispettane i vincoli:
  - Moduli PDF / OCR / `.p7m` / PDF/A / AcroForm / pagoPA → `.agents/skills/pdf-engine/SKILL.md` (`docs/skills/pdf_engine.md`)
  - Calendario condiviso SharePoint / report sale / sicurezza avvio → `.agents/skills/calendar-sync/SKILL.md` (`docs/skills/calendar_sync.md`)
  - Chiamate AI / prompt / adapter / cache SHA-256 → `.agents/skills/ai-orchestrator/SKILL.md` (`docs/skills/ai_orchestrator.md`)
  - Commit, bump versione, tag, `README.md`, `main`/`dev` o schemi SharePoint → `.agents/skills/release-protocol/SKILL.md` (`docs/skills/release_protocol.md`)

- **REGOLA 3 (LETTURA MIRATA E DIFF)**: Non leggere interi file sopra le 300 righe se serve una sola funzione; usa sempre patch/edit parziali invece di riscrivere file interi.

- **REGOLA 4 (ARCHITETTURA PULITA)**: Mantieni separati lo strato deterministico puro (`engine/core/` o servizi dedicati), l'adapter AI centralizzato e i componenti UI React (`modern-react/src/`).

- **REGOLA 5 (VERIFICA SILENZIOSA)**: Prima di chiudere un task, esegui `python scripts/health_check.py` (o check statico rapido) senza avviare server né stampare log verbosi.

- **REGOLA 6 (RILASCI, COMMIT E COMPATIBILITÀ — STOP OBBLIGATORIO)**:
  - Prima di qualsiasi commit, push, rilascio o modifica a schemi dati/cartelle condivise SharePoint, carica `.agents/skills/release-protocol/SKILL.md` e `docs/skills/release_protocol.md`.
  - Quando l'utente scrive **`"committa"`** o **`"aggiorna"`**, **FERMATI PRIMA DI ESEGUIRE QUALSIASI COMANDO GIT**, chiedi *"Cosa vuoi fare?"* e presenta esattamente queste **3 opzioni numerate**:
    1. **Solo Beta**: aggiorna `README.md` (e `CHANGELOG.md`), committa su `dev` (canale `beta`), incrementa la versione beta (`desktop/package.json` e `modern-react/package.json`), pusha su `origin/dev` e verifica la build su GitHub Actions.
    2. **Allinea Main + Rilascia sia Beta che Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata), incrementa le rispettive versioni (`-beta.N` su `dev`, stabile su `main`), committa e pusha sia `origin/dev` (`beta`) sia `origin/main` (`stable`) e verifica le build su GitHub Actions.
    3. **Allinea Main + Rilascia solo Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata), incrementa la versione stabile su `main`, committa e pusha `origin/main` (`stable`), monitora la build e riporta il working tree locale su `dev`.
  - Attendi sempre la scelta esplicita dell'utente prima di eseguire operazioni Git.
  - Non usare mai `--force` in nessun comando Git, non toccare mai `main` senza conferma esplicita e ricorda che `dev` / `origin/dev` corrisponde al canale `beta` su GitHub (non esiste un ramo `beta` separato).
