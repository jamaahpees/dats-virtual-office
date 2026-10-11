"""Koneksi ke terminal MetaTrader 5.

Paket `MetaTrader5` bukan klien REST — ia berkomunikasi lewat IPC dengan terminal
desktop yang harus SUDAH TERPASANG dan BERJALAN di mesin yang sama (Windows-only,
Python 64-bit). Modul ini tidak bisa memasang terminal itu untuk Anda; ia hanya
menyambung ke terminal yang sudah ada.

Kredensial dibaca dari .env (aturan arsitektur #8) — tidak pernah di-hardcode,
tidak pernah masuk log, tidak pernah masuk git.
"""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

try:
    import MetaTrader5 as mt5
except ImportError as exc:  # pragma: no cover — hanya tersedia di Windows
    raise ImportError(
        "Paket MetaTrader5 tidak tersedia. Pastikan berjalan di Windows dengan "
        "Python 64-bit dan `pip install MetaTrader5`."
    ) from exc

__all__ = [
    "Mt5Credentials",
    "Mt5ConnectionError",
    "load_credentials",
    "connect",
    "AccountSummary",
    "get_account_summary",
    "get_symbol_spec",
]


class Mt5ConnectionError(RuntimeError):
    """Kegagalan menyambung atau login ke terminal MT5."""


@dataclass(frozen=True)
class Mt5Credentials:
    login: int
    password: str
    server: str
    terminal_path: str | None = None

    def __repr__(self) -> str:  # jangan sampai password ikut tercetak di log/traceback
        return f"Mt5Credentials(login={self.login}, server={self.server!r}, password=***)"


def _env_default_path() -> str | None:
    """Folder `.env` terbaik: folder exe saat frozen, folder paket saat script.

    Saat frozen (PyInstaller onefile), cwd bisa di mana saja dan tidak bisa
    diandalkan. Kredensial dicari, berurutan:
      1. folder exe (disarankan CARA_PAKAI.txt: .env di folder yang sama)
      2. induk exe (root proyek bila exe dipanggil dari dist/)
      3. cwd
    Saat script, sumber kebenaran adalah akar repo (cwd normal).
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for base in [exe_dir, exe_dir.parent, Path.cwd()]:
            env = base / ".env"
            if env.exists():
                return str(env)
        return str(exe_dir / ".env")  # biarkan load_dotenv gagal dengan jelas
    return None


def load_credentials(env_path: str | None = None) -> Mt5Credentials:
    """Baca kredensial dari .env. Melempar error yang jelas bila ada yang kosong,
    daripada diam-diam mencoba login dengan None."""
    env_path = env_path or _env_default_path()
    load_dotenv(env_path)

    login_raw = os.getenv("MT5_LOGIN", "").strip()
    password = os.getenv("MT5_PASSWORD", "")
    server = os.getenv("MT5_SERVER", "").strip()
    terminal_path = os.getenv("MT5_TERMINAL_PATH", "").strip() or None

    missing = [
        name for name, val in
        [("MT5_LOGIN", login_raw), ("MT5_PASSWORD", password), ("MT5_SERVER", server)]
        if not val
    ]
    if missing:
        raise Mt5ConnectionError(
            f"Variabel .env berikut kosong atau tidak ada: {missing}. "
            f"Salin .env.example ke .env dan isi."
        )

    try:
        login = int(login_raw)
    except ValueError as exc:
        raise Mt5ConnectionError(f"MT5_LOGIN harus angka, dapat {login_raw!r}") from exc

    return Mt5Credentials(login=login, password=password, server=server, terminal_path=terminal_path)


@contextmanager
def connect(creds: Mt5Credentials) -> Iterator[None]:
    """Context manager: initialize -> login -> ... -> shutdown.

    Selalu memanggil mt5.shutdown() di akhir, bahkan bila terjadi error, supaya
    tidak meninggalkan koneksi menggantung ke terminal.
    Bila terminal sudah berjalan dan terhubung ke akun yang benar, hindari re-login
    agar MT5 tidak mereset saklar AutoTrading (fitur disable on account change).
    """
    init_kwargs = {}
    if creds.terminal_path:
        init_kwargs["path"] = creds.terminal_path

    ok = mt5.initialize(**init_kwargs)
    if ok:
        acc = mt5.account_info()
        if acc is not None and acc.login == creds.login:
            try:
                yield
            finally:
                mt5.shutdown()
            return

    kwargs = {"login": creds.login, "password": creds.password, "server": creds.server}
    if creds.terminal_path:
        kwargs["path"] = creds.terminal_path

    ok = mt5.initialize(**kwargs)
    if not ok:
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(
            f"mt5.initialize() gagal (kode {code}: {desc}). Pastikan terminal MT5 "
            f"terpasang, berjalan, dan bisa login ke server {creds.server!r}."
        )
    try:
        yield
    finally:
        mt5.shutdown()


@dataclass(frozen=True)
class AccountSummary:
    login: int
    server: str
    currency: str
    balance: float
    equity: float
    margin_level: float | None
    leverage: int
    trade_mode: int
    trade_mode_name: str  # "DEMO" | "REAL" | "CONTEST" | "UNKNOWN"

    @property
    def is_demo(self) -> bool:
        return self.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO


_TRADE_MODE_NAMES = {
    mt5.ACCOUNT_TRADE_MODE_DEMO: "DEMO",
    mt5.ACCOUNT_TRADE_MODE_REAL: "REAL",
    mt5.ACCOUNT_TRADE_MODE_CONTEST: "CONTEST",
}


def get_account_summary() -> AccountSummary:
    """Baca status akun SETELAH connect() aktif.

    Ini verifikasi OBJEKTIF demo vs real — dari trade_mode yang dilaporkan
    terminal, bukan dari menebak-nebak nama server.
    """
    info = mt5.account_info()
    if info is None:
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(f"mt5.account_info() gagal (kode {code}: {desc})")

    info_dict = info._asdict()
    return AccountSummary(
        login=info_dict["login"],
        server=info_dict["server"],
        currency=info_dict["currency"],
        balance=info_dict["balance"],
        equity=info_dict["equity"],
        margin_level=info_dict.get("margin_level") or None,
        leverage=info_dict["leverage"],
        trade_mode=info_dict["trade_mode"],
        trade_mode_name=_TRADE_MODE_NAMES.get(info_dict["trade_mode"], "UNKNOWN"),
    )


def get_symbol_spec(symbol: str):
    """Ambil spesifikasi simbol aktual dari terminal MT5.

    Menggunakan trade_tick_value_loss jika tersedia (> 0) agar perhitungan
    sizing SL akurat; fallback ke trade_tick_value.
    """
    from bot.risk import SymbolSpec

    if not mt5.symbol_select(symbol, True):
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(f"symbol_select({symbol!r}) gagal (kode {code}: {desc})")

    info = mt5.symbol_info(symbol)
    if info is None:
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(f"mt5.symbol_info({symbol!r}) gagal (kode {code}: {desc})")

    info_dict = info._asdict()
    # Prioritaskan trade_tick_value_loss untuk perhitungan risiko SL
    tick_val_loss = info_dict.get("trade_tick_value_loss", 0.0) or 0.0
    tick_val = tick_val_loss if tick_val_loss > 0 else float(info_dict.get("trade_tick_value", 0.0))

    return SymbolSpec(
        name=info_dict["name"],
        digits=int(info_dict["digits"]),
        point=float(info_dict["point"]),
        volume_min=float(info_dict["volume_min"]),
        volume_step=float(info_dict["volume_step"]),
        volume_max=float(info_dict["volume_max"]),
        trade_tick_value=float(tick_val),
        trade_tick_size=float(info_dict["trade_tick_size"]),
        trade_stops_level=int(info_dict.get("trade_stops_level", 0)),
    )
