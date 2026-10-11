"""Unit test untuk bot/quant/investing_tech_summary.py.

Memverifikasi:
1. 12 Indikator teknikal (RSI, Stoch, StochRSI, MACD, ADX, Williams %R, CCI, ATR, Highs/Lows, UO, ROC, Bull/Bear)
2. Moving averages 12 nilai (SMA & EMA 5, 10, 20, 50, 100, 200)
3. Pivot points 5 metode (Klasik, Fibonacci, Camarilla, Woodie's, DeMark's)
4. Speedometer gauge angle (-90 s.d. +90 deg) & score
5. Multi-timeframe synthesis
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.quant.investing_tech_summary import (
    build_investing_technical_analysis,
    compute_gauge_data,
    compute_moving_averages_table,
    compute_pivot_points_table,
    compute_technical_indicators_table,
)


@pytest.fixture
def synthetic_ohlc() -> pd.DataFrame:
    """DataFrame OHLC sintesis dengan tren terarah."""
    np.random.seed(42)
    n = 250
    base = 2500.0 + np.cumsum(np.random.randn(n) * 2.0)
    high = base + np.random.uniform(1.0, 5.0, size=n)
    low = base - np.random.uniform(1.0, 5.0, size=n)
    close = base + np.random.uniform(-1.0, 1.0, size=n)
    open_p = base + np.random.uniform(-1.0, 1.0, size=n)

    dates = pd.date_range("2026-01-01", periods=n, freq="15min")
    return pd.DataFrame({
        "open": open_p,
        "high": high,
        "low": low,
        "close": close,
    }, index=dates)


def test_compute_technical_indicators_table(synthetic_ohlc: pd.DataFrame) -> None:
    res = compute_technical_indicators_table(synthetic_ohlc)
    assert "indicators" in res
    assert "summary" in res

    inds = res["indicators"]
    assert len(inds) == 12

    names = [x["name"] for x in inds]
    expected_names = [
        "RSI(14)", "STOCH(9,6)", "STOCHRSI(14)", "MACD(12,26)",
        "ADX(14)", "Williams %R", "CCI(14)", "ATR(14)",
        "Highs/Lows(14)", "Ultimate Oscillator", "ROC", "Bull/Bear Power(13)",
    ]
    assert names == expected_names

    for item in inds:
        assert isinstance(item["value"], (int, float))
        assert item["action"] in (
            "Beli", "Jual", "Netral", "Beli Berlebih", "Jual Berlebih",
            "Volatilitas Tinggi", "Volatilitas Kurang", "Volatilitas Normal",
        )

    summary = res["summary"]
    assert summary["verdict"] in ("Sangat Beli", "Beli", "Netral", "Jual", "Sangat Jual")
    assert summary["buy"] + summary["sell"] + summary["neutral"] == 12


def test_compute_moving_averages_table(synthetic_ohlc: pd.DataFrame) -> None:
    res = compute_moving_averages_table(synthetic_ohlc)
    assert "rows" in res
    assert "summary" in res

    rows = res["rows"]
    assert len(rows) == 6
    periods = [x["period"] for x in rows]
    assert periods == ["MA5", "MA10", "MA20", "MA50", "MA100", "MA200"]

    for r in rows:
        assert r["sma"] != "-"
        assert r["ema"] != "-"
        assert r["sma_action"] in ("Beli", "Jual", "Netral")
        assert r["ema_action"] in ("Beli", "Jual", "Netral")

    summary = res["summary"]
    assert summary["total"] == 12
    assert summary["verdict"] in ("Sangat Beli", "Beli", "Netral", "Jual", "Sangat Jual")


def test_compute_pivot_points_table(synthetic_ohlc: pd.DataFrame) -> None:
    rows = compute_pivot_points_table(synthetic_ohlc)
    assert len(rows) == 5

    names = [r["name"] for r in rows]
    assert names == ["Klasik", "Fibonacci", "Camarilla", "Woodie's", "DeMark's"]

    for r in rows:
        assert r["pivot"] != "-"
        assert r["s1"] != "-"
        assert r["r1"] != "-"
        if r["name"] == "DeMark's":
            assert r["s3"] == "-"
            assert r["s2"] == "-"
            assert r["r2"] == "-"
            assert r["r3"] == "-"
        else:
            assert r["s2"] != "-"
            assert r["r2"] != "-"


def test_compute_gauge_data() -> None:
    ti_sum = {"verdict": "Sangat Jual", "buy": 0, "sell": 9, "neutral": 3}
    ma_sum = {"verdict": "Sangat Jual", "buy": 0, "sell": 12, "total": 12}

    g = compute_gauge_data(ti_sum, ma_sum)
    assert g["overall"]["verdict"] == "Sangat Jual"
    assert g["overall"]["angle"] < -50
    assert g["technical_indicators"]["verdict"] == "Sangat Jual"
    assert g["technical_indicators"]["angle"] == -72
    assert g["moving_averages"]["verdict"] == "Sangat Jual"
    assert g["moving_averages"]["angle"] == -72


def test_build_investing_technical_analysis(synthetic_ohlc: pd.DataFrame) -> None:
    ohlc_dict = {
        "1m": synthetic_ohlc,
        "5m": synthetic_ohlc,
        "15m": synthetic_ohlc,
        "30m": synthetic_ohlc,
        "1h": synthetic_ohlc,
        "5h": synthetic_ohlc,
        "1D": synthetic_ohlc,
        "1W": synthetic_ohlc,
        "1M": synthetic_ohlc,
    }
    analysis = build_investing_technical_analysis(ohlc_dict, active_tf="1h")
    assert analysis["active_tf"] == "1h"
    assert analysis["price"] > 0
    assert len(analysis["mtf_matrix"]) == 9
    assert len(analysis["technical_indicators"]["indicators"]) == 12
    assert len(analysis["moving_averages"]["rows"]) == 6
    assert len(analysis["pivot_points"]) == 5
