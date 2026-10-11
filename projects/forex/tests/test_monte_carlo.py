"""Uji backtest.monte_carlo — resampling drawdown & permutation test."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest.monte_carlo import (
    bootstrap_percentile,
    daily_loss_pct_series,
    permutation_test_total_pnl,
    resample_drawdown_pct,
)


# ── resample_drawdown_pct ────────────────────────────────────────────────────

def test_resample_drawdown_returns_n_iter_values_in_valid_range():
    pnls = [100, -50, 80, -120, 60, -30, 90, -40]
    result = resample_drawdown_pct(pnls, initial_equity=1000.0, n_iter=500, seed=1)
    assert len(result) == 500
    assert np.all(result >= 0.0)
    assert np.all(result <= 100.0)


def test_resample_drawdown_is_deterministic_with_same_seed():
    pnls = [50, -30, 70, -90, 20]
    r1 = resample_drawdown_pct(pnls, 1000.0, n_iter=200, seed=42)
    r2 = resample_drawdown_pct(pnls, 1000.0, n_iter=200, seed=42)
    np.testing.assert_array_equal(r1, r2)


def test_resample_drawdown_empty_trades_is_zero():
    result = resample_drawdown_pct([], initial_equity=1000.0, n_iter=100)
    assert np.all(result == 0.0)


def test_resample_drawdown_worst_ordering_puts_all_losses_first():
    """Sanity check manual: menaruh semua kerugian di depan harus menghasilkan
    drawdown maksimum yang sama besarnya dengan total kerugian / puncak awal."""
    pnls = np.array([-100.0, -100.0, -100.0, 300.0, 300.0])
    worst_order = np.array([-100.0, -100.0, -100.0, 300.0, 300.0])  # losses first
    equity_path = 1000.0 + np.concatenate(([0.0], np.cumsum(worst_order)))
    running_max = np.maximum.accumulate(equity_path)
    expected_dd = float(np.max((running_max - equity_path) / running_max) * 100.0)

    # 300 iterasi cukup untuk hampir pasti menyertakan urutan ini di antara 5! = 120 permutasi.
    result = resample_drawdown_pct(pnls, initial_equity=1000.0, n_iter=2000, seed=7)
    assert result.max() == pytest.approx(expected_dd, abs=1e-6)


def test_resample_drawdown_rejects_nonpositive_initial_equity():
    with pytest.raises(ValueError):
        resample_drawdown_pct([1, 2, 3], initial_equity=0.0, n_iter=10)


# ── permutation_test_total_pnl ───────────────────────────────────────────────

def test_permutation_test_significant_for_all_wins():
    """Semua trade untung -> mustahil dijelaskan kebetulan (sign-flip acak) -> p sangat kecil."""
    pnls = [50.0] * 30  # 30 kemenangan identik, tidak ada kerugian sama sekali
    result = permutation_test_total_pnl(pnls, n_iter=5000, seed=3)
    assert result.significant
    assert result.p_value < 0.01


def test_permutation_test_not_significant_for_symmetric_noise():
    """Trade acak simetris di sekitar nol -> total mendekati apa yang dihasilkan
    null hypothesis -> p seharusnya TIDAK signifikan."""
    rng = np.random.default_rng(11)
    pnls = rng.normal(loc=0.0, scale=100.0, size=200)
    # Paksa total persis nol agar uji tidak bergantung pada kebetulan sampling satu kali.
    pnls = pnls - pnls.mean()

    result = permutation_test_total_pnl(pnls, n_iter=5000, seed=4)
    assert result.p_value > 0.30  # jauh di atas ambang signifikansi 0,05


def test_permutation_test_p_value_never_zero():
    """Formula (1 + hits) / (1 + n) tidak pernah menghasilkan p = 0 — hasil asli
    sendiri ikut terhitung sebagai satu kemungkinan yang teramati."""
    pnls = [1000.0] * 10
    result = permutation_test_total_pnl(pnls, n_iter=1000, seed=5)
    assert result.p_value > 0.0
    assert result.p_value >= 1.0 / 1001.0


def test_permutation_test_empty_trades():
    result = permutation_test_total_pnl([], n_iter=100)
    assert result.observed_total_pnl == 0.0
    assert result.p_value == 1.0


def test_permutation_test_null_distribution_has_correct_length():
    result = permutation_test_total_pnl([10, -5, 20], n_iter=333, seed=1)
    assert len(result.null_distribution) == 333


# ── daily_loss_pct_series ────────────────────────────────────────────────────

def _equity(pairs: list[tuple[str, float]]) -> pd.Series:
    idx, vals = zip(*pairs)
    return pd.Series(vals, index=pd.DatetimeIndex(idx), name="equity")


def test_daily_loss_diukur_dari_titik_terburuk_bukan_penutup_hari():
    """Hari yang turun lalu pulih tetap menyentuh limit — itu yang diukur."""
    eq = _equity([
        ("2026-01-01 23:00", 1000.0),   # penutup hari sebelumnya = ekuitas awal
        ("2026-01-02 08:00", 970.0),    # -3% : titik terburuk
        ("2026-01-02 20:00", 1010.0),   # pulih, penutup justru untung
    ])
    loss = daily_loss_pct_series(eq)
    assert loss.loc[pd.Timestamp("2026-01-02")] == pytest.approx(3.0)


def test_daily_loss_memakai_penutup_hari_sebelumnya_sebagai_awal_hari():
    """Sama seperti RiskState.rolled_to yang mengunci equity_at_day_start saat roll."""
    eq = _equity([
        ("2026-01-01 20:00", 1200.0),
        ("2026-01-02 08:00", 1080.0),   # -10% terhadap 1200, bukan terhadap 1080
    ])
    loss = daily_loss_pct_series(eq)
    assert loss.loc[pd.Timestamp("2026-01-02")] == pytest.approx(10.0)


def test_daily_loss_membuang_hari_datar():
    """Akhir pekan/hari tanpa trade tertutup tidak boleh mengisi distribusi dengan nol."""
    eq = _equity([
        ("2026-01-01 20:00", 1000.0),
        ("2026-01-02 08:00", 1000.0),   # datar
        ("2026-01-02 20:00", 1000.0),
        ("2026-01-03 08:00", 950.0),    # aktif
    ])
    loss = daily_loss_pct_series(eq)
    assert list(loss.index) == [pd.Timestamp("2026-01-03")]

    semua = daily_loss_pct_series(eq, active_only=False)
    assert len(semua) == 3


def test_daily_loss_tidak_pernah_negatif():
    eq = _equity([
        ("2026-01-01 20:00", 1000.0),
        ("2026-01-02 08:00", 1050.0),   # hari yang hanya untung -> kerugian 0, bukan -5
    ])
    loss = daily_loss_pct_series(eq)
    assert (loss >= 0.0).all()


def test_daily_loss_seri_kosong():
    assert len(daily_loss_pct_series(pd.Series(dtype=float))) == 0


# ── bootstrap_percentile ─────────────────────────────────────────────────────

def test_bootstrap_percentile_mengurung_estimasi_titik():
    sample = np.concatenate([np.linspace(0.0, 1.0, 99), [5.0]])
    titik, lo, hi = bootstrap_percentile(sample, 95.0, n_iter=500, seed=7)
    assert lo <= titik <= hi
    assert titik == pytest.approx(float(np.percentile(sample, 95.0)))


def test_bootstrap_percentile_deterministik_dengan_seed_sama():
    sample = np.array([1.0, 2.0, 3.0, 10.0, 4.0])
    assert bootstrap_percentile(sample, 90.0, n_iter=200, seed=3) == bootstrap_percentile(
        sample, 90.0, n_iter=200, seed=3
    )


def test_bootstrap_percentile_sampel_satu_dan_kosong():
    assert bootstrap_percentile([2.0], 95.0, n_iter=10, seed=1) == (2.0, 2.0, 2.0)
    assert bootstrap_percentile([], 95.0, n_iter=10, seed=1) == (0.0, 0.0, 0.0)
