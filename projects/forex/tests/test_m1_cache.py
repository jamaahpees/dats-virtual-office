"""Tes penulisan cache M1 live untuk panel MTF Heatmap.

`save_m1_cache` adalah fungsi murni (tanpa koneksi MT5) dan teruji hermetic:
  - Output punya kolom `time` string UTC (bentuk sama dengan file deposit).
  - Menolak DataFrame kosong: file TIDAK dibuat (ketiadaan file = "belum ada
    data", kosong-live tidak boleh menyamar jadi file berisi).
  - Menulis atomic (temp + rename): pembaca tidak pernah melihat file
    setengah tertulis; memangkas `max_rows` dari baris TERAKHIR (terbaru).
  - Integrasi: cache yang ditulis boleh di-resample oleh bot.quant.confluence
    sehingga TF M5/H1 hidup (bukan 'N/A').
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.quant import confluence as cf
from bot.quant.data_feed import save_m1_cache


def _m1(idx_start: str = "2024-01-01", n: int = 480) -> pd.DataFrame:
    """Bar M1 buatan, UTC, kolom OHLC + tick_volume (bentuk keluaran fetch_rates)."""
    idx = pd.date_range(idx_start, periods=n, freq="1min", tz="UTC")
    rng = np.random.default_rng(7)
    steps = rng.normal(0.0, 1.0, n).cumsum()
    close = 100.0 + steps
    open_ = np.r_[close[0], close[:-1]]
    return pd.DataFrame(
        {"open": open_, "high": close + 0.2, "low": close - 0.2,
         "close": close, "tick_volume": rng.integers(100, 400, n)},
        index=idx,
    )


def test_save_m1_cache_bentuk_dan_terbaca_ulang(tmp_path):
    """Kolom 'time' string UTC; file terbaca sebagai file deposit (idx datetime)."""
    df = _m1()
    path = tmp_path / "m1_live_cache.csv"
    save_m1_cache(df, path)

    assert path.exists()
    raw = pd.read_csv(path)
    assert list(raw.columns) == ["time", "open", "high", "low", "close", "tick_volume"]
    assert len(raw) == len(df)
    ts = pd.to_datetime(raw["time"], utc=True)
    assert ts.is_monotonic_increasing
    assert str(ts.iloc[-1].tz) in ("UTC", "UTC+00:00")
    # bar pengali dua: tidak ada duplikat
    assert ts.nunique() == len(df)


def test_save_m1_cache_menolak_kosong(tmp_path):
    """DataFrame kosong tidak boleh menulis file: ketiadaan file = 'belum ada data'."""
    path = tmp_path / "m1_live_cache.csv"
    save_m1_cache(pd.DataFrame(), path)
    assert not path.exists()


def test_save_m1_cache_atomic_dan_potong_max_rows(tmp_path):
    """temp tidak tertinggal; max_rows mempertahankan baris TERAKHIR (terbaru)."""
    df = _m1()
    path = tmp_path / "m1_live_cache.csv"
    save_m1_cache(df, path, max_rows=100)

    assert len(pd.read_csv(path)) == 100
    assert list(tmp_path.glob("*.tmp")) == []
    reloaded = pd.read_csv(path)
    assert pd.to_datetime(reloaded["time"].iloc[-1], utc=True) == df.index[-1]


def test_cache_intregrasi_menghidupkan_m5_h1(tmp_path):
    """Cache yang ditulis save_m1_cache menghidupkan M5/H1 di build_heatmap."""
    df = _m1(n=96 * 6)  # 9,6 jam M1 -> cukup untuk resample semua TF
    save_m1_cache(df, tmp_path / "m1_live_cache.csv")
    out = cf.build_heatmap(data_dir=str(tmp_path))
    for tf in cf.TIMEFRAMES:
        assert out[tf]["tren"]["label"] != "N/A"
        assert out[tf]["momentum"]["label"] != "N/A"


def test_save_m1_cache_memakai_kolom_index_saat_tidak_ada_kolom_time(tmp_path):
    """Bila DataFrame tidak punya kolom time/datetime, index dijadikan 'time'."""
    df = _m1()
    df = df.reset_index().rename(columns={"index": "datetime"})
    df = df.set_index("datetime")
    path = tmp_path / "m1_live_cache.csv"
    save_m1_cache(df, path)
    assert "time" in pd.read_csv(path, nrows=1).columns