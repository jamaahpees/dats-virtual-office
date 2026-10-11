"""Uji unit untuk bot/tv_scanner.py -- Market Scanner TradingView.

Fokus: `read_cache` TIDAK boleh mengimpor tvscreener (garansi dashboard GET tidak
pernah memperlambat) dan harus kembali ke kosong bila cache hilang/rusak.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bot import tv_scanner


def test_read_cache_bukan_file(tmp_path: Path, monkeypatch):
    """Bila cache belum ada, kembalikan kosong tanpa error."""
    monkeypatch.setattr(tv_scanner, "CACHE_PATH", tmp_path / "tak_ada.json")
    out = tv_scanner.read_cache()
    assert out["scan_at"] is None
    assert out["instruments"] == []
    assert out["error"] is None


def test_read_cache_baca_file(tmp_path: Path, monkeypatch):
    """File cache valid terbaca apa adanya (semua pair)."""
    monkeypatch.setattr(tv_scanner, "CACHE_PATH",
                        tmp_path / "tv_scanner.json")
    payload = {
        "scan_at": "2026-09-15 08:00:00 UTC",
        "source": "tvscreener",
        "instruments": [
            {"kode": "XAUUSD", "rsi": 40.5, "change": -0.3, "jenis": "Metal"},
            {"kode": "BTCUSD", "rsi": 52.6, "change": -1.6, "jenis": "Crypto"},
        ],
        "errors": [],
    }
    (tmp_path / "tv_scanner.json").write_text(json.dumps(payload), encoding="utf-8")
    out = tv_scanner.read_cache()
    assert out["scan_at"] == payload["scan_at"]
    assert [i["kode"] for i in out["instruments"]] == ["XAUUSD", "BTCUSD"]


def test_read_cache_json_rusak(tmp_path: Path, monkeypatch):
    """Cache rusak -> kembali kosong, bukan melempar."""
    monkeypatch.setattr(tv_scanner, "CACHE_PATH", tmp_path / "rusak.json")
    (tmp_path / "rusak.json").write_text("{bukan json", encoding="utf-8")
    out = tv_scanner.read_cache()
    assert out["instruments"] == []


def test_read_cache_tidak_impor_tvscreener(monkeypatch):
    """read_cache berjalan walau tvscreener sengaja di-poison (ImportError).

    Garansi dashboard: GET /api/tv-scanner membalik cache TANPA memuat
    tvscreener (yang berat) -- hanya CLI scan_tv.py / force yang mengimpornya.
    """
    import sys

    monkeypatch.setitem(sys.modules, "tvscreener", None)
    out = tv_scanner.read_cache()  # harus jalan walau tvscreener tak tersedia
    assert "instruments" in out