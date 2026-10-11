"""Pola candlestick. Fungsi murni atas DataFrame OHLC — tidak menyentuh API MT5.

Setiap fungsi mengembalikan Series boolean (atau DataFrame berkolom boolean)
sejajar dengan indeks masukan. Sama seperti `indicators.py`, pemanggil yang
bertanggung jawab menerapkan `.shift(1)` agar hanya bar TERTUTUP yang dipakai
(aturan arsitektur #4).

MENGAPA AMBANGNYA EKSPLISIT, BUKAN TERSEMBUNYI
-----------------------------------------------
Definisi pola candlestick di literatur hampir selalu kualitatif — "badan kecil",
"sumbu panjang", "menelan sepenuhnya". Menerjemahkannya ke kode menuntut angka,
dan setiap angka itu adalah parameter yang bisa dioptimasi. Karena itu semuanya
diangkat menjadi argumen dengan nilai default yang disebutkan alasannya, bukan
konstanta yang terkubur di dalam badan fungsi. Pembaca berikutnya harus bisa
melihat berapa derajat kebebasan yang sebenarnya dibawa modul ini.

Ambang default di sini adalah konvensi umum, **bukan hasil kalibrasi** pada data
proyek. Menyetelnya berarti mencari, dan pencarian wajib dicatat di
`reports/trial_log.csv`.

PERINGATAN NILAI PREDIKTIF
--------------------------
Pola candlestick berasal dari pasar beras Jepang abad ke-18 dan bukti statistik
modernnya lemah — terutama pada instrumen 24 jam tanpa lelang pembukaan/penutupan
harian yang jelas seperti XAUUSD spot. Modul ini menyediakan deteksinya sebagai
perkakas; ia tidak menyatakan bahwa polanya punya edge. Bukti untuk itu harus
datang dari event study seperti yang sudah dipakai untuk kalender makro
(`bot/news/event_study.py`), bukan dari keyakinan bahwa polanya terkenal.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = [
    "body", "upper_shadow", "lower_shadow", "candle_range", "is_bullish",
    "engulfing", "hammer", "shooting_star", "marubozu", "doji",
    "detect_all",
]


# ─────────────────────────────────────────────────────────────────────────────
# Primitif geometri lilin — dipakai ulang oleh seluruh deteksi pola
# ─────────────────────────────────────────────────────────────────────────────

def body(df: pd.DataFrame) -> pd.Series:
    """Tinggi badan lilin (selalu ≥ 0)."""
    return (df["close"] - df["open"]).abs()


def candle_range(df: pd.DataFrame) -> pd.Series:
    """Rentang penuh high−low. Nol pada bar yang benar-benar datar."""
    return df["high"] - df["low"]


def upper_shadow(df: pd.DataFrame) -> pd.Series:
    return df["high"] - df[["open", "close"]].max(axis=1)


def lower_shadow(df: pd.DataFrame) -> pd.Series:
    return df[["open", "close"]].min(axis=1) - df["low"]


def is_bullish(df: pd.DataFrame) -> pd.Series:
    """Lilin naik. Bar dengan close == open diperlakukan TIDAK bullish.

    Pilihan itu disengaja: doji sempurna tidak punya arah, dan memasukkannya ke
    salah satu sisi akan menciptakan sinyal arah dari bar yang justru menyatakan
    ketidakpastian.
    """
    return df["close"] > df["open"]


def _safe_range(df: pd.DataFrame) -> pd.Series:
    """Rentang dengan nol diganti NaN, supaya rasio tidak meledak jadi inf."""
    return candle_range(df).replace(0.0, np.nan)


# ─────────────────────────────────────────────────────────────────────────────
# Pola
# ─────────────────────────────────────────────────────────────────────────────

def engulfing(df: pd.DataFrame, min_body_ratio: float = 1.0) -> pd.DataFrame:
    """Bullish/Bearish Engulfing — badan lilin menelan badan lilin sebelumnya.

    Dipakai definisi BADAN lawan BADAN (open/close), bukan rentang lawan rentang.
    Ini definisi klasik Nison; varian yang menuntut high/low ikut tertelan jauh
    lebih jarang muncul dan bukan yang dimaksud istilah aslinya.

    min_body_ratio : badan sekarang harus minimal sekian kali badan sebelumnya.
                     1,0 = cukup menelan; menaikkannya menuntut penelanan yang
                     lebih meyakinkan dan mengurangi jumlah sinyal.
    """
    o, c = df["open"], df["close"]
    po, pc = o.shift(1), c.shift(1)
    b, pb = body(df), body(df).shift(1)

    cukup_besar = b >= min_body_ratio * pb
    prev_bear = pc < po
    prev_bull = pc > po

    # Badan sekarang menutupi seluruh rentang badan sebelumnya.
    menelan_naik = (c > o) & (o <= pc) & (c >= po)
    menelan_turun = (c < o) & (o >= pc) & (c <= po)

    return pd.DataFrame({
        "bullish_engulfing": (menelan_naik & prev_bear & cukup_besar).fillna(False),
        "bearish_engulfing": (menelan_turun & prev_bull & cukup_besar).fillna(False),
    }, index=df.index)


def hammer(
    df: pd.DataFrame,
    max_body_pct: float = 0.35,
    min_lower_pct: float = 0.50,
    max_upper_pct: float = 0.15,
) -> pd.Series:
    """Hammer — badan kecil di bagian atas, sumbu bawah panjang.

    Semua ambang dinyatakan sebagai fraksi RENTANG lilin, bukan satuan harga,
    supaya definisinya tidak berubah makna saat dipakai pada instrumen dengan
    tingkat harga berbeda (syarat multi-instrumen, RENCANA.md §1.3).

    Fungsi ini TIDAK memeriksa apakah ada tren turun sebelumnya. Hammer secara
    tradisional hanya bermakna sebagai pola pembalikan di dasar tren; konteks itu
    sengaja diserahkan ke pemanggil supaya definisi bentuk dan definisi konteks
    tidak tercampur dalam satu fungsi yang sulit diuji.
    """
    rng = _safe_range(df)
    return (
        (body(df) / rng <= max_body_pct)
        & (lower_shadow(df) / rng >= min_lower_pct)
        & (upper_shadow(df) / rng <= max_upper_pct)
    ).fillna(False)


def shooting_star(
    df: pd.DataFrame,
    max_body_pct: float = 0.35,
    min_upper_pct: float = 0.50,
    max_lower_pct: float = 0.15,
) -> pd.Series:
    """Shooting Star — cerminan vertikal Hammer: sumbu ATAS yang panjang.

    Catatan yang sama seperti `hammer`: konteks tren tidak diperiksa di sini.
    """
    rng = _safe_range(df)
    return (
        (body(df) / rng <= max_body_pct)
        & (upper_shadow(df) / rng >= min_upper_pct)
        & (lower_shadow(df) / rng <= max_lower_pct)
    ).fillna(False)


def marubozu(df: pd.DataFrame, max_shadow_pct: float = 0.05) -> pd.DataFrame:
    """Marubozu — lilin nyaris tanpa sumbu; tekanan satu arah sepanjang bar.

    max_shadow_pct : batas atas TIAP sumbu sebagai fraksi rentang. 0,05 berarti
                     badan menempati minimal 90% rentang.

    Bar datar sempurna (high == low) bukan Marubozu meskipun sumbunya nol —
    ia tidak punya tekanan arah sama sekali — dan disingkirkan lewat `_safe_range`
    yang menjadikannya NaN, lalu `.fillna(False)`.
    """
    rng = _safe_range(df)
    tanpa_sumbu = (
        (upper_shadow(df) / rng <= max_shadow_pct)
        & (lower_shadow(df) / rng <= max_shadow_pct)
    )
    bull = is_bullish(df)
    return pd.DataFrame({
        "bullish_marubozu": (tanpa_sumbu & bull).fillna(False),
        "bearish_marubozu": (tanpa_sumbu & (df["close"] < df["open"])).fillna(False),
    }, index=df.index)


def doji(df: pd.DataFrame, max_body_pct: float = 0.05) -> pd.Series:
    """Doji — badan praktis nol; pembeli dan penjual berakhir seimbang.

    Bukan bagian dari daftar kurikulum, tetapi dimasukkan karena ia pasangan
    alami Marubozu (dua ujung ekstrem dari rasio badan-terhadap-rentang) dan
    karena beberapa pola lanjutan memerlukannya sebagai bahan.
    """
    return (body(df) / _safe_range(df) <= max_body_pct).fillna(False)


def detect_all(df: pd.DataFrame) -> pd.DataFrame:
    """Jalankan seluruh deteksi pola dengan ambang default, satu kolom per pola.

    Berguna untuk eksplorasi dan pelaporan. JANGAN dipakai untuk memilih pola
    mana yang "paling bagus" pada data lalu memakainya sebagai sinyal — itu
    pemindaian, dan tiap kolom di sini adalah satu trial yang wajib dicatat.
    """
    out = pd.DataFrame(index=df.index)
    out = out.join(engulfing(df))
    out["hammer"] = hammer(df)
    out["shooting_star"] = shooting_star(df)
    out = out.join(marubozu(df))
    out["doji"] = doji(df)
    return out
