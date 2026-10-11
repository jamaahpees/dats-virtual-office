"""Proteksi Integritas Transisi Mode Sintesis & Preset Trading (ModeGuard).

Aturan Keamanan Manajemen Risiko:
Jika bot sedang berjalan aktif di MT5 dan ada posisi terbuka, pergantian mode sintesis
atau preset trading WAJIB dicegah dan ditolak sebelum 4 langkah pengamanan dilakukan:

  1. Matikan runner bot / Algo Trading di MT5 agar tidak ada eksekusi baru yang masuk secara tidak terduga.
  2. Pastikan semua posisi terbuka sudah ditutup (atau dikelola hingga selesai) agar posisi lama yang
     dibuka dengan logika mode A tidak terombang-ambing atau ditangani secara bertolak belakang oleh aturan mode B.
  3. Konfigurasi ulang mode sintesis baru yang diinginkan pada runner.
  4. Nyalakan kembali runner / Algo Trading.

Modul ini bertanggung jawab:
  - Mencatat state aktif runner (mode, style, magic, timestamp).
  - Memeriksa posisi terbuka di MT5 sebelum mengizinkan pergantian mode/preset.
  - Mencegah inkonsistensi eksekusi saat runner dijalankan ulang dengan mode berbeda sementara posisi lama masih terbuka.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5

from bot.config import SYMBOL
from bot.mt5_client import connect, load_credentials

logger = logging.getLogger("bot.mode_guard")

STATE_DIR = Path(__file__).resolve().parent.parent / "logs" / "runner_states"


class ModeSwitchSecurityError(Exception):
    """Galat ketika pergantian mode sintesis/preset ditolak demi integritas risiko."""
    pass


@dataclass(frozen=True)
class RunnerModeState:
    runner_id: str
    style: str
    mode: str
    magic: int
    symbol: str
    updated_at: str
    pid: int | None = None


def _get_state_file(runner_id: str) -> Path:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return STATE_DIR / f"{runner_id}_mode.json"


def load_runner_mode_state(runner_id: str) -> RunnerModeState | None:
    """Muat state mode runner terakhir dari disk."""
    p = _get_state_file(runner_id)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return RunnerModeState(
            runner_id=data["runner_id"],
            style=data["style"],
            mode=data["mode"],
            magic=int(data["magic"]),
            symbol=data.get("symbol", SYMBOL),
            updated_at=data["updated_at"],
            pid=data.get("pid"),
        )
    except Exception as exc:
        logger.warning(f"Gagal membaca state file {p}: {exc}")
        return None


def save_runner_mode_state(state: RunnerModeState) -> None:
    """Simpan state mode runner aktif ke disk."""
    p = _get_state_file(state.runner_id)
    payload = asdict(state)
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def get_open_positions_for_magic(magic: int, symbol: str = SYMBOL) -> list[dict[str, Any]]:
    """Ambil daftar posisi terbuka di MT5 untuk nomor magic tertentu."""
    try:
        positions_raw = mt5.positions_get(symbol=symbol)
        if positions_raw is None:
            # v0.20: None = galat IPC, BUKAN "tidak ada posisi". Menutup gap
            # keamanan ketika mode switching ditebak sementara ada posisi.
            raise RuntimeError(
                "positions_get() gagal — tidak bisa memastikan posisi terbuka "
                f"untuk {symbol}; pembukaan mode baru ditolak supaya aman"
            )
        matching = []
        for p in positions_raw:
            p_dict = p._asdict()
            if int(p_dict.get("magic", 0)) == int(magic):
                matching.append({
                    "ticket": int(p_dict["ticket"]),
                    "symbol": str(p_dict["symbol"]),
                    "type": "BUY" if p_dict["type"] == 0 else "SELL",
                    "volume": float(p_dict["volume"]),
                    "price_open": float(p_dict["price_open"]),
                    "sl": float(p_dict.get("sl", 0.0)),
                    "tp": float(p_dict.get("tp", 0.0)),
                    "profit": float(p_dict["profit"]),
                })
        return matching
    except Exception as exc:
        logger.error(f"Gagal mengambil posisi terbuka MT5 untuk magic {magic}: {exc}")
        return []


def check_mode_switch_safety(
    runner_id: str,
    new_style: str,
    new_mode: str,
    magic: int,
    symbol: str = SYMBOL,
    check_mt5: bool = True,
) -> tuple[bool, str, list[dict[str, Any]]]:
    """Periksa apakah pergantian mode/preset pada runner aman dilakukan.

    Mengembalikan:
      (is_safe, pesan_alasan, daftar_posisi_terbuka)
    """
    prev_state = load_runner_mode_state(runner_id)

    # Bila tidak ada riwayat sebelumnya, ini startup awal
    if prev_state is None:
        return True, "Startup awal: belum ada mode sebelumnya yang tercatat.", []

    # Bila style dan mode sama persis, tidak ada pergantian mode
    if prev_state.style == new_style and prev_state.mode == new_mode:
        return True, "Mode dan style identik dengan state sebelumnya.", []

    # Terdeteksi rencana pergantian mode / preset
    open_positions: list[dict[str, Any]] = []
    if check_mt5:
        try:
            open_positions = get_open_positions_for_magic(magic, symbol)
        except Exception as exc:
            # v0.20: bila pembacaan posisi GAGAL (bukan "tidak ada"), jangan
            # pernah menyimpulkan "aman": deny-by-default saat tidak yakin.
            logger.error(
                "Tidak bisa membaca posisi untuk safety mode-switch: %s — "
                "pergantian DITOLAK (fail-closed)", exc,
            )
            return (
                False,
                "Tidak bisa memverifikasi posisi terbuka di MT5 (galat IPC). "
                "Pergantian mode ditolak sampai koneksi pulih.",
                [],
            )

    if open_positions:
        pesan = (
            f"PERGANTIAN MODE DITOLAK: Runner '{runner_id}' memiliki {len(open_positions)} posisi "
            f"terbuka di MT5 (Magic {magic}) yang dibuka dengan mode lama "
            f"[{prev_state.style.upper()} - {prev_state.mode.upper()}].\n"
            f"Pergantian ke [{new_style.upper()} - {new_mode.upper()}] dicegah untuk melindungi integritas risiko.\n\n"
            f"LANGKAH PENGAMANAN WAJIB:\n"
            f"  1. Hentikan runner / matikan Algo Trading di MT5.\n"
            f"  2. Tutup seluruh {len(open_positions)} posisi terbuka hingga selesai.\n"
            f"  3. Konfigurasi ulang ke mode [{new_mode}] / preset [{new_style}].\n"
            f"  4. Nyalakan kembali runner / Algo Trading."
        )
        return False, pesan, open_positions

    return True, f"Aman: Tidak ada posisi terbuka pada magic {magic}. Pergantian mode diizinkan.", []


def validate_and_lock_runner_mode(
    runner_id: str,
    style: str,
    mode: str,
    magic: int,
    symbol: str = SYMBOL,
    pid: int | None = None,
) -> None:
    """Validasi saat runner live_runner.py baru dinyalakan.

    Jika terdeteksi perubahan mode sementara posisi lama masih terbuka,
    lemparkan ModeSwitchSecurityError dan hentikan eksekusi segera.
    Jika aman, perbarui dan kunci state mode baru.
    """
    is_safe, msg, open_pos = check_mode_switch_safety(
        runner_id=runner_id,
        new_style=style,
        new_mode=mode,
        magic=magic,
        symbol=symbol,
        check_mt5=True,
    )

    if not is_safe:
        logger.critical(msg)
        raise ModeSwitchSecurityError(msg)

    # Kunci state mode baru
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    new_state = RunnerModeState(
        runner_id=runner_id,
        style=style,
        mode=mode,
        magic=magic,
        symbol=symbol,
        updated_at=now_iso,
        pid=pid,
    )
    save_runner_mode_state(new_state)
    logger.info(f"State runner '{runner_id}' dikunci pada [{style} / {mode}] (Magic {magic}).")
