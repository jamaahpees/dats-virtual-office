import logging
from typing import Optional, Dict, Any
import aiohttp
import base64
from solders.pubkey import Pubkey
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction

logger = logging.getLogger(__name__)

SOL_MINT = "So11111111111111111111111111111111111111112"

class JupiterSwapClient:
    """Jupiter Swap API v6 integration for high-speed routing on Solana"""

    def __init__(self, quote_api_url: str = "https://quote-api.jup.ag/v6"):
        self.quote_api_url = quote_api_url

    async def get_quote(
        self,
        input_mint: str,
        output_mint: str,
        amount_lamports: int,
        slippage_bps: int = 150
    ) -> Optional[Dict[str, Any]]:
        """Fetch best swap quote from Jupiter"""
        url = f"{self.quote_api_url}/quote"
        params = {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": str(amount_lamports),
            "slippageBps": str(slippage_bps),
            "onlyDirectRoutes": "false"
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=4)) as res:
                    if res.status == 200:
                        return await res.json()
                    else:
                        text = await res.text()
                        logger.debug(f"Jupiter quote returned {res.status}: {text}")
        except Exception as e:
            logger.error(f"Error fetching Jupiter quote: {e}")
        return None

    async def build_swap_transaction(
        self,
        quote_response: Dict[str, Any],
        user_pubkey: str,
        priority_fee_lamports: int = 100000,
        wrap_and_unwrap_sol: bool = True
    ) -> Optional[VersionedTransaction]:
        """Request serialized swap transaction from Jupiter and deserialize it"""
        url = f"{self.quote_api_url}/swap"
        payload = {
            "quoteResponse": quote_response,
            "userPublicKey": user_pubkey,
            "wrapAndUnwrapSol": wrap_and_unwrap_sol,
            "prioritizationFeeLamports": priority_fee_lamports,
            "dynamicComputeUnitLimit": True
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as res:
                    if res.status == 200:
                        data = await res.json()
                        swap_tx_b64 = data.get("swapTransaction")
                        if swap_tx_b64:
                            raw_tx = base64.b64decode(swap_tx_b64)
                            return VersionedTransaction.from_bytes(raw_tx)
        except Exception as e:
            logger.error(f"Error building swap transaction: {e}")
        return None

    def sign_transaction(self, tx: VersionedTransaction, keypair: Keypair) -> VersionedTransaction:
        """Sign versioned transaction with wallet keypair"""
        # Solders VersionedTransaction signing
        message = tx.message
        signature = keypair.sign_message(bytes(message))
        return VersionedTransaction.populate(message, [signature])
