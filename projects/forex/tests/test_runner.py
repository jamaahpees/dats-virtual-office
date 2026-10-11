"""Uji backtest.runner -- perangkai empat skenario di atas data sintetis kecil.

Fokus: mekanisme perangkaian benar (tiap mode berjalan tanpa error, kontrak
data terjaga), BUKAN klaim performa strategi -- itu memerlukan data nyata
(BUKU_PUTIH.md Fase 0).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.config import Config, TechnicalConfig
from bot.news.event_study import EventBeta
from bot.risk import SymbolSpec
from backtest.engine import CostModel
from backtest.runner import comparison_table, run_all_scenarios


def trending_bars(
    n: int, step: float = 1.2, start: float = 2000.0, freq: str = "15min",
    start_date: str = "2026-01-01",
) -> pd.DataFrame:
    idx = pd.date_range(start_date, periods=n, freq=freq, tz="UTC")
    close = start + np.arange(n) * step
    return pd.DataFrame(
        {"open": close - step / 2, "high": close + 1.0, "low": close - 1.0, "close": close},
        index=idx,
    )


def spec_no_stops() -> SymbolSpec:
    return SymbolSpec(
        name="XAUUSD", digits=2, point=0.01, volume_min=0.01, volume_step=0.01,
        volume_max=50.0, trade_tick_value=1.0, trade_tick_size=0.01, trade_stops_level=0,
    )


WARMUP_BARS = 45  # build_technical_view butuh >= max(ema_slow, adx_period*3, atr_period*3) = 42


@pytest.fixture
def small_dataset():
    n = 200
    m15 = trending_bars(n, step=1.0, start_date="2026-01-01")
    # H4 dimulai jauh SEBELUM m15 -- di data nyata, histori H4 sudah terkumpul
    # lama sebelum bot mulai jalan. Tanpa ini, awal backtest tidak akan punya
    # cukup bar H4 (htf_ema=10) meski m15 sudah lolos warmup-nya sendiri.
    h4 = trending_bars(100, step=4.0, freq="4h", start_date="2025-12-20", start=1900.0)

    calendar = pd.DataFrame(
        {
            "released_at": pd.date_range("2026-01-01", periods=8, freq="4D", tz="UTC"),
            "event_id": "TEST_EVENT",
            "event_name": "Test Macro Event",
            "z": np.linspace(-2.0, 2.0, 8),
        }
    )
    betas = {"TEST_EVENT": EventBeta(event_id="TEST_EVENT", event_name="Test Macro Event",
                                      beta=0.001, tstat=3.0, n=8, r_squared=0.3)}

    cfg = Config(technical=TechnicalConfig(ema_fast=5, ema_slow=15, htf_ema=10,
                                            adx_period=14, adx_min=10.0))
    cost = CostModel(spread_points=0.3, commission_per_lot=3.0)
    spec = spec_no_stops()
    return m15, h4, calendar, betas, cfg, cost, spec


def test_all_three_modes_run_without_error(small_dataset):
    m15, h4, calendar, betas, cfg, cost, spec = small_dataset
    results = run_all_scenarios(
        m15, h4, calendar, betas, spec, cost, cfg, warmup_bars=WARMUP_BARS,
        initial_equity=10_000.0, monte_carlo_iter=200, monte_carlo_seed=1,
    )
    assert set(results.keys()) == {"veto_only", "gate", "weighted"}
    for mode, sr in results.items():
        assert sr.mode == mode
        assert sr.result.n_bars_processed > 0
        assert 0.0 <= sr.permutation_p_value <= 1.0
        assert sr.max_drawdown_p95_pct >= 0.0


def test_comparison_table_has_expected_columns(small_dataset):
    m15, h4, calendar, betas, cfg, cost, spec = small_dataset
    results = run_all_scenarios(
        m15, h4, calendar, betas, spec, cost, cfg, warmup_bars=WARMUP_BARS,
        initial_equity=10_000.0, monte_carlo_iter=100, monte_carlo_seed=1,
    )
    table = comparison_table(results)
    for col in ("n_trades", "total_pnl", "win_rate_pct", "profit_factor",
                "max_dd_pct", "max_dd_p95_mc_pct", "sharpe", "permutation_p", "significant"):
        assert col in table.columns
    assert set(table.index) == set(results.keys())


def test_same_data_produces_deterministic_results_across_runs(small_dataset):
    """Backtest tanpa keacakan (Monte Carlo dikecualikan) harus 100% reproducible
    -- properti dasar yang wajib benar sebelum data nyata dipakai."""
    m15, h4, calendar, betas, cfg, cost, spec = small_dataset
    r1 = run_all_scenarios(m15, h4, calendar, betas, spec, cost, cfg, warmup_bars=WARMUP_BARS,
                            monte_carlo_iter=50, monte_carlo_seed=1, modes=("gate",))
    r2 = run_all_scenarios(m15, h4, calendar, betas, spec, cost, cfg, warmup_bars=WARMUP_BARS,
                            monte_carlo_iter=50, monte_carlo_seed=1, modes=("gate",))
    assert r1["gate"].summary["total_pnl"] == r2["gate"].summary["total_pnl"]
    assert r1["gate"].summary["n_trades"] == r2["gate"].summary["n_trades"]


def test_empty_calendar_still_runs_all_modes(small_dataset):
    """Tanpa event fundamental sama sekali, FundamentalView harus netral
    (confidence 0) dan seluruh mode tetap berjalan tanpa error -- ini kondisi
    normal sebelum CSV kalender nyata tersedia."""
    m15, h4, _, _, cfg, cost, spec = small_dataset
    empty_calendar = pd.DataFrame(columns=["released_at", "event_id", "event_name", "z"])
    results = run_all_scenarios(
        m15, h4, empty_calendar, {}, spec, cost, cfg, warmup_bars=WARMUP_BARS,
        monte_carlo_iter=50, monte_carlo_seed=1,
    )
    assert results["veto_only"].summary["n_trades"] == results["gate"].summary["n_trades"]
