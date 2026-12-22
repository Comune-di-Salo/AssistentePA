# Assistente PA

Applicazione desktop per il Comune di Salò *(già PDF Suite Desktop)* dedicata ai flussi documentali d'ufficio: **Dashboard Home** personalizzabile con notifiche live, **Calendario condiviso SharePoint** (layout A4 verticale, import/export multi-formato, filtri personalizzati, report sale, modale *Scarica calendario* e backup automatico), funzioni **Trasparenza PA** e **Manifestazioni** (con avvisi condivisi, Calendario e Statistiche in `keep-alive`, mentre **Affidamenti diretti < 5k**, **Gestione spazi** e **Gestione palestre** restano predisposti in sviluppo e attualmente bloccati), **Edit PDF** (Unisci/Dividi/Scrivi, **AcroForm** e separazione **pagoPA**), **OCR ibrido** locale + AI, oscuramento definitivo con suggerimenti automatici **Rizzo PII**, conversione **PDF/A-2b** e **QR Code Generator**.

## Installazione (Windows)
1. Apri la pagina [Ultima versione stabile su GitHub Releases](https://github.com/Comune-di-Salo/AssistentePA/releases/latest) *(link diretto all'ultima versione stabile pubblicata: `v0.15.15`)*.
2. Scarica l'installer Windows più recente (es. `assistente_pa_setup_v0.15.15.exe`).
3. Avvia il file di setup e segui la procedura guidata:
   - Di default l'installazione avviene **per singolo utente** (senza richiedere privilegi di amministratore), così da consentire gli aggiornamenti automatici senza blocchi UAC.
   - Durante il setup è comunque possibile scegliere l'installazione per tutti gli utenti del PC e selezionare i collegamenti nel menu Start e sul Desktop.
4. Avvia **Assistente PA** dal menu Start (o dal collegamento sul Desktop, se selezionato).

- **Ultima versione Beta (test):** [Assistente PA Beta `v0.15.15-beta.1`](https://github.com/Comune-di-Salo/AssistentePA/releases/tag/v0.15.15-beta.1) *(si installa affiancata alla versione stabile come `Assistente PA Beta`, con icona arancione con stretta di mano e badge BETA; include le novità Beta successive alla stabile `v0.15.15`)*.
- **Tutte le release (stabili e beta):** [Elenco completo di tutte le GitHub Releases](https://github.com/Comune-di-Salo/AssistentePA/releases).

## Aggiornamenti Automatici
- Ad ogni avvio dell'applicazione installata su Windows, viene effettuato un controllo in background sulle [GitHub Releases](https://github.com/Comune-di-Salo/AssistentePA/releases/latest) senza rallentare l'apertura della finestra e senza mai inviare alcun documento o dato personale.
- Se viene rilevata una versione più recente sul proprio canale (`Stabile` o `Beta`), compare un avviso che chiede conferma; è sempre possibile controllare e forzare l'aggiornamento anche da **Impostazioni → Controlla aggiornamenti**.
- Alla conferma, l'app scarica il nuovo installer mostrando la barra di avanzamento, esegue l'aggiornamento in modalità silenziosa tramite Inno Setup e riavvia automaticamente la nuova versione.
- In assenza di connessione internet (o se la versione è già aggiornata), il controllo viene saltato silenziosamente e l'app funziona normalmente offline.

### Pubblicare una nuova versione e test Beta (Manutentori)
Il repository include un workflow GitHub Actions (`.github/workflows/release.yml`) con **due canali separati** (e compilazione attiva **solo quando cambia `version`** in `desktop/package.json` e `modern-react/package.json`, non per modifiche a README o CHANGELOG):
- **Canale Beta / Test (branch `dev`):** imposta una versione con suffisso `-beta.X` (es. `0.14.0-beta.1`) e fai push su `dev`. GitHub Actions pubblica una **Pre-release** con `assistente_pa_setup_beta_v0.14.0-beta.1.exe` che installa **`Assistente PA Beta`** in affiancamento alla versione stabile, senza inviare nulla agli utenti finali del canale stabile.
- **Canale Stabile / Produzione (branch `main`):** dopo aver testato la beta, fai merge di `dev` su `main`, imposta la versione stabile (es. `0.14.0`) e fai push su `main`. GitHub Actions pubblica la **Release ufficiale** (`assistente_pa_setup_v0.14.0.exe`) e tutti gli utenti installati ricevono l'aggiornamento al successivo avvio.

## Novità v0.15.15 (Stabile) e v0.15.15-beta.1 (Beta) — Export on-demand, verifica post-scrittura e aggiornamento obbligatorio una tantum

La versione **Stabile (`main`, `v0.15.15`)** e la **Beta (`dev`, `v0.15.15-beta.1`)** sono allineate e introducono:

- **Export Calendario on-demand (`Scarica calendario`)**: eliminata la rigenerazione e scrittura automatica di file `.xlsx`, `.docx` e `.pdf` su SharePoint/OneDrive; il catalogo è costruito in memoria dal DB JSON e i file sono generati al momento del download nella sola cartella locale scelta dall'utente.
- **Verifica post-scrittura (`verify-after-write`)**: controllo integrità (JSON valido, campi chiave, SHA-256) dopo ogni salvataggio di `evt_*.json`, con errori diagnostici chiari, bozza preservata e pulsanti *Riprova salvataggio* / *Copia dettaglio tecnico*.
- **Aggiornamento obbligatorio una tantum**: soglia `REQUIRED_UPDATE_BELOW_VERSION` con modale bloccante non chiudibile (`Aggiorna ora e riavvia`) per le sole versioni precedenti alla nuova logica on-demand, polling ogni 20 minuti, controllo al ritorno in focus e salvaguardia offline (gli aggiornamenti futuri restano opzionali).

## Novità v0.15.14 (Stabile) e v0.15.14-beta.3 (Beta) — Nuovi spazi Biblioteca e selezione multipla spazi

La versione **Stabile (`main`, `v0.15.14`)** e la **Beta (`dev`, `v0.15.14-beta.3`)** sono allineate e introducono:

- **4 nuovi spazi Biblioteca (`OFFICIAL_ROOMS` / `DEFAULT_SPACES`)**: aggiunti `Biblioteca Esterno`, `Biblioteca Aula Studio`, `Biblioteca Corridoio Primo Piano` e `Biblioteca Stanza 26` con inclusione automatica in selettori, importatori (fuzzy Levenshtein + AI `match_room_name`), filtri rapidi, filtri personalizzati, statistiche e report Biblioteca.
- **Selezione multipla incrementale degli spazi per singolo evento**: nuovo dropdown con ricerca interna e chip rimovibili (`×`), controllo conflitti per ciascuno spazio selezionato, piena retrocompatibilità con gli `evt_*.json` storici e aggiornamento di card calendario, filtri, alert ed export (PDF/DOCX/XLSX/XML/CSV/ICS).

## Novità v0.15.12 (Stabile) e v0.15.12-beta.1 (Beta) — Zero upload PDF all'avvio e sulla Dashboard

La versione **Stabile (`main`, `v0.15.12`)** e la **Beta (`dev`, `v0.15.12-beta.1`)** sono allineate ed eliminano ogni rigenerazione/upload automatico dei PDF del Calendario su OneDrive all'avvio dell'app e al caricamento della Dashboard:

- **Avvio backend e Dashboard in sola lettura sugli export**: `sync_calendar_on_startup()` e `GET /api/calendar/state` (eseguito anche dalla Dashboard durante *"Caricamento avvisi dal calendario…"*) non rigenerano né riscrivono più `Calendario_Eventi_uso_interno.pdf`, `Calendario_Eventi_pubblico.pdf`, `Calendario_Eventi_ANC.pdf`, `.docx`, `.xlsx`, report sale o file `evt_*.json`.
- **Rigenerazione solo su azione esplicita**: gli export SharePoint vengono rigenerati esclusivamente quando l'utente crea, modifica, sposta, importa, ripristina o elimina eventi (o spazi), oppure tramite i pulsanti dedicati **Aggiorna i file SharePoint** e **Aggiorna / Rileggi da SharePoint**.

## Novità v0.15.10-beta.1 (Beta) — Calendario SharePoint in sola lettura all'avvio (zero upload OneDrive)

La **Beta (`dev`, `v0.15.10-beta.1`)** elimina gli upload superflui su OneDrive all'avvio dell'applicazione:

- **Caricamento Dashboard e avvio in stretta sola lettura**: rimossa ogni riscrittura o copia automatica dei file `evt_*.json` durante l'avvio del server e l'apertura della Dashboard (normalizzazione sale legacy e fallback autore gestiti esclusivamente in memoria).
- **Scrittura `evt_*.json` solo su reale modifica**: salvataggio, spostamento data e marcatura ANC scrivono il file evento su SharePoint solo quando i dati sono effettivamente cambiati, preservando contenuto e `mtime`.

## Novità v0.15.8-beta.4 (Beta) — Reset scroll, header unificato `Termina e esci` e alert Manifestazioni

La **Beta (`dev`, `v0.15.8-beta.4`)** consolida la `v0.15.8-beta.3` con miglioramenti di navigazione e UX delle Funzioni:

- **Reset scroll automatico**: ad ogni cambio di Funzione, Strumento standalone o sotto-schermata interna lo scroll viene riportato automaticamente in cima.
- **Header azioni unificato (`← Torna a [Funzione]` + `Termina e esci`)**: tutte le Funzioni e i loro sotto-strumenti espongono in alto a destra nella stessa posizione `Termina e esci` (con conferma rapida solo se ci sono dati/task attivi, interruzione dei task e reset completo alla schermata iniziale della Funzione) e `← Torna a [Funzione]` nei sotto-strumenti mantenendo il `keep-alive`.
- **Alert Manifestazioni senza doppioni**: eliminata la duplicazione degli alert del Calendario nella prima sezione di *Manifestazioni*, mantenendo il primo riquadro come placeholder disattivato per i futuri alert su scadenze, adempimenti SIAE, atti e verifiche autorizzative.

## Novità v0.15.8-beta.3 (Beta) — Coerenza grafica modali e design system redesign-ready

La **Beta (`dev`, `v0.15.8-beta.3`)** consolida la `v0.15.8-beta.2` con miglioramenti di interfaccia e governance grafica:

- **Modale "Nuovo filtro rapido personalizzato" uniformata a "Scarica calendario"**: finestra a sfondo bianco pieno sopra overlay scuro, header fisso (etichetta `FILTRI LOCALI`, titolo, sottotitolo e pulsante `✕`), corpo scorrevole con sezioni ben separate e footer fisso con `Annulla` a sinistra e `Salva filtro` a destra; nessun testo trasparente o sovrapposto alla pagina sottostante. Il salvataggio locale dei filtri resta invariato.
- **Regola permanente di coerenza grafica e predisposizione al redesign (`REGOLA 8`)**: riuso obbligatorio di token, classi e componenti condivisi, modali e banner uniformi, export A4 verticale centralizzati e divieto di valori grafici hardcoded nei componenti, allineata tra `AGENTS.md` e `.antigravityrules`.

## Novità v0.15.8-beta.2 (Beta) — Stabilità finestra Electron e protocollo rilasci interattivo

La **Beta (`dev`, `v0.15.8-beta.2`)** consolida la `v0.15.8-beta.1` con miglioramenti di stabilità desktop e governance:

- **Stabilità ciclo di vita finestra Electron (`desktop/main.cjs`)**: gestione sicura della finestra attiva e del timer di controllo aggiornamenti (`getActiveWindow`, `clearUpdateCheckTimer`) con guardie anti-crash `Object has been destroyed` in chiusura, riavvio, aggiornamento silenzioso e finestre di dialogo di sistema.
- **Governance rilasci aggiornata**: menu interattivo a 4 opzioni su `"committa"` / `"commit"` / `"aggiorna"` / `"aggiorna github"` allineato tra `AGENTS.md`, `.antigravityrules` e skill `release-protocol`.

## Novità v0.15.8-beta.1 (Beta) — Funzione Manifestazioni, Statistiche calendario, persistenza keep-alive Funzioni, layout A4 verticale e filtri personalizzati

La nuova **Beta (`dev`, `v0.15.8-beta.1`)** introduce importanti novità operative rispetto alla stabile `v0.15.7`:

- **Funzione Manifestazioni attiva e persistenza `keep-alive` delle Funzioni**: sbloccata la Funzione **Manifestazioni** con avvisi condivisi, **Calendario** e **Statistiche** in `keep-alive` interno (`ManifestazioniWorkspace`); introdotto `RoleKeepAliveHost` per mantenere montate le Funzioni al cambio scheda con indicatore discreto di attività in sidebar e slot documento isolati lato backend così da usare gli strumenti PDF standalone senza sovrascrivere il documento aperto in **Trasparenza**.
- **Statistiche Calendario in sola lettura e report personalizzati**: nuovo modulo **Statistiche** in **Manifestazioni** (strettamente in sola lettura sul DB SharePoint) con KPI, grafici e generazione report personalizzati in **PDF A4 verticale**, **DOCX** e **XLSX**.
- **Calendario condiviso SharePoint (layout A4 verticale, filtri personalizzati e UX export)**: motore grafico unificato A4 verticale per tutti gli export DOCX/PDF e i report sale (con importatore PDF retrocompatibile), filtri rapidi personalizzati con export mirato, aggiunta della 23ª sala ufficiale **Biblioteca Aula Corsi** e banner post-export con apertura diretta di file e cartella.
- **Architettura e test**: aggiunta `REGOLA 7` (persistenza `keep-alive` Funzioni) con manuale `docs/skills/architecture.md` ed estese le suite di test Python e Vitest.

## Novità v0.15.7 (Stabile) e v0.15.7-beta.1 (Beta) — Regole operative native e skill di workspace

La versione **Stabile (`main`, `v0.15.7`)** è ora completamente allineata alla **Beta (`dev`, `v0.15.7-beta.1`)**:

- **Workspace rule `always-on` (`AGENTS.md`) e skill native Antigravity (`.agents/skills/*/SKILL.md`)**: registrate come configurazione nativa del repository le regole operative permanenti (`REGOLA 0`–`REGOLA 6`, con menu interattivo obbligatorio a 3 opzioni su `"committa"` / `"aggiorna"`) e le 4 skill di dominio (`release-protocol`, `calendar-sync`, `pdf-engine`, `ai-orchestrator`) collegate ai manuali in `docs/skills/` e alla mappa progetto `PROJECT_MAP.md`.

## Novità v0.15.6 (Stabile) e v0.15.6-beta.1 (Beta) — Modale Scarica calendario (scroll e accordion), Calendario condiviso SharePoint, Dashboard Home, Edit PDF, OCR ibrido e disinstallazione sicura

La versione **Stabile (`main`, `v0.15.6`)** è ora completamente allineata alla **Beta (`dev`, `v0.15.6-beta.1`)**:

- **Modale *Scarica calendario* migliorata (v0.15.6)**: layout flex a 3 zone con header e footer sempre fissi, corpo centrale con scorrimento verticale fluido (senza troncamenti `overflow: hidden`), gruppi **accordion cliccabili** con chevron (`▼` / `▶`) e apertura di default della sezione principale *Calendario generale (finestra 6 mesi)*, checkbox per singolo file o per intero gruppo e salvataggio diretto in cartella locale (Electron) o archivio ZIP senza apertura automatica dei file.
- **Calendario condiviso SharePoint**: header riordinato con impostazioni e sincronizzazione raccolte in **Impostazioni**, vista *Elenco* prefiltrata da oggi senza auto-scroll, filtri rapidi per gruppo sale (*Centro Sociale*, *Biblioteca*, *Sala Provveditori*), cartelle secondarie dedicate, controllo di sicurezza percorsi all'avvio e **backup automatico** all'avvio/chiusura con retention a 30 giorni.
- **Dashboard Home con notifiche live reali**: avvisi reali dal Calendario in Home (eventi da confermare, note ANC, sovrapposizioni sale e dati mancanti) filtrati sui soli eventi odierni e futuri, senza testi segnaposto nelle aree ancora in sviluppo.
- **Edit PDF, OCR ibrido e feedback salvataggio unificato**: interfaccia **Edit PDF** ristrutturata (*Unisci*, *Dividi*, *Scrivi* con editor a schermo intero, moduli **AcroForm** e split **pagoPA**), strumento **OCR ibrido** con esportazione PDF ricercabile, DOCX, TXT e Markdown, e banner/notifiche unificati sul percorso di salvataggio in tutti gli strumenti.
- **Auto-updater Windows e disinstallazione sicura solo binari**: aggiornamento silenzioso rapido senza blocco `DeleteFile failed; code 5` e disinstallazione limitata alle sole sottocartelle binarie note di `{app}`, preservando sempre `%APPDATA%` (chiavi API, prompt `.md` personalizzati e modelli scaricati).

## Novità v0.14.2 (Stabile) e v0.14.2-beta.1 (Beta) — Disinstallazione completa (chiavi API, impostazioni e modelli AI/OCR)

La versione **Stabile (`main`, `v0.14.2`)** è ora completamente allineata alla **Beta (`dev`, `v0.14.2-beta.1`)**:

- **Pulizia completa alla disinstallazione dell'app**: disinstallando **Assistente PA** (o **Assistente PA Beta**), il disinstallatore chiude eventuali processi residui del canale scelto e rimuove sia la cartella del programma sia la cartella dati utente `%APPDATA%\Assistente PA` (`%APPDATA%\Assistente PA Beta`), eliminando quindi anche chiavi API salvate (`config.json`), prompt `.md` personalizzati, cache e modelli AI/OCR scaricati (senza toccare l'altro canale né i PDF dell'utente).

## Novità v0.14.1 (Stabile) e v0.14.1-beta.1 (Beta) — Download/disinstallazione modelli AI & OCR, chiavi API multi-provider, stato AI live e modalità offline

La versione **Stabile (`main`, `v0.14.1`)** è ora completamente allineata alla **Beta (`dev`, `v0.14.1-beta.1`)**:

- **Gestione completa modelli Rizzo PII & OCR**: pulsante `Downloading X%` durante lo scaricamento con barra, fasi dettagliate e conferma finale **OK**; una volta installati, entrambi i modelli restano visibili in **Impostazioni** con badge **Installato**, link **Vedi repo** e pulsante **Disinstalla**.
- **Chiavi API multi-provider con fallback automatico**: supporto a più chiavi API anche di provider differenti con riconoscimento automatico del provider dalla chiave (`Chiave API <Provider> (configurata: ...)`), ordine di fallback automatico dal primo inserito ai successivi e modifica manuale.
- **Stato AI trasparente ed errori discorsivi**: nei ruoli viene mostrato quale AI, quale modello e quale fase è in esecuzione; se tutti i fallback falliscono, la chat spiega in modo chiaro e discorsivo il perché.
- **Modalità offline sicura**: in assenza di connessione internet, le funzioni online (chat/analisi AI, download modelli, aggiornamenti) vengono bloccate con alert dedicati, lasciando pienamente operativi tutti gli strumenti locali.

## Novità v0.14.0 (Stabile) e v0.14.0-beta.1 (Beta) — Nuovo nome «Assistente PA», nuove icone e migrazione automatica

La versione **Stabile (`main`, `v0.14.0`)** è ora completamente allineata alla **Beta (`dev`, `v0.14.0-beta.1`)**:

- **Nuovo nome «Assistente PA»** (`Assistente PA Beta` su canale Beta) e nuova repository GitHub `Comune-di-Salo/AssistentePA` con redirect automatico dal vecchio indirizzo.
- **Nuove icone con stretta di mano**: verde petrolio per la versione **Stabile**, arancione per la versione **Beta**, con `AppUserModelID` ed eseguibili distinti (`Assistente PA.exe` / `Assistente PA Beta.exe`) per poter fissare entrambe sulla taskbar Windows 11.
- **Sostituzione pulita senza doppia app**: durante l'aggiornamento da `PDF Suite` / `PDF Suite Beta`, l'installer rimuove automaticamente la vecchia installazione dello stesso canale e migra al primo avvio configurazione Gemini, prompt `.md` personalizzati e modelli Rizzo PII/OCR in `%APPDATA%\Assistente PA` (`Assistente PA Beta`).

## Novità v0.13.0 (Stabile) e v0.13.0-beta.1 (Beta) — Strumento QR Code Generator integrato

La versione **Stabile (`main`, `v0.13.0`)** è ora completamente allineata alla **Beta (`dev`, `v0.13.0-beta.1`)**:

- **QR Code Generator nella sezione STRUMENTI** *(non associato a nessun ruolo)*: integrato direttamente in PDF Suite il generatore di QR Code locale ad alta correzione d'errore (**livello H**) con inserimento opzionale del **Logo del Comune di Salò** precaricato oppure di un logo `.png`/`.jpg` personalizzato ritagliato in forma circolare, regolazione delle dimensioni del QR (`300–1000 px`) e del logo (`30–250 px`), avviso di riaggiornamento anteprima al cambio parametri ed esportazione diretta in `.png`.

## Novità v0.12.0 (Stabile) e v0.12.0-beta.8 (Beta) — Ruoli d'ufficio, banner ruoli in sviluppo, barra a 2 sezioni, Trasparenza PA e Rizzo PII

La versione **Stabile (`main`, `v0.12.0`)** è ora completamente allineata all'ultima **Beta (`dev`, `v0.12.0-beta.8`)**:

- **Nuova architettura per ruoli dell'ufficio e barra laterale a 2 sezioni**: la schermata iniziale e la sezione **RUOLI** della barra laterale offrono il ruolo attivo **Trasparenza** accanto ai ruoli predisposti **Affidamenti diretti < 5k**, **Gestione spazi**, **Gestione palestre** e **Manifestazioni**. Per tutti i ruoli su cui le funzioni specifiche non sono ancora implementate (tutti tranne **Trasparenza**), al posto degli strumenti associati compare un **banner «IN SVILUPPO · BLOCCATO»**. Gli strumenti PDF generali (`Converti in PDF/A`, `Oscura dati`, `Dividi moduli`, `Separa pagoPA`, `Dividi per pagine`) restano sempre disponibili nella sezione **STRUMENTI** della barra laterale e nella Home.
- **Assistente Trasparenza PA integrato (`trasparenza-pa`)**:
  - Caricando un documento PDF, il sistema esegue subito in locale la **verifica del formato PDF/A** (con conversione rapida in PDF/A-2b in un clic) e la **verifica privacy/anonimizzazione con Rizzo PII** (con apertura diretta in **Oscura dati** dei riquadri suggeriti), senza chiamate AI automatiche.
  - Include la base normativa `engine/prompts/normativa_trasparenza_pa.md` (consultabile, modificabile e ripristinabile dall'interfaccia), l'**analisi normativa AI manuale su richiesta** (*Avvia analisi AI*) e una **chat AI guidata** subito utilizzabile sul documento caricato (con invio singolo del documento per sessione).
  - Per abilitare l'analisi normativa AI e la chat basta inserire la propria chiave API Gemini in **Impostazioni** (o nel pannello Trasparenza): la chiave resta salvata solo in locale sul PC (`%APPDATA%\PDF Suite\config.json` per la stabile, `%APPDATA%\PDF Suite Beta\config.json` per la beta), mai nella repository.
- **Suggerimenti automatici `rizzo-pii` + OCR locale + modifica visiva manuale in «Oscura dati»**:
  - Rete **regex + checksum** sempre attiva offline (CF anche omocodico, IBAN compatto/a gruppi, P.IVA, Email/PEC, Telefono, Carta di credito, Targhe, Catasto, Documenti d'identità, Protocolli/DOCID, Importi, Date, URL, IP).
  - Supporto opzionale al modello neurale **Rizzo PII 0.3B (ONNX CPU, senza PyTorch)** e al motore **OCR locale (PaddleOCR PP-OCRv6 + PP-DocLayout ONNX)** per PDF scansionati, scaricabili con un clic da **Oscura dati → Modelli AI / OCR** o da **Impostazioni**.
  - Revisione visiva interattiva sull'anteprima PDF: barra filtri per tag, preset **Solo privacy PA**, clic sui badge `×`/`+` o modalità **Clicca tag on/off** per escludere/riattivare singoli oscuramenti, oltre al disegno, spostamento e ridimensionamento manuale dei riquadri.
- **Auto-update Windows affidabile**: chiusura pulita del backend e dei processi Electron 64-bit da Inno Setup (`Get-CimInstance Win32_Process`), pulizia automatica di `_internal\web` ed `engine` prima dell'installazione e avanzamento visibile `/SILENT` con lancio diretto dell'installer.

## Novità v0.11.0 — Installer unico Windows, aggiornamenti automatici e doppio canale Stabile / Beta

- **Unico installer Windows (`.exe`)**: GitHub Actions (`.github/workflows/release.yml`) compila e pubblica automaticamente un solo eseguibile di installazione Inno Setup (`pdf_suite_setup_v<versione>.exe` sul canale Stabile, `pdf_suite_setup_beta_v<versione>.exe` sul canale Beta). L'installazione è **per-utente** (non richiede permessi di amministratore), aggiunge il collegamento nel menu Start (e facoltativamente sul Desktop) e avvia l'app senza estrazioni temporanee.
- **Aggiornamenti automatici da GitHub Releases**: ad ogni avvio dell'app installata (o manualmente da **Impostazioni → Controlla aggiornamenti**), Electron interroga GitHub Releases sul canale corrispondente (`Stabile` / `Beta`), scarica il nuovo installer e aggiorna l'applicazione in modalità silenziosa riavviandola automaticamente. Nessun documento o dato personale lascia mai il PC.
- **Doppio branch `main` (Stabile) e `dev` (Beta)**:
  - `main`: versioni stabili senza suffisso (es. `0.11.0`) → `PDF Suite`, icona verde petrolio, Release ufficiale.
  - `dev`: versioni pre-release con suffisso `-beta.X` (es. `0.11.1-beta.1`) → `PDF Suite Beta`, icona arancione, badge **BETA** ovunque, `Pre-release` su GitHub.
  - Le due versioni hanno cartella, `AppId`, profilo utente e aggiornamenti separati: possono essere **installate e tenute aperte contemporaneamente** sullo stesso PC.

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

## Repository, build e distribuzione Windows

La repository pubblica è `Comune-di-Salo/AssistentePA`. Il workflow `.github/workflows/release.yml` compila automaticamente l'unico installer Windows e pubblica la relativa **GitHub Release** quando viene incrementata la versione in `desktop/package.json` e `modern-react/package.json` e pushato il commit:
- su **`main`** (versioni stabili, es. `0.11.0`): pubblica la Release stabile (blocca per sicurezza eventuali versioni `-beta`).
- su **`dev`** (versioni beta, es. `0.11.1-beta.1`): pubblica una `Pre-release` per il canale Beta (salta la build se la versione non è `-beta`).

### Riservatezza dei documenti
La repository è **pubblica**: non caricare mai PDF compilati contenenti dati personali, codici fiscali, firme o contratti di terzi. I quattro modelli in `engine/references/` devono rimanere vuoti e privi di compilazioni; i documenti di prova in `tests/fixtures/` devono essere sintetici.

### Documenti firmati
L'estrazione di pagine PDF può invalidare firme digitali: conservare sempre il file originale e verificarne la validità prima dell'uso amministrativo.

