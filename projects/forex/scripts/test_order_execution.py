"""Skrip uji eksekusi 1 order pasar nyata ke akun DEMO MT5.

Menguji pengiriman 1 order BUY 0.01 lot XAUUSDm lengkap dengan SL & TP
langsung ke server broker untuk membuktikan konektivitas dan eksekusi MT5.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\test_order_execution.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5

from bot.config import SYMBOL
from bot.core.contracts import LONG
from bot.mt5_client import connect, get_account_summary, get_symbol_spec, load_credentials
from bot.order_manager import send_market_order, check_autotrading_enabled
from bot.risk import OrderPlan

# Simbol cadangan bila pasar XAUUSD tutup (akhir pekan -> MARKET_CLOSED 10018).
# BTCUSDm tradable 24/7, dipakai HANYA untuk uji jalur order (HANYA TEST).
FALLBACK_SYMBOL = "BTCUSDm"


# ── Konfigurasi simol uji: (simbol, jarak SL, jarak TP) ─────────────────────
# Harga XAU ~$4.300, BTC ~$100.000 — jarak absolute yang sama tidak sah di
# kedua pasangan (stops_level broker). Setiap pasangan membawa jarak SL/TP-nya
# sendiri dengan Risk:Reward 1:1.5.
TEST_CANDIDATES = (
    (SYMBOL, 5.0, 7.5),              # XAUUSDm: SL -5, TP +7.5
    (FALLBACK_SYMBOL, 500.0, 1000.0),  # BTCUSDm: SL -500, TP +1000
)


def _try_send(symbol: str, sl_dist: float, tp_dist: float, ask: float,
              bid: float, lot: float,
              spec) -> tuple[bool, str]:
    """Kirim 1 order uji pada simbol yang diberikan.

    Kembalikan (success, ringkasan). Semua kegagalan (MARKET_CLOSED, DITOLAK)
    → False supaya pemanggil bisa memutuskan lanjut/berhenti dengan exit 1."""
    sl_price = round(ask - sl_dist, spec.digits)
    tp_price = round(ask + tp_dist, spec.digits)
    plan = OrderPlan(
        direction=LONG,
        lot=lot,
        entry_price=ask,
        sl=sl_price,
        tp=tp_price,
        risk_amount=lot * 100 * sl_dist,
        sl_distance=sl_dist,
        reasons=["Uji coba manual MT5 demo"],
    )
    print(f"\nRencana Order ({symbol}):")
    print(f"  Tipe       : BUY (LONG)")
    print(f"  Volume     : {lot:.2f} lot")
    print(f"  Entry Price: {ask:.3f}")
    print(f"  Stop Loss  : {sl_price:.3f} (-{sl_dist:g} USD)")
    print(f"  Take Profit: {tp_price:.3f} (+{tp_dist:g} USD)")
    print(f"  Magic      : 99999999 (Test Manual)")

    print("\nMengirim order ke MT5 terminal...")
    result = send_market_order(plan=plan, symbol=symbol, deviation=20, magic=99999999)
    if result.success:
        print("=" * 70)
        print("EKSEKUSI BERHASIL [OK]!")
        print(f"  Ticket ID      : {result.ticket}")
        print(f"  Harga Eksekusi : {result.price}")
        print(f"  Volume Terisi  : {result.volume}")
        print(f"  Retcode        : {result.retcode_name} ({result.retcode})")
        print("=" * 70)
        return True, f"{symbol}: tiket {result.ticket} {result.retcode_name}"
    if result.retcode == 10018:  # MARKET_CLOSED — beralih
        return False, f"{symbol}: MARKET_CLOSED"
    return False, f"{symbol}: DITOLAK {result.retcode_name} ({result.retcode})"


def main() -> int:
    print("=" * 70)
    print("UJI COBA PENGIRIMAN 1 ORDER TEST KE MT5 (DEMO)")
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

        # Coba setiap simbol uji; bila XAUUSD sedang tutup (MARKET_CLOSED saat
        # kirim), lanjutkan ke BTCUSDm yang tradable 24/7 (HANYA untuk test).
        for symbol, sl_dist, tp_dist in TEST_CANDIDATES:
            spec = get_symbol_spec(symbol)
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                print(f"\n{symbol}: tidak ada tick (mungkin pasar tutup) -- coba berikutnya")
                continue
            ask = float(tick.ask)
            bid = float(tick.bid)
            spread = ask - bid
            print(f"\nHarga pasar {symbol}: Bid = {bid:.3f}, Ask = {ask:.3f}, Spread = {spread:.3f}")
            lot = spec.volume_min  # volume minimum, mis. 0.01 lot

            ok, msg = _try_send(symbol, sl_dist, tp_dist, ask, bid, lot, spec)
            if ok:
                if symbol == FALLBACK_SYMBOL:
                    print("  (cadangan BTC dipakai -- HANYA TEST, pasar XAUUSD tutup)")
                print("\nSilakan cek tab 'Trade' / chart di MetaTrader 5.")
                print("Posisi terbuka bersama garis SL dan TP sudah aktif.")
                return 0
            elif "MARKET_CLOSED" in msg:
                print(f"  >> {msg} -- beralih ke simbol cadangan {FALLBACK_SYMBOL}")
                continue
            else:
                print(f"  [GAGAL] {msg}")
                return 1

        print(f"[GAGAL] Semua simbol uji ditolak (termasuk fallback {FALLBACK_SYMBOL}).")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())