"""Uji unit untuk modul sinkronisasi akun MT5 dan API dashboard."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from bot import account_sync
from dashboard.status_app import app


def test_init_db(tmp_path: Path):
    db_file = tmp_path / "test_account.db"
    conn = account_sync.init_db(db_file)
    assert isinstance(conn, sqlite3.Connection)

    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = {row[0] for row in cursor.fetchall()}
    assert "account_snapshots" in tables
    assert "open_positions" in tables
    assert "closed_deals_today" in tables
    conn.close()


def test_read_cached_account_summary_from_json(tmp_path: Path):
    json_file = tmp_path / "test_summary.json"
    dummy_data = {
        "synced_at": "2026-09-08 12:00:00 UTC",
        "login": 463922932,
        "server": "Exness-MT5Trial17",
        "trade_mode": "DEMO",
        "currency": "USD",
        "balance": 9995.0,
        "equity": 10010.5,
        "margin": 20.0,
        "margin_free": 9990.5,
        "margin_level": 50052.5,
        "floating_profit": 15.5,
        "today_profit": -5.0,
        "today_trades_closed": 1,
        "open_positions": [
            {
                "ticket": 123456,
                "magic": 10101,
                "symbol": "XAUUSDm",
                "type": 0,
                "type_name": "BUY",
                "volume": 0.01,
                "price_open": 3950.0,
                "price_current": 3951.55,
                "sl": 3945.0,
                "tp": 3960.0,
                "profit": 15.5,
                "swap": 0.0,
                "comment": "Live test",
                "time_opened": "2026-09-08 11:55:00 UTC",
                "synced_at": "2026-09-08 12:00:00 UTC",
            }
        ],
        "open_positions_count": 1,
        "closed_deals_today": [],
    }
    json_file.write_text(json.dumps(dummy_data), encoding="utf-8")

    loaded = account_sync.read_cached_account_summary(json_path=json_file, auto_sync_if_missing=False)
    assert loaded["login"] == 463922932
    assert loaded["balance"] == 9995.0
    assert loaded["open_positions_count"] == 1
    assert loaded["open_positions"][0]["ticket"] == 123456


def test_api_account_summary():
    client = app.test_client()
    res = client.get("/api/account-summary")
    assert res.status_code == 200
    data = res.get_json()
    assert "balance" in data
    assert "equity" in data
    assert "open_positions" in data
    assert "closed_deals_today" in data


def test_enrich_closed_deals_with_ai(monkeypatch):
    """Deal IN membawa keputusan AI via ticket; deal OUT mewarisi via position_id."""
    from bot import ai_advisor

    fake = [
        {"ticket": 111, "open_code": "S1", "direction": "BUY", "confidence_pct": 82,
         "summary": "Breakout OB H4", "ai_comment": "Retest support 2642, DXY melemah",
         "source": "Anthropic", "timestamp": "2026-09-15T08:00:00Z",
         "id": 1, "runner_id": "x", "transition": "FLAT->BUY", "payload_json": None},
    ]
    monkeypatch.setattr(ai_advisor, "get_recent_ai_decisions", lambda limit=200: fake)

    deals = [
        {"ticket": 111, "position_id": 500, "entry": 0, "volume": 0.01, "comment": "hanztrade-open"},
        {"ticket": 222, "position_id": 500, "entry": 1, "volume": 0.01, "comment": "hanztrade-close"},
        {"ticket": 333, "position_id": 600, "entry": 1, "volume": 0.01, "comment": "manual"},
    ]
    out = account_sync.enrich_closed_deals_with_ai(deals)
    assert out[0]["ai_open_code"] == "S1"
    assert out[0]["ai_confidence_pct"] == 82
    assert out[1]["ai_open_code"] == "S1", "OUT mewarisi konteks IN via position_id"
    assert out[2]["ai_open_code"] is None, "deal tanpa keputusan AI tetap None"


def test_classify_trade_maker():
    # 1. Manual user trade di MT5 (magic == 0)
    manual_zero = account_sync.classify_trade_maker(0)
    assert manual_zero["is_manual"] is True
    assert manual_zero["maker_type"] == "user_manual"
    assert "USER MANUAL" in manual_zero["maker_label"]
    assert manual_zero["badge_class"] == "badge-manual"
    assert manual_zero["runner_id"] is None

    # 2. Manual/external trade dengan magic tak terdaftar
    manual_ext = account_sync.classify_trade_maker(888888)
    assert manual_ext["is_manual"] is True
    assert manual_ext["maker_type"] == "user_manual"

    # 3. Bot scalping_gate
    bot_scalp = account_sync.classify_trade_maker(20260102)
    assert bot_scalp["is_manual"] is False
    assert bot_scalp["maker_type"] == "bot"
    assert "BOT: scalping_gate" in bot_scalp["maker_label"]
    assert bot_scalp["badge_class"] == "badge-bot"
    assert bot_scalp["runner_id"] == "scalping_gate"

    # 4. Bot day_trading_weighted
    bot_day = account_sync.classify_trade_maker(20260203)
    assert bot_day["is_manual"] is False
    assert bot_day["runner_id"] == "day_trading_weighted"

    # 5. Bot swing_weighted
    bot_swing = account_sync.classify_trade_maker(20260303)
    assert bot_swing["is_manual"] is False
    assert bot_swing["runner_id"] == "swing_weighted"

    # 6. Bot scalping_pola
    bot_pola = account_sync.classify_trade_maker(20260402)
    assert bot_pola["is_manual"] is False
    assert bot_pola["runner_id"] == "scalping_pola"

