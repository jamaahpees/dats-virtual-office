"""Resolusi mingguan & harian — DIAGNOSTIK, bukan pencarian strategi.

MENGAPA INI TIDAK MENAMBAH TRIAL
---------------------------------
Skrip ini tidak mencoba satu pun konfigurasi baru. Ia menjalankan **keempat mode
sintesis yang sudah diuji** (trial 2-5) pada data yang sudah dipakai, lalu
melaporkannya pada resolusi yang belum pernah dilihat: per minggu dan per hari.
Tidak ada parameter yang dipilih, tidak ada ambang yang disetel, tidak ada
kesimpulan go/no-go yang diambil dari hasilnya. `n_configs = 0`.

Pembedaan ini penting dan harus dijaga: melihat 52 minggu lalu memilih minggu yang
menguntungkan ADALAH pemindaian 52 sel, dan akan menghabiskan 52 trial. Skrip ini
sengaja tidak melaporkan minggu mana yang terbaik, dan tidak menyediakan mekanisme
apa pun untuk menyaring berdasarkan minggu.

PERTANYAAN YANG DIJAWAB
-----------------------
Seluruh hasil proyek ini adalah agregat tahunan atau periode penuh. Agregat bisa
menyembunyikan dua hal yang berlawanan:

  1. Strategi yang untung secara agregat tetapi seluruh untungnya berasal dari
     segelintir minggu -- itu lotere, bukan edge, dan agregat menyamarkannya.
  2. Komponen yang tidak terlihat di agregat karena jarang aktif. Jalur A (news)
     hanya bergerak saat ada rilis; pada rata-rata 17 tahun pengaruhnya terlarut.

Yang diukur di sini:
  - Sebaran P&L per minggu dan per hari (bukan hanya totalnya)
  - KONSENTRASI: berapa persen seluruh keuntungan datang dari 5 minggu teratas
  - Konsistensi: berapa persen minggu yang positif
  - Apakah Jalur A benar-benar mengubah keputusan, dan pada berapa banyak minggu

Jalankan:
    .venv\\Scripts\\python.exe scripts\\weekly_resolution.py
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
from bot.risk import RiskState
from backtest.engine import run_backtest
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC, prepare_oos_inputs
from backtest.runner import make_decision_fn

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

WARMUP = 3_300          # agar EMA200 pada H4 terbentuk
BULAN_UJI = 12          # 1 tahun terakhir, sesuai permintaan
MODES = ("veto_only", "gate", "weighted")

CFG = replace(CONFIG, risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                                   max_dd_killswitch_pct=100.0))


def jalankan_mode(mode: str, m15: pd.DataFrame, h4: pd.DataFrame, data) -> dict:
    cfg = replace(CFG, decision=replace(CFG.decision, mode=mode))
    fn = make_decision_fn(
        calendar=data.calendar, betas=data.betas, cfg=cfg,
        cot=data.cot if not data.cot.empty else None,
        cot_coefficient=data.cot_coefficient,
        intermarket_bias=data.intermarket_bias,
    )
    state = RiskState(day=m15.index[WARMUP].strftime("%Y-%m-%d"),
                      equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)
    hasil = run_backtest(m15=m15, h4=h4, decision_fn=fn, risk_state=state,
                         symbol_spec=SPEC, cost_model=COST, warmup_bars=WARMUP,
                         initial_equity=INITIAL_EQUITY, from_risk_cfg=cfg.risk)

    # P&L per trade -> agregasi ke minggu & hari menurut waktu TUTUP posisi.
    rows = [{"exit": pd.Timestamp(t.exit_time), "pnl": float(t.net_pnl)}
            for t in hasil.closed_trades
            if t.net_pnl is not None and t.exit_time is not None]
    df = pd.DataFrame(rows)
    if df.empty:
        return {"mode": mode, "n_trades": 0, "mingguan": pd.Series(dtype=float),
                "harian": pd.Series(dtype=float), "total": 0.0}
    df = df.set_index("exit").sort_index()
    return {
        "mode": mode, "n_trades": len(df), "total": float(df["pnl"].sum()),
        "mingguan": df["pnl"].resample("1W").sum(),
        "harian": df["pnl"].resample("1D").sum(),
    }


def statistik(seri: pd.Series, label: str) -> dict:
    """Sebaran, konsistensi, dan KONSENTRASI -- yang terakhir paling menentukan."""
    s = seri[seri != 0.0] if len(seri) else seri
    if len(s) == 0:
        return {"label": label, "n": 0}
    positif = int((s > 0).sum())
    untung = s[s > 0].sort_values(ascending=False)
    total_untung = float(untung.sum())
    top5 = float(untung.head(5).sum())
    return {
        "label": label, "n": len(s),
        "positif": positif, "frac_positif": positif / len(s),
        "total": float(s.sum()), "rata2": float(s.mean()),
        "median": float(s.median()), "sd": float(s.std(ddof=1)) if len(s) > 1 else np.nan,
        "terbaik": float(s.max()), "terburuk": float(s.min()),
        "top5_share": top5 / total_untung if total_untung > 0 else np.nan,
    }


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 88)
    print("RESOLUSI MINGGUAN & HARIAN — DIAGNOSTIK (tidak menambah trial)")
    print("=" * 88)
    print("Menjalankan 4 mode yang SUDAH diuji (trial 2-5) pada resolusi baru.")
    print("Tidak ada parameter dipilih, tidak ada ambang disetel, tidak ada")
    print("kesimpulan go/no-go. Melihat 52 minggu lalu MEMILIH yang untung akan")
    print("menjadi pemindaian 52 sel — itu sengaja tidak disediakan di sini.\n")

    data = prepare_oos_inputs(DATA, CONFIG)
    m15_full, h4 = data.m15_full, data.h4

    # Satu tahun terakhir + warmup di depannya. Beta Jalur A tetap dari data LATIH
    # (prepare_oos_inputs), sehingga tidak ada look-ahead di sisi parameter.
    batas = m15_full.index[-1] - pd.DateOffset(months=BULAN_UJI)
    idx_mulai = int(m15_full.index.searchsorted(batas))
    idx_mulai = max(0, idx_mulai - WARMUP)
    m15 = m15_full.iloc[idx_mulai:]
    uji_mulai = m15.index[WARMUP]

    print(f"Periode uji : {uji_mulai.date()} s.d. {m15.index[-1].date()}  "
          f"({len(m15) - WARMUP:,} bar setelah warmup)")
    print(f"Jalur A     : {len(data.betas)} beta signifikan, "
          f"COT {'aktif' if data.cot_coefficient else 'nonaktif'}, "
          f"intermarket {'aktif' if data.intermarket_bias is not None else 'nonaktif'}")

    hasil = {}
    for m in MODES:
        print(f"  Menjalankan {m} ...", flush=True)
        hasil[m] = jalankan_mode(m, m15, h4, data)

    # ── Ringkasan per mode ───────────────────────────────────────────────────
    print("\n" + "=" * 88)
    print("SEBARAN P&L MINGGUAN — 1 tahun")
    print("=" * 88)
    print(f"{'Mode':<18} {'trade':>6} {'minggu':>7} {'positif':>9} {'total $':>10} "
          f"{'rata2':>9} {'median':>9} {'top5 share':>11}")
    print("-" * 88)
    stats_rows = []
    for m in MODES:
        st = statistik(hasil[m]["mingguan"], m)
        stats_rows.append({**st, "skala": "mingguan", "n_trades": hasil[m]["n_trades"]})
        if st["n"] == 0:
            print(f"{m:<18} {hasil[m]['n_trades']:>6} {'-':>7} {'-':>9} {'-':>10}")
            continue
        print(f"{m:<18} {hasil[m]['n_trades']:>6} {st['n']:>7} "
              f"{st['positif']:>4}/{st['n']:<4} {st['total']:>+10.1f} "
              f"{st['rata2']:>+9.2f} {st['median']:>+9.2f} "
              f"{st['top5_share']*100 if np.isfinite(st['top5_share']) else 0:>10.1f}%")

    print("\n" + "=" * 88)
    print("SEBARAN P&L HARIAN — 1 tahun")
    print("=" * 88)
    print(f"{'Mode':<18} {'hari':>7} {'positif':>9} {'total $':>10} "
          f"{'rata2':>9} {'terbaik':>10} {'terburuk':>10}")
    print("-" * 88)
    for m in MODES:
        st = statistik(hasil[m]["harian"], m)
        stats_rows.append({**st, "skala": "harian", "n_trades": hasil[m]["n_trades"]})
        if st["n"] == 0:
            continue
        print(f"{m:<18} {st['n']:>7} {st['positif']:>4}/{st['n']:<4} "
              f"{st['total']:>+10.1f} {st['rata2']:>+9.2f} "
              f"{st['terbaik']:>+10.1f} {st['terburuk']:>+10.1f}")

    # ── Apakah Jalur A benar-benar mengubah sesuatu? ─────────────────────────
    print("\n" + "=" * 88)
    print("APAKAH JALUR A (NEWS) MENGUBAH KEPUTUSAN PADA RESOLUSI MINGGUAN?")
    print("=" * 88)
    base = hasil["veto_only"]["mingguan"]
    for m in ("gate", "weighted"):
        lain = hasil[m]["mingguan"]
        gab = pd.concat([base.rename("b"), lain.rename("l")], axis=1).fillna(0.0)
        beda = (gab["b"] - gab["l"]).abs() > 1e-9
        n_beda = int(beda.sum())
        print(f"  {m:<18} berbeda dari veto_only pada {n_beda:>3}/{len(gab)} minggu "
              f"({n_beda/max(len(gab),1)*100:>5.1f}%)   "
              f"selisih total {gab['l'].sum()-gab['b'].sum():+.1f}")

    # ── Bacaan konsentrasi ───────────────────────────────────────────────────
    print("\n" + "=" * 88)
    print("BACAAN — KONSENTRASI adalah angka yang paling menentukan")
    print("=" * 88)
    print("  'top5 share' = berapa persen SELURUH keuntungan datang dari 5 minggu")
    print("  terbaik. Makin tinggi, makin dekat ke lotere daripada edge:")
    print("    < 40%  keuntungan tersebar -- konsisten")
    print("    40-70% terkonsentrasi -- rapuh terhadap hilangnya beberapa minggu")
    print("    > 70%  praktis ditentukan segelintir minggu; agregat menyesatkan")
    for m in MODES:
        st = statistik(hasil[m]["mingguan"], m)
        if st["n"] == 0 or not np.isfinite(st.get("top5_share", np.nan)):
            continue
        share = st["top5_share"] * 100
        baca = ("tersebar" if share < 40 else
                "terkonsentrasi" if share < 70 else "praktis lotere")
        print(f"    {m:<18} {share:>5.1f}%  -> {baca}")

    # ── Simpan ───────────────────────────────────────────────────────────────
    pd.DataFrame(stats_rows).to_csv(REPORTS / "weekly_resolution_stats.csv", index=False)
    mingguan = pd.DataFrame({m: hasil[m]["mingguan"] for m in MODES}).fillna(0.0)
    mingguan.to_csv(REPORTS / "weekly_resolution_pnl.csv")
    print(f"\nHasil disimpan ke {REPORTS / 'weekly_resolution_stats.csv'}")
    print(f"P&L mingguan per mode  {REPORTS / 'weekly_resolution_pnl.csv'}")

    # ── Catat sebagai diagnostik, BUKAN trial ────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    kum = int(existing[-1]["cumulative"]) if existing else 0
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/weekly_resolution.py",
            "description": ("DIAGNOSTIK resolusi mingguan/harian atas 4 mode yang sudah "
                            "diuji (trial 2-5), 1 tahun broker M15 -- tidak memilih apa pun"),
            "n_configs": 0, "cumulative": kum,
            "notes": ("0 konfigurasi baru: melaporkan ulang konfigurasi lama pada resolusi "
                      "berbeda. Tidak ada ambang disetel dan tidak ada minggu dipilih — "
                      "memilih minggu terbaik akan menjadi pemindaian 52 sel."),
        })
    print(f"Dicatat sebagai DIAGNOSTIK, trial tetap {kum}")
    print("=" * 88)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
