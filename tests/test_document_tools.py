"""Test autonomi e privi di dati personali per i due nuovi strumenti."""
import tempfile
import unittest
import os
import shutil
from pathlib import Path
import sys
from unittest import mock

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from document_tools import convert_pdfa, redact_pdf


class DocumentToolsTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix="pdfsuite_test_")
        self.addCleanup(self.work.cleanup)
        self.file = Path(self.work.name) / "fittizio.pdf"
        with pymupdf.open() as doc:
            page = doc.new_page(width=595, height=842)
            page.insert_text((70, 95), "Codice: INFORMAZIONE_RISERVATA", fontsize=11)
            page.insert_text((70, 175), "Documento di prova non personale", fontsize=11)
            doc.set_metadata({"author": "Autore di test"})
            doc.save(self.file)

    def test_redaction_removes_text_and_metadata(self):
        with pymupdf.open(self.file) as doc:
            page = doc[0]
            box = page.search_for("INFORMAZIONE_RISERVATA")[0]
            box = box + (-2, -2, 2, 2)
            mark = {"page": 1, "x0": box.x0 / page.rect.width, "y0": box.y0 / page.rect.height,
                    "x1": box.x1 / page.rect.width, "y1": box.y1 / page.rect.height}
        result = redact_pdf(self.file, [mark])
        with pymupdf.open(stream=result, filetype="pdf") as redacted:
            text = redacted[0].get_text()
            self.assertNotIn("INFORMAZIONE_RISERVATA", text)
            self.assertIn("Documento di prova", text)
            self.assertNotIn("Autore di test", str(redacted.metadata))
        with pymupdf.open(self.file) as original:
            self.assertIn("INFORMAZIONE_RISERVATA", original[0].get_text())

    def test_redaction_handles_rotated_pages(self):
        with pymupdf.open(self.file) as doc:
            page = doc[0]
            target = page.search_for("INFORMAZIONE_RISERVATA")[0]
            page.set_rotation(90)
            visible = (target + (-2, -2, 2, 2)) * page.rotation_matrix
            mark = {"page": 1, "x0": visible.x0 / page.rect.width, "y0": visible.y0 / page.rect.height,
                    "x1": visible.x1 / page.rect.width, "y1": visible.y1 / page.rect.height}
            rotated = Path(self.work.name) / "rotated.pdf"
            doc.save(rotated)
        result = redact_pdf(rotated, [mark])
        with pymupdf.open(stream=result, filetype="pdf") as out:
            self.assertNotIn("INFORMAZIONE_RISERVATA", out[0].get_text())

    def test_invalid_boxes_rejected(self):
        with self.assertRaisesRegex(ValueError, "area"):
            redact_pdf(self.file, [{"page": 1, "x0": 0.2, "x1": 0.2, "y0": 0.1, "y1": 0.2}])
        with self.assertRaisesRegex(ValueError, "Pagina"):
            redact_pdf(self.file, [{"page": 100, "x0": 0.2, "x1": 0.4, "y0": 0.1, "y1": 0.2}])

    def test_scanned_image_is_replaced_in_area(self):
        raster = Path(self.work.name) / "scansione.pdf"
        with pymupdf.open() as picture:
            page = picture.new_page(width=200, height=200)
            page.insert_text((30, 80), "SEGRETO", fontsize=22)
            pix = page.get_pixmap()
        with pymupdf.open() as image_doc:
            page = image_doc.new_page(width=200, height=200)
            page.insert_image(page.rect, stream=pix.tobytes("png"))
            image_doc.save(raster)
        result = redact_pdf(raster, [{"page": 1, "x0": 0.1, "y0": 0.26, "x1": 0.9, "y1": 0.5}])
        with pymupdf.open(stream=result, filetype="pdf") as output:
            page = output[0]
            self.assertEqual(page.get_text(), "")
            # L'intera striscia deve risultare nera anche se la pagina è una scansione.
            pix = page.get_pixmap()
            for x in (40, 90, 160):
                self.assertEqual(pix.pixel(x, 80)[:3], (0, 0, 0))

    def test_pdfa2b_conversion_and_preflight(self):
        data, report = convert_pdfa(self.file)
        self.assertEqual(report["format"], "PDF/A-2b")
        self.assertTrue(report["preflight"])
        self.assertFalse(report["validated"])
        with pymupdf.open(stream=data, filetype="pdf") as result:
            self.assertEqual(result.page_count, 1)
            self.assertAlmostEqual(result[0].rect.width, 595, delta=1)
            self.assertAlmostEqual(result[0].rect.height, 842, delta=1)
            self.assertIn("Documento di prova", result[0].get_text())
            self.assertIn("pdfaid:part='2'", result.get_xml_metadata())
            self.assertNotEqual(result.xref_get_key(result.pdf_catalog(), "OutputIntents")[0], "null")

    def test_pdfa_conversion_with_accented_windows_paths(self):
        # Riproduce il problema delle cartelle "Comune di Salò" e dei nomi
        # utente con accenti, incluso un TEMP Unicode.
        base = Path(self.work.name) / "Utente Salò"
        profile_folder = base / "PDF Suite città"
        temporary_folder = base / "Temp"
        profile_folder.mkdir(parents=True)
        temporary_folder.mkdir(parents=True)
        source = base / "Documento più recente.pdf"
        shutil.copyfile(self.file, source)
        from document_tools import _icc_profile, _gs_binary
        profile = profile_folder / "profilo sRGB.icc"
        shutil.copyfile(_icc_profile(_gs_binary()), profile)
        with mock.patch.dict(os.environ, {"PDF_SUITE_GS_ICC": str(profile)}), \
             mock.patch.object(tempfile, "tempdir", str(temporary_folder)):
            output, report = convert_pdfa(source)
        self.assertTrue(report["preflight"])
        with pymupdf.open(stream=output, filetype="pdf") as converted:
            self.assertIn("Documento di prova", converted[0].get_text())
            self.assertIn("pdfaid:part='2'", converted.get_xml_metadata())

        # Anche il flusso «Oscura dati + converti in PDF/A» usa la stessa
        # conversione; il documento intermedio può trovarsi in un TEMP accentato.
        with pymupdf.open(source) as original:
            page = original[0]
            target = page.search_for("INFORMAZIONE_RISERVATA")[0] + (-2, -2, 2, 2)
            mark = {"page": 1, "x0": target.x0 / page.rect.width,
                    "y0": target.y0 / page.rect.height,
                    "x1": target.x1 / page.rect.width, "y1": target.y1 / page.rect.height}
        redacted_source = base / "Documento oscurato più recente.pdf"
        redacted_source.write_bytes(redact_pdf(source, [mark]))
        with mock.patch.dict(os.environ, {"PDF_SUITE_GS_ICC": str(profile)}), \
             mock.patch.object(tempfile, "tempdir", str(temporary_folder)):
            redacted_pdfa, report = convert_pdfa(redacted_source)
        self.assertTrue(report["preflight"])
        with pymupdf.open(stream=redacted_pdfa, filetype="pdf") as converted:
            self.assertNotIn("INFORMAZIONE_RISERVATA", converted[0].get_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
