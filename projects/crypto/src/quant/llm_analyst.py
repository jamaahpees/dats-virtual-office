"""
LLMQuantAnalyst — Real Claude API integration for pre-launch token analysis.

Supports:
  - Custom AI router via OpenAI protocol (api-key/custom api router.env or CUSTOM_AI_URL)
    Models: claude9-opus-5 (deep), claude9-sonnet-5 (fast, with claude9-opus-5 fallback)
  - Native Anthropic API via Messages protocol (ANTHROPIC_API_KEY)
    Models: claude-opus-5, claude-sonnet-5

Model selection:
  BC < 30%  → claude-opus-5 (deep analysis)
  BC 30-80% → claude-sonnet-5 (fast decision, with opus fallback)
  BC > 80%  → skip AI (near graduation, quant-only)
"""

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# ── Prompt template ──────────────────────────────────────────────────────────

PRELAUNCH_PROMPT = """\
Kamu adalah analis token Solana spesialis pump.fun dengan keahlian deteksi manipulasi.
Analisis token berikut dan berikan penilaian singkat.

TOKEN: {symbol} — {name}
Bonding Curve: {bonding_curve_pct:.1f}% (graduasi di 100%)
Umur: {age_minutes:.0f} menit | Velocity: {velocity:.2f}%/menit
Likuiditas: ${liquidity_usd:,.0f} | Market Cap: ${market_cap_usd:,.0f} | Liq/MC: {liq_mc_ratio:.1%}
Transaksi 5m: {buys} beli / {sells} jual | OFI: {ofi:+.3f}
Volume 24h: ${volume_24h_usd:,.0f} | Quant Score: {quant_score:.1f}/100
Creator: {creator_short}
Founder Reputation: {founder_rep}/100 | Token Sebelumnya: {prev_tokens} | Rug Rate: {rug_rate:.0%}

Jawab HANYA dalam format JSON berikut, tanpa teks atau markdown lain:
{{
  "narrative_category": "AI_AGENTS|MEME_CULTURE|UTILITY|DEFI|SCAM_RISK",
  "conviction": "STRONG_BUY|BUY|NEUTRAL|AVOID|SCAM",
  "ai_score": <integer 0-100>,
  "risk_flags": ["flag1", "flag2"],
  "reasoning": "<maksimal 2 kalimat Bahasa Indonesia>",
  "comparable_tokens": ["TOKEN1", "TOKEN2"],
  "market_phase": "EARLY|GROWTH|PEAK|DECLINE",
  "founder_concern": "NONE|SUSPICIOUS|HIGH_RISK"
}}

Panduan ai_score:
85-100: narasi kuat + velocity organik + OFI bullish + liq sehat + founder bersih
70-84 : sinyal positif tapi ada 1-2 kekhawatiran minor
50-69 : netral, perlu konfirmasi lebih
30-49 : risiko signifikan (velocity anomali, founder buruk, OFI negatif)
0-29  : indikasi scam/manipulasi/rug

Waspadai: velocity >15%/mnt tanpa sells = potensi bundling; founder rug_rate>50% = HIGH_RISK."""

GRADUATED_PROMPT = """\
Kamu adalah analis token Solana yang sudah terdaftar di DEX.
Analisis momentum trading token berikut.

TOKEN: {symbol} — {name} | DEX: {dex}
Harga: ${price_usd:.8f} | MC: ${market_cap_usd:,.0f} | Liq: ${liquidity_usd:,.0f}
Perubahan 24h: {price_change_24h:+.1f}% | Volume 24h: ${volume_24h_usd:,.0f}
Txns 1h: {buys} beli / {sells} jual | OFI: {ofi:+.3f}
Quant Score: {quant_score:.1f}/100

Jawab HANYA JSON:
{{
  "narrative_category": "AI_AGENTS|MEME_CULTURE|UTILITY|DEFI|BLUE_CHIP",
  "conviction": "STRONG_BUY|BUY|NEUTRAL|AVOID",
  "ai_score": <integer 0-100>,
  "risk_flags": [],
  "reasoning": "<maks 2 kalimat>",
  "comparable_tokens": [],
  "market_phase": "EARLY|GROWTH|PEAK|DECLINE",
  "founder_concern": "NONE"
}}"""


def _load_custom_router() -> tuple[Optional[str], Optional[str]]:
    """Load custom AI router credentials from env file or environment variables."""
    url = os.getenv("CUSTOM_AI_URL")
    key = os.getenv("CUSTOM_AI_KEY")
    if url and key:
        return url, key

    env_path = Path(__file__).resolve().parents[2] / "api-key" / "custom api router.env"
    if env_path.exists():
        try:
            creds: Dict[str, str] = {}
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    creds[k.strip()] = v.strip()
            url = creds.get("url")
            key = creds.get("api_key")
            if url and key:
                logger.info(f"[LLM] Custom router loaded: {url}")
                return url, key
        except Exception as e:
            logger.warning(f"[LLM] Could not read custom router env: {e}")

    return None, None


class LLMQuantAnalyst:
    """Real Claude API analyst for pre-launch token scoring.

    Automatically uses custom router when available (OpenAI-compatible),
    or native Anthropic API if ANTHROPIC_API_KEY is configured.
    Results are cached per (mint, bc-bracket) for `cache_ttl` seconds.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "claude-sonnet-5",
        model_deep: str = "claude-opus-5",
        model_fast: str = "claude-sonnet-5",
        cache_ttl: int = 300,
        max_concurrent: int = 3,
    ):
        self.fast_model = model_fast or model
        self.deep_model = model_deep
        self.cache_ttl  = cache_ttl
        self._cache: Dict[str, Dict] = {}
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._call_count = 0

        # Load credentials
        custom_url, custom_key = _load_custom_router()
        self._api_key  = custom_key or api_key or os.getenv("ANTHROPIC_API_KEY") or ""
        self._base_url = custom_url
        self.is_custom_router = bool(custom_url)

        # Clients (lazy)
        self._openai_client = None
        self._anthropic_client = None

        if self._api_key:
            label = f"custom router ({custom_url})" if custom_url else "Anthropic API"
            logger.info(f"[LLM] Initialized — {label} | deep={self.deep_model} fast={self.fast_model}")
        else:
            logger.warning("[LLM] No API key found — AI analysis disabled (heuristic fallback)")

    def _get_openai_client(self):
        if self._openai_client is None:
            try:
                from openai import AsyncOpenAI
                import httpx
                self._openai_client = AsyncOpenAI(
                    base_url=self._base_url,
                    api_key=self._api_key,
                    http_client=httpx.AsyncClient(verify=False, timeout=20.0)
                )
            except Exception as e:
                logger.error(f"[LLM] Could not init AsyncOpenAI: {e}")
                self._openai_client = False
        return self._openai_client if self._openai_client is not False else None

    def _get_anthropic_client(self):
        if self._anthropic_client is None:
            try:
                import anthropic
                self._anthropic_client = anthropic.AsyncAnthropic(api_key=self._api_key)
            except Exception as e:
                logger.error(f"[LLM] Could not init AsyncAnthropic: {e}")
                self._anthropic_client = False
        return self._anthropic_client if self._anthropic_client is not False else None

    async def _call_model(self, model: str, prompt: str, max_tokens: int = 400) -> str:
        """Execute model call with automatic custom router mapping and fallback."""
        if self.is_custom_router:
            client = self._get_openai_client()
            if not client:
                raise RuntimeError("OpenAI client not available for custom router")

            # Map standard model names to router specific IDs
            router_model_map = {
                "claude-opus-5":   "claude9-opus-5",
                "claude-sonnet-5": "claude9-sonnet-5",
                "claude-haiku-4-5":"claude9-haiku-4-5",
            }
            primary_model = router_model_map.get(model, model)
            fallback_models = ["claude9-opus-5", "smart-agent9"] if primary_model != "claude9-opus-5" else []

            models_to_try = [primary_model] + fallback_models
            last_err = None

            for m in models_to_try:
                try:
                    resp = await client.chat.completions.create(
                        model=m,
                        max_tokens=max_tokens,
                        temperature=0.2,
                        messages=[{"role": "user", "content": prompt}]
                    )
                    content = resp.choices[0].message.content or ""
                    if content.strip():
                        return content.strip()
                except Exception as e:
                    last_err = e
                    logger.debug(f"[LLM] Router model {m} failed: {e} — trying fallback")
                    await asyncio.sleep(0.2)

            raise last_err or RuntimeError("All router models failed")

        else:
            client = self._get_anthropic_client()
            if not client:
                raise RuntimeError("Anthropic client not available")

            resp = await client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=0.2,
                messages=[{"role": "user", "content": prompt}]
            )
            return resp.content[0].text.strip()

    # ── Public API ────────────────────────────────────────────────────────────

    async def analyze_prelaunch(self, token: Dict[str, Any],
                                 founder: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Analyze a pre-launch pump.fun token via Claude API."""
        mint = token.get("mint", "")
        bc   = float(token.get("bonding_curve_pct", 0.0))

        # Skip AI near graduation — quant-only is sufficient
        if bc >= 80.0:
            return self._heuristic_fallback(token)

        # Cache key: mint + bc-bracket (re-analyze every 10% BC change)
        cache_key = f"{mint}:{int(bc / 10) * 10}"
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached["ts"]) < self.cache_ttl:
            return cached["result"]

        if not self._api_key:
            return self._heuristic_fallback(token)

        # Build prompt variables
        txns  = token.get("txns_5m", {})
        ofi_v = float(token.get("order_flow_imbalance", 0.0))
        fd    = founder or {}
        prompt_vars = {
            "symbol":            token.get("symbol", "?"),
            "name":              token.get("name", "?"),
            "bonding_curve_pct": bc,
            "age_minutes":       float(token.get("age_minutes", 1)),
            "velocity":          float(token.get("velocity", 0)),
            "liquidity_usd":     float(token.get("liquidity_usd", 0)),
            "market_cap_usd":    float(token.get("market_cap_usd", 0)),
            "liq_mc_ratio":      float(token.get("liq_mc_ratio", 0)),
            "volume_24h_usd":    float(token.get("volume_24h_usd", 0)),
            "buys":              int(txns.get("buys", 0)),
            "sells":             int(txns.get("sells", 0)),
            "ofi":               ofi_v,
            "quant_score":       float(token.get("quant_metrics", {}).get("total_quant_score", 50)),
            "creator_short":     (token.get("creator") or "unknown")[:16] + "…",
            "founder_rep":       fd.get("rep_score", 100),
            "prev_tokens":       fd.get("prev_token_count", 0),
            "rug_rate":          fd.get("rug_rate", 0.0),
        }

        # Model selection: BC < 30% → deep analysis (opus), else fast (sonnet/opus)
        model = self.deep_model if bc < 30.0 else self.fast_model

        try:
            async with self._semaphore:
                logger.info(f"[LLM] Analyzing {token.get('symbol')} via {model} (BC={bc:.0f}%)")
                raw_text = await self._call_model(
                    model=model,
                    prompt=PRELAUNCH_PROMPT.format(**prompt_vars),
                    max_tokens=400
                )
                if raw_text.startswith("```"):
                    raw_text = raw_text.split("```")[1]
                    if raw_text.startswith("json"):
                        raw_text = raw_text[4:]
                result = json.loads(raw_text)
                self._call_count += 1
                result["source"] = "claude_api"
                logger.debug(f"[LLM] {token.get('symbol')}: {result.get('conviction')} score={result.get('ai_score')}")
        except Exception as e:
            logger.warning(f"[LLM] API error for {token.get('symbol')}: {e}")
            result = self._heuristic_fallback(token)

        result["ai_score"] = int(max(0, min(100, result.get("ai_score", 50))))
        result.setdefault("confidence", 0.85 if result.get("source") == "claude_api" else 0.50)
        result.setdefault("narrative_score", result.get("ai_score", 65))
        result.setdefault("narrative", result.get("narrative_category", "MEME_CULTURE"))

        self._cache[cache_key] = {"result": result, "ts": time.time()}
        return result

    async def analyze_graduated(self, token: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze a graduated DEX token."""
        mint = token.get("mint", "")
        cache_key = f"grad:{mint}"
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached["ts"]) < self.cache_ttl:
            return cached["result"]

        if not self._api_key:
            return self._heuristic_fallback(token)

        txns = token.get("txns_5m", {})
        ofi_v = float(token.get("order_flow_imbalance", 0.0))
        prompt_vars = {
            "symbol":           token.get("symbol", "?"),
            "name":             token.get("name", "?"),
            "dex":              token.get("dex", "raydium"),
            "price_usd":        float(token.get("price_usd", 0)),
            "market_cap_usd":   float(token.get("market_cap_usd", 0)),
            "liquidity_usd":    float(token.get("liquidity_usd", 0)),
            "price_change_24h": float(token.get("price_change_24h", 0)),
            "volume_24h_usd":   float(token.get("volume_24h_usd", 0)),
            "buys":             int(txns.get("buys", 0)),
            "sells":            int(txns.get("sells", 0)),
            "ofi":              ofi_v,
            "quant_score":      float(token.get("quant_metrics", {}).get("total_quant_score", 50)),
        }

        try:
            async with self._semaphore:
                raw_text = await self._call_model(
                    model=self.fast_model,
                    prompt=GRADUATED_PROMPT.format(**prompt_vars),
                    max_tokens=300
                )
                if raw_text.startswith("```"):
                    raw_text = raw_text.split("```")[1]
                    if raw_text.startswith("json"):
                        raw_text = raw_text[4:]
                result = json.loads(raw_text)
                self._call_count += 1
                result["source"] = "claude_api"
        except Exception as e:
            logger.debug(f"[LLM] Graduated analysis error {token.get('symbol')}: {e}")
            result = self._heuristic_fallback(token)

        result["ai_score"] = int(max(0, min(100, result.get("ai_score", 50))))
        result.setdefault("confidence", 0.85 if result.get("source") == "claude_api" else 0.50)
        result.setdefault("narrative_score", result.get("ai_score", 65))
        result.setdefault("narrative", result.get("narrative_category", "MEME_CULTURE"))

        self._cache[cache_key] = {"result": result, "ts": time.time()}
        return result

    async def analyze_token(self, token: Dict[str, Any]) -> Dict[str, Any]:
        """Legacy entry point."""
        stage = token.get("stage", "graduated")
        if stage == "pre_launch":
            return await self.analyze_prelaunch(token)
        return await self.analyze_graduated(token)

    def _heuristic_fallback(self, token: Dict[str, Any]) -> Dict[str, Any]:
        """Fast local fallback when API is unavailable."""
        symbol = str(token.get("symbol", "")).upper()
        name   = str(token.get("name", "")).upper()

        ai_keywords   = ["AI", "AGENT", "CLAUDE", "GPT", "MIND", "QUANT", "BOT", "NEO"]
        meme_keywords = ["DOG", "CAT", "PEPE", "SHIB", "MOON", "PUMP", "APE", "FROG"]

        if any(k in symbol or k in name for k in ai_keywords):
            cat, score, conv = "AI_AGENTS", 72, "BUY"
        elif any(k in symbol or k in name for k in meme_keywords):
            cat, score, conv = "MEME_CULTURE", 64, "NEUTRAL"
        else:
            cat, score, conv = "UTILITY", 55, "NEUTRAL"

        return {
            "narrative_category": cat,
            "conviction":         conv,
            "ai_score":           score,
            "narrative_score":    score,
            "narrative":          cat,
            "risk_flags":         [],
            "reasoning":          "Analisis heuristik lokal — API tidak tersedia.",
            "comparable_tokens":  [],
            "market_phase":       "EARLY",
            "founder_concern":    "NONE",
            "confidence":         0.50,
            "source":             "heuristic",
        }

    @property
    def api_call_count(self) -> int:
        return self._call_count
