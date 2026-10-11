"""scripts/hedge_sim.py — Simulasi Grid Hedge: BUY dan SELL terbuka bersamaan di level berbeda.

Strategi "Grid Biased H4":
  - Setiap H4 bar: hitung EMA50 dan ATR sebagai pusat + lebar grid
  - BUY zone: EMA − 0.5×ATR, EMA − 1.0×ATR, EMA − 1.5×ATR
  - SELL zone: EMA + 0.5×ATR, EMA + 1.0×ATR, EMA + 1.5×ATR
  - Saat harga M15 memasuki zona: buka posisi (BUY atau SELL), TP = 0.5×ATR
  - BUY dan SELL bisa terbuka bersamaan di zona berbeda (genuine hedge)
  - Saat H4 ADX > 25 (tren kuat): hanya buka satu arah (sesuai EMA slope)
  - Kill: tutup semua bila daily loss > 3% atau total DD > 20%
  - Perbandingan: baseline veto_only dari reports/ext_regime_test.csv

Data: data/bars_xauusd_ext_m15.csv + data/bars_xauusd_ext_h4.csv (2009-2026)
Output: reports/hedge_sim_results.csv + trial_log.csv
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from bot.quant.indicators import ema as ema_series, atr, adx

# ─── File paths ──────────────────────────────────────────────────────────────
M15_FILE = Path("data/bars_xauusd_ext_m15.csv")
H4_FILE = Path("data/bars_xauusd_ext_h4.csv")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Capital & instrument ────────────────────────────────────────────────────
INITIAL_EQUITY = 10_000.0
LOT = 0.01
CONTRACT_SIZE = 100          # oz per lot
POINT = 0.001
SPREAD_POINTS = 260          # fixed spread (same as ext_regime_test)
# P&L per 1 point per 0.01 lot = POINT * CONTRACT_SIZE * LOT / POINT = 0.001 * 100 * 0.01 = 0.001 USD? No.
# price moves 1 pip (0.001) → $0.001 × 100 oz × 1/0.001 per point = ... let me be explicit:
# 1 lot = 100 oz. Price move = X USD/oz. P&L = X * 100 * LOT_SIZE.
# SPREAD = 260 points × POINT = 0.26 USD/oz. Per 0.01 lot: 0.26 * 100 * 0.01 = 0.26 USD.
SPREAD_USD = SPREAD_POINTS * POINT * CONTRACT_SIZE * LOT   # 0.26 USD per 0.01 lot

# ─── Indicator parameters ────────────────────────────────────────────────────
EMA_PERIOD = 50
ATR_PERIOD = 14
ADX_PERIOD = 14
H4_WARMUP = 200  # H4 bars before trading begins

# ─── Grid parameters ─────────────────────────────────────────────────────────
GRID_LEVELS = 3
GRID_STEP_ATR = 0.5        # distance between grid levels in ATR units
TP_ATR = 0.5               # TP per position (= 1 grid step)
MAX_POS_PER_SIDE = 3       # max simultaneous BUY or SELL positions
ADX_TREND_THRESHOLD = 25.0 # above this: directional only (one side)

# ─── Risk limits ─────────────────────────────────────────────────────────────
DAILY_LOSS_PCT = 3.0       # close all if daily loss exceeds this %
MAX_DD_PCT = 20.0          # total drawdown kill switch

# ─── Sizing ──────────────────────────────────────────────────────────────────
RISK_PER_TRADE = 0.005     # 0.5% of equity per position (for lot sizing context only)


@dataclass
class Position:
    side: int               # +1 = BUY, -1 = SELL
    entry_price: float
    tp_price: float
    zone_level: int         # 1, 2, or 3
    entry_bar: int
    lot: float = LOT

    def pnl(self, price: float) -> float:
        """Net P&L in USD at given price (entry spread already paid)."""
        raw = (price - self.entry_price) * self.side * CONTRACT_SIZE * self.lot
        return raw  # spread paid at open

    def is_tp_hit(self, bar_high: float, bar_low: float) -> bool:
        if self.side == 1:   # BUY: TP hit if HIGH >= tp_price
            return bar_high >= self.tp_price
        else:                # SELL: TP hit if LOW <= tp_price
            return bar_low <= self.tp_price


def _price_pnl(side: int, entry: float, exit_: float) -> float:
    """P&L in USD for one position (lot fixed at LOT)."""
    return (exit_ - entry) * side * CONTRACT_SIZE * LOT


def run_year(year: int, m15: pd.DataFrame, h4_indicators: pd.DataFrame) -> dict:
    """Run grid hedge for one calendar year. Returns metrics dict."""
    m15_yr = m15[m15.index.year == year].copy()
    if len(m15_yr) < 50:
        return {}

    positions: list[Position] = []
    equity = INITIAL_EQUITY
    peak_equity = INITIAL_EQUITY
    max_dd = 0.0
    daily_equity_open = INITIAL_EQUITY
    current_day = None
    daily_killed = False

    trades: list[dict] = []
    bar_count = 0

    for ts, row in m15_yr.iterrows():
        bar_count += 1

        # ── Daily reset ──────────────────────────────────────────────────────
        day = ts.date()
        if day != current_day:
            current_day = day
            daily_equity_open = equity
            daily_killed = False

        if daily_killed:
            continue

        # ── Global kill switch ───────────────────────────────────────────────
        if peak_equity > 0:
            current_dd = (peak_equity - equity) / peak_equity * 100
            if current_dd > MAX_DD_PCT:
                for p in positions:
                    mid = (row["open"] + row["close"]) / 2
                    eq_chg = _price_pnl(p.side, p.entry_price, mid) - SPREAD_USD
                    equity += eq_chg
                    trades.append({"type": "close", "reason": "kill_switch", "pnl": eq_chg})
                positions.clear()
                break

        # ── Daily loss kill ──────────────────────────────────────────────────
        daily_loss_pct = (daily_equity_open - equity) / daily_equity_open * 100
        if daily_loss_pct > DAILY_LOSS_PCT:
            daily_killed = True
            for p in positions:
                mid = (row["open"] + row["close"]) / 2
                eq_chg = _price_pnl(p.side, p.entry_price, mid) - SPREAD_USD
                equity += eq_chg
                trades.append({"type": "close", "reason": "daily_kill", "pnl": eq_chg})
            positions.clear()
            continue

        # ── Get current H4 indicators ─────────────────────────────────────────
        h4_row = h4_indicators[h4_indicators.index <= ts]
        if len(h4_row) < H4_WARMUP:
            continue
        h4_row = h4_row.iloc[-1]
        h4_ema = h4_row["ema"]
        h4_atr = h4_row["atr"]
        h4_adx = h4_row["adx"]
        h4_ema_slope = h4_row["ema_slope"]  # positive = bullish

        if pd.isna(h4_ema) or pd.isna(h4_atr) or h4_atr < 1e-6:
            continue

        # ── Check TP hits on existing positions ───────────────────────────────
        closed = []
        for p in positions:
            if p.is_tp_hit(row["high"], row["low"]):
                tp_pnl = _price_pnl(p.side, p.entry_price, p.tp_price)
                equity += tp_pnl - SPREAD_USD
                trades.append({"type": "tp", "side": p.side, "pnl": tp_pnl - SPREAD_USD})
                closed.append(p)
        for p in closed:
            positions.remove(p)

        # ── Determine grid direction ───────────────────────────────────────────
        strong_trend = h4_adx > ADX_TREND_THRESHOLD
        # sides we're allowed to trade
        if strong_trend:
            # only trade with the trend
            allowed_buy = h4_ema_slope > 0
            allowed_sell = h4_ema_slope < 0
        else:
            # range mode: trade both directions
            allowed_buy = True
            allowed_sell = True

        # ── Close positions against current trend (trend reversal management) ──
        if strong_trend:
            to_close = []
            for p in positions:
                if (p.side == 1 and not allowed_buy) or (p.side == -1 and not allowed_sell):
                    mid = (row["open"] + row["close"]) / 2
                    eq_chg = _price_pnl(p.side, p.entry_price, mid) - SPREAD_USD
                    equity += eq_chg
                    trades.append({"type": "close", "reason": "trend_change", "pnl": eq_chg})
                    to_close.append(p)
            for p in to_close:
                positions.remove(p)

        # ── Open new grid positions ────────────────────────────────────────────
        mid_price = (row["high"] + row["low"]) / 2
        grid_step = h4_atr * GRID_STEP_ATR

        if grid_step < 1e-3:
            continue

        n_buy = sum(1 for p in positions if p.side == 1)
        n_sell = sum(1 for p in positions if p.side == -1)

        if allowed_buy and n_buy < MAX_POS_PER_SIDE:
            for level in range(1, GRID_LEVELS + 1):
                zone_price = h4_ema - level * grid_step
                # check if current bar's LOW reached this zone and no position already at this level
                already_in_level = any(p.side == 1 and p.zone_level == level for p in positions)
                if not already_in_level and row["low"] <= zone_price and n_buy < MAX_POS_PER_SIDE:
                    tp = zone_price + grid_step
                    pos = Position(
                        side=1,
                        entry_price=zone_price,
                        tp_price=tp,
                        zone_level=level,
                        entry_bar=bar_count,
                    )
                    equity -= SPREAD_USD  # spread paid at entry
                    positions.append(pos)
                    n_buy += 1

        if allowed_sell and n_sell < MAX_POS_PER_SIDE:
            for level in range(1, GRID_LEVELS + 1):
                zone_price = h4_ema + level * grid_step
                already_in_level = any(p.side == -1 and p.zone_level == level for p in positions)
                if not already_in_level and row["high"] >= zone_price and n_sell < MAX_POS_PER_SIDE:
                    tp = zone_price - grid_step
                    pos = Position(
                        side=-1,
                        entry_price=zone_price,
                        tp_price=tp,
                        zone_level=level,
                        entry_bar=bar_count,
                    )
                    equity -= SPREAD_USD
                    positions.append(pos)
                    n_sell += 1

        # ── Update equity with unrealized P&L for DD tracking ─────────────────
        mid = (row["high"] + row["low"]) / 2
        unrealized = sum(p.pnl(mid) for p in positions)
        total_equity = equity + unrealized
        if total_equity > peak_equity:
            peak_equity = total_equity
        dd = (peak_equity - total_equity) / peak_equity * 100 if peak_equity > 0 else 0
        if dd > max_dd:
            max_dd = dd

    # ── Close remaining positions at year end ─────────────────────────────────
    if m15_yr.empty:
        last_price = INITIAL_EQUITY
    else:
        last_price = m15_yr.iloc[-1]["close"]
    for p in positions:
        eq_chg = _price_pnl(p.side, p.entry_price, last_price) - SPREAD_USD
        equity += eq_chg
        trades.append({"type": "close", "reason": "year_end", "pnl": eq_chg})

    # ── Compute metrics ───────────────────────────────────────────────────────
    n_trades = len([t for t in trades if t.get("type") in ("tp", "close")])
    final_return = (equity - INITIAL_EQUITY) / INITIAL_EQUITY * 100
    tp_trades = [t for t in trades if t.get("type") == "tp"]
    n_tp = len(tp_trades)
    n_all = len([t for t in trades if t.get("pnl") is not None])
    win_rate = n_tp / n_all * 100 if n_all > 0 else 0

    pnl_list = [t["pnl"] for t in trades if "pnl" in t]
    pos_pnl = sum(p for p in pnl_list if p > 0)
    neg_pnl = abs(sum(p for p in pnl_list if p < 0))
    pf = pos_pnl / neg_pnl if neg_pnl > 0 else (float("inf") if pos_pnl > 0 else 0)

    # Sharpe (annualized, approximate from daily equity if we had it — simplify: return/dd)
    sharpe = final_return / max_dd if max_dd > 0 else (0 if final_return == 0 else 99)

    return {
        "year": year,
        "n_trades": n_all,
        "return_pct": round(final_return, 2),
        "max_dd_pct": round(max_dd, 2),
        "win_rate_pct": round(win_rate, 1),
        "profit_factor": round(pf, 3),
        "sharpe_proxy": round(sharpe, 2),
        "n_tp": n_tp,
    }


def load_and_prepare() -> tuple[pd.DataFrame, pd.DataFrame]:
    print("Memuat data...", flush=True)
    m15 = pd.read_csv(M15_FILE, parse_dates=["datetime"], index_col="datetime")
    h4 = pd.read_csv(H4_FILE, parse_dates=["datetime"], index_col="datetime")

    # Compute H4 indicators
    print("Menghitung indikator H4...", flush=True)
    h4_close = h4["close"]
    h4["ema"] = ema_series(h4_close, EMA_PERIOD)
    h4["atr"] = atr(h4, ATR_PERIOD)
    h4["adx"] = adx(h4, ADX_PERIOD)
    h4["ema_slope"] = h4["ema"].diff(3)  # positive = up, negative = down
    h4 = h4.dropna(subset=["ema", "atr", "adx"])

    return m15, h4


def main() -> None:
    REPORTS.mkdir(exist_ok=True)

    m15, h4 = load_and_prepare()

    baseline = {}
    try:
        bl_df = pd.read_csv(REPORTS / "ext_regime_test.csv")
        for _, r in bl_df.iterrows():
            baseline[int(r["periode"])] = r
    except FileNotFoundError:
        pass

    years = sorted(m15.index.year.unique())
    # Exclude partial-year boundary
    years = [y for y in years if y >= 2009]

    results = []
    print("\n{'Tahun':>6}  {'Return':>8}  {'MaxDD':>7}  {'WinRate':>8}  {'PF':>6}  {'Sharpe':>7}  {'veto_ref':>9}")
    print("-" * 70)

    for year in years:
        r = run_year(year, m15, h4)
        if not r:
            continue
        results.append(r)
        bl = baseline.get(year, None)
        bl_ret = f"{float(bl['return_pct']):>6.2f}" if bl is not None else "      ?"
        print(
            f"{year:>6}  {r['return_pct']:>8.2f}%  {r['max_dd_pct']:>6.2f}%"
            f"  {r['win_rate_pct']:>7.1f}%  {r['profit_factor']:>6.3f}  "
            f"{r['sharpe_proxy']:>7.2f}  {bl_ret}%",
            flush=True,
        )

    if not results:
        print("Tidak ada hasil.")
        return

    # ── Aggregate ─────────────────────────────────────────────────────────────
    df = pd.DataFrame(results)
    df_full = df[df["year"] != 2026]  # exclude partial year

    print("\n" + "=" * 70)
    print("AGREGAT HEDGE GRID vs BASELINE (ext_regime_test):")
    print(f"  Tahun total (2009-2025): {len(df_full)}")
    print(f"  Return rata-rata   Hedge: {df_full['return_pct'].mean():+.2f}%/th"
          f"   Baseline: -3.98%/th")
    print(f"  Tahun positif      Hedge: {(df_full['return_pct']>0).sum()}/{len(df_full)}"
          f"   Baseline: 5/17")
    print(f"  Profit factor avg  Hedge: {df_full['profit_factor'].mean():.3f}"
          f"   Baseline: 0.961")
    print(f"  Max DD terburuk    Hedge: {df_full['max_dd_pct'].max():.2f}%")

    kum = 1.0
    for r in df_full["return_pct"]:
        kum *= (1 + r / 100)
    print(f"  Return kumulatif   Hedge: {(kum - 1) * 100:.1f}%   Baseline: -55%")

    # ── Save results ──────────────────────────────────────────────────────────
    out = REPORTS / "hedge_sim_results.csv"
    df.to_csv(out, index=False)
    print(f"\nHasil disimpan ke {out}")

    # ── Log trial ─────────────────────────────────────────────────────────────
    n_prev = 0
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            n_prev = sum(1 for l in f if l.strip() and not l.startswith("date"))
    n_configs = n_prev + 1

    with TRIAL_LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "scripts/hedge_sim.py",
            "Grid Hedge H4-biased: BUY+SELL bersamaan di zona berbeda, TP=0.5xATR, grid 3 level, ADX>25 arah tunggal",
            1,
            n_configs,
            f"Mean return {df_full['return_pct'].mean():+.2f}%/th, PF {df_full['profit_factor'].mean():.3f}, "
            f"{(df_full['return_pct']>0).sum()}/{len(df_full)} tahun positif vs baseline -3.98%/th PF 0.961 5/17",
        ])
    print(f"Trial ke-{n_configs} dicatat di {TRIAL_LOG}")


if __name__ == "__main__":
    main()
