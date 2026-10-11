"""Pengujian dan verifikasi isolasi/pemisahan database antara XAU (Gold) dan BTC.

Memverifikasi amanat pemilik: "btc pair juga buat, dan terpisah database".
1. Disjoint Magic Numbers & Runner Configs:
   - Gold: magic 20260505, journal_hanzo.db, trailing_hanzo.json, m1_live_cache.csv
   - BTC: magic 20270505, journal_btc_hanzo.db, trailing_btc_hanzo.json, m1_live_cache_btc.csv
2. Account Sync Database Isolation:
   - Deal & posisi XAUUSDm hanya masuk ke account_sync_xau.db & account_sync.db (unified)
   - Deal & posisi BTCUSDm hanya masuk ke account_sync_btc.db & account_sync.db (unified)
   - account_sync_btc.db bersih dari posisi XAU dan sebaliknya
3. AI Advisor Decision Logs Isolation:
   - Keputusan XAUUSDm hanya masuk ke ai_decisions_xau.db & ai_decisions.db (unified)
   - Keputusan BTCUSDm hanya masuk ke ai_decisions_btc.db & ai_decisions.db (unified)
   - ai_decisions_btc.db bersih dari keputusan XAU dan sebaliknya
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pytest

from bot import account_sync
from bot import ai_advisor
from bot.symbol_registry import registry_for
from scripts.run_live_grid import get_active_runner_configs, get_all_runner_configs


def test_runner_configs_separation():
    """Runner hanzo (Gold) dan btc_hanzo (BTC) memiliki magic number dan path terpisah."""
    active = {c["runner_id"]: c for c in get_active_runner_configs()}
    assert "hanzo" in active
    assert "btc_hanzo" in active

    gold_cfg = active["hanzo"]
    btc_cfg = active["btc_hanzo"]

    # Simbol
    assert gold_cfg["symbol"] == "XAUUSDm"
    assert btc_cfg["symbol"] == "BTCUSDm"

    # Magic numbers disjoint: Gold 2026xxxx vs BTC 2027xxxx
    assert gold_cfg["magic"] in (20260504, 20260505)
    assert btc_cfg["magic"] in (20270504, 20270505)
    assert gold_cfg["magic"] != btc_cfg["magic"]

    # Log files
    assert gold_cfg["log_file"] == "live_hanzo.log"
    assert btc_cfg["log_file"] == "live_btc_hanzo.log"

    # Heartbeat files
    assert gold_cfg["heartbeat_file"] == "heartbeat_hanzo.txt"
    assert btc_cfg["heartbeat_file"] == "heartbeat_btc_hanzo.txt"

    # M1 MTF cache files dari symbol_registry
    gold_reg = registry_for("XAUUSDm")
    btc_reg = registry_for("BTCUSDm")
    assert gold_reg["m1_cache_name"] == "m1_live_cache.csv"
    assert btc_reg["m1_cache_name"] == "m1_live_cache_btc.csv"

    # Weekend filter: Emas flat saat weekend, BTC jalan 24/7
    assert gold_reg["flat_before_weekend"] is True
    assert btc_reg["flat_before_weekend"] is False


def test_account_sync_isolated_databases(tmp_path, monkeypatch):
    """Sinkronisasi akun menyimpan data ke database terpisah per instrumen."""
    db_unified = tmp_path / "account_sync.db"
    db_xau = tmp_path / "account_sync_xau.db"
    db_btc = tmp_path / "account_sync_btc.db"
    cache_unified = tmp_path / "account_summary.json"
    cache_xau = tmp_path / "account_summary_xau.json"
    cache_btc = tmp_path / "account_summary_btc.json"

    monkeypatch.setattr(account_sync, "DB_PATH", db_unified)
    monkeypatch.setattr(account_sync, "DB_PATH_XAU", db_xau)
    monkeypatch.setattr(account_sync, "DB_PATH_BTC", db_btc)
    monkeypatch.setattr(account_sync, "JSON_CACHE_PATH", cache_unified)
    monkeypatch.setattr(account_sync, "JSON_CACHE_PATH_XAU", cache_xau)
    monkeypatch.setattr(account_sync, "JSON_CACHE_PATH_BTC", cache_btc)

    # Inisialisasi ketiga database
    account_sync.init_db(db_unified)
    account_sync.init_db(db_xau)
    account_sync.init_db(db_btc)

    # Data snapshot akun
    snapshot = {
        "synced_at": "2026-09-21T12:00:00Z",
        "login": 463922932,
        "server": "Exness-MT5Trial17",
        "trade_mode": "DEMO",
        "currency": "USD",
        "balance": 10000.0,
        "equity": 10050.0,
        "margin": 200.0,
        "margin_free": 9850.0,
        "margin_level": 5025.0,
        "floating_profit": 50.0,
        "today_profit": 120.0,
        "today_trades_closed": 2,
        "trade_allowed": 1,
        "algo_active": 1,
        "open_positions_count": 2,
    }

    snapshot_row = (
        snapshot["synced_at"],
        snapshot["login"],
        snapshot["server"],
        snapshot["trade_mode"],
        snapshot["currency"],
        snapshot["balance"],
        snapshot["equity"],
        snapshot["margin"],
        snapshot["margin_free"],
        snapshot["margin_level"],
        snapshot["floating_profit"],
        snapshot["open_positions_count"],
        snapshot["today_profit"],
        snapshot["today_trades_closed"],
    )

    # 1 posisi XAUUSDm dan 1 posisi BTCUSDm
    pos_xau = {
        "ticket": 101,
        "magic": 20260505,
        "symbol": "XAUUSDm",
        "type": 0,
        "type_name": "BUY",
        "volume": 0.01,
        "price_open": 2650.0,
        "price_current": 2655.0,
        "sl": 2630.0,
        "tp": 2690.0,
        "profit": 50.0,
        "swap": 0.0,
        "comment": "hanzo",
        "time_opened": "2026-09-21T10:00:00Z",
        "synced_at": "2026-09-21T12:00:00Z",
        "maker_type": "EA",
        "maker_label": "hanzo",
        "is_manual": False,
        "runner_id": "hanzo",
    }
    pos_btc = {
        "ticket": 202,
        "magic": 20270505,
        "symbol": "BTCUSDm",
        "type": 1,
        "type_name": "SELL",
        "volume": 0.05,
        "price_open": 64000.0,
        "price_current": 63800.0,
        "sl": 65000.0,
        "tp": 62000.0,
        "profit": 100.0,
        "swap": 0.0,
        "comment": "btc_hanzo",
        "time_opened": "2026-09-21T11:00:00Z",
        "synced_at": "2026-09-21T12:00:00Z",
        "maker_type": "EA",
        "maker_label": "btc_hanzo",
        "is_manual": False,
        "runner_id": "btc_hanzo",
    }

    deal_xau = {
        "ticket": 1001,
        "order_id": 101,
        "position_id": 101,
        "time": "2026-09-21T10:00:00Z",
        "symbol": "XAUUSDm",
        "type": 0,
        "type_name": "BUY",
        "volume": 0.01,
        "price": 2650.0,
        "profit": 0.0,
        "commission": 0.0,
        "swap": 0.0,
        "magic": 20260505,
        "comment": "hanzo",
        "entry": 0,
        "maker_type": "EA",
        "maker_label": "hanzo",
        "is_manual": False,
        "runner_id": "hanzo",
    }
    deal_btc = {
        "ticket": 2002,
        "order_id": 202,
        "position_id": 202,
        "time": "2026-09-21T11:00:00Z",
        "symbol": "BTCUSDm",
        "type": 1,
        "type_name": "SELL",
        "volume": 0.05,
        "price": 64000.0,
        "profit": 0.0,
        "commission": 0.0,
        "swap": 0.0,
        "magic": 20270505,
        "comment": "btc_hanzo",
        "entry": 0,
        "maker_type": "EA",
        "maker_label": "btc_hanzo",
        "is_manual": False,
        "runner_id": "btc_hanzo",
    }

    # Tulis via _write_snapshot_and_tables ke ketiga database secara selektif
    # Database XAU
    account_sync._write_snapshot_and_tables(db_xau, snapshot_row, [pos_xau], [deal_xau])
    # Database BTC
    account_sync._write_snapshot_and_tables(db_btc, snapshot_row, [pos_btc], [deal_btc])
    # Database Unified
    account_sync._write_snapshot_and_tables(db_unified, snapshot_row, [pos_xau, pos_btc], [deal_xau, deal_btc])

    # Verifikasi isolasi di database XAU: HANYA ada XAU
    with sqlite3.connect(db_xau) as con:
        cur = con.cursor()
        cur.execute("SELECT symbol, ticket FROM open_positions")
        rows = cur.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "XAUUSDm"
        assert rows[0][1] == 101

        cur.execute("SELECT symbol, ticket FROM closed_deals_today")
        deals = cur.fetchall()
        assert len(deals) == 1
        assert deals[0][0] == "XAUUSDm"
        assert deals[0][1] == 1001

    # Verifikasi isolasi di database BTC: HANYA ada BTC
    with sqlite3.connect(db_btc) as con:
        cur = con.cursor()
        cur.execute("SELECT symbol, ticket FROM open_positions")
        rows = cur.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "BTCUSDm"
        assert rows[0][1] == 202

        cur.execute("SELECT symbol, ticket FROM closed_deals_today")
        deals = cur.fetchall()
        assert len(deals) == 1
        assert deals[0][0] == "BTCUSDm"
        assert deals[0][1] == 2002

    # Verifikasi database Unified: keduanya ada
    with sqlite3.connect(db_unified) as con:
        cur = con.cursor()
        cur.execute("SELECT symbol FROM open_positions ORDER BY ticket")
        symbols = [r[0] for r in cur.fetchall()]
        assert symbols == ["XAUUSDm", "BTCUSDm"]


def test_ai_advisor_isolated_databases(tmp_path, monkeypatch):
    """Pencatatan keputusan AI Advisor terisolasi per simbol."""
    db_unified = tmp_path / "ai_decisions.db"
    db_xau = tmp_path / "ai_decisions_xau.db"
    db_btc = tmp_path / "ai_decisions_btc.db"
    cache_unified = tmp_path / "ai_decisions_latest.json"
    cache_xau = tmp_path / "ai_decisions_latest_xau.json"
    cache_btc = tmp_path / "ai_decisions_latest_btc.json"

    monkeypatch.setattr(ai_advisor, "DB_PATH", db_unified)
    monkeypatch.setattr(ai_advisor, "DB_PATH_XAU", db_xau)
    monkeypatch.setattr(ai_advisor, "DB_PATH_BTC", db_btc)
    monkeypatch.setattr(ai_advisor, "JSON_CACHE_PATH", cache_unified)
    monkeypatch.setattr(ai_advisor, "JSON_CACHE_PATH_XAU", cache_xau)
    monkeypatch.setattr(ai_advisor, "JSON_CACHE_PATH_BTC", cache_btc)

    # Rekam keputusan Gold
    rec_gold = ai_advisor.record_ai_decision(
        runner_id="hanzo",
        symbol="XAUUSDm",
        direction="BUY",
        prev_direction="FLAT",
        current_price=2650.0,
        sl=2630.0,
        tp=2690.0,
        rr_str="1:2.00",
        tech_score=0.85,
        fund_score=0.15,
        use_ai_api=False,
    )
    assert rec_gold["symbol"] == "XAUUSDm"

    # Rekam keputusan BTC
    rec_btc = ai_advisor.record_ai_decision(
        runner_id="btc_hanzo",
        symbol="BTCUSDm",
        direction="SELL",
        prev_direction="FLAT",
        current_price=64000.0,
        sl=65000.0,
        tp=62000.0,
        rr_str="1:2.00",
        tech_score=-0.75,
        fund_score=-0.10,
        use_ai_api=False,
    )
    assert rec_btc["symbol"] == "BTCUSDm"

    # Verifikasi database ai_decisions_xau.db: HANYA ada XAUUSDm
    xau_decs = ai_advisor.get_recent_ai_decisions(symbol="XAUUSDm")
    assert len(xau_decs) == 1
    assert xau_decs[0]["symbol"] == "XAUUSDm"
    assert xau_decs[0]["runner_id"] == "hanzo"
    assert xau_decs[0]["direction"] == "BUY"

    # Verifikasi database ai_decisions_btc.db: HANYA ada BTCUSDm
    btc_decs = ai_advisor.get_recent_ai_decisions(symbol="BTCUSDm")
    assert len(btc_decs) == 1
    assert btc_decs[0]["symbol"] == "BTCUSDm"
    assert btc_decs[0]["runner_id"] == "btc_hanzo"
    assert btc_decs[0]["direction"] == "SELL"

    # Verifikasi unified database: memuat kedua keputusan
    unified_decs = ai_advisor.get_recent_ai_decisions()
    assert len(unified_decs) == 2
    symbols = {d["symbol"] for d in unified_decs}
    assert symbols == {"XAUUSDm", "BTCUSDm"}
