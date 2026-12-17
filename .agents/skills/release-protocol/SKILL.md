---
name: release-protocol
description: >-
  Mandatory release, commit, versioning, README, and SharePoint compatibility
  protocol for Assistente PA. Activate whenever the user says "committa",
  "commit", "aggiorna", or "aggiorna github", asks to commit, push, release,
  bump versions, align dev/main, or modify shared SharePoint JSON schemas or
  min_required_version.
---

# Release & Migration Protocol (`release-protocol`)

Prima di eseguire qualsiasi operazione Git o di rilascio, leggi il riferimento canonico completo:
- [release_protocol.md](../../../docs/skills/release_protocol.md)

## Regole critiche non negoziabili

1. **Menu interattivo obbligatorio su `"committa"` / `"commit"` / `"aggiorna"` / `"aggiorna github"`**:
   - **Fermati PRIMA di eseguire qualsiasi comando Git** (`git add`, `git commit`, `git merge`, `git push`, `git checkout`).
   - **Non limitarti mai a stampare un elenco testuale**: poni obbligatoriamente la domanda *"Cosa vuoi fare?"* usando il **selettore interattivo / opzioni cliccabili a scelta singola** (`ask_question`, `is_multi_select: false`) con queste **4 opzioni**:
     1. **Solo Beta** (`README.md` + `CHANGELOG.md` + bump `-beta.(N+1)` su `dev` + push `origin/dev` + monitor CI)
     2. **Allinea Main + Rilascia solo Stabile** (`README.md` + `CHANGELOG.md` + allineamento `main` da `dev` + bump stabile su `main` + push `origin/main` + monitor CI + ritorno su `dev`)
     3. **Allinea Main + Rilascia sia Beta che Stabile** (`README.md` + `CHANGELOG.md` + allineamento `main` da `dev` + bump `-beta.(N+1)` su `dev` e stabile su `main` + push `origin/dev` e `origin/main` + monitor CI)
     4. **Altro** (permette all'utente di specificare un'istruzione personalizzata di commit/rilascio)
   - Attendi la risposta esplicita dell'utente prima di toccare Git o `main`.

2. **Anti-Skip CI e Mappa Versioni**:
   - `dev` (`origin/dev`) = canale **`beta`** (`X.Y.Z-beta.N`).
   - `main` (`origin/main`) = canale **`stable`** (`X.Y.Z`, mai `-beta`).
   - Verifica sempre i tag/release remoti su GitHub prima del bump e incrementa **identicamente** `"version"` in `desktop/package.json` e `modern-react/package.json` (altrimenti `.github/workflows/release.yml` salta la build).
   - Aggiorna sempre `README.md` e `CHANGELOG.md` (con intestazione `## [<versione>]` per l'estrazione automatica delle release notes CI), oltre ai fallback `installer.iss` e `modern-react/src/App.tsx`.

3. **Compatibilità SharePoint (`min_required_version`)**:
   - Se cambi lo schema `.json` eventi o la logica di sync condivisa, incrementa `min_required_version` in `version.json` e allinea `DEFAULT_MIN_REQUIRED_VERSION` in `engine/startup_safety.py`.
   - Per modifiche solo UI o locali, mantieni `min_required_version` invariata.

4. **Controlli Pre e Post Rilascio**:
   - **Pre-rilascio**: `README.md` e `CHANGELOG.md` aggiornati, `python scripts/health_check.py` con esito `0`, `git status` privo di dati utente/config locali/modelli `.onnx`/cache, e **mai `--force`** in Git.
   - **Post-rilascio**: monitora i workflow su GitHub Actions (`gh` CLI o GitHub REST API) fino al completamento (`success`) e verifica la pubblicazione di release e installer `.exe` (+ `version.json`).
