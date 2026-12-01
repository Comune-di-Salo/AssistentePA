# PDF Suite Desktop

Applicazione locale per il Comune di Salò. Comprende la divisione dei documenti amministrativi e degli avvisi pagoPA, l'oscuramento definitivo delle informazioni sensibili e la conversione PDF/A-2b per archiviazione.

## Correzione v0.10.3 — PDF/A e percorsi Windows con accenti

Risolto l'errore `ascii codec can't encode character` che poteva comparire durante la conversione PDF/A, specialmente se la cartella dell'app, il nome utente Windows o il percorso del profilo colore contenevano lettere accentate (per esempio **Salò**).

Il motore Ghostscript usa ora una cartella temporanea privata con nomi relativi ASCII (`srgb.icc`, `input.pdf`, `pdfa_profile.ps`), anziché incorporare percorsi Unicode in un file PostScript scritto in ASCII. Il cambiamento si applica sia a **Converti PDF/A** sia a **Oscura dati + Converti anche in PDF/A-2b**. I file originali rimangono invariati e nessun dato viene inviato online.

È stato aggiunto un test di regressione con cartelle, profilo ICC, file sorgente e cartella temporanea contenenti caratteri accentati. Per aggiornare il programma Windows, ricompilare l'EXE da GitHub Actions e scaricare il nuovo Artifact.

## Correzione v0.10.2 — miniature senza ingrandimento automatico

Un clic su una miniatura **cambia soltanto pagina**, senza attivare la vista ingrandita. Per aprire l'editor grande premi **Apri editor grande** oppure fai doppio clic sulla pagina principale. La navigazione normale e le aree oscurate già selezionate restano disponibili. Il nuovo EXE va ricompilato da GitHub Actions.

## Novità v0.10.1 — anteprima completa e editor ingrandito

- L'anteprima si apre in modalità **Adatta pagina**: la pagina PDF completa entra nello spazio disponibile, senza tagliare il fondo. Il pulsante **Larghezza** adatta alla larghezza e permette di scorrere verticalmente.
- Quando la pagina è ingrandita, usa la **rotellina del mouse** per scorrere. Attiva **Sposta pagina** e trascina il documento per spostarti anche orizzontalmente; torna a **Seleziona area** per disegnare, spostare o ridimensionare gli oscuramenti.
- Cliccando una **miniatura**, facendo **doppio clic sulla pagina** oppure premendo **Apri editor grande** si apre una vista ampia a tutta finestra, nella quale puoi effettuare tutte le modifiche. Il tasto Esc o **Chiudi vista grande** riporta alla schermata normale.
- L'editor ingrandito carica immagini più definite (`/api/page/N?hd=1`, fino a 1800 px di larghezza). Le miniature continuano a essere leggere. Le coordinate degli oscuramenti sono indipendenti dallo zoom e i PDF originali restano invariati.

L'oscuramento rimane una rimozione permanente del contenuto, non una semplice copertura nera. Prima di condividere un documento esportato è sempre necessario verificarne il risultato. La versione Windows richiede una nuova compilazione da GitHub Actions.

## Novità v0.10.0 — editor visivo di oscuramento (Fase 1)

Lo strumento **Oscura dati** ora dispone di un'interfaccia di revisione più comoda:

1. Carica un PDF e scegli la pagina dalle **miniature laterali**. Il motore locale restituisce immagini piccole (`/api/page/N?thumb=1`) per non caricare inutilmente le anteprime a piena risoluzione.
2. Trascina il puntatore sulla pagina per creare il riquadro nero. Per correggerlo, **trascina il riquadro** oppure **ridimensionalo dagli angoli**. Le coordinate restano proporzionali alla pagina anche quando cambi lo zoom.
3. Usa **Annulla / Ripristina** (anche Ctrl+Z e Ctrl+Y), oppure rimuovi un oscuramento dall'elenco. Le miniature segnalano le pagine sulle quali sono presenti aree selezionate. Lo zoom può andare dal 50% al 300%.
4. Premi **Verifica e scarica PDF**: una finestra mostra il numero di aree e pagine interessate e permette di tornare su ciascuna pagina. Per esportare devi confermare esplicitamente di aver controllato gli oscuramenti. Puoi continuare a scegliere l'esportazione in PDF/A-2b.

Come nella versione precedente, **i riquadri vengono trasformati in vere cancellazioni del contenuto**, non in semplici coperture nere. Il PDF originale rimane invariato. Il trascinamento usa un livello HTML leggero e aggiorna solo il riquadro temporaneo, senza `setPointerCapture` o re-render React continui, per evitare la vecchia schermata bianca.

L'oscuramento resta **manuale**: il rilevamento automatico dei dati personali e l'OCR assistito appartengono a una fase successiva. Ricontrollare sempre il PDF esportato prima della distribuzione, in particolare se sono presenti dati sensibili o firme digitali.

Per ottenere l'aggiornamento su Windows, ricompilare l'EXE da GitHub Actions e scaricare il nuovo Artifact.

## Novità v0.9.0 — interfaccia semplificata

La schermata iniziale adotta una **griglia unica degli strumenti**, ispirata alla semplicità dei flussi di iLovePDF e PDF24: le cinque funzioni disponibili sono riconoscibili subito, con una descrizione breve e una casella di ricerca. La navigazione laterale usa nomi completi quando c'è spazio e si compatta su schermi più piccoli.

- **Divisione e riconoscimento**: selezionando il PDF, l'analisi parte **automaticamente**. Si passa direttamente al controllo dei risultati, senza dover premere un secondo pulsante. In caso di errore si può riprovare l'analisi dalla schermata di caricamento.
- **Revisione**: l'anteprima del PDF ha più spazio orizzontale rispetto all'elenco. Ogni documento occupa una scheda compatta con nome, pagine e stato; il comando **Modifica nome e pagine** espande i campi solo quando servono. La barra superiore ha un pulsante chiaro **Scarica ZIP**.
- **Conversione PDF/A**: elenco dei file semplificato, pulsanti **Aggiungi PDF** e **Svuota**, riepilogo del file che verrà scaricato e un pulsante principale per avviare la conversione. Le note tecniche aggiuntive restano accessibili in **Informazioni sulla conversione**.
- **Oscuramento**: anteprima più ampia, istruzioni iniziali in tre passaggi e pulsante **Scarica PDF oscurato** ben visibile.

Tutte le funzionalità restano locali e i documenti originali non vengono modificati. La conversione PDF/A continua a richiedere una verifica indipendente per la piena conformità ISO. Per usare la nuova interfaccia su Windows occorre ricompilare l'EXE con GitHub Actions.

## Novità v0.8.0 — conversione PDF/A di più documenti

Nello strumento **Converti in PDF/A** ora puoi selezionare più file PDF contemporaneamente con il pulsante **Seleziona uno o più PDF**, oppure trascinarli nell'area di caricamento. La lista consente di aggiungere altri documenti, rimuoverne alcuni e controllare lo stato di ciascuna conversione.

- **Un solo PDF:** viene scaricato direttamente il relativo file `*_PDF-A-2b.pdf`.
- **Più PDF:** i documenti vengono elaborati **in sequenza** dal motore locale e scaricati in un unico `PDF_Suite_PDF-A-2b.zip`, ciascuno come PDF/A-2b separato. Se un file fallisce, l'operazione continua sugli altri e l'interfaccia ne mostra l'errore.
- Limiti: **80 MB per documento**, fino a **30 PDF** e **500 MB complessivi** per selezione. Nessuna elaborazione sul cloud; gli originali restano invariati.

Il motore di conversione e la verifica preliminare restano invariati: la conformità ISO integrale va sempre verificata esternamente con veraPDF. La conversione può invalidare firme digitali. L'oscuramento manuale continua a funzionare su un PDF alla volta.

Per ottenere la nuova funzione in Windows è necessario eseguire nuovamente il workflow GitHub Actions e scaricare il nuovo EXE (le versioni già scaricate non si aggiornano automaticamente).

## Correzione v0.7.1 — schermata bianca durante l'oscuramento

La selezione dei rettangoli è stata riscritta con un livello HTML leggero e senza `setPointerCapture` su SVG. Durante il movimento del puntatore viene aggiornato soltanto il riquadro temporaneo: React non deve ridisegnare l'intero strumento a ogni movimento. Un componente di recupero segnala eventuali errori di rendering, evitando la sola finestra bianca.

Entrambi i workflow Windows eseguono anche `npm run test:ui`, un test di interazione che simula il trascinamento e controlla che i riquadri e il contenuto rimangano visibili. Per ricevere la correzione è indispensabile **ricompilare e scaricare l'EXE v0.7.1**: il file v0.7.0 già scaricato non si aggiorna da solo.

## Novità v0.7.0 — Oscuramento e PDF/A

La Home e la barra laterale contengono due nuovi strumenti:

1. **Oscura dati:** carica un PDF, passa in rassegna tutte le pagine e disegna rettangoli sulle informazioni da eliminare (luogo/data di nascita, codice fiscale, firma ecc.). È possibile annullare le selezioni prima di esportare. Il motore locale PyMuPDF applica vere redazioni: rimuove testo, pixel interessati e grafica delle aree segnate; elimina anche metadati, allegati, azioni JavaScript e testo nascosto. Salva un **nuovo PDF**, senza modificare l'originale. La funzione è manuale anche sui PDF scansionati: non riconosce automaticamente tutti i dati personali.
2. **Converti PDF/A:** trasforma localmente un PDF in **PDF/A-2b**, con Ghostscript e profilo colore sRGB incorporato. Non cambia intenzionalmente la dimensione fisica della pagina (es. A4). Il programma controlla la dichiarazione XMP PDF/A e la presenza dell'OutputIntent, **ma non certifica la conformità integrale alla norma ISO**. Per validarla, usare un controllo indipendente con [veraPDF](https://verapdf.org/).

Nello strumento Oscura puoi attivare **«Converti anche in PDF/A-2b»**, così ottieni direttamente il documento oscurato in formato di archiviazione.

**Attenzione:** l'oscuramento è irreversibile nel file esportato. Verificare l'anteprima di tutte le pagine e ricontrollare il PDF scaricato prima di condividerlo. Alterazioni e conversioni possono rendere non valide le firme digitali. Conservare l'originale. La conversione può fallire su PDF con elementi incompatibili con PDF/A-2b; in tal caso viene mostrato un errore e l'originale non viene alterato.

### Componenti offline e licenze

La build GitHub Actions include Ghostscript e il relativo profilo colore nel pacchetto Windows: non serve una connessione Internet per lavorare con i PDF. **Ghostscript è distribuito con licenza GNU AGPLv3** e anche PyMuPDF ha condizioni AGPL/commerciali: prima di distribuire il pacchetto fuori dall'ambiente autorizzato occorre verificare con l'IT/ufficio competente gli obblighi di licenza e di disponibilità del codice sorgente. Vedi [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Test locali: `python tests/test_document_tools.py`; con `python server.py` avviato su 127.0.0.1:8765, eseguire `python tests/test_api_tools.py`. Per i test PDF/A occorre Ghostscript disponibile nel PATH e un profilo sRGB installato.

## Repository e distribuzione Windows

La repository usa il nome corretto `PDF-Suite-Desktop`. Per compilare l'eseguibile aggiornato, vai in **Actions → PDF Suite - EXE Windows portatile → Run workflow**. Il workflow e' manuale per evitare compilazioni sovrapposte. A fine compilazione, scarica l'archivio `PDF-Suite-Windows-Portable` dalla sezione **Artifacts** della run riuscita.

### Versione v0.6.0: nome libero e avvio più rapido

Il workflow manuale in Actions ora ha il campo `app_name`: scrivi un nome come `Archivio PDF Salò`, senza caratteri vietati nei percorsi Windows. Il nome scelto compare nel file EXE e nella finestra.

Scarica gli artifact dalla run:
- **PDF-Suite-Windows-Portable**: un unico file EXE, comodo ma con estrazione all'avvio.
- **PDF-Suite-Windows-Fast**: ZIP da estrarre una volta sola. Per avviarlo esegui il file EXE nella cartella estratta; **non spostarlo separatamente**, perché ha bisogno delle altre cartelle accanto.

Il backend PyInstaller ora usa `--onedir` per evitare estrazioni ripetute. Una schermata di avvio appare mentre parte il motore. Non è possibile garantire tempi identici su tutti i PC, specialmente con antivirus aziendali.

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

