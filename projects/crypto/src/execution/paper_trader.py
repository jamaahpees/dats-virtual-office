import time
import datetime
import logging
from typing import Dict, List, Any, Optional
from src.core.config import AppConfig
from src.execution.position_tracker import MemecoinPosition
from src.execution.exit_strategy import ExitStrategyEngine
from src.quant.safeguard_policy import SafeguardPolicy, SafeguardLedger

logger = logging.getLogger(__name__)

SOL_PRICE_USD = 180.0  # Used for USD conversion

def _extract_sell_type(close_reason: str) -> str:
    """Parse raw close_reason string into a clean sell type label."""
    r = close_reason.upper()
    if r.startswith("TAKE_PROFIT"):
        for lvl, label in [("LEVEL 1", "TP1"), ("LEVEL 2", "TP2"), ("LEVEL 3", "TP3")]:
            if lvl in r:
                return label
        return "TP1"
    if r.startswith("TRAILING"):
        return "TRAILING"
    if r.startswith("EMERGENCY"):
        return "EMERGENCY"
    return "STOP"


class PaperTrader:
    """Zero-Risk Simulator for Solana Memecoins with Realistic Execution & Analytics"""

    def __init__(
        self,
        config: AppConfig,
        initial_sol_balance: float = 5.0,
        db=None,
        safeguard_policy: Optional[SafeguardPolicy] = None,
        safeguard_ledger: Optional[SafeguardLedger] = None,
    ):
        self.config = config
        self.balance_sol = initial_sol_balance
        self.initial_balance = initial_sol_balance
        self.positions: Dict[str, MemecoinPosition] = {}
        self.closed_trades: List[Dict[str, Any]] = []
        self.exit_engine = ExitStrategyEngine(config.trading)
        self.db = db  # Optional ScanDatabaseRepository for trade persistence
        self.safeguard_policy = safeguard_policy
        self.safeguard_ledger = safeguard_ledger
        self.last_safeguard_decision: Optional[Dict[str, Any]] = None

    @property
    def total_realized_profit_sol(self) -> float:
        return sum(t.get("profit_sol", 0.0) for t in self.closed_trades)

    @property
    def win_rate_pct(self) -> float:
        if not self.closed_trades:
            return 0.0
        wins = sum(1 for t in self.closed_trades if t.get("profit_sol", 0.0) > 0)
        return (wins / len(self.closed_trades)) * 100.0

    def open_position(
        self,
        token: Dict[str, Any],
        sol_amount: float,
        safeguard_event: Optional[Dict[str, Any]] = None,
    ) -> Optional[MemecoinPosition]:
        """Execute simulated buy"""
        if self.safeguard_policy:
            event = dict(safeguard_event or {})
            event.setdefault("mode", "paper" if self.config.bot.paper_trading else "live")
            event.setdefault("kind", "trade")
            event.setdefault("simulation_ok", True)
            event.setdefault(
                "risk_pct",
                (float(sol_amount) / max(self.balance_sol + float(sol_amount), 1e-9)) * 100.0,
            )
            result = self.safeguard_policy.evaluate(event)
            if self.safeguard_ledger:
                self.last_safeguard_decision = self.safeguard_ledger.record(
                    "trade.entry", result, subject=str(token.get("mint") or token.get("symbol") or "unknown")
                )
            if not result.eligible:
                logger.warning(
                    "[SAFEGUARD BLOCK] trade.entry %s: %s",
                    token.get("symbol") or token.get("mint") or "unknown",
                    ", ".join(result.reasons),
                )
                return None
        if self.balance_sol < sol_amount:
            logger.warning(f"Insufficient simulated SOL balance: {self.balance_sol:.3f} < {sol_amount}")
            return None

        self.balance_sol -= sol_amount
        mint = token.get("mint", "unknown_mint")
        entry_price = float(token.get("price_usd", 0.0001))
        # Estimate token amount assuming $180 / SOL
        sol_price_usd = 180.0
        tokens_bought = (sol_amount * sol_price_usd) / entry_price if entry_price > 0 else 1000000.0

        pos_id = f"pos_{token.get('symbol', 'MEME')}_{int(time.time())}"
        pos = MemecoinPosition(
            position_id=pos_id,
            mint=mint,
            symbol=token.get("symbol", "MEME"),
            name=token.get("name", "Solana Token"),
            dex=token.get("dex", "pumpfun"),
            entry_price=entry_price,
            current_price=entry_price,
            highest_price=entry_price,
            sol_invested=sol_amount,
            tokens_remaining=tokens_bought,
            initial_tokens=tokens_bought
        )
        self.positions[pos_id] = pos
        logger.info(f"[PAPER TRADING] BOUGHT {pos.symbol}: {sol_amount:.3f} SOL @ ${entry_price:.6f}")
        return pos

    def check_position_exits(self, current_prices: Dict[str, float]) -> List[Dict[str, Any]]:
        """Evaluate all open positions against exit strategy with updated prices"""
        actions_taken = []
        for pos_id, pos in list(self.positions.items()):
            if not pos.is_open:
                continue

            curr_price = current_prices.get(pos.mint, pos.current_price)
            should_exit, action_reason, sell_portion_pct = self.exit_engine.evaluate_exit(
                position=pos,
                current_price=curr_price
            )

            if should_exit:
                tokens_to_sell = pos.tokens_remaining * (sell_portion_pct / 100.0)
                sold_ratio = (tokens_to_sell / pos.initial_tokens) if pos.initial_tokens > 0 else 1.0
                sol_recovered = pos.sol_invested * sold_ratio * (curr_price / pos.entry_price if pos.entry_price > 0 else 1.0)
                sol_cost_basis = pos.sol_invested * sold_ratio
                net_profit_sol = sol_recovered - sol_cost_basis

                pos.tokens_remaining -= tokens_to_sell
                pos.realized_sol_profit += net_profit_sol
                self.balance_sol += sol_recovered

                action_info = {
                    "position_id": pos_id,
                    "symbol": pos.symbol,
                    "action": action_reason,
                    "sell_portion_pct": sell_portion_pct,
                    "price": curr_price,
                    "pnl_pct": pos.current_pnl_pct,
                    "net_profit_sol": round(net_profit_sol, 4),
                    "timestamp": time.time()
                }
                actions_taken.append(action_info)
                logger.info(f"[PAPER TRADING] {action_reason} on {pos.symbol}: Sold {sell_portion_pct:.0f}%, PnL {pos.current_pnl_pct:+.1f}% ({net_profit_sol:+.4f} SOL)")

                # If fully sold or < 1% remaining, close position
                if pos.tokens_remaining <= (pos.initial_tokens * 0.01) or sell_portion_pct >= 99.0:
                    pos.is_open = False
                    pos.close_reason = action_reason
                    close_ts = time.time()
                    close_dt = datetime.datetime.fromtimestamp(close_ts).strftime("%Y-%m-%d %H:%M:%S")
                    close_date = datetime.datetime.fromtimestamp(close_ts).strftime("%Y-%m-%d")
                    open_dt = datetime.datetime.fromtimestamp(pos.open_time).strftime("%Y-%m-%d %H:%M:%S")
                    sell_type = _extract_sell_type(action_reason)
                    profit_usd = round(pos.realized_sol_profit * SOL_PRICE_USD, 2)

                    trade_record = {
                        "symbol": pos.symbol,
                        "mint": pos.mint,
                        "dex": pos.dex,
                        "stage": "pre_launch" if pos.dex == "pumpfun" else "graduated",
                        "entry_price": pos.entry_price,
                        "exit_price": curr_price,
                        "entry_time": open_dt,
                        "exit_time": close_dt,
                        "date": close_date,
                        "sol_invested": pos.sol_invested,
                        "pnl_pct": round(pos.current_pnl_pct, 2),
                        "profit_sol": round(pos.realized_sol_profit, 4),
                        "profit_usd": profit_usd,
                        "sell_type": sell_type,
                        "close_reason": action_reason,
                        "narrative": "",
                        "sol_price_at_exit": SOL_PRICE_USD,
                        "time": close_ts
                    }
                    self.closed_trades.append(trade_record)

                    if self.db:
                        try:
                            self.db.save_trade(trade_record)
                        except Exception as db_err:
                            logger.debug(f"Trade persist error: {db_err}")

        return actions_taken

    def get_summary(self) -> Dict[str, Any]:
        open_pos = [p.to_dict() for p in self.positions.values() if p.is_open]
        unrealized_sol = sum(p.current_position_value_sol - (p.sol_invested * (p.tokens_remaining / p.initial_tokens)) for p in self.positions.values() if p.is_open)

        return {
            "balance_sol": round(self.balance_sol, 4),
            "unrealized_sol": round(unrealized_sol, 4),
            "total_portfolio_sol": round(self.balance_sol + sum(p.current_position_value_sol for p in self.positions.values() if p.is_open), 4),
            "realized_profit_sol": round(self.total_realized_profit_sol, 4),
            "win_rate_pct": round(self.win_rate_pct, 1),
            "open_positions_count": len(open_pos),
            "total_trades_count": len(self.closed_trades),
            "open_positions": open_pos,
            "closed_trades": self.closed_trades[-10:]
        }
