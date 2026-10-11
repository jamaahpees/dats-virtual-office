"""Uji bot.news — surprise z-score, event study, decay, dan pencegahan look-ahead bias."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from bot.config import FundamentalConfig
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import EventBeta, estimate_betas, forward_returns
from bot.news.sentiment_feed import add_cot_index
from bot.news.view import build_fundamental_view

UTC = timezone.utc


def make_calendar(n: int, event_id: str = "CPI_YOY", start="2026-01-01") -> pd.DataFrame:
    releases = pd.date_range(start, periods=n, freq="30D", tz="UTC")
    rng = np.random.default_rng(7)
    forecast = np.full(n, 3.0)
    actual = forecast + rng.normal(0, 0.3, size=n)
    return pd.DataFrame(
        {
            "released_at": releases,
            "event_id": event_id,
            "event_name": "US CPI y/y",
            "currency": "USD",
            "impact": "high",
            "actual": actual,
            "forecast": forecast,
            "previous": forecast,
        }
    )


# ── add_surprise_z: tidak boleh memakai informasi masa depan ────────────────

def test_z_score_uses_only_prior_releases_not_current_or_future():
    cfg = FundamentalConfig(z_window=10)
    cal = make_calendar(15)

    full = add_surprise_z(cal, cfg)

    # Hitung ulang z pada baris ke-10 memakai HANYA baris 0..8 (strictly prior),
    # dan bandingkan dengan hasil fungsi.
    idx = 10
    prior = cal.iloc[:idx]["surprise"] if "surprise" in cal.columns else (
        cal.iloc[:idx]["actual"] - cal.iloc[:idx]["forecast"]
    )
    expected_std = prior.tail(10).std(ddof=1)
    expected_z = (cal.iloc[idx]["actual"] - cal.iloc[idx]["forecast"]) / expected_std

    assert full.iloc[idx]["z"] == pytest.approx(expected_z, rel=1e-9)


def test_z_score_is_nan_before_enough_history():
    cfg = FundamentalConfig(z_window=20)
    cal = make_calendar(3)  # jauh di bawah min_periods
    full = add_surprise_z(cal, cfg)
    assert full["z"].isna().all()


def test_z_score_perturbing_future_release_does_not_change_past_z():
    """Bukti langsung anti-lookahead: mengubah rilis TERAKHIR tidak boleh mengubah
    z-score rilis-rilis sebelumnya."""
    cfg = FundamentalConfig(z_window=10)
    cal = make_calendar(15)

    z_before = add_surprise_z(cal, cfg)["z"].iloc[:14].copy()

    cal_perturbed = cal.copy()
    cal_perturbed.loc[14, "actual"] += 999.0  # ledakkan rilis paling akhir

    z_after = add_surprise_z(cal_perturbed, cfg)["z"].iloc[:14]

    pd.testing.assert_series_equal(z_before, z_after, check_names=False)


# ── forward_returns: tidak pernah memakai bar sebelum rilis atau maju semu ──

def test_forward_returns_uses_backward_fill_and_positive_window():
    idx = pd.date_range("2026-01-01", periods=200, freq="15min", tz="UTC")
    prices = pd.Series(np.linspace(2000, 2010, 200), index=idx)

    releases = pd.Series([idx[50] + pd.Timedelta(minutes=7)])  # di antara dua bar
    fwd = forward_returns(releases, prices, window_min=60)

    # Harga awal harus bar pada/menit sebelum rilis (idx[50]), bukan bar sesudahnya.
    p0 = prices.iloc[50]
    p1_idx = prices.index.get_indexer([idx[50] + pd.Timedelta(minutes=7 + 60)], method="ffill")[0]
    p1 = prices.iloc[p1_idx]
    assert fwd.iloc[0] == pytest.approx((p1 - p0) / p0)


def test_forward_returns_nan_when_window_does_not_advance():
    """Rilis di ujung data historis, jendela tidak bisa maju -> NaN, bukan angka palsu."""
    idx = pd.date_range("2026-01-01", periods=10, freq="15min", tz="UTC")
    prices = pd.Series(np.linspace(2000, 2001, 10), index=idx)
    releases = pd.Series([idx[-1]])  # rilis di bar TERAKHIR, tidak ada bar sesudahnya
    fwd = forward_returns(releases, prices, window_min=60)
    assert fwd.isna().all()


# ── estimate_betas: hanya event signifikan yang dikembalikan ────────────────

def test_estimate_betas_drops_insignificant_events():
    cfg = FundamentalConfig(z_window=5, event_window_min=60, min_beta_tstat=2.0)
    idx = pd.date_range("2026-01-01", periods=2000, freq="15min", tz="UTC")
    rng = np.random.default_rng(0)
    prices = pd.Series(2000 + np.cumsum(rng.normal(0, 0.05, size=2000)), index=idx)

    cal = make_calendar(20, event_id="RANDOM_EVENT", start="2026-01-01")
    cal["released_at"] = pd.date_range("2026-01-02", periods=20, freq="2D", tz="UTC")
    cal = add_surprise_z(cal, cfg)

    betas = estimate_betas(cal, prices, cfg, min_observations=5)
    # Harga acak tak berkorelasi dengan z acak -> event ini semestinya tidak signifikan.
    assert "RANDOM_EVENT" not in betas or not betas["RANDOM_EVENT"].significant


def test_estimate_betas_finds_planted_relationship():
    """Tanamkan hubungan z -> return yang jelas, pastikan beta yang diestimasi punya
    tanda yang benar dan lolos ambang t-stat."""
    cfg = FundamentalConfig(z_window=5, event_window_min=60, min_beta_tstat=1.5)

    n_events = 40
    releases = pd.date_range("2026-01-01", periods=n_events, freq="3D", tz="UTC")
    rng = np.random.default_rng(1)
    forecast = np.full(n_events, 3.0)
    actual = forecast + rng.normal(0, 0.5, size=n_events)
    cal = pd.DataFrame(
        {
            "released_at": releases,
            "event_id": "PLANTED",
            "event_name": "Planted Event",
            "currency": "USD",
            "impact": "high",
            "actual": actual,
            "forecast": forecast,
            "previous": forecast,
        }
    )
    cal = add_surprise_z(cal, cfg)

    # Bangun harga: netral, lalu melompat SEARAH TANDA z tepat setelah tiap rilis.
    idx = pd.date_range("2026-01-01", periods=60 * 24 * (n_events + 5), freq="1min", tz="UTC")
    prices = pd.Series(2000.0, index=idx)
    valid = cal.dropna(subset=["z"])
    for _, row in valid.iterrows():
        after = row["released_at"] + pd.Timedelta(minutes=30)
        pos = prices.index.get_indexer([after], method="nearest")[0]
        bump = 5.0 * np.sign(row["z"])  # hubungan NEGATIF ditanam via sign di bawah
        prices.iloc[pos:] += -bump  # beta sejatinya harus NEGATIF

    betas = estimate_betas(cal, prices, cfg, min_observations=10)
    assert "PLANTED" in betas
    eb = betas["PLANTED"]
    assert eb.beta < 0  # tanda harus tertangkap dari data, bukan diasumsikan positif
    assert eb.significant


# ── add_cot_index ────────────────────────────────────────────────────────────

def test_cot_index_is_percentile_rank_bounded_0_1():
    idx = pd.date_range("2024-01-01", periods=104, freq="7D", tz="UTC")
    net = np.linspace(-50000, 80000, 104)
    df = pd.DataFrame(
        {
            "released_at": idx,
            "report_date": idx,
            "noncommercial_long": net + 100000,
            "noncommercial_short": 100000,
        }
    )
    # net_position biasanya dihitung load_cot(); di sini dibangun langsung karena
    # add_cot_index dites terisolasi dari pembacaan file.
    df["net_position"] = df["noncommercial_long"] - df["noncommercial_short"]
    cfg = FundamentalConfig(cot_percentile_window_years=1)
    out = add_cot_index(df, cfg)
    valid = out["cot_index"].dropna()
    assert (valid >= 0).all() and (valid <= 1).all()
    # Posisi bersih paling tinggi (baris terakhir) harus dekat persentil 1,0.
    assert out["cot_index"].iloc[-1] > 0.9


# ── build_fundamental_view: confidence & decay ───────────────────────────────

def test_fundamental_view_confidence_zero_when_no_data():
    cfg = FundamentalConfig()
    view = build_fundamental_view(
        as_of=datetime(2026, 9, 5, tzinfo=UTC),
        calendar=pd.DataFrame(columns=["released_at", "event_id", "z"]),
        betas={},
        cfg=cfg,
    )
    assert view.confidence == 0.0
    assert view.bias == 0.0


def test_fundamental_view_bias_decays_toward_zero_over_time():
    cfg = FundamentalConfig(half_life_hours=24.0, z_clip=3.0, bias_scale=1.0)
    beta = EventBeta(event_id="E1", event_name="Test", beta=1.0, tstat=5.0, n=30, r_squared=0.2)

    cal = pd.DataFrame(
        {
            "released_at": [pd.Timestamp("2026-09-01T00:00:00Z")],
            "event_id": ["E1"],
            "event_name": ["Test"],
            "z": [2.0],
        }
    )

    view_fresh = build_fundamental_view(
        as_of=datetime(2026, 9, 1, 1, tzinfo=UTC),  # 1 jam setelah rilis
        calendar=cal, betas={"E1": beta}, cfg=cfg,
    )
    view_old = build_fundamental_view(
        as_of=datetime(2026, 9, 3, 0, tzinfo=UTC),  # 2 hari (2x half-life) setelah rilis
        calendar=cal, betas={"E1": beta}, cfg=cfg,
    )

    assert abs(view_old.bias) < abs(view_fresh.bias)


def test_fundamental_view_ignores_events_not_yet_released():
    """Aturan arsitektur #5: event dengan released_at di MASA DEPAN relatif ke as_of
    tidak boleh memengaruhi bias."""
    cfg = FundamentalConfig(half_life_hours=48.0)
    beta = EventBeta(event_id="E1", event_name="Future", beta=1.0, tstat=5.0, n=30, r_squared=0.2)
    cal = pd.DataFrame(
        {
            "released_at": [pd.Timestamp("2026-09-10T00:00:00Z")],  # di MASA DEPAN
            "event_id": ["E1"],
            "event_name": ["Future"],
            "z": [3.0],
        }
    )
    view = build_fundamental_view(
        as_of=datetime(2026, 9, 5, tzinfo=UTC), calendar=cal, betas={"E1": beta}, cfg=cfg,
    )
    assert view.bias == 0.0
    assert view.confidence == 0.0


def test_low_confidence_when_calendar_stale():
    cfg = FundamentalConfig(half_life_hours=48.0, calendar_staleness_hours=24.0)
    beta = EventBeta(event_id="E1", event_name="Old", beta=1.0, tstat=5.0, n=30, r_squared=0.2)
    cal = pd.DataFrame(
        {
            "released_at": [pd.Timestamp("2026-08-01T00:00:00Z")],
            "event_id": ["E1"],
            "event_name": ["Old"],
            "z": [2.0],
        }
    )
    view = build_fundamental_view(
        as_of=datetime(2026, 9, 5, tzinfo=UTC), calendar=cal, betas={"E1": beta}, cfg=cfg,
    )
    # 35 hari jauh melewati half_life*7 (14 hari) -> event ini di luar horizon, dianggap tidak ada.
    assert view.confidence <= 0.6


# ── load_calendar: encoding latin-1 (MQL5 FILE_ANSI = Windows-1252) ─────────

def test_load_calendar_accepts_latin1_encoded_file(tmp_path):
    """MQL5 FILE_CSV | FILE_ANSI menghasilkan latin-1 (Windows-1252), BUKAN UTF-8.
    Karakter seperti em-dash (0x96) ada di nama event; load_calendar harus tetap
    bisa membacanya tanpa UnicodeDecodeError."""
    p = tmp_path / "cal.csv"
    # Tulis CSV dengan encoding latin-1 dan karakter khas Windows-1252 (0x96 = en-dash)
    content = (
        "released_at,event_id,event_name,currency,impact,actual,forecast,previous\n"
        "2026-01-10 13:30:00,12345,U.S. NFP\x96Sep,USD,high,145000,168000,\n"
        "2026-02-10 13:30:00,12345,U.S. NFP\x96Oct,USD,high,150000,140000,145000\n"
    )
    p.write_bytes(content.encode("latin-1"))

    cfg = FundamentalConfig(currencies=("USD",), impacts=("high",))
    df = load_calendar(p, cfg)

    assert len(df) == 2
    assert "NFP" in df["event_name"].iloc[0]
