"""Tes untuk fondasi quant engine: indikator, pola, level, ekonometrik, analitik.

Prinsip yang dipegang di sini, diwarisi dari pelajaran v0.10 (BUKU_PUTIH.md):
setiap tes anti-look-ahead dinyatakan dalam bentuk "informasi apa yang tersedia
saat bar itu tertutup", BUKAN dengan menyalin ekspresi filter dari kode yang
diujinya. Tes yang menyalin asumsi subjeknya tidak menguji apa pun.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot import analytics as an
from bot.quant import econometrics as ec
from bot.quant import indicators as ind
from bot.quant import levels as lv
from bot.quant import patterns as pt


# ─────────────────────────────────────────────────────────────────────────────
# Perkakas
# ─────────────────────────────────────────────────────────────────────────────

def make_ohlc(n: int = 300, seed: int = 7, drift: float = 0.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    steps = rng.normal(drift, 1.0, n).cumsum()
    close = 100.0 + steps
    spread = np.abs(rng.normal(0.0, 0.6, n)) + 0.1
    high = close + spread
    low = close - spread
    open_ = np.r_[close[0], close[:-1]]
    idx = pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame(
        {"open": open_, "high": np.maximum(high, np.maximum(open_, close)),
         "low": np.minimum(low, np.minimum(open_, close)), "close": close},
        index=idx,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Indikator — sifat matematis, bukan sekadar "tidak crash"
# ─────────────────────────────────────────────────────────────────────────────

def test_rsi_berada_di_rentang_0_100():
    df = make_ohlc()
    r = ind.rsi(df["close"]).dropna()
    assert len(r) > 0
    assert r.between(0.0, 100.0).all()


def test_rsi_seri_naik_monoton_mendekati_100():
    """Tanpa satu pun bar turun, rata-rata loss nol -> RSI harus jenuh di 100."""
    s = pd.Series(np.arange(1, 101, dtype=float))
    assert ind.rsi(s).iloc[-1] == pytest.approx(100.0)


def test_rsi_seri_turun_monoton_mendekati_0():
    s = pd.Series(np.arange(100, 0, -1, dtype=float))
    assert ind.rsi(s).iloc[-1] == pytest.approx(0.0, abs=1e-6)


def test_macd_histogram_adalah_selisih_garis_dan_sinyal():
    df = make_ohlc()
    m = ind.macd(df["close"]).dropna()
    assert np.allclose(m["histogram"], m["macd"] - m["signal"])


def test_bollinger_urutan_pita_selalu_benar():
    df = make_ohlc()
    b = ind.bollinger(df["close"]).dropna()
    assert (b["upper"] >= b["middle"]).all()
    assert (b["middle"] >= b["lower"]).all()


def test_stochastic_di_rentang_0_100():
    df = make_ohlc()
    k = ind.stochastic(df)["k"].dropna()
    assert len(k) > 0
    assert k.between(0.0, 100.0).all()


def test_williams_r_adalah_stochastic_k_dikurangi_100():
    """Identitas matematis yang harus tetap berlaku: %R = %K_cepat − 100."""
    df = make_ohlc()
    wr = ind.williams_r(df, period=14)
    k = ind.stochastic(df, k_period=14)["k_fast"]
    both = pd.concat([wr, k], axis=1).dropna()
    assert np.allclose(both.iloc[:, 0], both.iloc[:, 1] - 100.0)


def test_roc_nol_pada_harga_datar():
    s = pd.Series([50.0] * 40)
    assert ind.roc(s, 10).dropna().abs().max() == pytest.approx(0.0)


def test_cci_tidak_meledak_pada_harga_datar():
    """Harga datar membuat deviasi absolut rata-rata nol -> harus NaN, bukan inf."""
    n = 40
    df = pd.DataFrame({"open": [10.0] * n, "high": [10.0] * n,
                       "low": [10.0] * n, "close": [10.0] * n})
    assert not np.isinf(ind.cci(df, 20).to_numpy()).any()


def test_sma_sama_dengan_rata_rata_jendela():
    s = pd.Series(np.arange(1, 21, dtype=float))
    assert ind.sma(s, 5).iloc[4] == pytest.approx(np.mean([1, 2, 3, 4, 5]))


def test_plus_minus_di_positif_dan_terdefinisi():
    df = make_ohlc()
    di = ind.plus_minus_di(df).dropna()
    assert (di["plus_di"] >= 0).all() and (di["minus_di"] >= 0).all()


def test_parabolic_sar_membalik_arah_saat_tren_berbalik():
    """Naik tajam lalu turun tajam wajib menghasilkan kedua nilai trend."""
    up = np.linspace(100, 150, 60)
    down = np.linspace(150, 100, 60)
    close = np.r_[up, down]
    df = pd.DataFrame({"open": close, "close": close,
                       "high": close + 0.5, "low": close - 0.5})
    trend = ind.parabolic_sar(df)["trend"]
    assert set(trend.unique()) >= {1, -1}


def test_hurst_membedakan_tren_dari_mean_reversion():
    """Sifat yang harus dibedakan Hurst; ini alasan utama fungsi itu ada."""
    rng = np.random.default_rng(3)
    trending = pd.Series(np.cumsum(rng.normal(0.5, 1.0, 2000)))
    reverting = pd.Series(rng.normal(0.0, 1.0, 2000))
    assert ind.hurst_exponent(trending) > ind.hurst_exponent(reverting)


def test_hurst_nan_bila_sampel_terlalu_pendek():
    assert np.isnan(ind.hurst_exponent(pd.Series(np.arange(50.0)), max_lag=100))


def test_williams_fractals_terkonfirmasi_tidak_pernah_mendahului_pivot():
    """ANTI-LOOK-AHEAD: konfirmasi wajib datang SETELAH bar pivotnya.

    Dinyatakan lewat posisi indeks (informasi kapan tersedia), bukan dengan
    menyalin ekspresi shift dari kode yang diuji.
    """
    df = make_ohlc(200)
    n = 2
    f = ind.williams_fractals(df, n=n)
    pivots = np.flatnonzero(f["bull"].to_numpy())
    confirms = np.flatnonzero(f["bull_confirmed"].to_numpy())
    assert len(pivots) > 0
    for c in confirms:
        assert (c - n) in pivots, "konfirmasi muncul tanpa pivot n bar sebelumnya"
    for p in pivots:
        if p + n < len(df):
            assert f["bull_confirmed"].iloc[p + n]


def test_kolom_konfirmasi_berdtype_bool_dan_negasi_bekerja():
    """P1: kolom *_confirmed HARUS dtype bool; ~col harus membalikkan nilai.

    Bug lama: .shift() pada bool Series memasukkan NaN -> dtype naik ke object;
    .fillna(False) tidak menurunkannya -> `~col` = NOT Python (-2/-1) yang
    SELALU truthy. Tes ini dibuktikan gagal pada kode lama (dtype object), jadi
    ia mengunci perbaikan.
    """
    df = make_ohlc(200)
    f = ind.williams_fractals(df, n=2)
    for col in ("bull_confirmed", "bear_confirmed"):
        assert f[col].dtype == bool, f"{col} harus dtype bool, dapat {f[col].dtype}"
    # Negasi menukar kepalsuan dan kebenaran (bukan jadi -1/-2 yang truthy).
    neg = ~f["bull_confirmed"]
    assert neg.dtype == bool
    assert set(neg.unique()) <= {False, True}

    s = lv.swing_levels(df, n=5)
    for col in ("swing_high_confirmed", "swing_low_confirmed"):
        assert s[col].dtype == bool, f"{col} harus dtype bool, dapat {s[col].dtype}"
    assert set((~s["swing_high_confirmed"]).unique()) <= {False, True}


def test_konfirmasi_tidak_muncul_sebelum_pivot_mungkin():
    """Konfirmasi hanya bisa mulai dari bar 2n (pivot pertama ada di n).

    Bar sebelum itu tak mungkin ditandai — bukan invariant tentang bar terakhir
    (konfirmasi di bar terakhir SAH: ia berasal dari pivot `last-n` yang sudah
    tertutup). Yang dilindungi di sini adalah sisi kiri/jendela awal.
    """
    df = make_ohlc(400)
    f = ind.williams_fractals(df, n=2)
    assert not bool(f["bull_confirmed"].iloc[:4].any())
    assert not bool(f["bear_confirmed"].iloc[:4].any())
    s = lv.swing_levels(df, n=5)
    assert not bool(s["swing_high_confirmed"].iloc[:10].any())
    assert not bool(s["swing_low_confirmed"].iloc[:10].any())


def test_swing_confirm_dan_pivot_saling_melengkapi():
    """Kekuatan dua arah (setara tes fraktal): setiap pivot punya konfirmasi
    n bar sesudahnya, setiap konfirmasi butuh pivot n bar sebelumnya. Memperkuat
    test_swing_levels_terkonfirmasi_tertinggal_n_bar yang hanya satu arah."""
    df = make_ohlc(200)
    n = 5
    s = lv.swing_levels(df, n=n)
    for piv_col, conf_col in (("swing_high", "swing_high_confirmed"),
                              ("swing_low", "swing_low_confirmed")):
        pivots = np.flatnonzero(s[piv_col].to_numpy())
        confirms = np.flatnonzero(s[conf_col].to_numpy())
        assert len(pivots) > 0
        for c in confirms:
            assert (c - n) in pivots, f"{conf_col} muncul tanpa pivot n bar sebelumnya"
            assert bool(s[piv_col].iloc[c - n])


# ─────────────────────────────────────────────────────────────────────────────
# Pola candlestick — diuji dengan lilin yang dibangun tangan
# ─────────────────────────────────────────────────────────────────────────────

def _candles(rows) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], dtype=float)


def test_bullish_engulfing_terdeteksi():
    df = _candles([[10.0, 10.2, 9.4, 9.5],    # bearish
                   [9.4, 10.6, 9.3, 10.5]])   # bullish menelan
    assert bool(pt.engulfing(df)["bullish_engulfing"].iloc[1])


def test_bearish_engulfing_terdeteksi():
    df = _candles([[9.5, 10.2, 9.4, 10.0],
                   [10.1, 10.3, 9.2, 9.3]])
    assert bool(pt.engulfing(df)["bearish_engulfing"].iloc[1])


def test_engulfing_menolak_badan_yang_tidak_menelan():
    df = _candles([[10.0, 10.2, 9.4, 9.5],
                   [9.6, 9.9, 9.55, 9.8]])
    out = pt.engulfing(df).iloc[1]
    assert not out["bullish_engulfing"] and not out["bearish_engulfing"]


def test_hammer_terdeteksi_dan_shooting_star_tidak():
    """Badan kecil di atas, sumbu bawah panjang -> hammer, bukan shooting star."""
    df = _candles([[10.0, 10.1, 8.5, 9.95]])
    assert bool(pt.hammer(df).iloc[0])
    assert not bool(pt.shooting_star(df).iloc[0])


def test_shooting_star_terdeteksi_dan_hammer_tidak():
    df = _candles([[9.0, 10.5, 8.95, 9.05]])
    assert bool(pt.shooting_star(df).iloc[0])
    assert not bool(pt.hammer(df).iloc[0])


def test_marubozu_bullish_dan_bearish():
    bull = _candles([[10.0, 11.02, 9.98, 11.0]])
    bear = _candles([[11.0, 11.02, 9.98, 10.0]])
    assert bool(pt.marubozu(bull)["bullish_marubozu"].iloc[0])
    assert bool(pt.marubozu(bear)["bearish_marubozu"].iloc[0])


def test_bar_datar_bukan_marubozu_maupun_bullish():
    """Bar tanpa rentang sama sekali tidak punya arah -- tidak boleh jadi sinyal."""
    df = _candles([[10.0, 10.0, 10.0, 10.0]])
    m = pt.marubozu(df).iloc[0]
    assert not m["bullish_marubozu"] and not m["bearish_marubozu"]
    assert not bool(pt.is_bullish(df).iloc[0])


def test_doji_terdeteksi():
    assert bool(pt.doji(_candles([[10.0, 10.5, 9.5, 10.001]])).iloc[0])


def test_detect_all_mengembalikan_kolom_boolean_penuh():
    out = pt.detect_all(make_ohlc(120))
    assert len(out) == 120
    assert all(out[c].dtype == bool for c in out.columns)


# ─────────────────────────────────────────────────────────────────────────────
# Level harga
# ─────────────────────────────────────────────────────────────────────────────

def test_fibonacci_ujung_memetakan_ke_swing():
    f = lv.fibonacci_retracement(120.0, 100.0)
    assert f[0.0] == pytest.approx(120.0)
    assert f[1.0] == pytest.approx(100.0)
    assert f[0.5] == pytest.approx(110.0)


def test_fibonacci_extension_di_luar_ayunan():
    e = lv.fibonacci_extension(120.0, 100.0)
    assert all(v > 120.0 for v in e.values())


def test_pivot_points_hanya_memakai_bar_sebelumnya():
    """ANTI-LOOK-AHEAD: pivot baris i harus dihitung dari OHLC baris i−1.

    Diverifikasi dengan menghitung ulang dari definisi, bukan dari kodenya.
    """
    df = make_ohlc(50)
    p = lv.pivot_points(df)
    i = 10
    diharapkan = (df["high"].iloc[i - 1] + df["low"].iloc[i - 1]
                  + df["close"].iloc[i - 1]) / 3.0
    assert p["pivot"].iloc[i] == pytest.approx(diharapkan)
    assert np.isnan(p["pivot"].iloc[0])


def test_pivot_urutan_level_benar():
    df = make_ohlc(60)
    p = lv.pivot_points(df).dropna()
    assert (p["r3"] >= p["r2"]).all() and (p["r2"] >= p["r1"]).all()
    assert (p["s1"] >= p["s2"]).all() and (p["s2"] >= p["s3"]).all()


def test_rolling_support_resistance_tidak_memasukkan_bar_berjalan():
    """Resistance tidak boleh ikut memakai high bar itu sendiri."""
    df = make_ohlc(120)
    sr = lv.rolling_support_resistance(df, window=20)
    i = 60
    diharapkan = df["high"].iloc[i - 20:i].max()
    assert sr["resistance"].iloc[i] == pytest.approx(diharapkan)


def test_swing_levels_terkonfirmasi_tertinggal_n_bar():
    df = make_ohlc(200)
    n = 5
    s = lv.swing_levels(df, n=n)
    pivots = np.flatnonzero(s["swing_high"].to_numpy())
    assert len(pivots) > 0
    for p in pivots:
        if p + n < len(df):
            assert s["swing_high_confirmed"].iloc[p + n]


def test_nearest_levels_memilih_yang_mengapit():
    out = lv.nearest_levels(105.0, [90.0, 100.0, 110.0, 120.0])
    assert out["below"] == pytest.approx(100.0)
    assert out["above"] == pytest.approx(110.0)


def test_nearest_levels_nan_bila_tidak_ada_di_satu_sisi():
    out = lv.nearest_levels(200.0, [100.0, 150.0])
    assert out["below"] == pytest.approx(150.0)
    assert np.isnan(out["above"])


def test_nearest_levels_menolak_dict():
    """P2: dict berisi rasio (key) bukan harga (value) — menerimanya berarti
    memakai key dan mengembalikan level yang salah. Harus TypeError.
    """
    with pytest.raises(TypeError):
        lv.nearest_levels(110.0, lv.fibonacci_retracement(120.0, 100.0))
    # Nilai dict memang sah — pemanggil hanya wajib memakai .values() eksplisit.
    out = lv.nearest_levels(115.0, list(lv.fibonacci_retracement(120.0, 100.0).values()))
    assert out["above"] > 115.0


def test_solid_order_blocks_ekstraksi_body_bukan_wick():
    """Memverifikasi order block mengambil body (min/max open-close) bukan wick (high/low)."""
    n_bars = 20
    df = make_ohlc(n_bars)
    # Buat swing high buatan pada bar 6 (open=2060, close=2080, high=2100, low=2050)
    df.loc[df.index[6], "open"] = 2060.0
    df.loc[df.index[6], "close"] = 2080.0
    df.loc[df.index[6], "high"] = 2100.0
    df.loc[df.index[6], "low"] = 2050.0
    # Pastikan bar sekitar lebih rendah
    for k in (4, 5, 7, 8):
        df.loc[df.index[k], "high"] = 2040.0
        df.loc[df.index[k], "close"] = 2030.0

    # Buat swing low buatan pada bar 14 (open=1980, close=1960, high=1990, low=1950)
    df.loc[df.index[14], "open"] = 1980.0
    df.loc[df.index[14], "close"] = 1960.0
    df.loc[df.index[14], "low"] = 1950.0
    df.loc[df.index[14], "high"] = 1990.0
    for k in (12, 13, 15, 16):
        df.loc[df.index[k], "low"] = 2000.0
        df.loc[df.index[k], "close"] = 2010.0

    sob = lv.solid_order_blocks(df, n=2)
    # Pada bar 6 + 2 = 8, supply block harus terkonfirmasi dengan batas body
    assert sob["supply_top"].iloc[8] == pytest.approx(2080.0)  # max(open, close), BUKAN 2100 (wick high)
    assert sob["supply_bottom"].iloc[8] == pytest.approx(2060.0)  # min(open, close), BUKAN 2050 (wick low)

    # Pada bar 14 + 2 = 16, demand block harus terkonfirmasi dengan batas body
    assert sob["demand_top"].iloc[16] == pytest.approx(1980.0)  # max(open, close), BUKAN 1990
    assert sob["demand_bottom"].iloc[16] == pytest.approx(1960.0)  # min(open, close), BUKAN 1950


def test_order_block_sl_tp_long_exit_sebelum_puncak_dan_sl_bawah_body():
    """Untuk BUY: TP di bawah supply body (exit sebelum puncak), SL di bawah demand body."""
    n_bars = 25
    df = make_ohlc(n_bars)
    # Swing high di bar 5: body 2060-2080, wick 2100
    df.loc[df.index[5], "open"] = 2060.0
    df.loc[df.index[5], "close"] = 2080.0
    df.loc[df.index[5], "high"] = 2100.0
    df.loc[df.index[5], "low"] = 2050.0
    for k in (3, 4, 6, 7):
        df.loc[df.index[k], "high"] = 2040.0

    # Swing low di bar 12: body 1960-1980, wick 1950
    df.loc[df.index[12], "open"] = 1980.0
    df.loc[df.index[12], "close"] = 1960.0
    df.loc[df.index[12], "low"] = 1950.0
    df.loc[df.index[12], "high"] = 1990.0
    for k in (10, 11, 13, 14):
        df.loc[df.index[k], "low"] = 2000.0

    entry_price = 2000.0
    from bot.core.contracts import LONG, SHORT
    res = lv.order_block_sl_tp(
        price=entry_price,
        direction=LONG,
        df=df,
        n=2,
        front_run_buffer=0.05,
        spread_buffer=0.16,
    )
    # TP harus di bawah supply body bottom (2060 - 0.05 = 2059.95)
    assert res["tp"] == pytest.approx(2059.95)
    # SL harus di bawah demand body bottom (1960 - 0.16 = 1959.84)
    assert res["sl"] == pytest.approx(1959.84)
    assert res["sl"] < entry_price < res["tp"]


def test_order_block_sl_tp_short_exit_sebelum_dasar_dan_sl_atas_body():
    """Untuk SELL: TP di atas demand body (exit sebelum dasar), SL di atas supply body."""
    n_bars = 25
    df = make_ohlc(n_bars)
    # Swing high di bar 5: body 2060-2080, wick 2100
    df.loc[df.index[5], "open"] = 2060.0
    df.loc[df.index[5], "close"] = 2080.0
    df.loc[df.index[5], "high"] = 2100.0
    df.loc[df.index[5], "low"] = 2050.0
    for k in (3, 4, 6, 7):
        df.loc[df.index[k], "high"] = 2040.0

    # Swing low di bar 12: body 1960-1980, wick 1950
    df.loc[df.index[12], "open"] = 1980.0
    df.loc[df.index[12], "close"] = 1960.0
    df.loc[df.index[12], "low"] = 1950.0
    df.loc[df.index[12], "high"] = 1990.0
    for k in (10, 11, 13, 14):
        df.loc[df.index[k], "low"] = 2000.0

    entry_price = 2020.0
    from bot.core.contracts import SHORT
    res = lv.order_block_sl_tp(
        price=entry_price,
        direction=SHORT,
        df=df,
        n=2,
        front_run_buffer=0.05,
        spread_buffer=0.16,
    )
    # TP harus di atas demand body top (1980 + 0.05 = 1980.05)
    assert res["tp"] == pytest.approx(1980.05)
    # SL harus di atas supply body top (2080 + 0.16 = 2080.16)
    assert res["sl"] == pytest.approx(2080.16)
    assert res["tp"] < entry_price < res["sl"]


def test_order_block_sl_tp_nan_bila_tidak_ada_block():
    df = make_ohlc(20)
    from bot.core.contracts import LONG
    # Bila price jauh di atas seluruh bar historis -> tidak ada supply block di atas
    res = lv.order_block_sl_tp(price=99999.0, direction=LONG, df=df, n=2)
    assert np.isnan(res["tp"])


# ─────────────────────────────────────────────────────────────────────────────
# Ekonometrik
# ─────────────────────────────────────────────────────────────────────────────

def test_ols_memulihkan_koefisien_yang_diketahui():
    rng = np.random.default_rng(11)
    x = rng.normal(size=500)
    y = 3.0 + 2.5 * x + rng.normal(scale=0.1, size=500)
    r = ec.ols(y, x)
    assert r.beta[0] == pytest.approx(3.0, abs=0.05)
    assert r.beta[1] == pytest.approx(2.5, abs=0.05)
    assert r.r_squared > 0.99


def test_dekomposisi_sst_sama_dengan_sse_tambah_rss():
    """Identitas inti kurikulum: SST = SSE + RSS."""
    rng = np.random.default_rng(5)
    x = rng.normal(size=200)
    y = 1.0 + 0.7 * x + rng.normal(scale=0.5, size=200)
    r = ec.ols(y, x)
    assert r.sst == pytest.approx(r.sse + r.rss, rel=1e-9)


def test_durbin_watson_mendekati_2_untuk_derau_putih():
    rng = np.random.default_rng(2)
    assert ec.durbin_watson(rng.normal(size=3000)) == pytest.approx(2.0, abs=0.15)


def test_acf_lag_nol_selalu_satu():
    rng = np.random.default_rng(9)
    assert ec.acf(rng.normal(size=500), 10)[0] == pytest.approx(1.0)


def test_acf_menangkap_autokorelasi_ar1():
    """AR(1) dengan phi=0,7 harus memberi ACF lag-1 mendekati 0,7."""
    rng = np.random.default_rng(4)
    n, phi = 5000, 0.7
    x = np.zeros(n)
    e = rng.normal(size=n)
    for t in range(1, n):
        x[t] = phi * x[t - 1] + e[t]
    assert ec.acf(x, 5)[1] == pytest.approx(phi, abs=0.06)


def test_pacf_ar1_terpotong_setelah_lag_1():
    """Ciri pembeda PACF: pada AR(1), lag ≥2 harus mendekati nol."""
    rng = np.random.default_rng(6)
    n, phi = 5000, 0.7
    x = np.zeros(n)
    e = rng.normal(size=n)
    for t in range(1, n):
        x[t] = phi * x[t - 1] + e[t]
    p = ec.pacf(x, 6)
    assert p[1] == pytest.approx(phi, abs=0.06)
    assert abs(p[3]) < 0.1


def test_ljung_box_tidak_signifikan_pada_derau_putih():
    rng = np.random.default_rng(21)
    assert not ec.ljung_box(rng.normal(size=2000), lags=10)["significant"]


def test_ljung_box_signifikan_pada_deret_berautokorelasi():
    rng = np.random.default_rng(22)
    n = 2000
    x = np.zeros(n)
    e = rng.normal(size=n)
    for t in range(1, n):
        x[t] = 0.6 * x[t - 1] + e[t]
    assert ec.ljung_box(x, lags=10)["significant"]


def test_breusch_pagan_mendeteksi_varians_yang_berubah():
    rng = np.random.default_rng(13)
    n = 1000
    x = np.linspace(1, 10, n)
    y = 2.0 * x + rng.normal(scale=x, size=n)   # varians naik seiring x
    r = ec.ols(y, x)
    assert ec.breusch_pagan(r.residuals, x)["heteroskedastic"]


def test_breusch_pagan_tidak_menuduh_homoskedastik():
    rng = np.random.default_rng(14)
    n = 1000
    x = rng.normal(size=n)
    y = 2.0 * x + rng.normal(scale=1.0, size=n)
    r = ec.ols(y, x)
    assert not ec.breusch_pagan(r.residuals, x)["heteroskedastic"]


def test_adf_membedakan_random_walk_dari_deret_stasioner():
    rng = np.random.default_rng(17)
    walk = np.cumsum(rng.normal(size=1500))       # tidak stasioner
    noise = rng.normal(size=1500)                 # stasioner
    assert not ec.adf_test(walk)["stationary"]
    assert ec.adf_test(noise)["stationary"]


def test_log_linear_trend_memulihkan_laju_pertumbuhan():
    g = 0.001
    s = pd.Series(100.0 * np.exp(g * np.arange(1000)))
    assert ec.log_linear_trend(s).beta[1] == pytest.approx(g, rel=1e-6)


def test_garch11_memulihkan_persistence_tinggi():
    """Data dibangkitkan dari GARCH(1,1) yang diketahui; persistence harus pulih."""
    rng = np.random.default_rng(31)
    n = 3000
    omega, alpha, beta = 0.05, 0.10, 0.85
    r = np.zeros(n)
    s2 = omega / (1 - alpha - beta)
    for t in range(n):
        s2 = omega + alpha * (r[t - 1] ** 2 if t else 0.0) + beta * s2
        r[t] = np.sqrt(s2) * rng.normal()
    fit = ec.fit_garch11(r / 100.0)
    assert 0.80 < fit.persistence < 1.0
    assert fit.half_life > 0


def test_garch11_menolak_sampel_terlalu_pendek():
    assert not ec.fit_garch11(np.random.default_rng(1).normal(size=20)).converged


def test_forecast_volatility_positif_dan_teranualisasi():
    rng = np.random.default_rng(41)
    r = rng.normal(scale=0.01, size=1500)
    fit = ec.fit_garch11(r)
    v = ec.forecast_volatility(fit, r, horizon=5)
    assert np.isfinite(v) and v > 0


# ─────────────────────────────────────────────────────────────────────────────
# Analitik kinerja
# ─────────────────────────────────────────────────────────────────────────────

def _equity(returns) -> pd.Series:
    idx = pd.date_range("2020-01-01", periods=len(returns) + 1, freq="D", tz="UTC")
    return pd.Series(np.r_[1.0, np.cumprod(1.0 + np.asarray(returns))], index=idx)


def test_max_drawdown_dihitung_dari_puncak():
    eq = pd.Series([100.0, 120.0, 90.0, 110.0])
    assert an.max_drawdown_pct(eq) == pytest.approx(25.0)


def test_max_drawdown_nol_pada_kurva_naik_monoton():
    assert an.max_drawdown_pct(pd.Series([100.0, 101.0, 102.0])) == pytest.approx(0.0)


def test_sharpe_nol_saat_return_rata_rata_nol():
    r = pd.Series([0.01, -0.01] * 100)
    assert an.sharpe_ratio(r) == pytest.approx(0.0, abs=1e-9)


def test_sharpe_nan_pada_volatilitas_nol():
    assert np.isnan(an.sharpe_ratio(pd.Series([0.01] * 50)))


def test_sortino_lebih_tinggi_dari_sharpe_saat_ekor_atas_gemuk():
    """Justifikasi keberadaan Sortino: lonjakan NAIK tidak boleh dihukum."""
    rng = np.random.default_rng(8)
    r = pd.Series(rng.normal(0.001, 0.01, 2000))
    r.iloc[::50] = 0.08          # lonjakan naik berkala
    assert an.sortino_ratio(r) > an.sharpe_ratio(r)


def test_sortino_nan_bila_tidak_ada_periode_negatif():
    """Tak-hingga akan terbaca seperti kinerja sempurna -- harus NaN."""
    assert np.isnan(an.sortino_ratio(pd.Series([0.01] * 100)))


def test_calmar_adalah_cagr_dibagi_max_drawdown():
    rng = np.random.default_rng(19)
    eq = _equity(rng.normal(0.0005, 0.01, 800))
    assert an.calmar_ratio(eq) == pytest.approx(
        an.cagr_pct(eq) / an.max_drawdown_pct(eq), rel=1e-9)


def test_profit_factor_dan_win_rate():
    pnls = [10.0, -5.0, 20.0, -5.0]
    assert an.profit_factor(pnls) == pytest.approx(3.0)
    assert an.win_rate_pct(pnls) == pytest.approx(50.0)


def test_profit_factor_memperlakukan_pnl_nol_sebagai_bukan_menang():
    """Konsisten dengan backtest/engine.py, supaya angka tidak menyimpang."""
    assert an.win_rate_pct([0.0, 0.0, 10.0]) == pytest.approx(100.0 / 3.0)


def test_win_rate_tinggi_bisa_menyertai_profit_factor_rendah():
    """Menjaga pelajaran v0.16: 97% menang dengan PF < 1 itu mungkin."""
    pnls = [1.0] * 97 + [-50.0] * 3
    assert an.win_rate_pct(pnls) == pytest.approx(97.0)
    assert an.profit_factor(pnls) < 1.0


def test_expectancy_negatif_terdeteksi():
    assert an.expectancy([1.0, 1.0, -5.0]) < 0


def test_summarize_equity_konsisten_dengan_fungsi_satuan():
    rng = np.random.default_rng(23)
    eq = _equity(rng.normal(0.0004, 0.008, 600))
    s = an.summarize_equity(eq)
    assert s.max_drawdown_pct == pytest.approx(an.max_drawdown_pct(eq))
    assert s.sharpe == pytest.approx(an.sharpe_ratio(an.to_returns(eq)))
    assert s.n_periods == len(eq)


def test_summarize_trades_lengkap():
    out = an.summarize_trades([5.0, -2.0, 8.0, -3.0])
    assert out["n_trades"] == 4
    assert out["total_pnl"] == pytest.approx(8.0)
    assert out["avg_win"] == pytest.approx(6.5)
    assert out["largest_loss"] == pytest.approx(-3.0)


def test_analitik_menangani_masukan_kosong_tanpa_exception():
    """Jalur live akan memanggil ini sebelum ada trade sama sekali."""
    out = an.summarize_trades([])
    assert out["n_trades"] == 0
    assert np.isnan(out["profit_factor"])
