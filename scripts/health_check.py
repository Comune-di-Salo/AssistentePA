"""Smoke test automatico rapido (< 2s) per l'infrastruttura condivisa di Assistente PA.

Verifica in un'unica esecuzione senza chiamate di rete:
1. Compilazione sintattica dei sorgenti Python principali (`server.py`, `engine/`, `scripts/`).
2. Presenza e integrità della documentazione operativa (`PROJECT_MAP.md`, `.antigravityrules`, `docs/skills/`).
3. Mini-test unitario sui contratti dati centralizzati, helper `.p7m` e adapter AI con cache SHA-256.
"""
from __future__ import annotations

import os
import py_compile
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))


def _check_python_syntax() -> list[Path]:
    """Compila i sorgenti Python principali senza produrre output verboso."""
    targets: list[Path] = [ROOT / "server.py", Path(__file__).resolve()]
    for folder in (ENGINE_DIR, ENGINE_DIR / "core", ENGINE_DIR / "docmd"):
        if folder.is_dir():
            targets.extend(sorted(folder.glob("*.py")))
    unique_targets = list(dict.fromkeys(p for p in targets if p.is_file()))
    for src in unique_targets:
        py_compile.compile(str(src), doraise=True)
    return unique_targets


def _check_governance_docs() -> None:
    """Verifica l'esistenza di PROJECT_MAP.md, .antigravityrules, AGENTS.md, docs/skills/ e types.ts."""
    project_map = ROOT / "PROJECT_MAP.md"
    rules = ROOT / ".antigravityrules"
    agents_rules = ROOT / "AGENTS.md"
    skills_dir = ROOT / "docs" / "skills"
    ts_types = ROOT / "modern-react" / "src" / "types.ts"

    for path in (project_map, rules, agents_rules, ts_types):
        if not path.is_file() or path.stat().st_size == 0:
            raise AssertionError(f"File obbligatorio mancante o vuoto: {path}")

    line_count = len(project_map.read_text(encoding="utf-8").splitlines())
    if line_count > 120:
        raise AssertionError(f"PROJECT_MAP.md supera il limite di 120 righe ({line_count} righe)")

    if not skills_dir.is_dir():
        raise AssertionError(f"Directory skills mancante: {skills_dir}")
    for skill_name in (
        "architecture.md",
        "pdf_engine.md",
        "ai_orchestrator.md",
        "calendar_sync.md",
        "release_protocol.md",
    ):
        skill_file = skills_dir / skill_name
        if not skill_file.is_file() or skill_file.stat().st_size == 0:
            raise AssertionError(f"Skill mancante o vuota: {skill_file}")


def _check_contracts_and_p7m() -> None:
    """Esegue mini-test unitari su schemi centralizzati e sbustamento .p7m."""
    from core.p7m import P7mError, build_test_p7m, unwrap_document_bytes
    from core.schemas import (
        OFFICIAL_ROOMS,
        AcroFormField,
        CalendarEvent,
        CalendarImportMeta,
        DashboardAlert,
        OcrPageResult,
        RoomConfig,
        get_centro_sociale_rooms,
    )

    cs_rooms = get_centro_sociale_rooms()
    assert len(OFFICIAL_ROOMS) == 23, f"Attese 23 sale ufficiali, trovate {len(OFFICIAL_ROOMS)}"
    assert len(cs_rooms) == 6, f"Attese 6 sale Centro Sociale, trovate {len(cs_rooms)}"
    assert all(r.is_centro_sociale and r.split_report_group == "centro_sociale" for r in cs_rooms)

    aula_corsi = next(r for r in OFFICIAL_ROOMS if r.id == "biblioteca_aula_corsi")
    assert aula_corsi.name == "Biblioteca Aula Corsi"
    assert aula_corsi.split_report_group == "biblioteca"

    provveditori = next(r for r in OFFICIAL_ROOMS if r.id == "sala_provveditori")
    assert not provveditori.is_centro_sociale
    assert provveditori.split_report_group == "sala_provveditori"

    custom_room = RoomConfig.from_dict({"id": "centro_sociale_extra", "name": "Centro Sociale Extra"})
    assert custom_room.is_centro_sociale is True

    ev = CalendarEvent.from_dict({
        "id": "evt-smoke-1",
        "title": "Consiglio Comunale",
        "startDate": "2026-12-20",
        "endDate": "2026-12-20",
        "space": "Sala Consiglio",
        "importMeta": {
            "sourceFilename": "delibera.pdf.p7m",
            "sourceKind": "pdf",
            "engineUsed": "local",
            "extractedFromP7m": True,
        },
    })
    ev_dict = ev.to_dict()
    assert ev_dict["importMeta"]["extractedFromP7m"] is True
    assert isinstance(ev.import_meta, CalendarImportMeta)

    alert = DashboardAlert(
        id="alert-1",
        area="calendario",
        icon="calendar",
        title="Verifica sale",
        priority="medium",
        description="Confermare la sala entro domani.",
    )
    assert alert.to_dict()["priority"] == "medium"

    field_obj = AcroFormField(
        field_type="signature",
        page=1,
        bbox=(0.1, 0.8, 0.4, 0.9),
        label="Firma richiedente",
        confidence=0.94,
    )
    assert field_obj.to_dict()["fieldType"] == "signature"

    ocr = OcrPageResult.from_pii_ocr_dict(
        {"page": 0, "text": "Testo prova", "lines": [{"score": 0.65}], "dpi": 200},
        low_conf_threshold=0.75,
    )
    assert ocr.page == 1 and ocr.needs_ai_fallback is True and ocr.ai_fallback_used is False

    sample_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n"
    for kwargs in ({}, {"as_pem": True}, {"indefinite_ber": True}):
        p7m_bytes = build_test_p7m(sample_pdf, **kwargs)
        res = unwrap_document_bytes(p7m_bytes, "atto_prova.pdf.p7m", require_pdf=True)
        assert res.payload == sample_pdf
        assert res.extracted_from_p7m is True
        assert res.has_signatures is True
        assert res.filename == "atto_prova.pdf"

    # Busta corrotta deve fallire esplicitamente
    try:
        unwrap_document_bytes(b"not-a-valid-p7m", "corrotto.pdf.p7m", require_pdf=True)
        raise AssertionError("Atteso P7mError per file .p7m corrotto")
    except P7mError:
        pass


def _check_ai_adapter_and_cache() -> None:
    """Verifica cache SHA-256 su disco e tutte le 5 funzioni fallback AI con mock."""
    import config_store
    from core import ai_adapter
    from core.ai_adapter import (
        Sha256DiskCache,
        detect_implicit_form_fields,
        extract_calendar_events,
        match_room_name,
        refine_ocr_content,
        resolve_pagopa_layout,
        select_compact_models,
    )
    from core.schemas import OFFICIAL_ROOMS, OcrPageResult

    compact = select_compact_models(["gpt-4o", "gemini-3.8-flash", "claude-3-5-haiku-latest"])
    assert compact[0] == "gemini-3.8-flash" and compact[-1] == "gpt-4o"

    with tempfile.TemporaryDirectory(prefix="health_ai_cache_") as tmp:
        with mock.patch.dict(os.environ, {"ASSISTENTE_PA_DATA_DIR": tmp}, clear=False):
            cache = Sha256DiskCache()
            calls = {"count": 0}

            def fake_compute() -> dict[str, int]:
                calls["count"] += 1
                return {"ok": 1}

            val1, hit1 = cache.get_or_compute("smoke", b"payload-a", fake_compute)
            val2, hit2 = cache.get_or_compute("smoke", b"payload-a", fake_compute)
            assert val1 == {"ok": 1} and hit1 is False
            assert val2 == {"ok": 1} and hit2 is True
            assert calls["count"] == 1

            cache.set_cached_ocr(b"%PDF-fake", "balanced", {"text": "pagina 1"})
            assert cache.get_cached_ocr(b"%PDF-fake", "balanced") == {"text": "pagina 1"}

            # Verifica fallback silenzioso senza chiavi API
            with mock.patch.object(config_store, "get_effective_api_keys", return_value=[]):
                assert match_room_name("Saletta Bar", OFFICIAL_ROOMS, cache=cache) == ""

            # Verifica tutte le 5 funzioni semantiche con risposta mockata + hit cache al 2° giro
            ai_calls = {"n": 0}

            def fake_ai(messages, **_kwargs):
                ai_calls["n"] += 1
                txt = messages[0]["parts"][0]["text"]
                if "Luogo:" in txt:
                    return '{"room": "Centro Sociale Saletta Bar"}', "gemini-3.8-flash", "Google Gemini"
                if "Testo estratto:" in txt:
                    return '{"events": [{"title": "Concerto", "startDate": "2026-12-21"}]}', "gemini-3.8-flash", "Google Gemini"
                if "campi compilabili impliciti" in txt:
                    return '{"fields": [{"fieldType": "text", "page": 1, "bbox": [0.1, 0.2, 0.5, 0.25], "label": "Nome", "confidence": 0.91}]}', "gemini-3.8-flash", "Google Gemini"
                if "pagoPA" in txt:
                    return '{"destinatario": "Mario Rossi", "nome": "Mario", "cognome": "Rossi", "codiceFiscale": "RSSMRA85H12F205Y", "confidence": 0.95}', "gemini-3.8-flash", "Google Gemini"
                return '{"text": "Testo corretto", "confidence": 0.92, "warnings": []}', "gemini-3.8-flash", "Google Gemini"

            with (
                mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake"}]),
                mock.patch.object(ai_adapter, "_check_online", return_value=True),
                mock.patch.object(ai_adapter, "_call_ai_backend", side_effect=fake_ai),
            ):
                room = match_room_name("Saleta Bar", OFFICIAL_ROOMS, cache=cache)
                room_cached = match_room_name("Saleta Bar", OFFICIAL_ROOMS, cache=cache)
                assert room == "Centro Sociale Saletta Bar" and room_cached == room

                ev_res = extract_calendar_events("21 dicembre Concerto", OFFICIAL_ROOMS, cache=cache)
                ev_res_cached = extract_calendar_events("21 dicembre Concerto", OFFICIAL_ROOMS, cache=cache)
                assert len(ev_res["events"]) == 1 and ev_res_cached["cached"] is True

                fields = detect_implicit_form_fields("Nome: ________", page=1, cache=cache)
                assert len(fields) == 1 and fields[0].source == "ai"

                pagopa = resolve_pagopa_layout("Destinatario Mario Rossi", page=1, cache=cache)
                assert pagopa["codiceFiscale"] == "RSSMRA85H12F205Y"

                refined = refine_ocr_content(OcrPageResult(page=1, text="T3sto grezzo", avg_confidence=0.6), cache=cache)
                assert refined.ai_fallback_used is True and refined.text == "Testo corretto"

                assert ai_calls["n"] == 5, f"Attese 5 chiamate AI (2 hit cache), ottenute {ai_calls['n']}"


def main() -> int:
    started = time.perf_counter()
    try:
        compiled = _check_python_syntax()
        _check_governance_docs()
        _check_contracts_and_p7m()
        _check_ai_adapter_and_cache()
    except Exception as exc:
        elapsed = time.perf_counter() - started
        print(f"[HEALTH_CHECK FAIL] ({elapsed:.3f}s): {exc}", file=sys.stderr)
        return 1

    elapsed = time.perf_counter() - started
    print(f"[HEALTH_CHECK OK] {len(compiled)} file compilati, docs/contratti/p7m/cache/AI OK in {elapsed:.3f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
