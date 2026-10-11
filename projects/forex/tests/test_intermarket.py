"""Uji bot.news.intermarket — Komponen C (rezim dolar / DXY).

Fokus pengujian, berurut dari yang paling penting:
  1. Tidak ada look-ahead: skor rezim hanya dari bar tertutup, dan `bias_at`
     tidak pernah mengambil nilai dari masa depan.
  2. Tanda koefisien datang dari data, tidak dihardcode.
  3. Komponen yang tidak signifikan benar-benar dinonaktifkan.
  4. Efeknya terhadap confidence FundamentalView — inilah alasan komponen ini
     ditambahkan di v0.7.
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from bot.config import CONFIG, FundamentalConfig
from bot.news.intermarket import (
    IntermarketCoefficient,
    bias_at,
    estimate_intermarket_coefficient,
    intermarket_bias_series,
    regime_score,
)
from bot.news.view import build_fundamental_view

UTC = timezone.utc


def make_bars(n: int, start="2026-01-01", freq="15min", seed: int = 3) -> pd.Series:
    idx = pd.date_range(start, periods=n, freq=freq, tz="UTC")
    rng = np.random.default_rng(seed)
    close = 100.0 + np.cumsum(rng.normal(0, 0.1, size=n))
    return pd.Series(close, index=idx, name="close")


# ── Skor rezim ──────────────────────────────────────────────────────────────

def test_regime_score_uses_only_closed_bars():
    """Nilai berlabel T harus dihitung dari data sampai bar T-1, bukan bar T.

    Bukti: ubah HANYA close bar terakhir. Skor pada indeks terakhir tidak boleh
    berubah, karena bar itu belum tertutup saat keputusan pada T dibuat.
    """
    cfg = FundamentalConfig(intermarket_window_bars=20)
    close = make_bars(60)

    before = regime_score(close, cfg)

    tampered = close.copy()
    tampered.iloc[-1] = tampered.iloc[-1] + 50.0
    after = regime_score(tampered, cfg)

    assert after.iloc[-1] == pytest.approx(before.iloc[-1], rel=1e-12)
    # Perubahan itu baru boleh terasa bila deretnya diperpanjang satu bar lagi.
    assert np.isfinite(before.iloc[-1])


def test_regime_score_is_bounded_and_warms_up():
    cfg = FundamentalConfig(intermarket_window_bars=20, z_clip=3.0)
    close = make_bars(100)

    score = regime_score(close, cfg)

    # window bar pertama + 1 bar geseran belum punya nilai.
    assert score.iloc[:20].isna().all()
    valid = score.dropna()
    assert len(valid) > 0
    assert valid.between(-1.0, 1.0).all()


def test_regime_score_extreme_move_saturates_at_one():
    cfg = FundamentalConfig(intermarket_window_bars=10, z_clip=3.0)
    idx = pd.date_range("2026-01-01", periods=30, freq="15min", tz="UTC")
    close = pd.Series(100.0, index=idx)
    close.iloc[:] = 100.0 + np.arange(30) * 0.001  # nyaris datar
    close.iloc[-2] = 500.0  # lonjakan ekstrem pada bar kedua dari akhir

    score = regime_score(close, cfg)

    # Nilai pada bar terakhir mencerminkan lonjakan di bar sebelumnya, dan
    # dipangkas ke +1 — satu bar gila tidak boleh mendominasi skala.
    assert score.iloc[-1] == pytest.approx(1.0)


def test_regime_score_rejects_non_datetime_index():
    cfg = FundamentalConfig()
    with pytest.raises(ValueError):
        regime_score(pd.Series([1.0, 2.0, 3.0]), cfg)


# ── Estimasi koefisien ──────────────────────────────────────────────────────

def _synthetic_pair(sign: float, n: int = 4000, seed: int = 11, rho: float = 0.98):
    """Bangun pasangan (regime, gold_close) dengan hubungan yang ditanam sengaja.

    Rezim dibuat AR(1) dengan persistensi tinggi, meniru sifat skor rolling
    z-score yang memang bergerak lambat. Ini penting: rezim yang iid per bar
    tidak akan pernah terdeteksi pada horizon 16 bar, karena nilai di bar t
    hanya menjelaskan seperenambelas dari pergerakannya.

    Emas bergerak `sign * regime` per bar plus derau. Hanya dipakai untuk
    membuktikan estimator menemukan tanda yang benar — bukan klaim pasar.
    """
    idx = pd.date_range("2026-01-01", periods=n, freq="15min", tz="UTC")
    rng = np.random.default_rng(seed)

    raw = np.zeros(n)
    shocks = rng.normal(0, 1, size=n)
    for i in range(1, n):
        raw[i] = rho * raw[i - 1] + 0.2 * shocks[i]

    regime = pd.Series(np.tanh(raw), index=idx, name="regime")
    drift = sign * regime.to_numpy() * 2e-4
    noise = rng.normal(0, 2e-4, size=n)
    gold = pd.Series(2000.0 * np.exp(np.cumsum(drift + noise)), index=idx, name="close")
    return regime, gold


def test_coefficient_sign_comes_from_data_positive():
    cfg = FundamentalConfig(intermarket_min_tstat=2.0)
    regime, gold = _synthetic_pair(sign=+1.0)

    coef = estimate_intermarket_coefficient(regime, gold, cfg, horizon_bars=16)

    assert coef is not None
    assert coef.significant
    assert coef.sign == pytest.approx(1.0)


def test_coefficient_sign_comes_from_data_negative():
    """Tanda TIDAK dihardcode: data yang berlawanan menghasilkan tanda berlawanan."""
    cfg = FundamentalConfig(intermarket_min_tstat=2.0)
    regime, gold = _synthetic_pair(sign=-1.0)

    coef = estimate_intermarket_coefficient(regime, gold, cfg, horizon_bars=16)

    assert coef is not None
    assert coef.significant
    assert coef.sign == pytest.approx(-1.0)


def test_coefficient_samples_are_non_overlapping():
    """Jumlah observasi harus ≈ n_bar / horizon, bukan n_bar.

    Sampel bertumpang tindih menggelembungkan t-stat; ini yang menjaganya.
    """
    cfg = FundamentalConfig()
    regime, gold = _synthetic_pair(sign=+1.0, n=1600)

    coef = estimate_intermarket_coefficient(regime, gold, cfg, horizon_bars=16)

    assert coef is not None
    assert coef.n <= 1600 // 16 + 1


def test_coefficient_returns_none_when_too_few_observations():
    cfg = FundamentalConfig()
    regime, gold = _synthetic_pair(sign=+1.0, n=200)

    coef = estimate_intermarket_coefficient(
        regime, gold, cfg, horizon_bars=16, min_observations=100
    )

    assert coef is None


def test_coefficient_on_unrelated_persistent_regime_is_not_significant():
    """Tanpa hubungan sungguhan, komponen ini harus gugur sendiri.

    Rezimnya sengaja dibuat persisten (AR(1)) supaya ujinya berarti: regresor
    yang bergerak lambat terhadap harga acak adalah resep klasik regresi palsu.
    Yang menahannya di sini adalah sampel tidak bertumpang tindih.
    """
    cfg = FundamentalConfig(intermarket_min_tstat=2.0)
    regime, _ = _synthetic_pair(sign=+1.0, n=4000, seed=99)

    idx = regime.index
    rng = np.random.default_rng(123)
    gold = pd.Series(
        2000.0 * np.exp(np.cumsum(rng.normal(0, 2e-4, size=len(idx)))), index=idx
    )

    coef = estimate_intermarket_coefficient(regime, gold, cfg, horizon_bars=16)

    assert coef is not None
    assert not coef.significant


# ── Deret bias ──────────────────────────────────────────────────────────────

def test_bias_series_is_all_nan_when_coefficient_insignificant():
    cfg = FundamentalConfig(intermarket_window_bars=20)
    regime = regime_score(make_bars(200), cfg)
    weak = IntermarketCoefficient(beta=0.001, tstat=0.4, n=100, r_squared=0.0, min_tstat=2.0)

    series = intermarket_bias_series(regime, weak)

    assert series.isna().all()


def test_bias_series_is_all_nan_when_coefficient_missing():
    cfg = FundamentalConfig(intermarket_window_bars=20)
    regime = regime_score(make_bars(200), cfg)

    assert intermarket_bias_series(regime, None).isna().all()


def test_bias_series_flips_with_coefficient_sign():
    cfg = FundamentalConfig(intermarket_window_bars=20)
    regime = regime_score(make_bars(200), cfg)
    pos = IntermarketCoefficient(beta=0.01, tstat=3.0, n=100, r_squared=0.1, min_tstat=2.0)
    neg = IntermarketCoefficient(beta=-0.01, tstat=-3.0, n=100, r_squared=0.1, min_tstat=2.0)

    up = intermarket_bias_series(regime, pos).dropna()
    down = intermarket_bias_series(regime, neg).dropna()

    assert np.allclose(up.to_numpy(), -down.to_numpy())


# ── Pencarian nilai per bar ─────────────────────────────────────────────────

def test_bias_at_never_looks_into_the_future():
    idx = pd.date_range("2026-01-01", periods=5, freq="15min", tz="UTC")
    series = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5], index=idx)

    # Tepat di stempel bar ke-3 → nilai bar ke-3, bukan ke-4.
    assert bias_at(series, idx[2]) == pytest.approx(0.3)
    # Satu detik sebelum bar ke-3 → masih nilai bar ke-2.
    assert bias_at(series, idx[2] - pd.Timedelta(seconds=1)) == pytest.approx(0.2)


def test_bias_at_returns_none_before_series_starts():
    idx = pd.date_range("2026-01-01", periods=3, freq="15min", tz="UTC")
    series = pd.Series([0.1, 0.2, 0.3], index=idx)

    assert bias_at(series, idx[0] - pd.Timedelta(hours=1)) is None


def test_bias_at_returns_none_for_nan_warmup_values():
    idx = pd.date_range("2026-01-01", periods=4, freq="15min", tz="UTC")
    series = pd.Series([np.nan, np.nan, 0.3, 0.4], index=idx)

    assert bias_at(series, idx[1]) is None
    assert bias_at(series, idx[2]) == pytest.approx(0.3)


def test_bias_at_accepts_naive_timestamp_as_utc():
    idx = pd.date_range("2026-01-01", periods=3, freq="15min", tz="UTC")
    series = pd.Series([0.1, 0.2, 0.3], index=idx)

    assert bias_at(series, datetime(2026, 1, 1, 0, 30)) == pytest.approx(0.3)


def test_bias_at_handles_empty_series():
    assert bias_at(pd.Series(dtype=float), datetime(2026, 1, 1, tzinfo=UTC)) is None


# ── Dampak ke FundamentalView: alasan komponen ini ada ──────────────────────

def test_intermarket_alone_clears_min_fund_confidence():
    """Inti revisi v0.7.

    Sebelumnya bobot ketersediaan intermarket dihardcode 0,2 dan masih dikalikan
    penalti freshness 0,6 → confidence 0,12, di bawah min_fund_confidence 0,25,
    sehingga Komponen C tidak pernah bisa berdiri sendiri. Setelah bobotnya
    dibagi rata dan penalti ganda dihapus, komponen ini bermakna.
    """
    view = build_fundamental_view(
        as_of=datetime(2026, 6, 1, tzinfo=UTC),
        calendar=pd.DataFrame(),
        betas={},
        cfg=CONFIG.fundamental,
        intermarket_bias=0.8,
    )

    assert view.confidence > CONFIG.decision.min_fund_confidence
    assert view.bias > 0.0


def test_no_component_at_all_still_yields_zero_confidence():
    view = build_fundamental_view(
        as_of=datetime(2026, 6, 1, tzinfo=UTC),
        calendar=pd.DataFrame(),
        betas={},
        cfg=CONFIG.fundamental,
        intermarket_bias=None,
    )

    assert view.confidence == 0.0
    assert view.bias == 0.0


def test_intermarket_raises_confidence_versus_none():
    args = dict(
        as_of=datetime(2026, 6, 1, tzinfo=UTC),
        calendar=pd.DataFrame(),
        betas={},
        cfg=CONFIG.fundamental,
    )
    without = build_fundamental_view(**args, intermarket_bias=None)
    with_c = build_fundamental_view(**args, intermarket_bias=-0.5)

    assert with_c.confidence > without.confidence
    assert with_c.bias < 0.0  # arah bias mengikuti tanda komponen C
