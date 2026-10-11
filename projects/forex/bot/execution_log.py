"""Log eksekusi order ke MT5 -- jejak peristiwa yang TIDAK tercatat di jurnal.

``bot/journal.py`` menyimpan keputusan/trade ke SQLite ; ``logs/live_<runner>.log``
berisi narasi runner. Yang belum ada: satu baris terpusat PER PERISTIWA eksekusi
(langsung dari proses yang memanggil ``mt5.order_send``), yang menunjukkan request
yang benar-benar dikirim, retcode yang dikembalikan broker, retry yang terjadi, dan
hasil akhirnya. Ini jawaban atas "bagaimana bot eksekusi posisi & bagaimana log-nya
terpantau": log eksekusi = jejak mentah order, jurnal = riwayat posisi.

Modul ini MURNI (tidak mengimpor MetaTrader5) dan TIDAK menyentuh order/SL/TP/mode.
Trace dipanggil dari ``bot.order_manager`` pada tiap titik yang memanggil
``mt5.order_send``. Semua rutinnya no-op yg aman: galat logging tidak pernah boleh
menimpa hasil eksekusi asli atau mengubah perilaku trading.

Pola konsisten file harian ``logs/execution-<YYYY-MM-DD>.log``; setiap baris
di-flush segera supaya dashboard dapat membaca live tanpa menunggu buffer.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
_DEFER_KEY = "bot.execution_log"  # logger name tunggal (bukan per-modul)
_logger: logging.Logger | None = None


def _get_logger() -> logging.Logger | None:
    """Logger file tunggal; dibuat malas (lazy) supaya impor modul ringan.

    Bukan thread-safe untuk inisialisasi, tapi pemanggilan praktisnya dari
    runner yang berbeda proses, jadi race per-proses tidak terjadi; bila pernah,
    yang terburuk handler ganda di proses itu -- tidak memengaruhi eksekusi.
    """
    global _logger
    if _logger is not None:
        return _logger
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        path = LOG_DIR / f"execution-{today}.log"

        lg = logging.getLogger(_DEFER_KEY)
        lg.setLevel(logging.INFO)
        lg.handlers.clear()  # cegah handler dobel bila dipanggil ulang di proses

        fmt = logging.Formatter(
            "%(asctime)s %(levelname)-7s %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z"
        )
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(fmt)
        lg.addHandler(fh)
        lg.propagate = False  # jangan bocor ke logger root/Console

        _logger = lg
        return lg
    except Exception:
        # Galat logging TIDAK boleh merusak jalur order. No-op.
        return None


def _write(level: int, msg: str) -> None:
    try:
        lg = _get_logger()
        if lg is None:
            return
        lg.log(level, msg)
        for h in lg.handlers:
            try:
                h.flush()
            except Exception:
                pass
    except Exception:
        pass


def trace(kind: str, **fields: Any) -> None:
    """Tulis satu baris peristiwa eksekusi, field dipadatkan jadi key=val.

    ``kind`` adalah aksi tingkat tinggi (open/close/modify). ``fields`` sekena:
    key, val. Nilai None di-skip. Bidang sensitif (password) tidak pernah
    dimasukkan oleh pemanggil.
    """
    parts = [kind]
    for k, v in fields.items():
        if v is None:
            continue
        if isinstance(v, float):
            v = f"{v:g}"
        parts.append(f"{k}={v}")
    # Level INFO untuk seluruh peristiwa (sukses, retry, gagal) supaya dashboard
    # membaca semua baris dengan satu pemindaian; pembeda status ada di `kind`
    # (_done / _retry / _fail), bukan level logging.
    _write(logging.INFO, " ".join(parts))