"""Diagnostik Komponen C — apakah rezim DXY punya hubungan terukur dengan emas?

KENAPA SKRIP INI ADA, DAN APA YANG TIDAK BOLEH DILAKUKAN DENGANNYA
------------------------------------------------------------------
Pada konfigurasi yang ditetapkan di muka (window 96 bar, horizon 16 bar),
koefisien DXY→emas pada data LATIH tidak signifikan (t = -1,38). Pertanyaan
yang sah berikutnya adalah: apakah hubungannya memang tidak ada, atau hanya
salah waktu/salah panjang jendela?

Skrip ini memindai beberapa kombinasi untuk MENJAWAB PERTANYAAN ITU, bukan
untuk memilih pemenang. Memilih kombinasi dengan |t| terbesar lalu memakainya
seolah-olah itu satu hipotesis tunggal adalah p-hacking, dan efeknya persis
yang dihukum deflated Sharpe (PDF #2 Bab 12). Karena itu:

  * Setiap sel di tabel ini DIHITUNG sebagai satu trial. Jumlahnya dicetak di
    akhir dan wajib disalin ke reports/trial_log.csv serta BUKU_PUTIH.md.
  * Ambang |t| >= 2 berlaku untuk satu hipotesis. Dengan N sel, ambang yang
    setara secara statistik jauh lebih tinggi. Koreksi Bonferroni kasar
    ditampilkan sebagai pembanding supaya angka mentahnya tidak menipu.
  * Semua estimasi HANYA dari data latih. Data uji tidak disentuh di sini.

Jalankan:
    .venv/Scripts/python.exe scripts/diagnose_intermarket.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.news.intermarket import (
    estimate_intermarket_coefficient,
    load_intermarket_bars,
    regime_score,
)

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
TRAIN_RATIO = 0.70

# Jendela rolling (bar M15) dan horizon return emas (bar M15) yang dipindai.
# 96 bar = 24 jam, 384 bar = 4 hari, 672 bar = 1 pekan.
WINDOWS = (32, 96, 192, 384, 672)
HORIZONS = (4, 16, 32, 96, 192)


def main() -> int:
    print("=" * 78)
    print("DIAGNOSTIK KOMPONEN C — REZIM DXY vs EMAS (DATA LATIH SAJA)")
    print("=" * 78)

    dxy_path = DATA_DIR / "bars_dxy_m15.csv"
    if not dxy_path.exists():
        print(f"GAGAL: {dxy_path} tidak ada. Jalankan scripts/fetch_dxy.py dulu.")
        return 1

    m15 = pd.read_csv(DATA_DIR / "bars_m15.csv", index_col=0, parse_dates=True)
    n_train = int(len(m15) * TRAIN_RATIO)
    m15_train = m15.iloc[:n_train]
    print(f"Emas M15 latih: {len(m15_train):,} bar "
          f"({m15_train.index[0]} s.d. {m15_train.index[-1]})")

    dxy = load_intermarket_bars(dxy_path)
    print(f"DXY M15       : {len(dxy):,} bar ({dxy.index[0]} s.d. {dxy.index[-1]})")

    base = CONFIG.fundamental
    rows: list[dict] = []

    for window in WINDOWS:
        cfg = replace(base, intermarket_window_bars=window)
        regime = regime_score(dxy["close"], cfg)
        for horizon in HORIZONS:
            coef = estimate_intermarket_coefficient(
                regime, m15_train["close"], cfg, horizon_bars=horizon
            )
            if coef is None:
                rows.append({
                    "window_bars": window, "horizon_bars": horizon,
                    "beta": None, "tstat": None, "n": 0, "r_squared": None,
                })
                continue
            rows.append({
                "window_bars": window,
                "horizon_bars": horizon,
                "beta": round(coef.beta, 8),
                "tstat": round(coef.tstat, 3),
                "n": coef.n,
                "r_squared": round(coef.r_squared, 5),
            })

    tbl = pd.DataFrame(rows)
    print("\nTabel diagnostik (semua dari data LATIH):")
    print(tbl.to_string(index=False))

    valid = tbl[tbl["tstat"].notna()]
    n_trials = len(valid)
    if n_trials == 0:
        print("\nTidak ada sel dengan data cukup.")
        return 1

    # Ambang setara setelah koreksi Bonferroni: alpha 0,05 dibagi jumlah sel.
    # Pendekatan normal cukup di sini karena n per sel besar (ratusan-ribuan).
    from math import erfc, sqrt

    def _z_for(alpha_two_sided: float) -> float:
        lo, hi = 0.0, 10.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if erfc(mid / sqrt(2.0)) > alpha_two_sided:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    t_bonf = _z_for(0.05 / n_trials)
    best = valid.loc[valid["tstat"].abs().idxmax()]

    print("\n" + "-" * 78)
    print(f"Sel diuji (= jumlah trial): {n_trials}")
    print(f"Ambang naif satu hipotesis : |t| >= {base.intermarket_min_tstat:.2f}")
    print(f"Ambang setara Bonferroni   : |t| >= {t_bonf:.2f}  (alpha 0,05 / {n_trials})")
    print(f"|t| terbesar yang ditemukan: {abs(best['tstat']):.3f} "
          f"(window={int(best['window_bars'])}, horizon={int(best['horizon_bars'])})")

    n_naive = int((valid["tstat"].abs() >= base.intermarket_min_tstat).sum())
    n_bonf = int((valid["tstat"].abs() >= t_bonf).sum())
    print(f"Sel lolos ambang naif      : {n_naive} dari {n_trials}")
    print(f"Sel lolos ambang Bonferroni: {n_bonf} dari {n_trials}")

    # Tanda beta harus konsisten bila hubungannya nyata. Tanda yang berganti-ganti
    # antar sel adalah tanda derau, bukan struktur.
    signs = np.sign(valid["beta"].to_numpy(dtype=float))
    frac_neg = float((signs < 0).mean())
    print(f"Konsistensi tanda beta     : {frac_neg * 100:.0f}% negatif "
          f"({(1 - frac_neg) * 100:.0f}% positif)")

    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "intermarket_diagnostic.csv"
    tbl.to_csv(out, index=False)
    print(f"\nTabel disimpan ke {out}")

    print("\n" + "=" * 78)
    print("PERINGATAN: JANGAN memilih sel dengan |t| terbesar lalu memakainya")
    print("sebagai parameter produksi. Itu overfitting, dan tabel di atas justru")
    print("dibuat untuk membuat godaan itu terlihat. Keputusan parameter hanya")
    print("sah lewat walk-forward Fase 4 dengan trial count yang dicatat.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
