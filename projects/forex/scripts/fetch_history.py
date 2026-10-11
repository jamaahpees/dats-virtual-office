"""Unduh & simpan riwayat bar M15 + H4 nyata untuk SYMBOL di bot.config.

HANYA operasi baca (copy_rates_from_pos). Tidak ada order yang dikirim.

Jalankan:
    .venv/Scripts/python.exe scripts/fetch_history.py
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG, SYMBOL
from bot.mt5_client import Mt5ConnectionError, connect, load_credentials
from bot.quant.data_feed import fetch_rates

DATA_DIR = Path("data")
# Terverifikasi: 50.000 berhasil, 100.000 gagal ("Invalid params") di broker ini.
# Batas pastinya di antara keduanya -- 50.000 dipakai sebagai nilai aman.
MAX_BARS = 50_000


def main() -> int:
    print("=" * 60)
    print(f"UNDUH RIWAYAT HISTORIS -- {SYMBOL}")
    print("=" * 60)

    try:
        creds = load_credentials()
    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1

    DATA_DIR.mkdir(exist_ok=True)

    try:
        with connect(creds):
            for tf_name, out_name in (("M15", "bars_m15.csv"), ("H4", "bars_h4.csv")):
                df = fetch_rates(SYMBOL, tf_name, MAX_BARS)
                out_path = DATA_DIR / out_name
                df.to_csv(out_path)
                span_days = (df.index[-1] - df.index[0]).total_seconds() / 86400.0
                print(
                    f"{tf_name}: {len(df):,} bar | {df.index[0]} s.d. {df.index[-1]} "
                    f"({span_days:.0f} hari) -> {out_path}"
                )
    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1

    print("\nSelesai. Cek kesenjangan/anomali di data sebelum dipakai backtest (Fase 1).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
