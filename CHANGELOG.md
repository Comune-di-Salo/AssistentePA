# Changelog

Tutte le modifiche rilevanti di **Assistente PA** *(già PDF Suite Desktop)* sono documentate in questo file.
Ad ogni nuova release su GitHub, il workflow `.github/workflows/release.yml` estrae automaticamente la sezione corrispondente alla versione in `desktop/package.json` per popolare le note di rilascio.

---

## [0.15.15-beta.1] - 2026-12-22
### Export calendario on-demand, verifica post-scrittura e aggiornamento obbligatorio una tantum
- **Export Calendario on-demand (`engine/calendar_tools.py`, `server.py`, `modern-react/src/CalendarDownloadModal.tsx`, `modern-react/src/CalendarTool.tsx`, `docs/skills/calendar_sync.md`)**: eliminata la scrittura automatica di file `.xlsx`, `.docx` e `.pdf` su SharePoint/OneDrive durante avvio, caricamento Dashboard, refresh e salvataggio/modifica/cancellazione eventi. Il catalogo del modale *Scarica calendario* è generato dal DB JSON in memoria e i file richiesti sono prodotti al momento del download nella sola cartella locale scelta dall'utente.
- **Verifica post-scrittura e diagnosi errori (`engine/calendar_tools.py`, `modern-react/src/CalendarTool.tsx`)**: introdotta verifica `_verify_event_file_written()` (esistenza, leggibilità, JSON valido, campi chiave e SHA-256) dopo ogni scrittura di `evt_*.json`, con errori `CalendarSaveError` chiari in italiano, bozza preservata e pulsanti *Riprova salvataggio* e *Copia dettaglio tecnico*.
- **Aggiornamento obbligatorio una tantum (`desktop/updater.cjs`, `desktop/main.cjs`, `modern-react/src/StartupSafetyModals.tsx`, `modern-react/src/App.tsx`, `modern-react/src/workspace.css`)**: introdotta la soglia esplicita `REQUIRED_UPDATE_BELOW_VERSION = '0.15.14-beta.1'` (`isUpdateMandatory`) e il modale bloccante `MandatoryUpdateModal` non chiudibile (`×`, `Esc` o click esterno) che impedisce l'ingresso nella Dashboard quando la versione installata è inferiore alla soglia ed è disponibile una nuova release sul proprio canale. Aggiunto polling in background ogni 20 minuti, ricontrollo al ritorno in focus e salvaguardia offline (nessun blocco in caso di errore rete/timeout). Gli aggiornamenti successivi restano normali/opzionali.
- **Test (`modern-react/tests/app-experience.test.tsx`)**: aggiunto test UI per `MandatoryUpdateModal`, blocco Dashboard, tasto `Escape`, barra di avanzamento e sblocco su aggiornamento opzionale.

---

## [0.15.14-beta.3] - 2026-12-21
### Nuovi spazi Biblioteca e selezione multipla incrementale degli spazi
- **Anagrafica ufficiale (27 sale)**: aggiunti `Biblioteca Esterno`, `Biblioteca Aula Studio`, `Biblioteca Corridoio Primo Piano` e `Biblioteca Stanza 26` in `OFFICIAL_ROOMS` (`engine/core/schemas.py`) e `DEFAULT_SPACES` (`engine/calendar_tools.py`), con migrazione automatica di `spazi.json`, pattern importer (`engine/calendar_importers.py`), fuzzy matching Levenshtein, fallback AI `match_room_name`, filtri rapidi e report Biblioteca (`engine/calendar_space_reports.py`).
- **Selezione multipla incrementale in UI (`modern-react/src/CalendarTool.tsx`, `workspace.css`)**: nuovo selettore `MultiSpaceCombobox` con ricerca rapida interna, aggiunta incrementale, chip rimovibili con `×` e contatore; aggiornati card/viste, filtri per sala, filtri personalizzati, alert (`calendarAlerts.ts`) e statistiche (`calendarStats.ts`).
- **Retrocompatibilità rigorosa `evt_*.json` ed export**: helper centralizzati `get_event_spaces()` / `getEventRooms()` che leggono sia `space` singolo sia `spaces: string[]` (senza riscrivere gli `evt_*.json` storici e omettendo `spaces` per eventi a spazio singolo). Controllo conflitti `detect_conflicts()` su ciascuno spazio selezionato e supporto multi-spazio in tutti gli export (PDF/DOCX/XLSX A4 verticale, XML/CSV/JSON/ICS, report sale e statistiche).
- **Compatibilità SharePoint (`version.json`, `engine/startup_safety.py`)**: `min_required_version` aggiornata a `0.15.14-beta.1`.

---

## [0.15.13-beta.1] - 2026-12-21
### Lock per singolo evento, presenza operatore in tempo reale e controllo conflitti
- **Lock collaborativo su SharePoint (`engine/calendar_tools.py`, `server.py`)**: introdotti i file di lock temporanei `_dati_calendario/locks/<event_id>.lock.json` con TTL di 60 secondi e heartbeat automatico ogni 18 secondi (`GET /api/calendar/locks`, `POST /api/calendar/locks/acquire`, `POST /api/calendar/locks/release`).
- **Presenza operatore e sola lettura nella UI (`modern-react/src/CalendarTool.tsx`, `types.ts`, `workspace.css`)**: polling ogni 6 secondi sullo stato dei lock con badge uniforme `🔒 In modifica: Nome Cognome` in tutte le viste (Tabella/Prossimi 30 giorni, Prolungati, Mese, Elenco). Se un collega sta modificando l'evento, la modale si apre in sola lettura (campi e pulsanti *Salva*/*Elimina* disabilitati, banner con orario di inizio) e si riabilita automaticamente ricaricando i dati aggiornati al rilascio del lock.
- **Protezione anti-sovrascrittura (`save_event()`, `move_event()`, `delete_event()`, `mark_anc_notified()`)**: controllo del lock attivo e verifica di concorrenza ottimistica (`expectedUpdatedAt` vs `updatedAt` su disco) con errore `409 Conflict` esplicito che indica l'autore della modifica recente e invita a chiudere e attendere l'aggiornamento.
- **Compatibilità SharePoint (`version.json`, `engine/startup_safety.py`)**: `min_required_version` aggiornata a `0.15.13-beta.1`.
- **Test (`tests/test_calendar_tools.py`)**: aggiunto `test_event_locks_and_optimistic_concurrency`.

---

## [0.15.12-beta.1] - 2026-12-21
### Zero rigenerazione/upload PDF Calendario all'avvio e sulla Dashboard
- **Sola lettura sugli export all'avvio e su `GET /api/calendar/state` (`engine/calendar_tools.py`, `docs/skills/calendar_sync.md`)**: rimossa la chiamata a `sync_if_needed()` / `publish_exports()` e `ensure_data_structure()` da `sync_calendar_on_startup()` e dal percorso di default (`allow_auto_sync=False`) di `get_calendar_state()`, eliminando la rigenerazione e il ricaricamento OneDrive di `Calendario_Eventi_uso_interno.pdf`, `Calendario_Eventi_pubblico.pdf`, `Calendario_Eventi_ANC.pdf`, `.docx`, `.xlsx` e report sale all'avvio dell'app e durante *"Caricamento avvisi dal calendario…"* sulla Dashboard (senza toccare i file `evt_*.json`).
- **Riallineamento esplicito preservato (`engine/calendar_tools.py`)**: il pulsante manuale **Aggiorna / Rileggi da SharePoint** (`POST /api/calendar/refresh` → `refresh_calendar_from_sharepoint()`) continua a invocare `get_calendar_state(allow_auto_sync=True)` per forzare l'eventuale riallineamento con SharePoint; tutte le scritture/eliminazioni/importazioni eventi e il pulsante esplicito di export continuano a rigenerare i file.
- **Test (`tests/test_startup_safety.py`, `tests/test_calendar_tools.py`)**: aggiunto il test di regressione `test_startup_and_dashboard_state_never_rewrite_export_pdfs` e aggiornati i test di `external_changes`, `daily_rollover` e anti-manomissione secondaria.

---

## [0.15.11-beta.1] - 2026-12-19
### Protocollo rilasci snellito (menu a 3 opzioni e stop polling CI)
- **Skill e regole di rilascio (`docs/skills/release_protocol.md`, `.agents/skills/release-protocol/SKILL.md`, `.antigravityrules`, `AGENTS.md`)**: rimossa la 4ª voce manuale *"Altro"* dal selettore interattivo di `committa` (già integrata come *Other* da `ask_question`) ed eliminato il polling automatico post-push su GitHub Actions a favore dell'invio immediato del link diretto al workflow.

---

## [0.15.10-beta.1] - 2026-12-19
### Calendario SharePoint in sola lettura all'avvio e zero riscritture `evt_*.json`
- **Avvio e caricamento Dashboard in stretta sola lettura (`engine/startup_safety.py`, `engine/calendar_tools.py`, `server.py`)**: rimossa la riscrittura automatica su disco dei file `evt_*.json` in `migrate_events_if_needed()` (la normalizzazione delle sale legacy e del fallback `"Autore non registrato"` resta esclusivamente in memoria in `normalize_event()`), disattivato il backup automatico su SharePoint all'avvio in `sync_calendar_on_startup()` (che copiava tutti gli `evt_*.json` in `_backup_eventi/<timestamp>/eventi/` provocando continui upload su OneDrive) e impostato `run_migration=False` in `get_calendar_state()` e `/api/startup/safety`.
- **Scrittura `evt_*.json` solo su reale modifica utente (`engine/calendar_tools.py`)**: `save_event()`, `mark_anc_notified()` e `move_event()` saltano la scrittura su disco se i campi dell'evento non sono cambiati; `_atomic_write_json()` evita la riscrittura e preserva `mtime` quando i byte coincidono.
- **Test (`tests/test_startup_safety.py`, `tests/test_calendar_tools.py`)**: aggiornate le verifiche di sola lettura e preservazione `mtime_ns` / contenuto dei file `evt_*.json` all'avvio e al caricamento.

---

## [0.15.8-beta.4] - 2026-12-17
### Reset scroll, header unificato "Termina e esci" e de-duplicazione alert Manifestazioni
- **Reset scroll automatico al cambio vista (`RoleKeepAliveHost.tsx`, `App.tsx`, `TrasparenzaWorkspace.tsx`, `ManifestazioniWorkspace.tsx`)**: introdotto `scrollToTop()` invocato automaticamente a ogni apertura o cambio di Funzione, Strumento standalone o sotto-schermata interna.
- **Header azioni unificato e ciclo di vita `Termina e esci` (`RoleKeepAliveHost.tsx`, `App.tsx`, `TrasparenzaWorkspace.tsx`, `ManifestazioniWorkspace.tsx`, `AffidamentiWorkspace.tsx`, `PDFTools.tsx`, `CalendarTool.tsx`, `CalendarStatsTool.tsx`)**: sostituita l'etichetta ambigua `Cambia funzione` con `Termina e esci` nella stessa posizione in alto a destra su tutte le Funzioni e i relativi sotto-strumenti (affiancato a `← Torna a [Funzione]` nei sotto-strumenti, mantenendo il `keep-alive`); introdotta la modale di conferma rapida `FunctionTerminateModal` (solo in presenza di dati/task attivi) con interruzione delle richieste tramite `AbortController` e reset completo della sessione verso la schermata iniziale della Funzione.
- **De-duplicazione alert in `Manifestazioni` (`ManifestazioniWorkspace.tsx`, `workspace.css`)**: rimosso il duplicato `CalendarDashboardAlertCards` mantenendo il primo riquadro come placeholder visivamente disattivato (`.manifAlertsPlaceholder`) dedicato ai futuri alert su scadenze, adempimenti SIAE, adozione atti e verifiche autorizzative, lasciando invariato il blocco `CalendarInteractiveAlerts`.
- **Governance (`.antigravityrules`)**: aggiornata `REGOLA 7` con i vincoli permanenti su reset scroll e header azioni (`← Torna a [Funzione]` + `Termina e esci`).

---

## [0.15.8-beta.3] - 2026-12-17
### Coerenza grafica modali Calendario e regola design system redesign-ready
- **Modale filtri rapidi personalizzati allineata a "Scarica calendario" (`CalendarCustomFilterModal.tsx`, `workspace.css`)**: struttura `.dialog.calModal.calCustomModal` con header fisso `.calCustomHeader` (`.eyebrow` `FILTRI LOCALI`, titolo `h2`, sottotitolo `.calDownloadDesc`, `.squareBtn` `✕`), corpo scorrevole `.calCustomBody` e footer fisso `.dialogActions.calModalActions.calDownloadFooter` (`.btn.light` Annulla / `.btn.primary` Salva filtro); regole CSS di contenitore, header e corpo condivise con `.calDownloadModal` (sfondo `var(--paper)`), senza modifiche alla logica di salvataggio locale né ai filtri sui file `evt_*.json`.
- **Governance grafica (`AGENTS.md`, `.antigravityrules`)**: `REGOLA 8` estesa a *Coerenza Grafica, Design System e Predisposizione al Redesign* (riuso obbligatorio di token `:root` e classi condivise, modali/banner uniformi, stati input coerenti, layout pulito, export PDF/DOCX A4 verticale centralizzati, zero valori grafici hardcoded nei componenti, token semantici, primitivi centralizzati, niente `!important`), con testo identico nei due file.
- **Test UI (`calendar-custom-filters.test.tsx`)**: nuovo test di struttura della modale filtri personalizzati (classi dialog, header, corpo scorrevole, footer e chiusura).

---
## [0.15.8-beta.2] - 2026-12-17
### Stabilità finestra Electron (anti-crash in chiusura/aggiornamento) e protocollo rilasci interattivo
- **Hardening ciclo di vita finestra Electron (`desktop/main.cjs`)**: introdotti `getActiveWindow()` e `clearUpdateCheckTimer()`, verifiche `!isDestroyed()` su `BrowserWindow` e `webContents` in `publishUpdateState`, `checkUpdates`, `launch`, `second-instance`, `before-quit`, `installAvailableUpdate` e nei dialoghi IPC (`showMessageBox`, `showOpenDialog`, `showSaveDialog`), con pulizia `win = null` sull'evento `closed` e soppressione di `showErrorBox` durante lo shutdown per prevenire errori `Object has been destroyed`.
- **Protocollo rilasci interattivo a 4 opzioni (`AGENTS.md`, `.antigravityrules`, `.agents/skills/release-protocol/SKILL.md`, `docs/skills/release_protocol.md`, `PROJECT_MAP.md`)**: estesi i trigger a `"committa"`, `"commit"`, `"aggiorna"` e `"aggiorna github"` con selettore interattivo obbligatorio a scelta singola (`ask_question`: Solo Beta, Allinea Main + Solo Stabile, Allinea Main + Beta e Stabile, Altro).

---

## [0.15.8-beta.1] - 2026-12-17
### Funzione Manifestazioni, Statistiche calendario, persistenza keep-alive Funzioni, layout A4 verticale e filtri personalizzati
- **Funzione Manifestazioni attiva e persistenza `keep-alive` delle Funzioni (`RoleKeepAliveHost.tsx`, `ManifestazioniWorkspace.tsx`, `App.tsx`, `TrasparenzaWorkspace.tsx`, `PDFTools.tsx`, `server.py`)**: sbloccata la Funzione *Manifestazioni* con avvisi condivisi, Calendario e Statistiche in `keep-alive` interno; introdotto `RoleKeepAliveHost` (`OFFICE_FUNCTIONS`) per mantenere montate via `display: none` / `hidden` le Funzioni al cambio scheda con indicatore discreto di attività in sidebar (`onActivityChange`), senza interrompere i task asincroni; aggiunti slot documento isolati (`doc_slots` / parametro `slot`) lato backend per usare gli strumenti PDF standalone senza sovrascrivere il documento aperto in *Trasparenza*.
- **Statistiche Calendario in sola lettura e report personalizzati (`CalendarStatsTool.tsx`, `CalendarStatsCharts.tsx`, `calendarStats.ts`, `engine/calendar_stats_report.py`, `server.py`)**: nuovo modulo Statistiche dentro *Manifestazioni* (strettamente in sola lettura sul DB SharePoint) con KPI, grafici interattivi ed esportazione report personalizzati in PDF A4 verticale, DOCX e XLSX (`/api/calendar/stats/data`, `/api/calendar/stats/report`).
- **Calendario condiviso SharePoint: layout A4 verticale unificato, filtri personalizzati, `Biblioteca Aula Corsi` e UX export (`engine/calendar_export_layout.py`, `CalendarCustomFilterModal.tsx`, `calendarCustomFilters.ts`, `CalendarExportBanner.tsx`, `CalendarAlertsPanel.tsx`, `CalendarTool.tsx`, `CalendarDownloadModal.tsx`, `engine/calendar_importers.py`, `engine/calendar_exporters.py`, `engine/calendar_space_reports.py`, `engine/core/schemas.py`, `desktop/main.cjs`, `desktop/preload.cjs`)**: motore grafico unificato A4 verticale per tutti gli export DOCX/PDF del Calendario e dei report sale (con importatore PDF compatibile con A4 verticale e orizzontale legacy); filtri rapidi personalizzati con export mirato e sottotitolo dedicato; aggiunta retrocompatibile della 23ª sala ufficiale `Biblioteca Aula Corsi`; banner post-export con abbreviazione percorso e apertura diretta file/cartella (`pdfsuite:show-in-folder`); pannello alert unificato tra Dashboard Home e Manifestazioni.
- **Architettura, governance e test (`AGENTS.md`, `.antigravityrules`, `PROJECT_MAP.md`, `docs/skills/architecture.md`, `scripts/health_check.py`, nuovi test Python e Vitest)**: aggiunta `REGOLA 7` (persistenza `keep-alive` Funzioni) e manuale `docs/skills/architecture.md`, aggiornata `PROJECT_MAP.md` (entro 120 righe) ed estese le suite di test (`test_calendar_stats_report.py`, `test_doc_slots.py`, `calendar-custom-filters.test.tsx`, `calendar-stats.test.tsx`, `role-keep-alive.test.tsx`).

---

## [0.15.7-beta.1] - 2026-12-14
### Workspace rules e skill native Antigravity per governance rilasci e moduli di dominio
- **Workspace rule always-on (`AGENTS.md`)**: registrate le regole operative permanenti (`REGOLA 0`–`REGOLA 6`, incluso lo stop obbligatorio con menu a 3 opzioni su `"committa"` / `"aggiorna"`) per caricamento automatico ad ogni nuova sessione.
- **Skill native di dominio (`.agents/skills/*/SKILL.md`)**: registrate le 4 skill `release-protocol`, `calendar-sync`, `pdf-engine` e `ai-orchestrator` collegate ai manuali in `docs/skills/`.
- **Documentazione allineata (`PROJECT_MAP.md`, `README.md`, `docs/skills/release_protocol.md`)**: aggiornata la mappa progetto (entro le 70 righe) e allineate le versioni di riferimento a `v0.15.7` / `v0.15.7-beta.1`.

---

## [0.15.6] - 2026-12-14
### Rilascio Stabile: Modale Scarica calendario (scroll e accordion), README aggiornato e protocollo rilasci
- **Layout flex a 3 zone nella modale Scarica calendario (`CalendarDownloadModal.tsx`, `workspace.css`)**: header fisso in alto (titolo, descrizione e barra `Seleziona tutto` / `Aggiorna elenco`), corpo centrale scrollabile (`min-height: 0; overflow-y: auto`) e footer fisso in basso con `Chiudi` e `Scarica selezionati (N)` sempre visibili. Rimosso il clipping `overflow: hidden` dai contenitori interni.
- **Gruppi accordion espandibili e righe leggibili (`CalendarDownloadModal.tsx`, `workspace.css`, `calendar.test.tsx`)**: ogni sezione è un accordion cliccabile con icona chevron (`▼` / `▶`) e apertura di default su `Calendario generale (finestra 6 mesi)`; aggiunta checkbox di selezione per intero gruppo (con stato parziale) oltre ai singoli file, con nome file completo, formato, dimensione e data modifica sempre leggibili.
- **Documentazione e governance aggiornate (`README.md`, `PROJECT_MAP.md`, `.antigravityrules`, `docs/skills/release_protocol.md`)**: `README.md` allineato alla v0.15.6 con riepilogo delle nuove funzionalità e protocollo rilasci consolidato.

---

## [0.15.6-beta.1] - 2026-12-14
### Modale Scarica calendario: scorrimento verticale fluido e gruppi accordion espandibili
- **Layout flex a 3 zone nella modale Scarica calendario (`CalendarDownloadModal.tsx`, `workspace.css`)**: header fisso in alto (titolo, descrizione e barra `Seleziona tutto` / `Aggiorna elenco`), corpo centrale scrollabile (`min-height: 0; overflow-y: auto`) e footer fisso in basso con `Chiudi` e `Scarica selezionati (N)` sempre visibili. Rimosso il clipping `overflow: hidden` dai contenitori interni.
- **Gruppi accordion espandibili e righe leggibili (`CalendarDownloadModal.tsx`, `workspace.css`, `calendar.test.tsx`)**: ogni sezione è un accordion cliccabile con icona chevron (`▼` / `▶`) e apertura di default su `Calendario generale (finestra 6 mesi)`; aggiunta checkbox di selezione per intero gruppo (con stato parziale) oltre ai singoli file, con nome file completo, formato, dimensione e data modifica sempre leggibili.
- **Documentazione e governance aggiornate (`README.md`, `PROJECT_MAP.md`, `.antigravityrules`, `docs/skills/release_protocol.md`)**: `README.md` allineato alla v0.15.6 con riepilogo delle nuove funzionalità e protocollo rilasci consolidato.

---

## [0.15.5] - 2026-12-14
### Rilascio Stabile: Riordino header Calendario, modale Scarica calendario e backup automatico avvio/chiusura
- **Header Calendario riordinato e comandi spostati in Impostazioni (`CalendarTool.tsx`, `workspace.css`)**: barra superiore più pulita e focalizzata sulle azioni operative quotidiane, con funzioni amministrative/manutenzione raccolte nella sezione Impostazioni e pulsante dedicato per l'aggiornamento manuale da SharePoint (`/api/calendar/refresh`).
- **Nuova modale Scarica calendario (`CalendarDownloadModal.tsx`, `engine/calendar_tools.py`, `server.py`)**: selezione guidata dei file export SharePoint (`.xlsx`, `.docx`, `.pdf`) da cartella principale e cartelle dedicate, con salvataggio diretto in una cartella locale (Electron) o download archivio ZIP.
- **Backup automatico all'avvio e alla chiusura (`engine/calendar_tools.py`, `server.py`, `desktop/main.cjs`)**: snapshot automatico degli eventi SharePoint all'avvio e prima della chiusura/aggiornamento/disinstallazione dell'app con retention a 30 giorni e indicatore `lastBackupAt` in UI.

---

## [0.15.5-beta.1] - 2026-12-14
### Riordino header Calendario, modale Scarica calendario e backup automatico avvio/chiusura
- **Header Calendario riordinato e comandi spostati in Impostazioni (`CalendarTool.tsx`, `workspace.css`)**: barra superiore più pulita e focalizzata sulle azioni operative quotidiane, con funzioni amministrative/manutenzione raccolte nella sezione Impostazioni e pulsante dedicato per l'aggiornamento manuale da SharePoint (`/api/calendar/refresh`).
- **Nuova modale Scarica calendario (`CalendarDownloadModal.tsx`, `engine/calendar_tools.py`, `server.py`)**: selezione guidata dei file export SharePoint (`.xlsx`, `.docx`, `.pdf`) da cartella principale e cartelle dedicate, con salvataggio diretto in una cartella locale (Electron) o download archivio ZIP.
- **Backup automatico all'avvio e alla chiusura (`engine/calendar_tools.py`, `server.py`, `desktop/main.cjs`)**: snapshot automatico degli eventi SharePoint all'avvio e prima della chiusura/aggiornamento/disinstallazione dell'app con retention a 30 giorni e indicatore `lastBackupAt` in UI.

---

## [0.15.4] - 2026-12-14
### Rilascio Stabile: Vista Elenco Calendario prefiltrata dalla data odierna senza auto-scroll
- **Filtro `Da data` preimpostato a oggi in vista Elenco (`CalendarTool.tsx`)**: all'apertura dello strumento, il campo **Da data** della vista *Elenco* parte automaticamente dal giorno odierno (`todayIso()`), lasciando **A data** aperto (con possibilità di premere **Azzera date** per includere anche gli eventi passati).
- **Rimosso lo scroll automatico in vista Elenco**: eliminato `scrollIntoView` nella vista *Elenco* mantenendo in evidenza il badge `OGGI` sugli eventi del giorno corrente (lo scroll automatico sul giorno corrente resta attivo nella sola griglia mensile *Calendario*).

---

## [0.15.4-beta.1] - 2026-12-14
### Vista Elenco Calendario prefiltrata dalla data odierna senza auto-scroll
- **Filtro `Da data` preimpostato a oggi in vista Elenco (`CalendarTool.tsx`)**: all'apertura dello strumento, il campo **Da data** della vista *Elenco* parte automaticamente dal giorno odierno (`todayIso()`), lasciando **A data** aperto (con possibilità di premere **Azzera date** per includere anche gli eventi passati).
- **Rimosso lo scroll automatico in vista Elenco**: eliminato `scrollIntoView` nella vista *Elenco* mantenendo in evidenza il badge `OGGI` sugli eventi del giorno corrente (lo scroll automatico sul giorno corrente resta attivo nella sola griglia mensile *Calendario*).

---

## [0.15.3] - 2026-12-14
### Rilascio Stabile: Notifiche reali del Calendario in Home (solo eventi futuri) e rimozione segnaposto
- **Notifiche live dal Calendario in Home (`DashboardHome.tsx`, `calendarAlerts.ts`)**: sostituiti tutti i segnaposto con gli avvisi reali provenienti da `/api/calendar/state` per **eventi da confermare**, **eventi ANC da notificare**, **sovrapposizioni sale rilevate** ed **eventi con dati mancanti**, con collegamento diretto al Calendario.
- **Filtro rigoroso sugli eventi futuri (`>= oggi`)**: sia in Dashboard Home sia nello strumento **Calendario** (`CalendarTool.tsx`), tutti i 4 tipi di avviso e i relativi contatori riguardano esclusivamente gli eventi odierni e futuri, escludendo gli eventi già conclusi.
- **Altre aree in Home senza segnaposto (`dashboardConfig.ts`)**: rimossi i testi segnaposto da *Trasparenza*, *Affidamenti < 5k*, *Gestione spazi*, *Gestione palestre* e *Manifestazioni*, segnalando chiaramente che le relative funzioni/notifiche in Home sono **in sviluppo e bloccate**.

---

## [0.15.3-beta.1] - 2026-12-14
### Notifiche reali del Calendario in Dashboard Home (solo eventi futuri) e rimozione segnaposto
- **Notifiche live dal Calendario in Home (`DashboardHome.tsx`, `calendarAlerts.ts`)**: sostituiti tutti i segnaposto con gli avvisi reali provenienti da `/api/calendar/state` per **eventi da confermare**, **eventi ANC da notificare**, **sovrapposizioni sale rilevate** ed **eventi con dati mancanti**, con collegamento diretto al Calendario.
- **Filtro rigoroso sugli eventi futuri (`>= oggi`)**: sia in Dashboard Home sia nello strumento **Calendario** (`CalendarTool.tsx`), tutti i 4 tipi di avviso e i relativi contatori riguardano esclusivamente gli eventi odierni e futuri, escludendo gli eventi già conclusi.
- **Altre aree in Home senza segnaposto (`dashboardConfig.ts`)**: rimossi i testi segnaposto da *Trasparenza*, *Affidamenti < 5k*, *Gestione spazi*, *Gestione palestre* e *Manifestazioni*, segnalando chiaramente che le relative funzioni/notifiche in Home sono **in sviluppo e bloccate**.

---

## [0.15.2] - 2026-12-14
### Fix aggiornamento automatico in-app Windows (anti-blocco `code 5` e chiusura rapida)
- **Eliminato il blocco `DeleteFile failed; code 5 (Access is denied)` durante gli aggiornamenti (`installer.iss`)**: aggiunta la preparazione `PrepareMainExeForReplace` che sposta preventivamente l'eseguibile in `.old` (con pulizia automatica in `[InstallDelete]`/`[UninstallDelete]`), evitando il popup Interrompi/Riprova/Ignora quando servizi di sistema Windows (es. `PcaSvc`) trattengono brevemente l'handle sul file.
- **Chiusura processi molto più rapida**: sostituita la query WMI `Get-CimInstance` (~35s) con `Get-Process` in `KillProcessesInDir` mantenendo `taskkill /F /PID` senza `/T`.
- **Rilascio immediato delle finestre Electron (`desktop/main.cjs`)**: distruzione immediata delle finestre BrowserWindow ed uscita rapida prima di avviare l'installer silenzioso.

---

## [0.15.2-beta.1] - 2026-12-14
### Fix aggiornamento automatico in-app Windows (anti-blocco `code 5` e chiusura rapida)
- **Eliminato il blocco `DeleteFile failed; code 5 (Access is denied)` durante gli aggiornamenti (`installer.iss`)**: aggiunta la preparazione `PrepareMainExeForReplace` che sposta preventivamente l'eseguibile in `.old` (con pulizia automatica in `[InstallDelete]`/`[UninstallDelete]`), evitando il popup Interrompi/Riprova/Ignora quando servizi di sistema Windows (es. `PcaSvc`) trattengono brevemente l'handle sul file.
- **Chiusura processi molto più rapida**: sostituita la query WMI `Get-CimInstance` (~35s) con `Get-Process` in `KillProcessesInDir` mantenendo `taskkill /F /PID` senza `/T`.
- **Rilascio immediato delle finestre Electron (`desktop/main.cjs`)**: distruzione immediata delle finestre BrowserWindow ed uscita rapida prima di avviare l'installer silenzioso.

---

## [0.15.1] - 2026-12-13
### Rilascio Stabile: Edit PDF ristrutturato, export OCR TXT/Markdown, feedback percorso salvataggio e report Calendario
- **Nuova UI e flussi dedicati in Edit PDF**: schermata iniziale con 3 scelte nette (*Carica PDF da editare* solo `.pdf` con 3 tab *1. Unisci*, *2. Dividi*, *3. Scrivi*, miniature compatte ed editor a schermo intero come in *Oscura dati*; *Carica PagoPA da dividere* dedicato; *Genera PDF editabile* AcroForm da `.pdf`/`.docx` con percorso di salvataggio).
- **Feedback percorso di salvataggio unificato**: aggiunto `SavedPathBanner` / `saveBlobWithFeedback` per mostrare il percorso salvato al download in Edit PDF, PDF/A, OCR, Oscura dati, QR Code, Trasparenza e Calendario.
- **OCR migliorato con esportazione TXT e Markdown**: supporto export `.txt` e `.md` oltre a PDF/DOCX e miglioramenti nel motore OCR locale.
- **Calendario SharePoint**: supporto cartelle secondarie per report Biblioteca e Sala Provveditori con verifiche di sicurezza percorsi all'avvio.

---

## [0.15.1-beta.1] - 2026-12-13
### Ristrutturazione Edit PDF, export OCR TXT/Markdown, feedback percorso salvataggio e cartelle secondarie Calendario
- **Nuova UI e flussi dedicati in Edit PDF**: schermata iniziale con 3 scelte nette (*Carica PDF da editare* solo `.pdf` con 3 tab *1. Unisci*, *2. Dividi*, *3. Scrivi*, miniature compatte ed editor a schermo intero come in *Oscura dati*; *Carica PagoPA da dividere* dedicato; *Genera PDF editabile* AcroForm da `.pdf`/`.docx` con percorso di salvataggio).
- **Feedback percorso di salvataggio unificato**: aggiunto `SavedPathBanner` / `saveBlobWithFeedback` per mostrare il percorso salvato al download in Edit PDF, PDF/A, OCR, Oscura dati, QR Code, Trasparenza e Calendario.
- **OCR migliorato con esportazione TXT e Markdown**: supporto export `.txt` e `.md` oltre a PDF/DOCX e miglioramenti nel motore OCR locale.
- **Calendario SharePoint**: supporto cartelle secondarie per report Biblioteca e Sala Provveditori con verifiche di sicurezza percorsi all'avvio.

---

## [0.15.0] - 2026-12-13
### Rilascio Stabile: Dashboard Home, Calendario condiviso SharePoint, OCR/Edit PDF e disinstallazione sicura
- **Dashboard Home, Profilo Operatore e Controlli di Sicurezza Avvio**: nuova schermata iniziale con riepilogo operativo, tracciamento autore (`created_by`/`updated_by`), validazione fisica percorsi all'avvio e migrazioni idempotenti dei dati.
- **Calendario condiviso SharePoint**: gestione multi-utente con vista Calendario, Tabella mese, Prossimi 30 giorni ed Elenco, filtri rapidi sale (Centro Sociale, Biblioteca, Sala Provveditori, Fossa Piazza V. Emanuele II), campi obbligatori condizionali, barra avvertimenti con notifica ANC, import da PDF/DOCX e 5 file SharePoint sempre aggiornati (DOCX/XLSX/PDF).
- **OCR locale, Modifica PDF, AcroForm e PagoPA**: nuovi strumenti integrati per OCR su PDF/immagini, editing PDF, gestione moduli compilabili e avvisi PagoPA.
- **Aggiornamento automatico e disinstallazione sicura solo binari**: rimosso `taskkill /T` dall'installer per evitare auto-terminazione durante gli aggiornamenti in-app, disinstallazione limitata ai soli binari con guardie sui percorsi (preservando `%APPDATA%`, configurazioni e modelli) e blocco preventivo di salvataggio percorsi calendario dentro `{app}` o `%APPDATA%`.

---

## [0.15.0-beta.9] - 2026-12-13
### Sicurezza disinstallazione solo binari e blocco percorsi calendario
- **Disinstallazione limitata ai soli binari (`installer.iss`)**: rimossa qualsiasi eliminazione da `%APPDATA%` (preservando `config.json`, prompt `.md` personalizzati e modelli scaricati) e sostituita la cancellazione ricorsiva generica di `{app}` con pulizia mirata delle sole sottocartelle binarie note e rimozione di `{app}` solo se vuota.
- **Guardie esplicite sui percorsi (`installer.iss`)**: introdotte le verifiche `IsForbiddenRootOrSystemDir` e `IsPathInsideAllowedDir` su ogni operazione di disinstallazione e sulla pulizia legacy di `PDF Suite`, mantenendo l'invariante senza `taskkill /T`.
- **Blocco preventivo percorsi calendario (`engine/calendar_tools.py`)**: impedito il salvataggio di cartelle del calendario (`rootDir`, `spaceReportsDir`, `centroSocialeSecondaryDir`) dentro `{app}` o `%APPDATA%`.
- **Test e UI allineati**: aggiornati i messaggi informativi di disinstallazione in `desktop/main.cjs` e `modern-react/src/App.tsx` e aggiunti test automatici di regressione in `desktop/tests/updater.test.cjs` e `tests/test_calendar_tools.py`.

---

## [0.15.0-beta.7] - 2026-12-09
### Fix aggiornamento automatico Windows (auto-updater Beta/Stabile)
- **Corretto il blocco dell'aggiornamento automatico in-app**: rimosso il flag `/T` da `taskkill` nella procedura `KillProcessesInDir` di `installer.iss`, che terminava l'intero albero di processi figli di `Assistente PA Beta.exe` includendo l'installer stesso durante gli aggiornamenti automatici.
- **Chiusura app e download installer più affidabili**: nascosta subito la finestra prima dell'avvio dell'installer con chiusura rapida del processo Electron, aggiunto backpressure sullo stream di scrittura del setup e aumentato il timeout di download a 10 minuti.
- **Test di regressione**: aggiunto controllo automatico su `installer.iss` nella suite `desktop/tests/updater.test.cjs` per impedire il reinserimento di `taskkill /T`.

---

## [0.15.0-beta.6] - 2026-12-09
### Calendario: filtri rapidi predefiniti (Centro Sociale, Biblioteca, Sala Provveditori)
- **Filtri rapidi per gruppo di spazi**: aggiunti nella barra del Calendario (attivi su *Prossimi 30 giorni*, *Tabella mese*, *Elenco* e *Calendario*) i pulsanti rapidi **Tutti gli spazi**, **Centro Sociale** *(filtra insieme tutte le 6 sale del Centro Sociale)*, **Biblioteca** *(filtra insieme Auditorium, Spazio Bimbi e Salotto Cultura)* e **Sala Provveditori** *(inclusi eventuali eventi con Sala Provveditori come piano B pioggia)*.

---

## [0.15.0-beta.5] - 2026-12-09
### Calendario: Fossa Piazza Vittorio Emanuele II, campi obbligatori condizionali, Organizzatore rapido, tag ANC e barra Avvertimenti
- **Nuovo luogo aggiunto automaticamente**: inserito **Fossa Piazza Vittorio Emanuele II** nel catalogo spazi (con aggiornamento automatico anche sulle cartelle SharePoint già configurate).
- **Campi obbligatori condizionali (Confermato vs Da confermare)**:
  - Per gli eventi **Confermati** sono obbligatori: **Titolo evento**, **Data inizio**, **Data fine**, **Ora inizio**, **Ora fine** *(o almeno una fascia oraria per gli eventi prolungati)*, **Spazio / Sala**, **Tipologia**, **Inquadramento amministrativo**, **Visibilità** e **Organizzatore**.
  - Per gli eventi **Da confermare** sono obbligatori solo: **Titolo evento**, **Data inizio**, **Data fine**, **Spazio / Sala** e **Note interne ufficio**.
  - **Importazione massiva senza blocchi**: gli eventi importati da PDF/DOCX che non hanno ancora tutti i dati vengono comunque caricati e segnalati automaticamente tra i **Dati mancanti** così puoi completarli con calma.
- **Organizzatore con menu rapido**: menu a tendina con **Comune**, **Fondazione** e **Altro** (scegliendo *Altro* compare il campo dedicato per specificare l'ente o l'associazione).
- **ANC – pulsanti rapidi aggiornati**: sotto *Note per ANC* sono disponibili i 4 tag rapidi **Solo apertura**, **Solo chiusura**, **Apertura e chiusura sala** e **Presidio evento**.
- **Nuova barra Avvertimenti in cima al Calendario**:
  - **Eventi ancora da confermare** (elenco apribile con accesso diretto alla scheda).
  - **Richieste ANC da notificare** con pulsante **1 clic «✓ Notificato ad ANC»** (salvato su SharePoint per tutto il gruppo: una volta segnato come fatto non ricompare più).
  - **Eventi con dati mancanti** (con dettaglio esatto dei campi da completare e filtro rapido nella barra superiore).
- **Promemoria canale Stabile**: il pulsante **«Elimina tutti gli eventi (BETA)»** rimane esclusivamente sulla Beta e **non** va portato in Stabile (`main`).

---

## [0.15.0-beta.4] - 2026-12-09
### Calendario: 5 file sempre aggiornati in SharePoint e nuova impaginazione orizzontale ad alta leggibilità
- **Tutti e 5 i file sempre aggiornati nella cartella SharePoint**: ad ogni salvataggio o clic su **«↻ Aggiorna i 5 file SharePoint»** vengono generati e mantenuti sincronizzati nella cartella eventi tutti i 5 file scaricabili:
  1. `Calendario_Eventi.xlsx` (**Excel**)
  2. `Calendario_Eventi.docx` (**Word DOCX**)
  3. `Calendario_Eventi_uso_interno.pdf` (**PDF uso interno**)
  4. `Calendario_Eventi_pubblico.pdf` (**PDF pubblico**, con i soli eventi confermati e aperti al pubblico)
  5. `Calendario_Eventi_ANC.pdf` (**PDF ANC**, filtrato sulle sole richieste ANC)
- **Nuova impaginazione a 6 colonne e testo molto più leggibile (A4 orizzontale)**: ridisegnati DOCX, PDF uso interno, PDF pubblico, PDF ANC, Excel e tabelle dell'app (*Prossimi 30 giorni* e *Tabella mese*) con l'ordine colonne: **Data** *(mese, giorno settimana, numero giorno grande)* → **Orario (dalle – alle)** → **Evento, descrizione e luogo** → **Tag** → **ANC** → **Note**, con caratteri più grandi, contrasto elevato e 1 riga allineata per ogni evento.
- **Promemoria canale Stabile**: il pulsante di cancellazione massiva **«Elimina tutti gli eventi (BETA)»** rimane strettamente confinato alla versione Beta e **non** deve essere portato nel canale Stabile (`main`).

---

## [0.15.0-beta.3] - 2026-12-09
### Pulsante rapido «Elimina tutti gli eventi (BETA)» nel Calendario
- **Cancellazione massiva solo in Beta**: aggiunto nella barra superiore del Calendario il pulsante rosso **«🗑 Elimina tutti gli eventi (BETA)»** (con conferma e aggiornamento immediato dei file SharePoint) per azzerare il calendario in un solo clic durante i test. La funzione è disattivata e nascosta sia nell'interfaccia sia nel backend nelle build del canale Stabile.

---

## [0.15.0-beta.2] - 2026-12-09
### Calendario: sale Biblioteca e Centro Sociale dettagliate, ricerca spazio con «Altro» anti-doppione e pulizia doppioni
- **Catalogo spazi aggiornato (con migrazione automatica)**:
  - **Biblioteca** suddivisa in **Biblioteca Auditorium**, **Biblioteca Spazio Bimbi** e **Biblioteca Salotto Cultura**.
  - **Centro Sociale** suddiviso in **Centro Sociale Sala CONFERENZE**, **Centro Sociale Saletta di ritrovo**, **Centro Sociale Saletta Bar**, **Centro Sociale Palestra**, **Centro Sociale Segreteria** e **Centro Sociale Locale adiacente alla segreteria**.
- **Campo spazio con autocompletamento rapido + opzione «Altro» con controllo doppioni**: sostituiti i lunghi menu a tendina con un campo in cui inizi a scrivere e compaiono subito i suggerimenti filtrati. Scegliendo **«Altro»** compare il campo obbligatorio per specificare il nuovo spazio (con opzione per salvarlo nel catalogo condiviso), ma se inserisci uno spazio già esistente (anche con piccole differenze di maiuscole o preposizioni) l'app ti avvisa subito e ti permette di selezionare quello già presente.
- **Classificazione a 3 scelte + Tag opzionali + Regolarizzazione automatica testi**: separati **Tipologia** (*Evento / Manifestazione*, *Incontro / Conferenza / Autore*, *Corso / Laboratorio*, *Mostra / Rassegna*, *Assemblea / Riunione*, *Matrimonio civile*, *Riunione condominiale*, *Logistica / Allestimento / Viabilità*, *Festività*), **Inquadramento amministrativo** (*Iniziativa comunale*, *Patrocinata*, *Terzi / Concessione spazio*, *Uso interno*) e **Visibilità** (*Aperto al pubblico* vs *Privato / Chiuso*, usata per filtrare il *PDF pubblico*), con tag rapidi opzionali e normalizzazione automatica di maiuscole/minuscole, spazi e sigle (più tasto *«Regolarizza testi esistenti»* nelle Impostazioni).
- **Richiesta ANC dedicata + File ANC filtrato**: spunta **Richiesta ANC** con campo **Note per ANC** condizionale e generazione del file dedicato con le **sole richieste ANC** (aggiornato in SharePoint come `*_ANC.pdf` e scaricabile in PDF ed Excel).
- **Eventi prolungati / continuativi** *(mercatini di Natale, pista di pattinaggio, mostre)*: spunta dedicata per eventi su più giorni con 3 fasce orarie differenziate (**Lun–Ven**, **Sabato**, **Domenica e festivi** con calendario festività italiane integrato + note eccezioni). Compaiono in una fascia compatta in cima al periodo/mese (e in DOCX/PDF) con segnaposto automatici di **Apertura** e **Chiusura** sui due giorni estremi e una sola riga pulita in Excel.
- **Vista predefinita «Prossimi 30 giorni» e nuovo ordine viste**: all'apertura il calendario mostra subito la tabella dei prossimi 30 giorni a partire da oggi (con divisori mensili e badge `OGGI`), seguita da **Tabella mese**, **Elenco** e infine **Calendario** a griglia; pulsante download rinominato in **PDF uso interno**.
- **Pulizia doppioni in 1 clic e importatore più preciso**: pulsante **«Pulisci doppioni»** nella barra conflitti, pulsanti **Apri 1° / Apri 2° / Elimina doppione** su ogni riga di sovrapposizione, deduplica normalizzata nell'importazione PDF/DOCX e pulsante **«Svuota calendario»** nelle Impostazioni.

---

## [0.15.0-beta.1] - 2026-12-09
### Rinomina «Funzioni» e nuovo strumento Calendario condiviso SharePoint (DOCX, Excel, PDF)
- **Sezione «Funzioni» al posto di «Ruoli»**: rinominata in tutta l'interfaccia (barra laterale, Home, ricerca, Impostazioni e Guida rapida) la sezione dedicata alle aree operative dell'ufficio (**Trasparenza**, **Affidamenti diretti < 5k**, **Gestione spazi**, **Gestione palestre**, **Manifestazioni**).
- **Nuovo strumento «Calendario» nella sezione STRUMENTI**:
  - **Architettura sicura a cartella unica SharePoint/OneDrive**: ogni utente autorizzato seleziona sul PC la cartella SharePoint del proprio gruppo Microsoft 365. L'app crea automaticamente la sottocartella tecnica `_dati_calendario/` con **1 file JSON per singolo evento** (anti-conflitto OneDrive) e il catalogo spazi/colori `spazi.json`, rilevando automaticamente eventuali permessi in **sola lettura**. Nessun dato del calendario viene salvato nell'app o su GitHub.
  - **Gestione completa e controllo conflitti**: vista **Calendario mensile** (con spostamento drag & drop tra giorni), vista **Tabella mese** (4 colonne con colonna destra `ANC / Servizi`) e vista **Elenco**, supporto eventi multi-giorno e ricorrenti settimanali, piano B pioggia, codici colore per sala, stato `Da confermare` in rosso e rilevamento automatico delle sovrapposizioni sugli spazi interni.
  - **Export sempre aggiornati su SharePoint e download diretto**: aggiornamento automatico o su richiesta di **DOCX** (con copertina e stemma Città di Salò, badge bozza interna, colori sale e colonna ANC), **Excel (.xlsx)** (con filtri automatici e foglio Riepilogo) e **PDF** (sia bozza interna ufficio sia versione pubblica pulita).
  - **Popolamento iniziale da PDF / DOCX**: importatore integrato con anteprima e deduplica per caricare gli eventi esistenti dal calendario 2026–2027 direttamente nella cartella SharePoint del proprio gruppo.

---

## [0.14.2] - 2026-12-09
### Disinstallazione completa (inclusi chiavi API, impostazioni e modelli AI/OCR)
- **Pulizia completa alla disinstallazione dell'app**: disinstallando **Assistente PA** (o **Assistente PA Beta**), il disinstallatore chiude eventuali processi residui del canale scelto e rimuove completamente sia la cartella del programma sia la cartella dati locale `%APPDATA%\Assistente PA` (`%APPDATA%\Assistente PA Beta` per la beta), eliminando quindi anche tutte le chiavi API salvate (`config.json`), i prompt `.md` personalizzati, la cache e gli eventuali modelli AI/OCR scaricati, senza toccare l'altro canale né i documenti PDF dell'utente.
- **Avviso esplicito prima della conferma**: aggiornati il testo nelle Impostazioni e la finestra di conferma di disinstallazione per indicare chiaramente che verranno rimossi anche chiavi API e modelli locali.

---

## [0.14.2-beta.1] - 2026-12-09
### Disinstallazione completa (inclusi chiavi API, impostazioni e modelli AI/OCR)
- **Pulizia completa alla disinstallazione dell'app**: disinstallando **Assistente PA** (o **Assistente PA Beta**), il disinstallatore chiude eventuali processi residui del canale scelto e rimuove completamente sia la cartella del programma sia la cartella dati locale `%APPDATA%\Assistente PA` (`%APPDATA%\Assistente PA Beta` per la beta), eliminando quindi anche tutte le chiavi API salvate (`config.json`), i prompt `.md` personalizzati, la cache e gli eventuali modelli AI/OCR scaricati, senza toccare l'altro canale né i documenti PDF dell'utente.
- **Avviso esplicito prima della conferma**: aggiornati il testo nelle Impostazioni e la finestra di conferma di disinstallazione per indicare chiaramente che verranno rimossi anche chiavi API e modelli locali.

---

## [0.14.1] - 2026-12-09
### Allineamento Stabile: download/disinstallazione modelli AI & OCR, chiavi API multi-provider, stato AI live e modalità offline
- **Download modelli AI & OCR con stato live, fasi, OK e disinstallazione**: cliccando **Scarica modello AI** o **Scarica OCR locale**, il pulsante diventa `Downloading X%` con barra di avanzamento, elenco delle fasi in esecuzione (preparazione, scaricamento file/pesi, verifica integrità e runtime) e conferma finale **OK**. Una volta installati, entrambi i modelli restano sempre visibili in **Impostazioni** (e in **Oscura dati**) con badge **Installato**, link **Vedi repo** (Hugging Face) e pulsante **Disinstalla** con rilascio sicuro delle sessioni ONNX/OCR.
- **Chiavi API agnostiche e multi-provider con fallback automatico**: in **Impostazioni** (e nel pannello Trasparenza) non ci sono più riferimenti rigidi a un singolo provider. È possibile aggiungere più chiavi API anche di provider diversi (Google Gemini incluse chiavi `AQ.` e `AIza`, Anthropic Claude, OpenAI, OpenRouter, Groq, xAI): il provider viene riconosciuto automaticamente dalla chiave (`Chiave API <Provider> (configurata: ...)`), l'ordine di fallback modelli viene impostato automaticamente dalla prima chiave inserita alle successive ed è sempre modificabile manualmente o riordinabile.
- **Trasparenza sul motore AI in uso e spiegazioni discorsive sugli errori**: durante l'analisi normativa e la chat nei ruoli, l'interfaccia mostra in tempo reale quale AI/provider, quale modello e quale fase sta eseguendo (compresi eventuali passaggi al fallback successivo). Se nessun modello risponde dopo tutti i fallback, la chat e il pannello mostrano una spiegazione discorsiva chiara in italiano con il motivo per ciascun provider tentato.
- **Rilevamento offline e blocco funzioni online con alert**: quando il PC non è connesso a internet, le funzioni che richiedono rete (Analisi AI, Chat AI, download modelli AI/OCR e controllo aggiornamenti) vengono automaticamente bloccate con alert espliciti, mentre tutti gli strumenti locali (PDF/A, Rizzo PII con modelli già installati, divisione PDF, QR Code) restano pienamente operativi.

---

## [0.14.1-beta.1] - 2026-12-09
### Download modelli AI/OCR con fasi e disinstallazione, chiavi API multi-provider, stato AI live e modalità offline
- **Download modelli AI & OCR con stato live, fasi, OK e disinstallazione**: cliccando **Scarica modello AI** o **Scarica OCR locale**, il pulsante diventa `Downloading X%` con barra di avanzamento, elenco delle fasi in esecuzione (preparazione, scaricamento file/pesi, verifica integrità e runtime) e conferma finale **OK**. Una volta installati, entrambi i modelli restano sempre visibili in **Impostazioni** (e in **Oscura dati**) con badge **Installato**, link **Vedi repo** (Hugging Face) e pulsante **Disinstalla** con rilascio sicuro delle sessioni ONNX/OCR.
- **Chiavi API agnostiche e multi-provider con fallback automatico**: in **Impostazioni** (e nel pannello Trasparenza) non ci sono più riferimenti rigidi a un singolo provider. È possibile aggiungere più chiavi API anche di provider diversi (Google Gemini incluse chiavi `AQ.` e `AIza`, Anthropic Claude, OpenAI, OpenRouter, Groq, xAI): il provider viene riconosciuto automaticamente dalla chiave (`Chiave API <Provider> (configurata: ...)`), l'ordine di fallback modelli viene impostato automaticamente dalla prima chiave inserita alle successive ed è sempre modificabile manualmente o riordinabile.
- **Trasparenza sul motore AI in uso e spiegazioni discorsive sugli errori**: durante l'analisi normativa e la chat nei ruoli, l'interfaccia mostra in tempo reale quale AI/provider, quale modello e quale fase sta eseguendo (compresi eventuali passaggi al fallback successivo). Se nessun modello risponde dopo tutti i fallback, la chat e il pannello mostrano una spiegazione discorsiva chiara in italiano con il motivo per ciascun provider tentato.
- **Rilevamento offline e blocco funzioni online con alert**: quando il PC non è connesso a internet, le funzioni che richiedono rete (Analisi AI, Chat AI, download modelli AI/OCR e controllo aggiornamenti) vengono automaticamente bloccate con alert espliciti, mentre tutti gli strumenti locali (PDF/A, Rizzo PII con modelli già installati, divisione PDF, QR Code) restano pienamente operativi.

---

## [0.14.0] - 2026-12-09
### Nuovo nome «Assistente PA», nuove icone stretta di mano e migrazione automatica da PDF Suite
- **Nuovo nome applicazione e repository**: l'applicazione cambia nome in **Assistente PA** (`Assistente PA Beta` sul canale Beta), con repository GitHub `Comune-di-Salo/AssistentePA` e installer `assistente_pa_setup_v0.14.0.exe` / `assistente_pa_setup_beta_v<ver>.exe`.
- **Nuove icone Stabile e Beta**: nuova icona con **due mani che si stringono**, mantenendo i due colori distinti (**verde petrolio** per Stabile, **arancione** per Beta), sia nell'icona Windows (`.ico`) sia nell'intestazione e splash screen dell'app.
- **Aggiornamento trasparente senza convivenza dei due nomi**: durante l'aggiornamento da `PDF Suite`, l'installer disinstalla automaticamente la vecchia installazione prima di installare **Assistente PA**, mentre al primo avvio vengono migrati automaticamente chiave API Gemini, prompt `.md` personalizzati e modelli Rizzo PII/OCR da `%APPDATA%\PDF Suite` a `%APPDATA%\Assistente PA`.
- **Taskbar Windows 11 separata per Stabile e Beta**: eseguibili e `AppUserModelID` distinti (`Assistente PA.exe` / `Assistente PA Beta.exe`) così entrambe le versioni possono essere fissate e gestite separatamente sulla barra delle applicazioni.

---

## [0.14.0-beta.1] - 2026-12-09
### Nuovo nome «Assistente PA», nuove icone stretta di mano e migrazione automatica da PDF Suite
- **Nuovo nome applicazione e repository**: l'applicazione cambia nome in **Assistente PA** (`Assistente PA Beta` sul canale Beta), con repository GitHub `Comune-di-Salo/AssistentePA` e installer `assistente_pa_setup_v<ver>.exe` / `assistente_pa_setup_beta_v<ver>.exe`.
- **Nuove icone Stabile e Beta**: nuova icona con **due mani che si stringono**, mantenendo i due colori distinti (**verde petrolio** per Stabile, **arancione** per Beta), sia nell'icona Windows (`.ico`) sia nell'intestazione dell'app.
- **Aggiornamento trasparente senza convivenza dei due nomi**: durante l'aggiornamento da `PDF Suite` / `PDF Suite Beta`, l'installer disinstalla automaticamente la vecchia installazione dello stesso canale prima di installare **Assistente PA**, mentre al primo avvio vengono migrati automaticamente chiave API Gemini, prompt `.md` personalizzati e modelli Rizzo PII/OCR da `%APPDATA%\PDF Suite` a `%APPDATA%\Assistente PA`.
- **Taskbar Windows 11 separata per Stabile e Beta**: eseguibili e `AppUserModelID` distinti (`Assistente PA.exe` / `Assistente PA Beta.exe`) così entrambe le versioni possono essere fissate e gestite separatamente sulla barra delle applicazioni.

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
