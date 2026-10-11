"""
Inspector Trader / Smart Trader Screener
Multi-stage pipeline to identify high-PnL smart wallets on ranked mid-cap tokens.
"""
import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DEX_SCREENER_BASE = "https://api.dexscreener.com/latest/dex"
BIRDEYE_BASE      = "https://public-api.birdeye.so/v1"

# Trader style tags
TAG_ALPHA_WHALE   = "ALPHA WHALE"
TAG_SMART_ACCUM   = "SMART ACCUMULATOR"
TAG_AI_QUANT      = "AI QUANT TRADER"
TAG_DEX_SNIPER    = "DEX SNIPER"

STYLE_EMOJI = {
    TAG_ALPHA_WHALE: "🐋",
    TAG_SMART_ACCUM: "💎",
    TAG_AI_QUANT:    "⚡",
    TAG_DEX_SNIPER:  "🎯",
}

MC_MID_MIN  = 500_000
MC_MID_MAX  = 100_000_000
LIQ_MIN     = 25_000


class TraderInspector:
    """
    Multi-stage screener:
      Stage 1 — filter ranked tokens by mid-cap / liquidity / grade / no-hook
      Stage 2 — extract top profitable traders on those tokens
      Stage 3 — compute comprehensive wallet metrics
      Stage 4 — maintain watchlist / copy-trade state
    """

    def __init__(self, db=None):
        self.db = db
        self._session = None
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._cache_ts: Dict[str, float] = {}
        self._cache_ttl = 300

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=12),
                connector=aiohttp.TCPConnector(ssl=False),
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _fetch_json(self, url: str, headers: dict = None) -> Optional[Any]:
        try:
            s = await self._get_session()
            async with s.get(url, headers=headers or {}) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
        except Exception as e:
            logger.debug(f"[Inspector] fetch {url} error: {e}")
        return None

    # Stage 1: Filter Mid-Cap Ranked Tokens
    def _filter_midcap_tokens(self, all_tokens: List[Dict]) -> List[Dict]:
        result = []
        for t in all_tokens:
            mc    = float(t.get("market_cap_usd") or 0)
            liq   = float(t.get("liquidity_usd") or 0)
            grade = (t.get("grade") or "C").upper()
            hook  = bool(t.get("hook_ikan_detected"))
            stage = t.get("stage", "")
            if stage == "unlisted_graded":
                continue
            if hook:
                continue
            if mc < MC_MID_MIN or mc > MC_MID_MAX:
                continue
            if liq < LIQ_MIN:
                continue
            if grade not in ("A+", "A", "B"):
                continue
            result.append(t)
        return result

    # Stage 2: Extract Smart Wallets from Token Traders
    async def _fetch_top_traders_for_token(self, mint: str) -> List[Dict]:
        wallets_raw = []
        # Birdeye top traders (public endpoint)
        birdeye_url = f"{BIRDEYE_BASE}/token/top_traders?address={mint}&time_frame=1W&sort_type=desc&sort_by=volume"
        be_data = await self._fetch_json(birdeye_url)
        if be_data:
            items = (be_data.get("data") or {}).get("items") or []
            for item in items[:20]:
                w = item.get("address", "")
                if w and len(w) > 30:
                    wallets_raw.append({
                        "wallet":           w,
                        "volume_usd":       float(item.get("volume", 0)),
                        "realized_pnl_usd": float(item.get("pnl", 0)),
                        "trade_count":      int(item.get("trade", 0)),
                        "win_count":        int(item.get("winTrade", 0)),
                        "token_mint":       mint,
                        "token_symbol":     item.get("symbol", "?"),
                        "token_mc":         float(item.get("marketCap") or 0),
                    })
        # DexScreener token info for MC
        if not wallets_raw:
            dex_url = f"{DEX_SCREENER_BASE}/tokens/{mint}"
            dex_data = await self._fetch_json(dex_url)
            pairs = (dex_data or {}).get("pairs") or []
            if pairs:
                pair = pairs[0]
                mc_val = float(pair.get("marketCap") or pair.get("fdv") or 0)
                sym = (pair.get("baseToken") or {}).get("symbol", "?")
                # No trader list from DexScreener — return empty, rely on DB
        return wallets_raw

    # Stage 3: Compute Wallet Metrics
    def _classify_trader_tag(self, metrics: Dict) -> str:
        pnl          = float(metrics.get("total_pnl_usd") or 0)
        win_rate     = float(metrics.get("win_rate") or 0)
        trades       = int(metrics.get("total_trades") or 0)
        avg_entry_mc = float(metrics.get("avg_entry_mc") or 1_000_000)
        multiplier   = float(metrics.get("avg_multiplier") or 1.0)
        if pnl > 50_000 and win_rate >= 0.70:
            return TAG_ALPHA_WHALE
        if avg_entry_mc < 500_000 and multiplier >= 3.0:
            return TAG_DEX_SNIPER
        if trades >= 30 and win_rate >= 0.65:
            return TAG_AI_QUANT
        return TAG_SMART_ACCUM

    def _compute_smart_score(self, metrics: Dict) -> int:
        pnl        = min(float(metrics.get("total_pnl_usd") or 0), 200_000)
        win_rate   = float(metrics.get("win_rate") or 0)
        trades     = min(int(metrics.get("total_trades") or 0), 100)
        early_sc   = float(metrics.get("early_entry_score") or 0)
        multiplier = min(float(metrics.get("avg_multiplier") or 1.0), 20.0)
        pnl_score  = (pnl / 200_000) * 25
        wr_score   = win_rate * 30
        td_score   = (trades / 100) * 15
        early_score= early_sc * 15
        mul_score  = (multiplier / 20) * 15
        raw = pnl_score + wr_score + td_score + early_score + mul_score
        return max(0, min(100, round(raw)))

    def _build_wallet_profile(self, wallet: str, raw_trades: List[Dict], sol_price: float = 180.0) -> Dict[str, Any]:
        total_pnl_usd = 0.0
        wins = 0
        total_trades = 0
        entry_mcs = []
        token_pnls: Dict[str, float] = {}
        multipliers = []
        for t in raw_trades:
            pnl  = float(t.get("realized_pnl_usd") or 0)
            tc   = int(t.get("trade_count") or 0)
            wc   = int(t.get("win_count") or 0)
            mc   = float(t.get("token_mc") or 0)
            sym  = t.get("token_symbol", "?")
            vol  = float(t.get("volume_usd") or 1)
            total_pnl_usd += pnl
            total_trades  += tc
            wins          += wc
            if mc > 0:
                entry_mcs.append(mc)
            if vol > 0:
                mult = max(1.0, (vol + pnl) / vol)
                multipliers.append(mult)
            token_pnls[sym] = token_pnls.get(sym, 0.0) + pnl

        win_rate      = wins / max(total_trades, 1)
        avg_entry_mc  = sum(entry_mcs) / len(entry_mcs) if entry_mcs else 5_000_000
        avg_multiplier= sum(multipliers) / len(multipliers) if multipliers else 1.0
        early_entry_score = max(0.0, min(1.0, 1.0 - (avg_entry_mc / MC_MID_MAX)))

        best_tokens = sorted(
            [{"symbol": k, "pnl_usd": round(v, 2)} for k, v in token_pnls.items()],
            key=lambda x: x["pnl_usd"], reverse=True
        )[:5]

        metrics = {
            "total_pnl_usd":     round(total_pnl_usd, 2),
            "win_rate":          round(win_rate, 4),
            "total_trades":      total_trades,
            "avg_entry_mc":      round(avg_entry_mc, 0),
            "avg_multiplier":    round(avg_multiplier, 2),
            "early_entry_score": round(early_entry_score, 3),
        }

        tag = self._classify_trader_tag(metrics)
        smart_score = self._compute_smart_score(metrics)

        is_followed    = False
        is_copy_active = False
        last_active    = int(time.time())
        if self.db and hasattr(self.db, "get_inspector_trader"):
            try:
                stored = self.db.get_inspector_trader(wallet)
                if stored:
                    is_followed    = bool(stored.get("is_followed"))
                    is_copy_active = bool(stored.get("is_copy_active"))
                    last_active    = int(stored.get("last_active") or last_active)
            except Exception:
                pass

        short_wallet = wallet[:6] + "..." + wallet[-4:] if len(wallet) > 12 else wallet
        return {
            "wallet":            wallet,
            "wallet_short":      short_wallet,
            "solscan_url":       f"https://solscan.io/account/{wallet}",
            "tag":               tag,
            "tag_emoji":         STYLE_EMOJI.get(tag, ""),
            "total_pnl_usd":     metrics["total_pnl_usd"],
            "total_pnl_sol":     round(metrics["total_pnl_usd"] / max(sol_price, 1), 4),
            "win_rate_pct":      round(win_rate * 100, 1),
            "total_trades":      metrics["total_trades"],
            "avg_entry_mc":      metrics["avg_entry_mc"],
            "avg_multiplier":    metrics["avg_multiplier"],
            "early_entry_score": metrics["early_entry_score"],
            "smart_score":       smart_score,
            "best_tokens":       best_tokens,
            "is_followed":       is_followed,
            "is_copy_active":    is_copy_active,
            "last_active":       last_active,
            "updated_at":        int(time.time()),
        }

    # Stage 4: Main Screening Pipeline
    async def screen_traders(self, all_tokens: List[Dict], sol_price: float = 180.0, max_tokens: int = 15) -> List[Dict]:
        mid_cap_tokens = self._filter_midcap_tokens(all_tokens)
        if not mid_cap_tokens:
            logger.info("[Inspector] No mid-cap tokens — returning cached/stored traders")
            return self._get_cached_or_stored_traders()

        tokens_to_inspect = mid_cap_tokens[:max_tokens]
        logger.info(f"[Inspector] Stage 2: inspecting {len(tokens_to_inspect)} mid-cap tokens")

        wallet_raw_map: Dict[str, List[Dict]] = {}
        tasks = [self._fetch_top_traders_for_token(t["mint"]) for t in tokens_to_inspect]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for res in results:
            if isinstance(res, Exception) or not res:
                continue
            for entry in res:
                w = entry.get("wallet", "")
                if not w:
                    continue
                wallet_raw_map.setdefault(w, []).append(entry)

        if not wallet_raw_map:
            return self._get_cached_or_stored_traders()

        profiles = []
        for wallet, raw_trades in wallet_raw_map.items():
            cached = self._cache.get(wallet)
            age = time.time() - self._cache_ts.get(wallet, 0)
            if cached and age < self._cache_ttl:
                profiles.append(cached)
                continue
            profile = self._build_wallet_profile(wallet, raw_trades, sol_price)
            if profile["total_pnl_usd"] <= 0 and profile["total_trades"] == 0:
                continue
            self._cache[wallet] = profile
            self._cache_ts[wallet] = time.time()
            profiles.append(profile)
            if self.db and hasattr(self.db, "upsert_inspector_trader"):
                try:
                    self.db.upsert_inspector_trader(profile)
                except Exception as e:
                    logger.debug(f"[Inspector] DB upsert error: {e}")

        profiles.sort(key=lambda x: x["smart_score"], reverse=True)
        return profiles

    def _get_cached_or_stored_traders(self) -> List[Dict]:
        if self._cache:
            cached = list(self._cache.values())
            cached.sort(key=lambda x: x["smart_score"], reverse=True)
            return cached
        if self.db and hasattr(self.db, "get_inspector_traders"):
            try:
                return self.db.get_inspector_traders()
            except Exception:
                pass
        return []

    def toggle_follow(self, wallet: str) -> Dict[str, Any]:
        profile = self._cache.get(wallet) or {}
        if not profile and self.db and hasattr(self.db, "get_inspector_trader"):
            profile = self.db.get_inspector_trader(wallet) or {}
        new_val = not bool(profile.get("is_followed", False))
        profile["is_followed"] = new_val
        profile["wallet"] = wallet
        self._cache[wallet] = profile
        if self.db and hasattr(self.db, "upsert_inspector_trader"):
            try:
                self.db.upsert_inspector_trader(profile)
            except Exception:
                pass
        return {"wallet": wallet, "is_followed": new_val}

    def toggle_copy_trade(self, wallet: str) -> Dict[str, Any]:
        profile = self._cache.get(wallet) or {}
        if not profile and self.db and hasattr(self.db, "get_inspector_trader"):
            profile = self.db.get_inspector_trader(wallet) or {}
        new_val = not bool(profile.get("is_copy_active", False))
        profile["is_copy_active"] = new_val
        profile["wallet"] = wallet
        self._cache[wallet] = profile
        if self.db and hasattr(self.db, "upsert_inspector_trader"):
            try:
                self.db.upsert_inspector_trader(profile)
            except Exception:
                pass
        return {"wallet": wallet, "is_copy_active": new_val}

    def get_wallet_detail(self, wallet: str) -> Optional[Dict[str, Any]]:
        profile = self._cache.get(wallet)
        if not profile and self.db and hasattr(self.db, "get_inspector_trader"):
            profile = self.db.get_inspector_trader(wallet)
        return profile
