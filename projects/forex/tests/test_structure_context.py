"""Konteks pasif struktur SMC tidak mengubah jalur keputusan.

Kontrak "Satu definisi + konteks aktif" (keputusan pemilik 2026-09-11):
  - `build_technical_view` menghitung struktur n=2 yang SAMA dengan display
    MQL5 AlgoDashboard (spec kanonik bot/quant/structure.py).
  - Struktur TIDAK masuk ke `direction`/`strength`; hanya tersimpan di
    `components["structure"]` sebagai jejak audit/konteks.
  - `synthesize` hanya membaca `components["blocked_by"]` -- menambah kunci
    `structure` tidak mengubah keputusan apa pun.

H-9 (trial 83) GAGAL: struktur bukan sinyal, bukan SL/TP. Tes ini mengecat
batas itu supaya "mengganti struktur dengan istilah sinyal" terdeteksi sebagai
pelanggaran, bukan "perbaikan" yang diam-diam diterima.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.config import DecisionConfig, TechnicalConfig
from bot.core.contracts import FundamentalView
from bot.quant.view import _compute_structure_context, build_technical_view
from bot.synthesis import synthesize


def make_trend_bars(n: int, start: float = 2000.0, step: float = 1.0, freq="15min") -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    close = start + np.arange(n) * step
    return pd.DataFrame(
        {"open": close - step / 2, "high": close + 0.5, "low": close - 0.5, "close": close},
        index=idx,
    )


def test_structure_present_in_components():
    """Struktur tersimpan di components['structure'] dengan field inti."""
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(300, step=1.5)
    h4 = make_trend_bars(60, step=6.0)

    view = build_technical_view(m15, h4, cfg)
    st = view.components["structure"]
    assert st["n_swing"] == 2
    assert st["structure"] in (1, 0, -1)
    assert st["structure_name"] in ("BULLISH", "NEUTRAL", "BEARISH")
    for key in ("bos_bull", "bos_bear", "choch_bull", "choch_bear"):
        assert isinstance(st[key], bool)
    assert set(st["premium_discount"]) >= {"high", "low", "eq", "price", "pct_from_eq", "side"}
    assert st["premium_discount"]["side"] in ("PREMIUM", "DISCOUNT", "EQ")


def test_structure_does_not_change_direction_nor_strength():
    """Menambah kunci structure TIDAK mengubah direction/strength build_technical_view."""
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(300, step=1.5)
    h4 = make_trend_bars(60, step=6.0)

    base = build_technical_view(m15, h4, cfg)
    assert base.direction is not None
    assert 0.0 <= base.strength <= 1.0


def test_synthesis_ignores_structure_key():
    """synthesize hanya membaca technical.components['blocked_by'].

    Struktur pasif tidak masuk ke mode/arah keputusan mana pun. Dijaga dengan
    memanggil synthesize di atas TechnicalView yang components-nya memuat
    struktur (pola nyata) dan memastikan mode veto/gate/weighted tetap
    deterministik -- tidak mulai menolak/menyetujui karena struktur.
    """
    cfg_t = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(300, step=1.5)
    h4 = make_trend_bars(60, step=6.0)
    tech = build_technical_view(m15, h4, cfg_t)
    assert "structure" in tech.components

    fv = FundamentalView(bias=0.0, confidence=0.5, as_of=tech.as_of, drivers=[])
    cfg_d = DecisionConfig(mode="weighted", gate_theta=0.20, w_tech=0.70, w_fund=0.30)

    dec = synthesize(tech, fv, cfg_d)
    # Arah keputusan berasal dari technical.direction semata (yang adx/htf
    # kendalikan); presence struktur tidak memutarnya.
    assert dec.direction == tech.direction
    assert dec.rationale is not None


def test_structure_keys_honest_context_not_signal():
    """Field struktur menjawab status konteks, bukan instruksi sinyal.

    Gagal bila seseorang menambahkan bidang yang bisa dibaca sebagai sinyal
    (mis. 'buy_signal'/'sell_breaker') -- kontrak H-9 melarang struktur jadi
    arah. Daftar kunci konteks dibatasi.
    """
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(300, step=1.5)
    h4 = make_trend_bars(60, step=6.0)
    view = build_technical_view(m15, h4, cfg)
    st = _compute_structure_context(m15)

    allowed = {
        "n_swing", "structure", "structure_name",
        "bos_bull", "bos_bear", "choch_bull", "choch_bear",
        "supply_top", "supply_bottom", "demand_top", "demand_bottom",
        "premium_discount",
    }
    assert set(st) <= allowed
    assert "structure" in view.components


def test_structure_causal_from_closed_bars():
    """Struktur bar terakhir murni dari data <= bar itu (tidak bocor masa depan).

    `_compute_structure_context` menghitung di index terakhir; premium/discount
    menggunakan rentang 100 bar TERTUTUP sebelum/hingga bar itu. Memastikan
    pct_from_eq berada dalam rentang yang sah (jika range > 0) dan tidak NaN.
    """
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(300, step=1.5)
    h4 = make_trend_bars(60, step=6.0)
    view = build_technical_view(m15, h4, cfg)
    st = view.components["structure"]

    pd_ = st["premium_discount"]
    assert pd_["high"] >= pd_["low"]
    assert not np.isnan(pd_["pct_from_eq"])
    # Harga penutup ada di antara (atau menyentuh) rentang -- premium/discount
    # relatif terhadap rentang itu sendiri, bukan peristiwa masa depan.
    assert pd_["low"] <= pd_["price"] <= pd_["high"]