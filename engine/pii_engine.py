# -*- coding: utf-8 -*-
"""Motore unificato di suggerimento automatico anonimizzazione Rizzo PII per PDF Suite Desktop.

Combina:
  1. Rete REGEX + CHECKSUM di Rizzo PII (sempre attiva, istantanea, 100% locale)
  2. Modello neurale ONNX `rizzo-pii-0.3B` (opzionale, caricato su CPU senza PyTorch,
     scaricabile con un clic da Hugging Face nella cartella dati locale)
  3. OCR locale PaddleOCR ONNX (opzionale, scaricabile con un clic, per scansioni)
  4. Mappatura char-precisa delle entità rilevate in riquadri normalizzati [0, 1]
     sulla pagina visibile, pronti per revisione visiva cliccabile in React e per
     l'oscuramento definitivo di `document_tools.redact_pdf`.
"""
from __future__ import annotations

import bisect
import os
import re
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

import pymupdf as fitz

import config_store
import pii_ocr
from pii_detectors import SOFT_REGEX_LABELS, complete_time, detect_regex
from pii_onnx import OnnxTokenClassifier, find_onnx

MODEL_REPO = "rizzoaiacademy/rizzo-pii-0.3B"
MODEL_REV = "v1.5.0"
MODEL_FOLDER_NAME = "rizzo-pii-0.3B-v1.5.0"
MODEL_REPO_URL = f"https://huggingface.co/{MODEL_REPO}"
OCR_REPO_URL = "https://huggingface.co/rizzoaiacademy/rizzo-ocr"

NER_FILES = [
    ("config.json", "config.json"),
    ("tokenizer.json", "tokenizer.json"),
    ("tokenizer_config.json", "tokenizer_config.json"),
    ("special_tokens_map.json", "special_tokens_map.json"),
    ("onnx/model.onnx", "onnx/model.onnx"),
    ("onnx/model.onnx_data", "onnx/model.onnx_data"),
]

OCR_DOWNLOAD_SPECS = [
    ("PP-OCRv6_small_det", "PaddlePaddle/PP-OCRv6_small_det_onnx", None, "det", "Scaricamento rilevamento testo (PP-OCRv6_small_det)"),
    ("PP-OCRv6_small_rec", "PaddlePaddle/PP-OCRv6_small_rec_onnx", None, "rec", "Scaricamento riconoscimento testo (PP-OCRv6_small_rec)"),
    ("PP-DocLayout-M", "rizzoaiacademy/rizzo-ocr", "PP-DocLayout-M", "layout", "Scaricamento analisi layout e timbri (PP-DocLayout-M)"),
    ("SLANet_plus", "PaddlePaddle/SLANet_plus_onnx", None, "table", "Scaricamento struttura tabelle (SLANet_plus)"),
]

MAX_WORDS = 120
OVERLAP = 20

# Tassonomia completa Rizzo PII (22 tag modello + 2 solo regex + TIMBRO OCR)
TAGS: list[dict] = [
    {"id": "CF", "label": "Codice Fiscale", "group": "sensibili", "desc": "Codice fiscale persona fisica (checksum verificato)"},
    {"id": "FULLNAME", "label": "Nome e cognome", "group": "sensibili", "desc": "Nomi di persone fisiche"},
    {"id": "IBAN", "label": "IBAN / Conto", "group": "sensibili", "desc": "Coordinate bancarie (checksum mod-97)"},
    {"id": "EMAIL", "label": "Email / PEC", "group": "sensibili", "desc": "Indirizzi email e PEC"},
    {"id": "TELEPHONENUM", "label": "Telefono", "group": "sensibili", "desc": "Numeri di telefono fissi e cellulari"},
    {"id": "STREET", "label": "Indirizzo / Via", "group": "sensibili", "desc": "Via, piazza, corso di residenza o domicilio"},
    {"id": "BUILDINGNUM", "label": "Civico", "group": "sensibili", "desc": "Numero civico"},
    {"id": "ZIPCODE", "label": "CAP", "group": "sensibili", "desc": "Codice di avviamento postale"},
    {"id": "CITY", "label": "Città / Comune", "group": "sensibili", "desc": "Città o comune di nascita/residenza"},
    {"id": "PROVINCE", "label": "Provincia", "group": "sensibili", "desc": "Sigla provincia"},
    {"id": "ID_DOC", "label": "Documento identità", "group": "sensibili", "desc": "Carta d'identità, passaporto, patente"},
    {"id": "CREDITCARDNUMBER", "label": "Carta di credito", "group": "sensibili", "desc": "Numero carta di credito (Luhn verificato)"},
    {"id": "TARGA", "label": "Targa veicolo", "group": "sensibili", "desc": "Targa autoveicolo"},
    {"id": "CATASTO", "label": "Dati catastali", "group": "sensibili", "desc": "Foglio, particella, subalterno"},
    {"id": "AGE", "label": "Età", "group": "sensibili", "desc": "Età anagrafica"},
    {"id": "GENDER", "label": "Sesso / Genere", "group": "sensibili", "desc": "Genere o sesso"},
    {"id": "PIVA", "label": "Partita IVA", "group": "amministrativi", "desc": "Partita IVA impresa (checksum verificato)"},
    {"id": "ORG", "label": "Società / Ente privato", "group": "amministrativi", "desc": "Ragione sociale privata"},
    {"id": "AMOUNT", "label": "Importo", "group": "amministrativi", "desc": "Importi economici in Euro"},
    {"id": "DATE", "label": "Data", "group": "amministrativi", "desc": "Date di calendario"},
    {"id": "TIME", "label": "Orario", "group": "amministrativi", "desc": "Orari"},
    {"id": "DOCID", "label": "Protocollo / Atto", "group": "amministrativi", "desc": "Numero protocollo, repertorio, R.G."},
    {"id": "URL", "label": "URL / Sito web", "group": "tecnici", "desc": "Indirizzi web"},
    {"id": "IPADDR", "label": "Indirizzo IP", "group": "tecnici", "desc": "Indirizzi IPv4 / subnet"},
    {"id": "TIMBRO", "label": "Timbro / Firma (OCR)", "group": "sensibili", "desc": "Timbri o sigilli rilevati su scansione"},
]
TAG_MAP = {t["id"]: t for t in TAGS}
HIGH_RISK_TAGS = {
    "CF", "FULLNAME", "IBAN", "EMAIL", "TELEPHONENUM", "STREET",
    "BUILDINGNUM", "ID_DOC", "CREDITCARDNUMBER", "TARGA", "CATASTO", "TIMBRO",
}

_MODEL_LOCK = threading.Lock()
_NER_MODEL: OnnxTokenClassifier | None = None
_NER_MODEL_DIR: str | None = None

_DL_LOCK = threading.Lock()


def _empty_dl_state() -> dict:
    return {
        "status": "idle",
        "phase": "idle",
        "progress": 0,
        "message": "",
        "error": "",
        "steps": [],
    }


def _copy_dl_state(state: dict) -> dict:
    copied = dict(state)
    copied["steps"] = [dict(step) for step in state.get("steps") or ()]
    return copied


def _ner_initial_steps() -> list[dict]:
    return [
        {"id": "prepare", "label": "Preparazione cartella locale e connessione a Hugging Face", "status": "active", "detail": ""},
        {"id": "config", "label": "Scaricamento configurazione e tokenizer", "status": "pending", "detail": ""},
        {"id": "graph", "label": "Scaricamento architettura modello ONNX", "status": "pending", "detail": ""},
        {"id": "weights", "label": "Scaricamento pesi neurali (~1,2 GB)", "status": "pending", "detail": ""},
        {"id": "verify", "label": "Verifica integrità file e attivazione runtime ONNX", "status": "pending", "detail": ""},
    ]


def _ocr_initial_steps() -> list[dict]:
    steps = [
        {"id": "prepare", "label": "Preparazione cartella OCR locale e connessione a Hugging Face", "status": "active", "detail": ""},
    ]
    for _model_name, _repo, _subfolder, step_id, label in OCR_DOWNLOAD_SPECS:
        steps.append({"id": step_id, "label": label, "status": "pending", "detail": ""})
    steps.append({"id": "verify", "label": "Verifica modelli scaricati e attivazione motore OCR", "status": "pending", "detail": ""})
    return steps


_DL_STATE: dict[str, dict] = {
    "ner": _empty_dl_state(),
    "ocr": _empty_dl_state(),
}


def _candidate_ner_dirs() -> list[Path]:
    cands: list[Path] = []
    for env_key in ("PDF_SUITE_PII_MODEL_DIR", "PII_MODEL_DIR"):
        val = os.environ.get(env_key, "").strip()
        if val:
            cands.append(Path(val))
    cands.append(config_store.get_models_dir() / MODEL_FOLDER_NAME)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(Path(meipass) / "pii_model")
    repo_root = Path(__file__).resolve().parents[1]
    cands.append(repo_root / "models" / MODEL_FOLDER_NAME)
    cands.append(repo_root.parent / "rizzo-pii" / "models" / MODEL_FOLDER_NAME)
    return cands


def resolve_ner_model_dir() -> Path | None:
    for cand in _candidate_ner_dirs():
        if cand.is_dir() and find_onnx(cand) and (cand / "tokenizer.json").is_file() and (cand / "config.json").is_file():
            return cand
    return None


def _ner_runtime_ok() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
        return True
    except Exception:
        return False


def get_ner_model() -> OnnxTokenClassifier | None:
    global _NER_MODEL, _NER_MODEL_DIR
    if not _ner_runtime_ok():
        return None
    model_dir = resolve_ner_model_dir()
    if not model_dir:
        return None
    with _MODEL_LOCK:
        if _NER_MODEL is not None and _NER_MODEL_DIR == str(model_dir):
            return _NER_MODEL
        _NER_MODEL = OnnxTokenClassifier(model_dir)
        _NER_MODEL_DIR = str(model_dir)
        return _NER_MODEL


def _managed_ner_dir() -> Path:
    return config_store.get_models_dir() / MODEL_FOLDER_NAME


def _managed_ocr_dir() -> Path:
    return config_store.get_models_dir() / "ocr"


def _is_same_path(a: Path | None, b: Path | None) -> bool:
    if a is None or b is None:
        return False
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return str(a) == str(b)


def get_status() -> dict:
    ner_dir = resolve_ner_model_dir()
    ner_rt = _ner_runtime_ok()
    ocr_st = pii_ocr.status()
    managed_ner = _managed_ner_dir()
    managed_ocr = _managed_ocr_dir()
    ner_can_uninstall = bool(ner_dir and _is_same_path(ner_dir, managed_ner) and managed_ner.is_dir())
    ocr_can_uninstall = bool(ocr_st["available"] and _is_same_path(Path(ocr_st["modelsDir"]), managed_ocr) and managed_ocr.is_dir())
    with _DL_LOCK:
        dl = {k: _copy_dl_state(v) for k, v in _DL_STATE.items()}
    return {
        "regexAvailable": True,
        "nerRuntimeOk": ner_rt,
        "nerAvailable": bool(ner_dir and ner_rt),
        "nerLoaded": _NER_MODEL is not None,
        "nerModelDir": str(ner_dir) if ner_dir else str(managed_ner),
        "nerModelName": MODEL_FOLDER_NAME,
        "nerRepoUrl": MODEL_REPO_URL,
        "nerCanUninstall": ner_can_uninstall,
        "ocrAvailable": ocr_st["available"],
        "ocrRuntimeOk": ocr_st["runtimeOk"],
        "ocrPresets": ocr_st["presets"],
        "ocrModelsDir": ocr_st["modelsDir"],
        "ocrRepoUrl": OCR_REPO_URL,
        "ocrCanUninstall": ocr_can_uninstall,
        "downloads": dl,
        "tags": TAGS,
    }


def _download_file(url: str, dest: Path, on_bytes=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "Assistente-PA/0.14"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if on_bytes:
                        on_bytes(done, total)
        shutil.move(str(tmp), str(dest))
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _set_dl(kind: str, **patch):
    with _DL_LOCK:
        _DL_STATE[kind].update(patch)


def _update_dl_step(kind: str, step_id: str, step_status: str, detail: str | None = None, **patch):
    with _DL_LOCK:
        state = _DL_STATE[kind]
        if patch:
            state.update(patch)
        for step in state.get("steps") or ():
            if step["id"] == step_id:
                step["status"] = step_status
                if detail is not None:
                    step["detail"] = detail
                break


def _fail_dl(kind: str, message: str, exc: Exception):
    err_text = str(exc) or exc.__class__.__name__
    with _DL_LOCK:
        state = _DL_STATE[kind]
        for step in state.get("steps") or ():
            if step["status"] == "active":
                step["status"] = "error"
                step["detail"] = err_text
                break
        state.update({
            "status": "error",
            "phase": "error",
            "progress": 0,
            "message": message,
            "error": err_text,
        })


def _fmt_mb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.1f}".replace(".", ",")


def start_ner_download() -> dict:
    with _DL_LOCK:
        if _DL_STATE["ner"]["status"] == "downloading":
            return _copy_dl_state(_DL_STATE["ner"])
        _DL_STATE["ner"] = {
            "status": "downloading",
            "phase": "preparing",
            "progress": 1,
            "message": "Preparazione cartella locale e connessione a Hugging Face…",
            "error": "",
            "steps": _ner_initial_steps(),
        }
        initial_snapshot = _copy_dl_state(_DL_STATE["ner"])

    def worker():
        dest_root = config_store.get_models_dir() / MODEL_FOLDER_NAME
        try:
            dest_root.mkdir(parents=True, exist_ok=True)
            _update_dl_step(
                "ner",
                "prepare",
                "done",
                "Cartella locale pronta",
                phase="downloading",
                progress=3,
                message="Scaricamento file di configurazione e tokenizer…",
            )

            config_files = NER_FILES[:4]
            _update_dl_step("ner", "config", "active", f"0/{len(config_files)} file")
            for idx, (remote_rel, local_rel) in enumerate(config_files, 1):
                target = dest_root / local_rel
                pct = 3 + int((idx / len(config_files)) * 7)
                if not (target.is_file() and target.stat().st_size > 0):
                    url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REV}/{remote_rel}"
                    _update_dl_step(
                        "ner",
                        "config",
                        "active",
                        f"{remote_rel} ({idx}/{len(config_files)})",
                        progress=max(4, pct - 1),
                        message=f"Scaricamento {remote_rel} ({idx}/{len(config_files)})…",
                    )
                    _download_file(url, target)
                _update_dl_step(
                    "ner",
                    "config",
                    "active",
                    f"{idx}/{len(config_files)} file completati",
                    progress=pct,
                )
            _update_dl_step("ner", "config", "done", f"{len(config_files)}/{len(config_files)} file scaricati")

            # Grafo ONNX (onnx/model.onnx)
            graph_remote, graph_local = NER_FILES[4]
            graph_target = dest_root / graph_local
            _update_dl_step(
                "ner",
                "graph",
                "active",
                graph_remote,
                progress=11,
                message="Scaricamento architettura modello ONNX (model.onnx)…",
            )
            if not (graph_target.is_file() and graph_target.stat().st_size > 0):
                url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REV}/{graph_remote}"

                def report_graph(done, total):
                    if total > 0:
                        pct = min(15, 11 + int((done / total) * 4))
                        detail = f"{_fmt_mb(done)} / {_fmt_mb(total)} MB"
                        _update_dl_step(
                            "ner",
                            "graph",
                            "active",
                            detail,
                            progress=pct,
                            message=f"Scaricamento model.onnx: {detail} ({pct}%)",
                        )

                _download_file(url, graph_target, on_bytes=report_graph)
            _update_dl_step("ner", "graph", "done", "model.onnx pronto", progress=15)

            # Pesi neurali (onnx/model.onnx_data)
            weights_remote, weights_local = NER_FILES[5]
            weights_target = dest_root / weights_local
            _update_dl_step(
                "ner",
                "weights",
                "active",
                "Avvio trasferimento…",
                progress=16,
                message="Scaricamento pesi neurali Rizzo PII (~1,2 GB)…",
            )
            if not (weights_target.is_file() and weights_target.stat().st_size > 0):
                url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REV}/{weights_remote}"

                def report_weights(done, total):
                    if total > 0:
                        pct = min(95, 16 + int((done / total) * 79))
                        detail = f"{done / (1024 * 1024):.0f} / {total / (1024 * 1024):.0f} MB"
                        _update_dl_step(
                            "ner",
                            "weights",
                            "active",
                            detail,
                            progress=pct,
                            message=f"Scaricamento pesi Rizzo PII: {detail} ({pct}%)",
                        )
                    else:
                        detail = f"{done / (1024 * 1024):.0f} MB scaricati"
                        _update_dl_step(
                            "ner",
                            "weights",
                            "active",
                            detail,
                            message=f"Scaricamento pesi Rizzo PII: {detail}…",
                        )

                _download_file(url, weights_target, on_bytes=report_weights)
            _update_dl_step("ner", "weights", "done", "Pesi neurali scaricati", progress=96)

            # Verifica finale
            _update_dl_step(
                "ner",
                "verify",
                "active",
                "Controllo file e runtime ONNX…",
                phase="verifying",
                progress=98,
                message="Verifica integrità file e attivazione modello Rizzo PII…",
            )
            missing = [
                local_rel
                for _remote_rel, local_rel in NER_FILES
                if not ((dest_root / local_rel).is_file() and (dest_root / local_rel).stat().st_size > 0)
            ]
            if missing:
                raise FileNotFoundError(f"File modello mancanti dopo il download: {', '.join(missing)}")
            if not _ner_runtime_ok():
                raise RuntimeError("File scaricati ma il runtime ONNX/tokenizers non è disponibile.")
            resolved = resolve_ner_model_dir()
            if not resolved:
                raise RuntimeError("Cartella modello scaricata non riconosciuta dal motore locale.")

            _update_dl_step(
                "ner",
                "verify",
                "done",
                "Modello verificato e pronto",
                status="completed",
                phase="completed",
                progress=100,
                message="OK — Modello AI Rizzo PII installato e pronto all'uso.",
                error="",
            )
        except Exception as exc:
            _fail_dl("ner", "Download modello AI non riuscito.", exc)

    threading.Thread(target=worker, daemon=True).start()
    return initial_snapshot


def start_ocr_download() -> dict:
    with _DL_LOCK:
        if _DL_STATE["ocr"]["status"] == "downloading":
            return _copy_dl_state(_DL_STATE["ocr"])
        _DL_STATE["ocr"] = {
            "status": "downloading",
            "phase": "preparing",
            "progress": 2,
            "message": "Preparazione cartella OCR locale e connessione a Hugging Face…",
            "error": "",
            "steps": _ocr_initial_steps(),
        }
        initial_snapshot = _copy_dl_state(_DL_STATE["ocr"])

    def worker():
        dest_root = config_store.get_models_dir() / "ocr"
        try:
            dest_root.mkdir(parents=True, exist_ok=True)
            _update_dl_step(
                "ocr",
                "prepare",
                "done",
                "Cartella OCR locale pronta",
                phase="downloading",
                progress=5,
                message="Avvio scaricamento modelli OCR PaddleOCR ONNX…",
            )

            n_models = len(OCR_DOWNLOAD_SPECS)
            band = 90.0 / max(1, n_models)  # 5% -> 95%
            for m_idx, (model_name, repo, subfolder, step_id, step_label) in enumerate(OCR_DOWNLOAD_SPECS):
                band_start = 5.0 + m_idx * band
                band_end = band_start + band
                _update_dl_step(
                    "ocr",
                    step_id,
                    "active",
                    f"{model_name} (avvio…)",
                    progress=int(band_start),
                    message=f"{step_label}…",
                )
                for f_idx, fname in enumerate(("inference.onnx", "inference.yml")):
                    target = dest_root / model_name / fname
                    f_start = band_start + (0.0 if f_idx == 0 else band * 0.9)
                    f_span = band * (0.9 if f_idx == 0 else 0.1)
                    if target.is_file() and target.stat().st_size > 0:
                        _update_dl_step(
                            "ocr",
                            step_id,
                            "active",
                            f"{fname} già presente",
                            progress=min(95, int(f_start + f_span)),
                        )
                        continue
                    rel = f"{subfolder}/{fname}" if subfolder else fname
                    url = f"https://huggingface.co/{repo}/resolve/main/{rel}"

                    def report_ocr(done, total, _sid=step_id, _mname=model_name, _fname=fname, _fs=f_start, _fsp=f_span):
                        if total > 0:
                            pct = min(95, max(int(_fs), int(_fs + (done / total) * _fsp)))
                            detail = f"{_fname}: {_fmt_mb(done)} / {_fmt_mb(total)} MB"
                            _update_dl_step(
                                "ocr",
                                _sid,
                                "active",
                                detail,
                                progress=pct,
                                message=f"Scaricamento {_mname} ({detail}) — {pct}%",
                            )
                        else:
                            detail = f"{_fname}: {_fmt_mb(done)} MB"
                            _update_dl_step(
                                "ocr",
                                _sid,
                                "active",
                                detail,
                                message=f"Scaricamento {_mname} ({detail})…",
                            )

                    _update_dl_step(
                        "ocr",
                        step_id,
                        "active",
                        f"Download {fname}…",
                        progress=min(95, int(f_start)),
                        message=f"Scaricamento {model_name} ({fname})…",
                    )
                    _download_file(url, target, on_bytes=report_ocr)
                _update_dl_step(
                    "ocr",
                    step_id,
                    "done",
                    f"{model_name} pronto",
                    progress=min(95, int(band_end)),
                )

            # Verifica finale OCR
            _update_dl_step(
                "ocr",
                "verify",
                "active",
                "Controllo modelli e preset OCR…",
                phase="verifying",
                progress=98,
                message="Verifica modelli OCR scaricati e attivazione motore…",
            )
            missing = []
            for model_name, _repo, _subfolder, _step_id, _label in OCR_DOWNLOAD_SPECS:
                for fname in ("inference.onnx", "inference.yml"):
                    t = dest_root / model_name / fname
                    if not (t.is_file() and t.stat().st_size > 0):
                        missing.append(f"{model_name}/{fname}")
            if missing:
                raise FileNotFoundError(f"File OCR mancanti dopo il download: {', '.join(missing)}")
            if not pii_ocr._runtime_ok():
                raise RuntimeError("Modelli OCR scaricati ma il runtime OpenCV/ONNX non è disponibile.")
            presets = pii_ocr.available_presets()
            if not presets:
                raise RuntimeError("Nessun preset OCR attivo dopo il download.")

            _update_dl_step(
                "ocr",
                "verify",
                "done",
                f"Attivo ({', '.join(presets)})",
                status="completed",
                phase="completed",
                progress=100,
                message="OK — Modelli OCR installati e pronti all'uso.",
                error="",
            )
        except Exception as exc:
            _fail_dl("ocr", "Download modelli OCR non riuscito.", exc)

    threading.Thread(target=worker, daemon=True).start()
    return initial_snapshot


def _unload_ner_model() -> None:
    global _NER_MODEL, _NER_MODEL_DIR
    import gc
    with _MODEL_LOCK:
        _NER_MODEL = None
        _NER_MODEL_DIR = None
    gc.collect()


def uninstall_ner_model() -> dict:
    """Rimuove dal disco il modello neurale Rizzo PII scaricato nella cartella dati locale."""
    with _DL_LOCK:
        if _DL_STATE["ner"]["status"] == "downloading":
            raise ValueError("Download modello AI in corso: attendi il completamento prima di disinstallare.")
    target = _managed_ner_dir()
    resolved = resolve_ner_model_dir()
    if not target.is_dir():
        if resolved and not _is_same_path(resolved, target):
            raise ValueError("Il modello AI attivo proviene da una cartella esterna non gestita dall'applicazione.")
        raise ValueError("Il modello AI Rizzo PII non risulta installato in locale.")
    _unload_ner_model()
    shutil.rmtree(target)
    with _DL_LOCK:
        _DL_STATE["ner"] = _empty_dl_state()
    return {
        "removed": True,
        "message": "Modello AI Rizzo PII disinstallato dal computer.",
        "status": get_status(),
    }


def uninstall_ocr_model() -> dict:
    """Rimuove dal disco i modelli OCR scaricati nella cartella dati locale."""
    with _DL_LOCK:
        if _DL_STATE["ocr"]["status"] == "downloading":
            raise ValueError("Download modelli OCR in corso: attendi il completamento prima di disinstallare.")
    target = _managed_ocr_dir()
    ocr_st = pii_ocr.status()
    if not target.is_dir():
        if ocr_st["available"] and not _is_same_path(Path(ocr_st["modelsDir"]), target):
            raise ValueError("I modelli OCR attivi provengono da una cartella esterna non gestita dall'applicazione.")
        raise ValueError("I modelli OCR locali non risultano installati.")
    pii_ocr.unload_pipelines()
    shutil.rmtree(target)
    with _DL_LOCK:
        _DL_STATE["ocr"] = _empty_dl_state()
    return {
        "removed": True,
        "message": "Modelli OCR locali disinstallati dal computer.",
        "status": get_status(),
    }


# --------------------------------------------------------------------------- #
# Chunking, fusione Rizzo PII e mappatura coordinate PDF
# --------------------------------------------------------------------------- #
def chunk_text(text: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP) -> list[tuple[str, int]]:
    words = list(re.finditer(r"\S+", text))
    if not words:
        return []
    chunks, i = [], 0
    step = max(1, max_words - overlap)
    while i < len(words):
        block = words[i : i + max_words]
        start, end = block[0].start(), block[-1].end()
        chunks.append((text[start:end], start))
        if i + max_words >= len(words):
            break
        i += step
    return chunks


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _merge(cands: list[dict], text: str) -> list[dict]:
    order = sorted(
        cands,
        key=lambda e: (
            1 if e.get("validated") else 0,
            1 if (e.get("source") == "regex" and e["label"] not in SOFT_REGEX_LABELS) else 0,
            float(e.get("score", 0.0)),
            e["end"] - e["start"],
        ),
        reverse=True,
    )
    kept: list[dict] = []
    for e in order:
        i = bisect.bisect_right(kept, e["start"], key=lambda k: k["start"])
        if (i and kept[i - 1]["end"] > e["start"]) or (i < len(kept) and kept[i]["start"] < e["end"]):
            continue
        kept.insert(i, dict(e))

    for e in kept:
        while e["start"] < e["end"] and text[e["start"]].isspace():
            e["start"] += 1
        while e["end"] > e["start"] and text[e["end"] - 1].isspace():
            e["end"] -= 1
    kept = [e for e in kept if e["end"] > e["start"]]

    for e in kept:
        while e["start"] > 0 and _is_word(text[e["start"] - 1]) and _is_word(text[e["start"]]):
            e["start"] -= 1
        while e["end"] < len(text) and _is_word(text[e["end"]]) and _is_word(text[e["end"] - 1]):
            e["end"] += 1

    kept.sort(key=lambda e: (e["start"], -(e["end"] - e["start"])))
    merged: list[dict] = []
    for e in kept:
        if merged and e["start"] < merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], e["end"])
            continue
        if merged and e["start"] == merged[-1]["end"] and e["label"] == merged[-1]["label"]:
            merged[-1]["end"] = e["end"]
            continue
        merged.append(e)
    return merged


def detect_entities(text: str, use_model: bool = True) -> tuple[list[dict], bool]:
    """Rileva entità PII su `text` combinando modello Rizzo PII ONNX (se disponibile) + rete regex."""
    model_ents: list[dict] = []
    used_model = False
    if use_model:
        nlp = get_ner_model()
        if nlp is not None:
            chunks = chunk_text(text)
            if chunks:
                results = nlp([c for c, _ in chunks])
                if isinstance(results, dict):
                    results = [results]
                for (_, off), res in zip(chunks, results):
                    for e in res:
                        model_ents.append({
                            "label": e["entity_group"],
                            "start": int(e["start"]) + off,
                            "end": int(e["end"]) + off,
                            "score": float(e["score"]),
                            "validated": False,
                            "source": "modello",
                        })
                used_model = True
    complete_time(model_ents, text)
    cands = model_ents + detect_regex(text)
    return _merge(cands, text), used_model


def _page_char_index(page) -> tuple[str, list[fitz.Rect | None]]:
    """(testo, [bbox non ruotato per carattere]) dal content stream della pagina."""
    raw = page.get_text("rawdict")
    chars: list[str] = []
    boxes: list[fitz.Rect | None] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    c = ch.get("c") or ""
                    rect = fitz.Rect(ch["bbox"])
                    for cc in c:
                        chars.append(cc)
                        boxes.append(rect)
            chars.append("\n")
            boxes.append(None)
    return "".join(chars), boxes


def _ocr_char_index(ocr_page_res: dict) -> tuple[str, list[fitz.Rect | None]]:
    """(testo, [Rect visibile per carattere]) dalle righe OCR della pagina."""
    chars: list[str] = []
    boxes: list[fitz.Rect | None] = []
    for ln in ocr_page_res.get("lines") or ():
        text = ln.get("text") or ""
        if not text:
            continue
        lb = fitz.Rect(ln["box"])
        cb = ln.get("chars")
        if not cb or len(cb) != len(text):
            cb = [ln["box"]] * len(text)
        for k, (c, b) in enumerate(zip(text, cb)):
            r = fitz.Rect(b)
            if k == 0:
                r.x0 = min(r.x0, lb.x0)
            if k == len(text) - 1:
                r.x1 = max(r.x1, lb.x1)
            chars.append(c)
            boxes.append(r)
        chars.append("\n")
        boxes.append(None)
    return "".join(chars), boxes


def _span_rects(boxes: list[fitz.Rect | None], start: int, end: int) -> list[fitz.Rect]:
    rects: list[fitz.Rect] = []
    cur: fitz.Rect | None = None
    for i in range(max(0, start), min(len(boxes), end)):
        b = boxes[i]
        if b is None or b.is_empty:
            continue
        if cur is None:
            cur = fitz.Rect(b)
        elif b.y0 < cur.y1 and b.y1 > cur.y0:
            cur |= b
        else:
            rects.append(cur)
            cur = fitz.Rect(b)
    if cur is not None and not cur.is_empty:
        rects.append(cur)
    return rects


def _normalize_rect(rect: fitz.Rect, page_rect: fitz.Rect, pad_x: float = 1.8, pad_y: float = 1.2) -> dict | None:
    w = max(float(page_rect.width), 1.0)
    h = max(float(page_rect.height), 1.0)
    padded = fitz.Rect(
        max(page_rect.x0, rect.x0 - pad_x),
        max(page_rect.y0, rect.y0 - pad_y),
        min(page_rect.x1, rect.x1 + pad_x),
        min(page_rect.y1, rect.y1 + pad_y),
    )
    x0 = max(0.0, min(1.0, (padded.x0 - page_rect.x0) / w))
    y0 = max(0.0, min(1.0, (padded.y0 - page_rect.y0) / h))
    x1 = max(0.0, min(1.0, (padded.x1 - page_rect.x0) / w))
    y1 = max(0.0, min(1.0, (padded.y1 - page_rect.y0) / h))
    if x1 - x0 < 0.0025 or y1 - y0 < 0.0025:
        return None
    return {
        "x0": round(x0, 5),
        "y0": round(y0, 5),
        "x1": round(x1, 5),
        "y1": round(y1, 5),
    }


def _too_short(value: str) -> bool:
    alnum = re.sub(r"[\W_]+", "", (value or "").strip())
    return len(alnum) < 2


def suggest_pdf_redactions(
    source: Path,
    ocr_mode: str = "auto",
    ocr_preset: str = "balanced",
    redact_seals: bool = False,
    excluded_tags: list[str] | None = None,
    use_model: bool = True,
) -> dict:
    """Analizza un PDF in locale con Rizzo PII (+ eventuale OCR) e genera i suggerimenti di oscuramento."""
    source = Path(source)
    pdf_bytes = source.read_bytes()
    ocr_mode = pii_ocr.normalize_mode(ocr_mode)
    excluded = {str(t).strip().upper() for t in (excluded_tags or ())}

    ocr_result = pii_ocr.ocr_pdf(pdf_bytes, mode=ocr_mode, preset=ocr_preset)
    ocr_pages_map = ocr_result.get("pages") or {}
    scanned_zero_based = ocr_result.get("ocr_pages") or []
    ocr_missing_for_scanned = bool(scanned_zero_based and not ocr_result.get("available"))

    suggestions: list[dict] = []
    by_tag: dict[str, int] = {}
    used_model_any = False
    sug_counter = 0

    with fitz.open(source) as doc:
        if doc.needs_pass or not doc.is_pdf:
            raise ValueError("Occorre un PDF non protetto")
        page_count = doc.page_count

        for page_idx in range(page_count):
            page = doc[page_idx]
            page_no = page_idx + 1
            page_rect = page.rect

            if page_idx in ocr_pages_map:
                text, char_boxes = _ocr_char_index(ocr_pages_map[page_idx])
                is_ocr_page = True
            else:
                text, char_boxes = _page_char_index(page)
                is_ocr_page = False

            if text.strip():
                ents, used_model = detect_entities(text, use_model=use_model)
                used_model_any = used_model_any or used_model
                for ent in ents:
                    val = re.sub(r"\s+", " ", text[ent["start"] : ent["end"]]).strip()
                    if _too_short(val):
                        continue
                    rects = _span_rects(char_boxes, ent["start"], ent["end"])
                    if not is_ocr_page:
                        rot = page.rotation_matrix
                        rects = [r * rot for r in rects]
                    label = ent["label"]
                    meta = TAG_MAP.get(label, {"label": label, "group": "sensibili"})
                    for r in rects:
                        norm = _normalize_rect(r, page_rect, pad_x=2.2 if is_ocr_page else 1.8, pad_y=1.5 if is_ocr_page else 1.2)
                        if not norm:
                            continue
                        sug_counter += 1
                        enabled = label not in excluded
                        suggestions.append({
                            "id": f"pii-{sug_counter}",
                            "page": page_no,
                            **norm,
                            "label": label,
                            "labelIt": meta["label"],
                            "group": meta.get("group", "sensibili"),
                            "text": val[:80],
                            "score": round(float(ent.get("score", 0.9)), 3),
                            "validated": bool(ent.get("validated", False)),
                            "source": "ocr+" + ent.get("source", "regex") if is_ocr_page else ent.get("source", "regex"),
                            "enabled": enabled,
                        })
                        by_tag[label] = by_tag.get(label, 0) + 1

            # Eventuali timbri/sigilli rilevati dall'OCR su scansione
            if is_ocr_page and redact_seals:
                for sb in ocr_pages_map[page_idx].get("seals") or ():
                    norm = _normalize_rect(fitz.Rect(sb), page_rect, pad_x=2.0, pad_y=2.0)
                    if not norm:
                        continue
                    sug_counter += 1
                    enabled = "TIMBRO" not in excluded
                    suggestions.append({
                        "id": f"pii-{sug_counter}",
                        "page": page_no,
                        **norm,
                        "label": "TIMBRO",
                        "labelIt": "Timbro / Firma (OCR)",
                        "group": "sensibili",
                        "text": "[TIMBRO]",
                        "score": 0.9,
                        "validated": False,
                        "source": "ocr+layout",
                        "enabled": enabled,
                    })
                    by_tag["TIMBRO"] = by_tag.get("TIMBRO", 0) + 1

    # Limita a max 450 suggerimenti per stare comodamente dentro MAX_BOXES=500
    truncated_suggestions = len(suggestions) > 450
    if truncated_suggestions:
        suggestions = suggestions[:450]

    high_risk_count = sum(1 for s in suggestions if s["label"] in HIGH_RISK_TAGS)
    enabled_count = sum(1 for s in suggestions if s["enabled"])
    ner_avail = bool(resolve_ner_model_dir() and _ner_runtime_ok())
    engine_label = (
        "Rizzo PII ONNX + Rete Regex/Checksum"
        if used_model_any
        else ("Rizzo PII Rete Regex/Checksum" + (" (modello AI pronto)" if ner_avail else " (modello AI opzionale)"))
    )

    summary = {
        "total": len(suggestions),
        "enabled": enabled_count,
        "highRiskCount": high_risk_count,
        "needsAnonymization": high_risk_count > 0 or len(suggestions) > 0,
        "byTag": by_tag,
        "pages": page_count,
        "scannedPages": [p + 1 for p in scanned_zero_based],
        "ocrUsedPages": [p + 1 for p in sorted(ocr_pages_map.keys())],
        "ocrAvailable": bool(ocr_result.get("available")),
        "ocrMissingForScanned": ocr_missing_for_scanned,
        "modelUsed": used_model_any,
        "modelAvailable": ner_avail,
        "engineLabel": engine_label,
        "truncated": truncated_suggestions,
    }
    return {
        "suggestions": suggestions,
        "summary": summary,
        "tags": TAGS,
    }
