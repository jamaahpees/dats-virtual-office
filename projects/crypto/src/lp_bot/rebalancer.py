from typing import Dict, Any, Tuple
import logging

logger = logging.getLogger(__name__)

class LPRebalancer:
    """Manages DLMM/CLMM price ranges, rebalancing conditions, and bin allocations"""

    @staticmethod
    def calculate_range(
        current_price: float,
        strategy: str = "curve",
        range_width_pct: float = 15.0,
        volatility_multiplier: float = 1.0
    ) -> Tuple[float, float]:
        """
        Calculate lower and upper price bounds adjusted for volatility and strategy.
        """
        effective_width = (range_width_pct / 100.0) * volatility_multiplier

        if strategy == "bid_ask":
            # Asymmetric: 60% downside buffer (bid), 40% upside (ask)
            lower_price = current_price * (1.0 - effective_width * 1.2)
            upper_price = current_price * (1.0 + effective_width * 0.8)
        elif strategy == "spot":
            # Wide uniform distribution
            lower_price = current_price * (1.0 - effective_width * 1.5)
            upper_price = current_price * (1.0 + effective_width * 1.5)
        else:
            # Concentrated curve
            lower_price = current_price * (1.0 - effective_width)
            upper_price = current_price * (1.0 + effective_width)

        return round(lower_price, 6), round(upper_price, 6)

    @staticmethod
    def should_rebalance(
        current_price: float,
        lower_price: float,
        upper_price: float,
        out_of_range_threshold_pct: float = 3.0
    ) -> Tuple[bool, str]:
        """
        Check if position needs rebalancing.
        Triggers if price is out of range, or within threshold of range boundaries.
        """
        if current_price <= 0 or lower_price >= upper_price:
            return False, "Invalid price or range"

        # Out of bounds
        if current_price < lower_price:
            return True, f"Price {current_price} dropped BELOW lower bound {lower_price}"
        if current_price > upper_price:
            return True, f"Price {current_price} exceeded UPPER bound {upper_price}"

        # Proximity to edges
        total_range = upper_price - lower_price
        dist_to_lower = (current_price - lower_price) / total_range * 100.0
        dist_to_upper = (upper_price - current_price) / total_range * 100.0

        if dist_to_lower < out_of_range_threshold_pct:
            return True, f"Price near lower bound ({dist_to_lower:.1f}% left in range)"
        if dist_to_upper < out_of_range_threshold_pct:
            return True, f"Price near upper bound ({dist_to_upper:.1f}% left in range)"

        return False, "In optimal range"
