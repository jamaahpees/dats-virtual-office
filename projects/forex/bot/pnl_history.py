"""Agregasi PnL bersih per mode/runner dari database sinkronisasi akun (v1.0).

Pemilik (2026-09-16): *"history mode running terpisah — profit tiap mode masing2
punya history agar ketika semua berjalan bisa diketahui di dashboard mode mana
yang bisa menghasilkan profit di history pnl"*.

Tabel ``closed_deals_today`` di ``logs/account_sync.db`` TIDAK pernah di-truncate
(disinkronkan dengan ``INSERT OR REPLACE`` per ticket), jadi ia mengakumulasi
seluruh deal dari semua hari sejak sinkronisasi berjalan. Setiap deal penutupan
(``entry == 1``) membawa ``runner_id`` (encode mode + simbol) plus
``profit/commission/swap``. Modul ini menagregasi entri itu per runner-id →
**PnL bersih per MODE**, baik total sepanjang riwayat maupun per hari.

MURNI (stdlib sqlite3, tanpa MetaTrader5 / Flask) — dipakai bersama oleh
dashboard web (endpoint + panel) dan konsol. Tidak mengubah apa pun; hanya baca.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Runner-id yang dianggap bukan "mode dagang" (dikumpulkan terpisah).
USER_MANUAL_LABEL = "USER MANUAL (manual)"


def _db_path_default() -> Path:
    """Default DB = persis sumber yang dipakai penulis + pembaca lain.

    ``bot.account_sync.DB_PATH`` (penulis snapshot) dan
    ``status_app.read_equity_curve`` memakai path yang sama — dengan mengikuti
    itu, panel PnL History BANGUN di atas basis data yang identik, tidak
    menebak sendiri. Import LAZY agar MT5 (di top-level account_sync) tidak
    ter-eager-load dari sini — modul tetap murni stdlib saat konsol/test.
    """
    from bot.account_sync import DB_PATH  # noqa: PLC0415 — lazy, hindari eager MT5
    return Path(DB_PATH)


def _connect(db_path: Path | str = None) -> sqlite3.Connection:
    if db_path is None:
        db_path = _db_path_default()
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    return conn


def _net(row: sqlite3.Row) -> float:
    return float(row["profit"] or 0.0) + float(row["commission"] or 0.0) + float(row["swap"] or 0.0)


def _runner_label(runner_id: str | None, manual: bool) -> str:
    """Label ramah per runner-id — bersihkan prefix simbol, tampilkan apa adanya."""
    if manual or not runner_id:
        return USER_MANUAL_LABEL
    return runner_id


def summarize_pnl_by_runner(
    db_path: Path | str = None,
) -> dict:
    """Agregasi PnL bersih per runner-id dari seluruh deal penutupan tersimpan.

    Mengembalikan:
      - ``rows``: per runner {runner_id, label, is_manual, net_pnl, trades, wins,
                   loss, win_rate, last_time}
      - ``history``: per runner per hari {runner_id, label, day, net_pnl, trades}
      - ``totals``: {net_pnl, trades, by_symbol}
      - ``sync_now`` / ``available`` / ``message``
    """
    if db_path is None:
        db_path = _db_path_default()
    if not Path(db_path).exists():
        return {
            "available": False,
            "message": "DB sinkronisasi belum ada (jalan sync_account_data dulu).",
            "rows": [], "history": [], "totals": {"net_pnl": 0.0, "trades": 0},
        }
    try:
        conn = _connect(db_path)
        conn.execute("PRAGMA query_only = ON")
        # entry == 1 = penutupan posisi (OUT). Semua deal tersimpan (tidak
        # pernah di-truncate) → riwayat menyeluruh, bukan hanya hari ini.
        rows_raw = conn.execute(
            """
            SELECT runner_id,
                   MAX(is_manual) AS is_manual,
                   SUM(profit + commission + swap) AS net_pnl,
                   COUNT(*) AS trades,
                   SUM(CASE WHEN (profit + commission + swap) >= 0 THEN 1 ELSE 0 END) AS wins,
                   MAX(time) AS last_time
            FROM closed_deals_today
            WHERE entry = 1
            GROUP BY CASE WHEN runner_id IS NULL OR is_manual THEN '__manual__' ELSE runner_id END
            ORDER BY net_pnl DESC
            """
        ).fetchall()

        daily_raw = conn.execute(
            """
            SELECT runner_id,
                   MAX(is_manual) AS is_manual,
                   substr(time, 1, 10) AS day,
                   SUM(profit + commission + swap) AS net_pnl,
                   COUNT(*) AS trades
            FROM closed_deals_today
            WHERE entry = 1
            GROUP BY CASE WHEN runner_id IS NULL OR is_manual THEN '__manual__' ELSE runner_id END,
                     substr(time, 1, 10)
            ORDER BY day, net_pnl DESC
            """
        ).fetchall()
        conn.close()
    except sqlite3.Error as exc:  # noqa: BLE001
        return {
            "available": False,
            "message": f"Gagal baca DB: {exc}",
            "rows": [], "history": [], "totals": {"net_pnl": 0.0, "trades": 0},
        }

    rows = []
    for r in rows_raw:
        manual = bool(r["is_manual"])
        label = _runner_label(r["runner_id"], manual)
        trades = int(r["trades"])
        wins = int(r["wins"] or 0)
        rows.append({
            "runner_id": r["runner_id"] or "",
            "label": label,
            "is_manual": manual,
            "net_pnl": round(_net_field(r), 2),
            "trades": trades,
            "wins": wins,
            "loss": trades - wins,
            "win_rate": round(100.0 * wins / trades, 1) if trades else 0.0,
            "last_time": r["last_time"] or "-",
        })

    history = []
    for r in daily_raw:
        manual = bool(r["is_manual"])
        label = _runner_label(r["runner_id"], manual)
        history.append({
            "runner_id": r["runner_id"] or "",
            "label": label,
            "is_manual": manual,
            "day": r["day"],
            "net_pnl": round(float(r["net_pnl"] or 0.0), 2),
            "trades": int(r["trades"]),
        })

    total_net = sum(r["net_pnl"] for r in rows)
    total_trades = sum(r["trades"] for r in rows)
    by_symbol: dict[str, float] = {}
    for r in rows:
        sym = "BTC" if r["runner_id"].startswith("btc_") else (
            "MANUAL" if r["is_manual"] else "XAU")
        by_symbol[sym] = round(by_symbol.get(sym, 0.0) + r["net_pnl"], 2)

    return {
        "available": True,
        "rows": rows,
        "history": history,
        "totals": {
            "net_pnl": round(total_net, 2),
            "trades": total_trades,
            "by_symbol": by_symbol,
        },
        "sync_db": str(Path(db_path)),
    }


def _net_field(r) -> float:
    """Row hasil SUM → float (Row['net_pnl'] bisa None pada tabel kosong)."""
    try:
        return float(r["net_pnl"])
    except (TypeError, ValueError):
        return 0.0


def runner_pnl_series(runner_id: str, db_path: Path | str = None) -> list[dict]:
    """Deret waktu per runner-id (untuk kurva kecil / detail mode)."""
    if db_path is None:
        db_path = _db_path_default()
    if not Path(db_path).exists():
        return []
    try:
        conn = _connect(db_path)
        conn.execute("PRAGMA query_only = ON")
        out = [
            dict(r) for r in conn.execute(
                """
                SELECT substr(time, 1, 10) AS day,
                       SUM(profit + commission + swap) AS net_pnl,
                       COUNT(*) AS trades
                FROM closed_deals_today
                WHERE entry = 1 AND runner_id = ?
                GROUP BY day ORDER BY day
                """,
                (runner_id,),
            ).fetchall()
        ]
        conn.close()
    except sqlite3.Error:
        return []
    for d in out:
        d["net_pnl"] = round(float(d["net_pnl"] or 0.0), 2)
    return out


if __name__ == "__main__":
    import json

    data = summarize_pnl_by_runner()
    print(json.dumps(data, indent=2, ensure_ascii=False))