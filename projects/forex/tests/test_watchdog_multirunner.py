"""Uji multi-runner heartbeat dan watchdog functions."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bot.watchdog import (
    HEARTBEAT_PATH,
    _backoff,
    _is_frozen,
    read_heartbeat,
    write_heartbeat,
)


def test_write_and_read_custom_heartbeat(tmp_path: Path):
    custom_hb = tmp_path / "custom_hb.txt"
    assert read_heartbeat(custom_hb) is None

    write_heartbeat(custom_hb)
    assert custom_hb.exists()

    ts = read_heartbeat(custom_hb)
    assert ts is not None
    assert isinstance(ts, datetime)
    assert ts.tzinfo is not None

    elapsed = (datetime.now(timezone.utc) - ts).total_seconds()
    assert abs(elapsed) < 5.0


def test_is_frozen_with_custom_path_and_timeout(tmp_path: Path):
    custom_hb = tmp_path / "test_freeze.txt"

    # Belum ada file -> not frozen
    assert not _is_frozen(custom_hb, timeout_secs=10.0)

    # Baru ditulis -> not frozen
    write_heartbeat(custom_hb)
    assert not _is_frozen(custom_hb, timeout_secs=10.0)

    # Timeout kecil 0.001s setelah sleep sebentar -> frozen
    time.sleep(0.05)
    assert _is_frozen(custom_hb, timeout_secs=0.01)


def test_backoff_exponential():
    assert _backoff(0) == 30
    assert _backoff(1) == 30
    assert _backoff(2) == 30
    assert _backoff(3) == 30  # 30 * 2^0
    assert _backoff(4) == 60  # 30 * 2^1
    assert _backoff(5) == 120 # 30 * 2^2
    assert _backoff(10) <= 600
