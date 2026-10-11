"""Level harga: support/resistance, Fibonacci retracement, pivot point.

Fungsi murni atas DataFrame OHLC — tidak menyentuh API MT5.

MENGAPA MODUL INI LEBIH BERGUNA DARIPADA INDIKATOR TAMBAHAN
------------------------------------------------------------
Proyek ini sudah membuktikan lewat 62 trial bahwa menambah indikator ARAH tidak
menghasilkan edge. Level harga menjawab pertanyaan yang berbeda dan belum pernah
digarap: **di mana menaruh SL dan TP**. Saat ini `bot/risk.py` menempatkan SL pada
kelipatan ATR — sepenuhnya buta terhadap struktur harga, sehingga stop bisa jatuh
persis di bawah level yang ramai diperdagangkan.

Itu bukan pertanyaan alpha melainkan pertanyaan eksekusi, dan eksekusi adalah
bagian sistem yang terbukti bekerja. Karena itu modul ini dibangun; ia tidak
menambah derajat kebebasan pada sinyal arah.

BAHAYA LOOK-AHEAD PADA LEVEL SWING
----------------------------------
Support/resistance yang diturunkan dari swing high/low mengandung jebakan yang
sama seperti fraktal Williams: sebuah swing baru bisa DIKENALI setelah beberapa
bar berikutnya terbentuk. Karena itu `swing_levels()` mengembalikan kolom
terkonfirmasi secara terpisah, dan `nearest_levels()` hanya mau menerima yang
terkonfirmasi. Pivot point klasik tidak punya masalah ini karena ia dihitung dari
periode yang SUDAH selesai — itulah alasan ia didahulukan di sini.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.core.contracts import LONG, SHORT

__all__ = [
    "FIB_RATIOS",
    "fibonacci_retracement",
    "fibonacci_extension",
    "pivot_points",
    "swing_levels",
    "nearest_levels",
    "absolute_price_change",
    "rolling_support_resistance",
    "solid_order_blocks",
    "order_block_sl_tp",
]

# Rasio Fibonacci baku. 0,5 bukan rasio Fibonacci sejati tetapi dipertahankan
# karena dipakai luas oleh peserta pasar — dan pada level harga, apa yang
# diperhatikan banyak orang lebih menentukan daripada kemurnian matematisnya.
FIB_RATIOS = (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0)


def fibonacci_retracement(
    swing_high: float, swing_low: float, ratios: tuple[float, ...] = FIB_RATIOS
) -> dict[float, float]:
    """Level retracement antara swing low dan swing high.

    Rasio 0,0 memetakan ke swing_high dan 1,0 ke swing_low, mengikuti konvensi
    platform charting: "retracement 61,8%" berarti harga sudah mundur 61,8% dari
    ayunan, yaitu mendekati titik awalnya.

    Arah ayunan tidak diperiksa — pemanggil boleh menukar kedua argumen untuk
    ayunan turun; hasilnya tetap konsisten karena hanya rentangnya yang dipakai.
    """
    span = swing_high - swing_low
    return {r: swing_high - r * span for r in ratios}


def fibonacci_extension(
    swing_high: float, swing_low: float, ratios: tuple[float, ...] = (1.272, 1.618, 2.618)
) -> dict[float, float]:
    """Proyeksi di LUAR ayunan — dipakai sebagai kandidat target, bukan entri."""
    span = swing_high - swing_low
    return {r: swing_high + (r - 1.0) * span for r in ratios}


def pivot_points(df: pd.DataFrame, method: str = "classic") -> pd.DataFrame:
    """Pivot point floor-trader dari OHLC periode SEBELUMNYA.

    Aman dari look-ahead menurut konstruksinya: seluruh nilai baris i diturunkan
    dari bar i−1 lewat `.shift(1)`, sehingga level untuk hari ini sudah diketahui
    sebelum hari ini dimulai. Inilah sebabnya pivot lebih cocok dipakai bot
    daripada level swing yang butuh konfirmasi.

    method:
        "classic"   P = (H+L+C)/3
        "fibonacci" jarak S/R memakai rasio Fibonacci atas rentang
        "camarilla" rasio rentang 1.1 atas Close
        "woodie"    P = (H+L+2*C)/4 dengan bobot ekstra pada Close
        "demark"    relasi Close vs Open bar sebelumnya
    """
    h, l, c = df["high"].shift(1), df["low"].shift(1), df["close"].shift(1)
    o = df["open"].shift(1) if "open" in df.columns else c
    p = (h + l + c) / 3.0
    rng = h - l

    if method == "classic":
        out = {
            "s3": l - 2.0 * (h - p), "s2": p - rng, "s1": 2.0 * p - h,
            "pivot": p,
            "r1": 2.0 * p - l, "r2": p + rng, "r3": h + 2.0 * (p - l),
        }
    elif method == "fibonacci":
        out = {
            "s3": p - 1.000 * rng, "s2": p - 0.618 * rng, "s1": p - 0.382 * rng,
            "pivot": p,
            "r1": p + 0.382 * rng, "r2": p + 0.618 * rng, "r3": p + 1.000 * rng,
        }
    elif method == "camarilla":
        out = {
            "s3": c - rng * 1.1 / 4.0,
            "s2": c - rng * 1.1 / 6.0,
            "s1": c - rng * 1.1 / 12.0,
            "pivot": p,
            "r1": c + rng * 1.1 / 12.0,
            "r2": c + rng * 1.1 / 6.0,
            "r3": c + rng * 1.1 / 4.0,
        }
    elif method == "woodie":
        p_woodie = (h + l + 2.0 * c) / 4.0
        out = {
            "s3": l - 2.0 * (h - p_woodie),
            "s2": p_woodie - rng,
            "s1": 2.0 * p_woodie - h,
            "pivot": p_woodie,
            "r1": 2.0 * p_woodie - l,
            "r2": p_woodie + rng,
            "r3": h + 2.0 * (p_woodie - l),
        }
    elif method == "demark":
        # DeMark: kondisi Close vs Open bar sebelumnya
        # if C < O: X = H + 2*L + C
        # if C > O: X = 2*H + L + C
        # if C == O: X = H + L + 2*C
        cond_dn = c < o
        cond_up = c > o
        x = np.where(
            cond_dn,
            h + 2.0 * l + c,
            np.where(cond_up, 2.0 * h + l + c, h + l + 2.0 * c),
        )
        x_s = pd.Series(x, index=df.index)
        p_demark = x_s / 4.0
        nan_s = pd.Series(np.nan, index=df.index)
        out = {
            "s3": nan_s,
            "s2": nan_s,
            "s1": x_s / 2.0 - h,
            "pivot": p_demark,
            "r1": x_s / 2.0 - l,
            "r2": nan_s,
            "r3": nan_s,
        }
    else:
        raise ValueError(f"method tidak dikenal: {method!r}")

    return pd.DataFrame(out, index=df.index)


def swing_levels(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Swing high/low: ekstrem lokal dengan `n` bar lebih rendah/tinggi di kedua sisi.

    Kolom `swing_high`/`swing_low` menandai bar pivotnya — berguna untuk
    menggambar, TIDAK boleh dipakai sebagai sinyal karena memerlukan n bar di
    sebelah kanan yang belum ada saat bar itu tertutup.

    Kolom `*_confirmed` sudah digeser n bar dan itulah satu-satunya yang boleh
    masuk logika keputusan. Kolom `last_*_confirmed` membawa harga level tersebut
    maju ke depan (ffill), yaitu bentuk yang biasanya benar-benar dibutuhkan:
    "berapa level swing terakhir yang sudah pasti pada saat ini".
    """
    high, low = df["high"], df["low"]
    is_high = pd.Series(True, index=df.index)
    is_low = pd.Series(True, index=df.index)
    for k in range(1, n + 1):
        is_high &= (high >= high.shift(k)) & (high > high.shift(-k))
        is_low &= (low <= low.shift(k)) & (low < low.shift(-k))

    edge = pd.Series(True, index=df.index)
    edge.iloc[:n] = False
    edge.iloc[-n:] = False
    is_high = (is_high & edge).fillna(False)
    is_low = (is_low & edge).fillna(False)

    # P1: .shift() pada bool Series memasukkan NaN sehingga dtype naik ke object;
    # .fillna(False) tidak menurunkannya. `~col` pada object = NOT Python
    # (-2/-1, selalu truthy) — bug nyata yang termanifestasi di
    # diagnose_swing_structure.py:462. Paksa kembali ke bool eksplisit.
    hc = is_high.shift(n).fillna(False).astype(bool)
    lc = is_low.shift(n).fillna(False).astype(bool)

    return pd.DataFrame({
        "swing_high": is_high,
        "swing_low": is_low,
        "swing_high_confirmed": hc,
        "swing_low_confirmed": lc,
        "last_high_confirmed": high.where(is_high).shift(n).ffill(),
        "last_low_confirmed": low.where(is_low).shift(n).ffill(),
    }, index=df.index)


def rolling_support_resistance(df: pd.DataFrame, window: int = 50) -> pd.DataFrame:
    """Support/resistance sederhana: ekstrem `window` bar TERTUTUP terakhir.

    Memakai `.shift(1)` sebelum rolling sehingga bar berjalan tidak ikut
    menentukan levelnya sendiri — tanpa itu, resistance akan selalu menyentuh
    harga tertinggi hari ini dan tidak pernah bisa ditembus menurut definisi.
    """
    h = df["high"].shift(1).rolling(window, min_periods=window).max()
    l = df["low"].shift(1).rolling(window, min_periods=window).min()
    return pd.DataFrame({
        "resistance": h,
        "support": l,
        "mid": (h + l) / 2.0,
        "width": h - l,
    }, index=df.index)


def nearest_levels(price: float, levels) -> dict[str, float]:
    """Level terdekat di atas dan di bawah harga tertentu.

    Dipakai untuk menempatkan SL/TP pada struktur, bukan pada kelipatan ATR
    semata. Level NaN dibuang; bila tidak ada level di satu sisi, sisi itu
    dikembalikan NaN alih-alih memaksakan nilai yang tidak ada.

    P2: `levels` WAJIB iterable nilai-harga. Dict TOLAK — menerima dict tanpa
    protes lalu memakai KEY-nya (mis. rasio Fibonacci {0,0: 100, ...}) adalah
    "galat dipetakan ke nilai sah". Pemanggil yang punya dict harus memakai
    `.values()` dulu.
    """
    if isinstance(levels, dict):
        raise TypeError(
            "nearest_levels tidak menerima dict (key-nya bukan harga). "
            "Pakai dict.values() atau iterable harga lain."
        )
    arr = np.asarray([v for v in np.ravel(list(levels)) if np.isfinite(v)], dtype=float)
    if arr.size == 0:
        return {"below": float("nan"), "above": float("nan")}
    below = arr[arr < price]
    above = arr[arr > price]
    return {
        "below": float(below.max()) if below.size else float("nan"),
        "above": float(above.min()) if above.size else float("nan"),
    }


def absolute_price_change(series: pd.Series, period: int = 1) -> pd.Series:
    """Perubahan harga absolut dalam satuan harga (bukan persen).

    Dilaporkan terpisah dari return persentase karena keduanya menjawab hal
    berbeda: biaya transaksi (spread, slippage) hidup dalam satuan harga absolut,
    sehingga perbandingan "apakah pergerakan ini cukup besar untuk menutup
    spread" harus dilakukan di satuan ini, bukan di persen.
    """
    return series.diff(period)


def solid_order_blocks(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Ekstraksi solid order block (tubuh lilin, bukan wick) dari swing terkonfirmasi.

    Mengimplementasikan instruksi pemilik:
    "pasang SL TP bukan di puncak HH/LL, tetap block yang solid...
    diturunkan sedikit jika posisi buy dan dikurangi sedikit dari order block yang solid
    agar kita sudah exit sebelum puncak/pantulan".

    Order Block didefinisikan oleh tubuh lilin (candle body) pada bar pivot swing:
    - Supply Block (Bearish Order Block / Resistance):
        supply_top = max(open, close) pada swing high terkonfirmasi
        supply_bottom = min(open, close) pada swing high terkonfirmasi
    - Demand Block (Bullish Order Block / Support):
        demand_top = max(open, close) pada swing low terkonfirmasi
        demand_bottom = min(open, close) pada swing low terkonfirmasi

    Kausal dan bebas look-ahead: bar pivot p baru terkonfirmasi pada p + n,
    sehingga nilai diteruskan ke depan (ffill) mulai bar p + n.
    """
    sw = swing_levels(df, n=n)
    open_arr = df["open"].to_numpy()
    close_arr = df["close"].to_numpy()
    body_high = np.maximum(open_arr, close_arr)
    body_low = np.minimum(open_arr, close_arr)

    b_high_s = pd.Series(body_high, index=df.index)
    b_low_s = pd.Series(body_low, index=df.index)

    is_h = sw["swing_high"]
    is_l = sw["swing_low"]

    return pd.DataFrame(
        {
            "supply_top": b_high_s.where(is_h).shift(n).ffill(),
            "supply_bottom": b_low_s.where(is_h).shift(n).ffill(),
            "demand_top": b_high_s.where(is_l).shift(n).ffill(),
            "demand_bottom": b_low_s.where(is_l).shift(n).ffill(),
            "swing_high_confirmed": sw["swing_high_confirmed"],
            "swing_low_confirmed": sw["swing_low_confirmed"],
        },
        index=df.index,
    )


def order_block_sl_tp(
    price: float,
    direction: int,
    df: pd.DataFrame,
    n: int = 5,
    front_run_buffer: float = 0.050,
    spread_buffer: float = 0.160,
) -> dict[str, float]:
    """Hitung level SL dan TP berbasis Solid Order Block + front-running buffer.

    Mengimplementasikan instruksi pemilik:
    "pasang SL TP bukan di puncak HH/LL, tetap block yang solid...
    diturunkan sedikit jika posisi buy dan dikurangi sedikit dari order block yang solid
    agar kita sudah exit sebelum puncak/pantulan".

    Geometri Level:
    - BUY (LONG):
        TP = nearest_supply_bottom - front_run_buffer
             (exit sebelum menyentuh batas bawah solid resistance block)
        SL = nearest_demand_bottom - spread_buffer
             (proteksi di bawah batas bawah solid support block + toleransi spread)
    - SELL (SHORT):
        TP = nearest_demand_top + front_run_buffer
             (exit sebelum menyentuh batas atas solid support block / pantulan)
        SL = nearest_supply_top + spread_buffer
             (proteksi di atas batas atas solid resistance block + toleransi spread)

    Validasi:
    - Untuk LONG: TP wajib > price dan SL wajib < price.
    - Untuk SHORT: TP wajib < price dan SL wajib > price.
    - Bila tidak ada order block valid di salah satu sisi, kembalikan np.nan pada sisi tersebut.
    """
    if direction not in (LONG, SHORT) or len(df) < 2 * n + 1:
        return {"sl": float("nan"), "tp": float("nan")}

    sw = swing_levels(df, n=n)
    is_h = sw["swing_high"].to_numpy()
    is_l = sw["swing_low"].to_numpy()

    # Hanya pivot yang sudah terkonfirmasi pada bar terakhir df (p + n <= len(df) - 1)
    max_confirmed_idx = len(df) - 1 - n
    if max_confirmed_idx < 0:
        return {"sl": float("nan"), "tp": float("nan")}

    open_arr = df["open"].to_numpy()
    close_arr = df["close"].to_numpy()
    body_high = np.maximum(open_arr, close_arr)
    body_low = np.minimum(open_arr, close_arr)

    h_pivots = [p for p in np.flatnonzero(is_h) if p <= max_confirmed_idx]
    l_pivots = [p for p in np.flatnonzero(is_l) if p <= max_confirmed_idx]

    sl = float("nan")
    tp = float("nan")

    if direction == LONG:
        # TP: target supply block di atas entry (diutamakan batas bawah body)
        cand_tp = [body_low[p] for p in h_pivots if (body_low[p] - front_run_buffer) > price]
        if not cand_tp:
            cand_tp = [body_high[p] for p in h_pivots if (body_high[p] - front_run_buffer) > price]
        if cand_tp:
            target = min(cand_tp) - front_run_buffer
            if target > price:
                tp = target

        # SL: demand block di bawah entry (batas bawah body)
        cand_sl = [body_low[p] for p in l_pivots if (body_low[p] - spread_buffer) < price]
        if cand_sl:
            stop = max(cand_sl) - spread_buffer
            if stop < price:
                sl = stop

    elif direction == SHORT:
        # TP: target demand block di bawah entry (diutamakan batas atas body)
        cand_tp = [body_high[p] for p in l_pivots if (body_high[p] + front_run_buffer) < price]
        if not cand_tp:
            cand_tp = [body_low[p] for p in l_pivots if (body_low[p] + front_run_buffer) < price]
        if cand_tp:
            target = max(cand_tp) + front_run_buffer
            if target < price:
                tp = target

        # SL: supply block di atas entry (batas atas body)
        cand_sl = [body_high[p] for p in h_pivots if (body_high[p] + spread_buffer) > price]
        if cand_sl:
            stop = min(cand_sl) + spread_buffer
            if stop > price:
                sl = stop

    return {"sl": float(sl), "tp": float(tp)}

