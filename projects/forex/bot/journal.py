"""Jurnal trade & logging terstruktur.

PDF #1: "Automated tidak sama dengan unattended -- logging dan monitoring aktif
tidak opsional." Modul ini menyimpan setiap keputusan (termasuk yang tidak
menghasilkan trade) ke SQLite lokal, lengkap dengan `rationale` dari kedua
jalur -- sehingga saat evaluasi, penyebab kerugian bisa ditelusuri ke jalur mana
(aturan arsitektur, lihat bot/synthesis.py).

Dipakai juga untuk rekonsiliasi saat restart: bot yang baru mulai bisa membaca
riwayat trade yang belum tertutup dari SQLite ini, dipadukan dengan
bot.order_manager.get_open_positions_by_magic() dari sisi broker.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bot.core.contracts import Decision

__all__ = ["setup_logging", "TradeJournal"]


def setup_logging(log_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Logger terstruktur ke file HARIAN + konsol. Dipanggil sekali di entrypoint
    bot, bukan per modul -- semua modul lain memakai logging.getLogger(__name__)
    biasa dan mewarisi konfigurasi ini."""
    log_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_path = log_dir / f"bot-{today}.log"

    logger = logging.getLogger("bot")
    logger.setLevel(level)
    logger.handlers.clear()  # cegah handler dobel bila setup_logging dipanggil ulang

    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-8s %(name)s: %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z"
    )

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    return logger


def _json_default(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if is_dataclass(obj) and not isinstance(obj, type):
        return asdict(obj)
    return str(obj)


SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    as_of TEXT NOT NULL,
    mode TEXT NOT NULL,
    direction INTEGER NOT NULL,
    rationale_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trades (
    ticket INTEGER PRIMARY KEY,
    magic INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    direction INTEGER NOT NULL,
    lot REAL NOT NULL,
    entry_price REAL NOT NULL,
    sl REAL NOT NULL,
    tp REAL NOT NULL,
    entry_time TEXT NOT NULL,
    exit_time TEXT,
    exit_price REAL,
    exit_reason TEXT,
    net_pnl REAL,
    decision_id INTEGER,
    status TEXT NOT NULL DEFAULT 'open',
    FOREIGN KEY (decision_id) REFERENCES decisions(id)
);

CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_trades_magic ON trades(magic);

-- Partial close trailing (v0.20): tiap potongan 10/20/30/40% yang ditutup di
-- tahap trailing dicatat DI SINI, bukan menimpa baris `trades`. P&L asli posisi
-- = SUM(trade_partials.profit) + trades.net_pnl saat induk akhirnya ditutup.
CREATE TABLE IF NOT EXISTS trade_partials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket INTEGER NOT NULL,
    volume REAL NOT NULL,
    price REAL NOT NULL,
    profit REAL NOT NULL,
    reason TEXT NOT NULL DEFAULT 'trailing_partial',
    closed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trade_partials_ticket ON trade_partials(ticket);
"""


class TradeJournal:
    """Wrapper SQLite tipis. Satu koneksi per instance, dibuka sekali dan
    dipakai sepanjang umur proses bot (bukan dibuka/ditutup per panggilan --
    SQLite lokal murah untuk itu, tapi WAL mode butuh koneksi persisten)."""

    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "TradeJournal":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def record_decision(self, decision: Decision) -> int:
        """Simpan SETIAP keputusan, termasuk yang FLAT -- supaya evaluasi nanti
        bisa melihat kenapa bot TIDAK entry, bukan cuma trade yang jadi."""
        now = datetime.now(timezone.utc).isoformat()
        rationale_json = json.dumps(decision.rationale, default=_json_default, ensure_ascii=False)
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO decisions (as_of, mode, direction, rationale_json, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (decision.as_of.isoformat(), decision.mode, decision.direction, rationale_json, now),
            )
        return int(cur.lastrowid)

    def record_trade_open(
        self, *, ticket: int, magic: int, symbol: str, direction: int, lot: float,
        entry_price: float, sl: float, tp: float, entry_time: datetime,
        decision_id: int | None = None,
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO trades (ticket, magic, symbol, direction, lot, entry_price, "
                "sl, tp, entry_time, decision_id, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')",
                (ticket, magic, symbol, direction, lot, entry_price, sl, tp,
                 entry_time.isoformat(), decision_id),
            )

    def record_trade_close(
        self, ticket: int, *, exit_price: float, exit_time: datetime,
        exit_reason: str, net_pnl: float,
    ) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE trades SET exit_price=?, exit_time=?, exit_reason=?, "
                "net_pnl=?, status='closed' WHERE ticket=?",
                (exit_price, exit_time.isoformat(), exit_reason, net_pnl, ticket),
            )

    def record_trade_partial(
        self, ticket: int, *, volume: float, price: float, profit: float,
        closed_at: datetime, reason: str = "trailing_partial",
    ) -> None:
        """Catat partial close (mis. tahap trailing 10/20/30/40%).

        P&L asli posisi terdiri dari semua baris `trade_partials` + nilaian
        akhir di `trades.net_pnl` — memakai ini karena setiap partial di saat
        harga menguntungkan merealisasikan profit yang tidak boleh terhapus.
        """
        with self._conn:
            self._conn.execute(
                "INSERT INTO trade_partials (ticket, volume, price, profit, reason, closed_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ticket, volume, price, profit, reason, closed_at.isoformat()),
            )

    def partial_profit(self, ticket: int) -> float:
        """Total profit REALISASI dari partial close tiket ini."""
        row = self._conn.execute(
            "SELECT COALESCE(SUM(profit), 0.0) FROM trade_partials WHERE ticket=?",
            (ticket,),
        ).fetchone()
        return float(row[0])

    def open_trades(self, magic: int | None = None) -> list[dict]:
        """Dipakai saat startup untuk rekonsiliasi dengan
        bot.order_manager.get_open_positions_by_magic() -- bot yang restart
        harus tahu posisi mana miliknya, bukan menganggap kosong."""
        if magic is None:
            rows = self._conn.execute("SELECT * FROM trades WHERE status='open'").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM trades WHERE status='open' AND magic=?", (magic,)
            ).fetchall()
        return [dict(r) for r in rows]

    def decision_rationale(self, decision_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT rationale_json FROM decisions WHERE id=?", (decision_id,)
        ).fetchone()
        return json.loads(row["rationale_json"]) if row else None
