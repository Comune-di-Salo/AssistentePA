# Skill: Architecture, Layer Separation & Keep-Alive (`architecture`)

## 1. Architettura a layer e runtime locale
- **Shell Desktop (`desktop/`)**: Electron 44 (`desktop/main.cjs`, `desktop/preload.cjs` con bridge IPC `pdfsuite:*`, `desktop/updater.cjs`, `desktop/set-app-name.cjs`) gestisce `BrowserWindow`, istanza singola, auto-update GitHub e avvio del backend locale.
- **Backend locale (`server.py`, `engine/`)**: server HTTP Python 3.13 legato esclusivamente a `127.0.0.1`, con routing `/api/*`.
- **Separazione dei layer**:
  - **Strato deterministico puro**: `engine/core/` e moduli `engine/*.py` (logica locale, filesystem, parsing, elaborazione PDF/OCR, export).
  - **Adapter AI centralizzato**: `engine/core/ai_adapter.py` ed `engine/trasparenza_assistant.py` (nessun endpoint AI invocato direttamente da UI o motori deterministici).
  - **Frontend UI**: React 19 + TypeScript 5.9 + Vite 7 in `modern-react/src/`.
- **Configurazione locale per PC (`engine/config_store.py`)**: gestisce `config.json` locale (profilo operatore, preferenze Dashboard, percorsi cartelle, chiavi API e catalogo modelli), mai sincronizzato su SharePoint.

## 2. Contratti condivisi (`engine/core/`)
- `engine/core/schemas.py`: contratti tipizzati (`CalendarEvent`, `EventAuditInfo`, `RoomConfig`, `DashboardAlert`, `AcroFormField`, `OcrPageResult`, 23 `OFFICIAL_ROOMS`).
- `engine/core/p7m.py`: sbustamento centralizzato `.p7m` / `.pdf.p7m` (DER, BER a lunghezza indefinita, PEM, Base64 e buste multi-strato) senza alterare i file firmati su disco.
- `engine/core/ai_adapter.py`: adapter compatto multi-provider con cache SHA-256 su disco (`Sha256DiskCache`) e 5 fallback semantici (`match_room_name`, `extract_calendar_events`, `detect_implicit_form_fields`, `resolve_pagopa_layout`, `refine_ocr_content`).

## 3. Navigazione `STRUMENTI` vs `FUNZIONI` e persistenza `keep-alive`
- **Strumenti standalone (`STRUMENTI`)**: `pdfa`, `ocr`, `redact`, `edit-pdf`, `qr`, `calendar` mantengono il ciclo di vita standard con `unmount` al cambio scheda (`App.tsx`).
- **Funzioni d'ufficio (`FUNZIONI`)**: `trasparenza`, `affidamenti5k`, `spazi`, `palestre`, `manifestazioni` sono registrate in `OFFICE_FUNCTIONS` (`modern-react/src/RoleKeepAliveHost.tsx`) e montate dentro `RoleKeepAliveHost` (`App.tsx` traccia `mountedRoles`).
  - Dopo il primo mount, le Funzioni vengono nascoste via `display: none` / `hidden` senza `unmount` al cambio scheda o apertura temporanea di uno strumento.
  - È **vietato** interrompere chiamate API o task asincroni al cambio scheda tramite `AbortController` o cleanup distruttivi legati alla visibilità della scheda.
  - I task asincroni in background segnalano lo stato alla barra laterale tramite `onActivityChange` (`RoleActivityState`).
- **Keep-alive interno ai workspace**: `ManifestazioniWorkspace.tsx` applica lo stesso schema `display: none` / `hidden` ai sotto-strumenti interni `CalendarTool` (`mountedCalendar`) e `CalendarStatsTool` (`mountedStats`), inoltrando `onBusyChange` verso `onActivityChange`.

## 4. Dashboard Home e sicurezza all'avvio
- **Dashboard Home (`modern-react/src/DashboardHome.tsx`, `dashboardConfig.ts`)**: macro-funzioni ordinabili, nascondibili e ridimensionabili per singolo PC (`config_store` preferences) con aggregazione degli alert `DashboardAlert` per priorità.
- **Sicurezza all'avvio (`engine/startup_safety.py`, `StartupSafetyModals.tsx`, `OperatorProfileModal.tsx`)**: validazione esistenza fisica dei percorsi SharePoint, blocco versioni obsolete tramite `min_required_version`, migrazioni incrementali idempotenti, spostamento guidato di file legacy in `_archivio_obsoleti/` e configurazione iniziale del profilo operatore locale.
