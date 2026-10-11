"""Tes plan AI news (Bagian D): generation, deterministik fallback, teks MD.

`generate_news_plan` harus menulis jawaban yang terbaca manusia — bukan hanya
daftar event mentah. Dikunci: AI offline → fallback deterministik dengan sumber
jujur "deterministik (AI offline)", dan penulisan artefak ke path yang bisa
dioverride (jangan ke reports/ produksi saat tes).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bot import health_monitor as hm


def _sync_status_ok():
    return {
        "timestamp": "2026-09-13T12:00:00Z",
        "calendar": {"success": True, "message": "ok"},
        "news": {"success": True},
        "agent_feed": {"success": True},
        "upcoming_events": [
            {"name": "FOMC", "time": "2026-09-17 18:00", "currency": "USD", "impact": "High"},
            {"name": "Non-Farm Payrolls", "time": "2026-09-19 12:30", "currency": "USD", "impact": "High"},
        ],
    }


# ── generate_news_plan ────────────────────────────────────────────────────────


def test_generate_news_plan_ai_offline_returns_deterministic_with_events(monkeypatch: pytest.MonkeyPatch) -> None:
    # AI koneksi mati → fallback deterministik.
    monkeypatch.setattr(
        "bot.ai_advisor._call_ai_api_for_commentary",
        lambda *a, **k: (False, "", "koneksi mati"),
    )
    plan = hm.generate_news_plan(_sync_status_ok())
    assert plan["benar"].startswith("deterministik")
    assert "FOMC" in plan["plan"]
    assert plan["sumber"] == "local"


def test_generate_news_plan_ai_returns_ai_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "bot.ai_advisor._call_ai_api_for_commentary",
        lambda *a, **k: (True, "Fokus FOMC; USD bullish → emas berisiko turun ringan.", "9router"),
    )
    plan = hm.generate_news_plan(_sync_status_ok())
    assert plan["benar"] == "ai"
    assert "FOMC" in plan["plan"]
    assert plan["sumber"] == "9router"


def test_generate_news_plan_no_events_deterministic() -> None:
    plan = hm.generate_news_plan({"upcoming_events": [], "calendar": {"success": True}})
    assert "tidak ada event signifikan" in plan["plan"].lower()


def test_generate_news_plan_empty_input() -> None:
    plan = hm.generate_news_plan(None)
    # read_sync_status internal membaca file — di tes cukup pastikan struktur.
    assert isinstance(plan, dict)
    assert "plan" in plan


# ── write_news_plan_artifacts ─────────────────────────────────────────────────


def test_write_news_plan_artifacts_tmp(tmp_path: Path) -> None:
    jp = tmp_path / "ai_news_plan.json"
    mp = tmp_path / "ai_news_plan.md"
    plan = {
        "plan": "Fokus FOMC.",
        "benar": "ai",
        "sumber": "9router",
        "dibuat_at": "2026-09-13T12:00:00+00:00",
        "events": [{"name": "FOMC", "time": "2026-09-17 18:00"}],
    }
    hm.write_news_plan_artifacts(plan, json_path=jp, md_path=mp)
    assert jp.exists()
    data = json.loads(jp.read_text(encoding="utf-8"))
    assert data["benar"] == "ai"
    assert mp.read_text(encoding="utf-8").strip()


# ── _plan_md (representasi manusia) ──────────────────────────────────────────


def test_plan_md_includes_plan_and_events() -> None:
    md = hm._plan_md({"benar": "deterministik (AI offline)", "sumber": "local",
                      "dibuat_at": "2026-09-13T00:00:00+00:00", "plan": "Rencana: tidak ada event.",
                      "events": []})
    assert "Rencana: tidak ada event." in md
    assert "deterministik" in md