"""Configurazione locale persistente per Assistente PA.

Salva le preferenze dell'utente (chiavi API AI multi-provider, ordine di fallback
modelli, opzioni OCR/PII, eventuali personalizzazioni dei file .md normativi)
nella cartella locale del profilo utente, senza mai scrivere segreti dentro la repository.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from threading import Lock

DEFAULT_GEMINI_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
]

PROVIDER_CATALOG: dict[str, dict] = {
    "gemini": {
        "label": "Google Gemini",
        "models": list(DEFAULT_GEMINI_MODELS),
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "models": [
            "claude-sonnet-4-5",
            "claude-3-7-sonnet-latest",
            "claude-3-5-haiku-latest",
        ],
    },
    "openai": {
        "label": "OpenAI",
        "models": [
            "gpt-4o",
            "gpt-4o-mini",
        ],
    },
    "openrouter": {
        "label": "OpenRouter",
        "models": [
            "google/gemini-2.5-flash",
            "anthropic/claude-3.5-sonnet",
            "openai/gpt-4o-mini",
        ],
    },
    "groq": {
        "label": "Groq",
        "models": [
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        ],
    },
    "xai": {
        "label": "xAI Grok",
        "models": [
            "grok-3-mini",
            "grok-2-latest",
        ],
    },
    "custom": {
        "label": "AI",
        "models": [],
    },
}

DEFAULT_PA_EXCLUDED_TAGS = ["AMOUNT", "DATE", "TIME", "DOCID", "ORG"]

DEFAULT_DASHBOARD_SECTIONS: tuple[str, ...] = (
    "calendario",
    "trasparenza",
    "affidamenti5k",
    "spazi",
    "palestre",
    "manifestazioni",
)
VALID_DASHBOARD_SIZES: tuple[str, ...] = ("compact", "normal", "wide")
_OPERATOR_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


def is_valid_operator_email(email: str) -> bool:
    """Verifica minima di validità del formato email dell'operatore."""
    return bool(_OPERATOR_EMAIL_RE.fullmatch(str(email or "").strip()))


def normalize_operator_profile(raw: dict | None) -> dict:
    """Normalizza i dati locali dell'operatore (Nome, Cognome, Email) senza credenziali."""
    src = raw if isinstance(raw, dict) else {}
    first_name = re.sub(r"\s+", " ", str(src.get("first_name") or src.get("firstName") or "")).strip()[:80]
    last_name = re.sub(r"\s+", " ", str(src.get("last_name") or src.get("lastName") or "")).strip()[:80]
    email = str(src.get("email") or "").strip().lower()[:160]
    full_name = f"{first_name} {last_name}".strip()
    configured = bool(first_name and last_name and is_valid_operator_email(email))
    return {
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "full_name": full_name,
        "configured": configured,
    }


def normalize_dashboard_prefs(raw: dict | None) -> dict:
    """Normalizza ordine, visibilità e dimensioni delle sezioni della Dashboard Home."""
    src = raw if isinstance(raw, dict) else {}
    valid_set = set(DEFAULT_DASHBOARD_SECTIONS)

    order: list[str] = []
    seen_order: set[str] = set()
    raw_order = src.get("order")
    if isinstance(raw_order, (list, tuple)):
        for item in raw_order:
            sec_id = str(item or "").strip()
            if sec_id in valid_set and sec_id not in seen_order:
                seen_order.add(sec_id)
                order.append(sec_id)
    for sec_id in DEFAULT_DASHBOARD_SECTIONS:
        if sec_id not in seen_order:
            seen_order.add(sec_id)
            order.append(sec_id)

    hidden: list[str] = []
    seen_hidden: set[str] = set()
    raw_hidden = src.get("hidden")
    if isinstance(raw_hidden, (list, tuple)):
        for item in raw_hidden:
            sec_id = str(item or "").strip()
            if sec_id in valid_set and sec_id not in seen_hidden:
                seen_hidden.add(sec_id)
                hidden.append(sec_id)

    raw_sizes = src.get("sizes") if isinstance(src.get("sizes"), dict) else {}
    sizes: dict[str, str] = {}
    for sec_id in DEFAULT_DASHBOARD_SECTIONS:
        val = str(raw_sizes.get(sec_id) or "normal").strip().lower()
        sizes[sec_id] = val if val in VALID_DASHBOARD_SIZES else "normal"

    return {
        "order": order,
        "hidden": hidden,
        "sizes": sizes,
    }

_LOCK = Lock()
_MIGRATED_DIRS: set[str] = set()


def detect_provider_from_key(api_key: str) -> tuple[str, str]:
    """Desume provider ID ed etichetta leggibile dal formato della chiave API."""
    k = (api_key or "").strip()
    if not k:
        return ("custom", PROVIDER_CATALOG["custom"]["label"])
    if k.startswith("sk-ant-"):
        return ("anthropic", PROVIDER_CATALOG["anthropic"]["label"])
    if k.startswith("sk-or-"):
        return ("openrouter", PROVIDER_CATALOG["openrouter"]["label"])
    if k.startswith("gsk_"):
        return ("groq", PROVIDER_CATALOG["groq"]["label"])
    if k.startswith("xai-"):
        return ("xai", PROVIDER_CATALOG["xai"]["label"])
    if k.startswith("AIza") or k.startswith("AQ."):
        return ("gemini", PROVIDER_CATALOG["gemini"]["label"])
    if k.startswith("sk-"):
        return ("openai", PROVIDER_CATALOG["openai"]["label"])
    return ("custom", PROVIDER_CATALOG["custom"]["label"])


def detect_provider_from_model(model_name: str, fallback_provider: str = "gemini") -> str:
    """Desume il provider da un nome modello (supporta anche prefisso `provider:model`)."""
    raw = (model_name or "").strip()
    if not raw:
        return fallback_provider
    if ":" in raw:
        prefix, _rest = raw.split(":", 1)
        p = prefix.strip().lower()
        if p in PROVIDER_CATALOG:
            return p
    low = raw.lower()
    if low.startswith("gemini") or low.startswith("models/gemini"):
        return "gemini"
    if low.startswith("claude"):
        return "anthropic"
    if "/" in raw:
        return "openrouter"
    if low.startswith("grok"):
        return "xai"
    if low.startswith(("gpt-", "chatgpt-", "o1", "o3", "o4")):
        return "openai"
    if low.startswith(("llama", "mixtral", "qwen", "gemma", "deepseek")):
        return "groq"
    return fallback_provider


def strip_provider_prefix(model_name: str) -> str:
    raw = (model_name or "").strip()
    if ":" in raw:
        prefix, rest = raw.split(":", 1)
        if prefix.strip().lower() in PROVIDER_CATALOG:
            return rest.strip()
    return raw


def get_provider_label(provider: str) -> str:
    return (PROVIDER_CATALOG.get((provider or "").lower()) or PROVIDER_CATALOG["custom"])["label"]


def get_provider_label_for_model(model_name: str, fallback_provider: str = "gemini") -> str:
    return get_provider_label(detect_provider_from_model(model_name, fallback_provider=fallback_provider))


def default_models_for_provider(provider: str) -> list[str]:
    entry = PROVIDER_CATALOG.get((provider or "").lower())
    return list(entry["models"]) if entry else []


def _make_key_id(key: str) -> str:
    return "key-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _normalize_key_entry(raw: dict) -> dict | None:
    if not isinstance(raw, dict):
        return None
    key_val = str(raw.get("key") or "").strip()
    if not key_val:
        return None
    det_provider, det_label = detect_provider_from_key(key_val)
    provider = str(raw.get("provider") or det_provider).strip().lower()
    if provider not in PROVIDER_CATALOG or (provider == "custom" and det_provider != "custom"):
        provider = det_provider
    label = get_provider_label(provider) if provider in PROVIDER_CATALOG else det_label
    return {
        "id": str(raw.get("id") or _make_key_id(key_val)),
        "provider": provider,
        "providerLabel": label,
        "key": key_val,
    }


def _env_api_keys() -> list[dict]:
    """Raccoglie eventuali chiavi API fornite via variabili d'ambiente."""
    specs = [
        ("ASSISTENTE_PA_AI_API_KEY", None),
        ("ASSISTENTE_PA_GEMINI_API_KEY", "gemini"),
        ("PDF_SUITE_GEMINI_API_KEY", "gemini"),
        ("GEMINI_API_KEY", "gemini"),
        ("ANTHROPIC_API_KEY", "anthropic"),
        ("OPENAI_API_KEY", "openai"),
        ("OPENROUTER_API_KEY", "openrouter"),
        ("GROQ_API_KEY", "groq"),
        ("XAI_API_KEY", "xai"),
    ]
    found: list[dict] = []
    seen_values: set[str] = set()
    for env_name, forced_provider in specs:
        val = (os.getenv(env_name) or "").strip()
        if not val or val in seen_values:
            continue
        seen_values.add(val)
        det_provider, _det_label = detect_provider_from_key(val)
        provider = det_provider if det_provider != "custom" else (forced_provider or "custom")
        found.append({
            "id": f"env-{env_name.lower()}",
            "provider": provider,
            "providerLabel": get_provider_label(provider),
            "key": val,
            "source": "env",
            "envName": env_name,
        })
    return found


def build_auto_fallback_models(keys: list[dict]) -> list[str]:
    """Costruisce automaticamente l'ordine di fallback partendo dalla prima chiave inserita."""
    models: list[str] = []
    seen: set[str] = set()
    for entry in keys:
        provider = entry.get("provider") or detect_provider_from_key(entry.get("key", ""))[0]
        for m in default_models_for_provider(provider):
            if m not in seen:
                seen.add(m)
                models.append(m)
    return models


def _migrate_legacy_data_dir(new_dir: Path, is_beta: bool) -> None:
    """Migra una tantum config, prompt personalizzati e modelli da PDF Suite a Assistente PA."""
    if os.name != "nt":
        return
    key = str(new_dir)
    if key in _MIGRATED_DIRS:
        return
    _MIGRATED_DIRS.add(key)

    appdata = os.getenv("APPDATA", "").strip()
    if not appdata:
        return
    legacy_name = "PDF Suite Beta" if is_beta else "PDF Suite"
    legacy_dir = Path(appdata) / legacy_name
    if not legacy_dir.is_dir():
        return
    try:
        if legacy_dir.resolve() == new_dir.resolve():
            return
        legacy_cfg = legacy_dir / "config.json"
        new_cfg = new_dir / "config.json"
        if legacy_cfg.is_file() and not new_cfg.is_file():
            shutil.copy2(legacy_cfg, new_cfg)

        legacy_prompts = legacy_dir / "prompts"
        new_prompts = new_dir / "prompts"
        if legacy_prompts.is_dir():
            shutil.copytree(legacy_prompts, new_prompts, dirs_exist_ok=True)

        legacy_models = legacy_dir / "models"
        new_models = new_dir / "models"
        if legacy_models.is_dir() and (not new_models.exists() or not any(new_models.iterdir())):
            try:
                if new_models.exists():
                    new_models.rmdir()
                shutil.move(str(legacy_models), str(new_models))
            except Exception:
                shutil.copytree(legacy_models, new_models, dirs_exist_ok=True)
    except Exception:
        pass


def get_data_dir() -> Path:
    """Restituisce la directory dati utente locale per configurazione e modelli scaricati."""
    explicit = (os.getenv("ASSISTENTE_PA_DATA_DIR") or os.getenv("PDF_SUITE_DATA_DIR") or "").strip()
    if explicit:
        path = Path(explicit)
        path.mkdir(parents=True, exist_ok=True)
        return path

    if os.name == "nt":
        appdata = os.getenv("APPDATA", "").strip()
        app_ver = os.getenv("ASSISTENTE_PA_APP_VERSION") or os.getenv("PDF_SUITE_APP_VERSION") or ""
        is_beta = bool(re.search(r"-(alpha|beta|rc)", app_ver, re.IGNORECASE))
        folder_name = "Assistente PA Beta" if is_beta else "Assistente PA"
        if appdata:
            path = Path(appdata) / folder_name
            path.mkdir(parents=True, exist_ok=True)
            _migrate_legacy_data_dir(path, is_beta)
            return path
        path = Path.home() / ".assistente_pa"
    else:
        path = Path.home() / ".assistente_pa"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_config_path() -> Path:
    return get_data_dir() / "config.json"


def get_models_dir() -> Path:
    path = get_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_custom_prompts_dir() -> Path:
    path = get_data_dir() / "prompts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _default_config() -> dict:
    return {
        "api_keys": [],
        "ai_models": [],
        "ai_models_custom": False,
        "gemini_api_key": "",
        "gemini_models": [],
        "ocr_mode": "auto",
        "ocr_preset": "balanced",
        "ocr_redact_seals": False,
        "pii_excluded_tags": [],
        "calendar_root_dir": "",
        "calendar_file_prefix": "Calendario_Eventi",
        "calendar_auto_export": True,
        "calendar_doc_title": "CALENDARIO EVENTI",
        "calendar_doc_subtitle": "",
        "calendar_doc_banner": "BOZZA INTERNA UFFICIO – non divulgare",
        "calendar_entity_name": "Città di Salò",
        "calendar_space_reports_dir": "",
        "calendar_centro_sociale_secondary_dir": "",
        "calendar_biblioteca_secondary_dir": "",
        "calendar_sala_provveditori_secondary_dir": "",
        "dashboard_layout": normalize_dashboard_prefs(None),
        "operator_profile": {"first_name": "", "last_name": "", "email": ""},
        "migrated_to_version": "",
        "migrated_roots": {},
        "ignored_legacy_residues": [],
    }


def _normalize_loaded_config(raw_cfg: dict) -> dict:
    cfg = _default_config()
    if isinstance(raw_cfg, dict):
        cfg.update(raw_cfg)

    normalized_keys: list[dict] = []
    seen_vals: set[str] = set()
    for item in cfg.get("api_keys") or []:
        norm = _normalize_key_entry(item)
        if norm and norm["key"] not in seen_vals:
            seen_vals.add(norm["key"])
            normalized_keys.append(norm)

    # Migrazione automatica dalla vecchia singola chiave `gemini_api_key`
    legacy_key = str(cfg.get("gemini_api_key") or "").strip()
    if legacy_key and legacy_key not in seen_vals:
        det_provider, _ = detect_provider_from_key(legacy_key)
        provider = det_provider if det_provider != "custom" else "gemini"
        normalized_keys.insert(0, {
            "id": _make_key_id(legacy_key),
            "provider": provider,
            "providerLabel": get_provider_label(provider),
            "key": legacy_key,
        })
        seen_vals.add(legacy_key)

    cfg["api_keys"] = normalized_keys
    cfg["gemini_api_key"] = next(
        (k["key"] for k in normalized_keys if k["provider"] == "gemini"),
        normalized_keys[0]["key"] if normalized_keys else "",
    )

    raw_models = cfg.get("ai_models")
    if not raw_models and cfg.get("gemini_models"):
        raw_models = cfg.get("gemini_models")
    if isinstance(raw_models, list):
        cleaned_models = [str(m).strip() for m in raw_models if str(m).strip()]
    else:
        cleaned_models = []

    if not cfg.get("ai_models_custom"):
        auto_models = build_auto_fallback_models(normalized_keys)
        if auto_models:
            cleaned_models = auto_models
        elif not cleaned_models and normalized_keys:
            cleaned_models = list(DEFAULT_GEMINI_MODELS)

    cfg["ai_models"] = cleaned_models
    cfg["gemini_models"] = list(cleaned_models)
    cfg["dashboard_layout"] = normalize_dashboard_prefs(cfg.get("dashboard_layout"))
    op_norm = normalize_operator_profile(cfg.get("operator_profile"))
    cfg["operator_profile"] = {
        "first_name": op_norm["first_name"],
        "last_name": op_norm["last_name"],
        "email": op_norm["email"],
    }
    cfg["migrated_to_version"] = str(cfg.get("migrated_to_version") or "").strip()[:40]
    raw_roots = cfg.get("migrated_roots")
    cleaned_roots: dict[str, str] = {}
    if isinstance(raw_roots, dict):
        for rk, rv in raw_roots.items():
            k_str = str(rk or "").strip()
            v_str = str(rv or "").strip()[:40]
            if k_str and v_str:
                cleaned_roots[k_str] = v_str
    cfg["migrated_roots"] = cleaned_roots

    raw_ignored = cfg.get("ignored_legacy_residues")
    cleaned_ignored: list[str] = []
    seen_ignored: set[str] = set()
    if isinstance(raw_ignored, (list, tuple)):
        for item in raw_ignored:
            val = str(item or "").strip()
            if val and val not in seen_ignored:
                seen_ignored.add(val)
                cleaned_ignored.append(val)
    cfg["ignored_legacy_residues"] = cleaned_ignored
    return cfg


def load_config() -> dict:
    with _LOCK:
        path = get_config_path()
        loaded = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    loaded = data
            except Exception:
                loaded = {}
        return _normalize_loaded_config(loaded)


def _sync_models_after_keys_change(cfg: dict, added_providers: list[str] | None = None) -> None:
    keys = cfg.get("api_keys") or []
    active_providers = {k["provider"] for k in keys}
    if not keys:
        if not cfg.get("ai_models_custom"):
            cfg["ai_models"] = []
        cfg["gemini_models"] = list(cfg.get("ai_models") or [])
        return

    if not cfg.get("ai_models_custom"):
        cfg["ai_models"] = build_auto_fallback_models(keys)
    else:
        existing = [str(m).strip() for m in (cfg.get("ai_models") or []) if str(m).strip()]
        # Rimuovi solo i modelli di provider non più configurati
        kept: list[str] = []
        for m in existing:
            p = detect_provider_from_model(m, fallback_provider="custom")
            if p == "custom" or p in active_providers:
                kept.append(m)
        # Accoda i modelli predefiniti di eventuali nuovi provider aggiunti
        seen = set(kept)
        for prov in (added_providers or []):
            for m in default_models_for_provider(prov):
                if m not in seen:
                    seen.add(m)
                    kept.append(m)
        cfg["ai_models"] = kept or build_auto_fallback_models(keys)

    cfg["gemini_models"] = list(cfg["ai_models"])


def save_config(patch: dict) -> dict:
    with _LOCK:
        path = get_config_path()
        loaded = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    loaded = data
            except Exception:
                loaded = {}
        cfg = _normalize_loaded_config(loaded)
        keys: list[dict] = list(cfg.get("api_keys") or [])
        added_providers: list[str] = []
        keys_changed = False

        # 1. Aggiunta di una nuova chiave API (nuovo parametro `add_api_key` o legacy `gemini_api_key` non vuoto)
        add_candidates: list[str] = []
        if "add_api_key" in patch and patch["add_api_key"] is not None:
            val = str(patch["add_api_key"]).strip()
            if val:
                add_candidates.append(val)
        if "gemini_api_key" in patch and patch["gemini_api_key"] is not None:
            val = str(patch["gemini_api_key"]).strip()
            if val == "":
                # Compatibilità con la rimozione totale legacy
                keys = []
                keys_changed = True
            else:
                add_candidates.append(val)

        for raw_key in add_candidates:
            if any(k["key"] == raw_key for k in keys):
                continue
            provider, label = detect_provider_from_key(raw_key)
            keys.append({
                "id": _make_key_id(raw_key),
                "provider": provider,
                "providerLabel": label,
                "key": raw_key,
            })
            added_providers.append(provider)
            keys_changed = True

        # 2. Rimozione di una singola chiave API per ID
        if "remove_api_key_id" in patch and patch["remove_api_key_id"]:
            rem_id = str(patch["remove_api_key_id"]).strip()
            new_keys = [k for k in keys if k["id"] != rem_id]
            if len(new_keys) != len(keys):
                keys = new_keys
                keys_changed = True

        # 3. Riordino chiavi (priorità fallback)
        if "move_api_key" in patch and isinstance(patch["move_api_key"], dict):
            mv_id = str(patch["move_api_key"].get("id") or "").strip()
            direction = str(patch["move_api_key"].get("direction") or "").strip().lower()
            idx = next((i for i, k in enumerate(keys) if k["id"] == mv_id), -1)
            if idx >= 0:
                if direction == "up" and idx > 0:
                    keys[idx - 1], keys[idx] = keys[idx], keys[idx - 1]
                    keys_changed = True
                elif direction == "down" and idx < len(keys) - 1:
                    keys[idx + 1], keys[idx] = keys[idx], keys[idx + 1]
                    keys_changed = True

        cfg["api_keys"] = keys
        cfg["gemini_api_key"] = next(
            (k["key"] for k in keys if k["provider"] == "gemini"),
            keys[0]["key"] if keys else "",
        )

        # 4. Ripristino automatico o modifica manuale ordine di fallback modelli
        if patch.get("reset_ai_models") is True:
            cfg["ai_models_custom"] = False
            cfg["ai_models"] = build_auto_fallback_models(keys)
            cfg["gemini_models"] = list(cfg["ai_models"])
        elif "ai_models" in patch or "gemini_models" in patch:
            raw_val = patch["ai_models"] if "ai_models" in patch else patch["gemini_models"]
            if isinstance(raw_val, list):
                cleaned = [str(m).strip() for m in raw_val if str(m).strip()]
            elif isinstance(raw_val, str):
                cleaned = [m.strip() for m in raw_val.split(",") if m.strip()]
            else:
                cleaned = []
            if cleaned:
                cfg["ai_models"] = cleaned
                cfg["ai_models_custom"] = True
            else:
                cfg["ai_models_custom"] = False
                cfg["ai_models"] = build_auto_fallback_models(keys)
            if keys_changed and added_providers:
                _sync_models_after_keys_change(cfg, added_providers=added_providers)
            else:
                cfg["gemini_models"] = list(cfg["ai_models"])
        elif keys_changed:
            _sync_models_after_keys_change(cfg, added_providers=added_providers)

        # 5. Altre impostazioni OCR / PII
        if "ocr_mode" in patch:
            val = str(patch["ocr_mode"] or "auto").strip().lower()
            if val in ("auto", "force", "off"):
                cfg["ocr_mode"] = val
        if "ocr_preset" in patch:
            val = str(patch["ocr_preset"] or "balanced").strip().lower()
            if val in ("fast", "balanced", "accurate"):
                cfg["ocr_preset"] = val
        if "ocr_redact_seals" in patch:
            cfg["ocr_redact_seals"] = bool(patch["ocr_redact_seals"])
        if "pii_excluded_tags" in patch and isinstance(patch["pii_excluded_tags"], list):
            cfg["pii_excluded_tags"] = [str(t).strip().upper() for t in patch["pii_excluded_tags"] if str(t).strip()]

        # 6. Impostazioni Calendario condiviso (cartella locale SharePoint/OneDrive)
        if "calendar_root_dir" in patch:
            cfg["calendar_root_dir"] = str(patch["calendar_root_dir"] or "").strip()
        if "calendar_file_prefix" in patch:
            raw_prefix = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(patch["calendar_file_prefix"] or "").strip()).strip(" .")
            cfg["calendar_file_prefix"] = raw_prefix[:80] or "Calendario_Eventi"
        if "calendar_auto_export" in patch:
            cfg["calendar_auto_export"] = bool(patch["calendar_auto_export"])
        if "calendar_doc_title" in patch:
            cfg["calendar_doc_title"] = str(patch["calendar_doc_title"] or "").strip()[:120] or "CALENDARIO EVENTI"
        if "calendar_doc_subtitle" in patch:
            cfg["calendar_doc_subtitle"] = str(patch["calendar_doc_subtitle"] or "").strip()[:80]
        if "calendar_doc_banner" in patch:
            cfg["calendar_doc_banner"] = str(patch["calendar_doc_banner"] or "").strip()[:160]
        if "calendar_entity_name" in patch:
            cfg["calendar_entity_name"] = str(patch["calendar_entity_name"] or "").strip()[:120] or "Città di Salò"
        if "calendar_space_reports_dir" in patch:
            cfg["calendar_space_reports_dir"] = str(patch["calendar_space_reports_dir"] or "").strip()
        if "calendar_centro_sociale_secondary_dir" in patch:
            cfg["calendar_centro_sociale_secondary_dir"] = str(patch["calendar_centro_sociale_secondary_dir"] or "").strip()
        if "calendar_biblioteca_secondary_dir" in patch:
            cfg["calendar_biblioteca_secondary_dir"] = str(patch["calendar_biblioteca_secondary_dir"] or "").strip()
        if "calendar_sala_provveditori_secondary_dir" in patch:
            cfg["calendar_sala_provveditori_secondary_dir"] = str(patch["calendar_sala_provveditori_secondary_dir"] or "").strip()

        if "dashboard_layout" in patch:
            cfg["dashboard_layout"] = normalize_dashboard_prefs(patch.get("dashboard_layout"))

        if "operator_profile" in patch:
            op_norm = normalize_operator_profile(patch.get("operator_profile"))
            cfg["operator_profile"] = {
                "first_name": op_norm["first_name"],
                "last_name": op_norm["last_name"],
                "email": op_norm["email"],
            }

        if "migrated_to_version" in patch:
            cfg["migrated_to_version"] = str(patch.get("migrated_to_version") or "").strip()[:40]
        if "migrated_roots" in patch and isinstance(patch.get("migrated_roots"), dict):
            cleaned_roots: dict[str, str] = {}
            for rk, rv in patch["migrated_roots"].items():
                k_str = str(rk or "").strip()
                v_str = str(rv or "").strip()[:40]
                if k_str and v_str:
                    cleaned_roots[k_str] = v_str
            cfg["migrated_roots"] = cleaned_roots
        if "ignored_legacy_residues" in patch and isinstance(patch.get("ignored_legacy_residues"), (list, tuple)):
            cleaned_ignored: list[str] = []
            seen_ignored: set[str] = set()
            for item in patch["ignored_legacy_residues"]:
                val = str(item or "").strip()
                if val and val not in seen_ignored:
                    seen_ignored.add(val)
                    cleaned_ignored.append(val)
            cfg["ignored_legacy_residues"] = cleaned_ignored

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        return cfg


def get_effective_api_keys() -> list[dict]:
    """Restituisce tutte le chiavi attive in ordine di priorità (env + config locale)."""
    cfg = load_config()
    combined: list[dict] = []
    seen_values: set[str] = set()
    for entry in _env_api_keys():
        if entry["key"] not in seen_values:
            seen_values.add(entry["key"])
            combined.append(entry)
    for entry in cfg.get("api_keys") or []:
        if entry["key"] not in seen_values:
            seen_values.add(entry["key"])
            combined.append({**entry, "source": "config"})
    return combined


def get_effective_ai_models() -> list[str]:
    """Restituisce la lista effettiva dei modelli AI in ordine di fallback."""
    cfg = load_config()
    eff_keys = get_effective_api_keys()
    if cfg.get("ai_models_custom") and cfg.get("ai_models"):
        models = list(cfg["ai_models"])
        seen = set(models)
        # Se esistono chiavi da env non coperte dai modelli salvati, accodale
        for entry in eff_keys:
            if entry.get("source") == "env":
                for m in default_models_for_provider(entry["provider"]):
                    if m not in seen:
                        seen.add(m)
                        models.append(m)
        return models
    auto = build_auto_fallback_models(eff_keys)
    if auto:
        return auto
    return list(cfg.get("ai_models") or [])


def get_gemini_api_key() -> str:
    """Compatibilità retroattiva: restituisce la prima chiave Gemini (o la prima chiave attiva)."""
    keys = get_effective_api_keys()
    for entry in keys:
        if entry["provider"] == "gemini":
            return entry["key"]
    return keys[0]["key"] if keys else ""


def mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "•" * len(k)
    return f"{k[:4]}…{k[-4:]}"


def get_public_config() -> dict:
    cfg = load_config()
    eff_keys = get_effective_api_keys()
    public_keys = [
        {
            "id": entry["id"],
            "provider": entry["provider"],
            "providerLabel": entry["providerLabel"],
            "masked": mask_api_key(entry["key"]),
            "source": entry.get("source", "config"),
        }
        for entry in eff_keys
    ]
    eff_models = get_effective_ai_models()
    first = eff_keys[0] if eff_keys else None
    return {
        "hasApiKey": bool(eff_keys),
        "apiKeySource": first.get("source", "config") if first else "none",
        "apiKeyMasked": mask_api_key(first["key"]) if first else "",
        "apiKeys": public_keys,
        "aiModels": eff_models,
        "aiModelsCustomized": bool(cfg.get("ai_models_custom", False)),
        "geminiModels": eff_models,
        "ocrMode": cfg.get("ocr_mode", "auto"),
        "ocrPreset": cfg.get("ocr_preset", "balanced"),
        "ocrRedactSeals": bool(cfg.get("ocr_redact_seals", False)),
        "piiExcludedTags": cfg.get("pii_excluded_tags") or [],
        "operatorProfile": normalize_operator_profile(cfg.get("operator_profile")),
        "migratedToVersion": str(cfg.get("migrated_to_version") or ""),
    }


def get_operator_profile() -> dict:
    """Restituisce il profilo operatore locale configurato su questo PC."""
    cfg = load_config()
    return normalize_operator_profile(cfg.get("operator_profile"))


def save_operator_profile(raw: dict | None, *, validate: bool = True) -> dict:
    """Valida e salva il profilo operatore locale in `config.json` sul singolo PC."""
    norm = normalize_operator_profile(raw)
    if validate:
        if not norm["first_name"]:
            raise ValueError("Inserisci il nome dell'operatore.")
        if not norm["last_name"]:
            raise ValueError("Inserisci il cognome dell'operatore.")
        if not is_valid_operator_email(norm["email"]):
            raise ValueError("Inserisci un indirizzo email valido (es. nome.cognome@comune.salo.bs.it).")
    save_config({
        "operator_profile": {
            "first_name": norm["first_name"],
            "last_name": norm["last_name"],
            "email": norm["email"],
        }
    })
    return norm


def get_dashboard_prefs() -> dict:
    """Restituisce le preferenze normalizzate della Dashboard Home."""
    cfg = load_config()
    return normalize_dashboard_prefs(cfg.get("dashboard_layout"))


def save_dashboard_prefs(raw: dict | None) -> dict:
    """Salva e restituisce le preferenze normalizzate della Dashboard Home."""
    normalized = normalize_dashboard_prefs(raw)
    save_config({"dashboard_layout": normalized})
    return normalized
