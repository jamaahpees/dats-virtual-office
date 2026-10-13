"""Deterministic paper-mode safeguards for Solana events.

This module is deliberately side-effect free. It validates a proposed event;
it never signs, submits, retries, or confirms a blockchain transaction.
"""

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
import time


@dataclass(frozen=True)
class PolicyLimits:
    """Commander-configurable limits bounded by production hard caps."""

    max_risk_per_trade_pct: float = 0.5
    max_daily_drawdown_pct: float = 1.0
    max_total_lp_exposure_pct: float = 20.0
    max_pool_exposure_pct: float = 5.0
    max_il_pct_7d: float = 1.0
    max_slippage_stable_pct: float = 0.30
    max_slippage_other_pct: float = 0.75
    max_price_impact_pct: float = 0.75
    min_net_return_multiple: float = 2.0
    min_confidence: float = 0.80
    max_price_age_sec: float = 30.0
    max_source_divergence_pct: float = 1.0

    def __post_init__(self):
        values = {
            "max_risk_per_trade_pct": self.max_risk_per_trade_pct,
            "max_daily_drawdown_pct": self.max_daily_drawdown_pct,
            "max_total_lp_exposure_pct": self.max_total_lp_exposure_pct,
            "max_pool_exposure_pct": self.max_pool_exposure_pct,
            "max_il_pct_7d": self.max_il_pct_7d,
            "max_slippage_stable_pct": self.max_slippage_stable_pct,
            "max_slippage_other_pct": self.max_slippage_other_pct,
            "max_price_impact_pct": self.max_price_impact_pct,
            "min_net_return_multiple": self.min_net_return_multiple,
            "min_confidence": self.min_confidence,
            "max_price_age_sec": self.max_price_age_sec,
            "max_source_divergence_pct": self.max_source_divergence_pct,
        }
        if any(not math.isfinite(float(value)) or float(value) < 0 for value in values.values()):
            raise ValueError("Policy limits must be finite and non-negative.")
        if self.min_confidence > 1:
            raise ValueError("min_confidence cannot exceed 1.")

        hard_caps = {
            "max_risk_per_trade_pct": 0.5,
            "max_daily_drawdown_pct": 1.0,
            "max_total_lp_exposure_pct": 20.0,
            "max_pool_exposure_pct": 5.0,
            "max_il_pct_7d": 1.0,
            "max_slippage_stable_pct": 0.30,
            "max_slippage_other_pct": 0.75,
            "max_price_impact_pct": 0.75,
            "max_price_age_sec": 30.0,
            "max_source_divergence_pct": 1.0,
        }
        for name, cap in hard_caps.items():
            if float(getattr(self, name)) > cap:
                raise ValueError(f"{name} exceeds hard cap {cap}.")


@dataclass(frozen=True)
class PolicyResult:
    eligible: bool
    reasons: List[str] = field(default_factory=list)
    risk_tier: str = "blocked"
    max_allocation_pct: float = 0.0


class SafeguardLedger:
    """Bounded in-memory audit trail for safeguard decisions.

    Only decision metadata is retained; raw events may contain market payloads
    and are intentionally excluded from the ledger.
    """

    def __init__(self, max_entries: int = 200, db_path: Optional[str] = None):
        self.max_entries = max(1, int(max_entries))
        self._entries: List[Dict[str, Any]] = []
        self.db_path = str(db_path) if db_path is not None else None
        if self.db_path:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self._initialize_store()

    def _initialize_store(self) -> None:
        conn = sqlite3.connect(self.db_path, timeout=5)
        try:
            with conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS safeguard_decisions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp REAL NOT NULL,
                        action TEXT NOT NULL,
                        subject TEXT,
                        eligible INTEGER NOT NULL,
                        risk_tier TEXT NOT NULL,
                        max_allocation_pct REAL NOT NULL,
                        reasons_json TEXT NOT NULL
                    )
                """)
                conn.execute("""
                    DELETE FROM safeguard_decisions
                    WHERE id NOT IN (
                        SELECT id FROM safeguard_decisions ORDER BY id DESC LIMIT ?
                    )
                """, (self.max_entries,))
                rows = conn.execute("""
                    SELECT timestamp, action, subject, eligible, risk_tier,
                           max_allocation_pct, reasons_json
                    FROM safeguard_decisions ORDER BY id DESC LIMIT ?
                """, (self.max_entries,)).fetchall()
            self._entries = [
                {
                    "timestamp": float(row[0]), "action": row[1], "subject": row[2],
                    "eligible": bool(row[3]), "risk_tier": row[4],
                    "max_allocation_pct": float(row[5]), "reasons": json.loads(row[6]),
                }
                for row in reversed(rows)
            ]
        finally:
            conn.close()

    def record(
        self,
        action: str,
        result: PolicyResult,
        *,
        subject: Optional[str] = None,
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        entry = {
            "timestamp": float(now if now is not None else time.time()),
            "action": str(action),
            "subject": str(subject) if subject else None,
            "eligible": bool(result.eligible),
            "risk_tier": result.risk_tier,
            "max_allocation_pct": result.max_allocation_pct,
            "reasons": list(result.reasons),
        }
        if self.db_path:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                with conn:
                    conn.execute("""
                        INSERT INTO safeguard_decisions
                            (timestamp, action, subject, eligible, risk_tier,
                             max_allocation_pct, reasons_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        entry["timestamp"], entry["action"], entry["subject"],
                        int(entry["eligible"]), entry["risk_tier"],
                        entry["max_allocation_pct"], json.dumps(entry["reasons"]),
                    ))
                    conn.execute("""
                        DELETE FROM safeguard_decisions
                        WHERE id NOT IN (
                            SELECT id FROM safeguard_decisions ORDER BY id DESC LIMIT ?
                        )
                    """, (self.max_entries,))
            finally:
                conn.close()

        self._entries.append(entry)
        del self._entries[:-self.max_entries]
        return dict(entry)

    def snapshot(self, limit: int = 50) -> List[Dict[str, Any]]:
        count = max(0, int(limit))
        if count == 0:
            return []
        return [dict(entry) for entry in self._entries[-count:]][::-1]


class SafeguardPolicy:
    """Validate paper events against the approved quant hard limits."""

    def __init__(self, limits: Optional[PolicyLimits] = None):
        self.limits = limits or PolicyLimits()

    def evaluate(self, event: Dict[str, Any], *, now: Optional[float] = None) -> PolicyResult:
        if not isinstance(event, dict):
            return PolicyResult(False, ["event_must_be_object"])

        current_time = float(now if now is not None else __import__("time").time())
        reasons: List[str] = []
        if event.get("mode", "paper") != "paper":
            reasons.append("live_mode_disabled")

        def number(name: str, default: float = 0.0) -> float:
            value = event.get(name, default)
            try:
                parsed = float(value)
            except (TypeError, ValueError):
                reasons.append(f"invalid_{name}")
                return 0.0
            if not math.isfinite(parsed) or parsed < 0:
                reasons.append(f"invalid_{name}")
                return 0.0
            return parsed

        expected_net = number("expected_net_return_pct")
        total_cost = number("total_cost_pct")
        confidence = number("confidence")
        slippage = number("slippage_pct")
        price_impact = number("price_impact_pct")
        daily_drawdown = number("daily_drawdown_pct")
        risk_pct = number("risk_pct")

        if total_cost == 0 and expected_net <= 0:
            reasons.append("net_return_not_positive")
        elif expected_net < total_cost * self.limits.min_net_return_multiple:
            reasons.append("net_return_below_cost_margin")
        if confidence < self.limits.min_confidence:
            reasons.append("confidence_below_threshold")

        volatility = str(event.get("volatility_class", "other")).lower()
        slippage_cap = (
            self.limits.max_slippage_stable_pct
            if volatility == "stable"
            else self.limits.max_slippage_other_pct
        )
        if slippage > slippage_cap:
            reasons.append("slippage_limit_exceeded")
        if price_impact > self.limits.max_price_impact_pct:
            reasons.append("price_impact_limit_exceeded")
        if daily_drawdown > self.limits.max_daily_drawdown_pct:
            reasons.append("daily_drawdown_limit_exceeded")
        kind = str(event.get("kind", "trade")).lower()
        if kind != "lp" and risk_pct > self.limits.max_risk_per_trade_pct:
            reasons.append("risk_per_trade_limit_exceeded")
        if event.get("simulation_ok") is not True:
            reasons.append("simulation_failed")

        if kind == "lp":
            il = number("il_pct_7d")
            pool_exposure = number("pool_exposure_pct")
            total_exposure = number("total_lp_exposure_pct")
            if il > self.limits.max_il_pct_7d:
                reasons.append("il_limit_exceeded")
            if pool_exposure > self.limits.max_pool_exposure_pct:
                reasons.append("pool_exposure_limit_exceeded")
            if total_exposure > self.limits.max_total_lp_exposure_pct:
                reasons.append("total_lp_exposure_limit_exceeded")

        self._validate_prices(event.get("prices"), current_time, reasons)

        eligible = not reasons
        allocation = (
            self.limits.max_pool_exposure_pct
            if kind == "lp"
            else self.limits.max_risk_per_trade_pct
        ) if eligible else 0.0
        return PolicyResult(
            eligible=eligible,
            reasons=reasons,
            risk_tier="low" if eligible else "blocked",
            max_allocation_pct=allocation,
        )

    def _validate_prices(
        self, prices: Any, now: float, reasons: List[str]
    ) -> None:
        if not isinstance(prices, list) or len(prices) < 2:
            reasons.append("price_sources_required")
            return

        observations = []
        sources = set()
        for item in prices[:2]:
            if not isinstance(item, dict):
                reasons.append("invalid_price_observation")
                return
            source = str(item.get("source", "")).strip()
            try:
                price = float(item["price"])
                timestamp = float(item["timestamp"])
            except (KeyError, TypeError, ValueError):
                reasons.append("invalid_price_observation")
                return
            if not source or source in sources or not math.isfinite(price) or price <= 0:
                reasons.append("independent_price_sources_required")
                return
            if not math.isfinite(timestamp) or timestamp > now:
                reasons.append("invalid_price_timestamp")
                return
            sources.add(source)
            observations.append((price, timestamp))

        if any(now - timestamp > self.limits.max_price_age_sec for _, timestamp in observations):
            reasons.append("price_data_stale")
        first, second = observations
        divergence = abs(first[0] - second[0]) / ((first[0] + second[0]) / 2) * 100
        if divergence > self.limits.max_source_divergence_pct:
            reasons.append("price_sources_diverge")
