"""Kalibrasi `risk.daily_loss_limit_pct` dan `risk.max_dd_killswitch_pct` dari Monte Carlo.

BUKU_PUTIH.md 7.2 menyebut kedua angka default (2% dan 10%) bersifat SEMENTARA dan
nilai finalnya harus datang dari distribusi drawdown Monte Carlo (bagian 8.5).
Skrip ini yang menurunkannya. Selama belum dijalankan, `CONFIG.unverified()`
memuat entri untuk keduanya dan live terkunci.

Empat keputusan metodologis yang menentukan hasilnya, semuanya disengaja:

1. **Dua limit itu menjawab pertanyaan yang berbeda, jadi diturunkan berbeda.**
   `max_dd_killswitch_pct` adalah gerbang "ada yang rusak" — ia TIDAK boleh
   menyala pada jalannya strategi yang sehat, jadi diambil dari persentil ke-99
   distribusi max-drawdown Monte Carlo (≈1% jalan sehat kena false stop).
   `daily_loss_limit_pct` adalah circuit breaker harian — ia MEMANG dirancang
   menyala sesekali ("hari ini sudah cukup"), jadi diambil dari persentil ke-95
   distribusi kerugian harian (≈1 kali sebulan).

2. **Kerugian harian tidak bisa diturunkan dari p95 seluruh periode.** Itu dua
   besaran yang berbeda satuan waktunya. Distribusi hariannya dibangun sendiri
   dari kurva ekuitas, per hari perdagangan.

3. **Backtest kalibrasi dijalankan dengan limit DIMATIKAN.** Kalau limit lama
   (2%/10%) tetap aktif, ia sudah memotong ekor distribusi yang justru sedang
   diukur — hasilnya melingkar. Circuit breaker harus dikalibrasi terhadap
   proses yang belum direm. Karena itu angka di sini WAJAR berbeda dari
   `reports/full_backtest_comparison.csv` yang dijalankan dengan limit aktif.

4. **Kill switch tidak boleh lebih rendah dari drawdown yang BENAR-BENAR terjadi.**
   Persentil Monte Carlo saja ternyata meremehkannya secara sistematis: resampling
   mengacak urutan trade, dan pengacakan itu justru membongkar rentetan rugi
   berturut-turut yang menciptakan drawdown. Bukti angkanya di proyek ini —
   p99 MC 13,73% padahal jalan tunggal yang di-resample itu sendiri mencatat
   15,15%. Kill switch yang diturunkan dari p99 saja karenanya menyala pada
   data yang dipakai menurunkannya, artinya ia bukan gerbang "ada yang rusak"
   melainkan bagian dari strategi. Dasar hitungnya kini `max(max-DD jalan nyata,
   p99 MC)`.

5. **Ditambah kelonggaran untuk floating loss.** Kurva ekuitas backtest hanya
   bergerak saat posisi DITUTUP, sedangkan `RiskState.daily_loss_pct()` di live
   memakai ekuitas akun yang sudah termasuk floating. Dengan
   `max_open_positions = 1` dan SL selalu terpasang di server, floating loss
   maksimum yang mungkin menggantung = `risk_per_trade_pct`. Kelonggaran itu
   dihitung dari config, bukan angka bulat yang dipilih tangan, supaya ikut
   berubah kalau parameter risikonya berubah.

Hanya mode yang berhak live yang dipakai: `veto_only` dan `gate`. Mode `weighted`
masih terkunci `weights_calibrated=False` — mengalibrasi limit terhadap mode
yang tidak akan dijalankan tidak masuk akal.

Skrip ini TIDAK menulis ke bot/config.py. Ia mencetak nilai yang disarankan dan
menyimpannya ke `reports/risk_calibration.csv`; penerapannya keputusan sadar.

Jalankan:
    .venv/Scripts/python.exe scripts/calibrate_risk_limits.py
"""

from __future__ import annotations

import csv
import math
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from backtest.monte_carlo import (
    bootstrap_percentile,
    daily_loss_pct_series,
    resample_drawdown_pct,
)
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC, WARMUP_BARS, prepare_oos_inputs
from backtest.runner import run_all_scenarios

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")

# Mode yang benar-benar boleh berjalan live. Lihat docstring.
LIVE_ELIGIBLE_MODES = ("veto_only", "gate")

# Persentil ditetapkan DI MUKA dari maknanya (1% jalan sehat, 5% hari perdagangan),
# bukan dipindai lalu dipilih yang paling enak dilihat.
KILL_PERCENTILE = 99.0
DAILY_PERCENTILE = 95.0

MC_ITER = 10_000
BOOTSTRAP_ITER = 10_000
SEED = 42

# Pembulatan ke atas ke kelipatan ini. Presisi dua desimal pada limit risiko itu
# ketelitian semu -- distribusinya sendiri hanya berbasis ratusan hari.
ROUNDING_STEP = 0.5


def ceil_to_step(value: float, step: float = ROUNDING_STEP) -> float:
    return round(math.ceil(value / step) * step, 10)


def main() -> int:
    print("=" * 74)
    print("KALIBRASI LIMIT RISIKO DARI MONTE CARLO — BUKU_PUTIH.md 7.2 / 8.5")
    print("=" * 74)

    data = prepare_oos_inputs(DATA_DIR, CONFIG)
    print(f"Data UJI: {len(data.m15_oos):,} bar, {data.years_oos:.2f} tahun "
          f"({data.m15_oos.index[0]} s.d. {data.m15_oos.index[-1]})")
    print(f"Mode yang dikalibrasi: {', '.join(LIVE_ELIGIBLE_MODES)} "
          f"(weighted dikecualikan — lihat docstring)")

    # Limit dimatikan supaya distribusi yang diukur adalah proses yang belum direm.
    risk_tanpa_limit = replace(
        CONFIG.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0
    )
    cfg_kalibrasi = replace(CONFIG, risk=risk_tanpa_limit)
    print(f"\nBacktest kalibrasi dijalankan dengan limit DIMATIKAN "
          f"(daily=100%, killswitch=100%) — lihat keputusan #3 di docstring.")

    results = run_all_scenarios(
        m15=data.m15_test,
        h4=data.h4,
        calendar=data.calendar,
        betas=data.betas,
        symbol_spec=SPEC,
        cost_model=COST,
        base_cfg=cfg_kalibrasi,
        warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY,
        cot=data.cot if not data.cot.empty else None,
        cot_coefficient=data.cot_coefficient,
        intermarket_bias=data.intermarket_bias,
        modes=LIVE_ELIGIBLE_MODES,
        monte_carlo_iter=MC_ITER,
        monte_carlo_seed=SEED,
    )

    baris: list[dict] = []
    print("\n" + "-" * 74)
    for mode, sr in results.items():
        pnls = np.array([t.net_pnl for t in sr.result.closed_trades], dtype=float)
        dd_dist = resample_drawdown_pct(pnls, INITIAL_EQUITY, n_iter=MC_ITER, seed=SEED)
        dd_p50, dd_p90, dd_p95, dd_p99 = (
            float(np.percentile(dd_dist, q)) for q in (50, 90, 95, KILL_PERCENTILE)
        )

        harian = daily_loss_pct_series(sr.result.equity_curve).to_numpy(dtype=float)
        d_titik, d_lo, d_hi = bootstrap_percentile(
            harian, DAILY_PERCENTILE, n_iter=BOOTSTRAP_ITER, seed=SEED
        )

        print(f"\n{mode}  ({len(pnls)} trade, {len(harian)} hari aktif)")
        print(f"  Max drawdown backtest tunggal : {sr.summary['max_drawdown_pct']:.2f}%")
        print(f"  Max drawdown MC  p50/p90/p95/p{KILL_PERCENTILE:.0f} : "
              f"{dd_p50:.2f}% / {dd_p90:.2f}% / {dd_p95:.2f}% / {dd_p99:.2f}%")
        print(f"  Kerugian harian  rata2/median/maks : "
              f"{harian.mean():.2f}% / {np.median(harian):.2f}% / {harian.max():.2f}%")
        print(f"  Kerugian harian  p{DAILY_PERCENTILE:.0f} = {d_titik:.2f}% "
              f"(CI 95% bootstrap: {d_lo:.2f}% – {d_hi:.2f}%)")

        baris.append({
            "mode": mode,
            "n_trades": len(pnls),
            "n_hari_aktif": len(harian),
            "max_dd_backtest_pct": round(sr.summary["max_drawdown_pct"], 4),
            "max_dd_mc_p50_pct": round(dd_p50, 4),
            "max_dd_mc_p90_pct": round(dd_p90, 4),
            "max_dd_mc_p95_pct": round(dd_p95, 4),
            "max_dd_mc_p99_pct": round(dd_p99, 4),
            "harian_maks_pct": round(float(harian.max()), 4),
            "harian_p95_pct": round(d_titik, 4),
            "harian_p95_ci_lo_pct": round(d_lo, 4),
            "harian_p95_ci_hi_pct": round(d_hi, 4),
        })

    df = pd.DataFrame(baris)

    # ── Turunkan nilai akhir: ambil mode TERBURUK, bukan rata-rata ────────────
    # Limit harus menahan mode mana pun yang benar-benar dijalankan; merata-ratakan
    # akan menetapkan limit yang terlalu ketat untuk salah satu di antaranya.
    # Dasar kill switch = yang TERBESAR antara drawdown jalan nyata dan p99 MC
    # (keputusan #4 di docstring). Resampling membongkar rentetan rugi berurutan,
    # jadi p99-nya bisa berada DI BAWAH drawdown yang benar-benar terjadi.
    kill_mc = float(df["max_dd_mc_p99_pct"].max())
    kill_nyata = float(df["max_dd_backtest_pct"].max())
    kill_mentah = max(kill_mc, kill_nyata)
    harian_mentah = float(df["harian_p95_ci_hi_pct"].max())

    r = CONFIG.risk
    kelonggaran = r.risk_per_trade_pct * r.max_open_positions
    print("\n" + "-" * 74)
    print(f"Kelonggaran floating loss = risk_per_trade_pct x max_open_positions = "
          f"{r.risk_per_trade_pct}% x {r.max_open_positions} = {kelonggaran:.2f}%")

    kill_final = ceil_to_step(kill_mentah + kelonggaran)
    harian_final = ceil_to_step(harian_mentah + kelonggaran)

    catatan_konsistensi = ""
    if harian_final >= kill_final:
        # Limit harian di atas kill switch berarti kill switch selalu menyala lebih
        # dulu dan limit harian jadi kode mati. Lebih baik gagal keras daripada
        # menyimpan konfigurasi yang salah secara diam-diam.
        catatan_konsistensi = (
            f"TIDAK KONSISTEN: limit harian ({harian_final}%) >= kill switch "
            f"({kill_final}%). Kill switch akan selalu menyala lebih dulu."
        )

    dasar = "max-DD jalan nyata" if kill_nyata >= kill_mc else f"p{KILL_PERCENTILE:.0f} MC"
    print(f"\nmax_dd_killswitch_pct : max(max-DD nyata {kill_nyata:.2f}%, "
          f"p{KILL_PERCENTILE:.0f} MC {kill_mc:.2f}%) = {kill_mentah:.2f}% [{dasar}] "
          f"+ {kelonggaran:.2f}% → dibulatkan ke atas = {kill_final:.1f}%")
    print(f"daily_loss_limit_pct  : p{DAILY_PERCENTILE:.0f} harian (CI atas) terburuk "
          f"{harian_mentah:.2f}% + {kelonggaran:.2f}% → dibulatkan ke atas = {harian_final:.1f}%")
    print(f"\n  Yang sedang aktif di bot/config.py: daily {r.daily_loss_limit_pct}% / "
          f"killswitch {r.max_dd_killswitch_pct}%")
    if (harian_final, kill_final) != (r.daily_loss_limit_pct, r.max_dd_killswitch_pct):
        print("  → BERBEDA dari usulan di atas. Perbarui bot/config.py secara sadar,")
        print("    lalu catat alasannya di BUKU_PUTIH.md 7.2.")
    if catatan_konsistensi:
        print(f"\n  {catatan_konsistensi}")

    # ── Simpan ────────────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    df.loc[len(df)] = {
        "mode": "USULAN",
        "n_trades": pd.NA,
        "n_hari_aktif": pd.NA,
        "max_dd_backtest_pct": pd.NA,
        "max_dd_mc_p50_pct": pd.NA,
        "max_dd_mc_p90_pct": pd.NA,
        "max_dd_mc_p95_pct": pd.NA,
        "max_dd_mc_p99_pct": kill_final,
        "harian_maks_pct": pd.NA,
        "harian_p95_pct": pd.NA,
        "harian_p95_ci_lo_pct": pd.NA,
        "harian_p95_ci_hi_pct": harian_final,
    }
    out = REPORTS_DIR / "risk_calibration.csv"
    df.to_csv(out, index=False)
    print(f"\nDetail disimpan ke {out}")
    print("  (baris 'USULAN': max_dd_mc_p99_pct = kill switch usulan, "
          "harian_p95_ci_hi_pct = limit harian usulan)")

    catat_trial(kill_final, harian_final)

    print("\n" + "=" * 74)
    print("BATASAN YANG TIDAK HILANG DENGAN KALIBRASI INI:")
    print(f"  - Distribusi harian hanya dari {int(df['n_hari_aktif'].dropna().max())} hari aktif")
    print(f"    ({data.years_oos:.2f} tahun) — cukup untuk p95, TIDAK cukup untuk p99 harian.")
    print("  - Seluruh data M15 broker ini hanya mencakup satu fase bull emas. Drawdown")
    print("    di rezim sideways/turun BELUM pernah terlihat, jadi limit ini adalah")
    print("    batas bawah dari yang seharusnya, bukan angka final selamanya.")
    print("  - Mengalibrasi limit TIDAK memvalidasi strateginya. Walk-forward Fase 4")
    print("    dan deflated Sharpe Fase 5 tetap menahan live lewat CONFIG.unverified().")
    print("=" * 74)
    return 1 if catatan_konsistensi else 0


def catat_trial(kill_final: float, harian_final: float) -> None:
    """Wajib per CLAUDE.md: setiap skrip yang mencoba konfigurasi baru menambah baris.

    Ditulis dengan `csv.writer` dalam mode append, bukan lewat round-trip pandas.
    Round-trip akan menulis ulang seluruh berkas dan mengubah tanda kutip baris
    lama -- riwayat trial harus append-only supaya diff-nya jujur.
    """
    path = REPORTS_DIR / "trial_log.csv"
    lama = pd.read_csv(path) if path.exists() else pd.DataFrame()
    kumulatif = int(lama["cumulative"].max()) + 1 if len(lama) else 1

    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        if not len(lama):
            writer.writerow(["date", "script", "description", "n_configs", "cumulative", "notes"])
        writer.writerow([
            date.today().isoformat(),
            "scripts/calibrate_risk_limits.py",
            "Turunkan daily_loss_limit_pct & max_dd_killswitch_pct dari distribusi "
            "Monte Carlo (veto_only+gate, limit dimatikan saat mengukur)",
            1,
            kumulatif,
            f"Persentil ditetapkan di muka (kill p{KILL_PERCENTILE:.0f} MC, harian "
            f"p{DAILY_PERCENTILE:.0f}), tidak dipindai. Hasil: killswitch "
            f"{kill_final:.1f}%, harian {harian_final:.1f}%. Tidak menambah derajat "
            f"kebebasan pada sinyal - limit risiko bukan parameter sinyal.",
        ])
    print(f"Trial dicatat ke {path} (kumulatif {kumulatif}).")


if __name__ == "__main__":
    raise SystemExit(main())
