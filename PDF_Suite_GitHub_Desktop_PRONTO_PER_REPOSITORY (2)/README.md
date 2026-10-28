# PDF Suite Desktop · Windows x64

Applicazione locale per suddividere PDF amministrativi e avvisi pagoPA. Frontend React 19 + TypeScript (stile Floot), motore Python con PyMuPDF/OpenCV, finestra desktop Electron.

> **Versione di prova**: prima dell'uso sui PC del Comune sono necessari collaudo Windows, autorizzazione IT e verifica delle licenze software. I documenti reali non devono essere inseriti nel repository.

## Scaricare l'EXE Windows

Quando la repository sarà pubblicata e la compilazione GitHub Actions sarà **completata con successo**:

- **Actions → Crea EXE Windows portatile → ultima esecuzione riuscita → Artifacts → `PDF-Suite-Windows-Portable`**. Scarica lo ZIP e all'interno trovi `PDF-Suite-0.5.0-Windows-Portable.exe`.
- **Releases**: dopo aver pubblicato il tag `v0.5.0` con `CREA_RELEASE.ps1`, il workflow aggiunge automaticamente lo stesso EXE alla release, se la compilazione riesce.

Non serve installare Python o Node sul computer che **esegue** il programma. Il primo avvio può essere più lento perché il pacchetto portatile estrae i componenti. L'eseguibile **non è firmato digitalmente**: Windows SmartScreen o l'IT potrebbero bloccarlo. Non aggirare blocchi o policy aziendali.

## Creare la repository privata

Il collegamento GitHub disponibile in ChatGPT non dispone della creazione di nuove repository e non mostra attualmente repository scrivibili. Per la prima pubblicazione puoi:

1. Estrarre lo ZIP di questo progetto in una cartella dedicata.
2. Installare **Git for Windows** e **GitHub CLI** sul PC personale o di sviluppo autorizzato.
3. Eseguire `gh auth login` e autenticarti come `emadista04`.
4. Aprire PowerShell nella cartella ed eseguire `./PUBBLICA_GITHUB.ps1` (senza disabilitare policy di sicurezza: in caso di blocco usa i comandi Git manuali riportati sotto).
5. Aprire `https://github.com/emadista04/PDF-Suite-Desktop/actions` per seguire la compilazione. Se il workflow è bloccato, in **Settings → Actions** abilita i workflow per questa repository.

Alternativa senza script, dopo aver creato una repository **privata e vuota** su `https://github.com/new` con nome `PDF-Suite-Desktop` (non selezionare README o .gitignore perché sono già presenti):

```sh
git init -b main
git add -A
git commit -m "Prima versione PDF Suite Desktop"
git remote add origin https://github.com/emadista04/PDF-Suite-Desktop.git
git push -u origin main
```

La prima build viene avviata con il push su `main`; il tag release si può pubblicare solo dopo aver verificato il primo risultato.

## Architettura e compilazione

| Percorso | Contenuto |
|---|---|
| `modern-react/` | Interfaccia React + TypeScript + Vite; il sorgente prioritario |
| `server.py` | API HTTP su `127.0.0.1`, accessibile solo localmente |
| `engine/` | Riconoscitori moduli e pagoPA; quattro modelli **vuoti** |
| `desktop/main.cjs` | Avvia il backend Windows da Electron, finestra sicura e porta locale |
| `.github/workflows/windows-portable.yml` | Compila frontend, backend ed EXE portatile su Windows |
| `tests/test_api.py` e `tests/fixtures/` | Test API e PDF di esempio sintetico (nessun dato reale), eseguiti in CI |

Il workflow usa Node 22 e Python 3.11 su Windows, installa le dipendenze, genera la build React, la incorpora nel backend PyInstaller e produce un portatile Electron con `electron-builder`. Dopo il push compare un **artifact Actions**; dopo un tag `v*` compare anche un asset in **Releases**.

### Sviluppo locale

Con Python 3.11+ e Node 22+, nella radice:

```sh
python -m pip install -r requirements.txt
python server.py
```

In un secondo terminale:

```sh
cd modern-react
npm install
npm run dev
```

L'interfaccia Vite gira su `http://127.0.0.1:5173`, l'API su `http://127.0.0.1:8765`.

### Privacy e sicurezza

- Nessun dato reale è incluso. I modelli nella cartella `engine/references/` sono **vuoti**, e `tests/fixtures/` contiene soltanto un PDF sintetico per i test. Gli altri PDF sono esclusi da Git tramite `.gitignore`.
- Il processo Python usa una cartella temporanea locale per il PDF caricato, rimossa alla chiusura ordinaria.
- La build Electron imposta `nodeIntegration: false`, `contextIsolation: true`, `sandbox: true`, una porta HTTP casuale e un token segreto casuale su tutte le richieste locali. Non viene abilitata la navigazione a siti esterni.
- I PDF firmati digitalmente **possono perdere validità della firma** dopo la divisione: conservare gli originali.
- La verifica del CF controlla soltanto alcune lettere del codice; **non certifica l'identità**.
- La distribuzione di PyMuPDF richiede una verifica della compatibilità con la sua licenza AGPL/commerciale e degli obblighi applicabili. Verificare anche le licenze dei modelli e delle dipendenze prima di rendere pubblica la repository.
- Un EXE non firmato, anche se portatile, può richiedere autorizzazione IT sui dispositivi comunali.

## Stato di verifica

Il codice sorgente del motore Python e la logica di riconoscimento sono stati provati sui file campione nelle sessioni precedenti. Il pacchetto Electron / EXE Windows **deve ancora essere compilato e testato in GitHub Actions**: non è corretto considerarlo pronto fino alla prima build verde e al test manuale su Windows.
