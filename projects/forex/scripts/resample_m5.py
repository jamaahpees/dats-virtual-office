"""Resample bars M1 XAUUSD eksternal -> M5 dan H1 untuk simulasi scalping agresif.

Sumber: data/bars_xauusd_ext_m1.csv
Output:
  - data/bars_xauusd_ext_m5.csv
  - data/bars_xauusd_ext_h1.csv

Jalankan:
    .venv\\Scripts\\python.exe scripts\\resample_m5.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DATA = Path("data")
M1_PATH = DATA / "bars_xauusd_ext_m1.csv"
M5_PATH = DATA / "bars_xauusd_ext_m5.csv"
H1_PATH = DATA / "bars_xauusd_ext_h1.csv"

SPREAD_POINTS = 260  # 0.26 USD/oz MT5-style


def resample_ohlcv(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    ohlcv = m1.resample(rule, closed="left", label="left").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }).dropna(subset=["open"])
    ohlcv["spread"] = SPREAD_POINTS
    ohlcv = ohlcv[ohlcv.index.dayofweek < 5]
    ohlcv = ohlcv[ohlcv["high"] > ohlcv["low"]]
    return ohlcv


def main() -> int:
    print("=" * 70)
    print("RESAMPLE M1 XAUUSD -> M5 & H1")
    print("=" * 70)

    if not M1_PATH.exists():
        print(f"File {M1_PATH} tidak ditemukan!")
        return 1

    print(f"Membaca {M1_PATH}...")
    m1 = pd.read_csv(M1_PATH, parse_dates=["datetime"], index_col="datetime")
    print(f"Total M1: {len(m1):,} bar ({m1.index[0]} s.d. {m1.index[-1]})")

    print("\nResample ke M5 (5 menit)...")
    m5 = resample_ohlcv(m1, "5min")
    m5.to_csv(M5_PATH)
    print(f"  [OK] Tersimpan {M5_PATH}: {len(m5):,} bar")

    print("\nResample ke H1 (1 jam)...")
    h1 = resample_ohlcv(m1, "1h")
    h1.to_csv(H1_PATH)
    print(f"  [OK] Tersimpan {H1_PATH}: {len(h1):,} bar")

    print("\nSelesai.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
