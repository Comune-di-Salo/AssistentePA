---
name: git-release-workflow
description: >-
  Single source of truth for Git status checks, commits, pushes, beta
  pre-releases, stable releases, hotfixes, post-edit commit prompts, and
  SharePoint compatibility protocol for Assistente PA. Activate whenever the
  user says "committa", "commit", "aggiorna", or "aggiorna github", asks to
  commit, push, release, bump versions, align dev/main, or modify shared
  SharePoint JSON schemas or min_required_version.
---

# Git & Release Workflow (`git-release-workflow`)

Prima di eseguire qualsiasi operazione Git o di rilascio, leggi il riferimento canonico completo di dominio:
- [release_protocol.md](../../../docs/skills/release_protocol.md)

## 1. Branch & Release Guardrails
- **`dev` branch (`origin/dev`):** lavoro quotidiano, commit locali, push e pre-release canale **`beta`** (`X.Y.Z-beta.N`, `prerelease: true`). Non esiste un ramo separato chiamato `beta`.
- **`main` branch (`origin/main`):** codice stabile e release ufficiali canale **`stable`** (`X.Y.Z`, mai suffisso `-beta`).
- **Never commit directly to `main`** senza conferma esplicita dell'utente (o `hotfix` esplicito).
- **Never use `--force`** (push o delete).
- **Never stage** dati utente, configurazioni locali, modelli `.onnx`, cache, build artifacts o file `.env`.

## 2. Mandatory Pre-Commit Snapshot Sync & Pre-Release Checks
Prima di ogni `git commit` (locale, beta o stabile):
1. Esegui `python scripts/generate_snapshot.py`.
2. Includi `docs/PROJECT_SNAPSHOT.md` nello **stesso commit** delle altre modifiche.
3. Esegui `python scripts/health_check.py` (deve uscire con codice `0`) e verifica `git status`.
4. Nei flussi di rilascio, aggiorna sempre `README.md` e `CHANGELOG.md` (con intestazione `## [<versione>]` per l'estrazione automatica delle release notes in `.github/workflows/release.yml`).

## 3. Versioning, Anti-Skip CI & SharePoint Compatibility
- **Fonti versione app (`EXC-001`):** verifica sempre i tag/release remoti su GitHub prima del bump e incrementa **identicamente** `"version"` in `desktop/package.json` e `modern-react/package.json` (`X.Y.Z-beta.(N+1)` su `dev`, `X.Y.(Z+1)` su `main`), altrimenti `.github/workflows/release.yml` salta la build. Allinea anche i fallback statici in `installer.iss` e `modern-react/src/App.tsx` quando previsto.
- **Compatibilità SharePoint (`version.json`):** se cambi lo schema `.json` eventi o la logica di sync condivisa, incrementa `min_required_version` in `version.json` e allinea `DEFAULT_MIN_REQUIRED_VERSION` in `engine/startup_safety.py`. Per modifiche solo UI o locali, lascia `min_required_version` invariata.
- **Lingua (`EXC-005`):** rispondi nella lingua dell'utente; `CHANGELOG.md` resta in italiano (usato come release notes per gli utenti PA).

## 4. Interactive Decisions (Mandatory Format)
- **Trigger di rilascio (`"committa"` / `"commit"` / `"aggiorna"` / `"aggiorna github"`, `EXC-004`):**
  - **Fermati PRIMA di eseguire qualsiasi comando Git** (`git add`, `git commit`, `git merge`, `git push`, `git checkout`).
  - **Non limitarti a stampare un elenco testuale**: poni obbligatoriamente la domanda *"Cosa vuoi fare?"* tramite **selettore interattivo a scelta singola** (`ask_question`, `is_multi_select: false`) con **esattamente queste 3 opzioni** (senza aggiungere una 4ª voce "Altro", già integrata automaticamente da `ask_question` come *Other*):
    1. **Solo Beta** (`README.md` + `CHANGELOG.md` + bump `-beta.(N+1)` su `dev` + snapshot + commit + push `origin/dev`)
    2. **Allinea Main + Rilascia solo Stabile** (`README.md` + `CHANGELOG.md` + allineamento `main` da `dev` + bump stabile su `main` + snapshot + commit + push `origin/main` + ritorno su `dev`)
    3. **Allinea Main + Rilascia sia Beta che Stabile** (`README.md` + `CHANGELOG.md` + allineamento `main` da `dev` + bump `-beta.(N+1)` su `dev` e stabile su `main` + snapshot + commit + push `origin/dev` e `origin/main` + ritorno su `dev`)
  - Attendi la scelta esplicita dell'utente prima di eseguire operazioni Git.
- **Altre conferme Git binarie** (es. commit locale su `dev`, hotfix, cambio branch): presenta esattamente 3 opzioni:
  1. `Sì`
  2. `No`
  3. `Altro`

## 5. Post-Edit Prompt & Post-Push Behavior
- Dopo modifiche ai file (salvo che l'utente abbia chiesto esplicitamente di non committare), chiedi conferma se creare un commit locale su `dev` (`Sì` / `No` / `Altro`).
- **Post-push (stop al polling CI):** dopo il `push` su GitHub, non restare in polling su GitHub Actions; fornisci subito il link diretto al workflow (`https://github.com/Comune-di-Salo/AssistentePA/actions/workflows/release.yml`) e resta in attesa di eventuali segnalazioni.

## 6. Mandatory 3-Line Final Summary
Concludi ogni operazione Git o di rilascio con questo riepilogo a 3 righe:
- **Branch & Commit:** `<branch>` @ `<short-hash>` (`<commit message or uncommitted>`)
- **Sync Status:** `<clean / dirty / ahead N / behind N>`
- **Next Step:** `<concise suggested next action>`
- Se `docs/PROJECT_SNAPSHOT.md` è stato rigenerato o aggiornato, aggiungi in coda la riga **NotebookLM Reminder** definita in `AGENTS.md`.
