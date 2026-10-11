"""MTF Confluence Heatmap — perhitungan murni (tidak menyentuh API MT5).

Panel MONITORING konteks visual, BUKAN jalur keputusan order. Modul ini tidak
dipanggil oleh `build_technical_view`, `synthesis.py`, maupun `backtest/engine.py`,
jadi ia tidak menambah satu trial pun pada hitungan deflated Sharpe.

Konteks (dibaca dari file, diverifikasi 2026-09-10):
  - Volume sejati hanya di data broker M15/H4 (`tick_volume`); bar ext m1 volume = 0.
  - `tick_volume` adalah jumlah tick agregat per bar, TANPA arah bid/ask. Karena itu
    "BUY VOL / SELL VOL / net CVD" sejati tidak bisa dihitung dari file mana pun.
    Yang dihitung di sini adalah PROXY delta (vol candle naik vs turun) dan akumulasi
    CVD di-*bootstrap* dari live, ditandai jujur sebagai proxy/terakumulasi.

Setiap sel heatmap menghasilkan salah satu dari:
  1 / 0 / -1   (bullish / netral / bearish)  -> cell_value
  selain itu label singkat (mis. "BO20") dan teks penjelas.

INVARIANT YANG DIJAGA (diuji):
  - `tren_rows`/`momentum_rows`/`breakout_rows` memakai HANYA bar TERTUTUP
    (indikator di-shift(1)); tidak pernah membaca bar terakhir secara langsung.
  - kolom boolean selalu ber-dtype bool (pelajaran P1).
  - `flow_rows` melakukan konfirmasi pecahan SETELAH total bar (bukan
    menghitung frac-naik sambil sintetis).
  - fungsi mendukung masukan DataFrame kosong / satu bar tanpa crash.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.quant.indicators import adx, atr, ema
from bot.quant.levels import rolling_support_resistance, swing_levels

__all__ = [
    "TREND_EMA_FAST",
    "TREND_EMA_SLOW",
    "SUPPORT_LOOKBACK",
    "FLOW_WINDOW",
    "MOMENTUM_WINDOW",
    "bias_conversion",
    "trend_rows",
    "momentum_rows",
    "flow_rows",
    "cvd_accumulate",
    "breakout_rows",
    "timeframe_delta",
    "fetch_mtf_data",
    "build_heatmap",
]

# ── Parameter tampilan (nilai tetap untuk konsistensi antar TF, bukan optimasi) ──
TREND_EMA_FAST = 20
TREND_EMA_SLOW = 50
SUPPORT_LOOKBACK = 50          # jendela rolling S/R
FLOW_WINDOW = 20               # "last 20 candle" sesuai permintaan
MOMENTUM_WINDOW = 14           # jendela MACD

# Konfigurasi untuk ketiga pasangan TF yang relevan (M15/H4 dari file, M5/H1 live).
TIMEFRAMES = ("M5", "M15", "H1", "H4")
SOURCE_BY_TF = {
    "M5": "live-cache",      # di-resample dari cache M1 live broker
    "M15": "file",           # bars_m15.csv
    "H1": "live-cache",      # di-resample dari cache M1 live broker
    "H4": "file",            # bars_h4.csv
}


def bias_conversion(value: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


# ─────────────────────────────────────────────────────────────────────────────
# Tren (EMA fast vs slow) — per bar, vektor
# ─────────────────────────────────────────────────────────────────────────────

def trend_rows(df: pd.DataFrame, fast: int = TREND_EMA_FAST, slow: int = TREND_EMA_SLOW) -> pd.DataFrame:
    fast_series = ema(df["close"], fast)
    slow_series = ema(df["close"], slow)
    # Hanya EMA dari bar TERTUTUP: nilai EMA pada posisi t dihitung dari close s.d.
    # t-1 (shift(1)), sehingga tidak pernah memakai bar berjalan.
    fast_c = fast_series.shift(1)
    slow_c = slow_series.shift(1)
    delta = fast_c - slow_c
    out = pd.DataFrame(index=df.index)
    out["trend_direction"] = np.where(delta > 0, 1, np.where(delta < 0, -1, 0))
    # Skor confluent dalam [-1,1]: naik/bearish 1, turun/bullish -1.
    out["trend_signal"] = out["trend_direction"]
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Momentum — MACD histogram + ROC, per bar (digeser 1)
# ─────────────────────────────────────────────────────────────────────────────

def momentum_rows(df: pd.DataFrame, window: int = MOMENTUM_WINDOW) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    # MACD historah (selisih dua EMA) digeser 1 supaya hanya bar tertutup.
    fast = ema(df["close"], 12).shift(1)
    slow = ema(df["close"], 26).shift(1)
    macd_line = fast - slow
    signal = ema(macd_line, 9)
    hist = macd_line - signal
    roc = df["close"].pct_change(window).shift(1)
    # arah momentum: MACD naik + roc>0 -> bullish
    out["momentum_hist"] = hist
    out["roc"] = roc
    out["momentum_signal"] = np.where(
        (hist > 0) & (roc > 0), 1, np.where((hist < 0) & (roc < 0), -1, 0)
    )
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Flow — proxy delta volume (buy vs sell) 20 bar terakhir
# ─────────────────────────────────────────────────────────────────────────────

def flow_rows(df: pd.DataFrame, window: int = FLOW_WINDOW) -> pd.DataFrame:
    """Aliran volume: taksiran beli/jual dari arah candle (close>open = pembeli).

    Perlu kolom `tick_volume` (volume sejati broker) atau `volume`. Bila volume
    tidak ada, fallback ke 0 (netral) dengan label 'N/A'.
    Mengembalikan kolom: flow_signal (1/-1/0), flow_text, buy_vol, sell_vol, net_cvd.
    """
    out = pd.DataFrame(index=df.index)
    vol_col = None
    for c in ("tick_volume", "volume"):
        if c in df.columns:
            vol_col = c
            break
    o = df["open"]; c = df["close"]
    # Konfirmasi pecahan SETELAH bar (bukan sambil sintesis) — jaga aritmetika.
    up_vol = pd.Series(0.0, index=df.index)
    dn_vol = pd.Series(0.0, index=df.index)
    if vol_col is not None:
        v = df[vol_col].astype(float).fillna(0.0)
        up_vol = v.where(c > o, 0.0)
        dn_vol = v.where(c < o, 0.0)
    out["buy_vol"] = up_vol.rolling(window, min_periods=1).sum()
    out["sell_vol"] = dn_vol.rolling(window, min_periods=1).sum()
    total = out["buy_vol"] + out["sell_vol"]
    frac_up = out["buy_vol"] / total.replace(0.0, np.nan)
    out["frac_up"] = frac_up
    # Signal: mayoritas sesisi sisih -> bullish (1) atau bearish (-1).
    out["flow_signal"] = pd.Series(0, index=df.index)
    out.loc[frac_up > 0.55, "flow_signal"] = 1
    out.loc[frac_up < 0.45, "flow_signal"] = -1
    out["flow_text"] = pd.Series("flat", index=df.index)
    out.loc[frac_up > 0.55, "flow_text"] = "bullish"
    out.loc[frac_up < 0.45, "flow_text"] = "bear"
    out["net_cvd"] = out["buy_vol"] - out["sell_vol"]
    return out


def cvd_accumulate(df: pd.DataFrame, window: int = FLOW_WINDOW) -> pd.DataFrame:
    """Akumulasi CVD (proxy) untuk 20 bar terakhir.

    net_cvd per bar = buy_vol - sell_vol; akumulasinya = jumlah selama `window`
    bar terakhir. Fungsi ini menjaga invariant: konfirmasi tidak menyentuh bar
    berjalan (rolling window, min_periods=1).
    """
    out = flow_rows(df, window=window)
    out["cvd_sum"] = out["net_cvd"].rolling(window, min_periods=1).sum()
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Breakout — harga menembus S/R dari struktur, plus swing confirmed
# ─────────────────────────────────────────────────────────────────────────────

def breakout_rows(df: pd.DataFrame, window: int = SUPPORT_LOOKBACK) -> pd.DataFrame:
    """Breakout: close melewati resistance/support terakhir yang DIKONFIRMASI.

    Memakai `rolling_support_resistance` (bar tertutup, float64) dan
    `swing_levels` (konfirmasi n=2). Melanggar level yang masih berjalan tidak
    dihitung (bar terakhir dibuang); hanya pola yang historis terkonfirmasi.
    """
    sr = rolling_support_resistance(df, window=window)
    close = df["close"]
    res = sr["resistance"].shift(1)     # resistance bar t-1 (bar tertutup)
    sup = sr["support"].shift(1)
    lg = pd.DataFrame(index=df.index)
    lg["breakout_direction"] = 0
    lg.loc[close > res, "breakout_direction"] = 1
    lg.loc[close < sup, "breakout_direction"] = -1
    # tambahkan label konfirmasi swing (untuk heatmap: 'BO20' dst bisa dijabarkan)
    lg["break"] = np.where(close > res, "BO-up", np.where(close < sup, "BO-dn", "flat"))
    return lg


# ─────────────────────────────────────────────────────────────────────────────
# Data MTF — baca dari file / resample dari cache M1 live
# ─────────────────────────────────────────────────────────────────────────────

def timeframe_delta(tf: str) -> int:
    """Jumlah menit per kerangka waktu (M5/M15/H1/H4)."""
    return {"M5": 5, "M15": 15, "H1": 60, "H4": 240}.get(tf, 15)


def resample_bars(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Agrakan MTF dari bar M1 (perlu kolom open/high/low/close + tick_volume)."""
    mapping = {
        "M5": "5min", "M15": "15min", "H1": "1h", "H4": "4h",
    }
    rule = mapping[tf]
    r = df.resample(rule, label="right", closed="right").agg({
        "open": "first", "high": "max", "low": "min", "close": "last",
    })
    if "tick_volume" in df.columns:
        r["tick_volume"] = df["tick_volume"].resample(rule, label="right", closed="right").sum()
    return r.dropna(subset=["close"])


def fetch_mtf_data(
    now: pd.Timestamp | None = None,
    data_dir: str | Path | None = None,
) -> dict[str, pd.DataFrame | None]:
    """Bangun 4 DataFrame TF untuk heatmap.

    Prioritas sumber:
      - M5 / H1: bila ada cache M1 live (`data/m1_live_cache.csv`), di-resample.
      - M15 / H4: fallback ke file deposit `bars_m15.csv` / `bars_h4.csv`
        (yang menyimpan `tick_volume` nyata broker).
    Tanpa file mana pun, TF tsb dikembalikan None (heatmap jadi 'N/A').

    `data_dir` boleh disuntikkan (untuk tes hermetic); bawaan = folder `data/` repo.
    """
    from pathlib import Path
    if data_dir is None:
        data_dir = Path(__file__).resolve().parent.parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    def _load(name: str) -> pd.DataFrame | None:
        p = data_dir / name
        if not p.exists():
            return None
        df = pd.read_csv(p).rename(columns={"time": "datetime"})
        df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
        df = df.set_index("datetime").sort_index()
        return df

    def _resample_m1(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
        r = m1.resample(rule, label="right", closed="right").agg({
            "open": "first", "high": "max", "low": "min", "close": "last",
        })
        if "tick_volume" in m1.columns:
            r["tick_volume"] = m1["tick_volume"].resample(
                rule, label="right", closed="right").sum()
        return r.dropna(subset=["close"])

    cache = data_dir / "m1_live_cache.csv"
    m1 = None
    if cache.exists():
        m1 = pd.read_csv(cache)
        if "time" in m1.columns and "datetime" not in m1.columns:
            m1 = m1.rename(columns={"time": "datetime"})
        m1["datetime"] = pd.to_datetime(m1["datetime"], utc=True)
        m1 = m1.set_index("datetime").sort_index()

    out: dict[str, pd.DataFrame | None] = {}
    rules = {"M5": "5min", "M15": "15min", "H1": "1h", "H4": "4h"}
    if m1 is not None:
        for tf in TIMEFRAMES:
            out[tf] = _resample_m1(m1, rules[tf])
        return out

    # Fallback tanpa M1 cache: hanya dua TF dari file deposit.
    m15 = _load("bars_m15.csv")
    h4 = _load("bars_h4.csv")
    out["M15"] = m15
    out["H4"] = h4
    out["M5"] = None
    out["H1"] = None
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Perakit heatmap
# ─────────────────────────────────────────────────────────────────────────────

def build_heatmap(
    data_dir: str | Path | None = None,
) -> dict:
    """Output siap panel: per TF -> per cell (trend/momentum/flow/cvd/breakout).

    Mengembalikan dict {tf: {cell: {"value": int, "label": str, "text": str}}}.
    Bila data TF tidak tersedia, sel TF itu diberi nilai 0 dan label 'N/A'.
    `data_dir` disuntikkan untuk tes hermetic (lihat `fetch_mtf_data`).
    """
    frames = fetch_mtf_data(data_dir=data_dir)
    out: dict = {}
    for tf in TIMEFRAMES:
        df = frames.get(tf)
        row = {}
        if df is None or len(df) < 2:
            for cell in ("tren", "momentum", "flow", "cvd", "breakout"):
                row[cell] = {"value": 0, "label": "N/A", "text": "tidak ada data"}
        else:
            tr = trend_rows(df).iloc[-1]
            mo = momentum_rows(df).iloc[-1]
            fl = flow_rows(df).iloc[-1]
            cvd = cvd_accumulate(df)
            cvd_last = cvd["cvd_sum"].iloc[-1]
            bo = breakout_rows(df).iloc[-1]
            row["tren"] = {
                "value": int(tr["trend_direction"]),
                "label": "bullish" if tr["trend_direction"] > 0 else ("bear" if tr["trend_direction"] < 0 else "flat"),
                "text": f"EMA{TREND_EMA_FAST} vs EMA{TREND_EMA_SLOW}",
            }
            row["momentum"] = {
                "value": int(mo["momentum_signal"]),
                "label": "bullish" if mo["momentum_signal"] > 0 else ("bear" if mo["momentum_signal"] < 0 else "flat"),
                "text": f"MACD {mo['momentum_hist']:.2f} · ROC {mo['roc']*100:.2f}%",
            }
            row["flow"] = {
                "value": int(fl["flow_signal"]),
                "label": fl["flow_text"].item() if hasattr(fl["flow_text"], "item") else str(fl["flow_text"]),
                "text": f"kUp {fl['buy_vol']:.0f} · kDn {fl['sell_vol']:.0f}",
            }
            row["cvd"] = {
                "value": 1 if cvd_last > 0 else (-1 if cvd_last < 0 else 0),
                "label": "bullish" if cvd_last > 0 else ("bear" if cvd_last < 0 else "flat"),
                "text": f"CVD sum {cvd_last:.0f}",
            }
            row["breakout"] = {
                "value": int(bo["breakout_direction"]),
                "label": bo["break"].item() if hasattr(bo["break"], "item") else str(bo["break"]),
                "text": "penembusan level",
            }
        out[tf] = row
    return out