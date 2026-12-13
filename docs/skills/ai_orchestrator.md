# Skill: AI Orchestrator (`ai_orchestrator`)

## 1. Pattern unico a 2 livelli (Deterministico -> AI)
- **Livello 1 — Deterministico / Regex / Locale (sempre prioritario)**:
  - Eseguire sempre prima parser nativi (CSV, ICS/RRULE, JSON, XML, XLSX/DOCX tabellari), regex + checksum (`pii_detectors.py`, `motore_pdf.py`), geometria ORB (`motore_moduli.py`), fuzzy match (`resolve_space_name` >= 0.90) e OCR ONNX locale (`pii_ocr.py`).
  - Per i PDF destinati ad estrazione dati (es. `calendar_importers.py`), eseguire **sempre** prima l'estrazione testo o `pii_ocr` locale e inviare all'AI solo il testo estratto.
- **Livello 2 — Fallback AI centralizzato**:
  - Attivare solo quando il Livello 1 produce bassa confidenza, input non strutturati, spazi ambigui (`0.70 <= score < 0.90`) o task di analisi normativa/chat (`trasparenza_assistant.py`).

## 2. Scelta dei modelli e formati
- Usare **modelli veloci/compatti** (tier Flash / Mini / Haiku / 8B dal catalogo `config_store.PROVIDER_CATALOG`) per task strutturati (estrazione JSON calendario, classificazione, disambiguazione campi) imponendo schema JSON rigido e temperatura bassa.
- Riservare i modelli di fascia superiore all'assistente normativo Trasparenza PA e all'analisi documentale complessa.

## 3. Gestione timeout, retry e fallback multi-provider
- Rispettare i timeout configurati (`TIMEOUT_API_MS` in `trasparenza_assistant.py`).
- Retry limitati (`MAX_TENTATIVI_PER_MODELLO = 2`) **solo** su errori transitori di rete/rate-limit (429/5xx/timeout).
- Su errori permanenti (chiave non valida, modello non disponibile), marcare il modello in `_UNAVAILABLE_MODELS` e passare al modello/provider successivo nella catena configurata in `config_store`.
- Aggiornare sempre lo stato live `_AI_ACTIVITY` per la UI e **non loggare mai** chiavi API in chiaro.

## 4. Caching su hash SHA-256
- Calcolare l'hash **SHA-256** sui byte del file/testo elaborato (combinato con `key_hash` o parametri rilevanti) per memorizzare in cache locale:
  - Estrazioni testo/immagini PDF (`_DOC_EXTRACT_CACHE`)
  - URI caricati su Gemini Files API (`_UPLOADED_FILE_URIS`)
  - Risultati strutturati AI idempotenti, evitando OCR, upload e chiamate API duplicate sullo stesso documento.

## 5. Separazione dei layer
- Mantenere tutte le chiamate HTTP/SDK verso provider AI dentro un adapter centralizzato; UI (`modern-react/src/`) e motori deterministici puri non devono invocare direttamente endpoint esterni.
