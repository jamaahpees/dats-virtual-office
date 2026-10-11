"""Uji unit untuk bot/ai_advisor.py, metrik R:R account_sync, dan endpoint AI di dashboard."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from bot import account_sync, ai_advisor
from dashboard.status_app import app


def test_get_next_open_code_format(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_state_file = tmp_path / "test_open_state.json"
    test_db_file = tmp_path / "test_decisions.db"
    monkeypatch.setattr(ai_advisor, "STATE_PATH", test_state_file)
    monkeypatch.setattr(ai_advisor, "DB_PATH", test_db_file)

    code1 = ai_advisor.get_next_open_code(increment=True)
    assert code1 == "OPEN-#001"
    code2 = ai_advisor.get_next_open_code(increment=True)
    assert code2 == "OPEN-#002"
    code_peek = ai_advisor.get_current_open_code()
    assert code_peek == "OPEN-#002"
    code3 = ai_advisor.get_next_open_code(increment=True)
    assert code3 == "OPEN-#003"


def test_record_ai_decision_and_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_json_cache = tmp_path / "test_cache.json"
    test_db_file = tmp_path / "test_decisions.db"
    test_state_file = tmp_path / "test_open_state.json"
    monkeypatch.setattr(ai_advisor, "JSON_CACHE_PATH", test_json_cache)
    monkeypatch.setattr(ai_advisor, "DB_PATH", test_db_file)
    monkeypatch.setattr(ai_advisor, "STATE_PATH", test_state_file)

    rec = ai_advisor.record_ai_decision(
        runner_id="day_trading_weighted",
        symbol="XAUUSDm",
        direction="BUY",
        prev_direction="FLAT",
        current_price=2650.0,
        sl=2640.0,
        tp=2670.0,
        rr_str="1:2.00",
        tech_score=0.85,
        fund_score=0.10,
        order_block_info="Order Block H4 Support di 2,642.00",
        news_headline="CPI sesuai ekspektasi",
        ticket=998877,
        use_ai_api=False,
    )

    assert rec["open_code"] == "OPEN-#001"
    assert rec["transition"] == "FLAT ➔ BUY"
    assert rec["direction"] == "BUY"
    assert "2,650" in rec["ai_comment"]
    assert "1:2.00" in rec["ai_comment"]

    recent = ai_advisor.get_recent_ai_decisions(limit=10)
    assert len(recent) >= 1
    assert recent[0]["open_code"] == "OPEN-#001"
    assert recent[0]["ticket"] == 998877


def test_compute_position_rr_metrics_buy():
    # BUY: open=2650, sl=2640, tp=2670, current=2655, vol=0.01, contract_size=100
    metrics = account_sync.compute_position_rr_metrics(
        type_name="BUY",
        price_open=2650.0,
        price_current=2655.0,
        sl=2640.0,
        tp=2670.0,
        volume=0.01,
        contract_size=100.0,
    )
    assert metrics["sl_dist"] == 10.0
    assert metrics["tp_dist"] == 20.0
    assert metrics["rr_str"] == "1:2.00"
    # est_sl_loss = 10.0 * 100 * 0.01 = 10.0 USD
    assert metrics["est_sl_loss"] == 10.0
    # est_tp_profit = 20.0 * 100 * 0.01 = 20.0 USD
    assert metrics["est_tp_profit"] == 20.0
    # progress ke TP = (2655 - 2650) / 20.0 * 100% = 25.0%
    assert metrics["progress_tp_pct"] == 25.0


def test_compute_position_rr_metrics_sell():
    # SELL: open=2650, sl=2660, tp=2630, current=2640, vol=0.02, contract_size=100
    metrics = account_sync.compute_position_rr_metrics(
        type_name="SELL",
        price_open=2650.0,
        price_current=2640.0,
        sl=2660.0,
        tp=2630.0,
        volume=0.02,
        contract_size=100.0,
    )
    assert metrics["sl_dist"] == 10.0
    assert metrics["tp_dist"] == 20.0
    assert metrics["rr_str"] == "1:2.00"
    # est_sl_loss = 10.0 * 100 * 0.02 = 20.0 USD
    assert metrics["est_sl_loss"] == 20.0
    # est_tp_profit = 20.0 * 100 * 0.02 = 40.0 USD
    assert metrics["est_tp_profit"] == 40.0
    # progress ke TP = (2650 - 2640) / 20.0 * 100% = 50.0%
    assert metrics["progress_tp_pct"] == 50.0


def test_dashboard_ai_and_equity_endpoints():
    client = app.test_client()

    # 1. Equity curve endpoint
    res_eq = client.get("/api/equity-curve")
    assert res_eq.status_code == 200
    data_eq = res_eq.get_json()
    assert "available" in data_eq

    # 2. AI Decision logs endpoint
    res_ai = client.get("/api/ai-decision-logs?limit=5")
    assert res_ai.status_code == 200
    data_ai = res_ai.get_json()
    assert isinstance(data_ai, list)

    # 3. Trigger AI analysis endpoint
    res_trig = client.post("/api/ai-trigger-analysis")
    assert res_trig.status_code == 200
    data_trig = res_trig.get_json()
    assert data_trig.get("success") is True
    assert "record" in data_trig
