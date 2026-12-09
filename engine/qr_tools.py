"""Motore locale QR Code Generator integrato da qr_generator.

Genera QR Code PNG ad alta correzione d'errore (H) con inserimento opzionale
di un logo circolare centrato (logo istituzionale precaricato del Comune di Salò
oppure immagine caricata dall'utente).
"""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw
import qrcode

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
PRELOADED_LOGO_PATH = ASSETS_DIR / "comune_salo_logo.png"

MIN_QR_SIZE = 300
MAX_QR_SIZE = 1000
DEFAULT_QR_SIZE = 500

MIN_LOGO_SIZE = 30
MAX_LOGO_SIZE = 250
DEFAULT_LOGO_SIZE = 100

MAX_LOGO_BYTES = 10 * 1024 * 1024  # 10 MB


def get_qr_status() -> dict:
    """Restituisce i metadati e i limiti dello strumento QR Code Generator."""
    return {
        "preloadedLogoAvailable": PRELOADED_LOGO_PATH.is_file(),
        "preloadedLogoName": "Logo del Comune di Salò",
        "minQrSize": MIN_QR_SIZE,
        "maxQrSize": MAX_QR_SIZE,
        "defaultQrSize": DEFAULT_QR_SIZE,
        "minLogoSize": MIN_LOGO_SIZE,
        "maxLogoSize": MAX_LOGO_SIZE,
        "defaultLogoSize": DEFAULT_LOGO_SIZE,
    }


def read_preloaded_logo_bytes() -> Optional[bytes]:
    """Legge i byte del logo istituzionale precaricato, se presente."""
    if not PRELOADED_LOGO_PATH.is_file():
        return None
    return PRELOADED_LOGO_PATH.read_bytes()


def normalize_url(raw_url: str) -> str:
    """Pulisce e normalizza l'URL da codificare (aggiungendo https:// se assente)."""
    url = str(raw_url or "").strip()
    if not url:
        raise ValueError("Inserisci un URL valido prima di generare il QR Code.")
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


def decode_base64_image(data_b64: str) -> bytes:
    """Decodifica un'immagine base64 (eventualmente con prefisso data URL)."""
    raw = str(data_b64 or "").strip()
    if not raw:
        raise ValueError("Seleziona un file immagine logo (.png o .jpg) prima di generare.")
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1].strip()
    try:
        decoded = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise ValueError("Formato immagine logo non valido.") from exc
    if not decoded or len(decoded) > MAX_LOGO_BYTES:
        raise ValueError("Il file logo è vuoto oppure supera il limite di 10 MB.")
    return decoded


def _insert_circular_logo(qr_img: Image.Image, logo_img: Image.Image, qr_size: int, logo_size: int) -> None:
    """Inserisce il logo centrato nel QR code con margine bianco circolare."""
    logo_resized = logo_img.convert("RGBA").resize((logo_size, logo_size), Image.Resampling.LANCZOS)

    margin = int(qr_size * 0.02)
    final_logo_size = logo_size + (margin * 2)

    logo_with_margin = Image.new("RGBA", (final_logo_size, final_logo_size), (255, 255, 255, 255))
    logo_with_margin.paste(logo_resized, (margin, margin), logo_resized)

    mask = Image.new("L", (final_logo_size, final_logo_size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([0, 0, final_logo_size, final_logo_size], fill=255)

    pos = ((qr_size - final_logo_size) // 2, (qr_size - final_logo_size) // 2)
    qr_img.paste(logo_with_margin, pos, mask)


def generate_qr_png(
    url: str,
    *,
    qr_size: int = DEFAULT_QR_SIZE,
    logo_source: str = "none",
    logo_size: int = DEFAULT_LOGO_SIZE,
    custom_logo_bytes: Optional[bytes] = None,
) -> tuple[bytes, str]:
    """Genera un QR Code PNG ad alta correzione d'errore (H) e restituisce (png_bytes, normalized_url)."""
    normalized = normalize_url(url)

    try:
        size = int(qr_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("Dimensione QR Code non valida.") from exc
    if size < MIN_QR_SIZE or size > MAX_QR_SIZE:
        raise ValueError(f"La dimensione del QR Code deve essere compresa tra {MIN_QR_SIZE} e {MAX_QR_SIZE} px.")

    try:
        l_size = int(logo_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("Dimensione logo non valida.") from exc
    if l_size < MIN_LOGO_SIZE or l_size > MAX_LOGO_SIZE:
        raise ValueError(f"La dimensione del logo deve essere compresa tra {MIN_LOGO_SIZE} e {MAX_LOGO_SIZE} px.")

    source = str(logo_source or "none").strip().lower()
    if source not in ("none", "preloaded", "upload"):
        raise ValueError("Opzione logo non valida.")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    try:
        qr.add_data(normalized)
        qr.make(fit=True)
    except qrcode.exceptions.DataOverflowError as exc:
        raise ValueError(
            "Il link è troppo lungo per essere codificato con il livello di correzione (H) "
            "necessario per il logo. Riduci la lunghezza del link o usa un URL abbreviato."
        ) from exc

    qr_img = qr.make_image(fill_color=(0, 0, 0), back_color=(255, 255, 255)).convert("RGBA")
    qr_img = qr_img.resize((size, size), Image.Resampling.NEAREST)

    logo_img: Optional[Image.Image] = None
    if source == "preloaded":
        if not PRELOADED_LOGO_PATH.is_file():
            raise ValueError("Logo precaricato del Comune di Salò non trovato.")
        with Image.open(PRELOADED_LOGO_PATH) as loaded:
            logo_img = loaded.convert("RGBA")
    elif source == "upload":
        if not custom_logo_bytes:
            raise ValueError("Carica un file immagine (.png o .jpg) prima di generare il QR Code con logo personalizzato.")
        try:
            with Image.open(io.BytesIO(custom_logo_bytes)) as loaded:
                logo_img = loaded.convert("RGBA")
        except Exception as exc:
            raise ValueError("Impossibile leggere l'immagine del logo caricata (usa PNG o JPG).") from exc

    if logo_img is not None:
        _insert_circular_logo(qr_img, logo_img, size, l_size)

    buf = io.BytesIO()
    qr_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), normalized
