"""Uji semantik mode "hierarchy" — prioritas absolut Fundamental > Pola/Struktur > Teknikal.

Konstruksi View langsung (tanpa data), jadi hanya logika override yang diuji.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from dataclasses import replace

from bot.config import CONFIG
from bot.core.contracts import (
    FLAT,
    LONG,
    SHORT,
    FundamentalView,
    StructureView,
    TechnicalView,
)
from bot.synthesis import synthesize

AS_OF = datetime(2025, 1, 1, tzinfo=timezone.utc)
CFG = replace(CONFIG.decision, mode="hierarchy")  # thresholds default


def _tech(d):
    return TechnicalView(direction=d, strength=0.5, as_of=AS_OF, components={})


def _struct(d, strength):
    return StructureView(direction=d, strength=strength, as_of=AS_OF)


def _fund(bias, conf=0.9):
    return FundamentalView(bias=bias, confidence=conf, as_of=AS_OF)


def test_fundamental_overrides_everything():
    # Teknikal SHORT, Struktur SHORT kuat, tetapi Fundamental bullish kuat menang.
    d = synthesize(_tech(SHORT), _fund(0.6), CFG, structure=_struct(SHORT, 0.9))
    assert d.direction == LONG
    assert d.rationale["winner"] == "fundamental"


def test_fundamental_bearish_overrides():
    d = synthesize(_tech(LONG), _fund(-0.5), CFG, structure=_struct(LONG, 0.9))
    assert d.direction == SHORT
    assert d.rationale["winner"] == "fundamental"


def test_structure_overrides_technical_when_fund_weak():
    # Fundamental bias di bawah ambang → tidak usable sebagai penentu; Struktur menang.
    d = synthesize(_tech(SHORT), _fund(0.05), CFG, structure=_struct(LONG, 0.8))
    assert d.direction == LONG
    assert d.rationale["winner"] == "struktur"


def test_technical_basis_when_structure_weak():
    # Struktur strength di bawah struct_min_strength → tidak menimpa; Teknikal dipakai.
    d = synthesize(_tech(SHORT), _fund(0.05), CFG, structure=_struct(LONG, 0.10))
    assert d.direction == SHORT
    assert d.rationale["winner"] == "teknikal"


def test_technical_basis_when_structure_flat():
    d = synthesize(_tech(LONG), _fund(0.0), CFG, structure=_struct(FLAT, 0.0))
    assert d.direction == LONG
    assert d.rationale["winner"] == "teknikal"


def test_low_confidence_fundamental_is_neutral():
    # Confidence di bawah min_fund_confidence → fundamental diabaikan meski bias besar.
    fv = _fund(0.9, conf=0.10)  # conf < 0.25 default
    d = synthesize(_tech(SHORT), fv, CFG, structure=_struct(LONG, 0.8))
    assert d.rationale["winner"] == "struktur"
    assert d.direction == LONG


def test_structure_none_falls_back_to_technical():
    # Tanpa StructureView (None), hierarchy tetap jalan: fundamental lemah → teknikal.
    d = synthesize(_tech(SHORT), _fund(0.0), CFG, structure=None)
    assert d.direction == SHORT
    assert d.rationale["winner"] == "teknikal"


def test_priority_and_rationale_recorded():
    d = synthesize(_tech(LONG), _fund(0.6), CFG, structure=_struct(SHORT, 0.9))
    assert d.rationale["priority"] == "Fundamental > Pola/Struktur > Teknikal"
    assert "structure" in d.rationale
    assert d.mode == "hierarchy"
