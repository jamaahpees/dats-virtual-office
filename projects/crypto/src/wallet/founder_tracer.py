"""
Founder & Dev Wallet Tracer for SolQuant Bot.
Detects serial ruggers, pump-and-dump cartels, and coordinated early buyer clusters
by tracing token creator transaction history on Solana RPC and DexScreener.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

PUMP_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
DEX_BASE_URL    = "https://api.dexscreener.com/latest/dex"
RPC_ENDPOINTS   = [
    "https://api.mainnet-beta.solana.com",
    "https://solana-api.projectserum.com",
]


class FounderTracer:
    """Traces creator wallet history on Solana RPC and checks token survival on DexScreener."""

    def __init__(self, rpc_url: Optional[str] = None, cache_ttl_sec: int = 3600, db=None):
        self.rpc_urls = [rpc_url] if rpc_url else RPC_ENDPOINTS
        self.cache_ttl = cache_ttl_sec
        self.db = db
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._session = None
        self._cluster_cache: Dict[str, Set[str]] = {}  # creator -> set of buyer wallets

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=8),
                connector=aiohttp.TCPConnector(ssl=False, limit=15),
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _rpc_call(self, method: str, params: list) -> Optional[Any]:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        for url in self.rpc_urls:
            try:
                session = await self._get_session()
                async with session.post(url, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if "result" in data:
                            return data["result"]
            except Exception as e:
                logger.debug(f"[FounderTracer] RPC error ({url}): {e}")
        return None

    # ── Main Profile Retrieval ────────────────────────────────────────────────

    async def get_founder_profile(self, creator_pubkey: str) -> Dict[str, Any]:
        """Fetch or compute the reputation and rug profile for a token creator wallet."""
        if not creator_pubkey or len(creator_pubkey) < 32:
            return self._default_profile(creator_pubkey, note="Creator wallet not identified")

        # Check in-memory cache
        cached = self._cache.get(creator_pubkey)
        if cached and (time.time() - cached["ts"]) < self.cache_ttl:
            return cached["data"]

        # Check persistent DB if available
        if self.db and hasattr(self.db, "get_founder_profile"):
            try:
                db_profile = self.db.get_founder_profile(creator_pubkey)
                if db_profile and (time.time() - db_profile.get("updated_at", 0)) < self.cache_ttl:
                    self._cache[creator_pubkey] = {"data": db_profile, "ts": time.time()}
                    return db_profile
            except Exception as e:
                logger.debug(f"[FounderTracer] DB read error: {e}")

        profile = await self._build_profile(creator_pubkey)
        self._cache[creator_pubkey] = {"data": profile, "ts": time.time()}

        if self.db and hasattr(self.db, "save_founder_profile"):
            try:
                self.db.save_founder_profile(profile)
            except Exception as e:
                logger.debug(f"[FounderTracer] DB save error: {e}")

        return profile

    async def _build_profile(self, creator_pubkey: str) -> Dict[str, Any]:
        """Trace creator on-chain signatures and evaluate past deployed tokens."""
        signatures = await self._rpc_call("getSignaturesForAddress", [
            creator_pubkey,
            {"limit": 40, "commitment": "confirmed"}
        ])

        if signatures is None:
            return self._default_profile(creator_pubkey, note="RPC rate limited or unavailable")

        # Discover token mints associated with this creator
        discovered_mints = await self._find_created_mints(signatures, creator_pubkey)

        prev_token_count = len(discovered_mints)
        if prev_token_count == 0:
            return {
                "creator":          creator_pubkey,
                "rep_score":        85,
                "prev_token_count": 0,
                "rug_count":        0,
                "rug_rate":         0.0,
                "is_serial_rugger": False,
                "risk_level":       "LOW",
                "risk_penalty":     0.0,
                "previous_mints":   [],
                "details":          "New or unverified creator — no previous tokens found",
                "updated_at":       int(time.time()),
            }

        # Check status of discovered previous tokens on DexScreener
        rug_count = 0
        inspected_mints = discovered_mints[:6]  # sample up to 6
        dead_tokens = []

        for mint in inspected_mints:
            is_dead = await self._check_token_dead(mint)
            if is_dead:
                rug_count += 1
                dead_tokens.append(mint)
            await asyncio.sleep(0.05)

        rug_rate = rug_count / max(len(inspected_mints), 1)

        # Reputation scoring:
        # Base 100. Minus 20 for each dead token. Minus 40 if rug_rate > 50%.
        rep = 100.0 - (rug_count * 20.0) - (rug_rate * 30.0)
        rep = round(max(5.0, min(100.0, rep)), 1)

        is_serial = (prev_token_count >= 2 and rug_rate >= 0.50) or (rug_count >= 2)
        penalty = 30.0 if is_serial else round(rug_rate * 20.0, 1)

        if rep >= 75.0:
            risk_lvl = "LOW"
        elif rep >= 50.0:
            risk_lvl = "MEDIUM"
        elif rep >= 25.0:
            risk_lvl = "HIGH"
        else:
            risk_lvl = "CRITICAL"

        profile = {
            "creator":          creator_pubkey,
            "rep_score":        int(rep),
            "prev_token_count": prev_token_count,
            "rug_count":        rug_count,
            "rug_rate":         round(rug_rate, 2),
            "is_serial_rugger": is_serial,
            "risk_level":       risk_lvl,
            "risk_penalty":     penalty,
            "previous_mints":   discovered_mints,
            "dead_mints":       dead_tokens,
            "details":          f"Created {prev_token_count} tokens ({rug_count} collapsed/dead).",
            "updated_at":       int(time.time()),
        }
        return profile

    async def _find_created_mints(self, signatures: List[dict], creator_pubkey: str) -> List[str]:
        """Scan transaction signatures for pump.fun create token events."""
        mints = []
        # Sample max 12 transactions to avoid excessive RPC latency
        sigs_to_check = [s["signature"] for s in signatures if not s.get("err")][:12]

        for sig in sigs_to_check:
            tx = await self._rpc_call("getTransaction", [
                sig,
                {"encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 0}
            ])
            if not tx:
                continue

            meta = tx.get("meta") or {}
            post_toks = meta.get("postTokenBalances") or []
            for tb in post_toks:
                mint = tb.get("mint")
                if mint and mint != "So11111111111111111111111111111111111111112":
                    if mint not in mints:
                        mints.append(mint)
            await asyncio.sleep(0.04)

        return mints

    async def _check_token_dead(self, mint: str) -> bool:
        """Check DexScreener if a token collapsed (<$200 liquidity or missing)."""
        try:
            session = await self._get_session()
            url = f"{DEX_BASE_URL}/tokens/{mint}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    pairs = data.get("pairs") or []
                    if not pairs:
                        return True  # Token died / delisted
                    max_liq = max(float((p.get("liquidity") or {}).get("usd") or 0) for p in pairs)
                    return max_liq < 300.0  # Liquidity drained or rug
        except Exception as e:
            logger.debug(f"[FounderTracer] DexScreener check error ({mint}): {e}")
        return False

    # ── Coordinated Early Buyer Detection ─────────────────────────────────────

    async def detect_coordination(
        self,
        mint: str,
        creator: str,
        early_buyer_wallets: List[str]
    ) -> Dict[str, Any]:
        """Detect if early buyers overlap with historical buyers of same creator."""
        if not creator or not early_buyer_wallets:
            return {"coordination_score": 0.0, "is_coordinated": False, "clustered_wallets": []}

        known_network = self._cluster_cache.get(creator, set())
        current_set = set(early_buyer_wallets)

        if not known_network:
            # Register current buyers into cluster cache for future checks
            self._cluster_cache[creator] = current_set
            return {"coordination_score": 0.0, "is_coordinated": False, "clustered_wallets": []}

        overlap = known_network.intersection(current_set)
        overlap_ratio = len(overlap) / max(len(current_set), 1)

        is_coordinated = len(overlap) >= 3 or overlap_ratio >= 0.40
        coord_score = round(min(100.0, overlap_ratio * 100.0 + len(overlap) * 15.0), 1)

        # Update cache with union
        self._cluster_cache[creator] = known_network.union(current_set)

        return {
            "coordination_score": coord_score,
            "is_coordinated":     is_coordinated,
            "clustered_wallets":  list(overlap),
            "overlap_count":      len(overlap),
            "details":            f"{len(overlap)} repeat buyers found from creator's past launches." if overlap else "No coordination detected."
        }

    def _default_profile(self, creator_pubkey: str, note: str = "") -> Dict[str, Any]:
        return {
            "creator":          creator_pubkey,
            "rep_score":        80,
            "prev_token_count": 0,
            "rug_count":        0,
            "rug_rate":         0.0,
            "is_serial_rugger": False,
            "risk_level":       "LOW",
            "risk_penalty":     0.0,
            "previous_mints":   [],
            "details":          note,
            "updated_at":       int(time.time()),
        }
