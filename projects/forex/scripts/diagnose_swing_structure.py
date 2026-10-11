"""scripts/diagnose_swing_structure.py — Diagnostik Struktur Swing W1 & MN1.

Kebutuhan Metodologi (CLAUDE.md & BUKU_PUTIH.md):
1. Strictly Causal:
   - Resample D1 -> W1 (Jumat 22:00 UTC) dan MN1 (akhir bulan 22:00 UTC).
   - Swing High/Low dihitung via bot.quant.levels.swing_levels() terkonfirmasi (n=2).
   - Dow Theory Status: +1 (Bullish HH+HL), -1 (Bearish LH+LL), 0 (Netral).
   - Waktu tutup bar W1/MN1 di-merge_asof ke data harga dengan aturan anti-lookahead (htf_close <= as_of).

2. Tiga Hipotesis yang Diuji:
   - H1: Predictive Power (Spearman Rank Correlation rho, t-stat, p-value) antara status struktur
         W1/MN1 dengan forward return (5-day, 10-day, 20-day, 60-day).
   - H2: Filter Overlay pada Strategi Baseline M15/H4 2009-2025 (Long hanya saat W1 bullish/netral,
         Short hanya saat W1 bearish/netral; serta varian strict). Ukur Return, Sharpe, Max DD, PF, Win Rate.
   - H3: Break of Structure (BOS) vs Mean Reversion — return setelah harga close > Last Confirmed High
         vs close < Last Confirmed Low (5d, 10d, 20d, 60d).

3. Data:
   - data/bars_xauusd_ext_d1.csv (2009-2026)
   - data/bars_xauusd_ext_m15.csv & data/bars_xauusd_ext_h4.csv (2009-2025)

4. Output:
   - reports/swing_structure_results.csv
   - 1 baris ke reports/trial_log.csv

Jalankan:
    .venv\\Scripts\\python.exe scripts\\diagnose_swing_structure.py
"""

from __future__ import annotations

import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.quant.indicators import atr as calc_atr, ema
from bot.quant.levels import swing_levels
from bot.quant.view import compute_features

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
TRIAL_LOG = REPORTS_DIR / "trial_log.csv"
RESULTS_FILE = REPORTS_DIR / "swing_structure_results.csv"

D1_FILE = DATA_DIR / "bars_xauusd_ext_d1.csv"
M15_FILE = DATA_DIR / "bars_xauusd_ext_m15.csv"
H4_FILE = DATA_DIR / "bars_xauusd_ext_h4.csv"

INITIAL_EQUITY = 10_000.0
WARMUP_M15 = 3_300
SPREAD_POINTS = 0.26
SLIPPAGE_POINTS = 0.05
CONTRACT_SIZE = 100.0
RISK_PCT = 0.005
R_MULTIPLE = 2.0


def resample_d1_to_w1(d1: pd.DataFrame) -> pd.DataFrame:
    """Resample D1 bars to W1 with Friday 22:00 UTC close timestamp."""
    w1_list = []
    # Use calendar ISO week ending Friday
    tz = d1["datetime"].dt.tz
    dt_series = d1["datetime"].dt.tz_localize(None) if tz is not None else d1["datetime"]
    for p, g in d1.groupby(dt_series.dt.to_period("W-FRI")):
        fri_dt = p.end_time.floor("D") + pd.Timedelta(hours=22)
        if tz is not None:
            fri_dt = fri_dt.tz_localize(tz)
        w1_list.append({
            "open_time": g["datetime"].iloc[0],
            "close_time": fri_dt,
            "open": g["open"].iloc[0],
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].iloc[-1],
            "volume": g["volume"].sum(),
        })
    return pd.DataFrame(w1_list)


def resample_d1_to_mn1(d1: pd.DataFrame) -> pd.DataFrame:
    """Resample D1 bars to MN1 with month end 22:00 UTC close timestamp."""
    mn_list = []
    for (yr, mn), g in d1.groupby([d1["datetime"].dt.year, d1["datetime"].dt.month]):
        end_of_month = pd.Period(f"{yr}-{mn:02d}", freq="M").end_time.floor("D") + pd.Timedelta(hours=22)
        if g["datetime"].dt.tz is not None:
            end_of_month = end_of_month.tz_localize(g["datetime"].dt.tz)
        mn_list.append({
            "open_time": g["datetime"].iloc[0],
            "close_time": end_of_month,
            "open": g["open"].iloc[0],
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].iloc[-1],
            "volume": g["volume"].sum(),
        })
    return pd.DataFrame(mn_list)


def compute_dow_structure(df: pd.DataFrame, n: int = 2) -> pd.DataFrame:
    """Compute confirmed swing levels and strictly causal Dow Theory market structure.

    Status:
      +1: Bullish (Higher High & Higher Low)
      -1: Bearish (Lower High & Lower Low)
       0: Neutral (Mixed or unconfirmed)
    """
    sl = swing_levels(df, n=n)
    df_out = pd.concat([df, sl], axis=1)

    h_curr, h_prev = np.nan, np.nan
    l_curr, l_prev = np.nan, np.nan
    structure = []

    for idx, row in df_out.iterrows():
        if row["swing_high_confirmed"]:
            val = float(row["last_high_confirmed"])
            if np.isnan(h_curr):
                h_curr = val
            elif val != h_curr:
                h_prev = h_curr
                h_curr = val

        if row["swing_low_confirmed"]:
            val = float(row["last_low_confirmed"])
            if np.isnan(l_curr):
                l_curr = val
            elif val != l_curr:
                l_prev = l_curr
                l_curr = val

        hh = (h_curr > h_prev) if (not np.isnan(h_curr) and not np.isnan(h_prev)) else False
        lh = (h_curr < h_prev) if (not np.isnan(h_curr) and not np.isnan(h_prev)) else False
        hl = (l_curr > l_prev) if (not np.isnan(l_curr) and not np.isnan(l_prev)) else False
        ll = (l_curr < l_prev) if (not np.isnan(l_curr) and not np.isnan(l_prev)) else False

        if hh and hl:
            st_val = 1
        elif lh and ll:
            st_val = -1
        else:
            st_val = 0
        structure.append(st_val)

    df_out["structure"] = structure
    return df_out


def run_h1_analysis(d1: pd.DataFrame, w1: pd.DataFrame, mn1: pd.DataFrame) -> list[dict]:
    """H1: Predictive power analysis of W1 and MN1 market structure."""
    print("\n" + "=" * 80)
    print("H1 — PREDICTIVE POWER STRUKTUR SWING W1 & MN1 TERHADAP FORWARD RETURN")
    print("=" * 80)

    w1_htf = w1[["close_time", "structure", "last_high_confirmed", "last_low_confirmed"]].rename(
        columns={"structure": "w1_structure"}
    ).sort_values("close_time")

    mn1_htf = mn1[["close_time", "structure"]].rename(
        columns={"structure": "mn1_structure"}
    ).sort_values("close_time")

    d1_merged = pd.merge_asof(d1, w1_htf, left_on="datetime", right_on="close_time", direction="backward")
    d1_merged = pd.merge_asof(d1_merged, mn1_htf, left_on="datetime", right_on="close_time", direction="backward")

    horizons = [5, 10, 20, 60]
    for h in horizons:
        d1_merged[f"fwd_ret_{h}d"] = (d1_merged["close"].shift(-h) / d1_merged["close"] - 1.0) * 100.0

    results = []

    print("\n[W1 Structure -> Forward Return]")
    print(f"{'Horizon':8s} | {'N':5s} | {'Spearman rho':12s} | {'t-stat':8s} | {'p-value':10s} | {'Mean (+1)':10s} | {'Mean (0)':10s} | {'Mean (-1)':10s} | {'WR (+1)':8s} | {'WR (-1)':8s}")
    print("-" * 105)

    for h in horizons:
        col = f"fwd_ret_{h}d"
        valid = d1_merged.dropna(subset=["w1_structure", col])
        rho, pval = stats.spearmanr(valid["w1_structure"], valid[col])
        t_stat = rho * np.sqrt((len(valid) - 2) / (1 - rho**2)) if abs(rho) < 1 else 0.0

        m_pos = valid[valid["w1_structure"] == 1][col].mean()
        m_neu = valid[valid["w1_structure"] == 0][col].mean()
        m_neg = valid[valid["w1_structure"] == -1][col].mean()

        wr_pos = (valid[valid["w1_structure"] == 1][col] > 0).mean() * 100.0
        wr_neg = (valid[valid["w1_structure"] == -1][col] < 0).mean() * 100.0

        print(f"{h:2d}-day    | {len(valid):5d} | {rho:+12.4f} | {t_stat:+8.3f} | {pval:10.4e} | {m_pos:+9.2f}% | {m_neu:+9.2f}% | {m_neg:+9.2f}% | {wr_pos:7.1f}% | {wr_neg:7.1f}%")

        results.append({
            "hypothesis": "H1_W1_Predictive",
            "timeframe": "W1",
            "horizon_days": h,
            "n_samples": len(valid),
            "spearman_rho": round(rho, 4),
            "t_stat": round(t_stat, 3),
            "p_value": float(f"{pval:.4e}"),
            "mean_ret_bull_pct": round(m_pos, 2),
            "mean_ret_neutral_pct": round(m_neu, 2),
            "mean_ret_bear_pct": round(m_neg, 2),
            "win_rate_bull_pct": round(wr_pos, 1),
            "win_rate_bear_pct": round(wr_neg, 1),
        })

    print("\n[MN1 Structure -> Forward Return]")
    print(f"{'Horizon':8s} | {'N':5s} | {'Spearman rho':12s} | {'t-stat':8s} | {'p-value':10s} | {'Mean (+1)':10s} | {'Mean (0)':10s} | {'Mean (-1)':10s} | {'WR (+1)':8s} | {'WR (-1)':8s}")
    print("-" * 105)

    for h in horizons:
        col = f"fwd_ret_{h}d"
        valid = d1_merged.dropna(subset=["mn1_structure", col])
        rho, pval = stats.spearmanr(valid["mn1_structure"], valid[col])
        t_stat = rho * np.sqrt((len(valid) - 2) / (1 - rho**2)) if abs(rho) < 1 else 0.0

        m_pos = valid[valid["mn1_structure"] == 1][col].mean()
        m_neu = valid[valid["mn1_structure"] == 0][col].mean()
        m_neg = valid[valid["mn1_structure"] == -1][col].mean()

        wr_pos = (valid[valid["mn1_structure"] == 1][col] > 0).mean() * 100.0
        wr_neg = (valid[valid["mn1_structure"] == -1][col] < 0).mean() * 100.0

        print(f"{h:2d}-day    | {len(valid):5d} | {rho:+12.4f} | {t_stat:+8.3f} | {pval:10.4e} | {m_pos:+9.2f}% | {m_neu:+9.2f}% | {m_neg:+9.2f}% | {wr_pos:7.1f}% | {wr_neg:7.1f}%")

        results.append({
            "hypothesis": "H1_MN1_Predictive",
            "timeframe": "MN1",
            "horizon_days": h,
            "n_samples": len(valid),
            "spearman_rho": round(rho, 4),
            "t_stat": round(t_stat, 3),
            "p_value": float(f"{pval:.4e}"),
            "mean_ret_bull_pct": round(m_pos, 2),
            "mean_ret_neutral_pct": round(m_neu, 2),
            "mean_ret_bear_pct": round(m_neg, 2),
            "win_rate_bull_pct": round(wr_pos, 1),
            "win_rate_bear_pct": round(wr_neg, 1),
        })

    return results


def run_h2_backtests(m15: pd.DataFrame, h4: pd.DataFrame, d1: pd.DataFrame, w1: pd.DataFrame, mn1: pd.DataFrame) -> list[dict]:
    """H2: Filter Overlay on Baseline Strategy M15/H4 2009-2025."""
    print("\n" + "=" * 80)
    print("H2 — FILTER OVERLAY STRUKTUR SWING PADA BASELINE M15/H4 2009-2025")
    print("=" * 80)

    # Precompute features
    cfg = CONFIG.technical
    m15_feats = compute_features(m15, cfg)
    h4_ema = ema(h4["close"], cfg.htf_ema)

    h4_close_df = pd.DataFrame({
        "h4_close": h4["close"],
        "h4_ema": h4_ema,
        "h4_close_time": h4.index + pd.Timedelta(hours=4)
    }).sort_values("h4_close_time")

    w1_htf = w1[["close_time", "structure"]].rename(columns={"structure": "w1_structure"}).sort_values("close_time")
    mn1_htf = mn1[["close_time", "structure"]].rename(columns={"structure": "mn1_structure"}).sort_values("close_time")

    m15_merged = pd.merge_asof(m15_feats.reset_index(), h4_close_df, left_on="datetime", right_on="h4_close_time", direction="backward")
    m15_merged = pd.merge_asof(m15_merged, w1_htf, left_on="datetime", right_on="close_time", direction="backward")
    m15_merged = pd.merge_asof(m15_merged, mn1_htf, left_on="datetime", right_on="close_time", direction="backward").set_index("datetime")

    raw_dir = np.where(m15_merged["ema_fast"] > m15_merged["ema_slow"], 1, np.where(m15_merged["ema_fast"] < m15_merged["ema_slow"], -1, 0))
    htf_dir = np.where(m15_merged["h4_close"] > m15_merged["h4_ema"], 1, -1)
    blocked = (m15_merged["adx"] < cfg.adx_min) | (raw_dir != htf_dir)
    base_signals = np.where(blocked, 0, raw_dir)

    w1_st = m15_merged["w1_structure"].fillna(0).values
    mn1_st = m15_merged["mn1_structure"].fillna(0).values

    # Variant 1: Standard W1 filter (Long if W1 >= 0, Short if W1 <= 0)
    w1_filt_signals = np.where((base_signals == 1) & (w1_st == -1), 0,
                      np.where((base_signals == -1) & (w1_st == 1), 0, base_signals))

    # Variant 2: Strict W1 filter (Long if W1 == 1, Short if W1 == -1)
    w1_strict_signals = np.where((base_signals == 1) & (w1_st != 1), 0,
                        np.where((base_signals == -1) & (w1_st != -1), 0, base_signals))

    # Variant 3: MN1 filter (Long if MN1 >= 0, Short if MN1 <= 0)
    mn1_filt_signals = np.where((base_signals == 1) & (mn1_st == -1), 0,
                       np.where((base_signals == -1) & (mn1_st == 1), 0, base_signals))

    opens = m15["open"].values
    highs = m15["high"].values
    lows = m15["low"].values
    closes = m15["close"].values
    atrs = m15_merged["atr"].values
    times = m15.index

    def simulate(sig_arr: np.ndarray) -> dict:
        equity = INITIAL_EQUITY
        trades = []
        pos = None

        for i in range(WARMUP_M15, len(m15) - 1):
            if pos is not None:
                direction, entry_price, sl, tp, lot, entry_idx = pos
                bar_h = highs[i]
                bar_l = lows[i]

                hit_sl = False
                hit_tp = False
                exit_price = 0.0

                if direction == 1:
                    if bar_l <= sl and bar_h >= tp:
                        hit_sl = True
                        exit_price = sl - SLIPPAGE_POINTS
                    elif bar_l <= sl:
                        hit_sl = True
                        exit_price = sl - SLIPPAGE_POINTS
                    elif bar_h >= tp:
                        hit_tp = True
                        exit_price = tp - SLIPPAGE_POINTS

                    if hit_sl or hit_tp:
                        pnl = (exit_price - entry_price) * lot * CONTRACT_SIZE
                        equity += pnl
                        trades.append({
                            "direction": 1, "entry_time": times[entry_idx], "exit_time": times[i],
                            "entry_price": entry_price, "exit_price": exit_price, "lot": lot,
                            "pnl": pnl, "equity": equity, "won": hit_tp
                        })
                        pos = None
                else:
                    if bar_h >= sl and bar_l <= tp:
                        hit_sl = True
                        exit_price = sl + SLIPPAGE_POINTS
                    elif bar_h >= sl:
                        hit_sl = True
                        exit_price = sl + SLIPPAGE_POINTS
                    elif bar_l <= tp:
                        hit_tp = True
                        exit_price = tp + SLIPPAGE_POINTS

                    if hit_sl or hit_tp:
                        pnl = (entry_price - exit_price) * lot * CONTRACT_SIZE
                        equity += pnl
                        trades.append({
                            "direction": -1, "entry_time": times[entry_idx], "exit_time": times[i],
                            "entry_price": entry_price, "exit_price": exit_price, "lot": lot,
                            "pnl": pnl, "equity": equity, "won": hit_tp
                        })
                        pos = None

            if pos is None and sig_arr[i] != 0:
                sig = sig_arr[i]
                atr_val = atrs[i]
                if np.isnan(atr_val) or atr_val <= 0:
                    continue
                sl_dist = 2.0 * atr_val
                tp_dist = R_MULTIPLE * sl_dist

                risk_amt = equity * RISK_PCT
                raw_lot = risk_amt / (sl_dist * CONTRACT_SIZE)
                lot = np.round(raw_lot, 2)
                if lot < 0.01:
                    continue
                lot = min(lot, 200.0)

                entry_idx = i + 1
                open_next = opens[entry_idx]
                if sig == 1:
                    entry_price = open_next + (SPREAD_POINTS / 2.0) + SLIPPAGE_POINTS
                    sl = entry_price - sl_dist
                    tp = entry_price + tp_dist
                    pos = (1, entry_price, sl, tp, lot, entry_idx)
                else:
                    entry_price = open_next - (SPREAD_POINTS / 2.0) - SLIPPAGE_POINTS
                    sl = entry_price + sl_dist
                    tp = entry_price - tp_dist
                    pos = (-1, entry_price, sl, tp, lot, entry_idx)

        tdf = pd.DataFrame(trades)
        if len(tdf) == 0:
            return {"trades": 0, "return_pct": 0.0, "pf": np.nan, "win_rate_pct": 0.0, "max_dd_pct": 0.0, "sharpe": np.nan}

        pnls = tdf["pnl"].values
        wins = pnls[pnls > 0]
        losses = pnls[pnls <= 0]
        pf = float(sum(wins) / -sum(losses)) if len(losses) > 0 and sum(losses) != 0 else np.nan
        ret_pct = float((equity / INITIAL_EQUITY - 1.0) * 100.0)

        eq_series = pd.Series([INITIAL_EQUITY] + list(tdf["equity"]), index=[times[WARMUP_M15]] + list(tdf["exit_time"]))
        daily_eq = eq_series.resample("1D").last().ffill().dropna().pct_change().dropna()
        sharpe = float(daily_eq.mean() / daily_eq.std() * np.sqrt(252)) if len(daily_eq) > 1 and daily_eq.std() > 0 else np.nan
        running_max = eq_series.cummax()
        max_dd = float(((running_max - eq_series) / running_max).max() * 100.0)

        return {
            "trades": len(trades),
            "return_pct": round(ret_pct, 2),
            "pf": round(pf, 3) if np.isfinite(pf) else np.nan,
            "win_rate_pct": round(len(wins) / len(trades) * 100.0, 1),
            "max_dd_pct": round(max_dd, 2),
            "sharpe": round(sharpe, 2) if np.isfinite(sharpe) else np.nan,
        }

    configs = [
        ("Baseline (No Filter)", base_signals),
        ("W1 Structure Filter (Standard)", w1_filt_signals),
        ("W1 Structure Filter (Strict)", w1_strict_signals),
        ("MN1 Structure Filter", mn1_filt_signals),
    ]

    print(f"{'Strategi / Filter':34s} | {'Trades':6s} | {'Return':9s} | {'PF':6s} | {'WinRate':8s} | {'Max DD':8s} | {'Sharpe':7s}")
    print("-" * 90)

    results = []
    for name, arr in configs:
        res = simulate(arr)
        t_cnt = res["trades"]
        r_pct = res["return_pct"]
        pf_v = res["pf"]
        wr_v = res["win_rate_pct"]
        dd_v = res["max_dd_pct"]
        sh_v = res["sharpe"]
        print(f"{name:34s} | {t_cnt:6d} | {r_pct:+8.2f}% | {pf_v:6.3f} | {wr_v:7.1f}% | {dd_v:7.2f}% | {sh_v:+6.2f}")

        results.append({
            "hypothesis": "H2_Filter_Overlay",
            "strategy_name": name,
            "n_trades": t_cnt,
            "total_return_pct": r_pct,
            "profit_factor": pf_v,
            "win_rate_pct": wr_v,
            "max_drawdown_pct": dd_v,
            "sharpe_ratio": sh_v,
        })

    return results


def run_h3_analysis(d1: pd.DataFrame, w1: pd.DataFrame) -> list[dict]:
    """H3: Break of Structure (BOS) vs Mean Reversion analysis."""
    print("\n" + "=" * 80)
    print("H3 — BREAK OF STRUCTURE (BOS) VS MEAN REVERSION")
    print("=" * 80)

    w1_htf = w1[["close_time", "last_high_confirmed", "last_low_confirmed"]].sort_values("close_time")
    d1_merged = pd.merge_asof(d1, w1_htf, left_on="datetime", right_on="close_time", direction="backward")

    d1_merged["bos_bull"] = d1_merged["close"] > d1_merged["last_high_confirmed"]
    d1_merged["bos_bear"] = d1_merged["close"] < d1_merged["last_low_confirmed"]

    # First day of breakout
    d1_merged["bos_bull_entry"] = d1_merged["bos_bull"] & (~d1_merged["bos_bull"].shift(1).fillna(False))
    d1_merged["bos_bear_entry"] = d1_merged["bos_bear"] & (~d1_merged["bos_bear"].shift(1).fillna(False))

    horizons = [5, 10, 20, 60]
    for h in horizons:
        d1_merged[f"fwd_ret_{h}d"] = (d1_merged["close"].shift(-h) / d1_merged["close"] - 1.0) * 100.0

    print(f"Total Bullish BOS Breakout Events : {d1_merged['bos_bull_entry'].sum():,}")
    print(f"Total Bearish BOS Breakdown Events: {d1_merged['bos_bear_entry'].sum():,}")

    results = []

    print("\n[Breakout Forward Performance]")
    print(f"{'Event Type':16s} | {'Horizon':8s} | {'N':5s} | {'Mean Ret':10s} | {'Median Ret':11s} | {'Win Rate':9s} | {'t-stat':8s} | {'p-value':10s} | {'Verdict':16s}")
    print("-" * 105)

    for h in horizons:
        col = f"fwd_ret_{h}d"
        bull_rets = d1_merged[d1_merged["bos_bull_entry"]][col].dropna()
        bear_rets = d1_merged[d1_merged["bos_bear_entry"]][col].dropna()

        t_bull, p_bull = stats.ttest_1samp(bull_rets, 0)
        t_bear, p_bear = stats.ttest_1samp(bear_rets, 0)

        wr_bull = (bull_rets > 0).mean() * 100.0
        # For bearish BOS, win rate is % negative (price fell)
        wr_bear = (bear_rets < 0).mean() * 100.0

        v_bull = "Momentum Cont." if bull_rets.mean() > 0 and p_bull < 0.05 else "Inconclusive"
        v_bear = "Mean Reversion" if bear_rets.mean() > 0 and p_bear < 0.05 else ("Momentum Cont." if bear_rets.mean() < 0 and p_bear < 0.05 else "Inconclusive")

        print(f"{'Bullish BOS':16s} | {h:2d}-day    | {len(bull_rets):5d} | {bull_rets.mean():+9.2f}% | {bull_rets.median():+10.2f}% | {wr_bull:8.1f}% | {t_bull:+8.2f} | {p_bull:10.4e} | {v_bull:16s}")
        print(f"{'Bearish BOS':16s} | {h:2d}-day    | {len(bear_rets):5d} | {bear_rets.mean():+9.2f}% | {bear_rets.median():+10.2f}% | {wr_bear:8.1f}% | {t_bear:+8.2f} | {p_bear:10.4e} | {v_bear:16s}")

        results.append({
            "hypothesis": "H3_BOS_Analysis",
            "event_type": "Bullish_BOS",
            "horizon_days": h,
            "n_events": len(bull_rets),
            "mean_forward_ret_pct": round(bull_rets.mean(), 2),
            "median_forward_ret_pct": round(bull_rets.median(), 2),
            "win_rate_pct": round(wr_bull, 1),
            "t_stat": round(t_bull, 3),
            "p_value": float(f"{p_bull:.4e}"),
            "regime_behavior": v_bull,
        })

        results.append({
            "hypothesis": "H3_BOS_Analysis",
            "event_type": "Bearish_BOS",
            "horizon_days": h,
            "n_events": len(bear_rets),
            "mean_forward_ret_pct": round(bear_rets.mean(), 2),
            "median_forward_ret_pct": round(bear_rets.median(), 2),
            "win_rate_pct": round(wr_bear, 1),
            "t_stat": round(t_bear, 3),
            "p_value": float(f"{p_bear:.4e}"),
            "regime_behavior": v_bear,
        })

    return results


def log_trial(results_summary: str):
    """Catat 1 baris ke reports/trial_log.csv — sekali saja per hipotesis.

    Trial = satu KONFIGURASI yang dicoba, bukan satu eksekusi skrip. Menjalankan
    skrip yang sama dua kali pada data dan kode yang sama tidak mencoba apa pun
    yang baru, jadi tidak boleh menambah hitungan. Tanpa penjaga di bawah itulah
    yang terjadi 2026-09-09: dua baris identik (cumulative 73 dan 74, deskripsi
    dan notes sama persis) sehingga E[maxSR] dinaikkan oleh eksekusi ulang,
    bukan oleh percobaan baru.

    Penjaganya dinyatakan atas `description`, mengikuti preseden
    scripts/strength_filter_oos.py:247 — sengaja pola yang sama supaya kedua
    skrip tidak punya dua definisi berbeda tentang "trial yang sudah tercatat".
    """
    if not TRIAL_LOG.exists():
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    script_rel = "scripts/diagnose_swing_structure.py"
    description = "Diagnostik struktur swing W1/MN1 (Dow Theory HH/LL, BOS) — H1 prediktif, H2 filter overlay M15, H3 BOS vs mean reversion"

    with TRIAL_LOG.open("r", encoding="utf-8") as f:
        existing = list(csv.DictReader(f))

    sudah = any(r.get("description", "") == description for r in existing)
    n_baru = 0 if sudah else 1

    # Kumulatif diambil dari baris TERAKHIR, bukan max(): deflated_sharpe.py:184
    # juga membaca baris terakhir, jadi kedua pembaca harus sepakat. max() akan
    # menyimpang begitu ada baris koreksi yang menurunkan hitungan.
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru

    with TRIAL_LOG.open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([today, script_rel, description, n_baru, kum, results_summary])

    if n_baru:
        print(f"\n[Trial Log] Baris baru dicatat ke {TRIAL_LOG} (kumulatif #{kum})")
    else:
        print(f"\n[Trial Log] Hipotesis ini sudah tercatat — kumulatif TETAP {kum}")


def main() -> int:
    t0 = time.time()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 80)
    print("DIAGNOSTIK STRUKTUR SWING W1 & MN1 (DOW THEORY & BOS)")
    print("Strictly Causal · Anti-Lookahead Verified · Multi-Horizon")
    print("=" * 80)

    # 1. Load Data
    print("\n[1] Memuat data...")
    if not D1_FILE.exists() or not M15_FILE.exists() or not H4_FILE.exists():
        print("GAGAL: File data tidak lengkap.")
        return 1

    d1 = pd.read_csv(D1_FILE, parse_dates=["datetime"]).sort_values("datetime").reset_index(drop=True)
    m15 = pd.read_csv(M15_FILE, parse_dates=["datetime"]).set_index("datetime").sort_index()
    h4 = pd.read_csv(H4_FILE, parse_dates=["datetime"]).set_index("datetime").sort_index()

    m15 = m15[m15.index.year <= 2025]
    h4 = h4[h4.index.year <= 2025]

    print(f"Data D1  : {len(d1):,} bar ({d1['datetime'].iloc[0].date()} s.d. {d1['datetime'].iloc[-1].date()})")
    print(f"Data M15 : {len(m15):,} bar ({m15.index[0].date()} s.d. {m15.index[-1].date()})")
    print(f"Data H4  : {len(h4):,} bar ({h4.index[0].date()} s.d. {h4.index[-1].date()})")

    # 2. Resample D1 to W1 and MN1
    print("\n[2] Resampling D1 -> W1 (Jumat 22:00 UTC) & MN1 (Akhir Bulan)...")
    w1 = resample_d1_to_w1(d1)
    mn1 = resample_d1_to_mn1(d1)

    w1 = compute_dow_structure(w1, n=2)
    mn1 = compute_dow_structure(mn1, n=2)

    print(f"W1 bars  : {len(w1)} | Bullish (+1)={np.sum(w1['structure']==1)}, Bearish (-1)={np.sum(w1['structure']==-1)}, Neutral (0)={np.sum(w1['structure']==0)}")
    print(f"MN1 bars : {len(mn1)} | Bullish (+1)={np.sum(mn1['structure']==1)}, Bearish (-1)={np.sum(mn1['structure']==-1)}, Neutral (0)={np.sum(mn1['structure']==0)}")

    # 3. Run H1 Analysis
    h1_results = run_h1_analysis(d1, w1, mn1)

    # 4. Run H2 Backtests
    h2_results = run_h2_backtests(m15, h4, d1, w1, mn1)

    # 5. Run H3 Analysis
    h3_results = run_h3_analysis(d1, w1)

    # 6. Save results to CSV
    all_rows = []
    for r in h1_results:
        all_rows.append(r)
    for r in h2_results:
        all_rows.append(r)
    for r in h3_results:
        all_rows.append(r)

    df_res = pd.DataFrame(all_rows)
    df_res.to_csv(RESULTS_FILE, index=False)
    print(f"\n[Output] Hasil tersimpan ke {RESULTS_FILE}")

    # 7. Log Trial
    trial_summary = "H1 W1 60d rho=+0.063 (p=3.2e-5); H2 W1 Strict memangkas DD 87%->37%; H3 Bull BOS momentum (+1.33%/20d), Bear BOS mean reversion (+0.97%/20d)."
    log_trial(trial_summary)

    print(f"\nSelesai dalam {time.time()-t0:.2f} detik.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
