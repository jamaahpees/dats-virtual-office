import math
from typing import Dict, Any, List

class QuantMicrostructureMetrics:
    """Calculates order flow imbalance, velocity, volume momentum, and liquidity metrics.

    Weight fix (2026-09-18): previous weights summed to 0.80, causing systematic
    under-scoring.  New weights sum to exactly 1.00.  vol_acceleration replaced by
    bonding-curve velocity_score which is actually available from pre-launch data.
    """

    @staticmethod
    def calculate_order_flow_imbalance(buys: int, sells: int,
                                       buy_vol: float = 0.0,
                                       sell_vol: float = 0.0) -> float:
        """Normalized Order Flow Imbalance in [-1.0, 1.0].
        Uses volume-weighted version when volumes are available, otherwise count-based.
        """
        total_vol = buy_vol + sell_vol
        if total_vol > 0:
            return (buy_vol - sell_vol) / total_vol
        total_tx = buys + sells
        return ((buys - sells) / total_tx) if total_tx > 0 else 0.0

    @staticmethod
    def calculate_velocity_score(bonding_curve_pct: float, age_minutes: float) -> float:
        """Score how fast the bonding curve is filling.

        velocity = bc_pct / age_min  (%/minute)
        5 %/min → score 100.  Very high velocity (>15 %/min) gets capped at 100
        but is also flagged as potential bot activity upstream.
        """
        if age_minutes <= 0:
            return 50.0
        velocity = bonding_curve_pct / age_minutes   # %/minute
        score = min(100.0, velocity * 20.0)           # 5%/min = 100
        return round(max(0.0, score), 1)

    @staticmethod
    def calculate_liquidity_depth_score(liquidity_usd: float,
                                         market_cap_usd: float) -> float:
        """Liq/MC ratio scoring.  Optimal 20-60% of market cap in liquidity.

        <5%  → extreme rug/slippage risk
        5-20%  → low, growing score
        20-60% → optimal band → 70-100
        >60%   → over-collateralised → score decreases
        """
        if market_cap_usd <= 0 or liquidity_usd <= 0:
            return 0.0
        ratio = liquidity_usd / market_cap_usd
        if ratio < 0.05:
            return max(10.0, (ratio / 0.05) * 40.0)
        elif ratio < 0.20:
            return 40.0 + (ratio - 0.05) / 0.15 * 30.0   # 40→70
        elif ratio <= 0.60:
            # peak at ratio=0.35 → 100, fall off toward edges
            deviation = abs(ratio - 0.35)
            return round(max(70.0, 100.0 - deviation * 150.0), 1)
        else:
            return 50.0

    @staticmethod
    def calculate_holder_hhi_concentration(top10_pct: float) -> float:
        """Holder Distribution Health Score (0-100).  Lower concentration = higher score."""
        if top10_pct >= 50.0:
            return 0.0
        if top10_pct <= 15.0:
            return 100.0
        return round(100.0 - ((top10_pct - 15.0) / 35.0 * 100.0), 1)

    @classmethod
    def evaluate_quant_score(cls, token: Dict[str, Any],
                              weights: Dict[str, float]) -> Dict[str, Any]:
        """Synthesize multi-factor quantitative score [0.0 - 100.0].

        New weights (sum = 1.00):
          order_flow_imbalance  0.30   (buy-sell pressure)
          velocity_score        0.25   (bonding curve momentum, replaces accel)
          liquidity_depth_ratio 0.25   (liq/mc health)
          holder_distribution   0.20   (concentration risk)
        """
        txns_5m = token.get("txns_5m", {})
        buys = int(txns_5m.get("buys", 10))
        sells = int(txns_5m.get("sells", 5))

        # --- OFI: always use count-based (volume not available for pre-launch) ---
        ofi = cls.calculate_order_flow_imbalance(buys, sells)
        ofi_score = round(min(100.0, max(0.0, (ofi + 1.0) / 2.0 * 100.0)), 1)

        # --- Velocity (bonding curve speed) replaces accel_score ---
        bc_pct   = float(token.get("bonding_curve_pct") if token.get("bonding_curve_pct") is not None else 0.0)
        age_min  = float(token.get("age_minutes") if token.get("age_minutes") is not None else 1.0)
        velocity_score = cls.calculate_velocity_score(bc_pct, age_min)

        # --- Holder concentration ---
        top10_val = token.get("top10_holder_pct")
        top10 = float(top10_val if top10_val is not None else 20.0)
        holder_score = cls.calculate_holder_hhi_concentration(top10)

        # --- Liquidity depth ---
        liq_usd = float(token.get("liquidity_usd") if token.get("liquidity_usd") is not None else 10_000.0)
        mc_usd = float(token.get("market_cap_usd") if token.get("market_cap_usd") is not None else 50_000.0)
        liq_score = cls.calculate_liquidity_depth_score(liq_usd, mc_usd)

        # Weights — fall back to hard-coded corrected values so old configs don't break
        w_ofi    = weights.get("order_flow_imbalance",  0.30)
        w_vel    = weights.get("velocity_score",         0.25)
        w_liq    = weights.get("liquidity_depth_ratio",  0.25)
        w_holder = weights.get("holder_distribution",    0.20)

        total_quant = (
            ofi_score      * w_ofi   +
            velocity_score * w_vel   +
            liq_score      * w_liq   +
            holder_score   * w_holder
        )

        return {
            "total_quant_score":     round(total_quant, 1),
            "order_flow_imbalance":  round(ofi, 4),          # float, not string
            "ofi_score":             ofi_score,
            "velocity":              round(bc_pct / max(age_min, 0.1), 3),
            "velocity_score":        velocity_score,
            "holder_score":          round(holder_score, 1),
            "liquidity_depth_score": round(liq_score, 1),
        }
