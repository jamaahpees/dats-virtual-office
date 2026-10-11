"""Uji bot.quant — indikator & pembentukan TechnicalView."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.config import TechnicalConfig
from bot.core.contracts import FLAT, LONG, SHORT
from bot.quant.indicators import adx, atr, ema
from bot.quant.view import build_technical_view, compute_features


def make_trend_bars(n: int, start: float = 2000.0, step: float = 1.0, freq="15min") -> pd.DataFrame:
    """Bar OHLC dengan tren naik bersih dan rentang H-L yang wajar."""
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    close = start + np.arange(n) * step
    high = close + 0.5
    low = close - 0.5
    open_ = close - step / 2
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close}, index=idx)


def make_flat_bars(n: int, price: float = 2000.0, freq="15min") -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    close = np.full(n, price)
    return pd.DataFrame(
        {"open": close, "high": close + 0.05, "low": close - 0.05, "close": close}, index=idx
    )


def test_ema_converges_toward_price_in_flat_market():
    s = pd.Series([2000.0] * 60)
    e = ema(s, 20)
    assert e.iloc[-1] == pytest.approx(2000.0, abs=1e-6)


def test_atr_is_positive_for_moving_market():
    df = make_trend_bars(60)
    a = atr(df, 14)
    assert (a.dropna() > 0).all()


def test_atr_is_zero_for_perfectly_flat_market():
    idx = pd.date_range("2026-01-01", periods=30, freq="15min", tz="UTC")
    close = pd.Series([2000.0] * 30, index=idx)
    df = pd.DataFrame({"open": close, "high": close, "low": close, "close": close}, index=idx)
    a = atr(df, 14)
    assert a.iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_adx_is_high_for_strong_clean_trend():
    df = make_trend_bars(100, step=2.0)
    a = adx(df, 14)
    assert a.iloc[-1] > 20


def test_adx_is_low_for_flat_choppy_market():
    idx = pd.date_range("2026-01-01", periods=100, freq="15min", tz="UTC")
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 0.3, size=100)
    close = 2000.0 + noise.cumsum() * 0.01  # gerak sangat kecil, tanpa arah
    high = close + 0.4
    low = close - 0.4
    df = pd.DataFrame({"open": close, "high": high, "low": low, "close": close}, index=idx)
    a = adx(df, 14)
    assert a.iloc[-1] < 30


def test_compute_features_rejects_missing_columns():
    df = pd.DataFrame({"close": [1, 2, 3]})
    with pytest.raises(ValueError, match="kekurangan kolom"):
        compute_features(df, TechnicalConfig())


def test_compute_features_rejects_non_datetime_index():
    df = pd.DataFrame({"open": [1], "high": [1], "low": [1], "close": [1]})
    with pytest.raises(ValueError, match="DatetimeIndex"):
        compute_features(df, TechnicalConfig())


# ── build_technical_view ─────────────────────────────────────────────────────

def test_long_signal_when_uptrend_confirmed_by_htf():
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(120, step=1.5)
    h4 = make_trend_bars(30, step=6.0)  # tren H4 naik juga

    view = build_technical_view(m15, h4, cfg)
    assert view.direction == LONG
    assert 0.0 <= view.strength <= 1.0
    assert view.components["blocked_by"] is None


def test_flat_when_adx_below_minimum():
    # 150 melebihi nilai maksimum ADX yang mungkin (100) -> selalu memblokir,
    # terlepas dari seberapa bersih tren datanya.
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=150.0)
    m15 = make_trend_bars(120, step=1.5)
    h4 = make_trend_bars(30, step=6.0)

    view = build_technical_view(m15, h4, cfg)
    assert view.direction == FLAT
    assert view.components["blocked_by"] == "adx"
    assert view.strength == 0.0


def test_flat_when_m15_trend_disagrees_with_htf():
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(120, step=1.5)          # M15 naik
    h4 = make_trend_bars(30, step=-6.0, start=3000.0)  # H4 turun

    view = build_technical_view(m15, h4, cfg)
    assert view.direction == FLAT
    assert view.components["blocked_by"] == "htf"


def test_short_signal_when_downtrend_confirmed():
    cfg = TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10, adx_period=14, adx_min=15.0)
    m15 = make_trend_bars(120, step=-1.5, start=3000.0)
    h4 = make_trend_bars(30, step=-6.0, start=3000.0)

    view = build_technical_view(m15, h4, cfg)
    assert view.direction == SHORT


def test_raises_when_not_enough_bars():
    cfg = TechnicalConfig(ema_slow=50, adx_period=14, atr_period=14)
    m15 = make_trend_bars(10)
    h4 = make_trend_bars(30)
    with pytest.raises(ValueError, match="butuh minimal"):
        build_technical_view(m15, h4, cfg)
