"""Uji bot.risk — prioritas tertinggi menurut BUKU_PUTIH.md bagian Verifikasi Fase 3-4."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from bot.config import RiskConfig
from bot.core.contracts import FLAT, LONG, SHORT
from bot.risk import RiskState, SymbolSpec, calculate_lot, compute_levels, plan_order

UTC = timezone.utc


def xauusd_spec(**overrides) -> SymbolSpec:
    base = dict(
        name="XAUUSD",
        digits=2,
        point=0.01,
        volume_min=0.01,
        volume_step=0.01,
        volume_max=50.0,
        # 1 lot = 100 oz -> pergerakan harga $1 bernilai $100 untuk 1 lot.
        trade_tick_value=1.0,
        trade_tick_size=0.01,
        trade_stops_level=50,  # 0,50 dalam satuan harga
    )
    base.update(overrides)
    return SymbolSpec(**base)


def fresh_state(equity: float = 1000.0, day: str = "2026-09-05") -> RiskState:
    return RiskState(day=day, equity_at_day_start=equity, peak_equity=equity)


# ── Sizing: rugi harus tepat sama dengan risk_per_trade_pct ─────────────────

def test_sizing_loses_exactly_risk_pct_when_sl_hit():
    cfg = RiskConfig(risk_per_trade_pct=0.5, hard_lot_cap=10.0)
    spec = xauusd_spec()
    equity = 1000.0
    sl_distance = 5.0  # $5 pergerakan harga

    lot, notes = calculate_lot(equity, sl_distance, spec, cfg)
    assert lot > 0, notes

    actual_loss = lot * sl_distance * spec.money_per_price_unit
    expected_loss = equity * (cfg.risk_per_trade_pct / 100.0)

    # Toleransi dari pembulatan ke volume_step (0,01 lot).
    step_loss = spec.volume_step * sl_distance * spec.money_per_price_unit
    assert actual_loss <= expected_loss + 1e-9
    assert expected_loss - actual_loss <= step_loss + 1e-9


@pytest.mark.parametrize("equity", [1000.0, 25000.0, 100000.0])
def test_sizing_scales_with_equity(equity):
    # equity=500 sengaja tidak diuji di sini: dengan SL $5 (=$500/lot) dan risiko
    # 0,5%, anggaran risikonya ($2,5) di bawah kerugian satu lot minimum ($5) —
    # penolakan yang benar, sudah ditutup test_lot_below_volume_min_returns_zero.
    cfg = RiskConfig(risk_per_trade_pct=0.5, hard_lot_cap=1000.0)
    spec = xauusd_spec(volume_max=1000.0)
    lot, notes = calculate_lot(equity, sl_distance=5.0, spec=spec, cfg=cfg)
    assert lot > 0, notes
    loss = lot * 5.0 * spec.money_per_price_unit
    assert loss <= equity * (cfg.risk_per_trade_pct / 100.0) + 1e-9


# ── hard_lot_cap tidak pernah boleh dilampaui ────────────────────────────────

@pytest.mark.parametrize("equity", [1e6, 1e8, 1e12])
def test_hard_lot_cap_never_exceeded_even_with_extreme_equity(equity):
    cfg = RiskConfig(risk_per_trade_pct=5.0, hard_lot_cap=0.10)
    spec = xauusd_spec(volume_max=10_000.0)
    lot, notes = calculate_lot(equity, sl_distance=0.5, spec=spec, cfg=cfg)
    assert lot <= cfg.hard_lot_cap + 1e-12, notes


def test_hard_lot_cap_respected_even_with_tiny_sl_distance():
    cfg = RiskConfig(risk_per_trade_pct=1.0, hard_lot_cap=0.10)
    spec = xauusd_spec(volume_max=10_000.0)
    # SL sangat sempit -> raw_lot akan sangat besar tanpa pengaman.
    lot, notes = calculate_lot(100_000.0, sl_distance=0.01, spec=spec, cfg=cfg)
    assert lot <= cfg.hard_lot_cap + 1e-12, notes


def test_lot_below_volume_min_returns_zero_instead_of_rounding_up():
    """Menaikkan lot ke volume_min akan melanggar batas risiko yang ditetapkan —
    harus menolak entry, bukan diam-diam mengambil risiko lebih besar."""
    cfg = RiskConfig(risk_per_trade_pct=0.01, hard_lot_cap=10.0)
    spec = xauusd_spec(volume_min=0.01)
    lot, notes = calculate_lot(equity=50.0, sl_distance=20.0, spec=spec, cfg=cfg)
    assert lot == 0.0
    assert any("volume_min" in n for n in notes)


# ── Daily loss limit menghentikan entry baru ─────────────────────────────────

def test_daily_loss_limit_blocks_new_entries():
    cfg = RiskConfig(daily_loss_limit_pct=2.0)
    spec = xauusd_spec()
    state = fresh_state(equity=1000.0)
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # Equity turun 2,5% dari saldo awal hari -> melewati limit 2%.
    equity_now = 975.0

    plan = plan_order(
        direction=LONG, equity=equity_now, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is None


def test_daily_loss_limit_resets_on_new_utc_day():
    cfg = RiskConfig(daily_loss_limit_pct=2.0)
    spec = xauusd_spec()
    state = fresh_state(equity=2000.0, day="2026-09-04")
    next_day = datetime(2026, 9, 5, 1, 0, tzinfo=UTC)

    # Equity "kemarin" turun jauh, tapi hari sudah berganti -> limit dihitung ulang.
    # atr=1.0 dipakai agar lot minimum tetap masuk anggaran risiko 0,5% (bukan
    # bagian yang diuji di sini — lihat test_sizing_* untuk itu).
    plan = plan_order(
        direction=LONG, equity=1980.0, bid=1999.0, ask=2000.0, atr=1.0,
        spec=spec, cfg=cfg, state=state, now=next_day,
    )
    assert plan is not None


def test_kill_switch_blocks_regardless_of_daily_state():
    cfg = RiskConfig(daily_loss_limit_pct=2.0, max_dd_killswitch_pct=10.0)
    spec = xauusd_spec()
    state = RiskState(
        day="2026-09-05", equity_at_day_start=1000.0, peak_equity=1000.0, killed=True
    )
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
    plan = plan_order(
        direction=LONG, equity=1000.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is None


def test_max_drawdown_killswitch_blocks_entry():
    cfg = RiskConfig(max_dd_killswitch_pct=10.0, daily_loss_limit_pct=50.0)
    spec = xauusd_spec()
    state = fresh_state(equity=1000.0)
    state = RiskState(day=state.day, equity_at_day_start=1000.0, peak_equity=1200.0)
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # (1200 - 1080) / 1200 = 10% -> tepat di ambang, harus diblokir.
    plan = plan_order(
        direction=LONG, equity=1080.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is None


def test_max_open_positions_blocks_additional_entry():
    cfg = RiskConfig(max_open_positions=1)
    spec = xauusd_spec()
    state = RiskState(
        day="2026-09-05", equity_at_day_start=1000.0, peak_equity=1000.0, open_positions=1
    )
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
    plan = plan_order(
        direction=LONG, equity=1000.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is None


def test_flat_direction_never_produces_a_plan():
    cfg = RiskConfig()
    spec = xauusd_spec()
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
    plan = plan_order(
        direction=FLAT, equity=1000.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is None


def test_flat_before_weekend_blocks_friday_evening():
    cfg = RiskConfig(flat_before_weekend=True)
    spec = xauusd_spec()
    state = fresh_state()
    friday_evening = datetime(2026, 9, 4, 20, 0, tzinfo=UTC)  # Jumat, 4 Sep 2026
    assert friday_evening.weekday() == 4

    plan = plan_order(
        direction=LONG, equity=1000.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=friday_evening,
    )
    assert plan is None


def test_low_margin_level_blocks_entry():
    cfg = RiskConfig(min_margin_level_pct=300.0)
    spec = xauusd_spec()
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
    plan = plan_order(
        direction=LONG, equity=1000.0, bid=1999.0, ask=2000.0, atr=4.0,
        spec=spec, cfg=cfg, state=state, now=now, margin_level_pct=150.0,
    )
    assert plan is None


# ── Asimetri LONG/SHORT: SL/TP dihitung dari sisi harga yang benar ──────────

def test_long_uses_ask_for_entry_and_bid_side_for_sl():
    cfg = RiskConfig(tp_r_multiple=2.0)
    spec = xauusd_spec(trade_stops_level=0)
    bid, ask = 1999.50, 2000.00
    entry, sl, tp = compute_levels(LONG, bid, ask, sl_distance=5.0, spec=spec, cfg=cfg)
    assert entry == ask
    assert sl == pytest.approx(ask - 5.0)
    assert tp == pytest.approx(ask + 10.0)
    assert sl < entry < tp


def test_short_uses_bid_for_entry_and_ask_side_for_sl():
    cfg = RiskConfig(tp_r_multiple=2.0)
    spec = xauusd_spec(trade_stops_level=0)
    bid, ask = 1999.50, 2000.00
    entry, sl, tp = compute_levels(SHORT, bid, ask, sl_distance=5.0, spec=spec, cfg=cfg)
    assert entry == bid
    assert sl == pytest.approx(bid + 5.0)
    assert tp == pytest.approx(bid - 10.0)
    assert tp < entry < sl


def test_sl_distance_widened_to_broker_stops_level():
    cfg = RiskConfig(sl_atr_mult=1.0)
    spec = xauusd_spec(trade_stops_level=100)  # minimum 1,00 dalam satuan harga
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # ATR sangat kecil -> SL alami akan lebih sempit dari trade_stops_level.
    plan = plan_order(
        direction=LONG, equity=1000.0, bid=1999.0, ask=2000.0, atr=0.10,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is not None
    assert plan.sl_distance >= spec.min_stop_distance
    assert any("trade_stops_level" in r for r in plan.reasons)


def test_plan_order_end_to_end_produces_consistent_risk_amount():
    cfg = RiskConfig(risk_per_trade_pct=0.5, sl_atr_mult=2.0, hard_lot_cap=10.0)
    spec = xauusd_spec()
    state = fresh_state(equity=1000.0)
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # atr=1.0 -> jarak SL $2, cukup kecil agar lot minimum masuk anggaran risiko.
    plan = plan_order(
        direction=SHORT, equity=1000.0, bid=1999.0, ask=2000.0, atr=1.0,
        spec=spec, cfg=cfg, state=state, now=now,
    )
    assert plan is not None
    assert plan.direction == SHORT
    assert plan.entry_price == 1999.0
    assert plan.sl > plan.entry_price  # SL short di atas entry
    assert plan.tp < plan.entry_price
    assert plan.risk_amount <= 1000.0 * 0.005 + 1e-6


def test_compute_levels_prioritizes_valid_structural_levels():
    cfg = RiskConfig(tp_r_multiple=2.0)
    spec = xauusd_spec()
    # LONG
    entry, sl, tp = compute_levels(
        direction=LONG,
        bid=1999.0,
        ask=2000.0,
        sl_distance=4.0,
        spec=spec,
        cfg=cfg,
        structural_sl=1990.0,
        structural_tp=2015.0,
    )
    assert entry == 2000.0
    assert sl == 1990.0
    assert tp == 2015.0


# ── Mode opsional SL/TP berbasis % harga (bukan ATR/OB) ──────────────────


def test_percent_mode_sets_sl_tp_from_entry_price() -> None:
    """% SL/TP dihitung dari harga entry, bukan kelipatan ATR/RR."""
    cfg = RiskConfig(sl_tp_mode="percent", sl_pct=0.001, tp_pct=0.002)
    spec = xauusd_spec(trade_stops_level=0)
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    plan = plan_order(
        direction=LONG, equity=10000.0, bid=2000.0, ask=2000.1, atr=5.0,
        spec=spec, cfg=cfg, state=state, now=now, margin_level_pct=500.0,
    )
    assert plan is not None
    sl_dist = plan.entry_price * 0.001
    tp_dist = plan.entry_price * 0.002
    assert plan.sl == pytest.approx(plan.entry_price - sl_dist)
    assert plan.tp == pytest.approx(plan.entry_price + tp_dist)


def test_percent_mode_short_direction() -> None:
    cfg = RiskConfig(sl_tp_mode="percent", sl_pct=0.001, tp_pct=0.002)
    spec = xauusd_spec(trade_stops_level=0)
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    plan = plan_order(
        direction=SHORT, equity=10000.0, bid=2000.0, ask=2000.1, atr=5.0,
        spec=spec, cfg=cfg, state=state, now=now, margin_level_pct=500.0,
    )
    assert plan is not None
    sl_dist = plan.entry_price * 0.001
    tp_dist = plan.entry_price * 0.002
    assert plan.sl == pytest.approx(plan.entry_price + sl_dist)
    assert plan.tp == pytest.approx(plan.entry_price - tp_dist)


def test_percent_mode_respects_min_stop_distance() -> None:
    """Bila % SL lebih sempit dari trade_stops_level broker, dipaksa ke minimum."""
    cfg = RiskConfig(sl_tp_mode="percent", sl_pct=0.00001, tp_pct=0.00002)
    spec = xauusd_spec(trade_stops_level=100)  # min 1,00 satuan harga
    state = fresh_state()
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    plan = plan_order(
        direction=LONG, equity=10000.0, bid=2000.0, ask=2000.1, atr=5.0,
        spec=spec, cfg=cfg, state=state, now=now, margin_level_pct=500.0,
    )
    assert plan is not None
    assert plan.sl_distance >= spec.min_stop_distance

    # SHORT
    entry_s, sl_s, tp_s = compute_levels(
        direction=SHORT,
        bid=1999.0,
        ask=2000.0,
        sl_distance=4.0,
        spec=spec,
        cfg=cfg,
        structural_sl=2010.0,
        structural_tp=1985.0,
    )
    assert entry_s == 1999.0
    assert sl_s == 2010.0
    assert tp_s == 1985.0


def test_plan_order_sizes_using_structural_sl():
    cfg = RiskConfig(risk_per_trade_pct=0.5, sl_atr_mult=2.0, hard_lot_cap=10.0)
    spec = xauusd_spec()
    state = fresh_state(equity=10000.0)
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # entry = 2000.0, structural_sl = 1995.0 -> jarak = 5.0
    # risk = 10000 * 0.005 = 50 USD. loss_per_lot = 5.0 * 100 = 500 USD -> lot = 0.10
    plan = plan_order(
        direction=LONG,
        equity=10000.0,
        bid=1999.0,
        ask=2000.0,
        atr=1.0,  # jika fallback ATR jaraknya hanya 2.0 -> lot 0.25
        spec=spec,
        cfg=cfg,
        state=state,
        now=now,
        structural_sl=1995.0,
        structural_tp=2010.0,
    )
    assert plan is not None
    assert plan.sl == 1995.0
    assert plan.tp == 2010.0
    assert plan.lot == 0.10
    assert any("solid order block" in r for r in plan.reasons)


def test_plan_order_fallback_when_structural_sl_invalid_side():
    cfg = RiskConfig(risk_per_trade_pct=0.5, sl_atr_mult=2.0, hard_lot_cap=10.0)
    spec = xauusd_spec()
    state = fresh_state(equity=10000.0)
    now = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)

    # structural_sl di atas entry untuk BUY -> tidak valid
    plan = plan_order(
        direction=LONG,
        equity=10000.0,
        bid=1999.0,
        ask=2000.0,
        atr=2.0,
        spec=spec,
        cfg=cfg,
        state=state,
        now=now,
        structural_sl=2005.0,
    )
    assert plan is not None
    assert plan.sl < plan.entry_price  # fallback ke ATR SL
    assert any("fallback ATR" in r for r in plan.reasons)

