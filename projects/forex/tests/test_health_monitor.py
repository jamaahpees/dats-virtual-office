"""Tes modul pemantau kesehatan berkala (bot/health_monitor.py).

Kasus yang diuji sesuai rencana task #60:
  1. Verdict deterministik menghasilkan teks tak kosong untuk tiap status
     (OK / PERHATIAN / KRITIS) — selingan AI tidak boleh mengosongkannya.
  2. build_health_snapshot() tidak melempar exception pada lingkungan kosong
     (registry PID `{}`, tidak ada file heartbeat) dan TIDAK berbohong
     mengembalikan "OK" — minimal PERHATIAN karena 0/4 runner aktif.
  3. write_health_report() menghasilkan 3 artefak valid di direktori sementara
     (JSON ter-parse, MD tak kosong, history log bertambah satu baris).
  4. run_health_cycle() end-to-end tidak melempar exception meski panggilan
     AI gagal — wajib jatuh ke verdict deterministik, bukan crash.

Catatan patch: health_monitor mengimpor berat di DALAM badan fungsi
(`from scripts.run_live_grid import ...`, `from bot.watchdog import ...`,
`from bot.ai_advisor import _call_ai_api_for_commentary`), jadi monkeypatch
harus menancap di modul SUMBER, bukan di `bot.health_monitor` — atribut
`hm.scripts_run_live_grid` dst tidak pernah ada.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from bot import health_monitor as hm


def _mini_snapshot(status: str = "OK", active: int = 4, reasons: list[str] | None = None) -> dict:
    """Snapshot sah minimal yang bisa dipakai tanpa menyentuh file nyata."""
    return {
        "timestamp": "2026-09-11T08:00:00+00:00",
        "overall_status": status,
        "overall_reasons": reasons or ["Semua runner hidup, akun segar, RiskGuard normal"],
        "runners": [],
        "active_count": active,
        "total_count": 4,
        "crash_loop_runners": [],
        "frozen_runners": [],
        "account": {"synced_at": "2026-09-11T07:59:00+00:00", "equity": 100000.0},
        "riskguard": {"blocked": False, "summary": "RiskGuard normal"},
    }


def _mock_runner_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nolkan lingkungan runner/akun: PID kosong, tak ada heartbeat, cache kosong."""
    monkeypatch.setattr("scripts.run_live_grid.load_pids", lambda: {})
    monkeypatch.setattr("scripts.run_live_grid.is_pid_running", lambda pid: False)
    monkeypatch.setattr("bot.watchdog.read_heartbeat", lambda p: None)
    monkeypatch.setattr(
        "bot.account_sync.read_cached_account_summary",
        lambda auto_sync_if_missing=False: {"synced_at": None, "equity": None},
    )


# ── 1. Verdict deterministik per status ──────────────────────────────────────


@pytest.mark.parametrize(
    "status,keyword",
    [
        ("OK", "normal"),
        ("PERHATIAN", "perhatian"),
        ("KRITIS", "tindakan"),
    ],
)
def test_deterministic_verdict_nonempty_for_each_status(status: str, keyword: str) -> None:
    snap = _mini_snapshot(status=status)
    verdict = hm._deterministic_verdict(snap)
    assert isinstance(verdict, str)
    assert len(verdict) > 20
    # Menyebut statusnya supaya verdict tidak "mengarang"
    assert keyword in verdict.lower()


def test_deterministic_verdict_kritis_mentions_runner_crash() -> None:
    snap = _mini_snapshot(
        status="KRITIS",
        active=0,
        reasons=["Runner day_trading_weighted crash loop terdeteksi"],
    )
    verdict = hm._deterministic_verdict(snap)
    assert "tindakan" in verdict.lower() or "serius" in verdict.lower()


# ── 2. Snapshot pada lingkungan kosong ────────────────────────────────────────


@pytest.mark.parametrize(
    "raw,expected_offset",
    [
        ("2026-09-10 12:15:21 UTC", "+00:00"),
        ("2026-09-10T12:15:21Z", "+00:00"),
        ("2026-09-10T12:15:21+00:00", "+00:00"),
        ("2026-09-10 12:15:21", "+00:00"),  # naif → dianggap UTC
    ],
)
def test_parse_synced_at_handles_utc_suffix(raw: str, expected_offset: str) -> None:
    """Regresi: cache akun menulis `synced_at` dgn akhiran ` UTC`/`Z` yang tidak
    dipahami fromisoformat. Sebelum diperbaiki, semua baris FALSE-KRITIS
    ("belum pernah tersinkronisasi") padahal cache segar (laporan nyata 2026-09-11)."""
    dt = hm._parse_synced_at(raw)
    assert dt is not None, f"raw={raw!r} gagal diurai"
    assert dt.utcoffset() == timedelta(0), f"raw={raw!r} bukan UTC"


def test_parse_synced_at_none_on_empty() -> None:
    assert hm._parse_synced_at(None) is None
    assert hm._parse_synced_at("") is None
    assert hm._parse_synced_at("belum sinkron") is None
    assert hm._parse_synced_at("bukan tanggal") is None


def test_build_snapshot_empty_env_no_exception_not_fake_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    # Registry PID kosong `{}`, tidak ada file heartbeat → 0/4 runner AKTIF hidup
    # (4 gold; runner BTC enabled=False tidak termasuk hitungan kesehatan),
    # tapi snapshot harus tetap terbentuk (bukan exception) dan jelas-jelas
    # melaporkan masalah (PERHATIAN atau lebih parah), bukan "OK" palsu.
    _mock_runner_env(monkeypatch)

    snap = hm.build_health_snapshot()
    assert snap["overall_status"] in ("PERHATIAN", "KRITIS")
    assert snap["total_count"] == 2  # 2 runner aktif: hanzo (Gold) & btc_hanzo (BTC)
    assert snap["active_count"] == 0
    assert snap["overall_reasons"], "harus ada alasan eksplisit, bukan daftar kosong"


# ── 3. Tulis laporan ke direktori sementara ───────────────────────────────────


def test_write_health_report_three_files_tmp(tmp_path: Path) -> None:
    jp = tmp_path / "health_report.json"
    mp = tmp_path / "health_report.md"
    hp = tmp_path / "health_history.log"
    snap = _mini_snapshot(status="OK")

    hm.write_health_report(
        snap,
        "Verdict uji.",
        "deterministik (AI offline)",
        json_path=jp, md_path=mp, history_path=hp,
    )

    assert jp.exists() and mp.exists()
    data = json.loads(jp.read_text(encoding="utf-8"))
    assert data["snapshot"]["overall_status"] == "OK"
    assert data["verdict_text"] == "Verdict uji."
    assert data["verdict_source"] == "deterministik (AI offline)"
    assert mp.read_text(encoding="utf-8").strip()
    assert hp.read_text(encoding="utf-8").strip()


def test_write_health_report_history_appends(tmp_path: Path) -> None:
    jp = tmp_path / "health_report.json"
    mp = tmp_path / "health_report.md"
    hp = tmp_path / "health_history.log"
    snap = _mini_snapshot(status="OK")
    hm.write_health_report(snap, "v1", "det", json_path=jp, md_path=mp, history_path=hp)
    hm.write_health_report(_mini_snapshot(status="PERHATIAN", active=3), "v2", "det", json_path=jp, md_path=mp, history_path=hp)
    lines = hp.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "v1" in lines[0]
    assert "v2" in lines[1]

    # json/md ikut diarahkan ke sementara — jangan tulis ke reports/ produksi.
    assert jp.read_text(encoding="utf-8").strip()
    assert mp.read_text(encoding="utf-8").strip()


# ── 4. Siklus penuh jatuh ke fallback deterministik saat AI gagal ─────────────


def test_run_health_cycle_falls_back_when_ai_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _mock_runner_env(monkeypatch)

    # Redirect artifact laporan ke sementara supaya tes tidak menulis ke reports/
    monkeypatch.setattr(hm, "HEALTH_JSON_PATH", tmp_path / "h.json")
    monkeypatch.setattr(hm, "HEALTH_MD_PATH", tmp_path / "h.md")
    monkeypatch.setattr(hm, "HEALTH_HISTORY_PATH", tmp_path / "h.log")

    def fake_ai(*args, **kwargs):
        return (False, "", "koneksi mati")

    # generate_verdict memanggil `from bot.ai_advisor import _call_ai_api_for_commentary`
    # di dalam fungsi → patch di modul SUMBER.
    monkeypatch.setattr("bot.ai_advisor._call_ai_api_for_commentary", fake_ai)
    snap = hm.run_health_cycle()

    assert snap["overall_status"] in ("PERHATIAN", "KRITIS")
    assert (tmp_path / "h.json").exists()
    report = json.loads((tmp_path / "h.json").read_text(encoding="utf-8"))
    assert report["verdict_source"].startswith("deterministik")
    assert report["verdict_text"].strip()