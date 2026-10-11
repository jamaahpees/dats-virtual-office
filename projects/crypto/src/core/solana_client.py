import asyncio
import logging
from typing import Optional, Dict, Any, List
import aiohttp
from solana.rpc.async_api import AsyncClient
from solders.pubkey import Pubkey
from solders.transaction import VersionedTransaction
from solders.system_program import ID as SYS_PROGRAM_ID

logger = logging.getLogger(__name__)

class SolanaRPCManager:
    """Solana Async RPC manager with automatic failover and priority fee calculation"""
    def __init__(self, rpc_url: str, commitment: str = "confirmed"):
        self.rpc_url = rpc_url
        self.commitment = commitment
        self.client = AsyncClient(rpc_url)
        self._session: Optional[aiohttp.ClientSession] = None

    async def get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def get_sol_balance(self, pubkey: Pubkey) -> float:
        """Return balance in SOL"""
        try:
            resp = await self.client.get_balance(pubkey)
            if resp and resp.value is not None:
                return resp.value / 1e9
        except Exception as e:
            logger.warning(f"Error getting SOL balance for {pubkey}: {e}")
        return 0.0

    async def get_recent_priority_fees(self, account_keys: Optional[List[str]] = None) -> int:
        """Fetch recent prioritization fees to dynamically adjust compute budget"""
        try:
            session = await self.get_session()
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getRecentPrioritizationFees",
                "params": [account_keys or []]
            }
            async with session.post(self.rpc_url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as res:
                data = await res.json()
                fees = data.get("result", [])
                if fees:
                    recent = [f.get("prioritizationFee", 0) for f in fees[-20:]]
                    # 75th percentile for fast execution
                    recent.sort()
                    p75 = recent[int(len(recent) * 0.75)]
                    return max(50000, p75)
        except Exception as e:
            logger.debug(f"Could not fetch recent priority fees: {e}")
        return 100000 # default fallback 100k micro-lamports

    async def get_token_balance(self, owner: Pubkey, mint: Pubkey) -> float:
        """Return SPL token balance for given mint"""
        try:
            resp = await self.client.get_token_accounts_by_owner_json_parsed(
                owner,
                {"mint": str(mint)}
            )
            if resp and resp.value:
                for account in resp.value:
                    data = account.account.data.parsed
                    info = data.get("info", {})
                    token_amount = info.get("tokenAmount", {})
                    return float(token_amount.get("uiAmount", 0.0))
        except Exception as e:
            logger.debug(f"Error fetching token balance: {e}")
        return 0.0

    async def send_jito_bundle(self, transactions: List[VersionedTransaction], tip_lamports: int = 1000000) -> Optional[str]:
        """Send transactions directly to Jito Block Engine for MEV & front-run protection"""
        jito_endpoints = [
            "https://mainnet.block-engine.jito.wtf/api/v1/bundles",
            "https://amsterdam.mainnet.block-engine.jito.wtf/api/v1/bundles",
            "https://frankfurt.mainnet.block-engine.jito.wtf/api/v1/bundles"
        ]
        session = await self.get_session()
        encoded_txs = [str(tx) for tx in transactions]
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "sendBundle",
            "params": [encoded_txs]
        }
        for endpoint in jito_endpoints:
            try:
                async with session.post(endpoint, json=payload, timeout=aiohttp.ClientTimeout(total=4)) as res:
                    res_json = await res.json()
                    bundle_id = res_json.get("result")
                    if bundle_id:
                        logger.info(f"Jito bundle sent successfully: {bundle_id}")
                        return bundle_id
            except Exception as e:
                logger.debug(f"Jito endpoint {endpoint} failed: {e}")
        return None

    async def close(self):
        await self.client.close()
        if self._session and not self._session.closed:
            await self._session.close()
