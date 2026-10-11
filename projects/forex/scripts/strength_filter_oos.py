"""Filter kekuatan sinyal — uji OUT-OF-SAMPLE pada data broker. Pra-registrasi H-6.

HIPOTESIS DAN AMBANG SUDAH DIKUNCI di BUKU_PUTIH.md ("PRA-REGISTRASI H-6") SEBELUM
skrip ini dijalankan.

APA YANG DIUJI
--------------
H-5 menemukan bin strength teratas (>= 0,713) menghasilkan +1,528/trade sementara
tiga bin di bawahnya merugi. Temuan itu IN-SAMPLE: ambang 0,713 adalah batas kuartil
yang ditemukan DARI data XAUUSD eksternal 2009-2025.

Skrip ini mengunci ambang itu apa adanya dan mengujinya pada `data/bars_m15.csv` --
broker XAUUSDm 2024-2026, instrumen berbeda, periode berbeda, dan yang terpenting:
data yang TIDAK PERNAH menyentuh penemuan ambangnya.

KRITERIA LULUS (ketiganya wajib, dikunci di muka)
--------------------------------------------------
  1. profit factor terfilter > 1,0
  2. total P&L terfilter > total P&L tanpa filter
  3. permutation test p < 0,05 pada trade terfilter

KURVA SENSITIVITAS dilaporkan sebagai DIAGNOSTIK, bukan untuk memilih ambang.
Verdict ditentukan HANYA oleh 0,713.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\strength_filter_oos.py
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
from bot.risk import RiskState
from bot.synthesis import synthesize
from backtest.engine import run_backtest
from backtest.monte_carlo import permutation_test_total_pnl
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Parameter PRA-REGISTRASI — dikunci, jangan disetel ──────────────────────
AMBANG_STRENGTH = 0.713     # batas kuartil teratas H-5, dari data EKSTERNAL
WARMUP = 3_300              # agar EMA200 pada H4 terbentuk
AMBANG_P = 0.05

# Ambang untuk kurva sensitivitas -- DIAGNOSTIK saja, tidak menentukan verdict.
KURVA = [0.0, 0.2, 0.4, 0.5, 0.6, 0.713, 0.8, 0.9]

CFG = replace(CONFIG,
              risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                           max_dd_killswitch_pct=100.0),
              decision=replace(CONFIG.decision, mode="veto_only"))


def buat_decision_fn(ambang: float):
    """DecisionFn identik dengan live, kecuali memaksa FLAT bila strength < ambang.

    Tidak ada yang lain diubah: arah, SL, TP, dan sizing tetap sama persis. Yang
    diuji hanya apakah membuang trade berkeyakinan rendah memperbaiki hasil.
    """
    def _fn(as_of, m15_hist, h4_hist) -> Decision:
        tech = build_technical_view(m15_hist, h4_hist, CFG.technical)
        fund = build_fundamental_view(
            as_of=as_of.to_pydatetime() if hasattr(as_of, "to_pydatetime") else as_of,
            calendar=pd.DataFrame(), betas={}, cfg=CFG.fundamental)
        keputusan = synthesize(tech, fund, CFG.decision)
        if tech.strength < ambang:
            return Decision(direction=FLAT, mode=keputusan.mode, as_of=keputusan.as_of,
                            rationale={**keputusan.rationale,
                                       "filter_strength": f"{tech.strength:.4f} < {ambang}"})
        return keputusan
    return _fn


def jalankan(m15: pd.DataFrame, h4: pd.DataFrame, ambang: float) -> dict:
    state = RiskState(day=m15.index[WARMUP].strftime("%Y-%m-%d"),
                      equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)
    hasil = run_backtest(m15=m15, h4=h4, decision_fn=buat_decision_fn(ambang),
                         risk_state=state, symbol_spec=SPEC, cost_model=COST,
                         warmup_bars=WARMUP, initial_equity=INITIAL_EQUITY,
                         from_risk_cfg=CFG.risk)
    s = hasil.summary()
    pnls = np.array([t.net_pnl for t in hasil.closed_trades], dtype=float)
    p_val = 1.0
    if len(pnls) > 10:
        p_val = permutation_test_total_pnl(pnls, n_iter=10_000, seed=42).p_value
    return {
        "ambang": ambang, "n_trades": s["n_trades"], "total_pnl": s["total_pnl"],
        "return_pct": s["total_pnl"] / INITIAL_EQUITY * 100.0,
        "profit_factor": s["profit_factor"], "win_rate": s["win_rate"],
        "max_dd_pct": s["max_drawdown_pct"], "sharpe": s["sharpe"],
        "permutation_p": p_val, "equity": hasil.equity_curve,
        "trades": hasil.closed_trades,
    }


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 88)
    print("H-6 — FILTER KEKUATAN SINYAL, UJI OUT-OF-SAMPLE")
    print("Ambang dikunci di BUKU_PUTIH.md SEBELUM data uji disentuh")
    print("=" * 88)

    m15 = pd.read_csv(DATA / "bars_m15.csv", index_col=0, parse_dates=True)
    h4 = pd.read_csv(DATA / "bars_h4.csv", index_col=0, parse_dates=True)
    print(f"Data uji : {len(m15):,} bar M15 broker XAUUSDm "
          f"({m15.index[0].date()} s.d. {m15.index[-1].date()})")
    print(f"Ambang   : strength >= {AMBANG_STRENGTH} "
          f"(dari H-5 pada XAUUSD EKSTERNAL — instrumen & periode berbeda)")
    print(f"Mode     : {CFG.decision.mode}, limit dimatikan saat mengukur\n")

    print("Menjalankan TANPA filter (baseline) ...", flush=True)
    base = jalankan(m15, h4, 0.0)
    print("Menjalankan DENGAN filter 0,713 ...", flush=True)
    filt = jalankan(m15, h4, AMBANG_STRENGTH)

    # ── Perbandingan utama ───────────────────────────────────────────────────
    print("\n" + "=" * 88)
    print("HASIL UTAMA — baseline vs terfilter")
    print("=" * 88)
    print(f"{'':<22} {'tanpa filter':>16} {'terfilter':>16} {'selisih':>14}")
    print("-" * 88)
    baris = [
        ("Jumlah trade", base["n_trades"], filt["n_trades"], "{:,.0f}"),
        ("Total P&L ($)", base["total_pnl"], filt["total_pnl"], "{:+,.1f}"),
        ("Return (%)", base["return_pct"], filt["return_pct"], "{:+.2f}"),
        ("Profit factor", base["profit_factor"], filt["profit_factor"], "{:.3f}"),
        ("Win rate (%)", base["win_rate"], filt["win_rate"], "{:.1f}"),
        ("Max drawdown (%)", base["max_dd_pct"], filt["max_dd_pct"], "{:.2f}"),
        ("Sharpe", base["sharpe"], filt["sharpe"], "{:.3f}"),
        ("permutation p", base["permutation_p"], filt["permutation_p"], "{:.4f}"),
    ]
    for label, b, f, fmt in baris:
        b_s = fmt.format(b) if np.isfinite(b) else "N/A"
        f_s = fmt.format(f) if np.isfinite(f) else "N/A"
        d_s = fmt.format(f - b) if (np.isfinite(b) and np.isfinite(f)) else "N/A"
        print(f"{label:<22} {b_s:>16} {f_s:>16} {d_s:>14}")

    lolos_pct = filt["n_trades"] / base["n_trades"] * 100 if base["n_trades"] else 0
    print(f"\n  Trade yang lolos filter: {lolos_pct:.1f}% "
          f"(di data eksternal H-5: 40,0%)")

    # ── Penilaian terhadap ambang yang dikunci ───────────────────────────────
    print("\n" + "=" * 88)
    print("PENILAIAN — kriteria dikunci SEBELUM data uji disentuh")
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
    print(f"\n  VERDICT H-6: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")

    # ── Kurva sensitivitas — DIAGNOSTIK, tidak menentukan verdict ────────────
    print("\n" + "=" * 88)
    print("KURVA SENSITIVITAS — DIAGNOSTIK, tidak dipakai memilih ambang")
    print("=" * 88)
    print(f"{'ambang':>8} {'trade':>7} {'P&L':>11} {'PF':>7} {'win%':>7} "
          f"{'maxDD%':>8} {'p':>8}")
    print("-" * 88)
    kurva_rows = []
    for a in KURVA:
        r = base if a == 0.0 else (filt if a == AMBANG_STRENGTH else jalankan(m15, h4, a))
        pf = r["profit_factor"]
        tanda = "  <-- DIKUNCI" if a == AMBANG_STRENGTH else ""
        print(f"{a:>8.3f} {r['n_trades']:>7,} {r['total_pnl']:>+11,.1f} "
              f"{pf if np.isfinite(pf) else 0:>7.3f} {r['win_rate']:>6.1f}% "
              f"{r['max_dd_pct']:>7.2f}% {r['permutation_p']:>8.4f}{tanda}")
        kurva_rows.append({k: v for k, v in r.items()
                           if k not in ("equity", "trades")})

    # Apakah hasilnya rapuh terhadap pilihan ambang?
    pf_sekitar = [r["profit_factor"] for r in kurva_rows
                  if 0.5 <= r["ambang"] <= 0.9 and np.isfinite(r["profit_factor"])]
    if pf_sekitar:
        n_diatas1 = sum(1 for p in pf_sekitar if p > 1.0)
        print(f"\n  Ambang 0,5-0,9 dengan PF > 1,0: {n_diatas1}/{len(pf_sekitar)}")
        if lulus and n_diatas1 <= 1:
            print("  PERINGATAN: hanya ambang terkunci yang bekerja, tetangganya tidak.")
            print("  Itu tanda kebetulan, bukan mekanisme. Perlakukan verdict LULUS")
            print("  dengan sangat hati-hati meski formalnya lolos.")
        elif lulus:
            print("  Hasilnya tidak bergantung pada satu titik ambang — lebih kokoh.")

    # ── Per tahun ────────────────────────────────────────────────────────────
    print("\n" + "-" * 88)
    print("P&L PER TAHUN (terfilter)")
    print("-" * 88)
    per_thn = {}
    for t in filt["trades"]:
        if t.net_pnl is None or t.exit_time is None:
            continue
        y = pd.Timestamp(t.exit_time).year
        per_thn[y] = per_thn.get(y, 0.0) + float(t.net_pnl)
    for y in sorted(per_thn):
        print(f"  {y}: {per_thn[y]:+10,.1f}")

    # ── Simpan ───────────────────────────────────────────────────────────────
    pd.DataFrame(kurva_rows).to_csv(REPORTS / "strength_filter_curve.csv", index=False)
    pd.DataFrame([{
        "ambang_dikunci": AMBANG_STRENGTH,
        "base_trades": base["n_trades"], "filt_trades": filt["n_trades"],
        "base_pnl": round(base["total_pnl"], 2), "filt_pnl": round(filt["total_pnl"], 2),
        "base_pf": round(base["profit_factor"], 4) if np.isfinite(base["profit_factor"]) else None,
        "filt_pf": round(filt["profit_factor"], 4) if np.isfinite(filt["profit_factor"]) else None,
        "filt_p": round(filt["permutation_p"], 4),
        "filt_maxdd": round(filt["max_dd_pct"], 2),
        "verdict": "LULUS" if lulus else "GAGAL",
    }]).to_csv(REPORTS / "strength_filter_oos.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'strength_filter_oos.csv'}")

    if not lulus:
        print("\n  Sesuai pra-registrasi: bila gagal, filter kekuatan sinyal DITUTUP")
        print("  sebagai kelas desain dan temuan H-5 dicatat sebagai artefak")
        print("  in-sample. Mencoba ambang lain sekarang adalah pemindaian.")

    # ── Catat trial ──────────────────────────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    sudah = any("PRA-REGISTRASI H-6" in r.get("description", "") for r in existing)
    n_baru = 0 if sudah else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/strength_filter_oos.py",
            "description": (f"Filter strength >= {AMBANG_STRENGTH} (dari H-5 data eksternal) "
                            f"diuji OOS pada broker M15 2024-2026 -- PRA-REGISTRASI H-6"),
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
