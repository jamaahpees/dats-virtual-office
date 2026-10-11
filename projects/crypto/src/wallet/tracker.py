"""
Real wallet tracker using Solana JSON-RPC.
Fetches token balances, recent signatures, and parses DEX swap history.
No API key required — uses public Solana RPC endpoints.
"""
import asyncio
import base64
import json
import logging
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

RPC_ENDPOINTS = [
    "https://api.mainnet-beta.solana.com",
    "https://solana-api.projectserum.com",
]

SOL_MINT       = "So11111111111111111111111111111111111111112"
USDC_MINT      = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_PROGRAM  = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
PUMP_PROGRAM   = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
RAYDIUM_PROG   = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
METEORA_PROG   = "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EkAW7vAJ"

KNOWN_DEX_PROGRAMS = {PUMP_PROGRAM, RAYDIUM_PROG, METEORA_PROG}


class SolanaWalletTracker:
    """
    Tracks a Solana wallet's real trading activity:
      - SOL balance
      - SPL token holdings
      - Recent swap transactions (pump.fun, Raydium, Meteora)
      - Calculated P&L per trade
    """

    def __init__(self, db=None):
        self._session = None
        self._rpc_index = 0
        self.db = db  # optional RealDatabaseRepository

    async def _get_session(self):
        import aiohttp
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15),
                connector=aiohttp.TCPConnector(ssl=False),
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _rpc_url(self) -> str:
        return RPC_ENDPOINTS[self._rpc_index % len(RPC_ENDPOINTS)]

    async def _rpc(self, method: str, params: list) -> Optional[Any]:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        for attempt in range(len(RPC_ENDPOINTS)):
            url = RPC_ENDPOINTS[(self._rpc_index + attempt) % len(RPC_ENDPOINTS)]
            try:
                s = await self._get_session()
                async with s.post(url, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if "result" in data:
                            return data["result"]
                        err = data.get("error", {})
                        logger.debug(f"RPC error: {err}")
                    elif resp.status == 429:
                        await asyncio.sleep(1)
            except Exception as e:
                logger.debug(f"RPC attempt {attempt+1} failed ({url}): {e}")
        return None

    # ── SOL Balance ─────────────────────────────────────────────────────────
    async def get_sol_balance(self, address: str) -> float:
        result = await self._rpc("getBalance", [address, {"commitment": "confirmed"}])
        if result is None:
            return 0.0
        lamports = result.get("value", 0) if isinstance(result, dict) else result
        return round(lamports / 1e9, 6)

    # ── Token Holdings ───────────────────────────────────────────────────────
    async def get_token_holdings(self, address: str) -> List[Dict[str, Any]]:
        result = await self._rpc("getTokenAccountsByOwner", [
            address,
            {"programId": TOKEN_PROGRAM},
            {"encoding": "jsonParsed", "commitment": "confirmed"},
        ])
        holdings = []
        for acct in (result or {}).get("value", []):
            info = acct.get("account", {}).get("data", {}).get("parsed", {}).get("info", {})
            mint = info.get("mint", "")
            parsed = info.get("tokenAmount", {})
            amount = float(parsed.get("uiAmount") or 0)
            decimals = int(parsed.get("decimals") or 0)
            if amount > 0 and mint not in (SOL_MINT, USDC_MINT):
                holdings.append({
                    "mint":     mint,
                    "amount":   amount,
                    "decimals": decimals,
                    "symbol":   "",   # enriched separately
                    "price_usd": 0.0,
                    "value_usd": 0.0,
                })
        return holdings

    # ── Transaction History ──────────────────────────────────────────────────
    async def get_signatures(self, address: str, limit: int = 50) -> List[str]:
        result = await self._rpc("getSignaturesForAddress", [
            address,
            {"limit": limit, "commitment": "confirmed"},
        ])
        return [r["signature"] for r in (result or []) if not r.get("err")]

    async def get_transaction(self, sig: str) -> Optional[dict]:
        return await self._rpc("getTransaction", [
            sig,
            {"encoding": "jsonParsed", "commitment": "confirmed",
             "maxSupportedTransactionVersion": 0},
        ])

    # ── Parse Swap Trades ────────────────────────────────────────────────────
    async def fetch_real_trades(
        self,
        address: str,
        limit: int = 30,
        sol_price: float = 180.0,
    ) -> List[Dict[str, Any]]:
        """
        Fetch and parse recent swap transactions for a wallet.
        Returns a list of trade dicts compatible with the dashboard trade format.
        """
        sigs = await self.get_signatures(address, limit=limit)
        trades = []
        for sig in sigs[:limit]:
            tx = await self.get_transaction(sig)
            if not tx:
                continue
            trade = self._parse_swap(tx, address, sol_price)
            if trade:
                trades.append(trade)
            await asyncio.sleep(0.08)   # gentle rate limit

        # Persist to real DB
        if self.db and trades:
            try:
                for t in trades:
                    self.db.save_real_trade(address, t)
            except Exception as e:
                logger.debug(f"DB save real trade error: {e}")

        return trades

    def _parse_swap(self, tx: dict, wallet: str, sol_price: float) -> Optional[dict]:
        """Extract swap info from a parsed transaction."""
        try:
            meta = tx.get("meta") or {}
            if meta.get("err"):
                return None

            msg      = (tx.get("transaction") or {}).get("message") or {}
            accounts = msg.get("accountKeys") or []
            acct_addrs = [
                a.get("pubkey") if isinstance(a, dict) else a
                for a in accounts
            ]

            # Detect DEX program involvement
            instructions = msg.get("instructions") or []
            inner = meta.get("innerInstructions") or []
            all_prog_ids = set()
            for ix in instructions:
                pid = ix.get("programId") if isinstance(ix, dict) else None
                if pid:
                    all_prog_ids.add(pid)
            for grp in inner:
                for ix in grp.get("instructions", []):
                    pid = ix.get("programId") if isinstance(ix, dict) else None
                    if pid:
                        all_prog_ids.add(pid)

            dex = None
            if PUMP_PROGRAM in all_prog_ids:
                dex = "pumpfun"
            elif RAYDIUM_PROG in all_prog_ids:
                dex = "raydium"
            elif METEORA_PROG in all_prog_ids:
                dex = "meteora"
            if not dex:
                return None

            # SOL balance change for wallet
            pre_sol  = meta.get("preBalances")  or []
            post_sol = meta.get("postBalances") or []
            wallet_idx = next((i for i, a in enumerate(acct_addrs) if a == wallet), None)

            sol_delta = 0.0
            if wallet_idx is not None and wallet_idx < len(pre_sol):
                sol_delta = (post_sol[wallet_idx] - pre_sol[wallet_idx]) / 1e9

            # Token balance changes for wallet
            pre_tok  = meta.get("preTokenBalances")  or []
            post_tok = meta.get("postTokenBalances") or []
            tok_changes: Dict[str, float] = {}
            for tb in post_tok:
                if tb.get("owner") != wallet:
                    continue
                mint  = tb.get("mint", "")
                after = float((tb.get("uiTokenAmount") or {}).get("uiAmount") or 0)
                before = next(
                    (float((x.get("uiTokenAmount") or {}).get("uiAmount") or 0)
                     for x in pre_tok if x.get("mint") == mint and x.get("owner") == wallet),
                    0.0
                )
                delta = after - before
                if abs(delta) > 0:
                    tok_changes[mint] = round(delta, 9)

            if not tok_changes and abs(sol_delta) < 0.001:
                return None

            # Determine buy vs sell
            # Buy: SOL decreases, token increases
            # Sell: SOL increases, token decreases
            bought_mint = next((m for m, d in tok_changes.items() if d > 0), None)
            sold_mint   = next((m for m, d in tok_changes.items() if d < 0), None)

            if sol_delta < -0.001:  # spent SOL → bought token
                action = "BUY"
                token_mint  = bought_mint or ""
                sol_amount  = abs(sol_delta)
            elif sol_delta > 0.001:  # received SOL → sold token
                action = "SELL"
                token_mint  = sold_mint or ""
                sol_amount  = sol_delta
            else:
                return None

            block_time = tx.get("blockTime") or int(time.time())
            import datetime
            dt = datetime.datetime.fromtimestamp(block_time)

            return {
                "signature":    tx.get("transaction", {}).get("signatures", ["?"])[0],
                "action":       action,
                "dex":          dex,
                "mint":         token_mint,
                "symbol":       "",                        # enriched later
                "sol_amount":   round(abs(sol_delta), 6),
                "sol_delta":    round(sol_delta, 6),
                "token_changes": tok_changes,
                "profit_sol":   round(sol_delta, 6),
                "profit_usd":   round(sol_delta * sol_price, 2),
                "timestamp":    block_time,
                "date":         dt.strftime("%Y-%m-%d"),
                "time_str":     dt.strftime("%Y-%m-%d %H:%M:%S"),
                "is_real":      True,
                "wallet":       wallet,
            }
        except Exception as e:
            logger.debug(f"Parse swap error: {e}")
            return None

    # ── Full Wallet Snapshot ─────────────────────────────────────────────────
    async def get_wallet_snapshot(
        self,
        address: str,
        sol_price: float = 180.0,
    ) -> Dict[str, Any]:
        """
        Return complete wallet state:
          sol_balance, token_holdings, recent_trades, pnl summary
        """
        sol_bal, holdings, trades = await asyncio.gather(
            self.get_sol_balance(address),
            self.get_token_holdings(address),
            self.fetch_real_trades(address, limit=30, sol_price=sol_price),
            return_exceptions=True,
        )
        if isinstance(sol_bal, Exception):   sol_bal   = 0.0
        if isinstance(holdings, Exception):  holdings  = []
        if isinstance(trades, Exception):    trades    = []

        total_profit_sol = sum(t.get("profit_sol", 0) for t in trades if t.get("action") == "SELL")
        buy_count        = sum(1 for t in trades if t.get("action") == "BUY")
        sell_count       = sum(1 for t in trades if t.get("action") == "SELL")
        win_count        = sum(1 for t in trades if t.get("profit_sol", 0) > 0 and t.get("action") == "SELL")

        return {
            "address":          address,
            "sol_balance":      round(sol_bal, 6),
            "sol_balance_usd":  round(sol_bal * sol_price, 2),
            "token_count":      len(holdings),
            "token_holdings":   holdings[:20],
            "recent_trades":    trades,
            "trade_count":      len(trades),
            "buy_count":        buy_count,
            "sell_count":       sell_count,
            "win_count":        win_count,
            "win_rate_pct":     round(win_count / max(sell_count, 1) * 100, 1),
            "total_profit_sol": round(total_profit_sol, 4),
            "total_profit_usd": round(total_profit_sol * sol_price, 2),
            "sol_price":        sol_price,
        }
