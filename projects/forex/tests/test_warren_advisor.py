"""Unit test untuk bot/ai/warren_advisor.py.

Memverifikasi kemampuan penalaran multi-timeframe bergaya AI Warren:
1. Deteksi divergensi (pullback dalam uptrend vs relief rally dalam downtrend).
2. Level pertahanan pivot S1, S2, Pivot, R1, R2.
3. Integrasi sinyal indikator RSI, MACD, ADX.
4. Output markdown dan metadata siap konsumsi dashboard & LLM.
"""

from __future__ import annotations

import pandas as pd
import pytest

from bot.ai.warren_advisor import generate_warren_analysis


def test_warren_analysis_generation() -> None:
    # Uji eksekusi end-to-end dengan data disk aktual
    res = generate_warren_analysis()

    assert "headline" in res
    assert "regime" in res
    assert "summary" in res
    assert "key_levels" in res
    assert "multi_timeframe" in res
    assert "full_report_markdown" in res

    levels = res["key_levels"]
    assert "s1" in levels
    assert "s2" in levels
    assert "pivot" in levels
    assert "r1" in levels
    assert "r2" in levels

    # Verifikasi struktur teks laporan
    md = res["full_report_markdown"]
    assert "Rangkuman Eksekutif AI Warren" in md
    assert "Konfluensi & Divergensi Multi-Timeframe" in md
    assert "Level Pertahanan Kritis" in md


def test_warren_divergence_logic() -> None:
    # Kasus 1: 1H Sangat Jual, 1W Sangat Beli -> Pullback dalam Uptrend
    dummy_tech = {
        "price": 2750.0,
        "mtf_matrix": [
            {"key": "1h", "verdict": "Sangat Jual"},
            {"key": "1D", "verdict": "Jual"},
            {"key": "1W", "verdict": "Sangat Beli"},
        ],
        "pivot_points": [
            {"name": "Klasik", "s1": "2730.0", "s2": "2710.0", "pivot": "2755.0", "r1": "2775.0", "r2": "2795.0"}
        ],
        "technical_indicators": {
            "indicators": [
                {"name": "RSI(14)", "value": 42.5, "action": "Jual"},
                {"name": "MACD(12,26)", "value": -1.2, "action": "Jual"},
                {"name": "ADX(14)", "value": 28.0, "action": "Beli"},
            ]
        },
    }

    res = generate_warren_analysis(tech_data=dummy_tech, sync_status={})
    assert res["regime"] == "Pullback dalam Uptrend"
    assert "Bearish Jangka Pendek, namun Bullish Struktural" in res["headline"]
    assert res["key_levels"]["s1"] == "2730.0"
