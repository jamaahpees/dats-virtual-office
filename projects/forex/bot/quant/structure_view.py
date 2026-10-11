"""Engine Pola/Struktur — engine analisis KETIGA (terpisah dari Teknikal & Fundamental).

Menghasilkan `StructureView` dari sintesis MULTI-TIMEFRAME komponen:
pola candlestick, HH/LL (Dow), BOS, support/resistance, supply/demand, RSI, Stochastic.

Aturan pemilik yang diterapkan di sini:
  * "Sintesis dasar dulu di dalam engine, baru sintesis antar-engine" — modul ini
    mengurai komponen, menilai kekuatannya PER TIMEFRAME, lalu mengagregasi jadi
    satu arah + strength. Penggabungan antar-engine (hierarki) ada di synthesis.py.
  * TF-trust MONOTONIK & parametrik — timeframe besar lebih dipercaya, timeframe
    pendek low-trust (mis. HH/LL kuat di H4, lemah di TF kecil). Diambil dari
    `StructureConfig.tf_trust`.
  * "Mana yang paling kuat" — agregasi memakai rata-rata konsensus tertimbang
    trust×strength di antara sinyal yang BENAR-BENAR memicu, sehingga komponen
    ber-trust tinggi (TF besar) mendominasi arah.

ATURAN ARSITEKTUR (ditegakkan tests/test_separation.py):
  - Modul ini boleh memakai primitif quant bersama (patterns/structure/levels/
    indicators) TETAPI TIDAK BOLEH mengimpor `bot.quant.view` (engine Teknikal)
    maupun apa pun dari `bot.news` (engine Fundamental). Ketiga engine hanya
    bertemu di `bot.synthesis`.
  - Fungsi murni, kausal ketat (semua primitif dari bar TERTUTUP). Tanpa API MT5.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from bot.config import StructureConfig
from bot.core.contracts import FLAT, LONG, SHORT, StructureView
from bot.quant.indicators import rsi as rsi_ind
from bot.quant.indicators import stochastic
from bot.quant.levels import rolling_support_resistance
from bot.quant.patterns import detect_all
from bot.quant.structure import (
    STRUCT_BEARISH,
    STRUCT_BULLISH,
    compute_dow_structure,
    detect_bos,
    supply_demand_zones,
)

__all__ = ["build_structure_view"]

REQUIRED_COLUMNS = ("open", "high", "low", "close")


def _finite(x) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _valid_bars(df: pd.DataFrame, min_bars: int) -> bool:
    if df is None or len(df) < min_bars:
        return False
    if not isinstance(df.index, pd.DatetimeIndex):
        return False
    return all(c in df.columns for c in REQUIRED_COLUMNS)


def _tf_components(df: pd.DataFrame, cfg: StructureConfig) -> list[dict[str, Any]]:
    """Vote (+1/0/-1) + strength (0..1) tiap komponen aktif pada bar tertutup terakhir.

    Hanya komponen yang BENAR-BENAR memicu (vote != 0) yang dikembalikan.
    """
    out: list[dict[str, Any]] = []
    close = float(df["close"].iloc[-1])

    # ── Candlestick patterns ────────────────────────────────────────────────
    if cfg.use_candles:
        pat = detect_all(df).iloc[-1]
        bull = bool(pat.get("bullish_engulfing", False) or pat.get("hammer", False)
                    or pat.get("bullish_marubozu", False))
        bear = bool(pat.get("bearish_engulfing", False) or pat.get("shooting_star", False)
                    or pat.get("bearish_marubozu", False))
        if bull != bear:  # abaikan bila keduanya / tidak ada
            out.append({"name": "candles", "vote": LONG if bull else SHORT, "strength": 1.0})

    # ── HH/LL (Dow structure) ───────────────────────────────────────────────
    if cfg.use_hhll and len(df) >= cfg.swing_n * 4 + 2:
        st = int(compute_dow_structure(df, n=cfg.swing_n)["structure"].iloc[-1])
        if st == STRUCT_BULLISH:
            out.append({"name": "hhll", "vote": LONG, "strength": 1.0})
        elif st == STRUCT_BEARISH:
            out.append({"name": "hhll", "vote": SHORT, "strength": 1.0})

    # ── BOS (break of structure) ────────────────────────────────────────────
    if cfg.use_bos and len(df) >= cfg.swing_n * 4 + 2:
        bos = detect_bos(df, n=cfg.swing_n).iloc[-1]
        bull = bool(bos.get("bos_bull", False))
        bear = bool(bos.get("bos_bear", False))
        if bull != bear:
            out.append({"name": "bos", "vote": LONG if bull else SHORT, "strength": 1.0})

    # ── Support / Resistance (mean-reversion di level) ──────────────────────
    if cfg.use_sr and len(df) >= cfg.sr_window + 1:
        sr = rolling_support_resistance(df, window=cfg.sr_window).iloc[-1]
        sup, res, width = sr.get("support"), sr.get("resistance"), sr.get("width")
        if _finite(sup) and _finite(res) and _finite(width) and width > 0:
            prox = cfg.level_proximity * float(width)
            if prox > 0:
                if close <= float(sup) + prox:
                    s = float(np.clip(1.0 - (close - float(sup)) / prox, 0.0, 1.0))
                    out.append({"name": "sr", "vote": LONG, "strength": s})
                elif close >= float(res) - prox:
                    s = float(np.clip(1.0 - (float(res) - close) / prox, 0.0, 1.0))
                    out.append({"name": "sr", "vote": SHORT, "strength": s})

    # ── Supply / Demand zones ───────────────────────────────────────────────
    if cfg.use_supply_demand and len(df) >= cfg.sd_window + 1:
        z = supply_demand_zones(df, window=cfg.sd_window).iloc[-1]
        d_top, d_bot = z.get("demand_top"), z.get("demand_bottom")
        s_top, s_bot = z.get("supply_top"), z.get("supply_bottom")
        if _finite(d_bot) and _finite(d_top) and float(d_bot) <= close <= float(d_top):
            out.append({"name": "supply_demand", "vote": LONG, "strength": 1.0})
        elif _finite(s_bot) and _finite(s_top) and float(s_bot) <= close <= float(s_top):
            out.append({"name": "supply_demand", "vote": SHORT, "strength": 1.0})

    # ── RSI (penguat momentum) ──────────────────────────────────────────────
    if cfg.use_rsi and len(df) >= cfg.rsi_period + 1:
        r = float(rsi_ind(df["close"], cfg.rsi_period).iloc[-1])
        if _finite(r):
            s = float(np.clip(abs(r - 50.0) / 50.0, 0.0, 1.0))
            if s > 0:
                out.append({"name": "rsi", "vote": LONG if r > 50.0 else SHORT, "strength": s})

    # ── Stochastic (penguat momentum) ───────────────────────────────────────
    if cfg.use_stoch and len(df) >= cfg.stoch_k + cfg.stoch_smooth + cfg.stoch_d:
        stc = stochastic(df, k_period=cfg.stoch_k, d_period=cfg.stoch_d,
                         smooth_k=cfg.stoch_smooth).iloc[-1]
        k, d = stc.get("k"), stc.get("d")
        if _finite(k) and _finite(d):
            s = float(np.clip(abs(float(k) - float(d)) / 20.0, 0.0, 1.0))
            if s > 0:
                out.append({"name": "stoch", "vote": LONG if float(k) > float(d) else SHORT,
                            "strength": s})

    return out


def build_structure_view(
    bars_by_tf: dict[str, pd.DataFrame],
    cfg: StructureConfig,
) -> StructureView:
    """Bangun StructureView dari beberapa timeframe bar TERTUTUP.

    bars_by_tf : {"M15": df, "H1": df, "H4": df, ...} — tiap DataFrame berindeks
                 UTC menaik, baris terakhir = bar tertutup (tanggung jawab pemanggil).
    cfg        : StructureConfig (komponen aktif, ambang, tf_trust monotonik).

    Agregasi: untuk tiap (komponen, TF) yang MEMICU, bobot = strength × trust(TF).
      num = Σ vote·bobot ; den = Σ bobot ; norm = num/den ∈ [-1, 1]
    Arah = tanda(norm) bila |norm| ≥ min_score, selain itu FLAT.
    strength = |norm| (konsensus tertimbang di antara sinyal yang memicu).
    """
    if not bars_by_tf:
        return StructureView.empty(datetime.utcnow())

    # as_of = bar tertutup termuda di seluruh TF (waktu keputusan).
    as_of = max(df.index[-1].to_pydatetime()
                for df in bars_by_tf.values() if df is not None and len(df) > 0)

    num = 0.0
    den = 0.0
    components: list[dict[str, Any]] = []
    per_tf: dict[str, Any] = {}

    # Minimum bar longgar; tiap komponen menjaga kebutuhannya sendiri.
    min_bars = max(cfg.sr_window, cfg.sd_window, cfg.rsi_period,
                   cfg.stoch_k + cfg.stoch_smooth + cfg.stoch_d, cfg.swing_n * 4 + 2) + 1

    for tf, df in bars_by_tf.items():
        if not _valid_bars(df, min_bars):
            continue
        trust = float(cfg.tf_trust.get(tf, 0.5))
        if trust <= 0:
            continue
        tf_num = 0.0
        tf_den = 0.0
        for comp in _tf_components(df, cfg):
            w = comp["strength"] * trust
            if w <= 0:
                continue
            num += comp["vote"] * w
            den += w
            tf_num += comp["vote"] * w
            tf_den += w
            components.append({
                "tf": tf, "name": comp["name"], "vote": comp["vote"],
                "strength": round(comp["strength"], 4), "trust": trust,
                "weight": round(w, 4),
            })
        if tf_den > 0:
            per_tf[tf] = {
                "trust": trust,
                "norm": round(tf_num / tf_den, 4),
                "n_fired": sum(1 for c in components if c["tf"] == tf),
            }

    if den <= 0:
        return StructureView(direction=FLAT, strength=0.0, as_of=as_of,
                             components={"fired": [], "reason": "tidak ada komponen memicu"},
                             per_tf=per_tf)

    norm = num / den
    if norm >= cfg.min_score:
        direction = LONG
    elif norm <= -cfg.min_score:
        direction = SHORT
    else:
        direction = FLAT
    strength = float(np.clip(abs(norm), 0.0, 1.0)) if direction != FLAT else 0.0

    return StructureView(
        direction=direction,
        strength=strength,
        as_of=as_of,
        components={"fired": components, "norm": round(norm, 4),
                    "num": round(num, 4), "den": round(den, 4),
                    "min_score": cfg.min_score},
        per_tf=per_tf,
    )
