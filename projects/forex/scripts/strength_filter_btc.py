"""H-7 — validasi SILANG-ASET filter kekuatan sinyal pada BTC/USDT M15.

HIPOTESIS DAN AMBANG SUDAH DIKUNCI di BUKU_PUTIH.md ("PRA-REGISTRASI H-7") SEBELUM
skrip ini dijalankan. Ambang 0,713 berasal dari H-5 pada XAUUSD eksternal dan TIDAK
diturunkan ulang di sini.

INI UJI YANG MENGGUGURKAN H-1
------------------------------
V3 (vol targeting + filter tren) lulus ketiga ambang di emas lalu gugur 4/10 pada
validasi silang-aset. Filter kekuatan sinyal sekarang di posisi yang sama persis:
lulus telak pada satu aset, satu periode bull 2,11 tahun.

Alasan ex-ante mengapa prior H-7 lebih baik dari H-1 -- dinyatakan sebelum hasil:
H-1 gugur di BTC karena TARGET_VOL 15% adalah angka ABSOLUT, dan vol BTC 4-5x emas.
`strength` adalah jarak EMA dibagi ATR -- pembaginya volatilitas aset itu sendiri,
jadi ia BEBAS SKALA. Bila ia tetap gugur, kegagalannya berarti mekanismenya memang
spesifik-emas, bukan sekadar salah skala.

KRITERIA LULUS (sama persis dengan H-6, ketiganya wajib)
  1. profit factor terfilter > 1,0
  2. total P&L terfilter > total P&L tanpa filter
  3. permutation test p < 0,05

Jalankan:
    .venv\\Scripts\\python.exe scripts\\strength_filter_btc.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.core.contracts import FLAT, Decision
from bot.news.view import build_fundamental_view
from bot.quant.view import build_technical_view
from bot.risk import RiskState, SymbolSpec
from bot.synthesis import synthesize
from backtest.engine import CostModel, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Parameter PRA-REGISTRASI — dikunci ──────────────────────────────────────
AMBANG_STRENGTH = 0.713     # dari H-5 pada XAUUSD eksternal, TIDAK diturunkan ulang
WARMUP = 3_300              # 200 bar H4 x 16 bar M15
INITIAL_EQUITY = 10_000.0
AMBANG_P = 0.05
KURVA = [0.0, 0.2, 0.4, 0.5, 0.6, 0.713, 0.8, 0.9]   # diagnostik, bukan pemilih

# Spesifikasi BTC. 1 lot = 1 BTC, tick 0,01 USD.
# money_per_price_unit = tick_value / tick_size = 0,01 / 0,01 = 1,0
#
# volume_min & volume_max sengaja dibuat TIDAK MENGIKAT (lihat pra-registrasi):
# harga BTC bergerak 25x dalam periode ini sementara ekuitas tetap $10.000,
# sehingga lot hasil perhitungan risiko membentang ~2,0 sampai ~0,05. Batas yang
# mengikat di satu ujung saja akan mencemari perbandingan. Baseline dan versi
# terfilter memakai pengaturan yang SAMA, jadi perbandingannya tetap adil.
# Ini keputusan PENGUJIAN, bukan rekomendasi live.
SPEC = SymbolSpec(name="BTCUSDT", digits=2, point=0.01,
                  volume_min=0.0001, volume_step=0.0001, volume_max=1000.0,
                  trade_tick_value=0.01, trade_tick_size=0.01, trade_stops_level=0)

# Biaya PROPORSIONAL terhadap harga. Dataset BTC punya kolom spread NOL di sumber;
# membiarkannya berarti memperdagangkan tanpa biaya dan hasilnya fiksi (CLAUDE.md).
# Spread konstan dalam satuan harga juga tidak masuk akal ketika harga bergerak dari
# ~$3.000 ke ~$100.000. Karena itu kolom `spread` diisi HARGA, dan pengalinya
# 0,0005 -> biaya 0,05% dari harga per bar, setara spread+fee taker bursa utama.
SPREAD_FRAC = 0.0005
SLIPPAGE_FRAC = 0.0002

CFG = replace(CONFIG,
              risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                           max_dd_killswitch_pct=100.0,
                           hard_lot_cap=1000.0),      # tidak mengikat, lihat di atas
              decision=replace(CONFIG.decision, mode="veto_only"))


def buat_decision_fn(ambang: float):
    def _fn(as_of, m15_hist, h4_hist) -> Decision:
        tech = build_technical_view(m15_hist, h4_hist, CFG.technical)
        fund = build_fundamental_view(
            as_of=as_of.to_pydatetime() if hasattr(as_of, "to_pydatetime") else as_of,
            calendar=pd.DataFrame(), betas={}, cfg=CFG.fundamental)
        keputusan = synthesize(tech, fund, CFG.decision)
        if tech.strength < ambang:
            return Decision(direction=FLAT, mode=keputusan.mode, as_of=keputusan.as_of,
                            rationale={**keputusan.rationale,
                                       "filter_strength": f"{tech.strength:.4f}"})
        return keputusan
    return _fn


def muat() -> tuple[pd.DataFrame, pd.DataFrame]:
    m15 = pd.read_csv(DATA / "bars_btcusdt_m15.csv",
                      parse_dates=["timestamp"], index_col="timestamp")
    h4 = pd.read_csv(DATA / "bars_btcusdt_h4.csv",
                     parse_dates=["timestamp"], index_col="timestamp")
    # Kolom spread dari sumber bernilai NOL. Diisi HARGA agar CostModel menghitung
    # biaya proporsional (spread = close x bar_spread_point_size).
    for df in (m15, h4):
        df["spread"] = df["close"]
    return m15, h4


def jalankan(m15, h4, ambang: float) -> dict:
    cost = CostModel(spread_points=0.0, commission_per_lot=0.0,
                     slippage_points=0.0,
                     swap_long_per_lot_day=0.0, swap_short_per_lot_day=0.0,
                     bar_spread_point_size=SPREAD_FRAC + SLIPPAGE_FRAC)
    state = RiskState(day=m15.index[WARMUP].strftime("%Y-%m-%d"),
                      equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)
    hasil = run_backtest(m15=m15, h4=h4, decision_fn=buat_decision_fn(ambang),
                         risk_state=state, symbol_spec=SPEC, cost_model=cost,
                         warmup_bars=WARMUP, initial_equity=INITIAL_EQUITY,
                         from_risk_cfg=CFG.risk)
    s = hasil.summary()
    pnls = np.array([t.net_pnl for t in hasil.closed_trades], dtype=float)
    p_val = 1.0
    if len(pnls) > 10:
        p_val = permutation_test_total_pnl(pnls, n_iter=10_000, seed=42).p_value
    return {"ambang": ambang, "n_trades": s["n_trades"], "total_pnl": s["total_pnl"],
            "return_pct": s["total_pnl"] / INITIAL_EQUITY * 100.0,
            "profit_factor": s["profit_factor"], "win_rate": s["win_rate"],
            "max_dd_pct": s["max_drawdown_pct"], "sharpe": s["sharpe"],
            "permutation_p": p_val, "trades": hasil.closed_trades}


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 88)
    print("H-7 — VALIDASI SILANG-ASET FILTER KEKUATAN SINYAL (BTC/USDT M15)")
    print("Ambang dikunci di BUKU_PUTIH.md SEBELUM data BTC disentuh")
    print("=" * 88)

    m15, h4 = muat()
    print(f"Data   : {len(m15):,} bar M15 BTC "
          f"({m15.index[0].date()} s.d. {m15.index[-1].date()})")
    print(f"Harga  : ${m15['close'].iloc[0]:,.0f} -> ${m15['close'].iloc[-1]:,.0f} "
          f"({m15['close'].iloc[-1]/m15['close'].iloc[0]:.1f}x)")
    print(f"Ambang : strength >= {AMBANG_STRENGTH} (dari H-5 pada XAUUSD EKSTERNAL)")
    print(f"Biaya  : {SPREAD_FRAC:.2%} spread + {SLIPPAGE_FRAC:.2%} slippage, "
          f"PROPORSIONAL terhadap harga")
    print("Batas lot dibuat tidak mengikat (pra-registrasi) — keputusan PENGUJIAN,")
    print("bukan rekomendasi live. Baseline & terfilter memakai setelan yang sama.\n")

    print("Menjalankan TANPA filter (baseline) ...", flush=True)
    base = jalankan(m15, h4, 0.0)
    print("Menjalankan DENGAN filter 0,713 ...", flush=True)
    filt = jalankan(m15, h4, AMBANG_STRENGTH)

    print("\n" + "=" * 88)
    print("HASIL UTAMA — baseline vs terfilter (BTC)")
    print("=" * 88)
    print(f"{'':<22} {'tanpa filter':>16} {'terfilter':>16} {'selisih':>14}")
    print("-" * 88)
    for label, b, f, fmt in [
        ("Jumlah trade", base["n_trades"], filt["n_trades"], "{:,.0f}"),
        ("Total P&L ($)", base["total_pnl"], filt["total_pnl"], "{:+,.1f}"),
        ("Return (%)", base["return_pct"], filt["return_pct"], "{:+.2f}"),
        ("Profit factor", base["profit_factor"], filt["profit_factor"], "{:.3f}"),
        ("Win rate (%)", base["win_rate"], filt["win_rate"], "{:.1f}"),
        ("Max drawdown (%)", base["max_dd_pct"], filt["max_dd_pct"], "{:.2f}"),
        ("Sharpe", base["sharpe"], filt["sharpe"], "{:.3f}"),
        ("permutation p", base["permutation_p"], filt["permutation_p"], "{:.4f}"),
    ]:
        bs = fmt.format(b) if np.isfinite(b) else "N/A"
        fs = fmt.format(f) if np.isfinite(f) else "N/A"
        ds = fmt.format(f - b) if (np.isfinite(b) and np.isfinite(f)) else "N/A"
        print(f"{label:<22} {bs:>16} {fs:>16} {ds:>14}")

    lolos = filt["n_trades"] / base["n_trades"] * 100 if base["n_trades"] else 0
    print(f"\n  Trade lolos filter: {lolos:.1f}%  "
          f"(emas broker H-6: 59,2% · emas eksternal H-5: 40,0%)")

    print("\n" + "=" * 88)
    print("PENILAIAN — kriteria SAMA PERSIS dengan H-6, dikunci sebelum data disentuh")
    print("=" * 88)
    c1 = np.isfinite(filt["profit_factor"]) and filt["profit_factor"] > 1.0
    c2 = filt["total_pnl"] > base["total_pnl"]
    c3 = filt["permutation_p"] < AMBANG_P
    print(f"  1. profit factor terfilter > 1,0      : "
          f"{'LULUS' if c1 else 'GAGAL'}  (PF = {filt['profit_factor']:.3f})")
    print(f"  2. P&L terfilter > P&L tanpa filter   : "
          f"{'LULUS' if c2 else 'GAGAL'}  ({filt['total_pnl']:+,.1f} vs "
          f"{base['total_pnl']:+,.1f})")
    print(f"  3. permutation p < {AMBANG_P}              : "
          f"{'LULUS' if c3 else 'GAGAL'}  (p = {filt['permutation_p']:.4f})")

    lulus = c1 and c2 and c3
    print(f"\n  VERDICT H-7: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")

    print("\n" + "=" * 88)
    print("KURVA SENSITIVITAS — DIAGNOSTIK, tidak dipakai memilih ambang")
    print("=" * 88)
    print(f"{'ambang':>8} {'trade':>7} {'P&L':>12} {'PF':>7} {'win%':>7} "
          f"{'maxDD%':>8} {'p':>8}")
    print("-" * 88)
    rows = []
    for a in KURVA:
        r = base if a == 0.0 else (filt if a == AMBANG_STRENGTH else jalankan(m15, h4, a))
        pf = r["profit_factor"]
        tanda = "  <-- DIKUNCI" if a == AMBANG_STRENGTH else ""
        print(f"{a:>8.3f} {r['n_trades']:>7,} {r['total_pnl']:>+12,.1f} "
              f"{pf if np.isfinite(pf) else 0:>7.3f} {r['win_rate']:>6.1f}% "
              f"{r['max_dd_pct']:>7.2f}% {r['permutation_p']:>8.4f}{tanda}")
        rows.append({k: v for k, v in r.items() if k != "trades"})

    pf_sekitar = [r["profit_factor"] for r in rows
                  if 0.5 <= r["ambang"] <= 0.9 and np.isfinite(r["profit_factor"])]
    if pf_sekitar:
        n1 = sum(1 for p in pf_sekitar if p > 1.0)
        print(f"\n  Ambang 0,5-0,9 dengan PF > 1,0: {n1}/{len(pf_sekitar)}  "
              f"(emas H-6: 5/5)")

    print("\n" + "-" * 88)
    print("P&L PER TAHUN (terfilter)")
    print("-" * 88)
    per_thn: dict[int, float] = {}
    for t in filt["trades"]:
        if t.net_pnl is None or t.exit_time is None:
            continue
        y = pd.Timestamp(t.exit_time).year
        per_thn[y] = per_thn.get(y, 0.0) + float(t.net_pnl)
    for y in sorted(per_thn):
        print(f"  {y}: {per_thn[y]:+12,.1f}")

    pd.DataFrame(rows).to_csv(REPORTS / "strength_filter_btc_curve.csv", index=False)
    pd.DataFrame([{
        "aset": "BTCUSDT", "ambang": AMBANG_STRENGTH,
        "base_trades": base["n_trades"], "filt_trades": filt["n_trades"],
        "base_pnl": round(base["total_pnl"], 2), "filt_pnl": round(filt["total_pnl"], 2),
        "base_pf": round(base["profit_factor"], 4) if np.isfinite(base["profit_factor"]) else None,
        "filt_pf": round(filt["profit_factor"], 4) if np.isfinite(filt["profit_factor"]) else None,
        "filt_p": round(filt["permutation_p"], 4),
        "filt_maxdd": round(filt["max_dd_pct"], 2),
        "verdict": "LULUS" if lulus else "GAGAL",
    }]).to_csv(REPORTS / "strength_filter_btc.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'strength_filter_btc.csv'}")

    if lulus:
        print("\n  Filter bekerja pada aset dengan mikrostruktur yang berbeda total.")
        print("  Ini komponen PERTAMA proyek ini yang lolos uji yang menggugurkan V3.")
    else:
        print("\n  Sesuai pra-registrasi: filter diperlakukan SPESIFIK-EMAS, persis")
        print("  seperti V3. Ia boleh tetap dipakai untuk XAUUSDm dengan status")
        print("  'belum tergeneralisasi', tetapi klaim bahwa ia mekanisme umum")
        print("  DICABUT, dan tidak boleh diterapkan ke instrumen lain tanpa uji baru.")
        print("  Menambah parameter (mis. volume) SEKARANG agar BTC cocok adalah")
        print("  p-hacking — ia wajib jadi pra-registrasi tersendiri.")

    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    sudah = any("PRA-REGISTRASI H-7" in r.get("description", "") for r in existing)
    n_baru = 0 if sudah else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/strength_filter_btc.py",
            "description": (f"Filter strength >= {AMBANG_STRENGTH} diuji SILANG-ASET pada "
                            f"BTCUSDT M15 2017-2025 -- PRA-REGISTRASI H-7"),
            "n_configs": n_baru, "cumulative": kum,
            "notes": (f"{'LULUS' if lulus else 'GAGAL'}. Terfilter: {filt['n_trades']} trade, "
                      f"PF {filt['profit_factor']:.3f}, P&L {filt['total_pnl']:+.1f}, "
                      f"p {filt['permutation_p']:.4f}. Baseline: {base['n_trades']} trade, "
                      f"PF {base['profit_factor']:.3f}, P&L {base['total_pnl']:+.1f}."),
        })
    print(f"Trial {'dicatat' if n_baru else 'TIDAK bertambah'}, kumulatif {kum}")
    print("=" * 88)
    return 0 if lulus else 1


if __name__ == "__main__":
    raise SystemExit(main())
