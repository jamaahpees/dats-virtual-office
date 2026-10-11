# -*- coding: utf-8 -*-
"""Test posisi per-gaya (scalping/day_trading/swing) — buka-tutup di DEMO.

Menggunakan jalur keputusan ASLI tiap preset (build_technical_view + synthesize
mengikuti mode preset) lalu order via bot/risk.py -> order_manager dengan magic
runner masing-masing. TIDAK menambah trial: hanya verifikasi path, tidak
mempelajari data baru.

Sengaja di-underscore: helper uji, bukan skrip distribusi.
"""

from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5  # noqa: E402


def main():
    if not mt5.initialize():
        print(f"[GAGAL] mt5.initialize: {mt5.last_error()}")
        return 1

    info = mt5.terminal_info()
    if info is None:
        print(f"[GAGAL] terminal_info: {mt5.last_error()}")
        return 1
    print(f"AutoTrading: trade_allowed={info.trade_allowed}")

    # Magic runner asli (jangan hardcode — baca dari grid)
    from scripts.run_live_grid import get_all_runner_configs
    from bot.config import STYLE_PRESETS, CONFIG, DecisionConfig
    from bot.core.contracts import FundamentalView, LONG, SHORT, FLAT
    from bot.quant.data_feed import rates_to_dataframe
    from bot.quant.view import build_technical_view
    from bot.synthesis import synthesize
    from bot.risk import OrderPlan
    from bot.order_manager import send_market_order, close_position

    cfgs = {c["style"]: c for c in get_all_runner_configs()}
    print(f"Runner configs: {len(cfgs)} ({', '.join(sorted(cfgs))})\n")

    NFETCH = {"M1": 2000, "M15": 2000, "H4": 600, "D1": 400}
    TFMAP = {"M1": mt5.TIMEFRAME_M1, "M15": mt5.TIMEFRAME_M15,
             "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}

    results = []
    for style, preset in STYLE_PRESETS.items():
        print(f"--- {style} ({preset.signal_tf}->{preset.htf_tf}, mode={preset.mode}) ---")
        cfg = cfgs[style]
        magic = cfg["magic"]
        symbol = cfg["symbol"]

        mt5.symbol_select(symbol, True)
        time.sleep(0.2)

        # Bar signal + htf dari MT5 (bar tertutup yang terakhir = M5 dst. baris terakhir)
        sig = rates_to_dataframe(
            mt5.copy_rates_from_pos(symbol, TFMAP[preset.signal_tf], 0, NFETCH[preset.signal_tf]))
        htf = rates_to_dataframe(
            mt5.copy_rates_from_pos(symbol, TFMAP[preset.htf_tf], 0, NFETCH[preset.htf_tf]))

        # Buang bar yang MASIH BERJALAN: MT5 copy_rates bar terakhir (baris -1)
        # adalah bar terbuka. Semua bar sebelumnya sudah tutup.
        sig_closed = sig.iloc[:-1]
        htf_closed = htf.iloc[:-1]

        print(f"  bars signal={len(sig_closed)} htf={len(htf_closed)}")
        try:
            tv = build_technical_view(sig_closed, htf_closed, CONFIG.technical)
        except Exception as e:
            print(f"  [SKIP] build_technical_view gagal: {e}")
            results.append({"style": style, "ok": False, "detail": f"build_technical_view: {e}"})
            continue

        fv_dummy = FundamentalView(bias=0.0, confidence=0.5, as_of=tv.as_of, drivers=[])
        dec_cfg = DecisionConfig(
            mode=preset.mode, gate_theta=preset.gate_theta,
            w_tech=preset.w_tech, w_fund=preset.w_fund,
        )
        decision = synthesize(tv, fv_dummy, dec_cfg)

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            results.append({"style": style, "ok": False, "detail": "symbol_info_tick None"})
            continue

        # Arah asli dari pipeline. Saat FLAT, tetap buka test BUY kecil untuk
        # membuktikan magic runner valid di server, lalu tutup.
        use_dir = decision.direction
        if use_dir == FLAT:
            use_dir = LONG
            print(f"  decision=FLAT -> buka test BUY 0.01 (verifikasi magic)")

        entry = tick.ask if use_dir == LONG else tick.bid
        span = 15.0 if preset.signal_tf in ("H4", "D1") else 5.0
        sl = entry - span if use_dir == LONG else entry + span
        tp = entry + span * 1.5 if use_dir == LONG else entry - span * 1.5
        plan = OrderPlan(
            direction=use_dir,
            lot=0.01,
            entry_price=entry,
            sl=round(sl, 3),
            tp=round(tp, 3),
            risk_amount=0.05,
            sl_distance=span,
            reasons=["_per_gaya_order_test"],
        )
        res = send_market_order(plan, symbol=symbol, deviation=20, magic=magic)
        print(f"  open  -> dir={'LONG' if use_dir==LONG else 'SHORT'} magic={magic} "
              f"success={res.success} ticket={res.ticket} retcode={res.retcode}")
        if not res.success:
            results.append({"style": style, "ok": False,
                            "detail": f"open retcode={res.retcode}"})
            continue

        time.sleep(1.5)
        pos = mt5.positions_get(ticket=res.ticket)
        if not pos:
            results.append({"style": style, "ok": False, "detail": "ticket tidak ditemukan"})
            continue
        p = pos[0]
        cdir = LONG if p.type == mt5.POSITION_TYPE_BUY else SHORT
        cres = close_position(ticket=p.ticket, symbol=symbol, volume=p.volume,
                              position_direction=cdir, deviation=20, magic=magic)
        print(f"  close -> success={cres.success} retcode={cres.retcode}")
        results.append({"style": style, "ok": cres.success,
                        "detail": f"ticket={res.ticket} retcode_open={res.retcode} "
                                  f"retcode_close={cres.retcode}"})

    print("\n=== RANGKUMAN PER-GAYA ===")
    ok = 0
    for r in results:
        print(f"  [{'OK' if r['ok'] else 'GAGAL':5s}] {r['style']:12s} {r['detail']}")
        ok += r["ok"]
    n_open = mt5.positions_total()
    print(f"\n{ok}/{len(results)} lulus. Posisi tersisa di MT5: {n_open}")
    mt5.shutdown()
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())