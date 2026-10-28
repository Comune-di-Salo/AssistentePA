# PDF Suite Desktop

Applicazione locale del Comune di Salò per la divisione di documenti PDF amministrativi e avvisi pagoPA.

## Repository e distribuzione Windows

**Attenzione:** la repository è stata inizialmente creata come `PDF-Suite-Desktop.` (punto finale). In Windows, il percorso di lavoro del runner diventa `D:\a\PDF-Suite-Desktop.\PDF-Suite-Desktop.`, che non è utilizzabile. Prima di eseguire la build, aprire **Settings → General → Repository name** e rinominare la repository in **`PDF-Suite-Desktop`** (senza punto finale).

Dopo la rinomina, aprire **Actions → Crea EXE Windows portatile → Run workflow**. I sorgenti sono adesso nella radice, come richiesto dal workflow.

Se la build termina con successo, in **Actions → run riuscita → Artifacts** scaricare `PDF-Suite-Windows-Portable` (ZIP contenente l'EXE portatile).

### Struttura
- `modern-react/` — interfaccia React/TypeScript
- `desktop/` — wrapper Electron e configurazione dell'eseguibile Windows
- `server.py`, `engine/` — backend Python e riconoscimento locale dei documenti
- `engine/references/` — quattro modelli PDF vuoti necessari al riconoscimento
- `tests/` — test API e documento sintetico, senza dati personali
- `.github/workflows/windows-portable.yml` — compilazione Windows via GitHub Actions

La compilazione include un backend autonomo PyInstaller: l'utilizzatore non dovrebbe aver bisogno di installare Python o Node. Il risultato va comunque **collaudato su Windows** e autorizzato dall'IT del Comune, se richiesto. L'EXE non è firmato digitalmente.

### Riservatezza
La repository deve restare **privata**. Non caricare PDF compilati contenenti dati personali, codici fiscali, firme o contratti di terzi. I quattro modelli in `engine/references/` devono rimanere i soli riferimenti reali presenti nel repository; i documenti di prova in `tests/fixtures/` devono essere sintetici.

### Documenti firmati
L'estrazione di pagine PDF può invalidare firme digitali: conservare sempre il file originale e verificarne la validità prima dell'uso amministrativo.
