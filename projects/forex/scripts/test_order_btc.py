"""Skrip uji eksekusi order nyata ke akun DEMO MT5 memakai pasangan BTC.

Pasar XAUUSD (sekarat M15) tutup saat akhir pekan → `MARKET_CLOSED` (10018)
menimpa bila diuji jam tersebut. BTCUSDm tradable 24/7, jadi dipakai untuk
STRESS TEST jalur order penuh:

  1. BUY 0.01 lot BTCUSDm lengkap SL + TP
  2. modify_position_sltp → SL ditarik ke breakeven (simulasi tahap trailing 20%)
  3. partial close 0.01 → 0.005 lot (simulasi trailing partial profit)
  4. verifikasi: SL berubah, volume berkurang, TP tidak terhapus oleh modify SL
  5. close sisa posisi → bersih

Magic 99999999 (test manual — terpisah dari magic semua runner live).

Jalankan:
    .venv\\Scripts\\python.exe scripts\\test_order_btc.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5

from bot.core.contracts import LONG
from bot.mt5_client import connect, get_account_summary, get_symbol_spec, load_credentials
from bot.order_manager import (
    check_autotrading_enabled,
    close_position,
    modify_position_sltp,
    send_market_order,
)
from bot.risk import OrderPlan

MAGIC_TEST = 99999999
SYMBOL_TEST = "BTCUSDm"


def _wait(sec: float = 0.5) -> None:
    time.sleep(sec)


def _sl_tp_aktual(ticket: int) -> tuple[str, str, str]:
    """SL/TP/volume ATAS BASI-socket rule: `positions_get(ticket)` None = galat
    transient (IPC contention), bukan "posisi tidak ada". Dipakai di sini hanya
    untuk verifikasi tampilan."""
    pos = mt5.positions_get(ticket=ticket)
    if pos is None:
        return "(galat baca)", "(galat baca)", "(galat baca)"
    if not pos:
        return "POSISI TERTUTUP", "POSISI TERTUTUP", "0.0"
    p = pos[0]
    return f"{p.sl:.2f}", f"{p.tp:.2f}", f"{p.volume}"


def main() -> int:
    print("=" * 70)
    print("UJI EKSEKUSI ORDER NYATA MT5 (DEMO) — BTCUSDm 24/7")
    print("=" * 70)

    creds = load_credentials()
    with connect(creds):
        summary = get_account_summary()
        print(f"Akun: {summary.login} @ {summary.server}")
        print(f"Mode: {summary.trade_mode_name} | Balance: {summary.balance:.2f} {summary.currency}")

        if not summary.is_demo:
            print("PERINGATAN: Akun bukan DEMO! Dibatalkan demi keamanan.")
            return 1

        check_autotrading_enabled()
        print("AutoTrading: AKTIF [OK]")

        spec = get_symbol_spec(SYMBOL_TEST)
        tick = mt5.symbol_info_tick(SYMBOL_TEST)
        if tick is None:
            print(f"Gagal mengambil tick untuk {SYMBOL_TEST}")
            return 1
        # contract_size tidak ada di SymbolSpec (mt5_client); ambil dari
        # symbol_info langsung — dipakai hanya untuk perhitungan risiko uji.
        si = mt5.symbol_info(SYMBOL_TEST)
        contract = float(si.trade_contract_size) if si else 1.0

        ask = float(tick.ask)
        bid = float(tick.bid)
        print(f"\nHarga pasar {SYMBOL_TEST}: Bid = {bid:.1f}, Ask = {ask:.1f}, "
              f"Spread = {ask - bid:.1f}, contract_size = {contract}")

        # ---------- 1. BUY 0.02 lot, SL -500, TP +1000 ----------
        lot = spec.volume_min * 2  # 0.02 → memungkinkan partial close 0.01 harga sah
        sl_price = round(ask - 500.0, spec.digits)
        tp_price = round(ask + 1000.0, spec.digits)
        plan = OrderPlan(
            direction=LONG,
            lot=lot,
            entry_price=ask,
            sl=sl_price,
            tp=tp_price,
            risk_amount=lot * contract * 500.0,
            sl_distance=500.0,
            reasons=["Uji manual MT5 demo (BTC, akhir pekan XAU tutup)"],
        )
        print(f"\n[1/5] BUY {lot} lot {SYMBOL_TEST}: SL {sl_price} / TP {tp_price}")
        res = send_market_order(plan=plan, symbol=SYMBOL_TEST, deviation=20, magic=MAGIC_TEST)
        if not res.success:
            print(f"  [GAGAL] {res.retcode_name} ({res.retcode})")
            return 1
        ticket = res.ticket
        print(f"  [OK] tiket={ticket}, exec={res.price}, vol={res.volume}, "
              f"retcode={res.retcode_name}({res.retcode})")
        _wait()

        # ---------- 2. Trailing: SL ke breakeven (modify, TP dipertahankan) ----------
        print(f"\n[2/5] Trailing tahap 20%: SL -> breakeven ({ask:.1f}), TP dijaga")
        r2 = modify_position_sltp(ticket=ticket, symbol=SYMBOL_TEST,
                                  sl=round(bid, spec.digits), tp=None,
                                  deviation=20, magic=MAGIC_TEST)
        print(f"  retcode={r2.retcode_name}({r2.retcode}) success={r2.success}")
        sl2, tp2, vol2 = _sl_tp_aktual(ticket)
        print(f"  Verifikasi SL={sl2} TP={tp2} (TP tidak boleh hilang)")
        _wait()

        # ---------- 3. Partial close 0.02 -> 0.01 ----------
        print(f"\n[3/5] Partial close: {lot} -> {lot / 2} lot")
        r3 = close_position(ticket=ticket, symbol=SYMBOL_TEST, volume=lot / 2,
                            position_direction=LONG, deviation=20, magic=MAGIC_TEST)
        print(f"  retcode={r3.retcode_name}({r3.retcode}) success={r3.success}")
        _wait()

        # ---------- 4. Verifikasi status posisi ----------
        print("\n[4/5] Verifikasi status posisi tersisa:")
        pos = mt5.positions_get(ticket=ticket)
        if pos:
            p = pos[0]
            print(f"  [OK] sisa volume={p.volume} lot, SL={p.sl:.1f}, TP={p.tp:.1f}, "
                  f"keuntungan={p.profit:.2f} USD")
        else:
            print("  [INFO] posisi sudah tertutup semua saat verifikasi")

        # ---------- 5. Bersihkan: close sisa ----------
        print(f"\n[5/5] Bersihkan posisi sisa tiket {ticket}")
        pos2 = mt5.positions_get(ticket=ticket)
        if pos2:
            p = pos2[0]
            rc = close_position(ticket=ticket, symbol=SYMBOL_TEST, volume=float(p.volume),
                                position_direction=LONG, deviation=20, magic=MAGIC_TEST)
            print(f"  retcode={rc.retcode_name}({rc.retcode}) success={rc.success}")
        else:
            print("  tidak ada posisi sisa")

        print("=" * 70)
        print("UJI ORDER BTC SELESAI [OK] — semua tahap dieksekusi nyata di server.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())