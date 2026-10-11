"""Nyalakan/matikan AutoTrading di terminal MT5 tanpa klik manual.

Kenapa lewat keystroke dan bukan API. Paket Python `MetaTrader5` sengaja TIDAK
menyediakan cara mengubah `terminal_info().trade_allowed` -- itu saklar keamanan
yang menurut desain MetaQuotes hanya boleh digerakkan manusia di depan terminal.
Jadi satu-satunya jalan otomatis adalah meniru penekanan tombolnya (Ctrl+E, sama
persis dengan tombol "Algo Trading" di toolbar).

Konsekuensinya skrip ini harus ekstra hati-hati, dan itu tercermin di tiga
aturan yang dipegang di bawah:

1. **Tidak pernah mengetuk membabi buta.** Keystroke hanya dikirim setelah
   dipastikan jendela MT5 benar-benar yang sedang fokus. Kalau perebutan fokus
   gagal, skrip berhenti -- lebih baik tidak melakukan apa-apa daripada
   mengirim Ctrl+E ke aplikasi lain yang kebetulan sedang aktif.
2. **Idempoten.** Kalau keadaannya sudah sesuai target, tidak ada tombol ditekan
   sama sekali. Ctrl+E itu toggle: menekannya "untuk memastikan" justru mematikan
   yang sudah menyala.
3. **Diverifikasi dari sumber independen.** Hasilnya dibaca ulang lewat IPC
   (`terminal_info().trade_allowed`), bukan diasumsikan dari fakta keystroke
   terkirim. Kalau tidak berubah, skrip melapor gagal, bukan melapor sukses.

Skrip ini TIDAK mengirim order dan tidak menyentuh logika trading (aturan
arsitektur #3: semua order lewat bot/risk.py).

    .venv\\Scripts\\python.exe scripts\\setup_terminal.py         # nyalakan
    .venv\\Scripts\\python.exe scripts\\setup_terminal.py --off   # matikan
    .venv\\Scripts\\python.exe scripts\\setup_terminal.py --status # hanya lihat
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wintypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import MetaTrader5 as mt5  # noqa: E402

from bot.mt5_client import Mt5ConnectionError, connect, load_credentials  # noqa: E402

# Kelas jendela utama terminal MT5. Dipakai daripada judul jendela karena judul
# berisi nomor akun & nama broker yang berubah-ubah, sedangkan kelas ini tetap.
MT5_WINDOW_CLASS = "MetaQuotes::MetaTrader::5.00"

SW_RESTORE = 9
VK_CONTROL = 0x11
VK_E = 0x45
KEYEVENTF_KEYUP = 0x0002

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class TerminalWindowError(RuntimeError):
    """Jendela terminal tidak ditemukan atau tidak bisa difokuskan."""


def find_terminal_window() -> int:
    hwnd = user32.FindWindowW(MT5_WINDOW_CLASS, None)
    if not hwnd:
        raise TerminalWindowError(
            "Jendela MetaTrader 5 tidak ditemukan. Terminal harus BERJALAN dan "
            "tidak sedang di tray. Buka terminalnya lalu ulangi."
        )
    return hwnd


def focus_window(hwnd: int) -> bool:
    """Bawa jendela ke depan. Mengembalikan True hanya bila benar-benar fokus.

    Windows melarang proses sembarangan merebut foreground; trik yang dipakai
    adalah menempelkan input thread kita ke thread jendela yang sedang di depan
    supaya SetForegroundWindow diizinkan.
    """
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)

    if user32.GetForegroundWindow() == hwnd:
        return True

    foreground = user32.GetForegroundWindow()
    tid_foreground = user32.GetWindowThreadProcessId(foreground, None)
    tid_self = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(tid_self, tid_foreground, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        user32.AttachThreadInput(tid_self, tid_foreground, False)

    time.sleep(0.3)
    return user32.GetForegroundWindow() == hwnd


def press_ctrl_e() -> None:
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_E, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(VK_E, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def read_trade_allowed() -> bool:
    """Baca saklar dari terminal lewat IPC -- sumber kebenaran, bukan tebakan."""
    creds = load_credentials()
    with connect(creds):
        info = mt5.terminal_info()
        if info is None:
            raise Mt5ConnectionError("terminal_info() mengembalikan None.")
        return bool(info.trade_allowed)


def set_trade_allowed(target: bool) -> int:
    sekarang = read_trade_allowed()
    label = "AKTIF" if target else "MATI"

    if sekarang == target:
        print(f"AutoTrading sudah {label}. Tidak ada tombol ditekan.")
        return 0

    hwnd = find_terminal_window()
    if not focus_window(hwnd):
        print(
            "GAGAL: jendela MT5 tidak bisa dibawa ke depan, jadi Ctrl+E TIDAK dikirim.\n"
            "       Mengirimnya sekarang berisiko masuk ke aplikasi lain yang sedang aktif.\n"
            "       Klik jendela MT5 sekali, lalu jalankan skrip ini lagi."
        )
        return 1

    print(f"Jendela MT5 fokus. Mengirim Ctrl+E untuk mengubah {sekarang} -> {target}...")
    press_ctrl_e()
    time.sleep(1.2)

    sesudah = read_trade_allowed()
    if sesudah == target:
        print(f"Terverifikasi lewat IPC: trade_allowed = {sesudah} (AutoTrading {label}).")
        return 0

    print(
        f"GAGAL: trade_allowed masih {sesudah} setelah Ctrl+E terkirim.\n"
        "       Terminal mungkin menolak pintasan ini (fokus di sub-jendela, atau\n"
        "       dibatasi kebijakan). Aktifkan manual: tombol 'Algo Trading' di toolbar,\n"
        "       lalu Tools > Options > Expert Advisors."
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grup = parser.add_mutually_exclusive_group()
    grup.add_argument("--off", action="store_true", help="matikan AutoTrading")
    grup.add_argument("--status", action="store_true", help="hanya laporkan, jangan ubah")
    args = parser.parse_args()

    try:
        if args.status:
            aktif = read_trade_allowed()
            print(f"trade_allowed = {aktif} (AutoTrading {'AKTIF' if aktif else 'MATI'})")
            return 0
        return set_trade_allowed(target=not args.off)
    except (Mt5ConnectionError, TerminalWindowError) as exc:
        print(f"GAGAL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
