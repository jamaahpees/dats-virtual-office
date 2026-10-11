"""Loop utama bot trading live — multi-mode, multi-timeframe, multi-symbol.

Aturan arsitektur yang ditegakkan modul ini:
  - Tidak ada order langsung ke mt5.order_send() — semua lewat bot.risk → bot.order_manager.
  - Kode keputusan (decision_fn) identik dengan yang dipakai backtest — karena keduanya
    memanggil make_decision_fn yang sama dari backtest.runner.
  - Journal SETIAP keputusan termasuk FLAT — rekam sebelum bertindak, bukan sesudah.
  - SL selalu di server broker — sudah diurus order_manager; tidak pernah cukup disimpan
    di logika Python.
  - Hanya berjalan bila CONFIG.unverified() kosong dan akun terverifikasi DEMO atau
    diizinkan eksplisit lewat --allow-real.
  - Setiap runner memiliki nomor magic unik dan file heartbeat/journal terpisah untuk
    mencegah tabrakan saat beberapa runner berjalan paralel.

Jalankan satu runner:
    .venv\\Scripts\\python.exe bot\\live_runner.py --style day_trading --mode weighted
    .venv\\Scripts\\python.exe bot\\live_runner.py --style scalping --mode gate
    .venv\\Scripts\\python.exe bot\\live_runner.py --style swing --mode veto_only
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

# Pastikan rootdir ada di sys.path saat dijalankan langsung
root_dir = str(Path(__file__).resolve().parent.parent)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

import pandas as pd

from bot.config import (
    CONFIG,
    DEFAULT_STYLE,
    STYLE_PRESETS,
    SYMBOL,
    TIMEFRAME,
    HTF_TIMEFRAME,
    TIMEFRAME_SECS,
    generate_magic,
    get_style_preset,
    Config,
    DecisionConfig,
    get_effective_risk_config,
)
from bot.core.contracts import FLAT, LONG, SHORT
from bot.journal import TradeJournal, setup_logging
from bot.synthesis import MODES
from bot.mt5_client import connect, get_account_summary, get_symbol_spec, load_credentials
from bot.riskguard_link import baca_status
from bot.watchdog import write_heartbeat
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.news_sentiment import load_news_sentiment
from bot.news.event_study import estimate_betas
from bot.news.intermarket import (
    estimate_intermarket_coefficient,
    intermarket_bias_series,
    load_intermarket_bars,
    regime_score,
)
from bot.news.sentiment_feed import add_cot_index, load_cot
from bot.order_manager import (
    ExecutionResult,
    OrderExecutionError,
    check_autotrading_enabled,
    close_position,
    get_open_positions_by_magic,
    modify_position_sltp,
    send_market_order,
)
from bot.quant.trail_logic import (
    commit_trailing_state,
    load_trail_state,
    plan_trailing_state,
    serialize_trail_state,
)
from bot.trailing import TrailingConfig
from bot.quant.data_feed import fetch_rates, save_m1_cache
from bot.quant.indicators import atr as atr_series
from bot.risk import OrderPlan, RiskState, SymbolSpec, plan_order
from bot.account_profiles import profile as account_profile
from bot.symbol_registry import registry_for
from bot import ai_config
from bot.ai import hanzo
from backtest.runner import make_decision_fn

logger = logging.getLogger("bot.live")

# Jeda kecil setelah bar tutup sebelum membaca — mencegah race condition
# antara MT5 memfinalisasi bar dan bot membacanya.
BAR_SETTLE_SECS = 2

# Berapa lama runner menunggu AutoTrading dinyalakan (saklar toolbar MT5) pada
# startup sebelum menyerah. MT5 meresetnya ke OFF tiap restart terminal, dan
# user menyalakan belakangan — runner tidak boleh crash hanya karena itu.
AUTOTRADING_WAIT_SEC = 180

# Seberapa sering (dalam jumlah bar sinyal) input fundamental di-reload dari
# disk. Feed agent disinkronkan tiap 15 menit oleh AutoNewsUpdater ke
# `data/calendar_agent.csv`; tanpa reload ini runner akan memakai kalender yang
# dibekukan saat startup sepanjang sesi (atan #5 — bukan look-ahead, hanya basi).
RELOAD_FUND_EVERY_BARS = 90


def _next_bar_close(now: datetime, bar_secs: int) -> float:
    """Detik epoch saat bar berikutnya tutup, berdasarkan sekarang."""
    epoch = now.replace(tzinfo=timezone.utc).timestamp()
    return (epoch // bar_secs + 1) * bar_secs


def _wait_for_bar(bar_secs: int = 900, settle: float = BAR_SETTLE_SECS) -> None:
    """Tidur sampai bar berikutnya tutup + settle time."""
    now = datetime.now(timezone.utc)
    target = _next_bar_close(now, bar_secs)
    wait = target - now.timestamp() + settle
    if wait > 0:
        logger.debug("Menunggu %.0f detik sampai bar berikutnya tutup…", wait)
        time.sleep(wait)


def _load_fundamental_inputs(data_dir: Path, cfg=CONFIG, symbol: str = "XAUUSDm"):
    """Muat kalender, COT, dan DXY; estimasi koefisien dari SELURUH data historis.

    Untuk live, seluruh data historis dipakai sebagai 'latih' — tidak ada split
    70/30 karena tidak ada 'uji' yang terpisah. Koefisien dihitung sekali saat
    startup dan tidak diperbarui selama sesi berlangsung.

    `symbol` menentukan jalur-harga untuk estimasi beta dan komponen mana yang
    aktif (registry per-simbol `bot/symbol_registry.py`): COT emas-only dan
    berita makro di-skip untuk BTC, kalender makro USD netral-simbol tetap.
    """
    fcfg = cfg.fundamental
    notes: list[str] = []
    path_a_cfg = registry_for(symbol)["path_a"]

    # Prioritas data BARU (keputusan pemilik 2026-09-11): `calendar_agent.csv`
    # (feed agent `joor0x/forex-factory-agent-feed`, terisi berkala). Selama feed
    # belum cukup (belum ada baris ber-forecast), fallback ke history
    # `calendar_investing.csv` dan akhirnya `calendar.csv` (arsip lama).
    cal_paths = [
        data_dir / "calendar_agent.csv",
        data_dir / "calendar_investing.csv",
        data_dir / "calendar.csv",
    ]

    cal = pd.DataFrame(columns=["released_at", "event_id", "event_name", "z"])
    cal_path = None
    for p in cal_paths:
        if not p.exists():
            continue
        cal_probe = add_surprise_z(load_calendar(p, fcfg), fcfg)
        if not cal_probe.empty:
            cal = cal_probe
            cal_path = p
            notes.append(f"Kalender surprise-z aktif: {p.name} ({len(cal)} baris)")
            break
        # Feed agent sengaja dipakai meski belum ada forecast — event yang sudah
        # rilis akan mengisi forecast pada scraping berikutnya. Kalau file ada
        # tapi kosong utk surprise, catat siapa yang dipakai untuk apa.
        if p.name == "calendar_agent.csv":
            notes.append(
                f"Agent feed ada tapi belum cukup utk surprise (belum ada forecast) — "
                f"fallback utk surprise-z ke history"
            )
    else:
        logger.warning(
            "Semua file kalender tidak punya baris surprise-z di %s — "
            "Jalur A (kalender) nonaktif", data_dir,
        )

    # Estimasi beta dari semua data kalender yang tersedia. Path harga bergantung
    # simbol: gold pakai bars_m15.csv / bars_xauusd_ext_m15.csv; BTC memakai
    # bars_btcusdt_m15.csv lewat load_bars_btc (kolom spread palsu dibuang).
    m15_close: pd.Series | None = None
    if symbol == "BTCUSDm":
        try:
            from backtest.btc_data import load_bars_btc
            m15_hist = load_bars_btc(data_dir / "bars_btcusdt_m15.csv")
            m15_close = m15_hist["close"]
        except Exception as exc:
            logger.warning("beta BTC: gagal memuat bars_btcusdt_m15.csv — %s", exc)
            m15_close = None
        m15_path: str | None = None
    else:
        m15_path = data_dir / "bars_m15.csv"
        if not m15_path.exists():
            m15_path = data_dir / "bars_xauusd_ext_m15.csv"

    if m15_path is not None and m15_path.exists():
        m15_hist = pd.read_csv(m15_path, index_col=0, parse_dates=True)
        m15_close = m15_hist["close"].copy()
        m15_close.index = pd.to_datetime(m15_close.index, utc=True)

    betas = {}
    if m15_close is not None and not cal.empty:
        betas = estimate_betas(cal, m15_close, fcfg)
        sig = sum(1 for b in betas.values() if b.significant)
        notes.append(f"Beta event-study: {sig}/{len(betas)} signifikan")
    else:
        notes.append("Beta event-study: tidak bisa dihitung (kalender atau harga tidak tersedia)")

    cot = pd.DataFrame()
    cot_coefficient: float | None = None
    if path_a_cfg.get("cot", True):
        cot_path = data_dir / "cot.csv"
        if cot_path.exists() and m15_close is not None:
            cot = add_cot_index(load_cot(cot_path), fcfg)
            if not cot.empty:
                from backtest.oos_data import estimate_cot_coefficient
                cot_coefficient, catatan = estimate_cot_coefficient(cot, pd.DataFrame({"close": m15_close}))
                notes.append(f"COT: {catatan}")
        else:
            notes.append("COT: data tidak tersedia atau harga tidak ada")
    else:
        notes.append("COT: nonaktif untuk simbol ini (data COT emas-only)")

    intermarket_bias: pd.Series | None = None
    dxy_path = data_dir / "bars_dxy_m15.csv"
    if dxy_path.exists() and m15_close is not None:
        try:
            dxy = load_intermarket_bars(dxy_path)
            regime = regime_score(dxy["close"], fcfg)
            coef = estimate_intermarket_coefficient(regime, m15_close, fcfg)
            series = intermarket_bias_series(regime, coef)
            intermarket_bias = series if series is not None and series.notna().any() else None
            notes.append(f"DXY intermarket: {'aktif' if intermarket_bias is not None else 'tidak signifikan — nonaktif'}")
        except Exception as exc:
            notes.append(f"DXY intermarket: gagal ({exc})")
    else:
        notes.append("DXY: bars_dxy_m15.csv tidak ada — jalankan scripts/fetch_dxy.py")

    # ── Komponen D: sentimen berita (skor pra-hitung LLM) ─────────────────────
    # Dibaca dari file (fungsi murni); bila kosong/tak ada, Fundamental memakai
    # komponen lain. Bila SEMUA lain kosong pun, berita membuat Fundamental tetap
    # terwakili (tidak abstain). Look-ahead dijaga di resolve_news_sentiment.
    news_sentiment_df = None
    if path_a_cfg.get("news", True):
        news_path = data_dir / "news_sentiment.csv"
        news_sentiment_df = load_news_sentiment(news_path)
        if news_sentiment_df is not None and not news_sentiment_df.empty:
            notes.append(f"Sentimen berita: {len(news_sentiment_df)} skor ({news_path.name})")
        else:
            news_sentiment_df = None
            notes.append(
                "Sentimen berita: news_sentiment.csv kosong/tak ada — "
                "jalankan scripts/score_news_sentiment.py"
            )

    for note in notes:
        logger.info("Jalur A — %s", note)

    return cal, betas, cot, cot_coefficient, intermarket_bias, news_sentiment_df, cal_path


def _get_recent_headlines(data_dir: Path, as_of: pd.Timestamp, n: int = 5) -> list[str]:
    """Ambil judul berita terbaru (kausal: published_at <= as_of) untuk laporan Hanzo."""
    for fname in ("news_sentiment.csv", "news_analysis.csv"):
        fpath = data_dir / fname
        if not fpath.exists():
            continue
        try:
            df = pd.read_csv(fpath)
            if "published_at" in df.columns and "title" in df.columns:
                df["published_at"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
                now = pd.Timestamp(as_of)
                if now.tzinfo is None:
                    now = now.tz_localize("UTC")
                else:
                    now = now.tz_convert("UTC")
                avail = df[df["published_at"] <= now].dropna(subset=["title"])
                if not avail.empty:
                    avail = avail.sort_values("published_at", ascending=False).head(n)
                    return [str(t).strip() for t in avail["title"].tolist() if str(t).strip()]
        except Exception:
            continue
    return []


def _ensure_hanzo_readiness(data_dir: Path, is_hanzo: bool, logger: logging.Logger) -> None:
    """Verifikasi kesiapan master arbiter Hanzo AI pada saat startup.

    Aturan pemilik (2026-09-17):
      1. AI harus hadir & berita harus baru saat setup.
      2. AI mati -> TIDAK ada entry baru (posisi terbuka tetap dijaga).
    """
    if not is_hanzo:
        return

    # 1. Cek ketersediaan file berita & skor sentimen
    news_sent_path = data_dir / "news_sentiment.csv"
    news_anal_path = data_dir / "news_analysis.csv"
    if not news_sent_path.exists() or news_sent_path.stat().st_size == 0:
        logger.warning(
            "Hanzo AI: news_sentiment.csv belum ada/kosong. "
            "Bahan berita untuk Hanzo akan dibaca dari news_analysis.csv atau skor baru."
        )
        if news_anal_path.exists():
            logger.info("Hanzo AI: Menemukan %s — mencoba scoring cepat via LLM...", news_anal_path.name)
            try:
                import subprocess
                score_script = data_dir.parent / "scripts" / "score_news_sentiment.py"
                if score_script.exists():
                    subprocess.run(
                        [sys.executable, str(score_script), "--limit", "25"],
                        cwd=str(data_dir.parent),
                        timeout=30,
                        capture_output=True,
                    )
            except Exception as exc:
                logger.warning("Hanzo AI: Scoring awal gagal (%s) — lanjut dengan data yang ada.", exc)

    # 2. Ping endpoint AI untuk kesiapan live arbiter
    from bot.ai_advisor import _call_ai_api_for_commentary
    cfg_ai = ai_config.resolve_all()
    logger.info("Hanzo AI Arbiter: Endpoint %s | Model %s", cfg_ai["chat_completions_url"], cfg_ai["model"])
    try:
        ok, text, src = _call_ai_api_for_commentary(
            prompt="ping",
            system_prompt="Reply with 'OK'.",
            timeout_sec=8,
        )
        if ok:
            logger.info("Hanzo AI: Endpoint LLM AKTIF & SIAP (src=%s)", src)
        else:
            logger.warning(
                "Hanzo AI: Endpoint LLM TIDAK MERESPONS (%s) — "
                "Aturan pemilik: Hanzo akan MENOLAK semua entry baru sampai endpoint hidup kembali.",
                src or text,
            )
    except Exception as exc:
        logger.warning(
            "Hanzo AI: Gagal menghubungi endpoint LLM (%s) — "
            "Hanzo akan menolak entry baru sampai endpoint hidup.",
            exc,
        )


def _get_current_tick(symbol: str):
    """Baca tick terakhir untuk harga ask/bid. Mengembalikan None bila gagal."""
    import MetaTrader5 as mt5
    return mt5.symbol_info_tick(symbol)


def _get_account_equity() -> tuple[float, float | None]:
    """Kembalikan (equity, margin_level_pct). margin_level None bila tidak ada posisi."""
    import MetaTrader5 as mt5
    info = mt5.account_info()
    if info is None:
        raise RuntimeError("mt5.account_info() gagal")
    info_dict = info._asdict()
    margin = info_dict.get("margin_level") or None
    return float(info_dict["equity"]), margin


def _reconcile_open_position(symbol: str, magic: int, journal: TradeJournal):
    """Rekonsiliasi posisi terbuka antara jurnal SQLite dan broker saat startup.

    Mengembalikan dict posisi terbuka saat ini (atau {} bila tidak ada), dan
    memperbaiki status jurnal bila ada ketidaksesuaian.
    """
    # v0.20: positions_get() kini RAISE pada galat koneksi, bukan diam-diam
    # mengembalikan [] — pemanggilan MANA PUN yang gagal membaca murni
    # (bukan pembacaan normal "posisi tidak ada") TIDAK BOLEH dianggap kosong.
    try:
        broker_positions = {p["ticket"]: p for p in get_open_positions_by_magic(symbol, magic)}
    except OrderExecutionError:
        logger.error(
            "Rekonsiliasi startup dibatalkan: tidak bisa membaca posisi broker "
            "untuk %s/%d — ganggu seperti murni (watchdog/restart dealer). "
            "Transaksi tidak dilakukan.", symbol, magic,
        )
        raise
    journal_trades = {t["ticket"]: t for t in journal.open_trades(magic)}

    # Posisi yang ada di jurnal tapi sudah hilang di broker — ditutup manual atau
    # di-SL/TP oleh broker tanpa bot mengetahuinya.
    for ticket, trade in journal_trades.items():
        if ticket not in broker_positions:
            logger.warning(
                "Tiket %d ada di jurnal sebagai open tapi tidak ada di broker — "
                "diasumsikan tertutup oleh SL/TP/manual", ticket
            )
            journal.record_trade_close(
                ticket,
                exit_price=float("nan"),
                exit_time=datetime.now(timezone.utc),
                exit_reason="rekonsiliasi_startup",
                net_pnl=float("nan"),
            )

    return broker_positions


def main() -> int:
    parser = argparse.ArgumentParser(description="Bot trading live (multi-runner)")
    parser.add_argument("--style", default=DEFAULT_STYLE, choices=list(STYLE_PRESETS),
                        help="Gaya trading (scalping | day_trading | swing)")
    parser.add_argument("--mode", default=None,
                        choices=list(MODES),
                        help="Mode sintesis (default: mode bawaan dari preset gaya)")
    parser.add_argument("--symbol", default=SYMBOL, help="Simbol instrumen (misal: XAUUSDm)")
    parser.add_argument("--signal-tf", default=None, help="Timeframe sinyal (misal: M15)")
    parser.add_argument("--htf-tf", default=None, help="Timeframe filter HTF (misal: H4)")
    parser.add_argument("--magic", type=int, default=None,
                        help="Nomor magic unik (default: diturunkan dari style + mode)")
    parser.add_argument("--runner-id", default=None,
                        help="ID string unik untuk runner ini (default: auto)")
    parser.add_argument("--journal-path", default=None,
                        help="Path ke file database SQLite jurnal")
    parser.add_argument("--heartbeat-path", default=None,
                        help="Path ke file heartbeat runner ini")
    parser.add_argument("--log-dir", default="logs", help="Direktori log")
    parser.add_argument("--data-dir", default="data", help="Direktori data CSV")
    parser.add_argument("--allow-real", action="store_true",
                        help="Izinkan berjalan di akun REAL (berbahaya — konfirmasikan sebelum pakai)")
    parser.add_argument("--once", action="store_true",
                        help="Jalankan 1 iterasi saja lalu keluar (untuk tes)")
    args = parser.parse_args()

    # ── Konfigurasi Runner ─────────────────────────────────────────────────────
    preset = get_style_preset(args.style)
    mode = args.mode or preset.mode
    symbol = args.symbol
    signal_tf = args.signal_tf or preset.signal_tf
    htf_tf = args.htf_tf or preset.htf_tf
    magic = args.magic or generate_magic(style=args.style, mode=mode, symbol=symbol)
    runner_id = args.runner_id or f"{args.style}_{mode}_{symbol}_{signal_tf}".lower()

    # Runner tunggal "hanzo" dan "btc_hanzo" (master AI): identitas eksplisit. Grid lama
    # (scalping/day_trading/swing/scalping_pola) tetap memakai jalur lama.
    is_hanzo = (args.style == "hanzo" or runner_id in ("hanzo", "btc_hanzo"))

    data_dir = Path(args.data_dir)
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    # Cache bar M1 untuk panel MTF Heatmap (bot/quant/confluence.py). Menulis
    # file cache TIDAK menambah trial — bukan konfigurasi yang sedang diuji.
    # Nama file per-simbol (registry) supaya heatmap XAU dan BTC tidak saling tumpuk.
    m1_cache_path = data_dir / registry_for(symbol)["m1_cache_name"]

    journal_path = Path(args.journal_path) if args.journal_path else log_dir / f"journal_{runner_id}.db"
    heartbeat_path = Path(args.heartbeat_path) if args.heartbeat_path else log_dir / f"heartbeat_{runner_id}.txt"

    # Setup logging per-runner
    log_file = log_dir / f"live_{runner_id}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
        force=True,
    )

    logger.info("=== Bot trading live dimulai [Runner: %s] ===", runner_id)
    logger.info("Konfigurasi: Symbol=%s, Signal=%s, HTF=%s, Style=%s, Mode=%s, Magic=%d",
                symbol, signal_tf, htf_tf, args.style, mode, magic)

    decision_cfg = preset.decision_config(mode=mode)
    effective_risk = get_effective_risk_config(runner_id=runner_id, base=CONFIG.risk)
    # flat_before_weekend per-simbol dari registry: emas tutup akhir pekan,
    # BTC 24/7 — jangan menahan posisi di Jumat malam untuk simbol non-forex.
    weekend_cfg = replace(
        effective_risk,
        flat_before_weekend=registry_for(symbol)["flat_before_weekend"],
    )
    runner_cfg = replace(
        CONFIG,
        decision=decision_cfg,
        execution=replace(CONFIG.execution, magic=magic),
        risk=weekend_cfg,
    )

    unverified = runner_cfg.unverified()

    # ── Koneksi & verifikasi akun ──────────────────────────────────────────────
    creds = load_credentials()
    with connect(creds):
        summary = get_account_summary()
        logger.info(
            "Terhubung: akun %d @ %s — mode=%s, balance=%.2f %s",
            summary.login, summary.server, summary.trade_mode_name,
            summary.balance, summary.currency,
        )

        if summary.is_demo:
            if unverified:
                logger.warning("=" * 70)
                logger.warning("AKUN DEMO — berjalan meski validasi BELUM lengkap.")
                logger.warning("Belum terverifikasi (%d butir):", len(unverified))
                for butir in unverified:
                    logger.warning("  - %s", butir)
                logger.warning("=" * 70)
        else:
            if not args.allow_real:
                logger.error(
                    "Akun terdeteksi REAL (trade_mode=%d). Gunakan --allow-real untuk "
                    "melanjutkan. Pastikan Anda sudah membaca seluruh peringatan di "
                    "BUKU_PUTIH.md §10.",
                    summary.trade_mode,
                )
                return 1
            if unverified:
                logger.error("=" * 70)
                logger.error("AKUN REAL dengan validasi BELUM lengkap — DILARANG.")
                logger.error("Belum terverifikasi (%d butir):", len(unverified))
                for butir in unverified:
                    logger.error("  - %s", butir)
                logger.error("=" * 70)
                return 1

        # AutoTrading bisa saja OFF saat terminal baru restart (saklar toolbar
        # per-sesi). Dulu di sini check_autotrading_enabled() dilatih sekali dan
        # return 1 → runner crash begitu OFF, padahal user baru sadar setelah
        # terminal restart. Sekarang: POLLING — tunggu sampai ON, jangan crash.
        # Setiap iterasi kebenaran dibaca dari terminal_info() IPC (satu-satunya
        # sumber sah; badge dashboard bisa basi), jadi "OFF di kontrol, ON di MT5"
        # tidak mungkin lagi.
        autotrading_ok = False
        deadline = time.monotonic() + AUTOTRADING_WAIT_SEC
        while not autotrading_ok:
            try:
                check_autotrading_enabled()
                autotrading_ok = True
            except OrderExecutionError as exc:
                waited = time.monotonic() - (deadline - AUTOTRADING_WAIT_SEC)
                if time.monotonic() >= deadline:
                    logger.error("AutoTrading tetap OFF setelah %d s — abaikan.", AUTOTRADING_WAIT_SEC)
                    logger.error("Nyalakan tombol 'Algo Trading' di toolbar MT5, lalu ulangi.")
                    return 1
                logger.info(
                    "AutoTrading belum AKTIF (%.0f/%.0f s) — menunggu saklar ON… %s",
                    waited, AUTOTRADING_WAIT_SEC, exc,
                )
                time.sleep(5)
        logger.info("AutoTrading AKTIF — siap menerima order")

        # ── Kesiapan Master Arbiter Hanzo AI ─────────────────────────────────
        _ensure_hanzo_readiness(data_dir, is_hanzo, logger)

        # ── ModeGuard: Validasi pergantian mode dan proteksi posisi terbuka ──
        from bot.mode_guard import validate_and_lock_runner_mode
        try:
            validate_and_lock_runner_mode(
                runner_id=runner_id,
                style=args.style,
                mode=mode,
                magic=magic,
                symbol=symbol,
                pid=os.getpid(),
            )
        except Exception as exc:
            logger.critical("ModeGuard MENOLAK startup runner '%s': %s", runner_id, exc)
            print(f"\n[ModeGuard KRITIKAL] {exc}\n", file=sys.stderr)
            return 1

        # ── Ambil SymbolSpec runtime dari broker ──────────────────────────────
        try:
            symbol_spec = get_symbol_spec(symbol)
            logger.info("SymbolSpec %s: digits=%d, point=%.5f, tick_val=%.4f, tick_size=%.5f, vol_min=%.2f",
                        symbol_spec.name, symbol_spec.digits, symbol_spec.point,
                        symbol_spec.trade_tick_value, symbol_spec.trade_tick_size, symbol_spec.volume_min)
        except Exception as exc:
            logger.error("Gagal membaca symbol_info untuk %s: %s", symbol, exc)
            return 1

        # ── Muat input fundamental sekali di startup ────────────────────────────
        cal, betas, cot, cot_coefficient, intermarket_bias, news_sentiment_df, _cal_path = _load_fundamental_inputs(data_dir, cfg=runner_cfg, symbol=symbol)
        decision_fn = make_decision_fn(
            calendar=cal,
            betas=betas,
            cfg=runner_cfg,
            cot=cot if not cot.empty else None,
            cot_coefficient=cot_coefficient,
            intermarket_bias=intermarket_bias,
            news_sentiment=news_sentiment_df,
        )

        # ── Journal & rekonsiliasi posisi ───────────────────────────────────────
        with TradeJournal(journal_path) as journal:
            broker_positions = _reconcile_open_position(
                symbol, magic, journal
            )
            logger.info(
                "Posisi terbuka ditemukan: %d (milik magic %d)",
                len(broker_positions), magic,
            )

            # ── Inisialisasi RiskState dari ekuitas saat ini ────────────────────
            equity_now, margin_level = _get_account_equity()
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            risk_state = RiskState(
                day=today,
                equity_at_day_start=equity_now,
                peak_equity=equity_now,
                open_positions=len(broker_positions),
            )
            # State trailing per ticket (best / orig_vol / cum_closed). DIHIDUPKAN
            # dari disk (v0.20) — restart oleh watchdog tidak mengosongkannya;
            # kalau kosong, satu panggilan berikutnya akan melikuidasi SEMUA tahap
            # yang sudah terlewati (bug modus-likuidasi-satu-tembakan).
            # State trailing per runner_id — bukan nama generik. Bila 4 runner
            # berbagi satu berkas (mis. "trailing_state.json"), tiket runner lain
            # yang kebetulan sama ID-nya akan di-restore sebagai state VALID → tahap
            # bisa terpicu ulang / best salah. Nama ber-{runner_id} memisahkan
            # domain tiket antar runner (P0, 2026-09-13).
            _trail_state_path = data_dir / f"trailing_{runner_id}.json"
            _trail_state: dict = {}
            try:
                if _trail_state_path.exists():
                    _persisted = json.loads(_trail_state_path.read_text(encoding="utf-8"))
                    _trail_state = load_trail_state(_persisted)
                    if _trail_state:
                        logger.info(
                            "State trailing di-restore dari disk: %d tiket dipertahankan",
                            len(_trail_state),
                        )
            except Exception as exc:
                logger.warning("Gagal baca trailing_state.json — mulai kosong: %s", exc)
                _trail_state = {}
            logger.info("Ekuitas saat ini: %.2f %s", equity_now, summary.currency)

            # ── Tangkap sinyal berhenti ─────────────────────────────────────────
            _stop = False

            def _on_sigterm(signum, frame):
                nonlocal _stop
                logger.info("Sinyal berhenti diterima — loop akan selesai setelah bar ini")
                _stop = True

            signal.signal(signal.SIGTERM, _on_sigterm)
            signal.signal(signal.SIGINT, _on_sigterm)

            bar_secs = TIMEFRAME_SECS.get(signal_tf, 15 * 60)
            htf_secs = TIMEFRAME_SECS.get(htf_tf, 4 * 60 * 60)
            signal_dur = pd.Timedelta(seconds=bar_secs)
            htf_dur = pd.Timedelta(seconds=htf_secs)

            lookback_sig = 1500
            lookback_htf = 1000

            logger.info("Loop dimulai — irama bar: %s (%d detik), HTF: %s (%d detik)",
                        signal_tf, bar_secs, htf_tf, htf_secs)
            _fund_iter = 0

            while not _stop:
                if not args.once:
                    _wait_for_bar(bar_secs)
                now_utc = datetime.now(timezone.utc)

                # ── Reload kalender feed tiap ~90 bar (sekitar 22 jam M15) ──
                # Feed agent di-sync tiap 15 menit oleh AutoNewsUpdater; runner
                # harus memakainya, bukan kalender yang dibekukan saat startup.
                # Interval M15 dipakai sebagai satuan. `_cal_path` adalah file
                # yang dipakai iterasi sebelumnya; bila feed agent sudah cukup
                # ber-forecast, reload berikutnya memilihnya otomatis.
                _fund_iter += 1
                if _fund_iter % RELOAD_FUND_EVERY_BARS == 0:
                    try:
                        cal, betas, cot, cot_coefficient, intermarket_bias, news_sentiment_df, _cal_path = (
                            _load_fundamental_inputs(data_dir, cfg=runner_cfg, symbol=symbol)
                        )
                        decision_fn = make_decision_fn(
                            calendar=cal,
                            betas=betas,
                            cfg=runner_cfg,
                            cot=cot if not cot.empty else None,
                            cot_coefficient=cot_coefficient,
                            intermarket_bias=intermarket_bias,
                            news_sentiment=news_sentiment_df,
                        )
                        logger.info(
                            "Reload input fundamental setiap %d bar — kalender aktif: %s (%d baris)",
                            RELOAD_FUND_EVERY_BARS,
                            _cal_path.name if _cal_path is not None else "TIDAK ADA",
                            len(cal),
                        )
                    except Exception as exc:
                        logger.warning(
                            "Reload fundamental gagal — tetap pakai input lama: %s", exc
                        )

                # ── Ambil bar historis dari MT5 ────────────────────────────────
                try:
                    sig_bars = fetch_rates(symbol, signal_tf, lookback_sig + 5)
                    htf_bars = fetch_rates(symbol, htf_tf, lookback_htf + 5)
                except Exception as exc:
                    logger.error("Gagal fetch bar: %s — skip tick ini", exc)
                    if args.once:
                        break
                    continue

                # as_of adalah bar sinyal yang baru saja tutup
                as_of = pd.Timestamp(sig_bars.index[-2])
                sig_hist = sig_bars.iloc[:-1]  # buang bar yang sedang terbentuk

                # ── Cache M1 untuk panel MTF Heatmap (hanya bar tertutup) ──
                # Bar terakhir MT5 (masih terbentuk) TIDAK boleh masuk cache —
                # heatmap menghitung sel dari bar tertutup. Menulis atomic di
                # data_feed.save_m1_cache; gagal menulis TIDAK menghentikan
                # loop keputusan (monitoring hanya konteks visual).
                try:
                    m1_bars = fetch_rates(symbol, "M1", lookback_sig + 5)
                    if len(m1_bars) > 1:
                        save_m1_cache(m1_bars.iloc[:-1], m1_cache_path)
                except Exception as exc:
                    logger.warning("Gagal menulis cache M1 heatmap: %s", exc)

                # Filter bar HTF dengan aturan waktu-tutup yang benar (seperti backtest/engine.py)
                htf_close_times = htf_bars.index + htf_dur
                htf_hist = htf_bars.loc[htf_close_times <= as_of + signal_dur]

                if htf_hist.empty:
                    logger.warning("htf_hist kosong untuk as_of %s — fallback iloc[:-1]", as_of)
                    htf_hist = htf_bars.iloc[:-1]

                write_heartbeat(heartbeat_path)
                logger.debug("Bar tutup: %s, harga close: %.3f", as_of, float(sig_hist["close"].iloc[-1]))

                # ── Buat keputusan ─────────────────────────────────────────────
                try:
                    decision = decision_fn(as_of, sig_hist, htf_hist)
                except Exception as exc:
                    logger.error("decision_fn gagal: %s — skip tick ini", exc)
                    if args.once:
                        break
                    continue

                # ── Master arbiter Hanzo AI (hanya runner "hanzo") ─────────────
                # Hanzo menimbang LAPORAN 3-core (Teknikal, Pola/Struktur,
                # Fundamental/Berita) dari Decision.rationale. Bila salah satu
                # core absen → TOLAK (tanpa LLM); bila AI mati/parse gagal/arah
                # dibantah → TOLAK (tidak ada entry baru). Verdict dicatat ke
                # rationale SEBELUM journal.record_decision agar ikut tersimpan.
                hanzo_verdict = None
                if is_hanzo:
                    try:
                        tick_pre = _get_current_tick(symbol)
                        if tick_pre is not None:
                            ref_price = float(tick_pre.ask) if decision.direction == LONG else float(tick_pre.bid)
                        else:
                            ref_price = float(sig_hist["close"].iloc[-1])
                        atr_vals = atr_series(sig_hist, runner_cfg.technical.atr_period)
                        atr_hanzo = float(atr_vals.iloc[-1]) if not atr_vals.empty else 0.0
                        headlines = _get_recent_headlines(data_dir, as_of, n=5)

                        # Evaluasi Quant Market Review (Tradermonty Lens) untuk Hanzo AI
                        quant_review = None
                        try:
                            from bot.quant.market_regime import evaluate_quant_market_review

                            quant_review = evaluate_quant_market_review(data_dir=data_dir, as_of=as_of, symbol=symbol)
                        except Exception as exc:
                            logger.debug("Evaluasi quant_review lokal gagal: %s", exc)

                        hanzo_verdict = hanzo.decide(
                            decision.rationale,
                            price=ref_price,
                            atr=atr_hanzo,
                            news_headlines=headlines,
                            quant_review=quant_review,
                            timeout_sec=20,
                        )
                        if hanzo_verdict.status == hanzo.ENTRY:
                            logger.info(
                                "Hanzo Verdict [%s]: ENTRY %d sl=%.3f tp=%.3f tf=%s | %s",
                                as_of.strftime("%Y-%m-%d %H:%M"),
                                hanzo_verdict.direction, hanzo_verdict.sl, hanzo_verdict.tp,
                                hanzo_verdict.timeframe, hanzo_verdict.alasan,
                            )
                        else:
                            logger.info(
                                "Hanzo Verdict [%s]: TOLAK (%s) — %s",
                                as_of.strftime("%Y-%m-%d %H:%M"),
                                hanzo_verdict.diputuskan_oleh, hanzo_verdict.alasan,
                            )
                        decision.rationale["hanzo_status"] = hanzo_verdict.status
                        decision.rationale["diputuskan_oleh"] = hanzo_verdict.diputuskan_oleh
                        decision.rationale["hanzo_alasan"] = hanzo_verdict.alasan
                        decision.rationale["hanzo_sl"] = hanzo_verdict.sl
                        decision.rationale["hanzo_tp"] = hanzo_verdict.tp
                        decision.rationale["hanzo_timeframe"] = hanzo_verdict.timeframe
                    except Exception as exc:
                        logger.error("Hanzo decide gagal: %s — perlakuan tolak AI mati", exc)
                        hanzo_verdict = hanzo.HanzoVerdict(
                            status=hanzo.TOLAK,
                            diputuskan_oleh=hanzo.BY_AI_MATI,
                            direction=decision.direction,
                            alasan=f"Hanzo decide exception: {exc}",
                        )
                        decision.rationale["hanzo_status"] = hanzo_verdict.status
                        decision.rationale["diputuskan_oleh"] = hanzo_verdict.diputuskan_oleh
                        decision.rationale["hanzo_alasan"] = hanzo_verdict.alasan

                decision_id = journal.record_decision(decision)
                logger.info(
                    "Keputusan [%s] arah=%d, mode=%s, style=%s, rationale keys=%s%s",
                    as_of.strftime("%Y-%m-%d %H:%M"),
                    decision.direction,
                    decision.mode,
                    args.style,
                    list(decision.rationale.keys()),
                    f" | Hanzo: {hanzo_verdict.status}" if is_hanzo else "",
                )

                # ── Perbarui ekuitas dan risk state ────────────────────────────
                try:
                    equity_now, margin_level = _get_account_equity()
                except Exception as exc:
                    logger.error("Gagal baca ekuitas: %s — skip tick ini", exc)
                    if args.once:
                        break
                    continue

                risk_state = risk_state.rolled_to(now_utc, equity_now).with_equity(equity_now)

                # ── Cek spread ─────────────────────────────────────────────────
                tick = _get_current_tick(symbol)
                if tick is None:
                    logger.warning("Tidak bisa baca tick untuk %s — skip tick ini", symbol)
                    if args.once:
                        break
                    continue

                bid, ask = float(tick.bid), float(tick.ask)
                spread_price = ask - bid
                # Batas spread: registry membatasi per-SIMBOL (emas 0,26 price-unit;
                # BTC diisi setelah kalibrasi Bagian D), profil akun membatasi
                # per-AKUN (spread_default_points). Batas efektif = yang terkecil
                # dari semua ambang yang terpasang.
                cands = [runner_cfg.execution.max_spread_points,
                         registry_for(symbol)["max_spread_points"],
                         account_profile().spread_default_points]
                max_spread = min(c for c in cands if c is not None) if any(
                    c is not None for c in cands) else None
                if max_spread is not None and spread_price > (max_spread + 1e-4):
                    logger.info(
                        "Spread %.4f > batas %.4f — menunggu spread menyempit",
                        spread_price, max_spread,
                    )
                    if args.once:
                        break
                    continue

                # ── ATR dari bar yang sudah tutup ──────────────────────────────
                from bot.quant.indicators import atr as atr_series
                atr_vals = atr_series(sig_hist, runner_cfg.technical.atr_period)
                atr = float(atr_vals.iloc[-1]) if not atr_vals.empty else 0.0

                # ── Manage posisi terbuka ──────────────────────────────────────
                open_pos = get_open_positions_by_magic(symbol, magic)
                risk_state = replace(risk_state, open_positions=len(open_pos))

                for pos in open_pos:
                    pos_dir = 1 if pos["type"] == 0 else -1  # 0=BUY, 1=SELL
                    if decision.direction != 0 and pos_dir != decision.direction:
                        logger.info(
                            "Arah berubah — menutup posisi tiket %d (dir=%d → %d)",
                            pos["ticket"], pos_dir, decision.direction,
                        )
                        try:
                            result = close_position(
                                ticket=pos["ticket"],
                                symbol=symbol,
                                volume=float(pos["volume"]),
                                position_direction=pos_dir,
                                deviation=runner_cfg.execution.deviation,
                                magic=magic,
                            )
                            if result.success:
                                pnl = float(pos.get("profit", float("nan")))
                                journal.record_trade_close(
                                    pos["ticket"],
                                    exit_price=result.price or float("nan"),
                                    exit_time=now_utc,
                                    exit_reason="arah_berubah",
                                    net_pnl=pnl,
                                )
                                risk_state = replace(risk_state, open_positions=0)
                                logger.info("Posisi tiket %d ditutup, P&L ~%.2f", pos["ticket"], pnl)
                            else:
                                logger.error(
                                    "Gagal menutup tiket %d: retcode=%s",
                                    pos["ticket"], result.retcode_name,
                                )
                        except OrderExecutionError as exc:
                            logger.error("OrderExecutionError menutup posisi: %s", exc)

                # ── Safety trailing SL + partial close (semua mode) ───────────
                # Melindungi profit yang sudah positif: pada tahap 20/40/60/80%
                # perjalanan menuju TP1, tutup 10/20/30/40% posisi dan tarik SL
                # (20% → breakeven; 40/60/80% → mengejar harga terbaik). State
                # per ticket dipertahankan (best / orig_vol / cum_closed),
                # disimpan ke disk saat bar tutup dan direstore saat restart
                # — dan tahap HANYA dicatat setelah broker MENGONFIRMASI close
                # + modify sukses (v0.20; kegagalan transient tidak menghapus
                # utang partial).
                # Jarak minimum SL dari harga di tahap trailing: atr * sl_atr_mult
                # (sama dgn SL entry di bot.risk), supaya SL nyata tidak pas di
                # harga terbaik dan langsung ter-stop oleh spread/retracement
                # sub-tick. Modus be_start (breakeven) tidak terpengaruh.
                if getattr(runner_cfg.risk, "trailing", None) is not None:
                    trail_cfg = runner_cfg.risk.trailing
                    # Ringkas: state lama yang tiketnya sudah tidak ada (posisi
                    # ditutup broker/manual) dibuang — tidak menumpuk selamanya.
                    for stale_t in [t for t in _trail_state if t not in {p["ticket"] for p in open_pos}]:
                        _trail_state.pop(stale_t, None)
                    # Jarak minimum SL live (lihat komentar blok di atas).
                    live_cfg = trail_cfg
                    if trail_cfg.min_trail_distance is None:
                        min_dist = max(
                            float(atr or 0.0) * float(getattr(runner_cfg.risk, "sl_atr_mult", 2.0)),
                            float(getattr(symbol_spec, "min_stop_distance", 0.0) or 0.0),
                        )
                        if min_dist > 0.0:
                            live_cfg = replace(trail_cfg, min_trail_distance=min_dist)
                    for pos in open_pos:
                        if pos["type"] == 0:  # BUY
                            trail_dir = LONG
                            trail_price = bid
                        else:
                            trail_dir = SHORT
                            trail_price = ask
                        trail_pos = {
                            "ticket": pos["ticket"],
                            "direction": trail_dir,
                            "entry": float(pos["price_open"]),
                            "tp": float(pos.get("tp", 0.0)),
                            "volume": float(pos["volume"]),  # residual
                        }
                        if pos.get("sl", 0.0) > 0:
                            trail_pos["sl_tp"] = float(pos["sl"])
                        action = plan_trailing_state(trail_pos, trail_price,
                                                     live_cfg, _trail_state)
                        if not action.triggered:
                            continue
                        # Lot terlalu kecil untuk dipecah → LEWATI partial close,
                        # fokus prioritas SL trail (modify). Prasyarat: volume
                        # yang akan ditutup >= volume_min broker, kalau tidak MT5
                        # menolak volume tapi skala tetap menghitungnya.
                        min_vol = getattr(symbol_spec, "volume_min", 0.01)
                        skip_partial = action.partial_volume < min_vol or \
                            action.partial_volume > pos["volume"] + 1e-9
                        # Fase komit (v0.20): tahap HANYA tercatat setelah broker
                        # mengonfirmasi SEMUA operasi tahap ini. Gagal salah satu
                        # → tidak commit → dicoba ulang bar berikutnya (utang
                        # partial tidak hilang / melipatgandakan close).
                        commit_ok = True
                        if action.partial_volume > 1e-9 and not skip_partial:
                            try:
                                cres = close_position(
                                    ticket=trail_pos["ticket"],
                                    symbol=symbol,
                                    volume=action.partial_volume,
                                    position_direction=trail_dir,
                                    deviation=runner_cfg.execution.deviation,
                                    magic=magic,
                                )
                                if cres.success:
                                    # Realisasi partial dihitung dari delta harga
                                    # (bukan pos["profit"] = P&L mengambang posisi
                                    # SISA). Per 1 lot utk tiap unit harga =
                                    # tick_value / tick_size.
                                    ppu = (
                                        symbol_spec.trade_tick_value
                                        / symbol_spec.trade_tick_size
                                    )
                                    if trail_dir == LONG:
                                        pnl_partial = (float(cres.price or 0.0) - trail_pos["entry"]) * ppu * action.partial_volume
                                    else:
                                        pnl_partial = (trail_pos["entry"] - float(cres.price or 0.0)) * ppu * action.partial_volume
                                    journal.record_trade_partial(
                                        trail_pos["ticket"],
                                        volume=action.partial_volume,
                                        price=cres.price or 0.0,
                                        profit=pnl_partial,
                                        closed_at=now_utc,
                                    )
                                else:
                                    commit_ok = False
                                    logger.error(
                                        "Partial close tiket %d tahap %.0f%% gagal: %s — "
                                        "tahap TIDAK dicatat, diulang bar berikutnya",
                                        trail_pos["ticket"], action.stage_pct, cres.retcode_name,
                                    )
                            except OrderExecutionError as exc:
                                commit_ok = False
                                logger.error(
                                    "Gagal partial close tiket %d: %s — tahap TIDAK dicatat",
                                    trail_pos["ticket"], exc,
                                )
                        elif skip_partial and action.partial_volume > 1e-9:
                            logger.info(
                                "Lot %s terlalu kecil untuk partial (perlu >= %.2f) — "
                                "trailing SL saja pada tiket %d tahap %.0f%%",
                                trail_pos.get("volume"), min_vol,
                                trail_pos["ticket"], action.stage_pct,
                            )
                        if action.sl_to is not None:
                            try:
                                mres = modify_position_sltp(
                                    ticket=trail_pos["ticket"],
                                    symbol=symbol,
                                    sl=action.sl_to,
                                    tp=None,
                                    deviation=runner_cfg.execution.deviation,
                                    magic=magic,
                                )
                                if mres.success:
                                    logger.info(
                                        "Trail tiket %d tahap=%d%% f=%.2f tutup=%.2f lot SL=%.3f",
                                        trail_pos["ticket"], int(round(action.stage_pct)),
                                        action.f, action.partial_volume, action.sl_to,
                                    )
                                else:
                                    commit_ok = False
                                    logger.error(
                                        "Modify SL tiket %d tahap %.0f%% gagal: %s — "
                                        "tahap TIDAK dicatat, diulang bar berikutnya",
                                        trail_pos["ticket"], action.stage_pct, mres.retcode_name,
                                    )
                            except OrderExecutionError as exc:
                                commit_ok = False
                                logger.error(
                                    "Gagal modify SL tiket %d: %s — tahap TIDAK dicatat",
                                    trail_pos["ticket"], exc,
                                )
                        if commit_ok:
                            commit_trailing_state(_trail_state, trail_pos["ticket"], action)
                        else:
                            logger.warning(
                                "Tahap %.0f%% tiket %d BELUM dicatat — require sukses",
                                action.stage_pct, trail_pos["ticket"],
                            )

                # Perbarui posisi terbuka setelah kemungkinan penutupan (arah + partial)
                open_pos = get_open_positions_by_magic(symbol, magic)
                risk_state = replace(risk_state, open_positions=len(open_pos))

                # ── Cek status RiskGuard EA sebelum entry baru ─────────────────
                rg_status = baca_status(require_present=False)
                if rg_status.state != "tidak_ada" and not rg_status.boleh_kirim_order:
                    logger.warning("RiskGuard EA memblokir order: state=%s, detail=%s",
                                   rg_status.state, rg_status.detail)
                    if args.once:
                        break
                    continue

                # ── Entry baru bila ada sinyal dan tidak ada posisi ────────────
                if not open_pos:
                    # ── Gerbang Master Arbiter Hanzo AI (runner "hanzo") ──────
                    # Aturan pemilik: AI mati / bahan tidak lengkap → TIDAK ada
                    # entry baru. Tidak ada fallback deterministik untuk MEMBUKA
                    # posisi. Posisi yang sudah terbuka tetap dikelola di atas oleh
                    # exit-management (trailing/partial) — tidak ikut diblokir.
                    if is_hanzo:
                        if hanzo_verdict is None or hanzo_verdict.status != hanzo.ENTRY:
                            oleh = hanzo_verdict.diputuskan_oleh if hanzo_verdict else "tidak_dieksekusi"
                            alasan = hanzo_verdict.alasan if hanzo_verdict else "verdict kosong"
                            logger.info(
                                "Hanzo AI MENOLAK entry baru: status=%s oleh=%s — %s",
                                hanzo_verdict.status if hanzo_verdict else "NONE",
                                oleh, alasan,
                            )
                            if args.once:
                                break
                            continue

                    structural_sl = None
                    structural_tp = None
                    if is_hanzo and hanzo_verdict is not None and hanzo_verdict.status == hanzo.ENTRY:
                        # SL/TP EKSPLISIT dari Hanzo AI (aturan pemilik #3:
                        # "MARKET order + SL/TP dari Hanzo"). plan_order memberikan
                        # prioritas pada structural_sl/structural_tp sambil tetap
                        # menegakkan jarak min broker + formula sizing.
                        if hanzo_verdict.sl is not None and hanzo_verdict.tp is not None:
                            structural_sl = float(hanzo_verdict.sl)
                            structural_tp = float(hanzo_verdict.tp)
                            logger.info(
                                "Level SL/TP dari Hanzo AI: SL=%.3f, TP=%.3f",
                                structural_sl, structural_tp,
                            )
                    elif getattr(runner_cfg.risk, "use_solid_order_blocks", False) and sig_hist is not None and len(sig_hist) > 10:
                        from bot.quant.levels import order_block_sl_tp
                        import math
                        entry_p = ask if decision.direction == LONG else bid
                        buffer_val = runner_cfg.risk.order_block_buffer_points * symbol_spec.point
                        spread_val = max(spread_price, symbol_spec.point * 160)
                        ob_res = order_block_sl_tp(
                            price=entry_p,
                            direction=decision.direction,
                            df=sig_hist,
                            n=getattr(runner_cfg.risk, "order_block_swing_n", 5),
                            front_run_buffer=buffer_val,
                            spread_buffer=spread_val,
                        )
                        if math.isfinite(ob_res["sl"]):
                            structural_sl = ob_res["sl"]
                        if math.isfinite(ob_res["tp"]):
                            structural_tp = ob_res["tp"]

                    active_risk_cfg = get_effective_risk_config(runner_id=runner_id, base=runner_cfg.risk)
                    # ATR-risk adjustment dari rezim mode dinamis (Tradermonty Lens):
                    # RISK_OFF (mult > 1) memperbesar ATR efektif → lot lebih kecil
                    # (mitigasi tail risk saat stress pasar).
                    atr_risk_mult = float(decision.rationale.get("atr_risk_mult") or 1.0)
                    plan_atr = atr * atr_risk_mult if atr_risk_mult > 0.0 else atr
                    plan: OrderPlan | None = plan_order(
                        direction=decision.direction,
                        equity=equity_now,
                        bid=bid,
                        ask=ask,
                        atr=plan_atr,
                        spec=symbol_spec,
                        cfg=active_risk_cfg,
                        state=risk_state,
                        now=now_utc,
                        margin_level_pct=margin_level,
                        structural_sl=structural_sl,
                        structural_tp=structural_tp,
                    )

                    if plan is not None:
                        logger.info(
                            "Entry %s: lot=%.2f, entry=%.3f, SL=%.3f, TP=%.3f",
                            plan.name, plan.lot, plan.entry_price, plan.sl, plan.tp,
                        )
                        try:
                            result = send_market_order(
                                plan=plan,
                                symbol=symbol,
                                deviation=runner_cfg.execution.deviation,
                                magic=magic,
                            )
                            if result.success:
                                journal.record_trade_open(
                                    ticket=result.ticket,
                                    magic=magic,
                                    symbol=symbol,
                                    direction=plan.direction,
                                    lot=plan.lot,
                                    entry_price=result.price,
                                    sl=plan.sl,
                                    tp=plan.tp,
                                    entry_time=now_utc,
                                    decision_id=decision_id,
                                )
                                risk_state = replace(risk_state, open_positions=1)
                                logger.info(
                                    "Order berhasil dikirim: tiket %d, magic %d",
                                    result.ticket, magic,
                                )
                                try:
                                    from bot.ai_advisor import record_ai_decision, get_next_open_code
                                    dir_str = "BUY" if plan.direction == 1 else "SELL"
                                    open_code = get_next_open_code(increment=True)
                                    sl_dist = abs(result.price - plan.sl) if plan.sl > 0 else 0.0
                                    tp_dist = abs(plan.tp - result.price) if plan.tp > 0 else 0.0
                                    rr_ratio = f"1:{(tp_dist / sl_dist):.2f}" if (sl_dist > 0 and tp_dist > 0) else "1:2.00"
                                    if is_hanzo and hanzo_verdict is not None:
                                        ob_note = f"Hanzo AI ({hanzo_verdict.diputuskan_oleh}): {hanzo_verdict.alasan[:120]}"
                                    elif structural_sl is not None and structural_sl > 0:
                                        ob_note = f"Solid OB SL={structural_sl:,.3f}, TP={structural_tp:,.3f}"
                                    else:
                                        ob_note = "ATR Standard Buffer"
                                    record_ai_decision(
                                        runner_id=runner_id,
                                        symbol=symbol,
                                        direction=dir_str,
                                        prev_direction="FLAT",
                                        current_price=result.price,
                                        sl=plan.sl,
                                        tp=plan.tp,
                                        rr_str=rr_ratio,
                                        tech_score=float(decision.rationale.get("tech_strength", 0.80)),
                                        fund_score=float(decision.rationale.get("fund_score", 0.0)),
                                        order_block_info=ob_note,
                                        ticket=result.ticket,
                                        open_code=open_code,
                                        use_ai_api=True,
                                    )
                                except Exception as ai_exc:
                                    logger.warning("Gagal mencatat AI decision log: %s", ai_exc)
                            else:
                                logger.error(
                                    "Order ditolak broker: retcode=%s (%s)",
                                    result.retcode_name, result.comment,
                                )
                        except OrderExecutionError as exc:
                            logger.error("OrderExecutionError mengirim order: %s", exc)

                # ── Persist state trailing ke disk ────────────────────────────
                # Tiap bar tutup: watchdog restart pada HANZTRADE memunculkan
                # process baru; tanpa persist, state hilang dan posisi yang sudah
                # melewati tahap awal ter-likuidasi semua sekaligus (v0.19 bug).
                if _trail_state:
                    try:
                        _trail_state_path.write_text(
                            json.dumps(serialize_trail_state(_trail_state), indent=2),
                            encoding="utf-8",
                        )
                    except Exception as exc:
                        logger.warning("Gagal menulis %s: %s", _trail_state_path.name, exc)

                if args.once:
                    logger.info("Mode --once aktif: iterasi 1 selesai, keluar.")
                    break

    logger.info("Bot live selesai bersih")
    return 0


if __name__ == "__main__":
    # Pastikan rootdir ada di sys.path
    root_dir = str(Path(__file__).resolve().parent.parent)
    if root_dir not in sys.path:
        sys.path.insert(0, root_dir)
    raise SystemExit(main())
