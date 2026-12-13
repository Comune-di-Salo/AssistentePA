# Skill: Release & Migration Protocol (`release_protocol`)

Standard obbligatorio per ogni commit, modifica a schemi dati/cartelle condivise e rilascio futuro.

## 1. Compatibilità Multi-Utente SharePoint (`min_required_version`)
- **Modifiche a schema `.json` eventi o logica di sync**: incrementare obbligatoriamente `min_required_version` per bloccare le versioni obsolete dei colleghi prima che scrivano dati incompatibili.
- **Modifiche solo UI o puramente locali**: mantenere `min_required_version` invariata.

## 2. Migrazioni Incrementali Idempotenti
- Gestire ogni cambio di schema dati o nomi sale con una funzione di migrazione versionata eseguita automaticamente al primo avvio post-aggiornamento.
- Garantire **idempotenza** (rieseguibile senza effetti collaterali), preservare integralmente tutti i dati storici e verificare sempre l'esistenza fisica dei percorsi configurati prima di operare.

## 3. Zero Cancellazioni Silenziose su SharePoint
- Eventuali file o cartelle legacy rilevati nelle cartelle condivise SharePoint non vanno **mai** eliminati automaticamente.
- Proporre sempre all'utente lo spostamento guidato in `_archivio_obsoleti/` per preservare tracciabilità e possibilità di recupero.

## 4. Flusso Git e Rilascio Obbligatorio
- **Mappa rami GitHub (`.github/workflows/release.yml`)**:
  - `dev` (`origin/dev`) = **canale `beta`** (pre-release su GitHub; non esiste un ramo separato chiamato `beta`).
  - `main` (`origin/main`) = **canale `stable`** (produzione).
1. **Smoke test**: eseguire `python scripts/health_check.py` (`scripts/health_check`) con esito positivo.
2. **Pulizia repository**: verificare con `git status` l'assenza di dati utente, configurazioni locali, modelli `.onnx` o cache tracciati.
3. **Commit e Push su `dev` (canale `beta`)**: committare su `dev` ed eseguire `git push origin dev` per pubblicare/testare la beta.
4. **Allineamento `main` (canale `stable`)**: eseguire il merge su `main` **solo** dopo esplicita conferma dell'utente.
