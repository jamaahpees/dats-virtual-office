"""Backtest tiga skenario dengan Jalur A (kalender) aktif — BUKU_PUTIH.md 8.4.

Aliran kerja:
  1. Estimasi beta dan koefisien COT dari DATA LATIH saja.
  2. Backtest tiga skenario (veto_only/gate/weighted) pada DATA UJI saja —
     out-of-sample sungguhan.

Penyiapan datanya sendiri ada di `backtest/oos_data.py`, dipakai bersama dengan
`scripts/calibrate_risk_limits.py` supaya limit risiko dikalibrasi terhadap
backtest yang PERSIS sama dengan yang dilaporkan di sini.

Split 70/30 berdasarkan indeks bar M15 (bukan kalender, supaya distribusi pasar
seimbang). Koefisien yang diestimasi dari data latih TIDAK DISENTUH lagi saat
backtest data uji — ini yang mencegah look-ahead bias sisi parameter.

Limit risiko (`daily_loss_limit_pct`, `max_dd_killswitch_pct`) sengaja DIMATIKAN
selama pengukuran — sama seperti `scripts/calibrate_risk_limits.py`, dan dengan
alasan yang sama (BUKU_PUTIH.md 7.2.2): kill switch adalah keadaan menyerap.
Sekali menyala, ekuitas berhenti bergerak, drawdown-nya tidak pernah pulih, dan
sisa periode jadi nol trade — angkanya lalu mengukur tanggal berhenti, bukan
strategi. Kapan rem itu akan menyala dilaporkan terpisah di kolom
`killswitch_tembus`.

BATASAN (lihat BUKU_PUTIH.md):
  - Data M15 hanya mulai 2024-07-24 — satu fase bull saja. Hasil di sini belum
    representatif kondisi sideway/turun.
  - Kalibrasi Fase 4-5 (walk-forward resmi, deflated Sharpe) belum dilakukan.

Jalankan:
    .venv/Scripts/python.exe scripts/full_backtest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from dataclasses import replace

from bot.config import CONFIG
from bot.news.event_study import betas_to_frame
from backtest.engine import first_killswitch_breach
from backtest.oos_data import (
    COST,
    INITIAL_EQUITY,
    SPEC,
    WARMUP_BARS,
    prepare_oos_inputs,
)
from backtest.runner import run_all_scenarios, comparison_table

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")

# Konfigurasi PENGUKURAN: identik dengan CONFIG kecuali kedua limit risiko
# dinonaktifkan (lihat docstring). Ambang aslinya tetap dibaca dari CONFIG untuk
# pelaporan overlay, jadi mengubah bot/config.py tetap tercermin di laporan.
KILL_PCT = CONFIG.risk.max_dd_killswitch_pct
CFG_UKUR = replace(CONFIG, risk=replace(
    CONFIG.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))


def main() -> int:
    print("=" * 70)
    print("BACKTEST EMPAT SKENARIO — JALUR A + JALUR B — DATA HARGA NYATA")
    print("Split train/test 70/30, beta & COT diestimasi dari data LATIH saja")
    print("=" * 70)

    data = prepare_oos_inputs(DATA_DIR, CONFIG)
    cfg = CONFIG.fundamental

    print(f"M15: {len(data.m15_full):,} bar "
          f"({data.m15_full.index[0]} s.d. {data.m15_full.index[-1]})")
    print(f"H4:  {len(data.h4):,} bar ({data.h4.index[0]} s.d. {data.h4.index[-1]})")
    print(f"\nSplit 70/30 → latih: {len(data.m15_train):,} bar s.d. {data.split_ts}")
    print(f"             uji  : {len(data.m15_oos):,} bar mulai {data.m15_oos.index[0]}")

    print(f"\nKalender: {len(data.calendar):,} event "
          f"(setelah filter {list(cfg.currencies)} {list(cfg.impacts)})")
    if not data.calendar.empty:
        print(f"  Rentang: {data.calendar['released_at'].min()} s.d. "
              f"{data.calendar['released_at'].max()}")
        print(f"  Event unik: {data.calendar['event_id'].nunique()}")

    if not data.cot.empty:
        print(f"\nCOT: {len(data.cot):,} laporan "
              f"({data.cot['released_at'].min()} s.d. {data.cot['released_at'].max()})")

    beta_frame = betas_to_frame(data.betas)
    print(f"\nBeta event-study signifikan (data LATIH): {len(data.betas)}")
    if not beta_frame.empty:
        print("\n  Top beta (|t-stat| terbesar):")
        print(beta_frame.head(10).to_string(index=False))

    print("\nCatatan penyiapan data:")
    for catatan in data.notes:
        print(f"  - {catatan}")
    if data.intermarket_bias is not None:
        cover = float(data.intermarket_bias.notna().mean() * 100.0)
        print(f"  - Cakupan bias intermarket per bar: {cover:.1f}% dari bar DXY")

    # ── Backtest empat skenario pada data UJI ─────────────────────────────────
    print("\n" + "=" * 70)
    print("Menjalankan empat skenario pada data UJI (out-of-sample)...")
    print("Limit risiko DIMATIKAN saat mengukur — lihat BUKU_PUTIH.md 7.2.2.")
    print("=" * 70)

    results = run_all_scenarios(
        m15=data.m15_test,
        h4=data.h4,
        calendar=data.calendar,
        betas=data.betas,
        symbol_spec=SPEC,
        cost_model=COST,
        base_cfg=CFG_UKUR,
        warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY,
        cot=data.cot if not data.cot.empty else None,
        cot_coefficient=data.cot_coefficient,
        intermarket_bias=data.intermarket_bias,  # None bila DXY/koefisien tidak tersedia
        monte_carlo_iter=10_000,
        monte_carlo_seed=42,
    )

    tbl = comparison_table(results)

    # Overlay operasional: kapan kill switch akan menghentikan tiap mode. Ini
    # BUKAN bagian dari pengukuran strategi di atas — ia menjawab pertanyaan
    # terpisah "apakah jalan ini akan selesai di live, atau dihentikan operator".
    tembus = {}
    for mode, sr in results.items():
        saat, _ = first_killswitch_breach(sr.result.equity_curve, KILL_PCT)
        tembus[mode] = "-" if saat is None else saat.strftime("%Y-%m-%d")
    tbl["killswitch_tembus"] = tbl.index.map(tembus)

    print("\nTabel Perbandingan (data UJI out-of-sample):")
    print(tbl.to_string())
    print(f"  (killswitch_tembus: tanggal drawdown pertama kali >= {KILL_PCT:.1f}%; "
          f"'-' = tidak pernah)")

    # ── Pembanding beli-dan-tahan pada periode UJI ────────────────────────────
    m15_oos = data.m15_oos
    p0 = float(m15_oos["close"].iloc[0])
    p1 = float(m15_oos["close"].iloc[-1])
    years_oos = data.years_oos
    bh_ret = (p1 / p0 - 1.0) * 100.0
    eq_bh = m15_oos["close"] / p0
    bh_dd = float(((eq_bh.cummax() - eq_bh) / eq_bh.cummax()).max() * 100.0)

    print(f"\nPembanding beli-dan-tahan (periode UJI saja, {years_oos:.2f} tahun):")
    print(f"  buy & hold : {bh_ret:+.1f}%  | max DD {bh_dd:.1f}%")
    for mode, sr in results.items():
        strat_ret = sr.summary["total_pnl"] / INITIAL_EQUITY * 100.0
        print(f"  {mode:20s}: {strat_ret:+.1f}%  | max DD {sr.summary['max_drawdown_pct']:.1f}%"
              f"  Sharpe {sr.summary['sharpe']:.2f}  p={sr.permutation_p_value:.4f}")

    # ── Simpan laporan ─────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out_path = REPORTS_DIR / "full_backtest_comparison.csv"
    tbl.to_csv(out_path)
    print(f"\nTabel disimpan ke {out_path}")

    # Penjelasan interpretasi — bergantung apakah Komponen C hidup.
    n_signif = sum(1 for b in data.betas.values() if b.significant)
    print(f"\nCatatan interpretasi: {n_signif} beta makro aktif, test period {years_oos:.2f} tahun.")
    if data.intermarket_bias is None:
        # Tanpa komponen kontinu, antara rilis GDP confidence=0 → effective_bias=0
        # → gate/weighted berperilaku identik dengan veto_only. Selisih antar mode
        # hanya muncul di sekitar rilis GDP. Ini bukan bug — memang begitu hasilnya
        # bila Jalur A hanya punya komponen sporadis.
        print("Komponen C nonaktif → antara rilis GDP confidence=0 → semua mode ≡ veto_only.")
        print("Selisih antar mode: kontribusi actual GDP events dalam test period.")
    else:
        # Komponen C aktif di setiap bar, jadi confidence tidak lagi nol di antara
        # rilis. Selisih antar mode sekarang mencerminkan Jalur A secara utuh,
        # bukan hanya beberapa rilis GDP.
        print("Komponen C (DXY) aktif tiap bar → confidence > 0 di sebagian besar bar.")
        print("Selisih antar mode kini mencerminkan Jalur A utuh (makro + rezim dolar).")

    print("\n" + "=" * 70)
    print("PERINGATAN: Data M15 hanya 2024–2026 (satu fase bull). Hasil ini BUKAN")
    print("bukti edge nyata. Validasi penuh butuh walk-forward + out-of-sample")
    print("yang belum pernah disentuh, idealnya mencakup berbagai rezim pasar.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
