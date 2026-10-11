"""GMGN signal enricher — turns gmgn-cli read-only data into quant signals.

Data layer philosophy (vs. a trading bot): GMGN never trades here. This module
watches the GMGA/gmgn-cli skills and extracts cheap, high-value signal fields
onto graduated tokens that the quant screener already ranked.

Rate-limit friendly by design:
  * gmgn-cli free tier is a 5/min leaky bucket (weight: token info=1, holders/traders=5).
  * We coalesce quick calls (token info + security) in a single periodic cycle and
    let `cooldown_sec>=65` give the bucket time to refill, so we never batch >2
    weight-1 calls per cycle and never call holder/trader endpoints on auto.
  * On-demand enrich() is the only place holders/security get called (user click),
    still throttled.

Method            gmgn-cli            fields extracted
________          __________________  ____________________________
info              token info          liquidity, mc, vol, buys/sells 1m-24h, price deltas
security          token security      honeypot, renounced, burn, buy/sell tax, lock, flags
holders           token holders       top-10 concentration, dev/sniper/whale balances (heavier)
trending          market trending     market_cap, volume, hot_level (already in screener; rank context)

Market panels (dashboard overview, read-only):
  trending    market trending --interval 1h --order-by volume --limit 12  (rank + safety dots)
  smartmoney  track smartmoney --limit 15                                (smart-money trade feed)
  cooking     cooking stats                                              (launchpad creation counts)
  signal      market signal --chain sol                                  (real-time signal feed)
  trenches    market trenches --filter-preset safe --sort-by smart_degen_count
"""
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from src.ai.gmgn_bot import GMGNBot

logger = logging.getLogger(__name__)

# Field mappings from verified gmgn-cli JSON shapes.
SECURITY_KEYS = {
    "honeypot": ("is_honeypot", "int"),
    "renounced": ("is_renounced", "int"),
    "renounce_mint": ("renounced_mint", "int"),
    "renounce_freeze": ("renounced_freeze_account", "int"),
    "top10_holder_pct": ("top_10_holder_rate", "float"),
    "burn_status": ("burn_status", "str"),
    "burn_ratio": ("burn_ratio", "float"),
    "buy_tax": ("buy_tax", "str"),
    "sell_tax": ("sell_tax", "str"),
    "is_locked": ("lock_summary.is_locked", "bool"),
    "flags": ("flags", "list"),
}

TRENDING_KEYS = ["market_cap", "volume", "hot_level", "liquidity"]
HOLDER_WEIGHT = 5.0      # gmgn-cli holder endpoint cost
INFO_WEIGHT = 1.0
SECURITY_WEIGHT = 1.0

# Market-level panel registry (auto round-robin + manual refresh).
# Each entry: skill name (validated against GMGNBot skill registry) + CLI argv
# override (GMGNBot._build_command honors args['command']). Weights = gmgn rate
# bucket cost (free tier: 5/min capacity).
MARKET_PANELS = {
    "trending":   {"skill": "gmgn-heat-rank",
                   "command": "market trending --chain {chain} --interval 1h --order-by volume --limit 12", "weight": 3},
    "smartmoney": {"skill": "gmgn-track",
                   "command": "track smartmoney --chain {chain} --limit 15", "weight": 1},
    "cooking":    {"skill": "gmgn-cooking",
                   "command": "cooking stats", "weight": 1},
    "signal":     {"skill": "gmgn-market",
                   "command": "market signal --chain {chain}", "weight": 1},
    "trenches":   {"skill": "gmgn-market",
                   "command": "market trenches --chain {chain} --filter-preset safe --sort-by smart_degen_count --limit 8", "weight": 2},
}
MARKET_STALE_SEC = 600  # >10 min => "stale" badge until manual/auto refresh

# market signal -> human label (types 14–16 are rejected upstream; skip on input).
SIGNAL_LABELS = {
    1: "Spike", 2: "DexAd", 3: "DexLink", 4: "DexTrend",
    5: "DexBoost", 6: "PriceUp", 7: "ATH", 8: "KeyLevel",
    9: "Live", 10: "BundlerSell", 11: "CTO", 12: "SmartBuy",
    13: "PlatCall", 17: "BagsClaims", 18: "PumpClaims",
    19: "PlatCallV2", 20: "KOLBuy", 21: "BankerClaims",
}


class RateLimitGuard:
    """Simple local window guard to match gmgn-cli's 5/min free tier."""

    def __init__(self, window_sec: float = 65.0, max_calls: int = 3):
        self.window_sec = window_sec
        self.max_calls = max_calls
        self._calls: List[float] = []

    def wait_seconds(self) -> float:
        now = time.monotonic()
        self._calls = [t for t in self._calls if now - t < self.window_sec]
        if len(self._calls) < self.max_calls:
            return 0.0
        oldest = self._calls[0]
        return max(0.0, oldest + self.window_sec - now)

    def record(self):
        self._calls.append(time.monotonic())


class GMGNEnricher:
    """Read-only GMGN signal extraction, decoupled from the bot's auto-path."""

    def __init__(self, gmgn_bot: Optional[GMGNBot] = None):
        self.gmgn_bot = gmgn_bot or GMGNBot()
        self.guard = RateLimitGuard()
        self.cooldown_sec = 65.0
        self._last_auto_ts = 0.0
        # Market dashboard cache: panel -> {"fetched_at", "data", "error"}
        self.market_data: Dict[str, Dict[str, Any]] = {
            p: {"fetched_at": 0.0, "data": None, "error": None}
            for p in MARKET_PANELS
        }
        self._refresh_lock = False

    @property
    def configured(self) -> bool:
        return self.gmgn_bot.configured()

    # ── Public ────────────────────────────────────────────────────────────────

    def enrich_token(self, mint: str, chain: str = "sol", include_holders: bool = True) -> Dict[str, Any]:
        """Full signal pull for one token. Returns {} on failure/no-data.

        Auto-path (lazy) should pass include_holders=False — the holder endpoint
        is the heaviest (weight 5) and the bot's 5/min bucket shouldn't be spent
        on it outside an explicit on-demand click.
        """
        if not self.configured:
            raise RuntimeError("GMGN not configured (run `gmgn-cli config --apply <KEY>`)")
        self._throttle(burst=True)
        info = self._call("gmgn-token", {"chain": chain, "address": mint, "raw": True})
        out = self._extract_info(info)
        # security is cheap (weight 1) — include on demand too
        try:
            sec = self._call("gmgn-contract-dd", {"chain": chain, "address": mint, "raw": True})
            out["security"] = self._extract_security(sec)
        except Exception as e:
            logger.warning(f"[GMGNEnrich] security failed {mint}: {e}")
        # holders only on explicit demand — heaviest endpoint
        if include_holders:
            try:
                hold = self._call("gmgn-holder-analysis", {"chain": chain, "address": mint, "raw": True})
                out["holders"] = self._extract_holders(hold)
            except Exception as e:
                logger.warning(f"[GMGNEnrich] holders failed {mint}: {e}")
        else:
            out["holders"] = {}
        out["enriched_at"] = time.time()
        return out

    def enrich_trending(self, chain: str = "sol", limit: int = 20) -> Dict[str, Any]:
        """Pull current GMGN trending list (market context for the screener)."""
        self._throttle(burst=True)
        res = self._call("gmgn-heat-rank", {"chain": chain, "interval": "24h", "limit": limit, "raw": True})
        rank = (res or {}).get("data", {}).get("rank", [])
        items = []
        for it in rank:
            items.append({
                k: it.get(k) for k in TRENDING_KEYS
            } | {"address": it.get("address"), "symbol": it.get("symbol"), "name": it.get("name")})
        return {"timestamp": time.time(), "chain": chain, "items": items}

    # ── Market dashboard ──────────────────────────────────────────────────────

    def get_market(self) -> Dict[str, Any]:
        """Cached market overview, keyed by panel. `stale` = last fetch > 10 min ago."""
        now = time.time()
        panels = {}
        for name, slot in self.market_data.items():
            prev = slot.get("fetched_at") or 0.0
            panels[name] = {
                "fetched_at": prev,
                "age_sec": round(now - prev, 1) if prev else None,
                "stale": bool(prev) and (now - prev) > MARKET_STALE_SEC,
                "error": slot.get("error"),
                "data": slot.get("data"),
            }
        return {"status": "ok", "panels": panels}

    def refresh_market_panel(self, panel: str, chain: str = "sol") -> Dict[str, Any]:
        """Refresh ONE market panel, throttled (>=65s vs. any other GMGN call).

        `panel` is one of MARKET_PANELS keys. Returns the refreshed slot.
        """
        if panel not in MARKET_PANELS:
            raise ValueError(f"unknown panel '{panel}' (expects {list(MARKET_PANELS)})")
        if not self.configured:
            raise RuntimeError("GMGN not configured (run `gmgn-cli config --apply <KEY>`)")
        spec = MARKET_PANELS[panel]
        self._throttle(burst=False)
        # trending reuses the dedicated extractor (identical CLI shape).
        if panel == "trending":
            out = self._extract_trending(
                self._call(spec["skill"], {"command": spec["command"].format(chain=chain), "raw": True}))
        else:
            ex = getattr(self, f"_extract_{panel}")
            out = ex(self._call(spec["skill"],
                                {"command": spec["command"].format(chain=chain), "raw": True}))
        slot = {"fetched_at": time.time(), "data": out, "error": None}
        self.market_data[panel] = slot
        logger.info(f"[GMGNEnrich] market panel '{panel}' refreshed: {len(out) if isinstance(out, (dict, list)) else '?'} units")
        return slot

    def refresh_market_all(self, chain: str = "sol") -> List[str]:
        """Staggered refresh of all 5 panels. Each call throttle-gates itself, so
        the 5 panels land ~65s apart — never bursts the 5/min free bucket.

        Returns list of panels still queued (runs synchronously here; caller
        typically runs it in a thread and reports "queued" first).
        """
        if self._refresh_lock:
            return list(self.market_data)
        self._refresh_lock = True
        try:
            remaining = []
            for p in MARKET_PANELS:
                try:
                    self.refresh_market_panel(p, chain=chain)
                except Exception as e:
                    remaining.append(p)
                    logger.warning(f"[GMGNEnrich] market panel '{p}' failed: {e}")
        finally:
            self._refresh_lock = False
        return remaining

    # ── Internal ──────────────────────────────────────────────────────────────

    def _throttle(self, burst: bool = False):
        """Enforce a min gap so slow-auto and on-demand never collide in one window."""
        now = time.monotonic()
        gap = 1.0 if burst else self.cooldown_sec
        wait = max(self.guard.wait_seconds(), self._last_auto_ts + gap - now)
        if wait > 0:
            logger.info(f"[GMGNEnrich] throttling {wait:.1f}s")
            time.sleep(wait)
        self.guard.record()
        self._last_auto_ts = time.monotonic()

    def _call(self, cmd: str, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Execute a skill via GMGNBot, tolerant of rate/serial and non-JSON.
        `cmd` is a *skill name* (e.g. 'gmgn-token') because GMGNBot.run_skill
        validates against its skill registry — not a CLI subcommand string."""
        try:
            res = self.gmgn_bot.run_skill(cmd, args)
            if res.get("status") != "ok":
                return None
            parsed = res.get("json")
            # `market signal` returns a top-level array; keep it as-is.
            return parsed if isinstance(parsed, (dict, list)) else None
        except Exception as e:
            if "RATE_LIMIT" in str(e) or "429" in str(e):
                logger.warning(f"[GMGNEnrich] rate-limited during {cmd}: {e}")
                # cool down the whole bucket a full window
                self._last_auto_ts = time.monotonic() + self.cooldown_sec
            else:
                logger.debug(f"[GMGNEnrich] {cmd} failed: {e}")
            return None

    # ── Field extraction ──────────────────────────────────────────────────────

    @staticmethod
    def _pick(data: dict, dotted: str, cast: str = "str"):
        cur: Any = data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return None
            cur = cur[part]
        if cur is None:
            return None
        if cast == "float":
            try:
                return float(cur)
            except (TypeError, ValueError):
                return None
        if cast == "int":
            try:
                return int(cur)
            except (TypeError, ValueError):
                return None
        if cast == "bool":
            return bool(cur)
        return cur

    def _extract_info(self, info: Optional[dict]) -> Dict[str, Any]:
        if not isinstance(info, dict):
            return {}
        price = self._pick(info, "price.price", "str") or "0"
        try:
            price_f = float(price)
        except (TypeError, ValueError):
            price_f = 0.0
        out = {
            "symbol": self._pick(info, "symbol", "str"),
            "name": self._pick(info, "name", "str"),
            "liquidity": self._pick(info, "liquidity", "float"),
            "holder_count": self._pick(info, "holder_count", "int"),
            "price": price_f,
            "price_chg_1h": self._pick(info, "price.price_1h", "float"),
            "buys_1m": self._pick(info, "price.buys_1m", "int"),
            "sells_1m": self._pick(info, "price.sells_1m", "int"),
            "volume_24h": self._pick(info, "price.volume_24h", "str"),
            "hot_level": self._pick(info, "price.hot_level", "int"),
        }
        return {k: v for k, v in out.items() if v is not None}

    def _extract_security(self, sec: Optional[dict]) -> Dict[str, Any]:
        if not isinstance(sec, dict):
            return {}
        out: Dict[str, Any] = {}
        for out_key, (path, cast) in SECURITY_KEYS.items():
            val = self._pick(sec, path, cast)
            if val is not None:
                out[out_key] = val
        return out

    def _extract_holders(self, hold: Optional[dict]) -> Dict[str, Any]:
        """Extract a compressed holder-tier summary from token holders output."""
        if not isinstance(hold, dict):
            return {}
        top = hold.get("list", []) or hold.get("data", {}).get("list", []) or []
        if not top:
            return {"top_holders": [], "summary": {}}
        top = top[:50]
        summary = {"count": len(top), "top10_pct": 0.0}
        total_pct = 0.0
        for i, h in enumerate(top):
            pct = h.get("amount_percentage") or 0.0
            total_pct += pct
            if i < 10:
                summary["top10_pct"] = summary.get("top10_pct", 0.0) + pct
        return {
            "top_holders": top,
            "summary": {"count": len(top), "top10_pct": round(summary["top10_pct"] * 100, 2)},
        }

    def _extract_trending(self, raw: Optional[Any]) -> Dict[str, Any]:
        """Rank items -> dashboard rows with GMGN quality dot (pass/watch/skip)."""
        if not isinstance(raw, dict):
            return {"items": [], "error": "empty response"}
        rank = raw.get("data", {}).get("rank") if isinstance(raw.get("data"), dict) else None
        if not isinstance(rank, list):
            return {"items": [], "error": "no rank list"}
        items = []
        for it in rank:
            rug = self._pick(it, "rug_ratio", "float")
            wash = bool(self._pick(it, "is_wash_trading", "bool"))
            sm = self._pick(it, "smart_degen_count", "int") or 0
            if (rug or 0) > 0.3 or wash:
                dot = "skip"
            elif sm >= 3 and (rug or 1.0) < 0.2 and not wash:
                dot = "pass"
            else:
                dot = "watch"
            items.append({
                "address": it.get("address"),
                "symbol": it.get("symbol"),
                "name": it.get("name"),
                "price": self._pick(it, "price", "float"),
                "market_cap": self._pick(it, "market_cap", "float"),
                "volume": self._pick(it, "volume", "float"),
                "liquidity": self._pick(it, "liquidity", "float"),
                "price_change_percent": self._pick(it, "price_change_percent", "float"),
                "smart_degen_count": sm,
                "rug_ratio": rug,
                "creator_token_status": self._pick(it, "creator_token_status", "str"),
                "hot_level": self._pick(it, "hot_level", "int"),
                "dot": dot,
            })
        return {"items": items}

    def _extract_smartmoney(self, raw: Optional[Any]) -> Dict[str, Any]:
        """track smartmoney list[] -> compact trade feed."""
        lst = raw.get("list") if isinstance(raw, dict) else raw
        if not isinstance(lst, list):
            return {"trades": [], "error": "no list"}
        trades = []
        for t in lst:
            sym = self._pick(t, "base_token.symbol", "str") or "?"
            maker = self._pick(t, "maker", "str") or ""
            trades.append({
                "symbol": sym.upper(),
                "maker": (maker[:4] + "…" + maker[-4:]) if len(maker) > 8 else maker,
                "side": self._pick(t, "side", "str"),
                "amount_usd": self._pick(t, "amount_usd", "float"),
                "price_usd": self._pick(t, "price_usd", "float"),
                "price_change": self._pick(t, "price_change", "float"),
                "is_open_or_close": self._pick(t, "is_open_or_close", "int"),
                "timestamp": self._pick(t, "timestamp", "int"),
                "tags": self._pick(t, "maker_info.tags", "list") or [],
                "address": self._pick(t, "base_address", "str"),
            })
        trades.sort(key=lambda x: -(x.get("timestamp") or 0))
        return {"trades": trades[:25]}

    def _extract_cooking(self, raw: Optional[Any]) -> Dict[str, Any]:
        """cooking stats -> per-launchpad creation counts + total."""
        lst = raw.get("list") if isinstance(raw, dict) else raw
        if not isinstance(lst, list):
            lst = []
        rows = []
        total = 0
        for p in lst:
            if isinstance(p, dict):
                lp = p.get("launchpad") or p.get("name") or "?"
                n = p.get("token_count") or p.get("count") or 0
                rows.append({"launchpad": lp, "token_count": int(n)})
                total += int(n)
        rows.sort(key=lambda x: -(x["token_count"]))
        return {"launchpads": rows, "total": total}

    def _extract_signal(self, raw: Optional[Any]) -> Dict[str, Any]:
        """market signal (top-level array) -> latest events w/ human labels."""
        lst = raw if isinstance(raw, list) else (raw.get("list") if isinstance(raw, dict) else None)
        if not isinstance(lst, list):
            return {"signals": [], "error": "no signals"}
        out = []
        for e in lst:
            st = e.get("signal_type")
            if st in (14, 15, 16):  # upstream rejects these — never render
                continue
            cur = e.get("cur_data") or {}
            out.append({
                "address": e.get("token_address"),
                "type": st,
                "label": SIGNAL_LABELS.get(st, f"T{st}"),
                "trigger_at": e.get("trigger_at"),
                "trigger_mc": e.get("trigger_mc"),
                "market_cap": e.get("market_cap"),
                "top10_pct": (cur.get("top_10_holder_rate") or 0) * 100,
                "liquidity": cur.get("liquidity"),
            })
        out.sort(key=lambda x: -(x.get("trigger_at") or 0))
        return {"signals": out[:10]}

    def _extract_trenches(self, raw: Optional[Any]) -> Dict[str, Any]:
        """market trenches -> grouped categories (new_creation / pump / completed).

        gmgn-cli returns category arrays at the TOP level of the JSON
        ({new_creation, near_completion, completed}); 'pump' alias = near_completion.
        """
        if not isinstance(raw, dict):
            return {"categories": {}, "error": "empty response"}
        data = raw.get("data")
        if not isinstance(data, dict):
            data = raw  # categories live at top level on sol
        cats = {}
        for cat, arr in (("new_creation", data.get("new_creation")),
                         ("pump", data.get("near_completion") or data.get("pump")),
                         ("completed", data.get("completed"))):
            if not isinstance(arr, list):
                continue
            rows = []
            for t in arr:
                if not isinstance(t, dict):
                    continue
                rows.append({
                    "symbol": t.get("symbol") or "?",
                    "absorption": None,
                    "usd_market_cap": t.get("usd_market_cap"),
                    "liquidity": t.get("liquidity"),
                    "swaps_1h": t.get("swaps_1h"),
                    "smart_degen_count": t.get("smart_degen_count"),
                    "address": t.get("address"),
                })
            cats[cat] = rows[:8]
        return {"categories": cats}