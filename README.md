# PDF Suite Desktop

Applicazione locale del Comune di Salò per la divisione di documenti PDF amministrativi e avvisi pagoPA.

## Repository e distribuzione Windows

La repository usa il nome corretto `PDF-Suite-Desktop`. Per compilare l'eseguibile aggiornato, vai in **Actions → PDF Suite - EXE Windows portatile → Run workflow**. Il workflow e' manuale per evitare compilazioni sovrapposte. A fine compilazione, scarica l'archivio `PDF-Suite-Windows-Portable` dalla sezione **Artifacts** della run riuscita.

### Icona personalizzata (v0.5.1)

L'icona originale verde petrolio riprende l'interfaccia Floot. I sorgenti sono in `desktop/build/icon.svg` e `desktop/build/generate_icon.py`. Durante la build, il generatore crea `desktop/build/icon.ico` (16-256 px) e `icon.png`; Electron Builder incorpora il file ICO nell'EXE, e la finestra usa la stessa icona via `extraResources`. Per rigenerarla in locale: `pip install Pillow` e poi `python desktop/build/generate_icon.py`.

**Importante:** il flag `signAndEditExecutable` ora e' attivo per scrivere icona e metadati sull'EXE, mentre `signExecutable` e' disattivato (nessun certificato di firma incluso). Il file Windows resta non firmato.

### Struttura
- `modern-react/` — interfaccia React/TypeScript
- `desktop/` — wrapper Electron e configurazione dell'eseguibile Windows
- `server.py`, `engine/` — backend Python e riconoscimento locale dei documenti
- `engine/references/` — quattro modelli PDF vuoti necessari al riconoscimento
- `tests/` — test API e documento sintetico, senza dati personali
- `.github/workflows/main.yml` — compilazione Windows via GitHub Actions

La compilazione include un backend autonomo PyInstaller: l'utilizzatore non dovrebbe aver bisogno di installare Python o Node. Il risultato va comunque **collaudato su Windows** e autorizzato dall'IT del Comune, se richiesto. L'EXE non è firmato digitalmente.

### Riservatezza
La repository deve restare **privata**. Non caricare PDF compilati contenenti dati personali, codici fiscali, firme o contratti di terzi. I quattro modelli in `engine/references/` devono rimanere i soli riferimenti reali presenti nel repository; i documenti di prova in `tests/fixtures/` devono essere sintetici.

### Documenti firmati
L'estrazione di pagine PDF può invalidare firme digitali: conservare sempre il file originale e verificarne la validità prima dell'uso amministrativo.
