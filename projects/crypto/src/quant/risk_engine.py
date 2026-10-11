import math
from typing import Dict, Any

class QuantRiskEngine:
    """Calculates risk-adjusted position sizing and portfolio exposure limits"""

    @staticmethod
    def calculate_position_size_sol(
        wallet_balance_sol: float,
        base_amount_sol: float,
        quant_score: float,
        confidence: float,
        max_positions: int = 5,
        current_open_positions: int = 0
    ) -> float:
        """
        Determines position size based on balance, quant conviction, and open risk.
        """
        if current_open_positions >= max_positions:
            return 0.0

        if wallet_balance_sol <= 0.05:
            return 0.0

        # Max allocation per trade is 15% of bankroll or base_amount_sol
        bankroll_cap = wallet_balance_sol * 0.15
        target_size = min(base_amount_sol, bankroll_cap)

        # Scale by quant conviction (score between 70 and 100)
        conviction_mult = max(0.5, min(1.5, (quant_score / 80.0) * confidence))
        final_size = target_size * conviction_mult

        # Ensure we leave enough SOL for transaction fees & rent
        reserve_sol = 0.03
        max_available = max(0.0, wallet_balance_sol - reserve_sol)

        return round(min(final_size, max_available), 3)
