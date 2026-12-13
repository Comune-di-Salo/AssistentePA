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
import io
import zipfile
from document_tools import (
    _validate_pdfa_verapdf,
    convert_docx_to_pdf_bytes,
    convert_pdfa,
    is_docx_bytes,
    is_docx_filename,
    redact_pdf,
)
from core.p7m import build_test_p7m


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

    def test_verapdf_validation_compliant_noncompliant_and_missing_fallback(self):
        pdf_out = Path(self.work.name) / "out_pdfa.pdf"
        pdf_out.write_bytes(b"%PDF-1.4\n%%EOF\n")

        with mock.patch("document_tools._verapdf_binary", return_value=None):
            self.assertIsNone(_validate_pdfa_verapdf(pdf_out))

        ok_xml = '<report><jobs><job><validationReport profileName="PDF/A-2B" isCompliant="true"/></job></jobs></report>'
        with (
            mock.patch("document_tools._verapdf_binary", return_value="verapdf.bat"),
            mock.patch("document_tools.subprocess.run", return_value=mock.Mock(returncode=0, stdout=ok_xml, stderr="")),
        ):
            res = _validate_pdfa_verapdf(pdf_out)
            self.assertEqual(res["validated"], True)
            self.assertEqual(res["validator"], "verapdf")

        fail_xml = (
            '<report><jobs><job><validationReport profileName="PDF/A-2B" isCompliant="false">'
            '<details><rule status="failed"><description>Font non incorporato</description></rule></details>'
            '</validationReport></jobs></report>'
        )
        with (
            mock.patch("document_tools._verapdf_binary", return_value="verapdf.bat"),
            mock.patch("document_tools.subprocess.run", return_value=mock.Mock(returncode=1, stdout=fail_xml, stderr="")),
        ):
            with self.assertRaisesRegex(RuntimeError, "Font non incorporato"):
                _validate_pdfa_verapdf(pdf_out)

    def test_docx_to_pdf_word_com_fallback_libreoffice_and_errors(self):
        self.assertTrue(is_docx_filename("Atto.docx"))
        self.assertTrue(is_docx_filename("Atto.docx.p7m"))
        self.assertFalse(is_docx_filename("Atto.pdf"))

        with self.assertRaisesRegex(ValueError, "Word"):
            convert_docx_to_pdf_bytes(b"non-un-docx", "finto.docx")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<w:document/>")
        docx_bytes = buf.getvalue()
        self.assertTrue(is_docx_bytes(docx_bytes))

        def fake_writer(_in_path, out_path):
            Path(out_path).write_bytes(b"%PDF-1.4\n%%EOF\n")
            return True

        with (
            mock.patch("document_tools._convert_docx_word_win32com", return_value=False),
            mock.patch("document_tools._convert_docx_word_powershell", side_effect=fake_writer),
        ):
            pdf_bytes, engine = convert_docx_to_pdf_bytes(docx_bytes, "Relazione.docx")
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertEqual(engine, "word_com")

        with (
            mock.patch("document_tools._convert_docx_word_win32com", return_value=False),
            mock.patch("document_tools._convert_docx_word_powershell", return_value=False),
            mock.patch("document_tools._convert_docx_libreoffice", side_effect=fake_writer),
        ):
            pdf_bytes, engine = convert_docx_to_pdf_bytes(docx_bytes, "Relazione.docx")
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertEqual(engine, "libreoffice")

        with (
            mock.patch("document_tools._convert_docx_word_win32com", return_value=False),
            mock.patch("document_tools._convert_docx_word_powershell", return_value=False),
            mock.patch("document_tools._convert_docx_libreoffice", return_value=False),
        ):
            with self.assertRaisesRegex(RuntimeError, "Word e LibreOffice"):
                convert_docx_to_pdf_bytes(docx_bytes, "Relazione.docx")

    def test_convert_pdfa_unwraps_p7m_and_applies_verapdf_status(self):
        p7m_path = Path(self.work.name) / "atto_firmato.pdf.p7m"
        p7m_path.write_bytes(build_test_p7m(self.file.read_bytes()))
        fake_icc = Path(self.work.name) / "fake_srgb.icc"
        fake_icc.write_bytes(b"ICC")

        def fake_gs_run(_cmd, cwd=None, **_kwargs):
            (Path(cwd) / "archivio_pdfa2b.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with (
            mock.patch("document_tools._gs_binary", return_value="gswin64c.exe"),
            mock.patch("document_tools._icc_profile", return_value=fake_icc),
            mock.patch("document_tools.subprocess.run", side_effect=fake_gs_run),
            mock.patch("document_tools._preflight_pdfa", return_value={"format": "PDF/A-2b", "pages": 1, "preflight": True, "validated": False, "validator": "preflight"}),
            mock.patch("document_tools._validate_pdfa_verapdf", return_value={"validated": True, "validator": "verapdf", "details": "OK"}),
        ):
            out_bytes, report = convert_pdfa(p7m_path)
            self.assertTrue(out_bytes.startswith(b"%PDF-1.4"))
            self.assertTrue(report["validated"])
            self.assertEqual(report["validator"], "verapdf")


if __name__ == "__main__":
    unittest.main(verbosity=2)
