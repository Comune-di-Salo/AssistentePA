# Changelog

Tutte le modifiche rilevanti di **PDF Suite Desktop** sono documentate in questo file.
Ad ogni nuova release su GitHub, il workflow `.github/workflows/release.yml` estrae automaticamente la sezione corrispondente alla versione in `desktop/package.json` per popolare le note di rilascio.

---

## [0.13.0] - 2026-12-09
### Allineamento Stabile: nuovo strumento integrato QR Code Generator
- **QR Code Generator nella sezione STRUMENTI**: promosso in versione Stabile il generatore locale di QR Code (da `qr_generator`) nella barra laterale (**STRUMENTI**) e nella Home, non associato ad alcun ruolo.
- **Funzionalità complete in locale**: generazione di QR Code ad alta correzione d'errore (**livello H**) da qualsiasi URL (con prefisso `https://` automatico), scelta del logo circolare centrale (**Nessun logo**, **Logo del Comune di Salò** precaricato oppure **Carica altro logo** `.png`/`.jpg`), regolazione dimensione QR (`300–1000 px`) e dimensione logo (`30–250 px`), rilevamento modifiche (*Riaggiorna anteprima*) e salvataggio diretto in PNG (`QR_<px>px.png`).

---

## [0.13.0-beta.1] - 2026-12-09
### Nuovo strumento integrato: QR Code Generator
- **QR Code Generator nella sezione STRUMENTI**: integrato il generatore di QR Code (da `qr_generator`) come strumento autonomo nella barra laterale (**STRUMENTI**) e nella Home, non associato a nessun ruolo.
- **Funzionalità complete in locale**: generazione di QR Code ad alta correzione d'errore (**livello H**) da qualsiasi URL (con prefisso `https://` automatico), scelta del logo circolare centrale (**Nessun logo**, **Logo del Comune di Salò** precaricato oppure **Carica altro logo** `.png`/`.jpg`), regolazione dimensione QR (`300–1000 px`) e dimensione logo (`30–250 px`), rilevamento modifiche (*Riaggiorna anteprima*) e salvataggio diretto in PNG (`QR_<px>px.png`).

---

## [0.12.0] - 2026-12-09
### Allineamento Stabile all'ultima Beta: Ruoli d'ufficio, Trasparenza PA, Rizzo PII e barra a 2 sezioni
- **Architettura a ruoli e barra laterale compatta a 2 sezioni (`RUOLI` / `STRUMENTI`)**: nuova navigazione laterale sempre visibile con la sezione **RUOLI** (**Trasparenza** attiva; **Affidamenti diretti < 5k**, **Gestione spazi**, **Gestione palestre** e **Manifestazioni** predisposti con banner esplicito **IN SVILUPPO · BLOCCATO** al posto degli strumenti associati) e la sezione **STRUMENTI** (`Converti in PDF/A`, `Oscura dati`, `Dividi moduli`, `Separa pagoPA`, `Dividi per pagine`).
- **Assistente Trasparenza PA integrato (`trasparenza-pa`)**:
  - Controlli locali immediati e gratuiti al caricamento del PDF (**verifica PDF/A** con conversione rapida in 1 clic e **verifica privacy Rizzo PII** con passaggio diretto in **Oscura dati**), senza chiamate AI automatiche.
  - Base normativa `normativa_trasparenza_pa.md` inclusa, consultabile, modificabile e ripristinabile dall'app.
  - **Analisi normativa AI su richiesta** (*Avvia analisi AI*) e **chat guidata** immediatamente disponibile sul documento caricato (con invio singolo del documento per sessione e chiave API Gemini salvata solo in locale nelle Impostazioni).
- **Suggerimenti automatici Rizzo PII + OCR locale in «Oscura dati»**: rete regex + checksum sempre attiva offline, supporto opzionale al modello neurale **Rizzo PII ONNX** e all'**OCR locale** (PaddleOCR ONNX), barra filtri per tag, preset *Solo privacy PA* e controllo visivo/manuale di ogni riquadro sull'anteprima PDF.
- **Auto-update Windows più affidabile**: chiusura pulita del backend e dei processi Electron 64-bit (`Get-CimInstance Win32_Process`), pulizia completa di `_internal\web` ed `engine` tramite `[InstallDelete]` e avanzamento visibile `/SILENT` con lancio diretto dell'installer.

---

## [0.12.0-beta.8] - 2026-12-09
### Banner «In sviluppo · Bloccato» nei ruoli senza funzioni specifiche
- **Ruoli in sviluppo bloccati**: nei ruoli **Affidamenti diretti < 5k**, **Gestione spazi**, **Gestione palestre** e **Manifestazioni** (tutti i ruoli tranne **Trasparenza**) è stata rimossa la griglia degli strumenti associati e sostituita con un banner esplicito **IN SVILUPPO · BLOCCATO** che informa che le funzioni specifiche del ruolo sono ancora in fase di realizzazione.
- **Coerenza in Home e barra laterale**: le schede dei ruoli in sviluppo in Home e le relative voci nella sezione **RUOLI** mostrano l'indicatore di blocco (`In sviluppo · Bloccato`), mentre gli strumenti PDF generali restano sempre accessibili dalla sezione **STRUMENTI** e dalla Home.

---

## [0.12.0-beta.7] - 2026-12-08
### Barra laterale a 2 sezioni (Ruoli / Strumenti) e nuovi ruoli d'ufficio
- **Barra laterale riorganizzata in 2 blocchi distinti**: rimosse le vecchie sotto-sezioni (*Converti e proteggi* / *Dividi documenti*) e il pulsante ridondante *Tutti i ruoli*. Ora la barra presenta esclusivamente il badge **Funzione attiva** (quando sei in un ruolo) e due riquadri ben separati graficamente: **RUOLI** e **STRUMENTI**.
- **Nuovi ruoli d'ufficio**: aggiunti **Gestione spazi**, **Gestione palestre** e **Manifestazioni** accanto a **Trasparenza** e **Affidamenti diretti < 5k**, pronti con gli strumenti PDF e predisposti per i futuri flussi dedicati.

---

## [0.12.0-beta.6] - 2026-12-08
### Analisi AI Trasparenza su richiesta, chat immediata e invio singolo del documento
- **Zero chiamate AI automatiche**: al caricamento di un PDF in **Trasparenza** (o al salvataggio della chiave API) partono solo i controlli locali gratuiti (PDF/A + Rizzo PII). L'analisi normativa AI si avvia solo premendo manualmente **Avvia analisi AI**.
- **Chat subito pronta sul documento**: è possibile fare domande o usare i suggerimenti rapidi a destra immediatamente sul PDF caricato, anche senza aver avviato prima l'analisi normativa.
- **Invio singolo del documento per sessione**: l'estrazione PDF viene messa in cache locale per hash del file, i PDF multimodali vengono caricati una sola volta tramite Files API (riutilizzando il riferimento nei turni successivi) e nella cronologia chat il documento è allegato una sola volta nel turno iniziale.

---

## [0.12.0-beta.5] - 2026-12-08
### Fix lancio diretto installer `/SILENT` nell'auto-update
- Rimosso il wrapper intermedio PowerShell in `desktop/updater.cjs` che impediva l'avvio della finestra Inno Setup `/SILENT` all'uscita di Electron; ripristinato il lancio diretto con `detached: true` e `windowsHide: false`, mantenendo la chiusura sicura dei processi 64-bit (`Get-CimInstance Win32_Process`) e `[InstallDelete]` in `installer.iss`.

---

## [0.12.0-beta.4] - 2026-12-08
### Ottimizzazione layout Home e barra laterale sinistra
- **Barra laterale compatta e sempre visibile**: ridotte altezze, spaziature e testata (`.rail` sticky a `calc(100vh - 60px)` con media query dedicata per schermi compatti) così tutte le voci — fino a **Come funziona** e **Impostazioni** — restano visibili nella loro interezza senza dover scrollare.
- **Home senza hero ingombrante**: rimosso il grande riquadro illustrativo in testa alla schermata iniziale; le schede dei ruoli (**Trasparenza** e **Affidamenti diretti < 5k**) e la ricerca compatta compaiono subito in alto.

---

## [0.12.0-beta.3] - 2026-12-08
### Fix definitivo errore "Access is denied (code 5)" su `PDF Suite.exe` in auto-update
- **Chiusura processi 64-bit dall'installer Inno Setup 32-bit**: `PrepareToInstall` in `installer.iss` usa ora `Get-CimInstance Win32_Process` in un ciclo di verifica (fino a 0 processi residui) invece di `Get-Process`, superando il blocco WOW64 32-bit→64-bit che impediva di terminare tutti i sottoprocessi Electron (`PDF Suite.exe`) e causava il rollback dell'aggiornamento con codice 5.

---

## [0.12.0-beta.2] - 2026-12-08
### Fix critico aggiornamento automatico Windows e installazione pulita
- **Chiusura affidabile dei processi prima dell'aggiornamento**: `main.cjs` attende ora la chiusura completa del backend `pdfsuite-backend.exe` (`taskkill /F /T`) prima di lanciare l'installer con un ritardo di sicurezza di 2 secondi, e `installer.iss` (`PrepareToInstall`) termina eventuali processi residui **solo nella cartella del canale in aggiornamento** (senza toccare l'altro canale Stabile/Beta aperto in parallelo).
- **Rimozione rollback silenziosi e pulizia frontend**: aggiunto `[InstallDelete]` in `installer.iss` per rimuovere sempre i vecchi bundle in `_internal\web` e `_internal\engine` prima di scrivere la nuova versione, evitando installazioni ibride con UI vecchia.
- **Avanzamento visibile durante l'auto-update**: sostituito `/VERYSILENT` con `/SILENT` (sempre automatico senza clic, ma con barra di avanzamento Inno Setup visibile fino al riavvio automatico dell'app) e salvataggio del log diagnostico in `%TEMP%\pdfsuite-update.log`.

---

## [0.12.0-beta.1] - 2026-12-08
### Architettura a ruoli d'ufficio, Assistente Trasparenza PA e Rizzo PII integrato
- **Ruoli d'ufficio in Home**: nuova schermata iniziale organizzata per funzioni operative (**Trasparenza** e **Affidamenti diretti < 5k**), ciascuna con la barra strumenti PDF completa sempre accessibile a sinistra (`Converti in PDF/A`, `Oscura dati`, `Dividi moduli`, `Separa pagoPA`, `Dividi per pagine`).
- **Assistente Trasparenza PA integrato (`trasparenza-pa`)**:
  - Base normativa `normativa_trasparenza_pa.md` inclusa, consultabile e personalizzabile localmente dall'app.
  - Analisi tecnica immediata in locale al caricamento del PDF: **verifica formato PDF/A** (con conversione rapida in 1 clic) e **verifica necessità di anonimizzazione** tramite motore Rizzo PII (con passaggio diretto a **Oscura dati** con i suggerimenti già posizionati).
  - Analisi normativa strutturata AI e **chat guidata** multi-turno sull'atto (configurabile con chiave API Gemini salvata solo in locale nelle Impostazioni).
- **Area Affidamenti diretti < 5k**: spazio dedicato con promemoria operativo e accesso rapido a tutti gli strumenti PDF nella barra laterale.
- **Suggerimenti automatici Rizzo PII + controllo visivo manuale in «Oscura dati»**:
  - Rete regex + checksum di `rizzo-pii` sempre attiva offline (CF anche omocodico, IBAN compatto/a gruppi, P.IVA, Email/PEC, Telefono, Carta di credito, Targhe, Catasto, Protocolli, Importi, Date, URL, IP).
  - Supporto integrato al modello neurale **Rizzo PII ONNX** (CPU senza PyTorch) e all'**OCR locale** (PaddleOCR PP-OCRv6 + PP-DocLayout ONNX), scaricabili opzionalmente con un clic da Hugging Face.
  - Revisione visiva interattiva direttamente sull'anteprima PDF: filtri per categoria di tag, preset «Solo privacy PA», clic su `×`/`+` o modalità «Clicca tag on/off» per escludere/riattivare singoli oscuramenti, oltre al disegno/spostamento/ridimensionamento manuale dei riquadri.

---

## [0.11.1-beta.1] - 2026-12-07
### Prima Pre-release del canale Beta (`PDF Suite Beta`)
- Allineata funzionalmente alla stabile `v0.11.0`, pronta come base per lo sviluppo delle nuove funzionalità Beta (tra cui la futura integrazione AI di anonimizzazione).
- Installabile e utilizzabile in parallelo a `PDF Suite` Stabile con icona arancione dedicata (`icon_beta.ico`), badge **BETA** esplicito e aggiornamenti automatici dedicati alle Pre-release.

---

## [0.11.0] - 2026-12-07
### Prima release con installer unico Windows, aggiornamenti automatici e doppio canale
- **Installer Windows unico (Inno Setup)**: un solo eseguibile (`pdf_suite_setup_v0.11.0.exe` su canale Stabile, `pdf_suite_setup_beta_v<versione>.exe` su canale Beta) installabile per-utente senza permessi di amministratore, con avvio rapido, scorciatoia Start/Desktop e disinstallazione pulita.
- **Aggiornamenti automatici da GitHub Releases**: controllo automatico all'avvio e manuale da **Impostazioni**, con download guidato e aggiornamento silenzioso in-place all'aggiornamento della repository.
- **Doppio canale Stabile (`main`) e Beta (`dev`)**: `PDF Suite` (verde petrolio) e `PDF Suite Beta` (arancione, con badge **BETA** esplicito) sono installabili e utilizzabili in parallelo sullo stesso PC con canali di aggiornamento separati.
- **Workflow CI unificato**: rimossi i workflow duplicati in favore di `.github/workflows/release.yml` con protezione tra `main` (Stabile) e `dev` (Beta) e pubblicazione automatica su GitHub Releases.

---

## [0.10.3] - 2026-12-06
- Risolto errore `ascii codec can't encode character` nella conversione PDF/A con percorsi Windows contenenti lettere accentate (es. `Salò`).

## [0.10.2] - 2026-12-06
- Clic sulle miniature cambia solo pagina senza aprire automaticamente l'editor ingrandito.

## [0.10.1] - 2026-12-06
- Anteprima completa in modalità Adatta pagina, navigazione mano ed editor ingrandito ad alta definizione.

## [0.10.0] - 2026-12-06
- Editor visivo di oscuramento con miniature laterali, trascinamento/ridimensionamento riquadri, cronologia Annulla/Ripristina e finestra di verifica prima del download.
