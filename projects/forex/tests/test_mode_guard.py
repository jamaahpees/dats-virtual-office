"""Uji unit untuk sistem proteksi pergantian mode sintesis & preset (ModeGuard)."""

from __future__ import annotations

import pytest
from pathlib import Path

from bot import mode_guard
from bot.mode_guard import (
    ModeSwitchSecurityError,
    RunnerModeState,
    check_mode_switch_safety,
    load_runner_mode_state,
    save_runner_mode_state,
    validate_and_lock_runner_mode,
)


@pytest.fixture
def clean_state_dir(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(mode_guard, "STATE_DIR", tmp_path)
    return tmp_path


def test_initial_startup_is_allowed(clean_state_dir):
    is_safe, msg, open_pos = check_mode_switch_safety(
        runner_id="day_trading_weighted",
        new_style="day_trading",
        new_mode="weighted",
        magic=1001,
        check_mt5=False,
    )
    assert is_safe is True
    assert open_pos == []


def test_same_mode_and_style_is_allowed(clean_state_dir):
    initial = RunnerModeState(
        runner_id="test_runner",
        style="day_trading",
        mode="weighted",
        magic=1001,
        symbol="XAUUSDm",
        updated_at="2026-09-08 12:00:00 UTC",
    )
    save_runner_mode_state(initial)

    is_safe, msg, open_pos = check_mode_switch_safety(
        runner_id="test_runner",
        new_style="day_trading",
        new_mode="weighted",
        magic=1001,
        check_mt5=False,
    )
    assert is_safe is True


def test_mode_switch_with_no_open_positions_is_allowed(clean_state_dir, monkeypatch):
    initial = RunnerModeState(
        runner_id="test_runner",
        style="day_trading",
        mode="weighted",
        magic=1001,
        symbol="XAUUSDm",
        updated_at="2026-09-08 12:00:00 UTC",
    )
    save_runner_mode_state(initial)

    # Mock no open positions
    monkeypatch.setattr(mode_guard, "get_open_positions_for_magic", lambda magic, symbol: [])

    is_safe, msg, open_pos = check_mode_switch_safety(
        runner_id="test_runner",
        new_style="day_trading",
        new_mode="veto_only",
        magic=1001,
        check_mt5=True,
    )
    assert is_safe is True
    assert "Aman" in msg


def test_mode_switch_with_active_open_positions_is_rejected(clean_state_dir, monkeypatch):
    initial = RunnerModeState(
        runner_id="test_runner",
        style="day_trading",
        mode="weighted",
        magic=1001,
        symbol="XAUUSDm",
        updated_at="2026-09-08 12:00:00 UTC",
    )
    save_runner_mode_state(initial)

    # Mock open positions exist in MT5
    fake_positions = [
        {
            "ticket": 999123,
            "symbol": "XAUUSDm",
            "type": "BUY",
            "volume": 0.01,
            "price_open": 3950.0,
            "profit": 12.5,
        }
    ]
    monkeypatch.setattr(mode_guard, "get_open_positions_for_magic", lambda magic, symbol: fake_positions)

    is_safe, msg, open_pos = check_mode_switch_safety(
        runner_id="test_runner",
        new_style="scalping",
        new_mode="gate",
        magic=1001,
        check_mt5=True,
    )
    assert is_safe is False
    assert len(open_pos) == 1
    assert "PERGANTIAN MODE DITOLAK" in msg
    assert "LANGKAH PENGAMANAN WAJIB" in msg

    # Verify validate_and_lock_runner_mode raises ModeSwitchSecurityError
    with pytest.raises(ModeSwitchSecurityError) as exc_info:
        validate_and_lock_runner_mode(
            runner_id="test_runner",
            style="scalping",
            mode="gate",
            magic=1001,
        )
    assert "PERGANTIAN MODE DITOLAK" in str(exc_info.value)
