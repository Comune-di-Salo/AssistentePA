"""Operazioni PDF locali: oscuramento permanente e conversione PDF/A-2b.

Non modifica mai il documento originale. Non effettua richieste di rete.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pymupdf as fitz

try:
    from core.p7m import is_p7m_filename, unwrap_document_bytes, unwrap_document_path
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine.core.p7m import is_p7m_filename, unwrap_document_bytes, unwrap_document_path

MAX_BOXES = 500


def _open_pdf_document(source: Path) -> tuple[fitz.Document, bool]:
    """Apre un PDF nativo o una busta `.p7m`/`.pdf.p7m` senza alterare il file originale."""
    src = Path(source)
    if is_p7m_filename(src.name):
        unwrapped = unwrap_document_path(src, require_pdf=True)
        return fitz.open(stream=unwrapped.payload, filetype="pdf"), True
    head = src.read_bytes()[:64].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith(b"%PDF-"):
        unwrapped = unwrap_document_path(src, require_pdf=True)
        return fitz.open(stream=unwrapped.payload, filetype="pdf"), unwrapped.extracted_from_p7m
    return fitz.open(src), False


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
    doc, _from_p7m = _open_pdf_document(Path(source))
    with doc:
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
    doc, from_p7m = _open_pdf_document(Path(source))
    with doc:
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
        has_signatures = bool((sig_flag and sig_flag > 0) or from_p7m)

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
            "extractedFromP7m": from_p7m,
            "signatureFlag": sig_flag,
            "pages": doc.page_count,
            "scannedPages": scanned_pages,
            "isScanned": len(scanned_pages) > 0,
            "needsConversion": not is_pdfa,
            "summary": summary,
        }


def _win_no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def is_docx_filename(name: str) -> bool:
    """Restituisce True se il nome file (anche imbustato in .p7m) ha estensione .docx."""
    base = re.sub(r"(\.p7m)+$", "", str(name or "").strip(), flags=re.IGNORECASE)
    return base.lower().endswith(".docx")


def is_docx_bytes(data: bytes) -> bool:
    """Verifica se i byte rappresentano un archivio OOXML Word (.docx) valido."""
    if not data or len(data) < 4 or data[:4] != b"PK\x03\x04":
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            return "word/document.xml" in zf.namelist()
    except zipfile.BadZipFile:
        return False


def _convert_docx_word_win32com(docx_path: Path, pdf_path: Path) -> bool:
    """Converte un DOCX in PDF tramite Microsoft Word COM (pywin32) se disponibile."""
    if os.name != "nt":
        return False
    try:
        import pythoncom  # type: ignore[import-not-found]
        import win32com.client  # type: ignore[import-not-found]
    except ImportError:
        return False

    initialized = False
    word = None
    doc = None
    try:
        pythoncom.CoInitialize()
        initialized = True
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(
            str(docx_path.resolve()),
            ConfirmConversions=False,
            ReadOnly=True,
            AddToRecentFiles=False,
        )
        # 17 == wdExportFormatPDF
        doc.ExportAsFixedFormat(str(pdf_path.resolve()), 17)
        return pdf_path.is_file() and pdf_path.stat().st_size > 0
    except Exception:
        return False
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        if initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _convert_docx_word_powershell(docx_path: Path, pdf_path: Path) -> bool:
    """Converte un DOCX in PDF tramite Word COM via PowerShell senza dipendenze pip aggiuntive."""
    if os.name != "nt":
        return False
    ps = shutil.which("powershell.exe") or shutil.which("powershell")
    if not ps:
        return False

    script = (
        "$ErrorActionPreference = 'Stop'\n"
        "$inPath = $env:ASSISTENTE_DOCX_IN\n"
        "$outPath = $env:ASSISTENTE_PDF_OUT\n"
        "$word = $null; $doc = $null\n"
        "try {\n"
        "  $word = New-Object -ComObject Word.Application\n"
        "  $word.Visible = $false\n"
        "  $word.DisplayAlerts = 0\n"
        "  $doc = $word.Documents.Open($inPath, $false, $true, $false)\n"
        "  $doc.ExportAsFixedFormat($outPath, 17)\n"
        "} finally {\n"
        "  if ($doc -ne $null) { try { $doc.Close($false) } catch {}; try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($doc) } catch {} }\n"
        "  if ($word -ne $null) { try { $word.Quit() } catch {}; try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) } catch {} }\n"
        "}\n"
    )
    env = {
        **os.environ,
        "ASSISTENTE_DOCX_IN": str(docx_path.resolve()),
        "ASSISTENTE_PDF_OUT": str(pdf_path.resolve()),
    }
    try:
        job = subprocess.run(
            [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=90,
            check=False,
            creationflags=_win_no_window_flags(),
        )
        return job.returncode == 0 and pdf_path.is_file() and pdf_path.stat().st_size > 0
    except Exception:
        return False


def _soffice_binary() -> str | None:
    explicit = os.getenv("PDF_SUITE_SOFFICE_BIN", "").strip()
    if explicit and Path(explicit).is_file():
        return str(Path(explicit).resolve())
    for name in ("soffice.exe", "soffice"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        for candidate in (
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ):
            if candidate.is_file():
                return str(candidate)
    return None


def _convert_docx_libreoffice(docx_path: Path, pdf_path: Path) -> bool:
    """Fallback LibreOffice headless per convertire un DOCX in PDF."""
    soffice = _soffice_binary()
    if not soffice:
        return False
    profile_dir = pdf_path.parent / "lo_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    profile_uri = profile_dir.resolve().as_uri()
    cmd = [
        soffice,
        "--headless",
        "--norestore",
        "--nolockcheck",
        f"-env:UserInstallation={profile_uri}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(pdf_path.parent),
        docx_path.name,
    ]
    try:
        job = subprocess.run(
            cmd,
            cwd=docx_path.parent,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
            check=False,
            creationflags=_win_no_window_flags(),
        )
    except Exception:
        return False
    generated = docx_path.with_suffix(".pdf")
    if job.returncode != 0 or not generated.is_file() or generated.stat().st_size == 0:
        return False
    if generated.resolve() != pdf_path.resolve():
        shutil.move(str(generated), str(pdf_path))
    return pdf_path.is_file() and pdf_path.stat().st_size > 0


def convert_docx_to_pdf_bytes(data: bytes, filename: str = "documento.docx") -> tuple[bytes, str]:
    """Converte un documento Word (.docx) in PDF usando Word COM con fallback LibreOffice."""
    if not is_docx_bytes(data):
        raise ValueError("Il file selezionato non è un documento Word (.docx) valido o è corrotto.")

    with tempfile.TemporaryDirectory(prefix="pdfsuite_docx_") as temp:
        tempdir = Path(temp)
        docx_path = tempdir / "input.docx"
        pdf_path = tempdir / "output.pdf"
        docx_path.write_bytes(data)

        if _convert_docx_word_win32com(docx_path, pdf_path) or _convert_docx_word_powershell(docx_path, pdf_path):
            return pdf_path.read_bytes(), "word_com"
        if _convert_docx_libreoffice(docx_path, pdf_path):
            return pdf_path.read_bytes(), "libreoffice"

    raise RuntimeError(
        "Conversione DOCX non disponibile su questo PC: Microsoft Word e LibreOffice non risultano installati. "
        "Esporta prima il file in PDF da Word oppure installa Microsoft Word o LibreOffice."
    )


def _verapdf_binary() -> str | None:
    explicit = os.getenv("PDF_SUITE_VERAPDF_BIN", "").strip()
    if explicit:
        candidate = Path(explicit)
        if candidate.is_file():
            return str(candidate.resolve())
    base_roots = [Path(sys.executable).resolve().parent, Path(__file__).resolve().parents[1]]
    for root in base_roots:
        for rel in ("verapdf/verapdf.bat", "verapdf/verapdf.exe", "verapdf/verapdf", "dist/verapdf/verapdf.bat", "dist/verapdf/verapdf"):
            cand = root / rel
            if cand.is_file():
                return str(cand.resolve())
    for name in ("verapdf.bat", "verapdf.cmd", "verapdf.exe", "verapdf"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _validate_pdfa_verapdf(output: Path) -> dict | None:
    """Esegue la validazione ISO PDF/A-2b con VeraPDF offline se installato."""
    verapdf_bin = _verapdf_binary()
    if not verapdf_bin:
        return None
    cmd = [verapdf_bin, "--flavour", "2b", "--format", "mrr", output.name]
    try:
        job = subprocess.run(
            cmd,
            cwd=output.parent,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
            creationflags=_win_no_window_flags(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Validazione VeraPDF interrotta dopo due minuti.") from exc

    stdout = (job.stdout or "").strip()
    report_elem = None
    if stdout:
        try:
            root = ET.fromstring(stdout)
            for elem in root.iter():
                if elem.tag.split("}")[-1] == "validationReport":
                    report_elem = elem
                    break
        except ET.ParseError:
            report_elem = None

    if report_elem is not None:
        compliant = str(report_elem.attrib.get("isCompliant", "")).strip().lower() == "true"
        if compliant and job.returncode == 0:
            return {
                "validated": True,
                "validator": "verapdf",
                "details": "Validazione ISO PDF/A-2b (VeraPDF) superata.",
            }
        failed_msgs: list[str] = []
        for elem in report_elem.iter():
            if elem.tag.split("}")[-1] == "rule" and str(elem.attrib.get("status", "")).lower() == "failed":
                for child in elem:
                    if child.tag.split("}")[-1] == "description" and child.text:
                        failed_msgs.append(child.text.strip())
                        break
            if len(failed_msgs) >= 3:
                break
        detail = "; ".join(failed_msgs) if failed_msgs else (job.stderr or stdout)[-300:]
        raise RuntimeError(f"Validazione ISO PDF/A-2b (VeraPDF) non superata: {detail}")

    snippet = (job.stderr or stdout or "output non valido")[-300:]
    raise RuntimeError(f"Errore durante la validazione VeraPDF: {snippet}")


def _preflight_pdfa(output: Path) -> dict:
    """Controllo preliminare, fallback quando veraPDF non è installato."""
    with fitz.open(output) as doc:
        if doc.is_encrypted or not doc.is_pdf or doc.page_count < 1:
            raise RuntimeError("Il risultato PDF/A non è leggibile")
        xml = doc.get_xml_metadata() or ""
        part = re.search(r"pdfaid:part\s*=\s*['\"](\d+)['\"]|<pdfaid:part>\s*(\d+)\s*</pdfaid:part>", xml)
        conf = re.search(r"pdfaid:conformance\s*=\s*['\"]([A-Za-z])['\"]|<pdfaid:conformance>\s*([A-Za-z])\s*</pdfaid:conformance>", xml)
        intent = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
        if not part or (part.group(1) or part.group(2)) != "2" or not conf or (conf.group(1) or conf.group(2)).upper() != "B" or intent[0] == "null":
            raise RuntimeError("Il file prodotto non dichiara correttamente PDF/A-2b con profilo colore")
        return {
            "format": "PDF/A-2b",
            "pages": doc.page_count,
            "preflight": True,
            "validated": False,
            "validator": "preflight",
        }


def convert_pdfa(source: Path) -> tuple[bytes, dict]:
    """Converte PDF, .p7m o .docx in PDF/A-2b con validazione VeraPDF (fallback preflight)."""
    src_path = Path(source)
    raw_bytes = src_path.read_bytes()
    docx_engine = ""
    if is_p7m_filename(src_path.name) or not (
        raw_bytes[:64].lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"%PDF-") or is_docx_bytes(raw_bytes)
    ):
        unwrapped = unwrap_document_bytes(raw_bytes, src_path.name, require_pdf=False)
        payload = unwrapped.payload
        effective_name = unwrapped.filename
    else:
        payload = raw_bytes
        effective_name = src_path.name

    if is_docx_filename(effective_name) or is_docx_bytes(payload):
        pdf_bytes, docx_engine = convert_docx_to_pdf_bytes(payload, effective_name)
    elif payload[:64].lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"%PDF-"):
        pdf_bytes = payload
    else:
        raise ValueError("Formato non supportato per la conversione in PDF/A: usa un PDF, un .p7m o un .docx.")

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
        (tempdir / "input.pdf").write_bytes(pdf_bytes)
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
                                 timeout=180, check=False, creationflags=_win_no_window_flags())
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Conversione PDF/A interrotta dopo tre minuti") from exc
        if job.returncode != 0 or not result.is_file():
            raise RuntimeError("Conversione PDF/A-2b non riuscita; il documento potrebbe contenere elementi incompatibili. "
                               + (job.stderr or job.stdout)[-450:])
        report = _preflight_pdfa(result)
        vera = _validate_pdfa_verapdf(result)
        if vera is not None:
            report["validated"] = True
            report["validator"] = vera["validator"]
            report["validationMessage"] = vera["details"]
        else:
            report["validationMessage"] = "Pre-verifica PDF/A-2b superata (VeraPDF non installato su questo PC)."
        if docx_engine:
            report["docxEngine"] = docx_engine
        return result.read_bytes(), report
