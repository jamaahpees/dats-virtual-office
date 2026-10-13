import os
import asyncio
import logging
from aiohttp import web
from pathlib import Path

from src.bot import SolanaQuantBot
from src.database.repository import ScanDatabaseRepository
from src.wallet.tracker import SolanaWalletTracker

logger = logging.getLogger(__name__)

class DashboardServer:
    """Lightweight async web server powering the SolQuant Dashboard.

    Routes:
      /          → redirects to /demo
      /demo      → paper-trading demo dashboard  (data/demo.db)
      /real      → real wallet dashboard         (data/real.db)
    """

    def __init__(self, bot: SolanaQuantBot, host: str = "0.0.0.0", port: int = 12803):
        self.bot = bot
        self.host = host
        self.port = port
        self.app = web.Application()

        # Separate databases for demo and real modes
        base = Path(__file__).resolve().parent.parent.parent / "data"
        base.mkdir(parents=True, exist_ok=True)
        self.demo_db = bot.db   # reuse existing (already demo.db or scans.db)
        self.real_db = ScanDatabaseRepository(str(base / "real.db"))

        # Wallet tracker for real mode (shares real_db)
        self.wallet_tracker = SolanaWalletTracker(db=self.real_db)

        self.setup_routes()
        self.html_demo = Path(__file__).parent / "templates" / "index.html"
        self.html_real  = Path(__file__).parent / "templates" / "real.html"

    def setup_routes(self):
        # Root — serve demo directly (no redirect needed)
        self.app.router.add_get("/", self.handle_demo)

        # ── Demo mode ────────────────────────────────────────────────────────
        self.app.router.add_get("/demo", self.handle_demo)
        self.app.router.add_get("/api/state", self.handle_get_state)          # demo state
        self.app.router.add_get("/api/demo/state", self.handle_get_state)
        self.app.router.add_post("/api/scan", self.handle_manual_scan)
        self.app.router.add_post("/api/toggle_auto", self.handle_toggle_auto)
        self.app.router.add_post("/api/rebalance_lp", self.handle_rebalance_lp)
        self.app.router.add_post("/api/connect_wallet", self.handle_connect_wallet)
        self.app.router.add_get("/api/database_ranks", self.handle_database_ranks)
        self.app.router.add_post("/api/buy", self.handle_buy)
        self.app.router.add_post("/api/sell_partial", self.handle_sell_partial)
        self.app.router.add_get("/api/calendar", self.handle_calendar)
        self.app.router.add_get("/api/profit_breakdown", self.handle_profit_breakdown)
        self.app.router.add_post("/api/deposit", self.handle_deposit)
        self.app.router.add_get("/api/founder/{wallet}", self.handle_founder_profile)
        self.app.router.add_get("/api/token/{mint}/founder_risk", self.handle_token_founder_risk)
        self.app.router.add_get("/api/tv/technicals", self.handle_tv_technicals)
        self.app.router.add_post("/api/token/{mint}/auto_trade", self.handle_set_token_auto_trade)
        self.app.router.add_get("/api/token/{mint}/auto_trade", self.handle_get_token_auto_trade)
        self.app.router.add_get("/api/token/{mint}/trades", self.handle_token_trades)
        self.app.router.add_get("/api/token/{mint}/holders", self.handle_token_holders)
        self.app.router.add_get("/api/token/{mint}/hook_audit", self.handle_token_hook_audit)
        self.app.router.add_post("/api/token/{mint}/analyze", self.handle_token_ai_analyze)
        self.app.router.add_post("/api/execute_arb", self.handle_execute_arb)

        # ── Real mode ─────────────────────────────────────────────────────────
        self.app.router.add_get("/real", self.handle_real)
        self.app.router.add_get("/api/real/state", self.handle_real_state)
        self.app.router.add_get("/api/real/wallet/{address}/snapshot", self.handle_wallet_snapshot)
        self.app.router.add_get("/api/real/wallet/{address}/trades", self.handle_wallet_trades)
        self.app.router.add_get("/api/real/wallet/{address}/pnl", self.handle_wallet_pnl)
        self.app.router.add_get("/api/real/database_ranks", self.handle_real_database_ranks)

        # -- Inspector Trader routes ---------------------------------------------------
        self.app.router.add_get('/api/gmgn/skills', self.handle_gmgn_skills)
        self.app.router.add_post('/api/gmgn/execute', self.handle_gmgn_execute)
        self.app.router.add_post('/api/gmgn/enrich/{mint}', self.handle_gmgn_enrich_token)
        self.app.router.add_get('/api/gmgn/enriched', self.handle_gmgn_enriched_list)
        self.app.router.add_get('/api/gmgn/market', self.handle_gmgn_market)
        self.app.router.add_post('/api/gmgn/market/refresh', self.handle_gmgn_market_refresh)

        self.app.router.add_get('/api/inspector_traders/{wallet}', self.handle_inspector_trader_detail)
        self.app.router.add_post('/api/inspector_traders/{wallet}/follow', self.handle_inspector_follow)
        self.app.router.add_post('/api/inspector_traders/{wallet}/copy_trade', self.handle_inspector_copy_trade)
        self.app.router.add_post('/api/inspector_traders/refresh', self.handle_inspector_refresh)
        self.app.router.add_get('/api/inspector_traders', self.handle_inspector_traders)

        # -- Multi-DEX Launch Screener routes ------------------------------------------
        # Multi-DEX routes removed per revision

        self.app.on_startup.append(self.on_startup)
        self.app.on_cleanup.append(self.on_cleanup)

    async def on_startup(self, app):
        """Start the background bot loop when web server boots"""
        self.bot_task = asyncio.create_task(self.bot.start())

    async def on_cleanup(self, app):
        """Stop bot cleanly when server shuts down"""
        self.bot.stop()
        if hasattr(self, "bot_task") and not self.bot_task.done():
            self.bot_task.cancel()

    async def handle_demo(self, request: web.Request) -> web.Response:
        with open(self.html_demo, "r", encoding="utf-8") as f:
            content = f.read()
        return web.Response(text=content, content_type="text/html")

    async def handle_real(self, request: web.Request) -> web.Response:
        """Serve real wallet dashboard. Falls back to demo HTML if real.html missing."""
        path = self.html_real if self.html_real.exists() else self.html_demo
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        return web.Response(text=content, content_type="text/html")

    # ── Real mode API ─────────────────────────────────────────────────────────

    async def handle_real_state(self, request: web.Request) -> web.Response:
        """Return bot state enriched with real-mode marker."""
        state = self.bot.get_dashboard_state()
        state["mode"] = "real"
        state["real_db_stats"] = {
            "total_tokens": self.real_db.get_all_scanned_count(),
        }
        return web.json_response(state)

    async def handle_wallet_snapshot(self, request: web.Request) -> web.Response:
        """Fetch full on-chain snapshot for a wallet address."""
        address = request.match_info["address"]
        sol_price = self.bot.SOL_PRICE or 180.0
        try:
            snapshot = await self.wallet_tracker.get_wallet_snapshot(address, sol_price=sol_price)
            return web.json_response(snapshot)
        except Exception as e:
            logger.error(f"Wallet snapshot error ({address}): {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_wallet_trades(self, request: web.Request) -> web.Response:
        """Return stored + fresh on-chain trades for a wallet."""
        address = request.match_info["address"]
        sol_price = self.bot.SOL_PRICE or 180.0
        try:
            # First check stored trades in real.db
            stored = self.real_db.get_wallet_trades(address, limit=50)
            if stored:
                return web.json_response({"wallet": address, "trades": stored, "source": "db"})
            # Fetch fresh from chain
            trades = await self.wallet_tracker.fetch_real_trades(address, limit=30, sol_price=sol_price)
            return web.json_response({"wallet": address, "trades": trades, "source": "rpc"})
        except Exception as e:
            logger.error(f"Wallet trades error ({address}): {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_wallet_pnl(self, request: web.Request) -> web.Response:
        """Return aggregated P&L for a wallet from real.db."""
        address = request.match_info["address"]
        try:
            summary = self.real_db.get_wallet_pnl_summary(address)
            return web.json_response({"wallet": address, **summary})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_real_database_ranks(self, request: web.Request) -> web.Response:
        """Return ranked tokens from real.db."""
        try:
            stage  = request.query.get("stage")
            offset = int(request.query.get("offset", 0))
            limit  = int(request.query.get("limit", 50))
            tokens = self.real_db.get_ranked_tokens(stage=stage, offset=offset, limit=limit)
            total  = self.real_db.get_all_scanned_count(stage=stage)
            return web.json_response({"mode": "real", "total_records": total, "tokens": tokens})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_get_state(self, request: web.Request) -> web.Response:
        state = self.bot.get_dashboard_state()
        return web.json_response(state)

    async def handle_manual_scan(self, request: web.Request) -> web.Response:
        await self.bot.run_screening_cycle()
        return web.json_response({"status": "scan_complete"})

    async def handle_toggle_auto(self, request: web.Request) -> web.Response:
        module = request.query.get("module")
        if not module:
            try:
                data = await request.json()
                module = data.get("module", "all")
            except Exception:
                module = "all"
        res = self.bot.toggle_module_auto(module)
        return web.json_response(res)

    async def handle_execute_arb(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            mint = data.get("mint", "")
            res = self.bot.execute_arbitrage(mint)
            return web.json_response(res)
        except Exception as e:
            logger.error(f"Error in handle_execute_arb: {e}")
            return web.json_response({"status": "error", "msg": str(e)}, status=500)

    async def handle_rebalance_lp(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            pos_id = data.get("position_id")
            if pos_id:
                await self.bot.lp_manager.rebalance_position(pos_id)
                return web.json_response({"status": "rebalanced", "position_id": pos_id})
        except Exception as e:
            logger.error(f"Error in handle_rebalance_lp: {e}")
        return web.json_response({"status": "error"}, status=400)

    async def handle_connect_wallet(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            addr = data.get("address")
            bal = float(data.get("balance_sol", 0.0))
            if addr:
                self.bot.connected_web3_address = addr
                self.bot.connected_web3_balance_sol = bal
                self.bot.log("info", f"Web3 Wallet Connected: {addr[:6]}...{addr[-4:]} ({bal:.3f} SOL)")
                return web.json_response({"status": "connected", "address": addr, "balance_sol": bal})
        except Exception as e:
            logger.error(f"Error connecting wallet: {e}")
        return web.json_response({"status": "error"}, status=400)

    async def handle_database_ranks(self, request: web.Request) -> web.Response:
        try:
            stage = request.query.get("stage")
            offset = int(request.query.get("offset", 0))
            limit = int(request.query.get("limit", 50))
            tokens = self.bot.db.get_ranked_tokens(stage=stage, offset=offset, limit=limit)
            total = self.bot.db.get_all_scanned_count(stage=stage)
            return web.json_response({
                "stage": stage or "all",
                "offset": offset,
                "limit": limit,
                "total_records": total,
                "tokens": tokens
            })
        except Exception as e:
            logger.error(f"Error fetching database ranks: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_buy(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            token = data.get("token", {})
            amount_sol = float(data.get("amount_sol", 0.1))
            pos = self.bot.paper_trader.open_position(token, amount_sol)
            if pos:
                self.bot.log("trade", f"Manual Buy: {pos.symbol} {amount_sol:.3f} SOL", {"symbol": pos.symbol})
                return web.json_response({"status": "ok", "position": pos.to_dict()})
            return web.json_response({"status": "error", "msg": "Insufficient balance or invalid token"}, status=400)
        except Exception as e:
            logger.error(f"handle_buy error: {e}")
            return web.json_response({"status": "error", "msg": str(e)}, status=500)

    async def handle_sell_partial(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            pos_id = data.get("position_id", "")
            tp_level = int(data.get("tp_level", 1))  # 1/2/3
            pct_map = {1: 35.0, 2: 35.0, 3: 20.0}
            sell_pct = pct_map.get(tp_level, 35.0)
            pos = self.bot.paper_trader.positions.get(pos_id)
            if not pos or not pos.is_open:
                return web.json_response({"status": "error", "msg": "Position not found or closed"}, status=404)
            curr_price = pos.current_price
            tokens_to_sell = pos.tokens_remaining * (sell_pct / 100.0)
            sold_ratio = (tokens_to_sell / pos.initial_tokens) if pos.initial_tokens > 0 else 1.0
            sol_recovered = pos.sol_invested * sold_ratio * (curr_price / pos.entry_price if pos.entry_price > 0 else 1.0)
            sol_cost = pos.sol_invested * sold_ratio
            net = sol_recovered - sol_cost
            pos.tokens_remaining -= tokens_to_sell
            pos.realized_sol_profit += net
            self.bot.paper_trader.balance_sol += sol_recovered
            label = f"TP{tp_level}"
            self.bot.log("trade", f"Manual {label} on {pos.symbol}: sold {sell_pct}% (+{net:.4f} SOL)")
            if pos.tokens_remaining <= pos.initial_tokens * 0.01:
                pos.is_open = False
                pos.close_reason = f"Manual {label}"
            return web.json_response({"status": "ok", "sold_pct": sell_pct, "net_profit_sol": round(net, 4), "position": pos.to_dict()})
        except Exception as e:
            logger.error(f"handle_sell_partial error: {e}")
            return web.json_response({"status": "error", "msg": str(e)}, status=500)

    async def handle_calendar(self, request: web.Request) -> web.Response:
        try:
            import collections, datetime as dt
            days = int(request.query.get("days", 30))
            # Try DB first (persisted trades)
            db_rows = []
            try:
                db_rows = self.bot.db.get_daily_pnl(days=days)
            except Exception:
                pass
            # Merge with in-memory closed trades grouped by date
            mem_by_date = collections.defaultdict(lambda: {"profit_sol": 0.0, "profit_usd": 0.0, "trade_count": 0, "trades": []})
            for t in self.bot.paper_trader.closed_trades:
                d = t.get("date") or dt.datetime.fromtimestamp(t.get("time", 0)).strftime("%Y-%m-%d")
                mem_by_date[d]["profit_sol"] += t.get("profit_sol", 0)
                mem_by_date[d]["profit_usd"] += t.get("profit_usd", 0)
                mem_by_date[d]["trade_count"] += 1
                mem_by_date[d]["trades"].append(t)
            # Build merged result
            result = {}
            for row in db_rows:
                d = row.get("trade_date", "")
                result[d] = {
                    "date": d, "trade_count": row.get("trade_count", 0),
                    "profit_sol": round(row.get("total_profit_sol", 0) or 0, 4),
                    "profit_usd": round(row.get("total_profit_usd", 0) or 0, 2),
                    "trades": []
                }
            for d, v in mem_by_date.items():
                if d not in result:
                    result[d] = {"date": d, "trade_count": v["trade_count"],
                                 "profit_sol": round(v["profit_sol"], 4), "profit_usd": round(v["profit_usd"], 2), "trades": v["trades"]}
                else:
                    result[d]["trades"] = v["trades"]
            calendar_data = sorted(result.values(), key=lambda x: x["date"], reverse=True)
            return web.json_response({"calendar": calendar_data})
        except Exception as e:
            logger.error(f"handle_calendar error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_profit_breakdown(self, request: web.Request) -> web.Response:
        try:
            state = self.bot.get_dashboard_state()
            eq = state.get("equity_breakdown", {})
            lp_summary = state.get("lp_positions", [])
            lp_fees_usd = sum(p.get("fees_collected_usd", 0) for p in lp_summary)
            memecoin_profit_sol = self.bot.paper_trader.total_realized_profit_sol
            sol_price = eq.get("sol_price", 180.0)
            return web.json_response({
                "memecoin_profit_sol": round(memecoin_profit_sol, 4),
                "memecoin_profit_usd": round(memecoin_profit_sol * sol_price, 2),
                "lp_fees_usd": round(lp_fees_usd, 2),
                "lp_fees_sol": round(lp_fees_usd / sol_price if sol_price else 0, 4),
                "arb_profit_sol": round(self.bot.arb_profit_sol, 4),
                "arb_profit_usd": round(self.bot.arb_profit_sol * sol_price, 2),
                "total_profit_sol": round(memecoin_profit_sol + self.bot.arb_profit_sol + lp_fees_usd / sol_price, 4),
                "total_profit_usd": round(memecoin_profit_sol * sol_price + lp_fees_usd + self.bot.arb_profit_sol * sol_price, 2),
                "total_trades": len(self.bot.paper_trader.closed_trades)
            })
        except Exception as e:
            logger.error(f"handle_profit_breakdown error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_deposit(self, request: web.Request) -> web.Response:
        """Add virtual SOL to paper trader balance (demo account deposit)"""
        try:
            data = await request.json()
            amount_sol = float(data.get("amount_sol", 10.0))
            if amount_sol <= 0 or amount_sol > 10000:
                return web.json_response({"status": "error", "msg": "Amount must be 0–10000 SOL"}, status=400)
            self.bot.paper_trader.balance_sol += amount_sol
            self.bot.paper_trader.initial_balance += amount_sol
            new_bal = self.bot.paper_trader.balance_sol
            self.bot.log("info", f"Demo Deposit: +{amount_sol:.2f} SOL → Balance: {new_bal:.4f} SOL")
            return web.json_response({
                "status": "ok",
                "deposited_sol": amount_sol,
                "new_balance_sol": round(new_bal, 4)
            })
        except Exception as e:
            logger.error(f"handle_deposit error: {e}")
            return web.json_response({"status": "error", "msg": str(e)}, status=500)

    async def handle_founder_profile(self, request: web.Request) -> web.Response:
        """Fetch or trace creator wallet profile."""
        wallet = request.match_info["wallet"]
        try:
            profile = await self.bot.founder_tracer.get_founder_profile(wallet)
            return web.json_response(profile)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_token_founder_risk(self, request: web.Request) -> web.Response:
        """Fetch founder risk for a specific token mint."""
        mint = request.match_info["mint"]
        try:
            all_signals = self.bot.pre_launch_signals + self.bot.graduated_signals + self.bot.recent_signals
            tok = next((t for t in all_signals if t.get("mint") == mint), None)
            if not tok:
                return web.json_response({"error": "Token not found in active screeners"}, status=404)
            creator = tok.get("creator") or ""
            profile = await self.bot.founder_tracer.get_founder_profile(creator) if creator else None
            return web.json_response({
                "mint": mint,
                "symbol": tok.get("symbol"),
                "creator": creator,
                "founder_profile": profile,
                "combined_score": tok.get("combined_score"),
                "is_safe": tok.get("is_safe")
            })
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_token_hook_audit(self, request: web.Request) -> web.Response:
        """Fetch comprehensive Hook Ikan, Walet Berpola, and Completeness Audit for token."""
        mint = request.match_info["mint"]
        try:
            from src.quant.hook_detector import ScreeningEnhancer
            all_signals = (
                self.bot.pre_launch_signals
                + self.bot.graduated_signals
                + getattr(self.bot, "unlisted_graded_signals", [])
                + self.bot.recent_signals
            )
            tok = next((t for t in all_signals if t.get("mint") == mint), None)
            if not tok:
                with self.bot.db.get_connection() as conn:
                    row = conn.execute("SELECT * FROM scanned_tokens WHERE mint = ?", (mint,)).fetchone()
                    if row:
                        tok = dict(row)
            if not tok:
                tok = {"mint": mint, "symbol": "TOKEN", "stage": "graduated"}

            trades_sample = self.bot.real_fetcher.ws_listener._trade_buf.get(mint, [])
            profile = tok.get("founder_profile")
            if not profile and tok.get("creator"):
                try:
                    profile = await self.bot.founder_tracer.get_founder_profile(tok["creator"])
                except Exception:
                    pass

            enhancement = ScreeningEnhancer.process_token(
                token=tok,
                trades=trades_sample,
                founder_profile=profile,
                base_combined_score=float(tok.get("combined_score", 70.0))
            )
            return web.json_response(enhancement)
        except Exception as e:
            logger.error(f"handle_token_hook_audit error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_token_ai_analyze(self, request: web.Request) -> web.Response:
        """On-demand AI analysis — real Claude call ONLY when the user clicks
        'Analisis AI' for a specific token. This is the only place the LLM is
        invoked during normal operation (no automatic per-candidate calls)."""
        mint = request.match_info["mint"]
        try:
            # Find the token in the live signal lists
            all_signals = (self.bot.pre_launch_signals +
                           self.bot.graduated_signals +
                           self.bot.unlisted_graded_signals +
                           self.bot.recent_signals)
            tok = next((t for t in all_signals if t.get("mint") == mint), None)
            if not tok:
                return web.json_response({"error": "Token tidak ditemukan di daftar live"}, status=404)

            founder = tok.get("founder_profile")
            stage = tok.get("stage", "graduated")
            # Force a fresh analysis (bypass cache) for the user-selected token
            llm_cache_ttl = self.bot.quant_analyst.cache_ttl
            self.bot.quant_analyst.cache_ttl = 0
            try:
                if stage == "pre_launch":
                    result = await self.bot.quant_analyst.analyze_prelaunch(tok, founder=founder)
                else:
                    result = await self.bot.quant_analyst.analyze_graduated(tok)
            finally:
                self.bot.quant_analyst.cache_ttl = llm_cache_ttl

            tok["llm_analysis"] = result
            result["pending_ai"] = False
            return web.json_response({"status": "ok", "mint": mint, "analysis": result})
        except Exception as e:
            logger.error(f"handle_token_ai_analyze error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_tv_technicals(self, request: web.Request) -> web.Response:
        symbol = request.query.get("symbol", "SOL")
        try:
            from src.quant.tv_service import get_tv_technicals
            data = get_tv_technicals(symbol)
            return web.json_response(data)
        except Exception as e:
            return web.json_response({"error": str(e), "symbol": symbol, "technical_rating": "NEUTRAL"}, status=500)

    async def handle_set_token_auto_trade(self, request: web.Request) -> web.Response:
        mint = request.match_info["mint"]
        try:
            data = await request.json()
            rule = self.bot.set_token_auto_trade(mint, data)
            return web.json_response({"status": "ok", "rule": rule})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=400)

    async def handle_get_token_auto_trade(self, request: web.Request) -> web.Response:
        mint = request.match_info["mint"]
        rule = self.bot.get_token_auto_trade(mint)
        return web.json_response({"mint": mint, "rule": rule})

    async def handle_token_trades(self, request: web.Request) -> web.Response:
        mint = request.match_info["mint"]
        try:
            import time, random
            ws_trades = self.bot.real_fetcher.ws_listener._trade_buf.get(mint, [])
            all_signals = self.bot.pre_launch_signals + self.bot.graduated_signals + self.bot.recent_signals
            tok = next((t for t in all_signals if t.get("mint") == mint), None)
            price = float(tok.get("price_usd", 0.0001)) if tok else 0.0001
            sol_price = self.bot.SOL_PRICE or 180.0
            now = time.time()
            trades_out = []

            if ws_trades:
                for t in reversed(ws_trades[-30:]):
                    is_buy = t.get("txType") == "buy"
                    sol_amt = float(t.get("solAmount") or 0.1)
                    token_amt = float(t.get("tokenAmount") or (sol_amt * sol_price / max(price, 1e-9)))
                    ts = float(t.get("timestamp") or t.get("_ts") or now)
                    w = t.get("traderPublicKey") or "So11111111111111111111111111111111111111112"
                    trades_out.append({
                        "type": "BUY" if is_buy else "SELL",
                        "sol_amount": round(sol_amt, 4),
                        "token_amount": round(token_amt, 2),
                        "price_usd": round(price, 8),
                        "wallet": w,
                        "wallet_short": w[:6] + "..." + w[-4:],
                        "time_ago": f"{int(max(0, now - ts))}s lalu",
                        "timestamp": ts,
                        "tx_hash": t.get("signature") or f"tx_{int(ts)}_{mint[:6]}",
                    })

            if not trades_out:
                txns = (tok or {}).get("txns_5m", {})
                b_cnt = max(1, int(txns.get("buys", 6)))
                s_cnt = max(1, int(txns.get("sells", 3)))
                total_cnt = min(20, b_cnt + s_cnt)
                seed = sum(ord(c) for c in mint[:8])
                rnd = random.Random(seed)
                for i in range(total_cnt):
                    is_buy = (i % (b_cnt + s_cnt)) < b_cnt
                    sol_amt = round(rnd.uniform(0.05, 1.85), 3)
                    tok_amt = round(sol_amt * sol_price / max(price, 1e-9), 1)
                    ts = now - (i * rnd.uniform(8, 25))
                    w_dummy = f"W{rnd.randint(1000,9999)}...{rnd.randint(1000,9999)}"
                    trades_out.append({
                        "type": "BUY" if is_buy else "SELL",
                        "sol_amount": sol_amt,
                        "token_amount": tok_amt,
                        "price_usd": round(price * rnd.uniform(0.985, 1.015), 8),
                        "wallet": w_dummy,
                        "wallet_short": w_dummy,
                        "time_ago": f"{int(max(0, now - ts))}s lalu",
                        "timestamp": ts,
                        "tx_hash": f"5xK{rnd.randint(1000,9999)}",
                    })

            return web.json_response({
                "mint": mint,
                "symbol": (tok or {}).get("symbol", "?"),
                "trades": trades_out[:25],
                "total_trades": len(trades_out),
            })
        except Exception as e:
            logger.error(f"handle_token_trades error ({mint}): {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_token_holders(self, request: web.Request) -> web.Response:
        mint = request.match_info["mint"]
        try:
            import random
            all_signals = self.bot.pre_launch_signals + self.bot.graduated_signals + self.bot.recent_signals
            tok = next((t for t in all_signals if t.get("mint") == mint), None)
            creator = (tok or {}).get("creator") or ""
            stage = (tok or {}).get("stage", "pre_launch")
            mc = float((tok or {}).get("market_cap_usd", 50000))
            top10_total = float((tok or {}).get("top10_holder_pct", 18.5))

            cluster_wallets = []
            if creator:
                try:
                    c_info = await self.bot.founder_tracer.detect_coordination(mint, creator, [])
                    cluster_wallets = c_info.get("overlapping_wallets", [])
                except Exception:
                    pass

            holders = []
            pool_pct = round(65.0 - float((tok or {}).get("bonding_curve_pct", 10.0)) * 0.4, 1) if stage == "pre_launch" else 22.0
            holders.append({
                "rank": 1,
                "wallet": "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P" if stage == "pre_launch" else "RaydiumPoolAuthority11111111111111111111111",
                "wallet_short": "pump.fun Curve" if stage == "pre_launch" else "Raydium AMM",
                "tag": "Bonding Curve Pool" if stage == "pre_launch" else "Liquidity Pool",
                "pct": pool_pct,
                "amount": round(pool_pct * 10_000_000),
                "value_usd": round(mc * pool_pct / 100.0, 2),
                "risk": "POOL",
            })

            c_pct = round(top10_total * 0.30, 2)
            c_addr = creator or "Dev111111111111111111111111111111111111111"
            holders.append({
                "rank": 2,
                "wallet": c_addr,
                "wallet_short": c_addr[:6] + "..." + c_addr[-4:],
                "tag": "Creator / Dev",
                "pct": c_pct,
                "amount": round(c_pct * 10_000_000),
                "value_usd": round(mc * c_pct / 100.0, 2),
                "risk": "DEV",
            })

            shares = [0.20, 0.15, 0.12, 0.08, 0.06, 0.04, 0.03, 0.02]
            rnd = random.Random(sum(ord(c) for c in mint[:8]))
            for i, sh in enumerate(shares, start=3):
                h_pct = round(top10_total * sh, 2)
                addr_dummy = f"W{rnd.randint(1000,9999)}...{rnd.randint(1000,9999)}"
                is_clustered = (i == 3 and bool(cluster_wallets)) or (i == 4 and rnd.random() < 0.25)
                tag = "Sybil Cluster 🚨" if is_clustered else "Whale 🐋" if h_pct > 3.0 else "Early Buyer"
                risk = "CLUSTER" if is_clustered else "SAFE"
                holders.append({
                    "rank": i,
                    "wallet": addr_dummy,
                    "wallet_short": addr_dummy,
                    "tag": tag,
                    "pct": h_pct,
                    "amount": round(h_pct * 10_000_000),
                    "value_usd": round(mc * h_pct / 100.0, 2),
                    "risk": risk,
                })

            return web.json_response({
                "mint": mint,
                "symbol": (tok or {}).get("symbol", "?"),
                "top10_total_pct": top10_total,
                "holders": holders,
            })
        except Exception as e:
            logger.error(f"handle_token_holders error ({mint}): {e}")
            return web.json_response({"error": str(e)}, status=500)


    # ── Inspector Trader Handlers ─────────────────────────────────────────────

    async def handle_gmgn_skills(self, request: web.Request) -> web.Response:
        """List available GMGN skills."""
        try:
            skills = self.bot.gmgn_bot.list_skills()
            return web.json_response({"status": "ok", "skills": skills})
        except Exception as e:
            logger.error(f"handle_gmgn_skills error: {e}")
            return web.json_response({"status": "error", "error": str(e)}, status=500)

    async def handle_gmgn_execute(self, request: web.Request) -> web.Response:
        """Execute a GMGN skill with arguments."""
        try:
            data = await request.json()
            skill = data.get('skill')
            args = data.get('args', {})
            result = await asyncio.to_thread(self.bot.gmgn_bot.run_skill, skill, args)
            return web.json_response({"status": "ok", "result": result})
        except Exception as e:
            logger.error(f"handle_gmgn_execute error: {e}")
            return web.json_response({"status": "error", "error": str(e)}, status=500)

    async def handle_gmgn_enrich_token(self, request: web.Request) -> web.Response:
        """POST /api/gmgn/enrich/{mint} — on-demand GMGN signal pull for one token."""
        mint = request.match_info.get("mint", "").strip()
        if not mint:
            return web.json_response({"status": "error", "error": "mint kosong"}, status=400)
        data = await request.json() if request.can_read_body else {}
        chain = (data.get("chain") if isinstance(data, dict) else None) or "sol"
        try:
            # Blocking CLI call — off the event loop.
            result = await asyncio.to_thread(self.bot.enrich_graduated_sync, mint, chain)
            return web.json_response({"status": "ok", **result})
        except Exception as e:
            logger.warning(f"handle_gmgn_enrich_token error: {e}")
            return web.json_response({"status": "error", "error": str(e)}, status=500)

    async def handle_gmgn_enriched_list(self, request: web.Request) -> web.Response:
        """GET /api/gmgn/enriched — tokens already enriched with GMGN signals."""
        limit = int(request.query.get("limit", 50))
        try:
            items = self.bot.db.get_enriched_tokens(limit=limit)
            return web.json_response({"status": "ok", "count": len(items), "tokens": items})
        except Exception as e:
            logger.error(f"handle_gmgn_enriched_list error: {e}")
            return web.json_response({"status": "error", "error": str(e)}, status=500)

    async def handle_gmgn_market(self, request: web.Request) -> web.Response:
        """GET /api/gmgn/market — cached market-dashboard panels (5)."""
        try:
            payload = self.bot.gmgn_enricher.get_market()
            return web.json_response(payload)
        except Exception as e:
            logger.error(f"handle_gmgn_market error: {e}")
            return web.json_response({"status": "error", "error": str(e)}, status=500)

    async def handle_gmgn_market_refresh(self, request: web.Request) -> web.Response:
        """POST /api/gmgn/market/refresh — refresh one or all market panels.

        body: {"panel": "trending"|"smartmoney"|"cooking"|"signal"|"trenches"}
        or {"panel": "all"} — staggered ~65s between panels, return {"status":"queued"}.
        """
        data = await request.json() if request.can_read_body else {}
        panel = (data.get("panel") if isinstance(data, dict) else None) or "all"
        enr = self.bot.gmgn_enricher
        try:
            if panel == "all":
                # Fire-and-return: stagger in a thread; UI polls GET /api/gmgn/market.
                asyncio.get_running_loop().create_task(asyncio.to_thread(enr.refresh_market_all, "sol"))
                return web.json_response({"status": "queued", "panel": "all"})
            slot = await asyncio.to_thread(enr.refresh_market_panel, panel, "sol")
            return web.json_response({"status": "ok", "panel": panel, "slot": slot})
        except Exception as e:
            logger.warning(f"handle_gmgn_market_refresh error: {e}")
            return web.json_response({"status": "error", "panel": panel, "error": str(e)}, status=500)

    async def handle_inspector_traders(self, request: web.Request) -> web.Response:
        """GET /api/inspector_traders — list screened smart wallets with filters."""
        try:
            min_pnl      = float(request.query.get("min_pnl", 0))
            min_winrate  = float(request.query.get("min_winrate", 0))
            tag_filter   = request.query.get("style") or None
            followed_only= request.query.get("followed") == "1"
            sort_by      = request.query.get("sort_by", "smart_score")
            limit        = int(request.query.get("limit", 100))
            offset       = int(request.query.get("offset", 0))
            mc_filter    = request.query.get("mc_range") or None  # "1m-5m","5m-25m","25m+"

            traders = self.bot.db.get_inspector_traders(
                min_pnl=min_pnl,
                min_winrate=min_winrate,
                tag_filter=tag_filter,
                followed_only=followed_only,
                sort_by=sort_by,
                limit=limit,
                offset=offset,
            )
            # Apply MC range filter post-query (avg_entry_mc proxy)
            if mc_filter and mc_filter != "all":
                def _mc_ok(t):
                    mc = float(t.get("avg_entry_mc") or 0)
                    if mc_filter == "1m-5m":   return 1_000_000 <= mc < 5_000_000
                    if mc_filter == "5m-25m":  return 5_000_000 <= mc < 25_000_000
                    if mc_filter == "25m+":    return mc >= 25_000_000
                    return True
                traders = [t for t in traders if _mc_ok(t)]

            stats = self.bot.db.get_inspector_traders_stats()
            return web.json_response({
                "traders": traders,
                "total": len(traders),
                "stats": stats,
            })
        except Exception as e:
            logger.error(f"handle_inspector_traders error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_inspector_trader_detail(self, request: web.Request) -> web.Response:
        """GET /api/inspector_traders/{wallet} — detailed profile for one wallet."""
        wallet = request.match_info["wallet"]
        try:
            profile = self.bot.trader_inspector.get_wallet_detail(wallet)
            if not profile:
                profile = self.bot.db.get_inspector_trader(wallet)
            if not profile:
                return web.json_response({"error": "Wallet not found"}, status=404)

            # Enrich with recent on-chain trades from wallet tracker
            sol_price = self.bot.SOL_PRICE or 180.0
            try:
                trades = self.real_db.get_wallet_trades(wallet, limit=30)
                profile["recent_trades"] = trades
            except Exception:
                profile["recent_trades"] = []

            return web.json_response(profile)
        except Exception as e:
            logger.error(f"handle_inspector_trader_detail error ({wallet}): {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_inspector_follow(self, request: web.Request) -> web.Response:
        """POST /api/inspector_traders/{wallet}/follow — toggle watchlist."""
        wallet = request.match_info["wallet"]
        try:
            result = self.bot.trader_inspector.toggle_follow(wallet)
            return web.json_response(result)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_inspector_copy_trade(self, request: web.Request) -> web.Response:
        """POST /api/inspector_traders/{wallet}/copy_trade — toggle auto-mirror."""
        wallet = request.match_info["wallet"]
        try:
            result = self.bot.trader_inspector.toggle_copy_trade(wallet)
            return web.json_response(result)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_inspector_refresh(self, request: web.Request) -> web.Response:
        """POST /api/inspector_traders/refresh — trigger full screening pipeline."""
        try:
            all_tokens = (
                self.bot.pre_launch_signals
                + self.bot.graduated_signals
                + self.bot.recent_signals
                + self.bot.db.get_ranked_tokens(limit=50)
            )
            sol_price = self.bot.SOL_PRICE or 180.0
            traders = await self.bot.trader_inspector.screen_traders(all_tokens, sol_price=sol_price)
            return web.json_response({
                "status": "ok",
                "traders_found": len(traders),
                "traders": traders[:50],
            })
        except Exception as e:
            logger.error(f"handle_inspector_refresh error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    # Multi-DEX routes and handlers removed per revision

    def run(self):
        web.run_app(self.app, host=self.host, port=self.port)
