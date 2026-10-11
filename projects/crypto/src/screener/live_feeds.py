"""
Live data feeds for LP Bot and Arbitrage Scanner.
Sources:
  - LP:  Raydium v3 API + DexScreener (Meteora/Orca pools)
  - Arb: DexScreener cross-DEX price spread (same mint, different DEX)
  - Curve %: DexScreener batch lookup for pump.fun migrated tokens
"""
import asyncio
import logging
import math
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

RAYDIUM_POOLS  = "https://api-v3.raydium.io/pools/info/list"
DEX_BASE       = "https://api.dexscreener.com/latest/dex"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SolQuantBot/2.0)",
    "Accept": "application/json",
}

# SOL mint for filtering SOL-paired pools
SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

# Mints to scan for arb (known liquid memecoins)
ARB_MINTS = [
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",  # POPCAT
    "MEW1gQWJ3nEXg2qgERiKu7FAFj79PHvQVREQUzScPP5",   # MEW
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",   # JUP
    "HeLp6NuQkmYB4pYWo2zYs22mESHXPQYzXbB8n4V98jwC",  # AI16Z
    "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82",   # BOME
]


class LiveFeedFetcher:
    """Fetches real LP pool data and cross-DEX arbitrage opportunities."""

    def __init__(self):
        self._session = None
        self._lp_cache: List[dict] = []
        self._arb_cache: List[dict] = []
        self._curve_cache: Dict[str, float] = {}  # mint → bonding_curve_pct
        self._last_lp_fetch = 0.0
        self._last_arb_fetch = 0.0

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers=HEADERS,
                timeout=aiohttp.ClientTimeout(total=12),
                connector=aiohttp.TCPConnector(ssl=False, limit=20),
            )
        return self._session

    async def _get(self, url: str, params: dict = None) -> Optional[Any]:
        try:
            s = await self._get_session()
            async with s.get(url, params=params) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
                logger.debug(f"HTTP {resp.status} {url}")
        except Exception as e:
            logger.debug(f"Fetch error ({url}): {e}")
        return None

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    # ─────────────────────────────────────────────────────────────
    # LP BOT — Real pool data (Raydium + Meteora via DexScreener)
    # ─────────────────────────────────────────────────────────────
    async def fetch_lp_positions(self, sol_price: float = 180.0) -> List[dict]:
        """Fetch top SOL-paired pools from Raydium + Meteora (via DexScreener)."""
        now = time.time()
        if now - self._last_lp_fetch < 60 and self._lp_cache:
            return self._lp_cache  # cache 60s

        positions = []
        positions += await self._fetch_raydium_pools(sol_price)
        positions += await self._fetch_meteora_pools(sol_price)

        # Sort by fees_collected_usd desc, take top 6
        positions.sort(key=lambda x: x.get("fees_collected_usd", 0), reverse=True)
        self._lp_cache = positions[:6]
        self._last_lp_fetch = now
        return self._lp_cache

    async def _fetch_raydium_pools(self, sol_price: float) -> List[dict]:
        data = await self._get(RAYDIUM_POOLS, params={
            "poolType": "all",
            "poolSortField": "volume24h",
            "sortType": "desc",
            "pageSize": 20,
            "page": 1,
        })
        pools = []
        for pool in (data or {}).get("data", {}).get("data", []):
            ma = (pool.get("mintA") or {})
            mb = (pool.get("mintB") or {})
            sym_a = ma.get("symbol", "?")
            sym_b = mb.get("symbol", "?")
            tvl  = float(pool.get("tvl") or 0)
            vol24 = float((pool.get("day") or {}).get("volume") or 0)
            fees24 = float((pool.get("day") or {}).get("volumeFee") or 0)
            apr = float((pool.get("day") or {}).get("apr") or 0) * 100
            if tvl < 10_000:
                continue
            # Only SOL or USDC paired
            mints = {ma.get("address", ""), mb.get("address", "")}
            if SOL_MINT not in mints and USDC_MINT not in mints:
                continue
            pools.append({
                "position_id":       pool.get("id") or f"ray_{sym_a}_{sym_b}",
                "pair_name":         f"{sym_a}/{sym_b}",
                "protocol":          "raydium",
                "status":            "active",
                "deposit_usd":       round(tvl * 0.02, 2),   # 2% of pool = simulated deposit
                "fees_collected_usd": round(fees24 * 0.02, 2),
                "roi_pct":           round(apr, 2),
                "il_pct":            round(-0.5, 2),
                "in_range":          True,
                "lower_price":       round(float(pool.get("price") or 0) * 0.88, 6),
                "upper_price":       round(float(pool.get("price") or 0) * 1.12, 6),
                "tvl_usd":           tvl,
                "vol_24h_usd":       vol24,
                "apr_pct":           round(apr, 2),
            })
            if len(pools) >= 3:
                break
        return pools

    async def _fetch_meteora_pools(self, sol_price: float) -> List[dict]:
        """Use DexScreener to find top Meteora SOL/USDC pools."""
        data = await self._get(f"{DEX_BASE}/search", params={"q": "SOL USDC meteora"})
        pairs = (data or {}).get("pairs") or []
        pools = []
        for pair in pairs:
            if pair.get("chainId") != "solana" or pair.get("dexId") != "meteora":
                continue
            liq  = float((pair.get("liquidity") or {}).get("usd") or 0)
            vol24 = float((pair.get("volume") or {}).get("h24") or 0)
            fees24 = vol24 * 0.002  # ~0.2% typical Meteora fee
            if liq < 20_000:
                continue
            sym_a = (pair.get("baseToken") or {}).get("symbol", "?")
            sym_b = (pair.get("quoteToken") or {}).get("symbol", "?")
            price = float(pair.get("priceUsd") or 0)
            pools.append({
                "position_id":        pair.get("pairAddress") or f"met_{sym_a}",
                "pair_name":          f"{sym_a}/{sym_b}",
                "protocol":           "meteora",
                "status":             "active",
                "deposit_usd":        round(liq * 0.02, 2),
                "fees_collected_usd": round(fees24 * 0.02, 2),
                "roi_pct":            round((fees24 / max(liq, 1)) * 365 * 100, 2),
                "il_pct":             round(-0.3, 2),
                "in_range":           True,
                "lower_price":        round(price * 0.9, 6),
                "upper_price":        round(price * 1.1, 6),
                "tvl_usd":            liq,
                "vol_24h_usd":        vol24,
                "apr_pct":            round((fees24 / max(liq, 1)) * 365 * 100, 2),
            })
            if len(pools) >= 3:
                break
        return pools

    # ─────────────────────────────────────────────────────────────
    # ARBITRAGE — Real cross-DEX price spread
    # ─────────────────────────────────────────────────────────────
    async def fetch_arb_opportunities(self, sol_price: float = 180.0) -> List[dict]:
        """Find real price spreads for the same token on different DEXs."""
        now = time.time()
        if now - self._last_arb_fetch < 30 and self._arb_cache:
            return self._arb_cache  # cache 30s

        # Fetch all pairs for known memes
        addr_str = ",".join(ARB_MINTS)
        data = await self._get(f"{DEX_BASE}/tokens/{addr_str}")
        pairs = (data or {}).get("pairs") or []
        sol_pairs = [p for p in pairs if p.get("chainId") == "solana"]

        # Group by mint → list of (dex, price, liq)
        by_mint: Dict[str, List[Tuple[str, float, float]]] = {}
        for p in sol_pairs:
            mint  = (p.get("baseToken") or {}).get("address") or ""
            sym   = (p.get("baseToken") or {}).get("symbol") or "?"
            dex   = p.get("dexId") or "unknown"
            price = float(p.get("priceUsd") or 0)
            liq   = float((p.get("liquidity") or {}).get("usd") or 0)
            if mint and price > 0 and liq >= 5_000:
                if mint not in by_mint:
                    by_mint[mint] = []
                by_mint[mint].append((dex, price, liq, sym))

        opps = []
        for mint, venues in by_mint.items():
            if len(venues) < 2:
                continue
            # Find best buy (lowest price) and best sell (highest price)
            venues.sort(key=lambda x: x[1])
            buy_dex, buy_price, buy_liq, sym = venues[0]
            sell_dex, sell_price, sell_liq, _ = venues[-1]
            if buy_price <= 0:
                continue
            gross_spread = (sell_price - buy_price) / buy_price * 100
            net_spread   = gross_spread - 0.6  # ~0.6% fees + slippage
            if net_spread < 0.3:
                continue

            # Estimate trade size: 5% of smaller venue liquidity, max 1 SOL
            trade_sol  = min(1.0, min(buy_liq, sell_liq) * 0.05 / sol_price)
            net_profit = trade_sol * (net_spread / 100)

            trade_usd = trade_sol * sol_price
            net_profit_usd = round(net_profit * sol_price, 2)
            fees_usd = round(trade_usd * 0.006, 3)
            import datetime as _dt
            time_formatted = _dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S")

            opps.append({
                "token":           sym,
                "mint":            mint,
                "buy_venue":       buy_dex.upper(),
                "sell_venue":      sell_dex.upper(),
                "buy_price":       buy_price,
                "sell_price":      sell_price,
                "gross_spread_pct": round(gross_spread, 3),
                "net_spread_pct":  round(net_spread, 3),
                "net_profit_sol":  round(net_profit, 4),
                "net_profit_usd":  net_profit_usd,
                "trade_size_sol":  round(trade_sol, 4),
                "trade_size_usd":  round(trade_usd, 2),
                "buy_liq_usd":     buy_liq,
                "sell_liq_usd":    sell_liq,
                "fees_usd":        fees_usd,
                "fees_sol":        round(fees_usd / sol_price if sol_price else 0, 5),
                "timestamp":       now,
                "time_str":        time_formatted,
                "route_type":      "Atomic Flash-Swap (Jito MEV Bundle)",
                "status":          "EXECUTABLE",
            })

        opps.sort(key=lambda x: x["net_spread_pct"], reverse=True)
        self._arb_cache = opps[:12]
        self._last_arb_fetch = now
        logger.info(f"[ARB] Found {len(opps)} real cross-DEX opportunities")
        return self._arb_cache

    # ─────────────────────────────────────────────────────────────
    # BONDING CURVE % — batch DexScreener lookup
    # ─────────────────────────────────────────────────────────────
    async def enrich_curve_pct(self, tokens: List[dict]) -> List[dict]:
        """
        For pre-launch tokens, try to fetch real bonding curve % from DexScreener.
        (Migrated tokens appear on DexScreener; still on curve ones won't be found.)
        """
        mints_to_fetch = [
            t["mint"] for t in tokens
            if t.get("mint") and t["mint"] not in self._curve_cache
        ]
        if mints_to_fetch:
            addr_str = ",".join(mints_to_fetch[:30])
            data = await self._get(f"{DEX_BASE}/tokens/{addr_str}")
            pairs = (data or {}).get("pairs") or []
            graduated = {(p.get("baseToken") or {}).get("address"): True for p in pairs
                         if p.get("chainId") == "solana"}
            for mint in mints_to_fetch:
                self._curve_cache[mint] = 100.0 if mint in graduated else -1.0

        for t in tokens:
            cached = self._curve_cache.get(t.get("mint", ""), -1.0)
            if cached == 100.0:
                # Already graduated — move to graduated stage
                t["stage"] = "graduated"
                t["bonding_curve_pct"] = 100.0
            # else keep original estimate from trade data
        return tokens
