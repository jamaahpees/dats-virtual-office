import os
from pathlib import Path
from typing import List, Dict, Any, Optional
import yaml
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from src.quant.safeguard_policy import PolicyLimits

load_dotenv()

class BotSettings(BaseModel):
    name: str = "SolQuant-LP-Bot"
    version: str = "1.0.0"
    paper_trading: bool = True
    live_adapter_enabled: bool = False
    poll_interval_sec: float = 5.0

class SolanaSettings(BaseModel):
    rpc_url: str = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
    commitment: str = "confirmed"
    priority_fee_micro_lamports: int = 100000
    use_jito_mev: bool = True
    jito_tip_lamports: int = 1000000

class ScreenerSettings(BaseModel):
    chains: List[str] = ["solana"]
    platforms: List[str] = ["pumpfun", "raydium", "meteora"]
    min_liquidity_usd: float = 8000.0
    max_liquidity_usd: float = 500000.0
    min_market_cap_usd: float = 15000.0
    max_market_cap_usd: float = 3000000.0
    min_volume_24h_usd: float = 25000.0
    min_txns_5m: int = 15
    min_buy_sell_ratio_5m: float = 1.2

class SafetySettings(BaseModel):
    max_top10_holder_percent: float = 25.0
    require_mint_renounced: bool = True
    require_freeze_renounced: bool = True
    min_liquidity_burned_or_locked_pct: float = 85.0
    max_rugcheck_score: int = 500
    reject_dev_holding_pct_gt: float = 5.0

class QuantSettings(BaseModel):
    min_quant_score: float = 75.0
    # Corrected weights — sum = 1.00 (was 0.80 before 2026-09-18)
    weights: Dict[str, float] = {
        "order_flow_imbalance":  0.30,  # buy-sell pressure
        "velocity_score":        0.25,  # bonding curve momentum (replaces volume_acceleration)
        "liquidity_depth_ratio": 0.25,  # liq/mc ratio health
        "holder_distribution":   0.20,  # concentration risk
    }
    llm_enabled: bool = True
    llm_model: str = "claude-sonnet-5"          # fast default (BC 30-80%)
    llm_model_deep: str = "claude-opus-5"        # deep analysis (BC < 30%)
    llm_model_fast: str = "claude-sonnet-5"      # quick analysis (BC 30-80%)
    llm_cache_ttl_sec: int = 300                 # 5-minute cache per mint+bc-bracket
    llm_max_concurrent: int = 3                  # semaphore limit
    # AI weight in combined score: combined = quant*0.6 + ai*0.4
    ai_weight: float = 0.40
    quant_weight: float = 0.60
    # Founder tracer
    founder_tracer_enabled: bool = True
    founder_cache_ttl_sec: int = 3600            # 1 hour cache per creator wallet
    founder_rug_penalty: float = 30.0            # points subtracted from combined score
    min_confidence: float = 0.70

class TPLevel(BaseModel):
    gain_pct: float
    sell_pct: float

class TrailingStopSettings(BaseModel):
    enabled: bool = True
    activation_gain_pct: float = 25.0
    callback_pct: float = 12.0

class StopLossSettings(BaseModel):
    initial_stop_loss_pct: float = -15.0
    trailing_stop: TrailingStopSettings = Field(default_factory=TrailingStopSettings)

class TradingSettings(BaseModel):
    default_buy_amount_sol: float = 0.1
    max_open_positions: int = 5
    slippage_bps: int = 150
    take_profit_levels: List[TPLevel] = [
        TPLevel(gain_pct=50.0, sell_pct=35.0),
        TPLevel(gain_pct=100.0, sell_pct=35.0),
        TPLevel(gain_pct=250.0, sell_pct=20.0)
    ]
    stop_loss: StopLossSettings = Field(default_factory=StopLossSettings)
    emergency_liquidity_drain_pct: float = 30.0

class LPPairConfig(BaseModel):
    name: str
    min_apr_pct: float = 30.0
    strategy: str = "curve"
    range_width_pct: float = 15.0

class LPBotSettings(BaseModel):
    enabled: bool = True
    protocol: str = "meteora_dlmm"
    target_pairs: List[LPPairConfig] = []
    auto_rebalance_enabled: bool = True
    out_of_range_threshold_pct: float = 3.0
    auto_compound: bool = True
    min_unclaimed_fees_usd: float = 5.0
    max_tolerated_il_pct: float = 8.0

class AppConfig(BaseModel):
    bot: BotSettings = Field(default_factory=BotSettings)
    solana: SolanaSettings = Field(default_factory=SolanaSettings)
    screener: ScreenerSettings = Field(default_factory=ScreenerSettings)
    safety_filter: SafetySettings = Field(default_factory=SafetySettings)
    quant: QuantSettings = Field(default_factory=QuantSettings)
    trading: TradingSettings = Field(default_factory=TradingSettings)
    lp_bot: LPBotSettings = Field(default_factory=LPBotSettings)
    safeguards: PolicyLimits = Field(default_factory=PolicyLimits)

def load_config(config_path: Optional[str] = None) -> AppConfig:
    if config_path is None:
        config_path = str(Path(__file__).parent.parent.parent / "config" / "config.yaml")

    if not os.path.exists(config_path):
        return AppConfig()

    with open(config_path, "r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f) or {}

    # Override with environment variable if present
    env_paper = os.getenv("PAPER_TRADING")
    if env_paper is not None:
        raw_data.setdefault("bot", {})["paper_trading"] = env_paper.lower() in ("true", "1", "yes")

    trading_raw = raw_data.get("trading", {})
    tp_raw = trading_raw.get("take_profit", {}).get("levels", [])
    tp_levels = [TPLevel(**lvl) for lvl in tp_raw] if tp_raw else None

    # Construct typed settings
    bot_settings = BotSettings(**raw_data.get("bot", {}))
    solana_settings = SolanaSettings(**raw_data.get("solana", {}))
    screener_settings = ScreenerSettings(**raw_data.get("screener", {}))
    safety_settings = SafetySettings(**raw_data.get("safety_filter", {}))
    quant_settings = QuantSettings(**raw_data.get("quant", {}))

    sl_raw = trading_raw.get("stop_loss", {})
    ts_raw = sl_raw.get("trailing_stop", {})
    trading_settings = TradingSettings(
        default_buy_amount_sol=trading_raw.get("default_buy_amount_sol", 0.1),
        max_open_positions=trading_raw.get("max_open_positions", 5),
        slippage_bps=trading_raw.get("slippage_bps", 150),
        take_profit_levels=tp_levels or [
            TPLevel(gain_pct=50.0, sell_pct=35.0),
            TPLevel(gain_pct=100.0, sell_pct=35.0),
            TPLevel(gain_pct=250.0, sell_pct=20.0)
        ],
        stop_loss=StopLossSettings(
            initial_stop_loss_pct=sl_raw.get("initial_stop_loss_pct", -15.0),
            trailing_stop=TrailingStopSettings(**ts_raw) if ts_raw else TrailingStopSettings()
        ),
        emergency_liquidity_drain_pct=trading_raw.get("emergency_exit", {}).get("on_liquidity_drain_pct", 30.0)
    )

    lp_raw = raw_data.get("lp_bot", {})
    target_pairs = [LPPairConfig(**p) for p in lp_raw.get("target_pairs", [])]
    lp_settings = LPBotSettings(
        enabled=lp_raw.get("enabled", True),
        protocol=lp_raw.get("protocol", "meteora_dlmm"),
        target_pairs=target_pairs,
        auto_rebalance_enabled=lp_raw.get("auto_rebalance", {}).get("enabled", True),
        out_of_range_threshold_pct=lp_raw.get("auto_rebalance", {}).get("out_of_range_threshold_pct", 3.0),
        auto_compound=lp_raw.get("fee_harvesting", {}).get("auto_compound", True),
        min_unclaimed_fees_usd=lp_raw.get("fee_harvesting", {}).get("min_unclaimed_fees_usd", 5.0),
        max_tolerated_il_pct=lp_raw.get("impermanent_loss", {}).get("max_tolerated_il_pct", 8.0)
    )
    safeguard_limits = PolicyLimits(**raw_data.get("safeguards", {}))

    return AppConfig(
        bot=bot_settings,
        solana=solana_settings,
        screener=screener_settings,
        safety_filter=safety_settings,
        quant=quant_settings,
        trading=trading_settings,
        lp_bot=lp_settings,
        safeguards=safeguard_limits,
    )
