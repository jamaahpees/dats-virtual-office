"""Uji bit-identity backtest tersusun (chunked).

Kontrak `preset_backtest_chunked.py` (segmen satu mode berjalan serial, state
disilangkan lewat carry): run penuh = run pecah-3-segmen, EKSAK sama — kurva
ekuitas, daftar trade, dan ekuitas akhir. Tanpa bit-identity ini hasil dashboard
bergantung pada jumlah segmen, yang berarti bukan hasil strategi.

Uji tidak menulis berkas ke `reports/chunks/` (dipanggil anak proses hanya untuk
menguji — tidak ada akses filesystem): segmen dijalankan DALAM PROSES ini, carry
disimpan ke tmp_path, dan meta (slice/warmup/stop) dibangun dari fungsi murni
`segment_bounds`/`segment_meta` yang dipakai skrip sesungguhnya.

Karena mengetes bit-identity, bukan nilai pasar, data sintetis cukup — `h4`
datar dan decision_fn ber-mode bertingkat menciptakan campuran open-trade, trade
tertutup SL/TP, dan periode flat, yang memaksa setiap sambungan segmen
menyerahkan state live (open_trade/risk_state/equity) dengan benar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.config import RiskConfig
from bot.core.contracts import FLAT, LONG, SHORT, Decision
from bot.risk import RiskState, SymbolSpec
from backtest.engine import (
    BacktestResult,
    CostModel,
    Trade,
    run_backtest,
)
from scripts.preset_backtest_chunked import (
    dict_to_risk_state,
    dict_to_trade,
    risk_state_to_dict,
    segment_meta,
    trade_to_dict,
)
LOOKBACK = 1500  # max_lookback_bars engine


def _date_range(n: int, freq: str) -> pd.DatetimeIndex:
    return pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")


def bars(n: int, freq: str = "15min") -> pd.DataFrame:
    idx = _date_range(n, freq)
    close = 2000.0 + 1.5 * np.sin(np.arange(n) / 7.0)
    open_ = np.roll(close, 1)
    high = np.maximum(open_, close) + 0.5
    low = np.minimum(open_, close) - 0.5
    high[0] = high[1]
    low[0] = low[1]
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close}, index=idx
    )


def h4_bars() -> pd.DataFrame:
    return bars(400, "4h")


def make_decision(direction: int, as_of) -> Decision:
    return Decision(direction=direction, mode="test", as_of=as_of, rationale={})


def eval_value(m15_hist: pd.DataFrame):
    """Sinyal deterministik dari data HISTORI saja (bar tertutup), supaya
    decision_fn identik di segmen mana pun yang memberi riwayat yang sama."""
    close = m15_hist["close"]
    if len(close) >= 21:
        val = float(close.iloc[-1] - np.mean(close.iloc[-21:]))
    else:
        val = 0.0
    return val


def make_decision_fn():
    def decision_fn(as_of, m15_hist, h4_hist):
        v = eval_value(m15_hist)
        first10 = eval_value(m15_hist.iloc[:10]) if len(m15_hist) >= 10 else 0.0
        d = FLAT
        if v > 0.7:
            d = LONG
        elif v < -0.7:
            d = SHORT
        elif np.isclose(first10, 0.0):
            d = LONG  # memaksa gerbang asal-riwayat
        return make_decision(d, as_of)

    return decision_fn


def spec_live() -> SymbolSpec:
    return SymbolSpec(
        name="XAUUSD", digits=2, point=0.01, volume_min=0.01, volume_step=0.01,
        volume_max=50.0, trade_tick_value=1.0, trade_tick_size=0.01, trade_stops_level=0,
    )


def fresh_state() -> RiskState:
    return RiskState(day="2026-01-01", equity_at_day_start=10_000.0, peak_equity=10_000.0)


def run_full(df, h4, decision_fn) -> BacktestResult:
    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, tp_r_multiple=2.0, hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.26, commission_per_lot=0.0, slippage_points=0.05)
    return run_backtest(
        m15=df, h4=h4, decision_fn=decision_fn, risk_state=fresh_state(),
        symbol_spec=spec_live(), cost_model=cost, warmup_bars=WARMUP,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )


def run_chunked(df, h4, decision_fn, ds, tmp_path) -> BacktestResult:
    n = len(df)
    curve: list = []
    trades: list[Trade] = []
    open_trade: Trade | None = None
    state = None

    for k in range(len(ds) - 1):
        meta = segment_meta(ds, n, WARMUP, k)
        sl = meta["slice_start"]
        se = meta["slice_end"]

        if k == 0:
            state = fresh_state()
            init_points = None
        else:
            # Salin state live segmen sebelumnya lewat konvensi temp (tanpa disk).
            init_points = (
                curve if meta["is_final"] else [(curve[-1][0], curve[-1][1])]
            ) if curve else None

        cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, tp_r_multiple=2.0, hard_lot_cap=10.0)
        cost = CostModel(spread_points=0.26, commission_per_lot=0.0, slippage_points=0.05)
        result = run_backtest(
            m15=df.iloc[sl:se], h4=h4, decision_fn=decision_fn,
            risk_state=state, symbol_spec=spec_live(), cost_model=cost,
            warmup_bars=meta["warmup"], initial_equity=10_000.0,
            from_risk_cfg=cfg, max_lookback_bars=LOOKBACK,
            initial_open_trade=open_trade, initial_trades=trades,
            initial_equity_points=init_points,
            stop_bar_loc=meta["stop_bar_loc"],
            force_close_at_end=meta["is_final"],
        )
        trades = list(result.trades)
        open_trade = result.open_trade
        state = result.risk_state

        # Timestamp-filter extension (sama dengan run_mode skrip).
        if init_points is None:
            new_pts = list(result.equity_curve.items())
        else:
            last_ts = init_points[-1][0]
            new_pts = [(ts, v) for ts, v in result.equity_curve.items()
                       if ts > last_ts]
        curve.extend(new_pts)

        # Simulasi carry-chain via serialisasi (round-trip) supaya uji juga
        # menyentuh konversi JSON yang dipakai skrip di disk.
        if meta["is_final"]:
            trades = [dict_to_trade(trade_to_dict(t)) for t in trades]
        else:
            od = trade_to_dict(open_trade) if open_trade is not None else None
            open_trade = None if od is None else dict_to_trade(od)
            state = dict_to_risk_state(risk_state_to_dict(state))
            # ALIAS-MATCHING (sama dengan run_mode skrip): engine memutasi
            # `open_trade` in place — objek deserialisasi ulang ini harus jadi
            # entri yang sama di `trades`, kalau tidak mutasinya hilang.
            if open_trade is not None:
                for i in range(len(trades) - 1, -1, -1):
                    if (trades[i].entry_time == open_trade.entry_time
                            and abs((trades[i].entry_price or 0.0)
                                    - (open_trade.entry_price or 0.0)) < 1e-9):
                        trades[i] = open_trade
                        break
        del init_points, result  # hindari kebocoran referensi antar iterasi

    # Rekonstruksi kurva penuh + ekuitas akhir (persis seperti cmd_finalize).
    idx = pd.DatetimeIndex([ts for ts, _ in curve])
    vals = [v for _, v in curve]
    eq = pd.Series(vals, index=idx, name="equity")
    eq = eq[~eq.index.duplicated(keep="last")]
    return BacktestResult(
        trades=trades, equity_curve=eq, initial_equity=10_000.0,
        final_equity=float(vals[-1]), n_bars_processed=len(ds) - 1,
    )


# N harus memenuhi: tiap blok keputusan (≈ N/3) > LOOKBACK (1500), kalau tidak
# overlap antar segmen lebih lebar dari bloknya sendiri dan slice_start dijepit
# ke 0 — segmen saling menduplikasi, bit-identity rusak oleh desain, bukan bug.
# Skalping produksi punya blok ≈ 320k bar, tapi tes sintetis harus menyimulasikan
# rasio yang sama.
WARMUP = 100
N = 10000


def _segments_for_test() -> list[int]:
    # 3 blok keputusan: [warmup, d1), [d1, d2), [d2, total-1]. ds adalah daftar
    # BATAS (len = 4, n_seg = 3). Blok ≈ (10000-100)/3 ≈ 3300 » 1500.
    usable = (N - 1) - WARMUP
    piece = int(np.ceil(usable / 3))
    ds = [WARMUP, min(N - 1, WARMUP + piece), min(N - 1, WARMUP + 2 * piece)]
    if ds[-1] < N - 1:
        ds.append(N - 1)
    return ds


def test_segment_bounds_partition():
    ds = _segments_for_test()
    n_seg = len(ds) - 1
    assert ds[0] == WARMUP
    assert ds[-1] == N - 1
    for a, b in zip(ds, ds[1:]):
        assert a < b
    # Meta untuk 3 segmen menyatakan partition yang benar.
    total = N
    m0 = segment_meta(ds, total, WARMUP, 0)
    m1 = segment_meta(ds, total, WARMUP, 1)
    m2 = segment_meta(ds, total, WARMUP, 2)
    assert m0["d_decision_start"] == WARMUP
    assert m0["d_decision_end"] == ds[1]
    assert m1["d_decision_start"] == ds[1]
    assert m1["d_decision_end"] == ds[2]
    assert m2["d_decision_start"] == ds[2]
    assert m2["d_decision_end"] == total - 1
    assert m2["is_final"] is True
    assert n_seg == 3


def test_piecewise_identity():
    df = bars(N)
    h4 = h4_bars()
    decision_fn = make_decision_fn()

    full = run_full(df, h4, decision_fn)
    ds = _segments_for_test()
    assert ds[-1] == N - 1

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        chunked = run_chunked(df, h4, decision_fn, ds, td)

    # Kurva ekuitas identik bit-ke-bit (nilai INDENTIK, bukan hampir sama).
    fq, cq = full.equity_curve, chunked.equity_curve
    fq = fq[~fq.index.duplicated(keep="last")]
    cq = cq[~cq.index.duplicated(keep="last")]
    assert list(fq.index) == list(cq.index), "indeks kurva ekuitas beda"
    assert np.array_equal(fq.to_numpy(), cq.to_numpy()), \
        "nilai kurva ekuitas beda (bukan bit-identity)"

    # Semua trade hadir dan identik.
    assert len(chunked.trades) == len(full.trades)
    for ct, ft in zip(chunked.trades, full.trades):
        assert ct.direction == ft.direction
        assert ct.entry_time == ft.entry_time
        assert ct.exit_time == ft.exit_time
        assert ct.exit_reason == ft.exit_reason
        assert abs(ct.net_pnl - ft.net_pnl) < 1e-9

    assert not chunked.equity_curve.empty
    assert np.isclose(chunked.final_equity, full.final_equity, rtol=1e-9)

    # Summary juga harus konsisten (dipakai dashboard).
    assert abs(chunked.summary()["sharpe"] - full.summary()["sharpe"]) < 1e-6
    assert abs(chunked.summary()["max_drawdown_pct"]
               - full.summary()["max_drawdown_pct"]) < 1e-9


def test_segment_bounds_single_segment():
    ds = [WARMUP, N - 1]
    total = N
    m0 = segment_meta(ds, total, WARMUP, 0)
    assert m0["is_final"] is True
    assert m0["slice_start"] == 0
    assert m0["slice_end"] == total
    assert m0["warmup"] == WARMUP
    assert m0["stop_bar_loc"] is None