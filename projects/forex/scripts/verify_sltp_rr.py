"""Verifikasi end-to-end % SL/TP + preset RR melalui `plan_order` (murni).

Tidak menyentuh MT5. Menulis `logs/risk_overrides.json` sementara lalu
menghapusnya di finally — membuktikan override benar-benar memberi bentuk ke
SL/TP yang dikirim `live_runner` (bukan hanya field config yang terbaca).

Bagi dua kasus:
  - C5: sl_tp_mode="percent" → jarak SL = sl_pct*harga, TP = tp_pct*harga
  - C6: tp_r_multiple preset ("1:0.5"/"1:1.5"/"1:2.0"/"1:3.0") → RR terpenuhi

Prasyarat murni, bebas koneksi.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datetime import datetime, timezone

from bot.config import LOG_DIR, get_effective_risk_config
from bot.core.contracts import LONG
from bot.risk import RiskState, SymbolSpec, plan_order

OVR = Path(LOG_DIR) / "risk_overrides.json"

# SymbolSpec minimal — panjang tick/value dipakai plan_order untuk lot; SL/TP
# dinaikkan di sini memakai harga uji, bukan tick.
_SPEC = SymbolSpec(
    name="XAUUSDm", digits=3, point=0.001, volume_min=0.01, volume_step=0.01,
    volume_max=200.0, trade_tick_value=0.1, trade_tick_size=0.001,
    trade_stops_level=0,
)


def _state() -> RiskState:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return RiskState(
        day=today, equity_at_day_start=150000.0, peak_equity=150000.0,
        realized_pnl_today=0.0, open_positions=0, killed=False,
    )


def _plan(price: float, overrides: dict):
    OVR.write_text(json.dumps({"global": overrides}), encoding="utf-8")
    try:
        cfg = get_effective_risk_config({})
        plan = plan_order(
            direction=LONG, equity=150000.0, bid=price - 0.001, ask=price,
            atr=6.0, spec=_SPEC, cfg=cfg, state=_state(),
            now=datetime.now(timezone.utc),
        )
        return cfg, plan
    finally:
        OVR.unlink(missing_ok=True)


def main() -> int:
    price = 4350.0
    failures = 0

    # ── C5: % SL/TP mode ─────────────────────────────────────────────────────
    print("=== C5: sl_tp_mode=percent ===")
    cfg, plan = _plan(price, {"sl_tp_mode": "percent", "sl_pct": 0.001, "tp_pct": 0.002})
    if plan is None:
        print("GAGAL: plan None"); failures += 1
    else:
        d_sl = price - plan.sl
        d_tp = plan.tp - price
        print(f"  SL={plan.sl:.3f} (-{d_sl:.3f} = {d_sl/price:.4%} harga)")
        print(f"  TP={plan.tp:.3f} (+{d_tp:.3f} = {d_tp/price:.4%} harga)")
        if abs(d_sl / price - 0.001) > 1e-6:
            print("  GAGAL: SL bukan 0.1% harga"); failures += 1
        if abs(d_tp / price - 0.002) > 1e-6:
            print("  GAGAL: TP bukan 0.2% harga"); failures += 1

    # ── C6: preset RR ────────────────────────────────────────────────────────
    print("\n=== C6: preset RR ===")
    for label in ("1:0.5", "1:1.5", "1:2.0", "1:3.0"):
        _, plan = _plan(price, {"tp_r_multiple": label})
        if plan is None:
            print(f"  RR({label}) GAGAL: plan None"); failures += 1
            continue
        d_sl = price - plan.sl
        d_tp = plan.tp - price
        rr = d_tp / d_sl if d_sl > 0 else float("nan")
        expected = float(label.split(":")[1])
        ok = abs(rr - expected) < 1e-6 and d_sl > 0
        print(f"  RR({label}) -> sl={plan.sl:.2f} tp={plan.tp:.2f} "
              f"RR terukur={rr:.4f} [{'OK' if ok else 'GAGAL'}]" + ("" if ok else f" (harap {expected})"))
        if not ok:
            failures += 1

    print()
    if failures:
        print(f"{failures} GAGAL.")
        return 1
    print("C5+C6 PASS — % SL/TP & mixed preset RR terpenuhi lewat plan_order.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())