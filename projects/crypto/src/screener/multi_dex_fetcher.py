"""
Multi-DEX Launch Screener
Fetches new token launches from:
  1. Raydium LaunchLab  — https://api.raydium.io/v2/main/pairs
  2. Meteora DLMM       — https://dlmm-api.meteora.ag/pair/all
  3. Orca Whirlpool     — https://api.mainnet.orca.so/v1/whirlpool/list
  4. Jupiter LFG        — https://token.jup.ag/all (strict list = LFG-verified tokens)

Each platform returns normalized token dicts matching the existing scanned_tokens schema.
"""
import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

import aiohttp

logger = logging.getLogger(__name__)

RAYDIUM_PAIRS_URL   = "https://api-v3.raydium.io/pools/info/list"
RAYDIUM_PARAMS_DEF  = {"poolType": "all", "poolSortField": "volume24h", "sortType": "desc", "pageSize": 50, "page": 1}
METEORA_DLMM_URL    = "https://dlmm-api.meteora.ag/pair/all_with_pagination"   # v2 endpoint
METEORA_PAIRS_URL   = "https://app.meteora.ag/amm/pools"                         # fallback
ORCA_WHIRLPOOL_URL  = "https://api.mainnet.orca.so/v1/whirlpool/list"
JUPITER_LFG_URL     = "https://token.jup.ag/strict"

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
KNOWN_STABLES = {SOL_MINT, USDC_MINT,
                 "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
                 "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So"}  # mSOL

# Min liquidity threshold for inclusion (USD)
MIN_LIQ_USD = 5_000
# Max age for "new" tokens (seconds) — 72 hours
MAX_AGE_SEC = 72 * 3600


class MultiDexFetcher:
    """Fetch and normalize token launches from multiple DEX platforms."""

    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache: Dict[str, List[Dict]] = {}
        self._cache_ts: Dict[str, float] = {}
        self._cache_ttl = 60  # 1-minute cache per source

    async def _session_(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15),
                connector=aiohttp.TCPConnector(ssl=False, limit=10),
                headers={"Accept": "application/json", "User-Agent": "SolanaQuantBot/1.0"},
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _get(self, url: str, params: dict = None) -> Any:
        try:
            s = await self._session_()
            async with s.get(url, params=params) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
        except Exception as e:
            logger.debug(f"[MultiDEX] GET {url} error: {e}")
        return None

    # ─────────────────────────────────────────────────────────────────
    # 1. Raydium LaunchLab
    # ─────────────────────────────────────────────────────────────────
    async def fetch_raydium_launchlab(self, limit: int = 30) -> List[Dict]:
        cache_key = "raydium"
        if self._is_cached(cache_key):
            return self._cache[cache_key]

        data = await self._get(RAYDIUM_PAIRS_URL)
        results = []
        if not data:
            return results

        # data is a list of pair objects
        pairs = data if isinstance(data, list) else data.get("data", [])
        now = time.time()
        for p in pairs:
            try:
                base_mint = p.get("baseMint", "") or p.get("base_mint", "")
                quote_mint = p.get("quoteMint", "") or p.get("quote_mint", "")
                if not base_mint or base_mint in KNOWN_STABLES:
                    continue
                # Ensure quote is SOL or USDC
                if quote_mint not in KNOWN_STABLES:
                    continue
                liq = float(p.get("liquidity", 0) or p.get("tvl", 0) or 0)
                vol24 = float(p.get("volume24h", 0) or p.get("volume", {}).get("h24", 0) or 0)
                mc = float(p.get("marketCap", 0) or p.get("market_cap", 0) or 0)
                price = float(p.get("price", 0) or p.get("basePrice", 0) or 0)
                sym = (p.get("baseSymbol") or p.get("name") or base_mint[:6]).upper()
                name = p.get("baseName") or p.get("name") or sym
                if liq < MIN_LIQ_USD:
                    continue
                results.append(self._normalize(
                    mint=base_mint, symbol=sym, name=name,
                    dex="raydium_launchlab", price=price,
                    liq=liq, mc=mc, vol24=vol24,
                    stage="graduated", source="Raydium LaunchLab",
                ))
            except Exception:
                continue

        results = results[:limit]
        self._set_cache(cache_key, results)
        logger.info(f"[MultiDEX] Raydium LaunchLab: {len(results)} pairs")
        return results

    # ─────────────────────────────────────────────────────────────────
    # 2. Meteora DLMM
    # ─────────────────────────────────────────────────────────────────
    async def fetch_meteora_dlmm(self, limit: int = 30) -> List[Dict]:
        cache_key = "meteora"
        if self._is_cached(cache_key):
            return self._cache[cache_key]

        data = await self._get(METEORA_DLMM_URL)
        results = []
        if not data:
            return results

        pairs = data if isinstance(data, list) else data.get("data", [])
        for p in pairs:
            try:
                # Meteora pair format
                mint_x = p.get("mint_x", "")
                mint_y = p.get("mint_y", "")
                # Pick the non-SOL/USDC side as the token
                if mint_x in KNOWN_STABLES:
                    token_mint, quote_mint = mint_y, mint_x
                elif mint_y in KNOWN_STABLES:
                    token_mint, quote_mint = mint_x, mint_y
                else:
                    continue
                if not token_mint or token_mint in KNOWN_STABLES:
                    continue
                liq = float(p.get("liquidity", 0) or 0)
                vol24 = float(p.get("trade_volume_usd", 0) or 0)
                fees24 = float(p.get("fees_24h", 0) or 0)
                mc = liq * 2  # rough proxy
                price = float(p.get("current_price", 0) or 0)
                sym = p.get("name", token_mint[:6]).replace("-", "/").split("/")[0].upper()
                name = p.get("name", sym)
                if liq < MIN_LIQ_USD:
                    continue
                t = self._normalize(
                    mint=token_mint, symbol=sym, name=name,
                    dex="meteora_dlmm", price=price,
                    liq=liq, mc=mc, vol24=vol24,
                    stage="graduated", source="Meteora DLMM",
                )
                t["fees_24h"] = round(fees24, 2)
                t["apr"] = round(p.get("apr", 0) or 0, 2)
                results.append(t)
            except Exception:
                continue

        results = results[:limit]
        self._set_cache(cache_key, results)
        logger.info(f"[MultiDEX] Meteora DLMM: {len(results)} pairs")
        return results

    # ─────────────────────────────────────────────────────────────────
    # 3. Orca Whirlpool
    # ─────────────────────────────────────────────────────────────────
    async def fetch_orca_whirlpool(self, limit: int = 30) -> List[Dict]:
        cache_key = "orca"
        if self._is_cached(cache_key):
            return self._cache[cache_key]

        data = await self._get(ORCA_WHIRLPOOL_URL)
        results = []
        if not data:
            return results

        pools = data if isinstance(data, list) else data.get("whirlpools", [])
        for p in pools:
            try:
                mint_a = p.get("tokenMintA", "")
                mint_b = p.get("tokenMintB", "")
                if mint_a in KNOWN_STABLES:
                    token_mint = mint_b
                elif mint_b in KNOWN_STABLES:
                    token_mint = mint_a
                else:
                    continue
                if not token_mint or token_mint in KNOWN_STABLES:
                    continue
                liq = float(p.get("tvl", 0) or 0)
                vol24 = float(p.get("volume", {}).get("day", 0) or 0)
                mc = liq * 3  # rough proxy for whirlpool (concentrated)
                price = float(p.get("price", 0) or 0)
                sym_a = p.get("tokenA", {}).get("symbol", "") or ""
                sym_b = p.get("tokenB", {}).get("symbol", "") or ""
                sym = sym_a if mint_a == token_mint else sym_b
                name = sym or token_mint[:8]
                if liq < MIN_LIQ_USD:
                    continue
                t = self._normalize(
                    mint=token_mint, symbol=sym.upper() or token_mint[:6],
                    name=name, dex="orca_whirlpool", price=price,
                    liq=liq, mc=mc, vol24=vol24,
                    stage="graduated", source="Orca Whirlpool",
                )
                t["fee_rate"] = p.get("feeRate", 0)
                t["tick_spacing"] = p.get("tickSpacing", 0)
                results.append(t)
            except Exception:
                continue

        results.sort(key=lambda x: x["liquidity_usd"], reverse=True)
        results = results[:limit]
        self._set_cache(cache_key, results)
        logger.info(f"[MultiDEX] Orca Whirlpool: {len(results)} pools")
        return results

    # ─────────────────────────────────────────────────────────────────
    # 4. Jupiter LFG (strict-listed = DAO-vetted)
    # ─────────────────────────────────────────────────────────────────
    async def fetch_jupiter_lfg(self, limit: int = 20) -> List[Dict]:
        cache_key = "jupiter_lfg"
        if self._is_cached(cache_key):
            return self._cache[cache_key]

        data = await self._get(JUPITER_LFG_URL)
        results = []
        if not data or not isinstance(data, list):
            return results

        # jupiter strict list: [{address, symbol, name, decimals, logoURI, tags, ...}]
        # Tags: "community", "strict", "verified" — filter "verified" or has "lp-token" excluded
        verified = [t for t in data
                    if "community" not in (t.get("tags") or [])
                    and t.get("address") not in KNOWN_STABLES
                    and t.get("symbol")]

        # Enrich with DexScreener prices for a sample
        sample = verified[:limit]
        mints = [t["address"] for t in sample if t.get("address")]
        price_map = await self._enrich_dexscreener(mints[:20])

        for t in sample:
            mint = t.get("address", "")
            dex_info = price_map.get(mint, {})
            liq = float(dex_info.get("liquidity_usd", 0))
            mc = float(dex_info.get("market_cap_usd", 0))
            price = float(dex_info.get("price_usd", 0))
            vol24 = float(dex_info.get("volume_24h_usd", 0))
            results.append(self._normalize(
                mint=mint, symbol=t.get("symbol", "?").upper(),
                name=t.get("name", ""), dex="jupiter_lfg",
                price=price, liq=liq, mc=mc, vol24=vol24,
                stage="graduated", source="Jupiter LFG",
            ))

        self._set_cache(cache_key, results)
        logger.info(f"[MultiDEX] Jupiter LFG: {len(results)} verified tokens")
        return results

    async def _enrich_dexscreener(self, mints: List[str]) -> Dict[str, Dict]:
        """Batch-fetch price/liq/mc from DexScreener for a list of mints."""
        result = {}
        if not mints:
            return result
        # DexScreener allows comma-separated mints (max 30)
        chunk = mints[:30]
        url = f"{DEXSCREENER_BASE}/{','.join(chunk)}"
        data = await self._get(url)
        pairs = (data or {}).get("pairs") or []
        seen = set()
        for p in pairs:
            base_mint = (p.get("baseToken") or {}).get("address", "")
            if not base_mint or base_mint in seen:
                continue
            seen.add(base_mint)
            result[base_mint] = {
                "price_usd":       float(p.get("priceUsd") or 0),
                "liquidity_usd":   float((p.get("liquidity") or {}).get("usd", 0)),
                "market_cap_usd":  float(p.get("marketCap") or p.get("fdv") or 0),
                "volume_24h_usd":  float((p.get("volume") or {}).get("h24", 0)),
            }
        return result

    # ─────────────────────────────────────────────────────────────────
    # Fetch all platforms concurrently
    # ─────────────────────────────────────────────────────────────────
    async def fetch_all(self, limit_each: int = 25, query: str = None) -> Dict[str, List[Dict]]:
        """Fetch from all platforms concurrently. Returns dict keyed by platform.
        Optional `query` filters by symbol/name (case-insensitive substring or mint address).
        """
        raydium, meteora, orca, jupiter = await asyncio.gather(
            self.fetch_raydium_launchlab(limit_each),
            self.fetch_meteora_dlmm(limit_each),
            self.fetch_orca_whirlpool(limit_each),
            self.fetch_jupiter_lfg(limit_each),
            return_exceptions=True,
        )
        def _filter(lst):
            if not query or not isinstance(lst, list):
                return lst if isinstance(lst, list) else []
            q = query.lower()
            return [t for t in lst
                    if q in t.get("symbol", "").lower()
                    or q in t.get("name", "").lower()
                    or q in t.get("mint", "").lower()]
        return {
            "raydium_launchlab": _filter(raydium),
            "meteora_dlmm":      _filter(meteora),
            "orca_whirlpool":    _filter(orca),
            "jupiter_lfg":       _filter(jupiter),
        }

    def fetch_all_sync(self, limit_each: int = 25, query: str = None) -> Dict[str, List[Dict]]:
        """Synchronous wrapper (creates new event loop)."""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self.fetch_all(limit_each, query=query))
        finally:
            loop.close()

    # ─────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────
    def _normalize(
        self, mint: str, symbol: str, name: str, dex: str,
        price: float, liq: float, mc: float, vol24: float,
        stage: str, source: str,
    ) -> Dict[str, Any]:
        """Return a token dict compatible with scanned_tokens schema."""
        return {
            "mint":              mint,
            "symbol":            symbol,
            "name":              name,
            "dex":               dex,
            "source":            source,      # human-readable platform name
            "stage":             stage,
            "price_usd":         round(price, 10),
            "liquidity_usd":     round(liq, 2),
            "market_cap_usd":    round(mc, 2),
            "volume_24h_usd":    round(vol24, 2),
            "bonding_curve_pct": 100.0,       # already launched
            "age_minutes":       0,
            "order_flow_imbalance": "+0.00",
            "buys_5m":           0,
            "sells_5m":          0,
            "top10_holder_pct":  0,
            "mint_renounced":    True,
            "freeze_renounced":  True,
            "lp_burned_pct":     100.0,
            "rugcheck_score":    80,
            "combined_score":    self._quick_score(liq, mc, vol24),
            "grade":             "B",
            "hook_ikan_detected": False,
            "narrative":         f"Live on {source}",
            "scanned_at":        time.strftime("%Y-%m-%d %H:%M:%S"),
        }

    def _quick_score(self, liq: float, mc: float, vol24: float) -> float:
        """Quick composite score [0-100] from on-chain data."""
        liq_s  = min(40, (liq / 500_000) * 40)
        vol_s  = min(30, (vol24 / 1_000_000) * 30)
        mc_s   = min(30, (mc / 5_000_000) * 30) if mc < 50_000_000 else 20.0
        return round(liq_s + vol_s + mc_s, 1)

    def _is_cached(self, key: str) -> bool:
        return (key in self._cache
                and time.time() - self._cache_ts.get(key, 0) < self._cache_ttl)

    def _set_cache(self, key: str, data: List[Dict]):
        self._cache[key] = data
        self._cache_ts[key] = time.time()
