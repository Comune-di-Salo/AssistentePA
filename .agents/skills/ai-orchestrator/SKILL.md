---
name: ai-orchestrator
description: >-
  Two-level Deterministic -> AI orchestration, compact model selection,
  multi-provider fallback/retry, SHA-256 disk caching, and layer separation
  rules. Activate when adding or modifying AI calls, prompts,
  engine/core/ai_adapter.py, engine/trasparenza_assistant.py, or
  engine/config_store.py.
---

# AI Orchestrator (`ai-orchestrator`)

Prima di aggiungere o modificare chiamate AI, prompt o logica di fallback/cache, leggi la specifica completa:
- [ai_orchestrator.md](../../../docs/skills/ai_orchestrator.md)

## Invarianti chiave

1. **Pattern a 2 livelli (Deterministico → AI)**: esegui sempre prima parser nativi, regex/checksum, geometria ORB, fuzzy match e OCR ONNX locale; invia all'AI solo testo estratto e solo su bassa confidenza, input non strutturati o chat/analisi normativa.
2. **Scelta dei modelli**: usa modelli compatti/veloci (`Flash`/`Mini`/`Haiku`/`8B` da `config_store.PROVIDER_CATALOG`) per estrazioni JSON strutturate; riserva i modelli superiori a Trasparenza PA e analisi complesse.
3. **Timeout, retry e sicurezza chiavi**: rispetta `TIMEOUT_API_MS`, ritenta (`MAX_TENTATIVI_PER_MODELLO = 2`) solo su errori transitori, gestisci `_UNAVAILABLE_MODELS` / `_AI_ACTIVITY` e **non loggare mai** chiavi API in chiaro.
4. **Cache SHA-256 e separazione dei layer**: riusa la cache SHA-256 su disco per evitare OCR/upload/chiamate API duplicate e mantieni tutte le chiamate AI isolate nell'adapter centralizzato (`engine/core/ai_adapter.py` / `trasparenza_assistant.py`).
