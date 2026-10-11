"""Uji bot.order_manager.

_retcode_name dan _pick_filling_mode murni introspeksi konstanta MetaTrader5 --
tidak butuh koneksi live. Fungsi yang mengeksekusi order hanya diuji jalur
kegagalan bersihnya (tanpa initialize(), sama seperti test_data_feed.py)."""

from __future__ import annotations

import MetaTrader5 as mt5
import pytest

from bot.core.contracts import LONG, SHORT
from bot.order_manager import (
    OrderExecutionError,
    _pick_filling_mode,
    _retcode_name,
    check_autotrading_enabled,
    close_position,
    get_open_positions_by_magic,
    modify_position_sltp,
    send_market_order,
)
from bot.risk import OrderPlan


def make_plan(direction: int = LONG) -> OrderPlan:
    return OrderPlan(
        direction=direction, lot=0.01, entry_price=2000.0, sl=1990.0, tp=2020.0,
        risk_amount=5.0, sl_distance=10.0, reasons=[],
    )


# ── _retcode_name: introspeksi murni, tanpa koneksi ─────────────────────────

def test_retcode_name_resolves_known_codes():
    assert _retcode_name(mt5.TRADE_RETCODE_DONE) == "DONE"
    assert _retcode_name(mt5.TRADE_RETCODE_NO_MONEY) == "NO_MONEY"
    assert _retcode_name(mt5.TRADE_RETCODE_INVALID_STOPS) == "INVALID_STOPS"


def test_retcode_name_unknown_code_is_labeled_clearly():
    assert _retcode_name(999999) == "UNKNOWN(999999)"


# ── _pick_filling_mode: bitmask murni ────────────────────────────────────────

def test_pick_filling_mode_prefers_ioc_when_both_supported():
    assert _pick_filling_mode(3) == mt5.ORDER_FILLING_IOC  # bit0+bit1 = FOK+IOC


def test_pick_filling_mode_falls_back_to_fok_when_ioc_unsupported():
    assert _pick_filling_mode(1) == mt5.ORDER_FILLING_FOK  # hanya bit0


def test_pick_filling_mode_uses_ioc_when_only_ioc_supported():
    assert _pick_filling_mode(2) == mt5.ORDER_FILLING_IOC  # hanya bit1


def test_pick_filling_mode_returns_fallback_when_bitmask_empty():
    assert _pick_filling_mode(0) == mt5.ORDER_FILLING_RETURN


# ── Jalur kegagalan bersih tanpa koneksi live ────────────────────────────────

def test_check_autotrading_raises_clean_error_without_connection():
    with pytest.raises(OrderExecutionError, match="terminal_info"):
        check_autotrading_enabled()


def test_send_market_order_raises_clean_error_without_connection():
    with pytest.raises(OrderExecutionError):
        send_market_order(make_plan(LONG), symbol="XAUUSDm", deviation=20, magic=1, max_retries=1)


def test_close_position_raises_clean_error_without_connection():
    with pytest.raises(OrderExecutionError):
        close_position(
            ticket=123, symbol="XAUUSDm", volume=0.01,
            position_direction=SHORT, deviation=20, magic=1,
        )


def test_close_position_rejects_flat_direction():
    with pytest.raises(ValueError):
        close_position(
            ticket=123, symbol="XAUUSDm", volume=0.01,
            position_direction=0, deviation=20, magic=1,
        )


# ── Invariant retry/retcode (murni, tanpa koneksi) ──────────────────────────
# Deals nyata demo 2026-09-13: partial close 0.02->0.01 baru 2 detik setelah
# BUY ditolak FROZEN (10029), dan posisi yang sama langsung ditutup SL server.
# FROZEN adalah freeze sesaat broker; ia WAJIB ada di retryable set supaya
# close standalone (partial / manual) ikut mencoba lagi seperti send/modify.

def test_frozen_is_retryable():
    from bot.order_manager import RETRYABLE_RETCODES

    assert mt5.TRADE_RETCODE_FROZEN in RETRYABLE_RETCODES


def test_close_accepts_max_retries_kwarg():
    """close_position menerima max_retries seperti send/modify (kontrak retry
    seragam — beda perilaku antar fungsi exit adalah celah kekuatan hook)."""
    import inspect

    sig = inspect.signature(close_position)
    assert "max_retries" in sig.parameters
    assert "retry_delay_sec" in sig.parameters


def test_get_open_positions_raises_on_error_not_empty():
    """v0.20 (F2): positions_get() None = GALAT, BUKAN "posisi kosong".
    Memetakannya ke [] di akun HEDGING membuat rekonsiliasi menganggap posisi
    tidak ada dan bisa entry ganda. Sekarang dianggap kegagalan bersih."""
    with pytest.raises(OrderExecutionError, match="positions_get"):
        get_open_positions_by_magic("XAUUSDm", magic=1)


# ── modify_position_sltp (trailing SL) ──────────────────────────────────────


def test_modify_position_sltp_raises_clean_error_without_connection():
    with pytest.raises(OrderExecutionError):
        modify_position_sltp(
            ticket=123, symbol="XAUUSDm", sl=2005.0, tp=None,
            deviation=20, magic=1, max_retries=1,
        )


def test_modify_position_sltp_rejects_no_change():
    with pytest.raises(ValueError, match="keduanya None"):
        modify_position_sltp(
            ticket=123, symbol="XAUUSDm", sl=None, tp=None,
            deviation=20, magic=1,
        )


# ── v0.20: None echo → raise, jangan kirim 0.0 (F1) ─────────────────────────

def test_modify_sltp_echo_raises_when_positions_get_none(monkeypatch):
    """Bila salah satu dari sl/tp None, kita echo nilai dari posisi aktual.
    positions_get() mengembalikan None (galat IPC) → TIDAK boleh kita kirim
    tp=0.0 (yang = HAPUS TP broker). Harus raise."""
    import MetaTrader5 as mt5
    from types import SimpleNamespace
    monkeypatch.setattr(mt5, "terminal_info",
                        lambda: SimpleNamespace(trade_allowed=True))
    monkeypatch.setattr(mt5, "positions_get",
                        lambda ticket=None, symbol=None: None)
    monkeypatch.setattr(mt5, "last_error", lambda: (10031, "busy"))
    with pytest.raises(OrderExecutionError, match="positions_get"):
        modify_position_sltp(
            ticket=123, symbol="XAUUSDm", sl=None, tp=2020.0,
            deviation=20, magic=1, max_retries=1,
        )


def test_get_open_positions_raises_when_positions_get_none(monkeypatch):
    """None = galat, bukan list kosong (F2)."""
    import MetaTrader5 as mt5
    monkeypatch.setattr(mt5, "positions_get", lambda symbol=None: None)
    monkeypatch.setattr(mt5, "last_error", lambda: (10031, "busy"))
    with pytest.raises(OrderExecutionError, match="positions_get"):
        get_open_positions_by_magic("XAUUSDm", magic=1)
