"""Adapter AI centralizzato con cache deterministica SHA-256 su disco.

Centralizza tutte le invocazioni AI di fallback semantico in Assistente PA:
- ``extract_calendar_events`` — estrazione eventi strutturati da testo/file non standard
- ``match_room_name`` — disambiguazione semantica spazi su anagrafica ufficiale
- ``detect_implicit_form_fields`` — rilevazione campi AcroForm impliciti su moduli PDF
- ``resolve_pagopa_layout`` — recupero layout/campi PagoPA su modelli non standard
- ``refine_ocr_content`` — pulizia e normalizzazione di output OCR a bassa confidenza

Usa una cache locale persistente su disco basata su SHA-256 per evitare chiamate
ripetute e rielaborazioni OCR su documenti già analizzati, privilegia modelli
compatti/veloci per task strutturati e gestisce errori/quote con fallback silenzioso.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Mapping, Sequence

from .schemas import AcroFormField, OcrPageResult, normalize_room_key

COMPACT_MODEL_TOKENS = ("flash", "mini", "haiku", "8b", "instant", "lite", "hydrogen")
DEFAULT_CACHE_SCHEMA_VERSION = "v1"

_SAFE_NS_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _import_config_store():
    try:
        import config_store  # type: ignore

        return config_store
    except ImportError:  # pragma: no cover
        from engine import config_store  # type: ignore

        return config_store


def _import_trasparenza_assistant():
    try:
        import trasparenza_assistant  # type: ignore

        return trasparenza_assistant
    except ImportError:  # pragma: no cover
        from engine import trasparenza_assistant  # type: ignore

        return trasparenza_assistant


def compute_sha256(data: bytes | str) -> str:
    """Calcola l'impronta SHA-256 esadecimale di byte o testo UTF-8."""
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    return hashlib.sha256(raw).hexdigest()


def build_cache_key(
    namespace: str,
    payload: bytes | str,
    params: Mapping[str, Any] | None = None,
    *,
    schema_version: str = DEFAULT_CACHE_SCHEMA_VERSION,
) -> str:
    """Costruisce una chiave SHA-256 deterministica combinando payload, parametri e versione."""
    payload_sha = compute_sha256(payload)
    canonical_params = json.dumps(params or {}, sort_keys=True, ensure_ascii=False, default=str)
    combined = f"{namespace}|{schema_version}|{payload_sha}|{canonical_params}".encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def _sanitize_namespace(namespace: str) -> str:
    cleaned = _SAFE_NS_RE.sub("_", str(namespace or "default").strip()).strip("_")
    return cleaned or "default"


class Sha256DiskCache:
    """Cache JSON persistente su disco sharded per hash SHA-256."""

    def __init__(self, root_dir: Path | str | None = None) -> None:
        self._explicit_root = Path(root_dir) if root_dir is not None else None
        self._lock = Lock()

    @property
    def root_dir(self) -> Path:
        if self._explicit_root is not None:
            return self._explicit_root
        env_dir = (os.getenv("ASSISTENTE_PA_AI_CACHE_DIR") or "").strip()
        if env_dir:
            return Path(env_dir)
        cfg = _import_config_store()
        return Path(cfg.get_data_dir()) / "ai_cache"

    def _entry_path(self, namespace: str, cache_key: str) -> Path:
        ns = _sanitize_namespace(namespace)
        key = re.sub(r"[^a-fA-F0-9]", "", str(cache_key or ""))
        if len(key) < 8:
            key = compute_sha256(str(cache_key))
        return self.root_dir / ns / key[:2].lower() / f"{key.lower()}.json"

    def get(self, namespace: str, cache_key: str) -> Any | None:
        """Restituisce il valore deserializzato dalla cache o ``None`` se assente/corrotto."""
        path = self._entry_path(namespace, cache_key)
        with self._lock:
            if not path.is_file():
                return None
            try:
                envelope = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(envelope, dict) or "value" not in envelope:
                    return None
                return envelope["value"]
            except Exception:
                return None

    def set(
        self,
        namespace: str,
        cache_key: str,
        value: Any,
        *,
        meta: Mapping[str, Any] | None = None,
    ) -> Path:
        """Salva atomicamente un valore JSON-serializzabile nella cache su disco."""
        path = self._entry_path(namespace, cache_key)
        envelope = {
            "key": cache_key,
            "namespace": _sanitize_namespace(namespace),
            "createdAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            "meta": dict(meta or {}),
            "value": value,
        }
        raw = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                tmp.write_bytes(raw)
                os.replace(tmp, path)
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
        return path

    def get_or_compute(
        self,
        namespace: str,
        payload: bytes | str,
        compute_fn: Callable[[], Any],
        *,
        params: Mapping[str, Any] | None = None,
        schema_version: str = DEFAULT_CACHE_SCHEMA_VERSION,
        use_cache: bool = True,
    ) -> tuple[Any, bool]:
        """Recupera dalla cache oppure calcola, salva e restituisce `(valore, cache_hit)`."""
        key = build_cache_key(namespace, payload, params=params, schema_version=schema_version)
        if use_cache:
            cached = self.get(namespace, key)
            if cached is not None:
                return cached, True
        value = compute_fn()
        if use_cache and value is not None:
            self.set(namespace, key, value, meta={"schemaVersion": schema_version})
        return value, False

    def invalidate(self, namespace: str, cache_key: str) -> bool:
        """Rimuove una singola voce dalla cache."""
        path = self._entry_path(namespace, cache_key)
        with self._lock:
            if path.is_file():
                path.unlink(missing_ok=True)
                return True
            return False

    def clear(self, namespace: str | None = None) -> int:
        """Svuota l'intera cache o uno specifico namespace, restituendo i file rimossi."""
        with self._lock:
            target = self.root_dir / _sanitize_namespace(namespace) if namespace else self.root_dir
            if not target.exists():
                return 0
            count = sum(1 for p in target.rglob("*.json") if p.is_file())
            shutil.rmtree(target, ignore_errors=True)
            return count

    def stats(self, namespace: str | None = None) -> dict[str, Any]:
        """Restituisce conteggio voci e dimensione su disco della cache."""
        target = self.root_dir / _sanitize_namespace(namespace) if namespace else self.root_dir
        if not target.exists():
            return {"rootDir": str(self.root_dir), "entries": 0, "bytes": 0}
        files = [p for p in target.rglob("*.json") if p.is_file()]
        total_bytes = sum(p.stat().st_size for p in files)
        return {"rootDir": str(self.root_dir), "entries": len(files), "bytes": total_bytes}

    def get_cached_ocr(self, file_bytes: bytes, preset: str, page: int | None = None) -> dict[str, Any] | None:
        """Recupera un risultato OCR su disco indicizzato per SHA-256 del PDF e preset."""
        key = build_cache_key("ocr", file_bytes, params={"preset": preset, "page": page})
        cached = self.get("ocr", key)
        return cached if isinstance(cached, dict) else None

    def set_cached_ocr(self, file_bytes: bytes, preset: str, result: Mapping[str, Any], page: int | None = None) -> Path:
        """Memorizza su disco un risultato OCR per evitare rielaborazioni future."""
        key = build_cache_key("ocr", file_bytes, params={"preset": preset, "page": page})
        return self.set("ocr", key, dict(result), meta={"preset": preset, "page": page})


_DEFAULT_CACHE = Sha256DiskCache()


def get_default_cache() -> Sha256DiskCache:
    """Restituisce l'istanza condivisa della cache SHA-256 su disco."""
    return _DEFAULT_CACHE


def _is_compact_model(model_name: str) -> bool:
    low = str(model_name or "").strip().lower()
    return any(tok in low for tok in COMPACT_MODEL_TOKENS)


def select_compact_models(configured_models: Sequence[str] | None = None) -> list[str]:
    """Ordina i modelli configurati privilegiando quelli compatti/veloci per task strutturati."""
    if configured_models is None:
        cfg = _import_config_store()
        models = list(cfg.get_effective_ai_models())
    else:
        models = [str(m).strip() for m in configured_models if str(m).strip()]

    compact: list[str] = []
    heavy: list[str] = []
    seen: set[str] = set()
    for m in models:
        if m in seen:
            continue
        seen.add(m)
        if _is_compact_model(m):
            compact.append(m)
        else:
            heavy.append(m)
    return compact + heavy


def _extract_json_payload(raw_text: str) -> Any:
    """Estrae in sicurezza un oggetto o array JSON dalla risposta testuale AI."""
    cleaned = str(raw_text or "").strip()
    if not cleaned:
        raise ValueError("Risposta AI vuota")
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    start_candidates = [idx for idx in (cleaned.find("{"), cleaned.find("[")) if idx >= 0]
    if not start_candidates:
        raise ValueError("Nessun JSON valido individuato nella risposta AI")
    start = min(start_candidates)
    end_brace = cleaned.rfind("}")
    end_brack = cleaned.rfind("]")
    end = max(end_brace, end_brack)
    if end <= start:
        raise ValueError("Struttura JSON incompleta nella risposta AI")
    return json.loads(cleaned[start : end + 1])


def _safe_error_reason(exc: Exception) -> str:
    """Rimuove eventuali frammenti sensibili dai messaggi di errore AI."""
    msg = str(exc or "").strip()
    msg = re.sub(r"(AIza|sk-[a-zA-Z0-9_-]*|gsk_|xai-)[A-Za-z0-9_-]+", "[REDACTED_KEY]", msg)
    return msg[:300]


def _check_online() -> bool:
    ta = _import_trasparenza_assistant()
    net = ta.check_internet_connection()
    return bool(net.get("online", True))


def _call_ai_backend(
    messages: list[dict[str, Any]],
    *,
    thinking_level: str,
    models: list[str] | None,
    system_instruction: str,
    role: str,
    action_label: str,
) -> tuple[str, str, str]:
    ta = _import_trasparenza_assistant()
    return ta.generate_gemini_response(
        messages,
        thinking_level=thinking_level,
        models=models,
        system_instruction=system_instruction,
        role=role,
        action_label=action_label,
    )


def _invoke_structured_json(
    prompt: str,
    *,
    system_instruction: str,
    role: str,
    action_label: str,
    thinking_level: str = "low",
    silent_fallback: bool = True,
) -> tuple[Any | None, str, str, str]:
    """Esegue una chiamata AI compatta con fallback silenzioso su errori/quote."""
    cfg = _import_config_store()
    if not cfg.get_effective_api_keys():
        msg = "Nessuna chiave API configurata per il fallback AI."
        if silent_fallback:
            return None, "", "", msg
        raise ValueError(msg)

    if not _check_online():
        msg = "Connessione internet non disponibile per il fallback AI."
        if silent_fallback:
            return None, "", "", msg
        raise RuntimeError(msg)

    compact_models = select_compact_models()
    try:
        raw_text, model_used, provider_used = _call_ai_backend(
            [{"role": "user", "parts": [{"text": prompt}]}],
            thinking_level=thinking_level,
            models=compact_models or None,
            system_instruction=system_instruction,
            role=role,
            action_label=action_label,
        )
        parsed = _extract_json_payload(raw_text)
        return parsed, str(model_used or ""), str(provider_used or ""), ""
    except Exception as exc:
        reason = _safe_error_reason(exc)
        if silent_fallback:
            return None, "", "", reason
        raise RuntimeError(reason) from exc


def _space_names(spaces: Sequence[Mapping[str, Any] | str]) -> list[str]:
    names: list[str] = []
    for item in spaces:
        if isinstance(item, Mapping):
            nm = str(item.get("name") or "").strip()
        else:
            nm = str(getattr(item, "name", item) or "").strip()
        if nm:
            names.append(nm)
    return names


def match_room_name(
    raw_room: str,
    spaces: Sequence[Mapping[str, Any] | str],
    *,
    use_cache: bool = True,
    silent_fallback: bool = True,
    cache: Sha256DiskCache | None = None,
) -> str:
    """Disambigua un nome di spazio/sala ambiguo contro l'anagrafica ufficiale."""
    clean_raw = re.sub(r"\s+", " ", str(raw_room or "")).strip()
    names = _space_names(spaces)
    if not clean_raw or not names:
        return ""

    # Corrispondenza esatta deterministica prima della cache/AI
    raw_key = normalize_room_key(clean_raw)
    for nm in names:
        if normalize_room_key(nm) == raw_key:
            return nm

    disk_cache = cache or _DEFAULT_CACHE
    cache_key = build_cache_key("match_room_name", clean_raw.lower(), params={"spaces": names})
    if use_cache:
        cached = disk_cache.get("match_room_name", cache_key)
        if isinstance(cached, dict) and "room" in cached:
            return str(cached["room"] or "")

    prompt = (
        "Associa il nome di luogo indicato a UNA voce dell'elenco ufficiale degli spazi, "
        "oppure rispondi con {\"room\": \"\"} se nessuna è plausibile.\n"
        f"Luogo: {clean_raw}\nElenco: {json.dumps(names, ensure_ascii=False)}\n"
        'Rispondi esclusivamente con JSON valido: {"room": "<nome_esatto_o_vuoto>"}.'
    )
    payload, model_used, provider_used, _err = _invoke_structured_json(
        prompt,
        system_instruction="Sei un normalizzatore rigoroso di nomi sale comunali. Restituisci solo JSON.",
        role="calendario",
        action_label="Normalizzazione spazio",
        silent_fallback=silent_fallback,
    )
    matched = ""
    if isinstance(payload, Mapping):
        cand = str(payload.get("room") or "").strip()
        cand_key = normalize_room_key(cand)
        for nm in names:
            if normalize_room_key(nm) == cand_key and cand_key:
                matched = nm
                break
    elif isinstance(payload, str):
        cand_key = normalize_room_key(payload)
        for nm in names:
            if normalize_room_key(nm) == cand_key and cand_key:
                matched = nm
                break

    if use_cache and model_used:
        disk_cache.set(
            "match_room_name",
            cache_key,
            {"room": matched},
            meta={"model": model_used, "provider": provider_used},
        )
    return matched


def extract_calendar_events(
    text_or_bytes: str | bytes,
    spaces: Sequence[Mapping[str, Any] | str],
    *,
    filename: str = "",
    source_kind: str = "pdf",
    today_iso: str | None = None,
    use_cache: bool = True,
    silent_fallback: bool = True,
    cache: Sha256DiskCache | None = None,
) -> dict[str, Any]:
    """Estrae eventi calendario strutturati in JSON con caching deterministico SHA-256."""
    text = (
        text_or_bytes.decode("utf-8", errors="replace")
        if isinstance(text_or_bytes, (bytes, bytearray))
        else str(text_or_bytes or "")
    )
    clean_text = text.strip()
    if not clean_text:
        return {"events": [], "modelUsed": "", "providerUsed": "", "cached": False, "error": ""}

    names = _space_names(spaces)
    ref_day = today_iso or dt.date.today().isoformat()
    disk_cache = cache or _DEFAULT_CACHE
    cache_key = build_cache_key(
        "extract_calendar_events",
        clean_text,
        params={"spaces": names, "sourceKind": source_kind, "today": ref_day},
    )
    if use_cache:
        cached = disk_cache.get("extract_calendar_events", cache_key)
        if isinstance(cached, dict) and isinstance(cached.get("events"), list):
            return {**cached, "cached": True}

    system_instruction = (
        "Sei un estrattore rigoroso di eventi per il Calendario condiviso di un Comune italiano.\n"
        'Restituisci ESCLUSIVAMENTE JSON valido della forma {"events": [ ... ]}.\n'
        "SCARTA numeri di protocollo, intestazioni/firme di lettere, formule di cortesia, codici fiscali e campi estranei.\n"
        "Non inventare mai eventi, date o orari assenti dal testo.\n"
        "Campi per evento: title, startDate (YYYY-MM-DD), endDate (YYYY-MM-DD), startTime (HH:MM o ''), "
        "endTime (HH:MM o ''), openingTime, extended (bool), space (scegli dall'elenco se possibile), "
        "backupSpace, category, nature, visibility, tags, organizer, status, ancRequested (bool), "
        "ancNotes, description, internalNotes.\n"
        f"Elenco spazi ufficiali: {json.dumps(names, ensure_ascii=False)}\n"
        f"Data di riferimento (solo se manca l'anno): {ref_day}."
    )
    prompt = f"File sorgente: {filename or source_kind}\n\nTesto estratto:\n{clean_text[:16000]}"
    payload, model_used, provider_used, err = _invoke_structured_json(
        prompt,
        system_instruction=system_instruction,
        role="calendario",
        action_label="Estrazione eventi calendario",
        silent_fallback=silent_fallback,
    )
    events: list[dict[str, Any]] = []
    if isinstance(payload, Mapping) and isinstance(payload.get("events"), list):
        events = [dict(item) for item in payload["events"] if isinstance(item, Mapping)]
    elif isinstance(payload, list):
        events = [dict(item) for item in payload if isinstance(item, Mapping)]

    result = {
        "events": events,
        "modelUsed": model_used,
        "providerUsed": provider_used,
        "cached": False,
        "error": err,
    }
    if use_cache and model_used and not err:
        disk_cache.set(
            "extract_calendar_events",
            cache_key,
            {"events": events, "modelUsed": model_used, "providerUsed": provider_used, "error": ""},
            meta={"filename": filename},
        )
    return result


def detect_implicit_form_fields(
    page_text: str,
    *,
    page: int = 1,
    layout_blocks: Sequence[Mapping[str, Any]] | None = None,
    page_size: tuple[float, float] = (595.0, 842.0),
    use_cache: bool = True,
    silent_fallback: bool = True,
    cache: Sha256DiskCache | None = None,
) -> list[AcroFormField]:
    """Individua campi modulo impliciti (righe/caselle compilabili) su pagina PDF e li valida."""
    clean_text = str(page_text or "").strip()
    if not clean_text and not layout_blocks:
        return []

    disk_cache = cache or _DEFAULT_CACHE
    cache_key = build_cache_key(
        "detect_implicit_form_fields",
        clean_text,
        params={"page": page, "layoutBlocks": list(layout_blocks or []), "pageSize": list(page_size)},
    )
    if use_cache:
        cached = disk_cache.get("detect_implicit_form_fields", cache_key)
        if isinstance(cached, list):
            out: list[AcroFormField] = []
            for item in cached:
                try:
                    out.append(AcroFormField.from_dict(item))
                except Exception:
                    continue
            return out

    prompt = (
        f"Pagina {page} (dimensioni pt: {page_size[0]}x{page_size[1]}).\n"
        "Individua i campi compilabili impliciti (es. nome, cognome, codice fiscale, data, firma, caselle di spunta) "
        "con coordinate normalizzate [x0, y0, x1, y1] in [0, 1].\n"
        'Restituisci solo JSON: {"fields": [{"fieldType": "text|checkbox|radio|signature|date|dropdown|multiline", '
        '"page": 1, "bbox": [0.1, 0.2, 0.5, 0.24], "label": "...", "confidence": 0.9, "required": false}]}.\n'
        f"Testo pagina:\n{clean_text[:10000]}"
    )
    if layout_blocks:
        prompt += f"\nBlocchi layout: {json.dumps(list(layout_blocks)[:60], ensure_ascii=False)}"

    payload, model_used, provider_used, err = _invoke_structured_json(
        prompt,
        system_instruction="Sei un analizzatore di moduli amministrativi PDF. Restituisci esclusivamente JSON.",
        role="pdf",
        action_label="Rilevamento campi modulo",
        silent_fallback=silent_fallback,
    )
    raw_fields: list[Any] = []
    if isinstance(payload, Mapping) and isinstance(payload.get("fields"), list):
        raw_fields = list(payload["fields"])
    elif isinstance(payload, list):
        raw_fields = list(payload)

    fields: list[AcroFormField] = []
    for item in raw_fields:
        if not isinstance(item, Mapping):
            continue
        candidate = dict(item)
        candidate.setdefault("page", page)
        candidate.setdefault("normalized", True)
        candidate["source"] = "ai"
        try:
            fields.append(AcroFormField.from_dict(candidate))
        except Exception:
            continue

    if use_cache and model_used and not err:
        disk_cache.set(
            "detect_implicit_form_fields",
            cache_key,
            [f.to_dict() for f in fields],
            meta={"model": model_used, "provider": provider_used},
        )
    return fields


def resolve_pagopa_layout(
    page_text: str,
    *,
    page: int = 1,
    text_blocks: Sequence[Mapping[str, Any]] | None = None,
    use_cache: bool = True,
    silent_fallback: bool = True,
    cache: Sha256DiskCache | None = None,
) -> dict[str, Any]:
    """Fallback semantico per avvisi pagoPA con layout non conforme alle coordinate fisse."""
    clean_text = str(page_text or "").strip()
    if not clean_text:
        return {
            "page": page,
            "destinatario": "",
            "codiceFiscale": "",
            "nome": "",
            "cognome": "",
            "confidence": 0.0,
            "modelUsed": "",
            "providerUsed": "",
            "cached": False,
        }

    disk_cache = cache or _DEFAULT_CACHE
    cache_key = build_cache_key(
        "resolve_pagopa_layout",
        clean_text,
        params={"page": page, "blocks": list(text_blocks or [])},
    )
    if use_cache:
        cached = disk_cache.get("resolve_pagopa_layout", cache_key)
        if isinstance(cached, dict):
            return {**cached, "cached": True}

    prompt = (
        f"Pagina avviso pagoPA #{page}.\n"
        "Estrai il destinatario dell'avviso (NON l'ente creditore), separando se possibile nome, cognome e "
        "codice fiscale (16 caratteri alfanumerici).\n"
        'Restituisci solo JSON: {"destinatario": "...", "nome": "...", "cognome": "...", '
        '"codiceFiscale": "...", "confidence": 0.0}.\n'
        f"Testo pagina:\n{clean_text[:8000]}"
    )
    if text_blocks:
        prompt += f"\nBlocchi testo: {json.dumps(list(text_blocks)[:40], ensure_ascii=False)}"

    payload, model_used, provider_used, err = _invoke_structured_json(
        prompt,
        system_instruction="Sei un estrattore rigoroso di intestazioni per avvisi pagoPA italiani. Solo JSON.",
        role="pagopa",
        action_label="Risoluzione layout pagoPA",
        silent_fallback=silent_fallback,
    )
    data = dict(payload) if isinstance(payload, Mapping) else {}
    cf = re.sub(r"\s+", "", str(data.get("codiceFiscale") or "")).upper()
    if cf and not re.fullmatch(r"[A-Z0-9]{16}", cf):
        cf = ""
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence", 0.0) or 0.0)))
    except (TypeError, ValueError):
        conf = 0.0

    result = {
        "page": page,
        "destinatario": str(data.get("destinatario") or "").strip(),
        "codiceFiscale": cf,
        "nome": str(data.get("nome") or "").strip(),
        "cognome": str(data.get("cognome") or "").strip(),
        "confidence": round(conf, 4),
        "modelUsed": model_used,
        "providerUsed": provider_used,
        "cached": False,
        "error": err,
    }
    if use_cache and model_used and not err:
        disk_cache.set(
            "resolve_pagopa_layout",
            cache_key,
            {k: v for k, v in result.items() if k != "cached"},
            meta={"model": model_used, "provider": provider_used},
        )
    return result


def refine_ocr_content(
    ocr_result: OcrPageResult | Mapping[str, Any],
    *,
    context_hint: str = "",
    use_cache: bool = True,
    silent_fallback: bool = True,
    cache: Sha256DiskCache | None = None,
) -> OcrPageResult:
    """Pulisce errori di lettura OCR su pagine scansionate a bassa confidenza tramite AI."""
    base = (
        ocr_result
        if isinstance(ocr_result, OcrPageResult)
        else OcrPageResult.from_dict(ocr_result)
    )
    if not base.text.strip():
        return base

    disk_cache = cache or _DEFAULT_CACHE
    cache_key = build_cache_key(
        "refine_ocr_content",
        base.text,
        params={"page": base.page, "hint": context_hint, "avgConfidence": base.avg_confidence},
    )
    if use_cache:
        cached = disk_cache.get("refine_ocr_content", cache_key)
        if isinstance(cached, dict):
            return OcrPageResult.from_dict(cached)

    prompt = (
        f"Pagina OCR #{base.page} (confidenza media locale: {base.avg_confidence:.2f}).\n"
        "Correggi solo evidenti refusi OCR (es. 0/O, 1/l, parole spezzate da a-capo) senza inventare o rimuovere dati.\n"
        'Restituisci solo JSON: {"text": "...", "confidence": 0.95, "warnings": []}.\n'
        + (f"Contesto: {context_hint}\n" if context_hint else "")
        + f"Testo OCR:\n{base.text[:12000]}"
    )
    payload, model_used, provider_used, err = _invoke_structured_json(
        prompt,
        system_instruction="Sei un correttore OCR conservativo per documenti amministrativi italiani. Solo JSON.",
        role="ocr",
        action_label="Raffinamento testo OCR",
        silent_fallback=silent_fallback,
    )
    if not isinstance(payload, Mapping) or not str(payload.get("text") or "").strip():
        return base

    try:
        new_conf = max(base.avg_confidence, min(1.0, float(payload.get("confidence", base.avg_confidence))))
    except (TypeError, ValueError):
        new_conf = base.avg_confidence

    refined = OcrPageResult(
        page=base.page,
        text=str(payload.get("text") or base.text),
        avg_confidence=new_conf,
        ai_fallback_used=True,
        needs_ai_fallback=False,
        engine=f"{base.engine}+ai",
        dpi=base.dpi,
        angle=base.angle,
        line_count=base.line_count,
        source_sha256=base.source_sha256,
        warnings=list(base.warnings) + [str(w) for w in (payload.get("warnings") or []) if str(w).strip()],
    )
    if use_cache and model_used and not err:
        disk_cache.set(
            "refine_ocr_content",
            cache_key,
            refined.to_dict(),
            meta={"model": model_used, "provider": provider_used},
        )
    return refined


__all__ = [
    "COMPACT_MODEL_TOKENS",
    "Sha256DiskCache",
    "build_cache_key",
    "compute_sha256",
    "detect_implicit_form_fields",
    "extract_calendar_events",
    "get_default_cache",
    "match_room_name",
    "refine_ocr_content",
    "resolve_pagopa_layout",
    "select_compact_models",
]
