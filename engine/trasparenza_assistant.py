"""Assistente normativo Trasparenza PA integrato in PDF Suite Desktop.

Porta la logica del progetto `trasparenza-pa` (base normativa `.md`, estrazione
testo/multimodale da PDF, analisi strutturata e chat guidata con Gemini), arricchita
con l'integrazione dei controlli locali su formato PDF/A e necessità di anonimizzazione.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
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

_UNAVAILABLE_MODELS: set[str] = set()
_CACHE_LOCK = Lock()
# Cache locale dell'estrazione PDF (evita di rileggere il PDF ad ogni turno)
_DOC_EXTRACT_CACHE: dict[str, tuple[str, bool, list[tuple[str, bytes, str]], list[str]]] = {}
# Cache file caricati una sola volta tramite Gemini Files API: (key_hash, doc_sha) -> file_uri
_UPLOADED_FILE_URIS: dict[tuple[str, str], str] = {}
_FILES_API_UNSUPPORTED_KEYS: set[str] = set()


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


def _errore_autenticazione(err_str: str) -> bool:
    u = err_str.upper()
    return any(
        ind in u
        for ind in (
            "API_KEY_INVALID",
            "API KEY NOT VALID",
            "INVALID API KEY",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
            "401 UNAUTHORIZED",
            "403 FORBIDDEN",
        )
    )


def _errore_quota_giornaliera(err_str: str) -> bool:
    u = err_str.upper()
    if "429" not in u and "RESOURCE_EXHAUSTED" not in u:
        return False
    if any(
        ind in u
        for ind in ("PERDAY", "PER DAY", "DAILY", "GENERATEREQUESTSPERDAY", "FREE_TIER_REQUESTS")
    ):
        return True
    m = re.search(r"RETRYDELAY['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)S", u)
    return bool(m and float(m.group(1)) > 300)


def _errore_modello_inesistente(err_str: str) -> bool:
    u = err_str.upper()
    return ("404" in u or "NOT_FOUND" in u) and ("MODEL" in u or "NOT FOUND" in u)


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
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "DEADLINE_EXCEEDED",
            "TIMEOUT",
            "TIMED OUT",
            "CONNECTION",
            "RESET BY PEER",
        )
    )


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


def generate_gemini_response(
    messages: list[dict],
    thinking_level: str = "high",
    api_key: str | None = None,
    models: list[str] | None = None,
    system_instruction: str | None = None,
) -> tuple[str, str]:
    effective_key = (api_key if api_key is not None else config_store.get_gemini_api_key()).strip()
    if not effective_key:
        raise ValueError(
            "Chiave API Gemini non configurata. Inseriscila in Impostazioni oppure nel pannello "
            "Trasparenza per attivare l'analisi normativa AI e la chat guidata."
        )

    configured_models = models or config_store.load_config().get("gemini_models") or list(config_store.DEFAULT_GEMINI_MODELS)
    active_models = [m for m in configured_models if m not in _UNAVAILABLE_MODELS]
    if not active_models:
        _UNAVAILABLE_MODELS.clear()
        active_models = list(configured_models)

    sys_inst = system_instruction if system_instruction is not None else build_system_instruction()
    ultimo_errore: Exception | None = None

    for modello in active_models:
        usa_thinking = bool(thinking_level)
        for tentativo in range(1, MAX_TENTATIVI_PER_MODELLO + 1):
            try:
                testo = _invoke_gemini_once(
                    effective_key,
                    modello,
                    messages,
                    sys_inst,
                    thinking_level if usa_thinking else None,
                )
                return testo, modello
            except Exception as exc:
                err_str = str(exc)
                ultimo_errore = exc

                if _errore_autenticazione(err_str):
                    raise RuntimeError(
                        f"Autenticazione API Gemini rifiutata su '{modello}': verifica la chiave API nelle Impostazioni. Dettaglio: {err_str}"
                    ) from exc

                if usa_thinking and _errore_thinking_non_supportato(err_str):
                    usa_thinking = False
                    try:
                        testo = _invoke_gemini_once(
                            effective_key, modello, messages, sys_inst, None
                        )
                        return testo, modello
                    except Exception as exc2:
                        err_str = str(exc2)
                        ultimo_errore = exc2
                        if _errore_autenticazione(err_str):
                            raise RuntimeError(
                                f"Autenticazione API Gemini rifiutata su '{modello}': verifica la chiave API. Dettaglio: {err_str}"
                            ) from exc2

                if _errore_quota_giornaliera(err_str) or _errore_modello_inesistente(err_str):
                    _UNAVAILABLE_MODELS.add(modello)
                    break

                if _errore_temporaneo(err_str) and tentativo < MAX_TENTATIVI_PER_MODELLO:
                    time.sleep(2 * tentativo)
                    continue

                break

    raise RuntimeError(
        f"Nessun modello Gemini disponibile ({', '.join(configured_models)}). Ultimo errore: {ultimo_errore}"
    )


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
    """Esegue l'analisi normativa completa sul PDF caricato (come `trasparenza-pa`)."""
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
    analysis, model_used = generate_gemini_response(
        messages, thinking_level="high", api_key=api_key
    )
    return {
        "analysis": analysis,
        "model": model_used,
        "truncated": troncato,
        "multimodal": [name for name, _, _ in pdf_multimodali],
        "warnings": avvisi,
    }


def chat_trasparenza(
    pdf_paths: list[Path | str],
    history: list[dict],
    initial_analysis: str,
    pdfa_info: dict | None = None,
    pii_summary: dict | None = None,
    api_key: str | None = None,
) -> dict:
    """Risponde nella chat guidata di Trasparenza mantenendo documento, .md e cronologia."""
    paths = [Path(p) for p in pdf_paths]
    testo_doc, _, pdf_multimodali, avvisi = extract_pdf_contents(paths)
    if not testo_doc and not pdf_multimodali:
        detail = " ".join(avvisi) if avvisi else "Carica prima un documento PDF valido."
        raise ValueError(detail)

    # Normalizza i turni (user/ai) esattamente come in Trasparenza PA.ipynb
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
        # Se l'analisi normativa è stata già generata, il documento è incluso una sola volta
        # nel turno iniziale seguito dal report e dai soli turni di chat successivi.
        messages = [
            {"role": "user", "parts": doc_parts},
            {"role": "model", "parts": [{"text": cleaned_analysis}]},
        ]
        for role, text in recenti:
            messages.append({"role": role, "parts": [{"text": text}]})
    else:
        # Chat diretta sul documento SENZA aver avviato l'analisi normativa:
        # il documento viene allegato una sola volta insieme alla prima domanda dell'utente.
        first_role, first_msg = recenti[0]
        messages = [
            {
                "role": first_role,
                "parts": doc_parts + [{"text": f"\n\nDOMANDA DELL'UTENTE SUL DOCUMENTO:\n{first_msg}"}],
            }
        ]
        for role, text in recenti[1:]:
            messages.append({"role": role, "parts": [{"text": text}]})

    reply, model_used = generate_gemini_response(
        messages, thinking_level="medium", api_key=api_key
    )
    return {"reply": reply, "model": model_used}
