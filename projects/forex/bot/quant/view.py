"""Jalur B — analisis kuantitatif/teknikal.

Paket ini TIDAK BOLEH mengimpor apa pun dari bot.news (aturan arsitektur #1).
Fungsi di sini murni: masuk DataFrame, keluar TechnicalView. Tidak ada panggilan
API MT5, sehingga kode yang sama berjalan di backtest, demo, dan live.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.config import TechnicalConfig
from bot.core.contracts import FLAT, LONG, SHORT, TechnicalView
from bot.quant.indicators import adx, atr, ema
from bot.quant.structure import STRUCT_BEARISH, STRUCT_BULLISH, STRUCT_NEUTRAL
from bot.quant.structure import compute_dow_structure, detect_bos, detect_choch
from bot.quant.structure import supply_demand_zones

__all__ = ["build_technical_view", "compute_features"]

REQUIRED_COLUMNS = ("open", "high", "low", "close")


def _validate(df: pd.DataFrame, name: str) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{name} kekurangan kolom {missing}")
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError(f"{name} harus berindeks DatetimeIndex (UTC)")
    if not df.index.is_monotonic_increasing:
        raise ValueError(f"{name} harus terurut menaik menurut waktu")


def compute_features(df: pd.DataFrame, cfg: TechnicalConfig) -> pd.DataFrame:
    """Hitung seluruh indikator sekaligus. Berguna untuk backtest vektor."""
    _validate(df, "df M15")
    out = pd.DataFrame(index=df.index)
    out["ema_fast"] = ema(df["close"], cfg.ema_fast)
    out["ema_slow"] = ema(df["close"], cfg.ema_slow)
    out["adx"] = adx(df, cfg.adx_period)
    out["atr"] = atr(df, cfg.atr_period)
    return out


def _compute_structure_context(df: pd.DataFrame) -> dict:
    """Struktur pasar bar TERTUTUP terakhir, untuk jejak audit / konteks.

    H-9 (trial 83) GAGAL → struktur TIDAK dipakai sebagai sinyal / SL / TP.
    Kolom ini **hanya konteks**: dibaca sistem, dicatat ke audit, ditampilkan
    dashboard & display MQL5 memakai definisi yang sama (n=2, BOS vs
    ``last_*_confirmed``). Tidak mengubah ``direction``/``strength``.

    Keluaran memakai kenormalan masing-masing: struktur 0/±1, bos/choch bool,
    zones pita, premium/discount. Semua dari bar tertutup (murni, kausal).
    """
    n = 2  # satu sumber definisi — spec kanonik di bot/quant/structure.py
    dow = compute_dow_structure(df, n=n)
    bos = detect_bos(df, n=n)
    choch = detect_choch(df, n=n)
    zones = supply_demand_zones(df, window=50)

    last = len(df) - 1
    st = int(dow["structure"].iloc[last])

    # Premium/discount: posisi harga vs keseimbangan rentang 100 bar tertutup
    lookback = 100
    start = max(0, last - lookback + 1)
    high_max = float(df["high"].iloc[start : last + 1].max())
    low_min = float(df["low"].iloc[start : last + 1].min())
    eq = (high_max + low_min) / 2.0
    price = float(df["close"].iloc[last])
    pct_from_eq = 0.0
    if high_max > low_min:
        pct_from_eq = (price - eq) / (high_max - low_min) * 100.0

    return {
        "n_swing": n,
        "structure": st,
        "structure_name": (
            "BULLISH" if st == STRUCT_BULLISH
            else "BEARISH" if st == STRUCT_BEARISH
            else "NEUTRAL"
        ),
        "bos_bull": bool(bos["bos_bull"].iloc[last]),
        "bos_bear": bool(bos["bos_bear"].iloc[last]),
        "choch_bull": bool(choch["bull_choch"].iloc[last]),
        "choch_bear": bool(choch["bear_choch"].iloc[last]),
        "supply_top": float(zones["supply_top"].iloc[last]) if np.isfinite(zones["supply_top"].iloc[last]) else None,
        "supply_bottom": float(zones["supply_bottom"].iloc[last]) if np.isfinite(zones["supply_bottom"].iloc[last]) else None,
        "demand_top": float(zones["demand_top"].iloc[last]) if np.isfinite(zones["demand_top"].iloc[last]) else None,
        "demand_bottom": float(zones["demand_bottom"].iloc[last]) if np.isfinite(zones["demand_bottom"].iloc[last]) else None,
        "premium_discount": {
            "high": high_max,
            "low": low_min,
            "eq": eq,
            "price": price,
            "pct_from_eq": pct_from_eq,
            "side": "PREMIUM" if pct_from_eq > 0.0 else ("DISCOUNT" if pct_from_eq < 0.0 else "EQ"),
        },
    }


def build_technical_view(
    df: pd.DataFrame,
    htf_df: pd.DataFrame,
    cfg: TechnicalConfig,
) -> TechnicalView:
    """Bangun TechnicalView dari bar TERTUTUP terakhir.

    df     : bar M15, terurut menaik, indeks UTC. Baris terakhir harus bar tertutup —
             pemanggil bertanggung jawab tidak memberikan bar yang masih berjalan.
    htf_df : bar H4 untuk filter tren jangka lebih panjang. Syarat yang sama dan
             LEBIH mudah dilanggar: label bar MT5 adalah waktu BUKA, jadi bar H4
             berlabel 12:00 baru tutup pukul 16:00. Menyaring dengan `label <= as_of`
             akan meloloskan bar yang masih berjalan dan membocorkan harga masa
             depan ke filter tren. `backtest/engine.py` menyaring menurut waktu
             TUTUP; pemanggil live wajib melakukan hal yang sama.

    Aturan sinyal:
      - EMA cepat > EMA lambat  → kandidat LONG
      - EMA cepat < EMA lambat  → kandidat SHORT
      - ADX di bawah ambang     → FLAT (pasar ranging, tren tidak dipercaya)
      - Arah HTF berlawanan     → FLAT (tidak melawan tren H4)
    """
    _validate(df, "df M15")
    _validate(htf_df, "df H4")

    min_bars = max(cfg.ema_slow, cfg.adx_period * 3, cfg.atr_period * 3)
    if len(df) < min_bars:
        raise ValueError(f"butuh minimal {min_bars} bar M15, hanya ada {len(df)}")
    if len(htf_df) < cfg.htf_ema:
        raise ValueError(f"butuh minimal {cfg.htf_ema} bar H4, hanya ada {len(htf_df)}")

    feats = compute_features(df, cfg)
    last = feats.iloc[-1]
    as_of = df.index[-1].to_pydatetime()

    htf_ema_val = float(ema(htf_df["close"], cfg.htf_ema).iloc[-1])
    htf_close = float(htf_df["close"].iloc[-1])
    htf_direction = LONG if htf_close > htf_ema_val else SHORT

    ema_fast_v = float(last["ema_fast"])
    ema_slow_v = float(last["ema_slow"])
    adx_v = float(last["adx"])
    atr_v = float(last["atr"])

    raw_direction = LONG if ema_fast_v > ema_slow_v else SHORT

    blocked_by: str | None = None
    if not np.isfinite(adx_v) or adx_v < cfg.adx_min:
        direction = FLAT
        blocked_by = "adx"
    elif raw_direction != htf_direction:
        direction = FLAT
        blocked_by = "htf"
    else:
        direction = raw_direction

    # Strength: jarak antar EMA dinormalisasi ATR, sehingga sebanding antar rezim
    # volatilitas. Nol saat FLAT — tidak ada sinyal, tidak ada kekuatan.
    if direction == FLAT or not np.isfinite(atr_v) or atr_v <= 0:
        strength = 0.0
    else:
        spread_in_atr = abs(ema_fast_v - ema_slow_v) / atr_v
        strength = float(np.clip(spread_in_atr / cfg.strength_atr_span, 0.0, 1.0))

    return TechnicalView(
        direction=direction,
        strength=strength,
        as_of=as_of,
        components={
            "ema_fast": ema_fast_v,
            "ema_slow": ema_slow_v,
            "adx": adx_v,
            "adx_min": cfg.adx_min,
            "atr": atr_v,
            "htf_close": htf_close,
            "htf_ema": htf_ema_val,
            "htf_direction": htf_direction,
            "raw_direction": raw_direction,
            "blocked_by": blocked_by,
            "close": float(df["close"].iloc[-1]),
            "structure": _compute_structure_context(df),
        },
    )
