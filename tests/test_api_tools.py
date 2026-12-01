"""Verifica HTTP dei due nuovi strumenti con dati di fantasia."""
import io
import json
import os
import struct
import atexit
import threading
import urllib.request
from urllib.parse import quote
import sys
from pathlib import Path

import pymupdf

# Per il collaudo automatico avvia un server isolato sulla porta libera del
# sistema. Con PDF_SUITE_TEST_PORT impostata si può usare un server esterno.
if os.getenv("PDF_SUITE_TEST_PORT"):
    BASE = "http://127.0.0.1:" + os.environ["PDF_SUITE_TEST_PORT"]
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import Handler, Server

    local_server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=local_server.serve_forever, daemon=True).start()
    BASE = f"http://127.0.0.1:{local_server.server_address[1]}"

    def close_local_server():
        local_server.shutdown()
        local_server.server_close()
        local_server.tmp.cleanup()

    atexit.register(close_local_server)


def request(path, data, contenttype="application/json", filename=None):
    headers = {"Content-Type": contenttype}
    if filename:
        headers["X-Pdf-Name"] = quote(filename)
    req = urllib.request.Request(
        BASE + path, data=data,
        headers=headers, method="POST",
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

upload_info = json.loads(request("/api/upload", raw, "application/pdf", "Comune di Salò.pdf"))
assert upload_info["filename"] == "Comune di Salò.pdf"
print("UPLOAD OK", upload_info["pages"], "pagina/e, nome con accento")

# La barra laterale usa miniature molto più piccole dell'anteprima principale.
with urllib.request.urlopen(BASE + "/api/page/1?thumb=1", timeout=30) as response:
    thumbnail = response.read()
assert thumbnail[:8] == b"\x89PNG\r\n\x1a\n"
thumb_width, thumb_height = struct.unpack(">II", thumbnail[16:24])
assert 0 < thumb_width <= 180 and thumb_height > 0
print("THUMBNAIL OK", thumb_width, thumb_height)

# La vista ingrandita carica una pagina più definita della preview ordinaria.
with urllib.request.urlopen(BASE + "/api/page/1?hd=1", timeout=30) as response:
    large_preview = response.read()
assert large_preview[:8] == b"\x89PNG\r\n\x1a\n"
large_width, large_height = struct.unpack(">II", large_preview[16:24])
assert thumb_width < large_width <= 1800 and large_height > thumb_height
print("LARGE PREVIEW OK", large_width, large_height)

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
