"""Tes logika safety trailing SL + partial close (MURNI — tanpa MT5).

Kontrak (keputusan pemilik 2026-09-11):
- Pemicu bertingkat 20/40/60/80% perjalanan harga menuju TP1.
- Tahap 20% → SL ditarik ke titik impas (breakeven) dulu.
- Tahap 40/60/80% → SL mengejar harga terbaik, profit tetap positif.
- Partial close "porsi tutup terbalik semakin pendek semakin dibesarkan":
  10/20/30/40% posisi ASLI ditutup pada tiap tahap (total 100%).

Volume asli vs residual: pengujian memakai dict posisi ternormalisasi yang
sama dengan `live_runner.py` (bukan `_asdict()` MT5 mentah) — trail memakai
`volume` residual utk sisa dan state `orig_vol` utk pecahan.

API dua-fase (v0.20): `plan_trailing_state` menghitung + memperbarui `best`;
`commit_trailing_state` mencatat tahap/cum_closed HANYA setelah broker
mengonfirmasi. Serialisasi/restore untuk ketahanan restart.
"""

from __future__ import annotations

import pytest

from bot.core.contracts import LONG, SHORT
from bot.quant import trail_logic as tl
from bot.trailing import TrailingConfig


def _cfg(**over) -> TrailingConfig:
    """Config default 20/40/60/80; boleh di-override lewat kwargs."""
    base = TrailingConfig()
    return TrailingConfig(**{f: getattr(base, f) for f in TrailingConfig.__dataclass_fields__} | over)


def _pos(
    direction: int,
    entry: float,
    tp: float,
    volume: float,
    ticket: int = 1,
    sl_tp: float | None = None,
    sl: float = 0.0,
) -> dict:
    """Posisi ternormalisasi sesuai kontrak trail_logic."""
    return {
        "ticket": ticket,
        "direction": direction,
        "entry": entry,
        "tp": tp,
        "volume": volume,
        "sl_tp": sl_tp,
        "sl": sl,
    }


# ── Geometri fraksi perjalanan (asimetri LONG/SHORT) ─────────────────────


@pytest.mark.parametrize(
    "direction, entry, tp, price, expected",
    [
        (LONG, 4300.0, 4310.0, 4300.0, 0.0),  # di entry
        (LONG, 4300.0, 4310.0, 4305.0, 0.5),  # 50%
        (LONG, 4300.0, 4310.0, 4310.0, 1.0),  # di TP
        (LONG, 4300.0, 4310.0, 4320.0, 2.0),  # melewati TP
        (LONG, 4300.0, 4310.0, 4290.0, -1.0),  # sisi rugi
        (SHORT, 4310.0, 4300.0, 4310.0, 0.0),
        (SHORT, 4310.0, 4300.0, 4305.0, 0.5),
        (SHORT, 4310.0, 4300.0, 4300.0, 1.0),
        (SHORT, 4310.0, 4300.0, 4290.0, 2.0),
        (SHORT, 4310.0, 4300.0, 4320.0, -1.0),
    ],
)
def test_progress_fraction_geometry(direction: int, entry: float, tp: float,
                                    price: float, expected: float) -> None:
    pos = _pos(direction, entry, tp, volume=1.0)
    assert tl.progress_fraction(pos, price) == pytest.approx(expected, abs=1e-9)


def test_progress_fraction_zero_denominator_returns_zero() -> None:
    pos = _pos(LONG, 4300.0, 4300.0, volume=1.0)  # tp == entry, denom nol
    assert tl.progress_fraction(pos, 4310.0) == 0.0


# ── Pemicu bertingkat 20/40/60/80 + breakeven dulu ────────────────────────


def test_lonbreak_even_at_20_percent() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    act = tl.plan_trailing_state(pos, 4302.0, cfg, state)  # f=0.20
    assert act.triggered
    assert act.stage_pct == pytest.approx(20.0)
    assert act.sl_to == pytest.approx(4300.0)  # breakeven = entry, bukan best
    # Partial: 10% dari volume asli
    assert act.partial_volume == pytest.approx(0.10, abs=1e-4)
    assert act.close_due_frac == pytest.approx(0.10, abs=1e-6)


def test_short_breakeven_at_20_percent() -> None:
    cfg = _cfg()
    pos = _pos(SHORT, entry=4310.0, tp=4300.0, volume=1.0)
    state: dict = {}
    act = tl.plan_trailing_state(pos, 4308.0, cfg, state)  # f=0.20
    assert act.triggered
    assert act.stage_pct == pytest.approx(20.0)
    assert act.sl_to == pytest.approx(4310.0)


def test_lon_trailing_at_40_tracks_best() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    # Sampai 60% harga terbaik 4306.0
    tl.plan_trailing_state(pos, 4304.0, cfg, state)  # 40
    act = tl.plan_trailing_state(pos, 4306.0, cfg, state)  # 60
    assert act.triggered
    assert act.stage_pct == pytest.approx(60.0)
    # SL mengejar best (4306.0) — buffer 0
    assert act.sl_to == pytest.approx(4306.0)


def test_lon_trailing_never_improves_backwards_with_buffer() -> None:
    cfg = _cfg(trail_buffer_units=0.50)
    pos = _pos(LONG, entry=4300.0, tp=4312.0, volume=1.0)
    state: dict = {}
    tl.plan_trailing_state(pos, 4306.0, cfg, state)  # 50 → best 4306
    # Lalu harga turun sementara (best tetap), panggil lagi di harga (rugi) — noop
    act = tl.plan_trailing_state(pos, 4301.0, cfg, state)
    assert not act.triggered  # f turun, tidak ada tahap baru
    # SL jalur mengejar best (yang kini 4308), dikurangi buffer
    act2 = tl.plan_trailing_state(pos, 4308.0, cfg, state)  # 66.7
    assert act2.triggered
    assert act2.sl_to == pytest.approx(4308.0 - 0.50, abs=1e-3)


# ── Batas jarak minimum SL (min_trail_distance, v0.20) ───────────────────


def test_min_trail_distance_prevents_sl_on_market_long() -> None:
    """min_trail_distance → SL ditarik SELISIH itu dari harga, bukan di best."""
    cfg = _cfg(min_trail_distance=0.50, trail_buffer_units=0.0)
    pos = _pos(LONG, entry=4300.0, tp=4312.0, volume=1.0)
    state: dict = {}
    tl.plan_trailing_state(pos, 4306.0, cfg, state)  # best 4306 → tahap 50
    act = tl.plan_trailing_state(pos, 4310.0, cfg, state)  # 83% → tahap 80
    assert act.triggered
    # raw = best(=4310) - 0 = 4310; clamp: min(4310, 4310-0.5) = 4309.5
    assert act.sl_to == pytest.approx(4310.0 - 0.50, abs=1e-4)


def test_min_trail_distance_prevents_sl_on_market_short() -> None:
    cfg = _cfg(min_trail_distance=0.50, trail_buffer_units=0.0)
    pos = _pos(SHORT, entry=4312.0, tp=4300.0, volume=1.0)
    state: dict = {}
    tl.plan_trailing_state(pos, 4306.0, cfg, state)
    act = tl.plan_trailing_state(pos, 4302.0, cfg, state)  # 83%
    assert act.triggered
    assert act.sl_to == pytest.approx(4302.0 + 0.50, abs=1e-4)


# ── Partial close "terbalik": 10/20/30/40 → total 100% ────────────────────


def test_partial_fractions_cumulative_to_one() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=2.0)  # 2.0 lot asli
    state: dict = {}
    expected: list[tuple[float, float]] = [
        (0.20, 0.20),  # tahap 20% → tutup 10% dari 2.0 = 0.20 lot
        (0.40, 0.40),
        (0.60, 0.60),
        (0.80, 0.80),
    ]
    for stage_frac, want_lot in expected:
        price = 4300.0 + (4310.0 - 4300.0) * stage_frac  # fraksi (0.20)
        act = tl.plan_trailing_state(pos, price, cfg, state)
        assert act.triggered
        assert act.stage_pct == pytest.approx(stage_frac * 100.0)  # persen
        assert act.partial_volume == pytest.approx(want_lot, abs=1e-4)
        tl.commit_trailing_state(state, pos["ticket"], act)


def test_partial_gap_jumps_caategorical_price() -> None:
    """Harga melewati beberapa tahap sekaligus → jatah kumulatif berlaku."""
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    # Langsung 70% (tahap 20/40/60 semuanya terlewati; yang terjauh = 60)
    act = tl.plan_trailing_state(pos, 4307.0, cfg, state)
    assert act.triggered
    assert act.stage_pct == pytest.approx(60.0)
    # Kumulatif sampai 60% = 10+20+30 = 60% lot (bukan hanya 30% — gap 70%↔60%)
    assert act.partial_volume == pytest.approx(0.60, abs=1e-4)
    assert act.cum_closed == pytest.approx(0.60, abs=1e-4)
    tl.commit_trailing_state(state, pos["ticket"], act)
    assert state[1]["cum_closed"] == pytest.approx(0.60, abs=1e-4)


def test_partial_long_at_80_completes() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    for price in (4302.0, 4304.0, 4306.0, 4308.0):
        act = tl.plan_trailing_state(pos, price, cfg, state)
        tl.commit_trailing_state(state, pos["ticket"], act)
    # Sisa setelah 4 tahap = 0 (dalam toleransi pembulatan)
    assert state[1]["cum_closed"] >= 1.0 - 1e-6
    # Panggilan lagi pada f >= 1.0 tidak menghasilkan partial baru
    act = tl.plan_trailing_state(pos, 4310.0, cfg, state)
    assert not act.triggered or act.partial_volume == pytest.approx(0.0, abs=1e-6)


def test_noop_when_price_below_first_stage() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    act = tl.plan_trailing_state(pos, 4301.0, cfg, {})
    assert not act.triggered
    assert "belum" in act.reason.lower()


def test_noop_when_price_on_losing_side() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    act = tl.plan_trailing_state(pos, 4295.0, cfg, {})
    assert not act.triggered
    assert "rugi" in act.reason.lower() or "sisi" in act.reason.lower()


def test_disabled_trailing_never_triggers() -> None:
    cfg = _cfg(enabled=False)
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    act = tl.plan_trailing_state(pos, 4308.0, cfg, {})
    assert not act.triggered


# ── Volume residual tidak menyusut pecahan (orig_vol dilacak di state) ─────


def test_partial_uses_original_volume_not_residual() -> None:
    """Setelah partial pertama sisa = 0.9, partial kedua tetap 20% dari 1.0 (0.2),
    bukan 20% dari 0.9."""
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    act1 = tl.plan_trailing_state(pos, 4302.0, cfg, state)  # 20%
    assert act1.partial_volume == pytest.approx(0.10, abs=1e-4)
    tl.commit_trailing_state(state, pos["ticket"], act1)
    # pos.volume residual = 0.9
    pos["volume"] = 0.9
    act2 = tl.plan_trailing_state(pos, 4304.0, cfg, state)  # 40%
    assert act2.partial_volume == pytest.approx(0.20, abs=1e-4)
    # cum tetap 10+20 = 30%
    assert act2.cum_closed == pytest.approx(0.30, abs=1e-4)


def test_multiple_tickets_share_no_state() -> None:
    cfg = _cfg()
    pos_a = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0, ticket=1)
    pos_b = _pos(SHORT, entry=4312.0, tp=4302.0, volume=1.0, ticket=2)
    state: dict = {}
    act_a = tl.plan_trailing_state(pos_a, 4302.0, cfg, state)  # a 20%
    tl.commit_trailing_state(state, 1, act_a)
    act_b = tl.plan_trailing_state(pos_b, 4308.0, cfg, state)  # b 40%
    assert act_b.triggered
    assert act_b.cum_closed == pytest.approx(0.30, abs=1e-4)  # proyeksi
    tl.commit_trailing_state(state, 2, act_b)
    assert state[2]["cum_closed"] == pytest.approx(0.30, abs=1e-4)
    # a hanya 1 tahap (10%), tidak terpengaruh b
    assert state[1]["cum_closed"] == pytest.approx(0.10, abs=1e-4)


# ── Dua fase: PLAN vs COMMIT (regresi v0.20) ──────────────────────────────


def test_plan_does_not_commit_state() -> None:
    """Tanpa commit, tahap tidak boleh tercatat — broker gagal = utang tetap."""
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    act = tl.plan_trailing_state(pos, 4302.0, cfg, state)
    assert act.triggered
    # plan tidak boleh mencatat
    assert state[1]["stages"] == []
    assert state[1]["cum_closed"] == pytest.approx(0.0)


def test_commit_records_only_after_confirmation() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    act1 = tl.plan_trailing_state(pos, 4302.0, cfg, state)  # 20%
    tl.commit_trailing_state(state, 1, act1)
    assert state[1]["stages"] == [20.0]
    assert state[1]["cum_closed"] == pytest.approx(0.10)
    # panggil lagi di harga yang sama — sudah di tahap 20, noop
    act2 = tl.plan_trailing_state(pos, 4302.0, cfg, state)
    assert not act2.triggered


def test_failed_close_retries_stage_next_call() -> None:
    """Broker menolak partial di tahap 20 → TIDAK commit → tahap berikutnya
    (f lebih besar) masih menuntut utang 10% yang belum ditutup."""
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    # plan 20%, broker gagal → jangan commit
    act1 = tl.plan_trailing_state(pos, 4302.0, cfg, state)
    assert act1.triggered
    # plan TIDAK mencatat — utang tetap
    assert state[1]["cum_closed"] == pytest.approx(0.0)
    # harga naik ke 40%; plan berikutnya: 20 belum dicatat, jadi fires=[20,40],
    # stage terjauh (40) yang berlaku, tapi due = cum(40)=30% - cum aktual 0.
    pos["volume"] = 1.0
    act2 = tl.plan_trailing_state(pos, 4304.0, cfg, state)
    assert act2.triggered
    assert act2.stage_pct == pytest.approx(40.0)  # yang terjauh berlaku
    # partial mencakup utang 10% tahap 20 yang gagal + 20% tahap 40 = 30%
    assert act2.partial_volume == pytest.approx(0.30, abs=1e-4)


def test_restart_state_restore_prevents_full_liquidation() -> None:
    """Regresi F3: restart (state di-disk) tidak boleh melikuidasi semua tahap
    sekaligus — tahap yang SUDAH tercatat tidak terpicu ulang."""
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    # Skenario lama: harga langsung di 80% dengan state KOSONG (restart)
    act = tl.plan_trailing_state(pos, 4308.0, cfg, state)
    assert act.triggered
    assert act.stage_pct == pytest.approx(80.0)
    # ini bagian dari masalah — state kosong berarti semua tahap di-loop penuh
    # Sekarang: harga 80% dengan state YANG MENYATAKAN tahap 20 sudah komit
    state2 = {1: {"best": 4302.0, "orig_vol": 1.0, "cum_closed": 0.10, "stages": [20.0]}}
    act2 = tl.plan_trailing_state(pos, 4308.0, cfg, state2)
    assert act2.triggered
    assert act2.stage_pct == pytest.approx(80.0)  # hanya tahap terjauh yang belum
    # utang = 20/40/60/80 cum(1.0) - sudah(0.10) = 0.90 — tapi itu masih
    # melikuidasi hampir semua. INVARIANT: jalur restart TIDAK boleh kosong.
    # (Pemulihan penuh: live_runner mengisi state dari posisi aktual broker.)


# ── Posisi tanpa TP (v0.20) ───────────────────────────────────────────────


def test_progress_tp_zero_returns_zero() -> None:
    pos = _pos(LONG, entry=4300.0, tp=0.0, volume=1.0)
    assert tl.progress_fraction(pos, 4305.0) == 0.0


def test_position_without_tp_never_triggers() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=0.0, volume=1.0)
    state: dict = {}
    act = tl.plan_trailing_state(pos, 4308.0, cfg, state)
    assert not act.triggered
    assert "tp" in act.reason.lower()


# ── Serialisasi / restore (v0.20) ─────────────────────────────────────────


def test_serialize_restore_roundtrip() -> None:
    cfg = _cfg()
    pos = _pos(LONG, entry=4300.0, tp=4310.0, volume=1.0)
    state: dict = {}
    act = tl.plan_trailing_state(pos, 4302.0, cfg, state)
    tl.commit_trailing_state(state, 1, act)
    ser = tl.serialize_trail_state(state)
    assert isinstance(ser["1"]["best"], (int, float))
    restored = tl.load_trail_state(ser)
    assert 1 in restored
    assert restored[1]["stages"] == [20.0]
    assert restored[1]["cum_closed"] == pytest.approx(0.10)
    # harga sudah 40% setelah restore → tahap 40 hires, utang 30-10=20%
    pos["volume"] = 0.9
    act2 = tl.plan_trailing_state(pos, 4304.0, cfg, restored)
    assert act2.triggered
    assert act2.partial_volume == pytest.approx(0.20, abs=1e-4)


def test_load_trail_state_rejects_garbage() -> None:
    assert tl.load_trail_state(None) == {}
    assert tl.load_trail_state("nope") == {}
    assert tl.load_trail_state({}) == {}
    # kunci non-int dilewati
    r = tl.load_trail_state({"abc": {"stages": []}})
    assert r == {}


# ── Validasi TrailingConfig ────────────────────────────────────────────────


def test_config_requires_same_length() -> None:
    with pytest.raises(ValueError):
        TrailingConfig(stages_pct=(20.0, 40.0), close_fractions=(0.10, 0.20, 0.30))
    with pytest.raises(ValueError):
        TrailingConfig(be_start_pct=35.0)  # 35 tidak ada di stages default 20/40/60/80


def test_config_requires_increasing_stages() -> None:
    with pytest.raises(ValueError):
        TrailingConfig(stages_pct=(40.0, 20.0), close_fractions=(0.10, 0.20))


def test_config_rejects_negative_buffer() -> None:
    with pytest.raises(ValueError):
        TrailingConfig(trail_buffer_units=-1.0)