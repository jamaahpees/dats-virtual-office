"""Unduh data US Treasury 10-Year Yield harian dari Alpha Vantage.

Mengapa US10Y:
    Real yield (10Y nominal - expected inflation) adalah penggerak utama harga emas
    secara teoritis: emas tidak menghasilkan kupon, sehingga saat yield naik,
    oportunity cost memegang emas naik dan harganya tertekan. Ini landasan ekonomi
    yang lebih kuat dari DXY (yang gagal dalam diagnosa intermarket v0.7).

    Broker Exness tidak punya satu pun simbol obligasi (0 dari 356), tapi Alpha Vantage
    menyediakan TREASURY_YIELD secara gratis sejak 1962 (16.873+ observasi).

Data yang diunduh:
    - Endpoint  : TREASURY_YIELD (interval=daily, maturity=10year)
    - Output    : data/us10y_daily.csv (kolom: date, value)
    - Format    : yield % tahunan (mis. 4.25 = 4,25% per tahun)
    - Jumlah    : seluruh riwayat sejak 1962 dalam satu panggilan API

Catatan batasan:
    - Ini yield NOMINAL, bukan real yield. Real yield = 10Y - expected inflation.
      Tanpa data inflasi ekspektasi (TIPS/BREAKEVEN), kita pakai nominal sebagai
      proksi — ini pendekatan yang umum dipakai dalam literatur trading praktis.
    - Data harian: satu nilai per hari bisnis. Diselaraskan ke bar M15 dengan ffill.
    - Tidak ada masalah look-ahead: yield harian diterbitkan SESUDAH hari itu tutup,
      diselaraskan ke bar M15 hari BERIKUTNYA (shift +1 hari saat merge).

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_us10y.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

load_dotenv()
API_KEY = os.getenv("ALPHAVANTAGE_API_KEY", "").strip()
BASE_URL = "https://www.alphavantage.co/query"
DATA_DIR = Path("data")


def fetch_us10y() -> pd.DataFrame:
    """Ambil seluruh riwayat TREASURY_YIELD 10-year harian dari Alpha Vantage."""
    print("Menghubungi Alpha Vantage TREASURY_YIELD 10-year daily ...", flush=True)
    params = {
        "function": "TREASURY_YIELD",
        "interval": "daily",
        "maturity": "10year",
        "apikey": API_KEY,
    }
    r = requests.get(BASE_URL, params=params, timeout=60)
    r.raise_for_status()
    data = r.json()

    if "Information" in data or "Note" in data:
        msg = data.get("Information") or data.get("Note")
        raise RuntimeError(f"Rate limit / info Alpha Vantage: {msg}")

    if "Error Message" in data:
        raise RuntimeError(f"Error API: {data['Error Message']}")

    records = data.get("data", [])
    if not records:
        raise RuntimeError(f"Respons kosong. Kunci: {list(data.keys())}")

    rows = []
    for rec in records:
        date_str = rec.get("date", "")
        val_str = rec.get("value", "")
        if not date_str or not val_str or val_str == ".":
            continue
        try:
            yield_pct = float(val_str)
        except ValueError:
            continue
        rows.append({"date": date_str, "value": yield_pct})

    if not rows:
        raise RuntimeError("Tidak ada baris valid setelah parsing")

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    df = df.set_index("date")
    return df


def main() -> int:
    print("=" * 60)
    print("FETCH US TREASURY 10-YEAR YIELD — Alpha Vantage")
    print("=" * 60)

    if not API_KEY:
        print("GAGAL: ALPHAVANTAGE_API_KEY tidak ada di .env")
        return 1

    print(f"Kunci API: ...{API_KEY[-4:]} (4 karakter terakhir)")

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "us10y_daily.csv"

    df = fetch_us10y()

    span_years = (df.index[-1] - df.index[0]).days / 365.25
    print(f"\nData diterima:")
    print(f"  Observasi   : {len(df):,}")
    print(f"  Rentang     : {df.index[0].date()} s.d. {df.index[-1].date()} ({span_years:.1f} tahun)")
    print(f"  Min yield   : {df['value'].min():.2f}%")
    print(f"  Max yield   : {df['value'].max():.2f}%")
    print(f"  Yield terkini: {df['value'].iloc[-1]:.2f}% ({df.index[-1].date()})")

    df.to_csv(out_path)
    print(f"\nDisimpan ke {out_path}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
