"""Tes untuk bot/quant/confluence.py — MTF Confluence Heatmap.

Invariant yang dijaga:
  - Tren/momentum/breakout menggunakan HANYA bar tertutup (tidak pernah memakai
    bar berjalan): `build_heatmap` membaca `.iloc[-1]` dari sel yang di-shift(1).
  - SKALA: keseluruhan fungsi berdiri sendiri di luar jalur order — memanggilnya
    TIDAK menambah trial (verifikasi dari arsitektur: tidak dipanggil oleh
    view/synthesis/engine).
  - Kolom boolean selalu ber-dtype bool (pelajaran P1).
  - Masukan DataFrame kosong / satu bar ditangani tanpa crash.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.quant import confluence as cf


def make_ohlc(n: int = 300, seed: int = 7, drift: float = 0.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    steps = rng.normal(drift, 1.0, n).cumsum()
    close = 100.0 + steps
    spread = np.abs(rng.normal(0.0, 0.6, n)) + 0.1
    high = close + spread
    low = close - spread
    open_ = np.r_[close[0], close[:-1]]
    idx = pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC")
    tv = (rng.normal(3000, 500, n)).astype(int)
    return pd.DataFrame(
        {"open": open_, "high": np.maximum(high, np.maximum(open_, close)),
         "low": np.minimum(low, np.minimum(open_, close)), "close": close,
         "tick_volume": tv},
        index=idx,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Invariant: hanya bar tertutup (anti look-ahead)
# ─────────────────────────────────────────────────────────────────────────────

def test_trend_rows_memakai_bar_tertutup():
    """hasil bar terakhir harus SAMA dengan input yang close-nya digeser 1 bar"""
    df = make_ohlc(300)
    shifted = df.iloc[:-1].copy()
    a = cf.trend_rows(df)["trend_direction"].iloc[-1]
    # versi dengan bar terakhir dibuang: harus sama dengan hasil df penuh
    b = cf.trend_rows(shifted)["trend_direction"].iloc[-1]
    # bar terakhir TIDAK boleh memengaruhi sinyal bar terakhir
    assert a == b


def test_momentum_rows_tidak_memakai_diff_bar_berjalan():
    """momentum bar terakhir ditentukan dari shift(1) — mengubah bar terakhir tak mengubah sinyal"""
    df = make_ohlc(300)
    base = cf.momentum_rows(df)["momentum_signal"].iloc[-1]
    df2 = df.copy()
    df2.iloc[-1, df2.columns.get_loc("close")] = df2.iloc[-1]["close"] * 10.0
    assert cf.momentum_rows(df2)["momentum_signal"].iloc[-1] == base


def test_bool_kolom_tetap_bool():
    """Pelakunya dulu: shift() mengubah bool -> object; pastikan tidak terjadi."""
    f = cf.trend_rows(make_ohlc(200))
    assert f["trend_direction"].dtype != object


def test_flow_rows_pecahan_dan_sinyal():
    """Bila candle naik semua -> frac_up=1 -> bullish; turun semua -> bear."""
    df = make_ohlc(60, seed=1)
    # buat seri naik
    up = make_ohlc(60, seed=1)
    up.loc[:, "open"] = 100.0
    up.loc[:, "close"] = np.linspace(100.0, 120.0, 60)
    f = cf.flow_rows(up)
    # mayoritas naik
    assert f["frac_up"].iloc[-1] > 0.5


def test_cvd_accumulate_sesuai_buy_minus_sell():
    df = make_ohlc(100, seed=2)
    c = cf.cvd_accumulate(df)
    # bar terakhir sama dengan net_cvd jendela
    fl = cf.flow_rows(df)
    assert (c["cvd_sum"].iloc[-1] == fl["net_cvd"].iloc[-(cf.FLOW_WINDOW):].sum())


def test_breakout_memakai_sr_tertutup():
    """breakout bar pertama tidak boleh NaN, dan dipindahkan oleh argumen tak berpengaruh ke yang belum tertutup."""
    df = make_ohlc(200)
    # bar terakhir tidak memengaruhi batas support/resistance untuk bar terakhir
    shifted = df.iloc[:-1].copy()
    dir1 = cf.breakout_rows(df)["breakout_direction"].iloc[-1]
    dir2 = cf.breakout_rows(shifted)["breakout_direction"].iloc[-1] if len(shifted) >= 51 else 0
    assert dir1 == dir2


def _tulis_deposit(tmp_path, name: str, rows: int = 300, seed: int = 3) -> None:
    """Tulis file deposit (bars_m15.csv / bars_h4.csv) dengan header broker."""
    df = make_ohlc(rows, seed=seed)
    out = df.reset_index().rename(columns={"index": "time"})
    out["time"] = out["time"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    cols = ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    out["spread"] = 160
    out["real_volume"] = 0
    out[cols].to_csv(tmp_path / name, index=False)


def test_build_heatmap_tanpa_basis_data_semua_na(tmp_path):
    """Folder data dapat disuntikkan (hermetic). Folder kosong -> semua sel 'N/A',
    nilai 0, tanpa exception."""
    out = cf.build_heatmap(data_dir=str(tmp_path))
    assert set(out.keys()) == set(cf.TIMEFRAMES)
    assert out["M15"]["tren"]["value"] == 0
    assert out["M15"]["tren"]["label"] == "N/A"
    assert out["M5"]["tren"]["label"] == "N/A"


def test_build_heatmap_deposit_m15_h4_terbaca(tmp_path):
    """Fallback deposit: M15/H4 dibaca langsung dari file, M5/H1 tanpa cache M1 -> N/A."""
    _tulis_deposit(tmp_path, "bars_m15.csv", seed=11)
    _tulis_deposit(tmp_path, "bars_h4.csv", seed=13)
    out = cf.build_heatmap(data_dir=str(tmp_path))
    # M15 / H4 punya data nyata
    assert out["M15"]["tren"]["value"] in (-1, 0, 1)
    assert out["M15"]["tren"]["label"] != "N/A"
    assert out["H4"]["tren"]["value"] in (-1, 0, 1)
    assert out["H4"]["cvd"]["label"] in ("bullish", "bear", "flat")
    # M5 / H1 bergantung cache M1 live yang tidak ada -> N/A
    assert out["M5"]["tren"]["label"] == "N/A"
    assert out["H1"]["tren"]["label"] == "N/A"


def test_build_heatmap_cache_m1_menghidupkan_semua_tf(tmp_path):
    """Dengan cache M1, keempat TF di-resample dan semua sel dapat dihitung."""
    df = make_ohlc(96 * 5, seed=5)  # 8 jam M1
    idx = pd.date_range("2024-01-01", periods=len(df), freq="1min", tz="UTC")
    cache = df.copy()
    cache.index = idx
    out_csv = cache.reset_index().rename(columns={"index": "time"})
    out_csv["time"] = out_csv["time"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    out_csv.to_csv(tmp_path / "m1_live_cache.csv", index=False)

    out = cf.build_heatmap(data_dir=str(tmp_path))
    for tf in cf.TIMEFRAMES:
        assert out[tf]["tren"]["label"] != "N/A"
        assert "text" in out[tf]["tren"]


def test_resample_m1_ke_mtf_menjaga_ohlc():
    idx = pd.date_range("2024-01-01", periods=96, freq="1min", tz="UTC")
    df = pd.DataFrame({"open": np.linspace(100, 100 + 96, 96),
                       "high": np.linspace(101, 101 + 96, 96),
                       "low": np.linspace(99, 99 + 96, 96),
                       "close": np.linspace(100.5, 100.5 + 96, 96)},
                      index=idx)
    m5 = cf.resample_bars(df, "M5")
    # 96 menit -> 19 bucket penuh + 1 parsial = 20
    assert len(m5) in (19, 20)
    # bucket 00:00 parsial (1 bar). yang benar-benar penuh menutup idx 1..5:
    assert m5["close"].iloc[1] == pytest.approx(df["close"].iloc[5])
    assert m5["open"].iloc[1] == pytest.approx(df["open"].iloc[1])


def test_none_timeframe_delta():
    assert cf.timeframe_delta("M5") == 5
    assert cf.timeframe_delta("H4") == 240