"""Tes bot/task_status.py — status per-task background (murni, tanpa MT5 API).

Dikunci awal karena panel Status Task dashboard + Control Center GUI sama-sama
membaca hasil `collect_task_status()`; hasil yang salah akan tampil di kedua
tampilan sekaligus. Modul ini murni (tidak impor Flask) dan TIDAK menyentuh API
MT5 — hanya sinyal OS + timestamp log.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from bot import task_status as ts


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# ── 1. Primitif waktu ─────────────────────────────────────────────────────────


def test_parse_ts_handles_z_utc_suffix_and_naive() -> None:
    assert ts._parse_ts("2026-09-11T08:00:00Z").tzinfo is not None
    assert ts._parse_ts("2026-09-11 08:00:00 UTC").tzinfo is not None
    assert ts._parse_ts("2026-09-11 08:00:00").tzinfo is not None  # naive → UTC
    assert ts._parse_ts(None) is None
    assert ts._parse_ts("bukan-timestamp") is None


def test_age_secs_zero_floor() -> None:
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    past = now - timedelta(seconds=45)
    assert ts._age_secs(past, now) == 45.0
    future = now + timedelta(seconds=10)
    assert ts._age_secs(future, now) == 0.0
    assert ts._age_secs(None) is None


# ── 2. Runner: watchdog mati vs hidup; heartbeat beku ─────────────────────────


def test_runner_status_watchdog_dead_is_mati(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: False)
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    cfg = {
        "runner_id": "scalping_gate",
        "heartbeat_file": "heartbeat_scalping_gate.txt",
        "log_file": "live_scalping_gate.log",
        "watchdog_log": "watchdog_scalping_gate.log",
    }
    _write(tmp_path / "heartbeat_scalping_gate.txt", "2026-09-13 11:59:00")
    st = ts._runner_status(cfg, {"scalping_gate": 1234}, tmp_path, now)
    assert st["status"] == "mati"
    assert st["pid"] is None
    assert st["kind"] == "runner"
    assert st["crash_loop"] is False


def test_runner_status_watchdog_alive_stale_heartbeat_is_beku(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: True)
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    cfg = {
        "runner_id": "day_trading_weighted",
        "heartbeat_file": "heartbeat_day_trading_weighted.txt",
        "log_file": "live_day_trading_weighted.log",
        "watchdog_log": "watchdog_day_trading_weighted.log",
    }
    # Heartbeat 10 menit lalu → di atas ambang beku 5 menit.
    stale = (now - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    _write(tmp_path / "heartbeat_day_trading_weighted.txt", stale)
    st = ts._runner_status(cfg, {"day_trading_weighted": 99}, tmp_path, now)
    assert st["status"] == "beku"
    assert "600s" in st["detail"] or "beku" in st["detail"]


def test_runner_status_watchdog_alive_fresh_heartbeat_is_hidup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: True)
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    cfg = {
        "runner_id": "swing_weighted",
        "heartbeat_file": "heartbeat_swing_weighted.txt",
        "log_file": "live_swing_weighted.log",
        "watchdog_log": "watchdog_swing_weighted.log",
    }
    fresh = (now - timedelta(seconds=20)).strftime("%Y-%m-%d %H:%M:%S")
    _write(tmp_path / "heartbeat_swing_weighted.txt", fresh)
    st = ts._runner_status(cfg, {"swing_weighted": 11}, tmp_path, now)
    assert st["status"] == "hidup"
    assert st["pid"] == 11


def test_runner_status_crash_loop_detected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: True)
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    cfg = {
        "runner_id": "scalping_pola",
        "heartbeat_file": "heartbeat_scalping_pola.txt",
        "log_file": "live_scalping_pola.log",
        "watchdog_log": "watchdog_scalping_pola.log",
    }
    hb = (now - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M:%S")
    _write(tmp_path / "heartbeat_scalping_pola.txt", hb)
    # Format asli watchdog: "%Y-%m-%dT%H:%M:%S%z" (asctime + T + offset).
    wd_log = "\n".join(
        f"{(now - timedelta(minutes=1, seconds=10 * i)).strftime('%Y-%m-%dT%H:%M:%S%z')} INFO bot.watchdog: Restart dalam 45 detik (restart ke-{i})…"
        for i in range(3)
    )
    _write(tmp_path / "watchdog_scalping_pola.log", wd_log)
    st = ts._runner_status(cfg, {"scalping_pola": 7}, tmp_path, now)
    assert st["status"] == "hidup"  # watchdog hidup + detak segar
    assert st["crash_loop"] is True


# ── 3. Health / AutoNews / AI advisor — kategori status ──────────────────────


def test_health_monitor_refuses_stale_cycle(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    old = (now - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    _write(tmp_path / "health_monitor.log", f"{old} Siklus kesehatan selesai")
    st = ts._health_monitor_status(tmp_path, now)
    assert st["status"] == "basi"


def test_ai_news_status_ok_and_basi(tmp_path: Path) -> None:
    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    fresh = {
        "timestamp": now.isoformat(),
        "calendar": {"success": True},
        "news": {"success": True},
        "agent_feed": {"success": True},
        "upcoming_events": [{"event": "FOMC"}, {"event": "NFP"}],
    }
    _write(tmp_path / "news_sync_status.json", json.dumps(fresh))
    st = ts._ai_news_status(tmp_path, now)
    assert st["status"] == "hidup"
    assert "2 event" in st["detail"]

    stale = dict(fresh)
    stale["timestamp"] = (now - timedelta(hours=2)).isoformat()
    _write(tmp_path / "news_sync_status.json", json.dumps(stale))
    st2 = ts._ai_news_status(tmp_path, now)
    assert st2["status"] == "basi"


def test_ai_news_status_corrupt_json_is_basi(tmp_path: Path) -> None:
    _write(tmp_path / "news_sync_status.json", "{BUKAN-JSON")
    st = ts._ai_news_status(tmp_path, datetime.now(timezone.utc))
    assert st["status"] == "basi"
    assert "korup" in st["detail"]


def test_ai_advisor_status_missing_file_is_belum(tmp_path: Path) -> None:
    st = ts._ai_advisor_status(tmp_path, datetime.now(timezone.utc))
    assert st["status"] == "belum-berjalan"


# ── 4. Agregasi collect_task_status ──────────────────────────────────────────

_MIN_CFG = {
    "scalping_gate": {
        "runner_id": "scalping_gate",
        "heartbeat_file": "heartbeat_scalping_gate.txt",
        "log_file": "live_scalping_gate.log",
        "watchdog_log": "watchdog_scalping_gate.log",
    }
}


def test_collect_task_status_summary_covers_all_tasks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ts, "_LOG_DIR", tmp_path)
    monkeypatch.setattr(ts, "_REPORTS_DIR", tmp_path)
    cfg = dict(_MIN_CFG)
    monkeypatch.setattr("scripts.run_live_grid.get_all_runner_configs", lambda: [cfg["scalping_gate"]])
    monkeypatch.setattr("scripts.run_live_grid.load_pids", lambda: {"scalping_gate": 424242})
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: True)

    now = datetime(2026, 9, 13, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(ts, "_now", lambda: now)
    _write(tmp_path / "heartbeat_scalping_gate.txt", (now - timedelta(seconds=10)).strftime("%Y-%m-%d %H:%M:%S"))
    _write(tmp_path / "health_monitor.log", f"{now.isoformat()} Siklus kesehatan selesai")
    _write(tmp_path / "news_sync_status.json", json.dumps({
        "timestamp": now.isoformat(), "calendar": {"success": True},
        "news": {"success": True}, "agent_feed": {"success": True},
        "upcoming_events": [],
    }))

    monkeypatch.setattr(ts, "_dashboard_status", lambda: {
        "kind": "dashboard", "task": "dashboard", "nama": "Dashboard Web",
        "status": "mati", "crash_loop": False, "pid": None, "since": "-",
        "last_decision": None, "last_error": None, "detail": "port 5057 tutup",
    })

    out = ts.collect_task_status()
    names = [t["nama"] for t in out["tasks"]]
    # Runner + health + ai news + ai advisor + dashboard semua hadir.
    assert any("scalping_gate" in n for n in names)
    assert any("Health Monitor" in n for n in names)
    assert any("AutoNewsUpdater" in n for n in names)
    assert any("AI Advisor" in n for n in names)
    assert any("Dashboard" in n for n in names)

    runner = next(t for t in out["tasks"] if t["kind"] == "runner")
    assert runner["status"] == "hidup"
    assert out["summary"] in ("OK", "PERHATIAN")
    # ai_advisor belum berjalan → PERHATIAN, tapi tidak boleh error false-alarm.
    assert isinstance(out["errors"], list)


def test_collect_task_status_never_calls_mt5(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """collect_task_status harus gagal/kompak bila MT5 API disentuh (regresi atas
    insiden 40-proses-duplikat task #34: modul ini hanya membaca file + OS)."""
    import bot.task_status as ts_mod

    def _forbid_mt5(*args, **kwargs):  # pragma: no cover
        raise AssertionError("collect_task_status tidak boleh memanggil API MT5")

    monkeypatch.setattr(ts_mod, "_LOG_DIR", tmp_path)
    # Prediksi: tidak ada pemanggil mt5.* di body — cek impor runtime memakai
    # stub yang meledak bila dipakai.
    import MetaTrader5 as mt5
    monkeypatch.setattr(mt5, "initialize", _forbid_mt5)
    monkeypatch.setattr(mt5, "terminal_info", _forbid_mt5)
    monkeypatch.setattr(mt5, "account_info", _forbid_mt5)
    monkeypatch.setattr("scripts.run_live_grid.get_all_runner_configs", lambda: [])
    monkeypatch.setattr("scripts.run_live_grid.load_pids", lambda: {})
    out = ts_mod.collect_task_status()
    assert isinstance(out, dict)
    assert "tasks" in out