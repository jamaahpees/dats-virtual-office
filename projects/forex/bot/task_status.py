"""Status per-task background — agregasi OS + log langsung (v1.0).

Menjawab keputusan pemilik: *"status yng dimaksud task yng brjlan misal
wathdog atau ai news dan sebagainya"*.

Daripada bergantung pada `reports/health_report.json` (yang bisa barnya basi
karena ditulis hanya tiap 5 menit dan bisa tercemar artifact), panel "Status
Task" membaca **sinyal OS + mtime/timestamp log langsung** per task:

  - 4× runner        : PID + heartbeat mtime (`logs/heartbeat_{id}.txt`)
  - 4× watchdog      : PID registry + log restart (`logs/watchdog_{id}.log`)
  - Health monitor   : `logs/health_monitor.log` timestamp
  - AutoNewsUpdater  : `logs/news_sync_status.json` `timestamp`
  - AI advisor       : entry terakhir `logs/ai_decision_logs.json`
  - Dashboard        : proses port 5057 (OS)

Modul ini **MURNI** — tidak mengimpor Flask/GUI, dan TIDAK memanggil MT5 API
langsung (kontensi API MT5 dari proses berlebih adalah akar insiden
40-proses-duplikat; tengok `bot/health_monitor.py`). Ia hanya membaca file
dan status proses OS. Dipakai BERSAMA oleh dashboard web (`/api/task-status`)
dan Control Center GUI (`launcher_gui.py`).

Status nilai per task: `hidup` / `beku` / `mati` / `basi` / `belum-berjalan`.
Sengaja memakai kata Indonesia untuk konsistensi tampilan; kode internal Inggris.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Ambang kesegaran: lama tanpa detak dianggap "beku"/"basi".
RUNNER_FROZEN_SECS = 5 * 60
SYNC_STALE_SECS = 30 * 60
HEALTH_STALE_SECS = 10 * 60

_LOG_DIR = ROOT / "logs"
_REPORTS_DIR = ROOT / "reports"

TASK_ORDER = [
    "scalping_gate",
    "day_trading_weighted",
    "swing_weighted",
    "scalping_pola",
    "watchdog",
    "health_monitor",
    "ai_news",
    "ai_advisor",
    "dashboard",
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(raw, default=None):
    """Urai timestamp ISO/`UTC`-suffix → datetime UTC-aware; None bila gagal."""
    if not raw:
        return default
    s = str(raw).strip()
    if not s:
        return default
    try:
        if s.upper().endswith(" UTC"):
            s = s[:-4] + "+00:00"
        elif s.upper().endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return default
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _age_secs(ts, now=None):
    if ts is None:
        return None
    now = now or _now()
    return max(0.0, (now - ts).total_seconds())


def _mtime(path: Path) -> datetime | None:
    try:
        if path.exists():
            return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        pass
    return None


def _tail_last(path: Path, max_bytes: int = 16384) -> list[str]:
    """Ekor file log (tanpa memuat seluruh file besar)."""
    try:
        if not path.exists():
            return []
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size <= max_bytes:
                fh.seek(0)
                data = fh.read()
            else:
                fh.seek(size - max_bytes)
                data = fh.read()
        return data.decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _last_line_containing(lines: list[str], needles: tuple[str, ...]) -> str | None:
    for line in reversed(lines):
        if any(n in line for n in needles):
            return line
    return None


# ── Sinyal per task ───────────────────────────────────────────────────────────


def _runner_status(cfg: dict, pids: dict, log_dir: Path, now: datetime) -> dict:
    from scripts.run_live_grid import is_pid_running
    from bot.watchdog import read_heartbeat

    rid = cfg["runner_id"]
    pid = pids.get(rid)
    # `load_pids` mencatat PID WATCHDOG; `is_pid_running` = watchdog hidup.
    watchdog_alive = is_pid_running(pid) if pid else False

    hb = read_heartbeat(log_dir / cfg["heartbeat_file"])
    if hb is not None and hb.tzinfo is None:
        hb = hb.replace(tzinfo=timezone.utc)
    hb_age = _age_secs(hb, now) if hb else None

    live_lines = _tail_last(log_dir / cfg["log_file"])
    wd_lines = _tail_last(log_dir / cfg["watchdog_log"])
    last_decision = _last_line_containing(
        live_lines, ("Keputusan [", "KEPUTUSAN", "Decision")
    )
    last_error = _last_line_containing(live_lines, ("ERROR", "CRITICAL", "Traceback"))

    # Crash-loop: watchdog menulis "restart ke-" saat tiap start (task #59).
    recent_restarts = 0
    for line in wd_lines:
        if "restart ke-" not in line:
            continue
        ts = _parse_ts(line.split(" ", 1)[0])
        if ts is None or _age_secs(ts, now) <= 5 * 60:
            recent_restarts += 1
    crash_loop = recent_restarts >= 2

    if not watchdog_alive:
        status = "mati"
    elif hb_age is not None and hb_age > RUNNER_FROZEN_SECS:
        status = "beku"
    elif hb_age is None:
        status = "mati"  # belum pernah detak → tidak benar-benar jalan
    else:
        status = "hidup"

    return {
        "kind": "runner",
        "task": rid,
        "nama": rid,
        "status": status,
        "crash_loop": crash_loop,
        "pid": pid if watchdog_alive else None,
        "since": hb.strftime("%Y-%m-%d %H:%M:%S") if hb else "-",
        "last_decision": last_decision,
        "last_error": last_error,
        "detail": f"heartbeat {hb_age:.0f}s lalu" if hb_age is not None else "belum ada detak",
    }


def _watchdog_tasks(pids: dict, log_dir: Path, now: datetime) -> list[dict]:
    """Per-task watchdog — hanya yang tercatat registry (mereka yang berjalan)."""
    out: list[dict] = []
    for rid, pid in pids.items():
        from scripts.run_live_grid import is_pid_running
        alive = is_pid_running(pid) if pid else False
        wd_lines = _tail_last(log_dir / f"watchdog_{rid}.log")
        last_restart = _last_line_containing(wd_lines, ("restart",))
        detail = last_restart or (
            f"PID {pid} {'hidup' if alive else 'mati'}" if pid else "-"
        )
        out.append({
            "kind": "watchdog",
            "task": f"watchdog:{rid}",
            "nama": f"Watchdog {rid}",
            "status": "hidup" if alive else "mati",
            "crash_loop": False,
            "pid": pid if alive else None,
            "since": "-",
            "last_decision": None,
            "last_error": None,
            "detail": detail[:160] if detail else "-",
        })
    return out


def _health_monitor_status(log_dir: Path, now: datetime) -> dict:
    lines = _tail_last(log_dir / "health_monitor.log")
    last = None
    for line in reversed(lines):
        ts = _parse_ts(line.split(" ", 1)[0])
        if ts is not None:
            last = ts
            break
    age = _age_secs(last, now) if last else None

    if last is None:
        status, detail = "belum-berjalan", "belum ada siklus"
    elif age > HEALTH_STALE_SECS:
        status = "basi"
        detail = f"siklus {age:.0f}s lalu (>{HEALTH_STALE_SECS // 60} mnt)"
    else:
        status = "hidup"
        detail = f"siklus {age:.0f}s lalu"
    return {
        "kind": "health_monitor",
        "task": "health_monitor",
        "nama": "Health Monitor",
        "status": status,
        "crash_loop": False,
        "pid": None,
        "since": last.strftime("%Y-%m-%d %H:%M:%S") if last else "-",
        "last_decision": _last_line_containing(lines, ("Siklus kesehatan selesai",)),
        "last_error": _last_line_containing(lines, ("ERROR", "CRITICAL", "Traceback")),
        "detail": detail,
    }


def _ai_news_status(log_dir: Path, now: datetime) -> dict:
    status_path = log_dir / "news_sync_status.json"
    if not status_path.exists():
        return {
            "kind": "ai_news",
            "task": "ai_news",
            "nama": "AutoNewsUpdater (Berita AI)",
            "status": "belum-berjalan",
            "crash_loop": False,
            "pid": None,
            "since": "-",
            "last_decision": None,
            "last_error": None,
            "detail": "belum ada siklus",
        }
    try:
        data = json.loads(status_path.read_text(encoding="utf-8"))
    except Exception:
        return {
            "kind": "ai_news",
            "task": "ai_news",
            "nama": "AutoNewsUpdater (Berita AI)",
            "status": "basi",
            "crash_loop": False,
            "pid": None,
            "since": "-",
            "last_decision": None,
            "last_error": None,
            "detail": "status JSON korup",
        }
    ts = _parse_ts(data.get("timestamp"))
    age = _age_secs(ts, now) if ts else None

    cal = data.get("calendar", {})
    news = data.get("news", {})
    feed = data.get("agent_feed", {})
    last_err = None
    for blk in (cal, news, feed):
        if isinstance(blk, dict) and not blk.get("success") and blk.get("error"):
            last_err = blk["error"]
            break

    if ts is None:
        status = "belum-berjalan"
        detail = "belum ada timestamp"
    elif age > SYNC_STALE_SECS:
        status = "basi"
        detail = f"siklus {age:.0f}s lalu (>{SYNC_STALE_SECS // 60} mnt)"
    elif last_err:
        status = "beku"
        detail = f"gagal terakhir: {last_err}"
    else:
        status = "hidup"
        detail = f"siklus {age:.0f}s lalu"
    if "upcoming_events" in data:
        detail = f"{detail} · {len(data['upcoming_events'])} event"
    return {
        "kind": "ai_news",
        "task": "ai_news",
        "nama": "AutoNewsUpdater (Berita AI)",
        "status": status,
        "crash_loop": False,
        "pid": None,
        "since": ts.strftime("%Y-%m-%d %H:%M:%S") if ts else "-",
        "last_decision": None,
        "last_error": None,
        "detail": detail[:200],
    }


def _ai_advisor_status(log_dir: Path, now: datetime) -> dict:
    path = log_dir / "ai_decision_logs.json"
    if not path.exists():
        return {
            "kind": "ai_advisor",
            "task": "ai_advisor",
            "nama": "AI Advisor",
            "status": "belum-berjalan",
            "crash_loop": False,
            "pid": None,
            "since": "-",
            "last_decision": None,
            "last_error": None,
            "detail": "belum ada log keputusan",
        }
    mtime = _mtime(path)
    age = _age_secs(mtime, now) if mtime else None
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        items = []
    last = items[0] if items else {}
    if isinstance(last, dict):
        last_ts = _parse_ts(last.get("timestamp") or last.get("created_at") or last.get("time"))
    else:
        last_ts = None

    if mtime is None:
        status, detail = "belum-berjalan", "belum ada log"
    elif age > SYNC_STALE_SECS:
        status = "basi"
        detail = f"entry terakhir {age:.0f}s lalu"
    else:
        status = "hidup"
        detail = f"entry terakhir {age:.0f}s lalu"
    return {
        "kind": "ai_advisor",
        "task": "ai_advisor",
        "nama": "AI Advisor",
        "status": status,
        "crash_loop": False,
        "pid": None,
        "since": last_ts.strftime("%Y-%m-%d %H:%M:%S") if last_ts else "-",
        "last_decision": (last.get("ai_comment") or last.get("summary") or None) if isinstance(last, dict) else None,
        "last_error": None,
        "detail": detail,
    }


def _dashboard_status() -> dict:
    alive = _port_in_use(5057)
    return {
        "kind": "dashboard",
        "task": "dashboard",
        "nama": "Dashboard Web",
        "status": "hidup" if alive else "mati",
        "crash_loop": False,
        "pid": None,
        "since": "-",
        "last_decision": None,
        "last_error": None,
        "detail": f"port 5057 {'terbuka' if alive else 'tutup'}",
    }


def _port_in_use(port: int) -> bool:
    """Cek apakah port 5057 dipakai — pengganti socket untuk status dashboard."""
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


# ── Agregasi ──────────────────────────────────────────────────────────────────


def collect_task_status() -> dict:
    """Kumpulkan status seluruh task background (MURNI, tanpa MT5 API).

    Mengembalikan dict dengan `tasks` (list per-task, urutan TASK_ORDER),
    `now`, `summary`, dan `errors` (masalah yang harus dilihat manusia).
    """
    now = _now()
    tasks: list[dict] = []
    errors: list[str] = []

    # 1. Runner + watchdog dari registry & log.
    try:
        from scripts.run_live_grid import get_all_runner_configs, load_pids

        configs = get_all_runner_configs()
        pids = load_pids()
        log_dir = _LOG_DIR
        runner_tasks = [_runner_status(cfg, pids, log_dir, now) for cfg in configs]
        watchdog_tasks = _watchdog_tasks(pids, log_dir, now)
        # Runner di posisi awal; watchdog menyusul bila ada registry (hanya
        # yang hidup/mati tercatat — tidak inventaris yang belum pernah start).
        occupied = {t["task"] for t in runner_tasks}
        for wt in watchdog_tasks:
            if wt["task"].split(":", 1)[-1] not in occupied and wt["status"] in ("hidup", "mati"):
                pass  # watchdog tak selalu 1:1 runner pemetaan; tampilkan tetap
        # Hanya tampilkan watchdog yang benar-benar ada di registry (hidup atau
        # mati tercatat); jangan inventaris yang belum pernah start.
        tasks.extend(runner_tasks)
        tasks.extend(wt for wt in watchdog_tasks if wt["status"] in ("hidup", "mati"))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"gagal membaca runner/watchdog: {exc}")

    # 2. Health monitor.
    tasks.append(_health_monitor_status(_LOG_DIR, now))

    # 3. AutoNewsUpdater.
    tasks.append(_ai_news_status(_LOG_DIR, now))

    # 4. AI advisor.
    tasks.append(_ai_advisor_status(_LOG_DIR, now))

    # 5. Dashboard (proses port 5057).
    tasks.append(_dashboard_status())

    # Ringkasan status keseluruhan — deterministic, bukan AI.
    healthy = [t for t in tasks if t["status"] == "hidup"]
    warning = [t for t in tasks if t["status"] in ("beku", "basi", "mati", "belum-berjalan")]
    if not tasks:
        summary = "UNKNOWN"
    elif warning:
        summary = "PERHATIAN"
    else:
        summary = "OK"

    for t in tasks:
        n = t["nama"]
        if t["status"] == "mati" and t["kind"] in ("runner", "watchdog"):
            errors.append(f"{n} mati")
        elif t["status"] == "beku":
            errors.append(f"{n} beku")
        elif t["status"] == "basi":
            errors.append(f"{n} basi")
        elif t["status"] == "belum-berjalan" and t["kind"] not in ("ai_news", "ai_advisor", "health_monitor", "dashboard"):
            errors.append(f"{n} belum berjalan")

    return {
        "now": now.isoformat(),
        "tasks": tasks,
        "healthy_count": len(healthy),
        "warning_count": len(warning),
        "summary": summary,
        "errors": errors,
    }