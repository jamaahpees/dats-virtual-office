"""Jalur A, Komponen C — rezim intermarket dari DXY.

Paket ini TIDAK BOLEH mengimpor apa pun dari bot.quant (aturan arsitektur #1).
Karena itu perhitungan rezim di sini ditulis ulang secara mandiri (rolling
mean/std) dan sengaja TIDAK memakai indikator di bot/quant/indicators.py, walau
bentuknya mirip. Duplikasi kecil ini adalah harga dari pemisahan dua jalur —
dan pemisahan itu yang membuat perbandingan empat skenario punya arti.

Kenapa DXY, bukan US10Y:
    Emas berkorelasi negatif dengan *real yield*, jadi US10Y adalah proksi yang
    lebih tepat secara teori. Broker ini tidak punya satu pun simbol obligasi
    atau yield (0 dari 356 simbol, diverifikasi 2026-09-05), jadi US10Y mustahil.
    DXY tersedia (`DXYm`) dan dasarnya tetap ekonomis: emas dihargakan dalam
    dolar, sehingga dolar kuat menekan harga emas. Kompromi ini dicatat terbuka,
    bukan disamarkan sebagai pilihan pertama.

Kenapa komponen ini penting untuk desain:
    Komponen A (kejutan makro) hanya hidup di sekitar rilis dan meluruh dalam
    hitungan hari. Komponen B (COT) mingguan dan pada data kita tidak signifikan.
    Tanpa Komponen C, `confidence` Jalur A nol di sebagian besar bar, sehingga
    `gate` merosot menjadi identik dengan `veto_only` — persis yang terjadi pada
    backtest v0.6. DXY berdenyut di setiap bar M15, jadi ia memberi Jalur A satu
    komponen yang kontinu.

Dua aturan yang ditegakkan di modul ini:
    1. Tanda koefisien TIDAK dihardcode. Sama seperti beta event-study, arah
       hubungan DXY→emas diestimasi dari data latih. Bila datanya berkata dolar
       kuat menaikkan emas, itulah yang dipakai.
    2. Skor rezim selalu dari bar TERTUTUP (`.shift(1)`, aturan arsitektur #4).
       Bar DXY berlabel T baru selesai pada T+15 menit, jadi nilainya tidak boleh
       dipakai untuk keputusan pada T.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from bot.config import FundamentalConfig

__all__ = [
    "IntermarketCoefficient",
    "load_intermarket_bars",
    "regime_score",
    "estimate_intermarket_coefficient",
    "intermarket_bias_series",
    "bias_at",
]


@dataclass(frozen=True)
class IntermarketCoefficient:
    """Hasil regresi return emas ke depan terhadap skor rezim dolar."""

    beta: float
    tstat: float
    n: int
    r_squared: float
    min_tstat: float

    @property
    def significant(self) -> bool:
        return np.isfinite(self.tstat) and abs(self.tstat) >= self.min_tstat

    @property
    def sign(self) -> float:
        """Arah hubungan: +1 atau -1. Nol bila beta tidak berhingga."""
        if not np.isfinite(self.beta) or self.beta == 0.0:
            return 0.0
        return 1.0 if self.beta > 0 else -1.0


def load_intermarket_bars(path) -> pd.DataFrame:
    """Muat CSV bar (keluaran scripts/fetch_dxy.py) berindeks waktu UTC."""
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df.index = pd.to_datetime(df.index, utc=True)
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()
    if "close" not in df.columns:
        raise ValueError("kolom 'close' tidak ditemukan di data intermarket")
    return df


def regime_score(close: pd.Series, cfg: FundamentalConfig) -> pd.Series:
    """Skor rezim dolar pada rentang -1..+1, satu nilai per bar.

    Definisinya adalah z-score posisi harga terhadap rerata bergeraknya sendiri,
    dinormalisasi volatilitas periode yang sama lalu dipangkas:

        z(t) = (close(t) - mean_N(t)) / std_N(t)
        skor(t) = clip(z(t), -k, +k) / k

    Normalisasi volatilitas membuat skor sebanding antar periode tenang dan
    bergejolak — tanpa itu, satu pekan bergejolak akan mendominasi seluruh
    kontribusi Komponen C. Pembagian dengan `k` menjaga skor tetap di -1..+1
    sehingga skalanya sepadan dengan komponen lain di build_fundamental_view.

    Keluaran DIGESER satu bar (`.shift(1)`): nilai berlabel T hanya memakai bar
    yang sudah tertutup sebelum T.
    """
    if not isinstance(close.index, pd.DatetimeIndex):
        raise ValueError("close harus berindeks DatetimeIndex (UTC)")

    window = int(cfg.intermarket_window_bars)
    if window < 2:
        raise ValueError("intermarket_window_bars minimal 2")

    mean = close.rolling(window, min_periods=window).mean()
    std = close.rolling(window, min_periods=window).std(ddof=0)

    with np.errstate(divide="ignore", invalid="ignore"):
        z = (close - mean) / std.where(std > 0)

    k = max(float(cfg.z_clip), 1e-9)
    score = (z.clip(-k, k) / k).shift(1)
    return score.rename("intermarket_regime")


def _align_to(source: pd.Series, target_index: pd.DatetimeIndex) -> pd.Series:
    """Ambil nilai `source` terakhir yang berlaku pada tiap titik `target_index`.

    Pencarian selalu MUNDUR (method='ffill'), jadi tidak pernah memakai nilai dari
    masa depan. Simbol DXY dan emas punya jam perdagangan yang tidak persis sama,
    sehingga penyelarasan indeks langsung akan menghasilkan banyak NaN.
    """
    idx = source.index.get_indexer(target_index, method="ffill")
    values = np.where(idx >= 0, source.to_numpy(dtype=float)[idx], np.nan)
    return pd.Series(values, index=target_index, name=source.name)


def estimate_intermarket_coefficient(
    regime: pd.Series,
    gold_close: pd.Series,
    cfg: FundamentalConfig,
    horizon_bars: int = 16,
    min_observations: int = 30,
) -> IntermarketCoefficient | None:
    """Regresi OLS return emas ke depan terhadap skor rezim dolar.

        r_emas[t -> t+h] = alpha + beta * skor_rezim(t) + eps

    HANYA boleh dipanggil dengan `gold_close` periode LATIH. Memakai seluruh data
    lalu membacktest pada data yang sama adalah look-ahead bias sisi parameter.

    Sampel diambil TIDAK BERTUMPANG TINDIH (satu observasi tiap `horizon_bars`).
    Jendela yang bertumpang tindih membuat residu berkorelasi kuat dan menggelem-
    bungkan t-stat — persis kesalahan yang membuat hubungan lemah tampak
    signifikan. Ini mengurangi jumlah observasi, dan itu memang harganya.

    Kembalikan None bila datanya tidak cukup; koefisien yang tidak signifikan
    tetap dikembalikan (dengan `significant == False`) supaya pemanggil bisa
    melaporkan angkanya, sama seperti tabel diagnostik beta event-study.
    """
    if regime.empty or gold_close.empty or horizon_bars < 1:
        return None

    prices = gold_close.copy()
    prices.index = pd.to_datetime(prices.index, utc=True)
    if not prices.index.is_monotonic_increasing:
        prices = prices.sort_index()

    x_full = _align_to(regime, prices.index)
    y_full = prices.shift(-horizon_bars) / prices - 1.0

    sample = pd.DataFrame({"x": x_full, "y": y_full}).iloc[::horizon_bars]
    sample = sample.dropna()

    if len(sample) < min_observations:
        return None

    x = sample["x"].to_numpy(dtype=float)
    y = sample["y"].to_numpy(dtype=float)

    x_mean, y_mean = x.mean(), y.mean()
    sxx = ((x - x_mean) ** 2).sum()
    if sxx <= 0:
        return None

    beta = ((x - x_mean) * (y - y_mean)).sum() / sxx
    alpha = y_mean - beta * x_mean
    resid = y - (alpha + beta * x)

    dof = len(x) - 2
    sse = float((resid**2).sum())
    if dof <= 0 or sse <= 0:
        return None

    se_beta = np.sqrt((sse / dof) / sxx)
    tstat = beta / se_beta if se_beta > 0 else float("nan")

    sst = float(((y - y_mean) ** 2).sum())
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")

    return IntermarketCoefficient(
        beta=float(beta),
        tstat=float(tstat),
        n=len(x),
        r_squared=float(r2),
        min_tstat=float(cfg.intermarket_min_tstat),
    )


def intermarket_bias_series(
    regime: pd.Series,
    coefficient: IntermarketCoefficient | None,
) -> pd.Series:
    """Ubah skor rezim menjadi bias arah emas pada rentang -1..+1.

        bias(t) = sign(beta) * skor_rezim(t)

    Hanya TANDA beta yang dipakai, bukan besarnya. Besar beta di sini tidak
    sebanding dengan beta event-study — regresornya beda satuan dan beda horizon
    — jadi memakainya sebagai bobot berarti membandingkan dua hal yang tidak
    setara. Besaran bias sepenuhnya berasal dari skor rezim yang sudah ternorma-
    lisasi, dan arahnya sepenuhnya dari data.

    Bila koefisien tidak ada atau tidak signifikan, seluruh deret bernilai NaN —
    artinya Komponen C dianggap tidak tersedia, dan build_fundamental_view akan
    menurunkan confidence sesuai aturan.
    """
    if coefficient is None or not coefficient.significant:
        return pd.Series(np.nan, index=regime.index, name="intermarket_bias")
    return (regime * coefficient.sign).clip(-1.0, 1.0).rename("intermarket_bias")


def bias_at(series: pd.Series, as_of: datetime | pd.Timestamp) -> float | None:
    """Nilai bias yang berlaku pada `as_of` — bar tertutup terakhir <= as_of.

    Kembalikan None bila belum ada nilai (mis. masih di dalam periode warmup
    rolling window) atau nilainya NaN. None berarti "Komponen C tidak tersedia
    pada bar ini", bukan "biasnya nol".
    """
    if series is None or len(series) == 0:
        return None

    ts = pd.Timestamp(as_of)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")

    pos = series.index.searchsorted(ts, side="right") - 1
    if pos < 0:
        return None

    value = series.iloc[pos]
    if value is None or not np.isfinite(value):
        return None
    return float(value)
