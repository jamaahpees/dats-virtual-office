"""Tes model spread empiris.

Yang dijaga di sini bukan sekadar "tidak crash", melainkan sifat yang menjadi
ALASAN modul ini ada: distribusi hasilnya harus membawa ekor yang sama dengan
data kalibrasinya. Konstanta datar lolos uji "tidak crash" dengan mudah dan
justru itulah yang sedang digantikan.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest.spread_model import (
    SpreadModel,
    calibrate_from_bars,
    relative_range,
)


def make_bars_with_spread(n: int = 3000, seed: int = 5) -> pd.DataFrame:
    """Bar sintetis yang meniru struktur nyata: spread bertangga, ekor jarang."""
    rng = np.random.default_rng(seed)
    close = 2000.0 + np.cumsum(rng.normal(0, 1.5, n))
    rng_bar = np.abs(rng.normal(0, 3.0, n)) + 0.5
    high = close + rng_bar / 2
    low = close - rng_bar / 2

    # Tangga diskrit: 160 mayoritas, beberapa tingkat lebih lebar, ekor jarang.
    spread = rng.choice([160.0, 159.0, 240.0, 280.0, 360.0],
                        size=n, p=[0.45, 0.25, 0.15, 0.10, 0.05])
    lonjakan = rng.random(n) < 0.004
    spread[lonjakan] = rng.uniform(700.0, 3400.0, int(lonjakan.sum()))
    # Bar bergejolak sedikit lebih mahal -- efek lemah, seperti data nyata.
    spread = spread + (rng_bar > np.percentile(rng_bar, 80)) * 20.0

    idx = pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame(
        {"open": close, "high": high, "low": low, "close": close, "spread": spread},
        index=idx,
    )


def make_bars_without_spread(n: int = 2000, seed: int = 9) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 1500.0 + np.cumsum(rng.normal(0, 1.2, n))
    r = np.abs(rng.normal(0, 2.5, n)) + 0.4
    idx = pd.date_range("2015-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame(
        {"open": close, "high": close + r / 2, "low": close - r / 2, "close": close},
        index=idx,
    )


# ── Kalibrasi ────────────────────────────────────────────────────────────────

def test_kalibrasi_menghasilkan_bin_dan_menyimpan_sampel():
    m = calibrate_from_bars(make_bars_with_spread(), n_bins=10)
    assert len(m.pools) >= 3
    assert m.n_calibration > 0
    assert all(len(p) > 0 for p in m.pools)


def test_kalibrasi_menolak_tanpa_kolom_spread():
    df = make_bars_without_spread(500)
    with pytest.raises(ValueError, match="spread"):
        calibrate_from_bars(df)


def test_kalibrasi_menolak_sampel_terlalu_kecil():
    with pytest.raises(ValueError, match="layak"):
        calibrate_from_bars(make_bars_with_spread(100), n_bins=10)


def test_bar_berspread_nol_dibuang_dari_kalibrasi():
    """Spread nol pada data lama adalah kerusakan, bukan perdagangan gratis.

    Membiarkannya masuk akan menarik median turun -- inilah yang membuat
    bars_h4.csv 2014-2016 tidak bisa dipakai apa adanya (CLAUDE.md).
    """
    df = make_bars_with_spread(3000)
    df.iloc[:900, df.columns.get_loc("spread")] = 0.0
    m = calibrate_from_bars(df, n_bins=5)
    assert np.concatenate(m.pools).min() > 0


# ── Sifat distribusi: alasan modul ini ada ───────────────────────────────────

def test_median_hasil_mendekati_median_kalibrasi():
    src = make_bars_with_spread(5000)
    m = calibrate_from_bars(src, n_bins=10)
    hasil = m.sample(make_bars_without_spread(4000))
    assert hasil.median() == pytest.approx(src["spread"].median(), rel=0.10)


def test_ekor_ikut_terbawa_tidak_hilang():
    """INTI MODUL INI: konstanta datar akan gagal tes ini.

    Biaya ekor -- spread melonjak saat likuiditas tipis -- adalah yang
    disembunyikan oleh konstanta 0,26 dan yang paling menentukan hasil, karena
    lonjakan itu terjadi persis saat sistem tren masuk.
    """
    src = make_bars_with_spread(6000)
    m = calibrate_from_bars(src, n_bins=10)
    hasil = m.sample(make_bars_without_spread(5000))
    assert hasil.max() > 3.0 * hasil.median(), "ekor hilang -- model jadi konstanta"
    assert hasil.max() >= 0.5 * src["spread"].max()


def test_hasil_tidak_pernah_negatif_atau_nol():
    m = calibrate_from_bars(make_bars_with_spread(4000), n_bins=8)
    assert (m.sample(make_bars_without_spread(2000)) > 0).all()


def test_bar_lebih_bergejolak_rata_rata_lebih_mahal():
    """Efeknya lemah di data nyata (r=0,21) tapi arahnya harus benar."""
    src = make_bars_with_spread(8000)
    m = calibrate_from_bars(src, n_bins=10)
    df = make_bars_without_spread(6000)
    s = m.sample(df)
    vol = relative_range(df)
    tenang = s[vol <= vol.quantile(0.25)].mean()
    gejolak = s[vol >= vol.quantile(0.75)].mean()
    assert gejolak > tenang


# ── Reproduktibilitas ────────────────────────────────────────────────────────

def test_seed_sama_menghasilkan_deret_identik():
    """Backtest wajib bisa direproduksi; model stokastik tanpa ini tidak layak pakai."""
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    df = make_bars_without_spread(1500)
    assert m.sample(df, seed=42).equals(m.sample(df, seed=42))


def test_seed_berbeda_menghasilkan_deret_berbeda():
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    df = make_bars_without_spread(1500)
    assert not m.sample(df, seed=1).equals(m.sample(df, seed=2))


# ── Perlindungan terhadap data nyata ─────────────────────────────────────────

def test_apply_to_menolak_menimpa_spread_nyata():
    """Data nyata selalu menang atas data model."""
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    with pytest.raises(ValueError, match="sudah punya kolom spread"):
        m.apply_to(make_bars_with_spread(500))


def test_apply_to_mengisi_bar_tanpa_spread():
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    out = m.apply_to(make_bars_without_spread(800))
    assert "spread" in out.columns
    assert out["spread"].notna().all()
    assert len(out) == 800


def test_apply_to_tidak_mengubah_dataframe_asli():
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    df = make_bars_without_spread(500)
    m.apply_to(df)
    assert "spread" not in df.columns


# ── Kekukuhan ────────────────────────────────────────────────────────────────

def test_volatilitas_di_luar_rentang_kalibrasi_dijepit_bukan_error():
    """Data 2009 bisa jauh lebih bergejolak dari data kalibrasi 2024."""
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    df = make_bars_without_spread(600)
    df["high"] = df["close"] + 500.0      # jauh melampaui rentang kalibrasi
    df["low"] = df["close"] - 500.0
    s = m.sample(df)
    assert s.notna().all() and (s > 0).all()


def test_bar_datar_tidak_membuat_nan():
    m = calibrate_from_bars(make_bars_with_spread(3000), n_bins=8)
    df = make_bars_without_spread(300)
    df["high"] = df["close"]
    df["low"] = df["close"]
    assert m.sample(df).notna().all()


def test_summary_melaporkan_rasio_ekor():
    m = calibrate_from_bars(make_bars_with_spread(5000), n_bins=10)
    s = m.summary()
    assert s["tail_ratio_max_median"] > 3.0
    assert s["median_points"] > 0
    assert s["n_calibration"] > 0


def test_model_belum_dikalibrasi_ditolak():
    kosong = SpreadModel(edges=np.array([0.0, 1.0]), pools=[], source="", n_calibration=0)
    with pytest.raises(ValueError, match="belum dikalibrasi"):
        kosong.sample(make_bars_without_spread(100))
