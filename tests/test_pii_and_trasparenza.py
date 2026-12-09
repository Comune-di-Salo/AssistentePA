"""Test automatici per Trasparenza PA, ispezione PDF/A e suggerimenti Rizzo PII."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))

import config_store
import pii_engine
import trasparenza_assistant
from document_tools import inspect_pdfa, redact_pdf
from pii_detectors import cf_ok, detect_regex, iban_ok, piva_ok
from server import Handler, Server


class PiiAndTrasparenzaTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix="pdfsuite_trasp_test_")
        self.addCleanup(self.work.cleanup)
        self.data_dir = Path(self.work.name) / "appdata"
        self.env_patch = mock.patch.dict(os.environ, {"PDF_SUITE_DATA_DIR": str(self.data_dir)}, clear=False)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

        self.sample_pdf = Path(self.work.name) / "determina_contributo.pdf"
        with pymupdf.open() as doc:
            page = doc.new_page(width=595, height=842)
            page.insert_text((60, 80), "DETERMINAZIONE N. 42 - Contributo straordinario", fontsize=13)
            page.insert_text((60, 120), "Beneficiario: Mario Rossi - CF: RSSMRA85H12F205Y", fontsize=11)
            page.insert_text((60, 150), "IBAN: IT60 X054 2811 1010 0000 0123 456", fontsize=11)
            page.insert_text((60, 180), "Email: mario.rossi@example.it - Tel: +39 333 1234567", fontsize=11)
            page.insert_text((60, 210), "Importo contributo: EUR 1.500,00 - Data: 15/03/2026", fontsize=11)
            page.insert_text((60, 250), "Parte pubblica del provvedimento amministrativo", fontsize=11)
            doc.save(self.sample_pdf)

    def test_detectors_checksums_and_patterns(self):
        self.assertTrue(cf_ok("RSSMRA85H12F205Y"))
        self.assertFalse(cf_ok("RSSMRA85H12F205X"))
        self.assertTrue(iban_ok("IT60 X054 2811 1010 0000 0123 456"))
        self.assertFalse(iban_ok("IT00 X054 2811 1010 0000 0123 456"))
        self.assertTrue(piva_ok("12345678903"))
        self.assertFalse(piva_ok("12345678901"))

        text = (
            "CF RSSMRA85H12F205Y, IBAN IT60 X054 2811 1010 0000 0123 456, "
            "email test@comune.it, tel +39 333 1234567, € 1.500,00"
        )
        labels = {e["label"] for e in detect_regex(text)}
        self.assertTrue({"CF", "IBAN", "EMAIL", "TELEPHONENUM", "AMOUNT"}.issubset(labels))

    def test_inspect_pdfa_non_pdfa(self):
        info = inspect_pdfa(self.sample_pdf)
        self.assertFalse(info["isPdfa"])
        self.assertTrue(info["needsConversion"])
        self.assertEqual(info["pages"], 1)
        self.assertFalse(info["isScanned"])

    def test_suggest_redactions_and_apply_on_rotated_pages(self):
        for angle in (0, 90, 180, 270):
            rot_pdf = Path(self.work.name) / f"rot_{angle}.pdf"
            with pymupdf.open() as doc:
                pg = doc.new_page(width=595, height=842)
                pg.insert_text((72, 120), "CF: RSSMRA85H12F205Y testo pubblico", fontsize=12)
                pg.set_rotation(angle)
                doc.save(rot_pdf)

            res = pii_engine.suggest_pdf_redactions(rot_pdf, ocr_mode="off", use_model=False)
            sugs = res["suggestions"]
            self.assertEqual(len(sugs), 1)
            self.assertEqual(sugs[0]["label"], "CF")
            self.assertTrue(sugs[0]["validated"])

            out_bytes = redact_pdf(
                rot_pdf,
                [{k: sugs[0][k] for k in ("page", "x0", "y0", "x1", "y1")}],
            )
            with pymupdf.open(stream=out_bytes, filetype="pdf") as redacted:
                txt = redacted[0].get_text()
                self.assertNotIn("RSSMRA85H12F205Y", txt)
                self.assertIn("testo pubblico", txt)

    def test_normativa_md_load_save_reset(self):
        default_md = trasparenza_assistant.load_normativa_md()
        self.assertFalse(default_md["customized"])
        self.assertIn("D.Lgs. 14 marzo 2013, n. 33", default_md["content"])

        saved = trasparenza_assistant.save_normativa_md("# Base personalizzata\nRegola ente")
        self.assertTrue(saved["customized"])
        self.assertIn("Regola ente", saved["content"])

        restored = trasparenza_assistant.reset_normativa_md()
        self.assertFalse(restored["customized"])
        self.assertIn("D.Lgs. 14 marzo 2013, n. 33", restored["content"])

    def test_http_endpoints_trasparenza_and_pii(self):
        srv = Server(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def cleanup_server():
            srv.shutdown()
            srv.server_close()
            srv.tmp.cleanup()

        self.addCleanup(cleanup_server)

        def call(path: str, payload=None, content_type="application/json", extra_headers=None):
            headers = {"Content-Type": content_type}
            if extra_headers:
                headers.update(extra_headers)
            data = payload
            if isinstance(payload, dict):
                data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                base + path,
                data=data,
                headers=headers,
                method="POST" if data is not None else "GET",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))

        # 1. Config AI locale (non espone la chiave in chiaro)
        cfg = call("/api/config/ai", {"geminiApiKey": "TEST_SECRET_KEY_123456"})
        self.assertTrue(cfg["hasApiKey"])
        self.assertEqual(cfg["apiKeySource"], "config")
        self.assertNotIn("TEST_SECRET_KEY_123456", json.dumps(cfg))

        # 2. Stato Rizzo PII e istruzioni .md
        status = call("/api/pii/status")
        self.assertTrue(status["regexAvailable"])
        self.assertGreaterEqual(len(status["tags"]), 20)

        md = call("/api/trasparenza/instructions")
        self.assertIn("Amministrazione Trasparente", md["content"])

        # 3. Upload PDF + Ispezione Trasparenza (PDF/A + Rizzo PII)
        up = call(
            "/api/upload",
            self.sample_pdf.read_bytes(),
            content_type="application/pdf",
            extra_headers={"X-Pdf-Name": "determina_contributo.pdf"},
        )
        self.assertEqual(up["pages"], 1)

        insp = call("/api/trasparenza/inspect", {"useModel": False, "ocrMode": "off"})
        self.assertFalse(insp["pdfa"]["isPdfa"])
        self.assertTrue(insp["pii"]["summary"]["needsAnonymization"])
        found_labels = {s["label"] for s in insp["pii"]["suggestions"]}
        self.assertTrue({"CF", "IBAN", "EMAIL", "TELEPHONENUM"}.issubset(found_labels))

        # 4. Endpoint diretto /api/pii/suggest
        sug = call("/api/pii/suggest", {"useModel": False, "ocrMode": "off"})
        self.assertGreaterEqual(len(sug["suggestions"]), 4)

        # 5. Chat diretta senza analisi (documento allegato una sola volta) + Analisi su richiesta
        captured_messages = []

        def fake_generate(messages, **kwargs):
            captured_messages.append(messages)
            return ("## 1. Procedimento\nContributo > 1.000 euro: pubblicare prima della liquidazione.", "gemini-mock")

        with mock.patch.object(
            trasparenza_assistant,
            "generate_gemini_response",
            side_effect=fake_generate,
        ) as mocked_ai:
            # Chat diretta senza analisi iniziale
            chat_no_analysis = call(
                "/api/trasparenza/chat",
                {
                    "history": [
                        {"role": "user", "text": "Devo oscurare l'IBAN?"},
                        {"role": "ai", "text": "Sì, va oscurato."},
                        {"role": "user", "text": "E il codice fiscale?"},
                    ],
                    "analysis": "",
                    "pdfa": insp["pdfa"],
                    "piiSummary": insp["pii"]["summary"],
                },
            )
            self.assertEqual(chat_no_analysis["model"], "gemini-mock")
            # Il documento deve comparire una sola volta nel primo turno
            first_msgs = captured_messages[0]
            self.assertEqual(len(first_msgs), 3)
            self.assertIn("DOCUMENTO CARICATO", first_msgs[0]["parts"][0]["text"])
            self.assertNotIn("DOCUMENTO CARICATO", json.dumps(first_msgs[1:]))

            # Analisi manuale su richiesta
            analysis = call("/api/trasparenza/analyze", {"pdfa": insp["pdfa"], "piiSummary": insp["pii"]["summary"]})
            self.assertEqual(analysis["model"], "gemini-mock")
            self.assertIn("Procedimento", analysis["analysis"])
            self.assertEqual(mocked_ai.call_count, 2)

    def test_model_download_phases_and_repo_urls(self):
        import time

        def reset_dl():
            with pii_engine._DL_LOCK:
                pii_engine._DL_STATE["ner"] = pii_engine._empty_dl_state()
                pii_engine._DL_STATE["ocr"] = pii_engine._empty_dl_state()

        reset_dl()
        self.addCleanup(reset_dl)

        status0 = pii_engine.get_status()
        self.assertEqual(status0["nerRepoUrl"], "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B")
        self.assertEqual(status0["ocrRepoUrl"], "https://huggingface.co/rizzoaiacademy/rizzo-ocr")

        def fake_download(url, dest, on_bytes=None):
            dest = Path(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if on_bytes:
                on_bytes(512 * 1024, 1024 * 1024)
                on_bytes(1024 * 1024, 1024 * 1024)
            dest.write_bytes(b"ok-model-data")

        with mock.patch.object(pii_engine, "_download_file", side_effect=fake_download), \
             mock.patch.object(pii_engine, "_ner_runtime_ok", return_value=True), \
             mock.patch.object(pii_engine.pii_ocr, "_runtime_ok", return_value=True), \
             mock.patch.object(pii_engine, "_candidate_ner_dirs", return_value=[pii_engine._managed_ner_dir()]), \
             mock.patch.object(pii_engine.pii_ocr, "_candidate_dirs", return_value=[pii_engine._managed_ocr_dir()]):
            started_ner = pii_engine.start_ner_download()
            self.assertEqual(started_ner["status"], "downloading")
            self.assertGreaterEqual(len(started_ner["steps"]), 5)

            started_ocr = pii_engine.start_ocr_download()
            self.assertEqual(started_ocr["status"], "downloading")
            self.assertGreaterEqual(len(started_ocr["steps"]), 6)

            deadline = time.monotonic() + 10.0
            final = None
            while time.monotonic() < deadline:
                final = pii_engine.get_status()
                if (
                    final["downloads"]["ner"]["status"] != "downloading"
                    and final["downloads"]["ocr"]["status"] != "downloading"
                ):
                    break
                time.sleep(0.05)

            assert final is not None
            self.assertEqual(final["downloads"]["ner"]["status"], "completed")
            self.assertEqual(final["downloads"]["ner"]["progress"], 100)
            self.assertTrue(final["downloads"]["ner"]["message"].startswith("OK"))
            self.assertTrue(all(s["status"] == "done" for s in final["downloads"]["ner"]["steps"]))
            self.assertTrue(final["nerAvailable"])
            self.assertTrue(final["nerCanUninstall"])

            self.assertEqual(final["downloads"]["ocr"]["status"], "completed")
            self.assertEqual(final["downloads"]["ocr"]["progress"], 100)
            self.assertTrue(final["downloads"]["ocr"]["message"].startswith("OK"))
            self.assertTrue(all(s["status"] == "done" for s in final["downloads"]["ocr"]["steps"]))
            self.assertTrue(final["ocrAvailable"])
            self.assertTrue(final["ocrCanUninstall"])

            # Disinstallazione di entrambi i modelli scaricati
            un_ner = pii_engine.uninstall_ner_model()
            self.assertTrue(un_ner["removed"])
            self.assertFalse(un_ner["status"]["nerAvailable"])
            self.assertFalse(un_ner["status"]["nerCanUninstall"])
            self.assertEqual(un_ner["status"]["downloads"]["ner"]["status"], "idle")

            un_ocr = pii_engine.uninstall_ocr_model()
            self.assertTrue(un_ocr["removed"])
            self.assertFalse(un_ocr["status"]["ocrAvailable"])
            self.assertFalse(un_ocr["status"]["ocrCanUninstall"])
            self.assertEqual(un_ocr["status"]["downloads"]["ocr"]["status"], "idle")

    def test_multi_provider_api_keys_detection_fallback_and_discursive_errors(self):
        # 1. Rilevamento automatico provider dalla chiave (inclusa chiave Google AQ.)
        self.assertEqual(config_store.detect_provider_from_key("AQ.Ab8RN6xyz_fQQ"), ("gemini", "Google Gemini"))
        self.assertEqual(config_store.detect_provider_from_key("AIzaSyTestKey123456"), ("gemini", "Google Gemini"))
        self.assertEqual(config_store.detect_provider_from_key("sk-ant-api03-1234567890"), ("anthropic", "Anthropic Claude"))
        self.assertEqual(config_store.detect_provider_from_key("sk-proj-1234567890"), ("openai", "OpenAI"))
        self.assertEqual(config_store.detect_provider_from_key("sk-or-v1-1234567890"), ("openrouter", "OpenRouter"))
        self.assertEqual(config_store.detect_provider_from_key("gsk_1234567890"), ("groq", "Groq"))

        # 2. Inserimento multi-chiave: ordine fallback automatico dal primo inserito al secondo
        config_store.save_config({"add_api_key": "AQ.Ab8RN6xyz_fQQ"})
        pub1 = config_store.get_public_config()
        self.assertEqual(len(pub1["apiKeys"]), 1)
        self.assertEqual(pub1["apiKeys"][0]["providerLabel"], "Google Gemini")
        self.assertEqual(pub1["apiKeys"][0]["masked"], "AQ.A…_fQQ")
        self.assertEqual(pub1["aiModels"], list(config_store.DEFAULT_GEMINI_MODELS))

        config_store.save_config({"add_api_key": "sk-ant-api03-999988887777"})
        pub2 = config_store.get_public_config()
        self.assertEqual(len(pub2["apiKeys"]), 2)
        self.assertEqual(pub2["apiKeys"][1]["providerLabel"], "Anthropic Claude")
        self.assertTrue(pub2["aiModels"][0].startswith("gemini"))
        self.assertTrue(any(m.startswith("claude") for m in pub2["aiModels"]))
        first_claude_idx = next(i for i, m in enumerate(pub2["aiModels"]) if m.startswith("claude"))
        last_gemini_idx = max(i for i, m in enumerate(pub2["aiModels"]) if m.startswith("gemini"))
        self.assertLess(last_gemini_idx, first_claude_idx)

        # 3. Modifica manuale ordine di fallback e ripristino automatico
        config_store.save_config({"ai_models": "claude-sonnet-4-5, gemini-4-hydrogen"})
        pub3 = config_store.get_public_config()
        self.assertTrue(pub3["aiModelsCustomized"])
        self.assertEqual(pub3["aiModels"], ["claude-sonnet-4-5", "gemini-4-hydrogen"])

        # 4. Fallback reale multi-provider: primo modello fallisce per quota, secondo risponde
        calls = []

        def fake_invoke(provider, api_key, model, messages, system_instruction, thinking_level):
            calls.append((provider, model))
            if provider == "anthropic":
                raise RuntimeError("HTTP 429: rate_limit exceeded")
            return "Risposta OK dal secondo provider"

        with mock.patch.object(trasparenza_assistant, "_invoke_provider_once", side_effect=fake_invoke), \
             mock.patch.object(trasparenza_assistant.time, "sleep", return_value=None):
            text, model_used, provider_used = trasparenza_assistant.generate_ai_response(
                [{"role": "user", "parts": [{"text": "Ciao"}]}],
                system_instruction="Test",
            )
            self.assertEqual(text, "Risposta OK dal secondo provider")
            self.assertEqual(model_used, "gemini-4-hydrogen")
            self.assertEqual(provider_used, "Google Gemini")
            self.assertIn(("anthropic", "claude-sonnet-4-5"), calls)
            self.assertIn(("gemini", "gemini-4-hydrogen"), calls)

        # 5. Quando TUTTI i fallback falliscono, messaggio discorsivo chiaro con il perché per ciascuno
        def fake_all_fail(provider, api_key, model, messages, system_instruction, thinking_level):
            if provider == "anthropic":
                raise RuntimeError("HTTP 401: invalid x-api-key authentication_error")
            raise RuntimeError("HTTP 429: RESOURCE_EXHAUSTED daily quota exceeded")

        with mock.patch.object(trasparenza_assistant, "_invoke_provider_once", side_effect=fake_all_fail), \
             mock.patch.object(trasparenza_assistant.time, "sleep", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                trasparenza_assistant.generate_ai_response(
                    [{"role": "user", "parts": [{"text": "Domanda"}]}],
                    system_instruction="Test",
                )
            msg = str(ctx.exception)
            self.assertIn("Anthropic Claude", msg)
            self.assertIn("Google Gemini", msg)
            self.assertIn("chiave API è stata rifiutata", msg)
            self.assertIn("limite temporaneo o giornaliero", msg)
            self.assertIn("Cosa puoi fare", msg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
