"""Tes bot.quant.structure — struktur pasar kausal (Dow, BOS, CHoCH, S-D).

Prinsip yang sama dengan test_quant_engine.py, diwarisi dari pelajaran v0.10
(BUKU_PUTIH.md): setiap tes anti-look-ahead dinyatakan dari DEFINISI "informasi
apa yang tersedia saat bar itu tutup", bukan menyalin ekspresi dari kode yang
diuji.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.quant import levels as lv
from bot.quant import structure as st

# Pilipinan data: deret eksplisit yang dijamin membentuk swing high/low
# terpisah sehingga status Dow dan BOS bisa diverifikasi tangan.
UPTREND_CLOSES = [
    100, 103, 106, 109, 110, 108, 106, 105,   # puncak1@110, lembah1@105
    108, 111, 114, 115, 112, 109, 108, 111,   # puncak2@115
    114, 116, 113, 112, 118,                  # lembah2@108 (idx14), puncak3@118
]
DOWNTREND_CLOSES = [
    200, 197, 194, 191, 190, 192, 194, 195,
    192, 189, 186, 185, 188, 191, 192, 189,
    186, 184, 187, 188, 182,
]


def _bar(closes, wick=0.5):
    closes = np.asarray(closes, dtype=float)
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="D", tz="UTC")
    return pd.DataFrame(
        {
            "open": closes - wick / 2,
            "high": closes + wick,
            "low": closes - wick,
            "close": closes,
        },
        index=idx,
    )


def make_uptrend(n=40):
    """Uptrend dengan denyut naik-menurun yang jelas (pivot terbentuk)."""
    return _bar(UPTREND_CLOSES).iloc[:n]


def make_downtrend(n=40):
    return _bar(DOWNTREND_CLOSES).iloc[:n]


def make_ohlc(n=300, seed=11, drift=0.0, freq="15min"):
    rng = np.random.default_rng(seed)
    steps = rng.normal(drift, 1.0, n).cumsum()
    close = 100.0 + steps
    spread = np.abs(rng.normal(0.0, 0.6, n)) + 0.1
    high = close + spread
    low = close - spread
    open_ = np.r_[close[0], close[:-1]]
    idx = pd.date_range("2024-01-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame(
        {"open": open_, "high": np.maximum(high, np.maximum(open_, close)),
         "low": np.minimum(low, np.minimum(open_, close)), "close": close},
        index=idx,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Sifat umum: dtype bool, kolom, rentang
# ─────────────────────────────────────────────────────────────────────────────

def test_compute_dow_structure_kolom_dan_rentang():
    out = st.compute_dow_structure(make_ohlc(200), n=2)
    assert len(out) == 200
    assert {"structure", "high_curr", "high_prev", "low_curr", "low_prev"}.issubset(out.columns)
    assert out["structure"].isin([-1, 0, 1]).all()


def test_detect_bos_semua_kolom_bool():
    out = st.detect_bos(make_ohlc(200), n=2)
    assert list(out.columns) == ["bos_bull", "bos_bear", "bos_bull_entry", "bos_bear_entry"]
    for c in out.columns:
        assert out[c].dtype == bool, c


def test_detect_choch_semua_kolom_bool():
    out = st.detect_choch(make_ohlc(200), n=2)
    for c in out.columns:
        assert out[c].dtype == bool, c


def test_struktur_dan_bos_murni_harga_tanpa_indikator():
    """Tidak boleh memakai data selain OHLC — tidak ada indikator turunan."""
    df = make_ohlc(150)
    for fn in (st.compute_dow_structure, st.detect_bos, st.detect_choch):
        out = fn(df, n=2)
        assert set(out.columns).isdisjoint(
            {"atr", "ema", "volume", "rsi", "macd", "adx", "hurst"}
        ), f"{fn.__name__} memakai kolom indikator"


def test_supply_demand_zones_bentuk_pita_benar():
    z = st.supply_demand_zones(make_ohlc(120), window=30)
    assert {"supply_top", "supply_bottom", "demand_top", "demand_bottom"}.issubset(z.columns)
    valid = z.dropna()
    assert (valid["supply_top"] >= valid["supply_bottom"]).all()
    assert (valid["demand_top"] >= valid["demand_bottom"]).all()
    assert (valid["supply_top"] > valid["demand_bottom"]).all()


def test_supply_demand_zones_window_valid():
    with pytest.raises(ValueError):
        st.supply_demand_zones(make_ohlc(120), window=1)


# ─────────────────────────────────────────────────────────────────────────────
# Kausalitas & anti-look-ahead
# ─────────────────────────────────────────────────────────────────────────────

def test_dow_structure_uptrend_mencapai_bull_tanpa_bear():
    out = st.compute_dow_structure(make_uptrend(), n=2)
    assert not (out["structure"] == -1).any(), "uptrend tidak boleh status bearish"
    assert out["structure"].iloc[-5:].eq(1).any(), "uptrend harus berakhir bullish"


def test_dow_structure_downtrend_mencapai_bear_tanpa_bull():
    out = st.compute_dow_structure(make_downtrend(), n=2)
    assert not (out["structure"] == 1).any(), "downtrend tidak boleh status bullish"
    assert out["structure"].iloc[-5:].eq(-1).any(), "downtrend harus berakhir bearish"


def test_bos_n_bar_pertama_kosong():
    """n bar pertama tak mungkin BOS — tak ada swing terkonfirmasi."""
    df = make_ohlc(200)
    for n in (1, 2, 3):
        out = st.detect_bos(df, n=n)
        assert not out["bos_bull"].iloc[:n].any(), f"bos_bull ada di {n} bar awal"
        assert not out["bos_bear"].iloc[:n].any()


def test_bos_entry_pertama_kali():
    """bos_*_entry hanya True di bar pertama penembusan.

    Prev dinyatakan dengan disiplin P1 (astype(bool) setelah shift), persis
    yang dilakukan modul — kalau tidak, `~prev_b` memakai NOT Python (object
    dtype) dan perbandingan menjadi salah.
    """
    df = make_ohlc(300)
    out = st.detect_bos(df, n=2)
    prev_b = out["bos_bull"].shift(1).fillna(False).astype(bool)
    assert (out["bos_bull_entry"] == (out["bos_bull"] & ~prev_b)).all()
    prev_a = out["bos_bear"].shift(1).fillna(False).astype(bool)
    assert (out["bos_bear_entry"] == (out["bos_bear"] & ~prev_a)).all()


def test_bos_threshold_monotonik():
    """threshold_units>0 hanya boleh menyusutkan (mengetatkan) BOS."""
    df = make_ohlc(300)
    free = st.detect_bos(df, n=2)["bos_bull"]
    strict = st.detect_bos(df, n=2, threshold_units=1.5)["bos_bull"]
    assert not (strict & ~free).any()


# ─────────────────────────────────────────────────────────────────────────────
# CHoCH: BOS yang melawan struktur
# ─────────────────────────────────────────────────────────────────────────────

def test_choch_definisi_komplemen():
    """bull_choch = bos_bull & struktur≠bullish; bear_choch = bos_bear & ≠bearish."""
    df = make_ohlc(300)
    dow = st.compute_dow_structure(df, n=2)
    bos = st.detect_bos(df, n=2)
    out = st.detect_choch(df, n=2)
    assert (out["bull_choch"] == (bos["bos_bull"] & (dow["structure"] != st.STRUCT_BULLISH))).all()
    assert (out["bear_choch"] == (bos["bos_bear"] & (dow["structure"] != st.STRUCT_BEARISH))).all()


def test_choch_uptrend_bull_bos_rendah():
    """Dalam uptrend bersih tidak boleh ada CHoCH naik (struktur selalu bull)."""
    df = make_uptrend()
    dow = st.compute_dow_structure(df, n=2)
    out = st.detect_choch(df, n=2)
    bos_bull = st.detect_bos(df, n=2)["bos_bull"]
    # Selama struktur bullish, bos_bull bukan CHoCH.
    mask = dow["structure"] == st.STRUCT_BULLISH
    area = np.flatnonzero(mask.to_numpy())
    for i in area:
        if bos_bull.iloc[i]:
            assert not out["bull_choch"].iloc[i]


# ─────────────────────────────────────────────────────────────────────────────
# Konsistensi dengan source (diagnose_swing_structure.py)
# ─────────────────────────────────────────────────────────────────────────────

def test_dow_structure_identik_source_diagnostic():
    """Status struktur identik dengan implementasi referensi source."""
    for df in (make_uptrend(), make_downtrend(), make_ohlc(250, seed=3)):
        lib = st.compute_dow_structure(df, n=2)

        sl_ref = lv.swing_levels(df, n=2)
        df2 = pd.concat([df, sl_ref], axis=1)
        h_curr = h_prev = l_curr = l_prev = np.nan
        structure = []
        for _, row in df2.iterrows():
            if row["swing_high_confirmed"]:
                v = float(row["last_high_confirmed"])
                if np.isnan(h_curr):
                    h_curr = v
                elif v != h_curr:
                    h_prev, h_curr = h_curr, v
            if row["swing_low_confirmed"]:
                v = float(row["last_low_confirmed"])
                if np.isnan(l_curr):
                    l_curr = v
                elif v != l_curr:
                    l_prev, l_curr = l_curr, v
            hh = (not np.isnan(h_curr) and not np.isnan(h_prev) and h_curr > h_prev)
            lh = (not np.isnan(h_curr) and not np.isnan(h_prev) and h_curr < h_prev)
            hl = (not np.isnan(l_curr) and not np.isnan(l_prev) and l_curr > l_prev)
            ll = (not np.isnan(l_curr) and not np.isnan(l_prev) and l_curr < l_prev)
            structure.append(1 if (hh and hl) else (-1 if (lh and ll) else 0))

        assert lib["structure"].tolist() == structure


def test_bos_source_konsisten():
    """BOS identik definisi source: close>last_high / close<last_low."""
    df = make_ohlc(200)
    lib = st.detect_bos(df, n=2)
    sl = lv.swing_levels(df, n=2)
    assert (lib["bos_bull"] == (df["close"] > sl["last_high_confirmed"])).all()
    assert (lib["bos_bear"] == (df["close"] < sl["last_low_confirmed"])).all()