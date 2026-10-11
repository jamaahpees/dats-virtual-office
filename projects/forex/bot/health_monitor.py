"""Health Monitor — laporan kesehatan sistem berkala (v1.23).

Menjawab kekhawatiran pemilik: *"khawatir ketika ditinggal ada sistem yang tidak
terlihat tetapi bug atau error"*. Satu proses ringan berjalan tiap interval
(default 5 menit) yang:

  1. Mengumpulkan status seluruh runner live grid + akun MT5 + RiskGuard.
  2. Menghitung status keseluruhan deterministik (KRITIS / PERHATIAN / OK) dengan
     daftar alasan konkret -- BUKAN tebakan AI, supaya bisa diuji dan diverifikasi.
  3. Menghasilkan verdict singkat Bahasa Indonesia dari AI (dengan fallback
     deterministik bila AI tidak bisa dihubungi -- pemantau tidak boleh mati
     hanya karena AI offline).
  4. Menulis rekap mesin-baca (`health_report.json`), manusia-baca
     (`health_report.md`), dan riwayat append-satu-baris (`health_history.log`),
     plus satu baris INFO di log-nya sendiri.
  5. Thread daemon periodik, dipasang di startup dashboard
     (`dashboard/status_app.py`) — dashboard adalah proses independen yang sudah
     ada, tidak perlu exe/proses baru.

KONSTRAIN KRITIS (insiden task #34): modul ini TIDAK PERNAH memanggil MT5 API
secara langsung (`sync_account_data()` / `mt5.initialize`). Ia hanya membaca
cache: `bot.account_sync.read_cached_account_summary(auto_sync_if_missing=False)`.
Kontensi API MT5 dari proses berlebih adalah akar 40-proses-duplikat; menambah
satu pemanggil MT5 setiap 5 menit mengulang kesalahan yang sama.

Modul ini murni observasi (read-only terhadap runner/akun) — tidak pernah
mengirim order, tidak menyentuh `bot/risk.py`, jadi tidak melanggar larangan
"live dilarang selama CONFIG.unverified() tidak kosong".
"""

from __future__ import annotations

import json
import logging
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

# Saat frozen (PyInstaller onedir) `__file__` berada di _internal/ sehingga
# resolusi naive .parent.parent menunjuk ke _internal/ (tanpa data/ dan logs/):
# `_embed_ai_plan_into_sync` akan menulis `ai_plan` ke _internal/logs/, padahal
# AutoNewsUpdater & dashboard membaca dist/logs/ — hasilnya dua status beda file
# dan "Rencana Berita" kosong. Cari folder aplikasi bersama yang memuat data/ +
# logs/ (pola yang sama dengan status_app.ROOT & auto_updater.ROOT).
ROOT = Path(__file__).resolve().parent.parent
if getattr(sys, "frozen", False):
    _candidates = [
        Path(sys.executable).resolve().parent,
        Path(sys.executable).resolve().parent.parent,
        Path(sys.executable).resolve().parent.parent.parent,
    ]
    ROOT = next(
        (c for c in _candidates if (c / "data").exists() and (c / "logs").exists()),
        ROOT,
    )
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.config import LOG_DIR  # noqa: E402

# Output laporan -- path bottom-line bisa dioverride lewat parameter fungsi
# (dipakai tes dengan direktori sementara; konvensi nama file tetap Inggris).
HEALTH_JSON_PATH = ROOT / "reports" / "health_report.json"
HEALTH_MD_PATH = ROOT / "reports" / "health_report.md"
HEALTH_HISTORY_PATH = ROOT / "reports" / "health_history.log"
HEALTH_LOG_PATH = LOG_DIR / "health_monitor.log"

# Seberapa basi cache akun sebelum dianggap PERHATIAN (murni kesegaran data,
# independen dari frekuensi trading -- sinkronisasi akun normalnya jauh lebih
# sering dari 15 menit).
ACCOUNT_STALE_SECS = 15 * 60

# Jumlah tanda "restart ke-" dalam jendela waktu ini menandakan crash-loop.
CRASH_LOOP_WINDOW_SECS = 5 * 60
CRASH_LOOP_MIN_RESTARTS = 2

_DEFAULT_INTERVAL_SECS = 300.0  # 5 menit, sesuai keputusan pemilik

logger = logging.getLogger("bot.health_monitor")
_LOGGING_CONFIGURED = False


def _setup_logging() -> None:
    """Pasang FileHandler ke logs/health_monitor.log sekali (idempoten).

    Setiap siklus menulis 1 baris INFO -- file log ini sendiri adalah "bukti
    hidup" berkala yang diminta pemilik, tanpa perlu membuka dashboard.
    """
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED or logger.handlers:
        _LOGGING_CONFIGURED = True
        return
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(HEALTH_LOG_PATH, encoding="utf-8")
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-8s %(name)s: %(message)s",
                datefmt="%Y-%m-%dT%H:%M:%S%z",
            )
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    except OSError:
        pass
    _LOGGING_CONFIGURED = True


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Baca ekor file dengan aman ───────────────────────────────────────────────


def _tail_lines(path: Path | str, max_bytes: int = 65536) -> list[str]:
    """Baca ekor file teks tanpa memuat file besar ke memori penuh.

    Dipakai untuk mengekor `live_*.log` dan `watchdog_*.log` — cari baris
    terakhir berisi pola tertentu (keputusan, error, restart) tanpa membaca
    puluhan MB log lama.
    """
    p = Path(path)
    if not p.exists():
        return []
    size = p.stat().st_size
    try:
        with p.open("rb") as fh:
            if size <= max_bytes:
                fh.seek(0)
                data = fh.read()
            else:
                fh.seek(size - max_bytes)
                data = fh.read()
    except OSError:
        return []
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    return lines


def _last_line_containing(lines: list[str], needles: tuple[str, ...]) -> str | None:
    """Baris terakhir yang mengandung salah satu pola, atau None bila tak ada."""
    for line in reversed(lines):
        if any(n in line for n in needles):
            return line
    return None


def _parse_ts_prefix(line: str) -> datetime | None:
    """Parso timestamp di awal baris log format `%(asctime)s` → datetime UTC-aware."""
    first = line.split(" ", 1)[0].strip()
    if not first:
        return None
    try:
        dt = datetime.fromisoformat(first)
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ── Status per runner ────────────────────────────────────────────────────────


def _runner_health(cfg: dict, pids: dict, log_dir: Path, now: datetime | None = None) -> dict:
    """Kumpulkan status satu runner: proses hidup, beku, keputusan terakhir,
    error terakhir, dan tanda crash-loop dari log watchdog.

    Deteksi crash-loop memakai baris `"Memulai live_runner (restart ke-%d)…"`
    di `watchdog_{id}.log` (pola bug yang baru saja diperbaiki, task #59):
    watchdog menulis baris itu di setiap percobaan start. Dua atau lebih dalam
    jendela 5 menit = proses di-bunuh instan berulang-ulang → berlari di
    tempat, tidak pernah sempat memproses satu bar pun.
    """
    now = now or datetime.now(timezone.utc)
    from scripts.run_live_grid import is_pid_running
    from bot.watchdog import read_heartbeat, _is_frozen

    rid = cfg["runner_id"]
    pid = pids.get(rid)
    running = is_pid_running(pid) if pid else False

    hb_file = log_dir / cfg["heartbeat_file"]
    last_hb = read_heartbeat(hb_file)
    if last_hb is not None and last_hb.tzinfo is None:
        last_hb = last_hb.replace(tzinfo=timezone.utc)
    frozen = (running and _is_frozen(hb_file, timeout_secs=cfg["heartbeat_timeout"])) if last_hb else False
    heartbeat_age = (now - last_hb).total_seconds() if last_hb else None

    live_lines = _tail_lines(log_dir / cfg["log_file"])
    wd_lines = _tail_lines(log_dir / cfg["watchdog_log"])

    last_decision = _last_line_containing(live_lines, ("Keputusan [",))
    last_error = _last_line_containing(live_lines, ("ERROR", "CRITICAL"))

    # Hitung restart baru-baru ini dari timestamp baris watchdog.
    recent_restarts = 0
    for line in wd_lines:
        if "Memulai live_runner (restart ke-" not in line:
            continue
        ts = _parse_ts_prefix(line)
        if ts is not None:
            if (now - ts).total_seconds() <= CRASH_LOOP_WINDOW_SECS:
                recent_restarts += 1
        else:
            # Timestamp tak terparso (format berubah?) — fallback konservatif:
            # hitung semua baris restart (stabil normalnya hanya 1x saat start).
            recent_restarts += 1

    crash_loop = recent_restarts >= CRASH_LOOP_MIN_RESTARTS

    return {
        "runner_id": rid,
        "style": cfg["style"],
        "mode": cfg["mode"],
        "signal_tf": cfg["signal_tf"],
        "htf_tf": cfg["htf_tf"],
        "magic": cfg["magic"],
        "pid": pid if running else None,
        "running": running,
        "frozen": frozen,
        "heartbeat_age_secs": heartbeat_age,
        "heartbeat": last_hb.strftime("%Y-%m-%d %H:%M:%S") if last_hb else "-",
        "last_decision_line": last_decision,
        "last_error_line": last_error,
        "recent_restarts": recent_restarts,
        "crash_loop_suspected": crash_loop,
    }


# ── Sidik status keseluruhan ─────────────────────────────────────────────────


def _parse_synced_at(raw) -> datetime | None:
    """Urai nilai `synced_at` cache akun (ISO string) → datetime UTC-aware.

    Format cache dari `bot.account_sync` memakai akhiran `" UTC"`
    (`"2026-09-10 12:15:21 UTC"`) yang tidak dipahami `datetime.fromisoformat`.
    Normalisasi dulu: akhiran ` UTC`/`Z` → offset `+00:00`, lalu urai. Kegagalan
    urai (format berubah? data kosong?) dikembalikan sebagai None — dan None inilah
    "belum pernah tersinkron", sinyal KRITIS yang jujur, bukan hasil parse yang
    membisu.
    """
    if not raw:
        return None
    if isinstance(raw, str) and raw.strip().lower() in ("belum sinkron", ""):
        return None
    try:
        s = str(raw).strip()
        if not s:
            return None
        # `"… UTC"` → `"+00:00"`; `"Z"` → `"+00:00"` (dibaca naif → UTC-aware)
        if s.upper().endswith(" UTC"):
            s = s[:-4] + "+00:00"
        elif s.upper().endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_health_snapshot(now: datetime | None = None) -> dict:
    """Bangun sidik kesehatan seluruh sistem.

    Membaca HANYA cache/statis: registry PID, file heartbeat, ekor log, cache
    akun (`auto_sync_if_missing=False` — tidak pernah membuka koneksi MT5 baru),
    dan status RiskGuard. Tak satu pun langkah memicu aksi di luar proses ini.

    `overall_status` adalah perhitungan deterministik (lihat docstring modul) —
    bukan dari AI, jadi bisa diuji dan tidak "mengarang".
    """
    now = now or datetime.now(timezone.utc)

    reasons: list[str] = []
    runners: list[dict] = []

    try:
        from scripts.run_live_grid import get_active_runner_configs, load_pids

        # HANYA runner aktif (4 gold). Runner BTC (btc_*, enabled=False) adalah
        # definisi nonaktif — bukan proses yang diharap hidup, jadi memasukkannya
        # ke snapshot kesehatan menghasilkan alarm "0/8" permanen yang palsu.
        configs = get_active_runner_configs()
        pids = load_pids()
        log_dir = Path("logs")
        runners = [_runner_health(cfg, pids, log_dir, now=now) for cfg in configs]
    except Exception as exc:  # noqa: BLE001 -- sidik tetap harus dibangun
        runners = []
        reasons.append(f"Gagal membaca konfigurasi/PID runner: {exc}")

    total = len(runners)
    active = sum(1 for r in runners if r["running"])
    crash_loop = [r["runner_id"] for r in runners if r["crash_loop_suspected"]]
    frozen_rids = [r["runner_id"] for r in runners if r["frozen"]]

    # Akun MT5 — dari cache, tanpa koneksi.
    try:
        from bot.account_sync import read_cached_account_summary
        account = read_cached_account_summary(auto_sync_if_missing=False)
    except Exception as exc:  # noqa: BLE001
        account = {"synced_at": None, "error": str(exc)}
        reasons.append(f"Gagal membaca cache akun: {exc}")

    synced_at = _parse_synced_at(account.get("synced_at"))
    account_stale = False
    if synced_at is None:
        account_never_synced = True
        reasons.append("Akun MT5 belum pernah tersinkronisasi (cache kosong)")
    else:
        account_never_synced = False
        account_stale = (now - synced_at).total_seconds() > ACCOUNT_STALE_SECS
        if account_stale:
            ago = int((now - synced_at).total_seconds() // 60)
            reasons.append(f"Cache akun basi ({ago} menit lalu, > {ACCOUNT_STALE_SECS // 60} mnt)")

    # RiskGuard.
    try:
        from bot.riskguard_link import baca_status
        rg = baca_status(require_present=False)
        riskguard = {
            "ada": rg.ada,
            "blocked": rg.blocked,
            "boleh_kirim_order": rg.boleh_kirim_order,
            "state": rg.state,
            "equity": rg.equity,
            "peak_equity": rg.peak_equity,
            "detail": rg.detail,
            "timestamp": rg.timestamp,
            "catatan": rg.catatan,
            "summary": rg.ringkas(),
        }
        if rg.blocked:
            reasons.append(f"RiskGuard DIBLOKIR: {rg.detail or rg.state or 'detail kosong'}")
    except Exception as exc:  # noqa: BLE001
        riskguard = {
            "ada": False,
            "blocked": False,
            "boleh_kirim_order": True,
            "state": "error",
            "detail": str(exc),
            "summary": f"RiskGuard error: {exc}",
        }
        reasons.append(f"Gagal membaca RiskGuard: {exc}")

    # Deret prioritas status — KRITIS menang atas PERHATIAN menang atas OK.
    if crash_loop:
        status = "KRITIS"
        if not reasons:
            reasons.append("Deteksi crash-loop runner")
    elif riskguard.get("blocked"):
        status = "KRITIS"
    elif account_never_synced:
        status = "KRITIS"
    elif active < total:
        status = "PERHATIAN"
        if not any("runner" in r.lower() for r in reasons):
            reasons.append(f"Runner aktif {active}/{total}")
    elif frozen_rids:
        status = "PERHATIAN"
    elif account_stale:
        status = "PERHATIAN"
    else:
        status = "OK"

    if not reasons:
        reasons.append("Semua runner hidup, akun segar, RiskGuard normal")

    return {
        "timestamp": now.isoformat(),
        "overall_status": status,
        "overall_reasons": reasons,
        "runners": runners,
        "active_count": active,
        "total_count": total,
        "crash_loop_runners": crash_loop,
        "frozen_runners": frozen_rids,
        "account": account,
        "account_synced_at": account.get("synced_at"),
        "riskguard": riskguard,
    }


# ── Verdict AI + fallback deterministik ──────────────────────────────────────


def _deterministic_verdict(snapshot: dict) -> str:
    """Kalimat Indonesia tanpa AI — dipakai bila panggilan AI gagal/timeout.

    Pemantau kesehatan tidak boleh berhenti menulis laporan hanya karena AI
    tidak bisa dihubungi. Verdict ini menyebut status + alasan dari snapshot
    (angka yang diberikan), tidak pernah mengarang.
    """
    status = snapshot.get("overall_status", "UNKNOWN")
    active, total = snapshot.get("active_count", 0), snapshot.get("total_count", 0)
    reasons = snapshot.get("overall_reasons", [])
    account = snapshot.get("account", {})
    equity = account.get("equity")
    riskguard = snapshot.get("riskguard", {})

    akun = f"ekuitas {equity:,.2f}" if isinstance(equity, (int, float)) else "ekuitas tidak tersedia"

    if status == "KRITIS":
        inti = "SISTEM MEMBUTUHKAN TINDAKAN" if any("RiskGuard" in r or "crash" in r.lower() for r in reasons) else "ada masalah serius"
        return (
            f"Status kesehatan: {inti}. Runner aktif {active}/{total}; "
            f"{'; '.join(reasons)}. {akun}. Mohon periksa dashboard dan log segera."
        )
    if status == "PERHATIAN":
        return (
            f"Status kesehatan: perlu perhatian. Runner aktif {active}/{total}; "
            f"{'; '.join(reasons)}. {akun}. Ada komponen yang tidak dalam kondisi normal."
        )
    return (
        f"Status kesehatan: SEMUA BERJALAN NORMAL. Runner aktif {active}/{total}, "
        f"{'; '.join(reasons)}. {akun}. ({riskguard.get('summary', 'RiskGuard normal')})"
    )


_SYSTEM_PROMPT = (
    "Anda adalah petugas pemantau kesehatan sistem trading otomatis. Anda menerima "
    "ringkasan status teknis (runner, akun, RiskGuard). Balas dengan 2-3 kalimat "
    "singkat dalam Bahasa Indonesia yang menyebutkan: (1) status keseluruhan "
    "(KRITIS/PERHATIAN/OK), (2) hal yang perlu diperhatikan jika ada, (3) konfirmasi "
    " bila semuanya berjalan normal. JANGAN mengarang angka yang tidak diberikan "
    "dalam ringkasan. Netral, faktual, langsung ke poin."
)


def generate_verdict(snapshot: dict) -> tuple[str, str]:
    """Hasilkan verdict pendek: coba AI, fallback deterministik bila gagal.

    Mengembalikan (teks_verdict, sumber) — sumber dicatat di laporan supaya
    jujur: ini benar dari AI, atau fallback lokal? (pola `source_name` di
    `ai_advisor.py`).
    """
    status = snapshot.get("overall_status", "UNKNOWN")
    active, total = snapshot.get("active_count", 0), snapshot.get("total_count", 0)
    reasons = snapshot.get("overall_reasons", [])
    account = snapshot.get("account", {})
    riskguard = snapshot.get("riskguard", {})

    summary_lines = [
        f"Waktu: {snapshot.get('timestamp', '-')}",
        f"Status deterministik: {status}",
        f"Runner: {active}/{total} aktif",
        f"Alasan: {('; '.join(reasons)) if reasons else '-'}",
        f"Akun: synced_at={account.get('synced_at', '-')}, equity={account.get('equity')}, "
        f"balance={account.get('balance')}, floating_profit={account.get('floating_profit')}, "
        f"open_positions={account.get('open_positions_count')}",
        f"RiskGuard: {riskguard.get('summary', '-')}, blocked={riskguard.get('blocked')}",
    ]
    prompt = "Ringkasan status sistem saat ini:\n" + "\n".join(summary_lines)

    try:
        from bot.ai_advisor import _call_ai_api_for_commentary
        ok, text, source = _call_ai_api_for_commentary(prompt, _SYSTEM_PROMPT)
        if ok and text:
            return text, source
        logger.debug("AI verdict gagal (%s) — pakai fallback deterministik", source)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Pengecualian saat AI verdict: %s", exc)

    return _deterministic_verdict(snapshot), "deterministik (AI offline)"


# ── Tulis laporan ─────────────────────────────────────────────────────────────


def write_health_report(
    snapshot: dict,
    verdict_text: str,
    verdict_source: str,
    json_path: Path | str | None = None,
    md_path: Path | str | None = None,
    history_path: Path | str | None = None,
) -> None:
    """Tulis tiga artefak laporan kesehatan.

    - `health_report.json`  : overwrite, mesin-baca (dipakai endpoint dashboard).
    - `health_report.md`    : overwrite, manusia-baca (tabel + ringkasan + verdict).
    - `health_history.log`  : append 1 baris (riwayat, bisa di-grep/tail langsung).

    Path dioverride-able supaya tes bisa menulis ke direktori sementara.
    """
    jp = Path(json_path) if json_path else HEALTH_JSON_PATH
    mp = Path(md_path) if md_path else HEALTH_MD_PATH
    hp = Path(history_path) if history_path else HEALTH_HISTORY_PATH

    for p in (jp, mp, hp):
        p.parent.mkdir(parents=True, exist_ok=True)

    report = {
        "built_at": _now_iso(),
        "snapshot": snapshot,
        "verdict_text": verdict_text,
        "verdict_source": verdict_source,
    }
    jp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    md = _render_markdown(snapshot, verdict_text, verdict_source)
    mp.write_text(md, encoding="utf-8")

    status = snapshot.get("overall_status", "UNKNOWN")
    active, total = snapshot.get("active_count", 0), snapshot.get("total_count", 0)
    equity = snapshot.get("account", {}).get("equity")
    equity_s = f"{equity:,.2f}" if isinstance(equity, (int, float)) else "-"
    # Jaga verdict satu baris (ada tanda kutip di dalamnya → escape).
    verdict_one = verdict_text.replace("\n", " ").replace('"', "'")
    line = (
        f"{_now_iso()} INFO status={status} aktif={active}/{total} "
        f"equity={equity_s} verdict=\"{verdict_one}\""
    )
    with hp.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")

    logger.info("Siklus kesehatan selesai: status=%s, aktif=%d/%d", status, active, total)


def _render_markdown(snapshot: dict, verdict_text: str, verdict_source: str) -> str:
    """Versi manusia-baca dari sidik kesehatan — tabel runner, akun, RiskGuard, verdict."""
    status = snapshot.get("overall_status", "UNKNOWN")
    active, total = snapshot.get("active_count", 0), snapshot.get("total_count", 0)
    ts = snapshot.get("timestamp", "-")
    account = snapshot.get("account", {})
    riskguard = snapshot.get("riskguard", {})

    lines: list[str] = []
    lines.append("# Laporan Kesehatan Sistem")
    lines.append("")
    lines.append(f"- **Waktu laporan:** {ts}")
    lines.append(f"- **Status keseluruhan:** {status}")
    lines.append(f"- **Runner aktif:** {active}/{total}")
    lines.append(f"- **Alasan:** {'; '.join(snapshot.get('overall_reasons', []))}")
    lines.append("")
    lines.append("## Verdict")
    lines.append("")
    lines.append(f"*{verdict_text}*")
    lines.append("")
    lines.append(f"<small>sumber: {verdict_source}</small>")
    lines.append("")
    lines.append("## Runner")
    lines.append("")
    lines.append("| Runner | Mode | PID | Status | Heartbeat | Restart/5mnt | Keputusan terakhir |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in snapshot.get("runners", []):
        hb = r.get("heartbeat", "-")
        if r.get("crash_loop_suspected"):
            state = "**CRASH-LOOP**"
        elif r.get("frozen"):
            state = "BEKU"
        elif r.get("running"):
            state = "BERJALAN"
        else:
            state = "MATI"
        last = r.get("last_decision_line") or "-"
        if last and last != "-":
            last = last
        lines.append(
            f"| {r.get('runner_id')} | {r.get('mode')} | {r.get('pid') or '-'} | {state} | "
            f"{hb} | {r.get('recent_restarts', 0)} | {last[:80]} |"
        )
    lines.append("")
    lines.append("## Akun MT5")
    lines.append("")
    lines.append(f"- synced_at: {account.get('synced_at', '-')}")
    lines.append(f"- equity: {account.get('equity')} ({account.get('currency', 'USD')})")
    lines.append(f"- balance: {account.get('balance')}")
    lines.append(f"- floating_profit: {account.get('floating_profit')}")
    lines.append(f"- posisi terbuka: {account.get('open_positions_count')}")
    lines.append("")
    lines.append("## RiskGuard")
    lines.append("")
    lines.append(f"- {riskguard.get('summary', '-')}")
    if riskguard.get("blocked"):
        lines.append(f"- detail: {riskguard.get('detail', '-')}")
    lines.append("")
    lines.append("*Riwayat lengkap: `reports/health_history.log`*")
    return "\n".join(lines)


# ── Plan AI News (Bagian D: terbaca dashboard + GUI) ──────────────────────────


def read_news_sync_for_plan() -> dict:
    """Baca status sinkronisasi berita + daftar event mendatang (murni).

    Sumber: `logs/news_sync_status.json` yang ditulis AutoNewsUpdater. Kalau
    file belum ada/korup → dict kosong tanpa exception (bukan galat).
    """
    try:
        from bot.news.auto_updater import read_sync_status
        return read_sync_status()
    except Exception:  # noqa: BLE001
        return {}


def _format_events_for_prompt(events: list) -> str:
    if not events:
        return "- (tidak ada event signifikan dalam jendela)"
    lines = []
    for e in events[:12]:
        if isinstance(e, dict):
            name = (e.get("name") or e.get("event") or e.get("title")
                    or e.get("event_name") or e.get("currency") or "-")
            t = (e.get("time") or e.get("datetime") or e.get("timestamp")
                 or e.get("released_at") or e.get("countdown") or "-")
            imp = e.get("impact") or e.get("priority") or ""
            lines.append(f"- {t} | {name} | {imp}")
        else:
            lines.append(f"- {e}")
    return "\n".join(lines)


def generate_news_plan(sync_status: dict | None = None) -> dict:
    """Hasilkan "Rencana Berita AI" naratif (Indonesia, 3–5 baris) dari event
    mendatang + status sync. Dipakai panel dashboard + GUI Control Center.

    Mengembalikan dict `{plan, benar, sumber, dibuat_at}`:
      - `benar`: "ai" bila AI mensintesis rencana, "deterministik" bila AI
        offline (ambil daftar event apa adanya — jujur, bukan karangan).
      - `sumber`: nama endpoint/pemanggil.
    Hasil TIDAK pernah dipakai sebagai sinyal keputusan — hanya informasi
    operasional untuk manusia (aturan #5 look-ahead).
    """
    sync = sync_status if sync_status is not None else read_news_sync_for_plan()
    events = (sync.get("upcoming_events", []) if isinstance(sync, dict) and sync.get("upcoming_events") else [])
    cal = sync.get("calendar", {}) if isinstance(sync, dict) else {}
    feed = sync.get("agent_feed", {}) if isinstance(sync, dict) else {}

    made_at = _now_iso()
    event_txt = _format_events_for_prompt(events)

    prompt = (
        "Buat RENCANA BERITA ringkas (Indonesia, 3-5 baris) untuk trader emas XAUUSD:\n"
        "- event terpenting pertama + waktu/valuta\n"
        "- potensi arah dampak (naik/turun/volatilitas) + alasan singkat\n"
        "- saran sikap trading untuk mode default (weighted/gate)\n"
        "- beri catatan bila tidak ada event signifikan.\n"
        "\nStatus sync: calendar={} agent_feed={}\n"
        "Event mendatang (48 jam):\n{}"
    ).format(
        "ok" if isinstance(cal, dict) and cal.get("success") else "gagal",
        "ok" if isinstance(feed, dict) and feed.get("success") else "gagal",
        event_txt,
    )

    try:
        from bot.ai_advisor import _call_ai_api_for_commentary
        ok, text, source = _call_ai_api_for_commentary(prompt, _SYSTEM_PROMPT, timeout_sec=6)
        if ok and text:
            return {
                "plan": text.strip(),
                "benar": "ai",
                "sumber": source,
                "dibuat_at": made_at,
                "events": events[:12],
            }
    except Exception as exc:  # noqa: BLE001
        logger.debug("AI news plan gagal: %s", exc)
        pass

    # Fallback deterministik — beri daftar event tanpa mengarang narasi.
    if events:
        first = events[0] if isinstance(events[0], dict) else {}
        head = (first.get("name") or first.get("event") or first.get("event_name")
                or "event")
        plan = (
            "Rencana berita (AI offline — daftar event apa adanya, tanpa narasi):\n"
            f"Event berikutnya: {head}. Periksa kalender untuk detail dampak "
            "dan saran; berita tetap menjadi filter, bukan pemicu."
        )
    else:
        plan = "Rencana berita: tidak ada event signifikan terdeteksi dalam 48 jam ke depan."
    return {
        "plan": plan,
        "benar": "deterministik (AI offline)",
        "sumber": "local",
        "dibuat_at": made_at,
        "events": events[:12],
    }


def write_news_plan_artifacts(
    plan: dict,
    json_path: Path | str | None = None,
    md_path: Path | str | None = None,
) -> None:
    """Tulis plan ke `reports/ai_news_plan.json` + `.md` (overwrite; mesin-baca
    dan manusia-baca). Path dioverride-able untuk tes (ke direktori sementara)."""
    jp = Path(json_path) if json_path else ROOT / "reports" / "ai_news_plan.json"
    mp = Path(md_path) if md_path else ROOT / "reports" / "ai_news_plan.md"
    try:
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        logger.warning("gagal tulis ai_news_plan.json: %s", exc)
    try:
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(f"# Rencana Berita AI\n\n{_plan_md(plan)}\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("gagal tulis ai_news_plan.md: %s", exc)


def _plan_md(plan: dict) -> str:
    lines = [
        f"- **Sumber**: {plan.get('benar', '-')} ({plan.get('sumber', '-')})",
        f"- **Dibuat**: {plan.get('dibuat_at', '-')}",
        "",
        plan.get("plan", ""),
    ]
    events = plan.get("events", [])
    if events:
        lines.append("")
        lines.append("**Event mendatang:**")
        for e in events:
            if isinstance(e, dict):
                lines.append(f"- {e.get('name') or e.get('event')} | {e.get('time') or e.get('datetime') or '-'}")
            else:
                lines.append(f"- {e}")
    return "\n".join(lines)


# ── Orkestrasi siklus ─────────────────────────────────────────────────────────


def _embed_ai_plan_into_sync(plan: dict) -> None:
    """Tulis field `ai_plan` ke `logs/news_sync_status.json` di tempat.

    Dipakai agar panel "Rencana Berita AI" (dashboard + GUI) membaca SATU sumber
    (news_sync_status.json). Bila file belum ada/korup — lewati diam-diam.
    """
    path = ROOT / "logs" / "news_sync_status.json"
    try:
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
        data["ai_plan"] = plan
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.debug("gagal tulis ai_plan ke news_sync_status: %s", exc)


def run_health_cycle(now: datetime | None = None) -> dict:
    """Satu siklus penuh: bangun sidik → verdict → tulis laporan → log.

    Mengembalikan snapshot (dipakai pengujian). Tidak melempar exception ke
    pemanggil meski AI gagal — fallback deterministik menangani itu.

    Sekaligus menghasilkan "Rencana Berita AI" (aktor: generate_news_plan) dan
    menuliskannya ke `reports/ai_news_plan.{json,md}` + `ai_plan` di news_sync.
    """
    _setup_logging()
    snapshot = build_health_snapshot(now=now)
    verdict, source = generate_verdict(snapshot)
    write_health_report(snapshot, verdict, source)
    try:
        plan = generate_news_plan()
        write_news_plan_artifacts(plan)
        _embed_ai_plan_into_sync(plan)
    except Exception as exc:  # noqa: BLE001
        logger.warning("plan berita AI gagal ditulis: %s", exc)
    return snapshot


# ── Thread berkala ────────────────────────────────────────────────────────────

_lock = threading.Lock()
_thread: threading.Thread | None = None


def start_health_monitor_thread(interval_secs: float = _DEFAULT_INTERVAL_SECS) -> threading.Thread:
    """Mulai thread daemon tunggal yang menjalankan siklus tiap interval.

    Singleton (guard modul-level) — dashboard yang start dua kali tidak akan
    menduplikasi thread. Body siklus dibungkus try/except: pemantau kesehatan
    yang mati tanpa jejak adalah kemunduran besar, jadi exception tak terduga
    harus tercatat lalu siklus berikutnya tetap berjalan.
    """
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return _thread

        def _loop():
            while not _stop.is_set():
                try:
                    run_health_cycle()
                except Exception:  # noqa: BLE001
                    logger.exception("Siklus kesehatan gagal — dilanjutkan ke interval berikutnya")
                _stop.wait(interval_secs)

        _stop = threading.Event()
        _thread = threading.Thread(
            target=_loop,
            name="health-monitor",
            daemon=True,
        )
        _thread.start()
        return _thread