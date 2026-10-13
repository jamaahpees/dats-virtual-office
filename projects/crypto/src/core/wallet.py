import os
import logging
from typing import Optional
from solders.keypair import Keypair
from solders.pubkey import Pubkey
import base58

logger = logging.getLogger(__name__)

class SolanaWallet:
    def __init__(self, private_key_b58: Optional[str] = None, *, allow_private_key: bool = False):
        self._keypair: Optional[Keypair] = None
        key_str = private_key_b58 or os.getenv("WALLET_PRIVATE_KEY")
        if key_str and key_str.strip() and not allow_private_key:
            logger.warning("Wallet key ignored: live adapter is disabled; paper mode never loads private keys.")
            return
        if key_str and key_str.strip():
            try:
                raw_bytes = base58.b58decode(key_str.strip())
                self._keypair = Keypair.from_bytes(raw_bytes)
                logger.info(f"Wallet loaded: {self.pubkey_str}")
            except Exception as e:
                logger.error(f"Failed to load private key: {e}")
                self._keypair = None
        else:
            logger.info("No wallet private key provided. Running in Read-Only / Paper Trading mode.")

    @property
    def is_loaded(self) -> bool:
        return self._keypair is not None

    @property
    def keypair(self) -> Optional[Keypair]:
        return self._keypair

    @property
    def pubkey(self) -> Optional[Pubkey]:
        return self._keypair.pubkey() if self._keypair else None

    @property
    def pubkey_str(self) -> str:
        return str(self.pubkey) if self.pubkey else "Simulated_Wallet_Pubkey"

    @classmethod
    def generate_ephemeral(cls) -> "SolanaWallet":
        """Generate temporary keypair for test/paper sessions"""
        kp = Keypair()
        wallet = cls.__new__(cls)
        wallet._keypair = kp
        return wallet
