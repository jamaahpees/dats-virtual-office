import asyncio
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime

from src.core.config import LPBotSettings, AppConfig
from src.core.solana_client import SolanaRPCManager
from src.core.wallet import SolanaWallet
from src.lp_bot.impermanent_loss import ImpermanentLossCalculator
from src.lp_bot.rebalancer import LPRebalancer
from src.lp_bot.pool_screener import LPPoolScreener
from src.quant.safeguard_policy import SafeguardPolicy, SafeguardLedger

logger = logging.getLogger(__name__)

@dataclass
class LPPosition:
    position_id: str
    pair_name: str
    protocol: str # "meteora_dlmm" or "raydium_clmm"
    token_a_mint: str
    token_b_mint: str
    entry_price: float
    current_price: float
    lower_price: float
    upper_price: float
    initial_deposit_usd: float
    current_value_usd: float
    fees_earned_usd: float = 0.0
    status: str = "active" # active | rebalancing | closed
    strategy: str = "curve"
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_rebalanced: datetime = field(default_factory=datetime.utcnow)

class SolanaLPManager:
    """Automated Liquidity Provider Engine for Solana (Meteora DLMM & Raydium CLMM)"""
    def __init__(
        self,
        config: AppConfig,
        rpc_manager: SolanaRPCManager,
        wallet: SolanaWallet,
        safeguard_policy: Optional[SafeguardPolicy] = None,
        safeguard_ledger: Optional[SafeguardLedger] = None,
    ):
        self.config = config
        self.settings: LPBotSettings = config.lp_bot
        self.rpc_manager = rpc_manager
        self.wallet = wallet
        self.safeguard_policy = safeguard_policy
        self.safeguard_ledger = safeguard_ledger
        self.last_safeguard_decision: Optional[Dict[str, Any]] = None
        self.positions: Dict[str, LPPosition] = {}
        self.is_paper = config.bot.paper_trading
        self.pool_screener = LPPoolScreener(
            min_fee_apr_pct=35.0,
            min_vol_tvl_ratio=0.8
        )

    async def open_position(
        self,
        pair_name: str,
        token_a_mint: str,
        token_b_mint: str,
        deposit_usd: float,
        current_price: float,
        strategy: str = "curve",
        range_width_pct: float = 15.0,
        safeguard_event: Optional[Dict[str, Any]] = None,
    ) -> Optional[LPPosition]:
        """Create a new concentrated liquidity LP position"""
        if self.safeguard_policy:
            event = dict(safeguard_event or {})
            event.setdefault("mode", "paper" if self.is_paper else "live")
            event.setdefault("kind", "lp")
            event.setdefault("simulation_ok", True)
            result = self.safeguard_policy.evaluate(event)
            if self.safeguard_ledger:
                self.last_safeguard_decision = self.safeguard_ledger.record(
                    "lp.entry", result, subject=pair_name
                )
            if not result.eligible:
                logger.warning(
                    "[SAFEGUARD BLOCK] lp.entry %s: %s",
                    pair_name,
                    ", ".join(result.reasons),
                )
                return None
        lower_price, upper_price = LPRebalancer.calculate_range(
            current_price=current_price,
            strategy=strategy,
            range_width_pct=range_width_pct
        )
        pos_id = f"lp_{pair_name}_{int(datetime.utcnow().timestamp())}"
        pos = LPPosition(
            position_id=pos_id,
            pair_name=pair_name,
            protocol=self.settings.protocol,
            token_a_mint=token_a_mint,
            token_b_mint=token_b_mint,
            entry_price=current_price,
            current_price=current_price,
            lower_price=lower_price,
            upper_price=upper_price,
            initial_deposit_usd=deposit_usd,
            current_value_usd=deposit_usd,
            strategy=strategy
        )
        self.positions[pos_id] = pos
        logger.info(
            f"[LP BOT] Opened position {pos_id} on {pair_name}: Range [{lower_price} - {upper_price}], Deposit ${deposit_usd}"
        )
        return pos

    async def update_market_price(self, pair_name: str, current_price: float, simulated_fee_increment: float = 0.0):
        """Update price for all active positions of a pair and check health & rebalance triggers"""
        for pos in self.positions.values():
            if pos.pair_name == pair_name and pos.status == "active":
                pos.current_price = current_price
                pos.fees_earned_usd += simulated_fee_increment

                health = ImpermanentLossCalculator.evaluate_position_health(
                    entry_price=pos.entry_price,
                    current_price=pos.current_price,
                    lower_price=pos.lower_price,
                    upper_price=pos.upper_price,
                    fees_earned_usd=pos.fees_earned_usd,
                    initial_deposit_usd=pos.initial_deposit_usd
                )

                # Check impermanent loss stop trigger
                if abs(health["il_pct"]) > self.settings.max_tolerated_il_pct:
                    logger.warning(
                        f"[LP RISK] Position {pos.position_id} exceeded max IL: {health['il_pct']}% > {self.settings.max_tolerated_il_pct}%. Triggering emergency exit!"
                    )
                    await self.close_position(pos.position_id, reason=f"Max IL breached ({health['il_pct']}%)")
                    continue

                # Check auto-rebalance trigger
                if self.settings.auto_rebalance_enabled:
                    needs_rebal, reason = LPRebalancer.should_rebalance(
                        current_price=current_price,
                        lower_price=pos.lower_price,
                        upper_price=pos.upper_price,
                        out_of_range_threshold_pct=self.settings.out_of_range_threshold_pct
                    )
                    if needs_rebal:
                        logger.info(f"[LP REBALANCE] Triggering rebalance for {pos.position_id}: {reason}")
                        await self.rebalance_position(pos.position_id)

    async def rebalance_position(self, position_id: str):
        """Adjust range to center around current market price and compound accrued fees"""
        pos = self.positions.get(position_id)
        if not pos or pos.status != "active":
            return

        pos.status = "rebalancing"
        new_lower, new_upper = LPRebalancer.calculate_range(
            current_price=pos.current_price,
            strategy=pos.strategy
        )

        # Compound fees if enabled
        if self.settings.auto_compound and pos.fees_earned_usd >= self.settings.min_unclaimed_fees_usd:
            logger.info(f"[LP COMPOUND] Compounding ${pos.fees_earned_usd:.2f} in fees into position principal.")
            pos.initial_deposit_usd += pos.fees_earned_usd
            pos.fees_earned_usd = 0.0

        pos.entry_price = pos.current_price
        pos.lower_price = new_lower
        pos.upper_price = new_upper
        pos.last_rebalanced = datetime.utcnow()
        pos.status = "active"

        logger.info(
            f"[LP REBALANCE] Position {position_id} rebalanced! New range: [{new_lower} - {new_upper}]"
        )

    async def close_position(self, position_id: str, reason: str = "Manual close") -> Optional[Dict[str, Any]]:
        pos = self.positions.get(position_id)
        if not pos or pos.status == "closed":
            return None

        pos.status = "closed"
        health = ImpermanentLossCalculator.evaluate_position_health(
            entry_price=pos.entry_price,
            current_price=pos.current_price,
            lower_price=pos.lower_price,
            upper_price=pos.upper_price,
            fees_earned_usd=pos.fees_earned_usd,
            initial_deposit_usd=pos.initial_deposit_usd
        )
        logger.info(f"[LP BOT] Closed position {position_id} ({reason}). Final Net ROI: {health['net_roi_pct']}%")
        return health

    def get_all_positions_summary(self) -> List[Dict[str, Any]]:
        summaries = []
        for pos in self.positions.values():
            health = ImpermanentLossCalculator.evaluate_position_health(
                entry_price=pos.entry_price,
                current_price=pos.current_price,
                lower_price=pos.lower_price,
                upper_price=pos.upper_price,
                fees_earned_usd=pos.fees_earned_usd,
                initial_deposit_usd=pos.initial_deposit_usd
            )
            summaries.append({
                "id": pos.position_id,
                "pair": pos.pair_name,
                "protocol": pos.protocol,
                "status": pos.status,
                "entry": pos.entry_price,
                "current": pos.current_price,
                "range": f"[{pos.lower_price} - {pos.upper_price}]",
                "deposit": pos.initial_deposit_usd,
                "fees": pos.fees_earned_usd,
                "il_pct": health["il_pct"],
                "net_profit": health["net_profit_usd"],
                "roi_pct": health["net_roi_pct"],
                "in_range": health["is_in_range"]
            })
        return summaries

    async def scan_and_auto_enter_pools(
        self,
        deposit_per_pool_usd: float = 300.0,
        max_lp_positions: int = 4
    ) -> List[LPPosition]:
        """
        Screen Solana LP pools and automatically enter highest profit potential positions.
        Evaluates Fee APR, Volume/TVL velocity, and Impermanent Loss risk.
        """
        active_count = len([p for p in self.positions.values() if p.status == "active"])
        if active_count >= max_lp_positions:
            return []

        opportunities = await self.pool_screener.scan_lp_opportunities()
        opened = []

        existing_pairs = {p.pair_name for p in self.positions.values() if p.status == "active"}

        for opp in opportunities:
            if active_count >= max_lp_positions:
                break

            pair_name = opp["pair_name"]
            if pair_name in existing_pairs:
                continue

            score = opp.get("lp_quant_score", 0)
            apr = opp.get("projected_apr_pct", 0)

            # High profit potential criteria: Net Score >= 65 and Projected APR >= 35%
            if score >= 65.0 and apr >= 35.0:
                logger.info(
                    f"[AUTO LP ENTRY] Detected high-yield pool {pair_name}: APR {apr}%, Vol/TVL {opp.get('vol_tvl_ratio')}, Score {score} -> Opening LP"
                )
                pos = await self.open_position(
                    pair_name=pair_name,
                    token_a_mint=opp.get("token_x", ""),
                    token_b_mint=opp.get("token_y", ""),
                    deposit_usd=deposit_per_pool_usd,
                    current_price=opp.get("current_price", 1.0),
                    strategy=opp.get("strategy", "curve"),
                    range_width_pct=opp.get("range_width_pct", 15.0)
                )
                if pos is not None:
                    opened.append(pos)
                    active_count += 1
                    existing_pairs.add(pair_name)

        return opened

