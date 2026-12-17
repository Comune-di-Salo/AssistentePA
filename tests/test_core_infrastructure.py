"""Test unitari per il layer condiviso `engine/core/` (schemas, p7m, ai_adapter)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))

import config_store
from core import ai_adapter
from core.ai_adapter import (
    Sha256DiskCache,
    build_cache_key,
    detect_implicit_form_fields,
    extract_calendar_events,
    match_room_name,
    refine_ocr_content,
    resolve_pagopa_layout,
    select_compact_models,
)
from core.p7m import (
    P7mError,
    build_test_p7m,
    is_p7m_bytes,
    is_p7m_filename,
    strip_p7m_extension,
    unwrap_document_bytes,
    unwrap_document_path,
)
from core.schemas import (
    OFFICIAL_ROOMS,
    AcroFormField,
    CalendarEvent,
    DashboardAlert,
    EventAuditInfo,
    OcrPageResult,
    RoomConfig,
    get_centro_sociale_rooms,
)


class CoreInfrastructureTests(unittest.TestCase):
    def test_schemas_validation_and_serialization(self):
        self.assertEqual(len(OFFICIAL_ROOMS), 23)
        cs_rooms = get_centro_sociale_rooms()
        self.assertEqual(len(cs_rooms), 6)
        self.assertTrue(all(r.is_centro_sociale for r in cs_rooms))
        aula_corsi = next(r for r in OFFICIAL_ROOMS if r.id == "biblioteca_aula_corsi")
        self.assertEqual(aula_corsi.name, "Biblioteca Aula Corsi")
        self.assertEqual(aula_corsi.split_report_group, "biblioteca")

        with self.assertRaises(ValueError):
            CalendarEvent(id="e1", title="Titolo", start_date="2026-12-20", end_date="2026-12-19")
        with self.assertRaises(ValueError):
            AcroFormField(field_type="text", page=1, bbox=(0.8, 0.2, 0.2, 0.4), label="Campo")
        with self.assertRaises(ValueError):
            OcrPageResult(page=1, text="abc", avg_confidence=1.5)
        with self.assertRaises(ValueError):
            DashboardAlert(id="a1", area="calendario", icon="bell", title="", priority="high", description="x")

        room = RoomConfig.from_dict({"id": "centro_sociale_test", "name": "Centro Sociale Test"})
        self.assertTrue(room.is_centro_sociale)
        self.assertEqual(room.to_dict()["splitReportGroup"], "centro_sociale")

        # Audit evento e retrocompatibilita' legacy
        legacy_ev = CalendarEvent.from_dict({
            "id": "evt_legacy_1",
            "title": "Evento Legacy",
            "startDate": "2026-12-20",
        })
        self.assertIsNone(legacy_ev.created_by)
        self.assertIsNone(legacy_ev.updated_by)
        self.assertNotIn("created_by", legacy_ev.to_dict())
        self.assertNotIn("updated_by", legacy_ev.to_dict())

        audited_ev = CalendarEvent.from_dict({
            "id": "evt_audit_1",
            "title": "Evento Audit",
            "startDate": "2026-12-21",
            "created_by": {"full_name": "Mario Rossi", "email": "mario.rossi@comune.salo.bs.it", "at": "2026-12-10T09:00:00"},
            "updated_by": {"full_name": "Laura Bianchi", "email": "laura.bianchi@comune.salo.bs.it", "at": "2026-12-11T10:30:00"},
        })
        self.assertIsInstance(audited_ev.created_by, EventAuditInfo)
        self.assertEqual(audited_ev.created_by.full_name, "Mario Rossi")
        self.assertEqual(audited_ev.updated_by.email, "laura.bianchi@comune.salo.bs.it")
        self.assertEqual(audited_ev.to_dict()["created_by"]["at"], "2026-12-10T09:00:00")
        self.assertEqual(audited_ev.to_dict()["updated_by"]["full_name"], "Laura Bianchi")

    def test_p7m_unwrap_variants_and_errors(self):
        pdf = b"%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF\n"
        self.assertTrue(is_p7m_filename("Determina_2026.pdf.p7m"))
        self.assertEqual(strip_p7m_extension("Determina_2026.pdf.p7m.p7m"), "Determina_2026.pdf")

        # 1) DER standard
        der = build_test_p7m(pdf)
        self.assertTrue(is_p7m_bytes(der))
        res_der = unwrap_document_bytes(der, "atto.pdf.p7m", require_pdf=True)
        self.assertEqual(res_der.payload, pdf)
        self.assertEqual(res_der.filename, "atto.pdf")
        self.assertTrue(res_der.extracted_from_p7m)
        self.assertTrue(res_der.has_signatures)

        # 2) BER a lunghezza indefinita + OCTET STRING costruito
        ber = build_test_p7m(pdf, indefinite_ber=True)
        res_ber = unwrap_document_bytes(ber, "atto.pdf.p7m", require_pdf=True)
        self.assertEqual(res_ber.payload, pdf)
        self.assertEqual(res_ber.encoding_format, "ber-indefinite")

        # 3) PEM + doppio strato (.pdf.p7m.p7m)
        nested = build_test_p7m(build_test_p7m(pdf), as_pem=True)
        res_nested = unwrap_document_bytes(nested, "controfirma.pdf.p7m.p7m", require_pdf=True)
        self.assertEqual(res_nested.payload, pdf)
        self.assertEqual(res_nested.p7m_layers, 2)
        self.assertEqual(res_nested.filename, "controfirma.pdf")

        # 4) Lettura da file su disco senza alterare il file firmato
        with tempfile.TemporaryDirectory(prefix="p7m_disk_") as tmp:
            p7m_path = Path(tmp) / "originale.pdf.p7m"
            p7m_path.write_bytes(der)
            res_disk = unwrap_document_path(p7m_path, require_pdf=True)
            self.assertEqual(res_disk.payload, pdf)
            self.assertEqual(p7m_path.read_bytes(), der)

        # 5) Rifiuto payload non PDF e buste corrotte
        non_pdf_p7m = build_test_p7m(b"<xml>non pdf</xml>")
        with self.assertRaises(P7mError):
            unwrap_document_bytes(non_pdf_p7m, "allegato.xml.p7m", require_pdf=True)
        self.assertEqual(unwrap_document_bytes(non_pdf_p7m, "allegato.xml.p7m", require_pdf=False).filename, "allegato.xml")
        with self.assertRaises(P7mError):
            unwrap_document_bytes(b"corrotto", "bad.pdf.p7m", require_pdf=True)

    def test_ai_adapter_cache_and_silent_fallbacks(self):
        models = select_compact_models(["claude-sonnet-4-5", "gpt-4o-mini", "gemini-3.8-flash"])
        self.assertEqual(models[:2], ["gpt-4o-mini", "gemini-3.8-flash"])

        k1 = build_cache_key("ns", b"abc", {"a": 1, "b": 2})
        k2 = build_cache_key("ns", b"abc", {"b": 2, "a": 1})
        self.assertEqual(k1, k2)

        with tempfile.TemporaryDirectory(prefix="ai_adapter_test_") as tmp:
            with mock.patch.dict(os.environ, {"ASSISTENTE_PA_DATA_DIR": tmp}, clear=False):
                cache = Sha256DiskCache()

                # Errore provider silenzioso senza esporre la chiave API nei log
                with (
                    mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "AIzaSecretKeyValue12345"}]),
                    mock.patch.object(ai_adapter, "_check_online", return_value=True),
                    mock.patch.object(ai_adapter, "_call_ai_backend", side_effect=RuntimeError("Quota 429 con chiave AIzaSecretKeyValue12345")),
                ):
                    res = extract_calendar_events("testo evento", OFFICIAL_ROOMS, silent_fallback=True, cache=cache)
                    self.assertEqual(res["events"], [])
                    self.assertNotIn("AIzaSecretKeyValue12345", res["error"])
                    self.assertIn("[REDACTED_KEY]", res["error"])

                # Verifica caching deterministico per tutte le 5 funzioni
                with (
                    mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake"}]),
                    mock.patch.object(ai_adapter, "_check_online", return_value=True),
                    mock.patch.object(
                        ai_adapter,
                        "_call_ai_backend",
                        side_effect=[
                            ('{"room": "Sala Giunta"}', "gemini-3.8-flash", "Google Gemini"),
                            ('{"events": [{"title": "Mostra", "startDate": "2026-12-22"}]}', "gemini-3.8-flash", "Google Gemini"),
                            ('{"fields": [{"fieldType": "checkbox", "page": 1, "bbox": [0.1, 0.1, 0.14, 0.14], "label": "Consenso", "confidence": 0.88}]}', "gemini-3.8-flash", "Google Gemini"),
                            ('{"destinatario": "Luigi Bianchi", "nome": "Luigi", "cognome": "Bianchi", "codiceFiscale": "BNCLGU80A01H501U", "confidence": 0.9}', "gemini-3.8-flash", "Google Gemini"),
                            ('{"text": "Testo pulito", "confidence": 0.96}', "gemini-3.8-flash", "Google Gemini"),
                        ],
                    ) as ai_mock,
                ):
                    self.assertEqual(match_room_name("Sala Giunta comunale", OFFICIAL_ROOMS, cache=cache), "Sala Giunta")
                    self.assertEqual(match_room_name("Sala Giunta comunale", OFFICIAL_ROOMS, cache=cache), "Sala Giunta")

                    e1 = extract_calendar_events("Mostra 22 dicembre", OFFICIAL_ROOMS, cache=cache)
                    e2 = extract_calendar_events("Mostra 22 dicembre", OFFICIAL_ROOMS, cache=cache)
                    self.assertFalse(e1["cached"])
                    self.assertTrue(e2["cached"])

                    f1 = detect_implicit_form_fields("[ ] Consenso", page=1, cache=cache)
                    f2 = detect_implicit_form_fields("[ ] Consenso", page=1, cache=cache)
                    self.assertEqual(len(f1), 1)
                    self.assertEqual(len(f2), 1)

                    p1 = resolve_pagopa_layout("Luigi Bianchi BNCLGU80A01H501U", page=1, cache=cache)
                    p2 = resolve_pagopa_layout("Luigi Bianchi BNCLGU80A01H501U", page=1, cache=cache)
                    self.assertFalse(p1["cached"])
                    self.assertTrue(p2["cached"])

                    o1 = refine_ocr_content(OcrPageResult(page=1, text="T3sto", avg_confidence=0.5), cache=cache)
                    o2 = refine_ocr_content(OcrPageResult(page=1, text="T3sto", avg_confidence=0.5), cache=cache)
                    self.assertTrue(o1.ai_fallback_used)
                    self.assertTrue(o2.ai_fallback_used)
                    self.assertEqual(ai_mock.call_count, 5)

                stats = cache.stats()
                self.assertGreaterEqual(stats["entries"], 5)
                removed = cache.clear()
                self.assertEqual(removed, stats["entries"])

    def test_dashboard_prefs_persistence_and_normalization(self):
        with tempfile.TemporaryDirectory(prefix="dash_cfg_") as tmp:
            with mock.patch.dict(os.environ, {"ASSISTENTE_PA_DATA_DIR": tmp}, clear=False):
                defaults = config_store.get_dashboard_prefs()
                self.assertEqual(
                    defaults["order"],
                    ["calendario", "trasparenza", "affidamenti5k", "spazi", "palestre", "manifestazioni"],
                )
                self.assertEqual(defaults["hidden"], [])
                self.assertTrue(all(size == "normal" for size in defaults["sizes"].values()))

                saved = config_store.save_dashboard_prefs({
                    "order": ["trasparenza", "non_valido", "calendario", "trasparenza"],
                    "hidden": ["manifestazioni", "invalido"],
                    "sizes": {"calendario": "wide", "palestre": "compact", "spazi": "gigante"},
                })
                self.assertEqual(
                    saved["order"],
                    ["trasparenza", "calendario", "affidamenti5k", "spazi", "palestre", "manifestazioni"],
                )
                self.assertEqual(saved["hidden"], ["manifestazioni"])
                self.assertEqual(saved["sizes"]["calendario"], "wide")
                self.assertEqual(saved["sizes"]["palestre"], "compact")
                self.assertEqual(saved["sizes"]["spazi"], "normal")

                reloaded = config_store.get_dashboard_prefs()
                self.assertEqual(reloaded, saved)

    def test_operator_profile_persistence_and_validation(self):
        with tempfile.TemporaryDirectory(prefix="op_cfg_") as tmp:
            with mock.patch.dict(os.environ, {"ASSISTENTE_PA_DATA_DIR": tmp}, clear=False):
                empty = config_store.get_operator_profile()
                self.assertFalse(empty["configured"])
                self.assertEqual(empty["full_name"], "")

                with self.assertRaises(ValueError):
                    config_store.save_operator_profile({"first_name": "", "last_name": "Rossi", "email": "a@b.it"})
                with self.assertRaises(ValueError):
                    config_store.save_operator_profile({"first_name": "Mario", "last_name": "", "email": "a@b.it"})
                with self.assertRaises(ValueError):
                    config_store.save_operator_profile({"first_name": "Mario", "last_name": "Rossi", "email": "non-valida"})

                saved = config_store.save_operator_profile({
                    "first_name": "  Mario  ",
                    "last_name": " Rossi ",
                    "email": "Mario.Rossi@Comune.Salo.BS.IT ",
                })
                self.assertTrue(saved["configured"])
                self.assertEqual(saved["full_name"], "Mario Rossi")
                self.assertEqual(saved["email"], "mario.rossi@comune.salo.bs.it")

                reloaded = config_store.get_operator_profile()
                self.assertEqual(reloaded, saved)
                pub = config_store.get_public_config()
                self.assertEqual(pub["operatorProfile"], saved)


if __name__ == "__main__":
    unittest.main(verbosity=2)
