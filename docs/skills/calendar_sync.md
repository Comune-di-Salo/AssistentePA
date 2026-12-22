# Skill: Calendar Sync & Storage (`calendar_sync`)

## 1. Architettura dati su cartella sincronizzata (`engine/calendar_tools.py`)
- Root utente configurata contiene i file esportati e la sottocartella tecnica `_dati_calendario/`:
  - `eventi/<id>.json`: **1 file JSON per singolo evento** (anti-conflitto OneDrive/SharePoint).
  - `spazi.json`: anagrafica ufficiale spazi/sale, colori, dominio e `checkConflicts`.
  - `meta.json`: metadati pubblicazione e stato sincronizzazione.
- **Database permanente**: gli eventi JSON in `_dati_calendario/eventi/` **non scadono mai** e non vengono mai eliminati automaticamente per decorrenza temporale.

## 2. Schema JSON evento (`CalendarEvent`) e Audit Operatore Locale
- Campi obbligatori/strutturali: `id`, `title`, `description`, `startDate`, `endDate` (`YYYY-MM-DD`), `startTime`, `endTime`, `openingTime`, `extended`, `schedule` (`weekday`/`saturday`/`holiday`/`exceptions`), `space`, `spaceColor`, `backupSpace`, `category`, `nature` (`comunale`/`patrocinata`/`terzi`/`istituzionale`), `visibility` (`pubblico`/`privato`), `tags`, `domain` (`manifestazioni`/`spazi`/`palestre`/`istituzionale`), `status` (`confermato`/`da_confermare`/`annullato`), `organizer`, `ancRequested`, `ancNotes`, `ancNotified`, `ancNotifiedAt`, `missingFields`, `serviceNote`, `internalNotes`, `updatedAt`.
- **Profilo Operatore Locale (solo PC, mai SharePoint)**: `config_store.py` salva `operator_profile` (`first_name`, `last_name`, `email`) nel `config.json` locale dell'app (`/api/config/operator`). Se non configurato, l'app/calendario mostra la modale guidata `OperatorProfileModal` prima di operare sul calendario; modificabile in qualsiasi momento da Impostazioni -> "Profilo Operatore".
- **Audit nei singoli `eventi/<id>.json`**: `created_by` e `updated_by` (`{"full_name", "email", "at"}`) vengono popolati automaticamente su inserimento singolo e importazione massiva (`.docx`, `.pdf`, `.p7m`, `.xlsx`, `.ics`/`.ical`/`.vcs`, `.csv`, `.json`, `.xml`). Ogni modifica successiva mantiene intatto `created_by` e aggiorna `updated_by`. I vecchi `.json` privi di questi campi sono gestiti in retrocompatibilità mostrando `"Autore non registrato"` in UI.
- **Visibilità solo in App ed esclusione totale dagli export**: `created_by` e `updated_by` sono mostrati nella Vista Elenco (con filtro rapido per autore) e nel modale dettaglio evento, ma vengono **rigorosamente esclusi** tramite `_strip_audit_from_events()` da tutti i file esportati o sincronizzati (`.docx`, `.pdf`, `.xlsx`, `.ics`/`.ical`/`.vcs`, `.csv`, `.xml`, report sale e cartella secondaria protetta Centro Sociale).

## 3. Regola della doppia finestra (SOLO file esportati)
- Applicata da `publish_exports()` e `calendar_space_reports.publish_space_reports()` ai soli file generati (`.xlsx`, `.docx`, `.pdf`):
  - **Cartella principale**: finestra mobile **da oggi a +6 mesi** (`ROLLING_EXPORT_MONTHS = 6`), sovrascritta a ogni sincronizzazione.
  - **Sottocartelle `YYYY/`**: tutti gli eventi dell'**intero anno solare** (`01/01`–`31/12`; eventi a cavallo d'anno compaiono in entrambi gli anni). Se un anno resta vuoto, rimuovere i relativi export.

## 4. Filtri report per sale e destinazione secondaria (`engine/calendar_space_reports.py`)
- **Destinazioni configurabili**:
  - `calendar_space_reports_dir` (`spaceReportsDir`): cartella report sale principale (Centro Sociale + Sala Provveditori).
  - `calendar_centro_sociale_secondary_dir` (`centroSocialeSecondaryDir`): cartella secondaria opzionale dedicata esclusivamente al Centro Sociale.
- **Centro Sociale** (`split_rooms: True`): genera **un unico file** per formato (`Centro_Sociale.xlsx`, `.docx`, `.pdf`) contenente **sezioni/fogli distinti** per ciascuna sala interna appartenente al gruppo (mai accorpate, escludendo eventi annullati).
- **Sala Provveditori** (`split_rooms: False`): genera **un unico file aggregato** per formato (`Sala_Provveditori.xlsx`, `.docx`, `.pdf`) nella sola cartella report sale principale.
- **Protezione anti-modifica (destinazione secondaria Centro Sociale)**:
  - File esportati con attributo filesystem di sola lettura (`_set_readonly()`) e protezione documento su `.docx` (`word/settings.xml` `w:documentProtection w:edit="readOnly" w:enforcement="1"`) e `.xlsx` (`ws.protection.sheet = True`, `wb.security.lockStructure = True`).
  - Gli hash SHA-256 sono salvati localmente in `calendar_sync_state.json` (`config_store.get_data_dir()`). Ad ogni sync o refresh (`detect_secondary_tampering()`), file alterati, mancanti o sbloccati vengono temporaneamente sbloccati, sovrascritti forzatamente dal DB `.json` e reimpostati in sola lettura.
- **Resilienza anti-lock**: scrittura atomica su file temporaneo + `os.replace()`; eventuali `PermissionError` (file aperto in Word/Excel) saltano il singolo file con avviso non bloccante senza interrompere la sincronizzazione.

## 5. Export on-demand (`Scarica calendario`) e verifica post-scrittura (`verify-after-write`)
- **Zero scrittura automatica di file export su SharePoint**: `sync_calendar_on_startup()`, `get_calendar_state()`, `sync_if_needed()`, `refresh_calendar_from_sharepoint()` e tutti gli endpoint di modifica eventi/spazi (`POST /api/calendar/events`, `/move`, `/delete`, `/delete-many`, `/cleanup-duplicates`, `/normalize-texts`, `/spaces`, `/trash/restore`, `/import`, `/import/commit`) **non generano né scrivono mai** file `.xlsx`, `.docx` o `.pdf` su SharePoint/OneDrive.
- **Generazione on-demand dal modale `Scarica calendario`**: `list_downloadable_export_files()` costruisce il catalogo virtuale direttamente dal DB JSON in memoria (stessi gruppi: *Calendario generale (finestra 6 mesi)*, *Report sale (finestra 6 mesi)* e sottocartelle annuali `YYYY/`), mentre `_generate_downloadable_export_bytes()`, `save_export_files_to_folder()` e `build_export_files_zip()` generano i file richiesti al momento del download nella sola cartella locale scelta dall'utente.
- **Verifica post-scrittura (`_verify_event_file_written()`) e diagnosi chiara**: dopo ogni scrittura di `evt_*.json`, `save_event()` verifica esistenza, leggibilità, JSON valido, congruenza dei campi chiave e SHA-256. Eventuali errori di OneDrive/permessi/percorso/conflitto/verifica vengono tradotti da `_translate_fs_error()` in `CalendarSaveError` (italiano chiaro + causa + soluzione + dettaglio tecnico); il modale resta aperto preservando la bozza dell'utente con i pulsanti **Riprova salvataggio** e **Copia dettaglio tecnico**.

## 6. Retention backup e pulizia anagrafica sale
- **Cestino / Backup SharePoint**: gli eventi eliminati con "Elimina tutti" vengono salvati in `_dati_calendario/_backup_eventi/<timestamp>/` nella cartella SharePoint condivisa (retrocompatibile in lettura con eventuali snapshot già in `<root>/_backup_eventi/`) con ispezione Time-Machine e rimozione automatica dopo **30 giorni** (`TRASH_RETENTION_DAYS = 30`, `purge_expired_trash()`).
- **Pulizia anagrafica sale**: `load_spaces()` e `save_spaces()` applicano `_migrate_legacy_spaces()`, rimuovono voci in `OBSOLETE_SPACE_KEYS` per nome normalizzato (indipendentemente dall'`id`), mappano `LEGACY_SPACE_ALIASES`, impongono Title Case su `Centro Sociale Sala Conferenze`, allineano gli spazi ufficiali in `spazi.json` (inclusa `Biblioteca Aula Corsi` tra gli spazi Biblioteca, senza mai riscrivere o migrare i file `evt_*.json` esistenti) e risolvono i nomi importati tramite Levenshtein + fallback semantico `match_room_name` (`ai_adapter`).

## 7. Viste UI, alert condivisi, filtri e Statistiche (sola lettura)
- **Viste del Calendario (`modern-react/src/CalendarTool.tsx`)**: viste `next30`, `table`, `list` e `month`, filtri personalizzati (`calendarCustomFilters.ts`, `CalendarCustomFilterModal.tsx`), banner e modali export (`CalendarExportBanner.tsx`, `CalendarDownloadModal.tsx`) con layout export dedicato (`engine/calendar_export_layout.py`).
- **Alert eventi condivisi (`CalendarAlertsPanel.tsx`, `calendarAlerts.ts`)**: calcolo deterministico degli avvisi prioritari sugli eventi condivisi in Dashboard Home e in `ManifestazioniWorkspace.tsx`.
- **Statistiche in sola lettura (`ManifestazioniWorkspace.tsx`)**: modulo `CalendarStatsTool.tsx` + `CalendarStatsCharts.tsx` + `calendarStats.ts` e generatore report backend `engine/calendar_stats_report.py` (PDF, DOCX, XLSX), mai in scrittura sul DB SharePoint.
