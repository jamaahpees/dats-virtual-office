"""Kalibrasi model spread BTC dari data live broker, lalu tulis objek model.

Memakai `data/spread_btc_live_m15.csv` hasil `fetch_btcusdt_spread_live.py`
(50.000 bar M15 BTCUSDm dengan kolom `spread` ASLI). Menghasilkan:

  - `reports/spread_model_btc.npz` — objek `SpreadModel` lengkap (edges + pools
    per desil volatilitas). Dibaca `scripts/preset_backtest_btc.py` via
    `load_spread_model()` untuk mengisi kolom spread backtest.
  - `reports/spread_model_btc.csv`  — ringkasan distribusi (median/p95/p99/max +
    rasio ekor) dan `max_spread_points` price-unit untuk gate spread live.

Menulis `max_spread_points` ke `bot/symbol_registry.py` (registry BTC) —
mengganti label [BELUM DIVERIFIKASI]. Gate spread live membandingkan
`ask - bid` (price-unit) terhadap nilai ini, jadi isi MEDIAN spread dalam
price-unit (≈4,7) — BUKAN 0,26 emas dan BUKAN 0,0006 yang salah dimensi.

TIDAK menambah trial (mengukur biaya, bukan mencari sinyal — preseden
`calibrate_spread_model.py`).

Catatan jujur wajib: distribusi 2026 diterapkan mundur ke 2017-2025 mengandaikan
perilaku spread broker tak berubah — hampir pasti keliru untuk kripto yang
menyempit drastis, arahnya OPTIMIS di biaya. Hasil backtest 2017-2025 optimis;
akurat baru untuk periode live. Sama seperti model emas.

Jalankan (setelah fetch_btcusdt_spread_live.py):
    .venv\\Scripts\\python.exe scripts\\calibrate_spread_model_btc.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from backtest.spread_model import calibrate_from_bars

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
SRC = DATA_DIR / "spread_btc_live_m15.csv"
OUT_NPZ = REPORTS_DIR / "spread_model_btc.npz"
OUT_CSV = REPORTS_DIR / "spread_model_btc.csv"
REGISTRY_PATH = Path("bot") / "symbol_registry.py"

POINT_SIZE = 0.01          # 1 lot = 1 BTC, tick 0,01 USD
SEED = 20260907
BINS = 10


def write_registry_max_spread(value_price_units: float) -> None:
    """Isi `max_spread_points` pada blok BTCUSDm di bot/symbol_registry.py.

    Pengganti label [BELUM DIVERIFIKASI] menjadi nilai median terukur. Bila pola
    teks sudah berubah, SKIP dengan peringatan -- jangan menulis ulang file secara
    membabi buta.
    """
    if not REGISTRY_PATH.exists():
        print(f"  PERINGATAN: {REGISTRY_PATH} tidak ada -- registry tidak diubah.")
        return
    text = REGISTRY_PATH.read_text(encoding="utf-8")
    marker = '"max_spread_points": None'
    if marker not in text:
        print(f"  PERINGATAN: pola '{marker}' tidak ditemukan di {REGISTRY_PATH}.")
        print("  Registry tidak diubah secara otomatis -- periksa manual.")
        return
    text = text.replace(marker, f'"max_spread_points": {value_price_units:.2f}')
    REGISTRY_PATH.write_text(text, encoding="utf-8")
    print(f"  Registry diperbarui: BTCUSDm.max_spread_points = "
          f"{value_price_units:.2f} (price-unit, {value_price_units/POINT_SIZE:.0f} point)")


def main() -> int:
    print("=" * 76)
    print("KALIBRASI MODEL SPREAD BTC -- dari spread live broker")
    print("=" * 76)

    if not SRC.exists():
        print(f"GAGAL: {SRC} tidak ada. Jalankan fetch_btcusdt_spread_live.py dulu.")
        return 1

    src = pd.read_csv(SRC, index_col=0, parse_dates=True)
    src.index = pd.to_datetime(src.index, utc=True)
    print(f"Sumber: {SRC} -- {len(src):,} bar "
          f"({src.index[0].date()} s.d. {src.index[-1].date()})")

    model = calibrate_from_bars(
        src, n_bins=BINS,
        source=f"BTCUSDm broker {len(src):,} bar M15 live",
        point_size=POINT_SIZE,
    )
    s = model.summary()

    print("\n" + "-" * 76)
    print("DISTRIBUSI SPREAD BTC NYATA (point, dan USD)")
    print("-" * 76)
    for k, label in (("median_points", "median"), ("p95_points", "p95"),
                     ("p99_points", "p99"), ("max_points", "maksimum")):
        v = s[k]
        print(f"  {label:<10} {v:9.1f} point = {v * POINT_SIZE:.2f} USD")
    print(f"  rasio p99/median : {s['tail_ratio_p99_median']:.2f}x")
    print(f"  rasio max/median : {s['tail_ratio_max_median']:.2f}x   <-- ekor")

    median_price = s["median_points"] * POINT_SIZE

    # ── Simpan objek model (dibaca preset_backtest_btc) ─────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    pools = model.pools
    np.savez(
        OUT_NPZ,
        edges=np.asarray(model.edges, dtype=float),
        n_pools=np.asarray(len(pools), dtype=int),
        **{f"pool_{i}": np.asarray(p, dtype=float) for i, p in enumerate(pools)},
        source=np.asarray(model.source, dtype=str),
        n_calibration=np.asarray(model.n_calibration, dtype=int),
        point_size=np.asarray(model.point_size, dtype=float),
    )
    print(f"\nObjek model disimpan ke {OUT_NPZ}")

    # ── Ringkasan CSV ────────────────────────────────────────────────────────
    pd.DataFrame([{
        **{k: v for k, v in s.items() if k != "source"},
        "source": s["source"],
        "max_spread_price_units": round(median_price, 3),
        "bar_spread_point_size": POINT_SIZE,
        "seed": SEED,
    }]).to_csv(OUT_CSV, index=False)
    print(f"Ringkasan disimpan ke {OUT_CSV}")

    write_registry_max_spread(median_price)

    print("\n" + "=" * 76)
    print("CARA MEMAKAI, DAN BATASANNYA")
    print("=" * 76)
    print("  from backtest.btc_data import BTC_COST, load_bars_btc")
    print("  from backtest.spread_model import SpreadModel")
    print(f"  arr = np.load('{OUT_NPZ.name}')")
    print("  model = SpreadModel(edges=arr['edges'], pools=[...], source=...,")
    print("                       n_calibration=..., point_size=0.01)")
    print("  df = load_bars_btc('data/bars_btcusdt_m15.csv')")
    print(f"  df = model.apply_to(df, seed={SEED})")
    print()
    print("  BATASAN: distribusi 2026 diterapkan mundur ke 2017-2025 = asumsi")
    print("  spread konstan. BTC/kripto menyempit drastis -- hasil backtest")
    print("  2017-2025 OPTIMIS di biaya; akurat baru untuk periode live.")
    print("  Sama seperti model emas (kalibrasi 2024-2026 -> ext 2009-2025).")
    print("=" * 76)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())