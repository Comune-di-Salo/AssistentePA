---
name: calendar-sync
description: >-
  Shared SharePoint Calendar storage, event JSON schema, operator audit, dual
  export window (6 months + YYYY/), room reports, and startup safety rules.
  Activate when modifying engine/calendar_*.py, engine/startup_safety.py,
  CalendarTool.tsx, CalendarDownloadModal.tsx, or OperatorProfileModal.tsx.
---

# Calendar Sync & Storage (`calendar-sync`)

Prima di modificare logica di sincronizzazione, schemi eventi, report sale o UI del Calendario, leggi la specifica completa:
- [calendar_sync.md](../../../docs/skills/calendar_sync.md)

## Invarianti chiave

1. **1 JSON per evento su SharePoint**: gli eventi risiedono in `_dati_calendario/eventi/<id>.json` e non scadono né vengono eliminati automaticamente per decorrenza temporale.
2. **Audit locale escluso dagli export**: `created_by` e `updated_by` vanno mostrati solo in app (Vista Elenco e dettaglio evento) e rigorosamente rimossi tramite `_strip_audit_from_events()` da tutti i file esportati/condivisi.
3. **Doppia finestra export**: cartella principale = finestra mobile **da oggi a +6 mesi**; sottocartelle `YYYY/` = intero anno solare (`01/01`–`31/12`).
4. **Report sale e protezione secondaria**:
   - *Centro Sociale* (`split_rooms: True`): fogli/sezioni separati per ciascuna sala interna, e nella destinazione secondaria dedicata i file sono protetti in sola lettura con verifica hash SHA-256 (`detect_secondary_tampering()`).
   - *Sala Provveditori* (`split_rooms: False`): unico file aggregato nella cartella report sale principale.
5. **Sicurezza SharePoint e compatibilità**:
   - Non cancellare mai silenziosamente file/cartelle legacy su SharePoint (proponi spostamento guidato in `_archivio_obsoleti/`).
   - Se cambi schema `.json` o logica sync, applica la regola `min_required_version` (`release-protocol`) e scrivi migrazioni idempotenti.
