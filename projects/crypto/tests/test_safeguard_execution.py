import asyncio
from pathlib import Path

from src.core.config import AppConfig
from src.execution.paper_trader import PaperTrader
from src.lp_bot.manager import SolanaLPManager
from src.quant.safeguard_policy import SafeguardLedger, SafeguardPolicy


def _eligible_event(now):
    return {
        "mode": "paper",
        "kind": "trade",
        "risk_pct": 0.3,
        "expected_net_return_pct": 2.0,
        "total_cost_pct": 0.5,
        "confidence": 0.85,
        "slippage_pct": 0.2,
        "price_impact_pct": 0.2,
        "daily_drawdown_pct": 0.5,
        "simulation_ok": True,
        "volatility_class": "stable",
        "prices": [
            {"source": "pool-a", "price": 100.0, "timestamp": now - 1},
            {"source": "pool-b", "price": 100.2, "timestamp": now - 2},
        ],
    }


def test_paper_trade_entry_blocks_missing_evidence_and_records_reason():
    ledger = SafeguardLedger()
    trader = PaperTrader(
        AppConfig(),
        safeguard_policy=SafeguardPolicy(),
        safeguard_ledger=ledger,
    )

    result = trader.open_position({"mint": "mint-a", "symbol": "A"}, 0.1)

    assert result is None
    assert trader.balance_sol == 5.0
    decision = ledger.snapshot(1)[0]
    assert decision["action"] == "trade.entry"
    assert decision["eligible"] is False
    assert "price_sources_required" in decision["reasons"]


def test_paper_trade_entry_accepts_only_eligible_event():
    ledger = SafeguardLedger()
    trader = PaperTrader(
        AppConfig(),
        safeguard_policy=SafeguardPolicy(),
        safeguard_ledger=ledger,
    )

    result = trader.open_position(
        {"mint": "mint-a", "symbol": "A", "price_usd": 1.0},
        0.1,
        safeguard_event=_eligible_event(__import__("time").time()),
    )

    assert result is not None
    assert trader.balance_sol == 4.9
    assert ledger.snapshot(1)[0]["eligible"] is True


def test_lp_entry_without_quant_evidence_stays_closed():
    ledger = SafeguardLedger()
    manager = SolanaLPManager(
        AppConfig(),
        rpc_manager=None,
        wallet=None,
        safeguard_policy=SafeguardPolicy(),
        safeguard_ledger=ledger,
    )

    result = asyncio.run(manager.open_position(
        "SOL-USDC",
        "sol-mint",
        "usdc-mint",
        100.0,
        180.0,
    ))

    assert result is None
    assert manager.positions == {}
    assert ledger.snapshot(1)[0]["action"] == "lp.entry"
    assert ledger.snapshot(1)[0]["eligible"] is False


def test_safeguard_ledger_persists_only_bounded_decision_metadata(tmp_path: Path):
    path = tmp_path / "safeguards.sqlite3"
    ledger = SafeguardLedger(max_entries=2, db_path=path)
    allowed = SafeguardPolicy().evaluate(_eligible_event(100.0), now=100.0)
    blocked = SafeguardPolicy().evaluate({}, now=101.0)

    ledger.record("trade.entry", allowed, subject="mint-a", now=100.0)
    ledger.record("arb.auto", blocked, subject="mint-b", now=101.0)
    ledger.record("lp.entry", blocked, subject="pool-c", now=102.0)

    restored = SafeguardLedger(max_entries=2, db_path=path)
    decisions = restored.snapshot(10)
    assert [item["action"] for item in decisions] == ["lp.entry", "arb.auto"]
    assert decisions[0]["eligible"] is False
    assert "eligible_event" not in decisions[0]
