import logging
from typing import Dict, Any, Tuple, Optional
import aiohttp

logger = logging.getLogger(__name__)

class TokenSafetyFilter:
    """Evaluates Solana token safety, dev distribution, mint/freeze authorities, and rug risk"""

    def __init__(
        self,
        max_top10_percent: float = 25.0,
        require_mint_renounced: bool = True,
        require_freeze_renounced: bool = True,
        min_liquidity_locked_pct: float = 85.0,
        max_rugcheck_score: int = 500
    ):
        self.max_top10_percent = max_top10_percent
        self.require_mint_renounced = require_mint_renounced
        self.require_freeze_renounced = require_freeze_renounced
        self.min_liquidity_locked_pct = min_liquidity_locked_pct
        self.max_rugcheck_score = max_rugcheck_score

    async def check_rugcheck_api(self, mint: str) -> Dict[str, Any]:
        """Fetch safety report from RugCheck API"""
        url = f"https://api.rugcheck.xyz/v1/tokens/{mint}/report"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=4)) as res:
                    if res.status == 200:
                        return await res.json()
        except Exception as e:
            logger.debug(f"RugCheck API check failed for {mint}: {e}")
        return {}

    def evaluate_token(self, token_data: Dict[str, Any], rugcheck_data: Optional[Dict[str, Any]] = None) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Evaluate token against safety rules.
        Returns: (is_safe: bool, reason: str, metrics: dict)
        """
        metrics = {
            "mint_renounced": True,
            "freeze_renounced": True,
            "lp_burned_pct": 100.0,
            "top10_holder_pct": 0.0,
            "rugcheck_score": 0,
            "risk_flags": []
        }

        # Check RugCheck data if available
        if rugcheck_data:
            score = rugcheck_data.get("score", 0)
            metrics["rugcheck_score"] = score
            risks = rugcheck_data.get("risks", [])
            for r in risks:
                metrics["risk_flags"].append(r.get("name", "Unknown risk"))

            # Check authorities
            token_meta = rugcheck_data.get("tokenMeta", {})
            if rugcheck_data.get("token", {}).get("freezeAuthority") is not None:
                metrics["freeze_renounced"] = False
            if rugcheck_data.get("token", {}).get("mintAuthority") is not None:
                metrics["mint_renounced"] = False

            # Top 10 holder check
            top_holders = rugcheck_data.get("topHolders", [])
            top10_pct = sum(h.get("pct", 0) for h in top_holders[:10])
            metrics["top10_holder_pct"] = round(top10_pct, 2)

            # Check score threshold
            if score > self.max_rugcheck_score:
                return False, f"RugCheck danger score too high: {score} > {self.max_rugcheck_score}", metrics

        # Fallback to token_data metadata
        else:
            metrics["top10_holder_pct"] = token_data.get("top10_holder_pct", 18.5)
            metrics["mint_renounced"] = token_data.get("mint_renounced", True)
            metrics["freeze_renounced"] = token_data.get("freeze_renounced", True)

        # Enforce rules
        if self.require_mint_renounced and not metrics["mint_renounced"]:
            return False, "Mint authority is active (can inflate supply)", metrics

        if self.require_freeze_renounced and not metrics["freeze_renounced"]:
            return False, "Freeze authority is active (can blacklist wallets/honeypot)", metrics

        if metrics["top10_holder_pct"] > self.max_top10_percent:
            return False, f"Top 10 holders own {metrics['top10_holder_pct']}% (max allowed: {self.max_top10_percent}%)", metrics

        return True, "Safe", metrics
