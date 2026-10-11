"""Watchdog — reconnect otomatis dan heartbeat untuk bot live.

Tanggung jawab:
  1. Memantau proses bot.live_runner: bila crash atau exit dengan kode error,
     restart setelah jeda backoff.
  2. Heartbeat: catat waktu tick terakhir ke file; alert bila bot terlalu lama
     tidak memproses bar (indikasi frozen atau koneksi hilang).
  3. Rekonsiliasi posisi pasca-restart: live_runner.py sudah mengurus ini sendiri
     lewat _reconcile_open_position() saat startup — watchdog hanya memastikan
     live_runner berhasil restart.

Batasan eksplisit:
  - Watchdog TIDAK pernah mengirim order. Hanya mengawasi proses.
  - Restart dilakukan dengan re-exec live_runner.py sebagai proses baru — bukan
    memanggil fungsinya langsung — supaya state lama tidak bocor ke sesi baru.
  - Watchdog sendiri tidak bisa merestart dirinya sendiri; ia dijalankan oleh
    sistem operasi (task scheduler, systemd, atau setara) dan harus ringan.

Jalankan:
    .venv\\Scripts\\python.exe bot\\watchdog.py [--runner bot/live_runner.py]
"""

from __future__ import annotations

import argparse
import logging
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logger = logging.getLogger("bot.watchdog")


# Default timeout jika tidak disetel per-timeframe (misal M15: bar 900s -> timeout 2250s).
# Rumus aman: max(300, bar_secs * 2.5)
HEARTBEAT_TIMEOUT_SECS = 60 * 5
# Jeda awal sebelum restart pertama.
RESTART_DELAY_BASE_SECS = 30
# Maksimum jeda restart (exponential backoff). Setelah 3 restart cepat berturutan,
# jeda naik supaya bot tidak spam ke broker saat ada masalah persisten.
RESTART_DELAY_MAX_SECS = 60 * 10  # 10 menit
# Berapa restart cepat berturutan sebelum masuk slow-restart.
FAST_RESTART_THRESHOLD = 3
# Berapa lama bot harus berjalan agar dianggap "berhasil" dan counter direset.
STABLE_RUN_SECS = 60 * 3
# Batas hard total restart tanpa pernah stabil — proteksi loop tak terbatas.
# Setelah N restart berturutan tanpa STABLE_RUN_SECS, watchdog berhenti sendiri.
# Tanpa batas ini: crash-loop bisa berjalan selamanya, menghabiskan CPU/RAM.
MAX_CONSECUTIVE_CRASHES = 20


HEARTBEAT_PATH = Path("logs") / "bot_heartbeat.txt"


def _setup_logging(log_file: Path | str | None = None) -> None:
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    target_log = Path(log_file) if log_file else log_dir / "watchdog.log"
    target_log.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(target_log, encoding="utf-8"),
        ],
        force=True,
    )


def write_heartbeat(path: Path | str | None = None) -> None:
    """Ditulis oleh live_runner.py setiap bar — watchdog membacanya untuk cek beku."""
    hb_path = Path(path) if path else HEARTBEAT_PATH
    hb_path.parent.mkdir(parents=True, exist_ok=True)
    hb_path.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")


def read_heartbeat(path: Path | str | None = None) -> datetime | None:
    """Baca timestamp heartbeat terakhir. Mengembalikan None bila file belum ada."""
    hb_path = Path(path) if path else HEARTBEAT_PATH
    if not hb_path.exists():
        return None
    try:
        txt = hb_path.read_text(encoding="utf-8").strip()
        return datetime.fromisoformat(txt)
    except (ValueError, OSError):
        return None


def _is_frozen(path: Path | str | None = None, timeout_secs: float = HEARTBEAT_TIMEOUT_SECS) -> bool:
    """True bila heartbeat terakhir sudah lebih lama dari timeout_secs."""
    last = read_heartbeat(path)
    if last is None:
        return False  # belum pernah tulis heartbeat — biarkan runner mulai
    elapsed = (datetime.now(timezone.utc) - last).total_seconds()
    return elapsed > timeout_secs


def _backoff(n_restarts: int) -> float:
    """Hitung jeda restart dengan exponential backoff."""
    if n_restarts < FAST_RESTART_THRESHOLD:
        return RESTART_DELAY_BASE_SECS
    exponent = n_restarts - FAST_RESTART_THRESHOLD
    delay = RESTART_DELAY_BASE_SECS * (2 ** exponent)
    return min(delay, RESTART_DELAY_MAX_SECS)


def run_watchdog(
    runner_path: str,
    extra_args: list[str],
    heartbeat_path: Path | str | None = None,
    heartbeat_timeout: float = HEARTBEAT_TIMEOUT_SECS,
) -> int:
    """Loop utama watchdog: jalankan runner, restart bila crash."""
    # Mode distribusi penuh: HANZTRADE_Runner.exe ada di folder yang sama dengan watchdog
    if getattr(sys, "frozen", False):
        runner_exe = Path(sys.executable).parent / "HANZTRADE_Runner.exe"
        if runner_exe.exists():
            cmd = [str(runner_exe)] + extra_args
        else:
            # Fallback: runner_path diteruskan dari --runner arg
            cmd = [sys.executable, runner_path] + extra_args
    else:
        cmd = [sys.executable, runner_path] + extra_args

    hb_path = Path(heartbeat_path) if heartbeat_path else HEARTBEAT_PATH

    n_restarts = 0          # restart berturutan tanpa stabil (reset saat stabil)
    total_crashes = 0       # total crash sejak watchdog dimulai (tidak pernah reset)
    _stop = False

    def _on_signal(signum, frame):
        nonlocal _stop
        logger.info("Watchdog menerima sinyal berhenti — tidak akan restart lagi")
        _stop = True

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    logger.info(
        "Watchdog dimulai — memantau: %s (heartbeat: %s, timeout: %.0fs)",
        " ".join(cmd),
        hb_path,
        heartbeat_timeout,
    )

    while not _stop:
        t_start = time.monotonic()
        logger.info("Memulai live_runner (restart ke-%d)…", n_restarts)

        # Hapus heartbeat peninggalan proses/sesi sebelumnya SEBELUM spawn baru.
        # Tanpa ini, _is_frozen() membaca file lama (bisa berjam-jam) tepat 0 detik
        # setelah proses baru dimulai -> "beku" palsu -> proc dibunuh instan -> crash-loop
        # permanen (restart ke-N naik terus, live_runner tidak pernah sempat menulis
        # heartbeat sendiri). read_heartbeat() mengembalikan None utk file yg tak ada,
        # dan _is_frozen() sudah menangani None sebagai "belum pernah tulis — biarkan
        # runner mulai" (baris 96) — jadi menghapus file di sini otomatis memberi
        # proses baru masa tenggang penuh sampai heartbeat_timeout.
        try:
            hb_path.unlink(missing_ok=True)
        except OSError:
            pass

        try:
            # CREATE_NO_WINDOW: cegah Windows membuka console baru untuk live_runner.
            # live_runner sudah menulis log ke logs/live_{runner_id}.log via FileHandler
            # sendiri — StreamHandler ke console tidak dibutuhkan di sini.
            _cflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            proc = subprocess.Popen(
                cmd,
                creationflags=_cflags,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            logger.error("Gagal memulai proses: %s", exc)
            delay = _backoff(n_restarts)
            logger.info("Retry dalam %.0f detik…", delay)
            time.sleep(delay)
            n_restarts += 1
            continue

        # Tunggu proses selesai, sambil memantau heartbeat dan sinyal berhenti.
        while proc.poll() is None and not _stop:
            if _is_frozen(hb_path, timeout_secs=heartbeat_timeout):
                logger.error(
                    "Heartbeat (%s) terlewat > %.0f detik — bot kemungkinan beku. Mematikan proses…",
                    hb_path,
                    heartbeat_timeout,
                )
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
            time.sleep(10)

        exit_code = proc.poll()
        elapsed = time.monotonic() - t_start

        if _stop:
            if proc.poll() is None:
                logger.info("Watchdog berhenti — mengirim SIGTERM ke live_runner…")
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
            logger.info("Watchdog selesai bersih")
            return 0

        if exit_code == 0:
            logger.info("live_runner selesai bersih (exit 0) — tidak restart")
            return 0

        logger.warning("live_runner berhenti dengan exit code %s setelah %.0f detik", exit_code, elapsed)

        if elapsed >= STABLE_RUN_SECS:
            logger.info("Dianggap stabil (berjalan %.0f detik) — reset counter restart", elapsed)
            n_restarts = 0
        else:
            n_restarts += 1
            total_crashes += 1

        # Proteksi loop tak terbatas: bila terlalu banyak crash berturutan tanpa
        # pernah stabil, watchdog berhenti sendiri daripada terus menghabiskan
        # CPU/RAM. Operator harus memeriksa log sebelum menjalankan ulang.
        if n_restarts >= MAX_CONSECUTIVE_CRASHES:
            logger.error(
                "BERHENTI: %d crash berturutan tanpa stabil (%.0fs). "
                "Watchdog tidak akan restart lagi. Periksa logs/live_*.log.",
                n_restarts, STABLE_RUN_SECS,
            )
            return 2  # exit code ≠ 0 ≠ 1 agar bisa dibedakan dari crash normal

        delay = _backoff(n_restarts)
        logger.info("Restart dalam %.0f detik (restart ke-%d, total crash: %d)…", delay, n_restarts, total_crashes)
        time.sleep(delay)

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Watchdog bot trading live")
    parser.add_argument(
        "--runner", default="bot/live_runner.py",
        help="Path ke live_runner.py (relatif ke rootdir)"
    )
    parser.add_argument(
        "--allow-real", action="store_true",
        help="Teruskan --allow-real ke live_runner (hanya bila akun REAL memang diinginkan)"
    )
    parser.add_argument(
        "--heartbeat-path", default=None,
        help="Path file heartbeat khusus runner ini"
    )
    parser.add_argument(
        "--heartbeat-timeout", type=float, default=None,
        help="Timeout heartbeat dalam detik (default: max(300, bar_secs*2.5))"
    )
    parser.add_argument(
        "--log-file", default=None,
        help="File log watchdog khusus runner ini"
    )
    args, extra = parser.parse_known_args()

    _setup_logging(args.log_file)

    runner_path = str(Path(args.runner).resolve())
    extra_args = [arg for arg in extra if arg != "--"]
    if args.allow_real and "--allow-real" not in extra_args:
        extra_args = ["--allow-real"] + extra_args

    # Teruskan heartbeat-path ke runner jika diberikan dan belum ada di extra
    hb_path = args.heartbeat_path
    if hb_path and "--heartbeat-path" not in extra_args:
        extra_args = ["--heartbeat-path", hb_path] + extra_args

    timeout = args.heartbeat_timeout or HEARTBEAT_TIMEOUT_SECS

    return run_watchdog(
        runner_path=runner_path,
        extra_args=extra_args,
        heartbeat_path=hb_path,
        heartbeat_timeout=timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
