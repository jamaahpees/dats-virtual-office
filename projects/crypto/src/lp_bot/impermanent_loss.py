import math
from typing import Dict, Any

class ImpermanentLossCalculator:
    """Calculates Impermanent Loss for Standard AMM (x*y=k) and Concentrated Liquidity (CLMM/DLMM)"""

    @staticmethod
    def calculate_standard_il(price_ratio: float) -> float:
        """
        Standard Uniswap v2 / Raydium CPMM IL:
        IL = (2 * sqrt(k) / (1 + k)) - 1, where k = P_current / P_entry
        Returns negative percentage (e.g. -0.057 for -5.7%)
        """
        if price_ratio <= 0:
            return -1.0
        sqrt_k = math.sqrt(price_ratio)
        il = (2.0 * sqrt_k / (1.0 + price_ratio)) - 1.0
        return il * 100.0 # percentage

    @staticmethod
    def calculate_clmm_il(entry_price: float, current_price: float, lower_price: float, upper_price: float) -> float:
        """
        Concentrated Liquidity (Raydium CLMM / Meteora DLMM) Impermanent Loss:
        Amplified IL based on narrow range factor L.
        """
        if entry_price <= 0 or current_price <= 0 or lower_price >= upper_price:
            return 0.0

        p_a = lower_price
        p_b = upper_price
        p_0 = entry_price
        p_t = current_price

        # Outside range check
        p_t_clamped = max(p_a, min(p_t, p_b))

        # Value if held (HODL)
        sqrt_p0 = math.sqrt(p_0)
        sqrt_pa = math.sqrt(p_a)
        sqrt_pb = math.sqrt(p_b)

        # Base liquidity tokens
        x0 = (sqrt_pb - sqrt_p0) / (sqrt_p0 * sqrt_pb) if sqrt_p0 < sqrt_pb else 0.0
        y0 = (sqrt_p0 - sqrt_pa) if sqrt_p0 > sqrt_pa else 0.0
        v_hold = (x0 * p_t) + y0

        if v_hold <= 0:
            return 0.0

        # Current LP value
        sqrt_pt = math.sqrt(p_t_clamped)
        xt = (sqrt_pb - sqrt_pt) / (sqrt_pt * sqrt_pb) if sqrt_pt < sqrt_pb else 0.0
        yt = (sqrt_pt - sqrt_pa) if sqrt_pt > sqrt_pa else 0.0
        v_lp = (xt * p_t) + yt

        il_pct = ((v_lp - v_hold) / v_hold) * 100.0
        return min(0.0, il_pct)

    @classmethod
    def evaluate_position_health(
        cls,
        entry_price: float,
        current_price: float,
        lower_price: float,
        upper_price: float,
        fees_earned_usd: float,
        initial_deposit_usd: float
    ) -> Dict[str, Any]:
        """
        Evaluate net profit of LP position:
        Net Yield = (Fees - |IL|) / Deposit
        """
        il_pct = cls.calculate_clmm_il(entry_price, current_price, lower_price, upper_price)
        il_loss_usd = abs(il_pct / 100.0) * initial_deposit_usd
        net_profit_usd = fees_earned_usd - il_loss_usd
        net_roi_pct = (net_profit_usd / initial_deposit_usd * 100.0) if initial_deposit_usd > 0 else 0.0
        is_in_range = lower_price <= current_price <= upper_price

        return {
            "current_price": current_price,
            "is_in_range": is_in_range,
            "il_pct": round(il_pct, 2),
            "il_loss_usd": round(il_loss_usd, 2),
            "fees_earned_usd": round(fees_earned_usd, 2),
            "net_profit_usd": round(net_profit_usd, 2),
            "net_roi_pct": round(net_roi_pct, 2),
            "healthy": net_profit_usd >= 0 and is_in_range
        }
