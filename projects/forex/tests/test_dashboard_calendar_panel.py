"""Unit test panel kalender dashboard (feed + history + countdown).

Memverifikasi:
  - `read_calendar_upcoming()` memakai `calendar_agent.csv` bila ada (feed)
  - `read_calendar_upcoming()` fallback ke `calendar_investing.csv` bila feed absen
  - `read_calendar_upcoming()` menghitung countdown dari waktu rilis ke sekarang
  - `read_calendar_upcoming()` mengembalikan `sumber`, `now`, `sync`
  - Kolom `_countdown` terisi untuk event mendatang
  - `read_calendar_upcoming()` return None bila tidak ada file
"""

from __future__ import annotations

import csv
import importlib
from datetime import datetime, timezone
from pathlib import Path

from dashboard.status_app import (
    _countdown_str,
    _count_csv_rows,
    _read_news_sync_status,
)


def _write_csv(path, rows: list[dict]):
    """Tulis baris CSV dengan kolom yang dibutuhkan read_calendar_upcoming."""
    if not rows:
        path.write_text("released_at\n", encoding="latin-1")
        return
    cols = list(rows[0].keys())
    with path.open("w", encoding="latin-1", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _future_event(released_at: str = "2099-01-15T12:00:00", impact: str = "high") -> dict:
    """Baris event mendatang untuk pengujian."""
    return {
        "released_at": released_at,
        "event_id": "ff_test",
        "event_name": "Non-Farm Payrolls",
        "currency": "USD",
        "impact": impact,
        "actual": "",
        "forecast": "180K",
        "previous": "175K",
    }


def _call_read_calendar(tmp_path: Path):
    """Panggil read_calendar_upcoming dengan ROOT dipatch ke tmp_path."""
    from dashboard import status_app as mod
    # Simpan asli
    original_root = mod.ROOT
    try:
        mod.ROOT = tmp_path
        # Hapus cache agar modul pakai ROOT yang baru
        # (ROOT dipakai sebagai module-level constant, tidak di-cache)
        return mod.read_calendar_upcoming()
    finally:
        mod.ROOT = original_root


def test_feed_preferred_when_exists(tmp_path):
    """calendar_agent.csv dipakai bila ada, bukan calendar_investing.csv."""
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    agent = data / "calendar_agent.csv"
    hist = data / "calendar_investing.csv"
    _write_csv(agent, [_future_event()])
    _write_csv(hist, [_future_event(released_at="2088-01-15T12:00:00")])

    r = _call_read_calendar(tmp_path)
    assert r is not None
    assert r["sumber"] == "feed"
    assert r["agent_rows"] == 1
    assert len(r["mendatang"]) == 1
    assert r["mendatang"][0]["event_name"] == "Non-Farm Payrolls"


def test_fallback_to_history_when_feed_missing(tmp_path):
    """Tanpa calendar_agent.csv, pakai calendar_investing.csv."""
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    hist = data / "calendar_investing.csv"
    _write_csv(hist, [_future_event()])

    r = _call_read_calendar(tmp_path)
    assert r is not None
    assert r["sumber"] == "history"
    assert r["agent_rows"] is None


def test_returns_none_when_no_files(tmp_path):
    """Return None bila kedua file tidak ada."""
    assert _call_read_calendar(tmp_path) is None


def test_countdown_populated(tmp_path):
    """Kolom _countdown terisi untuk event mendatang."""
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    agent = data / "calendar_agent.csv"
    _write_csv(agent, [_future_event()])

    r = _call_read_calendar(tmp_path)
    assert r is not None
    assert len(r["mendatang"]) == 1
    cd = r["mendatang"][0]["_countdown"]
    assert cd, "countdown harus terisi untuk event masa depan"
    assert "d" in cd or "j" in cd or "m" in cd  # format: Xd Yj atau Yj Zm atau Zm


def test_now_included(tmp_path):
    """Field 'now' diembalikan dan berformat UTC."""
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    agent = data / "calendar_agent.csv"
    _write_csv(agent, [])

    r = _call_read_calendar(tmp_path)
    assert r is not None
    assert "UTC" in r["now"]


def test_countdown_str_units():
    """_countdown_str menghasilkan format yang benar."""
    now = datetime(2026, 9, 11, 12, 0, 0, tzinfo=timezone.utc)

    assert _countdown_str("2026-09-12T12:00:00+00:00", now) == "1d 0j"
    assert _countdown_str("2026-09-11T14:30:00+00:00", now) == "2j 30m"
    assert _countdown_str("2026-09-11T12:15:00+00:00", now) == "15m"
    assert _countdown_str("2026-09-11T11:00:00+00:00", now) == "—"  # sudah lewat
    assert _countdown_str("bukan tanggal", now) == ""


def test_count_csv_rows(tmp_path):
    """_count_csv_rows menghitung baris data dengan benar."""
    p = tmp_path / "test.csv"
    _write_csv(p, [{"a": "1"}, {"a": "2"}, {"a": "3"}])
    assert _count_csv_rows(p) == 3

    # file kosong → 0
    empty = tmp_path / "empty.csv"
    empty.write_text("a\n")
    assert _count_csv_rows(empty) == 0