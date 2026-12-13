"""Test unitari per il modulo trasversale OCR (`engine/ocr_tools.py`)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import config_store  # noqa: E402
import ocr_tools  # noqa: E402
from core import ai_adapter  # noqa: E402
from core.ai_adapter import Sha256DiskCache  # noqa: E402
from core.p7m import P7mError, build_test_p7m  # noqa: E402


def _make_blank_pdf(pages: int = 1, *, rotate_first: int = 0) -> bytes:
    with fitz.open() as doc:
        for idx in range(pages):
            page = doc.new_page(width=595, height=842)
            if idx == 0 and rotate_first:
                page.set_rotation(rotate_first)
        return doc.tobytes()


def _make_hybrid_pdf() -> bytes:
    """Crea un PDF a 2 pagine: pag 1 con testo nativo ricco, pag 2 senza testo (scansione)."""
    with fitz.open() as doc:
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((72, 100), "Determinazione dirigenziale Comune di Salo n. 123 del 2026", fontsize=12)
        doc.new_page(width=595, height=842)
        return doc.tobytes()


class OcrToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ocr_tools_test_")
        self.addCleanup(self.tmp.cleanup)
        env_patch = mock.patch.dict(os.environ, {"ASSISTENTE_PA_DATA_DIR": self.tmp.name}, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.cache = Sha256DiskCache(Path(self.tmp.name) / "ai_cache")

    def test_p7m_unwrapping_der_pem_ber_and_corrupted_rejection(self):
        pdf_bytes = _make_blank_pdf(pages=1)
        fake_ocr = {
            "page": 0,
            "dpi": 200,
            "angle": 0.0,
            "text": "Delibera Comune di Salò n. 42",
            "lines": [{"text": "Delibera Comune di Salò n. 42", "score": 0.96, "box": [72, 80, 320, 96]}],
            "seals": [],
            "table_count": 0,
            "tables": [],
            "size": [595.0, 842.0],
        }
        for kwargs in ({}, {"as_pem": True}, {"indefinite_ber": True}):
            p7m_bytes = build_test_p7m(pdf_bytes, **kwargs)
            with (
                mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
                mock.patch("ocr_tools.pii_ocr.ocr_page", return_value=fake_ocr),
            ):
                res = ocr_tools.run_hybrid_ocr(
                    p7m_bytes,
                    filename="atto_firmato.pdf.p7m",
                    cache=Sha256DiskCache(Path(self.tmp.name) / f"c_{len(kwargs)}"),
                )
            self.assertTrue(res["extractedFromP7m"])
            self.assertTrue(res["hasSignatures"])
            self.assertEqual(res["filename"], "atto_firmato.pdf")
            self.assertEqual(res["originalFilename"], "atto_firmato.pdf.p7m")
            self.assertIn("Delibera Comune di Salò", res["fullText"])

        with self.assertRaises(P7mError):
            ocr_tools.run_hybrid_ocr(b"not-a-valid-p7m", filename="corrotto.pdf.p7m", cache=self.cache)

    def test_level1_cache_hit_and_high_confidence_skips_ai(self):
        pdf_bytes = _make_hybrid_pdf()
        ocr_calls = {"n": 0}
        ai_calls = {"n": 0}

        def fake_ocr_page(_page, _preset, page_no=0):
            ocr_calls["n"] += 1
            return {
                "page": page_no,
                "dpi": 200,
                "angle": 0.1,
                "text": "Testo scansione pulito senza errori.",
                "lines": [
                    {"text": "Testo scansione pulito senza errori.", "score": 0.95, "box": [60, 100, 420, 118]},
                ],
                "seals": [],
                "table_count": 0,
                "tables": [],
                "size": [595.0, 842.0],
            }

        def fake_refine(*_args, **_kwargs):
            ai_calls["n"] += 1
            raise AssertionError("Il fallback AI non deve essere invocato su alta confidenza")

        with (
            mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("ocr_tools.pii_ocr.ocr_page", side_effect=fake_ocr_page),
            mock.patch("ocr_tools.refine_ocr_content", side_effect=fake_refine),
        ):
            first = ocr_tools.run_hybrid_ocr(pdf_bytes, filename="misto.pdf", mode="auto", cache=self.cache)
            second = ocr_tools.run_hybrid_ocr(pdf_bytes, filename="misto.pdf", mode="auto", cache=self.cache)

        self.assertEqual(ocr_calls["n"], 1)
        self.assertEqual(ai_calls["n"], 0)
        self.assertEqual(first["ocrPages"], [2])
        self.assertEqual(first["cacheHits"], 0)
        self.assertEqual(second["cacheHits"], 1)
        self.assertEqual(first["aiFallbackPages"], [])

    def test_level2_ai_fallback_triggers_on_low_conf_degraded_and_complex_tables(self):
        # 1) Confidenza bassa
        needs, reasons, _ = ocr_tools.evaluate_ai_fallback_triggers(
            {"text": "T3st0 inc3rto", "angle": 0.0, "table_count": 0, "lines": [{"text": "T3st0 inc3rto", "score": 0.62}]}
        )
        self.assertTrue(needs)
        self.assertIn("low_confidence", reasons)

        # 2) Pagina degradata (molte righe sotto 0.65 / inclinata)
        needs, reasons, _ = ocr_tools.evaluate_ai_fallback_triggers(
            {
                "text": "r1g@ st0rt@ c0n s1mb0l1",
                "angle": 3.4,
                "table_count": 0,
                "lines": [
                    {"text": "a", "score": 0.50},
                    {"text": "b", "score": 0.60},
                    {"text": "c", "score": 0.90},
                ],
            }
        )
        self.assertTrue(needs)
        self.assertIn("degraded", reasons)

        # 3) Tabelle complesse
        needs, reasons, hint = ocr_tools.evaluate_ai_fallback_triggers(
            {
                "text": "| Voce | Importo | CIG |\n| --- | --- | --- |\n| Servizio | 1.200 € | ABC123 |",
                "angle": 0.0,
                "table_count": 1,
                "lines": [{"text": "Voce Importo CIG", "score": 0.93}],
            }
        )
        self.assertTrue(needs)
        self.assertIn("complex_tables", reasons)
        self.assertIn("Markdown", hint)

        # Integrazione end-to-end con adapter AI mockato
        pdf_bytes = _make_blank_pdf(pages=1)
        raw_ocr = {
            "page": 0,
            "dpi": 200,
            "angle": 0.0,
            "text": "| Voce | Imprto | CIG |\n| --- | --- | --- |\n| Fornitura | 500 € | Z123 |",
            "lines": [{"text": "Voce Imprto CIG", "score": 0.68, "box": [50, 90, 320, 108]}],
            "seals": [],
            "table_count": 1,
            "tables": ["| Voce | Imprto | CIG |\n| --- | --- | --- |\n| Fornitura | 500 € | Z123 |"],
            "size": [595.0, 842.0],
        }
        ai_calls = {"n": 0}

        def fake_ai(messages, **_kwargs):
            ai_calls["n"] += 1
            return (
                '{"text": "| Voce | Importo | CIG |\\n| --- | --- | --- |\\n| Fornitura | 500 € | Z123 |", "confidence": 0.94, "warnings": []}',
                "gemini-3.8-flash",
                "Google Gemini",
            )

        with (
            mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("ocr_tools.pii_ocr.ocr_page", return_value=raw_ocr),
            mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake"}]),
            mock.patch.object(ai_adapter, "_check_online", return_value=True),
            mock.patch.object(ai_adapter, "_call_ai_backend", side_effect=fake_ai),
        ):
            res = ocr_tools.run_hybrid_ocr(pdf_bytes, filename="tabella.pdf", cache=self.cache)

        self.assertEqual(ai_calls["n"], 1)
        self.assertEqual(res["aiFallbackPages"], [1])
        self.assertIn("Importo", res["fullText"])
        self.assertIn("complex_tables", res["pageResults"][0]["triggers"])

    def test_export_searchable_pdf_with_accents_euro_and_rotation(self):
        pdf_bytes = _make_blank_pdf(pages=1, rotate_first=90)
        raw_ocr = {
            "page": 0,
            "dpi": 200,
            "angle": 0.0,
            "text": "Comune di Salò - Importo € 1.250,00",
            "lines": [
                {"text": "Comune di Salò - Importo € 1.250,00", "score": 0.96, "box": [80, 100, 380, 118]},
            ],
            "seals": [],
            "table_count": 0,
            "tables": [],
            "size": [842.0, 595.0],
        }
        with (
            mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("ocr_tools.pii_ocr.ocr_page", return_value=raw_ocr),
        ):
            out_pdf, report = ocr_tools.export_ocr_document(
                pdf_bytes,
                output_format="pdf",
                filename="scansione.pdf",
                ai_fallback=False,
                cache=self.cache,
            )

        self.assertTrue(out_pdf.startswith(b"%PDF-"))
        self.assertEqual(report["pages"], 1)
        with fitz.open(stream=out_pdf, filetype="pdf") as out_doc:
            extracted = out_doc[0].get_text()
            self.assertIn("Salò", extracted)
            self.assertIn("€", extracted)
            self.assertTrue(len(out_doc[0].search_for("Salò")) >= 1)

    def test_export_formatted_docx_ooxml_with_headings_lists_and_tables(self):
        pages = [
            {
                "page": 1,
                "text": (
                    "# Determinazione Comune di Salò\n\n"
                    "Testo con **grassetto** e *corsivo* ed importo € 450,00.\n\n"
                    "- Primo punto elenco\n"
                    "- Secondo punto elenco\n\n"
                    "| Voce | Importo | Stato |\n"
                    "| --- | --- | --- |\n"
                    "| Servizio | 450 € | Approvato |\n"
                ),
            },
            {
                "page": 2,
                "text": "## Allegato A\n\nContenuto della seconda pagina.",
            },
        ]
        docx_bytes = ocr_tools.build_ocr_docx_bytes(pages, source_filename="atto.pdf")
        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("[Content_Types].xml", names)
            self.assertIn("word/document.xml", names)
            self.assertIn("word/styles.xml", names)
            doc_xml = zf.read("word/document.xml").decode("utf-8")
            self.assertIn("Determinazione Comune di Salò", doc_xml)
            self.assertIn("<w:tbl>", doc_xml)
            self.assertIn("Approvato", doc_xml)
            self.assertIn("<w:pageBreakBefore/>", doc_xml)
            self.assertIn("<w:b/>", doc_xml)
            self.assertIn("<w:i/>", doc_xml)
            ET.fromstring(doc_xml.encode("utf-8"))

    def test_layout_faithful_docx_from_ocr_bounding_boxes(self):
        pdf_bytes = _make_blank_pdf(pages=2)
        with fitz.open(stream=pdf_bytes, filetype="pdf") as d:
            d[1].set_mediabox(fitz.Rect(0, 0, 842, 595))
            mixed_pdf = d.tobytes()

        p0_ocr = {
            "page": 0,
            "dpi": 200,
            "angle": 0.0,
            "text": (
                "COMUNE DI SALÒ\n"
                "Prot. 12345 del 10/12/2026\n"
                "Questa prima riga del paragrafo giustificato arriva fino al margine destro della pagina.\n"
                "Questa seconda riga invece termina prima.\n"
                "Nota rientrata di riferimento amministrativo."
            ),
            "lines": [
                {"text": "COMUNE DI SALÒ", "score": 0.98, "box": [180.0, 58.0, 415.0, 80.0]},
                {"text": "Prot. 12345 del 10/12/2026", "score": 0.97, "box": [380.0, 95.0, 538.0, 108.0]},
                {
                    "text": "Questa prima riga del paragrafo giustificato arriva fino al margine destro della pagina.",
                    "score": 0.96,
                    "box": [58.0, 130.0, 536.0, 144.0],
                },
                {
                    "text": "Questa seconda riga invece termina prima.",
                    "score": 0.95,
                    "box": [58.0, 147.0, 310.0, 161.0],
                },
                {
                    "text": "Nota rientrata di riferimento amministrativo.",
                    "score": 0.95,
                    "box": [120.0, 185.0, 460.0, 198.0],
                },
            ],
            "seals": [],
            "table_count": 0,
            "tables": [],
            "size": [595.0, 842.0],
        }
        p1_ocr = {
            "page": 1,
            "dpi": 200,
            "angle": 0.0,
            "text": "Allegato orizzontale\nContenuto pagina landscape.",
            "lines": [
                {"text": "Allegato orizzontale", "score": 0.96, "box": [60.0, 60.0, 260.0, 78.0]},
                {"text": "Contenuto pagina landscape.", "score": 0.95, "box": [60.0, 96.0, 310.0, 110.0]},
            ],
            "seals": [],
            "table_count": 0,
            "tables": [],
            "size": [842.0, 595.0],
        }

        with (
            mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("ocr_tools.pii_ocr.ocr_page", side_effect=[p0_ocr, p1_ocr]),
        ):
            docx_bytes, _report = ocr_tools.export_ocr_document(
                mixed_pdf,
                output_format="docx",
                filename="layout_misto.pdf",
                ai_fallback=False,
                cache=self.cache,
            )

        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        ET.fromstring(doc_xml.encode("utf-8"))
        self.assertIn('<w:jc w:val="center"/>', doc_xml)
        self.assertIn('<w:jc w:val="right"/>', doc_xml)
        self.assertIn('<w:jc w:val="both"/>', doc_xml)
        self.assertIn("<w:ind ", doc_xml)
        self.assertIn('w:orient="landscape"', doc_xml)

    def test_layout_faithful_docx_from_native_pdf_with_table_and_headings(self):
        with fitz.open() as doc:
            p1 = doc.new_page(width=595, height=842)
            p1.insert_text((72, 75), "DETERMINAZIONE DIRIGENZIALE", fontsize=18, fontname="helv")
            p1.insert_text((72, 110), "Oggetto: affidamento fornitura materiale informatico per uffici comunali.", fontsize=10.5)
            # Disegna tabella 2x2 con bordi così find_tables() la rileva
            p1.draw_rect(fitz.Rect(72, 140, 520, 200), width=1)
            p1.draw_line((72, 170), (520, 170), width=1)
            p1.draw_line((320, 140), (320, 200), width=1)
            p1.insert_text((82, 160), "Descrizione", fontsize=10)
            p1.insert_text((330, 160), "Importo", fontsize=10)
            p1.insert_text((82, 190), "PC Portatile", fontsize=10)
            p1.insert_text((330, 190), "950,00 EUR", fontsize=10)

            p2 = doc.new_page(width=595, height=842)
            p2.insert_text((72, 80), "Disposizioni finali", fontsize=14)
            p2.insert_text((72, 110), "Il presente atto viene pubblicato all'Albo Pretorio.", fontsize=10.5)
            native_pdf = doc.tobytes()

        docx_bytes, report = ocr_tools.export_ocr_document(
            native_pdf,
            output_format="docx",
            filename="nativo.pdf",
            mode="auto",
            ai_fallback=False,
            cache=self.cache,
        )
        self.assertEqual(report["ocrPages"], [])
        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        ET.fromstring(doc_xml.encode("utf-8"))
        self.assertIn("DETERMINAZIONE DIRIGENZIALE", doc_xml)
        self.assertIn("<w:pStyle w:val=\"Heading1\"/>", doc_xml)
        self.assertIn("<w:tbl>", doc_xml)
        self.assertIn("PC Portatile", doc_xml)
        self.assertIn("950,00 EUR", doc_xml)
        self.assertIn("<w:pageBreakBefore/>", doc_xml)

    def test_docx_html_table_colspan_and_rowspan(self):
        pages = [
            {
                "page": 1,
                "text": (
                    '<table border="1">'
                    '<tr><th colspan="2">Intestazione Unita</th></tr>'
                    '<tr><td rowspan="2">Gruppo A</td><td>Voce 1</td></tr>'
                    '<tr><td>Voce 2</td></tr>'
                    '</table>'
                ),
            }
        ]
        docx_bytes = ocr_tools.build_ocr_docx_bytes(pages, source_filename="complessa.pdf")
        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        ET.fromstring(doc_xml.encode("utf-8"))
        self.assertIn('<w:gridSpan w:val="2"/>', doc_xml)
        self.assertIn('<w:vMerge w:val="restart"/>', doc_xml)
        self.assertIn("<w:vMerge/>", doc_xml)
        self.assertIn("Intestazione Unita", doc_xml)
        self.assertIn("Voce 2", doc_xml)

    def test_export_txt_and_markdown_formats_and_invalid_rejection(self):
        pdf_bytes = _make_blank_pdf(pages=2)
        p0 = {
            "page": 0,
            "dpi": 200,
            "angle": 0.0,
            "text": (
                "# Delibera n. 10\n\n"
                "Testo con **grassetto** e *corsivo*.\n\n"
                "| Voce | Importo |\n"
                "| --- | --- |\n"
                "| Servizio | 1.200 € |"
            ),
            "lines": [
                {"text": "Delibera n. 10", "score": 0.96, "box": [60, 60, 220, 82]},
                {"text": "Testo con grassetto e corsivo.", "score": 0.95, "box": [60, 100, 320, 114]},
            ],
            "seals": [],
            "table_count": 1,
            "tables": ["| Voce | Importo |\n| --- | --- |\n| Servizio | 1.200 € |"],
            "size": [595.0, 842.0],
        }
        p1 = {
            "page": 1,
            "dpi": 200,
            "angle": 0.0,
            "text": "## Allegato\n\n- Punto uno\n- Punto due",
            "lines": [
                {"text": "Allegato", "score": 0.95, "box": [60, 60, 160, 76]},
                {"text": "- Punto uno", "score": 0.95, "box": [60, 90, 180, 104]},
                {"text": "- Punto due", "score": 0.95, "box": [60, 110, 180, 124]},
            ],
            "seals": [],
            "table_count": 0,
            "tables": [],
            "size": [595.0, 842.0],
        }

        with (
            mock.patch("ocr_tools.pii_ocr.available_presets", return_value=["balanced"]),
            mock.patch("ocr_tools.pii_ocr.ocr_page", side_effect=[p0, p1]),
        ):
            txt_bytes, _ = ocr_tools.export_ocr_document(
                pdf_bytes,
                output_format="txt",
                filename="atto.pdf",
                ai_fallback=False,
                cache=self.cache,
            )
            md_bytes, _ = ocr_tools.export_ocr_document(
                pdf_bytes,
                output_format="md",
                filename="atto.pdf",
                ai_fallback=False,
                cache=self.cache,
            )

        txt = txt_bytes.decode("utf-8")
        self.assertIn("Delibera n. 10", txt)
        self.assertIn("Testo con grassetto e corsivo.", txt)
        self.assertIn("Servizio", txt)
        self.assertIn("1.200 €", txt)
        self.assertIn("Punto uno", txt)
        self.assertNotIn("# ", txt)
        self.assertNotIn("**", txt)
        self.assertNotIn("| --- |", txt)
        self.assertNotIn("<table>", txt)

        md = md_bytes.decode("utf-8")
        self.assertIn("# Delibera n. 10", md)
        self.assertIn("| Voce | Importo |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("## Allegato", md)
        self.assertIn("\n\n---\n\n", md)

        with self.assertRaises(ValueError):
            ocr_tools.export_ocr_document(pdf_bytes, output_format="exe", cache=self.cache)

    def test_http_api_ocr_export_docx_txt_md(self):
        sys.path.insert(0, str(ROOT))
        try:
            import cv2  # noqa: F401
            ctx = mock.MagicMock()
            ctx.__enter__ = lambda s: None
            ctx.__exit__ = lambda s, *a: False
        except ModuleNotFoundError:
            ctx = mock.patch.dict(sys.modules, {"cv2": mock.MagicMock()})

        with ctx:
            from server import Handler, Server

            with fitz.open() as doc:
                p = doc.new_page(width=595, height=842)
                p.insert_text((72, 80), "Avviso Pubblico", fontsize=16)
                p.insert_text((72, 115), "Testo nativo di prova per export HTTP.", fontsize=11)
                pdf_bytes = doc.tobytes()

            srv = Server(("127.0.0.1", 0), Handler)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                up_req = urllib.request.Request(
                    base + "/api/upload",
                    data=pdf_bytes,
                    headers={"Content-Type": "application/pdf", "X-Pdf-Name": "Avviso.pdf"},
                    method="POST",
                )
                with urllib.request.urlopen(up_req, timeout=15) as resp:
                    self.assertEqual(resp.status, 200)

                expected = [
                    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Avviso_OCR.docx"),
                    ("txt", "text/plain; charset=utf-8", "Avviso_OCR.txt"),
                    ("md", "text/markdown; charset=utf-8", "Avviso_OCR.md"),
                ]
                for fmt, exp_mime, exp_name in expected:
                    req = urllib.request.Request(
                        base + "/api/ocr/export",
                        data=json.dumps({"format": fmt, "mode": "auto", "aiFallback": False}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(resp.headers.get("Content-Type"), exp_mime)
                        self.assertIn(exp_name, resp.headers.get("Content-Disposition") or "")
                        payload = resp.read()
                        if fmt == "docx":
                            self.assertTrue(payload.startswith(b"PK"))
                        else:
                            self.assertIn("Avviso Pubblico", payload.decode("utf-8"))
            finally:
                srv.shutdown()
                srv.server_close()
                srv.tmp.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
