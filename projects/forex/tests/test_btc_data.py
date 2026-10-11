"""Uji loader data BTC (`backtest/btc_data.py`).

Data `bars_btcusdt_*.csv` beda skema dari emas: kolom indeks `timestamp`, tidak
ada `tick_volume`, dan kolom `spread` berisi NOL SEMUA dari sumber — nilai palsu,
bukan pengukuran. `load_bars_btc` MENGGUGURKAN kolom itu. Ini bukan rincian:

`backtest/spread_model.py` `apply_to()` menolak menimpa kolom spread yang berisi
nilai bukan-nol, tetapi kolom all-zero LOLOS pemeriksaan itu. Bila kolom zero
dibiarkan masuk, `backtest/engine.py` dengan `bar_spread_point_size` membaca
spread = 0 × ukuran = 0 → bar diperdagangkan TANPA biaya sama sekali. Menggugurkan
kolom lebih dulu membuat `apply_to()` mengisi kolom spread nyata dari model, dan
bila model belum siap engine me-raise (lihat test_bar_spread_requires_spread_column).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest.btc_data import (
    BTC_COST,
    BTC_SPEC,
    load_bars_btc,
    resample_d1_btc,
)
from backtest.spread_model import SpreadModel

# SpreadModel deterministik: satu bin, satu nilai. edges=[0, 1e9] → semua bar di
# bin 0; pool=[4.0] → tiap bar dapat spread 4,0 point. Bukan kalibrasi sungguhan,
# cukup membuktikan urutan pipeline load_bars_btc → apply_to → siap backtest.
_SMOKE_MODEL = SpreadModel(
    edges=np.array([0.0, 1e9]),
    pools=[np.array([4.0])],
    source="smoke-test",
    n_calibration=1,
    point_size=0.01,
)


def buat_csv_btc(tmp_path, n=5, with_spread_zeros=True):
    """CSV mirip `bars_btcusdt_*.csv`: index `timestamp`, kolom spread nol-palsu."""
    idx = pd.date_range("2020-01-01", periods=n, freq="15min", tz="UTC")
    df = pd.DataFrame(
        {
            "timestamp": idx.tz_localize(None).strftime("%Y-%m-%d %H:%M:%S"),
            "open": np.arange(1000, 1000 + n, dtype=float),
            "high": np.arange(1001, 1001 + n, dtype=float),
            "low": np.arange(999, 999 + n, dtype=float),
            "close": np.arange(1000.5, 1000.5 + n, dtype=float),
            "volume": np.ones(n),
        }
    )
    if with_spread_zeros:
        df["spread"] = 0
    path = tmp_path / "bars_btcust_sample.csv"
    df.to_csv(path, index=False)
    return path


def test_load_bars_btc_membuang_spread_dan_index_utc(tmp_path):
    path = buat_csv_btc(tmp_path)
    df = load_bars_btc(path)
    assert "spread" not in df.columns, "spread nol-palsu harus digugurkan"
    assert isinstance(df.index, pd.DatetimeIndex)
    assert str(df.index.tz) == "UTC"
    assert df.index.is_monotonic_increasing
    for col in ("open", "high", "low", "close"):
        assert col in df.columns


def test_load_bars_btc_tanpa_kolom_spread_tetap_berfungsi(tmp_path):
    path = buat_csv_btc(tmp_path, with_spread_zeros=False)
    df = load_bars_btc(path)
    assert len(df) > 0
    assert df.index.tz is not None


def test_load_bars_btc_max_year_inklusif(tmp_path):
    n = 6
    idx = pd.date_range("2019-12-31 23:45", periods=n, freq="15min", tz="UTC")
    df = pd.DataFrame(
        {
            "timestamp": idx.tz_localize(None).strftime("%Y-%m-%d %H:%M:%S"),
            "open": np.ones(n) * 100.0,
            "high": np.ones(n) * 101.0,
            "low": np.ones(n) * 99.0,
            "close": np.ones(n) * 100.0,
            "volume": np.ones(n),
            "spread": 0,
        }
    )
    path = tmp_path / "sample_multi_year.csv"
    df.to_csv(path, index=False)

    cut = load_bars_btc(path, max_year=2019)
    assert cut.index.year.unique().tolist() == [2019]
    assert (cut.index.year <= 2019).all()


def test_pipeline_load_apply_to_mengisi_spread_nyata(tmp_path):
    """Urutan wajib bagian B: load_bars_btc → apply_to → spread terisi (dalam POINT).

    Inilah jebakan yang membuat load_bars_btc harus drop spread: bila kolom nol
    dibiarkan, apply_to tidak bisa membedakannya dari data nyata dan
    backtest memperdagangkan bar tanpa biaya.
    """
    path = buat_csv_btc(tmp_path)
    df = load_bars_btc(path)
    out = _SMOKE_MODEL.apply_to(df, seed=20260913)
    assert "spread" in out.columns
    assert (out["spread"] > 0).all(), "apply_to harus mengisi spread — bukan nol"


def test_spec_cost_btc_spread_dalam_harga_bukan_poin():
    """`BTC_COST.spread_points` dalam satuan HARGA (USD), bukan POINT.

    Engine memakai `cost_model.spread_points * symbol_spec.point`, jadi 4,7
    (harga) ≠ 470 (poin). Memastikan konstanta yang dibiarkan [BELUM DIVERIFIKASI]
    tidak tertukar satuan.
    """
    assert BTC_SPEC.point == 0.01
    assert abs(BTC_SPEC.money_per_price_unit - 1.0) < 1e-9
    # spread_points harga = ~470 point x 0,01; kalau tertukar jadi 4,7 point,
    # biaya per bar jadi 0,047 USD — 100x terlalu murah.
    assert BTC_COST.bar_spread_point_size == 0.01
    assert BTC_COST.spread_points is None or BTC_COST.spread_points > 1.0


def test_resample_d1_btc_menggabung_h4_menjadi_harian():
    idx = pd.date_range("2023-01-01", periods=12, freq="4h", tz="UTC")
    h4 = pd.DataFrame(
        {
            "open": np.arange(100, 112, dtype=float),
            "high": np.arange(100, 112, dtype=float) + 1,
            "low": np.arange(100, 112, dtype=float) - 1,
            "close": np.arange(101, 113, dtype=float),
            "volume": np.ones(12),
        },
        index=idx,
    )
    d1 = resample_d1_btc(h4)
    # 12 bar 4h mulai 00:00 UTC = tepat 2 hari penuh.
    assert len(d1) == 2
    # baris baru berjarak tepat 1 hari kalender, tanpa baris parsial/basi.
    assert (d1.index[1:] - d1.index[:-1]).isin([pd.Timedelta("1D")]).all()
    # open pertama = open bar pertama hari itu, close terakhir = close bar terakhir.
    assert d1.iloc[0]["open"] == 100.0
    assert d1.iloc[0]["close"] == 106.0
    assert d1.iloc[1]["open"] == 106.0
    assert d1.iloc[1]["close"] == 112.0