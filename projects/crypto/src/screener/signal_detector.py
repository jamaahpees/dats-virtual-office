import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger(__name__)

class SignalDetector:
    """Detects volume surges, momentum breakouts, and buy/sell pressure imbalances"""

    @staticmethod
    def evaluate_momentum(token_data: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
        """
        Evaluate token momentum and transaction activity.
        Returns: (momentum_score: 0.0 - 100.0, breakdown: dict)
        """
        txns_5m = token_data.get("txns_5m", {})
        buys_5m = txns_5m.get("buys", 0)
        sells_5m = txns_5m.get("sells", 0)
        total_txns = buys_5m + sells_5m

        buy_sell_ratio = (buys_5m / sells_5m) if sells_5m > 0 else (2.5 if buys_5m > 0 else 1.0)

        volume_5m = token_data.get("volume_5m", 0.0)
        volume_1h = token_data.get("volume_1h", 0.0)
        expected_5m_vol = (volume_1h / 12.0) if volume_1h > 0 else 1.0

        # Volume acceleration: is 5m volume significantly higher than the 5m average of the past hour?
        vol_acceleration = (volume_5m / expected_5m_vol) if expected_5m_vol > 0 else 1.0

        price_change_5m = token_data.get("price_change_5m", 0.0)
        liquidity = token_data.get("liquidity_usd", 0.0)
        market_cap = token_data.get("market_cap_usd", 1.0)
        liq_mc_ratio = (liquidity / market_cap) if market_cap > 0 else 0.0

        # Weighted scoring components
        # 1. Buy pressure score (0 - 30)
        buy_score = min(30.0, (buy_sell_ratio / 2.0) * 30.0) if buy_sell_ratio >= 1.0 else 0.0

        # 2. Volume surge score (0 - 30)
        surge_score = min(30.0, (vol_acceleration / 2.5) * 30.0) if vol_acceleration >= 1.0 else 10.0

        # 3. Transaction velocity (0 - 20)
        velocity_score = min(20.0, (total_txns / 30.0) * 20.0)

        # 4. Liquidity backing (0 - 20)
        # Optimal liq/mc ratio for healthy memecoins is 10% - 25%
        liq_score = 20.0 if (0.08 <= liq_mc_ratio <= 0.35) else (10.0 if liq_mc_ratio > 0.04 else 0.0)

        total_score = round(buy_score + surge_score + velocity_score + liq_score, 1)

        breakdown = {
            "buy_sell_ratio": round(buy_sell_ratio, 2),
            "total_txns_5m": total_txns,
            "volume_5m_usd": round(volume_5m, 2),
            "vol_acceleration": round(vol_acceleration, 2),
            "price_change_5m_pct": round(price_change_5m, 2),
            "liquidity_mc_ratio": round(liq_mc_ratio, 3),
            "momentum_score": total_score
        }

        return total_score, breakdown
