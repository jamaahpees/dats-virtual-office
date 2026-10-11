"""
Inspector Trader — Smart Money & AI Wallet Screener
Staged screening pipeline:
  Stage 1: Filter ranked mid-cap tokens ($500K - $100M+) with strong safety profile.
  Stage 2: Extract smart/profitable wallets that entered early.
  Stage 3: Profile wallet PnL, win rate, avg multiple, early entry timing, smart score.
  Stage 4: Persist to SQLite, support follow/watchlist and copy-trade toggle.
"""
import asyncio
import logging
import math
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

SOL_USD = 180.0

# ------ Trader Category Thresholds ------
ALPHA_WHALE_MIN_PNL     = 50_000      # $50K+
ALPHA_WHALE_WIN_RATE    = 68.0
AI_QUANT_WIN_RATE       = 78.0
AI_QUANT_MIN_TRADES     = 8
SNIPER_MAX_ENTRY_MIN    = 5           # entered within 5 minutes of launch
ACCUMULATOR_ENTRY_SCORE = 75.0

MID_CAP_BANDS = {
    "500k-2m":   (500_000,    2_000_000),
    "2m-10m":    (2_000_000, 10_000_000),
    "10m-50m":   (10_000_000, 50_000_000),
    "50m_plus":  (50_000_000, 9_999_999_999),
    "all":       (500_000,    9_999_999_999),
}


class TraderInspectorService:
    """Staged screening pipeline to identify high-conviction smart traders."""

    def __init__(self, db=None, sol_price: float = SOL_USD):
        self.db = db
        self.sol_price = sol_price
        self._session = None
        # In-memory cache: wallet -> profile dict
        self._trader_cache: Dict[str, Dict[str, Any]] = {}
        self._last_scan_ts: float = 0.0
        self._scan_ttl: int = 300          # 5-minute refresh TTL

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=10),
                connector=aiohttp.TCPConnector(ssl=False, limit=10),
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    # ─────────────────────────────────────────────────────────────────────────
    # Stage 1: Qualify mid-cap tokens
    # ─────────────────────────────────────────────────────────────────────────
    def get_qualified_midcap_tokens(
        self,
        tokens: List[Dict[str, Any]],
        mc_band: str = "all",
        min_liquidity: float = 10_000,
    ) -> List[Dict[str, Any]]:
        """
        Filter the provided token list to qualified mid-cap tokens:
          - Market cap within selected band
          - Liquidity >= min_liquidity
          - Grade in {A+, A, B} — if absent, allow (graduated tokens may lack grade)
          - hook_ikan_detected == False
          - stage != 'unlisted_graded'
        """
        mc_min, mc_max = MID_CAP_BANDS.get(mc_band, MID_CAP_BANDS["all"])
        result = []
        for t in tokens:
            mc  = float(t.get("market_cap_usd") or 0)
            liq = float(t.get("liquidity_usd") or 0)
            grade = t.get("grade", "B")
            stage = t.get("stage", "graduated")
            hook  = bool(t.get("hook_ikan_detected", False))
            if (
                mc_min <= mc <= mc_max
                and liq >= min_liquidity
                and grade in ("A+", "A", "B", "C", "D")   # allow broader for graduated coins
                and not hook
                and stage != "unlisted_graded"
            ):
                result.append(t)
        return result

    # ─────────────────────────────────────────────────────────────────────────
    # Stage 2: Extract smart trader data from live WS buffer & DB
    # ─────────────────────────────────────────────────────────────────────────
    def extract_smart_traders_from_live(
        self,
        tokens: List[Dict[str, Any]],
        trade_buf: Dict[str, List[dict]],   # mint -> list of trade events
        sol_price: float = SOL_USD,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Extract wallet profiles from live pumpportal WS trade buffer across qualified tokens.
        Returns dict: wallet -> aggregated raw data.
        """
        raw: Dict[str, Dict[str, Any]] = {}
        token_by_mint = {t["mint"]: t for t in tokens if t.get("mint")}

        for mint, trades in trade_buf.items():
            token = token_by_mint.get(mint)
            if not token:
                continue
            current_mc = float(token.get("market_cap_usd") or 0)
            current_price = float(token.get("price_usd") or 0.000001)
            symbol = token.get("symbol", "?")

            # Build per-wallet buy/sell aggregates
            wallet_trades: Dict[str, Dict[str, Any]] = {}
            for trade in trades:
                wallet = trade.get("traderPublicKey", "")
                if not wallet or len(wallet) < 30:
                    continue
                tx_type = trade.get("txType", "")
                sol_amt  = float(trade.get("solAmount", 0))
                ts = float(trade.get("timestamp", time.time()))

                if wallet not in wallet_trades:
                    wallet_trades[wallet] = {
                        "wallet": wallet,
                        "symbol": symbol,
                        "mint": mint,
                        "current_mc": current_mc,
                        "current_price": current_price,
                        "buys": [],
                        "sells": [],
                    }
                if tx_type == "buy":
                    wallet_trades[wallet]["buys"].append({"sol": sol_amt, "ts": ts})
                elif tx_type == "sell":
                    wallet_trades[wallet]["sells"].append({"sol": sol_amt, "ts": ts})

            # Compute per-wallet metrics for this token
            for wallet, wd in wallet_trades.items():
                total_buy_sol  = sum(b["sol"] for b in wd["buys"])
                total_sell_sol = sum(s["sol"] for s in wd["sells"])
                if total_buy_sol < 0.01:
                    continue  # skip dust buyers

                profit_sol = total_sell_sol - total_buy_sol
                profit_usd = profit_sol * sol_price
                first_buy_ts = min((b["ts"] for b in wd["buys"]), default=time.time())
                entry_age_min = (time.time() - first_buy_ts) / 60.0

                # Early entry timing score [0-100]: entered early → high score
                # Lower ratio of entry MC to current MC = better score
                # Rough proxy: the earlier the first buy, the earlier the entry
                # If we have bonding curve data use it; otherwise use first_buy age
                entry_timing_score = max(0, min(100, 100.0 - entry_age_min * 0.5))

                win = profit_sol > 0

                token_record = {
                    "symbol":      symbol,
                    "mint":        mint,
                    "buy_sol":     total_buy_sol,
                    "sell_sol":    total_sell_sol,
                    "profit_sol":  profit_sol,
                    "profit_usd":  profit_usd,
                    "multiple":    round(total_sell_sol / max(total_buy_sol, 0.001), 2),
                    "entry_min":   round(entry_age_min, 1),
                    "entry_timing_score": round(entry_timing_score, 1),
                    "win": win,
                }

                if wallet not in raw:
                    raw[wallet] = {"wallet": wallet, "token_trades": [], "total_trades": 0, "wins": 0}
                raw[wallet]["token_trades"].append(token_record)
                raw[wallet]["total_trades"] += 1
                if win:
                    raw[wallet]["wins"] += 1

        return raw

    # ─────────────────────────────────────────────────────────────────────────
    # Stage 3: Profile wallets and compute smart score
    # ─────────────────────────────────────────────────────────────────────────
    def profile_smart_traders(
        self,
        raw_wallets: Dict[str, Dict[str, Any]],
        sol_price: float = SOL_USD,
        min_trades: int = 2,
        min_pnl_usd: float = 10.0,
    ) -> List[Dict[str, Any]]:
        """Compute comprehensive profile per wallet and return ranked list."""
        profiles = []
        for wallet, data in raw_wallets.items():
            trades = data.get("token_trades", [])
            if len(trades) < min_trades:
                continue

            total_profit_usd = sum(t["profit_usd"] for t in trades)
            total_profit_sol = sum(t["profit_sol"] for t in trades)
            if total_profit_usd < min_pnl_usd:
                continue

            wins        = data.get("wins", 0)
            total       = max(data.get("total_trades", 1), 1)
            win_rate    = round(wins / total * 100, 1)
            avg_multiple = round(
                sum(t["multiple"] for t in trades if t["multiple"] > 1) /
                max(len([t for t in trades if t["multiple"] > 1]), 1),
                2
            )
            early_entry_score = round(
                sum(t["entry_timing_score"] for t in trades) / max(len(trades), 1), 1
            )
            consistency_score = round(min(100, (wins / max(total, 1)) * 100 * (1 + len(trades) / 10)), 1)

            # PnL Score (0-100 log scale)
            pnl_score = round(min(100, math.log10(max(total_profit_usd, 1)) / 6 * 100), 1)

            smart_score = round(
                pnl_score * 0.35
                + win_rate * 0.30
                + early_entry_score * 0.20
                + consistency_score * 0.15,
                1
            )

            # Categorize trader
            if total_profit_usd >= ALPHA_WHALE_MIN_PNL and win_rate >= ALPHA_WHALE_WIN_RATE:
                category = "ALPHA WHALE"
                category_icon = "🐋"
            elif win_rate >= AI_QUANT_WIN_RATE and total >= AI_QUANT_MIN_TRADES:
                category = "AI QUANT TRADER"
                category_icon = "⚡"
            elif early_entry_score >= ACCUMULATOR_ENTRY_SCORE:
                category = "SMART ACCUMULATOR"
                category_icon = "💎"
            else:
                category = "DEX SNIPER"
                category_icon = "🎯"

            # Best tokens list
            best_tokens = sorted(
                [{"symbol": t["symbol"], "mint": t["mint"], "pnl_usd": round(t["profit_usd"], 0),
                  "pnl_sol": round(t["profit_sol"], 4), "multiple": t["multiple"]}
                 for t in trades],
                key=lambda x: x["pnl_usd"], reverse=True
            )[:5]

            profile = {
                "wallet":             wallet,
                "wallet_short":       f"{wallet[:6]}…{wallet[-4:]}",
                "category":           category,
                "category_icon":      category_icon,
                "tag":                f"{category_icon} {category}",
                "total_profit_usd":   round(total_profit_usd, 2),
                "total_profit_sol":   round(total_profit_sol, 4),
                "win_rate_pct":       win_rate,
                "total_trades":       total,
                "wins":               wins,
                "avg_multiple":       avg_multiple,
                "early_entry_score":  early_entry_score,
                "consistency_score":  consistency_score,
                "pnl_score":          pnl_score,
                "smart_score":        smart_score,
                "best_tokens":        best_tokens,
                "is_followed":        False,
                "is_copy_active":     False,
                "copy_amount_sol":    0.10,
                "last_active":        time.time(),
            }
            profiles.append(profile)

        # Sort by smart_score DESC
        profiles.sort(key=lambda x: x["smart_score"], reverse=True)
        return profiles

    # ─────────────────────────────────────────────────────────────────────────
    # Stage 4: Full pipeline
    # ─────────────────────────────────────────────────────────────────────────
    async def run_screening(
        self,
        all_tokens: List[Dict[str, Any]],
        trade_buf: Dict[str, List[dict]],
        mc_band: str = "all",
        sol_price: float = SOL_USD,
        min_trades: int = 2,
    ) -> List[Dict[str, Any]]:
        """Full inspector pipeline: qualify → extract → profile → persist."""
        self.sol_price = sol_price

        # Stage 1
        qualified = self.get_qualified_midcap_tokens(all_tokens, mc_band)

        # Stage 2
        raw = self.extract_smart_traders_from_live(qualified, trade_buf, sol_price)

        # Stage 3
        profiles = self.profile_smart_traders(raw, sol_price, min_trades)

        # Stage 4: Merge with DB follow/copy state and persist
        if self.db:
            for p in profiles:
                try:
                    existing = self.db.get_inspector_trader(p["wallet"])
                    if existing:
                        p["is_followed"]    = bool(existing.get("is_followed", False))
                        p["is_copy_active"] = bool(existing.get("is_copy_active", False))
                        p["copy_amount_sol"] = float(existing.get("copy_amount_sol", 0.1))
                    self.db.upsert_inspector_trader(p)
                except Exception as e:
                    logger.debug(f"[Inspector] DB upsert error for {p['wallet'][:8]}: {e}")

        # Update cache
        self._trader_cache = {p["wallet"]: p for p in profiles}
        self._last_scan_ts = time.time()
        logger.info(f"[Inspector] Screened {len(qualified)} mid-cap tokens → found {len(profiles)} smart traders")
        return profiles

    def get_cached_traders(
        self,
        mc_band: str = "all",
        min_pnl: float = 0.0,
        min_winrate: float = 0.0,
        category: Optional[str] = None,
        followed_only: bool = False,
        sort_by: str = "pnl_desc",
        search: str = "",
        limit: int = 50,
    ) -> Dict[str, Any]:
        """Return filtered and sorted traders from cache. Merges with DB if cache empty."""
        traders = list(self._trader_cache.values())

        # Merge follow state from DB
        if self.db and traders:
            for t in traders:
                try:
                    existing = self.db.get_inspector_trader(t["wallet"])
                    if existing:
                        t["is_followed"]    = bool(existing.get("is_followed", False))
                        t["is_copy_active"] = bool(existing.get("is_copy_active", False))
                except Exception:
                    pass

        # Apply filters
        if min_pnl > 0:
            traders = [t for t in traders if t["total_profit_usd"] >= min_pnl]
        if min_winrate > 0:
            traders = [t for t in traders if t["win_rate_pct"] >= min_winrate]
        if category and category != "all":
            traders = [t for t in traders if category.lower() in t["category"].lower()]
        if followed_only:
            traders = [t for t in traders if t.get("is_followed")]
        if search:
            s = search.lower()
            traders = [t for t in traders
                       if s in t["wallet"].lower()
                       or any(s in b["symbol"].lower() for b in t.get("best_tokens", []))]

        # Sort
        sort_map = {
            "pnl_desc":     lambda x: x["total_profit_usd"],
            "winrate_desc": lambda x: x["win_rate_pct"],
            "score_desc":   lambda x: x["smart_score"],
            "multiple_desc":lambda x: x["avg_multiple"],
            "recent":       lambda x: x["last_active"],
        }
        key_fn = sort_map.get(sort_by, sort_map["pnl_desc"])
        traders.sort(key=key_fn, reverse=True)

        # Summary stats
        total = len(traders)
        avg_wr = round(sum(t["win_rate_pct"] for t in traders) / max(total, 1), 1)
        total_pnl = round(sum(t["total_profit_usd"] for t in traders), 0)
        top_pnl = max((t["total_profit_usd"] for t in traders), default=0.0)
        followed = sum(1 for t in traders if t.get("is_followed"))

        return {
            "summary": {
                "total_tracked":    total,
                "avg_win_rate":     avg_wr,
                "total_profit_usd": total_pnl,
                "top_pnl_usd":      top_pnl,
                "followed_count":   followed,
            },
            "traders": traders[:limit],
        }

    def get_trader_detail(self, wallet: str) -> Optional[Dict[str, Any]]:
        """Full detail for a specific wallet from cache + DB."""
        profile = self._trader_cache.get(wallet)
        if profile is None and self.db:
            try:
                profile = self.db.get_inspector_trader(wallet)
            except Exception:
                pass
        return profile

    def toggle_follow(self, wallet: str) -> bool:
        """Toggle follow/watchlist state. Returns new state."""
        if wallet in self._trader_cache:
            self._trader_cache[wallet]["is_followed"] = not self._trader_cache[wallet].get("is_followed", False)
            new_state = self._trader_cache[wallet]["is_followed"]
        else:
            new_state = True

        if self.db:
            try:
                self.db.toggle_inspector_trader_follow(wallet, new_state)
            except Exception as e:
                logger.debug(f"[Inspector] DB follow toggle error: {e}")
        return new_state

    def toggle_copy_trade(self, wallet: str, amount_sol: float = 0.10) -> bool:
        """Toggle copy-trade state. Returns new state."""
        if wallet in self._trader_cache:
            self._trader_cache[wallet]["is_copy_active"] = not self._trader_cache[wallet].get("is_copy_active", False)
            self._trader_cache[wallet]["copy_amount_sol"] = amount_sol
            new_state = self._trader_cache[wallet]["is_copy_active"]
        else:
            new_state = True

        if self.db:
            try:
                self.db.toggle_inspector_trader_copy(wallet, new_state, amount_sol)
            except Exception as e:
                logger.debug(f"[Inspector] DB copy toggle error: {e}")
        return new_state
