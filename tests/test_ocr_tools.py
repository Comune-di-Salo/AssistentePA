"""Test unitari per il modulo trasversale OCR (`engine/ocr_tools.py`)."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
