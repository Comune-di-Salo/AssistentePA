"""Assistente normativo Trasparenza PA integrato in Assistente PA.

Supporta configurazione multi-chiave e multi-provider (Google Gemini, Anthropic Claude,
OpenAI, OpenRouter, Groq, xAI) con ordine di fallback automatico o personalizzato,
tracciamento live di provider/modello/fase in corso e messaggi di errore discorsivi.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import Lock

import pymupdf

import config_store

ENGINE_DIR = Path(__file__).resolve().parent
DEFAULT_MD_PATH = ENGINE_DIR / "prompts" / "normativa_trasparenza_pa.md"
CUSTOM_MD_FILENAME = "normativa_trasparenza_pa.md"

TIMEOUT_API_MS = 180_000
MAX_TENTATIVI_PER_MODELLO = 2
MAX_INLINE_PDF_BYTES = 18 * 1024 * 1024
MAX_TEXT_CHARS = 100_000
MAX_VISION_PAGES = 6

OPENAI_COMPAT_ENDPOINTS: dict[str, str] = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "xai": "https://api.x.ai/v1/chat/completions",
    "custom": "https://api.openai.com/v1/chat/completions",
}

_UNAVAILABLE_MODELS: set[tuple[str, str]] = set()
_CACHE_LOCK = Lock()
# Cache locale dell'estrazione PDF (evita di rileggere il PDF ad ogni turno)
_DOC_EXTRACT_CACHE: dict[str, tuple[str, bool, list[tuple[str, bytes, str]], list[str]]] = {}
# Cache file caricati una sola volta tramite Gemini Files API: (key_hash, doc_sha) -> file_uri
_UPLOADED_FILE_URIS: dict[tuple[str, str], str] = {}
_FILES_API_UNSUPPORTED_KEYS: set[str] = set()

_ACTIVITY_LOCK = Lock()
_AI_ACTIVITY: dict = {
    "active": False,
    "role": "",
    "action": "",
    "provider": "",
    "model": "",
    "phase": "",
    "attempt": 0,
    "totalPlanned": 0,
    "steps": [],
}

_NET_LOCK = Lock()
_NET_CACHE: dict = {"online": True, "checkedAt": 0.0}
_NET_TTL_SEC = 8.0


def check_internet_connection(force: bool = False) -> dict:
    """Verifica rapida e non invasiva della raggiungibilità di internet."""
    now = time.time()
    with _NET_LOCK:
        if not force and _NET_CACHE["checkedAt"] > 0 and (now - _NET_CACHE["checkedAt"]) < _NET_TTL_SEC:
            return dict(_NET_CACHE)

    online = False
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 443), ("huggingface.co", 443)):
        try:
            with socket.create_connection((host, port), timeout=1.5):
                online = True
                break
        except OSError:
            continue

    result = {"online": online, "checkedAt": time.time()}
    with _NET_LOCK:
        _NET_CACHE.update(result)
    return result


def get_ai_activity() -> dict:
    with _ACTIVITY_LOCK:
        snap = dict(_AI_ACTIVITY)
        snap["steps"] = list(_AI_ACTIVITY.get("steps") or ())
        return snap


def _start_ai_activity(role: str, action: str, phase: str) -> None:
    with _ACTIVITY_LOCK:
        _AI_ACTIVITY.update({
            "active": True,
            "role": role,
            "action": action,
            "provider": "",
            "model": "",
            "phase": phase,
            "attempt": 0,
            "totalPlanned": 0,
            "steps": [phase],
        })


def _update_ai_activity(
    *,
    provider: str | None = None,
    model: str | None = None,
    phase: str | None = None,
    attempt: int | None = None,
    total_planned: int | None = None,
    append_step: str | None = None,
) -> None:
    with _ACTIVITY_LOCK:
        if provider is not None:
            _AI_ACTIVITY["provider"] = provider
        if model is not None:
            _AI_ACTIVITY["model"] = model
        if phase is not None:
            _AI_ACTIVITY["phase"] = phase
        if attempt is not None:
            _AI_ACTIVITY["attempt"] = attempt
        if total_planned is not None:
            _AI_ACTIVITY["totalPlanned"] = total_planned
        if append_step:
            steps = list(_AI_ACTIVITY.get("steps") or ())
            if not steps or steps[-1] != append_step:
                steps.append(append_step)
            _AI_ACTIVITY["steps"] = steps[-8:]


def _finish_ai_activity(phase: str = "") -> None:
    with _ACTIVITY_LOCK:
        _AI_ACTIVITY["active"] = False
        if phase:
            _AI_ACTIVITY["phase"] = phase


def clear_document_cache() -> None:
    """Pulisce le cache di sessione quando viene caricato un nuovo PDF."""
    with _CACHE_LOCK:
        _DOC_EXTRACT_CACHE.clear()
        _UPLOADED_FILE_URIS.clear()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _paths_fingerprint(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode("utf-8", errors="ignore"))
        h.update(b"\x00")
        if p.is_file():
            h.update(p.read_bytes())
        h.update(b"\x01")
    return h.hexdigest()


def get_custom_md_path() -> Path:
    return config_store.get_custom_prompts_dir() / CUSTOM_MD_FILENAME


def load_normativa_md() -> dict:
    """Restituisce il contenuto del file .md operativo (personalizzato o predefinito)."""
    custom = get_custom_md_path()
    if custom.is_file():
        text = custom.read_text(encoding="utf-8")
        return {
            "content": text,
            "customized": True,
            "path": str(custom),
            "defaultPath": str(DEFAULT_MD_PATH),
        }
    text = DEFAULT_MD_PATH.read_text(encoding="utf-8")
    return {
        "content": text,
        "customized": False,
        "path": str(DEFAULT_MD_PATH),
        "defaultPath": str(DEFAULT_MD_PATH),
    }


def save_normativa_md(content: str) -> dict:
    cleaned = str(content or "").strip()
    if not cleaned:
        raise ValueError("Il contenuto delle istruzioni normative non può essere vuoto")
    target = get_custom_md_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(cleaned + "\n", encoding="utf-8")
    return load_normativa_md()


def reset_normativa_md() -> dict:
    custom = get_custom_md_path()
    if custom.is_file():
        custom.unlink(missing_ok=True)
    return load_normativa_md()


def build_system_instruction(md_content: str | None = None) -> str:
    md_text = md_content if md_content is not None else load_normativa_md()["content"]
    return (
        "Sei un esperto di diritto amministrativo italiano, trasparenza (D.Lgs. 33/2013), "
        "contratti pubblici (D.Lgs. 36/2023), Terzo Settore (D.Lgs. 117/2017), incentivi tecnici "
        "e ordinamento degli enti locali (TUEL).\n"
        "Attieniti rigorosamente alla base normativa seguente e cita sempre le norme e le delibere ANAC pertinenti:\n\n"
        f"{md_text}\n\n"
        "Regole di risposta:\n"
        "1. Indica a quale PROCEDIMENTO fa riferimento il documento caricato.\n"
        "2. Dichiara in modo netto SE VA PUBBLICATO IN AMMINISTRAZIONE TRASPARENTE oppure NO "
        "(ad es.: richiesta di liquidazione incentivi tecnici del RUP ex art. 45 D.Lgs. 36/2023 è atto "
        "istruttorio interno e NON va pubblicata; contributi/vantaggi economici > € 1.000/anno solare al "
        "medesimo beneficiario vanno pubblicati PRIMA della liquidazione come condizione legale di efficacia "
        "ex art. 26 c. 3 D.Lgs. 33/2013; vietati i dati identificativi di persone fisiche per disagio "
        "economico-sociale o salute ex art. 26 c. 4 D.Lgs. 33/2013 e art. 9 GDPR).\n"
        "3. Indica DOVE VA PUBBLICATO (sezione e sottosezione esatta di Amministrazione Trasparente) e "
        "SE VA AGGANCIATO a un provvedimento, convenzione, scheda o CIG già pubblicato.\n"
        "4. Fornisci l'ELENCO PUNTUALE di tutto e solo ciò che deve essere presente in Amministrazione "
        "Trasparente per quel procedimento/sezione, con i riferimenti normativi.\n"
        "5. Evidenzia in una breve sezione finale le azioni operative sul file (conversione PDF/A se non "
        "conforme e anonimizzazione/oscuramento dati personali o eccedenti ex art. 5 GDPR / art. 26 c. 4 D.Lgs. 33/2013).\n"
        "6. Non inventare dati assenti dal documento; segnala eventuali verifiche o documenti mancanti.\n"
    )


def extract_pdf_contents(
    paths: list[Path | str], max_chars: int = MAX_TEXT_CHARS
) -> tuple[str, bool, list[tuple[str, bytes, str]], list[str]]:
    """Estrae testo dai PDF (con cache per contenuto) o prepara i PDF multimodali."""
    path_objs = [Path(p) for p in paths]
    fp = f"{_paths_fingerprint(path_objs)}:{max_chars}"
    with _CACHE_LOCK:
        cached = _DOC_EXTRACT_CACHE.get(fp)
    if cached is not None:
        return cached

    parti_testo: list[str] = []
    pdf_multimodali: list[tuple[str, bytes, str]] = []
    avvisi: list[str] = []

    for path in path_objs:
        nome = path.name
        try:
            with pymupdf.open(path) as doc:
                txt = "\n".join(page.get_text("text") for page in doc).strip()
        except Exception as exc:
            avvisi.append(f"Impossibile aprire '{nome}': {exc}")
            continue

        if len(txt) >= 30:
            parti_testo.append(f"=== FILE: {nome} ===\n{txt}")
        else:
            try:
                raw = path.read_bytes()
                if len(raw) <= MAX_INLINE_PDF_BYTES:
                    pdf_multimodali.append((nome, raw, _sha256_bytes(raw)))
                    if txt:
                        parti_testo.append(f"=== FILE (scansione/multimodale): {nome} ===\n{txt}")
                else:
                    avvisi.append(
                        f"'{nome}' sembra una scansione senza testo selezionabile e supera il limite di "
                        f"{MAX_INLINE_PDF_BYTES // (1024 * 1024)} MB per l'invio diretto."
                    )
            except Exception as exc:
                avvisi.append(f"Impossibile leggere '{nome}': {exc}")

    testo_completo = "\n\n".join(parti_testo)
    troncato = len(testo_completo) > max_chars
    result = (testo_completo[:max_chars], troncato, pdf_multimodali, avvisi)
    with _CACHE_LOCK:
        if len(_DOC_EXTRACT_CACHE) >= 6:
            _DOC_EXTRACT_CACHE.clear()
        _DOC_EXTRACT_CACHE[fp] = result
    return result


# --------------------------------------------------------------------------- #
# Classificazione errori e spiegazione discorsiva per l'utente
# --------------------------------------------------------------------------- #
def _errore_connessione_offline(err_str: str) -> bool:
    u = err_str.upper()
    return any(
        ind in u
        for ind in (
            "GETADDRINFO FAILED",
            "NAMERESOLUTIONERROR",
            "TEMPORARY FAILURE IN NAME RESOLUTION",
            "NO ROUTE TO HOST",
            "NETWORK IS UNREACHABLE",
            "FAILED TO ESTABLISH A NEW CONNECTION",
            "NODENAME NOR SERVNAME",
            "ERRNO 11001",
            "ERRNO 11002",
        )
    )


def _errore_autenticazione(err_str: str) -> bool:
    u = err_str.upper()
    return any(
        ind in u
        for ind in (
            "API_KEY_INVALID",
            "API KEY NOT VALID",
            "INVALID API KEY",
            "INVALID_API_KEY",
            "INCORRECT API KEY",
            "AUTHENTICATION_ERROR",
            "INVALID X-API-KEY",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
            "HTTP 401",
            "401 UNAUTHORIZED",
            "HTTP 403",
            "403 FORBIDDEN",
        )
    )


def _errore_credito_esaurito(err_str: str) -> bool:
    u = err_str.upper()
    return any(
        ind in u
        for ind in (
            "INSUFFICIENT_QUOTA",
            "CREDIT BALANCE IS TOO LOW",
            "BILLING",
            "PAYMENT REQUIRED",
            "HTTP 402",
            "EXCEEDED YOUR CURRENT QUOTA",
        )
    )


def _errore_quota_giornaliera(err_str: str) -> bool:
    u = err_str.upper()
    if "429" not in u and "RESOURCE_EXHAUSTED" not in u and "RATE_LIMIT" not in u:
        return False
    if any(
        ind in u
        for ind in ("PERDAY", "PER DAY", "DAILY", "GENERATEREQUESTSPERDAY", "FREE_TIER_REQUESTS", "INSUFFICIENT_QUOTA")
    ):
        return True
    m = re.search(r"RETRYDELAY['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)S", u)
    return bool(m and float(m.group(1)) > 300)


def _errore_modello_inesistente(err_str: str) -> bool:
    u = err_str.upper()
    return ("404" in u or "NOT_FOUND" in u or "MODEL_NOT_FOUND" in u) and ("MODEL" in u or "NOT FOUND" in u or "DOES NOT EXIST" in u)


def _errore_thinking_non_supportato(err_str: str) -> bool:
    u = err_str.upper()
    return ("400" in u or "INVALID_ARGUMENT" in u) and "THINKING" in u


def _errore_temporaneo(err_str: str) -> bool:
    u = err_str.upper()
    return any(
        s in u
        for s in (
            "429",
            "500",
            "502",
            "503",
            "504",
            "529",
            "OVERLOADED",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "RATE_LIMIT",
            "DEADLINE_EXCEEDED",
            "TIMEOUT",
            "TIMED OUT",
            "CONNECTION",
            "RESET BY PEER",
        )
    )


def _spiega_errore_discorsivo(err_str: str) -> str:
    u = (err_str or "").upper()
    if _errore_connessione_offline(err_str):
        return "non è stato possibile raggiungere il server del provider (probabile assenza di connessione internet o blocco di rete/firewall)"
    if _errore_credito_esaurito(err_str):
        return "il credito o la quota di fatturazione associata a questa chiave API risulta esaurito"
    if _errore_autenticazione(err_str):
        return "la chiave API è stata rifiutata (potrebbe essere errata, scaduta o priva dei permessi richiesti)"
    if _errore_modello_inesistente(err_str):
        return "il modello indicato non è disponibile o non è abilitato per questa chiave API"
    if "429" in u or "RESOURCE_EXHAUSTED" in u or "RATE_LIMIT" in u:
        return "è stato raggiunto il limite temporaneo o giornaliero di richieste consentite dal provider"
    if "TIMEOUT" in u or "TIMED OUT" in u or "DEADLINE_EXCEEDED" in u or "504" in u:
        return "il server non ha risposto entro il tempo massimo di attesa (timeout)"
    if any(code in u for code in ("500", "502", "503", "529", "OVERLOADED", "UNAVAILABLE")):
        return "il servizio del provider è temporaneamente sovraccarico o non disponibile"
    clean = re.sub(r"\s+", " ", (err_str or "")).strip()
    if len(clean) > 160:
        clean = clean[:157] + "…"
    return f"il provider ha restituito un errore imprevisto ({clean or 'nessun dettaglio'})"


def _build_discursive_failure_message(attempts: list[dict]) -> str:
    if not attempts:
        return (
            "Non è stato possibile ottenere una risposta dall'AI perché non risulta alcun modello compatibile "
            "con le chiavi API configurate. Apri Impostazioni per aggiungere una chiave API valida o verificare "
            "l'ordine di fallback dei modelli."
        )
    if all(_errore_connessione_offline(a.get("rawError", "")) for a in attempts):
        return (
            "Non è stato possibile contattare nessun servizio AI perché il computer sembra offline o la rete "
            "sta bloccando le connessioni verso i provider esterni. Verifica la connessione internet e riprova: "
            "tutti gli strumenti locali (PDF/A, oscuramento Rizzo PII, divisione PDF e QR Code) restano comunque utilizzabili."
        )

    lines = [
        "Non è stato possibile ottenere una risposta dall'AI dopo aver provato tutti i modelli configurati nell'ordine di fallback:",
        "",
    ]
    for item in attempts:
        key_hint = f" [{item['keyMasked']}]" if item.get("keyMasked") else ""
        lines.append(f"- **{item['providerLabel']} (`{item['model']}`)**{key_hint}: {item['reason']}.")
    lines.extend([
        "",
        "**Cosa puoi fare:** controlla la validità delle chiavi API e l'ordine di fallback in **Impostazioni**, "
        "aggiungi una chiave di riserva di un altro provider oppure riprova tra qualche minuto se si tratta di un limite temporaneo.",
    ])
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Driver HTTP per i diversi provider AI (Gemini, Anthropic, OpenAI-compat)
# --------------------------------------------------------------------------- #
def _resolve_uploaded_pdf_uri(client, api_key: str, pdf_bytes: bytes, doc_sha: str, display_name: str) -> str | None:
    """Carica il PDF una sola volta tramite Files API e riusa il file URI nei turni successivi."""
    key_hash = _sha256_bytes(api_key.encode("utf-8"))[:16]
    cache_key = (key_hash, doc_sha)
    with _CACHE_LOCK:
        if key_hash in _FILES_API_UNSUPPORTED_KEYS:
            return None
        existing = _UPLOADED_FILE_URIS.get(cache_key)
    if existing:
        return existing

    try:
        uploaded = client.files.upload(
            file=io.BytesIO(pdf_bytes),
            config={"mime_type": "application/pdf", "display_name": display_name[:80]},
        )
        uri = getattr(uploaded, "uri", None)
        if uri:
            with _CACHE_LOCK:
                _UPLOADED_FILE_URIS[cache_key] = uri
            return uri
    except Exception:
        with _CACHE_LOCK:
            _FILES_API_UNSUPPORTED_KEYS.add(key_hash)
    return None


def _call_gemini_sdk(
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
    thinking_level: str | None,
) -> str:
    from google import genai
    from google.genai import types

    cfg_kwargs: dict = {"system_instruction": system_instruction}
    if thinking_level:
        cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=thinking_level)

    with genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=TIMEOUT_API_MS),
    ) as client:
        contents = []
        for msg in messages:
            parts = []
            for part in msg["parts"]:
                if "text" in part:
                    parts.append(types.Part.from_text(text=part["text"]))
                elif "pdf_bytes" in part:
                    uri = _resolve_uploaded_pdf_uri(
                        client,
                        api_key,
                        part["pdf_bytes"],
                        part.get("doc_sha") or _sha256_bytes(part["pdf_bytes"]),
                        part.get("display_name") or "documento.pdf",
                    )
                    if uri:
                        parts.append(types.Part.from_uri(file_uri=uri, mime_type="application/pdf"))
                    else:
                        parts.append(types.Part.from_bytes(data=part["pdf_bytes"], mime_type="application/pdf"))
            contents.append(types.Content(role=msg["role"], parts=parts))

        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
        return (resp.text or "").strip() or "(Nessuna risposta testuale restituita dal modello.)"


def _call_gemini_rest(
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
    thinking_level: str | None,
) -> str:
    """Fallback HTTP REST senza dipendenze esterne se `google-genai` non è installato."""
    payload_contents = []
    for msg in messages:
        parts = []
        for part in msg["parts"]:
            if "text" in part:
                parts.append({"text": part["text"]})
            elif "pdf_bytes" in part:
                parts.append({
                    "inlineData": {
                        "mimeType": "application/pdf",
                        "data": base64.b64encode(part["pdf_bytes"]).decode("ascii"),
                    }
                })
        payload_contents.append({"role": msg["role"], "parts": parts})

    body: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": payload_contents,
    }
    if thinking_level:
        body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": thinking_level.upper()}}

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_API_MS / 1000) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

    candidates = data.get("candidates") or []
    if not candidates:
        return "(Nessuna risposta testuale restituita dal modello.)"
    parts_out = (candidates[0].get("content") or {}).get("parts") or []
    texts = [p.get("text", "") for p in parts_out if isinstance(p, dict) and p.get("text") and not p.get("thought")]
    return ("\n".join(texts)).strip() or "(Nessuna risposta testuale restituita dal modello.)"


def _invoke_gemini_once(
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
    thinking_level: str | None,
) -> str:
    try:
        import google.genai  # noqa: F401
        has_sdk = True
    except Exception:
        has_sdk = False

    if has_sdk:
        return _call_gemini_sdk(api_key, model, messages, system_instruction, thinking_level)
    return _call_gemini_rest(api_key, model, messages, system_instruction, thinking_level)


def _invoke_anthropic_once(
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
) -> str:
    ant_messages = []
    for msg in messages:
        role = "assistant" if msg["role"] in ("model", "assistant", "ai") else "user"
        content_blocks = []
        for part in msg["parts"]:
            if "text" in part and part["text"]:
                content_blocks.append({"type": "text", "text": part["text"]})
            elif "pdf_bytes" in part:
                content_blocks.append({
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.b64encode(part["pdf_bytes"]).decode("ascii"),
                    },
                })
        if content_blocks:
            ant_messages.append({"role": role, "content": content_blocks})

    body = {
        "model": model,
        "max_tokens": 4096,
        "system": system_instruction,
        "messages": ant_messages,
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_API_MS / 1000) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

    blocks = data.get("content") or []
    texts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text" and b.get("text")]
    return ("\n".join(texts)).strip() or "(Nessuna risposta testuale restituita dal modello.)"


def _pdf_bytes_to_png_data_urls(pdf_bytes: bytes, max_pages: int = MAX_VISION_PAGES) -> list[str]:
    urls: list[str] = []
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for idx in range(min(doc.page_count, max_pages)):
                page = doc[idx]
                scale = min(1.5, 1100 / max(page.rect.width, 1.0))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
                urls.append(f"data:image/png;base64,{b64}")
    except Exception:
        pass
    return urls


def _invoke_openai_compat_once(
    provider: str,
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
) -> str:
    endpoint = OPENAI_COMPAT_ENDPOINTS.get(provider, OPENAI_COMPAT_ENDPOINTS["openai"])
    supports_vision = provider in ("openai", "openrouter", "xai")
    oai_messages: list[dict] = [{"role": "system", "content": system_instruction}]
    for msg in messages:
        role = "assistant" if msg["role"] in ("model", "assistant", "ai") else "user"
        has_pdf = any("pdf_bytes" in p for p in msg["parts"])
        if has_pdf and supports_vision and role == "user":
            blocks: list[dict] = []
            for part in msg["parts"]:
                if "text" in part and part["text"]:
                    blocks.append({"type": "text", "text": part["text"]})
                elif "pdf_bytes" in part:
                    for data_url in _pdf_bytes_to_png_data_urls(part["pdf_bytes"]):
                        blocks.append({"type": "image_url", "image_url": {"url": data_url}})
            oai_messages.append({"role": role, "content": blocks})
        else:
            joined = "\n\n".join(p["text"] for p in msg["parts"] if "text" in p and p["text"])
            if has_pdf and not supports_vision:
                joined += "\n\n[Nota: il PDF è una scansione senza testo selezionabile; questo modello supporta solo testo.]"
            oai_messages.append({"role": role, "content": joined})

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://github.com/Comune-di-Salo/AssistentePA"
        headers["X-Title"] = "Assistente PA"

    body = {"model": model, "messages": oai_messages}
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_API_MS / 1000) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

    choices = data.get("choices") or []
    if not choices:
        return "(Nessuna risposta testuale restituita dal modello.)"
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, list):
        texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("text")]
        return ("\n".join(texts)).strip() or "(Nessuna risposta testuale restituita dal modello.)"
    return str(content or "").strip() or "(Nessuna risposta testuale restituita dal modello.)"


def _invoke_provider_once(
    provider: str,
    api_key: str,
    model: str,
    messages: list[dict],
    system_instruction: str,
    thinking_level: str | None,
) -> str:
    if provider == "gemini":
        return _invoke_gemini_once(api_key, model, messages, system_instruction, thinking_level)
    if provider == "anthropic":
        return _invoke_anthropic_once(api_key, model, messages, system_instruction)
    return _invoke_openai_compat_once(provider, api_key, model, messages, system_instruction)


def _build_execution_plan(
    api_key: str | None = None,
    models: list[str] | None = None,
) -> list[dict]:
    """Costruisce la sequenza ordinata di (provider, providerLabel, key, keyMasked, model)."""
    if api_key is not None and api_key.strip():
        det_provider, det_label = config_store.detect_provider_from_key(api_key.strip())
        eff_keys = [{
            "id": "override",
            "provider": det_provider if det_provider != "custom" else "gemini",
            "providerLabel": det_label if det_provider != "custom" else config_store.get_provider_label("gemini"),
            "key": api_key.strip(),
        }]
    else:
        eff_keys = config_store.get_effective_api_keys()

    if not eff_keys:
        raise ValueError(
            "Nessuna chiave API configurata. Aggiungi almeno una chiave API in Impostazioni "
            "(oppure nel pannello Trasparenza) per attivare l'analisi normativa AI e la chat guidata."
        )

    configured_models = list(models) if models else config_store.get_effective_ai_models()
    if not configured_models:
        configured_models = config_store.build_auto_fallback_models(eff_keys)

    keys_by_provider: dict[str, list[dict]] = {}
    for k in eff_keys:
        keys_by_provider.setdefault(k["provider"], []).append(k)

    plan: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    primary_provider = eff_keys[0]["provider"]

    for raw_model in configured_models:
        clean_model = config_store.strip_provider_prefix(raw_model)
        if not clean_model:
            continue
        provider = config_store.detect_provider_from_model(raw_model, fallback_provider=primary_provider)
        matching_keys = keys_by_provider.get(provider)
        if not matching_keys and provider == "custom":
            matching_keys = eff_keys[:1]
        if not matching_keys:
            continue
        for key_entry in matching_keys:
            sig = (key_entry["id"], clean_model)
            if sig in seen_pairs:
                continue
            seen_pairs.add(sig)
            plan.append({
                "provider": key_entry["provider"],
                "providerLabel": key_entry["providerLabel"],
                "key": key_entry["key"],
                "keyId": key_entry["id"],
                "keyMasked": config_store.mask_api_key(key_entry["key"]),
                "model": clean_model,
            })

    # Se la lista personalizzata non combaciava con nessuna chiave, usa comunque i default delle chiavi inserite
    if not plan:
        for key_entry in eff_keys:
            for m in config_store.default_models_for_provider(key_entry["provider"]):
                plan.append({
                    "provider": key_entry["provider"],
                    "providerLabel": key_entry["providerLabel"],
                    "key": key_entry["key"],
                    "keyId": key_entry["id"],
                    "keyMasked": config_store.mask_api_key(key_entry["key"]),
                    "model": m,
                })

    return plan


def generate_gemini_response(
    messages: list[dict],
    thinking_level: str = "high",
    api_key: str | None = None,
    models: list[str] | None = None,
    system_instruction: str | None = None,
    role: str = "trasparenza",
    action_label: str = "Elaborazione risposta AI",
) -> tuple[str, str, str]:
    """Esegue la chiamata AI scorrendo i modelli/provider in ordine di fallback.

    Restituisce `(testo, modello_usato, provider_label)`.
    """
    plan = _build_execution_plan(api_key=api_key, models=models)
    active_plan = [p for p in plan if (p["keyId"], p["model"]) not in _UNAVAILABLE_MODELS]
    if not active_plan:
        _UNAVAILABLE_MODELS.clear()
        active_plan = list(plan)

    sys_inst = system_instruction if system_instruction is not None else build_system_instruction()
    attempts: list[dict] = []
    failed_auth_keys: set[str] = set()

    total_planned = len(active_plan)
    for idx, step in enumerate(active_plan, 1):
        provider = step["provider"]
        provider_label = step["providerLabel"]
        modello = step["model"]
        key_id = step["keyId"]

        if key_id in failed_auth_keys:
            continue

        phase_msg = (
            f"{action_label}: invio richiesta a {provider_label} ({modello})"
            + (f" — tentativo {idx} di {total_planned}" if total_planned > 1 else "")
            + "…"
        )
        _update_ai_activity(
            provider=provider_label,
            model=modello,
            phase=phase_msg,
            attempt=idx,
            total_planned=total_planned,
            append_step=f"Interrogazione {provider_label} · modello {modello}",
        )

        usa_thinking = bool(thinking_level) and provider == "gemini"
        for tentativo in range(1, MAX_TENTATIVI_PER_MODELLO + 1):
            try:
                testo = _invoke_provider_once(
                    provider,
                    step["key"],
                    modello,
                    messages,
                    sys_inst,
                    thinking_level if usa_thinking else None,
                )
                _update_ai_activity(
                    provider=provider_label,
                    model=modello,
                    phase=f"Risposta ricevuta da {provider_label} ({modello}).",
                    append_step=f"Risposta completata con {provider_label} · {modello}",
                )
                return testo, modello, provider_label
            except Exception as exc:
                err_str = str(exc)

                if usa_thinking and _errore_thinking_non_supportato(err_str):
                    usa_thinking = False
                    try:
                        testo = _invoke_provider_once(provider, step["key"], modello, messages, sys_inst, None)
                        _update_ai_activity(
                            provider=provider_label,
                            model=modello,
                            phase=f"Risposta ricevuta da {provider_label} ({modello}).",
                            append_step=f"Risposta completata con {provider_label} · {modello}",
                        )
                        return testo, modello, provider_label
                    except Exception as exc2:
                        err_str = str(exc2)

                if _errore_connessione_offline(err_str):
                    attempts.append({
                        "provider": provider,
                        "providerLabel": provider_label,
                        "model": modello,
                        "keyMasked": step["keyMasked"],
                        "reason": _spiega_errore_discorsivo(err_str),
                        "rawError": err_str,
                    })
                    raise RuntimeError(_build_discursive_failure_message(attempts)) from exc

                if _errore_autenticazione(err_str) or _errore_credito_esaurito(err_str):
                    failed_auth_keys.add(key_id)
                    reason = _spiega_errore_discorsivo(err_str)
                    attempts.append({
                        "provider": provider,
                        "providerLabel": provider_label,
                        "model": modello,
                        "keyMasked": step["keyMasked"],
                        "reason": reason,
                        "rawError": err_str,
                    })
                    _update_ai_activity(
                        append_step=f"{provider_label} ({modello}) non disponibile: passo al fallback successivo…",
                    )
                    break

                if _errore_quota_giornaliera(err_str) or _errore_modello_inesistente(err_str):
                    _UNAVAILABLE_MODELS.add((key_id, modello))
                    reason = _spiega_errore_discorsivo(err_str)
                    attempts.append({
                        "provider": provider,
                        "providerLabel": provider_label,
                        "model": modello,
                        "keyMasked": step["keyMasked"],
                        "reason": reason,
                        "rawError": err_str,
                    })
                    _update_ai_activity(
                        append_step=f"{provider_label} ({modello}) non disponibile: passo al fallback successivo…",
                    )
                    break

                if _errore_temporaneo(err_str) and tentativo < MAX_TENTATIVI_PER_MODELLO:
                    _update_ai_activity(
                        phase=f"{provider_label} ({modello}) temporaneamente occupato: nuovo tentativo tra poco…",
                    )
                    time.sleep(1.5 * tentativo)
                    continue

                attempts.append({
                    "provider": provider,
                    "providerLabel": provider_label,
                    "model": modello,
                    "keyMasked": step["keyMasked"],
                    "reason": _spiega_errore_discorsivo(err_str),
                    "rawError": err_str,
                })
                _update_ai_activity(
                    append_step=f"{provider_label} ({modello}) non ha risposto: passo al fallback successivo…",
                )
                break

    raise RuntimeError(_build_discursive_failure_message(attempts))


generate_ai_response = generate_gemini_response


def _unpack_ai_result(res) -> tuple[str, str, str]:
    if isinstance(res, tuple) and len(res) >= 3:
        return str(res[0]), str(res[1]), str(res[2])
    if isinstance(res, tuple) and len(res) == 2:
        text, model = str(res[0]), str(res[1])
        return text, model, config_store.get_provider_label_for_model(model)
    raise RuntimeError("Risposta interna del motore AI non valida.")


def _build_document_parts(
    testo_doc: str, pdf_multimodali: list[tuple[str, bytes, str]], intestazione: str
) -> list[dict]:
    parts: list[dict] = [{"text": intestazione}]
    if testo_doc:
        parts.append({"text": f"Testo estratto:\n{testo_doc}"})
    for nome, raw, sha in pdf_multimodali:
        parts.append({"text": f"Documento PDF allegato (analisi visiva/OCR): {nome}"})
        parts.append({"pdf_bytes": raw, "doc_sha": sha, "display_name": nome})
    return parts


def _technical_checks_note(pdfa_info: dict | None, pii_summary: dict | None) -> str:
    lines: list[str] = []
    if pdfa_info:
        if pdfa_info.get("isPdfa"):
            lines.append(f"- Verifica formato PDF/A locale: conforme ({pdfa_info.get('label', 'PDF/A')}).")
        else:
            lines.append(
                f"- Verifica formato PDF/A locale: NON conforme PDF/A ({pdfa_info.get('summary', 'conversione richiesta')})."
            )
        if pdfa_info.get("hasSignatures"):
            lines.append("- Presenza firma digitale nel file: attenzione, eventuali modifiche o conversioni possono invalidare la firma.")
    if pii_summary:
        total = int(pii_summary.get("total", 0))
        by_tag = pii_summary.get("byTag") or {}
        if total > 0:
            tags_desc = ", ".join(f"{tag}: {cnt}" for tag, cnt in sorted(by_tag.items()))
            lines.append(
                f"- Controllo preliminare privacy (Rizzo PII locale): rilevati {total} possibili dati personali/sensibili ({tags_desc})."
            )
        else:
            lines.append("- Controllo preliminare privacy (Rizzo PII locale): nessun dato personale evidente rilevato automaticamente (verificare comunque manualmente).")
        if pii_summary.get("ocrMissingForScanned"):
            lines.append("- Nota OCR: il documento contiene pagine scansionate non lette con OCR locale; verifica visivamente eventuali dati personali.")
    if not lines:
        return ""
    return "\n\nEsiti controlli tecnici automatici eseguiti in locale sul file:\n" + "\n".join(lines)


def analyze_document_trasparenza(
    pdf_paths: list[Path | str],
    pdfa_info: dict | None = None,
    pii_summary: dict | None = None,
    api_key: str | None = None,
) -> dict:
    """Esegue l'analisi normativa completa sul PDF caricato."""
    _start_ai_activity(
        role="trasparenza",
        action="Analisi normativa D.Lgs. 33/2013",
        phase="Lettura documento PDF e caricamento base normativa (.md)…",
    )
    try:
        paths = [Path(p) for p in pdf_paths]
        nomi = [p.name for p in paths]
        testo_doc, troncato, pdf_multimodali, avvisi = extract_pdf_contents(paths)
        if not testo_doc and not pdf_multimodali:
            detail = " ".join(avvisi) if avvisi else "Nessun contenuto leggibile trovato nel PDF caricato."
            raise ValueError(detail)

        intestazione = (
            f"File caricati: {', '.join(nomi)}\n\n"
            "Analizza integralmente i documenti forniti (testo e/o PDF allegati) e rispondi strutturando chiaramente:\n"
            "1. Procedimento\n"
            "2. Va pubblicato in Amministrazione Trasparente? (Sì / No / Caso specifico e motivazione)\n"
            "3. Dove va pubblicato e se va agganciato a un provvedimento/convenzione/scheda/CIG esistente\n"
            "4. Elenco puntuale di tutto e solo ciò che deve esserci in Trasparenza (con riferimenti normativi)\n"
            "5. Verifica formato PDF/A e necessità di anonimizzazione/oscuramento dati personali prima della pubblicazione"
            + _technical_checks_note(pdfa_info, pii_summary)
        )
        parts = _build_document_parts(testo_doc, pdf_multimodali, intestazione)
        messages = [{"role": "user", "parts": parts}]
        analysis, model_used, provider_used = _unpack_ai_result(
            generate_gemini_response(
                messages,
                thinking_level="high",
                api_key=api_key,
                role="trasparenza",
                action_label="Analisi normativa D.Lgs. 33/2013",
            )
        )
        return {
            "analysis": analysis,
            "model": model_used,
            "provider": provider_used,
            "truncated": troncato,
            "multimodal": [name for name, _, _ in pdf_multimodali],
            "warnings": avvisi,
        }
    finally:
        _finish_ai_activity()


def chat_trasparenza(
    pdf_paths: list[Path | str],
    history: list[dict],
    initial_analysis: str,
    pdfa_info: dict | None = None,
    pii_summary: dict | None = None,
    api_key: str | None = None,
) -> dict:
    """Risponde nella chat guidata di Trasparenza mantenendo documento, .md e cronologia."""
    _start_ai_activity(
        role="trasparenza",
        action="Risposta nella chat Trasparenza",
        phase="Preparazione contesto documento e domanda per l'AI…",
    )
    try:
        paths = [Path(p) for p in pdf_paths]
        testo_doc, _, pdf_multimodali, avvisi = extract_pdf_contents(paths)
        if not testo_doc and not pdf_multimodali:
            detail = " ".join(avvisi) if avvisi else "Carica prima un documento PDF valido."
            raise ValueError(detail)

        turni_validi: list[tuple[str, str]] = []
        i = 0
        while i < len(history):
            item = history[i] if isinstance(history[i], dict) else {}
            ruolo = item.get("role", "")
            msg = str(item.get("text", "")).strip()
            if ruolo in ("user", "tu") and msg:
                if i + 1 < len(history) and (history[i + 1].get("role") in ("ai", "model")):
                    ai_msg = str(history[i + 1].get("text", "")).strip()
                    if ai_msg:
                        turni_validi.append(("user", msg))
                        turni_validi.append(("model", ai_msg))
                    i += 2
                elif i == len(history) - 1:
                    turni_validi.append(("user", msg))
                    i += 1
                else:
                    i += 1
            else:
                i += 1

        if not turni_validi or turni_validi[-1][0] != "user":
            raise ValueError("Inserisci una domanda valida per la chat.")

        recenti = turni_validi[-11:]
        if recenti and recenti[0][0] != "user":
            recenti = recenti[1:]

        doc_header = "DOCUMENTO CARICATO:" + _technical_checks_note(pdfa_info, pii_summary)
        doc_parts = _build_document_parts(testo_doc, pdf_multimodali, doc_header)
        cleaned_analysis = (initial_analysis or "").strip()
        if cleaned_analysis:
            messages = [
                {"role": "user", "parts": doc_parts},
                {"role": "model", "parts": [{"text": cleaned_analysis}]},
            ]
            for role, text in recenti:
                messages.append({"role": role, "parts": [{"text": text}]})
        else:
            first_role, first_msg = recenti[0]
            messages = [
                {"role": first_role, "parts": doc_parts + [{"text": f"DOMANDA UTENTE:\n{first_msg}"}]},
            ]
            for role, text in recenti[1:]:
                messages.append({"role": role, "parts": [{"text": text}]})

        reply, model_used, provider_used = _unpack_ai_result(
            generate_gemini_response(
                messages,
                thinking_level="medium",
                api_key=api_key,
                role="trasparenza",
                action_label="Risposta nella chat Trasparenza",
            )
        )
        return {
            "reply": reply,
            "model": model_used,
            "provider": provider_used,
        }
    finally:
        _finish_ai_activity()
