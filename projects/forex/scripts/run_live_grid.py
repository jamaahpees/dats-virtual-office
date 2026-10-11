"""Pengelola & Launcher Multi-Runner Live Demo Bot Trading MT5.

Mengelola 3 runner — satu per gaya dagang (scalping, day_trading, swing) —
dengan watchdog independen, heartbeat terisolasi, dan magic number unik agar
tidak saling bertabrakan.

Sebelumnya grid ini 12 runner (3 gaya x 4 mode sintesis). Dipersempit karena
menjalankan 4 mode sekaligus per gaya berarti 4 posisi bertumpuk di satu akun
dengan sinyal yang berkorelasi tinggi — risiko efektif jadi kelipatan dari yang
dihitung `bot/risk.py`, dan tidak ada mode yang lolos verifikasi sehingga tidak
ada alasan menjalankan keempatnya. Mode per gaya diambil dari `preset.mode`
di `bot/config.py` (deklarasi awal, bukan pilihan pasca-backtest).

Perintah:
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --status            # Cek status seluruh runner
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --list              # Tampilkan daftar 3 konfigurasi
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --start day_trading_weighted  # Jalankan 1 runner
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --start-all         # Jalankan semua 3 runner di background
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --stop day_trading_weighted   # Hentikan 1 runner
    .venv\\Scripts\\python.exe scripts\\run_live_grid.py --stop-all          # Hentikan semua runner
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Windows mengkodekan stdout konsol/pipe default ke cp1252, yang tidak memiliki
# karakter non-ASCII populer (⚠, →, dll.) — mencetaknya melempar
# UnicodeEncodeError di tengah pekerjaan panjang (mis. --stop-all). Paksa stdout
# UTF-8 dengan fallback replace: teks output tetap terbaca walau konsol tak bisa
# menampilkannya. Aman saat frozen exe GUI (sys.stdout None) berkat guard.
for _stream in (sys.stdout, sys.stderr):
    try:
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from bot.config import (
    DEFAULT_STYLE,
    STYLE_PRESETS,
    SYMBOL,
    TIMEFRAME_SECS,
    generate_magic,
)
from bot.symbol_registry import registry_for
from bot.synthesis import MODES
from bot.watchdog import read_heartbeat, _is_frozen


def _registry_dir() -> Path:
    """Direktori tempat registry PID disimpan — TIDAK boleh tempdir PyInstaller.

    Saat berjalan sebagai exe onefile, ``__file__`` berada di dalam ``_MEIxxxx``
    yang DIHAPUS begitu exe keluar. Registry yang ditulis ke sana ikut lenyap,
    sehingga runner yang sudah dijalankan menjadi yatim: ``--stop-all`` membaca
    registry kosong dan melaporkan sukses tanpa menghentikan satu proses pun,
    lalu peluncuran berikutnya menganggap belum ada yang berjalan dan menambah
    salinan baru. Itulah yang terjadi 2026-09-09: 3 runner_id menghasilkan 7
    watchdog dan 14 proses runner.

    Ini pola v0.19 lagi — ketiadaan data (registry hilang) menyamar jadi nilai
    sah ("tidak ada runner berjalan"). Karena itu direktorinya harus direktori
    exe yang persisten, bukan ROOT hasil ``__file__``.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "logs"
    return ROOT / "logs"


PID_REGISTRY_PATH = _registry_dir() / "live_grid_pids.json"
MODE_OVERRIDES_PATH = _registry_dir() / "runner_mode_overrides.json"

# Lock per-runner: mencegah race condition double-spawn saat start dipanggil
# dari dua thread secara bersamaan (misal klik Start cepat dua kali di GUI).
# Dict ini hidup selama proses Control/skrip berjalan.
_START_LOCKS: dict[str, threading.Lock] = {}
_START_LOCKS_GUARD = threading.Lock()


def load_mode_overrides() -> dict[str, str]:
    """Muat override mode sintesis per-runner/style dari disk."""
    if not MODE_OVERRIDES_PATH.exists():
        return {}
    try:
        data = json.loads(MODE_OVERRIDES_PATH.read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if v in MODES}
    except Exception:
        return {}


def save_mode_override(style_or_runner: str, new_mode: str, force: bool = False) -> tuple[bool, str]:
    """Simpan pergantian mode dengan validasi ModeGuard.

    Mengembalikan (sukses, pesan).
    """
    if new_mode not in MODES:
        return False, f"Mode '{new_mode}' tidak sah. Pilihan: {list(MODES)}"

    style = style_or_runner
    if style_or_runner == "scalping_pola":
        magic = generate_magic(style="scalping_pola", mode=new_mode)
        runner_id = "scalping_pola" if new_mode == "gate" else f"scalping_pola_{new_mode}"
        check_style = "scalping"
    elif style_or_runner in STYLE_PRESETS:
        if style_or_runner == "hanzo" and new_mode != "hierarchy":
            return False, (
                "Runner 'hanzo' terkunci pada mode 'hierarchy' (master AI) — "
                "semua keputusan oleh Hanzo; mode lain tidak bermakna untuk runner ini."
            )
        magic = generate_magic(style=style_or_runner, mode=new_mode)
        # Identitas runner tunggal "hanzo" tetap "hanzo" apa pun override (mode sudah
        # dipaksa hierarchy di atas); grid lama memakai "<style>_<mode>".
        runner_id = "hanzo" if style_or_runner == "hanzo" \
            else f"{style_or_runner}_{new_mode}".lower()
        check_style = style_or_runner
    else:
        found = False
        for s in STYLE_PRESETS:
            if style_or_runner.startswith(s):
                style = s
                check_style = s
                magic = generate_magic(style=s, mode=new_mode)
                runner_id = f"{s}_{new_mode}".lower()
                found = True
                break
        if not found:
            return False, f"Runner/Style '{style_or_runner}' tidak dikenali."

    if not force:
        try:
            from bot.mode_guard import check_mode_switch_safety
            is_safe, msg, open_pos = check_mode_switch_safety(
                runner_id=runner_id,
                new_style=check_style,
                new_mode=new_mode,
                magic=magic,
                symbol=SYMBOL,
                check_mt5=True,
            )
            if not is_safe:
                return False, msg
        except Exception:
            pass

    overrides = load_mode_overrides()
    overrides[style_or_runner] = new_mode
    MODE_OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODE_OVERRIDES_PATH.write_text(json.dumps(overrides, indent=2), encoding="utf-8")
    return True, f"Mode untuk '{style_or_runner}' berhasil diubah ke '{new_mode}' (Magic {magic})."


def reset_mode_overrides() -> None:
    """Reset seluruh mode override ke bawaan STYLE_PRESETS."""
    if MODE_OVERRIDES_PATH.exists():
        try:
            MODE_OVERRIDES_PATH.unlink()
        except Exception:
            pass


SYMBOL_BTC = "BTCUSDm"


def _runner_config(runner_id: str, style_name: str, mode: str, symbol: str,
                   signal_tf: str, htf_tf: str, bar_secs: int,
                   enabled: bool) -> dict:
    """Bangun satu konfigurasi runner.

    `runner_id` diberikan EKSPLISIT oleh pemanggil — identitas runner tidak boleh
    berubah: gold memakai id lama persis (`scalping_pola`, bukan `scalping_pola_gate`),
    BTC ber-prefix ``btc_``. Magic dihitung per simbol (blok 2027xxxx untuk BTC)
    supaya posisi lama tidak tercampur lintas pasangan.
    """
    magic = generate_magic(style=style_name, mode=mode, symbol=symbol)
    hb_timeout = max(300.0, bar_secs * 2.5)
    return {
        "runner_id": runner_id,
        "style": style_name,
        "mode": mode,
        "symbol": symbol,
        "signal_tf": signal_tf,
        "htf_tf": htf_tf,
        "magic": magic,
        "bar_secs": bar_secs,
        "heartbeat_timeout": hb_timeout,
        "heartbeat_file": f"heartbeat_{runner_id}.txt",
        "journal_file": f"journal_{runner_id}.db",
        "log_file": f"live_{runner_id}.log",
        "watchdog_log": f"watchdog_{runner_id}.log",
        "enabled": enabled,
    }


def get_all_runner_configs() -> list[dict]:
    """Kembalikan definisi konfigurasi runner — grid lama + runner hanzo (10 total).

    Dua kelompok dipertahankan:
      * **Grid lama** (kompatibilitas per-id): 3 style preset (scalping/day_trading/
        swing) di XAUUSDm (enabled=True) + BTCUSDm cermin (enabled=False), plus
        scalping_pola di kedua simbol. Posisi & registry lama memakai magic ini dan
        tidak boleh berubah.
      * **Runner tunggal "hanzo"** (2026-09-17, keputusan pemilik): master AI.
        `runner_id="hanzo"`, XAUUSDm, mode `hierarchy`, magic via `generate_magic`
        (style 500 + mode 4 = 20260504) — blok disjoint dari grid lama.

    Mode sintesis diambil dari preset default di bot/config.py, dapat dioverride
    dinamis via GUI Desktop (load_mode_overrides()) dengan proteksi ModeGuard.

    `--list`/`show_status` memakai fungsi ini; `--start-all` dan GUI "MULAI SEMUA"
    memakai `get_active_runner_configs()` (HANYA runner hanzo).
    """
    overrides = load_mode_overrides()
    configs = []

    def pola_id(prefix: str) -> str:
        if prefix:
            return f"btc_scalping_pola" if pola_mode == "gate" \
                else f"btc_scalping_pola_{pola_mode}"
        return "scalping_pola" if pola_mode == "gate" \
            else f"scalping_pola_{pola_mode}"

    # 4 style preset → gold (aktif) + BTC (nonaktif, cermin).
    # Style "hanzo" sengaja menulis runner_id persis "hanzo" (bukan "hanzo_hierarchy")
    # supaya `get_active_runner_configs()` dan watchdog memakai identitas tunggal.
    for style_name, preset in STYLE_PRESETS.items():
        mode = overrides.get(style_name, preset.mode)
        bar_secs = TIMEFRAME_SECS.get(preset.signal_tf, 900)
        if style_name == "hanzo":
            gold_id = "hanzo"
            btc_id = "btc_hanzo"
        else:
            gold_id = f"{style_name}_{mode}".lower()
            btc_id = f"btc_{style_name}_{mode}".lower()
        configs.append(_runner_config(gold_id, style_name, mode, SYMBOL,
                                      preset.signal_tf, preset.htf_tf,
                                      bar_secs, enabled=True))
        configs.append(_runner_config(btc_id, style_name, mode, SYMBOL_BTC,
                                      preset.signal_tf, preset.htf_tf,
                                      bar_secs, enabled=(style_name == "hanzo")))

    # Runner ke-4 per simbol (grid lama): scalping_pola (M1-M15, order block + pattern)
    pola_mode = overrides.get("scalping_pola", "gate")
    configs.append(_runner_config(pola_id(""), "scalping_pola", pola_mode,
                                  SYMBOL, signal_tf="M1", htf_tf="M15",
                                  bar_secs=60, enabled=True))
    configs.append(_runner_config(pola_id("btc"), "scalping_pola", pola_mode,
                                  SYMBOL_BTC, signal_tf="M1", htf_tf="M15",
                                  bar_secs=60, enabled=False))

    # Prioritaskan master runner "hanzo" dan "btc_hanzo" di urutan teratas agar tampil pertama
    # di GUI Control Center dan tabel status.
    hanzo_cfgs = [c for c in configs if c["style"] == "hanzo"]
    other_cfgs = [c for c in configs if c["style"] != "hanzo"]
    return hanzo_cfgs + other_cfgs


def get_active_runner_configs() -> list[dict]:
    """Runner yang siap "MULAI SEMUA": 2 runner Hanzo AI (Gold XAUUSDm & Bitcoin BTCUSDm).

    Sesuai keputusan pemilik:
    - Gold: runner_id="hanzo" (XAUUSDm) -> DB logs/journal_hanzo.db
    - Bitcoin: runner_id="btc_hanzo" (BTCUSDm) -> DB logs/journal_btc_hanzo.db
    Keduanya berjalan dalam 1 Mode Dinamis Quant (Rezim-shift + ATR-risk)
    dengan database terpisah.

    Runner grid lama tetap tersedia di get_all_runner_configs() untuk status &
    start per-id (posisi & registry lama tak rusak) — hanya "MULAI SEMUA" dan
    `--start-all` yang dibatasi ke 2 runner dinamis ini.
    """
    return [c for c in get_all_runner_configs() if c.get("runner_id") in ("hanzo", "btc_hanzo")]


def load_pids() -> dict[str, int]:
    """Muat registry PID proses watchdog yang berjalan."""
    if not PID_REGISTRY_PATH.exists():
        return {}
    try:
        return json.loads(PID_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_pids(pids: dict[str, int]) -> None:
    """Simpan registry PID — ATOMIC (tulis temp lalu rename).

    Registry adalah catatan niat ("runner ini seharusnya hidup"); bila tulisannya
    rusak (file ke-truncate karena konflik tulis dua proses), `load_pids`
    mengembalikan {} → `start_runner` berikutnya menganggap "tidak ada apa pun
    berjalan" → spawn duplikat. Temp + `os.replace` menghindari setengah-tulis.
    """
    PID_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PID_REGISTRY_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(pids, indent=2), encoding="utf-8")
    os.replace(tmp, PID_REGISTRY_PATH)


def is_pid_running(pid: int) -> bool:
    """Periksa apakah proses dengan PID ini masih aktif di OS."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            PROCESS_QUERY_INFORMATION = 0x0400
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, 0, pid)
            if not handle:
                return False
            exit_code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            kernel32.CloseHandle(handle)
            return exit_code.value == STILL_ACTIVE
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def start_runner(cfg: dict, allow_real: bool = False) -> int | None:
    """Mulai 1 runner di bawah pengawasan watchdog di background.

    Thread-safe: menggunakan lock per-runner sehingga dua klik Start
    bersamaan (GUI double-click atau dua thread) tidak bisa menghasilkan
    dua proses watchdog untuk runner_id yang sama.
    """
    runner_id = cfg["runner_id"]

    # ── Lock per-runner: hanya 1 thread boleh menjalankan seksi kritis ini ──
    with _START_LOCKS_GUARD:
        if runner_id not in _START_LOCKS:
            _START_LOCKS[runner_id] = threading.Lock()
    lock = _START_LOCKS[runner_id]

    if not lock.acquire(blocking=False):
        print(f"[{runner_id}] start_runner sedang berjalan di thread lain — abaikan permintaan duplikat.")
        return None

    try:
        return _start_runner_body(cfg, allow_real)
    finally:
        lock.release()


def _start_runner_body(cfg: dict, allow_real: bool = False) -> int | None:
    """Isi start_runner — dipanggil dari start_runner yang sudah memegang lock."""
    runner_id = cfg["runner_id"]
    pids = load_pids()

    existing_pid = pids.get(runner_id)
    if existing_pid and is_pid_running(existing_pid):
        print(f"[{runner_id}] Sudah berjalan (PID {existing_pid}).")
        return existing_pid

    # Cek lain-lain oleh OS, bukan registry. Registry bisa basi (PID mati /
    # file corrupt); satu-satunya kebenaran adalah proses yang benar hidup.
    # Bila ada proses OS dengan runner_id yang sama (mis. start_runner dipanggil
    # ulang saat registry kosong), JANGAN spawn duplikat.
    try:
        os_live = [p for p in scan_orphans() if p.get("runner_id") == runner_id]
        if os_live:
            pid_os = os_live[0]["pid"]
            print(f"[{runner_id}] Sudah berjalan menurut OS (PID {pid_os}) — registry kosong/basi. Tidak spawn ulang.")
            pids[runner_id] = pid_os
            save_pids(pids)
            return pid_os
    except Exception:
        # scan_orphans gagal != tidak ada proses; jangan blokir spawn karena
        # kegagalan query, tapi log supaya bisa diverifikasi manual.
        print(f"[{runner_id}] Peringatan: cek OS gagal — melanjutkan atas dasar registry.")

    # ── ModeGuard: Cegah pergantian mode bila ada posisi terbuka ──────────────
    try:
        from bot.mode_guard import check_mode_switch_safety
        is_safe, msg, open_pos = check_mode_switch_safety(
            runner_id=runner_id,
            new_style=cfg["style"],
            new_mode=cfg["mode"],
            magic=cfg["magic"],
            symbol=cfg["symbol"],
            check_mt5=True,
        )
        if not is_safe:
            print(f"\n[ModeGuard DITOLAK] {msg}\n")
            return None
    except Exception as exc:
        pass

    # Saat berjalan sebagai exe PyInstaller (HANZTRADE_Control.exe):
    #   • sys.executable = HANZTRADE_Control.exe (bukan python.exe) →
    #     bila dipakai untuk spawn watchdog akan menghasilkan 12 salinan GUI launcher.
    #   • ROOT = _MEIxxxxx tempdir yang dihapus saat launcher exit → child proses
    #     akan kehilangan file skripnya. Kita butuh path skrip di project SEBENARNYA.
    # Solusi: deteksi frozen → cari .venv & bot/ di sekitar direktori exe launcher.
    if getattr(sys, "frozen", False):
        # Direktori exe: biasanya folder dist HANZTRADE_v*/
        exe_dir = Path(sys.executable).resolve().parent

        # ── Mode distribusi penuh: semua exe ada di folder yang sama ──────────
        watchdog_exe = exe_dir / "HANZTRADE_Watchdog.exe"
        runner_exe   = exe_dir / "HANZTRADE_Runner.exe"
        if watchdog_exe.exists() and runner_exe.exists():
            # Tidak perlu python.exe — jalankan exe langsung
            log_dir = exe_dir / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            hb_path   = str(log_dir / cfg["heartbeat_file"])
            wd_log    = str(log_dir / cfg["watchdog_log"])
            journal_p = str(log_dir / cfg["journal_file"])
            cmd_dist = [
                str(watchdog_exe),
                "--runner",            str(runner_exe),
                "--heartbeat-path",    hb_path,
                "--heartbeat-timeout", str(cfg["heartbeat_timeout"]),
                "--log-file",          wd_log,
                "--style",   cfg["style"],
                "--mode",    cfg["mode"],
                "--symbol",  cfg["symbol"],
                "--signal-tf", cfg["signal_tf"],
                "--htf-tf",    cfg["htf_tf"],
                "--magic",   str(cfg["magic"]),
                "--runner-id", runner_id,
                "--journal-path", journal_p,
                "--log-dir",   str(log_dir),
            ]
            if allow_real:
                cmd_dist.append("--allow-real")
            flags = 0
            if sys.platform == "win32":
                flags = (
                    subprocess.CREATE_NEW_PROCESS_GROUP
                    | subprocess.DETACHED_PROCESS
                    | subprocess.CREATE_NO_WINDOW
                )
            try:
                proc = subprocess.Popen(
                    cmd_dist,
                    cwd=str(exe_dir),
                    creationflags=flags,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                pids[runner_id] = proc.pid
                save_pids(pids)
                print(f"[  OK  ] {runner_id:30s} dimulai | PID {proc.pid} | Magic {cfg['magic']} | TF {cfg['signal_tf']}-{cfg['htf_tf']}")
                return proc.pid
            except Exception as exc:
                print(f"[GAGAL ] {runner_id:30s} gagal dimulai: {exc}")
                return None

        # ── Mode semi-paket: cari .venv di sekitar exe ───────────────────────
        real_root = None
        for base in [exe_dir, exe_dir.parent, exe_dir.parent.parent]:
            if (base / ".venv" / "Scripts").exists() and (base / "bot" / "watchdog.py").exists():
                real_root = base
                break
        if real_root is None:
            print(f"[GAGAL ] {runner_id}: HANZTRADE_Watchdog.exe tidak ditemukan di {exe_dir},")
            print("         dan project root (.venv + bot/) juga tidak ditemukan.")
            print("         Gunakan distribusi lengkap (HANZTRADE_v*/) atau letakkan exe di project.")
            return None
        candidates = [
            real_root / ".venv" / "Scripts" / "pythonw.exe",
            real_root / ".venv" / "Scripts" / "python.exe",
        ]
        python_exe = next((str(c) for c in candidates if c.exists()), None)
        if python_exe is None:
            print(f"[GAGAL ] {runner_id}: python.exe tidak ada di {real_root / '.venv' / 'Scripts'}.")
            return None
        watchdog_script = str(real_root / "bot" / "watchdog.py")
        runner_script   = str(real_root / "bot" / "live_runner.py")
        log_dir         = real_root / "logs"
        cwd_for_child   = str(real_root)
    else:
        python_exe = sys.executable
        watchdog_script = str(ROOT / "bot" / "watchdog.py")
        runner_script = str(ROOT / "bot" / "live_runner.py")
        log_dir = ROOT / "logs"
        cwd_for_child = str(ROOT)
    log_dir.mkdir(parents=True, exist_ok=True)

    hb_path = str(log_dir / cfg["heartbeat_file"])
    wd_log = str(log_dir / cfg["watchdog_log"])
    journal_path = str(log_dir / cfg["journal_file"])

    cmd = [
        python_exe,
        watchdog_script,
        "--runner", runner_script,
        "--heartbeat-path", hb_path,
        "--heartbeat-timeout", str(cfg["heartbeat_timeout"]),
        "--log-file", wd_log,
        "--style", cfg["style"],
        "--mode", cfg["mode"],
        "--symbol", cfg["symbol"],
        "--signal-tf", cfg["signal_tf"],
        "--htf-tf", cfg["htf_tf"],
        "--magic", str(cfg["magic"]),
        "--runner-id", runner_id,
        "--journal-path", journal_path,
        "--log-dir", str(log_dir),
    ]
    if allow_real:
        cmd.append("--allow-real")

    # Jalankan detached di background. CREATE_NO_WINDOW dibutuhkan agar Windows
    # tidak mengalokasikan console kosong untuk watchdog (child console-subsystem
    # dari parent tanpa console = default alokasi console baru).
    flags = 0
    if sys.platform == "win32":
        flags = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NO_WINDOW
        )

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd_for_child,
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pids[runner_id] = proc.pid
        save_pids(pids)
        print(f"[  OK  ] {runner_id:30s} dimulai | PID {proc.pid} | Magic {cfg['magic']} | TF {cfg['signal_tf']}-{cfg['htf_tf']}")
        return proc.pid
    except Exception as exc:
        print(f"[GAGAL ] {runner_id:30s} gagal dimulai: {exc}")
        return None


def scan_orphans() -> list[dict]:
    """Temukan proses runner/watchdog lewat OS, bukan lewat registry PID.

    Registry adalah catatan niat; OS adalah kebenaran. Bila registry hilang
    (lihat _registry_dir) atau PID-nya basi, satu-satunya cara jujur mengetahui
    apa yang benar-benar berjalan adalah bertanya ke OS.

    Mengembalikan daftar dict: pid, ppid, name, runner_id. Hanya membaca —
    tidak menghentikan apa pun.
    """
    if sys.platform != "win32":
        return []
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name LIKE 'HANZTRADE%' OR Name='python.exe' \" "
        "| Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Depth 3"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True, text=True, timeout=30,
            creationflags=(subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0),
        )
        if out.returncode != 0 or not out.stdout.strip():
            return []
        data = json.loads(out.stdout)
    except Exception:
        # Gagal query != "tidak ada proses". Kembalikan daftar kosong TAPI
        # pemanggil wajib membedakannya — lihat cmd_scan_orphans.
        return []

    if isinstance(data, dict):
        data = [data]

    hasil = []
    for p in data:
        cmd = p.get("CommandLine") or ""
        name = p.get("Name") or ""
        # python.exe hanya relevan bila ia menjalankan watchdog/live_runner kita.
        if name.lower() == "python.exe" and not (
            "watchdog.py" in cmd or "live_runner.py" in cmd
        ):
            continue
        rid = ""
        if "--runner-id" in cmd:
            bagian = cmd.split("--runner-id", 1)[1].strip().split()
            if bagian:
                rid = bagian[0].strip('"')
        hasil.append({
            "pid": int(p.get("ProcessId", 0)),
            "ppid": int(p.get("ParentProcessId", 0)),
            "name": name,
            "runner_id": rid,
        })
    return hasil


def cmd_scan_orphans() -> int:
    """Laporkan proses runner yang berjalan menurut OS vs menurut registry."""
    procs = scan_orphans()
    pids = load_pids()
    terdaftar = {v for v in pids.values()}

    print("=" * 78)
    print("PROSES RUNNER MENURUT OS (bukan registry)")
    print("=" * 78)
    if not procs:
        print("Tidak ada proses ditemukan — ATAU query OS gagal.")
        print("Verifikasi manual sebelum menyimpulkan:")
        print("  Get-Process HANZTRADE_Runner,HANZTRADE_Watchdog -ErrorAction SilentlyContinue")
        return 0

    per_rid: dict[str, list[dict]] = {}
    for p in procs:
        per_rid.setdefault(p["runner_id"] or "(tanpa runner-id)", []).append(p)

    yatim = 0
    for rid in sorted(per_rid):
        daftar = per_rid[rid]
        print(f"\n{rid}  —  {len(daftar)} proses")
        for p in sorted(daftar, key=lambda x: (x["name"], x["pid"])):
            tanda = "" if p["pid"] in terdaftar else "  <- YATIM (tidak di registry)"
            if tanda:
                yatim += 1
            print(f"   PID {p['pid']:<7} ppid {p['ppid']:<7} {p['name']}{tanda}")

    print("\n" + "=" * 78)
    print(f"Total proses: {len(procs)} · yatim: {yatim} · tercatat di registry: {len(procs) - yatim}")
    if yatim:
        print("\nProses yatim TIDAK bisa dihentikan oleh --stop-all (registry tidak memuatnya).")
        print("Gunakan: run_live_grid.py --stop-orphans   (butuh konfirmasi)")
    return 0


def stop_orphans(assume_yes: bool = False) -> int:
    """Hentikan proses runner/watchdog yang tidak tercatat di registry.

    Urutan penting: watchdog dulu, baru runner. Watchdog yang masih hidup akan
    me-restart runner yang baru saja dimatikan (itu memang tugasnya), jadi
    mematikan runner lebih dulu hanya menghasilkan runner baru.
    """
    procs = scan_orphans()
    if not procs:
        print("Tidak ada proses ditemukan (atau query OS gagal — cek dengan --scan-orphans).")
        return 0

    watchdogs = [p for p in procs if "Watchdog" in p["name"] or "watchdog.py" in p["name"]]
    runners = [p for p in procs if p not in watchdogs]

    print(f"Akan menghentikan {len(procs)} proses: {len(watchdogs)} watchdog, {len(runners)} runner.")
    print("Urutan: watchdog dulu (agar tidak me-restart runner), baru runner.")
    if not assume_yes:
        jawab = input("Lanjutkan? ketik 'ya' untuk konfirmasi: ").strip().lower()
        if jawab != "ya":
            print("Dibatalkan — tidak ada proses yang disentuh.")
            return 1

    def _bunuh(daftar: list[dict], label: str) -> int:
        n = 0
        for p in daftar:
            try:
                os.kill(p["pid"], signal.SIGTERM)
                print(f"[  OK  ] {label} PID {p['pid']} ({p['runner_id'] or '?'}) dihentikan")
                n += 1
            except Exception as exc:
                print(f"[GAGAL ] {label} PID {p['pid']}: {exc}")
        return n

    n_wd = _bunuh(watchdogs, "watchdog")
    time.sleep(2.0)
    n_rn = _bunuh(runners, "runner")

    sisa = scan_orphans()
    print(f"\nDihentikan: {n_wd} watchdog + {n_rn} runner. Sisa berjalan: {len(sisa)}")
    if sisa:
        print("Masih ada proses. Jalankan --scan-orphans lagi; sebagian mungkin butuh Stop-Process -Force.")
    return 0


def kill_process_tree(pid: int, label: str = "") -> bool:
    """Bunuh satu PID + seluruh anaknya lewat taskkill /T /F, lalu verifikasi.

    Windows tidak menghormati SIGTERM yang dikirim Python: `os.kill(pid,
    SIGTERM)` adalah TerminateProcess keras terhadap SATU PID. Watchdog yang
    dibunuh begitu mati tanpa sempat mematikan runner yang ia-spawn -- runner
    yatim lanjut jalan (dan bisa mengirim order). taskkill /T /F membunuh
    SELURUH pohon pengawas sekali jalan. `label` hanya untuk log.
    """
    if not pid or pid <= 0 or not is_pid_running(pid):
        return False

    if sys.platform != "win32":
        try:
            os.kill(pid, signal.SIGTERM)
            time.sleep(0.5)
            return not is_pid_running(pid)
        except Exception:
            return False

    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=(subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0),
        )
    except Exception:
        pass
    return not is_pid_running(pid)


def stop_runner(runner_id: str) -> bool:
    """Hentikan 1 runner + seluruh proses turunannya secara paksa (OS).

    Sebelumnya hanya os.kill(SIGTERM) ke PID watchdog (registry). Pada Windows
    itu membunuh watchdog instan TANPA mematikan runner anak -> runner yatim
    tetap berjalan dan bisa mengirim order. Stop solid = tidak ada proses
    tersisa, diverifikasi lewat OS (scan_orphans), bukan via registry yang bisa
    basi.
    """
    pids = load_pids()
    pid = pids.get(runner_id)

    target = pid if (pid and is_pid_running(pid)) else None
    if target is None:
        # Registry mungkin basi/lewat; kebenaran ada di OS.
        for p in scan_orphans():
            if p["runner_id"] == runner_id:
                target = p["pid"]
                break

    if target is None:
        print(f"[{runner_id}] Tidak ada proses tercatat untuk dihentikan.")
        return False

    print(f"Membunuh pohon proses [{runner_id}] PID {target} (watchdog + runner)...")
    killed = kill_process_tree(target, runner_id)
    pids.pop(runner_id, None)
    save_pids(pids)

    if not killed:
        print(f"[GAGAL ] [{runner_id}] PID {target} masih hidup — mungkin butuh Stop-Process -Force.")
        # Tetap coba bersihkan orphan agar duplikat tidak bertahan.

    # Bersihkan SEMUA duplikat / orphan dengan runner_id yang sama.
    # Skenario: user klik Start >1x → beberapa watchdog dengan runner_id sama;
    # kill registry hanya bunuh 1 → sisanya restart runner → "tak bisa dimatikan".
    try:
        sisa_orphan = [p for p in scan_orphans() if p.get("runner_id") == runner_id]
        for orph in sisa_orphan:
            opid = orph["pid"]
            if opid != target:
                print(f"  → Membunuh duplikat [{runner_id}] PID {opid}...")
                kill_process_tree(opid, f"{runner_id}(duplikat)")
        if sisa_orphan:
            print(f"  → {len(sisa_orphan)} proses duplikat dibersihkan.")
    except Exception as exc_orph:
        print(f"  → Peringatan: bersih-duplikat gagal: {exc_orph}")

    if not killed and not sisa_orphan:
        print(f"[GAGAL ] [{runner_id}] PID {target} masih hidup — mungkin butuh Stop-Process -Force.")
        return False

    print(f"[  OK  ] [{runner_id}] dihentikan.")
    return True


def stop_all_runners() -> tuple[bool, list[dict]]:
    """Hentikan SEMUA runner + seluruh proses turunannya secara solid (OS).

    Satu-satunya jalur stop-seluruh yang sah — dipakai oleh CLI
    (``--stop-all``) dan tombol "Hentikan Semua" di Control Center GUI
    (launcher_gui) supaya keduanya identik. Sebelumnya GUI hanya memutar
    ``stop_runner()`` dari registry, sehingga pada kondisi registry basi
    (PID mati) ia bisa melaporkan "selesai" padahal masih ada proses hidup.

    Urutan:
      1. Bunuh pohon tiap runner yang tercatat di registry (watchdog + runner
         sekaligus via taskkill /T) supaya watchdog tidak sempat me-restart.
      2. [] ``scan_orphans()`` — proses runner yang TIDAK di registry (yatim)
         ikut dibunuh. Pada distribusi exe mereka bernama
         ``HANZTRADE_Runner.exe`` / ``HANZTRADE_Watchdog.exe`` sehingga
         backstop ``taskkill /IM`` membunuh semuanya sekali jalan; pada dev
         (python.exe) backstop tak kena, yatim tinggal diurus ``stop_orphans``.
      3. Verifikasi akhir menurut OS, bukan registry.

    Returns: (clean, sisa) — ``clean`` True bila tidak ada proses tersisa.
    """
    pids = load_pids()
    for rid in list(pids.keys()):
        stop_runner(rid)

    # Stop solid: seluruh proses tersisa menurut OS ikut dibunuh. Watchdog dulu
    # supaya tidak me-restart runner.
    sisa = scan_orphans()
    if sisa:
        print(f"Membersihkan {len(sisa)} proses sisa menurut OS...")
        for image in ("HANZTRADE_Runner.exe", "HANZTRADE_Watchdog.exe"):
            subprocess.run(
                ["taskkill", "/IM", image, "/F"],
                capture_output=True, text=True, timeout=60,
                creationflags=(subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0),
            )
        time.sleep(1.0)
        pids = load_pids()
        for rid in list(pids.keys()):
            pids.pop(rid, None)
        save_pids(pids)

    sisa = scan_orphans()
    return (not sisa), sisa


def show_status():
    """Tampilkan status seluruh runner live."""
    configs = get_all_runner_configs()
    pids = load_pids()
    log_dir = _registry_dir()

    print("=" * 110)
    print(f"{'RUNNER ID':30s} {'SIMBOL':10s} {'TF':7s} {'MAGIC':10s} {'PID':8s} {'STATUS':12s} {'HEARTBEAT':20s}")
    print("=" * 110)

    aktif_count = 0
    for cfg in configs:
        rid = cfg["runner_id"]
        pid = pids.get(rid)
        running = is_pid_running(pid) if pid else False

        hb_file = log_dir / cfg["heartbeat_file"]
        last_hb = read_heartbeat(hb_file)
        frozen = _is_frozen(hb_file, timeout_secs=cfg["heartbeat_timeout"]) if last_hb else False

        if running:
            status = "BEKU (STALE)" if frozen else "BERJALAN"
            aktif_count += 1
        else:
            status = "BERHENTI"

        hb_str = last_hb.strftime("%Y-%m-%d %H:%M:%S") if last_hb else "Belum ada"
        tf_str = f"{cfg['signal_tf']}-{cfg['htf_tf']}"
        pid_str = str(pid) if pid and running else "-"
        sym = cfg.get("symbol", SYMBOL)
        if not cfg.get("enabled", False) and not running:
            status = "NONAKTIF"

        print(f"{rid:30s} {sym:10s} {tf_str:7s} {cfg['magic']:<10d} {pid_str:8s} {status:12s} {hb_str:20s}")

    print("=" * 110)
    n_active = len([c for c in configs if c.get("enabled", False)])
    print(f"Total Runner Aktif: {aktif_count} / {n_active} (gold) — total daftar {len(configs)} "
          f"({n_active} aktif + {len(configs) - n_active} BTC nonaktif)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Launcher Grid Multi-Runner Bot Live")
    parser.add_argument("--list", action="store_true", help="Tampilkan daftar konfigurasi runner")
    parser.add_argument("--status", action="store_true", help="Cek status live semua runner")
    parser.add_argument("--start", help="Mulai 1 runner berdasarkan ID (misal: day_trading_weighted)")
    parser.add_argument("--start-all", action="store_true", help="Mulai seluruh runner di background")
    parser.add_argument("--stop", help="Hentikan 1 runner berdasarkan ID")
    parser.add_argument("--stop-all", action="store_true", help="Hentikan seluruh runner yang berjalan")
    parser.add_argument("--scan-orphans", action="store_true",
                        help="Daftar proses runner menurut OS (menemukan yang hilang dari registry)")
    parser.add_argument("--stop-orphans", action="store_true",
                        help="Hentikan proses runner yatim — watchdog dulu, lalu runner")
    parser.add_argument("--yes", action="store_true", help="Lewati konfirmasi interaktif --stop-orphans")
    parser.add_argument("--set-mode", nargs=2, metavar=("STYLE", "MODE"),
                        help="Ganti mode sintesis runner dengan validasi ModeGuard (misal: scalping gate)")
    parser.add_argument("--reset-modes", action="store_true",
                        help="Reset seluruh mode runner ke preset bawaan")
    parser.add_argument("--allow-real", action="store_true", help="Teruskan allow-real jika akun real")
    args = parser.parse_args()

    if args.reset_modes:
        reset_mode_overrides()
        print("Seluruh mode override berhasil direset ke bawaan STYLE_PRESETS.")
        return 0

    if args.set_mode:
        style_arg, mode_arg = args.set_mode
        sukses, pesan = save_mode_override(style_arg, mode_arg)
        if sukses:
            print(f"[  OK  ] {pesan}")
            return 0
        else:
            print(f"[DITOLAK] {pesan}")
            return 1

    if args.scan_orphans:
        return cmd_scan_orphans()

    if args.stop_orphans:
        return stop_orphans(assume_yes=args.yes)

    configs = {c["runner_id"]: c for c in get_all_runner_configs()}

    if args.list:
        print(f"Daftar {len(configs)} Konfigurasi Runner (4 emas aktif + 4 BTC nonaktif):")
        for rid, c in configs.items():
            status = "AKTIF  " if c.get("enabled", False) else "nonaktif"
            print(f"  - {rid:30s} | {status} | {c['symbol']:9s} | Magic: {c['magic']} "
                  f"| Style: {c['style']:12s} | Mode: {c['mode']:18s} | TF: {c['signal_tf']}-{c['htf_tf']}")
        print("\n'--start-all' hanya menstart 4 runner AKTIF (gold).")
        print("Runner BTC bisa dihidupkan per-id, mis. --start btc_day_trading_weighted")
        return 0

    if args.start:
        target = args.start.lower()
        if target not in configs:
            print(f"Runner {target!r} tidak ditemukan. Pilihan:")
            for k in configs:
                print(f"  - {k}")
            return 1
        start_runner(configs[target], allow_real=args.allow_real)
        return 0

    if args.start_all:
        active = {c["runner_id"]: c for c in get_active_runner_configs()}
        print(f"Memulai seluruh {len(active)} runner AKTIF (gold)...")
        for rid, c in active.items():
            start_runner(c, allow_real=args.allow_real)
            time.sleep(0.5)
        print("\nSelesai. Cek status dengan: .venv\\Scripts\\python.exe scripts\\run_live_grid.py --status")
        print("Runner BTC (nonaktif) tidak ikut; hidupkan per-id bila ingin.")
        return 0

    if args.stop:
        stop_runner(args.stop.lower())
        return 0

    if args.stop_all:
        print("Menghentikan semua runner...")
        clean, sisa = stop_all_runners()
        if not clean:
            print(f"\n⚠  MASIH ADA {len(sisa)} proses setelah --stop-all.")
            print("   Jalankan --scan-orphans untuk daftar, lalu --stop-orphans.")
            return 1
        print("Semua runner dihentikan (tidak ada proses tersisa).")
        return 0

    # Default aksi jika tanpa argumen: tampilkan status
    show_status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
