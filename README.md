# PDF Suite Desktop

Progetto **privato** dell'account GitHub Comune di Salò (`Comunesalo`).
Applicazione per divisione locale di PDF amministrativi e avvisi pagoPA.

## Stato
- Repository e workflow Windows predisposti.
- **Sorgenti e modelli PDF ancora da caricare:** il workflow non può generare l'EXE prima del caricamento del pacchetto applicativo.
- EXE non ancora compilato né testato su Windows.

## Caricamento del pacchetto
Caricare nella **radice** del repository il contenuto (non il file ZIP chiuso) del pacchetto `PDF_Suite_GitHub_Desktop_PRONTO_PER_REPOSITORY.zip` ottenuto in ChatGPT. Devono essere presenti `server.py`, `requirements.txt`, `engine/`, `modern-react/`, `desktop/` e `tests/` oltre alla cartella `.github/workflows/`. Usare solo i modelli vuoti e il PDF sintetico inclusi, **mai documenti comunali compilati**.

Si può effettuare il caricamento con Git/GitHub CLI autenticati come **Comunesalo**, o tramite l'interfaccia web GitHub (Add file → Upload files). Conservare il repository privato; verificare le licenze prima di una eventuale pubblicazione.

## Scaricare l'eseguibile
Dopo che tutti i sorgenti sono stati caricati, la build parte con il push su `main`. Vai in **Actions → Crea EXE Windows portatile → esecuzione riuscita → Artifacts → PDF-Suite-Windows-Portable**. Per pubblicare l'EXE in **Releases**, creare il tag `v0.5.0` dopo il primo collaudo.

L'EXE è previsto come portatile per Windows x64, senza installazione di Python o Node sul PC finale, ma non è firmato digitalmente: potrebbe richiedere il consenso dell'IT del Comune. Le firme digitali dei PDF originali non sono necessariamente preservate dopo la suddivisione.