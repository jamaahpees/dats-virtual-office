"""Tutup semua posisi test (magic 99999999) di akun MT5 DEMO.

Hanya menutup posisi dengan magic 99999999 (hasil tombol TEST 1 ORDER BUY).
Posisi manual dan milik runner TIDAK disentuh.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\close_test_positions.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5

from bot.config import SYMBOL
from bot.core.contracts import LONG, SHORT
from bot.mt5_client import connect, load_credentials
from bot.order_manager import close_position, check_autotrading_enabled

TEST_MAGIC = 99999999
# BTC juga bisa jadi fallback bila XAU tutup (dari test_order_execution.py)
SYMBOLS = [SYMBOL, "BTCUSDm"]


def main() -> int:
    print("=" * 70)
    print("TUTUP SEMUA POSISI TEST (magic 99999999)")
    print("=" * 70)

    creds = load_credentials()
    with connect(creds):
        acc = mt5.account_info()
        if acc is None:
            print("GAGAL: Tidak bisa baca akun MT5.")
            return 1
        acc_dict = acc._asdict()
        print(f"Akun : {acc_dict['login']} @ {acc_dict['server']}")
        print(f"Mode : {'DEMO' if acc_dict['trade_mode'] == 0 else 'REAL'}")

        check_autotrading_enabled()
        print("AutoTrading: AKTIF [OK]\n")

        closed_count = 0
        failed_count = 0

        for symbol in SYMBOLS:
            positions_raw = mt5.positions_get(symbol=symbol)
            if positions_raw is None or len(positions_raw) == 0:
                continue

            for p in positions_raw:
                p_dict = p._asdict()
                if int(p_dict["magic"]) != TEST_MAGIC:
                    continue

                ticket = int(p_dict["ticket"])
                volume = float(p_dict["volume"])
                pos_type = int(p_dict["type"])
                direction = LONG if pos_type == 0 else SHORT
                type_name = "BUY" if pos_type == 0 else "SELL"

                print(f"  Menutup posisi {type_name} {volume:.2f} lot "
                      f"symbol={symbol} ticket={ticket} ...")
                try:
                    result = close_position(
                        ticket=ticket,
                        symbol=symbol,
                        volume=volume,
                        position_direction=direction,
                        deviation=20,
                        magic=TEST_MAGIC,
                    )
                    if result.success:
                        print(f"    [OK] BERHASIL — tiket tutup {result.ticket}, "
                              f"harga {result.price:.3f}")
                        closed_count += 1
                    else:
                        print(f"    [GAGAL] retcode {result.retcode}: {result.retcode_name}")
                        failed_count += 1
                except Exception as exc:
                    print(f"    [ERROR] {exc}")
                    failed_count += 1

        print("\n" + "=" * 70)
        if closed_count == 0 and failed_count == 0:
            print("Tidak ada posisi test (magic 99999999) yang terbuka.")
            return 0
        print(f"Selesai: {closed_count} ditutup, {failed_count} gagal.")
        return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
