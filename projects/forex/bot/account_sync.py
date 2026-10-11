"""Sinkronisasi Data Akun Real/Demo MT5 ke Database SQLite dan Dashboard.

Tanggung jawab:
  1. Membaca data akun live dari MT5: balance, equity, margin, free margin, floating P/L.
  2. Membaca seluruh posisi terbuka (open positions) beserta SL, TP, profit, magic number.
  3. Membaca riwayat deal hari ini (closed trades P/L, komisi, swap).
  4. Menyimpan snapshot & riwayat ke SQLite `logs/account_sync.db`.
  5. Menghasilkan cache JSON `logs/account_summary.json` untuk konsumsi cepat dashboard.

Jalankan langsung untuk tes sinkronisasi:
    .venv\\Scripts\\python.exe bot\\account_sync.py
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5

from bot.config import SYMBOL
from bot.mt5_client import connect, load_credentials, get_account_summary

DB_PATH = ROOT / "logs" / "account_sync.db"
DB_PATH_XAU = ROOT / "logs" / "account_sync_xau.db"
DB_PATH_BTC = ROOT / "logs" / "account_sync_btc.db"

JSON_CACHE_PATH = ROOT / "logs" / "account_summary.json"
JSON_CACHE_PATH_XAU = ROOT / "logs" / "account_summary_xau.json"
JSON_CACHE_PATH_BTC = ROOT / "logs" / "account_summary_btc.json"


def get_account_sync_db_path(symbol: str | None = None) -> Path:
    """Kembalikan path database account_sync sesuai simbol instrumen.

    - "BTCUSDm" / "btc" -> logs/account_sync_btc.db
    - "XAUUSDm" / "xau" -> logs/account_sync_xau.db
    - None -> logs/account_sync.db (gabungan portofolio)
    """
    if not symbol:
        return DB_PATH
    sym = symbol.upper()
    if "BTC" in sym:
        return DB_PATH_BTC
    if "XAU" in sym:
        return DB_PATH_XAU
    return DB_PATH


def get_account_summary_json_path(symbol: str | None = None) -> Path:
    """Kembalikan path cache JSON account_summary sesuai simbol instrumen."""
    if not symbol:
        return JSON_CACHE_PATH
    sym = symbol.upper()
    if "BTC" in sym:
        return JSON_CACHE_PATH_BTC
    if "XAU" in sym:
        return JSON_CACHE_PATH_XAU
    return JSON_CACHE_PATH

# Nama berkas pernyataan manual AutoTrading. Keberadaan + isi "1"/"0"
# (bukan flag mentah MT5 yang tak sinkron) jadi KEBENARAN toolbar.
MANUAL_FLAG_FILENAME = "algo_manual.flag"


def algo_manual_flag_path() -> Path:
    """Lokasi berkas flag manual yang PERSISTEN lintas run.

    Saat frozen (PyInstaller onefile), `__file__` ada di folder temp _MEIPASS
    yang dihapus saat keluar — tulis di folder exe (sama dgn `dist/logs`).
    GUI dan `sync_account_data` memakai helper yang sama agar baca/tulis akur.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "logs" / MANUAL_FLAG_FILENAME
    return ROOT / "logs" / MANUAL_FLAG_FILENAME


def classify_trade_maker(magic: int) -> dict[str, Any]:
    """Klasifikasikan apakah order/posisi dibuat oleh User Manual atau Bot runner.

    magic == 0 atau magic tidak terdaftar pada bot runner => 'user_manual' (👤 USER MANUAL).
    magic bot (2026xxxx) => 'bot' (🤖 BOT: {runner_id}).
    """
    from bot.config import STYLE_PRESETS, generate_magic
    from bot.synthesis import MODES

    bot_map: dict[int, str] = {}
    for style_name in STYLE_PRESETS:
        for mode in MODES:
            m = generate_magic(style=style_name, mode=mode)
            bot_map[m] = f"{style_name}_{mode}"

    # Runner pola / custom runner
    for mode in MODES:
        m = generate_magic(style="scalping_pola", mode=mode)
        bot_map[m] = "scalping_pola" if mode == "gate" else f"scalping_pola_{mode}"

    # Runner BTC (simbol kedua) — blok magic 2027xxxx, label berprefix btc_.
    for style_name in STYLE_PRESETS:
        for mode in MODES:
            m = generate_magic(style=style_name, mode=mode, symbol="BTCUSDm")
            bot_map[m] = f"btc_{style_name}_{mode}"
    for mode in MODES:
        m = generate_magic(style="scalping_pola", mode=mode, symbol="BTCUSDm")
        bot_map[m] = "btc_scalping_pola" if mode == "gate" else f"btc_scalping_pola_{mode}"

    magic_int = int(magic) if magic is not None else 0
    if magic_int == 0 or magic_int not in bot_map:
        return {
            "maker_type": "user_manual",
            "is_manual": True,
            "maker_label": "👤 USER MANUAL",
            "runner_id": None,
            "badge_class": "badge-manual",
        }

    r_id = bot_map[magic_int]
    return {
        "maker_type": "bot",
        "is_manual": False,
        "maker_label": f"🤖 BOT: {r_id}",
        "runner_id": r_id,
        "badge_class": "badge-bot",
    }


def compute_position_rr_metrics(
    type_name: str,
    price_open: float,
    price_current: float,
    sl: float,
    tp: float,
    volume: float,
    price_unit_value: float | None = None,
    symbol: str = "XAUUSDm",
    contract_size: float | None = None,   # back-compat: dipetakan ke price_unit
) -> dict[str, Any]:
    """Hitung metrik Risk:Reward, target nominal dolar, dan progress menuju TP.

    Estimasi PnL memakai nilai uang pergerakan harga 1,0 untuk 1 lot
    (``price_unit_value``). Default 100 = XAUUSDm standard (contract 100 oz);
    di akun cent angka ini sekitar 10x lebih kecil, jadi est_sl_loss/est_tp_profit
    otomatis diskalakan sen dolar bila profil aktif diberitahukan.

    ``contract_size`` (nama lama) diterima untuk kompatibilitas panggilan lama;
    tidak perlu diisi lagi — lebih jauh profil akun yang menentukan.
    """
    if price_unit_value is None and contract_size is not None:
        price_unit_value = contract_size
    sl_dist = abs(price_open - sl) if sl > 0 else 0.0
    tp_dist = abs(tp - price_open) if tp > 0 else 0.0

    if price_unit_value is None:
        from bot.account_profiles import price_unit_value as _puv

        price_unit_value = _puv(symbol=symbol, default=100.0)

    # Estimasi: PnL = jarak_harga * nilai_uang_per_unit_harga * volume
    est_sl_loss = round(sl_dist * price_unit_value * volume, 2) if sl > 0 else None
    est_tp_profit = round(tp_dist * price_unit_value * volume, 2) if tp > 0 else None

    if sl_dist > 0 and tp_dist > 0:
        ratio_val = tp_dist / sl_dist
        rr_str = f"1:{ratio_val:.2f}"
    elif tp_dist > 0:
        rr_str = "1:2.00 (Bawaan)"
    else:
        rr_str = "—"

    # Progress ke TP (%)
    progress_tp = 0.0
    if tp > 0 and tp_dist > 0:
        if type_name == "BUY":
            travel = price_current - price_open
        else:
            travel = price_open - price_current
        progress_tp = max(-100.0, min(150.0, round((travel / tp_dist) * 100.0, 1)))

    return {
        "sl_dist": round(sl_dist, 3),
        "tp_dist": round(tp_dist, 3),
        "est_sl_loss": est_sl_loss,
        "est_tp_profit": est_tp_profit,
        "rr_str": rr_str,
        "progress_tp_pct": progress_tp,
    }


def enrich_closed_deals_with_ai(closed_deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tempelkan konteks keputusan AI ke tiap deal (IN & OUT).

    Sumber: `ai_decision_logs` (via get_recent_ai_decisions) yang di-key oleh
    ticket posisi. Deal IN membawa ticket sama seperti dipakai AI saat order;
    deal OUT dari posisi yang sama mewarisi konteks via position_id agar baris
    penutupan pun punya alasan lengkap (analisis ex-post).

    Field yang ditambahkan (None bila tidak ada keputusan AI yang cocok):
      ai_open_code, ai_direction, ai_confidence_pct, ai_summary, ai_comment,
      ai_source, ai_ticket, ai_time.
    """
    try:
        from bot.ai_advisor import get_recent_ai_decisions
        by_ticket: dict[int, dict[str, Any]] = {}
        for rec in get_recent_ai_decisions(limit=200):
            tk = rec.get("ticket")
            if tk is None:
                continue
            by_ticket[int(tk)] = rec

        # Indeks posisi: carry konteks IN → OUT via position_id.
        # Deal IN punya ticket yang cocok with by_ticket; posisi itu lalu
        # mewarisi (position_id) ke deal OUT dari posisi yang sama.
        ctx_by_position: dict[int, dict[str, Any]] = {}
        for d in closed_deals:
            tk = int(d.get("ticket", 0))
            pid = int(d.get("position_id", 0))
            if tk in by_ticket and pid:
                ctx_by_position.setdefault(pid, by_ticket[tk])

        for d in closed_deals:
            tk = int(d.get("ticket", 0))
            ctx = by_ticket.get(tk)
            if ctx is None:
                pid = int(d.get("position_id", 0))
                ctx = ctx_by_position.get(pid)
            d["ai_open_code"] = ctx.get("open_code") if ctx else None
            d["ai_direction"] = ctx.get("direction") if ctx else None
            d["ai_confidence_pct"] = ctx.get("confidence_pct") if ctx else None
            d["ai_summary"] = ctx.get("summary") if ctx else None
            d["ai_comment"] = ctx.get("ai_comment") if ctx else None
            d["ai_source"] = ctx.get("source") if ctx else None
            d["ai_ticket"] = ctx.get("ticket") if ctx else None
            d["ai_time"] = ctx.get("timestamp") if ctx else None
        return closed_deals
    except Exception:
        # Enrichment TIDAK boleh menggagalkan sinkronisasi akun.
        return closed_deals


def init_db(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Inisialisasi tabel SQLite untuk sinkronisasi akun."""
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.execute("PRAGMA journal_mode = WAL;")

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS account_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        synced_at TEXT NOT NULL,
        login INTEGER NOT NULL,
        server TEXT NOT NULL,
        trade_mode TEXT NOT NULL,
        currency TEXT NOT NULL,
        balance REAL NOT NULL,
        equity REAL NOT NULL,
        margin REAL NOT NULL,
        margin_free REAL NOT NULL,
        margin_level REAL,
        floating_profit REAL NOT NULL,
        open_positions_count INTEGER NOT NULL,
        today_profit REAL NOT NULL,
        today_trades_closed INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS open_positions (
        ticket INTEGER PRIMARY KEY,
        magic INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        type INTEGER NOT NULL,
        type_name TEXT NOT NULL,
        volume REAL NOT NULL,
        price_open REAL NOT NULL,
        price_current REAL NOT NULL,
        sl REAL NOT NULL,
        tp REAL NOT NULL,
        profit REAL NOT NULL,
        swap REAL NOT NULL,
        comment TEXT,
        time_opened TEXT NOT NULL,
        synced_at TEXT NOT NULL,
        maker_type TEXT,
        maker_label TEXT,
        is_manual INTEGER,
        runner_id TEXT,
        sl_dist REAL,
        tp_dist REAL,
        est_sl_loss REAL,
        est_tp_profit REAL,
        rr_str TEXT,
        progress_tp_pct REAL
    );

    CREATE TABLE IF NOT EXISTS closed_deals_today (
        ticket INTEGER PRIMARY KEY,
        order_id INTEGER NOT NULL,
        position_id INTEGER NOT NULL,
        time TEXT NOT NULL,
        symbol TEXT NOT NULL,
        type INTEGER NOT NULL,
        type_name TEXT NOT NULL,
        volume REAL NOT NULL,
        price REAL NOT NULL,
        profit REAL NOT NULL,
        commission REAL NOT NULL,
        swap REAL NOT NULL,
        magic INTEGER NOT NULL,
        comment TEXT,
        entry INTEGER,
        maker_type TEXT,
        maker_label TEXT,
        is_manual INTEGER,
        runner_id TEXT
    );
    """)

    # Migrasi kolom tambahan (aman dipanggil berulang)
    migrasi_kolom = [
        ("closed_deals_today", "entry", "INTEGER"),
        ("closed_deals_today", "maker_type", "TEXT"),
        ("closed_deals_today", "maker_label", "TEXT"),
        ("closed_deals_today", "is_manual", "INTEGER"),
        ("closed_deals_today", "runner_id", "TEXT"),
        ("closed_deals_today", "ai_open_code", "TEXT"),
        ("closed_deals_today", "ai_direction", "TEXT"),
        ("closed_deals_today", "ai_confidence_pct", "REAL"),
        ("closed_deals_today", "ai_summary", "TEXT"),
        ("closed_deals_today", "ai_comment", "TEXT"),
        ("closed_deals_today", "ai_source", "TEXT"),
        ("closed_deals_today", "ai_ticket", "INTEGER"),
        ("closed_deals_today", "ai_time", "TEXT"),
        ("open_positions", "maker_type", "TEXT"),
        ("open_positions", "maker_label", "TEXT"),
        ("open_positions", "is_manual", "INTEGER"),
        ("open_positions", "runner_id", "TEXT"),
        ("open_positions", "sl_dist", "REAL"),
        ("open_positions", "tp_dist", "REAL"),
        ("open_positions", "est_sl_loss", "REAL"),
        ("open_positions", "est_tp_profit", "REAL"),
        ("open_positions", "rr_str", "TEXT"),
        ("open_positions", "progress_tp_pct", "REAL"),
    ]
    for tbl, col, ctype in migrasi_kolom:
        try:
            conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {ctype}")
        except sqlite3.OperationalError:
            pass

    conn.commit()
    return conn


def _write_snapshot_and_tables(
    target_db: Path | str,
    snapshot_row: tuple,
    positions: list[dict[str, Any]],
    deals: list[dict[str, Any]],
) -> None:
    """Tulis snapshot akun, posisi terbuka, dan riwayat deals ke database target."""
    conn = init_db(target_db)
    with conn:
        conn.execute("""
        INSERT INTO account_snapshots (
            synced_at, login, server, trade_mode, currency,
            balance, equity, margin, margin_free, margin_level,
            floating_profit, open_positions_count, today_profit, today_trades_closed
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, snapshot_row)

        conn.execute("DELETE FROM open_positions")
        for pos in positions:
            conn.execute("""
            INSERT INTO open_positions (
                ticket, magic, symbol, type, type_name, volume,
                price_open, price_current, sl, tp, profit, swap,
                comment, time_opened, synced_at,
                maker_type, maker_label, is_manual, runner_id,
                sl_dist, tp_dist, est_sl_loss, est_tp_profit, rr_str, progress_tp_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                pos["ticket"], pos["magic"], pos["symbol"], pos["type"], pos["type_name"], pos["volume"],
                pos["price_open"], pos["price_current"], pos["sl"], pos["tp"], pos["profit"], pos["swap"],
                pos["comment"], pos["time_opened"], pos["synced_at"],
                pos["maker_type"], pos["maker_label"], 1 if pos["is_manual"] else 0, pos["runner_id"],
                pos.get("sl_dist", 0.0), pos.get("tp_dist", 0.0), pos.get("est_sl_loss"), pos.get("est_tp_profit"),
                pos.get("rr_str", "—"), pos.get("progress_tp_pct", 0.0)
            ))

        for deal in deals:
            conn.execute("""
            INSERT OR REPLACE INTO closed_deals_today (
                ticket, order_id, position_id, time, symbol, type, type_name,
                volume, price, profit, commission, swap, magic, comment, entry,
                maker_type, maker_label, is_manual, runner_id,
                ai_open_code, ai_direction, ai_confidence_pct, ai_summary,
                ai_comment, ai_source, ai_ticket, ai_time
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                      ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                deal["ticket"], deal["order_id"], deal["position_id"], deal["time"], deal["symbol"],
                deal["type"], deal["type_name"], deal["volume"], deal["price"], deal["profit"],
                deal["commission"], deal["swap"], deal["magic"], deal["comment"], deal["entry"],
                deal["maker_type"], deal["maker_label"], 1 if deal["is_manual"] else 0, deal["runner_id"],
                deal.get("ai_open_code"), deal.get("ai_direction"), deal.get("ai_confidence_pct"),
                deal.get("ai_summary"), deal.get("ai_comment"), deal.get("ai_source"),
                deal.get("ai_ticket"), deal.get("ai_time"),
            ))
    conn.close()


def sync_account_data(
    db_path: Path | str = DB_PATH,
    json_path: Path | str = JSON_CACHE_PATH,
) -> dict[str, Any]:
    """Tarik data live dari MT5, simpan ke database SQLite dan cache JSON."""
    creds = load_credentials()

    with connect(creds):
        summary = get_account_summary()
        acc_info = mt5.account_info()
        if acc_info is None:
            raise RuntimeError("mt5.account_info() mengembalikan None")

        t_info = mt5.terminal_info()
        # v0.20: nilai cache `trade_allowed` dihitung dari CECKLIST 3 elemen
        # (saklar toolbar + izin Trade API + ekuitas ≥ lantai lot min), bukan
        # saklar tunggal. Ini sumber tampilan "terbalik" sebelumnya: toolbar ON
        # tapi ekuitas nol — cache bilang AKTIF padahal order pasti NO_MONEY.
        # Kegagalan baca mana pun → False eksplisit, bukan saklar mentah.
        try:
            from bot.algo_status import read_algo_status, summary_map
            from bot.mt5_client import get_symbol_spec
            spec = None
            try:
                spec = get_symbol_spec(SYMBOL)
            except Exception:
                spec = None
            # Manual override user via checkbox GUI — sumber KEBENARAN. Flag
            # `terminal.trade_allowed` di MT5 build 6182 (Exness) tak sinkron
            # dgn toolbar walau order sesungguhnya diizinkan; user meminta
            # ceklist manual. File `logs/algo_manual.flag`:
            #   isi "1" -> user menyatakan sudah nyalakan AutoTrading
            #   isi "0" -> user menyatakan belum
            #   tidak ada -> fallback ke flag mentah (perilaku otomatis)
            manual_override: bool | None = None
            try:
                _flag_path = algo_manual_flag_path()
                if _flag_path.exists():
                    _v = _flag_path.read_text(encoding="utf-8").strip()
                    if _v == "1":
                        manual_override = True
                    elif _v == "0":
                        manual_override = False
            except Exception:
                manual_override = None
            _status = read_algo_status(t_info, acc_info, spec,
                                       manual_override=manual_override)
            _summ = summary_map(_status)
            # Info override agar dialog/badge tahu sumber KEBENARAN.
            _summ["manual_override"] = manual_override
            _summ["manual_flag_path"] = str(algo_manual_flag_path())
            trade_allowed = bool(_summ["ok"])
            algo_checklist = {
                "ready_label": _summ["ready_label"],
                "checks": _summ["checks"],
                "trade_allowed_raw": bool(_summ["trade_allowed"]),
                "trade_api_ok": bool(_summ["trade_api_ok"]),
                "equity_ok": bool(_summ["equity_ok"]),
                "equity": _summ.get("equity"),
                "equity_floor_lo": _summ.get("equity_floor_lo"),
                "equity_floor_hi": _summ.get("equity_floor_hi"),
                "manual_override": _summ.get("manual_override"),
                "manual_flag_path": _summ.get("manual_flag_path"),
            }
        except Exception:
            trade_allowed = False
            algo_checklist = None

        acc_dict = acc_info._asdict()
        now_utc = datetime.now(timezone.utc)
        now_iso = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

        # Detail koneksi terminal (untuk tampilan "status koneksi MT5").
        # t_info sudah diambil di atas; jangan buka IPC kedua.
        _term = t_info._asdict() if t_info is not None else {}
        terminal_conn = {
            "connected": bool(_term.get("connected", False)),
            "trade_allowed": bool(_term.get("trade_allowed", False)),
            "build": int(_term.get("build", 0) or 0),
            "version": str(_term.get("version", "") or ""),
            "uptime_sec": int(_term.get("uptime", 0) or 0),
            "company": str(_term.get("company", "") or ""),
            "terminal_path": str(_term.get("path", "") or ""),
            "data_path": str(_term.get("data_path", "") or ""),
            "name": str(_term.get("name", "") or ""),
        }

        # ── 1. Ambil posisi terbuka live ───────────────────────────────────────
        positions_raw = mt5.positions_get()
        open_positions = []
        if positions_raw is not None:
            for p in positions_raw:
                p_dict = p._asdict()
                t_type = "BUY" if p_dict["type"] == 0 else "SELL"
                p_magic = int(p_dict["magic"])
                maker = classify_trade_maker(p_magic)
                p_sym = str(p_dict.get("symbol", SYMBOL))
                rr_m = compute_position_rr_metrics(
                    type_name=t_type,
                    price_open=float(p_dict["price_open"]),
                    price_current=float(p_dict["price_current"]),
                    sl=float(p_dict["sl"]),
                    tp=float(p_dict["tp"]),
                    volume=float(p_dict["volume"]),
                    symbol=p_sym,
                )
                t_ticket = int(p_dict["ticket"])
                open_code = None
                _ai_comment = None
                try:
                    from bot.ai_advisor import get_recent_ai_decisions
                    for rec in get_recent_ai_decisions(limit=50):
                        if rec.get("ticket") == t_ticket:
                            open_code = rec.get("open_code")
                            _ai_comment = rec.get("ai_comment")
                            break
                except Exception:
                    pass
                if not open_code:
                    open_code = f"OPEN-#{t_ticket % 1000:03d}" if not maker["is_manual"] else "MANUAL"

                open_positions.append({
                    "ticket": t_ticket,
                    "open_code": open_code,
                    "ai_comment": _ai_comment,
                    "magic": p_magic,
                    "maker_type": maker["maker_type"],
                    "is_manual": maker["is_manual"],
                    "maker_label": maker["maker_label"],
                    "runner_id": maker["runner_id"],
                    "badge_class": maker["badge_class"],
                    "symbol": str(p_dict["symbol"]),
                    "type": int(p_dict["type"]),
                    "type_name": t_type,
                    "volume": float(p_dict["volume"]),
                    "price_open": float(p_dict["price_open"]),
                    "price_current": float(p_dict["price_current"]),
                    "sl": float(p_dict["sl"]),
                    "tp": float(p_dict["tp"]),
                    "profit": float(p_dict["profit"]),
                    "swap": float(p_dict["swap"]),
                    "comment": str(p_dict.get("comment", "")),
                    "time_opened": datetime.fromtimestamp(p_dict["time"], timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                    "synced_at": now_iso,
                    "sl_dist": rr_m["sl_dist"],
                    "tp_dist": rr_m["tp_dist"],
                    "est_sl_loss": rr_m["est_sl_loss"],
                    "est_tp_profit": rr_m["est_tp_profit"],
                    "rr_str": rr_m["rr_str"],
                    "progress_tp_pct": rr_m["progress_tp_pct"],
                })

        # ── 2. Ambil riwayat deal hari ini (UTC) ──────────────────────────────
        today_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        deals_raw = mt5.history_deals_get(today_start, now_utc)

        today_profit = 0.0
        today_trades_closed = 0
        closed_deals = []

        if deals_raw is not None:
            for d in deals_raw:
                d_dict = d._asdict()
                entry = d_dict.get("entry", 0)
                # entry == 1 adalah penutupan posisi (OUT)
                if entry == 1:
                    today_profit += float(d_dict["profit"]) + float(d_dict["commission"]) + float(d_dict["swap"])
                    today_trades_closed += 1

                deal_type_name = "BUY" if d_dict["type"] == 0 else ("SELL" if d_dict["type"] == 1 else "OTHER")
                d_magic = int(d_dict.get("magic", 0))
                maker = classify_trade_maker(d_magic)
                closed_deals.append({
                    "ticket": int(d_dict["ticket"]),
                    "order_id": int(d_dict["order"]),
                    "position_id": int(d_dict["position_id"]),
                    "time": datetime.fromtimestamp(d_dict["time"], timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                    "symbol": str(d_dict.get("symbol", "")),
                    "type": int(d_dict["type"]),
                    "type_name": deal_type_name,
                    "volume": float(d_dict["volume"]),
                    "price": float(d_dict["price"]),
                    "profit": float(d_dict["profit"]),
                    "commission": float(d_dict.get("commission", 0.0)),
                    "swap": float(d_dict.get("swap", 0.0)),
                    "magic": d_magic,
                    "maker_type": maker["maker_type"],
                    "is_manual": maker["is_manual"],
                    "maker_label": maker["maker_label"],
                    "runner_id": maker["runner_id"],
                    "badge_class": maker["badge_class"],
                    "comment": str(d_dict.get("comment", "")),
                    "entry": int(entry),
                })

        closed_deals = enrich_closed_deals_with_ai(closed_deals)

        balance = float(acc_dict["balance"])
        equity = float(acc_dict["equity"])
        margin = float(acc_dict["margin"])
        margin_free = float(acc_dict["margin_free"])
        margin_level = float(acc_dict["margin_level"]) if acc_dict.get("margin_level") else None
        floating_profit = float(acc_dict["profit"])

        # ── 3. Tulis ke SQLite Database (Gabungan + Terpisah Per-Simbol) ───────
        snapshot_all = (
            now_iso, summary.login, summary.server, summary.trade_mode_name, summary.currency,
            balance, equity, margin, margin_free, margin_level,
            floating_profit, len(open_positions), today_profit, today_trades_closed
        )
        _write_snapshot_and_tables(db_path, snapshot_all, open_positions, closed_deals)

        # Pisahkan posisi dan deals per-simbol (Gold vs Bitcoin)
        xau_pos = [p for p in open_positions if "XAU" in str(p.get("symbol", "")).upper()]
        xau_deals = [d for d in closed_deals if "XAU" in str(d.get("symbol", "")).upper()]
        xau_profit = sum(float(d.get("profit", 0)) + float(d.get("commission", 0)) + float(d.get("swap", 0))
                         for d in xau_deals if d.get("entry") == 1)
        xau_float = sum(float(p.get("profit", 0)) for p in xau_pos)
        snapshot_xau = (
            now_iso, summary.login, summary.server, summary.trade_mode_name, summary.currency,
            balance, equity, margin, margin_free, margin_level,
            xau_float, len(xau_pos), xau_profit, sum(1 for d in xau_deals if d.get("entry") == 1)
        )
        try:
            _write_snapshot_and_tables(DB_PATH_XAU, snapshot_xau, xau_pos, xau_deals)
        except Exception as exc:
            logger.debug("Gagal tulis account_sync_xau.db: %s", exc)

        btc_pos = [p for p in open_positions if "BTC" in str(p.get("symbol", "")).upper()]
        btc_deals = [d for d in closed_deals if "BTC" in str(d.get("symbol", "")).upper()]
        btc_profit = sum(float(d.get("profit", 0)) + float(d.get("commission", 0)) + float(d.get("swap", 0))
                         for d in btc_deals if d.get("entry") == 1)
        btc_float = sum(float(p.get("profit", 0)) for p in btc_pos)
        snapshot_btc = (
            now_iso, summary.login, summary.server, summary.trade_mode_name, summary.currency,
            balance, equity, margin, margin_free, margin_level,
            btc_float, len(btc_pos), btc_profit, sum(1 for d in btc_deals if d.get("entry") == 1)
        )
        try:
            _write_snapshot_and_tables(DB_PATH_BTC, snapshot_btc, btc_pos, btc_deals)
        except Exception as exc:
            logger.debug("Gagal tulis account_sync_btc.db: %s", exc)

        user_manual_pos_cnt = sum(1 for p in open_positions if p.get("is_manual", False))
        bot_pos_cnt = len(open_positions) - user_manual_pos_cnt

        user_manual_deals_cnt = sum(1 for d in closed_deals if d.get("is_manual", False))
        bot_deals_cnt = len(closed_deals) - user_manual_deals_cnt

        # ── 4. Buat Payload Hasil ─────────────────────────────────────────────
        result = {
            "synced_at": now_iso,
            "login": summary.login,
            "server": summary.server,
            "trade_mode": summary.trade_mode_name,
            "trade_allowed": trade_allowed,
            "algo_checklist": algo_checklist,
            "terminal_conn": terminal_conn,
            "currency": summary.currency,
            "balance": balance,
            "equity": equity,
            "margin": margin,
            "margin_free": margin_free,
            "margin_level": margin_level,
            "floating_profit": floating_profit,
            "today_profit": today_profit,
            "today_trades_closed": today_trades_closed,
            "open_positions": open_positions,
            "open_positions_count": len(open_positions),
            "user_manual_positions_count": user_manual_pos_cnt,
            "bot_positions_count": bot_pos_cnt,
            "closed_deals_today": closed_deals,
            "user_manual_deals_count": user_manual_deals_cnt,
            "bot_deals_count": bot_deals_cnt,
        }

        # Simpan ke file JSON cache gabungan
        j_path = Path(json_path)
        j_path.parent.mkdir(parents=True, exist_ok=True)
        j_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

        # Simpan cache JSON terpisah per-simbol
        try:
            res_xau = dict(result)
            res_xau["symbol_filter"] = "XAUUSDm"
            res_xau["open_positions"] = xau_pos
            res_xau["open_positions_count"] = len(xau_pos)
            res_xau["closed_deals_today"] = xau_deals
            res_xau["today_profit"] = xau_profit
            res_xau["floating_profit"] = xau_float
            JSON_CACHE_PATH_XAU.write_text(json.dumps(res_xau, indent=2), encoding="utf-8")

            res_btc = dict(result)
            res_btc["symbol_filter"] = "BTCUSDm"
            res_btc["open_positions"] = btc_pos
            res_btc["open_positions_count"] = len(btc_pos)
            res_btc["closed_deals_today"] = btc_deals
            res_btc["today_profit"] = btc_profit
            res_btc["floating_profit"] = btc_float
            JSON_CACHE_PATH_BTC.write_text(json.dumps(res_btc, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.debug("Gagal tulis cache JSON per simbol: %s", exc)

        return result


def read_cached_account_summary(
    json_path: Path | str | None = None,
    auto_sync_if_missing: bool = True,
    symbol: str | None = None,
) -> dict[str, Any]:
    """Baca data akun dari cache JSON lokal. Bila belum ada, lakukan sinkronisasi."""
    if json_path is None:
        json_path = get_account_summary_json_path(symbol)
    p = Path(json_path)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if "open_positions" in data:
                u_pos = 0
                for pos in data["open_positions"]:
                    if "maker_label" not in pos:
                        pos.update(classify_trade_maker(pos.get("magic", 0)))
                    if "rr_str" not in pos:
                        pos.update(compute_position_rr_metrics(
                            type_name=pos.get("type_name", "BUY"),
                            price_open=float(pos.get("price_open", 0.0)),
                            price_current=float(pos.get("price_current", 0.0)),
                            sl=float(pos.get("sl", 0.0)),
                            tp=float(pos.get("tp", 0.0)),
                            volume=float(pos.get("volume", 0.01)),
                        ))
                    if "open_code" not in pos:
                        t_num = int(pos.get("ticket", 0))
                        pos["open_code"] = f"OPEN-#{t_num % 1000:03d}" if not pos.get("is_manual") else "MANUAL"
                    if pos.get("is_manual"):
                        u_pos += 1
                data.setdefault("user_manual_positions_count", u_pos)
                data.setdefault("bot_positions_count", len(data["open_positions"]) - u_pos)
            if "closed_deals_today" in data:
                u_deals = 0
                if data["closed_deals_today"] and "ai_open_code" not in data["closed_deals_today"][0]:
                    data["closed_deals_today"] = enrich_closed_deals_with_ai(data["closed_deals_today"])
                for deal in data["closed_deals_today"]:
                    if "maker_label" not in deal:
                        deal.update(classify_trade_maker(deal.get("magic", 0)))
                    if deal.get("is_manual"):
                        u_deals += 1
                data.setdefault("user_manual_deals_count", u_deals)
                data.setdefault("bot_deals_count", len(data["closed_deals_today"]) - u_deals)
            return data
        except Exception:
            pass

    if auto_sync_if_missing:
        try:
            return sync_account_data(json_path=p)
        except Exception:
            pass

    # Default fallback bila MT5 belum tersambung
    return {
        "synced_at": "Belum sinkron",
        "login": 0,
        "server": "-",
        "trade_mode": "DEMO",
        "trade_allowed": False,
        "terminal_conn": {
            "connected": False, "trade_allowed": False, "build": 0,
            "uptime_sec": 0, "company": "", "version": "",
        },
        "currency": "USD",
        "balance": 10000.0,
        "equity": 10000.0,
        "margin": 0.0,
        "margin_free": 10000.0,
        "margin_level": None,
        "floating_profit": 0.0,
        "today_profit": 0.0,
        "today_trades_closed": 0,
        "open_positions": [],
        "open_positions_count": 0,
        "closed_deals_today": [],
    }


def main() -> int:
    print("=" * 70)
    print("SINKRONISASI DATA AKUN MT5 REAL-TIME")
    print("=" * 70)
    try:
        data = sync_account_data()
        algo_str = "AKTIF" if data.get("trade_allowed") else "NONAKTIF"
        print(f"Akun        : {data['login']} @ {data['server']} [{data['trade_mode']}]")
        print(f"AutoTrading : {algo_str}")
        print(f"Saldo       : ${data['balance']:,.2f} {data['currency']}")
        print(f"Ekuitas     : ${data['equity']:,.2f} {data['currency']}")
        print(f"Free Margin : ${data['margin_free']:,.2f} {data['currency']}")
        print(f"Floating P/L: ${data['floating_profit']:+,.2f}")
        print(f"P/L Hari Ini: ${data['today_profit']:+,.2f} ({data['today_trades_closed']} trade ditutup)")
        print(f"Posisi Open : {data['open_positions_count']} posisi")
        if data["open_positions"]:
            for p in data["open_positions"]:
                print(f"  - #{p['ticket']} {p['type_name']} {p['volume']} lot @ {p['price_open']} (P/L: ${p['profit']:+,.2f})")
        print(f"\nTersimpan ke database: {DB_PATH}")
        print(f"Tersimpan ke cache JSON: {JSON_CACHE_PATH}")
        print("=" * 70)
        return 0
    except Exception as exc:
        print(f"Galat sinkronisasi: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
