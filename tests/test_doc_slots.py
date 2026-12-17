"""Test di isolamento slot documento in server.py (Funzioni vs Strumenti standalone)."""
from __future__ import annotations

import json
import sys
import threading
import types
import unittest
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import cv2  # noqa: F401
except ModuleNotFoundError:
    sys.modules["cv2"] = types.ModuleType("cv2")

import server as app_server


def _make_pdf_bytes(label: str) -> bytes:
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), label)
        return doc.tobytes()


class DocumentSlotIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.httpd = app_server.Server(("127.0.0.1", 0), app_server.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd.tmp.cleanup()

    def _request(self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None):
        opener = build_opener(ProxyHandler({}))
        req = Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        with opener.open(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read()

    def test_trasparenza_and_default_slots_stay_isolated(self) -> None:
        pdf_trasp = _make_pdf_bytes("ATTO TRASPARENZA 2026")
        pdf_tool = _make_pdf_bytes("ALLEGATO STANDALONE")

        # 1. Carica un documento nello slot della Funzione Trasparenza
        status, _, raw = self._request(
            "POST",
            "/api/upload",
            body=pdf_trasp,
            headers={
                "Content-Type": "application/pdf",
                "X-Pdf-Name": "determina_trasparenza.pdf",
                "X-Doc-Slot": "trasparenza",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["filename"], "determina_trasparenza.pdf")

        # 2. Carica un documento diverso nello slot standalone (default, senza X-Doc-Slot)
        status, _, raw_tool = self._request(
            "POST",
            "/api/upload",
            body=pdf_tool,
            headers={
                "Content-Type": "application/pdf",
                "X-Pdf-Name": "allegato_standalone.pdf",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw_tool)["filename"], "allegato_standalone.pdf")

        # 3. Verifica che entrambi gli slot siano ancora presenti e separati
        _, _, cur_default = self._request("GET", "/api/current-file")
        _, _, cur_trasp = self._request("GET", "/api/current-file?slot=trasparenza")
        self.assertEqual(json.loads(cur_default)["filename"], "allegato_standalone.pdf")
        self.assertEqual(json.loads(cur_trasp)["filename"], "determina_trasparenza.pdf")

        # 4. Verifica rendering pagina su entrambi gli slot (nessun file cancellato)
        status_p_trasp, _, png_trasp = self._request("GET", "/api/page/1?slot=trasparenza")
        status_p_def, _, png_def = self._request("GET", "/api/page/1")
        self.assertEqual(status_p_trasp, 200)
        self.assertEqual(status_p_def, 200)
        self.assertTrue(png_trasp.startswith(b"\x89PNG"))
        self.assertTrue(png_def.startswith(b"\x89PNG"))
        self.assertNotEqual(png_trasp, png_def)

        # 5. Verifica redact sullo slot trasparenza senza toccare lo slot default
        status_red, _, redacted_bytes = self._request(
            "POST",
            "/api/redact",
            body=json.dumps({
                "slot": "trasparenza",
                "boxes": [{"page": 1, "x0": 0.05, "y0": 0.05, "x1": 0.5, "y1": 0.2}],
                "pdfa": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status_red, 200)
        with fitz.open(stream=redacted_bytes, filetype="pdf") as out_doc:
            self.assertEqual(out_doc.page_count, 1)

        # Lo slot default resta invariato e ancora leggibile
        _, _, cur_default_after = self._request("GET", "/api/current-file")
        self.assertEqual(json.loads(cur_default_after)["filename"], "allegato_standalone.pdf")


if __name__ == "__main__":
    unittest.main()
