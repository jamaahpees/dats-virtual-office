"""Uji bot.journal -- murni SQLite lokal, tidak butuh koneksi MT5 sama sekali."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from bot.core.contracts import LONG, SHORT, Decision
from bot.journal import TradeJournal

UTC = timezone.utc


@pytest.fixture
def journal(tmp_path):
    with TradeJournal(tmp_path / "test.sqlite") as j:
        yield j


def make_decision(direction: int = LONG, mode: str = "gate") -> Decision:
    return Decision(
        direction=direction, mode=mode, as_of=datetime(2026, 9, 5, 17, 30, tzinfo=UTC),
        rationale={"technical": {"direction": direction}, "explanation": "test"},
    )


def test_record_decision_returns_incrementing_ids(journal):
    id1 = journal.record_decision(make_decision())
    id2 = journal.record_decision(make_decision())
    assert id2 == id1 + 1


def test_record_decision_persists_flat_decisions_too(journal):
    """PDF #1: evaluasi butuh tahu kenapa bot TIDAK entry, bukan cuma trade
    yang jadi -- decision FLAT harus tetap tersimpan."""
    d = make_decision(direction=0)
    decision_id = journal.record_decision(d)
    rationale = journal.decision_rationale(decision_id)
    assert rationale == d.rationale


def test_decision_rationale_roundtrips_nested_structures(journal):
    d = Decision(
        direction=LONG, mode="weighted",
        as_of=datetime(2026, 9, 5, tzinfo=UTC),
        rationale={
            "technical": {"direction": 1, "strength": 0.66},
            "fundamental": {"bias": -0.42, "top_drivers": [{"name": "CPI", "z": 1.8}]},
        },
    )
    decision_id = journal.record_decision(d)
    got = journal.decision_rationale(decision_id)
    assert got["fundamental"]["top_drivers"][0]["name"] == "CPI"
    assert got["technical"]["strength"] == 0.66


def test_decision_rationale_unknown_id_returns_none(journal):
    assert journal.decision_rationale(99999) is None


def test_record_and_query_open_trade(journal):
    journal.record_trade_open(
        ticket=123, magic=20260905, symbol="XAUUSDm", direction=LONG, lot=0.01,
        entry_price=2000.0, sl=1990.0, tp=2020.0,
        entry_time=datetime(2026, 9, 5, 17, 30, tzinfo=UTC),
    )
    open_trades = journal.open_trades()
    assert len(open_trades) == 1
    assert open_trades[0]["ticket"] == 123
    assert open_trades[0]["status"] == "open"


def test_open_trades_filters_by_magic(journal):
    journal.record_trade_open(
        ticket=1, magic=111, symbol="XAUUSDm", direction=LONG, lot=0.01,
        entry_price=2000.0, sl=1990.0, tp=2020.0, entry_time=datetime.now(UTC),
    )
    journal.record_trade_open(
        ticket=2, magic=222, symbol="XAUUSDm", direction=SHORT, lot=0.01,
        entry_price=2000.0, sl=2010.0, tp=1980.0, entry_time=datetime.now(UTC),
    )
    assert len(journal.open_trades(magic=111)) == 1
    assert len(journal.open_trades(magic=222)) == 1
    assert len(journal.open_trades()) == 2


def test_closing_a_trade_removes_it_from_open_trades(journal):
    entry_time = datetime(2026, 9, 5, 17, 30, tzinfo=UTC)
    journal.record_trade_open(
        ticket=456, magic=1, symbol="XAUUSDm", direction=LONG, lot=0.01,
        entry_price=2000.0, sl=1990.0, tp=2020.0, entry_time=entry_time,
    )
    assert len(journal.open_trades()) == 1

    journal.record_trade_close(
        ticket=456, exit_price=2020.0, exit_time=datetime(2026, 9, 5, 18, 0, tzinfo=UTC),
        exit_reason="tp", net_pnl=20.0,
    )
    assert journal.open_trades() == []


def test_trade_open_can_link_to_decision(journal):
    decision_id = journal.record_decision(make_decision())
    journal.record_trade_open(
        ticket=789, magic=1, symbol="XAUUSDm", direction=LONG, lot=0.01,
        entry_price=2000.0, sl=1990.0, tp=2020.0,
        entry_time=datetime.now(UTC), decision_id=decision_id,
    )
    trades = journal.open_trades()
    assert trades[0]["decision_id"] == decision_id


def test_journal_survives_reopen_same_file(tmp_path):
    """Rekonsiliasi restart: data harus tetap ada setelah koneksi ditutup &
    dibuka kembali ke file yang sama."""
    path = tmp_path / "persist.sqlite"
    with TradeJournal(path) as j1:
        j1.record_trade_open(
            ticket=1, magic=1, symbol="XAUUSDm", direction=LONG, lot=0.01,
            entry_price=2000.0, sl=1990.0, tp=2020.0, entry_time=datetime.now(UTC),
        )

    with TradeJournal(path) as j2:
        assert len(j2.open_trades()) == 1


# ── Partial close ledger (v0.20) ──────────────────────────────────────────


def test_record_trade_partial_adds_to_ledger(journal):
    """Partial close trailing ditulis terpisah dari baris `trades` — P&L asli
    posisi = SUM(profit trade_partials) + net_pnl induk."""
    ticket = 777
    journal.record_trade_open(
        ticket=ticket, magic=1, symbol="XAUUSDm", direction=LONG, lot=0.01,
        entry_price=4300.0, sl=4290.0, tp=4310.0,
        entry_time=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
    )
    # Partial tahap 20%: 10% dari 0.01 = 0.001 lot, close di 4302
    journal.record_trade_partial(
        ticket, volume=0.001, price=4302.0, profit=0.15,
        closed_at=datetime(2026, 9, 11, 12, 15, tzinfo=UTC),
    )
    # Partial tahap 40%: 20% dari 0.01 = 0.002 lot, close di 4304
    journal.record_trade_partial(
        ticket, volume=0.002, price=4304.0, profit=0.50,
        closed_at=datetime(2026, 9, 11, 12, 30, tzinfo=UTC),
    )
    # Total profit partial
    assert journal.partial_profit(ticket) == pytest.approx(0.65)
    # Induk masih open
    assert len(journal.open_trades()) == 1


def test_partial_profit_returns_zero_for_unknown_ticket(journal):
    assert journal.partial_profit(ticket=9999) == 0.0
