import sys
import os
import argparse
import logging

# Force UTF-8 output on Windows to avoid cp1252 emoji crashes
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    os.environ.setdefault("PYTHONUTF8", "1")

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.core.config import load_config
from src.bot import SolanaQuantBot
from src.web.server import DashboardServer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

console = Console()

def main():
    parser = argparse.ArgumentParser(description="SolQuant | Autonomous Solana LP & Memecoin Bot")
    parser.add_argument("--port", type=int, default=12803, help="Web dashboard port (default: 12803)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Web host (default: 127.0.0.1)")
    parser.add_argument("--live", action="store_true", help="Run with real funds (requires private key)")
    args = parser.parse_args()

    config = load_config()
    if args.live:
        if not config.bot.live_adapter_enabled:
            raise SystemExit("Live adapter disabled. Solana Crypto remains paper-only; no transaction was sent.")
        config.bot.paper_trading = False

    if not config.bot.paper_trading and not config.bot.live_adapter_enabled:
        raise SystemExit("Live adapter disabled. Set paper_trading=true; no wallet or transaction was used.")

    mode_label = "[bold red]LIVE TRADING (REAL FUNDS)[/bold red]" if not config.bot.paper_trading else "[bold green]PAPER TRADING (SIMULATION)[/bold green]"

    banner = Panel.fit(
        f"""[bold cyan]SOLQUANT AUTONOMOUS TRADING ENGINE[/bold cyan]
[dim]Meteora DLMM • Raydium CLMM • Pump.fun Quant Screener • LLM Narrative[/dim]

• Mode: {mode_label}
• Web Dashboard: [bold underline blue]http://{args.host}:{args.port}[/bold underline blue]
• Auto Take-Profit: [green]+50%, +100%, +250%[/green]
• Dynamic Trailing Stop: [yellow]Active on +25% profit (12% pullback)[/yellow]
• LLM Framework: [magenta]LLMQuant-Crypto[/magenta]
""",
        title="[bold yellow]⚡ SOLANA QUANT BOT[/bold yellow]",
        border_style="cyan"
    )
    console.print(banner)

    bot = SolanaQuantBot(config)
    server = DashboardServer(bot, host=args.host, port=args.port)

    console.print(f"[bold green]✓[/bold green] Server starting on [underline]http://{args.host}:{args.port}[/underline]... Press Ctrl+C to stop.")
    try:
        server.run()
    except KeyboardInterrupt:
        console.print("\n[yellow]Shutting down gracefully...[/yellow]")

if __name__ == "__main__":
    main()
