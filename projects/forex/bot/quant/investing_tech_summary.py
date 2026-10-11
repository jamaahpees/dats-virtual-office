"""Modul Perhitungan Analisis Teknikal Komprehensif (Investing.com Style).

Fungsi murni kuantitatif tanpa menyentuh API MT5 dan tanpa look-ahead bias
(indikator dihitung dari bar tertutup atau menggunakan shift yang konsisten).

Menyediakan:
1. 12 Indikator Teknikal:
   RSI(14), STOCH(9,6), STOCHRSI(14), MACD(12,26), ADX(14), Williams %R,
   CCI(14), ATR(14), Highs/Lows(14), Ultimate Oscillator, ROC, Bull/Bear Power(13)
2. Moving Averages (12 nilai: SMA & EMA 5, 10, 20, 50, 100, 200)
3. Pivot Points 5 metode (Klasik, Fibonacci, Camarilla, Woodie's, DeMark's)
4. Multi-Timeframe Summary Matrix (1m, 5m, 15m, 30m, 1h, 5h, 1D, 1W, 1M)
5. Gauge Speedometer Values (sudut jarum & skor konfluensi)
"""

from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from bot.quant.indicators import (
    adx,
    atr,
    cci,
    ema,
    macd,
    plus_minus_di,
    roc,
    rsi,
    sma,
    stochastic,
    williams_r,
)
from bot.quant.levels import pivot_points


# ─────────────────────────────────────────────────────────────────────────────
# 1. Perhitungan Indikator Spesifik
# ─────────────────────────────────────────────────────────────────────────────

def calc_stoch_rsi(series: pd.Series, rsi_period: int = 14, stoch_period: int = 14, k_smooth: int = 3, d_smooth: int = 3) -> pd.DataFrame:
    """StochRSI: Stochastic dari nilai RSI."""
    rsi_s = rsi(series, rsi_period)
    min_rsi = rsi_s.rolling(stoch_period, min_periods=stoch_period).min()
    max_rsi = rsi_s.rolling(stoch_period, min_periods=stoch_period).max()
    rng = (max_rsi - min_rsi).replace(0.0, np.nan)
    stoch = 100.0 * (rsi_s - min_rsi) / rng
    k = stoch.rolling(k_smooth, min_periods=k_smooth).mean()
    d = k.rolling(d_smooth, min_periods=d_smooth).mean()
    return pd.DataFrame({"stoch_rsi": stoch, "k": k, "d": d}, index=series.index)


def calc_ultimate_oscillator(df: pd.DataFrame, p1: int = 7, p2: int = 14, p3: int = 28) -> pd.Series:
    """Ultimate Oscillator Larry Williams (7, 14, 28)."""
    prev_close = df["close"].shift(1)
    true_low = pd.concat([df["low"], prev_close], axis=1).min(axis=1)
    true_high = pd.concat([df["high"], prev_close], axis=1).max(axis=1)
    bp = df["close"] - true_low
    tr = true_high - true_low
    safe_tr = tr.replace(0.0, np.nan)

    avg1 = bp.rolling(p1).sum() / safe_tr.rolling(p1).sum()
    avg2 = bp.rolling(p2).sum() / safe_tr.rolling(p2).sum()
    avg3 = bp.rolling(p3).sum() / safe_tr.rolling(p3).sum()

    uo = 100.0 * (4.0 * avg1 + 2.0 * avg2 + avg3) / 7.0
    return uo


def calc_bull_bear_power(df: pd.DataFrame, period: int = 13) -> pd.DataFrame:
    """Elder-Ray Index: Bull Power & Bear Power."""
    ema_val = ema(df["close"], period)
    bull = df["high"] - ema_val
    bear = df["low"] - ema_val
    return pd.DataFrame({"bull": bull, "bear": bear, "net": bull + bear}, index=df.index)


def calc_highs_lows(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Highs/Lows Oscillator: selisih kedekatan ke High vs Low periode."""
    hh = df["high"].rolling(period).max()
    ll = df["low"].rolling(period).min()
    mid = (hh + ll) / 2.0
    return df["close"] - mid


# ─────────────────────────────────────────────────────────────────────────────
# 2. Sintesis 12 Indikator Teknikal (Investing.com Style)
# ─────────────────────────────────────────────────────────────────────────────

def compute_technical_indicators_table(df: pd.DataFrame) -> dict[str, Any]:
    """Hitung 12 indikator teknikal dengan nilai terkini dan tindakan (Beli/Jual/Netral)."""
    if len(df) < 50:
        return {"indicators": [], "summary": {"buy": 0, "sell": 0, "neutral": 0, "verdict": "Netral"}}

    close = df["close"]

    # 1. RSI(14)
    rsi_val = float(rsi(close, 14).iloc[-1])
    if rsi_val > 70.0:
        rsi_action = "Beli Berlebih"
    elif rsi_val < 30.0:
        rsi_action = "Jual Berlebih"
    elif rsi_val > 52.0:
        rsi_action = "Beli"
    elif rsi_val < 48.0:
        rsi_action = "Jual"
    else:
        rsi_action = "Netral"

    # 2. STOCH(9,6)
    stoch_df = stochastic(df, k_period=9, d_period=6, smooth_k=3)
    stoch_val = float(stoch_df["k"].iloc[-1])
    stoch_d = float(stoch_df["d"].iloc[-1])
    if stoch_val > 80.0:
        stoch_action = "Beli Berlebih"
    elif stoch_val < 20.0:
        stoch_action = "Jual Berlebih"
    elif stoch_val > stoch_d:
        stoch_action = "Beli"
    elif stoch_val < stoch_d:
        stoch_action = "Jual"
    else:
        stoch_action = "Netral"

    # 3. STOCHRSI(14)
    srsi_df = calc_stoch_rsi(close, 14, 14, 3, 3)
    srsi_val = float(srsi_df["k"].iloc[-1]) if not pd.isna(srsi_df["k"].iloc[-1]) else 50.0
    if srsi_val < 20.0:
        srsi_action = "Jual Berlebih"
    elif srsi_val > 80.0:
        srsi_action = "Beli Berlebih"
    elif srsi_val > 50.0:
        srsi_action = "Beli"
    else:
        srsi_action = "Jual"

    # 4. MACD(12,26)
    macd_df = macd(close, 12, 26, 9)
    macd_val = float(macd_df["macd"].iloc[-1])
    macd_hist = float(macd_df["histogram"].iloc[-1])
    if macd_hist > 0.005:
        macd_action = "Beli"
    elif macd_hist < -0.005:
        macd_action = "Jual"
    else:
        macd_action = "Netral"

    # 5. ADX(14)
    adx_val = float(adx(df, 14).iloc[-1])
    di_df = plus_minus_di(df, 14)
    plus_val = float(di_df["plus_di"].iloc[-1])
    minus_val = float(di_df["minus_di"].iloc[-1])
    if adx_val >= 20.0:
        adx_action = "Beli" if plus_val > minus_val else "Jual"
    else:
        adx_action = "Netral"

    # 6. Williams %R
    wr_val = float(williams_r(df, 14).iloc[-1])
    if wr_val > -20.0:
        wr_action = "Beli Berlebih"
    elif wr_val < -80.0:
        wr_action = "Jual Berlebih"
    elif wr_val > -50.0:
        wr_action = "Beli"
    else:
        wr_action = "Jual"

    # 7. CCI(14)
    cci_val = float(cci(df, 14).iloc[-1])
    if cci_val > 100.0:
        cci_action = "Beli"
    elif cci_val < -100.0:
        cci_action = "Jual"
    elif cci_val > 0.0:
        cci_action = "Beli"
    elif cci_val < 0.0:
        cci_action = "Jual"
    else:
        cci_action = "Netral"

    # 8. ATR(14)
    atr_series = atr(df, 14)
    atr_val = float(atr_series.iloc[-1])
    atr_mean = float(atr_series.tail(30).mean())
    if atr_val > atr_mean * 1.15:
        atr_action = "Volatilitas Tinggi"
    elif atr_val < atr_mean * 0.85:
        atr_action = "Volatilitas Kurang"
    else:
        atr_action = "Volatilitas Normal"

    # 9. Highs/Lows(14)
    hl_val = float(calc_highs_lows(df, 14).iloc[-1])
    if hl_val > 0.5:
        hl_action = "Beli"
    elif hl_val < -0.5:
        hl_action = "Jual"
    else:
        hl_action = "Netral"

    # 10. Ultimate Oscillator
    uo_val = float(calc_ultimate_oscillator(df).iloc[-1])
    if uo_val > 70.0:
        uo_action = "Beli Berlebih"
    elif uo_val < 30.0:
        uo_action = "Jual Berlebih"
    elif uo_val > 52.0:
        uo_action = "Beli"
    elif uo_val < 48.0:
        uo_action = "Jual"
    else:
        uo_action = "Netral"

    # 11. ROC
    roc_val = float(roc(close, 14).iloc[-1])
    if roc_val > 0.05:
        roc_action = "Beli"
    elif roc_val < -0.05:
        roc_action = "Jual"
    else:
        roc_action = "Netral"

    # 12. Bull/Bear Power(13)
    bb_df = calc_bull_bear_power(df, 13)
    bb_val = float(bb_df["net"].iloc[-1])
    if bb_val > 0.5:
        bb_action = "Beli"
    elif bb_val < -0.5:
        bb_action = "Jual"
    else:
        bb_action = "Netral"

    indicators = [
        {"name": "RSI(14)", "value": round(rsi_val, 3), "action": rsi_action},
        {"name": "STOCH(9,6)", "value": round(stoch_val, 3), "action": stoch_action},
        {"name": "STOCHRSI(14)", "value": round(srsi_val, 3), "action": srsi_action},
        {"name": "MACD(12,26)", "value": round(macd_val, 3), "action": macd_action},
        {"name": "ADX(14)", "value": round(adx_val, 3), "action": adx_action},
        {"name": "Williams %R", "value": round(wr_val, 3), "action": wr_action},
        {"name": "CCI(14)", "value": round(cci_val, 4), "action": cci_action},
        {"name": "ATR(14)", "value": round(atr_val, 3), "action": atr_action},
        {"name": "Highs/Lows(14)", "value": round(hl_val, 4), "action": hl_action},
        {"name": "Ultimate Oscillator", "value": round(uo_val, 3), "action": uo_action},
        {"name": "ROC", "value": round(roc_val, 3), "action": roc_action},
        {"name": "Bull/Bear Power(13)", "value": round(bb_val, 4), "action": bb_action},
    ]

    # Hitung Rekapitulasi Sinyal
    n_buy = sum(1 for item in indicators if "Beli" in item["action"] and "Berlebih" not in item["action"])
    n_sell = sum(1 for item in indicators if "Jual" in item["action"] and "Berlebih" not in item["action"])
    # Jual Berlebih biasanya potensi pantulan bullish, Beli Berlebih potensi koreksi bearish
    n_buy += sum(1 for item in indicators if item["action"] == "Jual Berlebih")
    n_sell += sum(1 for item in indicators if item["action"] == "Beli Berlebih")
    n_neutral = len(indicators) - n_buy - n_sell

    if n_sell >= 8:
        verdict = "Sangat Jual"
    elif n_sell >= 6:
        verdict = "Jual"
    elif n_buy >= 8:
        verdict = "Sangat Beli"
    elif n_buy >= 6:
        verdict = "Beli"
    else:
        verdict = "Netral"

    return {
        "indicators": indicators,
        "summary": {
            "buy": n_buy,
            "sell": n_sell,
            "neutral": n_neutral,
            "verdict": verdict,
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. Tabel Moving Averages (SMA & EMA 5, 10, 20, 50, 100, 200)
# ─────────────────────────────────────────────────────────────────────────────

def compute_moving_averages_table(df: pd.DataFrame) -> dict[str, Any]:
    """Hitung SMA & EMA dari 5 hingga 200 beserta tindakan harga vs MA."""
    periods = [5, 10, 20, 50, 100, 200]
    close_val = float(df["close"].iloc[-1])
    close_series = df["close"]

    rows: list[dict[str, Any]] = []
    n_buy = 0
    n_sell = 0

    for p in periods:
        sma_val = float(sma(close_series, p).iloc[-1]) if len(df) >= p else np.nan
        ema_val = float(ema(close_series, p).iloc[-1]) if len(df) >= p else np.nan

        if not np.isnan(sma_val):
            sma_act = "Beli" if close_val > sma_val else ("Jual" if close_val < sma_val else "Netral")
            if sma_act == "Beli":
                n_buy += 1
            elif sma_act == "Jual":
                n_sell += 1
        else:
            sma_act = "-"

        if not np.isnan(ema_val):
            ema_act = "Beli" if close_val > ema_val else ("Jual" if close_val < ema_val else "Netral")
            if ema_act == "Beli":
                n_buy += 1
            elif ema_act == "Jual":
                n_sell += 1
        else:
            ema_act = "-"

        rows.append({
            "period": f"MA{p}",
            "sma": round(sma_val, 2) if not np.isnan(sma_val) else "-",
            "sma_action": sma_act,
            "ema": round(ema_val, 2) if not np.isnan(ema_val) else "-",
            "ema_action": ema_act,
        })

    total_ma = n_buy + n_sell
    if n_sell >= int(0.75 * total_ma) and total_ma > 0:
        verdict = "Sangat Jual"
    elif n_sell > n_buy:
        verdict = "Jual"
    elif n_buy >= int(0.75 * total_ma) and total_ma > 0:
        verdict = "Sangat Beli"
    elif n_buy > n_sell:
        verdict = "Beli"
    else:
        verdict = "Netral"

    return {
        "rows": rows,
        "summary": {
            "buy": n_buy,
            "sell": n_sell,
            "total": total_ma,
            "verdict": verdict,
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. Tabel Pivot Points (5 Metode)
# ─────────────────────────────────────────────────────────────────────────────

def compute_pivot_points_table(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Hitung level pivot points untuk 5 metode: Klasik, Fibonacci, Camarilla, Woodie, DeMark."""
    methods = [
        ("Klasik", "classic"),
        ("Fibonacci", "fibonacci"),
        ("Camarilla", "camarilla"),
        ("Woodie's", "woodie"),
        ("DeMark's", "demark"),
    ]

    out = []
    for label, m in methods:
        p_df = pivot_points(df, method=m)
        last_row = p_df.iloc[-1]

        def _fmt(val: Any) -> str:
            if val is None or pd.isna(val):
                return "-"
            return f"{float(val):.2f}"

        out.append({
            "name": label,
            "s3": _fmt(last_row.get("s3")),
            "s2": _fmt(last_row.get("s2")),
            "s1": _fmt(last_row.get("s1")),
            "pivot": _fmt(last_row.get("pivot")),
            "r1": _fmt(last_row.get("r1")),
            "r2": _fmt(last_row.get("r2")),
            "r3": _fmt(last_row.get("r3")),
        })

    return out


# ─────────────────────────────────────────────────────────────────────────────
# 5. Speedometer Gauge & Rangkuman Terpadu
# ─────────────────────────────────────────────────────────────────────────────

VERDICT_RANKS = {
    "Sangat Jual": -2,
    "Jual": -1,
    "Netral": 0,
    "Beli": 1,
    "Sangat Beli": 2,
}

VERDICT_ANGLES = {
    "Sangat Jual": -72,
    "Jual": -36,
    "Netral": 0,
    "Beli": 36,
    "Sangat Beli": 72,
}


def compute_gauge_data(ti_summary: dict, ma_summary: dict) -> dict[str, Any]:
    """Hitung data jarum speedometer untuk Rangkuman, Indikator, dan Moving Average."""
    ti_verdict = ti_summary.get("verdict", "Netral")
    ma_verdict = ma_summary.get("verdict", "Netral")

    ti_rank = VERDICT_RANKS.get(ti_verdict, 0)
    ma_rank = VERDICT_RANKS.get(ma_verdict, 0)

    # Bobot rangkuman: rata-rata indikator dan MA
    avg_rank = (ti_rank * 1.0 + ma_rank * 1.5) / 2.5
    if avg_rank <= -1.4:
        overall_verdict = "Sangat Jual"
    elif avg_rank <= -0.4:
        overall_verdict = "Jual"
    elif avg_rank >= 1.4:
        overall_verdict = "Sangat Beli"
    elif avg_rank >= 0.4:
        overall_verdict = "Beli"
    else:
        overall_verdict = "Netral"

    # Konversi rank kontinu ke sudut jarum (-90 derajat s.d. +90 derajat)
    # -2 -> -72 deg, -1 -> -36 deg, 0 -> 0 deg, 1 -> 36 deg, 2 -> 72 deg
    def _rank_to_angle(r: float) -> int:
        clamped = max(-2.0, min(2.0, r))
        return int(clamped * 36.0)

    return {
        "overall": {
            "verdict": overall_verdict,
            "angle": _rank_to_angle(avg_rank),
            "rank": avg_rank,
        },
        "technical_indicators": {
            "verdict": ti_verdict,
            "angle": VERDICT_ANGLES.get(ti_verdict, 0),
            "buy": ti_summary.get("buy", 0),
            "sell": ti_summary.get("sell", 0),
            "neutral": ti_summary.get("neutral", 0),
        },
        "moving_averages": {
            "verdict": ma_verdict,
            "angle": VERDICT_ANGLES.get(ma_verdict, 0),
            "buy": ma_summary.get("buy", 0),
            "sell": ma_summary.get("sell", 0),
            "total": ma_summary.get("total", 12),
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# 6. Multi-Timeframe Matrix (1m, 5m, 15m, 30m, 1h, 5h, 1D, 1W, 1M)
# ─────────────────────────────────────────────────────────────────────────────

TIMEFRAME_LABELS = [
    ("1m", "1 mnt."),
    ("5m", "5 Mnt"),
    ("15m", "15 mnt"),
    ("30m", "30 Mnt"),
    ("1h", "Per Jam"),
    ("5h", "5 Jam"),
    ("1D", "Harian"),
    ("1W", "Mingguan"),
    ("1M", "Bulanan"),
]


def build_investing_technical_analysis(
    ohlc_dict: dict[str, pd.DataFrame | None],
    active_tf: str = "1h",
) -> dict[str, Any]:
    """Bangun seluruh analisis teknikal terstruktur lengkap (Investing.com format)."""
    # 1. Matriks ringkasan multi-timeframe
    mtf_matrix = []
    for tf_key, tf_title in TIMEFRAME_LABELS:
        tf_df = ohlc_dict.get(tf_key)
        if tf_df is not None and len(tf_df) >= 20:
            ti = compute_technical_indicators_table(tf_df)
            ma = compute_moving_averages_table(tf_df)
            g = compute_gauge_data(ti["summary"], ma["summary"])
            v = g["overall"]["verdict"]
        else:
            v = "Netral"
        mtf_matrix.append({
            "key": tf_key,
            "label": tf_title,
            "verdict": v,
            "active": (tf_key == active_tf),
        })

    # 2. Detail untuk active timeframe
    target_df = ohlc_dict.get(active_tf)
    if target_df is None or len(target_df) < 20:
        # Fallback ke timeframe pertama yang tersedia
        for k in ("1h", "15m", "1D", "5m", "1m"):
            if ohlc_dict.get(k) is not None and len(ohlc_dict[k]) >= 20:
                target_df = ohlc_dict[k]
                active_tf = k
                break

    if target_df is None or len(target_df) < 5:
        return {
            "active_tf": active_tf,
            "price": 0.0,
            "mtf_matrix": mtf_matrix,
            "gauges": {},
            "technical_indicators": {"indicators": [], "summary": {}},
            "moving_averages": {"rows": [], "summary": {}},
            "pivot_points": [],
        }

    current_price = float(target_df["close"].iloc[-1])
    ti_table = compute_technical_indicators_table(target_df)
    ma_table = compute_moving_averages_table(target_df)
    pivots = compute_pivot_points_table(target_df)
    gauges = compute_gauge_data(ti_table["summary"], ma_table["summary"])

    return {
        "active_tf": active_tf,
        "price": current_price,
        "mtf_matrix": mtf_matrix,
        "gauges": gauges,
        "technical_indicators": ti_table,
        "moving_averages": ma_table,
        "pivot_points": pivots,
    }


def fetch_investing_tech_data(data_dir: str | None = None) -> dict[str, pd.DataFrame | None]:
    """Muat data bar multi-timeframe dari data disk untuk analisis teknikal.

    Mengumpulkan 9 timeframe: 1m, 5m, 15m, 30m, 1h, 5h, 1D, 1W, 1M.
    M15, 30m, 1h, 5h diturunkan dari data bar M15 lokal.
    1D, 1W, 1M diturunkan dari data harian / D1 lokal.
    1m & 5m membaca m1_live_cache.csv bila tersedia.
    """
    from pathlib import Path
    if data_dir is None:
        p_dir = Path(__file__).resolve().parent.parent.parent / "data"
    else:
        p_dir = Path(data_dir)

    out: dict[str, pd.DataFrame | None] = {
        "1m": None, "5m": None, "15m": None, "30m": None,
        "1h": None, "5h": None, "1D": None, "1W": None, "1M": None,
    }

    # 1. Muat M15
    p_m15 = p_dir / "bars_m15.csv"
    df_m15: pd.DataFrame | None = None
    if p_m15.exists():
        try:
            raw = pd.read_csv(p_m15)
            t_col = "time" if "time" in raw.columns else ("datetime" if "datetime" in raw.columns else raw.columns[0])
            raw[t_col] = pd.to_datetime(raw[t_col], utc=True)
            df_m15 = raw.set_index(t_col).sort_index().tail(4000)
            out["15m"] = df_m15
        except Exception:
            pass

    # 2. Resample 30m, 1h, 5h dari M15
    if df_m15 is not None and len(df_m15) >= 50:
        agg_map = {"open": "first", "high": "max", "low": "min", "close": "last"}
        try:
            out["30m"] = df_m15.resample("30min", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
            out["1h"] = df_m15.resample("1h", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
            out["5h"] = df_m15.resample("5h", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
        except Exception:
            pass

    # 3. Muat D1 & resample 1W, 1M
    p_d1 = p_dir / "bars_xauusd_ext_d1.csv"
    if not p_d1.exists():
        p_d1 = p_dir / "bars_gcf_d1.csv"

    df_d1: pd.DataFrame | None = None
    if p_d1.exists():
        try:
            raw_d = pd.read_csv(p_d1)
            t_col = "datetime" if "datetime" in raw_d.columns else ("time" if "time" in raw_d.columns else raw_d.columns[0])
            raw_d[t_col] = pd.to_datetime(raw_d[t_col], utc=True)
            df_d1 = raw_d.set_index(t_col).sort_index().tail(2000)
            out["1D"] = df_d1
        except Exception:
            pass
    elif df_m15 is not None:
        try:
            agg_map = {"open": "first", "high": "max", "low": "min", "close": "last"}
            out["1D"] = df_m15.resample("1D", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
            df_d1 = out["1D"]
        except Exception:
            pass

    if df_d1 is not None and len(df_d1) >= 20:
        agg_map = {"open": "first", "high": "max", "low": "min", "close": "last"}
        try:
            out["1W"] = df_d1.resample("1W", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
            try:
                out["1M"] = df_d1.resample("1ME", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
            except Exception:
                out["1M"] = df_d1.resample("1M", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
        except Exception:
            pass

    # 4. Muat M1 live cache bila ada
    p_m1 = p_dir / "m1_live_cache.csv"
    if p_m1.exists():
        try:
            raw_m1 = pd.read_csv(p_m1)
            t_col = "datetime" if "datetime" in raw_m1.columns else ("time" if "time" in raw_m1.columns else raw_m1.columns[0])
            raw_m1[t_col] = pd.to_datetime(raw_m1[t_col], utc=True)
            df_m1 = raw_m1.set_index(t_col).sort_index().tail(1000)
            out["1m"] = df_m1
            agg_map = {"open": "first", "high": "max", "low": "min", "close": "last"}
            out["5m"] = df_m1.resample("5min", label="right", closed="right").agg(agg_map).dropna(subset=["close"])
        except Exception:
            pass
    elif df_m15 is not None:
        out["5m"] = df_m15
        out["1m"] = df_m15

    return out
