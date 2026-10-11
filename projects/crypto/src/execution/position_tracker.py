import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

@dataclass
class MemecoinPosition:
    position_id: str
    mint: str
    symbol: str
    name: str
    dex: str
    entry_price: float
    current_price: float
    highest_price: float
    sol_invested: float
    tokens_remaining: float
    initial_tokens: float
    take_profit_hits: List[int] = field(default_factory=list) # Indices of TP levels triggered
    trailing_stop_active: bool = False
    open_time: float = field(default_factory=time.time)
    last_update_time: float = field(default_factory=time.time)
    is_open: bool = True
    close_reason: str = ""
    realized_sol_profit: float = 0.0

    @property
    def current_pnl_pct(self) -> float:
        if self.entry_price <= 0:
            return 0.0
        return ((self.current_price - self.entry_price) / self.entry_price) * 100.0

    @property
    def drawdown_from_peak_pct(self) -> float:
        if self.highest_price <= 0:
            return 0.0
        return ((self.highest_price - self.current_price) / self.highest_price) * 100.0

    @property
    def current_position_value_sol(self) -> float:
        token_ratio = (self.tokens_remaining / self.initial_tokens) if self.initial_tokens > 0 else 0.0
        return self.sol_invested * token_ratio * (self.current_price / self.entry_price if self.entry_price > 0 else 1.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "position_id": self.position_id,
            "mint": self.mint,
            "symbol": self.symbol,
            "name": self.name,
            "dex": self.dex,
            "entry_price": self.entry_price,
            "current_price": self.current_price,
            "highest_price": self.highest_price,
            "sol_invested": round(self.sol_invested, 4),
            "tokens_remaining": self.tokens_remaining,
            "current_pnl_pct": round(self.current_pnl_pct, 2),
            "drawdown_from_peak_pct": round(self.drawdown_from_peak_pct, 2),
            "trailing_active": self.trailing_stop_active,
            "tp_levels_hit": len(self.take_profit_hits),
            "realized_sol_profit": round(self.realized_sol_profit, 4),
            "is_open": self.is_open,
            "close_reason": self.close_reason,
            "age_minutes": round((time.time() - self.open_time) / 60.0, 1)
        }
