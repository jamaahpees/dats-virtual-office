import logging
from typing import Tuple, Dict, Any, Optional
from src.core.config import TradingSettings
from src.execution.position_tracker import MemecoinPosition

logger = logging.getLogger(__name__)

class ExitStrategyEngine:
    """Evaluates TP ladders, Trailing Stops, Hard Stops, and Emergency Exits"""

    def __init__(self, settings: TradingSettings):
        self.settings = settings

    def evaluate_exit(
        self,
        position: MemecoinPosition,
        current_price: float,
        current_liquidity_usd: Optional[float] = None,
        initial_liquidity_usd: Optional[float] = None
    ) -> Tuple[bool, str, float]:
        """
        Evaluate if a position should trigger an exit action.
        Returns: (should_exit: bool, action_type: str, sell_portion_pct: float)
        action_type can be: "TAKE_PROFIT", "STOP_LOSS", "TRAILING_STOP", "EMERGENCY_EXIT", "NONE"
        sell_portion_pct: percentage of CURRENT remaining tokens to sell (0.0 to 100.0)
        """
        # Update price and high-water mark
        position.current_price = current_price
        if current_price > position.highest_price:
            position.highest_price = current_price

        pnl_pct = position.current_pnl_pct
        drawdown_pct = position.drawdown_from_peak_pct

        # 1. EMERGENCY EXIT CHECK: Liquidity Drain
        if initial_liquidity_usd and current_liquidity_usd:
            liq_drop_pct = ((initial_liquidity_usd - current_liquidity_usd) / initial_liquidity_usd) * 100.0
            if liq_drop_pct >= self.settings.emergency_liquidity_drain_pct:
                return True, f"EMERGENCY_EXIT: Liquidity drained by {liq_drop_pct:.1f}%", 100.0

        # 2. HARD STOP LOSS
        initial_sl = self.settings.stop_loss.initial_stop_loss_pct # e.g. -15.0
        if pnl_pct <= initial_sl:
            return True, f"STOP_LOSS: Breached initial stop {initial_sl}% (PnL: {pnl_pct:.2f}%)", 100.0

        # 3. TRAILING STOP LOSS
        ts_cfg = self.settings.stop_loss.trailing_stop
        if ts_cfg.enabled:
            # Activate trailing stop once threshold profit is reached
            if pnl_pct >= ts_cfg.activation_gain_pct and not position.trailing_stop_active:
                position.trailing_stop_active = True
                logger.info(f"[{position.symbol}] Trailing Stop ACTIVATED at +{pnl_pct:.1f}% gain!")

            if position.trailing_stop_active:
                if drawdown_pct >= ts_cfg.callback_pct:
                    return True, f"TRAILING_STOP: Pulled back {drawdown_pct:.1f}% from peak ${position.highest_price:.6f}", 100.0

        # 4. TAKE PROFIT LADDER
        for i, tp_level in enumerate(self.settings.take_profit_levels):
            if i not in position.take_profit_hits and pnl_pct >= tp_level.gain_pct:
                position.take_profit_hits.append(i)
                return True, f"TAKE_PROFIT: Hit Level {i+1} (+{tp_level.gain_pct:.0f}%)", tp_level.sell_pct

        return False, "HOLDING", 0.0
