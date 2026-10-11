"""Unduh bar M15 DXYm — proksi rezim intermarket untuk Jalur A (Komponen C).

Latar belakang: broker ini TIDAK punya satu pun simbol obligasi/yield (0 dari 356),
jadi proksi US10Y mustahil. DXY adalah proksi terbaik yang tersedia — emas
berkorelasi negatif kuat dengan kekuatan dolar, jadi dasarnya ekonomis, bukan
korelasi yang dicari-cari. Kompromi ini dicatat, bukan disamarkan.

HANYA operasi baca (copy_rates_from_pos). Tidak ada order yang dikirim.

Jalankan:
    .venv/Scripts/python.exe scripts/fetch_dxy.py
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.mt5_client import Mt5ConnectionError, connect, load_credentials
from bot.quant.data_feed import fetch_rates

DATA_DIR = Path("data")
DXY_SYMBOL = "DXYm"  # terverifikasi ada di broker ini (Exness)
MAX_BARS = 50_000  # batas aman yang sama dengan fetch_history.py


def main() -> int:
    print("=" * 60)
    print(f"UNDUH RIWAYAT INTERMARKET -- {DXY_SYMBOL}")
    print("=" * 60)

    try:
        creds = load_credentials()
    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1

    DATA_DIR.mkdir(exist_ok=True)

    try:
        with connect(creds):
            df = fetch_rates(DXY_SYMBOL, "M15", MAX_BARS)
            out_path = DATA_DIR / "bars_dxy_m15.csv"
            df.to_csv(out_path)
            span_days = (df.index[-1] - df.index[0]).total_seconds() / 86400.0
            print(
                f"M15: {len(df):,} bar | {df.index[0]} s.d. {df.index[-1]} "
                f"({span_days:.0f} hari) -> {out_path}"
            )
    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1
    except ValueError as exc:
        # fetch_rates melempar ValueError bila simbol tidak ada / tidak bisa dipilih
        print(f"GAGAL: {exc}")
        print(f"Cek apakah '{DXY_SYMBOL}' benar-benar ada di Market Watch broker ini.")
        return 1

    print("\nSelesai. Rentang DXY harus mencakup periode uji M15 emas agar")
    print("bias intermarket tersedia di setiap bar (bukan hanya saat rilis GDP).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
