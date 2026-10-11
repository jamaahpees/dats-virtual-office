"""Backtest pertama dengan DATA HARGA NYATA XAUUSDm (Jalur B saja).

BUKAN validasi penuh Fase 4-5. Kalender ekonomi & arsip COT belum ada (menunggu
ExportCalendar.mq5 dijalankan di terminal), jadi Jalur A tidak aktif -- mode
gate/weighted akan identik dengan veto_only karena FundamentalView selalu
netral confidence=0. Skrip ini HANYA menjalankan
veto_only sebagai sanity check mekanisme dengan harga sungguhan, memakai
parameter default (BELUM dioptimasi -- tidak ada pencarian parameter di sini,
jadi tidak ada risiko overfitting dari proses ini sendiri).

**Limit risiko sengaja DIMATIKAN saat mengukur** (lihat BUKU_PUTIH.md 7.2.2).
Kill switch adalah keputusan operator, bukan bagian dari sinyal: begitu ia
menyala, ekuitas membeku, drawdown tidak pernah pulih, dan sisa periode jadi
nol trade -- yang terukur setelah itu bukan strategi melainkan tanggal
berhentinya. Karena itu strategi diukur tanpa rem, lalu dilaporkan terpisah
kapan rem itu akan menyala.

Jalankan:
    .venv/Scripts/python.exe scripts/real_backtest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from dataclasses import replace

from bot.config import CONFIG, DecisionConfig
from bot.risk import SymbolSpec
from backtest.engine import CostModel, lapor_killswitch, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.runner import make_decision_fn
from bot.risk import RiskState

DATA_DIR = Path("data")
WARMUP_BARS = 60  # >= max(ema_slow=50, adx_period*3=42, atr_period*3=42)
INITIAL_EQUITY = 10_000.0  # asumsi backtest, BUKAN saldo akun nyata (saldo demo saat ini $0)
# Dengan volume_min=0.01 lot dan emas di $2500–$5000, ekuitas $1000 menghasilkan
# raw_lot < 0.01 untuk hampir semua nilai ATR M15 — seluruh backtest jadi 0 trade.
# $10.000 adalah modal minimum realistis untuk trading emas lot-mini.


def main() -> int:
    print("=" * 70)
    print("BACKTEST DATA NYATA -- JALUR B SAJA (veto_only)")
    print("BUKAN validasi Fase 4-5 penuh -- Jalur A belum aktif (kalender kosong)")
    print("=" * 70)

    m15 = pd.read_csv(DATA_DIR / "bars_m15.csv", index_col=0, parse_dates=True)
    h4 = pd.read_csv(DATA_DIR / "bars_h4.csv", index_col=0, parse_dates=True)
    print(f"M15: {len(m15):,} bar ({m15.index[0]} s.d. {m15.index[-1]})")
    print(f"H4:  {len(h4):,} bar ({h4.index[0]} s.d. {h4.index[-1]})")

    empty_calendar = pd.DataFrame(columns=["released_at", "event_id", "event_name", "z"])

    # Spesifikasi REAL, terverifikasi scripts/verify_fase0.py (2026-09-05).
    # money_per_price_unit diturunkan otomatis dari tick_value/tick_size
    # (0,1 / 0,001 = 100), konsisten dengan contract_size=100 yang dilaporkan broker.
    spec = SymbolSpec(
        name="XAUUSDm", digits=3, point=0.001, volume_min=0.01, volume_step=0.01,
        volume_max=200.0, trade_tick_value=0.1, trade_tick_size=0.001,
        trade_stops_level=0,
    )
    # spread_points dari p95 tick nyata (0,26). commission=0 asumsi akun standard
    # (spread-only, bukan ECN/raw) -- BELUM_DIVERIFIKASI dari dokumen resmi broker.
    # swap 0,0 dari symbol_info nyata.
    # bar_spread_point_size=point simbol -> pakai kolom 'spread' NYATA per bar
    # (median 0,160 tapi maksimum 3,352 -- konstanta menyembunyikan biaya ekor).
    cost = CostModel(
        spread_points=0.26, commission_per_lot=0.0, slippage_points=0.05,
        swap_long_per_lot_day=0.0, swap_short_per_lot_day=0.0,
        bar_spread_point_size=0.001,
    )

    cfg = CONFIG
    cfg = cfg.__class__(
        technical=cfg.technical, fundamental=cfg.fundamental,
        decision=DecisionConfig(mode="veto_only"), risk=cfg.risk,
        news_gate=cfg.news_gate, execution=cfg.execution,
    )
    # Pengukuran: limit dimatikan (lihat docstring). Ambang aslinya disimpan
    # supaya tetap bisa dilaporkan kapan ia akan menyala.
    kill_pct = cfg.risk.max_dd_killswitch_pct
    cfg = replace(cfg, risk=replace(
        cfg.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))

    decision_fn = make_decision_fn(calendar=empty_calendar, betas={}, cfg=cfg)

    day0 = m15.index[WARMUP_BARS].strftime("%Y-%m-%d")
    state = RiskState(day=day0, equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)

    result = run_backtest(
        m15=m15, h4=h4, decision_fn=decision_fn, risk_state=state,
        symbol_spec=spec, cost_model=cost, warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY, from_risk_cfg=cfg.risk,
    )

    summary = result.summary()
    print("\nHasil (veto_only, parameter default, TANPA optimasi):")
    for k, v in summary.items():
        print(f"  {k:20s}: {v}")

    # Pembanding wajib: strategi tren pada aset yang sedang tren kuat bisa
    # terlihat hebat padahal kalah dari sekadar beli-dan-tahan. Tanpa baris ini,
    # angka di atas mudah disalahartikan sebagai bukti keahlian.
    p0, p1 = float(m15["close"].iloc[0]), float(m15["close"].iloc[-1])
    years = (m15.index[-1] - m15.index[0]).days / 365.25
    bh_ret_pct = (p1 / p0 - 1.0) * 100.0
    eq_bh = m15["close"] / p0
    bh_dd = float(((eq_bh.cummax() - eq_bh) / eq_bh.cummax()).max() * 100.0)
    strat_ret_pct = summary["total_pnl"] / INITIAL_EQUITY * 100.0

    print(f"\nPembanding beli-dan-tahan ({years:.2f} tahun):")
    print(f"  buy & hold : {bh_ret_pct:+.1f}%  | max DD {bh_dd:.1f}%")
    print(f"  strategi   : {strat_ret_pct:+.1f}%  | max DD {summary['max_drawdown_pct']:.1f}%")
    print(f"  return/DD  : buy&hold {bh_ret_pct/bh_dd:.2f}  vs  strategi "
          f"{strat_ret_pct/summary['max_drawdown_pct']:.2f}")

    print("\nOverlay operasional (limit tidak aktif saat mengukur di atas):")
    lapor_killswitch(result.equity_curve, kill_pct)

    pnls = [t.net_pnl for t in result.closed_trades]
    if pnls:
        dd_dist = resample_drawdown_pct(pnls, INITIAL_EQUITY, n_iter=10_000, seed=1)
        perm = permutation_test_total_pnl(pnls, n_iter=10_000, seed=1)
        print("\nMonte Carlo (10.000 iterasi):")
        print(f"  max drawdown rata-rata    : {dd_dist.mean():.2f}%")
        print(f"  max drawdown persentil-95 : {np.percentile(dd_dist, 95):.2f}%  <- dipakai kalibrasi limit")
        print(f"  permutation p-value       : {perm.p_value:.4f} "
              f"({'SIGNIFIKAN' if perm.significant else 'tidak signifikan'})")
    else:
        print("\nTidak ada trade tertutup -- tidak ada data untuk Monte Carlo.")

    print("\n" + "=" * 70)
    print("INGAT: parameter EMA 20/50 & ADX di sini adalah nilai AWAL, bukan hasil")
    print("optimasi. Hasil ini sanity check mekanisme dengan harga nyata, BUKAN")
    print("bukti strategi profitable. Validasi penuh (Fase 4-5) butuh Jalur A aktif")
    print("+ walk-forward + out-of-sample yang disentuh sekali saja.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
