# Skill: Release & Migration Protocol (`release_protocol`)

Standard obbligatorio per ogni commit, modifica a schemi dati/cartelle condivise e rilascio futuro.

## 1. Compatibilità Multi-Utente SharePoint (`min_required_version`)
- **Modifiche a schema `.json` eventi o logica di sync**: incrementare obbligatoriamente `min_required_version` in `version.json` (e allineare il fallback `DEFAULT_MIN_REQUIRED_VERSION` in `engine/startup_safety.py`) per bloccare le versioni obsolete dei colleghi prima che scrivano dati incompatibili.
- **Aggiunte puramente additive all'anagrafica sale (`spazi.json` / `DEFAULT_SPACES`, es. `Biblioteca Aula Corsi`)**: se non modificano lo schema dei file `evt_*.json` né eseguono migrazioni sullo storico eventi, restano retrocompatibili e **non** richiedono l'incremento di `min_required_version`.
- **Modifiche solo UI o puramente locali**: mantenere `min_required_version` invariata.

## 2. Migrazioni Incrementali Idempotenti
- Gestire ogni cambio di schema dati o nomi sale con una funzione di migrazione versionata eseguita automaticamente al primo avvio post-aggiornamento.
- Garantire **idempotenza** (rieseguibile senza effetti collaterali), preservare integralmente tutti i dati storici e verificare sempre l'esistenza fisica dei percorsi configurati prima di operare.

## 3. Zero Cancellazioni Silenziose su SharePoint
- Eventuali file o cartelle legacy rilevati nelle cartelle condivise SharePoint non vanno **mai** eliminati automaticamente.
- Proporre sempre all'utente lo spostamento guidato in `_archivio_obsoleti/` per preservare tracciabilità e possibilità di recupero.

## 4. Mappa File Versione e Stato `README.md`
*(Ispezionati in sola lettura; nel repository non esistono `pyproject.toml` né `tauri.conf.json`.)*
- **Fonti primarie CI (obbligatorie e sempre identiche, verificate da `.github/workflows/release.yml`)**:
  - `desktop/package.json` (`"version"`)
  - `modern-react/package.json` (`"version"`, letta anche da `modern-react/src/App.tsx` via `pkg.version`)
- **Policy compatibilità SharePoint**:
  - `version.json` (`"min_required_version"`, `"schema_version"`, `"reason"`, `"updated_at"`)
  - `engine/startup_safety.py` (`DEFAULT_MIN_REQUIRED_VERSION`, fallback da allineare quando cambia `version.json`)
- **Documentazione e note di rilascio**:
  - `CHANGELOG.md` (estratto automaticamente da `.github/workflows/release.yml` tramite intestazione `## [<versione>]`)
  - `README.md` (**stato attuale rilevato**: allineato a `v0.15.7` (stabile) / `v0.15.8-beta.2` (beta) con Funzione Manifestazioni, Statistiche calendario, persistenza `keep-alive` Funzioni, Dashboard Home, Calendario condiviso SharePoint A4 verticale, Edit PDF/AcroForm/PagoPA, OCR ibrido, disinstallazione sicura solo binari e backup automatico. Nota: `.github/workflows/release.yml` include `README.md` e `CHANGELOG.md` in `paths-ignore`, quindi la build parte solo quando cambia `version` nei `package.json`).
- **Fallback statici non primari**:
  - `installer.iss` (`#define MyAppVersion` / `#define AppChannel`, sovrascritti dalla CI con `/DMyAppVersion` e `/DAppChannel`)
  - `modern-react/src/App.tsx` (`FALLBACK_VERSION`, usato solo se `pkg.version` mancasse)

## 5. Aggiornamento Obbligatorio del `README.md`
- Prima di qualsiasi commit/rilascio, verificare e aggiornare `README.md` allineando il numero di versione, le nuove funzionalità introdotte, eventuali modifiche ai requisiti/configurazioni e le istruzioni d'uso, in modo che la documentazione su GitHub rifletta sempre lo stato reale dell'applicazione.

## 6. Anti-Skip Build (`.github/workflows/release.yml`) e Mappa Rami GitHub
- **Mappa rami GitHub**:
  - `dev` (`origin/dev`) = **canale `beta`** (pre-release su GitHub; non esiste un ramo separato chiamato `beta`).
  - `main` (`origin/main`) = **canale `stable`** (produzione).
- **Anti-Skip Build**: prima di qualsiasi commit/push, verificare sempre l'ultima release pubblicata su GitHub (`gh release list` o tag Git `git tag --sort=-v:refname`) e incrementare automaticamente il numero di versione nei file primari (`desktop/package.json` e `modern-react/package.json`): `X.Y.Z-beta.(N+1)` su `dev` e `X.Y.(Z+1)` senza suffisso `-beta` su `main`. Altrimenti GitHub Actions salterà la compilazione degli installer (e su `main` bloccherà qualsiasi versione con suffisso `-beta`).

## 7. Menu Interattivo Obbligatorio (`"committa"` / `"commit"` / `"aggiorna"` / `"aggiorna github"`)
Quando l'utente scrive `"committa"`, `"commit"`, `"aggiorna"` o `"aggiorna github"`, **fermarsi prima di eseguire qualsiasi comando Git** e **non limitarsi mai a stampare un elenco testuale in chat**. Porre obbligatoriamente la domanda *"Cosa vuoi fare?"* tramite il **selettore interattivo / opzioni cliccabili a scelta singola** (strumento `ask_question`, `is_multi_select: false`) presentando esattamente queste **4 opzioni**:
1. **Solo Beta**: aggiorna `README.md` (e `CHANGELOG.md`), committa su `dev` (canale `beta`), incrementa la versione beta (`desktop/package.json` e `modern-react/package.json`), pusha su `origin/dev` e verifica la build su GitHub Actions (diagnosticando/risolvendo eventuali errori).
2. **Allinea Main + Rilascia solo Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata), incrementa la versione stabile su `main`, committa e pusha `origin/main` (`stable`), monitora la build e riporta il working tree locale su `dev`.
3. **Allinea Main + Rilascia sia Beta che Stabile**: aggiorna `README.md` (e `CHANGELOG.md`), allinea il ramo locale `main` a `dev` (trattando `dev` come sorgente più avanzata, risolvendo eventuali divergenze a favore di `dev`), incrementa le rispettive versioni (`-beta.N` su `dev`, stabile su `main`), committa e pusha sia `origin/dev` (`beta`) sia `origin/main` (`stable`) e verifica le build su GitHub Actions.
4. **Altro**: permette all'utente di specificare un'istruzione personalizzata di commit/rilascio.

> **Nota operativa**: anche se lo strumento UI `ask_question` integra automaticamente una voce libera (*Other* / *Altro*), assicurarsi che tutte e 4 le scelte risultino selezionabili in modo interattivo senza ridursi mai a un semplice elenco testuale. In caso di scelta **4. Altro**, raccogliere ed eseguire le istruzioni personalizzate dell'utente rispettando sempre i vincoli di sicurezza (mai `--force`, nessuna modifica a `main` senza conferma esplicita).

Attendere sempre la scelta esplicita dell'utente prima di eseguire operazioni Git (e non toccare `main` senza conferma).

## 8. Controlli Pre e Post Rilascio Obbligatori (in tutti gli scenari applicabili, inclusi quelli personalizzati da "Altro")
- **Controlli Pre-Rilascio**:
  1. Verificare che `README.md` (e `CHANGELOG.md`) sia aggiornato alla nuova versione e alle ultime modifiche.
  2. Eseguire `python scripts/health_check.py` (o check statico equivalente) con esito `0`.
  3. Verificare con `git status` l'assenza di dati utente, configurazioni locali, modelli `.onnx` o cache tracciati.
  4. Non usare mai `--force` in nessun comando Git.
- **Controlli Post-Rilascio**:
  1. Dopo il push, monitorare l'esecuzione del workflow GitHub Actions fino al completamento (`gh run list` / `gh run watch`).
  2. Verificare che la nuova release con gli installer risulti pubblicata su GitHub (`gh release view`) e che i rami locali e remoti siano allineati.
  3. In caso di fallimento della build, leggere i log (`gh run view --log-failed`) e correggere subito.
