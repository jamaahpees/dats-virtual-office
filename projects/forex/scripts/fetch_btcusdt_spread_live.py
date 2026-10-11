"""Unduh 50.000 bar M15 spread BTCUSDm dari terminal MT5.

HANYA operasi baca (copy_rates_from_pos + symbol_info). Tidak ada order.
Bar hasil (`data/spread_btc_live_m15.csv`) punya kolom `spread` ASLI broker —
satu-satunya data di repo yang menunjukkan distribusi spread BTC akun ini.

Jalankan (terminal MT5 AKTIF):
    .venv\\Scripts\\python.exe scripts\\fetch_btcusdt_spread_live.py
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
SYMBOL = "BTCUSDm"
OUT = DATA_DIR / "spread_btc_live_m15.csv"
MAX_BARS = 50_000


def main() -> int:
    print("=" * 70)
    print(f"UNDUH SPREAD LIVE -- {SYMBOL} M15 ({MAX_BARS:,} bar)")
    print("HANYA baca: copy_rates_from_pos + symbol_info, TIDAK ada order")
    print("=" * 70)

    try:
        creds = load_credentials()
    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1

    DATA_DIR.mkdir(exist_ok=True)

    try:
        with connect(creds):
            df = fetch_rates(SYMBOL, "M15", MAX_BARS)
            if "spread" not in df.columns:
                print(f"GAGAL: bar {SYMBOL} dari MT5 tanpa kolom 'spread'")
                return 1

            # Spesifikasi simbol untuk informasi, bukan untuk mengirim order.
            import MetaTrader5 as mt5

            mt5.symbol_select(SYMBOL, True)
            info = mt5.symbol_info(SYMBOL)
            if info is not None:
                d = info._asdict()
                print(f"  digits={d['digits']} point={d['point']} "
                      f"contract_size={d.get('contract_size')} "
                      f"tick_value={d.get('trade_tick_value')} "
                      f"tick_size={d.get('trade_tick_size')}")

            df.to_csv(OUT)
            spread = df["spread"]
            span_days = (df.index[-1] - df.index[0]).total_seconds() / 86400.0
            print(f"\n{len(df):,} bar | {df.index[0]} s.d. {df.index[-1]} "
                  f"({span_days:.0f} hari) -> {OUT}")
            print(f"Spread (point): median {spread.median():.0f} | "
                  f"p95 {spread.quantile(0.95):.0f} | p99 {spread.quantile(0.99):.0f} "
                  f"| max {spread.max():.0f}")
            if (spread == 0).all():
                print("PERINGATAN: spread SEMUA nol — data tiba-tiba tanpa biaya.")
                print("  Cek apakah terminal benar-benar memberi bar spread BTC.")
                return 2

    except Mt5ConnectionError as exc:
        print(f"GAGAL: {exc}")
        return 1

    print("\nLanjutkan: scripts/calibrate_spread_model_btc.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())