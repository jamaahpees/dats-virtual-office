"""Uji bot.execution_log -- jejak eksekusi per-peristiwa.

Kontrak: (1) trace() menulis baris ke logs/execution-<today>.log dan FLUSH
segera (dashboard baca live); (2) trace() TIDAK PERNAH melempar -- galat
logging tidak boleh menimpa hasil order_send asli; (3) modul murni -- impor
tidak menyentuh MetaTrader5, jadi aman di suite tanpa koneksi.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytest

import bot.execution_log as el


def _reset_logger():
    """Bersihkan state logger global antar-tes -- LOG_DIR di-patch ke tmp."""
    el._logger = None


@pytest.fixture(autouse=True)
def _fresh_logger():
    _reset_logger()
    yield
    _reset_logger()


def test_trace_writes_and_flushes_line(tmp_path, monkeypatch):
    monkeypatch.setattr(el, "LOG_DIR", tmp_path)
    el.trace("open", symbol="XAUUSDm", magic=1, lot=0.01, entry=2000.0,
             sl=1990.0, tp=2020.0)
    # Logger dibuat malas saat pertama dipanggil; file harus sudah ada + isi.
    files = list(tmp_path.glob("execution-*.log"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    assert "open symbol=XAUUSDm magic=1 lot=0.01 entry=2000 sl=1990 tp=2020" in content


def test_trace_skips_none_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(el, "LOG_DIR", tmp_path)
    el.trace("modify", ticket=1, symbol="XAUUSDm", sl=None, tp=None, magic=2)
    files = list(tmp_path.glob("execution-*.log"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    assert "modify ticket=1 symbol=XAUUSDm magic=2" in content
    assert "sl=None" not in content  # None tidak pernah ditulis


def test_trace_logger_created_once_per_process(tmp_path, monkeypatch):
    monkeypatch.setattr(el, "LOG_DIR", tmp_path)
    el.trace("open", symbol="XAUUSDm")
    first = el._get_logger()
    el.trace("close", ticket=9)
    second = el._get_logger()
    assert first is second is el._logger


def test_trace_file_hander_failure_is_noop(tmp_path, monkeypatch):
    """Bila pembuatan file/handler gagal (disk penuh, perms), trace() TIDAK
    boleh melempar -- order asli tidak boleh mati karena audit gagal."""
    monkeypatch.setattr(el, "LOG_DIR", tmp_path / "tidak" / "ada" / "dir_berlantai")
    el.trace("open", symbol="XAUUSDm")  # mkdir fail? dir dibuat otomatis, jadi kita buat gagal beda jalur
    # jalur handler rusak: FileHandler dilempar
    class _Broken:
        def __init__(self, *a, **k):
            raise OSError("disk penuh")

    monkeypatch.setattr(logging, "FileHandler", _Broken)
    el._logger = None  # paksa init ulang dengan handler rusak
    el.trace("close", ticket=9)  # tidak boleh raise


def test_module_import_is_pure_without_mt5():
    """Impor bot.execution_log tidak menyentuh MetaTrader5 (murni) -- suite
    penuh yang memakai frozen/monkeypatch tetap aman. mt5 mungkin sudah ter-impor
    oleh modul lain, tetapi namespace modul ini tidak boleh memuatnya."""
    import MetaTrader5 as mt5

    module_frame = el.__dict__
    assert id(mt5) not in {id(v) for v in module_frame.values()}