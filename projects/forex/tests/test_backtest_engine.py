"""Uji backtest.engine dengan data sintetis dan decision_fn terkendali.

Fokusnya BUKAN performa strategi (belum ada data nyata untuk itu — lihat
BUKU_PUTIH.md Fase 0), melainkan KEBENARAN MEKANISME: biaya diterapkan dengan
benar, aturan bar-tertutup dipatuhi, dan SL/TP tersentuh sesuai desain.
"""

from __future__ import annotations

from datetime import timezone

import numpy as np
import pandas as pd
import pytest

from bot.config import RiskConfig
from bot.core.contracts import FLAT, LONG, SHORT, Decision
from bot.risk import RiskState, SymbolSpec
from backtest.engine import CostModel, run_backtest

UTC = timezone.utc


def flat_bars(n: int, price: float = 2000.0, freq="15min") -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    close = np.full(n, price)
    return pd.DataFrame(
        {"open": close, "high": close + 0.05, "low": close - 0.05, "close": close}, index=idx
    )


def volatility_bars(
    n: int,
    jump_idx: int | None = None,
    jump_high: float | None = None,
    jump_low: float | None = None,
    price: float = 2000.0,
    freq: str = "15min",
) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Bar dengan rentang H-L kecil dan konstan (ATR non-nol, stabil), sehingga
    bisa dipakai untuk menghitung SL/TP yang realistis. Satu bar bisa diberi
    lonjakan high/low ekstrem untuk memicu SL atau TP secara terkendali.

    ATR butuh minimal (period + 1) bar histori (bot.risk period=14 default),
    jadi sinyal di tes selalu dipicu jauh setelah bar ke-15.
    """
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    close = np.full(n, price)
    open_ = close.copy()
    high = close + 0.5
    low = close - 0.5
    if jump_idx is not None:
        if jump_high is not None:
            high[jump_idx] = jump_high
        if jump_low is not None:
            low[jump_idx] = jump_low
    df = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close}, index=idx)
    return df, idx


def spec_no_stops(**overrides) -> SymbolSpec:
    base = dict(
        name="XAUUSD", digits=2, point=0.01, volume_min=0.01, volume_step=0.01,
        volume_max=50.0, trade_tick_value=1.0, trade_tick_size=0.01, trade_stops_level=0,
    )
    base.update(overrides)
    return SymbolSpec(**base)


def fresh_state() -> RiskState:
    return RiskState(day="2026-01-01", equity_at_day_start=10_000.0, peak_equity=10_000.0)


def make_decision(direction: int, as_of) -> Decision:
    return Decision(direction=direction, mode="test", as_of=as_of, rationale={})


# ── TP tersentuh menghasilkan profit bersih = gross - biaya ─────────────────

def test_take_profit_nets_expected_amount_after_costs():
    """Sinyal di bar 25. Entry di open bar 26. Pengecekan SL/TP baru mulai dari
    bar 27 (bar SETELAH bar entry — lihat docstring run_backtest soal urutan
    waktu). Bar 27 diberi lonjakan high ekstrem agar TP pasti tersentuh di sana."""
    n = 60
    df, idx = volatility_bars(n, jump_idx=27, jump_high=2050.0)
    h4 = flat_bars(10, freq="4h")

    def decision_fn(as_of, m15_hist, h4_hist):
        if as_of == idx[25]:
            return make_decision(LONG, as_of)
        return make_decision(FLAT, as_of)

    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, tp_r_multiple=2.0, hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0, commission_per_lot=0.0, slippage_points=0.0)
    spec = spec_no_stops()

    result = run_backtest(
        df, h4, decision_fn, fresh_state(), spec, cost, warmup_bars=16,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )

    closed = result.closed_trades
    assert len(closed) == 1, [t.exit_reason for t in result.trades]
    t = closed[0]
    assert t.direction == LONG
    assert t.exit_reason == "tp"
    assert t.exit_time == idx[27]
    assert t.net_pnl == pytest.approx(t.gross_pnl, abs=1e-9)  # tanpa komisi/swap
    assert t.gross_pnl > 0


def test_stop_loss_nets_expected_loss_close_to_risk_budget():
    """Sama seperti tes TP, tapi bar 27 diberi lonjakan low ekstrem agar SL
    yang tersentuh. Kerugian bersih harus mendekati risk_per_trade_pct dari equity."""
    n = 60
    df, idx = volatility_bars(n, jump_idx=27, jump_low=1950.0)
    h4 = flat_bars(10, freq="4h")

    def decision_fn(as_of, m15_hist, h4_hist):
        if as_of == idx[25]:
            return make_decision(LONG, as_of)
        return make_decision(FLAT, as_of)

    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    result = run_backtest(
        df, h4, decision_fn, fresh_state(), spec, cost, warmup_bars=16,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )

    closed = result.closed_trades
    assert len(closed) == 1, [t.exit_reason for t in result.trades]
    t = closed[0]
    assert t.exit_reason == "sl"
    assert t.net_pnl < 0
    max_expected_loss = 10_000.0 * (cfg.risk_per_trade_pct / 100.0)
    assert abs(t.net_pnl) <= max_expected_loss * 1.05  # toleransi pembulatan lot


# ── Spread dan komisi mengurangi hasil dibanding skenario tanpa biaya ───────

def test_costs_reduce_net_pnl_versus_zero_cost_baseline():
    n = 60
    df, idx = volatility_bars(n, jump_idx=27, jump_high=2050.0)
    h4 = flat_bars(10, freq="4h")

    def decision_fn(as_of, m15_hist, h4_hist):
        if as_of == idx[25]:
            return make_decision(LONG, as_of)
        return make_decision(FLAT, as_of)

    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, tp_r_multiple=2.0, hard_lot_cap=10.0)
    spec = spec_no_stops()

    zero_cost = CostModel(spread_points=0.0, commission_per_lot=0.0)
    with_cost = CostModel(spread_points=0.5, commission_per_lot=7.0, slippage_points=0.1)

    r0 = run_backtest(df, h4, decision_fn, fresh_state(), spec, zero_cost,
                       warmup_bars=16, initial_equity=10_000.0, from_risk_cfg=cfg)
    r1 = run_backtest(df, h4, decision_fn, fresh_state(), spec, with_cost,
                       warmup_bars=16, initial_equity=10_000.0, from_risk_cfg=cfg)

    assert len(r0.closed_trades) == 1 and len(r1.closed_trades) == 1
    assert r1.final_equity < r0.final_equity


# ── Aturan bar-tertutup: keputusan pada bar i tidak boleh melihat bar i+1 ───

def test_decision_fn_never_receives_future_bars():
    n = 50
    df = flat_bars(n)
    h4 = flat_bars(15, freq="4h")
    cfg = RiskConfig(hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    seen_max_index: dict[str, pd.Timestamp] = {}

    def decision_fn(as_of, m15_hist, h4_hist):
        assert m15_hist.index[-1] == as_of
        assert m15_hist.index.max() <= as_of
        # Bar H4 harus sudah TUTUP (label + 4 jam) saat bar M15 tutup (as_of + 15
        # menit). Membandingkan label lawan label -- cara lama -- lolos di sini
        # padahal bar H4 yang dipakai masih berjalan.
        assert h4_hist.index.max() + pd.Timedelta(hours=4) <= as_of + pd.Timedelta(minutes=15)
        seen_max_index["last"] = as_of
        return make_decision(FLAT, as_of)

    run_backtest(df, h4, decision_fn, fresh_state(), spec, cost,
                 warmup_bars=10, initial_equity=10_000.0, from_risk_cfg=cfg)

    assert seen_max_index["last"] == df.index[-2]  # bar kedua-terakhir adalah bar tertutup terakhir yang diproses


def test_htf_bar_that_is_still_forming_is_never_visible():
    """Regresi v0.10. Label MT5 = waktu BUKA bar, jadi bar H4 berlabel 12:00 baru
    tutup pukul 16:00. Sampai v0.9 engine memilih bar HTF dengan `label <= as_of`,
    sehingga pada as_of 13:30 filter tren membaca close pukul 16:00 — look-ahead
    hingga satu bar H4 penuh pada 15 dari tiap 16 bar M15.

    Datanya sengaja dibuat agar bocor tidaknya terlihat pada NILAI, bukan hanya
    pada label: tiap bar H4 punya close yang unik dan menaik."""
    n = 60
    df = flat_bars(n)  # M15, mulai 2026-01-01 00:00
    h4_idx = pd.date_range("2025-12-25", periods=60, freq="4h", tz="UTC")
    closes = np.arange(len(h4_idx), dtype=float) + 1.0
    h4 = pd.DataFrame(
        {"open": closes, "high": closes + 0.1, "low": closes - 0.1, "close": closes},
        index=h4_idx,
    )

    cfg = RiskConfig(hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    dilihat: list[tuple[pd.Timestamp, pd.Timestamp]] = []

    def decision_fn(as_of, m15_hist, h4_hist):
        dilihat.append((as_of, h4_hist.index[-1]))
        return make_decision(FLAT, as_of)

    run_backtest(df, h4, decision_fn, fresh_state(), spec_no_stops(), cost,
                 warmup_bars=10, initial_equity=10_000.0, from_risk_cfg=cfg)

    for as_of, htf_label in dilihat:
        assert htf_label + pd.Timedelta(hours=4) <= as_of + pd.Timedelta(minutes=15), (
            f"bar H4 {htf_label} belum tutup saat bar M15 {as_of} tutup"
        )

    # Pemeriksaan konkret: bar M15 03:45 tutup pukul 04:00, jadi bar H4 terakhir
    # yang sah adalah yang berlabel 00:00 (tutup 04:00) — bukan 04:00.
    tepat = {a: h for a, h in dilihat}
    assert tepat[pd.Timestamp("2026-01-01 03:45", tz="UTC")] == pd.Timestamp("2026-01-01 00:00", tz="UTC")
    assert tepat[pd.Timestamp("2026-01-01 04:00", tz="UTC")] == pd.Timestamp("2026-01-01 00:00", tz="UTC")
    assert tepat[pd.Timestamp("2026-01-01 07:45", tz="UTC")] == pd.Timestamp("2026-01-01 04:00", tz="UTC")


def test_infer_bar_duration_tahan_terhadap_gap_akhir_pekan():
    from backtest.engine import infer_bar_duration

    idx = pd.date_range("2026-01-01", periods=40, freq="15min", tz="UTC")
    dengan_gap = idx.delete(range(20, 30))  # lubang selebar 2,5 jam
    assert infer_bar_duration(dengan_gap) == pd.Timedelta(minutes=15)

    h4 = pd.date_range("2026-01-01", periods=40, freq="4h", tz="UTC")
    assert infer_bar_duration(h4) == pd.Timedelta(hours=4)


def test_entry_executes_at_next_bar_open_not_signal_bar_close():
    n = 40
    df, idx = volatility_bars(n)  # baseline datar, close = 2000 di semua bar

    # Sinyal di bar 25 (close baseline 2000). Entry bar (26) diberi open BERBEDA
    # dari baseline (2010) untuk membuktikan entry memakai open bar-berikutnya,
    # bukan close bar-sinyal maupun close bar-entry itu sendiri (keduanya 2000).
    df.loc[idx[26], ["open", "high", "low"]] = [2010.0, 2010.5, 1999.5]

    h4 = flat_bars(10, freq="4h")

    def decision_fn(as_of, m15_hist, h4_hist):
        if as_of == idx[25]:
            return make_decision(LONG, as_of)
        return make_decision(FLAT, as_of)

    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    result = run_backtest(df, h4, decision_fn, fresh_state(), spec, cost,
                           warmup_bars=16, initial_equity=10_000.0, from_risk_cfg=cfg)

    assert len(result.trades) == 1
    t = result.trades[0]
    assert t.entry_price == pytest.approx(2010.0)  # open bar ke-26, BUKAN close manapun (selalu 2000)
    assert t.entry_time == idx[26]


def test_lookback_window_is_bounded_and_ends_at_current_bar():
    """max_lookback_bars memotong riwayat yang diteruskan ke decision_fn, tapi
    ujungnya HARUS tetap bar saat ini -- kalau terpotong di ujung yang salah,
    sinyal akan dihitung dari bar lampau tanpa ada yang menyadarinya."""
    n = 200
    df, idx = volatility_bars(n)
    h4 = flat_bars(30, freq="4h")
    cfg = RiskConfig(hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    seen_lengths: list[int] = []

    def decision_fn(as_of, m15_hist, h4_hist):
        assert m15_hist.index[-1] == as_of  # ujung window = bar saat ini
        seen_lengths.append(len(m15_hist))
        return make_decision(FLAT, as_of)

    run_backtest(df, h4, decision_fn, fresh_state(), spec, cost, warmup_bars=50,
                 initial_equity=10_000.0, from_risk_cfg=cfg, max_lookback_bars=60)

    assert max(seen_lengths) <= 60
    assert seen_lengths[-1] == 60  # sudah jenuh di batas, bukan terus tumbuh


def test_bounded_lookback_gives_same_trades_as_full_history():
    """Klaim inti optimasi: memotong riwayat lama TIDAK mengubah keputusan,
    karena EMA/ATR/ADX bobotnya meluruh eksponensial. Diuji dengan indikator
    sungguhan (build_technical_view), bukan decision_fn tiruan."""
    from bot.config import TechnicalConfig
    from bot.quant.view import build_technical_view

    n = 400
    idx = pd.date_range("2026-01-01", periods=n, freq="15min", tz="UTC")
    rng = np.random.default_rng(7)
    close = 2000.0 + np.cumsum(rng.normal(0, 0.8, size=n))
    df = pd.DataFrame(
        {"open": close, "high": close + 1.0, "low": close - 1.0, "close": close}, index=idx
    )
    # H4 dimulai jauh sebelum M15 -- di data nyata histori H4 memang sudah
    # terkumpul lama sebelum jendela M15 dimulai (bars_h4.csv sejak 2014,
    # bars_m15.csv sejak 2024).
    h4_idx = pd.date_range("2025-12-01", periods=250, freq="4h", tz="UTC")
    h4_close = np.full(len(h4_idx), 2000.0)
    h4 = pd.DataFrame(
        {"open": h4_close, "high": h4_close + 1.0, "low": h4_close - 1.0, "close": h4_close},
        index=h4_idx,
    )

    tech_cfg = TechnicalConfig(ema_fast=10, ema_slow=30, htf_ema=20, adx_period=14, atr_period=14)
    cfg = RiskConfig(risk_per_trade_pct=1.0, hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    def decision_fn(as_of, m15_hist, h4_hist):
        view = build_technical_view(m15_hist, h4_hist, tech_cfg)
        return make_decision(view.direction, as_of)

    full = run_backtest(df, h4, decision_fn, fresh_state(), spec, cost, warmup_bars=100,
                        initial_equity=10_000.0, from_risk_cfg=cfg, max_lookback_bars=100_000)
    bounded = run_backtest(df, h4, decision_fn, fresh_state(), spec, cost, warmup_bars=100,
                           initial_equity=10_000.0, from_risk_cfg=cfg, max_lookback_bars=250)

    assert len(full.trades) == len(bounded.trades)
    assert full.final_equity == pytest.approx(bounded.final_equity, rel=1e-9)


def test_bar_spread_widens_entry_cost_versus_constant_spread():
    """Spread per-bar harus benar-benar dipakai, bukan diabaikan diam-diam:
    bar dengan spread lebar menghasilkan harga entry LONG lebih tinggi (ask)."""
    n = 60
    df, idx = volatility_bars(n)
    df["spread"] = 100.0            # 100 point
    df.loc[idx[26], "spread"] = 2000.0  # bar entry: spread ekstrem
    h4 = flat_bars(10, freq="4h")

    def decision_fn(as_of, m15_hist, h4_hist):
        return make_decision(LONG if as_of == idx[25] else FLAT, as_of)

    cfg = RiskConfig(risk_per_trade_pct=1.0, sl_atr_mult=2.0, hard_lot_cap=10.0)
    spec = spec_no_stops()

    konstan = run_backtest(
        df, h4, decision_fn, fresh_state(), spec,
        CostModel(spread_points=0.1), warmup_bars=16,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )
    per_bar = run_backtest(
        df, h4, decision_fn, fresh_state(), spec,
        CostModel(spread_points=0.1, bar_spread_point_size=0.001), warmup_bars=16,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )

    assert len(konstan.trades) == 1 and len(per_bar.trades) == 1
    # spread bar entry = 2000 * 0.001 = 2.0 -> half 1.0, vs konstanta half 0.05
    assert per_bar.trades[0].entry_price > konstan.trades[0].entry_price


def test_bar_spread_requires_spread_column():
    df, _ = volatility_bars(60)  # tanpa kolom 'spread'
    h4 = flat_bars(10, freq="4h")
    cfg = RiskConfig(hard_lot_cap=10.0)

    def decision_fn(as_of, m15_hist, h4_hist):
        return make_decision(FLAT, as_of)

    with pytest.raises(ValueError, match="spread"):
        run_backtest(
            df, h4, decision_fn, fresh_state(), spec_no_stops(),
            CostModel(spread_points=0.1, bar_spread_point_size=0.001),
            warmup_bars=16, initial_equity=10_000.0, from_risk_cfg=cfg,
        )


# ── Limit risiko benar-benar mengikat di backtest ───────────────────────────
#
# Ini regresi untuk bug yang membuat kill switch jadi kode mati: `run_backtest`
# tidak pernah memperbarui `RiskState`, sehingga `peak_equity` selamanya sama
# dengan modal awal. Drawdown lalu diukur dari MODAL AWAL, bukan dari puncak
# berjalan — strategi yang naik ke 12.000 lalu jatuh ke 10.100 tercatat
# drawdown 0% dan tidak pernah tersentuh limit. Semua angka backtest yang
# dilaporkan sebenarnya adalah angka TANPA limit, padahal live memakainya.
#
# Tesnya sengaja tidak menghitung lot atau ekuitas persis: yang dijaga adalah
# SIFATNYA — begitu drawdown dari puncak berjalan melewati ambang, tidak boleh
# ada entry baru. Menuliskannya dalam angka pasti akan membuat tes ini rapuh
# terhadap perubahan sizing tanpa menambah kekuatan apa pun.

def _bars_with_scripted_outcomes(n: int, tp_bars, sl_bars, price=2000.0):
    idx = pd.date_range("2026-01-01", periods=n, freq="15min", tz="UTC")
    close = np.full(n, price)
    high = close + 0.5
    low = close - 0.5
    for b in tp_bars:
        high[b] = price + 12.0
    for b in sl_bars:
        low[b] = price - 12.0
    df = pd.DataFrame(
        {"open": close.copy(), "high": high, "low": low, "close": close}, index=idx
    )
    return df, idx


def test_kill_switch_mengikat_terhadap_puncak_berjalan_bukan_modal_awal():
    n = 140
    sinyal_di = list(range(25, 120, 5))          # entry di bar berikutnya
    tp_bars = [27]                                # trade pertama menang besar
    sl_bars = [b + 2 for b in sinyal_di[1:]]      # sisanya kalah beruntun
    df, idx = _bars_with_scripted_outcomes(n, tp_bars, sl_bars)
    h4 = flat_bars(40, freq="4h")

    bar_sinyal = {idx[b] for b in sinyal_di}

    def decision_fn(as_of, m15_hist, h4_hist):
        return make_decision(LONG if as_of in bar_sinyal else FLAT, as_of)

    cfg = RiskConfig(
        risk_per_trade_pct=10.0, sl_atr_mult=2.0, tp_r_multiple=2.0,
        hard_lot_cap=50.0, max_dd_killswitch_pct=14.5, daily_loss_limit_pct=100.0,
    )
    result = run_backtest(
        df, h4, decision_fn, fresh_state(), spec_no_stops(),
        CostModel(spread_points=0.0), warmup_bars=16,
        initial_equity=10_000.0, from_risk_cfg=cfg,
    )

    eq = result.equity_curve
    dd = (eq.cummax() - eq) / eq.cummax() * 100.0
    tertembus = dd[dd >= cfg.max_dd_killswitch_pct]
    assert not tertembus.empty, "skenario tidak pernah menembus ambang — tes tidak menguji apa pun"

    # Ekuitas harus sempat naik di atas modal awal lebih dulu; kalau tidak,
    # drawdown-dari-modal-awal dan drawdown-dari-puncak tidak terbedakan dan
    # tes ini akan lolos pada kode yang salah.
    assert float(eq.max()) > 10_000.0

    batas = tertembus.index[0]
    setelah = [t for t in result.trades if t.entry_time > batas]
    assert not setelah, (
        f"{len(setelah)} entry baru dibuka setelah drawdown {cfg.max_dd_killswitch_pct}% "
        "terlampaui — limit risiko tidak mengikat di backtest"
    )
    assert len(result.trades) < len(sinyal_di), "tidak ada satu pun sinyal yang ditolak limit"


def test_summary_reports_zero_trades_gracefully():
    df = flat_bars(30)
    h4 = flat_bars(10, freq="4h")
    cfg = RiskConfig(hard_lot_cap=10.0)
    cost = CostModel(spread_points=0.0)
    spec = spec_no_stops()

    def decision_fn(as_of, m15_hist, h4_hist):
        return make_decision(FLAT, as_of)

    result = run_backtest(df, h4, decision_fn, fresh_state(), spec, cost,
                           warmup_bars=5, initial_equity=10_000.0, from_risk_cfg=cfg)
    s = result.summary()
    assert s["n_trades"] == 0
    assert s["total_pnl"] == 0.0
    assert result.final_equity == pytest.approx(10_000.0)
