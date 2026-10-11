"""Indikator teknikal. Fungsi murni atas DataFrame OHLC — tidak menyentuh API MT5.

Semua fungsi mengembalikan Series sejajar dengan indeks masukan. Pemanggil yang
bertanggung jawab menerapkan .shift(1) agar hanya bar tertutup yang dipakai
(aturan arsitektur #4).

MENGAPA DITULIS SENDIRI, BUKAN MEMAKAI TA-Lib
----------------------------------------------
Kurikulum quant standar memakai TA-Lib. Di sini sengaja tidak: TA-Lib adalah
ekstensi C yang pemasangannya di Windows rapuh, sementara RENCANA.md §2 menetapkan
stack seminimal mungkin karena "tiap dependensi tambahan adalah permukaan kegagalan
baru pada bot yang harus hidup berminggu-minggu tanpa pengawasan". Implementasi
pandas/numpy murni juga bisa dibaca dan diuji baris demi baris — penting untuk
proyek yang sudah pernah kehilangan seluruh hasil backtestnya karena satu bug
look-ahead yang tersembunyi.

PERINGATAN PEMAKAIAN
--------------------
Modul ini adalah PERKAKAS, bukan izin. Menambahkan indikator mana pun di sini ke
dalam `build_technical_view` sebagai sinyal berarti menambah derajat kebebasan yang
bisa dioptimasi, dan setiap konfigurasi yang diuji WAJIB dicatat di
`reports/trial_log.csv` (kumulatif per 2026-09-10: 82). Deflated Sharpe naik seiring
jumlah trial: E[maxSR](82) sudah ≈ 2,46 — naik dari 2,34 saat modul ini ditulis pada
62 trial. Membangun fungsinya gratis; memakainya untuk mencari strategi tidak.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = [
    # Perataan & volatilitas
    "wilder", "ema", "sma", "true_range", "atr", "bollinger",
    # Tren & arah
    "adx", "plus_minus_di", "macd", "parabolic_sar",
    # Osilator momentum
    "rsi", "roc", "stochastic", "cci", "williams_r",
    # Struktur & memori
    "williams_fractals", "hurst_exponent",
]


def wilder(series: pd.Series, period: int) -> pd.Series:
    """Perataan Wilder — dasar ATR dan ADX.

    Setara EMA dengan alpha = 1/period, bukan 2/(period+1) seperti EMA biasa.
    """
    return series.ewm(alpha=1.0 / period, adjust=False).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    """Rata-rata bergerak sederhana.

    Berbeda dari EMA: SMA memberi bobot sama pada seluruh jendela lalu menjatuhkan
    bar tertua sepenuhnya, sehingga ia bisa melompat saat satu bar ekstrem keluar
    dari jendela. EMA meluruh mulus dan tidak punya lompatan itu.
    """
    return series.rolling(period, min_periods=period).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return wilder(true_range(df), period)


def adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average Directional Index (Wilder).

    Dipakai sebagai filter rezim: di bawah ambang, pasar dianggap ranging dan
    strategi trend following tidak diberi izin masuk.
    """
    up_move = df["high"].diff()
    down_move = -df["low"].diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index
    )

    atr_ = wilder(true_range(df), period)
    # Hindari pembagian nol pada bar datar (harga tidak bergerak sama sekali).
    safe_atr = atr_.replace(0.0, np.nan)

    plus_di = 100.0 * wilder(plus_dm, period) / safe_atr
    minus_di = 100.0 * wilder(minus_dm, period) / safe_atr

    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    return wilder(dx.fillna(0.0), period)


def plus_minus_di(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """+DI dan −DI terpisah, komponen pembentuk ADX.

    ADX hanya mengukur KEKUATAN tren tanpa arah. Kedua DI inilah yang membawa
    arahnya: +DI > −DI berarti tekanan naik. Dipisahkan supaya pemakai tidak
    tergoda menyimpulkan arah dari ADX saja.
    """
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index
    )
    safe_atr = wilder(true_range(df), period).replace(0.0, np.nan)
    return pd.DataFrame({
        "plus_di": 100.0 * wilder(plus_dm, period) / safe_atr,
        "minus_di": 100.0 * wilder(minus_dm, period) / safe_atr,
    }, index=df.index)


def bollinger(
    series: pd.Series, period: int = 20, n_std: float = 2.0
) -> pd.DataFrame:
    """Bollinger Bands: pita ±n simpangan baku di sekitar SMA.

    Memakai ddof=0 (simpangan baku populasi) sesuai definisi Bollinger asli.
    Kolom `bandwidth` adalah lebar pita ternormalisasi — proksi volatilitas yang
    sering lebih berguna daripada pitanya sendiri.
    """
    mid = series.rolling(period, min_periods=period).mean()
    sd = series.rolling(period, min_periods=period).std(ddof=0)
    upper, lower = mid + n_std * sd, mid - n_std * sd
    safe_mid = mid.replace(0.0, np.nan)
    return pd.DataFrame({
        "middle": mid,
        "upper": upper,
        "lower": lower,
        "bandwidth": (upper - lower) / safe_mid,
    }, index=series.index)


def macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.DataFrame:
    """MACD — selisih dua EMA, plus garis sinyal dan histogramnya."""
    line = ema(series, fast) - ema(series, slow)
    sig = ema(line, signal)
    return pd.DataFrame(
        {"macd": line, "signal": sig, "histogram": line - sig}, index=series.index
    )


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index dengan perataan Wilder (definisi aslinya).

    Banyak implementasi memakai SMA atas gain/loss dan menghasilkan angka yang
    berbeda dari RSI Wilder. Di sini `wilder()` yang dipakai, konsisten dengan
    ATR/ADX di modul ini.

    Bar datar sempurna membuat rata-rata loss nol; kasus itu dipetakan ke 100
    (jenuh beli penuh) alih-alih membiarkannya menjadi NaN dari pembagian nol.
    """
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = wilder(gain, period)
    avg_loss = wilder(loss, period)
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    return out.where(avg_loss != 0.0, 100.0).where(series.notna())


def roc(series: pd.Series, period: int = 12) -> pd.Series:
    """Rate of Change dalam persen: perubahan relatif terhadap `period` bar lalu."""
    past = series.shift(period).replace(0.0, np.nan)
    return (series - past) / past * 100.0


def stochastic(
    df: pd.DataFrame, k_period: int = 14, d_period: int = 3, smooth_k: int = 3
) -> pd.DataFrame:
    """Stochastic Oscillator (%K cepat, %K halus, %D).

    %K menempatkan close pada rentang high–low `k_period` bar terakhir: 0 berarti
    di dasar rentang, 100 di puncaknya. Rentang datar (high == low) menghasilkan
    pembagian nol dan sengaja dibiarkan NaN, bukan dipaksa ke 50 — nilai tengah
    yang dikarang akan terlihat seperti sinyal netral yang sah.
    """
    ll = df["low"].rolling(k_period, min_periods=k_period).min()
    hh = df["high"].rolling(k_period, min_periods=k_period).max()
    span = (hh - ll).replace(0.0, np.nan)
    k_fast = 100.0 * (df["close"] - ll) / span
    k = k_fast.rolling(smooth_k, min_periods=smooth_k).mean()
    return pd.DataFrame({
        "k_fast": k_fast,
        "k": k,
        "d": k.rolling(d_period, min_periods=d_period).mean(),
    }, index=df.index)


def cci(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """Commodity Channel Index.

    Memakai simpangan absolut rata-rata (bukan simpangan baku) dan konstanta
    0,015 sesuai definisi Lambert, sehingga ±100 mencakup sekitar 70–80% nilai.
    """
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    ma = tp.rolling(period, min_periods=period).mean()
    mad = tp.rolling(period, min_periods=period).apply(
        lambda w: np.abs(w - w.mean()).mean(), raw=True
    )
    return (tp - ma) / (0.015 * mad.replace(0.0, np.nan))


def williams_r(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Williams %R — skala −100 (dasar rentang) sampai 0 (puncak rentang).

    Secara matematis ia adalah %K stochastic yang digeser: %R = %K − 100.
    """
    hh = df["high"].rolling(period, min_periods=period).max()
    ll = df["low"].rolling(period, min_periods=period).min()
    span = (hh - ll).replace(0.0, np.nan)
    return -100.0 * (hh - df["close"]) / span


def parabolic_sar(
    df: pd.DataFrame, af_step: float = 0.02, af_max: float = 0.20
) -> pd.DataFrame:
    """Parabolic SAR (Wilder) — trailing stop yang mempercepat mengikuti tren.

    Ini satu-satunya indikator di modul ini yang REKURSIF: nilai tiap bar
    bergantung pada state bar sebelumnya (arah, extreme point, faktor akselerasi),
    sehingga tidak bisa dinyatakan sebagai operasi rolling dan memang butuh loop.

    Mengembalikan kolom `sar` dan `trend` (+1 naik, −1 turun). Nilai bar pertama
    NaN karena SAR memerlukan minimal satu bar sebelumnya untuk didefinisikan.
    """
    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    n = len(df)
    sar = np.full(n, np.nan)
    trend = np.zeros(n, dtype=int)
    if n < 2:
        return pd.DataFrame({"sar": sar, "trend": trend}, index=df.index)

    # Arah awal ditebak dari bar kedua; SAR akan mengoreksi diri dalam beberapa bar.
    up = high[1] >= high[0]
    ep = high[1] if up else low[1]
    af = af_step
    sar[1] = low[0] if up else high[0]
    trend[1] = 1 if up else -1

    for i in range(2, n):
        prev = sar[i - 1]
        cur = prev + af * (ep - prev)

        if up:
            # SAR tidak boleh masuk ke dalam rentang dua bar terakhir.
            cur = min(cur, low[i - 1], low[i - 2])
            if low[i] < cur:                      # pembalikan ke turun
                up, cur, ep, af = False, ep, low[i], af_step
            elif high[i] > ep:
                ep, af = high[i], min(af + af_step, af_max)
        else:
            cur = max(cur, high[i - 1], high[i - 2])
            if high[i] > cur:                     # pembalikan ke naik
                up, cur, ep, af = True, ep, high[i], af_step
            elif low[i] < ep:
                ep, af = low[i], min(af + af_step, af_max)

        sar[i] = cur
        trend[i] = 1 if up else -1

    return pd.DataFrame({"sar": sar, "trend": trend}, index=df.index)


def williams_fractals(df: pd.DataFrame, n: int = 2) -> pd.DataFrame:
    """Fraktal Williams: pivot lokal dengan `n` bar lebih rendah/tinggi di kedua sisi.

    PERINGATAN LOOK-AHEAD — ini indikator paling berbahaya di modul ini.
    Sebuah fraktal pada bar i baru bisa DIKETAHUI setelah bar i+n tertutup, karena
    definisinya menuntut n bar di sebelah KANAN. Kolom `bull`/`bear` menandai bar
    pivotnya (berguna untuk menggambar), tetapi memakainya langsung sebagai sinyal
    berarti membaca masa depan.

    Kolom `bull_confirmed`/`bear_confirmed` adalah versi yang sudah digeser n bar
    dan itulah SATU-SATUNYA yang boleh masuk ke logika keputusan. Pembedaan ini
    dibuat eksplisit karena proyek ini pernah kehilangan seluruh hasil backtestnya
    akibat look-ahead sejenis (BUKU_PUTIH.md v0.10).
    """
    high, low = df["high"], df["low"]
    is_bear = pd.Series(True, index=df.index)   # puncak lokal
    is_bull = pd.Series(True, index=df.index)   # lembah lokal
    for k in range(1, n + 1):
        is_bear &= (high > high.shift(k)) & (high > high.shift(-k))
        is_bull &= (low < low.shift(k)) & (low < low.shift(-k))
    # Tepi jendela tidak punya cukup tetangga untuk didefinisikan.
    edge = pd.Series(True, index=df.index)
    edge.iloc[:n] = False
    edge.iloc[-n:] = False
    is_bear &= edge
    is_bull &= edge
    return pd.DataFrame({
        "bull": is_bull.fillna(False),
        "bear": is_bear.fillna(False),
        # P1: .shift() memasukkan NaN -> dtype object; .fillna(False) tidak
        # menurunkannya, sehingga `~col` menjadi NOT Python (-1/-2, truthy abadi).
        # Paksa kembali ke bool supaya negasi dan logika AND bekerja benar.
        "bull_confirmed": is_bull.fillna(False).shift(n).fillna(False).astype(bool),
        "bear_confirmed": is_bear.fillna(False).shift(n).fillna(False).astype(bool),
    }, index=df.index)


def hurst_exponent(series: pd.Series, min_lag: int = 2, max_lag: int = 100) -> float:
    """Eksponen Hurst lewat metode rescaled-range sederhana (kemiringan log-log).

    Tafsirannya:
        H > 0,5  deret persisten — tren cenderung berlanjut (trend following)
        H ≈ 0,5  jalan acak — tidak ada memori yang bisa dieksploitasi
        H < 0,5  anti-persisten — cenderung berbalik (mean reversion)

    Nilainya untuk proyek ini bersifat DIAGNOSTIK, bukan sinyal: ia menjawab
    "apakah aset dan timeframe ini pada dasarnya trending atau mean-reverting",
    yaitu pertanyaan yang seharusnya ditanyakan SEBELUM memilih keluarga strategi.
    Kegagalan grid di v0.16 adalah taruhan mean-reversion pada deret yang tidak
    cukup mean-reverting — persis yang diukur besaran ini.

    Mengembalikan NaN bila data kurang dari 2×max_lag; estimasi Hurst pada sampel
    pendek sangat bias dan angka yang dikembalikan akan menyesatkan.
    """
    x = pd.Series(series).dropna().to_numpy(dtype=float)
    if len(x) < 2 * max_lag or max_lag <= min_lag:
        return float("nan")

    lags = np.arange(min_lag, max_lag)
    tau = []
    for lag in lags:
        diff = x[lag:] - x[:-lag]
        sd = float(np.std(diff))
        tau.append(sd if sd > 0 else np.nan)

    tau_arr = np.asarray(tau, dtype=float)
    ok = np.isfinite(tau_arr) & (tau_arr > 0)
    if ok.sum() < 2:
        return float("nan")
    slope = np.polyfit(np.log(lags[ok]), np.log(tau_arr[ok]), 1)[0]
    return float(slope)
