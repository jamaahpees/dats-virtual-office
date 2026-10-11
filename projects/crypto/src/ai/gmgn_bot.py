"""GMGN Meme-Coin AI Bot service.

Loads the external GMGNAI/gmgn-skills package (installed via
`npx skills add GMGNAI/gmgn-skills`) and exposes a thin query/execution API.
All GMGN data is kept separate from the Quant engine.

Skill execution is wired to the real `gmgn-cli` binary (configured via
`gmgn-cli config --apply <API_KEY>`, which writes GMGN_API_KEY +
GMGN_PRIVATE_KEY + keypair.pem to ~/.config/gmgn/.env).
"""
import json
import logging
import os
import shlex
import shutil
import subprocess
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Where `npx skills add GMGNAI/gmgn-skills` clones the repo
SKILLS_DIRS = [
    os.path.join(os.path.dirname(__file__), "..", "..", ".agents", "skills"),
    os.path.join(os.path.expanduser("~"), ".claude", "projects", ".agents", "skills"),
]

# Skill dir -> default gmgn-cli command to run when no explicit command is given.
SKILL_DEFAULT_CMD = {
    "gmgn-token":            "token info",
    "gmgn-token-buy":        "market search",
    "gmgn-contract-dd":      "token security",
    "gmgn-heat-rank":        "market trending",
    "gmgn-market":           "market trending",
    "gmgn-kline-pattern":    "market kline",
    "gmgn-narrative":        "token info",
    "gmgn-holder-analysis":  "token holders",
    "gmgn-dev-score":        "portfolio activity",
    "gmgn-portfolio":        "portfolio info",
    "gmgn-wallet-analysis":  "portfolio holdings",
    "gmgn-track":            "track follow-wallet",
    "gmgn-cooking":          "cooking stats",
    "gmgn-swap":             "swap",
    "gmgn-holder-analysis":  "token holders",
}


class GMGNBot:
    """Registry + executor for GMGN meme-coin skills via the real gmgn-cli."""

    def __init__(self, skills_dir: Optional[str] = None, cli: Optional[str] = None):
        self.skills_dir = skills_dir or self._find_skills_dir()
        self.cli = cli or shutil.which("gmgn-cli") or "gmgn-cli"
        self._skills: List[Dict[str, Any]] = []
        self.reload()
        if not shutil.which(self.cli):
            logger.warning("[GMGN] gmgn-cli not found on PATH — skill execution disabled")

    # ── Skill registry ────────────────────────────────────────────────────────

    def _find_skills_dir(self) -> Optional[str]:
        for d in SKILLS_DIRS:
            cand = os.path.abspath(d)
            if os.path.isdir(cand):
                return cand
        return None

    def reload(self):
        self._skills = []
        if not self.skills_dir or not os.path.isdir(self.skills_dir):
            logger.warning(f"[GMGN] skills dir not found: {self.skills_dir}")
            return
        for entry in sorted(os.listdir(self.skills_dir)):
            if entry.startswith("gmgn-") and os.path.isdir(os.path.join(self.skills_dir, entry)):
                skill_md = os.path.join(self.skills_dir, entry, "SKILL.md")
                if not os.path.isfile(skill_md):
                    continue
                desc = self._read_description(skill_md)
                self._skills.append({
                    "name": entry,
                    "cmd": SKILL_DEFAULT_CMD.get(entry, entry.replace("gmgn-", "")),
                    "path": skill_md,
                    "description": desc,
                })
        logger.info(f"[GMGN] loaded {len(self._skills)} skills from {self.skills_dir}")

    def _read_description(self, path) -> str:
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.lower().startswith("description:"):
                        return line[len("description:"):].strip()
                    if not line:
                        break
        except Exception:
            pass
        return ""

    # ── Public API ────────────────────────────────────────────────────────────

    def list_skills(self) -> List[Dict[str, Any]]:
        return self._skills

    def has_skill(self, name: str) -> bool:
        return any(s["name"] == name for s in self._skills)

    def configured(self) -> bool:
        """True when GMGN_API_KEY is resolvable (env or ~/.config/gmgn/.env)."""
        if os.environ.get("GMGN_API_KEY"):
            return True
        env = os.path.join(os.path.expanduser("~"), ".config", "gmgn", ".env")
        try:
            return bool(open(env, encoding="utf-8").read().startswith("GMGN_API_KEY"))
        except Exception:
            return False

    def run_skill(self, name: str, args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute a GMGN skill against the real gmgn-cli and return parsed JSON."""
        args = args or {}
        if not self.has_skill(name):
            raise RuntimeError(f"Unknown GMGN skill: {name}")
        skill = next(s for s in self._skills if s["name"] == name)
        if not self.configured():
            raise RuntimeError(
                "GMGN_API_KEY belum dikonfigurasi. Jalankan `gmgn-cli config` lalu "
                "`gmgn-cli config --apply <KEY>` untuk menyambungkan.")
        log_args = {k: ("…" if k in ("private_key", "password", "key") else v)
                    for k, v in args.items() if not str(k).startswith("_")}
        logger.info(f"[GMGN] run_skill {name} cmd={skill['cmd']} args={log_args}")

        # Build the CLI command.
        cmd_args = self._build_command(skill["cmd"], args)
        raw = "--raw" in cmd_args or bool(args.get("raw"))
        argv = [self.cli] + cmd_args
        logger.debug(f"[GMGN] exec: {' '.join(argv)}")

        try:
            proc = subprocess.run(
                argv, capture_output=True, text=True, timeout=60,
                encoding="utf-8", errors="replace",
            )
        except FileNotFoundError:
            raise RuntimeError("gmgn-cli tidak ditemukan. Install: npm install -g gmgn-cli")
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"gmgn-cli timeout (>60s) untuk {name}")

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            # 429 rate-limit — surface the reset time from the message.
            if "RATE_LIMIT" in err or "429" in err:
                raise RuntimeError(f"GMGN rate-limit: {err[:300]}")
            raise RuntimeError(f"gmgn-cli gagal (exit {proc.returncode}): {err[:300]}")

        out = proc.stdout.strip()
        return {
            "skill": name,
            "status": "ok",
            "raw": out,
            "json": self._try_parse_json(out),
            "cmd": " ".join(argv),
        }

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _build_command(self, cmd: str, args: Dict[str, Any]) -> List[str]:
        """Turn a skill's default command + args dict into gmgn-cli argv.

        Args may carry:
          - `chain`  → --chain
          - `address`/`mint`/`token`/`wallet` → --address / --wallet / --from
          - `command` → explicit full CLI args string (overrides everything).
          - `raw`     → append --raw for single-line JSON.
        """
        if args.get("command"):
            argv = shlex.split(args["command"])
            if args.get("raw"):
                argv.append("--raw")
            return argv

        argv = shlex.split(cmd)

        aliases = {
            "chain": "--chain", "symbol": "--symbol", "limit": "--limit",
            "interval": "--interval", "order_by": "--order-by",
            "max_results": "--max-results", "max_results_str": "--max-results",
            "count": "--count", "side": "--side", "from": "--from",
            "to": "--to", "amount": "--amount", "slippage": "--slippage",
            "input_token": "--input-token", "output_token": "--output-token",
            "amount_usd": "--amount-usd", "amount_sol": "--amount-sol",
            "name": "--name", "query": "-q", "q": "-q",
        }
        # position-sensitive remap: address → --address, wallet → --wallet
        pos_aliases = {
            "address": "--address", "mint": "--address", "CA": "--address",
            "wallet": "--wallet", "contract": "--address",
        }

        # first, any explicit CLI-style full args passed in one string
        for key in ("address", "mint", "wallet", "token_addr", "ca"):
            if args.get(key):
                flag = pos_aliases.get(key, "--address")
                argv += [flag, str(args[key])]
                break  # only one positional-ish address/wallet at a time

        for key, flag in aliases.items():
            val = args.get(key)
            if val is not None and val != "":
                argv += [flag, str(val)]

        if args.get("query"):
            argv += ["-q", str(args["query"])]
        if args.get("raw"):
            argv += ["--raw"]
        return argv

    @staticmethod
    def _try_parse_json(text: str) -> Any:
        if not text:
            return None
        try:
            return json.loads(text)
        except Exception:
            # CLI may emit diagnostics or a single-line array; try stripping
            # a leading "json" fence.
            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.strip()
                try:
                    return json.loads(cleaned)
                except Exception:
                    return None
            return None