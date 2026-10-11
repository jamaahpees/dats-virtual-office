"""Modul Evaluasi Makro Rezim & Quant Market Review (Tradermonty Quant Skills Lens).

Mengadopsi kerangka kerja analisis kuantitatif komprehensif:
1. Macro-Regime Detector:
   - 5 Pilar Makro Emas: Real Yield TIPS (DFII10), Kekuatan Dolar (DTWEXBGS/DXY),
     COT Contrarian Crowding, Risk Appetite & Safe Haven (VIX & Yield Curve),
     dan Inflasi & Memori Tren (T10YIE & Hurst Exponent).
2. COT-Contrarian Detector:
   - Evaluasi persentil posisi bersih spekulan non-komersial emas (156-pekan primer,
     26-pekan konteks). Ambang CROWDED_LONG (>=90%) dan CROWDED_SHORT (<=10%)
     sebagai filter disiplin contrarian.
3. Ekonometrika & Indikator Kuantitatif:
   - Hurst exponent (persistensi tren vs mean-reverting), OLS drift, EMA spread.

ATURAN ARSITEKTUR KETAT (CLAUDE.md):
- Fungsi murni tanpa MT5 API dan tanpa look-ahead bias (.shift(1) / kausal).
- DILARANG KERAS mengimpor bot.news (pemisahan jalur ditegakkan test_separation.py).
- Fail-closed: jika data tidak tersedia, pilar berstatus DEFICIENT (tidak menipu).
- Context-only: laporan diagnostik & pembimbing keputusan Hanzo, TIDAK menambah trial log.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot.quant.econometrics import ols
from bot.quant.indicators import ema, hurst_exponent

__all__ = [
    "PillarScore",
    "CotCrowdingResult",
    "QuantMarketReview",
    "compute_real_yield_pillar",
    "compute_dollar_pillar",
    "compute_cot_contrarian_pillar",
    "compute_risk_pillar",
    "compute_inflation_memory_pillar",
    "evaluate_quant_market_review",
    "render_review_markdown",
]

# ── Status Pilar & Rezim ───────────────────────────────────────────────────────
STATUS_OK = "OK"
STATUS_DEFICIENT = "DEFICIENT"
STATUS_STALE = "STALE"

# 5 Rezim Pasar Emas
REGIME_INFLATIONARY_EXPANSION = "INFLATIONARY_EXPANSION"
REGIME_MONETARY_CONTRACTION = "MONETARY_CONTRACTION"
REGIME_RISK_OFF_FLIGHT = "RISK_OFF_FLIGHT"
REGIME_GOLDILOCKS_EXPANSION = "GOLDILOCKS_EXPANSION"
REGIME_TRANSITIONAL_NEUTRAL = "TRANSITIONAL_NEUTRAL"

# Klasifikasi COT Crowding
COT_CROWDED_LONG = "CROWDED_LONG"
COT_CROWDED_SHORT = "CROWDED_SHORT"
COT_NEUTRAL = "NEUTRAL"


@dataclass(frozen=True)
class PillarScore:
    """Skor pilar makro tunggal."""

    name: str
    weight: float
    raw_value: float
    normalized_score: float  # -1.0 (sangat bearish emas) .. +1.0 (sangat bullish emas)
    status: str              # OK | DEFICIENT | STALE
    detail: str


@dataclass(frozen=True)
class CotCrowdingResult:
    """Hasil deteksi kerumunan spekulan COT CFTC."""

    percentile_156w: float   # 0.0 .. 100.0%
    percentile_26w: float    # 0.0 .. 100.0%
    classification: str      # CROWDED_LONG | CROWDED_SHORT | NEUTRAL
    net_position: float      # Kontrak bersih non-komersial
    crowding_bias: float     # -1.0 (long ekstrim -> bahaya) .. +1.0 (short squeeze)
    status: str              # OK | DEFICIENT
    detail: str


@dataclass(frozen=True)
class QuantMarketReview:
    """Laporan komprehensif Quant Market Review & Rezim Makro."""

    regime: str              # INFLATIONARY_EXPANSION | MONETARY_CONTRACTION | ...
    composite_score: float   # -1.0 .. +1.0
    confidence: float        # 0.0 .. 1.0 (proporsi pilar valid yang berbobot)
    bias_label: str          # BULLISH | BEARISH | NEUTRAL
    pillars: dict[str, PillarScore]
    cot: CotCrowdingResult
    as_of: str
    summary_markdown: str
    symbol: str = "XAUUSDm"


# ─────────────────────────────────────────────────────────────────────────────
# 1. Pemuat Data Mentah (Murni & Anti-Lookahead)
# ─────────────────────────────────────────────────────────────────────────────

def _load_fred_series(path: Path, as_of: pd.Timestamp | None = None) -> pd.Series:
    """Muat deret FRED harian (kolom date, value) terfilter as_of."""
    if not path.exists():
        return pd.Series(dtype=float)
    try:
        df = pd.read_csv(path)
        if "date" not in df.columns or "value" not in df.columns:
            return pd.Series(dtype=float)
        df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True)
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df = df.dropna(subset=["date", "value"]).sort_values("date")
        if as_of is not None:
            # Bar tertutup / kausal ketat
            as_of_utc = pd.to_datetime(as_of, utc=True)
            df = df[df["date"] <= as_of_utc]
        return pd.Series(df["value"].values, index=df["date"], name="value")
    except Exception:
        return pd.Series(dtype=float)


def _load_dxy_close(path: Path, as_of: pd.Timestamp | None = None) -> pd.Series:
    """Muat deret close DXY (time, close) sebagai pengganti broad dollar."""
    if not path.exists():
        return pd.Series(dtype=float)
    try:
        df = pd.read_csv(path)
        time_col = "time" if "time" in df.columns else "datetime"
        close_col = "close" if "close" in df.columns else df.columns[4]
        df[time_col] = pd.to_datetime(df[time_col], errors="coerce", utc=True)
        s = pd.Series(pd.to_numeric(df[close_col], errors="coerce").values,
                      index=df[time_col], name="value").dropna().sort_index()
        if as_of is not None:
            s = s[s.index <= pd.to_datetime(as_of, utc=True)]
        return s
    except Exception:
        return pd.Series(dtype=float)


def _load_cot_df(path: Path, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Muat data COT CFTC dengan disiplin released_at (bukan report_date)."""
    if not path.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(path)
        if "released_at" not in df.columns or "net_position" not in df.columns:
            return pd.DataFrame()
        df["released_at"] = pd.to_datetime(df["released_at"], errors="coerce", utc=True)
        df["net_position"] = pd.to_numeric(df["net_position"], errors="coerce")
        df = df.dropna(subset=["released_at", "net_position"]).sort_values("released_at")
        if as_of is not None:
            as_of_utc = pd.to_datetime(as_of, utc=True)
            df = df[df["released_at"] <= as_of_utc]
        return df
    except Exception:
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# 2. Komputasi 5 Pilar Makro Emas
# ─────────────────────────────────────────────────────────────────────────────

def compute_real_yield_pillar(series: pd.Series) -> PillarScore:
    """Pilar 1: Real Yield Trend (TIPS 10Y DFII10) — Bobot 30%.

    Real yield adalah opportunity cost memegang emas (aset tanpa yield):
    - Real yield turun / negatif -> sangat bullish emas (+score).
    - Real yield naik / tinggi -> bearish emas (-score).
    """
    weight = 0.30
    if len(series) < 60:
        return PillarScore(
            name="real_yield",
            weight=weight,
            raw_value=float(series.iloc[-1]) if len(series) > 0 else 0.0,
            normalized_score=0.0,
            status=STATUS_DEFICIENT,
            detail="Data DFII10 kurang dari 60 observasi.",
        )

    last_val = float(series.iloc[-1])
    ema20 = float(ema(series, 20).iloc[-1])
    ema60 = float(ema(series, 60).iloc[-1])

    # OLS drift slope 20-hari
    y_20 = series.iloc[-20:].to_numpy(dtype=float)
    x_20 = np.arange(len(y_20), dtype=float)
    ols_res = ols(y_20, x_20)
    slope = float(ols_res.beta[1]) if len(ols_res.beta) > 1 else 0.0

    # Skor terbalik: slope positif (yield naik) -> skor negatif untuk emas
    score_level = -np.clip((last_val - 1.5) / 1.5, -1.0, 1.0)
    score_trend = -np.clip((ema20 - ema60) / 0.5, -1.0, 1.0)
    score_slope = -np.clip(slope * 50.0, -1.0, 1.0)

    score = float(np.clip(0.35 * score_level + 0.40 * score_trend + 0.25 * score_slope, -1.0, 1.0))
    trend_desc = "turun (bullish emas)" if score > 0.1 else ("naik (bearish emas)" if score < -0.1 else "stabil")

    return PillarScore(
        name="real_yield",
        weight=weight,
        raw_value=round(last_val, 3),
        normalized_score=round(score, 3),
        status=STATUS_OK,
        detail=f"TIPS 10Y: {last_val:.2f}% (EMA20: {ema20:.2f}%, EMA60: {ema60:.2f}%), tren {trend_desc}.",
    )


def compute_dollar_pillar(series: pd.Series) -> PillarScore:
    """Pilar 2: Dollar Strength (DTWEXBGS / Broad Dollar Index) — Bobot 25%.

    Kekuatan Dolar memiliki korelasi negatif kuat terhadap harga emas:
    - Dolar melemah -> bullish emas (+score).
    - Dolar menguat -> bearish emas (-score).
    """
    weight = 0.25
    if len(series) < 60:
        return PillarScore(
            name="dollar_strength",
            weight=weight,
            raw_value=float(series.iloc[-1]) if len(series) > 0 else 0.0,
            normalized_score=0.0,
            status=STATUS_DEFICIENT,
            detail="Data Dolar kurang dari 60 observasi.",
        )

    last_val = float(series.iloc[-1])
    # Z-score 60 hari
    roll_mean = float(series.iloc[-60:].mean())
    roll_std = float(series.iloc[-60:].std()) or 1.0
    z_score = (last_val - roll_mean) / roll_std

    # Tren EMA20 vs EMA60
    e20 = float(ema(series, 20).iloc[-1])
    e60 = float(ema(series, 60).iloc[-1])

    score_z = -np.clip(z_score / 2.0, -1.0, 1.0)
    score_ma = -np.clip((e20 - e60) / (roll_std * 0.5), -1.0, 1.0)
    score = float(np.clip(0.5 * score_z + 0.5 * score_ma, -1.0, 1.0))

    usd_desc = "melemah (tailwind emas)" if score > 0.1 else ("menguat (headwind emas)" if score < -0.1 else "netral")
    return PillarScore(
        name="dollar_strength",
        weight=weight,
        raw_value=round(last_val, 2),
        normalized_score=round(score, 3),
        status=STATUS_OK,
        detail=f"Broad USD: {last_val:.2f} (Z-Score: {z_score:+.2f}), dolar {usd_desc}.",
    )


def compute_cot_contrarian_pillar(cot_df: pd.DataFrame) -> CotCrowdingResult:
    """Pilar 3: COT Contrarian Crowding (Spekulan CFTC) — Bobot 20%.

    Tradermonty COT Contrarian Framework:
    - Jendela primer 156-pekan (3 tahun), jendela konteks 26-pekan (6 bulan).
    - CROWDED_LONG (>= 90%): Spekulan sangat padat beli -> risiko likuidasi / pembalikan turun.
    - CROWDED_SHORT (<= 10%): Spekulan sangat padat jual -> potensi short squeeze naik.
    - NEUTRAL (10% - 90%): Normal.
    """
    if len(cot_df) < 26:
        return CotCrowdingResult(
            percentile_156w=50.0,
            percentile_26w=50.0,
            classification=COT_NEUTRAL,
            net_position=float(cot_df["net_position"].iloc[-1]) if len(cot_df) > 0 else 0.0,
            crowding_bias=0.0,
            status=STATUS_DEFICIENT,
            detail="Data COT kurang dari 26 observasi mingguan.",
        )

    net_s = cot_df["net_position"]
    last_net = float(net_s.iloc[-1])

    # Rolling percentile 156-pekan (atau seluruh sampel jika < 156)
    w_prim = min(len(net_s), 156)
    prim_slice = net_s.iloc[-w_prim:]
    pct_156 = float((prim_slice < last_net).mean() * 100.0)

    # Rolling percentile 26-pekan
    w_ctx = min(len(net_s), 26)
    ctx_slice = net_s.iloc[-w_ctx:]
    pct_26 = float((ctx_slice < last_net).mean() * 100.0)

    if pct_156 >= 90.0:
        classification = COT_CROWDED_LONG
        # Contrarian warning: pasar jenuh beli ekstrim -> bias negatif (fading speculators)
        crowding_bias = -1.0
        detail = f"CROWDED LONG ({pct_156:.1f}%): Spekulan jenuh beli 3-thn, waspada long liquidation."
    elif pct_156 <= 10.0:
        classification = COT_CROWDED_SHORT
        # Contrarian warning: pasar jenuh jual ekstrim -> bias positif (short squeeze)
        crowding_bias = 1.0
        detail = f"CROWDED SHORT ({pct_156:.1f}%): Spekulan jenuh jual 3-thn, potensi short squeeze."
    else:
        classification = COT_NEUTRAL
        # Skala halus linier terpusat di 50%
        crowding_bias = float(np.clip(-2.0 * (pct_156 - 50.0) / 100.0, -0.6, 0.6))
        detail = f"Netral ({pct_156:.1f}%): Posisi spekulan berada di rentang normal."

    return CotCrowdingResult(
        percentile_156w=round(pct_156, 1),
        percentile_26w=round(pct_26, 1),
        classification=classification,
        net_position=round(last_net, 0),
        crowding_bias=round(crowding_bias, 3),
        status=STATUS_OK,
        detail=detail,
    )


def compute_risk_pillar(
    vix_series: pd.Series,
    dgs10_series: pd.Series,
    dgs2_series: pd.Series,
) -> PillarScore:
    """Pilar 4: Risk Appetite & Safe Haven (VIX & Yield Curve 10Y-2Y) — Bobot 15%.

    Emas sebagai Safe Haven:
    - VIX melonjak (>25) & Yield Curve Inversi -> Safe haven demand (+score).
    - VIX sangat tenang (<15) & Yield Curve Normal -> Complacent Risk-On (-score).
    """
    weight = 0.15
    if len(vix_series) < 20:
        return PillarScore(
            name="risk_safe_haven",
            weight=weight,
            raw_value=float(vix_series.iloc[-1]) if len(vix_series) > 0 else 0.0,
            normalized_score=0.0,
            status=STATUS_DEFICIENT,
            detail="Data VIX kurang dari 20 observasi.",
        )

    last_vix = float(vix_series.iloc[-1])

    # Skor VIX: <15 -> -0.4, 15..20 -> 0.0, 20..30 -> +0.5, >30 -> +1.0
    if last_vix < 15.0:
        vix_score = -0.5
        vix_desc = "rendah (Risk-On)"
    elif last_vix <= 20.0:
        vix_score = 0.0
        vix_desc = "normal"
    elif last_vix <= 30.0:
        vix_score = float((last_vix - 20.0) / 10.0 * 0.7)
        vix_desc = "meningkat (Risk-Off)"
    else:
        vix_score = 1.0
        vix_desc = "sangat tinggi (Kepanikan Pasar)"

    # Slope Kurva Yield 10Y - 2Y
    curve_score = 0.0
    curve_desc = "data kurva parsial"
    if len(dgs10_series) >= 20 and len(dgs2_series) >= 20:
        y10 = float(dgs10_series.iloc[-1])
        y2 = float(dgs2_series.iloc[-1])
        spread_2s10s = y10 - y2
        # Kurva terbalik (spread < 0) = indikasi resesi -> safe haven bid emas
        if spread_2s10s < 0.0:
            curve_score = float(np.clip(-spread_2s10s / 1.0, 0.2, 0.8))
            curve_desc = f"inversi ({spread_2s10s:+.2f}%)"
        else:
            curve_score = float(np.clip(-spread_2s10s / 2.0, -0.5, 0.0))
            curve_desc = f"normal ({spread_2s10s:+.2f}%)"

    score = float(np.clip(0.65 * vix_score + 0.35 * curve_score, -1.0, 1.0))
    return PillarScore(
        name="risk_safe_haven",
        weight=weight,
        raw_value=round(last_vix, 2),
        normalized_score=round(score, 3),
        status=STATUS_OK,
        detail=f"VIX: {last_vix:.2f} ({vix_desc}), Yield Curve 2s10s: {curve_desc}.",
    )


def compute_inflation_memory_pillar(
    t10yie_series: pd.Series,
    gold_d1_series: pd.Series,
) -> PillarScore:
    """Pilar 5: Inflation Expectations & Hurst Memory — Bobot 10%.

    - T10YIE (Breakeven Inflation): inflasi naik = emas penyimpan nilai (+score).
    - Hurst Exponent: H > 0.55 persistensi tren, H < 0.45 mean-reverting.
    """
    weight = 0.10
    has_inf = len(t10yie_series) >= 20
    has_gold = len(gold_d1_series) >= 200

    if not has_inf and not has_gold:
        return PillarScore(
            name="inflation_memory",
            weight=weight,
            raw_value=0.0,
            normalized_score=0.0,
            status=STATUS_DEFICIENT,
            detail="Data inflasi breakeven dan harga emas D1 tidak cukup.",
        )

    inf_score = 0.0
    last_inf = 2.0
    if has_inf:
        last_inf = float(t10yie_series.iloc[-1])
        # Breakeven > 2.3% = inflasi tinggi (+score), < 2.0% = stabil/rendah (-score)
        inf_score = float(np.clip((last_inf - 2.2) / 0.5, -1.0, 1.0))

    hurst_val = 0.50
    if has_gold:
        try:
            h = hurst_exponent(gold_d1_series, min_lag=2, max_lag=60)
            if not math.isnan(h):
                hurst_val = float(h)
        except Exception:
            hurst_val = 0.50

    # Hurst > 0.55 menambah keyakinan tren, Hurst < 0.45 mendukung pembalikan
    hurst_desc = "trending/persisten" if hurst_val > 0.55 else ("mean-reverting" if hurst_val < 0.45 else "random walk")
    score = float(np.clip(0.60 * inf_score + 0.40 * (hurst_val - 0.50) * 2.0, -1.0, 1.0))

    return PillarScore(
        name="inflation_memory",
        weight=weight,
        raw_value=round(last_inf, 2),
        normalized_score=round(score, 3),
        status=STATUS_OK,
        detail=f"Breakeven Inflasi: {last_inf:.2f}%, Hurst Emas D1: {hurst_val:.2f} ({hurst_desc}).",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. Evaluasi Keseluruhan Quant Market Review
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_quant_market_review(
    data_dir: Path | str | None = None,
    as_of: pd.Timestamp | None = None,
    symbol: str = "XAUUSDm",
) -> QuantMarketReview:
    """Evaluasi Quant Market Review lengkap untuk instrumen (XAUUSDm / BTCUSDm).

    Membaca berkas di `data_dir` (default: root / 'data'):
    - fred_dfii10.csv (TIPS Real Yield)
    - fred_dtwexbgs.csv / bars_dxy_m15.csv (Dollar)
    - cot.csv (CFTC noncommercial)
    - fred_vixcls.csv (VIX)
    - fred_dgs10.csv, fred_dgs2.csv (Yield Curve)
    - fred_t10yie.csv, bars_xauusd_ext_d1.csv / bars_btcusdt_h4.csv (Inflasi & Hurst)
    """
    if data_dir is None:
        p_data = Path(__file__).resolve().parent.parent.parent / "data"
    else:
        p_data = Path(data_dir)

    # 1. Muat deret data
    dfii10 = _load_fred_series(p_data / "fred_dfii10.csv", as_of)
    dtwex = _load_fred_series(p_data / "fred_dtwexbgs.csv", as_of)
    if len(dtwex) == 0:
        # Fallback DXY jika broad dollar tidak ada
        dtwex = _load_dxy_close(p_data / "bars_dxy_m15.csv", as_of)

    cot_df = _load_cot_df(p_data / "cot.csv", as_of)
    vix = _load_fred_series(p_data / "fred_vixcls.csv", as_of)
    dgs10 = _load_fred_series(p_data / "fred_dgs10.csv", as_of)
    dgs2 = _load_fred_series(p_data / "fred_dgs2.csv", as_of)
    t10yie = _load_fred_series(p_data / "fred_t10yie.csv", as_of)

    # Harga aset untuk Hurst (Emas D1 atau BTC H4/M15)
    asset_series = pd.Series(dtype=float)
    is_btc = "BTC" in symbol.upper()
    if is_btc:
        p_btc_h4 = p_data / "bars_btcusdt_h4.csv"
        p_btc_m15 = p_data / "bars_btcusdt_m15.csv"
        p_btc = p_btc_h4 if p_btc_h4.exists() else p_btc_m15
        if p_btc.exists():
            try:
                df_b = pd.read_csv(p_btc)
                col = "close" if "close" in df_b.columns else df_b.columns[4]
                asset_series = pd.to_numeric(df_b[col], errors="coerce").dropna()
            except Exception:
                asset_series = pd.Series(dtype=float)
    else:
        p_gold = p_data / "bars_xauusd_ext_d1.csv"
        if p_gold.exists():
            try:
                df_g = pd.read_csv(p_gold)
                col = "close" if "close" in df_g.columns else df_g.columns[4]
                asset_series = pd.to_numeric(df_g[col], errors="coerce").dropna()
            except Exception:
                asset_series = pd.Series(dtype=float)

    # 2. Hitung 5 Pilar
    p1 = compute_real_yield_pillar(dfii10)
    p2 = compute_dollar_pillar(dtwex)
    cot_res = compute_cot_contrarian_pillar(cot_df)
    cot_detail = cot_res.detail
    if is_btc and cot_res.status == STATUS_OK:
        cot_detail += " (Proxy Makro Emas)"
    p3 = PillarScore(
        name="cot_contrarian",
        weight=0.20,
        raw_value=cot_res.percentile_156w,
        normalized_score=cot_res.crowding_bias,
        status=cot_res.status,
        detail=cot_detail,
    )
    p4 = compute_risk_pillar(vix, dgs10, dgs2)
    p5 = compute_inflation_memory_pillar(t10yie, asset_series)

    pillars = {
        "real_yield": p1,
        "dollar_strength": p2,
        "cot_contrarian": p3,
        "risk_safe_haven": p4,
        "inflation_memory": p5,
    }

    # 3. Hitung Skor Komposit & Confidence
    valid_weight = sum(p.weight for p in pillars.values() if p.status == STATUS_OK)
    if valid_weight > 0.0:
        composite = sum(p.normalized_score * p.weight for p in pillars.values() if p.status == STATUS_OK) / valid_weight
        confidence = valid_weight  # 0.0 .. 1.0
    else:
        composite = 0.0
        confidence = 0.0

    # 4. Klasifikasi Rezim Pasar
    # Tradermonty macro regime mapping:
    if p4.status == STATUS_OK and p4.raw_value >= 25.0:
        regime = REGIME_RISK_OFF_FLIGHT
    elif composite >= 0.25 and p1.normalized_score >= 0.1:
        regime = REGIME_INFLATIONARY_EXPANSION
    elif composite <= -0.25 and p1.normalized_score <= -0.1:
        regime = REGIME_MONETARY_CONTRACTION
    elif abs(composite) <= 0.20 and p4.status == STATUS_OK and p4.raw_value < 16.0:
        regime = REGIME_GOLDILOCKS_EXPANSION
    else:
        regime = REGIME_TRANSITIONAL_NEUTRAL

    if composite >= 0.20:
        bias_label = "BULLISH"
    elif composite <= -0.20:
        bias_label = "BEARISH"
    else:
        bias_label = "NEUTRAL"

    as_of_str = (as_of.isoformat() if as_of is not None
                 else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))

    review = QuantMarketReview(
        regime=regime,
        composite_score=round(composite, 3),
        confidence=round(confidence, 2),
        bias_label=bias_label,
        pillars=pillars,
        cot=cot_res,
        as_of=as_of_str,
        summary_markdown="",
        symbol=symbol,
    )

    md = render_review_markdown(review)
    # Dataclass frozen -> buat salinan dengan markdown
    return QuantMarketReview(
        regime=review.regime,
        composite_score=review.composite_score,
        confidence=review.confidence,
        bias_label=review.bias_label,
        pillars=review.pillars,
        cot=review.cot,
        as_of=review.as_of,
        summary_markdown=md,
        symbol=symbol,
    )


def render_review_markdown(rev: QuantMarketReview) -> str:
    """Rakit laporan naratif Markdown Quant Market Review bergaya tradermonty."""
    p = rev.pillars
    sym = getattr(rev, "symbol", "XAUUSDm")
    is_btc = "BTC" in sym.upper()
    asset_label = "BTC/USD" if is_btc else "XAU/USD"
    asset_full = "Bitcoin (BTCUSDm)" if is_btc else "Emas (XAUUSDm)"

    lines = [
        f"### Quant Market Review & Macro Regime ({asset_label})",
        f"**Instrumen**: `{asset_full}` | **Rezim Makro**: `{rev.regime}` | **Skor Komposit**: `{rev.composite_score:+.2f}` ({rev.bias_label}) | **Confidence**: `{rev.confidence*100:.0f}%`",
        f"*As of*: {rev.as_of}",
        "",
        f"#### 1. Scoreboard 5 Pilar Makro ({asset_label})",
        f"1. **Real Yield Trend (30%)**: Skor `{p['real_yield'].normalized_score:+.2f}` — {p['real_yield'].detail}",
        f"2. **Dollar Strength (25%)**: Skor `{p['dollar_strength'].normalized_score:+.2f}` — {p['dollar_strength'].detail}",
        f"3. **COT Contrarian (20%)**: Skor `{p['cot_contrarian'].normalized_score:+.2f}` — {p['cot_contrarian'].detail}",
        f"4. **Risk Appetite & Haven (15%)**: Skor `{p['risk_safe_haven'].normalized_score:+.2f}` — {p['risk_safe_haven'].detail}",
        f"5. **Inflation & Memory (10%)**: Skor `{p['inflation_memory'].normalized_score:+.2f}` — {p['inflation_memory'].detail}",
        "",
        "#### 2. Disiplin COT Contrarian",
        f"• Status: **{rev.cot.classification}** (Persentil 156W: **{rev.cot.percentile_156w}%**, 26W: **{rev.cot.percentile_26w}%**)",
        f"• Posisi Bersih Spekulan Non-Komersial: **{rev.cot.net_position:,.0f} kontrak**",
    ]

    if rev.cot.classification == COT_CROWDED_LONG:
        lines.append("• ⚠ **PERINGATAN DISIPLIN**: Spekulan berada pada posisi ekstrim beli (>=90%). Dilarang mengejar BUY baru; waspadai long liquidation.")
    elif rev.cot.classification == COT_CROWDED_SHORT:
        lines.append("• ⚡ **PELUANG SQUEEZE**: Spekulan berada pada posisi ekstrim jual (<=10%). Waspadai short squeeze tajam ke atas.")
    else:
        lines.append("• Posisi spekulan dalam batas normal; tidak ada ancaman crowding ekstrim.")

    lines.append("")
    lines.append("#### 3. Panduan Taktis untuk Master Arbiter Hanzo")
    if rev.regime == REGIME_INFLATIONARY_EXPANSION:
        lines.append(f"• Rezim mendukung ekspansi bullish {asset_label} (real yield turun + inflasi tinggi). Utamakan konfirmasi Buy.")
    elif rev.regime == REGIME_MONETARY_CONTRACTION:
        lines.append(f"• Rezim kontraksi moneter (real yield naik + dolar perkasa). Tekanan jual dominan; batasi eksposur Buy {asset_label}.")
    elif rev.regime == REGIME_RISK_OFF_FLIGHT:
        lines.append("• Volatilitas pasar melonjak & risk-off. Utamakan perlindungan modal, perketat SL/ATR.")
    elif rev.regime == REGIME_GOLDILOCKS_EXPANSION:
        lines.append("• Volatilitas rendah & pasar tenang. Harga cenderung bergerak dalam rentang struktur (SMC S/R).")
    else:
        lines.append("• Pasar berada di fase transisi/sinyal campuran. Eksekusi hanya pada setup berkonfluensi tinggi.")

    return "\n".join(lines)
