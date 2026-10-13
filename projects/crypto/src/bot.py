import asyncio
import logging
import math
import time
from typing import Dict, Any, List, Optional

from src.core.config import AppConfig, load_config
from src.core.solana_client import SolanaRPCManager
from src.core.wallet import SolanaWallet
from src.lp_bot.manager import SolanaLPManager
from src.screener.stream import SolanaTokenScreener
from src.quant.metrics import QuantMicrostructureMetrics
from src.quant.llm_analyst import LLMQuantAnalyst
from src.quant.risk_engine import QuantRiskEngine
from src.execution.paper_trader import PaperTrader
from src.execution.jupiter import JupiterSwapClient
from src.arbitrage.scanner import SolanaArbitrageScanner
from src.arbitrage.executor import SolanaArbitrageExecutor
from src.database.repository import ScanDatabaseRepository
from src.screener.real_data import RealDataFetcher
from src.screener.live_feeds import LiveFeedFetcher
from src.wallet.founder_tracer import FounderTracer
from src.quant.hook_detector import ScreeningEnhancer
from src.wallet.trader_inspector import TraderInspector
from src.ai.gmgn_bot import GMGNBot
from src.ai.gmgn_enrich import GMGNEnricher
from src.quant.safeguard_policy import SafeguardPolicy, SafeguardLedger, PolicyResult


logger = logging.getLogger(__name__)

class SolanaQuantBot:
    """Unified Orchestrator: LP Bot, Memecoin Screener, Quant/LLM Engine, and Execution"""

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or load_config()
        self.rpc_manager = SolanaRPCManager(self.config.solana.rpc_url)
        self.wallet = SolanaWallet(
            allow_private_key=(not self.config.bot.paper_trading and self.config.bot.live_adapter_enabled)
        )
        self.safeguard_policy = SafeguardPolicy(self.config.safeguards)
        self.db = ScanDatabaseRepository()
        self.safeguard_ledger = SafeguardLedger(db_path=self.db.db_path)
        self.lp_manager = SolanaLPManager(
            self.config,
            self.rpc_manager,
            self.wallet,
            safeguard_policy=self.safeguard_policy,
            safeguard_ledger=self.safeguard_ledger,
        )
        self.screener = SolanaTokenScreener(self.config)
        self.quant_analyst = LLMQuantAnalyst(
            model=self.config.quant.llm_model,
            model_deep=self.config.quant.llm_model_deep,
            model_fast=self.config.quant.llm_model_fast,
            cache_ttl=self.config.quant.llm_cache_ttl_sec,
            max_concurrent=self.config.quant.llm_max_concurrent,
        )
        self.founder_tracer = FounderTracer(
            rpc_url=self.config.solana.rpc_url,
            cache_ttl_sec=self.config.quant.founder_cache_ttl_sec,
            db=self.db
        )
        self.paper_trader = PaperTrader(
            self.config,
            initial_sol_balance=5.0,
            db=self.db,
            safeguard_policy=self.safeguard_policy,
            safeguard_ledger=self.safeguard_ledger,
        )
        self.jupiter_client = JupiterSwapClient()
        self.arb_scanner = SolanaArbitrageScanner(min_net_profit_pct=0.75)
        self.arb_executor = SolanaArbitrageExecutor(is_paper=self.config.bot.paper_trading)

        self.real_fetcher = RealDataFetcher()
        self.live_feeds = LiveFeedFetcher()
        self.trader_inspector = TraderInspector(db=self.db)
        self.gmgn_bot = GMGNBot()
        self.gmgn_enricher = GMGNEnricher(gmgn_bot=self.gmgn_bot)

        self.live_lp_positions: List[Dict[str, Any]] = []   # real LP pool data
        self._market_idx = 0              # round-robin cursor over MARKET_PANELS
        self.is_running = False
        self.auto_trade_enabled = True       # Master switch
        self.auto_memecoin_enabled = True   # Separate Memecoin sniper bot
        self.auto_lp_enabled = True         # Separate LP bot auto-rebalance
        self.auto_arb_enabled = True        # Separate Arbitrage execution bot
        self.connected_web3_address: Optional[str] = None
        self.connected_web3_balance_sol: float = 0.0
        self.token_auto_trade_rules: Dict[str, Dict[str, Any]] = {}
        self.pre_launch_signals: List[Dict[str, Any]] = []
        self.graduated_signals: List[Dict[str, Any]] = []
        self.unlisted_graded_signals: List[Dict[str, Any]] = []
        self.recent_signals: List[Dict[str, Any]] = []
        self.recent_arbs: List[Dict[str, Any]] = []
        self.activity_logs: List[Dict[str, Any]] = []
        self.loop_task: Optional[asyncio.Task] = None
        self.arb_profit_sol: float = 0.0
        self.SOL_PRICE: float = 180.0

    def log(self, level: str, message: str, meta: Optional[Dict[str, Any]] = None):
        entry = {
            "timestamp": time.time(),
            "time_str": time.strftime("%H:%M:%S"),
            "level": level,
            "message": message,
            "meta": meta or {}
        }
        self.activity_logs.append(entry)
        if len(self.activity_logs) > 100:
            self.activity_logs.pop(0)
        logger.info(f"[{level.upper()}] {message}")

    async def initialize_defaults(self):
        """Initialize default LP positions and warm-up state"""
        # Start real-time pump.fun WebSocket stream
        self.real_fetcher.start_ws()
        self.log("info", "PumpFun WS listener started — streaming new token events")
        self.log("info", "Initializing default Solana LP positions...")
        if self.config.lp_bot.enabled:
            # Open baseline SOL-USDC Concentrated LP position
            await self.lp_manager.open_position(
                pair_name="SOL-USDC",
                token_a_mint="So11111111111111111111111111111111111111112",
                token_b_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                deposit_usd=1000.0,
                current_price=180.0,
                strategy="curve",
                range_width_pct=12.0
            )
            # Open high-yield MEME-SOL position
            await self.lp_manager.open_position(
                pair_name="QUANT-SOL",
                token_a_mint="Quant11111111111111111111111111111111111111",
                token_b_mint="So11111111111111111111111111111111111111112",
                deposit_usd=500.0,
                current_price=0.0025,
                strategy="bid_ask",
                range_width_pct=25.0
            )

    async def _refresh_sol_price(self):
        """Update live SOL price from Jupiter"""
        try:
            price = await self.real_fetcher.fetch_sol_price()
            if 50 < price < 50000:
                self.SOL_PRICE = price
        except Exception:
            pass

    async def run_screening_cycle(self):
        """Run single screener -> quant analysis -> auto execution cycle (real data)"""
        try:
            # Fetch live SOL price
            await self._refresh_sol_price()

            # Fetch real on-chain candidates from pump.fun + DexScreener
            pre_real, grad_real = await asyncio.gather(
                self.real_fetcher.fetch_pre_launch(limit=20),
                self.real_fetcher.fetch_graduated(limit=20),
                return_exceptions=True
            )
            pre_tokens = pre_real if isinstance(pre_real, list) else []
            grad_tokens = grad_real if isinstance(grad_real, list) else []

            # Fallback to in-house screener if APIs are down
            if not pre_tokens and not grad_tokens:
                candidates = await self.screener.scan_candidates()
            else:
                # Enrich pre-launch bonding curve % via DexScreener batch lookup
                if pre_tokens:
                    try:
                        pre_tokens = await self.live_feeds.enrich_curve_pct(pre_tokens)
                    except Exception:
                        pass
                candidates = pre_tokens + grad_tokens

            price_map = {}

            for token in candidates:
                mint = token.get("mint")
                price = float(token.get("price_usd") or 0.0001)
                price_map[mint] = price

                # 1. Microstructure Quant Score
                q_eval = QuantMicrostructureMetrics.evaluate_quant_score(
                    token=token,
                    weights=self.config.quant.weights
                )
                token["quant_metrics"] = q_eval
                total_quant = q_eval["total_quant_score"]

                # 2. Founder & Dev Wallet Tracing (Anti-Rug)
                founder_profile = None
                creator_pubkey = token.get("creator") or ""
                if self.config.quant.founder_tracer_enabled and creator_pubkey:
                    try:
                        founder_profile = await self.founder_tracer.get_founder_profile(creator_pubkey)
                    except Exception as ft_err:
                        logger.debug(f"[FounderTracer] Trace error for {token.get('symbol')}: {ft_err}")
                token["founder_profile"] = founder_profile

                # 3. AI Analysis is ON-DEMAND — skip the automatic LLM call in the
                #    screening loop (it burns router tokens for every candidate).
                #    Real Claude analysis now happens only when the user clicks
                #    "Analisis AI" per token. Here: heuristic fallback only.
                llm_eval = self.quant_analyst._heuristic_fallback(token)
                llm_eval["pending_ai"] = True
                token["llm_analysis"] = llm_eval

                # 4. Calibrated Combined Confidence Score
                w_quant = getattr(self.config.quant, "quant_weight", 0.60)
                w_ai    = getattr(self.config.quant, "ai_weight", 0.40)
                ai_score = float(llm_eval.get("ai_score") or 50.0)
                base_score = total_quant * w_quant + ai_score * w_ai

                # Founder Risk Penalty
                founder_penalty = float(founder_profile.get("risk_penalty") or 0.0) if founder_profile else 0.0
                raw_score = max(0.0, min(100.0, base_score - founder_penalty))

                # 5. Hook Ikan, Walet Berpola & Completeness Audit (Turun Grade Engine)
                trades_sample = self.real_fetcher.ws_listener._trade_buf.get(mint, [])
                enhancement = ScreeningEnhancer.process_token(
                    token=token,
                    trades=trades_sample,
                    founder_profile=founder_profile,
                    base_combined_score=raw_score
                )
                token.update(enhancement)
                combined_score = token.get("combined_score", raw_score)
                stage = token.get("stage", "graduated")

                # Anti-Rug Safety Override: Disqualify serial ruggers or hook ikan or unlisted graded
                if founder_profile and founder_profile.get("is_serial_rugger"):
                    token["is_safe"] = False
                    token.setdefault("risk_flags", []).append("SERIAL_RUGGER_DEV")
                if stage == "unlisted_graded" or token.get("hook_ikan_detected") or token.get("walet_berpola_detected"):
                    token["is_safe"] = False

                # 5.5 GMGN signal override — read-only data layer applies anti-rug
                #     verdicts + a top-holder concentration penalty, no trading.
                gmgn = self.db.get_gmgn_signals(mint) or {}
                gsig = (gmgn or {}).get("signals") or {}
                gsec = gsig.get("security") or {}
                if gsec:
                    risk_flags = token.setdefault("risk_flags", [])
                    if gsec.get("is_honeypot"):
                        token["is_safe"] = False
                        risk_flags.append("GMGN_HONEYPOT")
                    if gsec.get("is_locked") is False and gsec.get("burn_status") != "burn":
                        risk_flags.append("GMGN_NO_LOCK_OR_BURN")
                    top10 = gsec.get("top10_holder_pct")
                    if isinstance(top10, (int, float)) and top10 > 25.0:
                        token["combined_score"] = max(0.0, token.get("combined_score", 0.0) - 10.0)
                        risk_flags.append("GMGN_HIGH_CONCENTRATION")
                    token["gmgn_signal"] = {
                        "security": gsec,
                        "flags": risk_flags[-3:],
                        "enriched": bool(gsig),
                    }

                # Persist to SQLite Database
                try:
                    self.db.upsert_token(token)
                except Exception as db_err:
                    logger.debug(f"DB upsert error: {db_err}")

                # Segregate by stage — de-dup by mint
                stage = token.get("stage", "graduated")
                mint = token.get("mint", "")
                if stage == "pre_launch":
                    self.pre_launch_signals = [t for t in self.pre_launch_signals if t.get("mint") != mint]
                    self.pre_launch_signals.insert(0, token)
                    if len(self.pre_launch_signals) > 20:
                        self.pre_launch_signals.pop()
                elif stage == "unlisted_graded":
                    self.unlisted_graded_signals = [t for t in self.unlisted_graded_signals if t.get("mint") != mint]
                    self.unlisted_graded_signals.insert(0, token)
                    if len(self.unlisted_graded_signals) > 25:
                        self.unlisted_graded_signals.pop()
                else:
                    self.graduated_signals = [t for t in self.graduated_signals if t.get("mint") != mint]
                    self.graduated_signals.insert(0, token)
                    if len(self.graduated_signals) > 20:
                        self.graduated_signals.pop()

                # Store in recent signals list (de-dup)
                self.recent_signals = [t for t in self.recent_signals if t.get("mint") != mint]
                self.recent_signals.insert(0, token)
                if len(self.recent_signals) > 30:
                    self.recent_signals.pop()

                # Check Entry Trigger (Global or Coin-Specific Auto Bot)
                min_score = self.config.quant.min_quant_score
                is_safe = token.get("is_safe", False)
                token_rule = self.token_auto_trade_rules.get(mint, {})
                token_auto_on = token_rule.get("enabled", False)
                token_target_score = float(token_rule.get("min_score") or min_score)
                custom_buy_size = float(token_rule.get("amount_sol") or 0.0)

                # Hard disqualification: Unlisted Graded / Hook Ikan cannot be auto-bought
                is_tradable_stage = (stage in ("pre_launch", "graduated")) and not token.get("hook_ikan_detected")

                should_auto_buy = is_tradable_stage and (
                    (self.auto_memecoin_enabled and is_safe and combined_score >= min_score) or
                    (token_auto_on and is_safe and combined_score >= token_target_score)
                )

                if token_auto_on and not is_tradable_stage:
                    logger.debug(f"Coin Auto-Bot blocked for {token.get('symbol')}: Token is Unlisted Graded / Hook Ikan")

                if should_auto_buy:
                    already_open = any(p.mint == mint and p.is_open for p in self.paper_trader.positions.values())
                    if not already_open:
                        open_count = len([p for p in self.paper_trader.positions.values() if p.is_open])
                        max_pos = self.config.trading.max_open_positions
                        if open_count < max_pos:
                            if custom_buy_size > 0:
                                buy_size = min(custom_buy_size, self.paper_trader.balance_sol * 0.25)
                            else:
                                buy_size = QuantRiskEngine.calculate_position_size_sol(
                                    wallet_balance_sol=self.paper_trader.balance_sol,
                                    base_amount_sol=self.config.trading.default_buy_amount_sol,
                                    quant_score=combined_score,
                                    confidence=llm_eval.get("confidence", 0.8),
                                    max_positions=max_pos,
                                    current_open_positions=open_count
                                )
                            if buy_size > 0.02:
                                stage_label = "PRA-RILIS (Bonding Curve)" if stage == "pre_launch" else "SUDAH-RILIS"
                                trigger_mode = "Coin Auto-Bot" if token_auto_on else "Auto-Entry"
                                self.log(
                                    "trade",
                                    f"{trigger_mode} [{stage_label}]: {token.get('symbol')} (Score: {combined_score}, Narrative: {llm_eval.get('narrative')}) -> Buying {buy_size:.3f} SOL",
                                    {"token": token.get("symbol"), "score": combined_score, "stage": stage, "auto_bot": token_auto_on}
                                )
                                self.paper_trader.open_position(token, buy_size)

            # 3. Check Exits for active positions with updated prices
            exit_actions = self.paper_trader.check_position_exits(price_map)
            for act in exit_actions:
                self.log("trade", f"Exit Executed: {act['symbol']} - {act['action']} (+{act['net_profit_sol']} SOL)", act)

            # 4. Live LP pool data (Raydium + Meteora via DexScreener)
            try:
                live_lp = await self.live_feeds.fetch_lp_positions(sol_price=self.SOL_PRICE)
                if live_lp:
                    self.live_lp_positions = live_lp
                    self.log("lp", f"LP sync: {len(live_lp)} real pools (Raydium + Meteora)")
            except Exception as lp_err:
                logger.debug(f"Live LP fetch error: {lp_err}")

            # 5. Live Cross-DEX Arbitrage (real DexScreener price spread)
            try:
                live_arbs = await self.live_feeds.fetch_arb_opportunities(sol_price=self.SOL_PRICE)
                for arb in live_arbs:
                    if arb["net_spread_pct"] >= 0.5:
                        self.recent_arbs = [a for a in self.recent_arbs if a.get("mint") != arb.get("mint")]
                        self.recent_arbs.insert(0, arb)
                        if len(self.recent_arbs) > 15:
                            self.recent_arbs.pop()
                        # Auto-execute arbitrage if arb bot is enabled
                        if self.auto_arb_enabled:
                            self._evaluate_arbitrage(arb, action="arb.auto")
            except Exception as arb_err:
                logger.debug(f"Live arb fetch error: {arb_err}")

        except Exception as e:
            self.log("error", f"Screening cycle error: {e}")

    # ── GMGN signal enrichment (data layer, read-only) ────────────────────────

    def enrich_graduated_sync(self, mint: str, chain: str = "sol") -> Dict[str, Any]:
        """On-demand: enrich one token's signal with GMGN. Raised on bad input /
        not configured; returns {} on grace (no data). Caller serializes via thread."""
        if not mint:
            raise ValueError("mint kosong")
        signals = self.gmgn_enricher.enrich_token(mint, chain=chain)
        if not signals:
            return {"mint": mint, "enriched": False, "signals": {}}
        self.db.save_gmgn_signals(mint, signals)
        return {"mint": mint, "enriched": True, "signals": signals}

    async def enrich_graduated_lazy(self):
        """Slow auto-path: pick one graduated token lacking GMGN data and enrich it
        (info+security only, never holders/trending, stays under rate bucket)."""
        if not self.gmgn_enricher.configured:
            return
        # Most recent not-yet-enriched graduated token from DB
        try:
            rows = self.db.get_ranked_tokens(stage="graduated", offset=0, limit=20)
        except Exception:
            return
        candidate = next((t for t in rows if not t.get("gmgn_enriched")), None)
        if not candidate:
            return
        mint = candidate.get("mint")
        if not mint:
            return
        try:
            # Auto-path keeps to the cheap endpoints; holders only on-demand.
            signals = self.gmgn_enricher.enrich_token(mint, chain="sol", include_holders=False)
            if signals:
                self.db.save_gmgn_signals(mint, signals)
                sym = candidate.get("symbol", mint) if isinstance(candidate, dict) else mint
                self.log("gmgn", f"Enriched {sym} ({mint[:8]}…)", {"mint": mint})
        except Exception as e:
            logger.debug(f"[GMGN] lazy enrich failed {mint}: {e}")

    async def start(self):
        """Start autonomous background bot loop"""
        self.is_running = True
        await self.initialize_defaults()
        self.log("info", "Solana Quant & LP Bot started in autonomous mode.")

        while self.is_running:
            await self.run_screening_cycle()
            # GMGN data layer (read-only): alternate between slow graduated-token
            # enrichment and one market-dashboard panel per cycle, so any single
            # cycle spends <=3 calls against the 5/min bucket and _throttle keeps
            # >=65s between GMGN calls. No LLM, no auto-trade: reads only.
            try:
                if self._market_idx % 2 == 0:
                    await self.enrich_graduated_lazy()
                else:
                    await self._refresh_one_market_panel()
                self._market_idx += 1
            except Exception as enr_err:
                logger.debug(f"GMGN enrichment error: {enr_err}")
            await asyncio.sleep(self.config.bot.poll_interval_sec)

    async def _refresh_one_market_panel(self) -> None:
        """Rotate through the market panels, one per cycle (round-robin).

        Runs in a thread so the throttle sleep never blocks the bot's event loop.
        """
        from src.ai.gmgn_enrich import MARKET_PANELS
        panels = list(MARKET_PANELS)
        panel = panels[(self._market_idx // 2) % len(panels)]
        await asyncio.to_thread(self.gmgn_enricher.refresh_market_panel, panel, "sol")

    def stop(self):
        self.is_running = False
        self.log("info", "Bot loop stopped.")

    def get_dashboard_state(self) -> Dict[str, Any]:
        """Generate comprehensive state dictionary for Web Dashboard"""
        # Use live LP data if available, else fall back to lp_manager mock
        if self.live_lp_positions:
            lp_summary = self.live_lp_positions
        else:
            raw = self.lp_manager.get_all_positions_summary()
            # Normalize key names to match dashboard expectations
            lp_summary = [{
                "position_id":        p.get("id", ""),
                "pair_name":          p.get("pair", p.get("pair_name", "?")),
                "protocol":           p.get("protocol", "meteora"),
                "status":             p.get("status", "active"),
                "deposit_usd":        p.get("deposit", p.get("deposit_usd", 0)),
                "fees_collected_usd": p.get("fees", p.get("fees_collected_usd", 0)),
                "roi_pct":            p.get("roi_pct", 0),
                "il_pct":             p.get("il_pct", 0),
                "in_range":           p.get("in_range", True),
                "lower_price":        p.get("lower_price", 0),
                "upper_price":        p.get("upper_price", 0),
            } for p in raw]
        trading_summary = self.paper_trader.get_summary()

        return {
            "bot_status": {
                "name": self.config.bot.name,
                "version": self.config.bot.version,
                "is_running": self.is_running,
                "auto_trade_enabled": self.auto_memecoin_enabled or self.auto_lp_enabled or self.auto_arb_enabled,
                "auto_memecoin_enabled": self.auto_memecoin_enabled,
                "auto_lp_enabled": self.auto_lp_enabled,
                "auto_arb_enabled": self.auto_arb_enabled,
                "paper_trading": self.config.bot.paper_trading,
                "rpc_url": self.config.solana.rpc_url,
                "wallet": self.wallet.pubkey_str[:12] + "..." if self.wallet.is_loaded else "PaperWallet (Simulated)"
            },
            "portfolio": {
                "sol_balance": trading_summary["balance_sol"],
                "total_portfolio_sol": trading_summary["total_portfolio_sol"],
                "unrealized_sol": trading_summary["unrealized_sol"],
                "realized_profit_sol": trading_summary["realized_profit_sol"],
                "win_rate_pct": trading_summary["win_rate_pct"],
                "open_positions_count": trading_summary["open_positions_count"],
                "total_trades_count": trading_summary["total_trades_count"]
            },
            "lp_positions": lp_summary,
            "open_trades": trading_summary["open_positions"],
            "pre_launch_signals": self.pre_launch_signals[:12],
            "graduated_signals": self.graduated_signals[:12],
            "unlisted_graded_signals": self.unlisted_graded_signals[:15],
            "arbitrage_opportunities": self.recent_arbs[:10],
            "recent_signals": self.recent_signals[:15],
            "connected_wallet": {
                "address": self.connected_web3_address,
                "balance_sol": self.connected_web3_balance_sol
            },
            "database_stats": {
                "total_tokens_stored": self.db.get_all_scanned_count(),
                "pre_launch_stored": self.db.get_all_scanned_count("pre_launch"),
                "graduated_stored": self.db.get_all_scanned_count("graduated"),
                "unlisted_graded_stored": self.db.get_all_scanned_count("unlisted_graded")
            },
            "db_pre_launch_all": self.db.get_ranked_tokens(stage="pre_launch", offset=0, limit=40),
            "db_graduated_all": self.db.get_ranked_tokens(stage="graduated", offset=0, limit=40),
            "db_unlisted_graded_all": self.db.get_ranked_tokens(stage="unlisted_graded", offset=0, limit=40),
            "activity_logs": self.activity_logs[-25:],
            "closed_trades": trading_summary["closed_trades"],
            "all_closed_trades": self.paper_trader.closed_trades,
            "token_auto_trade_rules": self.token_auto_trade_rules,
            "safeguard_decisions": self.safeguard_ledger.snapshot(50),
            "equity_breakdown": self._build_equity_breakdown(lp_summary, trading_summary)
        }

    def set_token_auto_trade(self, mint: str, rule: Dict[str, Any]) -> Dict[str, Any]:
        """Configure or toggle automated trading for a specific coin."""
        if not mint:
            return {"error": "Missing mint"}
        self.token_auto_trade_rules[mint] = {
            "mint": mint,
            "symbol": rule.get("symbol", ""),
            "enabled": bool(rule.get("enabled", True)),
            "min_score": float(rule.get("min_score", 70.0)),
            "amount_sol": float(rule.get("amount_sol", 0.1)),
            "tp1_pct": float(rule.get("tp1_pct", 50.0)),
            "tp2_pct": float(rule.get("tp2_pct", 100.0)),
            "tp3_pct": float(rule.get("tp3_pct", 250.0)),
            "sl_pct": float(rule.get("sl_pct", -15.0)),
            "updated_at": time.time(),
        }
        status_str = "ARMED ⚡" if rule.get("enabled", True) else "DISABLED"
        self.log("info", f"Coin Auto-Bot {status_str} for {rule.get('symbol', mint)} (Min Score: {rule.get('min_score', 70)})")
        return self.token_auto_trade_rules[mint]

    def get_token_auto_trade(self, mint: str) -> Optional[Dict[str, Any]]:
        return self.token_auto_trade_rules.get(mint)

    def toggle_module_auto(self, module: str = "memecoin") -> Dict[str, bool]:
        """Toggle auto-trading specifically for memecoin, lp, or arb."""
        mod = (module or "memecoin").lower().strip()
        if mod in ("memecoin", "meme"):
            self.auto_memecoin_enabled = not self.auto_memecoin_enabled
            self.log("info", f"Memecoin Auto-Bot toggled: {self.auto_memecoin_enabled}")
        elif mod == "lp":
            self.auto_lp_enabled = not self.auto_lp_enabled
            self.log("info", f"LP Auto-Bot toggled: {self.auto_lp_enabled}")
        elif mod in ("arb", "arbitrage"):
            self.auto_arb_enabled = not self.auto_arb_enabled
            self.log("info", f"Arbitrage Auto-Bot toggled: {self.auto_arb_enabled}")
        elif mod == "all":
            new_val = not (self.auto_memecoin_enabled and self.auto_lp_enabled and self.auto_arb_enabled)
            self.auto_memecoin_enabled = new_val
            self.auto_lp_enabled = new_val
            self.auto_arb_enabled = new_val
            self.log("info", f"All Auto-Bots toggled: {new_val}")
        self.auto_trade_enabled = self.auto_memecoin_enabled or self.auto_lp_enabled or self.auto_arb_enabled
        return {
            "auto_trade_enabled": self.auto_trade_enabled,
            "auto_memecoin_enabled": self.auto_memecoin_enabled,
            "auto_lp_enabled": self.auto_lp_enabled,
            "auto_arb_enabled": self.auto_arb_enabled,
        }

    def execute_arbitrage(self, mint: str) -> Dict[str, Any]:
        """Manually execute an arbitrage opportunity."""
        arb = next((a for a in self.recent_arbs if a.get("mint") == mint), None)
        if not arb:
            return {"status": "error", "msg": "No active arbitrage opportunity for this token"}
        return self._evaluate_arbitrage(arb, action="arb.manual")

    def _evaluate_arbitrage(self, arb: Dict[str, Any], *, action: str) -> Dict[str, Any]:
        """Apply the same evidence gate to automatic and manual paper arbitrage."""
        event = {
            "mode": "paper" if self.config.bot.paper_trading else "live",
            "kind": "trade",
            "expected_net_return_pct": arb.get("expected_net_return_pct", 0),
            "total_cost_pct": arb.get("total_cost_pct", 0),
            "confidence": arb.get("confidence", 0),
            "slippage_pct": arb.get("slippage_pct", 0),
            "price_impact_pct": arb.get("price_impact_pct", 0),
            "daily_drawdown_pct": arb.get("daily_drawdown_pct", 0),
            "risk_pct": arb.get("risk_pct", 0),
            "volatility_class": arb.get("volatility_class", "other"),
            "simulation_ok": arb.get("simulation_ok") is True,
            "prices": arb.get("prices"),
        }
        decision = self.safeguard_policy.evaluate(event)
        try:
            profit = float(arb.get("net_profit_sol", 0))
        except (TypeError, ValueError):
            profit = 0.0
        if not math.isfinite(profit) or profit <= 0:
            decision = PolicyResult(
                False, [*decision.reasons, "net_profit_not_positive"], risk_tier="blocked"
            )
        subject = str(arb.get("mint") or arb.get("token") or "unknown")
        recorded = self.safeguard_ledger.record(action, decision, subject=subject)
        if not decision.eligible:
            self.log("safeguard", f"Arbitrase diblokir: {', '.join(decision.reasons)}", recorded)
            return {"status": "blocked", "msg": "Safeguard memblokir arbitrase", "decision": recorded}

        self.paper_trader.balance_sol += profit
        self.arb_profit_sol += profit
        self.log("arb", f"Paper arb {arb.get('token', '?')} +{profit:.4f} SOL", recorded)
        return {
            "status": "simulated", "token": arb.get("token"), "net_profit_sol": profit,
            "net_profit_usd": arb.get("net_profit_usd"), "buy_venue": arb.get("buy_venue"),
            "sell_venue": arb.get("sell_venue"),
            "new_balance_sol": round(self.paper_trader.balance_sol, 4), "decision": recorded,
        }

    def _build_equity_breakdown(self, lp_summary: list, trading_summary: dict) -> dict:
        SOL_PRICE = self.SOL_PRICE
        wallet_sol = trading_summary["balance_sol"]
        # LP capital: sum deposit_usd of active positions, convert to SOL
        lp_usd = sum(
            (p.get("deposit_usd", 0.0) + p.get("fees_collected_usd", 0.0))
            for p in lp_summary if p.get("status") == "active"
        )
        lp_sol = lp_usd / SOL_PRICE if SOL_PRICE > 0 else 0.0
        # Open positions: sum sol_invested
        open_sol = sum(p.get("sol_invested", 0.0) for p in trading_summary.get("open_positions", []))
        web3_sol = self.connected_web3_balance_sol
        total_sol = wallet_sol + lp_sol + open_sol + web3_sol
        return {
            "wallet_sol": round(wallet_sol, 4),
            "wallet_usd": round(wallet_sol * SOL_PRICE, 2),
            "lp_capital_sol": round(lp_sol, 4),
            "lp_capital_usd": round(lp_usd, 2),
            "open_positions_sol": round(open_sol, 4),
            "open_positions_usd": round(open_sol * SOL_PRICE, 2),
            "web3_wallet_sol": round(web3_sol, 4),
            "web3_wallet_usd": round(web3_sol * SOL_PRICE, 2),
            "arb_profit_sol": round(self.arb_profit_sol, 4),
            "arb_profit_usd": round(self.arb_profit_sol * SOL_PRICE, 2),
            "total_equity_sol": round(total_sol, 4),
            "total_equity_usd": round(total_sol * SOL_PRICE, 2),
            "sol_price": SOL_PRICE
        }
