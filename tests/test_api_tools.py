"""Verifica HTTP dei due nuovi strumenti con dati di fantasia."""
import io
import json
import os
import urllib.request

import pymupdf

BASE = "http://127.0.0.1:" + os.getenv("PDF_SUITE_TEST_PORT", "8765")


def request(path, data, contenttype="application/json"):
    req = urllib.request.Request(
        BASE + path, data=data,
        headers={"Content-Type": contenttype}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=200) as response:
        return response.read()


with pymupdf.open() as original:
    page = original.new_page(width=595, height=842)
    page.insert_text((72, 105), "C.F.: DATI_RISERVATI", fontsize=11)
    page.insert_text((72, 175), "Informazioni pubbliche", fontsize=11)
    target = page.search_for("DATI_RISERVATI")[0] + (-3, -3, 3, 3)
    box = {"page": 1, "x0": target.x0 / page.rect.width, "y0": target.y0 / page.rect.height,
           "x1": target.x1 / page.rect.width, "y1": target.y1 / page.rect.height}
    raw = original.tobytes()

print("UPLOAD", request("/api/upload", raw, "application/pdf")[:100])

data = request("/api/redact", json.dumps({"boxes": [box]}).encode())
with pymupdf.open(stream=data, filetype="pdf") as result:
    text = result[0].get_text()
    assert "DATI_RISERVATI" not in text, "Oscuramento non permanente"
    assert "Informazioni pubbliche" in text
    print("REDACT OK", len(data))

data = request("/api/pdfa", b"{}")
with pymupdf.open(stream=data, filetype="pdf") as result:
    assert "pdfaid:part='2'" in result.get_xml_metadata()
    assert "pdfaid:conformance='B'" in result.get_xml_metadata()
    assert "Informazioni pubbliche" in result[0].get_text()
    print("PDF/A PREFLIGHT OK", len(data))

data = request("/api/redact", json.dumps({"boxes": [box], "pdfa": True}).encode())
with pymupdf.open(stream=data, filetype="pdf") as result:
    assert "DATI_RISERVATI" not in result[0].get_text()
    assert "pdfaid:part='2'" in result.get_xml_metadata()
    print("REDACT + PDF/A OK", len(data))

print("ALL DOCUMENT TOOLS API TESTS PASSED")
