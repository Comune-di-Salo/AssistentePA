"""Configurazione locale persistente per Assistente PA.

Salva le preferenze dell'utente (chiave API Gemini opzionale, modelli, opzioni OCR/PII,
eventuali personalizzazioni dei file .md normativi) nella cartella locale del profilo
utente, senza mai scrivere segreti dentro la repository.
"""
from __future__ import annotations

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

DEFAULT_PA_EXCLUDED_TAGS = ["AMOUNT", "DATE", "TIME", "DOCID", "ORG"]

_LOCK = Lock()
_MIGRATED_DIRS: set[str] = set()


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
        "gemini_api_key": "",
        "gemini_models": list(DEFAULT_GEMINI_MODELS),
        "ocr_mode": "auto",
        "ocr_preset": "balanced",
        "ocr_redact_seals": False,
        "pii_excluded_tags": [],
    }


def load_config() -> dict:
    with _LOCK:
        cfg = _default_config()
        path = get_config_path()
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg


def save_config(patch: dict) -> dict:
    with _LOCK:
        cfg = _default_config()
        path = get_config_path()
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        for key, value in patch.items():
            if key == "gemini_api_key":
                if value is not None:
                    cfg["gemini_api_key"] = str(value).strip()
            elif key == "gemini_models":
                if isinstance(value, list):
                    cleaned = [str(m).strip() for m in value if str(m).strip()]
                    cfg["gemini_models"] = cleaned or list(DEFAULT_GEMINI_MODELS)
                elif isinstance(value, str):
                    cleaned = [m.strip() for m in value.split(",") if m.strip()]
                    cfg["gemini_models"] = cleaned or list(DEFAULT_GEMINI_MODELS)
            elif key == "ocr_mode":
                val = str(value or "auto").strip().lower()
                if val in ("auto", "force", "off"):
                    cfg["ocr_mode"] = val
            elif key == "ocr_preset":
                val = str(value or "balanced").strip().lower()
                if val in ("fast", "balanced", "accurate"):
                    cfg["ocr_preset"] = val
            elif key == "ocr_redact_seals":
                cfg["ocr_redact_seals"] = bool(value)
            elif key == "pii_excluded_tags":
                if isinstance(value, list):
                    cfg["pii_excluded_tags"] = [str(t).strip().upper() for t in value if str(t).strip()]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        return cfg


def get_gemini_api_key() -> str:
    env_key = (
        os.getenv("ASSISTENTE_PA_GEMINI_API_KEY")
        or os.getenv("PDF_SUITE_GEMINI_API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or ""
    ).strip()
    if env_key:
        return env_key
    return str(load_config().get("gemini_api_key") or "").strip()


def mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "•" * len(k)
    return f"{k[:4]}…{k[-4:]}"


def get_public_config() -> dict:
    cfg = load_config()
    env_key = (
        os.getenv("ASSISTENTE_PA_GEMINI_API_KEY")
        or os.getenv("PDF_SUITE_GEMINI_API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or ""
    ).strip()
    saved_key = str(cfg.get("gemini_api_key") or "").strip()
    effective = env_key or saved_key
    return {
        "hasApiKey": bool(effective),
        "apiKeySource": "env" if env_key else ("config" if saved_key else "none"),
        "apiKeyMasked": mask_api_key(effective),
        "geminiModels": cfg.get("gemini_models") or list(DEFAULT_GEMINI_MODELS),
        "ocrMode": cfg.get("ocr_mode", "auto"),
        "ocrPreset": cfg.get("ocr_preset", "balanced"),
        "ocrRedactSeals": bool(cfg.get("ocr_redact_seals", False)),
        "piiExcludedTags": cfg.get("pii_excluded_tags") or [],
    }
