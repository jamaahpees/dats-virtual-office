"""Kalibrasi model spread dari data broker, lalu ukur seberapa jauh konstanta meleset.

Skrip ini TIDAK menjalankan backtest dan TIDAK menambah trial. Ia mengukur satu
hal: berapa besar biaya yang selama ini hilang karena data eksternal memakai
spread konstan 260 point (0,26 USD/oz) alih-alih distribusi nyata.

Sumber kalibrasi: `data/bars_m15.csv` — 50.000 bar XAUUSDm dari broker, satu-satunya
data di repo yang punya kolom spread SUNGGUHAN.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\calibrate_spread_model.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from backtest.spread_model import calibrate_from_bars, relative_range

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
POINT = 0.001
KONSTANTA_LAMA = 260.0   # point; dipakai ext_regime_test, hedge_sim, biased_grid
SEED = 20260907


def main() -> int:
    print("=" * 80)
    print("KALIBRASI MODEL SPREAD — dari data broker nyata")
    print("=" * 80)

    src_path = DATA_DIR / "bars_m15.csv"
    if not src_path.exists():
        print(f"GAGAL: {src_path} tidak ada.")
        return 1

    src = pd.read_csv(src_path, index_col=0, parse_dates=True)
    src.index = pd.to_datetime(src.index, utc=True)
    print(f"Sumber: {src_path} — {len(src):,} bar "
          f"({src.index[0].date()} s.d. {src.index[-1].date()})")

    model = calibrate_from_bars(
        src, n_bins=10, source=f"XAUUSDm broker {len(src):,} bar 2024-2026",
        point_size=POINT,
    )
    s = model.summary()

    print("\n" + "-" * 80)
    print("DISTRIBUSI SPREAD NYATA (point, dan padanannya USD/oz)")
    print("-" * 80)
    for k, label in (("median_points", "median"), ("p95_points", "p95"),
                     ("p99_points", "p99"), ("max_points", "maksimum")):
        v = s[k]
        print(f"  {label:<10} {v:9.1f} point = {v * POINT:.4f} USD/oz")
    print(f"  rasio p99/median : {s['tail_ratio_p99_median']:.2f}x")
    print(f"  rasio max/median : {s['tail_ratio_max_median']:.2f}x   <-- ekor")

    # ── Seberapa jauh konstanta meleset ──────────────────────────────────────
    print("\n" + "=" * 80)
    print(f"KONSTANTA LAMA ({KONSTANTA_LAMA:.0f} point = {KONSTANTA_LAMA*POINT:.2f} USD/oz)")
    print("=" * 80)

    ext_path = DATA_DIR / "bars_xauusd_ext_m15.csv"
    if not ext_path.exists():
        print(f"  {ext_path} tidak ada — lewati perbandingan.")
        return 0

    ext = pd.read_csv(ext_path, parse_dates=["datetime"], index_col="datetime")
    ext.index = pd.to_datetime(ext.index, utc=True)
    if "spread" in ext.columns:
        ext = ext.drop(columns=["spread"])

    disimulasi = model.sample(ext, seed=SEED)

    print(f"  Bar data eksternal        : {len(ext):,}")
    print(f"  Spread model — median     : {disimulasi.median():9.1f} point")
    print(f"  Spread model — rata-rata  : {disimulasi.mean():9.1f} point")
    print(f"  Spread model — p99        : {np.percentile(disimulasi, 99):9.1f} point")
    print(f"  Spread model — maksimum   : {disimulasi.max():9.1f} point")

    print("\n  Arah kesalahan konstanta:")
    lebih_murah = (disimulasi < KONSTANTA_LAMA).mean() * 100
    print(f"    Bar yang SEBENARNYA lebih murah dari konstanta : {lebih_murah:5.1f}%")
    print(f"    Bar yang SEBENARNYA lebih mahal dari konstanta : {100-lebih_murah:5.1f}%")

    # Biaya total sepanjang periode, dinyatakan per satu putaran trade penuh.
    biaya_konstanta = KONSTANTA_LAMA * POINT
    biaya_model = disimulasi.mean() * POINT
    selisih = (biaya_model / biaya_konstanta - 1.0) * 100
    print(f"\n    Biaya rata-rata konstanta : {biaya_konstanta:.4f} USD/oz")
    print(f"    Biaya rata-rata model     : {biaya_model:.4f} USD/oz  "
          f"({selisih:+.1f}%)")

    print("\n  YANG PALING PENTING — biaya ekor yang hilang:")
    ekor = disimulasi[disimulasi > KONSTANTA_LAMA]
    if len(ekor):
        print(f"    {len(ekor):,} bar ({len(ekor)/len(ext)*100:.1f}%) lebih mahal "
              f"dari konstanta")
        print(f"    Rata-rata kelebihannya : "
              f"{(ekor.mean()-KONSTANTA_LAMA)*POINT:.4f} USD/oz")
        print(f"    Terparah               : "
              f"{(ekor.max()-KONSTANTA_LAMA)*POINT:.4f} USD/oz di atas konstanta")

    # ── Simpan ───────────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "spread_model_calibration.csv"
    pd.DataFrame([{
        **{k: v for k, v in s.items() if k != "source"},
        "source": s["source"],
        "konstanta_lama_points": KONSTANTA_LAMA,
        "model_mean_points": float(disimulasi.mean()),
        "model_median_points": float(disimulasi.median()),
        "model_max_points": float(disimulasi.max()),
        "pct_bar_lebih_mahal_dari_konstanta": float(100 - lebih_murah),
        "seed": SEED,
    }]).to_csv(out, index=False)
    print(f"\nHasil disimpan ke {out}")

    print("\n" + "=" * 80)
    print("CARA MEMAKAI, DAN BATASANNYA")
    print("=" * 80)
    print("  from backtest.spread_model import calibrate_from_bars")
    print("  model = calibrate_from_bars(pd.read_csv('data/bars_m15.csv', ...))")
    print(f"  ext = model.apply_to(ext_tanpa_spread, seed={SEED})")
    print()
    print("  BATASAN yang wajib disebut tiap kali dipakai: kalibrasinya dari")
    print("  2024-2026. Menerapkannya ke 2009-2025 mengandaikan perilaku spread")
    print("  broker tidak berubah 17 tahun — hampir pasti keliru, dan arah")
    print("  kekeliruannya OPTIMIS karena spread umumnya menyempit seiring waktu.")
    print("  Ini perbaikan atas konstanta, bukan pengganti data sungguhan.")
    print()
    print("  Hasilnya stokastik: seed WAJIB dicatat di tiap laporan.")
    print("=" * 80)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
