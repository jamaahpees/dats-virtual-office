"""Unit test untuk master AI arbiter: `bot/ai/hanzo.py`.

Aturan pemilik:
1. "Bahan masakan harus ketiganya terlapor — jika tidak, Hanzo MENOLAK."
   `cores_absen` tak kosong → TOLAK SEBELUM LLM (tanpa panggil LLM).
2. AI mati (LLM gagal / URL mati) → TOLAK (ai_mati). Tidak ada fallback deterministik
   untuk MEMBUKA posisi.
3. Jawaban rusak / arah dibantah → TOLAK.
4. Semua lengkap + AI setuju → ENTRY (MARKET + SL/TP dari Hanzo).
5. Pemetaan HanzoVerdict → `plan_order` (structural_sl & structural_tp).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import pytest

from bot.ai import hanzo
from bot.core.contracts import LONG, SHORT
from bot.config import RiskConfig
from bot.risk import RiskState, SymbolSpec, plan_order


def _complete_rationale(direction: int = LONG) -> dict:
    """Rationale lengkap: ketiga core aktif, terwakili, cores_absen kosong."""
    return {
        "direction": direction,
        "as_of": "2026-09-17T12:00:00Z",
        "technical": {
            "direction": direction,
            "direction_name": "BUY" if direction == LONG else "SELL",
            "strength": 0.75,
            "blocked_by": None,
            "as_of": "2026-09-17T12:00:00Z",
        },
        "structure": {
            "direction": direction,
            "direction_name": "BUY" if direction == LONG else "SELL",
            "strength": 0.60,
            "min_strength": 0.35,
            "per_tf": "M15:BUY H4:BUY",
        },
        "fundamental": {
            "bias": 0.40 if direction == LONG else -0.40,
            "confidence": 0.55,
            "usable": True,
            "min_confidence": 0.25,
            "top_drivers": [
                {"name": "NFP", "z": 2.1, "beta": -0.002, "contribution": -0.004, "released_at": "2026-09-17"}
            ],
        },
        "core_status": {
            "Teknikal": {"status": "AKTIF", "terwakili": True, "ikut_menentukan": True, "detail": "strength=0.75"},
            "Pola/Struktur": {"status": "AKTIF", "terwakili": True, "ikut_menentukan": True, "detail": "strength=0.60"},
            "Fundamental": {"status": "AKTIF", "terwakili": True, "ikut_menentukan": True, "detail": "bias=0.40"},
        },
        "cores_absen": [],
        "decision": "BUY" if direction == LONG else "SELL",
        "explanation": "Semua core sepakat.",
        "priority": "Fundamental > Struktur > Teknikal",
        "winner": "Fundamental",
    }


def _dummy_spec() -> SymbolSpec:
    return SymbolSpec(
        name="XAUUSDm",
        digits=3,
        point=0.001,
        volume_min=0.01,
        volume_step=0.01,
        volume_max=100.0,
        trade_tick_value=0.1,
        trade_tick_size=0.001,
        trade_stops_level=0,
    )


# ── 1. Aturan bahan: cores_absen tak kosong → TOLAK tanpa LLM ─────────────────


def test_decide_rejects_when_cores_absen(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fake_llm(*a, **k):
        nonlocal called
        called = True
        return True, '{"layak": true}', "fake"

    monkeypatch.setattr("bot.ai.hanzo._call_ai_api_for_commentary", fake_llm)

    rat = _complete_rationale(LONG)
    rat["cores_absen"] = ["Fundamental", "Pola/Struktur"]
    rat["core_status"]["Fundamental"]["terwakili"] = False
    rat["core_status"]["Pola/Struktur"]["terwakili"] = False

    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_BAHAN
    assert "Fundamental" in verdict.alasan
    assert not called, "LLM TIDAK boleh dipanggil saat bahan tidak lengkap!"


# ── 2. Arah deterministik FLAT → TOLAK tanpa LLM ──────────────────────────────


def test_decide_rejects_when_flat(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fake_llm(*a, **k):
        nonlocal called
        called = True
        return True, '{"layak": true}', "fake"

    monkeypatch.setattr("bot.ai.hanzo._call_ai_api_for_commentary", fake_llm)

    rat = _complete_rationale(direction=0)
    rat["direction"] = 0
    rat["decision"] = "FLAT"

    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_HANZO
    assert "FLAT" in verdict.alasan
    assert not called


# ── 3. AI mati / offline → TOLAK (ai_mati) ────────────────────────────────────


def test_decide_rejects_when_ai_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (False, "", "Connection refused"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_AI_MATI
    assert "AI mati" in verdict.alasan


# ── 4. Jawaban LLM rusak / bukan JSON → TOLAK (parse_gagal) ───────────────────


def test_decide_rejects_when_llm_json_broken(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, "Maaf, saya tidak bisa memutuskan saat ini.", "provider"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_PARSE
    assert "JSON rusak" in verdict.alasan


# ── 5. LLM membantah arah deterministik → TOLAK (arah_dibantah) ───────────────


def test_decide_rejects_when_direction_disputed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Laporan arah BUY, tapi LLM jawab SELL → TOLAK
    resp = json.dumps({
        "layak": True,
        "arah": "SELL",
        "sl": 2615.0,
        "tp": 2580.0,
        "timeframe": "M15",
        "alasan": "Saya melihat tekanan jual kuat.",
    })
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, resp, "provider"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_BANTAH
    assert "membantah" in verdict.alasan


# ── 6. LLM menilai tidak layak → TOLAK (hanzo) ────────────────────────────────


def test_decide_rejects_when_hanzo_says_not_feasible(monkeypatch: pytest.MonkeyPatch) -> None:
    resp = json.dumps({
        "layak": False,
        "arah": "BUY",
        "sl": 2590.0,
        "tp": 2620.0,
        "timeframe": "M15",
        "alasan": "Volatilitas menjelang berita terlalu tinggi, risiko whipsaw.",
    })
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, resp, "provider"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_HANZO
    assert "Volatilitas menjelang berita" in verdict.alasan


# ── 7. Semua lengkap + AI setuju → ENTRY ──────────────────────────────────────


def test_decide_approves_entry_when_all_conditions_met(monkeypatch: pytest.MonkeyPatch) -> None:
    resp = json.dumps({
        "layak": True,
        "arah": "BUY",
        "sl": 2588.0,
        "tp": 2625.0,
        "timeframe": "M15",
        "alasan": "Ketiga core konfluens kuat mendukung BUY.",
    })
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, resp, "provider"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(
        rat,
        price=2600.0,
        atr=5.0,
        news_headlines=["Gold rallies on Fed comments", "Dollar index drops"],
    )

    assert verdict.status == hanzo.ENTRY
    assert verdict.diputuskan_oleh == hanzo.BY_HANZO
    assert verdict.direction == LONG
    assert verdict.sl is not None and verdict.sl < 2600.0
    assert verdict.tp is not None and verdict.tp > 2600.0
    assert verdict.timeframe == "M15"
    assert "konfluens kuat" in verdict.alasan


# ── 8. SL/TP orientasi terbalik → parse_gagal (fail-safe) ──────────────────────


def test_decide_rejects_when_sltp_wrong_side(monkeypatch: pytest.MonkeyPatch) -> None:
    # BUY tapi SL > price
    resp = json.dumps({
        "layak": True,
        "arah": "BUY",
        "sl": 2610.0,  # SL di atas harga saat BUY!
        "tp": 2625.0,
        "timeframe": "M15",
        "alasan": "Entry BUY.",
    })
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, resp, "provider"),
    )

    rat = _complete_rationale(LONG)
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.TOLAK
    assert verdict.diputuskan_oleh == hanzo.BY_PARSE


# ── 9. Pemetaan HanzoVerdict → plan_order (structural_sl & structural_tp) ──────


def test_hanzo_verdict_to_plan_order_mapping() -> None:
    verdict = hanzo.HanzoVerdict(
        status=hanzo.ENTRY,
        diputuskan_oleh=hanzo.BY_HANZO,
        direction=LONG,
        sl=2585.0,
        tp=2630.0,
        timeframe="M15",
        alasan="Setuju",
    )

    spec = _dummy_spec()
    cfg = RiskConfig()
    state = RiskState(day="2026-09-17", equity_at_day_start=10_000.0, peak_equity=10_000.0)
    now = datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc)

    plan = plan_order(
        direction=verdict.direction,
        equity=10_000.0,
        bid=2599.9,
        ask=2600.1,
        atr=5.0,
        spec=spec,
        cfg=cfg,
        state=state,
        now=now,
        structural_sl=verdict.sl,
        structural_tp=verdict.tp,
    )

    assert plan is not None, "OrderPlan harus berhasil dibuat dari level Hanzo"
    assert plan.sl == 2585.0, f"SL harus persis dari Hanzo, got {plan.sl}"
    assert plan.tp == 2630.0, f"TP harus persis dari Hanzo, got {plan.tp}"
    assert plan.lot >= spec.volume_min


# ── 10. build_report merangkai ketiga core dan headline ────────────────────────


def test_build_report_renders_all_cores_and_status() -> None:
    rat = _complete_rationale(LONG)
    report = hanzo.build_report(
        rat,
        price=2600.0,
        atr=5.0,
        news_headlines=["Headline 1", "Headline 2"],
    )

    assert "LAPORAN KETIGA CORE UNTUK HANZO AI" in report
    assert "ENGINE TEKNIKAL" in report
    assert "ENGINE POLA/STRUKTUR" in report
    assert "ENGINE FUNDAMENTAL" in report
    assert "STATUS KETIGA CORE" in report
    assert "cores_absen=(tidak ada — bahan lengkap)" in report
    assert "Headline 1" in report
    assert "NFP" in report


# ── 11. Seksi 6: Konteks Tambahan Quant Market Review ──────────────────────────


def test_build_report_renders_quant_market_review_section() -> None:
    rat = _complete_rationale(LONG)
    rat["dynamic"] = {
        "regime": "INFLATIONARY_EXPANSION",
        "composite_score": 0.45,
        "cot_classification": "NEUTRAL",
        "atr_risk_mult": 1.10,
        "regime_shift_reason": "Rezim Makro Trend aktif",
    }
    report = hanzo.build_report(rat, price=2600.0, atr=5.0)

    assert "6) KONTEKS TAMBAHAN: QUANT MARKET REGIME" in report
    assert "rezim=INFLATIONARY_EXPANSION" in report
    assert "skor_komposit=+0.450" in report
    assert "disiplin_cot=NEUTRAL" in report
    assert "atr_risk_mult=1.10x" in report


def test_decide_tightens_sl_floor_under_risk_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pada RISK_OFF_FLIGHT (atr_risk_mult=1.5), lantai SL diperlebar."""
    # LLM memberi SL terlalu dekat (2595 vs price 2600, padahal atr=5.0).
    # Normal floor (mult=1.0) = 5.0 * 2.0 = 10.0 -> SL max 2590.
    # Risk-off floor (mult=1.5) = 7.5 * 2.0 = 15.0 -> SL max 2585.
    resp = json.dumps({
        "layak": True,
        "arah": "BUY",
        "sl": 2595.0,
        "tp": 2630.0,
        "timeframe": "M15",
        "alasan": "Konfluensi BUY",
    })
    monkeypatch.setattr(
        "bot.ai.hanzo._call_ai_api_for_commentary",
        lambda *a, **k: (True, resp, "provider"),
    )

    rat = _complete_rationale(LONG)
    rat["atr_risk_mult"] = 1.50
    verdict = hanzo.decide(rat, price=2600.0, atr=5.0)

    assert verdict.status == hanzo.ENTRY
    # Lantai 15.0 pts di bawah 2600 -> SL harus <= 2585.0
    assert verdict.sl <= 2585.0
