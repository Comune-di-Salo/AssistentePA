"""Test unitari ed end-to-end locali per Edit PDF (`engine/pdf_editor.py` e `/api/edit-pdf/*`)."""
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

import pdf_editor  # noqa: E402
from core.p7m import P7mError, build_test_p7m  # noqa: E402

try:
    from server import Handler, Server  # noqa: E402
    _SERVER_IMPORT_ERR = None
except ImportError as exc:  # pragma: no cover - ambienti test senza cv2/onnx
    Handler = None  # type: ignore[assignment]
    Server = None  # type: ignore[assignment]
    _SERVER_IMPORT_ERR = exc


def _make_pdf(labels: list[str], *, rotate_first: int = 0) -> bytes:
    with fitz.open() as doc:
        for idx, label in enumerate(labels):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 100), label, fontsize=14)
            if idx == 0 and rotate_first:
                page.set_rotation(rotate_first)
        return doc.tobytes()


class EditPdfEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="edit_pdf_test_")
        self.addCleanup(self.tmp.cleanup)
        self.store = pdf_editor.EditPdfSessionStore(Path(self.tmp.name))

    def test_p7m_unwrapping_der_pem_ber_and_corrupted_rejection(self):
        pdf_bytes = _make_pdf(["Firmato P7M Pag 1", "Firmato P7M Pag 2"])
        for idx, kwargs in enumerate(({}, {"as_pem": True}, {"indefinite_ber": True})):
            p7m = build_test_p7m(pdf_bytes, **kwargs)
            meta = self.store.add_document(p7m, f"atto_{idx}.pdf.p7m")
            self.assertTrue(meta["extractedFromP7m"])
            self.assertTrue(meta["hasSignatures"])
            self.assertEqual(meta["filename"], f"atto_{idx}.pdf")
            self.assertEqual(meta["pages"], 2)
            thumb = self.store.render_page(meta["docId"], 1, thumbnail=True)
            preview = self.store.render_page(meta["docId"], 2, high_resolution=False)
            self.assertTrue(thumb.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertTrue(preview.startswith(b"\x89PNG\r\n\x1a\n"))

        with self.assertRaises(P7mError):
            self.store.add_document(b"not-a-valid-p7m", "corrotto.pdf.p7m")

    def test_reorder_merge_annotations_across_native_and_p7m(self):
        native_meta = self.store.add_document(_make_pdf(["Nativo A", "Nativo B"]), "nativo.pdf")
        p7m_bytes = build_test_p7m(_make_pdf(["Sbustato C"], rotate_first=90))
        p7m_meta = self.store.add_document(p7m_bytes, "delibera.pdf.p7m")

        page_specs = [
            {
                "docId": p7m_meta["docId"],
                "sourcePage": 1,
                "annotations": [
                    {
                        "text": "Comune di Salò € 120",
                        "x": 0.1,
                        "y": 0.15,
                        "width": 0.45,
                        "height": 0.12,
                        "fontSize": 14,
                        "color": "#1d4ed8",
                        "background": "#ffffff",
                        "bold": True,
                    }
                ],
            },
            {"docId": native_meta["docId"], "sourcePage": 2, "annotations": []},
            {"docId": native_meta["docId"], "sourcePage": 1, "annotations": []},
        ]

        out_bytes, mime, out_name, meta = self.store.export_workspace(
            page_specs,
            mode="single",
            output_name="Fascicolo_Unito",
            pdfa=False,
        )
        self.assertEqual(mime, "application/pdf")
        self.assertEqual(out_name, "Fascicolo_Unito.pdf")
        self.assertEqual(meta["count"], 1)

        with fitz.open(stream=out_bytes, filetype="pdf") as out_doc:
            self.assertEqual(out_doc.page_count, 3)
            p1_text = out_doc[0].get_text()
            self.assertIn("Sbustato C", p1_text)
            self.assertIn("Comune di Salò", p1_text)
            self.assertIn("€", p1_text)
            self.assertIn("Nativo B", out_doc[1].get_text())
            self.assertIn("Nativo A", out_doc[2].get_text())

    def test_split_pages_and_split_ranges_and_pdfa_option(self):
        meta = self.store.add_document(_make_pdf(["Pag Uno", "Pag Due", "Pag Tre"]), "origine.pdf")
        pages = [
            {"docId": meta["docId"], "sourcePage": 1, "annotations": []},
            {"docId": meta["docId"], "sourcePage": 2, "annotations": []},
            {"docId": meta["docId"], "sourcePage": 3, "annotations": []},
        ]

        # Split ogni pagina -> ZIP con 3 PDF
        zip_bytes, mime, out_name, info = self.store.export_workspace(
            pages, mode="split_pages", output_name="Atto", pdfa=False
        )
        self.assertEqual(mime, "application/zip")
        self.assertEqual(out_name, "Atto_pagine.zip")
        self.assertEqual(info["count"], 3)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = sorted(zf.namelist())
            self.assertEqual(names, ["Atto_pag_001.pdf", "Atto_pag_002.pdf", "Atto_pag_003.pdf"])
            with fitz.open(stream=zf.read("Atto_pag_002.pdf"), filetype="pdf") as p2:
                self.assertEqual(p2.page_count, 1)
                self.assertIn("Pag Due", p2[0].get_text())

        # Split per intervalli: 1 intervallo -> singolo PDF; 2 intervalli -> ZIP
        single_range_bytes, s_mime, s_name, _ = self.store.export_workspace(
            pages,
            mode="split_ranges",
            ranges=[{"name": "Estratto_1_3", "spec": "1, 3"}],
            pdfa=False,
        )
        self.assertEqual(s_mime, "application/pdf")
        self.assertEqual(s_name, "Estratto_1_3.pdf")
        with fitz.open(stream=single_range_bytes, filetype="pdf") as extracted:
            self.assertEqual(extracted.page_count, 2)
            self.assertIn("Pag Uno", extracted[0].get_text())
            self.assertIn("Pag Tre", extracted[1].get_text())

        multi_range_bytes, m_mime, m_name, m_info = self.store.export_workspace(
            pages,
            mode="split_ranges",
            ranges=[
                {"name": "Parte_A", "spec": "1-2"},
                {"name": "Parte_B", "spec": "3"},
            ],
            output_name="Fascicolo",
            pdfa=False,
        )
        self.assertEqual(m_mime, "application/zip")
        self.assertEqual(m_name, "Fascicolo_intervalli.zip")
        self.assertEqual(m_info["count"], 2)
        with zipfile.ZipFile(io.BytesIO(multi_range_bytes), "r") as zf:
            self.assertEqual(sorted(zf.namelist()), ["Parte_A.pdf", "Parte_B.pdf"])

        with self.assertRaises(ValueError):
            self.store.export_workspace(
                pages,
                mode="split_ranges",
                ranges=[{"name": "Errato", "spec": "1-9"}],
            )

        # Opzione PDF/A-2b via convert_pdfa
        fake_pdfa = _make_pdf(["PDFA-OK"])
        with mock.patch(
            "pdf_editor.convert_pdfa",
            return_value=(fake_pdfa, {"preflight": True, "validated": True, "validator": "verapdf", "format": "PDF/A-2b"}),
        ) as mocked_pdfa:
            pdfa_out, pdfa_mime, pdfa_name, pdfa_info = self.store.export_workspace(
                pages[:1],
                mode="single",
                output_name="Documento",
                pdfa=True,
            )
        mocked_pdfa.assert_called_once()
        self.assertEqual(pdfa_out, fake_pdfa)
        self.assertEqual(pdfa_mime, "application/pdf")
        self.assertEqual(pdfa_name, "Documento_PDF-A-2b.pdf")
        self.assertTrue(pdfa_info["validated"])

    @unittest.skipIf(Server is None, f"Server richiede dipendenze opzionali ({_SERVER_IMPORT_ERR})")
    def test_http_endpoints_end_to_end(self):
        srv = Server(("127.0.0.1", 0), Handler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            p7m = build_test_p7m(_make_pdf(["HTTP P7M 1", "HTTP P7M 2"]))
            req = urllib.request.Request(
                f"{base}/api/edit-pdf/upload",
                data=p7m,
                headers={"Content-Type": "application/pkcs7-mime", "X-Pdf-Name": quote("atto_salo.pdf.p7m")},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                up = json.loads(resp.read())
            self.assertTrue(up["extractedFromP7m"])
            doc_id = up["docId"]

            with urllib.request.urlopen(f"{base}/api/edit-pdf/doc/{doc_id}/page/1?thumb=1", timeout=30) as resp:
                thumb = resp.read()
            self.assertTrue(thumb.startswith(b"\x89PNG\r\n\x1a\n"))

            export_payload = json.dumps({
                "pages": [
                    {"docId": doc_id, "sourcePage": 2, "annotations": [{"text": "Annotazione HTTP", "x": 0.1, "y": 0.1}]},
                    {"docId": doc_id, "sourcePage": 1, "annotations": []},
                ],
                "mode": "single",
                "outputName": "HTTP_Unito",
                "pdfa": False,
            }).encode("utf-8")
            exp_req = urllib.request.Request(
                f"{base}/api/edit-pdf/export",
                data=export_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(exp_req, timeout=30) as resp:
                exported_pdf = resp.read()
            with fitz.open(stream=exported_pdf, filetype="pdf") as out_doc:
                self.assertEqual(out_doc.page_count, 2)
                self.assertIn("HTTP P7M 2", out_doc[0].get_text())
                self.assertIn("Annotazione HTTP", out_doc[0].get_text())
                self.assertIn("HTTP P7M 1", out_doc[1].get_text())

            rm_req = urllib.request.Request(
                f"{base}/api/edit-pdf/remove",
                data=json.dumps({"docId": doc_id}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(rm_req, timeout=30) as resp:
                rm_res = json.loads(resp.read())
            self.assertTrue(rm_res["ok"])
            self.assertTrue(rm_res["removed"])
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
