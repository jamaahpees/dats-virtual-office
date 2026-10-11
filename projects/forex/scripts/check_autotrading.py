"""Cek kesiapan terminal MT5 untuk mengirim order — HANYA BACA, tidak ada order.

Dipakai sebagai pemandu langkah manual: jalankan, ikuti instruksi yang gagal,
lalu jalankan lagi sampai semua baris hijau. Tidak ada satu pun pemanggilan
`order_send()` di sini (aturan arsitektur #3: semua order lewat bot/risk.py).

    .venv\\Scripts\\python.exe scripts\\check_autotrading.py
"""

from __future__ import annotations

import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import MetaTrader5 as mt5  # noqa: E402

from bot.account_profiles import price_unit_value as profile_price_unit  # noqa: E402
from bot.config import CONFIG, SYMBOL  # noqa: E402
from bot.mt5_client import (  # noqa: E402
    Mt5ConnectionError,
    connect,
    get_account_summary,
    load_credentials,
)

OK = "  OK  "
GAGAL = " GAGAL"
CATATAN = " CATAT"


def baris(status: str, judul: str, detail: str = "") -> None:
    print(f"[{status}] {judul}")
    if detail:
        for line in detail.strip().splitlines():
            print(f"         {line}")


def ekuitas_minimum(atr_perkiraan: float) -> float:
    """Ekuitas terkecil yang masih menghasilkan lot >= volume_min.

    lot = (equity * risk_pct) / (sl_atr_mult * ATR * nilai_uang_per_satuan).
    Dibalik pada lot = volume_min. Nilai uang per satuan: baca profil akun
    dulu (default 100 untuk XAUUSDm standard); saat live terhubung, spesifikasi
    simbol nyata dari MT5 menang (money_per_price_unit mengikuti akun keluar).
    Angkanya dihitung, bukan ditebak, supaya ikut berubah kalau parameter
    risiko diubah.
    """
    price_unit = profile_price_unit(symbol=SYMBOL, default=100.0)
    volume_min = 0.01
    if mt5.terminal_info() is not None:
        info = mt5.symbol_info(SYMBOL)
        if info is not None:
            # money_per_price_unit mengikuti akun yang terhubung (cent: ~10x
            # lebih kecil dari standard) -- sumber final, menggantikan profil.
            price_unit = (info.trade_tick_value / info.trade_tick_size
                          if info.trade_tick_size > 0 else price_unit)
            volume_min = info.volume_min
    sl_dist = CONFIG.risk.sl_atr_mult * atr_perkiraan
    risiko_dibutuhkan = volume_min * sl_dist * price_unit
    return risiko_dibutuhkan / (CONFIG.risk.risk_per_trade_pct / 100.0)


def main() -> int:
    try:
        creds = load_credentials()
    except Mt5ConnectionError as exc:
        baris(GAGAL, "Kredensial .env", str(exc))
        return 1

    try:
        ctx = connect(creds)
        ctx.__enter__()
    except Mt5ConnectionError as exc:
        baris(GAGAL, "Koneksi terminal", str(exc))
        return 1

    try:
        gagal = 0
        term = mt5.terminal_info()
        if term is None:
            baris(GAGAL, "terminal_info()", "Terminal tidak merespons.")
            return 1
        t = term._asdict()

        baris(OK, f"Terhubung ke terminal build {t['build']}", t["path"])

        # 1. Tombol AutoTrading -- penghalang utama.
        if t["trade_allowed"]:
            baris(OK, "AutoTrading aktif (terminal_info().trade_allowed = True)")
        else:
            gagal += 1
            baris(
                GAGAL,
                "AutoTrading MATI — semua order akan ditolak order_manager.py",
                "1. Klik tombol 'Algo Trading' di toolbar MT5 sampai ikonnya hijau.\n"
                "2. Tools > Options > Expert Advisors > centang 'Allow algorithmic trading'.\n"
                "3. Jalankan skrip ini lagi.",
            )

        # 2. API trading tidak diblokir dari sisi lain.
        if t.get("tradeapi_disabled"):
            gagal += 1
            baris(
                GAGAL,
                "Trade API dinonaktifkan terminal",
                "Terminal memblokir permintaan trading dari program luar. "
                "Periksa kembali Tools > Options > Expert Advisors.",
            )
        else:
            baris(OK, "Trade API tidak diblokir")

        # 3. Akun: demo objektif, bukan tebakan dari nama server.
        acc = get_account_summary()
        if acc.is_demo:
            baris(OK, f"Akun {acc.login} @ {acc.server} objektif DEMO (trade_mode=0)")
        else:
            gagal += 1
            baris(
                GAGAL,
                f"Akun {acc.login} bermode {acc.trade_mode_name}, BUKAN demo",
                "Fase 6 mensyaratkan demo. Jangan lanjut dengan akun ini.",
            )

        # 4. Ekuitas: cukup untuk menghasilkan lot di atas volume_min?
        atr_rendah, atr_tinggi = 5.0, 12.0
        min_rendah = ekuitas_minimum(atr_rendah)
        min_tinggi = ekuitas_minimum(atr_tinggi)
        if acc.equity >= min_tinggi:
            baris(OK, f"Ekuitas {acc.equity:,.2f} {acc.currency} cukup untuk sizing")
        else:
            gagal += 1
            baris(
                GAGAL if acc.equity < min_rendah else CATATAN,
                f"Ekuitas {acc.equity:,.2f} {acc.currency} terlalu kecil untuk sizing",
                f"risk_per_trade={CONFIG.risk.risk_per_trade_pct}% dan "
                f"sl_atr_mult={CONFIG.risk.sl_atr_mult} menuntut ekuitas minimal "
                f"{min_rendah:,.0f}-{min_tinggi:,.0f} {acc.currency} (ATR M15 emas "
                f"{atr_rendah:.0f}-{atr_tinggi:.0f}) agar lot >= volume_min.\n"
                f"Di bawah itu raw_lot < volume_min dan risk.py menolak SETIAP order — "
                f"bot tampak 'jalan tapi tidak pernah trade'.\n"
                f"Top up dana virtual di Personal Area broker, targetkan 10.000.",
            )

        # 5. Simbol tersedia & bisa dipilih.
        info = mt5.symbol_info(SYMBOL)
        if info is None:
            gagal += 1
            baris(GAGAL, f"Simbol {SYMBOL} tidak ada di broker ini")
        elif not info.visible and not mt5.symbol_select(SYMBOL, True):
            gagal += 1
            baris(GAGAL, f"Simbol {SYMBOL} gagal dipilih ke Market Watch")
        else:
            baris(OK, f"Simbol {SYMBOL} tersedia (digits={info.digits}, "
                      f"volume_min={info.volume_min})")

        # 6. Parameter yang masih mengunci live -- bukan urusan terminal, tapi
        #    tetap ditampilkan supaya gambarnya utuh.
        pending = CONFIG.unverified()
        if pending:
            baris(
                CATATAN,
                f"{len(pending)} parameter belum terkalibrasi — live tetap terkunci",
                "\n".join(f"- {p}" for p in pending),
            )
        else:
            baris(OK, "CONFIG.unverified() kosong")

        print()
        if gagal:
            print(f"{gagal} hal masih menghalangi pengiriman order.")
        else:
            print("Terminal siap. Penghalang yang tersisa hanya kalibrasi parameter di atas.")
        return 1 if gagal else 0
    finally:
        ctx.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(main())
