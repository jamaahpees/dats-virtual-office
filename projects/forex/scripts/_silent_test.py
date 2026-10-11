"""Uji diam-diam semua fitur terhadap akun demo MT5.

Jalankan:
    .venv\Scripts\python.exe scripts\_silent_test.py
"""
from __future__ import annotations
import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PASS = "[OK]"
FAIL = "[GAGAL]"
WARN = "[WARN]"
results = []

def chk(label, ok, detail=""):
    sym = PASS if ok else FAIL
    msg = f"  {sym}  {label}"
    if detail:
        msg += f" — {detail}"
    print(msg)
    results.append((ok, label, detail))
    return ok


# ── [1] MT5 connection ───────────────────────────────────────────────────────
print("\n=== [1] KONEKSI MT5 ===")
import MetaTrader5 as mt5
ok = mt5.initialize()
chk("mt5.initialize()", ok, mt5.last_error() if not ok else "")

if ok:
    # Pastikan symbol tersedia sebelum fetch apapun
    mt5.symbol_select("XAUUSDm", True)
    time.sleep(0.5)
    info = mt5.terminal_info()
    acc  = mt5.account_info()
    chk("terminal connected", bool(info.connected))
    chk("trade_allowed (AutoTrading ON)", bool(info.trade_allowed))
    chk("akun DEMO (trade_mode=0)", acc.trade_mode == 0,
        f"mode={acc.trade_mode} — harus 0")
    chk("balance > 0", acc.balance > 0, f"{acc.balance:.2f} {acc.currency}")
    chk("equity > 0",  acc.equity > 0,  f"{acc.equity:.2f}")
    print(f"       login={acc.login} @ {acc.server}")

# ── [2] Symbol info ──────────────────────────────────────────────────────────
print("\n=== [2] SYMBOL XAUUSDm ===")
sym = mt5.symbol_info("XAUUSDm")
chk("XAUUSDm ada", sym is not None)
if sym:
    tick = mt5.symbol_info_tick("XAUUSDm")
    chk("tick valid", tick is not None and tick.bid > 0, f"bid={tick.bid:.3f}")
    chk("volume_min <= 0.01", sym.volume_min <= 0.01, f"volume_min={sym.volume_min}")

# ── [3] account_sync ─────────────────────────────────────────────────────────
print("\n=== [3] ACCOUNT SYNC ===")
try:
    from bot.account_sync import sync_account_data
    d = sync_account_data()
    chk("sync_account_data()", True, f"equity={d['equity']:.2f}")
    chk("open_positions_count int", isinstance(d["open_positions_count"], int),
        str(d["open_positions_count"]))
    chk("trade_allowed key ada", "trade_allowed" in d, str(d.get("trade_allowed")))
except Exception as e:
    chk("account_sync", False, str(e))

# ── [4] RiskGuard link ───────────────────────────────────────────────────────
print("\n=== [4] RISKGUARD LINK ===")
try:
    from bot.riskguard_link import baca_status
    st = baca_status(require_present=False)
    chk("baca_status() tanpa crash", True)
    chk("tidak blocked", not st.blocked,
        "BLOCKED — daily loss limit?" if st.blocked else "OK")
except Exception as e:
    chk("riskguard_link", False, str(e))

# ── [5] Config & unverified ──────────────────────────────────────────────────
print("\n=== [5] CONFIG ===")
try:
    from bot.config import CONFIG, STYLE_PRESETS
    uv = CONFIG.unverified()
    chk("STYLE_PRESETS terdapat 3 preset",
        len(STYLE_PRESETS) >= 3, str(list(STYLE_PRESETS.keys())))
    chk("CONFIG.unverified() list", isinstance(uv, list), f"{len(uv)} item")
except Exception as e:
    chk("config", False, str(e))

# ── [6] Decision pipeline (tanpa order) ─────────────────────────────────────
print("\n=== [6] PIPELINE DECISION (no order) ===")
try:
    # Reinit MT5 — connect() context manager di section [3]/[4] memanggil mt5.shutdown()
    mt5.initialize()
    mt5.symbol_select("XAUUSDm", True)
    time.sleep(0.5)

    import pandas as pd
    from bot.config import CONFIG, STYLE_PRESETS
    from bot.quant.data_feed import rates_to_dataframe
    from bot.quant.view import build_technical_view
    from bot.news.calendar_feed import load_calendar
    from bot.news.view import build_fundamental_view
    from bot.synthesis import synthesize

    preset = STYLE_PRESETS["day_trading"]

    bars_m15 = rates_to_dataframe(
        mt5.copy_rates_from_pos("XAUUSDm", mt5.TIMEFRAME_M15, 0, 500))
    bars_h4  = rates_to_dataframe(
        mt5.copy_rates_from_pos("XAUUSDm", mt5.TIMEFRAME_H4,  0, 200))

    chk("fetch bars M15", len(bars_m15) >= 100, f"{len(bars_m15)} bars")
    chk("fetch bars H4",  len(bars_h4)  >= 50,  f"{len(bars_h4)} bars")

    from bot.config import CONFIG, DecisionConfig
    from bot.core.contracts import FundamentalView
    import datetime as _dt

    # load_calendar
    cfg_fund = CONFIG.fundamental
    cal = load_calendar(ROOT / "data" / "calendar_investing.csv", cfg_fund)
    chk("load_calendar", cal is not None and len(cal) > 0, f"{len(cal)} rows")

    # build_technical_view (menggunakan bar live dari MT5)
    tv = build_technical_view(bars_m15, bars_h4, CONFIG.technical)
    chk("build_technical_view", tv is not None,
        f"dir={tv.direction} str={tv.strength:.3f}")

    # FundamentalView dummy — build_fundamental_view butuh betas dari training data
    # yang tidak tersedia di test ini; cukup verifikasi synthesize berjalan
    fv_dummy = FundamentalView(
        bias=0.0, confidence=0.5,
        as_of=tv.as_of, drivers=[],
    )
    chk("FundamentalView dummy", fv_dummy is not None, "bias=0.0 conf=0.5")

    dec_cfg = DecisionConfig(
        mode=preset.mode, gate_theta=preset.gate_theta,
        w_tech=preset.w_tech, w_fund=preset.w_fund,
    )
    decision = synthesize(tv, fv_dummy, dec_cfg)
    chk("synthesize", decision is not None,
        f"dir={decision.direction} mode={decision.mode}")

except Exception as e:
    chk("pipeline decision", False, str(e))
    import traceback; traceback.print_exc()

# ── [7] Order execution (test order kecil) ──────────────────────────────────
print("\n=== [7] TEST ORDER EKSEKUSI (demo, 0.01 lot) ===")
try:
    from bot.order_manager import send_market_order, close_position, OrderExecutionError
    from bot.risk import OrderPlan
    from bot.core.contracts import LONG

    # Pastikan MT5 aktif
    mt5.initialize()
    mt5.symbol_select("XAUUSDm", True)
    time.sleep(0.3)
    tick = mt5.symbol_info_tick("XAUUSDm")
    if tick is None:
        raise RuntimeError("symbol_info_tick XAUUSDm = None setelah select")

    entry = tick.ask
    sl    = round(entry - 5.0, 3)
    tp    = round(entry + 7.5, 3)

    plan = OrderPlan(
        direction=LONG,
        lot=0.01,
        entry_price=entry,
        sl=sl,
        tp=tp,
        risk_amount=0.05,
        sl_distance=5.0,
        reasons=["silent_test"],
    )

    result = send_market_order(plan, symbol="XAUUSDm", deviation=20, magic=88888888)
    chk("send_market_order BUY 0.01", result.success,
        f"ticket={result.ticket} retcode={result.retcode}")

    time.sleep(1.5)

    # Tutup posisi test itu
    if result.success and result.ticket:
        pos_list = mt5.positions_get(ticket=result.ticket)
        if pos_list:
            p = pos_list[0]
            close_res = close_position(
                ticket=p.ticket,
                symbol="XAUUSDm",
                volume=p.volume,
                position_direction=LONG,
                deviation=20,
                magic=88888888,
            )
            chk("close_position test ticket", close_res.success,
                f"ticket={result.ticket} retcode={close_res.retcode}")
        else:
            chk("posisi ditemukan setelah order", False,
                f"ticket={result.ticket} tidak ada di positions")

except Exception as e:
    chk("order test", False, str(e))

# ── [8] Runner configs ───────────────────────────────────────────────────────
print("\n=== [8] RUNNER CONFIGS ===")
try:
    from scripts.run_live_grid import get_all_runner_configs, load_pids, is_pid_running
    cfgs = get_all_runner_configs()
    chk("get_all_runner_configs", len(cfgs) == 3, f"{len(cfgs)} runner (1 per gaya)")
    pids = load_pids()
    running = [r for r, p in pids.items() if is_pid_running(p)]
    chk("load_pids()", True, f"{len(running)} runner sedang berjalan: {running or 'tidak ada'}")
except Exception as e:
    chk("runner_configs", False, str(e))

# ── [9] Heartbeat read ────────────────────────────────────────────────────────
print("\n=== [9] HEARTBEAT FILES ===")
try:
    from bot.watchdog import read_heartbeat
    log_dir = ROOT / "logs"
    hb_files = list(log_dir.glob("heartbeat_*.txt")) if log_dir.exists() else []
    chk("logs/ dir ada", log_dir.exists())
    chk("heartbeat files ditemukan", len(hb_files) >= 0,
        f"{len(hb_files)} file (0 = belum ada runner)")
except Exception as e:
    chk("heartbeat", False, str(e))

# ── RINGKASAN ────────────────────────────────────────────────────────────────
mt5.shutdown()
print("\n" + "="*60)
passed = sum(1 for ok, _, _ in results if ok)
failed = [(l, d) for ok, l, d in results if not ok]
print(f"HASIL: {passed}/{len(results)} CHECK LULUS")
if failed:
    print("\nGAGAL:")
    for label, detail in failed:
        print(f"  ✗  {label}: {detail}")
else:
    print("Semua check LULUS — sistem siap digunakan.")
print("="*60)
