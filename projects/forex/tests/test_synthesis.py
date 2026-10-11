"""Uji bot.synthesis — matriks kombinasi TechnicalView x FundamentalView.

BUKU_PUTIH.md mensyaratkan: tiap kombinasi direction in {-1,0,1} x bias in {-1,0,+1}
menghasilkan Decision yang benar di ketiga mode.
"""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import product
from types import SimpleNamespace

import pytest

from bot.config import DecisionConfig
from bot.core.contracts import (
    FLAT,
    LONG,
    SHORT,
    FundamentalView,
    StructureView,
    TechnicalView,
)
from bot.quant.market_regime import (
    REGIME_GOLDILOCKS_EXPANSION,
    REGIME_RISK_OFF_FLIGHT,
    REGIME_TRANSITIONAL_NEUTRAL,
)
from bot.synthesis import synthesize

UTC = timezone.utc
NOW = datetime(2026, 9, 5, 17, 30, tzinfo=UTC)


def tv(direction: int, strength: float = 0.8) -> TechnicalView:
    return TechnicalView(direction=direction, strength=strength, as_of=NOW, components={})


def fv(bias: float, confidence: float = 0.9) -> FundamentalView:
    return FundamentalView(bias=bias, confidence=confidence, as_of=NOW, drivers=[])


def sv(direction: int, strength: float = 0.8) -> StructureView:
    return StructureView(direction=direction, strength=strength, as_of=NOW)


def fake_review(regime: str, composite: float = 0.0, cot_class: str = "NEUTRAL",
                confidence: float = 1.0) -> SimpleNamespace:
    """Fake QuantMarketReview minimal — _dynamic() hanya membaca via getattr."""
    return SimpleNamespace(
        regime=regime,
        composite_score=composite,
        confidence=confidence,
        cot=SimpleNamespace(classification=cot_class),
    )


# ── veto_only: fundamental tidak berpengaruh sama sekali ────────────────────

@pytest.mark.parametrize(
    "direction,bias", list(product((LONG, FLAT, SHORT), (-0.9, 0.0, 0.9)))
)
def test_veto_only_always_follows_technical(direction, bias):
    cfg = DecisionConfig(mode="veto_only")
    d = synthesize(tv(direction), fv(bias), cfg)
    assert d.direction == direction


# ── gate: matriks lengkap 3x3 ───────────────────────────────────────────────

GATE_CASES = [
    # (tech_direction, bias, expected)
    (LONG, 0.9, LONG),     # searah bullish -> diteruskan
    (LONG, 0.0, LONG),     # netral -> ikut teknikal
    (LONG, -0.9, FLAT),    # berlawanan bearish -> dibatalkan
    (FLAT, 0.9, FLAT),     # tidak ada sinyal untuk disaring
    (FLAT, 0.0, FLAT),
    (FLAT, -0.9, FLAT),
    (SHORT, 0.9, FLAT),    # berlawanan bullish -> dibatalkan
    (SHORT, 0.0, SHORT),   # netral -> ikut teknikal
    (SHORT, -0.9, SHORT),  # searah bearish -> diteruskan
]


@pytest.mark.parametrize("tech_direction,bias,expected", GATE_CASES)
def test_gate_full_matrix(tech_direction, bias, expected):
    cfg = DecisionConfig(mode="gate", gate_theta=0.30)
    d = synthesize(tv(tech_direction), fv(bias), cfg)
    assert d.direction == expected, d.rationale


def test_gate_boundary_at_theta_is_neutral_zone():
    """Tepat pada theta belum dianggap melewati ambang (>, bukan >=)."""
    cfg = DecisionConfig(mode="gate", gate_theta=0.30)
    d = synthesize(tv(SHORT), fv(0.30), cfg)
    assert d.direction == SHORT  # bias belum > theta -> masih zona netral, ikut teknikal


# ── weighted: skor gabungan ──────────────────────────────────────────────────

def test_weighted_strong_agreement_produces_signal():
    cfg = DecisionConfig(mode="weighted", w_tech=0.7, w_fund=0.3, entry_threshold=0.5)
    d = synthesize(tv(LONG, strength=1.0), fv(1.0), cfg)
    assert d.direction == LONG


def test_weighted_disagreement_can_cancel_out_to_flat():
    cfg = DecisionConfig(mode="weighted", w_tech=0.5, w_fund=0.5, entry_threshold=0.5)
    d = synthesize(tv(LONG, strength=0.5), fv(-0.6), cfg)
    # skor = 0.5*1*0.5 + 0.5*(-0.6) = 0.25 - 0.30 = -0.05 -> di bawah ambang
    assert d.direction == FLAT


def test_weighted_below_threshold_is_flat():
    cfg = DecisionConfig(mode="weighted", w_tech=0.5, w_fund=0.5, entry_threshold=0.9)
    d = synthesize(tv(LONG, strength=0.3), fv(0.3), cfg)
    assert d.direction == FLAT


# ── confidence rendah -> bersandar ke Jalur B, bukan memakai data basi ──────

def test_low_confidence_fundamental_is_treated_as_neutral_in_gate():
    cfg = DecisionConfig(mode="gate", gate_theta=0.30, min_fund_confidence=0.25)
    # Bias ekstrem tapi confidence di bawah ambang -> harus diabaikan.
    d = synthesize(tv(SHORT), fv(0.95, confidence=0.10), cfg)
    assert d.direction == SHORT  # bersandar ke Jalur B, bias tidak dipakai
    assert d.rationale["fundamental"]["usable"] is False


def test_high_confidence_fundamental_is_used():
    cfg = DecisionConfig(mode="gate", gate_theta=0.30, min_fund_confidence=0.25)
    d = synthesize(tv(SHORT), fv(0.95, confidence=0.80), cfg)
    assert d.direction == FLAT  # bullish kuat membatalkan sinyal short
    assert d.rationale["fundamental"]["usable"] is True


# ── rationale selalu tercatat lengkap untuk trade journal ───────────────────

def test_rationale_contains_both_tracks_and_decision():
    cfg = DecisionConfig(mode="gate")
    d = synthesize(tv(LONG), fv(0.5), cfg)
    assert "technical" in d.rationale
    assert "fundamental" in d.rationale
    assert "explanation" in d.rationale
    assert d.rationale["decision"] == d.name


def test_unknown_mode_raises():
    cfg = DecisionConfig(mode="not_a_real_mode")
    with pytest.raises(ValueError):
        synthesize(tv(LONG), fv(0.0), cfg)


# ── dynamic: 1 mode tunggal rezim-shift + ATR-risk + disiplin COT ───────────

def test_dynamic_transitional_neutral_weights_balanced():
    """Rezim transisi netral: ambang entry normal, bobot seimbang."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.30)
    review = fake_review(REGIME_TRANSITIONAL_NEUTRAL, cot_class="NEUTRAL")
    # struktur & teknikal setuju LONG, fundamental netral
    d = synthesize(tv(LONG, 0.8), fv(0.0), cfg, structure=sv(LONG, 0.5), quant_review=review)
    assert d.direction in (LONG, FLAT)
    assert d.rationale["dynamic"]["regime"] == REGIME_TRANSITIONAL_NEUTRAL
    assert d.rationale["dynamic"]["atr_risk_mult"] == pytest.approx(1.0)


def test_dynamic_regime_shift_changes_weights():
    """Rezim Goldilocks (range-bound) memindahkan bobot ke Pola/Struktur S/R."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.30)
    review = fake_review(REGIME_GOLDILOCKS_EXPANSION, cot_class="NEUTRAL")
    d = synthesize(tv(LONG, 0.8), fv(0.0), cfg, structure=sv(LONG, 0.5), quant_review=review)
    w = d.rationale["dynamic"]["weights"]
    assert w["struct"] > w["fund"]   # struktur nempel di rezim range-bound
    assert d.rationale["dynamic"]["regime"] == REGIME_GOLDILOCKS_EXPANSION


def test_dynamic_risk_off_tightens_atr_tolerance():
    """Rezim Risk-Off menaikkan atr_risk_mult -> toleransi ATR lebih ketat (>1)."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.20)
    review = fake_review(REGIME_RISK_OFF_FLIGHT, cot_class="NEUTRAL")
    d = synthesize(tv(LONG, 0.5), fv(0.0), cfg, structure=sv(LONG, 0.3), quant_review=review)
    assert d.rationale["dynamic"]["atr_risk_mult"] > 1.0
    assert d.rationale["dynamic"]["regime"] == REGIME_RISK_OFF_FLIGHT


def test_dynamic_cot_crowded_long_blocks_buy():
    """Disiplin COT: CROWDED_LONG memblokir BUY baru -> FLAT."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.20)
    review = fake_review(REGIME_TRANSITIONAL_NEUTRAL, cot_class="CROWDED_LONG")
    d = synthesize(tv(LONG, 0.8), fv(0.0), cfg, structure=sv(LONG, 0.5), quant_review=review)
    assert d.direction == FLAT
    assert d.rationale["dynamic"]["cot_blocked"] is True
    assert "BLOCKED" in d.rationale["dynamic"]["regime_shift_reason"] or \
        "BLOCKED" in d.rationale["explanation"]


def test_dynamic_cot_crowded_short_blocks_sell():
    """Disiplin COT: CROWDED_SHORT memblokir SELL baru -> FLAT."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.20)
    review = fake_review(REGIME_TRANSITIONAL_NEUTRAL, cot_class="CROWDED_SHORT")
    d = synthesize(tv(SHORT, 0.8), fv(0.0), cfg, structure=sv(SHORT, 0.5), quant_review=review)
    assert d.direction == FLAT
    assert d.rationale["dynamic"]["cot_blocked"] is True


def test_dynamic_cot_neutral_does_not_block():
    """COT NEUTRAL tidak memblokir arah apa pun."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.20)
    review = fake_review(REGIME_TRANSITIONAL_NEUTRAL, cot_class="NEUTRAL")
    d = synthesize(tv(LONG, 0.8), fv(0.0), cfg, structure=sv(LONG, 0.5), quant_review=review)
    assert d.direction == LONG
    assert d.rationale["dynamic"]["cot_blocked"] is False


def test_dynamic_cores_absen_reported():
    """Dynamic juga wajib melaporkan core yang tidak terwakili di rationale."""
    cfg = DecisionConfig(mode="dynamic", entry_threshold=0.20)
    review = fake_review(REGIME_TRANSITIONAL_NEUTRAL, cot_class="NEUTRAL")
    d = synthesize(tv(LONG, 0.8), fv(0.0), cfg, structure=None, quant_review=review)
    assert "cores_absen" in d.rationale          # struktur tidak diberikan -> ABSEN
    assert "struktur" in d.rationale["cores_absen"]
    assert d.rationale["atr_risk_mult"] == d.rationale["dynamic"]["atr_risk_mult"]
