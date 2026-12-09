"""Operazioni PDF locali: oscuramento permanente e conversione PDF/A-2b.

Non modifica mai il documento originale. Non effettua richieste di rete.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf as fitz

MAX_BOXES = 500


def _validate_boxes(boxes, pages):
    if not isinstance(boxes, list) or not boxes or len(boxes) > MAX_BOXES:
        raise ValueError("Seleziona da 1 a 500 aree da oscurare")
    results = {}
    for item in boxes:
        if not isinstance(item, dict) or type(item.get("page")) is not int:
            raise ValueError("Pagina dell'oscuramento non valida")
        n = item["page"]
        if n < 1 or n > pages:
            raise ValueError("Pagina dell'oscuramento fuori intervallo")
        coords = [item.get(k) for k in ("x0", "y0", "x1", "y1")]
        if any(type(v) not in (float, int) or not 0 <= v <= 1 for v in coords):
            raise ValueError("Coordinate dell'oscuramento non valide")
        x0, y0, x1, y1 = coords
        if x1 - x0 < 0.002 or y1 - y0 < 0.002:
            raise ValueError("Seleziona un'area più grande per oscurare")
        results.setdefault(n, []).append((x0, y0, x1, y1))
    return results


def redact_pdf(source: Path, boxes: list[dict]) -> bytes:
    """Rimuove testo, pixel delle immagini, grafica e dati accessori dai riquadri.

    Le coordinate inviate dalla UI sono frazioni [0, 1] del rettangolo
    VISIBILE della pagina: occorre deruotarle per usare add_redact_annot.
    """
    with fitz.open(source) as doc:
        if doc.needs_pass or not doc.is_pdf:
            raise ValueError("Occorre un PDF non protetto")
        marks = _validate_boxes(boxes, doc.page_count)
        for n, rectangles in marks.items():
            page = doc[n - 1]
            for x0, y0, x1, y1 in rectangles:
                visible = fitz.Rect(
                    x0 * page.rect.width, y0 * page.rect.height,
                    x1 * page.rect.width, y1 * page.rect.height,
                )
                raw = visible * page.derotation_matrix
                page.add_redact_annot(raw, fill=(0, 0, 0), cross_out=False)
            page.apply_redactions(
                images=fitz.PDF_REDACT_IMAGE_PIXELS,
                graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                text=fitz.PDF_REDACT_TEXT_REMOVE,
            )
        # I file allegati, metadati/XMP, azioni JavaScript, testo invisibile,
        # miniature e campi modulo possono trattenere copie dei dati personali.
        doc.scrub(redactions=False, redact_images=0)
        return doc.tobytes(garbage=4, deflate=True, clean=True)


def _gs_binary():
    path = os.getenv("PDF_SUITE_GS_BIN", "").strip()
    if path:
        if Path(path).is_file():
            return str(Path(path).resolve())
        raise RuntimeError("Il motore Ghostscript incluso non è disponibile")
    for name in ("gswin64c.exe", "gswin32c.exe", "gs"):
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError("Conversione PDF/A non disponibile: Ghostscript non trovato. Usa la versione Windows completa.")


def _icc_profile(gs_bin):
    explicit = os.getenv("PDF_SUITE_GS_ICC", "").strip()
    root = Path(gs_bin).resolve().parent.parent
    candidates = ([Path(explicit)] if explicit else []) + [
        root / "iccprofiles" / "srgb.icc",
        root / "iccprofiles" / "sRGB.icc",
        Path("/usr/share/color/icc/ghostscript/srgb.icc"),
        Path("/usr/share/color/icc/sRGB.icc"),
    ]
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise RuntimeError("Profilo colore sRGB necessario per PDF/A non trovato")


def _ps_literal(path: Path):
    # I percorsi Windows sono passati a Ghostscript con slash e caratteri
    # speciali PostScript escapati, evitando interpretazioni accidentali.
    return str(path).replace("\\", "/").replace("(", "\\(").replace(")", "\\)")


def _pdfa_prefix(icc: Path):
    # PDFMark OutputIntent per un profilo RGB a tre componenti.
    # PDF/A-2b viene impostato dal flag Ghostscript -dPDFA=2.
    return (
        "%!PS\n"
        f"/ICCProfile ({_ps_literal(icc)}) def\n"
        "[/_objdef {icc_PDFA} /type /stream /OBJ pdfmark\n"
        "[{icc_PDFA} << /N 3 >> /PUT pdfmark\n"
        "[{icc_PDFA} ICCProfile (r) file /PUT pdfmark\n"
        "[/_objdef {OutputIntent_PDFA} /type /dict /OBJ pdfmark\n"
        "[{OutputIntent_PDFA} << /Type /OutputIntent /S /GTS_PDFA1 "
        "/DestOutputProfile {icc_PDFA} "
        "/OutputConditionIdentifier (sRGB) >> /PUT pdfmark\n"
        "[{Catalog} << /OutputIntents [ {OutputIntent_PDFA} ] >> /PUT pdfmark\n"
    )


def inspect_pdfa(source: Path) -> dict:
    """Ispeziona un PDF locale per verificare se dichiara già conformità PDF/A e se è scansionato."""
    with fitz.open(source) as doc:
        if doc.needs_pass or not doc.is_pdf or doc.page_count < 1:
            raise ValueError("Occorre un PDF non protetto e leggibile")
        xml = doc.get_xml_metadata() or ""
        part_m = re.search(
            r"pdfaid:part\s*=\s*['\"](\d+)['\"]|<pdfaid:part>\s*(\d+)\s*</pdfaid:part>",
            xml,
            re.IGNORECASE,
        )
        conf_m = re.search(
            r"pdfaid:conformance\s*=\s*['\"]([A-Za-z]+)['\"]|<pdfaid:conformance>\s*([A-Za-z]+)\s*</pdfaid:conformance>",
            xml,
            re.IGNORECASE,
        )
        part = (part_m.group(1) or part_m.group(2)) if part_m else None
        conformance = ((conf_m.group(1) or conf_m.group(2)) if conf_m else None)
        if conformance:
            conformance = conformance.lower()

        intent = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
        has_output_intent = bool(intent and intent[0] != "null")
        sig_flag = doc.get_sigflags() if hasattr(doc, "get_sigflags") else -1
        has_signatures = bool(sig_flag and sig_flag > 0)

        scanned_pages: list[int] = []
        for idx, page in enumerate(doc, start=1):
            alnum = sum(ch.isalnum() for ch in (page.get_text() or ""))
            if alnum < 20:
                scanned_pages.append(idx)

        is_pdfa = bool(part and conformance and has_output_intent)
        declared_pdfa = bool(part and conformance)
        label = f"PDF/A-{part}{conformance}" if declared_pdfa else "PDF standard (non PDF/A)"

        if is_pdfa:
            summary = f"Conforme a {label} con profilo colore incorporato (controllo preliminare)."
        elif declared_pdfa and not has_output_intent:
            summary = f"Dichiara {label} nei metadati XMP ma manca OutputIntents/profilo colore: consigliata rigenerazione in PDF/A-2b."
        else:
            summary = "Il documento non è in formato PDF/A: è consigliata la conversione in PDF/A-2b prima della pubblicazione o conservazione."

        return {
            "isPdfa": is_pdfa,
            "declaredPdfa": declared_pdfa,
            "part": part,
            "conformance": conformance,
            "label": label,
            "hasOutputIntent": has_output_intent,
            "hasSignatures": has_signatures,
            "signatureFlag": sig_flag,
            "pages": doc.page_count,
            "scannedPages": scanned_pages,
            "isScanned": len(scanned_pages) > 0,
            "needsConversion": not is_pdfa,
            "summary": summary,
        }


def _preflight_pdfa(output: Path) -> dict:
    """Controllo preliminare, NON sostituisce la validazione ISO con veraPDF."""
    with fitz.open(output) as doc:
        if doc.is_encrypted or not doc.is_pdf or doc.page_count < 1:
            raise RuntimeError("Il risultato PDF/A non è leggibile")
        xml = doc.get_xml_metadata() or ""
        part = re.search(r"pdfaid:part\s*=\s*['\"](\d+)['\"]|<pdfaid:part>\s*(\d+)\s*</pdfaid:part>", xml)
        conf = re.search(r"pdfaid:conformance\s*=\s*['\"]([A-Za-z])['\"]|<pdfaid:conformance>\s*([A-Za-z])\s*</pdfaid:conformance>", xml)
        intent = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
        if not part or (part.group(1) or part.group(2)) != "2" or not conf or (conf.group(1) or conf.group(2)).upper() != "B" or intent[0] == "null":
            raise RuntimeError("Il file prodotto non dichiara correttamente PDF/A-2b con profilo colore")
        return {"format": "PDF/A-2b", "pages": doc.page_count, "preflight": True, "validated": False}


def convert_pdfa(source: Path) -> tuple[bytes, dict]:
    """Converte in PDF/A-2b usando Ghostscript offline con sRGB incorporato.

    Il livello di conformità è dichiarato e controllato preliminarmente.
    Per una certificazione completa eseguire veraPDF indipendentemente.
    """
    ghostscript = _gs_binary()
    profile = _icc_profile(ghostscript)
    with tempfile.TemporaryDirectory(prefix="pdfsuite_pdfa_") as temp:
        tempdir = Path(temp)
        prefix = tempdir / "pdfa_profile.ps"
        result = tempdir / "archivio_pdfa2b.pdf"
        # Ghostscript riceve solo nomi relativi ASCII: in Windows la cartella
        # dell'app, il profilo sRGB o il TEMP dell'utente possono contenere
        # accenti (es. "Salò"). Il percorso completo dentro al PostScript
        # causava UnicodeEncodeError durante write_text(encoding="ascii").
        # Usiamo cwd per risolvere i file, senza esporre quei percorsi al PS.
        shutil.copyfile(profile, tempdir / "srgb.icc")
        shutil.copyfile(source, tempdir / "input.pdf")
        prefix.write_text(_pdfa_prefix(Path("srgb.icc")), encoding="ascii")
        command = [
            ghostscript, "-dBATCH", "-dNOPAUSE", "-dSAFER", "-q",
            "-sDEVICE=pdfwrite", "-dPDFA=2", "-dPDFACompatibilityPolicy=2",
            "-sColorConversionStrategy=RGB", "-dEmbedAllFonts=true", "-dSubsetFonts=true",
            "-dDetectDuplicateImages=true", "--permit-file-read=srgb.icc",
            "-sOutputFile=archivio_pdfa2b.pdf", "pdfa_profile.ps", "input.pdf",
        ]
        try:
            job = subprocess.run(command, cwd=tempdir, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace",
                                 timeout=180, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Conversione PDF/A interrotta dopo tre minuti") from exc
        if job.returncode != 0 or not result.is_file():
            raise RuntimeError("Conversione PDF/A-2b non riuscita; il documento potrebbe contenere elementi incompatibili. "
                               + (job.stderr or job.stdout)[-450:])
        report = _preflight_pdfa(result)
        return result.read_bytes(), report
