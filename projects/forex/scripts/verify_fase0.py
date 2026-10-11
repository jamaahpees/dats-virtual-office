"""Checklist verifikasi Fase 0 — BUKU_PUTIH.md bagian 9.

HANYA operasi baca (initialize, account_info, symbol_info, copy_ticks_from).
Tidak ada order yang dikirim — order_manager.py memang belum ada di proyek ini.

Jalankan setelah terminal MT5 terpasang, berjalan, dan .env terisi:

    .venv/Scripts/python.exe scripts/verify_fase0.py

Gagal di langkah mana pun berarti Fase 0 belum lolos — perbaiki dulu sebelum
melanjutkan ke Fase 1 (lihat kriteria go/no-go di BUKU_PUTIH.md bagian 9).
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

import numpy as np

# Konsol Windows sering memakai codepage cp1252, yang tidak bisa mencetak emoji
# maupun em dash. Tanpa ini, skrip bisa crash justru saat sedang melaporkan error.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.account_profiles import (  # noqa: E402
    active_account_type,
    profile,
    write_profile,
)
from bot.mt5_client import Mt5ConnectionError, connect, get_account_summary, load_credentials

# Diverifikasi langsung: simbol emas di Exness-MT5Trial17 berakhiran "m".
SYMBOL = "XAUUSDm"


def line(char: str = "-", n: int = 60) -> None:
    print(char * n)


def check_account() -> bool:
    summary = get_account_summary()
    print(f"Login         : {summary.login}")
    print(f"Server        : {summary.server}")
    print(f"Mata uang     : {summary.currency}")
    print(f"Balance       : {summary.balance:,.2f}")
    print(f"Equity        : {summary.equity:,.2f}")
    print(f"Leverage      : 1:{summary.leverage}")
    print(f"TRADE MODE    : {summary.trade_mode_name}  (kode mentah: {summary.trade_mode})")
    line()
    if summary.is_demo:
        print("✅ Terverifikasi OBJEKTIF dari terminal: ini akun DEMO.")
    else:
        print(
            "⚠️  PERINGATAN: terminal melaporkan trade_mode = "
            f"{summary.trade_mode_name}, BUKAN DEMO. Ini akun uang sungguhan."
        )
    return True


def check_symbol() -> dict | None:
    import MetaTrader5 as mt5

    if not mt5.symbol_select(SYMBOL, True):
        print(f"❌ Gagal memilih simbol {SYMBOL} — cek nama simbol persis di broker ini "
              f"(kadang berakhiran 'm', '.a', dsb.)")
        return None

    info = mt5.symbol_info(SYMBOL)
    if info is None:
        print(f"❌ mt5.symbol_info({SYMBOL!r}) mengembalikan None")
        return None

    d = info._asdict()
    fields = [
        "digits", "point", "volume_min", "volume_step", "volume_max",
        "trade_stops_level", "trade_freeze_level", "trade_contract_size",
        "trade_tick_value", "trade_tick_size", "swap_long", "swap_short",
        "trade_mode",
    ]
    for f in fields:
        print(f"{f:22s}: {d.get(f)}")
    print()
    print("^ Catat nilai-nilai ini ke bot/config.py — JANGAN diasumsikan sama antar broker.")
    _write_profile_from_symbol(d)
    return d


def _write_profile_from_symbol(d: dict) -> None:
    """Kalibrasi profil AKUN aktif dari spesifikasi simbol nyata.

    Sumber MT5 akun itu sendiri (bukan tebakan): nilai uang pergerakan 1,0 harga
    per 1,0 lot (`money_per_price_unit` = tick_value/tick_size) dan beban swap
    harian. Ditulis ke `reports/account_profile.json` supaya estimator/backtest/
    gate live memakai angka sebenarnya. Hanya menyentuh komponen penentu skala;
    `slippage` tak terbaca dari symbol_info -> tetap [BELUM TERKALIBRASI].
    """
    try:
        acct = active_account_type()
        p = profile(acct)
    except ValueError:
        print("⚠️  MT5_ACCOUNT_TYPE tidak dikenal — profil akun tidak diperbarui.")
        return

    tick_size = float(d.get("trade_tick_size") or 0.0)
    tick_value = float(d.get("trade_tick_value") or 0.0)
    if tick_size <= 0:
        print("⚠️  trade_tick_size <= 0 — nilai uang tidak bisa dihitung.")
        return

    price_unit = tick_value / tick_size    # ≈ 100 standard, ≈ 10 cent
    swap_long = float(d.get("swap_long") or 0.0)
    swap_short = float(d.get("swap_short") or 0.0)
    swap_day = (swap_long + swap_short) / 2.0

    write_profile(acct, {
        "price_unit_value_per_lot": price_unit,
        "swap_per_lot_day": swap_day,
    })
    print()
    print(f"✅ Profil akun '{acct}' dikalibrasi:")
    print(f"   price_unit_value_per_lot = {price_unit:g}   (tick_value/tick_size)")
    print(f"   swap_per_lot_day         = {swap_day:g}     (rata-rata long/short)")
    print("   slippage_price_units     = tetap [BELUM TERKALIBRASI] (tak terbaca MT5)")


def check_spread(days_back: int = 3, max_ticks: int = 50_000) -> None:
    import MetaTrader5 as mt5

    since = datetime.now(timezone.utc) - timedelta(days=days_back)
    ticks = mt5.copy_ticks_from(SYMBOL, since, max_ticks, mt5.COPY_TICKS_ALL)

    if ticks is None or len(ticks) == 0:
        print(f"❌ Tidak ada data tick {SYMBOL} {days_back} hari terakhir. "
              f"Cek riwayat tick broker atau perbesar days_back.")
        return

    bid = ticks["bid"].astype(float)
    ask = ticks["ask"].astype(float)
    valid = (bid > 0) & (ask > 0) & (ask >= bid)
    spread = (ask - bid)[valid]

    if len(spread) == 0:
        print("❌ Semua tick tidak valid (bid/ask nol atau terbalik)")
        return

    print(f"Jumlah tick valid : {len(spread):,} (dari {len(ticks):,}, {days_back} hari terakhir)")
    for p in (50, 75, 90, 95, 99, 100):
        print(f"  persentil {p:>3d}      : {np.percentile(spread, p):.5f}")
    print(f"  rata-rata         : {spread.mean():.5f}")
    print()
    print("^ Pakai persentil ke-95 sebagai titik awal execution.max_spread_points "
          "di bot/config.py (BELUM_DIVERIFIKASI -> isi nilai ini).")


def main() -> int:
    print("=" * 60)
    print("VERIFIKASI FASE 0 — BUKU_PUTIH.md")
    print("=" * 60)

    try:
        creds = load_credentials()
    except Mt5ConnectionError as exc:
        print(f"❌ {exc}")
        return 1

    try:
        with connect(creds):
            print("\n[1/3] Status akun")
            line()
            check_account()

            print(f"\n[2/3] Spesifikasi simbol {SYMBOL}")
            line()
            check_symbol()

            print(f"\n[3/3] Distribusi spread {SYMBOL} (tick historis)")
            line()
            check_spread()

    except Mt5ConnectionError as exc:
        print(f"❌ {exc}")
        return 1

    print("\n" + "=" * 60)
    print("Selesai. Bandingkan hasil di atas dengan kriteria go/no-go Fase 0 "
          "di BUKU_PUTIH.md sebelum melanjutkan ke Fase 1.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
