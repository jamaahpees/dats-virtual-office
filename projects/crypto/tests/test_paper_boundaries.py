import asyncio
import base58
from types import SimpleNamespace
from solders.keypair import Keypair

from src.arbitrage.executor import SolanaArbitrageExecutor
from src.core.config import BotSettings
from src.core.wallet import SolanaWallet


def test_paper_mode_does_not_load_private_key():
    key = base58.b58encode(bytes(Keypair())).decode()

    wallet = SolanaWallet(private_key_b58=key, allow_private_key=False)

    assert wallet.is_loaded is False
    assert wallet.pubkey_str == "Simulated_Wallet_Pubkey"


def test_live_adapter_is_disabled_by_default():
    settings = BotSettings()

    assert settings.paper_trading is True
    assert settings.live_adapter_enabled is False


def test_paper_arbitrage_is_not_reported_as_confirmed():
    result = asyncio.run(SolanaArbitrageExecutor(is_paper=True).execute_arbitrage(
        {"token": "SOL", "buy_venue": "a", "sell_venue": "b", "net_profit_sol": 0.01}
    ))

    assert result["status"] == "simulated"
    assert "jito_bundle_id" not in result


def test_arbitrage_without_quant_evidence_is_blocked_and_recorded():
    from src.bot import SolanaQuantBot
    from src.quant.safeguard_policy import SafeguardLedger, SafeguardPolicy

    class Paper:
        balance_sol = 5.0

    bot = SolanaQuantBot.__new__(SolanaQuantBot)
    bot.safeguard_policy = SafeguardPolicy()
    bot.safeguard_ledger = SafeguardLedger()
    bot.config = SimpleNamespace(bot=SimpleNamespace(paper_trading=True))
    bot.paper_trader = Paper()
    bot.arb_profit_sol = 0.0
    bot.recent_arbs = [{
        "mint": "mint-a", "token": "A", "buy_venue": "A", "sell_venue": "B",
        "net_profit_sol": 0.2, "net_spread_pct": 2.0,
    }]
    bot.log = lambda *args, **kwargs: None

    result = bot.execute_arbitrage("mint-a")

    assert result["status"] == "blocked"
    assert bot.paper_trader.balance_sol == 5.0
    assert bot.arb_profit_sol == 0.0
    decision = bot.safeguard_ledger.snapshot(1)[0]
    assert decision["action"] == "arb.manual"
    assert decision["eligible"] is False
    assert "price_sources_required" in decision["reasons"]


def test_arbitrage_with_complete_paper_evidence_is_simulated():
    from src.bot import SolanaQuantBot
    from src.quant.safeguard_policy import SafeguardLedger, SafeguardPolicy

    class Paper:
        balance_sol = 5.0

    now = __import__("time").time()
    bot = SolanaQuantBot.__new__(SolanaQuantBot)
    bot.safeguard_policy = SafeguardPolicy()
    bot.safeguard_ledger = SafeguardLedger()
    bot.config = SimpleNamespace(bot=SimpleNamespace(paper_trading=True))
    bot.paper_trader = Paper()
    bot.arb_profit_sol = 0.0
    bot.recent_arbs = [{
        "mint": "mint-a", "token": "A", "buy_venue": "A", "sell_venue": "B",
        "net_profit_sol": 0.01, "expected_net_return_pct": 2.0, "total_cost_pct": 0.5,
        "confidence": 0.85, "slippage_pct": 0.2, "price_impact_pct": 0.2,
        "daily_drawdown_pct": 0.5, "risk_pct": 0.3, "simulation_ok": True,
        "prices": [
            {"source": "pool-a", "price": 100.0, "timestamp": now - 1},
            {"source": "pool-b", "price": 100.2, "timestamp": now - 2},
        ],
    }]
    bot.log = lambda *args, **kwargs: None

    result = bot.execute_arbitrage("mint-a")

    assert result["status"] == "simulated"
    assert bot.paper_trader.balance_sol == 5.01
    assert bot.arb_profit_sol == 0.01
    assert bot.safeguard_ledger.snapshot(1)[0]["eligible"] is True


def test_nonpositive_arbitrage_profit_records_only_final_block_decision():
    from src.bot import SolanaQuantBot
    from src.quant.safeguard_policy import SafeguardLedger, SafeguardPolicy

    now = __import__("time").time()
    bot = SolanaQuantBot.__new__(SolanaQuantBot)
    bot.safeguard_policy = SafeguardPolicy()
    bot.safeguard_ledger = SafeguardLedger()
    bot.config = SimpleNamespace(bot=SimpleNamespace(paper_trading=True))
    bot.paper_trader = SimpleNamespace(balance_sol=5.0)
    bot.arb_profit_sol = 0.0
    bot.recent_arbs = [{
        "mint": "mint-zero", "net_profit_sol": 0, "expected_net_return_pct": 2.0,
        "total_cost_pct": 0.5, "confidence": 0.85, "slippage_pct": 0.2,
        "price_impact_pct": 0.2, "daily_drawdown_pct": 0.5, "risk_pct": 0.3,
        "simulation_ok": True,
        "prices": [
            {"source": "pool-a", "price": 100.0, "timestamp": now - 1},
            {"source": "pool-b", "price": 100.2, "timestamp": now - 2},
        ],
    }]
    bot.log = lambda *args, **kwargs: None

    result = bot.execute_arbitrage("mint-zero")

    assert result["status"] == "blocked"
    decisions = bot.safeguard_ledger.snapshot(10)
    assert len(decisions) == 1
    assert decisions[0]["eligible"] is False
    assert "net_profit_not_positive" in decisions[0]["reasons"]
    assert bot.paper_trader.balance_sol == 5.0
