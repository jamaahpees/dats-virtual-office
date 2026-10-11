"""Uji unit untuk bot/pnl_history.py — PnL bersih per mode/runner.

Menguji: dedup manual (runner_id NULL + is_manual keduanya → satu baris
"USER MANUAL"), agregasi benar per runner, riwayat harian, dan path run.
Murni SQLite sementara (tmp_path), tanpa MT5/Flask.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from bot import pnl_history


def _make_db(db_path) -> None:
    """Buat DB kecil dengan deals penutupan dua hari."""
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE closed_deals_today (
            ticket INTEGER PRIMARY KEY,
            runner_id TEXT,
            is_manual INTEGER,
            profit REAL,
            commission REAL,
            swap REAL,
            entry INTEGER,
            time TEXT
        )
    """)
    rows = [
        # manual (runner NULL, is_manual=1) x3
        (1, None, 1, 100.0, -1.0, 0.0, 1, "2026-09-10 01:00:00"),
        (2, None, 1, -50.0, -1.0, 0.0, 1, "2026-09-11 01:00:00"),
        (3, None, 1, 20.0, -1.0, 0.0, 1, "2026-09-11 02:00:00"),
        # is_manual NULL lama (runner_id NULL) — harus masuk manual juga
        (4, None, None, 30.0, -1.0, 0.0, 1, "2026-09-11 03:00:00"),
        # runner mode
        (5, "day_trading_weighted", 0, 200.0, -2.0, 0.0, 1, "2026-09-10 04:00:00"),
        (6, "day_trading_weighted", 0, -100.0, -2.0, 0.0, 1, "2026-09-11 05:00:00"),
        (7, "scalping_gate", 0, -50.0, -1.0, 0.0, 1, "2026-09-11 06:00:00"),
        # entry != 1 (pembekuan/error) — harus diabaikan
        (8, "day_trading_weighted", 0, 999.0, 0.0, 0.0, 0, "2026-09-10 07:00:00"),
    ]
    conn.executemany(
        "INSERT INTO closed_deals_today VALUES (?,?,?,?,?,?,?,?)", rows
    )
    conn.commit()
    conn.close()


def test_summarize_manual_dedup(tmp_path):
    db = tmp_path / "acct.db"
    _make_db(db)
    r = pnl_history.summarize_pnl_by_runner(db_path=db)
    assert r["available"] is True
    labels = [row["label"] for row in r["rows"]]
    # Manual (4 baris) = SATU baris, bukan dua
    assert labels.count("USER MANUAL (manual)") == 1
    manual = next(x for x in r["rows"] if x["is_manual"])
    # 100-1 -50-1 +20-1 +30-1 = +96
    assert manual["net_pnl"] == 96.0
    assert manual["trades"] == 4
    assert manual["wins"] == 3

    by_rid = {x["label"]: x for x in r["rows"]}
    assert by_rid["day_trading_weighted"]["net_pnl"] == 96.0  # 200-2-100-2
    assert by_rid["day_trading_weighted"]["trades"] == 2
    assert by_rid["scalping_gate"]["net_pnl"] == -51.0

    # Total dalam semua mode = 96 + 96 - 51 = 141
    assert r["totals"]["net_pnl"] == 141.0
    assert r["totals"]["trades"] == 7
    assert r["totals"]["by_symbol"] == {"MANUAL": 96.0, "XAU": 45.0}


def test_summarize_history_per_day(tmp_path):
    db = tmp_path / "acct.db"
    _make_db(db)
    r = pnl_history.summarize_pnl_by_runner(db_path=db)
    days = {(h["label"], h["day"]) for h in r["history"]}
    assert ("USER MANUAL (manual)", "2026-09-10") in days
    assert ("USER MANUAL (manual)", "2026-09-11") in days
    assert ("day_trading_weighted", "2026-09-10") in days
    # entry != 1 tidak pernah masuk history
    assert all(h["trades"] >= 1 for h in r["history"])
    total_all_days = sum(h["net_pnl"] for h in r["history"])
    assert total_all_days == 141.0


def test_runner_pnl_series(tmp_path):
    db = tmp_path / "acct.db"
    _make_db(db)
    series = pnl_history.runner_pnl_series("day_trading_weighted", db_path=db)
    assert series == [
        {"day": "2026-09-10", "net_pnl": 198.0, "trades": 1},
        {"day": "2026-09-11", "net_pnl": -102.0, "trades": 1},
    ]


def test_missing_db_returns_available_false(tmp_path):
    r = pnl_history.summarize_pnl_by_runner(db_path=tmp_path / "nope.db")
    assert r["available"] is False
    assert r["rows"] == []


def test_default_db_follows_account_sync(monkeypatch):
    """Default DB = persis path yang dipakai bot.account_sync (penulis snapshot)."""
    from bot.account_sync import DB_PATH as account_sync_db
    assert pnl_history._db_path_default() == Path(account_sync_db)


def test_db_path_override_streams_through(monkeypatch, tmp_path):
    """db_path eksplisit dipakai ke semua fungsi (bukan path default)."""
    db = tmp_path / "acct.db"
    _make_db(db)
    monkeypatch.setattr(pnl_history, "_db_path_default", lambda: tmp_path / "nope.db")
    r = pnl_history.summarize_pnl_by_runner(db_path=db)
    assert r["available"] is True
    series = pnl_history.runner_pnl_series("day_trading_weighted", db_path=db)
    assert series and series[0]["day"] == "2026-09-10"