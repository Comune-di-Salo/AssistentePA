"""Test unitari ed E2E per AcroForm (2 livelli), .docx e PagoPA in Edit PDF."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock
from urllib.parse import quote

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "engine"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import pdf_acroform  # noqa: E402
import pdf_editor  # noqa: E402
import pdf_pagopa  # noqa: E402
from core.ai_adapter import Sha256DiskCache  # noqa: E402
from core.p7m import build_test_p7m  # noqa: E402
from core.schemas import AcroFormField  # noqa: E402

try:
    from server import Handler, Server  # noqa: E402
    _SERVER_IMPORT_ERR = None
except ImportError as exc:  # pragma: no cover
    Handler = None  # type: ignore[assignment]
    Server = None  # type: ignore[assignment]
    _SERVER_IMPORT_ERR = exc


def _make_fake_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Modulo</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()


def _make_form_pdf(*, rotate: int = 0) -> bytes:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "Nome e Cognome: ____________________", fontsize=11)
        page.insert_text((72, 140), "Data nascita: ______________", fontsize=11)
        page.insert_text((72, 180), "[ ] Accetto il regolamento", fontsize=11)
        page.insert_text((72, 210), "☐ Autorizzo il trattamento dati", fontsize=11)
        # Casella ampia con etichetta sopra
        page.insert_text((72, 245), "Note aggiuntive", fontsize=10)
        page.draw_rect(fitz.Rect(72, 255, 420, 310), color=(0, 0, 0), width=1)
        # 5 caselle piccole allineate (es. CAP / CF) -> devono unirsi in 1 campo
        page.insert_text((72, 340), "CAP", fontsize=10)
        for i in range(5):
            x0 = 110 + i * 22
            page.draw_rect(fitz.Rect(x0, 330, x0 + 18, 348), color=(0, 0, 0), width=1)
        # Riga firma
        page.draw_line(fitz.Point(72, 430), fitz.Point(260, 430), color=(0, 0, 0), width=1)
        page.insert_text((72, 445), "Firma del richiedente", fontsize=10)
        if rotate:
            page.set_rotation(rotate)
        return doc.tobytes()


def _make_non_standard_form_pdf() -> bytes:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            (72, 100),
            "Il sottoscritto dichiara di voler partecipare al bando comunale indicando recapito e data di nascita nello spazio dedicato.",
            fontsize=11,
        )
        return doc.tobytes()


def _make_scanned_blank_pdf() -> bytes:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        # Nessun testo nativo, inserisce solo un rettangolo grafico come simulazione immagine
        page.draw_rect(fitz.Rect(40, 40, 50, 50), color=(1, 1, 1), fill=(1, 1, 1))
        return doc.tobytes()


def _make_pagopa_salo_pdf(entries: list[tuple[str, str]]) -> bytes:
    """Genera un PDF PagoPA conforme alle coordinate fisse di `motore_pdf.py`."""
    with fitz.open() as doc:
        for dest, cf in entries:
            page = doc.new_page(width=595, height=842)
            page.insert_text((60, 80), "AVVISO DI PAGAMENTO pagoPA - Comune di Salo'", fontsize=12)
            page.insert_text((310, 170), dest, fontsize=11)
            page.insert_text((260, 476), f"Destinatario {dest}", fontsize=11)
            page.insert_text((60, 520), f"Cod. Fiscale {cf}", fontsize=11)
        return doc.tobytes()


class EditPdfAcroFormPagopaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="edit_pdf_adv_")
        self.addCleanup(self.tmp.cleanup)
        self.store = pdf_editor.EditPdfSessionStore(Path(self.tmp.name))

    def test_docx_and_docx_p7m_upload(self):
        docx_bytes = _make_fake_docx_bytes()
        converted_pdf = _make_form_pdf()

        with mock.patch("pdf_editor.convert_docx_to_pdf_bytes", return_value=(converted_pdf, "word_com")) as mocked:
            meta = self.store.add_document(docx_bytes, "Domanda_Iscrizione.docx")
        mocked.assert_called_once()
        self.assertTrue(meta["convertedFromDocx"])
        self.assertEqual(meta["docxEngine"], "word_com")
        self.assertEqual(meta["filename"], "Domanda_Iscrizione.pdf")
        thumb = self.store.render_page(meta["docId"], 1, thumbnail=True)
        self.assertTrue(thumb.startswith(b"\x89PNG\r\n\x1a\n"))

        p7m_docx = build_test_p7m(docx_bytes)
        with mock.patch("pdf_editor.convert_docx_to_pdf_bytes", return_value=(converted_pdf, "word_com")):
            meta_p7m = self.store.add_document(p7m_docx, "Modulo.docx.p7m")
        self.assertTrue(meta_p7m["convertedFromDocx"])
        self.assertTrue(meta_p7m["extractedFromP7m"])
        self.assertTrue(meta_p7m["hasSignatures"])
        self.assertEqual(meta_p7m["filename"], "Modulo.pdf")

    def test_acroform_level1_deterministic_and_export_with_rotation(self):
        meta = self.store.add_document(_make_form_pdf(rotate=90), "modulo_rot.pdf")
        pages = [{"docId": meta["docId"], "sourcePage": 1}]

        with mock.patch("pdf_acroform.detect_implicit_form_fields") as mocked_ai:
            res = self.store.detect_acroform_fields(pages, ai_fallback=True)
        mocked_ai.assert_not_called()

        fields = res["fields"]
        self.assertFalse(res["aiFallbackUsed"])
        self.assertGreaterEqual(len(fields), 6)
        types = {f["fieldType"] for f in fields}
        self.assertIn("checkbox", types)
        self.assertIn("signature", types)
        self.assertIn("date", types)
        self.assertIn("multiline", types)

        # Verifica che le 5 caselle CAP siano state unite in un solo campo text/cap invece che 5 checkbox
        cap_fields = [f for f in fields if "cap" in f["label"].lower()]
        self.assertEqual(len(cap_fields), 1)
        self.assertEqual(cap_fields[0]["fieldType"], "text")

        # Esporta PDF editabile verificando widget reali e need_appearances
        out_bytes, out_name, exp_meta = self.store.export_acroform_pdf(
            [{"docId": meta["docId"], "sourcePage": 1, "formFields": fields}],
            output_name="Modulo_Compilabile",
        )
        self.assertEqual(out_name, "Modulo_Compilabile.pdf")
        self.assertEqual(exp_meta["totalFields"], len(fields))
        with fitz.open(stream=out_bytes, filetype="pdf") as out_doc:
            widgets = list(out_doc[0].widgets())
            self.assertEqual(len(widgets), len(fields))
            w_types = {w.field_type_string for w in widgets}
            self.assertIn("CheckBox", w_types)
            self.assertIn("Signature", w_types)
            self.assertIn("Text", w_types)

    def test_acroform_level2_ai_fallback_and_scanned_ocr(self):
        # Caso 1: layout non standard -> 0 campi deterministici -> chiama detect_implicit_form_fields
        meta = self.store.add_document(_make_non_standard_form_pdf(), "testo_libero.pdf")
        fake_ai_field = AcroFormField(
            field_type="date",
            page=1,
            bbox=(0.2, 0.3, 0.45, 0.34),
            label="Data di nascita",
            confidence=0.91,
            source="ai",
        )
        with mock.patch("pdf_acroform.detect_implicit_form_fields", return_value=[fake_ai_field]) as mocked_ai:
            res = self.store.detect_acroform_fields(
                [{"docId": meta["docId"], "sourcePage": 1}],
                ai_fallback=True,
            )
        mocked_ai.assert_called_once()
        self.assertTrue(res["aiFallbackUsed"])
        self.assertEqual(res["countsBySource"]["ai"], 1)
        self.assertEqual(res["fields"][0]["fieldType"], "date")

        # Caso 2: pagina scansionata -> usa OCR ONNX locale
        scan_meta = self.store.add_document(_make_scanned_blank_pdf(), "scansione.pdf")
        fake_ocr = {
            "text": "Cognome: ______________\n[ ] Dichiaro",
            "dpi": 200,
            "size": [1653, 2339],
            "lines": [
                {"text": "Cognome: ______________", "bbox": [180, 260, 900, 300], "score": 0.95},
                {"text": "[ ] Dichiaro", "bbox": [180, 340, 500, 380], "score": 0.94},
            ],
        }
        with (
            mock.patch("pdf_acroform.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("pdf_acroform.pii_ocr.normalize_preset", return_value="balanced"),
            mock.patch("pdf_acroform.pii_ocr.ocr_page", return_value=fake_ocr),
            mock.patch("pdf_acroform.detect_implicit_form_fields") as mocked_ai_scan,
        ):
            scan_res = self.store.detect_acroform_fields(
                [{"docId": scan_meta["docId"], "sourcePage": 1}],
                ai_fallback=True,
                use_ocr=True,
                cache=Sha256DiskCache(Path(self.tmp.name) / "ai_cache"),
            )
        mocked_ai_scan.assert_not_called()
        self.assertEqual(scan_res["ocrPages"], [1])
        self.assertGreaterEqual(scan_res["totalFields"], 2)

    def test_pagopa_level1_p7m_and_export_zip(self):
        raw_pdf = _make_pagopa_salo_pdf([
            ("Mario Rossi", "RSSMRA85H12F205Y"),
            ("Anna Bianchi", "BNCNNA90A41H501X"),
        ])
        p7m_bytes = build_test_p7m(raw_pdf)
        meta = self.store.add_document(p7m_bytes, "avvisi_salo.pdf.p7m")

        self.assertTrue(meta["extractedFromP7m"])
        self.assertTrue(meta["pagopaHint"]["detected"])
        self.assertEqual(meta["pagopaHint"]["exactMatches"], 2)
        thumb = self.store.render_page(meta["docId"], 2, thumbnail=True)
        self.assertTrue(thumb.startswith(b"\x89PNG\r\n\x1a\n"))

        pages = [
            {"docId": meta["docId"], "sourcePage": 1},
            {"docId": meta["docId"], "sourcePage": 2},
        ]
        with mock.patch("pdf_pagopa.resolve_pagopa_layout") as mocked_ai:
            detected = self.store.detect_pagopa_notices(pages, ai_fallback=True)
        mocked_ai.assert_not_called()

        self.assertTrue(detected["isPagopaDocument"])
        self.assertEqual(detected["recognizedCount"], 2)
        self.assertEqual(detected["regexCount"], 2)
        self.assertEqual(detected["aiFallbackCount"], 0)
        self.assertEqual(detected["notices"][0]["filename"], "Rossi.pdf")
        self.assertEqual(detected["notices"][1]["filename"], "Bianchi.pdf")
        self.assertEqual(detected["notices"][0]["cfCheck"], "match")

        zip_bytes, mime, zip_name, exp_meta = self.store.export_pagopa_notices(
            pages,
            detected["notices"],
            output_name="Avvisi_Salo",
            pdfa=False,
            include_csv=True,
        )
        self.assertEqual(mime, "application/zip")
        self.assertEqual(zip_name, "Avvisi_Salo.zip")
        self.assertEqual(exp_meta["count"], 2)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = sorted(zf.namelist())
            self.assertEqual(names, ["Bianchi.pdf", "Rossi.pdf", "indice_avvisi.csv"])
            csv_txt = zf.read("indice_avvisi.csv").decode("utf-8-sig")
            self.assertIn("RSSMRA85H12F205Y", csv_txt)

    def test_pagopa_level2_ai_fallback_and_non_pagopa_skips_ai(self):
        # Documento non PagoPA -> 0 chiamate AI
        normal_meta = self.store.add_document(_make_form_pdf(), "normale.pdf")
        self.assertFalse(normal_meta["pagopaHint"]["suspected"])
        with mock.patch("pdf_pagopa.resolve_pagopa_layout") as mocked_ai:
            non_pagopa = self.store.detect_pagopa_notices(
                [{"docId": normal_meta["docId"], "sourcePage": 1}],
                ai_fallback=True,
            )
        mocked_ai.assert_not_called()
        self.assertFalse(non_pagopa["isPagopaDocument"])

        # Documento PagoPA con layout non standard -> chiama resolve_pagopa_layout
        with fitz.open() as doc:
            p = doc.new_page(width=595, height=842)
            p.insert_text((50, 100), "Avviso di pagamento pagoPA - Ente Comune di Salo'", fontsize=12)
            p.insert_text((50, 140), "Intestatario: Luigi Verdi - Codice Fiscale: VRDLGU80B10F205K", fontsize=11)
            weird_bytes = doc.tobytes()

        weird_meta = self.store.add_document(weird_bytes, "pagopa_strano.pdf")
        self.assertTrue(weird_meta["pagopaHint"]["suspected"])
        self.assertFalse(weird_meta["pagopaHint"]["detected"])

        ai_payload = {
            "page": 1,
            "destinatario": "Luigi Verdi",
            "nome": "Luigi",
            "cognome": "Verdi",
            "codiceFiscale": "VRDLGU80B10F205K",
            "confidence": 0.94,
            "modelUsed": "gemini-3.8-flash",
            "providerUsed": "Google Gemini",
            "cached": False,
        }
        with mock.patch("pdf_pagopa.resolve_pagopa_layout", return_value=ai_payload) as mocked_ai:
            res = self.store.detect_pagopa_notices(
                [{"docId": weird_meta["docId"], "sourcePage": 1}],
                ai_fallback=True,
            )
        mocked_ai.assert_called_once()
        self.assertTrue(res["isPagopaDocument"])
        self.assertEqual(res["aiFallbackCount"], 1)
        self.assertEqual(res["notices"][0]["source"], "ai")
        self.assertEqual(res["notices"][0]["filename"], "Verdi.pdf")

    @unittest.skipIf(Server is None, f"Server richiede dipendenze opzionali ({_SERVER_IMPORT_ERR})")
    def test_http_acroform_and_pagopa_endpoints(self):
        srv = Server(("127.0.0.1", 0), Handler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            # 1) Upload PagoPA .pdf.p7m -> detect -> export ZIP
            p7m = build_test_p7m(_make_pagopa_salo_pdf([("Elena Neri", "NRELNE88C55F205Z")]))
            up_req = urllib.request.Request(
                f"{base}/api/edit-pdf/upload",
                data=p7m,
                headers={"Content-Type": "application/pkcs7-mime", "X-Pdf-Name": quote("pagopa.pdf.p7m")},
                method="POST",
            )
            with urllib.request.urlopen(up_req, timeout=30) as resp:
                up_pagopa = json.loads(resp.read())
            self.assertTrue(up_pagopa["pagopaHint"]["detected"])

            det_req = urllib.request.Request(
                f"{base}/api/edit-pdf/pagopa/detect",
                data=json.dumps({"pages": [{"docId": up_pagopa["docId"], "sourcePage": 1}], "aiFallback": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(det_req, timeout=30) as resp:
                det_res = json.loads(resp.read())
            self.assertEqual(det_res["recognizedCount"], 1)

            exp_pagopa_req = urllib.request.Request(
                f"{base}/api/edit-pdf/pagopa/export",
                data=json.dumps({
                    "pages": [{"docId": up_pagopa["docId"], "sourcePage": 1}],
                    "notices": det_res["notices"],
                    "outputName": "Lotto_PagoPA",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(exp_pagopa_req, timeout=30) as resp:
                zip_data = resp.read()
            with zipfile.ZipFile(io.BytesIO(zip_data), "r") as zf:
                self.assertIn("Neri.pdf", zf.namelist())
                self.assertIn("indice_avvisi.csv", zf.namelist())

            # 2) Upload modulo PDF -> detect AcroForm -> export AcroForm PDF
            up_form_req = urllib.request.Request(
                f"{base}/api/edit-pdf/upload",
                data=_make_form_pdf(),
                headers={"Content-Type": "application/pdf", "X-Pdf-Name": "modulo.pdf"},
                method="POST",
            )
            with urllib.request.urlopen(up_form_req, timeout=30) as resp:
                up_form = json.loads(resp.read())

            acro_det_req = urllib.request.Request(
                f"{base}/api/edit-pdf/acroform/detect",
                data=json.dumps({"pages": [{"docId": up_form["docId"], "sourcePage": 1}], "aiFallback": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(acro_det_req, timeout=30) as resp:
                acro_det = json.loads(resp.read())
            self.assertGreaterEqual(acro_det["totalFields"], 5)

            acro_exp_req = urllib.request.Request(
                f"{base}/api/edit-pdf/acroform/export",
                data=json.dumps({
                    "pages": [{"docId": up_form["docId"], "sourcePage": 1, "formFields": acro_det["fields"]}],
                    "outputName": "Modulo_HTTP",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(acro_exp_req, timeout=30) as resp:
                acro_pdf = resp.read()
            with fitz.open(stream=acro_pdf, filetype="pdf") as out_doc:
                self.assertEqual(len(list(out_doc[0].widgets())), acro_det["totalFields"])
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
