import sqlite3
import json
import os
import time
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

class ScanDatabaseRepository:
    """SQLite Database for storing and ranking all scanned Solana tokens."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = Path(__file__).resolve().parent.parent.parent
            data_dir = base_dir / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            self.db_path = str(data_dir / "scans.db")
        else:
            self.db_path = db_path

        self.init_db()
        self.init_trades_table()
        self.init_founder_tables()
        # seed_extended_rankings() removed — live data only

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scanned_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    name TEXT NOT NULL,
                    mint TEXT UNIQUE NOT NULL,
                    dex TEXT NOT NULL,
                    stage TEXT NOT NULL, -- 'pre_launch' or 'graduated'
                    bonding_curve_pct REAL DEFAULT 0.0,
                    age_minutes REAL DEFAULT 0.0,
                    price_usd REAL DEFAULT 0.0,
                    liquidity_usd REAL DEFAULT 0.0,
                    market_cap_usd REAL DEFAULT 0.0,
                    volume_24h_usd REAL DEFAULT 0.0,
                    order_flow_imbalance TEXT DEFAULT '0.00',
                    buys_5m INTEGER DEFAULT 0,
                    sells_5m INTEGER DEFAULT 0,
                    top10_holder_pct REAL DEFAULT 0.0,
                    mint_renounced INTEGER DEFAULT 1,
                    freeze_renounced INTEGER DEFAULT 1,
                    lp_burned_pct REAL DEFAULT 100.0,
                    rugcheck_score INTEGER DEFAULT 0,
                    combined_score REAL NOT NULL,
                    narrative TEXT,
                    scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_stage_score ON scanned_tokens(stage, combined_score DESC);")
            conn.commit()

            # Dynamic migration for hook ikan & completeness audit fields
            migrations = [
                "ALTER TABLE scanned_tokens ADD COLUMN grade TEXT DEFAULT 'B';",
                "ALTER TABLE scanned_tokens ADD COLUMN hook_ikan_detected INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN walet_berpola_detected INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN completeness_score REAL DEFAULT 100.0;",
                "ALTER TABLE scanned_tokens ADD COLUMN has_paper INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN has_website INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN has_community INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN audit_details TEXT DEFAULT '{}';",
                # GMGN enrichment (data layer — read-only signal cache)
                "ALTER TABLE scanned_tokens ADD COLUMN gmgn_enriched INTEGER DEFAULT 0;",
                "ALTER TABLE scanned_tokens ADD COLUMN gmgn_signal_json TEXT DEFAULT '{}';",
                "ALTER TABLE scanned_tokens ADD COLUMN gmgn_updated_at TIMESTAMP;",
            ]
            for mig in migrations:
                try:
                    conn.execute(mig)
                except sqlite3.OperationalError:
                    pass
            # GMGN bot tables
            conn.execute("""
                CREATE TABLE IF NOT EXISTS gmgn_tokens (
                    mint TEXT PRIMARY KEY,
                    symbol TEXT,
                    name TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS gmgn_skill_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    skill_name TEXT,
                    args TEXT,
                    result TEXT,
                    run_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()

    def upsert_token(self, token: Dict[str, Any]):
        """Insert or update a scanned token record"""
        with self.get_connection() as conn:
            txns = token.get("txns_5m", {})
            buys = txns.get("buys", 0) if isinstance(txns, dict) else 0
            sells = txns.get("sells", 0) if isinstance(txns, dict) else 0

            conn.execute("""
                INSERT INTO scanned_tokens (
                    symbol, name, mint, dex, stage,
                    bonding_curve_pct, age_minutes, price_usd,
                    liquidity_usd, market_cap_usd, volume_24h_usd,
                    order_flow_imbalance, buys_5m, sells_5m,
                    top10_holder_pct, mint_renounced, freeze_renounced,
                    lp_burned_pct, rugcheck_score, combined_score,
                    narrative, grade, hook_ikan_detected, walet_berpola_detected,
                    completeness_score, has_paper, has_website, has_community,
                    audit_details, last_updated
                ) VALUES (
                    :symbol, :name, :mint, :dex, :stage,
                    :bonding_curve_pct, :age_minutes, :price_usd,
                    :liquidity_usd, :market_cap_usd, :volume_24h_usd,
                    :order_flow_imbalance, :buys_5m, :sells_5m,
                    :top10_holder_pct, :mint_renounced, :freeze_renounced,
                    :lp_burned_pct, :rugcheck_score, :combined_score,
                    :narrative, :grade, :hook_ikan_detected, :walet_berpola_detected,
                    :completeness_score, :has_paper, :has_website, :has_community,
                    :audit_details, CURRENT_TIMESTAMP
                )
                ON CONFLICT(mint) DO UPDATE SET
                    stage=excluded.stage,
                    bonding_curve_pct=excluded.bonding_curve_pct,
                    age_minutes=excluded.age_minutes,
                    price_usd=excluded.price_usd,
                    liquidity_usd=excluded.liquidity_usd,
                    market_cap_usd=excluded.market_cap_usd,
                    volume_24h_usd=excluded.volume_24h_usd,
                    order_flow_imbalance=excluded.order_flow_imbalance,
                    buys_5m=excluded.buys_5m,
                    sells_5m=excluded.sells_5m,
                    combined_score=excluded.combined_score,
                    grade=excluded.grade,
                    hook_ikan_detected=excluded.hook_ikan_detected,
                    walet_berpola_detected=excluded.walet_berpola_detected,
                    completeness_score=excluded.completeness_score,
                    has_paper=excluded.has_paper,
                    has_website=excluded.has_website,
                    has_community=excluded.has_community,
                    audit_details=excluded.audit_details,
                    last_updated=CURRENT_TIMESTAMP;
            """, {
                "symbol": token.get("symbol"),
                "name": token.get("name"),
                "mint": token.get("mint"),
                "dex": token.get("dex", "pumpfun"),
                "stage": token.get("stage", "pre_launch"),
                "bonding_curve_pct": float(token.get("bonding_curve_pct", 0.0)),
                "age_minutes": float(token.get("age_minutes", 0.0)),
                "price_usd": float(token.get("price_usd", 0.0)),
                "liquidity_usd": float(token.get("liquidity_usd", 0.0)),
                "market_cap_usd": float(token.get("market_cap_usd", 0.0)),
                "volume_24h_usd": float(token.get("volume_24h_usd", 0.0)),
                "order_flow_imbalance": str(token.get("order_flow_imbalance", "+0.00")),
                "buys_5m": buys,
                "sells_5m": sells,
                "top10_holder_pct": float(token.get("top10_holder_pct", 15.0)),
                "mint_renounced": 1 if token.get("mint_renounced", True) else 0,
                "freeze_renounced": 1 if token.get("freeze_renounced", True) else 0,
                "lp_burned_pct": float(token.get("lp_burned_pct", 100.0)),
                "rugcheck_score": int(token.get("rugcheck_score", 100)),
                "combined_score": float(token.get("combined_score", 70.0)),
                "narrative": token.get("narrative", ""),
                "grade": token.get("grade", "B"),
                "hook_ikan_detected": 1 if token.get("hook_ikan_detected") else 0,
                "walet_berpola_detected": 1 if token.get("walet_berpola_detected") else 0,
                "completeness_score": float(token.get("completeness_score", 100.0)),
                "has_paper": 1 if token.get("has_paper") else 0,
                "has_website": 1 if token.get("has_website") else 0,
                "has_community": 1 if token.get("has_community") else 0,
                "audit_details": json.dumps(token.get("hook_details") or token.get("completeness_audit") or {})
            })
            conn.commit()

    def save_gmgn_signals(self, mint: str, signal: Dict[str, Any]):
        """Persist GMGN enrichment signal JSON onto a scanned token."""
        with self.get_connection() as conn:
            conn.execute("""
                UPDATE scanned_tokens
                SET gmgn_enriched=1, gmgn_signal_json=?, gmgn_updated_at=CURRENT_TIMESTAMP
                WHERE mint=?;
            """, (json.dumps(signal, ensure_ascii=False), mint))
            conn.commit()

    def get_gmgn_signals(self, mint: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT gmgn_enriched, gmgn_signal_json FROM scanned_tokens WHERE mint=?;",
                (mint,)
            ).fetchone()
        if not row:
            return None
        enriched = bool(row[0])
        try:
            data = json.loads(row[1]) if row[1] else {}
        except json.JSONDecodeError:
            data = {}
        return {"mint": mint, "enriched": enriched, "signals": data}

    def get_enriched_tokens(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("""
                SELECT mint, symbol, gmgn_enriched, gmgn_signal_json, combined_score, stage
                FROM scanned_tokens
                WHERE gmgn_enriched=1
                ORDER BY gmgn_updated_at DESC
                LIMIT ?;
            """, (limit,)).fetchall()
        out = []
        for r in rows:
            try:
                data = json.loads(r[3]) if r[3] else {}
            except json.JSONDecodeError:
                data = {}
            out.append({
                "mint": r[0], "symbol": r[1], "enriched": bool(r[2]),
                "signals": data, "combined_score": r[4], "stage": r[5],
            })
        return out

    def get_ranked_tokens(self, stage: Optional[str] = None, offset: int = 0, limit: int = 50) -> List[Dict[str, Any]]:
        """Retrieve continuous ranked tokens from the database sorted by combined_score DESC"""
        with self.get_connection() as conn:
            if stage:
                cursor = conn.execute("""
                    SELECT * FROM scanned_tokens
                    WHERE stage = ?
                    ORDER BY combined_score DESC, bonding_curve_pct DESC
                    LIMIT ? OFFSET ?;
                """, (stage, limit, offset))
            else:
                cursor = conn.execute("""
                    SELECT * FROM scanned_tokens
                    ORDER BY combined_score DESC
                    LIMIT ? OFFSET ?;
                """, (limit, offset))

            rows = cursor.fetchall()
            results = []
            for idx, r in enumerate(rows, start=offset + 1):
                d = dict(r)
                d["rank"] = idx
                d["txns_5m"] = {"buys": d["buys_5m"], "sells": d["sells_5m"]}
                results.append(d)
            return results

    def get_all_scanned_count(self, stage: Optional[str] = None) -> int:
        with self.get_connection() as conn:
            if stage:
                cursor = conn.execute("SELECT COUNT(*) FROM scanned_tokens WHERE stage = ?;", (stage,))
            else:
                cursor = conn.execute("SELECT COUNT(*) FROM scanned_tokens;")
            return cursor.fetchone()[0]

    def init_trades_table(self):
        """Create trades table for persistent trade history"""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    mint TEXT,
                    dex TEXT,
                    stage TEXT,
                    entry_price REAL,
                    exit_price REAL,
                    entry_time TIMESTAMP,
                    exit_time TIMESTAMP,
                    sol_invested REAL DEFAULT 0,
                    profit_sol REAL DEFAULT 0,
                    profit_usd REAL DEFAULT 0,
                    pnl_pct REAL DEFAULT 0,
                    sell_type TEXT DEFAULT 'STOP',
                    close_reason TEXT,
                    narrative TEXT,
                    sol_price_at_exit REAL DEFAULT 180.0
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_date ON trades(exit_time);")
            conn.commit()

    def save_trade(self, trade: dict):
        """Persist a closed trade record"""
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO trades (
                    symbol, mint, dex, stage, entry_price, exit_price,
                    entry_time, exit_time, sol_invested, profit_sol, profit_usd,
                    pnl_pct, sell_type, close_reason, narrative, sol_price_at_exit
                ) VALUES (
                    :symbol, :mint, :dex, :stage, :entry_price, :exit_price,
                    :entry_time, :exit_time, :sol_invested, :profit_sol, :profit_usd,
                    :pnl_pct, :sell_type, :close_reason, :narrative, :sol_price_at_exit
                )
            """, {
                "symbol": trade.get("symbol", "UNKNOWN"),
                "mint": trade.get("mint", ""),
                "dex": trade.get("dex", "pumpfun"),
                "stage": trade.get("stage", "graduated"),
                "entry_price": float(trade.get("entry_price", 0)),
                "exit_price": float(trade.get("exit_price", 0)),
                "entry_time": trade.get("entry_time"),
                "exit_time": trade.get("exit_time"),
                "sol_invested": float(trade.get("sol_invested", 0)),
                "profit_sol": float(trade.get("profit_sol", 0)),
                "profit_usd": float(trade.get("profit_usd", 0)),
                "pnl_pct": float(trade.get("pnl_pct", 0)),
                "sell_type": trade.get("sell_type", "STOP"),
                "close_reason": trade.get("close_reason", ""),
                "narrative": trade.get("narrative", ""),
                "sol_price_at_exit": float(trade.get("sol_price_at_exit", 180.0))
            })
            conn.commit()

    def get_daily_pnl(self, days: int = 30) -> list:
        """Return daily PnL aggregated from trades table"""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT
                    date(exit_time) AS trade_date,
                    COUNT(*) AS trade_count,
                    SUM(profit_sol) AS total_profit_sol,
                    SUM(profit_usd) AS total_profit_usd,
                    SUM(CASE WHEN profit_sol > 0 THEN 1 ELSE 0 END) AS wins,
                    SUM(CASE WHEN profit_sol <= 0 THEN 1 ELSE 0 END) AS losses
                FROM trades
                WHERE exit_time >= datetime('now', ? || ' days')
                GROUP BY date(exit_time)
                ORDER BY trade_date DESC;
            """, (f"-{days}",))
            rows = cursor.fetchall()
            return [dict(r) for r in rows]

    def get_trades_for_date(self, date_str: str) -> list:
        """Return all trades for a specific date (YYYY-MM-DD)"""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM trades
                WHERE date(exit_time) = ?
                ORDER BY exit_time DESC;
            """, (date_str,))
            return [dict(r) for r in cursor.fetchall()]

    def get_profit_breakdown(self) -> dict:
        """Aggregate profit totals by sell type"""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT
                    SUM(profit_sol) AS total_profit_sol,
                    SUM(profit_usd) AS total_profit_usd,
                    COUNT(*) AS total_trades,
                    SUM(CASE WHEN profit_sol > 0 THEN 1 ELSE 0 END) AS wins
                FROM trades;
            """)
            row = cursor.fetchone()
            return dict(row) if row else {"total_profit_sol": 0, "total_profit_usd": 0, "total_trades": 0, "wins": 0}

    def init_wallet_trades_table(self):
        """Create wallet_trades table for real on-chain transaction tracking"""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS wallet_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wallet TEXT NOT NULL,
                    signature TEXT UNIQUE NOT NULL,
                    action TEXT NOT NULL,           -- 'BUY' | 'SELL'
                    dex TEXT,
                    mint TEXT,
                    symbol TEXT,
                    sol_amount REAL DEFAULT 0,
                    sol_delta REAL DEFAULT 0,
                    profit_sol REAL DEFAULT 0,
                    profit_usd REAL DEFAULT 0,
                    timestamp INTEGER,
                    date TEXT,
                    time_str TEXT,
                    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_wt_wallet ON wallet_trades(wallet);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_wt_date ON wallet_trades(date);")
            conn.commit()

    def save_real_trade(self, wallet: str, trade: dict):
        """Persist a real on-chain trade (upsert by signature)"""
        self.init_wallet_trades_table()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO wallet_trades (
                    wallet, signature, action, dex, mint, symbol,
                    sol_amount, sol_delta, profit_sol, profit_usd,
                    timestamp, date, time_str
                ) VALUES (
                    :wallet, :signature, :action, :dex, :mint, :symbol,
                    :sol_amount, :sol_delta, :profit_sol, :profit_usd,
                    :timestamp, :date, :time_str
                )
            """, {
                "wallet":     wallet,
                "signature":  trade.get("signature", ""),
                "action":     trade.get("action", "BUY"),
                "dex":        trade.get("dex", ""),
                "mint":       trade.get("mint", ""),
                "symbol":     trade.get("symbol", ""),
                "sol_amount": float(trade.get("sol_amount", 0)),
                "sol_delta":  float(trade.get("sol_delta", 0)),
                "profit_sol": float(trade.get("profit_sol", 0)),
                "profit_usd": float(trade.get("profit_usd", 0)),
                "timestamp":  int(trade.get("timestamp", 0)),
                "date":       trade.get("date", ""),
                "time_str":   trade.get("time_str", ""),
            })
            conn.commit()

    def get_wallet_trades(self, wallet: str, limit: int = 50) -> list:
        """Return recent trades for a wallet address"""
        self.init_wallet_trades_table()
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM wallet_trades
                WHERE wallet = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (wallet, limit))
            return [dict(r) for r in cursor.fetchall()]

    def get_wallet_pnl_summary(self, wallet: str) -> dict:
        """Aggregate P&L for a wallet"""
        self.init_wallet_trades_table()
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT
                    COUNT(*) AS total_trades,
                    SUM(CASE WHEN action='BUY' THEN 1 ELSE 0 END) AS buys,
                    SUM(CASE WHEN action='SELL' THEN 1 ELSE 0 END) AS sells,
                    SUM(CASE WHEN action='SELL' AND profit_sol>0 THEN 1 ELSE 0 END) AS wins,
                    SUM(CASE WHEN action='SELL' THEN profit_sol ELSE 0 END) AS total_profit_sol,
                    SUM(CASE WHEN action='SELL' THEN profit_usd ELSE 0 END) AS total_profit_usd
                FROM wallet_trades WHERE wallet = ?
            """, (wallet,))
            row = cursor.fetchone()
            d = dict(row) if row else {}
            sells = d.get("sells") or 1
            wins  = d.get("wins") or 0
            d["win_rate_pct"] = round(wins / max(sells, 1) * 100, 1)
            return d

    def seed_extended_rankings(self):
        """Seed extended rank records (#11 to #25+) so list continuously extends beyond the top 10"""
        with self.get_connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM scanned_tokens;").fetchone()[0]
            if count >= 30:
                return

        # Pre-Launch Extended (#11 to #25)
        extended_prelaunch = [
            ("ASTRONUT", "Astronaut Squirrel", 21.0, 31.0, 10500, 22.0, "+0.22", 20, 24, 69.5, "Space Rodent Meme"),
            ("SOLPUPPY", "Puppy Solana Coin", 18.5, 34.5, 9800, 23.5, "+0.20", 18, 22, 68.0, "Classic Dog Meme"),
            ("MEMELORD", "Lord of Memes", 16.0, 38.0, 9200, 24.0, "+0.18", 16, 21, 66.5, "Meta Cultural Meme"),
            ("NEOQUANT", "Neural Quant Brain", 14.5, 41.5, 8700, 21.5, "+0.16", 15, 20, 65.0, "Synthetic Intel Spec"),
            ("DOGESOL", "Doge on Solana L1", 13.0, 45.0, 8100, 24.5, "+0.15", 14, 19, 63.5, "Doge Community Fork"),
            ("PEPEQUANT", "Pepe Matrix Terminal", 11.5, 49.0, 7500, 22.8, "+0.13", 13, 18, 62.0, "Pepe Cult Token"),
            ("SOLCHAD", "Giga Chad Solana", 10.0, 52.5, 7100, 25.0, "+0.12", 12, 17, 60.5, "Alpha Lifestyle Meme"),
            ("TURBOAI", "Turbo Neural Engine", 8.5, 56.0, 6600, 23.0, "+0.10", 11, 16, 59.0, "AI Utility Token"),
            ("BABYBONK", "Baby Bonk Solana", 7.2, 60.0, 6200, 24.0, "+0.09", 10, 15, 57.5, "Bonk Legacy Spin-off"),
            ("CYBERCAT", "Cybernetic Kitty Sol", 6.0, 65.0, 5800, 21.0, "+0.08", 9, 14, 56.0, "Futuristic Cyber Feline"),
            ("MATRIXDOG", "Agent Smith Doge", 5.1, 71.0, 5400, 23.5, "+0.07", 8, 13, 54.5, "Sci-Fi Dog Cult"),
            ("SOLKANG", "Quantum Kangaroo", 4.3, 78.0, 5000, 22.0, "+0.06", 7, 12, 53.0, "Australian Animal Meta"),
            ("NINJASOL", "Shadow Ninja Meme", 3.5, 85.0, 4600, 24.5, "+0.05", 6, 11, 51.5, "Gaming Clan Token"),
            ("SPEEDSOL", "Mach Speed Solana", 2.8, 92.0, 4200, 25.0, "+0.04", 5, 10, 50.0, "TPS Speed Speculation"),
            ("ZEROONE", "Binary Code Meme", 2.0, 99.0, 3900, 23.0, "+0.03", 4, 9, 48.5, "Abstract Digital Token")
        ]

        for sym, name, curve, age, liq, top10, ofi, buys, sells, score, narrative in extended_prelaunch:
            self.upsert_token({
                "symbol": sym,
                "name": name,
                "mint": f"{sym.lower()}...{int(age * 100)}sol",
                "dex": "pumpfun",
                "stage": "pre_launch",
                "bonding_curve_pct": curve,
                "age_minutes": age,
                "price_usd": round(0.00001 + (curve / 100.0) * 0.001, 7),
                "liquidity_usd": liq,
                "market_cap_usd": round(liq * 2.5, 2),
                "volume_24h_usd": round(liq * 3.5, 2),
                "order_flow_imbalance": ofi,
                "txns_5m": {"buys": buys, "sells": sells},
                "top10_holder_pct": top10,
                "mint_renounced": True,
                "freeze_renounced": True,
                "lp_burned_pct": 100.0,
                "rugcheck_score": int(top10 * 10),
                "combined_score": score,
                "narrative": narrative
            })

        # Graduated Extended (#11 to #25)
        extended_graduated = [
            ("SAMO", "Samoyedcoin", "raydium", 0.0092, 45000000, 1800000, "+0.35", 58, 48, 77.0, "Original Solana Dog Heritage"),
            ("BERN", "Bernese Mountain Dog", "meteora", 0.0018, 18000000, 850000, "+0.32", 45, 40, 75.5, "Mountain Canine Meta"),
            ("CHEEMS", "Cheems Solana", "raydium", 0.00034, 14000000, 680000, "+0.30", 42, 38, 74.0, "Viral Meme Classic"),
            ("SILLY", "Silly Dragon", "raydium", 0.015, 15000000, 720000, "+0.28", 39, 36, 72.5, "Anatoly Dragon Legacy"),
            ("MYRO", "Myro Dog", "raydium", 0.065, 65000000, 1950000, "+0.26", 36, 35, 71.0, "Raj Dog Cultural Meme"),
            ("WEN", "Wen Cat Token", "meteora", 0.000085, 85000000, 2400000, "+0.24", 34, 33, 69.5, "Fractional NFT Token"),
            ("PONKE", "Ponke Monkey", "raydium", 0.38, 190000000, 3100000, "+0.22", 32, 31, 68.0, "Degenerate Primate Brand"),
            ("RETARDIO", "Retardio Sol", "raydium", 0.12, 120000000, 1800000, "+0.20", 30, 30, 66.5, "Underground Cult Movement"),
            ("GME", "GameStop Solana", "raydium", 0.0045, 31000000, 950000, "+0.18", 28, 29, 65.0, "Retail Financial Movement"),
            ("BOME", "Book of Meme", "raydium", 0.0072, 490000000, 6800000, "+0.16", 26, 28, 63.5, "Darkfarms Immortal Meme"),
            ("SLERF", "Slerf Sloth", "raydium", 0.18, 90000000, 1400000, "+0.14", 24, 27, 62.0, "Accidental Burn Legend"),
            ("TREMP", "Donald Tremp", "raydium", 0.085, 8500000, 450000, "+0.12", 22, 26, 60.5, "PolitiFi Satire Narrative"),
            ("BODEN", "Jeo Boden", "raydium", 0.0042, 4200000, 280000, "+0.10", 20, 25, 59.0, "PolitiFi Satire Narrative"),
            ("MOTHER", "Mother Iggy Sol", "raydium", 0.045, 45000000, 1200000, "+0.08", 18, 24, 57.5, "Celebrity Launch Meta"),
            ("HARAMBE", "Harambe Solana", "meteora", 0.022, 22000000, 620000, "+0.06", 16, 23, 56.0, "Gorilla Memorial Coin")
        ]

        for sym, name, dex, price, mc, vol24h, ofi, buys, sells, score, narrative in extended_graduated:
            self.upsert_token({
                "symbol": sym,
                "name": name,
                "mint": f"{sym.lower()}...{int(mc % 9999)}sol",
                "dex": dex,
                "stage": "graduated",
                "bonding_curve_pct": 100.0,
                "age_minutes": 1440.0,
                "price_usd": price,
                "liquidity_usd": round(mc * 0.12, 2),
                "market_cap_usd": mc,
                "volume_24h_usd": vol24h,
                "order_flow_imbalance": ofi,
                "txns_5m": {"buys": buys, "sells": sells},
                "top10_holder_pct": 14.5,
                "mint_renounced": True,
                "freeze_renounced": True,
                "lp_burned_pct": 100.0,
                "rugcheck_score": 90,
                "combined_score": score,
                "narrative": narrative
            })

    def init_founder_tables(self):
        """Create tables for founder wallet profiles and coordinated clusters."""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS founder_profiles (
                    creator TEXT PRIMARY KEY,
                    rep_score INTEGER DEFAULT 80,
                    prev_token_count INTEGER DEFAULT 0,
                    rug_count INTEGER DEFAULT 0,
                    rug_rate REAL DEFAULT 0.0,
                    is_serial_rugger INTEGER DEFAULT 0,
                    risk_level TEXT DEFAULT 'LOW',
                    risk_penalty REAL DEFAULT 0.0,
                    previous_mints TEXT DEFAULT '[]',
                    dead_mints TEXT DEFAULT '[]',
                    details TEXT,
                    updated_at INTEGER
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS wallet_clusters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    creator TEXT NOT NULL,
                    buyer_wallet TEXT NOT NULL,
                    mint TEXT NOT NULL,
                    first_seen INTEGER,
                    UNIQUE(creator, buyer_wallet, mint)
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_wc_creator ON wallet_clusters(creator);")
            conn.commit()

    def save_founder_profile(self, profile: Dict[str, Any]):
        """Upsert founder reputation profile."""
        self.init_founder_tables()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO founder_profiles (
                    creator, rep_score, prev_token_count, rug_count,
                    rug_rate, is_serial_rugger, risk_level, risk_penalty,
                    previous_mints, dead_mints, details, updated_at
                ) VALUES (
                    :creator, :rep_score, :prev_token_count, :rug_count,
                    :rug_rate, :is_serial_rugger, :risk_level, :risk_penalty,
                    :previous_mints, :dead_mints, :details, :updated_at
                )
                ON CONFLICT(creator) DO UPDATE SET
                    rep_score = excluded.rep_score,
                    prev_token_count = excluded.prev_token_count,
                    rug_count = excluded.rug_count,
                    rug_rate = excluded.rug_rate,
                    is_serial_rugger = excluded.is_serial_rugger,
                    risk_level = excluded.risk_level,
                    risk_penalty = excluded.risk_penalty,
                    previous_mints = excluded.previous_mints,
                    dead_mints = excluded.dead_mints,
                    details = excluded.details,
                    updated_at = excluded.updated_at;
            """, {
                "creator":          profile.get("creator", ""),
                "rep_score":        int(profile.get("rep_score", 80)),
                "prev_token_count": int(profile.get("prev_token_count", 0)),
                "rug_count":        int(profile.get("rug_count", 0)),
                "rug_rate":         float(profile.get("rug_rate", 0.0)),
                "is_serial_rugger": 1 if profile.get("is_serial_rugger") else 0,
                "risk_level":       profile.get("risk_level", "LOW"),
                "risk_penalty":     float(profile.get("risk_penalty", 0.0)),
                "previous_mints":   json.dumps(profile.get("previous_mints", [])),
                "dead_mints":       json.dumps(profile.get("dead_mints", [])),
                "details":          profile.get("details", ""),
                "updated_at":       int(profile.get("updated_at", time.time())),
            })
            conn.commit()

    def get_founder_profile(self, creator: str) -> Optional[Dict[str, Any]]:
        """Retrieve stored founder profile if present."""
        self.init_founder_tables()
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM founder_profiles WHERE creator = ?;", (creator,))
            row = cursor.fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_serial_rugger"] = bool(d.get("is_serial_rugger"))
            try:
                d["previous_mints"] = json.loads(d.get("previous_mints", "[]"))
                d["dead_mints"] = json.loads(d.get("dead_mints", "[]"))
            except Exception:
                d["previous_mints"] = []
                d["dead_mints"] = []
            return d

    def save_cluster_buyers(self, creator: str, mint: str, buyers: List[str]):
        """Record early buyer wallets associated with this creator and mint."""
        self.init_founder_tables()
        now = int(time.time())
        with self.get_connection() as conn:
            for b in buyers:
                if b and len(b) >= 32:
                    conn.execute("""
                        INSERT OR IGNORE INTO wallet_clusters (creator, buyer_wallet, mint, first_seen)
                        VALUES (?, ?, ?, ?);
                    """, (creator, b, mint, now))
            conn.commit()

    def get_cluster_overlap(self, creator: str, current_buyers: List[str]) -> List[str]:
        """Find how many current buyers were also buyers in past tokens of this creator."""
        if not creator or not current_buyers:
            return []
        self.init_founder_tables()
        placeholders = ",".join("?" * len(current_buyers))
        with self.get_connection() as conn:
            cursor = conn.execute(f"""
                SELECT DISTINCT buyer_wallet FROM wallet_clusters
                WHERE creator = ? AND buyer_wallet IN ({placeholders});
            """, [creator] + current_buyers)
            rows = cursor.fetchall()
            return [r[0] for r in rows]

    # ── Inspector Traders Table ──────────────────────────────────────────────

    def init_inspector_traders_table(self):
        """Create inspector_traders table for smart wallet screening."""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS inspector_traders (
                    wallet TEXT PRIMARY KEY,
                    tag TEXT DEFAULT 'SMART ACCUMULATOR',
                    total_pnl_usd REAL DEFAULT 0.0,
                    total_pnl_sol REAL DEFAULT 0.0,
                    win_rate_pct REAL DEFAULT 0.0,
                    total_trades INTEGER DEFAULT 0,
                    avg_entry_mc REAL DEFAULT 0.0,
                    avg_multiplier REAL DEFAULT 1.0,
                    early_entry_score REAL DEFAULT 0.0,
                    smart_score INTEGER DEFAULT 0,
                    best_tokens_json TEXT DEFAULT '[]',
                    is_followed INTEGER DEFAULT 0,
                    is_copy_active INTEGER DEFAULT 0,
                    last_active INTEGER DEFAULT 0,
                    updated_at INTEGER DEFAULT 0
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_it_score ON inspector_traders(smart_score DESC);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_it_pnl ON inspector_traders(total_pnl_usd DESC);")
            # Migrations for columns added after initial creation
            for _mig in [
                "ALTER TABLE inspector_traders ADD COLUMN copy_amount_sol REAL DEFAULT 0.1;",
                "ALTER TABLE inspector_traders ADD COLUMN category TEXT DEFAULT 'DEX SNIPER';",
                "ALTER TABLE inspector_traders ADD COLUMN category_icon TEXT DEFAULT '🎯';",
            ]:
                try:
                    conn.execute(_mig)
                except Exception:
                    pass
            conn.commit()

    def upsert_inspector_trader(self, profile: dict):
        """Insert or update an inspector trader profile."""
        self.init_inspector_traders_table()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO inspector_traders (
                    wallet, tag, total_pnl_usd, total_pnl_sol, win_rate_pct,
                    total_trades, avg_entry_mc, avg_multiplier, early_entry_score,
                    smart_score, best_tokens_json, is_followed, is_copy_active,
                    last_active, updated_at
                ) VALUES (
                    :wallet, :tag, :total_pnl_usd, :total_pnl_sol, :win_rate_pct,
                    :total_trades, :avg_entry_mc, :avg_multiplier, :early_entry_score,
                    :smart_score, :best_tokens_json, :is_followed, :is_copy_active,
                    :last_active, :updated_at
                )
                ON CONFLICT(wallet) DO UPDATE SET
                    tag=excluded.tag,
                    total_pnl_usd=excluded.total_pnl_usd,
                    total_pnl_sol=excluded.total_pnl_sol,
                    win_rate_pct=excluded.win_rate_pct,
                    total_trades=excluded.total_trades,
                    avg_entry_mc=excluded.avg_entry_mc,
                    avg_multiplier=excluded.avg_multiplier,
                    early_entry_score=excluded.early_entry_score,
                    smart_score=excluded.smart_score,
                    best_tokens_json=excluded.best_tokens_json,
                    is_followed=excluded.is_followed,
                    is_copy_active=excluded.is_copy_active,
                    last_active=excluded.last_active,
                    updated_at=excluded.updated_at;
            """, {
                "wallet":            profile.get("wallet", ""),
                "tag":               profile.get("tag", "SMART ACCUMULATOR"),
                "total_pnl_usd":     float(profile.get("total_pnl_usd", 0)),
                "total_pnl_sol":     float(profile.get("total_pnl_sol", 0)),
                "win_rate_pct":      float(profile.get("win_rate_pct", 0)),
                "total_trades":      int(profile.get("total_trades", 0)),
                "avg_entry_mc":      float(profile.get("avg_entry_mc", 0)),
                "avg_multiplier":    float(profile.get("avg_multiplier", 1.0)),
                "early_entry_score": float(profile.get("early_entry_score", 0)),
                "smart_score":       int(profile.get("smart_score", 0)),
                "best_tokens_json":  json.dumps(profile.get("best_tokens", [])),
                "is_followed":       1 if profile.get("is_followed") else 0,
                "is_copy_active":    1 if profile.get("is_copy_active") else 0,
                "last_active":       int(profile.get("last_active", 0)),
                "updated_at":        int(profile.get("updated_at", time.time())),
            })
            conn.commit()

    def get_inspector_traders(
        self,
        min_pnl: float = 0.0,
        min_winrate: float = 0.0,
        tag_filter: str = None,
        followed_only: bool = False,
        sort_by: str = "smart_score",
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Query inspector traders with optional filters."""
        self.init_inspector_traders_table()
        allowed_sorts = {
            "smart_score":    "smart_score DESC",
            "total_pnl_usd":  "total_pnl_usd DESC",
            "win_rate_pct":   "win_rate_pct DESC",
            "avg_multiplier": "avg_multiplier DESC",
            "last_active":    "last_active DESC",
        }
        order_clause = allowed_sorts.get(sort_by, "smart_score DESC")
        conditions = ["1=1"]
        params: list = []
        if min_pnl > 0:
            conditions.append("total_pnl_usd >= ?")
            params.append(min_pnl)
        if min_winrate > 0:
            conditions.append("win_rate_pct >= ?")
            params.append(min_winrate)
        if tag_filter:
            conditions.append("tag = ?")
            params.append(tag_filter)
        if followed_only:
            conditions.append("is_followed = 1")
        params += [limit, offset]
        where = " AND ".join(conditions)
        with self.get_connection() as conn:
            cursor = conn.execute(
                f"SELECT * FROM inspector_traders WHERE {where} ORDER BY {order_clause} LIMIT ? OFFSET ?;",
                params
            )
            rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["best_tokens"] = json.loads(d.get("best_tokens_json") or "[]")
            except Exception:
                d["best_tokens"] = []
            d["is_followed"]    = bool(d.get("is_followed"))
            d["is_copy_active"] = bool(d.get("is_copy_active"))
            result.append(d)
        return result

    def get_inspector_trader(self, wallet: str) -> Optional[Dict[str, Any]]:
        """Get a single inspector trader by wallet address."""
        self.init_inspector_traders_table()
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM inspector_traders WHERE wallet = ?;", (wallet,))
            row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["best_tokens"] = json.loads(d.get("best_tokens_json") or "[]")
        except Exception:
            d["best_tokens"] = []
        d["is_followed"]    = bool(d.get("is_followed"))
        d["is_copy_active"] = bool(d.get("is_copy_active"))
        return d

    def toggle_inspector_trader_follow(self, wallet: str, new_state: bool):
        """Set is_followed for a wallet."""
        self.init_inspector_traders_table()
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE inspector_traders SET is_followed=?, updated_at=? WHERE wallet=?;",
                (1 if new_state else 0, int(time.time()), wallet)
            )
            conn.commit()

    def toggle_inspector_trader_copy(self, wallet: str, new_state: bool, amount_sol: float = 0.10):
        """Set is_copy_active + copy_amount_sol for a wallet."""
        self.init_inspector_traders_table()
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE inspector_traders SET is_copy_active=?, copy_amount_sol=?, updated_at=? WHERE wallet=?;",
                (1 if new_state else 0, amount_sol, int(time.time()), wallet)
            )
            conn.commit()

    def get_inspector_traders_stats(self) -> Dict[str, Any]:
        """Return summary statistics for the Inspector tab header cards."""
        self.init_inspector_traders_table()
        with self.get_connection() as conn:
            row = conn.execute("""
                SELECT
                    COUNT(*) as total_wallets,
                    AVG(win_rate_pct) as avg_win_rate,
                    MAX(total_pnl_usd) as top_pnl,
                    SUM(is_followed) as watchlist_count
                FROM inspector_traders;
            """).fetchone()
        if not row:
            return {"total_wallets": 0, "avg_win_rate": 0, "top_pnl": 0, "watchlist_count": 0}
        return dict(row)
