"""
Real on-chain data fetcher for SolQuant Bot
- pump.fun new tokens: pumpportal.fun WebSocket (real-time stream)
- Graduated DEX: DexScreener REST (known memes + trending search)
- Safety: RugCheck REST (cached)
- SOL price: Jupiter REST
"""
import asyncio
import json
import logging
import math
import time
from collections import deque
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Endpoints ────────────────────────────────────────────────────────────────
PUMPPORTAL_WS  = "wss://pumpportal.fun/api/data"
DEX_BASE       = "https://api.dexscreener.com/latest/dex"
RUGCHECK_URL   = "https://api.rugcheck.xyz/v1/tokens"
JUPITER_URL    = "https://price.jup.ag/v6/price"

PUMPPORTAL_API_KEY = (
    "aruprpbdb5x7jw218xpn0ghgf18pymtjdgw68cj19dbkcgtb6d6mgj35d9a4gmhhc9m7gpbcen"
    "rpyxjmcx33jv319t0q8y3r94r6yu9gd93n8c31dtr5mhk99h1jpnvjan0qjt23cwyku6mr5arvu"
    "f9tmyphpe5950j39acdnun6y35ccr66nug89vn6vk7e8tq2jtq8t0kuf8"
)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

# Known meme token mints — always in graduated scan
KNOWN_MEME_MINTS = [
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",  # POPCAT
    "MEW1gQWJ3nEXg2qgERiKu7FAFj79PHvQVREQUzScPP5",   # MEW
    "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82",   # BOME
    "A8C3xuqscfmyLrte3VmTqrAq8kgMASius9AFNANwpump",  # FWOG
    "HeLp6NuQkmYB4pYWo2zYs22mESHXPQYzXbB8n4V98jwC",  # AI16Z
    "8wXtPeU6557ETkp9WHFY1n1EcU6NxDvbAggHGsMYiHsB",  # GRIFFAIN
    "8NXCJ1uMyqTu1hwGP4gsBhv3ncBQGEiAYW2w3k5Cpump",  # LAVAPAID (Hook Ikan & Walet Berpola)
]

DEX_SEARCH_TERMS = ["BONK", "WIF", "AI16Z", "PEPE"]


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket listener — runs as background asyncio task
# ─────────────────────────────────────────────────────────────────────────────
class PumpFunWSListener:
    """
    Connects to pumpportal.fun WebSocket, subscribes to new token events
    and trade events to estimate bonding curve progress. Buffers last 60 tokens.
    """

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._token_buf: deque = deque(maxlen=60)   # new token events
        self._trade_buf: Dict[str, List[dict]] = {}  # mint → recent trades
        self._running = False
        self._task: Optional[asyncio.Task] = None

    def start(self):
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._run(), name="pump_ws")

    def stop(self):
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()

    def get_pre_launch_tokens(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Return buffered new tokens enriched with trade data."""
        tokens = []
        for evt in reversed(self._token_buf):
            mint = evt.get("mint", "")
            trades = self._trade_buf.get(mint, [])
            sol_in = sum(t.get("solAmount", 0) for t in trades if t.get("txType") == "buy")
            sol_out = sum(t.get("solAmount", 0) for t in trades if t.get("txType") == "sell")
            # pumpfun graduation ~85 SOL total raised
            bonding = min(99.0, (sol_in / 85.0) * 100) if sol_in > 0 else 3.0
            buys = sum(1 for t in trades if t.get("txType") == "buy")
            sells = sum(1 for t in trades if t.get("txType") == "sell")
            age_min = (time.time() - evt.get("_ts", time.time())) / 60

            mc = sol_in * 180.0  # rough estimate using current SOL price
            liq_usd = sol_in * 180.0 * 0.12
            ofi_float = (buys - sells) / max(buys + sells, 1)  # float -1 to +1
            velocity = round(bonding / max(age_min, 0.1), 3)    # %/minute
            liq_mc_ratio = liq_usd / max(mc, 1)
            safe = bonding > 3 and buys > sells

            tokens.append({
                "symbol":               (evt.get("symbol") or "PUMP")[:12],
                "name":                 (evt.get("name") or "New Token")[:40],
                "mint":                 mint,
                "creator":              evt.get("traderPublicKey") or evt.get("creator", ""),
                "dex":                  "pumpfun",
                "stage":                "pre_launch",
                "bonding_curve_pct":    round(bonding, 2),
                "age_minutes":          round(max(age_min, 0.1), 1),
                "velocity":             velocity,               # %/min (NEW)
                "price_usd":            float(evt.get("initialBuy", 0)) * 180 / 1e9,
                "liquidity_usd":        liq_usd,
                "market_cap_usd":       mc,
                "liq_mc_ratio":         round(liq_mc_ratio, 4), # (NEW)
                "volume_24h_usd":       (sol_in + sol_out) * 180,
                "txns_5m":              {"buys": buys, "sells": sells},
                "order_flow_imbalance": round(ofi_float, 4),   # float, not string
                # Safety fields: conservative defaults, updated by rugcheck/RPC when available
                "top10_holder_pct":     None,                  # None = unknown (not hardcoded)
                "mint_renounced":       None,                  # None = not yet checked
                "freeze_renounced":     None,                  # None = not yet checked
                "lp_burned_pct":        0.0,
                "rugcheck_score":       None,                  # None = not yet checked
                "is_safe":              safe,
                "narrative":            f"LIVE — pump.fun stream, {bonding:.0f}% bonding",
                "image_uri":            evt.get("image", ""),
                "combined_score":       self._score(bonding, age_min, buys, sells),
            })
            if len(tokens) >= limit:
                break

        tokens.sort(key=lambda x: x["combined_score"], reverse=True)
        return tokens

    def _score(self, curve: float, age: float, buys: int, sells: int) -> float:
        s = 40.0
        if 10 <= curve <= 80: s += 25
        elif curve < 10:      s += curve * 2.5
        if 5 <= age <= 90:    s += 15
        elif age < 5:         s += age * 3
        total = buys + sells
        if total > 0:         s += (buys / total) * 15
        return round(min(99, max(30, s)), 1)

    async def _run(self):
        import aiohttp
        ws_url = f"{PUMPPORTAL_WS}?api-key={self.api_key}"
        reconnect_delay = 5
        while self._running:
            try:
                logger.info("PumpFun WS: connecting…")
                async with aiohttp.ClientSession() as sess:
                    async with sess.ws_connect(ws_url, heartbeat=30, timeout=aiohttp.ClientTimeout(total=None)) as ws:
                        # Subscribe to new token creations (free)
                        await ws.send_json({"method": "subscribeNewToken"})
                        # Subscribe to migration events (graduation)
                        await ws.send_json({"method": "subscribeMigration"})
                        logger.info("PumpFun WS: subscribed to newToken + migration")
                        reconnect_delay = 5  # reset on success

                        async for msg in ws:
                            if not self._running:
                                break
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                try:
                                    data = json.loads(msg.data)
                                    self._handle_event(data)
                                except Exception:
                                    pass
                            elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                                break
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"PumpFun WS error: {e} — reconnect in {reconnect_delay}s")

            if self._running:
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, 60)

    def _handle_event(self, data: dict):
        tx = data.get("txType", "")
        mint = data.get("mint", "")
        if not mint:
            return

        if tx == "create":
            data["_ts"] = time.time()
            self._token_buf.append(data)
            self._trade_buf[mint] = []
            logger.debug(f"PumpFun new token: {data.get('symbol')} ({mint[:8]}…)")

        elif tx in ("buy", "sell"):
            if mint not in self._trade_buf:
                # Trade for a token we haven't seen created — add placeholder
                self._trade_buf[mint] = []
            buf = self._trade_buf[mint]
            buf.append(data)
            if len(buf) > 200:
                buf.pop(0)

        elif tx == "migrate":
            logger.info(f"PumpFun graduation: {data.get('symbol')} → Raydium")


# ─────────────────────────────────────────────────────────────────────────────
# Main fetcher
# ─────────────────────────────────────────────────────────────────────────────
class RealDataFetcher:
    """
    High-level data fetcher:
      - pre_launch  → PumpFunWSListener (live WebSocket stream)
      - graduated   → DexScreener REST (known memes + trending)
    """

    def __init__(self):
        self._session = None
        self._rug_cache: Dict[str, dict] = {}
        self.ws_listener = PumpFunWSListener(PUMPPORTAL_API_KEY)

    def start_ws(self):
        """Start background WebSocket listener. Call once after event loop starts."""
        self.ws_listener.start()

    async def close(self):
        self.ws_listener.stop()
        if self._session and not self._session.closed:
            await self._session.close()

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=12)
            self._session = aiohttp.ClientSession(
                headers=HTTP_HEADERS,
                timeout=timeout,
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

    # ── Pre-launch ────────────────────────────────────────────────────────────
    async def fetch_pre_launch(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self.ws_listener.get_pre_launch_tokens(limit)

    # ── Graduated ─────────────────────────────────────────────────────────────
    async def fetch_graduated(self, limit: int = 20) -> List[Dict[str, Any]]:
        known_pairs = await self._fetch_by_addresses(KNOWN_MEME_MINTS)
        search_pairs: List[dict] = []
        for term in DEX_SEARCH_TERMS[:2]:
            data = await self._get(f"{DEX_BASE}/search", params={"q": term})
            search_pairs += [p for p in ((data or {}).get("pairs") or [])
                             if (p.get("chainId") or "") == "solana"]

        seen_pa: set = set()
        seen_mint: set = set()
        tokens: List[Dict[str, Any]] = []
        for pair in known_pairs + search_pairs:
            pa   = pair.get("pairAddress") or ""
            mint = (pair.get("baseToken") or {}).get("address") or ""
            if pa in seen_pa or mint in seen_mint:
                continue
            seen_pa.add(pa); seen_mint.add(mint)
            t = self._pair_to_token(pair)
            if t and (t["liquidity_usd"] >= 5_000 or mint in KNOWN_MEME_MINTS):
                tokens.append(t)
            if len(tokens) >= limit:
                break

        tokens.sort(key=lambda x: x["combined_score"], reverse=True)
        return tokens[:limit]

    async def _fetch_by_addresses(self, mints: List[str]) -> List[dict]:
        # DexScreener caps each /tokens/{addr_str} at 30 pairs total across all queried tokens.
        # Tokens with many liquidity pools (like BONK/WIF) can exhaust the 30-pair cap.
        # Chunking by 2 ensures every token mint is returned even when tokens have many pairs.
        chunks = [mints[i:i+2] for i in range(0, len(mints), 2)]
        tasks = [self._get(f"{DEX_BASE}/tokens/{','.join(c)}") for c in chunks]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        pairs = []
        for res in results:
            if isinstance(res, dict):
                pairs.extend(res.get("pairs") or [])

        best: Dict[str, dict] = {}
        for p in pairs:
            if (p.get("chainId") or "") != "solana":
                continue
            mint = (p.get("baseToken") or {}).get("address") or ""
            liq  = float((p.get("liquidity") or {}).get("usd") or 0)
            if mint not in best or liq > float((best[mint].get("liquidity") or {}).get("usd") or 0):
                best[mint] = p
        return list(best.values())

    def _pair_to_token(self, pair: dict) -> Optional[Dict[str, Any]]:
        base  = pair.get("baseToken") or {}
        mint  = base.get("address") or ""
        if not mint:
            return None
        liq   = float((pair.get("liquidity") or {}).get("usd") or 0)
        vol24 = float((pair.get("volume") or {}).get("h24") or 0)
        mc    = float(pair.get("marketCap") or pair.get("fdv") or 0)
        p24   = float((pair.get("priceChange") or {}).get("h24") or 0)
        txns  = (pair.get("txns") or {}).get("h1") or {}
        buys  = int(txns.get("buys") or 0)
        sells = int(txns.get("sells") or 0)
        total = buys + sells
        ofi   = (buys - sells) / max(total, 1)   # float -1 to +1
        liq_mc_ratio = liq / max(mc, 1)
        score = self._grad_score(liq, vol24, buys, sells, p24)

        return {
            "symbol":               (base.get("symbol") or "UNKNOWN")[:12],
            "name":                 (base.get("name") or "Unknown")[:40],
            "mint":                 mint,
            "creator":              "",                         # not available from DexScreener
            "dex":                  pair.get("dexId") or "raydium",
            "stage":                "graduated",
            "bonding_curve_pct":    100.0,
            "age_minutes":          1440.0,
            "velocity":             0.0,                        # N/A for graduated
            "price_usd":            float(pair.get("priceUsd") or 0),
            "liquidity_usd":        liq,
            "market_cap_usd":       mc,
            "liq_mc_ratio":         round(liq_mc_ratio, 4),
            "volume_24h_usd":       vol24,
            "txns_5m":              {"buys": buys, "sells": sells},
            "order_flow_imbalance": round(ofi, 4),              # float, not string
            "top10_holder_pct":     None,                       # not from DexScreener
            "mint_renounced":       True,                       # graduated = effectively renounced
            "freeze_renounced":     True,
            "lp_burned_pct":        100.0,
            "rugcheck_score":       None,
            "price_change_24h":     p24,
            "is_safe":              liq >= 10_000,
            "narrative":            f"{pair.get('dexId','DEX').upper()} | ${liq/1000:.0f}K liq | {p24:+.1f}% 24h",
            "combined_score":       round(score, 1),
        }

    # ── RugCheck ──────────────────────────────────────────────────────────────
    async def fetch_rugcheck(self, mint: str) -> dict:
        if mint in self._rug_cache:
            return self._rug_cache[mint]
        data = await self._get(f"{RUGCHECK_URL}/{mint}/report/summary")
        if data:
            result = {"score": int(data.get("score") or 500),
                      "risks": [r.get("name", "") for r in (data.get("risks") or [])]}
            self._rug_cache[mint] = result
            return result
        return {"score": 300, "risks": []}

    # ── Jupiter SOL price ─────────────────────────────────────────────────────
    async def fetch_sol_price(self) -> float:
        SOL = "So11111111111111111111111111111111111111112"
        data = await self._get(JUPITER_URL, params={"ids": SOL})
        try:
            return float(data["data"][SOL]["price"])
        except Exception:
            return 180.0

    # ── Scoring ───────────────────────────────────────────────────────────────
    def _grad_score(self, liq: float, vol24: float, buys: int, sells: int, p24: float) -> float:
        s = 50.0
        s += min(20, math.log10(max(liq, 1)) * 3)
        if liq > 0:
            s += min(15, (vol24 / liq) * 5)
        total = buys + sells
        if total > 0:
            s += (buys / total) * 10
        s += min(5, max(-5, p24 / 10))
        return min(99, max(30, s))
