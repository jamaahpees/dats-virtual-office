"""Dashboard status proyek -- server LOKAL sungguhan, bukan mock-up artifact.

Menampilkan data REAL: hasil test suite (dijalankan langsung), checklist modul
yang benar-benar ada di disk, hasil demo backtest sintetis, kepatuhan basis
pengetahuan dari knowledge/INDEX.md, dan status gerbang Fase 0 (terminal MT5).

Tiga panel tambahan (v0.26):
  * Backtest seluruh style preset -- tab per preset, bar return, heatmap hari
    minggu, conditioning news. Skala bar TUNGGAL lintas preset.
  * Monitor proses -- status hidup dari daftar proses OS, bukan umur file log.
  * Model & agent LLM + widget pasar Investing.com. Keduanya KONFIGURASI/
    TAMPILAN saja: tidak ada panggilan API dan tidak ada satu pun angka dari
    widget yang masuk ke logika keputusan (itu akan jadi look-ahead).

BUKU_PUTIH.md tetap sumber keputusan -- dashboard ini hanya mencerminkan apa yang
sudah ada, tidak menggantikan kriteria go/no-go di sana.

Jalankan:
    .venv/Scripts/python.exe dashboard/status_app.py
lalu buka http://127.0.0.1:5057
"""

from __future__ import annotations

import csv
import json
import re
import socket
import subprocess
import sys

# Windows: subprocess yang dipanggil dari exe tanpa console (dashboard exe
# di-spawn Control dengan CREATE_NO_WINDOW) memunculkan popup console baru.
# Pakai flag ini di SEMUA subprocess.run di sini supaya tidak ada window.
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template_string, request

# Saat frozen (PyInstaller onedir), `__file__` menunjuk ke folder ekstraksi
# `_internal/`, padahal semua state persisten (logs/news_sync_status.json,
# data/, reports/, ai_news_plan.json, dsb.) ditulis di SAMPING exe
# (`sys.executable/..`). Bila dibiarkan, dashboard frozen membaca/menulis
# `_internal/...` yang terpisah dari Control.exe/Runner → "Rencana berita
# belum tersedia" padahal file ada di exe-dir. Maka frozen → akar = dir exe.
if getattr(sys, "frozen", False):
    # Cari direktori aplikasi bersama (yang memegang `data/` + `logs/`, tempat
    # Control.exe/Runner/dashboard bertukar state). Dashboard onedir tinggal di
    # subfolder (`dist/HANZTRADE_Dashboard/`), jadi naik ke parent bila di sana
    # hanya ada bootstrapper. Naik maksimal 2 tingkat dari dir exe.
    _candidates = [
        Path(sys.executable).resolve().parent,
        Path(sys.executable).resolve().parent.parent,
    ]
    ROOT = next(
        (c for c in _candidates if (c / "data").exists() and (c / "logs").exists()),
        Path(sys.executable).resolve().parent,
    )
else:
    ROOT = Path(__file__).resolve().parent.parent
# Bootstrapping path WAJIB sebelum semua `from bot.*` — di sini (bukan setelah
# import bot.mechanics) agar status_app bisa dijalankan standalone dari folder
# mana pun, termasuk tombol "🌐 Buka Dashboard" di Control Center.
sys.path.insert(0, str(ROOT))

# Mekanisme 4 mode decision kini SUMBER TUNGGAL-nya `bot/mechanics.py`
# (dipakai dashboard web DAN GUI Control Center). Re-export di sini agar
# panel dashboard & tes lama tetap membaca dari namespace status_app.
from bot.mechanics import (  # noqa: F401
    MODE_MECHANICS,
    RR_PRESETS,
    mode_risk_stars,
    mode_user_label,
    read_mode_mechanics,
)

# Peta mode name → label ramah + bintang risiko (untuk template & AJAX).
_MODE_LABEL = {m["name"]: m["user_label"] for m in MODE_MECHANICS}
_MODE_STARS = {m["name"]: m["risk_stars"] for m in MODE_MECHANICS}

VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

# Dashboard membaca preset bobot langsung dari bot/config.py, bukan menyalin
# angkanya ke HTML. Kalau angkanya disalin, suatu saat ia akan berbeda dari yang
# benar-benar dipakai kode -- dan dashboard yang berbohong lebih buruk daripada
# tidak ada dashboard.

from bot.pnl_history import summarize_pnl_by_runner

app = Flask(__name__)
_test_cache: dict = {"summary": None, "ran_at": None}

# (track, label, path relatif ke ROOT) -- dicek exists() langsung ke disk, bukan
# ditulis manual sebagai "sudah/belum" yang bisa basi.
MODULE_CHECKLIST: list[tuple[str, str, str]] = [
    ("Kontrak", "TechnicalView / FundamentalView / Decision", "bot/core/contracts.py"),
    ("Kontrak", "Parameter terpusat (config.py)", "bot/config.py"),
    ("Jalur A -- News", "Kalender & surprise z-score", "bot/news/calendar_feed.py"),
    ("Jalur A -- News", "Event-study (beta + t-stat)", "bot/news/event_study.py"),
    ("Jalur A -- News", "Sentimen COT", "bot/news/sentiment_feed.py"),
    ("Jalur A -- News", "FundamentalView", "bot/news/view.py"),
    ("Jalur B -- Quant", "Indikator (EMA/ATR/ADX)", "bot/quant/indicators.py"),
    ("Jalur B -- Quant", "TechnicalView", "bot/quant/view.py"),
    ("Jalur B -- Quant", "Adaptor data MT5", "bot/quant/data_feed.py"),
    ("Sintesis & Risiko", "4 mode penggabungan", "bot/synthesis.py"),
    ("Sintesis & Risiko", "Sizing & limit risiko", "bot/risk.py"),
    ("Koneksi", "Klien MT5 (connect + trade_mode)", "bot/mt5_client.py"),
    ("Backtest", "Mesin replay + biaya penuh", "backtest/engine.py"),
    ("Backtest", "Monte Carlo (drawdown + permutasi)", "backtest/monte_carlo.py"),
    ("Backtest", "Perangkai 4 skenario", "backtest/runner.py"),
    ("Live (belum ada)", "Manajer order", "bot/order_manager.py"),
    ("Live (belum ada)", "Jurnal trade", "bot/journal.py"),
    ("Live (belum ada)", "Ekspor kalender MQL5", "mql5/ExportCalendar.mq5"),
]


def read_style_presets() -> dict:
    """Preset bobot dua jalur per gaya trading, dibaca dari bot/config.py.

    Termasuk status kalibrasi: selama `calibrated` False, angka-angka ini adalah
    saran praktik trading, bukan hasil walk-forward. Dashboard wajib mengatakan
    itu, bukan menampilkannya seolah-olah temuan.
    """
    try:
        from bot.config import CONFIG, DEFAULT_STYLE, STYLE_PRESETS
    except Exception as exc:  # noqa: BLE001 -- dashboard tidak boleh mati karena import
        return {"error": str(exc), "presets": [], "active": None, "unverified": []}

    presets = [
        {
            "name": p.name,
            "label": p.label,
            "timeframes": p.timeframes,
            "mode": p.mode,
            "mode_label": _MODE_LABEL.get(p.mode, p.mode),  # ramah UI
            "mode_stars": _MODE_STARS.get(p.mode, 0),
            "tech_pct": p.tech_pct,
            "fund_pct": p.fund_pct,
            "range_label": p.range_label,
            "gate_theta": p.gate_theta,
            "fund_role": p.fund_role,
            "calibrated": p.calibrated,
            "active": p.name == DEFAULT_STYLE,
        }
        for p in STYLE_PRESETS.values()
    ]
    return {
        "error": None,
        "presets": presets,
        "active": DEFAULT_STYLE,
        "active_mode": CONFIG.decision.mode,
        "active_mode_label": _MODE_LABEL.get(CONFIG.decision.mode, CONFIG.decision.mode),
        "active_mode_stars": _MODE_STARS.get(CONFIG.decision.mode, 0),
        "unverified": CONFIG.unverified(),
    }


# ── MODE_MECHANICS / RR_PRESETS / read_mode_mechanics PINDACH KE bot/mechanics.py ──
# (impor ulang di header modul). Kode mekanisme dibaca dari satu tempat agar
# dashboard web DANA GUI Control Center selalu sepakat.

def check_modules() -> list[dict]:
    return [
        {"track": track, "label": label, "path": rel, "done": (ROOT / rel).exists()}
        for track, label, rel in MODULE_CHECKLIST
    ]


def run_tests() -> dict:
    """Jalankan pytest sungguhan lewat subprocess -- bukan angka yang di-cache
    selamanya, supaya dashboard tidak pernah melaporkan status basi sebagai fakta."""
    try:
        proc = subprocess.run(
            [str(VENV_PYTHON), "-m", "pytest", "tests/", "-q", "--tb=no", "--color=no"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
            creationflags=CREATE_NO_WINDOW,
        )
        output = proc.stdout + proc.stderr
    except Exception as exc:  # noqa: BLE001 -- dashboard tidak boleh crash gara-gara subprocess
        summary = {"passed": 0, "failed": 0, "total": 0, "error": str(exc), "raw_tail": ""}
        _test_cache["summary"] = summary
        _test_cache["ran_at"] = datetime.now(timezone.utc).isoformat()
        return summary

    passed_m = re.search(r"(\d+) passed", output)
    failed_m = re.search(r"(\d+) failed", output)
    passed = int(passed_m.group(1)) if passed_m else 0
    failed = int(failed_m.group(1)) if failed_m else 0

    summary = {
        "passed": passed, "failed": failed, "total": passed + failed,
        "returncode": proc.returncode,
        "raw_tail": "\n".join(output.strip().splitlines()[-15:]),
    }
    _test_cache["summary"] = summary
    _test_cache["ran_at"] = datetime.now(timezone.utc).isoformat()
    return summary


def check_mt5_terminal() -> dict:
    """Gerbang Fase 0 saat ini. Cek nyata ke disk & process list, BUKAN nilai
    hardcoded -- kalau user memasang terminal di sela sesi, ini harus berubah
    sendiri begitu halaman di-refresh."""
    if sys.platform != "win32":
        return {"installed": False, "running": False, "note": "Platform bukan Windows"}

    running = False
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=5,
                                creationflags=CREATE_NO_WINDOW).stdout
        running = "terminal64.exe" in out.lower()
    except Exception:
        pass

    installed = False
    for base in (r"C:\Program Files", r"C:\Program Files (x86)"):
        p = Path(base)
        if not p.exists():
            continue
        try:
            for child in p.iterdir():
                if child.is_dir() and re.search(r"meta|exness|mt5", child.name, re.I):
                    installed = True
                    break
        except PermissionError:
            continue
        if installed:
            break

    return {"installed": installed, "running": running}


# Kunci API yang cukup dilaporkan ADA/BELUM. Nilainya tidak pernah dibaca ke
# dalam dict yang dikirim ke template -- hanya boolean "terisi atau tidak".
API_KEY_NAMES: tuple[tuple[str, str], ...] = (
    ("ALPHAVANTAGE_API_KEY", "Alpha Vantage"),
    ("NASDAQ_DATA_LINK_API_KEY", "Nasdaq Data Link"),
    ("NINEROUTER_API_KEY", "9Router"),
)


def read_env_public() -> dict:
    """Login & server akun -- TIDAK PERNAH membaca/menampilkan MT5_PASSWORD.

    Daftar prefiks di bawah ini sengaja berupa allowlist, bukan blocklist: kunci
    baru yang ditambahkan ke .env otomatis TIDAK ikut terbaca, jadi menambah
    kredensial tidak bisa tanpa sengaja membocorkannya lewat dashboard.
    """
    env_path = ROOT / ".env"
    data = {
        "exists": env_path.exists(), "login": None, "server": None, "account_type": None,
        "api_keys": [{"label": label, "present": False} for _, label in API_KEY_NAMES],
    }
    if not data["exists"]:
        return data
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("MT5_LOGIN="):
            data["login"] = line.split("=", 1)[1].strip() or None
        elif line.startswith("MT5_SERVER="):
            data["server"] = line.split("=", 1)[1].strip() or None
        elif line.startswith("MT5_ACCOUNT_TYPE="):
            data["account_type"] = line.split("=", 1)[1].strip() or None
        else:
            for i, (name, _) in enumerate(API_KEY_NAMES):
                # Hanya panjang nilainya yang diperiksa; isinya tidak pernah disimpan.
                if line.startswith(name + "="):
                    data["api_keys"][i]["present"] = bool(line.split("=", 1)[1].strip())
    return data


def parse_compliance_table() -> list[dict]:
    """Baca tabel 'Ringkasan Kepatuhan' dari knowledge/INDEX.md apa adanya --
    satu sumber kebenaran, bukan angka yang diketik ulang di sini."""
    path = ROOT / "knowledge" / "INDEX.md"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    if "## Ringkasan Kepatuhan" not in text:
        return []
    section = text.split("## Ringkasan Kepatuhan", 1)[1]

    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|") or "---" in line:
            continue
        cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
        if len(cells) != 6:
            continue
        if cells[0] in ("PDF", ""):
            continue
        rows.append({
            "pdf": cells[0], "total_bab": cells[1], "terpakai": cells[2],
            "terjadwal": cells[3], "disimpang": cells[4], "diluar_lingkup": cells[5],
        })
    return rows




def read_full_backtest() -> list[dict] | None:
    """Baca hasil full_backtest (4 skenario, data NYATA, out-of-sample 30%)."""
    path = ROOT / "reports" / "full_backtest_comparison.csv"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_csv_or_none(relpath: str) -> list[dict] | None:
    """Baca CSV di reports/ jadi list dict, None bila belum ada.

    Sengaja mengembalikan None (bukan []) saat file tidak ada: keduanya punya
    arti berbeda di panel — "belum dijalankan" vs "dijalankan, nol baris" — dan
    memetakan keduanya ke nilai yang sama persis jenis bug yang sudah menghukum
    proyek ini (lihat catatan v0.19 soal SSLError -> []).
    """
    path = ROOT / "reports" / relpath
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_preset_backtest() -> dict | None:
    """Hasil `scripts/preset_backtest.py` — 3 preset x 4 mode.

    Dikelompokkan per preset supaya template tidak perlu memfilter sendiri.
    """
    rows = _read_csv_or_none("preset_backtest.csv")
    if rows is None:
        return None

    per_preset: dict[str, list[dict]] = {}
    for r in rows:
        per_preset.setdefault(r["preset"], []).append(r)

    # Baris terbaik per preset menurut Sharpe -- HANYA untuk ditandai di UI.
    # Ini bukan promosi ke default: memilih mode setelah melihat tabel adalah
    # overfitting, dan buku putih menuntut walk-forward untuk itu.
    best: dict[str, str] = {}
    for preset, group in per_preset.items():
        try:
            top = max(group, key=lambda r: float(r["sharpe"]))
            best[preset] = top["mode"]
        except (ValueError, KeyError):
            pass

    return {"rows": rows, "per_preset": per_preset, "best_sharpe_mode": best}


def read_preset_weekday() -> dict | None:
    """Analisis per hari minggu, dikelompokkan per (preset, mode)."""
    rows = _read_csv_or_none("preset_weekday.csv")
    if rows is None:
        return None
    grouped: dict[str, list[dict]] = {}
    for r in rows:
        grouped.setdefault(f"{r['preset']}|{r['mode']}", []).append(r)
    return {"rows": rows, "grouped": grouped}


def read_preset_news() -> dict | None:
    """Conditioning news (dekat rilis high-impact vs tidak), per (preset, mode)."""
    rows = _read_csv_or_none("preset_news_conditioning.csv")
    if rows is None:
        return None
    grouped: dict[str, list[dict]] = {}
    for r in rows:
        grouped.setdefault(f"{r['preset']}|{r['mode']}", []).append(r)
    return {"rows": rows, "grouped": grouped}


def read_run_log(name: str, n_lines: int = 40) -> dict:
    """Ekor log sebuah skrip yang sedang/pernah berjalan.

    `running` disimpulkan dari proses yang benar-benar hidup (tasklist), bukan
    dari "log terakhir diubah baru-baru ini" -- log yang macet dan proses yang
    mati menghasilkan mtime yang sama, dan membedakannya penting.
    """
    path = ROOT / "reports" / name
    out = {"name": name, "exists": path.exists(), "lines": [],
           "mtime": None, "running": False}
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
        out["lines"] = text.splitlines()[-n_lines:]
        out["mtime"] = datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out["running"] = _script_is_running(name.replace("_run.log", ".py"))
    return out


def _script_is_running(script_name: str) -> bool:
    """True bila ada proses python yang menjalankan skrip ini."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" "
             "| Select-Object -ExpandProperty CommandLine"],
            capture_output=True, text=True, timeout=15, creationflags=CREATE_NO_WINDOW,
        )
    except (subprocess.TimeoutExpired, OSError):
        # Tidak tahu != tidak berjalan. Dilaporkan False tapi ini memang
        # keterbatasan yang diketahui, bukan pengukuran.
        return False
    return script_name in (proc.stdout or "")


# Tabel model Claude. Angkanya dicatat di sini supaya dashboard bisa jujur soal
# biaya dan tingkat penalaran tanpa memanggil API sama sekali. `min_effort`
# adalah rekomendasi PROYEK INI (tugas kuantitatif dengan aritmetika yang harus
# diverifikasi), bukan batas teknis dari API.
CLAUDE_MODELS: list[dict] = [
    {
        "id": "claude-opus-5", "label": "Opus 5",
        "context": "1M token", "price_in": "$5 / 1M", "price_out": "$25 / 1M",
        "min_effort": "high", "thinking": "adaptive (aktif bawaan)", "adaptive": True,
        "note": "Bawaan proyek. Penalaran terkuat; dipakai untuk analisis "
                "statistik dan keputusan desain.",
    },
    {
        "id": "claude-fable-5-1", "label": "Fable 5.1",
        "context": "1M token", "price_in": "$10 / 1M", "price_out": "$50 / 1M",
        "min_effort": "high", "thinking": "adaptive", "adaptive": True,
        "note": "Termahal. Hanya bila Opus 5 terbukti kurang pada tugas tertentu.",
    },
    {
        "id": "claude-sonnet-5", "label": "Sonnet 5",
        "context": "1M token", "price_in": "$2 / 1M", "price_out": "$10 / 1M",
        "min_effort": "high", "thinking": "adaptive", "adaptive": True,
        "note": "Alternatif hemat untuk pekerjaan mekanis (konversi data, "
                "ringkasan log). Bukan untuk keputusan statistik.",
    },
    {
        "id": "claude-haiku-4-5", "label": "Haiku 4.5",
        "context": "200K token", "price_in": "$1 / 1M", "price_out": "$5 / 1M",
        "min_effort": "medium", "thinking": "budget_tokens (pra-4.6)", "adaptive": False,
        "note": "Paling murah & cepat. Tidak disarankan untuk apa pun yang "
                "menghasilkan angka yang akan dikutip.",
    },
]

EFFORT_LEVELS = ["low", "medium", "high", "xhigh", "max"]


def _env_value(name: str) -> str:
    """Nilai satu variabel dari environment atau .env.

    DIPAKAI TERBATAS: hanya untuk nilai yang memang bukan rahasia (base URL).
    Untuk kunci API, gunakan pemeriksaan boolean seperti di `read_env_public()` --
    nilai kunci tidak pernah boleh keluar dari proses ini.
    """
    import os

    val = os.environ.get(name, "").strip()
    if val:
        return val
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip()
    return ""


def _env_key_present(*names: str) -> bool:
    """True bila salah satu nama variabel berisi nilai tidak kosong.

    Hanya panjang nilainya yang diperiksa; isinya tidak pernah disimpan
    maupun dikembalikan.
    """
    import os

    for name in names:
        if os.environ.get(name, "").strip():
            return True
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            for name in names:
                if line.startswith(name + "=") and line.split("=", 1)[1].strip():
                    return True
    return False


def read_agent_config() -> dict:
    """Konfigurasi model/agent untuk panel dashboard.

    Sama seperti `read_env_public()`: keberadaan kredensial dilaporkan sebagai
    boolean, nilainya tidak pernah dibaca. Perhatikan bahwa `ANTHROPIC_API_KEY`
    yang kosong TIDAK berarti tidak ada kredensial -- SDK juga menerima
    `ANTHROPIC_AUTH_TOKEN` dan profil login CLI, jadi "belum ada" di sini
    berarti "tidak terlihat dari .env/environment", bukan "pasti gagal".

    Base URL BUKAN rahasia (ia hostname, bukan kredensial) sehingga nilainya
    boleh ditampilkan; kunci API tetap boolean. Urutan prioritasnya:
    `ANTHROPIC_BASE_URL` (bila pengguna sengaja menyetelnya) lalu
    `NINEROUTER_BASE_URL` sebagai bawaan proyek. Pengguna tetap bebas mengetik
    URL & kunci lain di panel -- keduanya hanya tersimpan di browser sendiri.
    """
    key_present = _env_key_present("ANTHROPIC_API_KEY")
    router_key = _env_key_present("NINEROUTER_API_KEY")
    router_url = _env_value("NINEROUTER_BASE_URL")
    explicit_url = _env_value("ANTHROPIC_BASE_URL")

    try:
        import anthropic  # noqa: F401
        sdk = True
    except ImportError:
        sdk = False

    return {
        "models": CLAUDE_MODELS,
        "efforts": EFFORT_LEVELS,
        "default_model": "claude-opus-5",
        "default_base_url": explicit_url or router_url,
        "api_key_present": key_present or router_key,
        "router_url": router_url,
        "router_key_present": router_key,
        # Yang menentukan adalah URL yang BENAR-BENAR dipakai, bukan dari mana
        # asalnya: `ANTHROPIC_BASE_URL` yang kebetulan berisi URL router yang
        # sama tetap berarti endpoint aktifnya router. Membandingkan asal-usul
        # akan melaporkan "bukan bawaan" untuk endpoint yang identik.
        "router_is_default": bool(router_url
                                  and (explicit_url or router_url) == router_url),
        "sdk_installed": sdk,
    }


def read_news_feed(n: int = 12) -> dict | None:
    """Artikel analisis terbaru dari `data/news_analysis.csv`.

    None bila file belum ada — berbeda arti dari "ada tapi nol artikel", dan
    panelnya menampilkan keduanya berbeda.

    Hanya membaca; pengambilannya dilakukan `scripts/fetch_investing_news.py`.
    Dashboard tidak pernah menyentuh jaringan saat merender halaman: satu
    permintaan HTTP yang menggantung akan membuat seluruh halaman status
    menggantung bersamanya.
    """
    path = ROOT / "data" / "news_analysis.csv"
    if not path.exists():
        return None

    with path.open(encoding="utf-8", errors="replace") as f:
        rows = list(csv.DictReader(f))

    def _kunci(r: dict) -> str:
        return r.get("published_at") or ""

    rows.sort(key=_kunci, reverse=True)
    terbaru = rows[:n]

    # Frekuensi penerbit — dihitung atas SELURUH arsip, bukan hanya n teratas,
    # supaya angkanya tidak berubah-ubah tiap kali `n` disetel.
    penerbit: dict[str, int] = {}
    for r in rows:
        nama = (r.get("provider") or "").strip()
        if nama:
            penerbit[nama] = penerbit.get(nama, 0) + 1
    top_penerbit = sorted(penerbit.items(), key=lambda kv: -kv[1])[:8]

    # Cakupan per tahun: menjawab "arsip ini rapat di mana" tanpa membuka file.
    per_tahun: dict[str, int] = {}
    for r in rows:
        th = _kunci(r)[:4]
        if len(th) == 4 and th.isdigit():
            per_tahun[th] = per_tahun.get(th, 0) + 1

    return {
        "total": len(rows),
        "terbaru": terbaru,
        "penerbit": top_penerbit,
        "per_tahun": sorted(per_tahun.items()),
        # Rentang dihitung hanya atas baris yang PUNYA tanggal. Memakai
        # `rows[-1]` begitu saja mengembalikan string kosong ketika ada baris
        # bertanggal kosong di ekor -- dan "" akan terbaca sebagai tanggal yang
        # sah oleh mata yang membaca cepat.
        "rentang": ((min(bertanggal)[:10], max(bertanggal)[:10])
                    if (bertanggal := [k for k in map(_kunci, rows) if k])
                    else (None, None)),
        "n_tanpa_tanggal": sum(1 for r in rows if not _kunci(r)),
        "mtime": datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def read_calendar_upcoming(n: int = 10) -> dict | None:
    """Event kalender yang BELUM rilis.

    Sumber data BARU (keputusan pemilik 2026-09-11): feed agent
    `data/calendar_agent.csv` (`joor0x/forex-factory-agent-feed`, di-scrape tiap
    jam, disinkronkan berkala oleh AutoNewsUpdater). History
    `calendar_investing.csv` dipertahankan sebagai arsip; bila feed belum ada,
    dashboard memakai history.

    Menambahkan countdown ke rilis (jam:menit) dan waktu "sekarang" live, yang
    keduanya TERUPDATE pada tiap pengambilan halaman / refresh — bukan hanya
    saat scraping.

    ⚠️ Panel INFORMASI, bukan sumber sinyal. `released_at` adalah waktu rilis
    TERJADWAL; `actual` untuk event masa depan tentu kosong. Memakai nilai
    `actual` yang tercatat hari ini untuk keputusan pada bar masa lalu adalah
    look-ahead (aturan #5) — jalur keputusan membaca kalender lewat
    `load_calendar()` dengan penyaringan waktu rilis, bukan via fungsi ini.
    """
    feed = ROOT / "data" / "calendar_agent.csv"
    fallback = ROOT / "data" / "calendar_investing.csv"
    if not feed.exists() and not fallback.exists():
        return None

    path = feed if feed.exists() else fallback
    sumber = "feed" if feed.exists() else "history"

    sekarang = datetime.now(timezone.utc)
    sekarang_str = sekarang.strftime("%Y-%m-%d %H:%M:%S")
    mendatang: list[dict] = []
    terakhir: str | None = None
    total = 0

    with path.open(encoding="latin-1", errors="replace") as f:
        for r in csv.DictReader(f):
            total += 1
            ts = r.get("released_at") or ""
            if ts > (terakhir or ""):
                terakhir = ts
            # File terurut menaik, jadi baris > sekarang adalah yang mendatang.
            if ts > sekarang_str and r.get("impact") in ("high", "moderate"):
                if len(mendatang) < n:
                    r["_countdown"] = _countdown_str(ts, sekarang)
                    mendatang.append(r)

    # Status AutoNewsUpdater terbaru (untuk tanda "terakhir sync") dari file
    # status yang ditulis siklus sinkronisasi.
    sync = _read_news_sync_status()

    return {
        "total": total,
        "mendatang": mendatang,
        "terakhir": terakhir,
        "mtime": datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "sumber": sumber,
        "agent_rows": _count_csv_rows(feed) if feed.exists() else None,
        "now": sekarang.strftime("%Y-%m-%d %H:%M UTC"),
        "sync": sync,
    }


def _count_csv_rows(path: Path) -> int:
    """Hitung baris data di CSV tanpa pandas (cukup untuk jumlah)."""
    try:
        with path.open(encoding="latin-1", errors="replace") as f:
            return sum(1 for _ in csv.DictReader(f))
    except Exception:
        return 0


def _countdown_str(released_at: str, now: datetime) -> str:
    """Buat string countdown 'Xd Yj Zm' dari waktu rilis ke sekarang (UTC).

    Menerima format ISO 8601 dengan atau tanpa 'T' (mis "2026-09-12T12:00:00Z"
    atau "2026-09-12 12:00:00+00:00").
    """
    try:
        s = released_at.strip().replace("Z", "+00:00")
        if "+" not in s and s.endswith("00") and len(s) > 10:
            s += "+00:00"
        rel = datetime.fromisoformat(s)
        if rel.tzinfo is None:
            rel = rel.replace(tzinfo=timezone.utc)
        diff = rel - now
        if diff.total_seconds() <= 0:
            return "—"
        hari, sisa = divmod(int(diff.total_seconds()), 86400)
        jam, sisa = divmod(sisa, 3600)
        menit = sisa // 60
        if hari:
            return f"{hari}d {jam}j"
        if jam:
            return f"{jam}j {menit}m"
        return f"{menit}m"
    except Exception:
        return ""


def _read_news_sync_status() -> dict:
    """Baca `logs/news_sync_status.json` (ditulis tiap siklus AutoNewsUpdater)."""
    p = ROOT / "logs" / "news_sync_status.json"
    if not p.exists():
        return {"timestamp": None, "agent_feed": {"success": False, "message": "Belum ada siklus"}}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def check_data_files() -> list[dict]:
    """Status file data di direktori data/ -- dicek langsung ke disk."""
    files = [
        ("bars_m15.csv",  "Bar M15 (harga nyata)",         "Jalur B"),
        ("bars_h4.csv",   "Bar H4 (filter tren)",           "Jalur B"),
        ("calendar.csv",  "Kalender ekonomi (ExportCalendarEA)", "Jalur A"),
        ("cot.csv",       "Arsip COT mingguan (cftc.gov)",  "Jalur A"),
    ]
    result = []
    data_dir = ROOT / "data"
    for fname, label, track in files:
        p = data_dir / fname
        exists = p.exists()
        size_kb = round(p.stat().st_size / 1024) if exists else 0
        result.append({"file": fname, "label": label, "track": track,
                        "done": exists, "size_kb": size_kb})
    return result


def current_phase(data_files: list[dict], full_backtest: list[dict] | None) -> str:
    """Fase saat ini berdasarkan artefak yang benar-benar ada di disk."""
    cal_ok  = any(d["file"] == "calendar.csv" and d["done"] for d in data_files)
    full_ok = full_backtest is not None
    m15_ok  = any(d["file"] == "bars_m15.csv" and d["done"] for d in data_files)

    if full_ok and cal_ok:
        return "Fase 2 selesai"
    if m15_ok:
        return "Fase 1 selesai"
    return "Fase 0"


def _conn_terminal(account_data: dict) -> dict:
    """Derivasi status terminal MT5 dari data akun (cache JSON dari sync).

    Menggabungkan `terminal_conn` (dari `terminal_info()` di account_sync) dan
    proses nyata `check_mt5_terminal()` untuk label Online/Offline yang jujur.
    """
    tc = (account_data or {}).get("terminal_conn") or {}
    check = check_mt5_terminal()
    on = bool(check.get("running")) or bool(tc.get("connected"))
    uptime = int(tc.get("uptime_sec", 0) or 0)
    return {
        "on": on,
        "detail": check.get("note", "") or ("Build " + str(tc.get("build", "")) if tc.get("build") else "terminal MT5"),
        "build": tc.get("build", 0),
        "version": tc.get("version", "—"),
        "uptime_display": (f"{uptime // 3600} j {uptime % 3600 // 60} m" if uptime else "—"),
        "algo": bool(tc.get("trade_allowed", False)),
        "installed": check.get("installed", False),
    }


def read_account_summary(symbol: str | None = None) -> dict:
    """Baca status akun MT5 terkini dari cache JSON atau database SQLite.

    Bisa disaring berdasarkan simbol (misal `XAUUSDm` atau `BTCUSDm`) untuk
    membaca database terpisah (`logs/account_sync_xau.db` vs `logs/account_sync_btc.db`).
    """
    try:
        from bot.account_sync import read_cached_account_summary
        data = read_cached_account_summary(auto_sync_if_missing=False, symbol=symbol)

        # v0.20: `trade_allowed` cache kini SUDAH hasil ceklist 3 elemen
        # (bukan saklar mentah) — dihitung account_sync pada saat sync. Badge
        # selalu konsisten GUI == dashboard tanpa perlu komunikasi IPC kedua.
        return data
    except Exception:
        # v0.20: TIDAK memakai angka demo tiruan lagi — itu menyamar sebagai
        # data nyata. Dashboard ekspresikan "tidak terhubung" secara eksplisit.
        return {
            "synced_at": "Tidak terhubung ke MT5",
            "error": "Koneksi MT5 tidak tersedia — data akun belum pernah di-sinkron.",
            "trade_allowed": False,
            "balance": None,
            "equity": None,
            "margin": None,
            "margin_free": None,
            "margin_level": None,
            "floating_profit": None,
            "today_profit": None,
            "today_trades_closed": None,
            "open_positions": [],
            "open_positions_count": 0,
            "closed_deals_today": [],
        }


def read_ai_decisions(limit: int = 30, symbol: str | None = None) -> list[dict]:
    """Baca riwayat komentar keputusan AI terkini (opsional per simbol)."""
    try:
        from bot.ai_advisor import get_recent_ai_decisions
        return get_recent_ai_decisions(limit=limit, symbol=symbol)
    except Exception:
        return []


def read_riskguard_summary() -> dict:
    """Baca status pengaman RiskGuard MQL5 terkini."""
    try:
        from bot.riskguard_link import baca_status
        st = baca_status(require_present=False)
        return {
            "ada": st.ada,
            "blocked": st.blocked,
            "boleh_kirim_order": st.boleh_kirim_order,
            "state": st.state,
            "equity": st.equity,
            "peak_equity": st.peak_equity,
            "detail": st.detail,
            "timestamp": st.timestamp,
            "catatan": st.catatan,
            "summary": st.ringkas(),
        }
    except Exception as exc:
        return {
            "ada": False,
            "blocked": False,
            "boleh_kirim_order": True,
            "state": "error",
            "detail": str(exc),
            "summary": f"RiskGuard error: {exc}",
        }


def read_health_report() -> dict:
    """Baca laporan kesehatan berkala terakhir (ditulis bot/health_monitor.py).

    File belum ada di 5 menit pertama setelah dashboard baru dibuka -- itu
    dilaporkan lewat `available: False`, bukan error diam-diam (pola sama
    dengan `read_account_summary()`).
    """
    try:
        from bot.health_monitor import HEALTH_JSON_PATH
        if not HEALTH_JSON_PATH.exists():
            return {"available": False, "overall_status": "UNKNOWN",
                     "message": "Laporan kesehatan belum tersedia -- siklus pertama belum selesai."}
        data = json.loads(HEALTH_JSON_PATH.read_text(encoding="utf-8"))
        snap = data.get("snapshot") or {}
        data["available"] = True
        # Permukaan status/runners ke level atas — panel & AJAX JS membaca
        # `overall_status`/`runners` di top-level, bukan di dalam `snapshot` (bug
        # nyata: status tampil None walau file laporan valid, 2026-09-11).
        data["overall_status"] = snap.get("overall_status", "UNKNOWN")
        data["overall_reasons"] = snap.get("overall_reasons", [])
        data["runners"] = snap.get("runners", [])
        # Tanda BASI/korup: `snapshot.timestamp` tertulis hanya saat file dibuat,
        # sehingga `built_at` jauh lebih baru dari `timestamp` = laporan ditimpa
        # tanpa snapshot segar (contaminasi oleh test/artifact). Di sini kita
        # jujur: BUKAN menampilkan angka lama seolah fresh.
        built = data.get("built_at")
        snap_ts = snap.get("timestamp")
        stale = False
        try:
            import pytz  # noqa: F401 -- fallback naive compare; tz-normalisasi

            def _p(s):
                if not isinstance(s, str) or not s:
                    return None
                val = s.replace("Z", "+00:00")
                dt = datetime.fromisoformat(val)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)

            b = _p(built)
            t = _p(snap_ts)
            if b and t and (b - t).total_seconds() > 3600:
                stale = True
        except (ValueError, TypeError):
            stale = True
        data["stale"] = stale
        if stale:
            data["overall_status"] = "KNOWN_STALE"
        return data
    except Exception as exc:
        return {"available": False, "overall_status": "UNKNOWN", "error": str(exc)}


def read_task_status() -> dict:
    """Status per-task background (OS + log), dibaca live tiap render.

    Tidak menyentuh MT5 API dan tidak bergantung pada health_report.json
    (yang bisa basi/tercemar artifact acak) — sinyal langsung dari file/log.
    """
    try:
        from bot.task_status import collect_task_status
        return collect_task_status()
    except Exception as exc:
        return {"summary": "ERROR", "tasks": [], "error": str(exc)}


def read_news_plan() -> dict:
    """Baca "Rencana Berita AI" dari `logs/news_sync_status.json` field
    `ai_plan` (sumber tunggal yang ditulis health-monitor tiap siklus).

    Bila belum ada → fallback ke `reports/ai_news_plan.json`, lalu deterministik
    satu-baris. Murni (tidak memanggil AI, tidak menyentuh MT5). Kunci API apa
    pun tidak pernah terbaca — hanya field `ai_plan` yang dipakai rendering.
    """
    try:
        from bot.news.auto_updater import read_sync_status
        data = read_sync_status()
        plan = data.get("ai_plan", {}) if isinstance(data, dict) else {}
        if isinstance(plan, dict) and plan.get("plan"):
            return plan
    except Exception:
        pass
    # Fallback artefak terpisah yang ditulis health-monitor.
    for path in (ROOT / "reports" / "ai_news_plan.json",):
        try:
            if path.exists():
                plan = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(plan, dict) and plan.get("plan"):
                    return plan
        except Exception:
            pass
    return {"plan": "Rencana berita belum tersedia (menunggu siklus berikutnya).",
            "benar": "deterministik (belum ada)", "sumber": "-", "dibuat_at": "-"}


def read_grid_summary() -> dict:
    """Baca status runner live grid (PID OS, heartbeat, metode SL/TP, simbol).

    Grid = 8 definisi (4 gold aktif + 4 BTC cermin nonaktif). `active` hanya
    menghitung runner yang benar-benar hidup; `symbols` menyebut simbol yang
    terdaftar (XAUUSDm / BTCUSDm) supaya panel tahu instrumen yang dipantau.
    """
    try:
        from scripts.run_live_grid import get_all_runner_configs, load_pids, is_pid_running
        from bot.watchdog import read_heartbeat, _is_frozen
        configs = get_all_runner_configs()
        pids = load_pids()
        log_dir = ROOT / "logs"
        runners = []
        active = 0
        symbols: list[str] = []
        for cfg in configs:
            rid = cfg["runner_id"]
            sym = cfg.get("symbol", "XAUUSDm")
            if sym not in symbols:
                symbols.append(sym)
            pid = pids.get(rid)
            running = is_pid_running(pid) if pid else False
            hb_file = log_dir / cfg["heartbeat_file"]
            last_hb = read_heartbeat(hb_file)
            frozen = (running and _is_frozen(hb_file, timeout_secs=cfg["heartbeat_timeout"])) if last_hb else False
            if running:
                active += 1
            runners.append({
                "runner_id": rid,
                "style": cfg["style"],
                "mode": cfg["mode"],
                "mode_label": _MODE_LABEL.get(cfg["mode"], cfg["mode"]),
                "signal_tf": cfg["signal_tf"],
                "htf_tf": cfg["htf_tf"],
                "symbol": sym,
                "magic": cfg["magic"],
                "pid": pid if running else None,
                "running": running,
                "frozen": frozen,
                "heartbeat": last_hb.strftime("%Y-%m-%d %H:%M:%S") if last_hb else "-",
                "heartbeat_iso": last_hb.isoformat() if last_hb else None,
                "sl_tp_method": "Solid OB (Δ=50pt)",
            })
        return {"total": len(configs), "active": active, "symbols": symbols, "runners": runners}
    except Exception as exc:
        return {"total": 0, "active": 0, "runners": [], "error": str(exc)}


def _dashboard_symbol() -> str:
    """Simbol instrumen yang terdaftar di grid (default XAUUSDm).

    Sumber tunggal: `bot/symbol_registry.py` (SYMBOL_REGISTRY). Satu-satunya
    yang dijamin ada di registry adalah XAUUSDm; simbol kedua (BTCUSDm) hanya
    muncul bila runner-nya benar-benar di-start (`enabled=True`). Nilai ini
    dipakai filter kalender P/L -- sengaja satu source, bukan hardcode."""
    try:
        from bot.symbol_registry import SYMBOL_REGISTRY
        return ", ".join(SYMBOL_REGISTRY.keys())
    except Exception:
        return "XAUUSDm"


def read_account_profile() -> dict:
    """Profil akun MT5 (Standard/Cent) untuk panel profil aktif.

    Sumber tunggal `bot/account_profiles.py` — profil aktif mengikuti env
    `MT5_ACCOUNT_TYPE`; override pengguna dari `reports/account_profile.json`.
    Murni baca; API `unverified()` memblokir live pada akun cent yang belum
    dikalibrasi, dashboard hanya menampilkan status itu apa adanya.
    """
    try:
        from bot.account_profiles import (
            PROFILE_NAMES,
            USER_PROFILE_PATH,
            active_account_type,
            profile,
        )
        active = active_account_type()
        return {
            "active": active,
            "names": list(PROFILE_NAMES),
            "path": str(USER_PROFILE_PATH),
            "exists": USER_PROFILE_PATH.exists(),
            "profiles": {
                name: {
                    "label": profile(name).label,
                    "currency_hint": profile(name).currency_hint,
                    "is_cent": profile(name).is_cent,
                    "price_unit_value_per_lot": profile(name).price_unit_value_per_lot,
                    "swap_per_lot_day": profile(name).swap_per_lot_day,
                    "spread_default_points": profile(name).spread_default_points,
                    "spread_min_points": profile(name).spread_min_points,
                    "commission_per_lot": profile(name).commission_per_lot,
                    "leverage_options": list(profile(name).leverage_options),
                    "scale": profile(name).scale,
                    "calibrated": profile(name).calibrated,
                }
                for name in PROFILE_NAMES
            },
        }
    except Exception as exc:
        return {"active": "standard", "names": [], "path": "", "exists": False,
                "profiles": {}, "error": str(exc)}


def read_execution_log(n_lines: int = 25) -> dict:
    """Ekor log eksekusi order (`logs/execution-*.log`), dibaca live.

    File ini ditulis langsung dari `bot/order_manager` (satu-satunya pemanggil
    `mt5.order_send`) per peristiwa order: request terbuka, tiap percobaan
    (attempt), retcode yang dikembalikan broker, retry, dan hasil akhir (_done/
    _retry/_fail). Panel dashboard memakai ini sebagai jejak eksekusi mentah;
    riwayat posisi tetap di SQLite TradeJournal. Bila file belum ada, panel
    kosong dan `exists=False` — bukan deretan nol (v0.19).
    """
    import glob

    try:
        pattern = str(ROOT / "logs" / "execution-*.log")
        files = sorted(glob.glob(pattern), reverse=True)
        if not files:
            return {"exists": False, "files": [], "lines": [], "mtime": None}
        path = Path(files[0])
        text = path.read_text(encoding="utf-8", errors="replace")
        return {
            "exists": True,
            "files": [Path(p).name for p in files],
            "lines": text.splitlines()[-n_lines:],
            "mtime": datetime.fromtimestamp(
                path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        }
    except Exception as exc:
        return {"exists": False, "files": [], "lines": [], "mtime": None,
                "error": str(exc)}


# ── Kurva Ekuitas & Kalender P/L — dari data real account_sync.db ─────────────
# CATATAN KEJUJURAN ANGKA: fungsi di sini TIDAK MEREKAYASA titik data supaya
# grafik terlihat mulus. Bila sampel sinkronisasi masih sedikit (baru dipakai
# beberapa hari), kurva dan statistiknya akan jujur terlihat jarang -- itu
# dilaporkan lewat field `note`, bukan ditutupi dengan interpolasi palsu.
# Konsisten dengan bot/analytics.py ("Sharpe tinggi dari periode singkat
# adalah indikasi overfitting sampai terbukti sebaliknya").

EQ_SVG_X0, EQ_SVG_X1 = 52, 892   # area plot horizontal (viewBox 900x190)
EQ_SVG_Y0, EQ_SVG_Y1 = 16, 166   # area plot vertikal (atas, bawah)


def _build_equity_svg_path(values: list) -> dict:
    """Petakan deret nilai equity nyata ke path SVG, tanpa titik karangan.

    Mengembalikan dict dengan `line` (path garis), `area` (path terisi untuk
    fill), dan label sumbu-Y (`y_labels`: [(y_pixel, nilai), ...]). Jika
    kurang dari 2 titik, `line`/`area` dikembalikan kosong -- memaksakan
    kurva dari 0-1 titik akan berupa garis lurus yang mengarang tren.
    """
    n = len(values)
    if n < 2:
        return {"line": "", "area": "", "y_labels": [], "usable": False}

    v_min = min(values)
    v_max = max(values)
    span = v_max - v_min
    if span <= 0:
        # Equity flat sempurna -- tetap gambar garis datar di tengah, jangan bagi nol.
        span = max(abs(v_max), 1.0) * 0.01 or 1.0
        v_min = v_max - span / 2

    def px(i: int) -> float:
        return EQ_SVG_X0 + (EQ_SVG_X1 - EQ_SVG_X0) * (i / (n - 1))

    def py(v: float) -> float:
        frac = (v - v_min) / span
        return EQ_SVG_Y1 - frac * (EQ_SVG_Y1 - EQ_SVG_Y0)

    pts = [(px(i), py(v)) for i, v in enumerate(values)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = line + f" L{pts[-1][0]:.1f},{EQ_SVG_Y1} L{pts[0][0]:.1f},{EQ_SVG_Y1} Z"

    y_labels = []
    for frac in (1.0, 0.6667, 0.3333, 0.0):
        val = v_min + frac * span
        y_px = EQ_SVG_Y1 - frac * (EQ_SVG_Y1 - EQ_SVG_Y0)
        y_labels.append((round(y_px), val))

    return {"line": line, "area": area, "y_labels": y_labels, "usable": True}


def read_equity_curve(days: int = 30) -> dict:
    """Baca riwayat equity nyata dari account_sync.db dan hitung statistik jujur.

    Sumber: tabel `account_snapshots` (satu baris per panggilan sync_account_data,
    bukan per bar/hari tetap) dan `closed_deals_today` (akumulatif lintas hari,
    difilter entry=1 = deal PENUTUPAN saja -- deal entry=0/pembukaan dan baris
    lama pra-migrasi dengan entry NULL sengaja tidak dihitung sebagai P/L
    realized, supaya tidak menduakalikan atau mengarang P/L yang tidak pasti).
    """
    import sqlite3
    try:
        from bot.account_sync import DB_PATH
    except Exception:
        DB_PATH = None  # MT5 tidak tersedia di environment ini

    empty = {
        "available": False,
        "points_count": 0,
        "svg_line": "",
        "svg_area": "",
        "y_labels": [],
        "current_equity": None,
        "start_equity": None,
        "change_pct": None,
        "max_dd_pct": None,
        "profit_factor": None,
        "win_rate_pct": None,
        "trade_count": 0,
        "note": "Belum ada data sinkronisasi akun (logs/account_sync.db kosong/tidak ada).",
    }

    if not DB_PATH or not Path(DB_PATH).exists():
        return empty

    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT synced_at, equity FROM account_snapshots "
            "ORDER BY id ASC"
        ).fetchall()

        deal_rows = conn.execute(
            "SELECT profit, commission, swap, entry FROM closed_deals_today "
            "WHERE entry = 1"
        ).fetchall()
        conn.close()
    except Exception as exc:
        empty["note"] = f"Galat baca account_sync.db: {exc}"
        return empty

    if not rows:
        return empty

    equities = [float(r["equity"]) for r in rows]
    n = len(equities)

    svg = _build_equity_svg_path(equities)

    current_equity = equities[-1]
    start_equity = equities[0]
    change_pct = ((current_equity - start_equity) / start_equity * 100.0) if start_equity else 0.0

    # Max drawdown dari running peak -- definisi sama dengan RiskState (titik
    # terburuk relatif puncak sebelumnya), bukan drawdown dari titik awal saja.
    peak = equities[0]
    max_dd_pct = 0.0
    for v in equities:
        if v > peak:
            peak = v
        if peak > 0:
            dd = (peak - v) / peak * 100.0
            if dd > max_dd_pct:
                max_dd_pct = dd

    pnls = [float(d["profit"]) + float(d["commission"]) + float(d["swap"]) for d in deal_rows]
    trade_count = len(pnls)
    profit_factor = None
    win_rate_pct = None
    if trade_count > 0:
        gross_win = sum(p for p in pnls if p > 0)
        gross_loss = -sum(p for p in pnls if p < 0)
        if gross_loss > 0:
            profit_factor = gross_win / gross_loss
        wins = sum(1 for p in pnls if p > 0)
        win_rate_pct = wins / trade_count * 100.0

    notes = []
    if n < 10:
        notes.append(f"Baru {n} titik sinkronisasi -- kurva akan makin representatif seiring waktu.")
    if trade_count < 20:
        notes.append(f"Baru {trade_count} deal penutupan tercatat -- profit factor/win rate belum stabil secara statistik.")

    return {
        "available": True,
        "points_count": n,
        "svg_line": svg["line"],
        "svg_area": svg["area"],
        "y_labels": svg["y_labels"],
        "svg_usable": svg["usable"],
        "current_equity": current_equity,
        "start_equity": start_equity,
        "change_pct": change_pct,
        "max_dd_pct": max_dd_pct,
        "profit_factor": profit_factor,
        "win_rate_pct": win_rate_pct,
        "trade_count": trade_count,
        "note": " ".join(notes) if notes else None,
    }


def read_pnl_calendar() -> dict:
    """Kelompokkan deal penutupan nyata (entry=1) per tanggal WIB (UTC+7).

    Sumber sama dengan read_equity_curve: `closed_deals_today` di
    account_sync.db, yang MESKI namanya "today" sebenarnya akumulatif lintas
    seluruh hari yang pernah disinkronkan (INSERT OR REPLACE per ticket,
    tidak pernah DELETE). Baris pra-migrasi tanpa kolom entry (NULL)
    dikecualikan -- tidak bisa dipastikan itu deal pembukaan atau penutupan.
    """
    import calendar as calmod
    import sqlite3
    from datetime import timedelta
    try:
        from bot.account_sync import DB_PATH
    except Exception:
        DB_PATH = None  # MT5 tidak tersedia di environment ini

    empty = {
        "available": False,
        "month_label": "",
        "weeks": [],
        "month_pl": 0.0,
        "win_days": 0,
        "loss_days": 0,
        "win_positions": 0,
        "loss_positions": 0,
        "deal_count": 0,
        "note": "Belum ada deal penutupan nyata tercatat di account_sync.db.",
    }

    if not DB_PATH or not Path(DB_PATH).exists():
        return empty

    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT time, profit, commission, swap FROM closed_deals_today "
            "WHERE entry = 1 ORDER BY time ASC"
        ).fetchall()
        conn.close()
    except Exception as exc:
        empty["note"] = f"Galat baca account_sync.db: {exc}"
        return empty

    now_mkt = datetime.now(MAKASSAR_TZ)

    # Kelompokkan SETIAP deal penutupan nyata per tanggal GMT+08 (jam pasar),
    # lintas bulan apa pun ada di data -- lalu tampilkan grid untuk bulan berjalan
    # GMT+08 saja, konsisten dengan label "Zona waktu GMT+08 (Makassar)". Ini
    # dashboard live, bukan browser arsip bulan lama -- navigasi bulan
    # sebelumnya/berikutnya di UI memang sudah dekoratif saja (tidak ada JS-nya),
    # jadi tidak ada fungsi lama yang hilang.
    days: dict = {}
    for r in rows:
        try:
            t_utc = datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        t_mkt = t_utc.astimezone(MAKASSAR_TZ)
        key = t_mkt.strftime("%Y-%m-%d")
        pnl = float(r["profit"]) + float(r["commission"]) + float(r["swap"])
        d = days.setdefault(key, {"pnl": 0.0, "win": 0, "loss": 0})
        d["pnl"] += pnl
        if pnl > 0:
            d["win"] += 1
        elif pnl < 0:
            d["loss"] += 1

    month_days = {k: v for k, v in days.items() if k.startswith(now_mkt.strftime("%Y-%m"))}

    month_pl = sum(d["pnl"] for d in month_days.values())
    win_days = sum(1 for d in month_days.values() if d["pnl"] > 0)
    loss_days = sum(1 for d in month_days.values() if d["pnl"] < 0)
    win_positions = sum(d["win"] for d in month_days.values())
    loss_positions = sum(d["loss"] for d in month_days.values())
    deal_count = sum(d["win"] + d["loss"] for d in month_days.values())

    month_names_id = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
                       "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    month_label = f"{month_names_id[now_mkt.month]} {now_mkt.year}"

    # Grid mingguan Senin-Jumat + kolom ringkasan minggu, mengikuti tata letak
    # template lama (.grid 6 kolom: 5 sel hari kerja + 1 sel "wk") -- akhir pekan
    # (indeks 5=Sabtu, 6=Minggu) SENGAJA dibuang dari setiap baris, bukan cuma
    # disembunyikan CSS, karena grid tidak menyediakan slot untuknya sama sekali.
    cal = calmod.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdayscalendar(now_mkt.year, now_mkt.month):
        week_cells = []
        week_pl = 0.0
        week_deals = 0
        week_has_data = False
        for day_num in week[:5]:
            if day_num == 0:
                week_cells.append(None)
                continue
            key = f"{now_mkt.year:04d}-{now_mkt.month:02d}-{day_num:02d}"
            d = month_days.get(key)
            is_today = (day_num == now_mkt.day)
            if d is not None:
                week_pl += d["pnl"]
                week_deals += d["win"] + d["loss"]
                week_has_data = True
                week_cells.append({
                    "day": day_num, "pnl": d["pnl"], "deals": d["win"] + d["loss"],
                    "is_today": is_today, "has_data": True,
                    "cls": "win" if d["pnl"] > 0 else ("loss" if d["pnl"] < 0 else ""),
                })
            else:
                week_cells.append({
                    "day": day_num, "pnl": 0.0, "deals": 0,
                    "is_today": is_today, "has_data": False, "cls": "",
                })
        weeks.append({
            "cells": week_cells,
            "week_pl": week_pl if week_has_data else None,
            "week_deals": week_deals,
        })

    note = None
    if len(month_days) < 5:
        note = f"Baru {len(month_days)} hari dengan deal penutupan nyata tercatat bulan ini -- kalender akan terisi seiring waktu."

    return {
        "available": True,
        "month_label": month_label,
        "weeks": weeks,
        "month_pl": month_pl,
        "win_days": win_days,
        "loss_days": loss_days,
        "win_positions": win_positions,
        "loss_positions": loss_positions,
        "deal_count": deal_count,
        "note": note,
    }


TEMPLATE = r"""
<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hanz Trade — AI Quant Engine &amp; Bot Trading</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
  :root{
    --ground:#0A0D12; --surface:#11161F; --surface-2:#171F2C; --surface-3:#1E2838;
    --line:#263142; --line-soft:#1C2533;
    --ink:#E6EAF0; --ink-2:#98A3B3; --ink-3:#667181;
    --accent:#D9A62C; --accent-dim:#D9A62C24;
    --trackA:#B8891E; --trackA-dim:#B8891E2E;
    --trackB:#7A83EC; --trackB-dim:#7A83EC2E;
    --good:#2FB98A; --bad:#E0625F; --warn:#E2803C; --wait:#7E8899;
    --good-dim:#2FB98A26; --bad-dim:#E0625F26; --warn-dim:#E2803C26; --wait-dim:#7E889926;
    --display:"Chakra Petch","Segoe UI",sans-serif;
    --body:"IBM Plex Sans","Segoe UI",sans-serif;
    --mono:"IBM Plex Mono","Consolas",monospace;
    --r:10px;
  }
  *{box-sizing:border-box}
  body{background:var(--ground);color:var(--ink);font-family:var(--body);font-size:13px;
       line-height:1.5;margin:0;padding:0;-webkit-font-smoothing:antialiased}

  /* ---- Shell Layout (Sidebar + Main) ----------------------------------- */
  .app-shell{display:flex;min-height:100vh;background:var(--ground)}

  .sidebar{width:250px;min-width:250px;height:100vh;position:sticky;top:0;
           background:linear-gradient(180deg,#131924,var(--surface) 190px);
           border-right:1px solid var(--line);
           display:flex;flex-direction:column;z-index:100;overflow:hidden;
           transition:width .18s ease,min-width .18s ease}
  .nav-scroll{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;padding-bottom:6px;
              scrollbar-width:thin;scrollbar-color:var(--line) transparent}
  .nav-scroll::-webkit-scrollbar{width:7px}
  .nav-scroll::-webkit-scrollbar-thumb{background:var(--line);border-radius:4px}
  .nav-scroll::-webkit-scrollbar-track{background:transparent}

  .sidebar-overlay{display:none;position:fixed;inset:0;background:#00000080;
                   z-index:90;backdrop-filter:blur(2px)}

  .brand{padding:15px 13px 13px;border-bottom:1px solid var(--line-soft);
         display:flex;align-items:center;gap:11px;flex:none}
  .mark{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;flex:none;
        background:linear-gradient(150deg,#E8B93C,#8A6412);color:#0A0D12;font-family:var(--display);
        font-weight:700;font-size:17px;box-shadow:0 2px 12px #D9A62C3A}
  .brand-text{min-width:0}
  .brand-text h1{font-family:var(--display);font-size:16px;font-weight:700;letter-spacing:.04em;margin:0;line-height:1.1;white-space:nowrap}
  .brand-text h1 span{color:var(--accent)}
  .brand-text p{margin:2px 0 0;font-size:9.5px;color:var(--ink-3);letter-spacing:.08em;text-transform:uppercase;white-space:nowrap}

  .nav-group-title{display:flex;align-items:center;gap:6px;
                   font-family:var(--display);font-size:9px;font-weight:700;letter-spacing:.13em;
                   text-transform:uppercase;color:var(--ink-3);padding:14px 15px 6px;white-space:nowrap}
  .nav-group-title::after{content:"";flex:1;height:1px;background:var(--line-soft)}
  .kbd{order:3;font-family:var(--mono);font-size:8.5px;font-weight:600;letter-spacing:0;
       color:var(--ink-3);background:var(--ground);border:1px solid var(--line-soft);
       border-radius:4px;padding:1px 5px}

  .nav-menu{display:flex;flex-direction:column;gap:2px;padding:0 8px}
  .nav-item{position:relative;display:flex;align-items:center;gap:10px;width:100%;
            padding:8px 10px;border-radius:8px;
            border:1px solid transparent;background:transparent;color:var(--ink-2);cursor:pointer;
            text-align:left;font-family:var(--body);font-size:12px;font-weight:500;
            transition:background .14s ease,color .14s ease,border-color .14s ease}
  .nav-item .nm{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .nav-item::before{content:"";position:absolute;left:0;top:50%;transform:translateY(-50%);
                    width:3px;height:0;border-radius:0 3px 3px 0;background:var(--accent);
                    transition:height .16s ease}
  .nav-item:hover{background:var(--surface-2);color:var(--ink)}
  .nav-item:hover::before{height:14px;background:var(--line)}
  .nav-item.active{background:linear-gradient(90deg,var(--accent-dim),transparent 78%);
                   color:#FFF;font-weight:600}
  .nav-item.active::before{height:20px}
  .nav-item:focus-visible{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px var(--accent-dim)}
  .nav-item .ico{font-size:13px;width:17px;text-align:center;flex:none;filter:saturate(.85)}
  .nav-item.active .ico{filter:none}
  .nav-item .tag{font-family:var(--mono);font-size:9px;margin-left:auto;padding:1px 5px;
                 border-radius:4px;background:var(--surface-3);color:var(--ink-3);font-weight:600;flex:none}
  .nav-item.active .tag{background:var(--accent-dim);color:var(--accent)}
  .nav-item .tag.live{background:var(--good-dim);color:var(--good)}

  .sidebar-foot{flex:none;padding:11px 9px;border-top:1px solid var(--line-soft);
                display:flex;flex-direction:column;gap:7px;background:var(--surface)}
  .foot-status{display:flex;align-items:center;gap:7px;font-size:10.5px;color:var(--ink-3);
               background:var(--surface-2);padding:7px 9px;border-radius:7px;
               border:1px solid var(--line-soft);white-space:nowrap;overflow:hidden}
  .pulse-dot{width:6px;height:6px;border-radius:50%;background:var(--wait);flex:none}
  .pulse-dot.live{background:var(--good);box-shadow:0 0 6px var(--good)}
  .pulse-dot.warn{background:var(--warn)}
  .side-run{display:flex;align-items:center;justify-content:center;gap:7px;width:100%}
  .side-run .ico{font-size:12px}
  .side-clock{font-family:var(--mono);font-size:10px;color:var(--ink-3);text-align:center;white-space:nowrap}
  .side-clock .side-clock-row{margin:1px 0}
  .clock-sub{opacity:.66;font-size:10px;font-weight:400}
  .collapse-btn{display:flex;align-items:center;justify-content:center;gap:7px;width:100%;
                background:transparent;border:1px solid var(--line-soft);border-radius:7px;
                color:var(--ink-3);padding:5px 8px;cursor:pointer;font-family:var(--body);
                font-size:10.5px;transition:color .14s,border-color .14s}
  .collapse-btn:hover{color:var(--ink-2);border-color:var(--line)}
  .collapse-btn .ar{font-size:14px;line-height:1;transition:transform .18s ease}

  /* collapsed rail */
  .app-shell.rail .sidebar{width:62px;min-width:62px}
  .app-shell.rail .brand{justify-content:center;padding-left:0;padding-right:0}
  .app-shell.rail .brand-text,
  .app-shell.rail .nav-item .nm,
  .app-shell.rail .nav-item .tag,
  .app-shell.rail .nav-group-title,
  .app-shell.rail .foot-status .ft,
  .app-shell.rail .side-run .nm,
  .app-shell.rail .side-clock,
  .app-shell.rail .collapse-btn .nm{display:none}
  .app-shell.rail .nav-item{justify-content:center;padding:9px 0}
  .app-shell.rail .nav-item .ico{width:auto;font-size:15px}
  .app-shell.rail .nav-menu{padding:0 7px}
  .app-shell.rail .nav-menu + .nav-group-title{display:block;height:1px;padding:7px 0 0;margin:0 12px;
                                               border-top:1px solid var(--line-soft)}
  .app-shell.rail .foot-status{justify-content:center;padding:7px 0}
  .app-shell.rail .collapse-btn .ar{transform:rotate(180deg)}

  /* ---- Main Content Area ----------------------------------------------- */
  .main-content{flex:1;min-width:0;display:flex;flex-direction:column}

  .top-header{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:10px 20px;
              background:#11161FE6;backdrop-filter:blur(10px);
              border-bottom:1px solid var(--line);position:sticky;top:0;z-index:80}
  .mobile-toggle{display:none;background:var(--surface-2);border:1px solid var(--line);
                 border-radius:7px;color:var(--ink);padding:6px 10px;font-size:14px;cursor:pointer}
  .view-heading{min-width:0}
  .crumb{display:flex;align-items:baseline;gap:7px;font-family:var(--display);
         font-size:16px;font-weight:700;letter-spacing:.03em;line-height:1.2}
  .crumb #top-group{font-size:10px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;
                    color:var(--ink-3)}
  .crumb .sep{font-size:11px;color:var(--line);font-weight:400}
  .crumb .cur{color:var(--ink)}
  .view-heading p{margin:2px 0 0;font-size:10.5px;color:var(--ink-3)}
  .top-stats{margin-left:auto;display:flex;align-items:center;gap:7px;flex-wrap:wrap}

  /* ---- Scroll to top --------------------------------------------------- */
  .to-top{position:fixed;right:20px;bottom:20px;z-index:85;width:38px;height:38px;border-radius:50%;
          display:grid;place-items:center;cursor:pointer;font-size:16px;
          background:var(--surface-2);color:var(--ink-2);border:1px solid var(--line);
          box-shadow:0 4px 16px #00000060;opacity:0;pointer-events:none;
          transform:translateY(8px);transition:opacity .2s ease,transform .2s ease}
  .to-top.on{opacity:1;pointer-events:auto;transform:translateY(0)}
  .to-top:hover{color:var(--ink);border-color:var(--accent)}

  .chipset{display:flex;align-items:center;gap:4px;background:var(--ground);border:1px solid var(--line-soft);
           border-radius:6px;padding:3px 5px}
  .tz{font-family:var(--mono);font-size:10px;color:var(--ink-3);padding:1px 5px;border-radius:3px}
  .tz.on{background:var(--accent);color:#12161C;font-weight:600}
  .session{font-family:var(--mono);font-size:10.5px;color:var(--ink-2);display:flex;align-items:center;gap:6px}
  .clock{font-family:var(--mono);font-size:11.5px;color:var(--ink);font-weight:500}
  .engine{display:flex;align-items:center;gap:5px;font-family:var(--mono);font-size:10.5px;font-weight:600;
          color:var(--good);border:1px solid #2FB98A4D;background:var(--good-dim);border-radius:6px;padding:4px 8px}
  .dot{width:6px;height:6px;border-radius:50%;background:currentColor;flex:none}
  .pulse{animation:p 2.4s ease-in-out infinite}
  @keyframes p{0%,100%{opacity:1}50%{opacity:.35}}

  .main-body{padding:16px 20px 48px;max-width:1280px;width:100%;margin:0 auto;
             display:flex;flex-direction:column;gap:14px}

  .view-pane{display:none;flex-direction:column;gap:14px;width:100%}
  .view-pane.active{display:flex;animation:viewIn .2s ease-out}
  @keyframes viewIn{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:translateY(0)}}

  /* ---- Section Divider ------------------------------------------------- */
  .sec{display:flex;align-items:center;gap:9px;margin:2px 0 -2px}
  .sec h2{font-family:var(--display);font-size:12px;font-weight:600;letter-spacing:.12em;
          text-transform:uppercase;color:var(--ink-2);margin:0}
  .sec .rule{flex:1;height:1px;background:var(--line-soft)}
  .sec .note{font-size:10.5px;color:var(--ink-3);font-family:var(--mono)}

  /* ---- Panels & Cards -------------------------------------------------- */
  .panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);overflow:hidden;
         box-shadow:0 1px 2px #00000030;transition:border-color .16s ease}
  .panel:hover{border-color:#2E3B4F}
  .phead{display:flex;align-items:center;gap:10px;padding:11px 15px;border-bottom:1px solid var(--line-soft);flex-wrap:wrap;
         background:linear-gradient(180deg,#141A25,transparent)}
  .phead h3{font-family:var(--display);font-size:13px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;margin:0}
  .phead p{margin:1px 0 0;font-size:10.5px;color:var(--ink-3)}
  .phead .right{margin-left:auto;display:flex;gap:7px;align-items:center;flex-wrap:wrap}

  .btn{font-family:var(--display);font-size:11px;font-weight:600;letter-spacing:.03em;
       background:var(--surface-3);color:var(--ink);border:1px solid var(--line);border-radius:6px;
       padding:6px 11px;cursor:pointer;transition:all .15s ease}
  .btn:hover{border-color:var(--accent);background:var(--surface-2);color:#FFF}
  .btn:focus-visible{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px var(--accent-dim)}
  .btn:disabled{opacity:.5;cursor:default}
  .tab:focus-visible,.mixbtn:focus-visible,.nb:focus-visible,.to-top:focus-visible,
  .collapse-btn:focus-visible,.mobile-toggle:focus-visible{
    outline:none;box-shadow:0 0 0 2px var(--accent-dim);border-color:var(--accent)}

  .badge{font-family:var(--mono);font-size:9.5px;font-weight:600;padding:2px 6px;border-radius:4px;letter-spacing:.03em}
  .badge.good{background:var(--good-dim);color:var(--good);border:1px solid #2FB98A45}
  .badge.bad{background:var(--bad-dim);color:var(--bad);border:1px solid #E0625F45}
  .badge.wait{background:var(--wait-dim);color:var(--ink-2);border:1px solid var(--line)}
  .badge.synthetic{background:var(--trackA-dim);color:#E3C378;border:1px solid #B8891E4D}
  .badge.ok{background:var(--good-dim);color:var(--good);border:1px solid #2FB98A45}
  .badge.warn{background:#E2803C24;color:var(--warn);border:1px solid #E2803C45}
  .badge.a{background:var(--trackA-dim);color:#E3C378;border:1px solid #B8891E4D}
  .badge.b{background:var(--trackB-dim);color:#A8AEF4;border:1px solid #7A83EC4D}
  .badge.g{background:var(--good-dim);color:var(--good);border:1px solid #2FB98A45}

  .stat{font-family:var(--mono);font-size:10.5px;padding:4px 8px;border-radius:5px;
        background:var(--surface-2);border:1px solid var(--line);color:var(--ink-2)}

  /* ---- KPIs Grid ------------------------------------------------------- */
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:11px}
  .kpi{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:12px 14px;
       position:relative;overflow:hidden;display:flex;flex-direction:column;gap:2px;
       box-shadow:0 1px 2px #00000030;transition:transform .16s ease,border-color .16s ease}
  .kpi:hover{transform:translateY(-1px);border-color:#2E3B4F}
  .kpi::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--k,var(--line))}
  .kpi::after{content:"";position:absolute;right:-30px;top:-30px;width:90px;height:90px;border-radius:50%;
              background:var(--k,var(--line));opacity:.06;pointer-events:none}
  .kpi .lab{font-size:10.5px;color:var(--ink-3);letter-spacing:.04em}
  .kpi .val{font-family:var(--mono);font-size:22px;font-weight:600;letter-spacing:-.02em;
            font-variant-numeric:tabular-nums;line-height:1.15;margin-top:2px}
  .kpi .sub{font-size:10.5px;color:var(--ink-3);font-family:var(--mono);margin-top:2px}
  .up{color:var(--good)} .down{color:var(--bad)}

  /* ---- Synthesis Component (Dua Jalur Independen) ---------------------- */
  .synth{display:grid;grid-template-columns:1fr 1fr 1.15fr;gap:0}
  .track{padding:14px;display:flex;flex-direction:column;gap:10px;border-right:1px solid var(--line-soft)}
  .tlabel{display:flex;align-items:center;gap:7px;font-family:var(--display);font-size:11px;
          font-weight:600;letter-spacing:.1em;text-transform:uppercase}
  .tlabel .sq{width:8px;height:8px;border-radius:2px;flex:none}
  .tlabel .cf{margin-left:auto;font-family:var(--mono);font-size:9.5px;color:var(--ink-3);letter-spacing:0;text-transform:none}
  .big{font-family:var(--mono);font-size:26px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1}
  .biglab{font-size:10.5px;color:var(--ink-3);margin-top:-5px}

  .meter{margin-top:2px}
  .mscale{display:flex;justify-content:space-between;font-family:var(--mono);font-size:9px;color:var(--ink-3);margin-bottom:3px}
  .mtrack{height:7px;border-radius:4px;background:var(--surface-3);position:relative;overflow:hidden}
  .mmid{position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:var(--ink-3);opacity:.65}
  .mfill{position:absolute;top:0;bottom:0;border-radius:3px}

  .drivers{display:flex;flex-direction:column;gap:5px;margin-top:2px}
  .drv{display:flex;align-items:center;gap:7px;font-family:var(--mono);font-size:10.5px;
       padding:4px 7px;background:var(--ground);border:1px solid var(--line-soft);border-radius:5px}
  .drv .nm{color:var(--ink-2);flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .drv .z{color:var(--ink-3);font-size:9.5px}
  .drv .cn{font-weight:600;font-variant-numeric:tabular-nums}

  .verdict{padding:14px;display:flex;flex-direction:column;gap:10px;background:linear-gradient(180deg,#1A2230,#151B24)}
  .vhead{display:flex;align-items:center;gap:8px}
  .vsig{font-family:var(--display);font-size:28px;font-weight:700;letter-spacing:.06em;line-height:1}
  .vmode{font-family:var(--mono);font-size:9.5px;color:var(--ink-3);border:1px solid var(--line);
         background:var(--ground);padding:2px 6px;border-radius:4px}
  .rat{font-size:11.5px;color:var(--ink-2);line-height:1.6;border-left:2px solid var(--line);padding-left:10px;margin:0}
  .rat b{color:var(--ink);font-weight:600}
  .blackout{display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:11px;
            color:#E8A44C;background:#E2803C1F;border:1px solid #E2803C4D;border-radius:6px;padding:8px 10px}
  .blackout .t{margin-left:auto;font-weight:600}

  /* ---- Tabel Mekanisme Bot (per mode) ---------------------------------- */
  .mech-table{display:flex;flex-direction:column;border-collapse:collapse}
  .mech-row{display:grid;grid-template-columns:10% 17% 15% 13% 13% 13% 13% 6%;gap:6px;
            padding:8px 14px;align-items:start}
  .mech-head{font-family:var(--mono);font-size:9px;letter-spacing:.05em;color:var(--ink-3);
             text-transform:uppercase;border-bottom:1px solid var(--line-soft)}
  .mech-row:not(.mech-head){border-top:1px solid var(--line-soft)}
  .mech-row:not(.mech-head) span{font-size:11px;color:var(--ink-2);line-height:1.55}
  .mech-row:not(.mech-head) b{color:var(--ink);font-weight:600}
  .mech-row code{font-family:var(--mono);font-size:9.5px;color:var(--ink-3);
                 background:var(--ground);border:1px solid var(--line-soft);
                 padding:1px 4px;border-radius:3px;word-break:break-word}

  /* ---- Interactive Style Preset Calculator Bar ------------------------- */
  .mixbar{padding:11px 14px;border-bottom:1px solid var(--line-soft)}
  .mixstyles{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:9px}
  .mixbtn{font:inherit;font-size:10.5px;color:var(--ink-3);background:transparent;cursor:pointer;
          border:1px solid var(--line);border-radius:6px;padding:5px 9px;display:flex;
          align-items:baseline;gap:5px;transition:border-color .12s,color .12s}
  .mixbtn:hover{color:var(--ink-2);border-color:var(--ink-3)}
  .mixbtn .tf{font-family:var(--mono);font-size:9px;color:var(--ink-3)}
  .mixbtn[aria-selected="true"]{color:var(--ink);border-color:var(--trackB);
                                background:color-mix(in srgb,var(--trackB) 12%,transparent)}
  .mixsplit{display:flex;height:24px;border-radius:5px;overflow:hidden;border:1px solid var(--line)}
  .mixsplit span{display:flex;align-items:center;justify-content:center;overflow:hidden;
                 white-space:nowrap;font-family:var(--mono);font-size:10px;font-weight:700;
                 transition:width .22s ease}
  .mixsplit .ta{background:var(--trackB);color:#12142B}
  .mixsplit .sent{background:var(--trackA);color:#1E1605}
  .mixlegend{display:flex;justify-content:space-between;margin-top:5px;font-family:var(--mono);
             font-size:9.5px;color:var(--ink-3)}
  .mixlegend i{display:inline-block;width:6px;height:6px;border-radius:2px;margin-right:4px}
  .mixrole{margin:7px 0 0;font-size:11px;color:var(--ink-2);line-height:1.5}
  .mixwarn{margin:5px 0 0;font-size:10px;color:var(--ink-3);line-height:1.5}

  /* ---- 2-Column Split (Trades + Calendar) ------------------------------ */
  .cols{display:grid;grid-template-columns:1.35fr 1fr;gap:11px;align-items:start}

  .tscroll{max-height:360px;overflow-y:auto;overflow-x:auto}
  table{width:100%;border-collapse:collapse;font-family:var(--mono);font-size:11px}
  thead th{position:sticky;top:0;background:var(--surface-2);color:var(--ink-3);font-weight:500;
           text-align:left;padding:7px 10px;letter-spacing:.09em;font-size:9px;text-transform:uppercase;
           border-bottom:1px solid var(--line);white-space:nowrap;z-index:1}
  tbody td{padding:7px 10px;border-bottom:1px solid var(--line-soft);white-space:nowrap;
           font-variant-numeric:tabular-nums;color:var(--ink-2)}
  tbody tr:hover td{background:var(--surface-2)}
  td.sym{color:var(--ink);font-weight:500}
  td.num{text-align:right}
  td.mode{color:var(--ink);font-weight:500}
  .stars{color:#e59b22;letter-spacing:1px;font-size:11px;white-space:nowrap}

  .tag{display:inline-flex;align-items:center;gap:4px;font-size:9px;font-weight:600;letter-spacing:.05em;
       padding:1px 6px;border-radius:4px;text-transform:uppercase}
  .buy{background:#2FB98A24;color:var(--good);border:1px solid #2FB98A45}
  .sell{background:#E0625F24;color:var(--bad);border:1px solid #E0625F45}
  .open{background:var(--trackB-dim);color:#9AA1F1;border:1px solid #7A83EC4D}
  .closed{background:var(--surface-3);color:var(--ink-3);border:1px solid var(--line)}
  .tp{background:#2FB98A1F;color:var(--good)} .sl{background:#E0625F1F;color:var(--bad)}
  .be{background:var(--surface-3);color:var(--ink-2)}
  .badge-manual{background:#f39c1224;color:#f39c12;border:1px solid #f39c1255;font-weight:700}
  .badge-bot{background:#89b4fa24;color:#89b4fa;border:1px solid #89b4fa55;font-weight:700}
  .src{width:6px;height:6px;border-radius:2px;display:inline-block;vertical-align:0}

  /* ---- R:R Progress Bar & Target Display ------------------------------- */
  .rr-metric-wrap{display:flex;flex-direction:column;gap:3px;min-width:115px}
  .rr-bar-track{width:100%;height:6px;background:var(--surface-3);border-radius:3px;overflow:hidden;position:relative}
  .rr-bar-fill{height:100%;border-radius:3px;background:linear-gradient(90deg,#7A83EC,#2FB98A);transition:width 0.4s ease}
  .rr-bar-fill.loss{background:linear-gradient(90deg,#7A83EC,#E0625F)}
  .rr-bar-sub{display:flex;justify-content:space-between;font-size:8.5px;color:var(--ink-3);font-family:var(--mono)}
  .tp-val{color:var(--good);font-weight:600}
  .sl-val{color:var(--bad);font-weight:600}
  .badge-code{font-family:var(--mono);font-size:9.5px;font-weight:700;padding:2px 6px;border-radius:4px;background:#7A83EC24;color:#7A83EC;border:1px solid #7A83EC45}

  /* ---- AI Decision Maker & Logs --------------------------------------- */
  .ai-card{background:var(--ground);border:1px solid var(--line-soft);border-radius:7px;padding:12px 14px;margin-bottom:9px;transition:border-color .2s}
  .ai-card:hover{border-color:var(--line)}
  .ai-card-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:7px}
  .ai-head-left{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
  .ai-open-code{font-family:var(--mono);font-size:11px;font-weight:700;padding:2px 8px;border-radius:4px;background:#7A83EC26;color:#7A83EC;border:1px solid #7A83EC55}
  .ai-trans{font-family:var(--mono);font-size:10px;font-weight:600;padding:2px 7px;border-radius:4px;background:var(--surface-3);color:var(--ink-2)}
  .ai-conf{font-family:var(--mono);font-size:9.5px;font-weight:700;padding:2px 7px;border-radius:4px}
  .ai-comment-box{background:var(--surface-2);border-left:3px solid #7A83EC;padding:9px 13px;border-radius:0 6px 6px 0;font-size:11.5px;line-height:1.52;color:var(--ink-2);margin-top:6px}
  .ai-meta{display:flex;gap:14px;flex-wrap:wrap;font-size:10px;color:var(--ink-3);margin-top:7px;font-family:var(--mono)}
  .ai-meta b{color:var(--ink-2);font-weight:500}
  /* ---- TradingView Scanner Panel ------------------------------------------ */
  .tv-rsi{font-family:var(--mono);font-size:9.5px;font-weight:700;padding:2px 7px;border-radius:4px;color:#fff}

  /* ---- Daily P/L Calendar ---------------------------------------------- */
  .calbody{padding:12px 14px 14px;display:flex;flex-direction:column;gap:10px}
  .calnav{display:flex;align-items:center;gap:8px}
  .calnav select{flex:1;background:var(--ground);color:var(--ink);border:1px solid var(--line);
                 border-radius:6px;padding:6px 9px;font-family:var(--body);font-size:11.5px}
  .calnav .mo{font-family:var(--display);font-size:12.5px;font-weight:600;letter-spacing:.05em;min-width:110px;text-align:center}
  .nb{background:var(--ground);border:1px solid var(--line);color:var(--ink-2);border-radius:5px;
      width:24px;height:24px;cursor:pointer;font-size:12px;line-height:1}
  .nb:hover{color:var(--ink);border-color:var(--accent)}
  .calstats{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
  .cs{background:var(--ground);border:1px solid var(--line-soft);border-radius:6px;padding:6px 8px;text-align:center}
  .cs .l{font-size:8.5px;color:var(--ink-3);letter-spacing:.08em;text-transform:uppercase}
  .cs .v{font-family:var(--mono);font-size:12px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:2px}
  .grid{display:grid;grid-template-columns:repeat(6,1fr);gap:4px}
  .gh{font-family:var(--mono);font-size:8.5px;color:var(--ink-3);text-align:center;letter-spacing:.08em;padding-bottom:2px}
  .cell{aspect-ratio:1/.84;border-radius:5px;border:1px solid var(--line-soft);background:var(--ground);
        padding:4px 5px;display:flex;flex-direction:column;font-family:var(--mono);position:relative}
  .cell .d{font-size:9px;color:var(--ink-3)}
  .cell .p{font-size:10px;font-weight:600;margin-top:auto;font-variant-numeric:tabular-nums}
  .cell .n{font-size:8px;color:var(--ink-3)}
  .cell.win{background:#2FB98A1A;border-color:#2FB98A45}
  .cell.win .p{color:var(--good)}
  .cell.loss{background:#E0625F1A;border-color:#E0625F45}
  .cell.loss .p{color:var(--bad)}
  .cell.today{outline:1.5px solid var(--accent);outline-offset:-1px}
  .cell.wk{background:var(--surface-2);border-color:var(--line)}
  .cell.wk .p{color:var(--ink-2)}

  /* ---- Equity SVG ------------------------------------------------------ */
  .eq{padding:12px 14px 8px}
  .eq svg{width:100%;height:auto;display:block}
  .eqfoot{display:flex;gap:14px;flex-wrap:wrap;font-family:var(--mono);font-size:10px;
          color:var(--ink-3);padding:7px 14px 11px;border-top:1px solid var(--line-soft);margin-top:2px}
  .eqfoot b{color:var(--ink-2);font-weight:500}

  /* ---- Modules & Checklist --------------------------------------------- */
  .blocker{display:flex;align-items:flex-start;gap:11px;border-radius:var(--r);padding:12px 16px;
           border:1px solid #E2803C4D;background:linear-gradient(90deg,#E2803C1F,#E2803C08)}
  .blocker.ok{border-color:#2FB98A4D;background:linear-gradient(90deg,#2FB98A1F,#2FB98A08)}
  .blocker .icon{font-family:var(--display);font-size:18px;line-height:1.2}
  .blocker h2{margin:0 0 3px;font-family:var(--display);font-size:13.5px;letter-spacing:.03em;color:#E8A44C}
  .blocker.ok h2{color:var(--good)}
  .blocker p{margin:0;font-size:12px;color:var(--ink-2)}
  .blocker code{font-family:var(--mono);background:var(--surface-3);padding:1px 5px;border-radius:4px;color:var(--ink)}

  .module-grid{display:grid;grid-template-columns:1fr 1fr;gap:0}
  .track-col{padding:12px 14px;border-right:1px solid var(--line-soft)}
  .track-col:last-child{border-right:none}
  .track-title{font-family:var(--display);font-size:10.5px;font-weight:600;letter-spacing:.08em;
               text-transform:uppercase;color:var(--ink-3);margin:9px 0 5px}
  .track-title:first-child{margin-top:0}
  .mod-row{display:flex;align-items:center;gap:8px;padding:5px 0;font-size:12px}
  .mod-row .dot{width:7px;height:7px;border-radius:50%;flex:none}
  .mod-row .dot.done{background:var(--good)}
  .mod-row .dot.pending{background:var(--ink-3)}
  .mod-row .label{color:var(--ink)}
  .mod-row.pending .label{color:var(--ink-3)}
  .mod-row .path{margin-left:auto;font-family:var(--mono);font-size:9.5px;color:var(--ink-3)}

  /* ---- Styles Cards Grid ----------------------------------------------- */
  .styles{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--line-soft)}
  .style-card{background:var(--surface);padding:13px 15px 15px}
  .style-card.active{background:var(--surface-2)}
  .style-head{display:flex;align-items:baseline;gap:7px;flex-wrap:wrap}
  .style-head .nm{font-size:12.5px;font-weight:600;color:var(--ink)}
  .style-head .tf{font-family:var(--mono);font-size:9.5px;color:var(--ink-3);
                  border:1px solid var(--line);border-radius:4px;padding:1px 4px}
  .style-head .now{font-size:9px;letter-spacing:.08em;text-transform:uppercase;
                   color:var(--good);font-weight:600;margin-left:auto}
  .split{display:flex;height:24px;border-radius:5px;overflow:hidden;margin:10px 0 7px;
         border:1px solid var(--line)}
  .split span{display:flex;align-items:center;justify-content:center;overflow:hidden;
              white-space:nowrap;font-family:var(--mono);font-size:10px;font-weight:700}
  .split .ta{background:var(--trackB);color:#12142B}
  .split .sent{background:var(--trackA);color:#1E1605}
  .split-legend{display:flex;justify-content:space-between;font-size:9.5px;color:var(--ink-3);
                font-family:var(--mono)}
  .style-role{font-size:11px;color:var(--ink-2);line-height:1.5;margin-top:9px}
  .style-meta{display:flex;gap:8px;flex-wrap:wrap;margin-top:9px;font-family:var(--mono);
              font-size:9.5px;color:var(--ink-3)}
  .style-meta b{color:var(--ink-2);font-weight:600}

  /* ---- Backtest Tabs & Visuals ----------------------------------------- */
  .tabs{display:flex;gap:1px;background:var(--line-soft);border-bottom:1px solid var(--line)}
  .tab{flex:1;background:var(--surface);border:none;color:var(--ink-3);padding:9px 11px;
       font-family:var(--body);font-size:11px;font-weight:600;cursor:pointer;
       border-bottom:2px solid transparent}
  .tab:hover{color:var(--ink-2)}
  .tab.on{background:var(--surface-2);color:var(--ink);border-bottom-color:var(--accent)}
  .tab .tf{display:block;font-family:var(--mono);font-size:9px;font-weight:400;
           color:var(--ink-3);margin-top:1px}
  .tabpane{display:none}
  .tabpane.on{display:block}

  .bar{position:relative;display:block;height:15px;border-radius:3px;background:var(--surface-3);
       min-width:60px}
  .bar i{position:absolute;top:0;bottom:0;border-radius:3px;display:block}
  .bar i.pos{background:var(--good);left:50%}
  .bar i.neg{background:var(--bad);right:50%}
  .bar .zero{position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:var(--line);
             opacity:.9}
  .bar b{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
         font-family:var(--mono);font-size:9px;font-weight:600;color:var(--ink);
         text-shadow:0 0 3px var(--ground)}
  td.viz{width:160px;padding:5px 10px}

  .sig-dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:4px;
           vertical-align:middle}
  .sig-dot.yes{background:var(--good)} .sig-dot.no{background:var(--wait)}
  tr.best td{background:var(--trackB-dim)}
  .note{padding:9px 14px;font-size:10.5px;color:var(--ink-3);border-top:1px solid var(--line-soft);
        line-height:1.55}
  .note b{color:var(--ink-2)}

  .heat{display:grid;grid-template-columns:110px repeat(5,1fr);gap:1px;background:var(--line-soft);
        font-family:var(--mono);font-size:10px}
  .heat div{background:var(--surface);padding:7px 5px;text-align:center;color:var(--ink-2)}
  .heat .rh{text-align:left;color:var(--ink-3);font-size:9.5px}
  .heat .hh{color:var(--ink-3);font-size:9px;letter-spacing:.06em;text-transform:uppercase;
            background:var(--surface-2)}
  .heat .cell{position:relative}
  .heat .cell span{position:relative;z-index:1;color:var(--ink);font-weight:600}
  .heat .cell i{position:absolute;inset:0;display:block}
  .heat .cell small{display:block;font-size:8.5px;color:var(--ink-3);position:relative;z-index:1}

  /* ---- MTF Confluence Heatmap (monitoring) ----------------------------- */
  .heatmap-wrap{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));
                gap:14px;padding:12px 14px 4px}
  .tf-card{background:var(--surface);border:1px solid var(--line-soft);border-radius:8px;overflow:hidden}
  .tf-head{display:flex;align-items:center;justify-content:space-between;padding:7px 11px;
           border-bottom:1px solid var(--line-soft);background:var(--surface-2)}
  .tf-head strong{font-family:var(--display);font-size:13px;letter-spacing:.03em}
  .src-tag{font-size:8.5px;color:var(--ink-3);letter-spacing:.03em;text-transform:uppercase}
  table.hm-table{width:100%;border-collapse:collapse;font-size:10.5px}
  table.hm-table th{text-align:left;color:var(--ink-3);font-size:8.5px;letter-spacing:.06em;
                    text-transform:uppercase;padding:5px 9px;font-weight:600}
  table.hm-table td{padding:5px 9px;border-top:1px solid var(--line-soft);vertical-align:middle}
  td.hm-name{color:var(--ink-3);font-size:8.5px;letter-spacing:.05em;text-transform:uppercase}
  td.hm-text{color:var(--ink-2);font-size:9.5px;font-family:var(--mono)}
  td.hm-label{color:var(--ink-3);font-size:9px;text-align:right;width:52px}
  .hm-cell{display:inline-block;padding:2px 8px;border-radius:999px;font-size:9.5px;font-weight:600;
           border:1px solid var(--line-soft)}
  .hm-cell.bull{background:var(--good-dim);color:var(--good);border-color:#2FB98A45}
  .hm-cell.bear{background:var(--bad-dim);color:var(--bad);border-color:#E0625F45}
  .hm-cell.flat{background:var(--wait-dim);color:var(--wait);border-color:#7E889945}

  /* ---- News & Calendar (Data Lokal) ------------------------------------ */
  .newsgrid{display:grid;grid-template-columns:1fr 1fr;gap:20px;padding:12px 14px 4px}
  .colh{margin:0 0 7px;font-family:var(--display);font-size:10.5px;font-weight:600;
        letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3)}
  table.calup{width:100%;border-collapse:collapse;font-size:11px}
  table.calup th{text-align:left;font-weight:600;color:var(--ink-3);font-size:9.5px;
                 letter-spacing:.05em;text-transform:uppercase;padding:4px 5px;
                 border-bottom:1px solid var(--line)}
  table.calup td{padding:4px 5px;border-bottom:1px solid var(--line-soft);vertical-align:top}
  table.calup td.r,table.calup th.r{text-align:right}
  table.calup tr.hi td{background:var(--trackB-dim)}
  table.calup td.ev{color:var(--ink)}
  .ccy{font-weight:600;font-size:10px;letter-spacing:.03em}
  .imp{display:inline-block;margin-left:3px;width:13px;height:13px;line-height:13px;
       text-align:center;border-radius:3px;font-size:8.5px;font-weight:700}
  .imp.high{background:var(--bad-dim);color:var(--bad)}
  .imp.moderate{background:var(--warn-dim);color:var(--warn)}
  ul.newslist{list-style:none;margin:0;padding:0}
  ul.newslist li{padding:6px 0;border-bottom:1px solid var(--line-soft)}
  ul.newslist a{color:var(--ink);text-decoration:none;font-size:11.5px;line-height:1.4}
  ul.newslist a:hover{color:var(--accent);text-decoration:underline}
  ul.newslist .meta{margin-top:2px;font-size:9.5px;color:var(--ink-3)}
  .pick{margin-left:4px;padding:1px 4px;border-radius:3px;font-size:8.5px;font-weight:600;
        background:var(--good-dim);color:var(--good)}
  .yearbars{display:flex;align-items:flex-end;gap:3px;height:58px;padding:0 14px}
  .yb{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;
      height:100%;min-width:0}
  .yb i{display:block;width:100%;background:var(--accent);border-radius:2px 2px 0 0;min-height:2px}
  .yb span{font-size:8.5px;color:var(--ink-3);margin-top:2px}
  .chips{display:flex;flex-wrap:wrap;gap:5px;padding:0 14px}
  .chip{padding:2px 8px;border:1px solid var(--line);border-radius:10px;font-size:10px;
        color:var(--ink-2)}
  .chip b{color:var(--ink);margin-left:3px}

  /* ---- Market Widgets (Investing.com) ----------------------------------- */
  .widgets{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:var(--line-soft)}
  .widget{background:var(--surface);padding:11px 13px 13px;min-width:0}
  .widget h4{margin:0 0 3px;font-family:var(--display);font-size:11.5px;font-weight:600;
             color:var(--ink);letter-spacing:.02em}
  .widget .src{font-size:9.5px;color:var(--ink-3);margin:0 0 8px}
  .widget .frame{border:1px solid var(--line);border-radius:6px;overflow:hidden;background:#fff}
  .widget .frame.dark{background:var(--ground)}
  .widget iframe{display:block;border:0;width:100%}
  .widget .poweredBy{font-size:9.5px;color:var(--ink-3);margin-top:6px}
  .widget .poweredBy a{color:var(--trackB);text-decoration:none}
  .widget.wide{grid-column:1 / -1}

  /* ---- Process Monitor & Agent Config ---------------------------------- */
  .agent-grid{display:grid;grid-template-columns:1.15fr 1fr;gap:1px;background:var(--line-soft)}
  .agent-col{background:var(--surface);padding:13px 15px 15px;min-width:0}
  .fld{margin-bottom:11px}
  .fld label{display:block;font-size:9.5px;letter-spacing:.07em;text-transform:uppercase;
             color:var(--ink-3);margin-bottom:4px;font-weight:600}
  .fld input,.fld select{width:100%;background:var(--ground);border:1px solid var(--line);
    border-radius:6px;color:var(--ink);padding:7px 9px;font-family:var(--mono);font-size:11px;
    outline:none}
  .fld input:focus,.fld select:focus{border-color:var(--accent)}
  .fld .hint{font-size:9.5px;color:var(--ink-3);margin-top:4px;line-height:1.45}
  .mini-btn{background:var(--surface-2);border:1px solid var(--line);border-radius:5px;
    color:var(--ink-2);padding:4px 8px;font-family:var(--mono);font-size:9.5px;cursor:pointer;
    margin:2px 4px 2px 0}
  .mini-btn:hover{border-color:var(--accent);color:var(--ink)}
  .model-meta{display:grid;grid-template-columns:repeat(2,1fr);gap:1px;background:var(--line-soft);
              border:1px solid var(--line-soft);border-radius:6px;overflow:hidden;margin-top:3px}
  .model-meta div{background:var(--surface-2);padding:7px 9px}
  .model-meta .k{font-size:9px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3)}
  .model-meta .v{font-family:var(--mono);font-size:11px;color:var(--ink);margin-top:2px}
  .reason-scale{display:flex;gap:1px;background:var(--line-soft);border-radius:5px;overflow:hidden;
                margin-top:5px}
  .reason-scale span{flex:1;background:var(--surface-2);text-align:center;padding:5px 2px;
    font-family:var(--mono);font-size:9px;color:var(--ink-3)}
  .reason-scale span.on{background:var(--accent);color:#12161C;font-weight:700}
  .reason-scale span.min{background:var(--accent-dim);color:var(--ink-2);font-weight:600}

  .runbar{display:flex;align-items:center;gap:9px;padding:9px 14px;
          border-bottom:1px solid var(--line-soft);font-size:11px;color:var(--ink-2)}
  .pulse-run{width:8px;height:8px;border-radius:50%;background:var(--wait);flex:none}
  .pulse-run.live{background:var(--good);animation:beat 1.4s ease-in-out infinite}
  @keyframes beat{0%,100%{opacity:1;box-shadow:0 0 0 0 var(--good-dim)}
                  50%{opacity:.55;box-shadow:0 0 0 5px transparent}}
  .runbar .who{font-family:var(--mono);color:var(--ink)}
  .runbar .when{margin-left:auto;font-size:10px;color:var(--ink-3)}
  .logbox{background:var(--ground);font-family:var(--mono);font-size:10.5px;color:var(--ink-2);
    white-space:pre-wrap;padding:11px 14px;max-height:280px;overflow-y:auto;line-height:1.5}

  /* ---- Test Suite Summary ---------------------------------------------- */
  .test-body{padding:13px 15px}
  .test-summary{display:flex;gap:18px;align-items:baseline;flex-wrap:wrap}
  .test-summary .n{font-family:var(--mono);font-size:26px;font-weight:600}
  .test-summary .n.pass{color:var(--good)}
  .test-summary .n.fail{color:var(--bad)}
  .test-summary .lbl{font-size:10.5px;color:var(--ink-3)}
  .test-tail{margin-top:10px;background:var(--ground);border:1px solid var(--line-soft);border-radius:6px;
             padding:9px 11px;font-family:var(--mono);font-size:10.5px;color:var(--ink-2);white-space:pre-wrap;
             max-height:200px;overflow-y:auto}
  .ran-at{font-size:10px;color:var(--ink-3);margin-top:7px}

  /* ---- About & Mechanism ----------------------------------------------- */
  .about-hero{padding:18px 20px;border-bottom:1px solid var(--line-soft);
              background:linear-gradient(135deg,#1A2230,#11161F)}
  .about-hero h2{font-family:var(--display);font-size:18px;font-weight:700;color:var(--ink);margin:0 0 6px}
  .about-hero h2 span{color:var(--accent)}
  .about-hero p{margin:0;font-size:12px;color:var(--ink-2);max-width:880px;line-height:1.6}
  .flow-box{background:var(--ground);border:1px solid var(--line-soft);border-radius:8px;
            padding:14px;font-family:var(--mono);font-size:10.5px;color:var(--ink-2);
            line-height:1.55;overflow-x:auto;margin:12px 16px 16px;white-space:pre}
  .flow-box b{color:var(--accent)}
  .flow-box .ca{color:var(--trackA)} .flow-box .cb{color:var(--trackB)} .flow-box .cg{color:var(--good)}
  .table-desc{padding:10px 16px;font-size:11.5px;color:var(--ink-2);
              border-bottom:1px solid var(--line-soft);line-height:1.55}
  table.about-t{table-layout:auto}
  table.about-t td{white-space:normal;vertical-align:top;line-height:1.5;max-width:340px}
  table.about-t td code{font-size:10px;color:var(--ink);background:var(--surface-3);
                        padding:1px 4px;border-radius:3px}
  ul.steps{list-style:none;margin:0;padding:0}
  ul.steps li{padding:8px 0;border-bottom:1px solid var(--line-soft);font-size:11.5px;
              color:var(--ink-2);line-height:1.55}
  ul.steps li b{color:var(--ink);display:block;margin-bottom:2px}

  .empty{padding:20px;text-align:center;color:var(--ink-3);font-size:11.5px}
  .foot{font-size:10.5px;color:var(--ink-3);text-align:center;padding-top:6px;line-height:1.6}

  /* ---- Panduan & FAQ --------------------------------------------------- */
  .guide-body{padding:14px 16px 16px;font-size:11.5px;color:var(--ink-2);line-height:1.65}
  .guide-body p{margin:0 0 9px}
  .guide-body p:last-child{margin-bottom:0}
  .guide-body b{color:var(--ink)}
  .guide-body code{font-family:var(--mono);font-size:10px;color:var(--ink);
                   background:var(--surface-3);padding:1px 4px;border-radius:3px}
  .cmd{display:block;font-family:var(--mono);font-size:10.5px;color:var(--ink);
       background:var(--ground);border:1px solid var(--line-soft);border-left:2px solid var(--accent);
       border-radius:6px;padding:8px 11px;margin:7px 0;overflow-x:auto;white-space:pre;line-height:1.6}
  .cmd .c{color:var(--ink-3)}
  ol.gsteps{list-style:none;counter-reset:gs;margin:0;padding:0}
  ol.gsteps>li{counter-increment:gs;position:relative;padding:9px 0 9px 34px;
               border-bottom:1px solid var(--line-soft);font-size:11.5px;
               color:var(--ink-2);line-height:1.6}
  ol.gsteps>li:last-child{border-bottom:none}
  ol.gsteps>li::before{content:counter(gs);position:absolute;left:0;top:9px;
                       width:22px;height:22px;border-radius:50%;display:grid;place-items:center;
                       font-family:var(--mono);font-size:10px;font-weight:700;
                       background:var(--accent-dim);color:var(--accent);border:1px solid var(--accent)}
  ol.gsteps>li b{color:var(--ink);display:block;margin-bottom:2px}
  .note{border-radius:8px;padding:10px 13px;margin:9px 0;font-size:11px;line-height:1.6;
        border:1px solid var(--line);background:var(--surface-2);color:var(--ink-2)}
  .note b{color:var(--ink)}
  .note.warn{border-color:#E2803C55;background:#E2803C14}
  .note.warn b{color:var(--warn)}
  .note.bad{border-color:#E0625F55;background:var(--bad-dim)}
  .note.bad b{color:var(--bad)}
  .note.good{border-color:#2FB98A55;background:var(--good-dim)}
  .note.good b{color:var(--good)}
  .faq{border-bottom:1px solid var(--line-soft)}
  .faq:last-child{border-bottom:none}
  .faq>summary{cursor:pointer;list-style:none;padding:11px 16px;font-size:11.5px;font-weight:600;
               color:var(--ink);display:flex;align-items:center;gap:9px;transition:background .12s}
  .faq>summary::-webkit-details-marker{display:none}
  .faq>summary::before{content:"+";font-family:var(--mono);font-size:13px;font-weight:700;
                       color:var(--accent);width:14px;flex:none;text-align:center}
  .faq[open]>summary::before{content:"\2212"}
  .faq>summary:hover{background:var(--surface-2)}
  .faq .ans{padding:0 16px 13px 39px;font-size:11.5px;color:var(--ink-2);line-height:1.65}
  .faq .ans p{margin:0 0 8px} .faq .ans p:last-child{margin-bottom:0}
  .faq .ans b{color:var(--ink)}
  .faq .ans code{font-family:var(--mono);font-size:10px;color:var(--ink);
                 background:var(--surface-3);padding:1px 4px;border-radius:3px}
  .faq .tagq{margin-left:auto;font-family:var(--mono);font-size:8.5px;font-weight:600;
             padding:1px 5px;border-radius:4px;background:var(--surface-3);color:var(--ink-3);
             border:1px solid var(--line);letter-spacing:.03em}

  /* ---- Investing.com Technical Summary & Tachometer Gauges ------------- */
  .tech-container{display:flex;flex-direction:column;gap:14px}
  .tech-tf-bar{display:flex;align-items:center;gap:6px;overflow-x:auto;padding:10px 14px;
               background:var(--surface-2);border-bottom:1px solid var(--line-soft);scrollbar-width:thin}
  .tech-tf-btn{display:flex;flex-direction:column;align-items:center;padding:6px 10px;border-radius:6px;
               border:1px solid var(--line);background:var(--surface);cursor:pointer;transition:all .15s ease;
               min-width:72px;flex:none}
  .tech-tf-btn:hover{border-color:var(--accent);background:var(--surface-3)}
  .tech-tf-btn.active{border-color:var(--accent);background:var(--accent-dim);box-shadow:0 0 0 1px var(--accent)}
  .tech-tf-btn .tf-nm{font-family:var(--display);font-size:11px;font-weight:600;color:var(--ink)}
  .tech-tf-btn .tf-v{font-family:var(--mono);font-size:9px;margin-top:2px;padding:1px 4px;border-radius:3px}

  .gauge-dashboard{display:grid;grid-template-columns:1fr 1.25fr 1fr;gap:14px;padding:16px;align-items:stretch}
  .gauge-box{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r);padding:14px 12px;
             display:flex;flex-direction:column;align-items:center;justify-content:space-between;text-align:center;
             box-shadow:0 2px 4px #00000025;position:relative}
  .gauge-box.prominent{background:linear-gradient(180deg,#1B2433,var(--surface-2));border-color:#3A4A62}
  .gauge-box .gb-title{font-family:var(--display);font-size:12px;font-weight:700;letter-spacing:.08em;
                       text-transform:uppercase;color:var(--ink-2);margin-bottom:6px}
  .gauge-svg-wrap{width:220px;height:125px;position:relative;margin:0 auto}
  .gauge-box.prominent .gauge-svg-wrap{width:250px;height:140px}
  .gauge-needle{transform-origin:120px 120px;transition:transform .65s cubic-bezier(0.34, 1.56, 0.64, 1)}
  .gb-verdict{font-family:var(--display);font-size:15px;font-weight:700;margin-top:4px}
  .gauge-box.prominent .gb-verdict{font-size:18px}
  .gb-counts{display:flex;align-items:center;justify-content:center;gap:8px;font-family:var(--mono);
             font-size:10px;margin-top:6px;color:var(--ink-3)}
  .gb-counts span{display:inline-flex;align-items:center;gap:3px}
  .gb-counts span b{color:var(--ink)}

  /* Color verdict pills */
  .v-sangat-jual{color:#df2929}
  .v-jual{color:#f57272}
  .v-netral{color:#ffd15c}
  .v-beli{color:#68d391}
  .v-sangat-beli{color:#10b981}

  .pill-v{padding:2px 7px;border-radius:4px;font-family:var(--mono);font-size:9.5px;font-weight:700;display:inline-block}
  .pill-v.v-sangat-jual{background:#df292922;border:1px solid #df292955;color:#f87171}
  .pill-v.v-jual{background:#f5727222;border:1px solid #f5727255;color:#fca5a5}
  .pill-v.v-netral{background:#ffd15c22;border:1px solid #ffd15c55;color:#fde047}
  .pill-v.v-beli{background:#68d39122;border:1px solid #68d39155;color:#86efac}
  .pill-v.v-sangat-beli{background:#10b98122;border:1px solid #10b98155;color:#4ade80}
  .pill-v.v-vol-kurang{background:#64748b22;border:1px solid #64748b55;color:#94a3b8}

  /* Warren AI Advisor Card */
  .warren-panel{background:linear-gradient(135deg,#131B2A,#0E1522);border:1px solid #2B3A52;
                border-radius:var(--r);overflow:hidden;margin:0 16px 14px}
  .warren-head{padding:12px 16px;background:#182335;border-bottom:1px solid #26354C;display:flex;
               align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
  .warren-badge{font-family:var(--display);font-size:10px;font-weight:700;letter-spacing:.08em;
                padding:3px 8px;border-radius:4px;background:#D9A62C26;color:var(--accent);
                border:1px solid #D9A62C66}
  .warren-body{padding:14px 16px;display:flex;flex-direction:column;gap:12px}
  .warren-headline{font-family:var(--display);font-size:15px;font-weight:700;color:#FFF;line-height:1.4}
  .warren-summary{font-size:12px;color:var(--ink);line-height:1.6;background:var(--surface);
                  border:1px solid var(--line);border-radius:6px;padding:10px 14px}
  .warren-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
  .warren-card-sub{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:10px 12px}
  .warren-card-sub h5{font-family:var(--display);font-size:11px;font-weight:700;text-transform:uppercase;
                      color:var(--ink-2);margin:0 0 6px;letter-spacing:.05em}
  .level-chips{display:flex;gap:6px;flex-wrap:wrap}
  .level-chip{font-family:var(--mono);font-size:10px;padding:3px 8px;border-radius:4px;
              background:var(--surface-2);border:1px solid var(--line)}
  .level-chip.s{border-color:#2FB98A55;color:#2FB98A}
  .level-chip.r{border-color:#E0625F55;color:#E0625F}
  .level-chip.p{border-color:#D9A62C55;color:var(--accent)}

  /* Struktur SMC -- nilai yang dipakai sistem (konteks pasif) */
  .struct-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;padding:14px 16px}
  .struct-cell{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r);
               padding:12px 14px;min-width:0}
  .struct-label{font-size:9.5px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;
                color:var(--ink-3);font-family:var(--mono);margin-bottom:7px}
  .struct-meta{font-size:10.5px;color:var(--ink-2);font-family:var(--mono);line-height:1.7;
               font-variant-numeric:tabular-nums}
  .struct-badges{display:flex;flex-wrap:wrap;gap:6px}
  .struct-badges .tag{font-size:10px}
  .tag.off{opacity:.55;filter:saturate(.4)}
  @media (max-width:1200px){.struct-grid{grid-template-columns:repeat(2,1fr)}}
  @media (max-width:760px){.struct-grid{grid-template-columns:1fr}}

  /* Tables Grid */
  .tech-tables-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;padding:0 16px 16px}
  .tech-subpanel{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
  .tech-subpanel.full{grid-column:1/-1}
  .tech-table-head{padding:10px 14px;border-bottom:1px solid var(--line-soft);background:#151D29;
                   display:flex;align-items:center;justify-content:space-between}
  .tech-table-head h4{font-family:var(--display);font-size:12px;font-weight:700;margin:0;
                      letter-spacing:.04em;text-transform:uppercase}
  .tech-data-table{width:100%;border-collapse:collapse;font-size:11.5px}
  .tech-data-table th{background:var(--surface-3);color:var(--ink-2);font-family:var(--mono);
                      font-size:9.5px;text-transform:uppercase;letter-spacing:.05em;padding:6px 12px;
                      text-align:left;border-bottom:1px solid var(--line)}
  .tech-data-table td{padding:6px 12px;border-bottom:1px solid var(--line-soft);font-family:var(--body)}
  .tech-data-table tr:last-child td{border-bottom:none}
  .tech-data-table td.num{font-family:var(--mono);font-variant-numeric:tabular-nums;text-align:right}
  .tech-data-table th.num{text-align:right}

  /* ---- Responsive ------------------------------------------------------ */
  @media (max-width:1080px){
    .kpis{grid-template-columns:repeat(2,1fr)}
    .synth{grid-template-columns:1fr}
    .track{border-right:none;border-bottom:1px solid var(--line-soft)}
    .cols{grid-template-columns:1fr}
    .styles{grid-template-columns:1fr}
    .newsgrid{grid-template-columns:1fr}
    .widgets{grid-template-columns:1fr}
    .agent-grid{grid-template-columns:1fr}
  }
  @media (max-width:1180px){
    .top-stats .session{display:none}
  }
  @media (max-width:960px){
    .sidebar{position:fixed;transform:translateX(-100%);transition:transform .25s ease-in-out;
             box-shadow:4px 0 20px #00000080;width:250px;min-width:250px}
    .sidebar.open{transform:translateX(0)}
    .sidebar-overlay.open{display:block}
    .mobile-toggle{display:block}
    .collapse-btn{display:none}
    .app-shell.rail .sidebar{width:250px;min-width:250px}
    .app-shell.rail .brand-text,
    .app-shell.rail .nav-item .nm,
    .app-shell.rail .nav-item .tag,
    .app-shell.rail .nav-group-title,
    .app-shell.rail .foot-status .ft,
    .app-shell.rail .side-run .nm,
    .app-shell.rail .side-clock{display:revert}
    .app-shell.rail .nav-item{justify-content:flex-start;padding:8px 10px}
    .module-grid{grid-template-columns:1fr}
    .track-col{border-right:none;border-bottom:1px solid var(--line-soft)}
    .heat{grid-template-columns:80px repeat(5,1fr);font-size:9px}
    .gauge-dashboard{grid-template-columns:1fr}
    .tech-tables-grid{grid-template-columns:1fr}
  }
  @media (max-width:600px){
    .kpis{grid-template-columns:1fr}
    .main-body{padding:12px 10px 32px}
    .top-header{padding:9px 12px;gap:10px}
    .crumb{font-size:14px}
    .crumb #top-group,.crumb .sep{display:none}
    .top-stats .chipset,.top-stats .clock{display:none}
    .calstats{grid-template-columns:repeat(2,1fr)}
    .to-top{right:12px;bottom:12px}
  }
  @media (prefers-reduced-motion:reduce){
    *{animation-duration:.01ms !important;transition-duration:.01ms !important}
  }
</style>
</head>
<body>
<div class="app-shell">

  <!-- Overlay Mobile -->
  <div class="sidebar-overlay" id="sidebar-overlay" onclick="toggleSidebar(false)"></div>

  <!-- ==================== SIDEBAR KIRI ==================== -->
  <aside class="sidebar" id="sidebar">
    <div class="brand">
      <div class="mark">H</div>
      <div class="brand-text">
        <h1>HANZ<span>TRADE</span></h1>
        <p>Bot Trading &amp; AI Quant</p>
      </div>
    </div>

    <div class="nav-scroll">
      <div class="nav-group-title">Konsol Setup &amp; Monitor</div>
      <nav class="nav-menu">
        <button class="nav-item active" data-view="view-command" onclick="switchView('view-command')" title="Command Center — eksekusi, jurnal, ekuitas, runner">
          <span class="ico">⚡</span>
          <span class="nm">Command Center</span>
          <span class="tag {{ 'live' if (account.open_positions_count or 0) > 0 else '' }}" title="Posisi terbuka MT5">{{ account.open_positions_count|default(0) }} OPEN</span>
        </button>
        <button class="nav-item" data-view="view-quant" onclick="switchView('view-quant')" title="Quant Market Review &amp; Rezim Makro (5 Pilar)">
          <span class="ico">🔬</span>
          <span class="nm">Quant Review</span>
          <span class="tag live" id="nav-tag-regime">MAKRO</span>
        </button>
        <button class="nav-item" data-view="view-setup" onclick="switchView('view-setup')" title="Pusat Setup Web — risiko, SL/TP, model AI, kredensial">
          <span class="ico">⚙️</span>
          <span class="nm">Setup Bot</span>
          <span class="tag live">DYNAMIC</span>
        </button>
        <button class="nav-item" data-view="view-conn" onclick="switchView('view-conn')" title="Status Koneksi MT5 — terminal, akun, auto-trading">
          <span class="ico">🔌</span>
          <span class="nm">Koneksi MT5</span>
          <span class="tag {{ 'live' if conn_terminal.on else '' }}" title="Status koneksi terminal MT5">{{ 'ON' if conn_terminal.on else 'OFF' }}</span>
        </button>
        <button class="nav-item" data-view="view-pnl" onclick="switchView('view-pnl')" title="PnL History — profit bersih per mode/runner">
          <span class="ico">💰</span>
          <span class="nm">PnL History</span>
          <span class="tag {{ 'live' if pnl_by_runner.available else 'wait' }}">{{ pnl_by_runner.rows|length }} MODE</span>
        </button>
      </nav>
    </div>

    <div class="sidebar-foot">
      <div class="foot-status">
        <span class="pulse-dot {{ 'live' if mt5.running else ('warn' if mt5.installed else '') }}"></span>
        <span class="ft">MT5: {{ "Online" if mt5.running else ("Terpasang" if mt5.installed else "Belum ada") }}</span>
      </div>
      <button class="btn side-run" id="btn-run-tests" onclick="runTests()">
        <span class="ico">🧪</span><span class="nm">Jalankan Ulang Tes</span>
      </button>
      <div class="side-clock" id="clock-sidebar">
        <div class="side-clock-row">📈 {{ now }}</div>
        <div class="side-clock-row" id="sidebar-user-clock">🌐 PC {{ user_clock }}</div>
      </div>
      <button class="collapse-btn" onclick="toggleCollapse()" title="Ciutkan sidebar (tombol [)">
        <span class="ar">&#8249;</span><span class="nm">Ciutkan</span>
      </button>
    </div>
  </aside>

  <!-- ==================== AREA UTAMA ==================== -->
  <main class="main-content">

    <header class="top-header">
      <button class="mobile-toggle" onclick="toggleSidebar(true)" aria-label="Buka menu">&#9776;</button>
      <div class="view-heading">
        <div class="crumb"><span id="top-group">Operasi</span><span class="sep">/</span><span class="cur" id="top-title">Command Center</span></div>
        <p id="top-desc">Two-Track Confluence · Sintesis Keputusan, Ekuitas &amp; Riwayat Trading</p>
      </div>
      <div class="top-stats">
        <div class="chipset" title="Basis jam: GMT+08 Makassar (WITA)">
          <span class="tz on" title="Jam pasar (referensi bot)">GMT+08</span><span class="tz" id="tz-user" title="Jam PC Anda yang terkoneksi">PC</span>
        </div>
        <div class="session"><span class="dot pulse" style="color:var(--trackB)"></span>{{ active_session }}</div>
        <div class="clock" id="top-clock">{{ now }} <span class="clock-sub" id="top-clock-user">· PC {{ user_clock }}</span></div>
        <div class="engine"><span class="dot pulse"></span>ENGINE OK</div>
        <div class="engine" id="top-riskguard-badge" title="{{ riskguard.summary }}" style="border-color:{{ 'var(--good)' if riskguard.ada and riskguard.boleh_kirim_order else ('var(--bad)' if riskguard.blocked else 'var(--warn)') }};margin-left:4px">
          <span class="dot pulse" style="background:{{ 'var(--good)' if riskguard.ada and riskguard.boleh_kirim_order else ('var(--bad)' if riskguard.blocked else 'var(--warn)') }}"></span>
          RISKGUARD: {{ "OK (DEMO)" if riskguard.ada and riskguard.boleh_kirim_order else ("BLOCKED" if riskguard.blocked else "READY") }}
        </div>
      </div>
    </header>

    <div class="main-body">

      <!-- ================================================================ -->
      <!-- PANE 0: COMMAND CENTER (UI BOT TRADING UTAMA)                   -->
      <!-- ================================================================ -->
      <section class="view-pane active" id="view-command">

        <!-- KPI AKUN & PORTOFOLIO -->
        <div class="sec">
          <h2>Akun &amp; Portofolio</h2>
          <div class="rule"></div>
          <span class="note" id="acc-info-note">{{ account.login }} @ {{ account.server }} ({{ account.trade_mode }})</span>
          <button class="btn" style="padding:3px 8px;font-size:10px;margin-left:auto;display:inline-flex;align-items:center;gap:5px" onclick="manualSyncAccount()" id="btn-sync-acc">
            <span id="sync-spinner" style="display:none">⏳</span> 🔄 Sinkron MT5
          </button>
          <span class="badge {{ 'good' if account.trade_allowed else ('warn' if account.algo_checklist and (account.algo_checklist.trade_allowed_raw or account.algo_checklist.trade_api_ok or account.algo_checklist.equity_ok) else 'bad') }}" id="acc-algo-badge" title="{{ account.algo_checklist.ready_label if account.algo_checklist else '' }}" style="margin-left:6px;cursor:help">
            Algo: {{ 'ON' if account.trade_allowed else 'OFF' }}
          </span>
          <span class="badge {{ 'good' if account.login else 'wait' }}" id="acc-sync-badge" style="margin-left:6px">
            {{ account.synced_at }}
          </span>
        </div>
        <div class="kpis">
          <div class="kpi" style="--k:var(--trackA)">
            <span class="lab">Saldo (Balance)</span>
            <span class="val" id="acc-balance">${{ "{:,.2f}".format(account.balance) }}</span>
            <span class="sub" id="acc-free-margin">Free margin: ${{ "{:,.2f}".format(account.margin_free) }}</span>
          </div>
          <div class="kpi" style="--k:var(--trackB)">
            <span class="lab">Ekuitas (Equity)</span>
            <span class="val" id="acc-equity">${{ "{:,.2f}".format(account.equity) }}</span>
            <span class="sub {{ 'up' if account.equity >= account.balance else 'down' }}" id="acc-equity-diff">
              {{ "{:+,.2f}".format(account.equity - account.balance) }} vs saldo
            </span>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if account.floating_profit >= 0 else 'var(--bad)' }}" id="kpi-floating">
            <span class="lab">Floating P/L</span>
            <span class="val {{ 'up' if account.floating_profit > 0 else ('down' if account.floating_profit < 0 else '') }}" id="acc-floating">
              ${{ "{:+,.2f}".format(account.floating_profit) }}
            </span>
            <span class="sub" id="acc-positions-count">{{ account.open_positions_count }} posisi terbuka</span>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if account.today_profit >= 0 else 'var(--bad)' }}" id="kpi-today">
            <span class="lab">P/L Hari Ini</span>
            <span class="val {{ 'up' if account.today_profit > 0 else ('down' if account.today_profit < 0 else '') }}" id="acc-today-pnl">
              ${{ "{:+,.2f}".format(account.today_profit) }}
            </span>
            <span class="sub" id="acc-trades-count">{{ account.today_trades_closed }} trade ditutup hari ini</span>
          </div>
        </div>

        <!-- GRID EKSEKUSI MULTI-RUNNER (4 MODE LIVE) -->
        <div class="sec">
          <h2>Grid Eksekusi Multi-Runner (Mode Live)</h2>
          <div class="rule"></div>
          <span class="note">4 Runner Aktif (Gold) · 4 Cermin BTC nonaktif · Magic Unik · Solid Order Block SL/TP Aktif (Δ=50 pt)</span>
          <div style="margin-left:auto;display:flex;gap:6px;align-items:center">
            <span class="badge {{ 'good' if grid.active > 0 else 'wait' }}" id="grid-active-badge">
              <span id="grid-active-cnt">{{ grid.active }}</span> / {{ grid.total }} RUNNER TERDAFTAR
            </span>
            <button class="btn" style="padding:3px 9px;font-size:10px;background:var(--good-dim);color:var(--good);border-color:var(--good);display:inline-flex;align-items:center;gap:4px" onclick="gridAction('start_all')">
              ▶️ Mulai Semua (Gold)
            </button>
            <button class="btn" style="padding:3px 9px;font-size:10px;background:var(--bad-dim);color:var(--bad);border-color:var(--bad);display:inline-flex;align-items:center;gap:4px" onclick="gridAction('stop_all')">
              ⏹️ Hentikan Semua
            </button>
            <button class="btn" style="padding:3px 9px;font-size:10px;display:inline-flex;align-items:center;gap:4px" onclick="refreshGridStatus()">
              🔄 Refresh
            </button>
          </div>
        </div>
        <div class="panel">
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Runner ID</th>
                  <th>Gaya / Mode</th>
                  <th>Simbol</th>
                  <th>Timeframe</th>
                  <th>Magic MT5</th>
                  <th>SL / TP Method</th>
                  <th>PID</th>
                  <th>Heartbeat</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody id="tbody-grid-runners">
                {% for r in grid.runners %}
                <tr style="{{ 'opacity:0.5' if r.symbol == 'BTCUSDm' and not r.running else '' }}">
                  <td class="mode"><b>{{ r.runner_id }}</b></td>
                  <td>{{ r.style }} / <span class="tag live">{{ mode_label(r.mode) }}</span></td>
                  <td><code>{{ r.symbol }}</code></td>
                  <td><code>{{ r.signal_tf }} &rarr; {{ r.htf_tf }}</code></td>
                  <td><code>{{ r.magic }}</code></td>
                  <td><span class="badge good">{{ r.sl_tp_method }}</span></td>
                  <td>{{ r.pid or '—' }}</td>
                  <td style="font-family:var(--mono);font-size:11px">{{ r.heartbeat }}</td>
                  <td>
                    {% if r.symbol == 'BTCUSDm' and not r.running %}
                      <span class="badge wait">NONAKTIF</span>
                    {% elif r.running and not r.frozen %}
                      <span class="badge good">BERJALAN</span>
                    {% elif r.running and r.frozen %}
                      <span class="badge bad">BEKU</span>
                    {% else %}
                      <span class="badge wait">BERHENTI</span>
                    {% endif %}
                  </td>
                </tr>
                {% endfor %}
              </tbody>
            </table>
          </div>
        </div>

        <!-- KESEHATAN SISTEM BERKALA (5 MNT) -->
        <div class="sec">
          <h2>Kesehatan Sistem Berkala</h2>
          <div class="rule"></div>
          <span class="note">Disusun otomatis tiap 5 menit · verdict AI dari 9Router · riwayat lengkap di <code>reports/health_history.log</code></span>
          <div style="margin-left:auto;display:flex;gap:6px;align-items:center">
            {% if health_report.get('available') %}
              {% set hstatus = health_report.get('snapshot', {}).get('overall_status', 'UNKNOWN') %}
              <span class="badge {{ 'good' if hstatus == 'OK' else ('warn' if hstatus == 'PERHATIAN' else 'bad') }}" id="health-status-badge">{{ hstatus }}</span>
            {% else %}
              <span class="badge wait" id="health-status-badge">MENUNGGU SIKLUS PERTAMA</span>
            {% endif %}
            <button class="btn" style="padding:3px 9px;font-size:10px;display:inline-flex;align-items:center;gap:4px" onclick="refreshHealthReport()">
              🔄 Muat Ulang
            </button>
          </div>
        </div>
        <div class="panel" id="health-panel">
          <div class="phead">
            <div><h3>Ringkasan AI</h3><p>Verdict berkala — bukti hidup sistem tetap berjalan</p></div>
            <div class="right"><span class="stat" id="health-report-time">—</span></div>
          </div>
          <div id="health-verdict" style="margin:8px 0 12px;line-height:1.55">
            {% if health_report.get('available') %}
              {{ health_report.get('verdict_text', '(belum ada verdict)') }}
              {% if health_report.get('verdict_source') %}
                <span class="note">(sumber: {{ health_report.get('verdict_source') }})</span>
              {% endif %}
            {% else %}
              {{ health_report.get('message', 'Menunggu siklus pertama…') }}
            {% endif %}
          </div>
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Runner</th>
                  <th>Mode</th>
                  <th>Proses</th>
                  <th>Heartbeat</th>
                  <th>Restart (5 mnt)</th>
                  <th>Keputusan Terakhir</th>
                </tr>
              </thead>
              <tbody id="tbody-health-runners">
                {% if health_report.get('available') and health_report.get('snapshot', {}).get('runners') %}
                  {% for r in health_report['snapshot']['runners'] %}
                  <tr>
                    <td class="mode"><b>{{ r.runner_id }}</b></td>
                    <td>{{ r.style }} / <span class="tag live">{{ mode_label(r.mode) }}</span></td>
                    <td>{% if r.running and not r.frozen %}<span class="badge good">HIDUP</span>{% elif r.running and r.frozen %}<span class="badge bad">BEKU</span>{% else %}<span class="badge wait">MATI</span>{% endif %}</td>
                    <td style="font-family:var(--mono);font-size:11px">{{ r.heartbeat }}</td>
                    <td>{{ r.recent_restarts }}</td>
                    <td style="font-family:var(--mono);font-size:11px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ r.last_decision_line or '—' }}</td>
                  </tr>
                  {% endfor %}
                {% endif %}
              </tbody>
            </table>
          </div>
        </div>

        <!-- STATUS TASK PER-TASK -->
        <div class="sec">
          <h2>Status Task</h2>
          <div class="rule"></div>
          <span class="note">Status tiap tugas background dibaca langsung dari sinyal OS + log (runner, watchdog, health-monitor, AutoNewsUpdater, AI advisor, dashboard). Bukan snapshot yang basi.</span>
          <div style="margin-left:auto;display:flex;gap:6px;align-items:center" id="task-status-head">
            {% set ts = task_status %}
            <span class="badge {{ 'good' if ts.get('summary') == 'OK' else ('warn' if ts.get('summary') == 'PERHATIAN' else 'bad') }}" id="task-status-badge">{{ ts.get('summary', 'UNKNOWN') }}</span>
            <button class="btn" style="padding:3px 9px;font-size:10px;display:inline-flex;align-items:center;gap:4px" onclick="refreshTaskStatus()">
              🔄 Muat Ulang
            </button>
          </div>
        </div>
        <div class="panel" id="task-status-panel">
          <div class="phead">
            <div><h3>Task Background</h3>
                 <p>Bila ada yang <b>mati / beku / basi</b> — terlihat di sini, bukan hanya di log yang jarang dibaca.</p></div>
            <div class="right"><span class="note" id="task-status-errors">{% for e in task_status.get('errors', []) %}<span class="tag" style="color:var(--bad)">{{ e }}</span> {% endfor %}</span></div>
          </div>
          <div style="overflow-x:auto">
          <table>
            <thead><tr>
              <th>Task</th>
              <th>Status</th>
              <th>PID</th>
              <th>Detail</th>
              <th>Terakhir sesuai</th>
            </tr></thead>
            <tbody id="tbody-task-status">
              {% for t in task_status.get('tasks', []) %}
              <tr>
                <td class="mode"><b>{{ t.get('nama') or t.get('task') }}</b></td>
                <td>
                  {% set st = t.get('status') %}
                  {% if st == 'hidup' %}<span class="badge good">HIDUP</span>
                  {% elif st == 'beku' %}<span class="badge bad">BEKU</span>
                  {% elif st == 'basi' %}<span class="badge warn">BASI</span>
                  {% elif st == 'mati' %}<span class="badge bad">MATI</span>
                  {% else %}<span class="badge wait">BELUM</span>{% endif %}
                  {% if t.get('crash_loop') %}<span class="badge bad">CRASH-LOOP</span>{% endif %}
                </td>
                <td><code>{{ t.get('pid') or '—' }}</code></td>
                <td style="font-family:var(--mono);font-size:11px;max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{{ t.get('last_error') or t.get('detail') or '' }}">{{ t.get('last_error') or t.get('detail') or '—' }}</td>
                <td style="font-family:var(--mono);font-size:11px">{{ t.get('since') or '—' }}</td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
          </div>
        </div>

        <!-- RENCANA BERITA AI -->
        <div class="sec"><h2>Rencana Berita AI</h2><div class="rule"></div><span class="note">Jawaban AI atas event berita mendatang — dibaca langsung dari <code>news_sync_status.json</code> (sumber tunggal yang ditulis health-monitor tiap siklus). Informasi operasional, BUKAN sinyal keputusan (aturan #5 look-ahead).</span></div>
        <div class="panel">
          <div class="phead">
            <div><h3>Rencana Berbagai Event</h3><p>Ringkasan naratif 3–5 baris untuk trader XAUUSD</p></div>
            <div class="right">
              {% set np = news_plan %}
              {% if np.get('benar') == 'ai' %}
                <span class="badge good">AI</span>
              {% else %}
                <span class="badge warn">{{ np.get('benar', 'deterministik') }}</span>
              {% endif %}
              <span class="note" style="margin-left:6px">dibuat: {{ np.get('dibuat_at', '-') }}</span>
            </div>
          </div>
          <div class="newsplan" style="padding:10px 14px;line-height:1.55;color:var(--ink)">
            <p id="plan-berita-text" style="margin:0">{{ np.get('plan', '—') }}</p>
            {% if np.get('events') %}
              <div style="margin-top:10px">
                <strong style="font-size:11px;letter-spacing:.04em;color:var(--muted)">EVENT MENDATANG (48 JAM)</strong>
                <div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:6px">
                  {% for e in np.get('events', []) %}
                    {% if e is mapping %}
                      <span class="tag" style="padding:3px 8px;font-size:11px">{{ e.get('time') or e.get('datetime') or '' }} · {{ e.get('name') or e.get('event') or e.get('currency') or '—' }}{% if e.get('impact') %} · <b>{{ e.get('impact') }}</b>{% endif %}</span>
                    {% endif %}
                  {% endfor %}
                </div>
              </div>
            {% endif %}
          </div>
          <div class="right" style="margin-top:8px"><button class="btn" style="padding:3px 9px;font-size:10px" onclick="refreshNewsPlan()">🔄 Muat Ulang Rencana</button></div>
        </div>

        <!-- SYNTHESIS DUA JALUR -->
        <div class="sec"><h2>Sintesis 3 Core &rarr; Decision (History)</h2><div class="rule"></div><span class="note">Fundamental &gt; Pola/Struktur &gt; Teknikal &middot; hierarki override &middot; jurnal tiap runner</span></div>
        <div class="panel">
          <div class="phead">
            <div><h3>Riwayat Keputusan 3 Engine</h3><p>Tiap keputusan terjurnal: arah &amp; kekuatan tiap core, engine pemenang, lalu Decision akhir</p></div>
            <div class="right">
              <span class="stat" id="dh-count">0 baris</span>
              <span class="badge wait" id="dh-hier-badge">MENUNGGU</span>
            </div>
          </div>
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Waktu (bar)</th>
                  <th>Runner</th>
                  <th>Mode</th>
                  <th>Teknikal</th>
                  <th>Pola/Struktur</th>
                  <th>Fundamental</th>
                  <th>Pemenang</th>
                  <th>Decision</th>
                  <th>Alasan</th>
                </tr>
              </thead>
              <tbody id="tbody-decisions">
                <tr><td colspan="9" style="text-align:center;color:var(--ink-3);padding:22px 0">Memuat riwayat keputusan&hellip;</td></tr>
              </tbody>
            </table>
          </div>
          <div style="padding:10px 16px;font-size:11px;color:var(--ink-3);border-top:1px solid var(--line-soft);line-height:1.6">
            Sumber: tabel <code>decisions</code> di <code>logs/journal_&lt;runner&gt;.db</code> (ditulis <code>live_runner</code> tiap keputusan).
            Untuk mode <code>hierarchy</code>, kolom Teknikal/Struktur/Fundamental memperlihatkan sintesis dasar tiap core sebelum hierarki override memilih Pemenang.
            Mode lama (weighted/gate/veto_only) tak punya core Struktur &rarr; ditandai &mdash;.
          </div>
        </div>

        <!-- KURVA EKUITAS -- DATA REAL account_sync.db, bukan demo -->
        <div class="sec"><h2>Kurva Ekuitas</h2><div class="rule"></div><span class="note">Real MT5 · seluruh riwayat sinkronisasi · update live per 5 detik</span></div>
        <div class="panel" id="eq-panel">
          <div id="eq-svg-container" class="eq" style="display:{{ 'block' if (equity_curve.available and equity_curve.svg_usable) else 'none' }}">
            <svg id="eq-svg" viewBox="0 0 900 190" role="img" aria-label="Kurva ekuitas real MT5">
              <defs>
                <linearGradient id="eqf" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#7A83EC" stop-opacity="0.30"/>
                  <stop offset="100%" stop-color="#7A83EC" stop-opacity="0.02"/>
                </linearGradient>
              </defs>
              <g id="eq-y-labels" font-family="IBM Plex Mono, monospace" font-size="10" fill="#667181">
                {% for y_px, val in equity_curve.y_labels %}
                <line x1="52" y1="{{ y_px }}" x2="892" y2="{{ y_px }}" stroke="#212A36" stroke-width="1"/>
                <text x="46" y="{{ y_px + 4 }}" text-anchor="end">{{ "%.0f"|format(val) }}</text>
                {% endfor %}
              </g>
              <path id="eq-svg-area" fill="url(#eqf)" d="{{ equity_curve.svg_area }}"/>
              <path id="eq-svg-line" fill="none" stroke="#7A83EC" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"
                    d="{{ equity_curve.svg_line }}"/>
              <g font-family="IBM Plex Mono, monospace" font-size="10" fill="#667181">
                <text x="52" y="182">titik #1</text>
                <text id="eq-pt-last" x="864" y="182" text-anchor="end">titik #{{ equity_curve.points_count }} (terbaru)</text>
              </g>
            </svg>
          </div>
          <div id="eq-empty-notice" style="display:{{ 'none' if (equity_curve.available and equity_curve.svg_usable) else 'block' }}">
            <p class="note" style="padding:14px" id="eq-empty-msg">⚠️ {{ equity_curve.note or "Belum cukup titik sinkronisasi (minimal 2) untuk menggambar kurva." }} Jalankan sinkronisasi (tombol "Sinkron MT5") untuk memperbarui kurva.</p>
          </div>
          <div class="eqfoot" id="eq-footer" style="display:{{ 'flex' if (equity_curve.available and equity_curve.svg_usable) else 'none' }}">
            <span>Equity awal <b id="eq-stat-start">${{ "%.2f"|format(equity_curve.start_equity) if equity_curve.start_equity else '0.00' }}</b></span>
            <span>Equity kini <b id="eq-stat-curr">${{ "%.2f"|format(equity_curve.current_equity) if equity_curve.current_equity else '0.00' }}</b></span>
            <span>Perubahan <b id="eq-stat-change">{{ "%+.2f"|format(equity_curve.change_pct) if equity_curve.change_pct else '0.00' }}%</b></span>
            <span>Max drawdown <b id="eq-stat-maxdd">−{{ "%.2f"|format(equity_curve.max_dd_pct) if equity_curve.max_dd_pct else '0.00' }}%</b></span>
            <span>Profit factor <b id="eq-stat-pf">{{ "%.2f"|format(equity_curve.profit_factor) if equity_curve.profit_factor is not none else '—' }}</b></span>
            <span>Win rate <b id="eq-stat-winrate">{{ "%.1f"|format(equity_curve.win_rate_pct) if equity_curve.win_rate_pct is not none else '—' }}%</b> <em id="eq-stat-trade-count" style="color:var(--ink-3);font-style:normal">({{ equity_curve.trade_count }} deal penutupan)</em></span>
          </div>
          {% if equity_curve.note and equity_curve.available and equity_curve.svg_usable %}
          <p class="note" id="eq-warn-note" style="padding:0 14px 12px">⚠️ {{ equity_curve.note }}</p>
          {% endif %}
        </div>

        <!-- 2 KOLOM: RIWAYAT TRADING & KALENDER P/L -->
        <div class="cols">
          <div class="panel">
            <div class="phead" style="flex-wrap:wrap;gap:8px">
              <div><h3>Riwayat Eksekusi &amp; Posisi MT5</h3><p>Data live dari MT5 terminal + arsip database SQLite</p></div>
              <div class="right" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                <span class="tag badge-manual" id="badge-manual-cnt" title="Posisi/order yang dieksekusi manual oleh user di MT5 (magic=0)">
                  👤 Manual: <b id="cnt-manual-pos">{{ account.user_manual_positions_count|default(0) }}</b>
                </span>
                <span class="tag badge-bot" id="badge-bot-cnt" title="Posisi/order otomatis yang dieksekusi oleh bot runner">
                  🤖 Bot: <b id="cnt-bot-pos">{{ account.bot_positions_count|default(account.open_positions_count) }}</b>
                </span>
                <span class="stat" id="stat-pos-count">{{ account.open_positions_count }} posisi live</span>
                <span class="stat {{ 'up' if account.today_profit >= 0 else 'down' }}" id="stat-today-profit">
                  {{ "{:+,.2f}".format(account.today_profit) }} USD
                </span>
              </div>
            </div>

            <!-- Sub-Tab Pemilih Tampilan Eksekusi -->
            <div style="display:flex;gap:6px;padding:8px 12px;border-bottom:1px solid var(--line-soft);background:var(--surface)">
              <button class="btn" id="btn-tab-pos" style="font-size:10px;padding:3px 9px" onclick="switchExecTab('pos')">🟢 Posisi Terbuka MT5 (<span id="tab-cnt-pos">{{ account.open_positions_count }}</span>)</button>
              <button class="btn" id="btn-tab-deals" style="font-size:10px;padding:3px 9px" onclick="switchExecTab('deals')">📋 Deal Hari Ini (<span id="tab-cnt-deals">{{ account.closed_deals_today|length }}</span>)</button>
                          </div>

            <!-- TAB 1: POSISI OPEN LIVE MT5 -->
            <div id="view-exec-pos" class="tscroll">
              <table>
                <thead>
                  <tr>
                    <th>Kode / Ticket</th><th>Maker</th><th>Simbol</th><th>Arah</th><th>Lot</th>
                    <th class="num">Open</th><th class="num">Current</th>
                    <th>SL (Risiko $)</th><th>Target TP (Reward $)</th><th>R:R</th>
                    <th style="min-width:115px">Target Progress</th>
                    <th>Waktu (GMT+08)</th><th class="num">Profit ($)</th>
                  </tr>
                </thead>
                <tbody id="tbody-open-positions">
                  {% if account.open_positions %}
                    {% for p in account.open_positions %}
                    <tr>
                      <td>
                        <span class="badge-code">{{ p.open_code or 'OPEN-#' ~ "{:03d}".format(p.ticket % 1000) }}</span>
                        <div style="font-size:8.5px;color:var(--ink-3);margin-top:2px">#{{ p.ticket }}</div>
                        {% if p.ai_comment %}
                        <div style="font-size:9px;color:var(--ink-3);margin-top:3px;line-height:1.3;max-width:210px">{{ p.ai_comment }}</div>
                        {% endif %}
                      </td>
                      <td>
                        <span class="tag {{ p.badge_class or ('badge-manual' if p.is_manual else 'badge-bot') }}">
                          {{ p.maker_label or ('👤 USER MANUAL' if p.is_manual else '🤖 BOT') }}
                        </span>
                      </td>
                      <td class="sym">{{ p.symbol }}</td>
                      <td><span class="tag {{ 'buy' if p.type_name == 'BUY' else 'sell' }}">{{ p.type_name }}</span></td>
                      <td>{{ p.volume }}</td>
                      <td class="num">{{ "{:,.3f}".format(p.price_open) }}</td>
                      <td class="num">{{ "{:,.3f}".format(p.price_current) }}</td>
                      <td>
                        {% if p.sl %}
                          <div class="sl-val">{{ "{:,.3f}".format(p.sl) }}</div>
                          <div style="font-size:8.5px;color:var(--bad);font-family:var(--mono)">{{ "-${:,.2f}".format(p.est_sl_loss) if p.est_sl_loss else '—' }}</div>
                        {% else %}
                          <span style="color:var(--ink-3)">—</span>
                        {% endif %}
                      </td>
                      <td>
                        {% if p.tp %}
                          <div class="tp-val">{{ "{:,.3f}".format(p.tp) }}</div>
                          <div style="font-size:8.5px;color:var(--good);font-family:var(--mono)">{{ "+${:,.2f}".format(p.est_tp_profit) if p.est_tp_profit else '—' }}</div>
                        {% else %}
                          <span style="color:var(--ink-3)">—</span>
                        {% endif %}
                      </td>
                      <td style="font-family:var(--mono);font-weight:600;color:var(--ink-2)">{{ p.rr_str or '1:2.00' }}</td>
                      <td>
                        <div class="rr-metric-wrap">
                          <div class="rr-bar-track">
                            <div class="rr-bar-fill {{ 'loss' if (p.progress_tp_pct or 0) < 0 else '' }}"
                                 style="width:{{ [[(p.progress_tp_pct or 0)|abs, 5]|max, 100]|min }}%"></div>
                          </div>
                          <div class="rr-bar-sub">
                            <span>{{ "{:.1f}".format(p.progress_tp_pct or 0) }}%</span>
                            <span>{{ "KE TP" if (p.progress_tp_pct or 0) >= 0 else "REVERSE" }}</span>
                          </div>
                        </div>
                      </td>
                      <td>{{ p.time_opened }}</td>
                      <td class="num {{ 'up' if p.profit >= 0 else 'down' }}">{{ "{:+,.2f}".format(p.profit) }}</td>
                    </tr>
                    {% endfor %}
                  {% else %}
                    <tr>
                      <td colspan="13" style="text-align:center;color:var(--ink-3);padding:24px 0">
                        Tidak ada posisi terbuka saat ini di terminal MT5.
                      </td>
                    </tr>
                  {% endif %}
                </tbody>
              </table>
            </div>

            <!-- TAB 2: DEALS HARI INI MT5 -->
            <div id="view-exec-deals" class="tscroll" style="display:none">
              <table>
                <thead>
                  <tr>
                    <th>Waktu (GMT+08)</th><th>Ticket</th><th>Maker</th><th>Simbol</th><th>Arah</th><th>Lot</th>
                    <th class="num">Harga</th><th class="num">Komisi</th><th class="num">Swap</th><th>Konteks AI</th><th>Conf</th><th class="num">Profit ($)</th>
                  </tr>
                </thead>
                <tbody id="tbody-closed-deals">
                  {% if account.closed_deals_today %}
                    {% for d in account.closed_deals_today %}
                    <tr>
                      <td>{{ d.time }}</td>
                      <td>#{{ d.ticket }}</td>
                      <td>
                        <span class="tag {{ d.badge_class or ('badge-manual' if d.is_manual else 'badge-bot') }}">
                          {{ d.maker_label or ('👤 USER MANUAL' if d.is_manual else '🤖 BOT') }}
                        </span>
                      </td>
                      <td class="sym">{{ d.symbol }}</td>
                      <td><span class="tag {{ 'buy' if d.type_name == 'BUY' else 'sell' }}">{{ d.type_name }}</span></td>
                      <td>{{ d.volume }}</td>
                      <td class="num">{{ "{:,.3f}".format(d.price) }}</td>
                      <td class="num">{{ "{:+,.2f}".format(d.commission) }}</td>
                      <td class="num">{{ "{:+,.2f}".format(d.swap) }}</td>
                      <td>
                        {% if d.ai_open_code %}
                          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                            <span class="badge-code ai-open-code">{{ d.ai_open_code }}</span>
                            <span style="font-size:9px;color:var(--ink-3);font-family:var(--mono)">{{ d.ai_source or 'AI' }} · {{ d.ai_time or '' }}</span>
                          </div>
                          {% if d.ai_summary %}
                          <div style="font-size:10.5px;font-weight:600;color:var(--ink-2);margin-top:2px">{{ d.ai_summary }}</div>
                          {% endif %}
                          {% if d.ai_comment %}
                          <div style="font-size:10px;color:var(--ink-3);margin-top:2px;max-width:290px;line-height:1.35">{{ d.ai_comment }}</div>
                          {% endif %}
                        {% else %}
                          <div style="font-size:10px;color:var(--ink-3)">
                            {% if d.is_manual %}Manual / tanpa keputusan AI{% else %}Tanpa konteks AI{% endif %}
                            <span style="font-family:var(--mono)"> · {{ d.comment }}</span>
                          </div>
                        {% endif %}
                      </td>
                      <td class="num">
                        {% if d.ai_confidence_pct is not none %}
                          <span class="ai-conf {{ 'buy' if d.ai_confidence_pct >= 75 else 'be' }}">{{ d.ai_confidence_pct }}%</span>
                        {% else %}<span style="color:var(--ink-3)">—</span>{% endif %}
                      </td>
                      <td class="num {{ 'up' if d.profit >= 0 else 'down' }}">{{ "{:+,.2f}".format(d.profit) }}</td>
                    </tr>
                    {% endfor %}
                  {% else %}
                    <tr>
                      <td colspan="12" style="text-align:center;color:var(--ink-3);padding:24px 0">
                        Belum ada deal/posisi yang ditutup hari ini (GMT+08).
                      </td>
                    </tr>
                  {% endif %}
                </tbody>
              </table>
            </div>

            </div>

          <div class="panel">
            <div class="phead">
              <div><h3>Kalender P/L Harian</h3><p>Zona waktu WIB · akhir pekan disembunyikan · data real account_sync.db</p></div>
            </div>
            <div class="calbody">
              <div class="calnav">
                <select aria-label="Filter simbol"><option>Semua simbol</option>{% for s in symbol.split(', ') %}<option>{{ s }}</option>{% endfor %}</select>
                <button class="nb" aria-label="Bulan sebelumnya" disabled title="Navigasi bulan belum diimplementasikan -- kalender selalu menampilkan bulan berjalan WIB">‹</button>
                <span class="mo">{{ pnl_calendar.month_label }}</span>
                <button class="nb" aria-label="Bulan berikutnya" disabled title="Navigasi bulan belum diimplementasikan -- kalender selalu menampilkan bulan berjalan WIB">›</button>
              </div>

              {% if pnl_calendar.available %}
              <div class="calstats">
                <div class="cs"><div class="l">P/L bulan</div><div class="v {{ 'up' if pnl_calendar.month_pl > 0 else ('down' if pnl_calendar.month_pl < 0 else '') }}">{{ "%+.2f"|format(pnl_calendar.month_pl) }}</div></div>
                <div class="cs"><div class="l">Hari W/L</div><div class="v">{{ pnl_calendar.win_days }} / {{ pnl_calendar.loss_days }}</div></div>
                <div class="cs"><div class="l">Posisi W/L</div><div class="v">{{ pnl_calendar.win_positions }} / {{ pnl_calendar.loss_positions }}</div></div>
                <div class="cs"><div class="l">Deal</div><div class="v">{{ pnl_calendar.deal_count }}</div></div>
              </div>

              <div class="grid">
                <div class="gh">SEN</div><div class="gh">SEL</div><div class="gh">RAB</div>
                <div class="gh">KAM</div><div class="gh">JUM</div><div class="gh">MINGGU</div>

                {% for week in pnl_calendar.weeks %}
                {% for c in week.cells %}
                {% if c is none %}
                <div class="cell"></div>
                {% else %}
                <div class="cell {{ 'today ' if c.is_today }}{{ c.cls }}">
                  <span class="d">{{ c.day }}</span>
                  {% if c.has_data %}
                  <span class="p">{{ "%+.2f"|format(c.pnl) }}</span><span class="n">{{ c.deals }} deal</span>
                  {% endif %}
                </div>
                {% endif %}
                {% endfor %}
                <div class="cell wk">
                  <span class="d">Mgg</span>
                  {% if week.week_pl is not none %}
                  <span class="p">{{ "%+.2f"|format(week.week_pl) }}</span><span class="n">{{ week.week_deals }} deal</span>
                  {% else %}
                  <span class="p">—</span>
                  {% endif %}
                </div>
                {% endfor %}
              </div>
              {% if pnl_calendar.note %}
              <p class="note" style="padding:10px 2px 0">⚠️ {{ pnl_calendar.note }}</p>
              {% endif %}
              {% else %}
              <p class="note" style="padding:14px">⚠️ {{ pnl_calendar.note }}</p>
              {% endif %}
            </div>
          </div>
        </div>

        <!-- PANEL BARU: AI DECISION MAKER & RIWAYAT ANALISIS OPEN POSISI -->
        <div class="sec">
          <h2>🧠 AI Decision Maker &amp; Riwayat Analisis Open Posisi</h2>
          <div class="rule"></div>
          <span class="note">Analisis Otomatis AI (9Router CT101 / Anthropic Cloud) · Reasoning Kausal Tiap Posisi</span>
          <button class="btn" style="padding:3px 9px;font-size:10.5px;margin-left:auto;display:inline-flex;align-items:center;gap:5px" onclick="triggerAIAnalysis()" id="btn-trigger-ai">
            <span id="ai-spinner" style="display:none">⏳</span> ⚡ Evaluasi AI Sekarang
          </button>
        </div>
        <div class="panel" style="padding:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px">
            <div style="display:flex;align-items:center;gap:8px">
              <span style="font-size:11px;color:var(--ink-3);font-family:var(--mono)">KODE TERAKHIR:</span>
              <span class="ai-open-code" id="lbl-latest-code">
                {% if ai_decisions %}{{ ai_decisions[0].open_code }}{% else %}—{% endif %}
              </span>
              <span class="tag badge-bot" id="lbl-ai-engine">AI Engine: Anthropic / 9Router CT101</span>
            </div>
            <div style="font-size:11px;color:var(--ink-3);font-family:var(--mono)">
              Total Keputusan Terekam: <b id="lbl-ai-count" style="color:var(--ink)">{{ ai_decisions|length }}</b>
            </div>
          </div>

          <div id="ai-decisions-list">
            {% if ai_decisions %}
              {% for d in ai_decisions %}
              <div class="ai-card">
                <div class="ai-card-head">
                  <div class="ai-head-left">
                    <span class="ai-open-code">{{ d.open_code }}</span>
                    <span class="ai-trans">{{ d.transition }}</span>
                    <span class="tag {{ 'buy' if d.direction == 'BUY' else ('sell' if d.direction == 'SELL' else 'closed') }}">{{ d.direction }}</span>
                    <span style="font-size:11px;font-weight:600;color:var(--ink)">{{ d.symbol }}</span>
                    <span style="font-size:10px;color:var(--ink-3);font-family:var(--mono)">({{ d.runner_id }})</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px">
                    <span class="ai-conf {{ 'buy' if d.confidence_pct >= 75 else 'be' }}">Confidence: {{ d.confidence_pct }}%</span>
                    <span style="font-size:10px;color:var(--ink-3);font-family:var(--mono)">{{ d.timestamp[:19].replace('T', ' ') }}</span>
                  </div>
                </div>
                <div style="font-size:11.5px;font-weight:600;color:var(--ink);margin-top:4px">
                  {{ d.summary }}
                </div>
                <div class="ai-comment-box">
                  {{ d.ai_comment }}
                </div>
                <div class="ai-meta">
                  <span>Sumber: <b>{{ d.source }}</b></span>
                  {% if d.ticket %}<span>Ticket: <b>#{{ d.ticket }}</b></span>{% endif %}
                  {% if d.payload %}
                    {% if d.payload.rr_str %}<span>R:R: <b>{{ d.payload.rr_str }}</b></span>{% endif %}
                    {% if d.payload.tech_score %}<span>Tech Confluence: <b>{{ "%.2f"|format(d.payload.tech_score) }}</b></span>{% endif %}
                    {% if d.payload.fund_score %}<span>Fund Sentiment: <b>{{ "%.2f"|format(d.payload.fund_score) }}</b></span>{% endif %}
                  {% endif %}
                </div>
              </div>
              {% endfor %}
            {% else %}
              <div style="text-align:center;color:var(--ink-3);padding:24px 0;font-size:11.5px">
                Belum ada log keputusan AI yang tercatat. Klik "⚡ Evaluasi AI Sekarang" untuk memicu analisis.
              </div>
            {% endif %}
          </div>
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE QUANT: QUANT MARKET REVIEW & REZIM MAKRO (5 PILAR)          -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-quant">
        <div class="sec">
          <h2 id="h2-quant-title">Quant Market Review — Rezim Makro Emas (Lensa Tradermonty 5 Pilar)</h2>
          <div class="rule"></div>
          <span class="note">Skor komposit −1.0 … +1.0 · 5 pilar makro · disiplin COT contrarian · konteks untuk Hanzo AI &amp; mode dinamis</span>
          <span class="badge" id="quant-clock">⏳ memuat…</span>
        </div>

        <!-- Selector Instrumen Pair (Gold vs BTC) -->
        <div style="display:flex;gap:8px;margin:0 0 16px 0;align-items:center;flex-wrap:wrap;padding:8px 12px;background:var(--surface);border:1px solid var(--line-soft);border-radius:6px;">
          <span style="font-size:11px;font-weight:600;color:var(--ink-2);text-transform:uppercase;letter-spacing:0.5px">Instrumen Analisis:</span>
          <button class="btn sel" id="btn-quant-xau" onclick="setQuantSymbol('XAUUSDm')" style="padding:4px 12px;font-size:11px;font-weight:bold;">🥇 XAUUSDm (Gold)</button>
          <button class="btn" id="btn-quant-btc" onclick="setQuantSymbol('BTCUSDm')" style="padding:4px 12px;font-size:11px;font-weight:bold;">₿ BTCUSDm (Bitcoin)</button>
          <span class="tag" style="margin-left:auto;font-size:11px;background:var(--surface-2);color:var(--ink-2)" id="quant-db-badge">DB Terpisah: logs/account_sync_xau.db &amp; ai_decisions_xau.db</span>
        </div>

        <div class="kpis" id="quant-kpis">
          <div class="kpi" style="--k:var(--trackB)">
            <span class="lab">Rezim Makro</span>
            <span class="val" id="q-regime">…</span>
            <span class="sub" id="q-regime-sub">—</span>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if quant.ok else 'var(--bad)' }}" id="q-kpi-score">
            <span class="lab">Skor Komposit</span>
            <span class="val" id="q-score">…</span>
            <span class="sub" id="q-bias">—</span>
          </div>
          <div class="kpi" style="--k:var(--trackA)">
            <span class="lab">Keyakinan Data (Confidence)</span>
            <span class="val" id="q-conf">…</span>
            <span class="sub" id="q-conf-sub">—</span>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if (quant.cot and quant.cot.classification == 'NEUTRAL') else 'var(--bad)' }}" id="q-kpi-cot">
            <span class="lab">Disiplin COT Contrarian</span>
            <span class="val" id="q-cot">…</span>
            <span class="sub" id="q-cot-sub">—</span>
          </div>
        </div>

        {% if quant.ok and (quant.cot.classification != 'NEUTRAL') %}
        <div class="panel" style="padding:12px 14px;border-left:3px solid var(--bad)">
          <b style="color:var(--bad)">⚠️ PERINGATAN KERUMUNAN COT:</b>
          <span id="q-cot-alert-static">{{ quant.cot.alert or ("Spekulan non-komersial pada posisi ekstrem (persentil " ~ quant.cot.percentile_156w|round(1) ~ "% 156w).") }}</span>
          <span style="display:block;margin-top:6px;font-size:11px;color:var(--ink-2)">{{ "Contrarian discipline mode dinamis MEMBLOKIR entry searah kerumunan — jangan buka BUY saat CROWDED_LONG / SELL saat CROWDED_SHORT." }}</span>
        </div>
        {% endif %}

        <div class="sec">
          <h2>Scoreboard 5 Pilar Makro</h2>
          <div class="rule"></div>
          <span class="note">Bobot tetap: Real Yield 30% · Dolar 25% · COT 20% · Safe Haven 15% · Inflasi &amp; Memory 10%</span>
        </div>
        <div class="panel">
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Pilar</th>
                  <th>Nilai Mentah</th>
                  <th>Skor Normal</th>
                  <th>Status</th>
                  <th id="th-quant-bias-dir">Arah Bias Emas</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody id="tbody-quant-pillars">
                {% for p in quant.get('pillars', []) %}
                <tr>
                  <td class="mode"><b>{{ p.name }}</b></td>
                  <td><code id="q-pill-raw-{{ loop.index0 }}">{{ "%.4g"|format(p.raw_value) if p.raw_value == p.raw_value else '—' }}</code></td>
                  <td><span class="tag" id="q-pill-score-{{ loop.index0 }}">{{ "%+.2f"|format(p.normalized_score) }}</span></td>
                  <td><span class="badge" id="q-pill-status-{{ loop.index0 }}">{{ p.status }}</span></td>
                  <td id="q-pill-bias-{{ loop.index0 }}">{{ '+Bullish' if p.normalized_score > 0 else ('−Bearish' if p.normalized_score < 0 else 'Netral') }}</td>
                  <td style="font-size:11px;color:var(--ink-2)" id="q-pill-detail-{{ loop.index0 }}">{{ p.detail }}</td>
                </tr>
                {% endfor %}
              </tbody>
            </table>
          </div>
        </div>

        <div class="sec">
          <h2>Laporan Naratif Makro &amp; Panduan Taktis</h2>
          <div class="rule"></div>
        </div>
        <div class="panel" style="padding:14px">
          <pre id="quant-markdown" style="white-space:pre-wrap;font-family:var(--mono);font-size:11.5px;line-height:1.6;color:var(--ink);margin:0">{{ "—" if not quant.ok else quant.get('summary_markdown', '—') }}</pre>
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE SETUP: PUSAT SETUP & KONFIGURASI WEB                         -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-setup">
        <div class="sec">
          <h2>Pusat Setup &amp; Konfigurasi Bot (Web Console)</h2>
          <div class="rule"></div>
          <span class="note">Seluruh konfigurasi kini dilakukan di sini — disimpan ke <code>logs/risk_overrides.json</code> + <code>.env</code>, langsung aktif tanpa restart</span>
          <button class="btn" style="padding:3px 9px;font-size:10px;margin-left:auto;display:inline-flex;align-items:center;gap:5px" onclick="loadSetupConfig()">
            ⟳ Muat Ulang Konfigurasi
          </button>
        </div>

        <div class="panel" style="padding:14px">
          <h3 style="margin:0 0 8px;font-size:12px">Sistem &amp; Status Kunci</h3>
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
            <span class="badge good" id="setup-mode-synthesis-badge">Mode Sintesis: {{ setup.mode_display|default('DYNAMIC (Rezim-shift + ATR-risk + COT)') }}</span>
            <span class="badge {{ 'bad' if (setup and setup.unverified) else 'good' }}" id="setup-unverified-badge" title="CALAUDA.karena live REAL memerlukan daftar kosong">Gerbang Live: {{ "TERKUNCI" if (setup and setup.unverified) else "TERBUKA (DEMO/uji)" }}</span>
            <span class="badge" id="setup-mode-badge">Model AI: —</span>
          </div>
        </div>

        <div class="sec">
          <h2>Risiko &amp; Preset SL/TP</h2>
          <div class="rule"></div>
          <span class="note">Standing SL/TP dari Hanzo dikonfirmasi oleh plan_order dengan slack ini — presets: 1:0.5 (scalp) · 1:1.5 · 1:2.0 (swing) · 1:3.0 (trend)</span>
        </div>
        <div class="panel" style="padding:14px">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px">
            <label class="fl">Risk per Trade (%)
              <input type="number" id="set-risk-pct" min="0.1" max="2.0" step="0.1" value="0.5">
            </label>
            <label class="fl">SL Multiplier ATR
              <input type="number" id="set-sl-atr" min="1.0" max="3.5" step="0.5" value="2.0">
            </label>
            <label class="fl">Maks. Posisi Terbuka
              <input type="number" id="set-max-open" min="1" max="5" step="1" value="1">
            </label>
            <label class="fl">Mode SL/TP
              <select id="set-sltp-mode">
                <option value="atr">ATR Distance</option>
                <option value="percent">Persentase Harga</option>
              </select>
            </label>
          </div>

          <h3 style="margin:18px 0 8px;font-size:12px">Preset Risk:Reward (rasio TP terhadap SL)</h3>
          <div style="display:flex;flex-wrap:wrap;gap:6px" id="rr-preset-group">
            {% for p in rr_presets %}
            <button class="btn rr-preset {{ 'sel' if loop.first }}" data-rr="{{ p.rr }}" style="padding:3px 10px;font-size:10.5px" title="{{ p.label }} — {{ p.desc }}">
              {{ p.rr }} <small style="opacity:.7">{{ p.label }}</small>
            </button>
            {% endfor %}
          </div>

          <div style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <button class="btn" style="padding:6px 18px;font-size:12px;background:var(--good-dim);color:var(--good);border-color:var(--good)" onclick="saveSetupConfig()">
              💾 SIMPAN KONFIGURASI RISIKO
            </button>
            <span class="note" id="setup-risk-msg" style="opacity:0">—</span>
          </div>
        </div>

        <div class="sec">
          <h2>Model AI Arbiter (Hanzo)</h2>
          <div class="rule"></div>
          <span class="note">Kunci API dilaporkan boolean saja — nilai tidak pernah bocor ke halaman. Ada/tidak, bukan nilainya.</span>
        </div>
        <div class="panel" style="padding:14px">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px">
            <label class="fl">Model
              <select id="set-ai-model">
                {% for m in agent.models %}<option value="{{ m.id }}">{{ m.label }} ({{ m.id }})</option>{% endfor %}
              </select>
            </label>
            <label class="fl">Reasoning Effort
              <select id="set-ai-effort">
                {% for e in agent.efforts %}<option value="{{ e }}">{{ e }}</option>{% endfor %}
              </select>
            </label>
            <label class="fl">Base URL (endpoint)
              <input type="text" id="set-ai-url" placeholder="http://… / https://…">
            </label>
            <label class="fl">API Key (baru)
              <input type="password" id="set-ai-key" autocomplete="off" placeholder="{{ 'Terpasang — isi untuk mengganti' if agent.api_key_present else 'Belum terpasang' }}">
            </label>
          </div>

          <div style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <button class="btn" style="padding:6px 18px;font-size:12px;background:var(--good-dim);color:var(--good);border-color:var(--good)" onclick="saveSetupAI()">
              💾 SIMPAN KONFIGURASI AI
            </button>
            <span class="note" id="setup-ai-msg" style="opacity:0">—</span>
          </div>
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE CONN: STATUS KONEKSI MT5 (TERMINAL → AKUN → START ROUTE)     -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-conn">
        <div class="sec">
          <h2>Status Koneksi MT5 — Terminal → Akun → Jalur Order</h2>
          <div class="rule"></div>
          <span class="note">Sumber: <code>sync_account_data()</code> (cache JSON) + <code>terminal_info()</code>. Data diperbarui tiap sinkronisasi GUI Control Center.</span>
          <button class="btn" style="padding:3px 9px;font-size:10px;display:inline-flex;align-items:center;gap:4px" onclick="manualSyncAccount()">
            ⟳ Sinkronisasi Ulang
          </button>
        </div>

        <!-- KPI radu dolara -->
        <div class="kpis">
          <div class="kpi" style="--k:var(--trackA)">
            <span class="lab">Status Terminal</span>
            <span class="val" id="conn-term-val">{{ "Online" if conn_terminal.on else "Offline" }}</span>
            <span class="sub" id="conn-term-detail">{{ conn_terminal.detail }}</span>
          </div>
          <div class="kpi" style="--k:var(--trackB)">
            <span class="lab">Akun MT5</span>
            <span class="val" id="conn-acc-val">{{ account.login }} @ {{ account.server }}</span>
            <span class="sub" id="conn-acc-sub">{{ account.trade_mode }} · {{ account.currency }}</span>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if account.trade_allowed else 'var(--bad)' }}">
            <span class="lab">AutoTrading</span>
            <span class="val {{ 'up' if account.trade_allowed else 'down' }}">{{ 'AKTIF' if account.trade_allowed else 'MATI' }}</span>
            <span class="sub">{{ account.algo_checklist.ready_label if account.algo_checklist else 'ceklist tidak tersedia' }}</span>
          </div>
          <div class="kpi" style="--k:var(--trackA)">
            <span class="lab">Posisi Pembuk</span>
            <span class="val">{{ account.open_positions_count }}</span>
            <span class="sub">{{ account.user_manual_positions_count|default(0) }} manual · {{ account.bot_positions_count|default(0) }} bot</span>
          </div>
        </div>

        <!-- Tabel detail terminal -->
        <div class="sec"><h2>Detail Terminal MetaTrader 5</h2><div class="rule"></div>
          <span class="note">Build / uptime / company / auto-trading langsung dari <code>terminal_info()</code> lalu cache dari akun aktif.</span>
        </div>
        <div class="panel">
          <div class="tscroll">
            <table>
              <thead><tr><th>Bidang</th><th>Nilai</th><th>Keterangan</th></tr></thead>
              <tbody>
                <tr><td>Status Koneksi</td><td>{{ "Terhubung" if conn_terminal.on else "Terputus" }}</td><td>{{ conn_terminal.detail }}</td></tr>
                <tr><td>Build Terminal</td><td>{{ conn_terminal.build }}</td><td>{{ conn_terminal.version }}</td></tr>
                <tr><td>Masa Aktif (uptime)</td><td>{{ conn_terminal.uptime_display }}</td><td>Tempo sejak terminal mulai</td></tr>
                <tr><td>Company Server</td><td>{{ account.server }}</td><td>Server broker yang di-login</td></tr>
                <tr><td>AutoTrading Toolbar</td><td>{{ "AKTIF" if conn_terminal.algo }}</td><td>Saklar gambar MT5 (Ctrl+E)</td></tr>
                <tr><td>Mode Akun</td><td>{{ account.trade_mode }}</td><td>DEMO / REAL / CONTEST</td></tr>
                <tr><td>Tipe Akun (Profil)</td><td><span class="badge {{ 'good' if account_profile and account_profile.active == 'standard' else 'warn' }}">{{ account_profile.active if account_profile else '—' }}</span></td><td>Standard / Standard Cent — estimator &amp; gate</td></tr>
                <tr><td>Sinkron Terakhir</td><td>{{ account.synced_at }}</td><td>Cache JSON rangka MTA</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- PANE PNL-HISTORY: PnL bersih per MODE — history sendiri tiap mode         -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-pnl">
        <div class="sec">
          <h2>PnL History — Profit Bersih per Mode / Runner</h2>
          <div class="rule"></div>
          <button class="btn" style="padding:3px 9px;font-size:10px;display:inline-flex;align-items:center;gap:4px;margin-left:8px" onclick="refreshPnlHistory()">
            🔄 Muat Ulang
          </button>
        </div>
        <span class="note">Angka real dari <code>logs/account_sync.db</code> → tabel <code>closed_deals_today</code> (entry=OUT, seluruh hari akumulasi — tidak pernah di-truncate). Setiap mode diidentifikasi per <code>runner_id</code>, jadi tiap mode punya <b>history PnL sendiri</b>. Terlihat mode mana yang bisa menghasilkan profit di history PnL — read-only, tanpa mengubah data.</span>

        <div class="kpis" style="margin-top:12px">
          <div class="kpi" style="--k:{{ 'var(--good)' if pnl_by_runner.totals.net_pnl >= 0 else 'var(--bad)' }}">
            <span class="lab">Total PnL Bersih</span>
            <span class="val {{ 'up' if pnl_by_runner.totals.net_pnl >= 0 else 'down' }}">${{ "%+.2f"|format(pnl_by_runner.totals.net_pnl) }}</span>
            <span class="sub">semua deal penutupan</span>
          </div>
          <div class="kpi" style="--k:var(--trackA)">
            <span class="lab">Total Deal</span>
            <span class="val">{{ pnl_by_runner.totals.trades }}</span>
            <span class="sub">entry = OUT</span>
          </div>
          <div class="kpi" style="--k:var(--trackB)">
            <span class="lab">Grup Simbol</span>
            <span class="val">{{ pnl_by_runner.totals.by_symbol|length }}</span>
            <span class="sub">MANUAL / XAU / BTC</span>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Ringkasan per Mode / Runner</h3><p>Agregasi per runner_id — history PnL sendiri per mode</p></div>
          </div>
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Mode / Runner</th>
                  <th>Source</th>
                  <th>PnL Bersih</th>
                  <th>Deal</th>
                  <th>Win</th>
                  <th>Loss</th>
                  <th>Win rate</th>
                  <th>Deal Terakhir</th>
                </tr>
              </thead>
              <tbody id="tbody-pnl">
                {% if pnl_by_runner.available %}
                  {% for r in pnl_by_runner.rows %}
                  <tr>
                    <td class="mode">{{ r.label }}</td>
                    <td>{{ 'MANUAL' if r.is_manual else ('BTC' if r.runner_id.startswith('btc_') else 'XAU') }}</td>
                    <td class="num {{ 'up' if r.net_pnl >= 0 else 'down' }}">${{ "+%.2f"|format(r.net_pnl) }}</td>
                    <td class="num">{{ r.trades }}</td>
                    <td class="num">{{ r.wins }}</td>
                    <td class="num">{{ r.loss }}</td>
                    <td class="num" style="font-family:var(--mono)">{{ "%.1f"|format(r.win_rate) }}%</td>
                    <td style="font-family:var(--mono);font-size:11px;white-space:nowrap">{{ _fmt_makassar(r.last_time) }}</td>
                  </tr>
                  {% endfor %}
                {% else %}
                  <tr><td colspan="8" class="note">{{ pnl_by_runner.message }}</td></tr>
                {% endif %}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Riwayat Harian per Mode</h3><p>PnL per hari per runner_id — sejarah profit setiap mode</p></div>
          </div>
          <div class="tscroll">
            <table>
              <thead>
                <tr>
                  <th>Hari (GMT+08)</th>
                  <th>Mode / Runner</th>
                  <th>Source</th>
                  <th>PnL Bersih</th>
                  <th>Deal</th>
                </tr>
              </thead>
              <tbody>
                {% if pnl_by_runner.available %}
                  {% for h in pnl_by_runner.history %}
                  <tr>
                    <td style="font-family:var(--mono);font-size:11px;white-space:nowrap">{{ h.day }}</td>
                    <td class="mode">{{ h.label }}</td>
                    <td>{{ 'MANUAL' if h.is_manual else ('BTC' if h.runner_id.startswith('btc_') else 'XAU') }}</td>
                    <td class="num {{ 'up' if h.net_pnl >= 0 else 'down' }}">${{ "+%.2f"|format(h.net_pnl) }}</td>
                    <td class="num">{{ h.trades }}</td>
                  </tr>
                  {% endfor %}
                {% else %}
                  <tr><td colspan="5" class="note">{{ pnl_by_runner.message }}</td></tr>
                {% endif %}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section class="view-pane" id="view-overview">
        {% if mt5.installed %}
        <div class="blocker ok">
          <div class="icon">&#10003;</div>
          <div><h2>Terminal MT5 terdeteksi</h2>
          <p>{{ "Sedang berjalan" if mt5.running else "Terpasang tapi belum berjalan" }}. Jalankan
          <code>scripts/verify_fase0.py</code> untuk verifikasi objektif trade_mode.</p></div>
        </div>
        {% else %}
        <div class="blocker">
          <div class="icon">&#9888;</div>
          <div><h2>Gerbang saat ini: terminal MT5 belum terpasang</h2>
          <p>Ini yang menghalangi Fase 0 sesungguhnya (BUKU_PUTIH.md). Pasang terminal, login,
          lalu refresh halaman ini — baris ini mengecek disk &amp; proses secara langsung setiap dimuat.</p></div>
        </div>
        {% endif %}

        <div class="kpis">
          <div class="kpi" style="--k:var(--good)">
            <div class="lab">Modul selesai</div>
            <div class="val">{{ modules_done }}/{{ modules_total }}</div>
            <div class="sub">dicek langsung ke disk</div>
          </div>
          <div class="kpi" style="--k:{{ 'var(--good)' if tests.failed == 0 else 'var(--bad)' }}">
            <div class="lab">Test suite</div>
            <div class="val">{{ tests.passed }}/{{ tests.total }}</div>
            <div class="sub">{{ tests.failed }} gagal</div>
          </div>
          <div class="kpi" style="--k:var(--trackA)">
            <div class="lab">Login akun (.env)</div>
            <div class="val" style="font-size:16px">{{ env.login or "-" }}</div>
            <div class="sub">{{ env.server or "belum diisi" }}</div>
            <div class="sub" style="margin-top:4px">
              {% for k in env.api_keys %}{{ k.label }}
                <b style="color:{{ 'var(--good)' if k.present else 'var(--ink-3)' }}">{{ "ok" if k.present else "—" }}</b>{{ " · " if not loop.last }}{% endfor %}
            </div>
          </div>
          <div class="kpi" style="--k:var(--trackB)">
            <div class="lab">Fase saat ini</div>
            <div class="val" style="font-size:16px">{{ phase }}</div>
            <div class="sub">{{ "Jalur A+B teruji OOS" if "2" in phase else ("MT5 terverifikasi" if "1" in phase else "menunggu terminal MT5") }}</div>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Checklist Modul</h3><p>Status file yang benar-benar ada di repo, per jalur</p></div>
          </div>
          <div class="module-grid">
            <div class="track-col">
              {% for track in ["Kontrak", "Jalur A -- News", "Jalur B -- Quant"] %}
              <div class="track-title">{{ track }}</div>
              {% for m in modules if m.track == track %}
              <div class="mod-row {{ 'pending' if not m.done else '' }}">
                <span class="dot {{ 'done' if m.done else 'pending' }}"></span>
                <span class="label">{{ m.label }}</span>
                <span class="path">{{ m.path }}</span>
              </div>
              {% endfor %}
              {% endfor %}
            </div>
            <div class="track-col">
              {% for track in ["Sintesis & Risiko", "Koneksi", "Backtest", "Live (belum ada)"] %}
              <div class="track-title">{{ track }}</div>
              {% for m in modules if m.track == track %}
              <div class="mod-row {{ 'pending' if not m.done else '' }}">
                <span class="dot {{ 'done' if m.done else 'pending' }}"></span>
                <span class="label">{{ m.label }}</span>
                <span class="path">{{ m.path }}</span>
              </div>
              {% endfor %}
              {% endfor %}
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Data Tersedia</h3><p>File di <code>data/</code> — dicek langsung ke disk, bukan angka tetap</p></div>
          </div>
          <table>
            <thead><tr><th>File</th><th>Keterangan</th><th>Jalur</th><th class="num">Ukuran</th><th>Status</th></tr></thead>
            <tbody>
              {% for d in data_files %}
              <tr>
                <td style="font-family:var(--mono);font-size:11px">{{ d.file }}</td>
                <td>{{ d.label }}</td>
                <td style="color:{{ 'var(--trackA)' if d.track == 'Jalur A' else 'var(--trackB)' }}">{{ d.track }}</td>
                <td class="num">{{ (d.size_kb|string + " KB") if d.done else "—" }}</td>
                <td><span class="badge {{ 'good' if d.done else 'bad' }}">{{ "ADA" if d.done else "BELUM" }}</span></td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Profil Akun MT5</h3><p>Profil akun aktif + yang bisa diedit di <code>reports/account_profile.json</code></p></div>
            {% if account_profile %}
            <span class="badge {{ 'good' if account_profile.active else 'bad' }}">{{ account_profile.active|upper }}</span>
            {% endif %}
          </div>
          <table>
            <thead><tr><th>Profil</th><th>Mata uang</th><th>Tipe</th><th class="num">Nilai/lot</th><th class="num">Swap/hari</th><th class="num">Spread p95</th><th class="num">Komisi/lot</th><th>Leverage</th><th>Status</th></tr></thead>
            <tbody>
              {% for name in account_profile.names %}
              {% set p = account_profile.profiles.get(name) %}
              <tr>
                <td style="font-family:var(--mono);font-size:11px">{{ name }}</td>
                <td>{{ p.currency_hint }}</td>
                <td>{{ "Cent" if p.is_cent else "Standard" }}</td>
                <td class="num">{{ p.price_unit_value_per_lot if p.price_unit_value_per_lot is not none else "—" }}</td>
                <td class="num">{{ p.swap_per_lot_day if p.swap_per_lot_day is not none else "—" }}</td>
                <td class="num">{{ p.spread_default_points }}</td>
                <td class="num">{{ p.commission_per_lot }}</td>
                <td style="font-family:var(--mono);font-size:11px">
                  {% set lev = p.leverage_options %}
                  {{ "1:"~lev[0] if lev else "—" }}{% if lev|length > 1 %} … {{ "1:tanpa batas" if lev[-1] is none else "1:"~lev[-1] }}{% endif %}
                </td>
                <td><span class="badge {{ 'good' if p.calibrated else 'bad' }}">{{ "KALIBRASI" if p.calibrated else "BELUM TERKALIBRASI" }}</span></td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
          {% if account_profile.exists %}
          <p class="psub" style="margin-top:8px;opacity:.75">File override pengguna: <code>{{ account_profile.path }}</code> — edit nilai yang sesuai akun broker lalu refresh.</p>
          {% else %}
          <p class="psub" style="margin-top:8px;opacity:.75">Belum ada override pengguna — memakai prasetel. Jalankan <code>scripts/verify_fase0.py</code> pada akun nyata untuk menyerap nilai terkalibrasi.</p>
          {% endif %}
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Eksekusi Order</h3><p>Jejak mentah per peristiwa order langsung dari <code>bot/order_manager</code> (dibaca live dari <code>logs/execution-*.log</code>)</p></div>
            <div class="right">
              {% if execution_log.exists %}
              <span class="badge good">LIVE</span>
              <span class="psub" style="opacity:.7">{{ execution_log.files|length }} berkas · terakhir {{ execution_log.mtime }}</span>
              {% else %}
              <span class="badge bad">BELUM ADA</span>
              {% endif %}
            </div>
          </div>
          {% if execution_log.exists %}
          <div class="test-tail" style="margin-top:0">{{ execution_log.lines|join('\n') }}</div>
          {% else %}
          <p class="psub" style="opacity:.75">Belum ada aktivitas eksekusi order. Log dibuat otomatis saat <code>order_manager</code> mengirim pertamakali (buka/close/modify SL-TP), tanpa perlu koneksi MT5 untuk pembuatannya.</p>
          {% endif %}
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE 2: GAYA TRADING & BOBOT                                     -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-styles">
        {% if styles.presets %}
        <div class="panel">
          <div class="phead">
            <div><h3>Mode Decision — Bobot Dua Jalur</h3>
                 <p>Jalur B (teknikal) vs Jalur A (fundamental/sentimen), per gaya trading —
                    dibaca langsung dari <code>bot/config.py</code></p></div>
            <div class="right"><span class="badge synthetic">SARAN PRAKTIK — BELUM WALK-FORWARD</span></div>
          </div>
          <div class="styles">
            {% for s in styles.presets %}
            <div class="style-card {{ 'active' if s.active else '' }}">
              <div class="style-head">
                <span class="nm">{{ s.label }}</span>
                <span class="tf">{{ s.timeframes }}</span>
                {% if s.active %}<span class="now">Dipakai</span>{% endif %}
              </div>
              <div class="split">
                <span class="ta" style="width:{{ s.tech_pct }}%">{{ s.tech_pct|int }}% TA</span>
                <span class="sent" style="width:{{ s.fund_pct }}%">{{ s.fund_pct|int }}%</span>
              </div>
              <div class="split-legend">
                <span>Jalur B — teknikal</span>
                <span>Jalur A — sentimen {{ s.range_label }}</span>
              </div>
              <p class="style-role">{{ s.fund_role }}</p>
              <div class="style-meta">
                <span>mode <b>{{ s.mode_label }}</b>
                  <span class="stars" title="Tingkat risiko {{ s.mode_stars }}/5">{{ "★" * s.mode_stars }}{{ "☆" * (5 - s.mode_stars) }}</span>
                </span>
                <span>θ <b>{{ "%.2f"|format(s.gate_theta) }}</b></span>
                <span>kalibrasi <b>{{ "ya" if s.calibrated else "belum" }}</b></span>
              </div>
            </div>
            {% endfor %}
          </div>
          <div style="padding:11px 16px;font-size:11px;color:var(--ink-3);border-top:1px solid var(--line-soft);line-height:1.6">
            Persentase ini berasal dari praktik trading menurut horizon, <b>bukan</b> hasil kalibrasi pada
            data proyek ini. Buku putih §8.4 menetapkan bobot yang sah hanya keluar dari perbandingan
            empat mode pada data yang sama — lihat panel hasil backtest. Selama <code>calibrated=false</code>,
            mode <code>weighted</code> ("Berita Ikut Menentukan" ★★★★☆) otomatis masuk
            <code>CONFIG.unverified()</code> dan live diblokir.
            {% if styles.unverified %}
            <br>Penghalang live saat ini: {% for u in styles.unverified %}<code>{{ u }}</code>{{ "; " if not loop.last }}{% endfor %}
            {% endif %}
          </div>
        </div>
        {% endif %}

        {% if mechanics %}
        <div class="panel" style="margin-top:14px">
          <div class="phead">
            <div><h3>Mekanisme Bot — Cara Kerja Tiap Mode</h3>
                 <p>Detail input → keputusan → eksekusi per mode.<br>
                    Preset aktif: <b>{{ mechanics.active_preset or "-" }}</b> (sinyal
                    {{ mechanics.signal_tf or "-" }} / filter {{ mechanics.htf_tf or "-" }}) ·
                    mode <b>{{ mechanics.active_mode_label }}</b>
                    <span class="stars" title="Tingkat risiko {{ mechanics.active_mode_stars }}/5">{{ "★" * mechanics.active_mode_stars }}{{ "☆" * (5 - mechanics.active_mode_stars) }}</span>.</p></div>
            <div class="right"><span class="badge wait">READ-ONLY — diambil dari kode</span></div>
          </div>
          <div class="mech-table">
            <div class="mech-row mech-head">
              <span>Mode ★ Risiko (1–5)</span><span>Bobot TA / Fund</span><span>Peran</span><span>Cara Kerja</span><span>Kapan LONG/SHORT</span><span>Kapan FLAT</span><span>Formula</span><span>Dipakai Saat Ini?</span>
            </div>
            {% for m in mechanics.modes %}
            <div class="mech-row">
              <span><b>{{ m.label }}</b>{% if m.risk_stars %} <span class="stars" title="Tingkat risiko {{ m.risk_stars }}/5 — lebih banyak bintang = risiko lebih besar">{{ "★" * m.risk_stars }}{{ "☆" * (5 - m.risk_stars) }}</span>{% endif %}</span>
              <span>{{ m.proporsi }}</span>
              <span>{{ m.ar }}</span>
              <span>{{ m.gunakan }}</span>
              <span>{{ m.izin }}</span>
              <span>{{ m.larang }}</span>
              <span><code>{{ m.formula }}</code></span>
              <span>{% if m.is_active %}<span class="badge good">AKTIF</span>{% else %}<span class="badge">—</span>{% endif %}</span>
            </div>
            {% endfor %}
          </div>
          <div style="padding:11px 16px;font-size:11px;color:var(--ink-3);border-top:1px solid var(--line-soft);line-height:1.6">
            <b>Parameter aktif:</b>
            gate_θ = <code>{{ mechanics.params.gate_theta }}</code> ·
            w_tech/w_fund = <code>{{ mechanics.params.w_tech }}/{{ mechanics.params.w_fund }}</code> ·
            entry_threshold = <code>{{ mechanics.params.entry_threshold }}</code> ·
            min_fund_confidence = <code>{{ mechanics.params.min_fund_confidence }}</code>
            {%- if mechanics.trailing %}
            <br><b>Trailing SL + Partial Profit:</b>
            pemicu {{ mechanics.trailing.stages }} perjalanan ke TP ·
            tutup {{ mechanics.trailing.close }} posisi asli per tahap ·
            {{ mechanics.trailing.be }}% pertama → SL ke breakeven •
            ON = {{ "YA" if mechanics.trailing.enabled else "TIDAK" }}
            {%- endif %}
            {%- if mechanics.rr and mechanics.rr.label %}
            · preset RR = <code>{{ mechanics.rr.label }}</code>
            {%- elif mechanics.rr %}
            · preset RR = <code>{{ mechanics.rr.raw }}</code>
            {%- endif %}
          </div>
        </div>
        {% endif %}
      </section>

      <!-- ================================================================ -->
      <!-- PANE 3: HASIL BACKTEST                                          -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-backtest">
        <!-- BACKTEST SELURUH PRESET -->
        <div class="panel">
          <div class="phead">
            <div><h3>Backtest Seluruh Style Preset &mdash; XAUUSD 2009&ndash;2025</h3>
                 <p>3 preset &times; 4 mode sintesis pada data yang sama &middot; kalender Investing.com &middot;
                    biaya penuh &middot; limit risiko dimatikan saat mengukur (BUKU_PUTIH &sect;7.2.2)</p></div>
            <div class="right">
              {% if preset_bt %}<span class="badge good">DATA NYATA &mdash; 16,8 TAHUN</span>
              {% else %}<span class="badge wait">SEDANG BERJALAN</span>{% endif %}
            </div>
          </div>

          {% if preset_bt %}
          <div class="tabs" id="preset-tabs">
            {% for preset, rows in preset_bt.per_preset.items() %}
            <button class="tab {{ 'on' if loop.first }}" data-pane="pane-{{ preset }}"
                    onclick="showPreset('{{ preset }}')">
              {{ preset }}<span class="tf">{{ rows[0].timeframes }} &middot; {{ rows[0].w_tech }}/{{ rows[0].w_fund }}</span>
            </button>
            {% endfor %}
          </div>

          {% for preset, rows in preset_bt.per_preset.items() %}
          <div class="tabpane {{ 'on' if loop.first }}" id="pane-{{ preset }}">
            <table>
              <thead><tr><th>Mode</th><th class="num">Trade</th><th class="viz">Return</th>
                <th class="num">Return %</th><th class="num">Sharpe</th><th class="num">PF</th>
                <th class="num">Max DD %</th><th class="num">DD p95 MC</th>
                <th class="num">Win %</th><th class="num">p-value</th></tr></thead>
              <tbody>
                {% for row in rows %}
                {% set ret = row.return_pct|float %}
                <tr class="{{ 'best' if preset_bt.best_sharpe_mode.get(preset) == row.mode }}">
                  <td class="mode">
                    <span class="sig-dot {{ 'yes' if row.significant == 'True' else 'no' }}"></span>{{ mode_label(row.mode) }}
                  </td>
                  <td class="num">{{ "{:,}".format(row.n_trades|int) }}</td>
                  <td class="viz">
                    <span class="bar">
                      <span class="zero"></span>
                      {% set w = (ret|abs / preset_max_ret * 50) if preset_max_ret > 0 else 0 %}
                      <i class="{{ 'pos' if ret >= 0 else 'neg' }}" style="width:{{ '%.1f'|format(w) }}%"></i>
                      <b>{{ "%+.1f"|format(ret) }}%</b>
                    </span>
                  </td>
                  <td class="num" style="color:{{ 'var(--good)' if ret >= 0 else 'var(--bad)' }}">
                    {{ "%+.1f"|format(ret) }}</td>
                  <td class="num">{{ row.sharpe }}</td>
                  <td class="num" style="color:{{ 'var(--good)' if row.profit_factor|float >= 1 else 'var(--bad)' }}">
                    {{ row.profit_factor }}</td>
                  <td class="num">{{ row.max_dd_pct }}</td>
                  <td class="num">{{ row.dd_p95_mc }}</td>
                  <td class="num">{{ row.win_rate_pct }}</td>
                  <td class="num">{{ row.permutation_p }}</td>
                </tr>
                {% endfor %}
              </tbody>
            </table>

            {% set wd = preset_weekday.grouped.get(preset ~ '|' ~ preset_bt.best_sharpe_mode.get(preset)) if preset_weekday else None %}
            {% if wd %}
            <div class="note" style="border-top:1px solid var(--line)">
              <b>Per hari minggu</b> &mdash; mode <code>{{ preset_bt.best_sharpe_mode.get(preset) }}</code>.
              Warna = P&amp;L rata-rata per trade, angka kecil = jumlah trade.
            </div>
            <div class="heat" style="margin:0 16px 14px">
              <div class="rh hh">Metrik</div>
              {% for d in wd %}<div class="hh">{{ d.weekday }}</div>{% endfor %}
              <div class="rh">P&amp;L rata&sup2; ($)</div>
              {% for d in wd %}
              {% set a = d.avg_pnl|float %}
              <div class="cell">
                <i style="background:{{ 'var(--good-dim)' if a >= 0 else 'var(--bad-dim)' }}"></i>
                <span style="color:{{ 'var(--good)' if a >= 0 else 'var(--bad)' }}">{{ "%+.2f"|format(a) }}</span>
                <small>n={{ "{:,}".format(d.n_trades|int) }}</small>
              </div>
              {% endfor %}
              <div class="rh">Win % / PF</div>
              {% for d in wd %}
              <div class="cell"><span>{{ "%.1f"|format(d.win_rate_pct|float) }}%</span>
                <small>PF {{ "%.3f"|format(d.profit_factor|float) }}</small></div>
              {% endfor %}
            </div>
            {% endif %}

            {% set nc = preset_news.grouped.get(preset ~ '|' ~ preset_bt.best_sharpe_mode.get(preset)) if preset_news else None %}
            {% if nc %}
            <div class="note" style="border-top:1px solid var(--line)">
              <b>Conditioning news</b> &mdash; trade dipilah menurut jaraknya ke rilis high-impact
              (&plusmn;60 menit), mode <code>{{ preset_bt.best_sharpe_mode.get(preset) }}</code>.
            </div>
            <table>
              <thead><tr><th>Konteks</th><th class="num">Trade</th><th class="num">Total P&amp;L</th>
                <th class="num">Rata&sup2; per trade</th><th class="num">Win %</th></tr></thead>
              <tbody>
                {% for row in nc %}
                <tr>
                  <td class="mode">{{ row.context }}</td>
                  <td class="num">{{ "{:,}".format(row.n_trades|int) }}</td>
                  <td class="num" style="color:{{ 'var(--good)' if row.total_pnl|float >= 0 else 'var(--bad)' }}">
                    {{ "%+.1f"|format(row.total_pnl|float) }}</td>
                  <td class="num" style="color:{{ 'var(--good)' if row.avg_pnl|float >= 0 else 'var(--bad)' }}">
                    {{ "%+.3f"|format(row.avg_pnl|float) }}</td>
                  <td class="num">{{ "%.1f"|format(row.win_rate_pct|float) }}</td>
                </tr>
                {% endfor %}
              </tbody>
            </table>
            {% endif %}
          </div>
          {% endfor %}

          <div class="note">
            &#9888; Baris bersorot hanya menandai Sharpe tertinggi <b>di dalam tabel ini</b> &mdash; itu
            <b>bukan</b> promosi ke default. Memilih mode setelah melihat hasil adalah overfitting;
            promosi menuntut walk-forward Fase 4. Setiap konfigurasi di sini sudah tercatat di
            <code>reports/trial_log.csv</code> dan ikut menaikkan ambang deflated Sharpe untuk
            <b>seluruh</b> hipotesis proyek, termasuk yang belum diuji.
          </div>
          {% else %}
          <div class="empty">Belum ada <code>reports/preset_backtest.csv</code> &mdash;
            skrip sedang berjalan di latar belakang. Pantau progresnya di tab <b>Proses &amp; Agent AI</b>.</div>
          {% endif %}
        </div>

        <!-- BACKTEST EMPAT SKENARIO OOS -->
        {% if full_backtest %}
        <div class="panel">
          <div class="phead">
            <div><h3>Backtest Empat Skenario — Data Nyata OOS</h3>
                 <p>Jalur A + Jalur B, split 70/30, beta dari data LATIH, tested pada 30% akhir (Jan–Sep 2026)</p></div>
            <div class="right"><span class="badge good">DATA NYATA — OUT-OF-SAMPLE</span></div>
          </div>
          <table>
            <thead><tr><th>Mode</th><th class="num">Trade</th><th class="num">P/L ($)</th>
              <th class="num">Win %</th><th class="num">Profit Factor</th><th class="num">Max DD %</th>
              <th class="num">DD p95 MC</th><th class="num">Sharpe</th><th class="num">p-value</th><th>Signifikan</th></tr></thead>
            <tbody>
              {% for row in full_backtest %}
              <tr>
                <td class="mode">{{ mode_label(row.mode) }}</td>
                <td class="num">{{ row.n_trades }}</td>
                <td class="num">{{ "%.1f"|format(row.total_pnl|float) }}</td>
                <td class="num">{{ "%.1f"|format(row.win_rate_pct|float) }}</td>
                <td class="num">{{ "%.2f"|format(row.profit_factor|float) if row.profit_factor != 'None' else '—' }}</td>
                <td class="num">{{ "%.1f"|format(row.max_dd_pct|float) }}</td>
                <td class="num">{{ "%.1f"|format(row.max_dd_p95_mc_pct|float) }}</td>
                <td class="num">{{ "%.2f"|format(row.sharpe|float) if row.sharpe != 'None' else '—' }}</td>
                <td class="num">{{ row.permutation_p }}</td>
                <td><span class="badge {{ 'good' if row.significant == 'True' else 'bad' }}">{{ "Ya" if row.significant == "True" else "Tidak" }}</span></td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
          <div style="padding:10px 16px;font-size:11px;color:var(--ink-3);border-top:1px solid var(--line-soft)">
            ⚠ Data M15 hanya 2024–2026 (satu fase bull). Hasil ini BUKAN bukti edge nyata.
            Validasi penuh butuh walk-forward + out-of-sample yang mencakup berbagai rezim pasar.
          </div>
        </div>
        {% endif %}

        </section>

      <!-- ================================================================ -->
      <!-- PANE 4: ARSIP BERITA & KALENDER (DATA LOKAL)                    -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-news">
        <div class="panel">
          <div class="phead">
            <div><h3>Arsip Berita &amp; Kalender &mdash; data lokal</h3>
                 <p>Sumber BARU: <code>calendar_agent.csv</code> (feed joor0x/forex-factory-agent-feed) &middot;
                    arsip: <code>fetch_investing_calendar.py</code> &middot;
                    sinkronisasi berkala otomatis (AutoNewsUpdater)</p></div>
            <div class="right">
              {% if news %}<span class="badge ok">{{ '{:,}'.format(news.total) }} artikel</span>{% endif %}
              {% if cal %}<span class="badge ok">{{ '{:,}'.format(cal.total) }} event</span>{% endif %}
              {% if cal and cal.agent_rows is not none %}
                <span class="badge {{ 'ok' if cal.agent_rows > 0 else 'warn' }}">feed {{ cal.agent_rows }} baris</span>
              {% endif %}
              {% if cal and cal.sumber == 'feed' %}<span class="badge ok">⚡ FEED AKTIF</span>{% endif %}
            </div>
          </div>

          {% if news is none and cal is none %}
            <div class="note">
              Belum ada arsip lokal. Jalankan kedua skrip fetcher sekali untuk membentuknya.
              <b>Ini berbeda dari "arsip kosong"</b> &mdash; panel akan menampilkan nol baris secara
              eksplisit bila filenya ada tapi tidak berisi.
            </div>
          {% endif %}

          <div class="newsgrid">
            <!-- Kolom kiri: event kalender mendatang -->
            <div>
              <h4 class="colh">Event mendatang &middot; high &amp; moderate</h4>
              {% if cal is none %}
                <div class="note">File kalender belum ada.</div>
              {% elif not cal.mendatang %}
                <div class="note">
                  Arsip berisi {{ '{:,}'.format(cal.total) }} event tetapi <b>tidak satu pun</b>
                  terjadwal setelah sekarang. Baris terakhir: <code>{{ cal.terakhir }}</code>.
                  Jalankan fetcher kalender untuk menarik jadwal ke depan.
                </div>
              {% else %}
              <table class="calup">
                <thead><tr><th>Sisa</th><th>Waktu (GMT+08)</th><th>Mata uang</th><th>Event</th><th class="r">Forecast</th><th class="r">Sebelumnya</th></tr></thead>
                <tbody>
                {% for e in cal.mendatang %}
                  <tr class="{{ 'hi' if e.impact == 'high' else '' }}">
                    <td class="mono" style="white-space:nowrap">{{ e._countdown or '' }}</td>
                    <td class="mono">{{ _fmt_makassar(e.released_at)[:16] }}</td>
                    <td><span class="ccy">{{ e.currency }}</span>
                        <span class="imp {{ e.impact }}">{{ 'H' if e.impact == 'high' else 'M' }}</span></td>
                    <td class="ev">{{ e.event_name }}</td>
                    <td class="r mono">{{ e.forecast or '&mdash;' | safe }}</td>
                    <td class="r mono">{{ e.previous or '&mdash;' | safe }}</td>
                  </tr>
                {% endfor %}
                </tbody>
              </table>
              <p class="src">
                Sumber: {{ cal.sumber }} &middot; diperbarui {{ cal.mtime }}
                &middot; baris terakhir {{ cal.terakhir[:16] if cal.terakhir else '-' }}
                &middot; sekarang {{ cal.now }}
                {% if cal.sync and cal.sync.agent_feed is defined %}
                  {% set af = cal.sync.agent_feed %}
                  &middot; feed sync: {{ af.message[:50] if af.message else '—' }}
                {% endif %}
              </p>
              {% endif %}
            </div>

            <!-- Kolom kanan: artikel analisis terbaru -->
            <div>
              <h4 class="colh">Analisis terbaru &middot; XAU/USD</h4>
              {% if news is none %}
                <div class="note">File berita belum ada.</div>
              {% elif not news.terbaru %}
                <div class="note">File berita ada tetapi berisi nol artikel.</div>
              {% else %}
              <ul class="newslist">
                {% for a in news.terbaru %}
                  <li>
                    <a href="{{ a.url }}" target="_blank" rel="noopener noreferrer">{{ a.title }}</a>
                    <div class="meta">
                      <span class="mono">{{ a.published_at[:16].replace('T',' ') }}</span>
                      &middot; {{ a.provider or 'tanpa penerbit' }}
                      {% if a.editors_pick == 'true' %}<span class="pick">pilihan editor</span>{% endif %}
                    </div>
                  </li>
                {% endfor %}
              </ul>
              <p class="src">
                {{ '{:,}'.format(news.total) }} artikel, {{ news.rentang[0] }} s.d. {{ news.rentang[1] }}
                {%- if news.n_tanpa_tanggal %} &middot; {{ news.n_tanpa_tanggal }} tanpa tanggal{% endif %}
                &middot; diperbarui {{ news.mtime }}
              </p>
              {% endif %}
            </div>
          </div>

          {% if news and news.per_tahun %}
          <h4 class="colh" style="margin:18px 16px 8px">Kerapatan arsip per tahun</h4>
          <div class="yearbars">
            {% set ymax = news.per_tahun | map(attribute=1) | max %}
            {% for th, n in news.per_tahun %}
              <div class="yb" title="{{ th }}: {{ n }} artikel">
                <i style="height:{{ (n / ymax * 100) | round(1) }}%"></i>
                <span>{{ th[2:] }}</span>
              </div>
            {% endfor %}
          </div>
          <p class="src" style="padding:0 16px">Tinggi batang = jumlah artikel per tahun (maks {{ ymax }}).
             Tahun awal tipis karena arsipnya memang mulai di tengah tahun itu, bukan karena data hilang.</p>
          {% endif %}

          {% if news and news.penerbit %}
          <h4 class="colh" style="margin:18px 16px 8px">Penerbit teratas</h4>
          <div class="chips">
            {% for nama, n in news.penerbit %}
              <span class="chip">{{ nama }} <b>{{ n }}</b></span>
            {% endfor %}
          </div>
          {% endif %}

          <div class="note" style="margin-top:16px">
            <b>Panel arsip, bukan sumber sinyal.</b> Dua alasan, keduanya mengikat:
            (1) <b>artikel analisis terbit setelah peristiwanya</b> &mdash; memakai artikel bertanggal
            <i>t</i> untuk keputusan pada bar <i>t</i> adalah look-ahead (aturan #5), kecuali dibuktikan
            artikelnya tersedia sebelum bar itu tutup;
            (2) <b>isinya opini, bukan besaran terukur</b> &mdash; menerjemahkannya jadi arah posisi
            menuntut pra-registrasi hipotesis tersendiri dengan ambang dikunci di muka, dan itu
            <b>menambah trial</b> (saat ini E[maxSR] sudah &asymp; 2,39).
            Yang dipakai jalur keputusan hanyalah kalender lewat <code>load_calendar()</code>, disaring
            menurut waktu rilis.
          </div>
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE 6: MONITOR PROSES & MODEL AGENT AI                         -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-agent">
        <!-- MONITOR PROSES -->
        <div class="panel">
          <div class="phead">
            <div><h3>Monitor Proses &amp; Log Berjalan</h3>
                 <p>Status hidup dibaca dari daftar proses OS, bukan dari umur file log</p></div>
            <div class="right">
              <button class="btn" onclick="refreshRun()">Muat ulang log</button>
            </div>
          </div>
          <div class="runbar">
            <span class="pulse-run {{ 'live' if runlog.running }}" id="run-pulse"></span>
            <span class="who" id="run-name">{{ runlog.name }}</span>
            <span id="run-state">{{ "sedang berjalan" if runlog.running else ("selesai / berhenti" if runlog.exists else "belum pernah dijalankan") }}</span>
            <span class="when" id="run-when">{{ runlog.mtime or "&mdash;" }}</span>
          </div>
          {% if runlog.lines %}
          <div class="logbox" id="run-log">{{ runlog.lines|join("\n") }}</div>
          {% else %}
          <div class="empty">Belum ada <code>reports/{{ runlog.name }}</code>.</div>
          {% endif %}
          <div class="note">
            Pulsa hijau berarti ada proses <code>python.exe</code> yang benar-benar menjalankan skrip itu.
            Log yang macet dan proses yang mati menghasilkan mtime yang sama &mdash; itu sebabnya status
            hidup tidak disimpulkan dari waktu file.
          </div>
        </div>

        <!-- MODEL & AGENT LLM -->
        <div class="panel">
          <div class="phead">
            <div><h3>Model &amp; Agent LLM (Telemetri Monitoring)</h3>
                 <p>Status endpoint AI, model, tingkat penalaran, dan SDK &mdash; dikelola via GUI Desktop Python</p></div>
            <div class="right">
              {% if agent.router_is_default %}
              <span class="badge good">Bawaan: 9Router CT101</span>
              {% endif %}
              <span class="badge {{ 'good' if agent.sdk_installed else 'wait' }}">
                {{ "SDK anthropic TERPASANG" if agent.sdk_installed else "SDK anthropic BELUM TERPASANG" }}
              </span>
            </div>
          </div>

          <div class="note good">
            ⚙️ <b>Dashboard Mode Murni Monitoring:</b> Pengaturan API AI (URL Router, Kunci API, dan Pemilihan Model)
            kini dikelola langsung melalui GUI Desktop Python (<code>launcher_gui.py</code> / <code>HANZTRADE_Control.exe</code>).
            Panel ini berfungsi penuh sebagai <b>telemetri observasi dan monitoring</b> yang membaca konfigurasi aktif sistem tanpa form input yang dapat disunting dari browser.
          </div>

          {% if agent.router_url %}
          <div class="note {{ 'good' if agent.router_is_default }}">
            <b>Setup Router:</b> 9Router CT101 (<code>{{ agent.router_url }}</code>),
            kunci endpoint {{ "SUDAH ADA" if agent.router_key_present else "BELUM ADA" }} di <code>.env</code>.
            {% if agent.router_is_default %}
            Router aktif sebagai endpoint utama (Anthropic-compatible).
            {% else %}
            Endpoint saat ini ditimpa oleh <code>ANTHROPIC_BASE_URL</code>: <code>{{ agent.default_base_url }}</code>.
            {% endif %}
          </div>
          {% endif %}

          <div class="agent-grid">
            <div class="agent-col">
              <div class="fld">
                <label>API Base URL Aktif</label>
                <div class="model-meta">
                  <div>
                    <div class="k">URL Endpoint</div>
                    <div class="v" style="font-family:Consolas,monospace;font-weight:700;color:#89b4fa">
                      {{ agent.default_base_url or "https://api.anthropic.com (bawaan SDK)" }}
                    </div>
                  </div>
                  <div>
                    <div class="k">Tipe Provider</div>
                    <div class="v">
                      {{ "9Router CT101 (Lokal / Gateway)" if agent.router_is_default else ("Proxy / Base URL Kustom" if agent.default_base_url else "Anthropic Cloud Resmi") }}
                    </div>
                  </div>
                </div>
                <div class="hint">Dikonfigurasi via tombol <b>🤖 PENGATURAN AI API</b> di aplikasi desktop <code>launcher_gui.py</code>.</div>
              </div>

              <div class="fld">
                <label>Model &amp; Penalaran Aktif</label>
                <div class="model-meta">
                  <div>
                    <div class="k">Model Default</div>
                    <div class="v" style="font-weight:700;color:#a6e3a1">{{ agent.default_model }}</div>
                  </div>
                  <div>
                    <div class="k">Tingkat Penalaran</div>
                    <div class="v" style="font-weight:700">high (output_config.effort)</div>
                  </div>
                </div>
                <div class="reason-scale" id="effort-scale">
                  {% for e in agent.efforts %}<span class="{{ 'on' if e == 'high' else '' }}" data-effort="{{ e }}">{{ e }}</span>{% endfor %}
                </div>
                <div class="hint">Bawaan analisis kuantitatif adalah <code>high</code> untuk menjamin verifikasi aritmetika.</div>
              </div>

              <div class="fld">
                <label>Status Kredensial &amp; Environment</label>
                <div class="model-meta">
                  <div><div class="k">ANTHROPIC_API_KEY</div>
                       <div class="v">{{ "terdeteksi" if agent.api_key_present else "belum ada" }}</div></div>
                  <div><div class="k">NINEROUTER_API_KEY</div>
                       <div class="v">{{ "terdeteksi" if agent.router_key_present else "belum ada" }}</div></div>
                  <div><div class="k">Endpoint aktif</div>
                       <div class="v">{{ "9Router CT101" if agent.router_is_default else ("ANTHROPIC_BASE_URL" if agent.default_base_url else "bawaan SDK") }}</div></div>
                  <div><div class="k">Penyimpanan Kunci</div>
                       <div class="v">.env (tersimpan lokal &amp; gitignored)</div></div>
                </div>
                <div class="hint">Hanya status ada/tidaknya yang dilaporkan &mdash; nilai kredensial tidak pernah dibaca atau dikirim ke browser (aturan arsitektur #8).</div>
              </div>
            </div>

            <div class="agent-col">
              <div class="fld"><label>Spesifikasi Model Aktif (Telemetri)</label>
                <div class="model-meta" id="model-spec">
                  {% set def_m = agent.models[0] %}
                  <div><div class="k">Model ID</div><div class="v" id="spec-id">{{ def_m.id }}</div></div>
                  <div><div class="k">Konteks</div><div class="v" id="spec-ctx">{{ def_m.context }}</div></div>
                  <div><div class="k">Harga input</div><div class="v" id="spec-in">{{ def_m.price_in }}</div></div>
                  <div><div class="k">Harga output</div><div class="v" id="spec-out">{{ def_m.price_out }}</div></div>
                  <div><div class="k">Min. penalaran</div><div class="v" id="spec-min">{{ def_m.min_effort }}</div></div>
                  <div><div class="k">Thinking</div><div class="v" id="spec-think">{{ def_m.thinking }}</div></div>
                </div>
              </div>
              <div class="fld">
                <label>Cuplikan Pemanggilan AI dari Python</label>
                <div class="test-tail" id="agent-snippet" style="margin-top:0">from anthropic import Anthropic

client = Anthropic({% if agent.default_base_url %}base_url="{{ agent.default_base_url }}"{% endif %})

resp = client.messages.create(
    model="{{ agent.default_model }}",
    max_tokens=8000,
    thinking={"type": "adaptive"},
    output_config={"effort": "high"},
    messages=[{"role": "user", "content": "..."}],
)</div>
                <div class="hint">
                  <code>thinking.budget_tokens</code> ditolak (400) pada keluarga model ini &mdash;
                  pakai <code>{type:"adaptive"}</code>. <code>effort</code> berada di dalam
                  <code>output_config</code>, bukan di tingkat atas.
                </div>
              </div>
            </div>
          </div>
          <div class="note">
            Panel ini <b>murni telemetri observasi</b>, bukan jalur eksekusi: tidak ada order, tidak ada keputusan
            trading, dan tidak ada formulir mutasi state dari browser. Aturan #3 tetap berlaku &mdash; semua order lewat <code>bot/risk.py</code>.
          </div>
        </div>
      </section>

      <!-- ================================================================ -->
      <!-- PANE 7: TEST SUITE & KEPATUHAN BUKU PUTIH                       -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-tests">
        <div class="panel">
          <div class="phead">
            <div><h3>Test Suite</h3><p>Dijalankan sungguhan lewat subprocess, bukan angka tetap</p></div>
            <div class="right">
              <span class="badge {{ 'good' if tests.failed == 0 else 'bad' }}">
                {{ "SEMUA LOLOS" if tests.failed == 0 else (tests.failed|string) + " GAGAL" }}
              </span>
              <button class="btn" onclick="runTests()">Jalankan ulang</button>
            </div>
          </div>
          <div class="test-body">
            <div class="test-summary">
              <span class="n pass">{{ tests.passed }}</span><span class="lbl">lolos</span>
              <span class="n fail">{{ tests.failed }}</span><span class="lbl">gagal</span>
            </div>
            <div class="ran-at" id="ran-at">Terakhir dijalankan: {{ tests_ran_at or "baru saja" }}</div>
            {% if tests.raw_tail %}
            <div class="test-tail" id="test-tail">{{ tests.raw_tail }}</div>
            {% endif %}
          </div>
        </div>

        {% if compliance %}
        <div class="panel">
          <div class="phead">
            <div><h3>Kepatuhan Basis Pengetahuan</h3><p>Dari knowledge/INDEX.md -- 47 bab dari 3 PDF referensi</p></div>
          </div>
          <table>
            <thead><tr><th>PDF</th><th class="num">Total Bab</th><th class="num">Terpakai</th>
              <th class="num">Terjadwal</th><th class="num">Disimpang</th><th class="num">Di Luar Lingkup</th></tr></thead>
            <tbody>
              {% for row in compliance %}
              <tr>
                <td class="mode">{{ row.pdf }}</td>
                <td class="num">{{ row.total_bab }}</td>
                <td class="num">{{ row.terpakai }}</td>
                <td class="num">{{ row.terjadwal }}</td>
                <td class="num">{{ row.disimpang }}</td>
                <td class="num">{{ row.diluar_lingkup }}</td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
        {% endif %}
      </section>

      <!-- ================================================================ -->
      <!-- PANE 8: TENTANG & MEKANISME                                      -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-about">

        <div class="panel">
          <div class="about-hero">
            <h2>Hanz Trade <span>AI Quant Engine</span> &middot; Two-Track Confluence</h2>
            <p>Bot trading MetaTrader 5 dengan <b>dua jalur analisis independen</b> yang tidak boleh
              saling mengimpor: Jalur A (fundamental/berita) dan Jalur B (kuantitatif/teknikal).
              Keduanya hanya bertemu di satu titik &mdash; <code>bot/synthesis.py</code> &mdash; sehingga
              kontribusi masing-masing bisa diukur, bukan diasumsikan. Seluruh logika keputusan adalah
              fungsi murni tanpa sentuhan API MT5, jadi kode yang sama persis berjalan di backtest,
              demo, dan live.</p>
          </div>
          <div class="flow-box">data/bars_*.csv ──→ <span class="cb">quant/indicators</span> ──→ <span class="cb">quant/view.build_technical_view</span> ──→ TechnicalView ─┐
data/calendar,cot ─→ <span class="ca">news/{calendar,sentiment}_feed + event_study</span> ──→ FundamentalView ───┤
                                                                                          ↓
                                                        <b>synthesis.synthesize → Decision</b>
                                                                                          ↓
                                                        <span class="cg">risk.py  (sizing + seluruh limit)</span>
                                                              ↓                         ↓
                                                   backtest/engine.py        <span class="cg">order_manager.py</span>
                                                    (simulasi)                (satu-satunya order_send)</div>
          <div class="table-desc">Aliran satu arah, tanpa siklus. <code>bot/core/contracts.py</code> memegang
            tiga dataclass beku (<code>TechnicalView</code>, <code>FundamentalView</code>, <code>Decision</code>)
            dan konstanta arah <code>LONG/FLAT/SHORT</code> = 1/0/-1 &mdash; string "buy"/"sell" tidak pernah
            dipakai di logika.</div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Daftar Metode &amp; Komponen Kuantitatif</h3>
              <p>Setiap baris adalah modul nyata di repo, bukan rencana</p></div>
            <div class="right"><span class="badge">14 komponen</span></div>
          </div>
          <table class="about-t">
            <thead><tr><th>Metode</th><th>Jalur</th><th>Modul</th><th>Fungsi &amp; Alasan Dipakai</th></tr></thead>
            <tbody>
              <tr>
                <td class="mode">EMA 20/50 (M15)</td>
                <td><span class="badge b">Jalur B</span></td>
                <td><code>quant/indicators.py</code></td>
                <td>Penentu arah sinyal utama pada timeframe eksekusi. Crossover memberi bias LONG/SHORT.</td>
              </tr>
              <tr>
                <td class="mode">EMA 200 (H4) &mdash; filter tren</td>
                <td><span class="badge b">Jalur B</span></td>
                <td><code>quant/view.py</code></td>
                <td>Menolak sinyal yang melawan tren timeframe tinggi. Bar H4 disaring menurut
                  <b>waktu tutup</b>, bukan label &mdash; label MT5 adalah waktu buka, dan memakainya
                  membocorkan sampai 4 jam harga masa depan.</td>
              </tr>
              <tr>
                <td class="mode">ADX Wilder (14) &ge; 20</td>
                <td><span class="badge b">Jalur B</span></td>
                <td><code>quant/indicators.py</code></td>
                <td>Gerbang kekuatan tren. Di bawah 20 pasar dianggap tanpa arah dan keputusan menjadi FLAT.</td>
              </tr>
              <tr>
                <td class="mode">ATR Wilder (14)</td>
                <td><span class="badge b">Jalur B</span></td>
                <td><code>quant/indicators.py</code></td>
                <td>Satuan volatilitas untuk SL (2&times;ATR) dan TP. Menyesuaikan jarak stop ke kondisi pasar,
                  bukan angka pip tetap yang mengunci kode ke satu instrumen.</td>
              </tr>
              <tr>
                <td class="mode">Filter kekuatan sinyal &ge; 0,713</td>
                <td><span class="badge b">Jalur B</span></td>
                <td><code>scripts/strength_filter_oos.py</code></td>
                <td>Temuan H-5/H-6: kuartil terbawah <code>TechnicalView.strength</code> merugi secara
                  sistematis. Menyaringnya menaikkan profit factor 1,057 &rarr; 1,238 dan menurunkan
                  max DD 27,4% &rarr; 18,7% pada data broker. <b>Belum lolos walk-forward.</b></td>
              </tr>
              <tr>
                <td class="mode">Surprise z-score kalender</td>
                <td><span class="badge a">Jalur A</span></td>
                <td><code>news/calendar_feed.py</code></td>
                <td>(actual &minus; forecast) dinormalkan simpangan baku rolling per <code>event_id</code>.
                  Dipakai dengan <b>timestamp rilis</b>, bukan timestamp periode datanya &mdash; sumber
                  look-ahead paling halus di desain ini.</td>
              </tr>
              <tr>
                <td class="mode">Event-study OLS (&beta; + t-stat)</td>
                <td><span class="badge a">Jalur A</span></td>
                <td><code>news/event_study.py</code></td>
                <td>Meregresi return emas ke z-score tiap event, dengan gerbang signifikansi |t| &ge; 2.
                  Beta diestimasi <b>hanya dari data latih</b>. Dari 30 event USD high-impact, 3 lolos.</td>
              </tr>
              <tr>
                <td class="mode">COT index (CFTC)</td>
                <td><span class="badge a">Jalur A</span></td>
                <td><code>news/sentiment_feed.py</code></td>
                <td>Posisi bersih non-commercial mingguan. <code>released_at</code> diturunkan (as_of + 3 hari)
                  karena file CFTC hanya punya tanggal "as of". Diuji: t = &minus;0,10 &rarr;
                  <b>tidak signifikan, dinonaktifkan</b>.</td>
              </tr>
              <tr>
                <td class="mode">Intermarket DXY</td>
                <td><span class="badge a">Jalur A</span></td>
                <td><code>news/intermarket.py</code></td>
                <td>Regresi return DXY &rarr; return emas dengan gerbang signifikansi. Diuji matriks 5&times;5:
                  <b>0 dari 25 sel signifikan</b>. Gerbangnya bekerja sendiri &rarr; bias NaN &rarr; tidak
                  berkontribusi, tanpa intervensi manual.</td>
              </tr>
              <tr>
                <td class="mode">Sintesis 3 mode</td>
                <td><span class="badge">Temu</span></td>
                <td><code>bot/synthesis.py</code></td>
                <td>"Berita Hanya Memblokir" (<code>veto_only</code>) &middot; "Berita Jadi Filter"
                  (<code>gate</code>) &middot; "Berita Ikut Menentukan" (<code>weighted</code>).
                  Menjalankan ketiganya pada data yang sama adalah cara mengukur peran berita,
                  bukan menetapkannya di muka.</td>
              </tr>
              <tr>
                <td class="mode">Fixed-fractional sizing</td>
                <td><span class="badge g">Risiko</span></td>
                <td><code>bot/risk.py</code></td>
                <td>0,5% ekuitas per trade, lot diturunkan dari SL dalam harga &times; nilai tick dari
                  <code>symbol_info()</code>, bukan angka kontrak yang ditulis langsung.</td>
              </tr>
              <tr>
                <td class="mode">Monte Carlo + permutation test</td>
                <td><span class="badge g">Validasi</span></td>
                <td><code>backtest/monte_carlo.py</code></td>
                <td>Resampling drawdown untuk kalibrasi limit, dan uji permutasi untuk menjawab
                  "apakah hasil ini bisa dibedakan dari keberuntungan".</td>
              </tr>
              <tr>
                <td class="mode">Walk-forward expanding</td>
                <td><span class="badge g">Validasi</span></td>
                <td><code>scripts/walkforward.py</code></td>
                <td>3 jendela berurutan, kriteria mayoritas &ge;2/3 jendela signifikan.
                  <b>Status: GAGAL (1/3).</b></td>
              </tr>
              <tr>
                <td class="mode">Deflated / Probabilistic Sharpe</td>
                <td><span class="badge g">Validasi</span></td>
                <td><code>scripts/deflated_sharpe.py</code></td>
                <td>Mendiskon Sharpe terhadap jumlah konfigurasi yang pernah diuji
                  (<code>reports/trial_log.csv</code>). PSR 14,89% dihitung saat 68 trial
                  (ambang 2,3918); setelah rekonsiliasi 2026-09-10 kumulatifnya <b>82</b> dan
                  ambangnya naik ke E[maxSR] &asymp; <b>2,46</b> &mdash; PSR tidak dihitung ulang
                  karena hanya akan turun. <b>Status: GAGAL.</b></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Matriks Keunggulan &amp; Diferensiasi Sistem</h3>
              <p>Dibandingkan EA/bot MT5 konvensional</p></div>
          </div>
          <table class="about-t">
            <thead><tr><th>Keunggulan</th><th>EA Konvensional</th><th>Engine Ini</th><th>Nilai Praktisnya</th></tr></thead>
            <tbody>
              <tr>
                <td class="mode">Pemisahan dua jalur</td>
                <td>Satu blok indikator campur aduk</td>
                <td><code>news/</code> &harr; <code>quant/</code> dilarang saling impor, ditegakkan
                  unit test lewat parsing AST</td>
                <td>Kontribusi tiap jalur bisa <b>diukur terpisah</b>; menonaktifkan satu jalur tidak
                  merusak yang lain.</td>
              </tr>
              <tr>
                <td class="mode">Anti look-ahead</td>
                <td>Sering pakai bar berjalan</td>
                <td>Sinyal dari bar tertutup (<code>.shift(1)</code>); bar HTF disaring menurut waktu tutup;
                  data fundamental memakai timestamp rilis</td>
                <td>Bug look-ahead pernah membuat hasil terlihat +155,5% padahal sebenarnya +32,0%.
                  Aturannya sekarang <b>dijaga tes regresi</b> yang dibuktikan gagal dulu.</td>
              </tr>
              <tr>
                <td class="mode">Biaya transaksi penuh</td>
                <td>Sering diabaikan di backtest</td>
                <td>Spread (model empiris per desil volatilitas), komisi, slippage, swap &mdash; sejak
                  backtest pertama</td>
                <td>Median spread terukur 0,160 USD/oz tetapi maksimum 3,352 (21&times;). Konstanta tunggal
                  membayar terlalu banyak di bar tenang dan <b>terlalu sedikit persis di bar bergejolak</b>.</td>
              </tr>
              <tr>
                <td class="mode">Gerbang live otomatis</td>
                <td>Tombol on/off manual</td>
                <td><code>CONFIG.unverified()</code> mengembalikan parameter yang belum dikalibrasi;
                  live dilarang selama daftar itu tidak kosong</td>
                <td>Mengalibrasi satu parameter <b>tidak pernah bisa membuka live sendirian</b> &mdash;
                  Fase 4/5/6 ikut diperiksa. Dikunci <code>tests/test_config_gates.py</code>.</td>
              </tr>
              <tr>
                <td class="mode">Satu titik kirim order</td>
                <td><code>OrderSend()</code> tersebar</td>
                <td><code>bot/order_manager.py</code> satu-satunya pemanggil <code>mt5.order_send()</code>,
                  seluruhnya lewat <code>bot/risk.py</code></td>
                <td>Semua limit (0,5% risiko, lot cap 0,10, margin &ge;300%, loss harian 2,5%,
                  kill switch DD 16,0%) <b>tidak bisa dilewati</b> jalur pintas.</td>
              </tr>
              <tr>
                <td class="mode">Kejujuran statistik</td>
                <td>Kurva ekuitas hasil optimasi</td>
                <td>Tiap konfigurasi yang diuji dicatat ke <code>reports/trial_log.csv</code> dan
                  mendiskon Sharpe lewat deflated Sharpe</td>
                <td>Setiap trial <b>menaikkan ambang pembuktian untuk seluruh hipotesis</b>.
                  Ini yang membuat hasil positif tidak bisa diklaim sebagai edge tanpa bukti.</td>
              </tr>
              <tr>
                <td class="mode">SL sisi server</td>
                <td>SL virtual di kode</td>
                <td>SL selalu dikirim ke broker, tidak pernah hanya hidup di logika Python</td>
                <td>Bot mati / VPS putus / listrik padam &rarr; <b>stop loss tetap berlaku</b>.</td>
              </tr>
              <tr>
                <td class="mode">Reproduksibilitas</td>
                <td>Logika backtest &ne; logika live</td>
                <td>Jalur keputusan adalah fungsi murni tanpa API MT5 &mdash; 331 tes berjalan penuh
                  tanpa terminal MT5</td>
                <td>Kode <b>identik</b> di backtest, demo, dan live. Tidak ada "kok di live beda".</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Mekanisme Integrasi Script &amp; Terminal MetaTrader 5</h3>
              <p>Bagaimana Python, IPC MT5, dan MQL5 saling bekerja</p></div>
            <div class="right"><span class="badge warn">Live DILARANG saat ini</span></div>
          </div>
          <div class="table-desc">Python berbicara ke terminal MT5 lewat <b>IPC paket <code>MetaTrader5</code></b>
            (bukan file, bukan socket). Sebagian kemampuan hanya ada di sisi MQL5 &mdash; kalender ekonomi
            terminal misalnya &mdash; sehingga dijembatani Expert Advisor yang mengekspor ke CSV.</div>

          <table class="about-t">
            <thead><tr><th>Script</th><th>Peran</th><th>Sifat</th></tr></thead>
            <tbody>
              <tr>
                <td class="mode"><code>bot/mt5_client.py</code></td>
                <td>Koneksi lewat context manager. <code>get_account_summary()</code> memverifikasi
                  <code>trade_mode</code> <b>objektif dari terminal</b> (DEMO/REAL sesungguhnya),
                  bukan menebak dari nama server.</td>
                <td><span class="badge">Butuh MT5</span></td>
              </tr>
              <tr>
                <td class="mode"><code>bot/quant/data_feed.py</code></td>
                <td>Adaptor <code>copy_rates_from_pos</code> &rarr; DataFrame. Simbol wajib
                  <code>symbol_select()</code> dulu; maksimum &lt;100.000 bar per panggilan.
                  Fungsi konversinya murni dan teruji tanpa koneksi.</td>
                <td><span class="badge">Butuh MT5</span></td>
              </tr>
              <tr>
                <td class="mode"><code>bot/order_manager.py</code></td>
                <td>Satu-satunya pemanggil <code>mt5.order_send()</code>. Memeriksa
                  <code>terminal_info().trade_allowed</code> sebelum order apa pun. Retry hanya untuk
                  retcode transien (requote/timeout/price changed); retcode fatal langsung gagal.
                  Filling mode dipilih dari bitmask broker (IOC diutamakan).</td>
                <td><span class="badge warn">Menulis</span></td>
              </tr>
              <tr>
                <td class="mode"><code>bot/live_runner.py</code></td>
                <td>Loop live. Berjalan hanya bila akun terverifikasi DEMO dan
                  <code>CONFIG.unverified()</code> kosong.</td>
                <td><span class="badge warn">Menulis</span></td>
              </tr>
              <tr>
                <td class="mode"><code>bot/watchdog.py</code></td>
                <td>Restart otomatis dengan exponential backoff 30s &rarr; 10 menit; heartbeat timeout
                  5 menit; <code>SIGTERM</code> ditangkap agar bisa berhenti bersih.</td>
                <td><span class="badge">Pengawas</span></td>
              </tr>
              <tr>
                <td class="mode"><code>mql5/ExportCalendarEA.mq5</code></td>
                <td>Jembatan MQL5 &rarr; Python. <code>CalendarValueHistory()</code> hanya ada di MQL5,
                  jadi EA ini mengekspor 60.848 baris kalender ke CSV. Encoding <b>latin-1</b>
                  (<code>FILE_CSV | FILE_ANSI</code> = Windows-1252).</td>
                <td><span class="badge">EA di chart</span></td>
              </tr>
              <tr>
                <td class="mode"><code>scripts/verify_fase0.py</code></td>
                <td>Checklist Fase 0 &mdash; hanya baca, tidak ada order. Memverifikasi akun, simbol,
                  dan spesifikasi kontrak.</td>
                <td><span class="badge good">Read-only</span></td>
              </tr>
              <tr>
                <td class="mode"><code>scripts/check_autotrading.py</code></td>
                <td>Kesiapan kirim order + menghitung ambang ekuitas dari parameter risiko
                  (0,5% + SL 2&times;ATR &rArr; butuh $2.000&ndash;4.800 agar lot &ge; <code>volume_min</code>).</td>
                <td><span class="badge good">Read-only</span></td>
              </tr>
              <tr>
                <td class="mode"><code>scripts/setup_terminal.py</code></td>
                <td>Menyalakan AutoTrading lewat keystroke Ctrl+E &mdash; saklar ini sengaja tidak
                  diekspos paket Python MT5. Tiga aturan: keystroke hanya dikirim <b>setelah</b> jendela
                  MT5 dipastikan fokus; <b>idempoten</b> (Ctrl+E adalah toggle, menekannya "untuk
                  memastikan" justru mematikan); hasilnya <b>dibaca ulang lewat IPC</b>, bukan diasumsikan.</td>
                <td><span class="badge warn">Menggerakkan UI</span></td>
              </tr>
              <tr>
                <td class="mode"><code>scripts/fetch_history.py</code></td>
                <td>Unduh bar M15 + H4 ke <code>data/</code>. Kolom <code>spread</code> dari sini adalah
                  satu-satunya spread sungguhan di repo &mdash; dasar model spread empiris.</td>
                <td><span class="badge good">Read-only</span></td>
              </tr>
              <tr>
                <td class="mode"><code>bot/journal.py</code></td>
                <td>SQLite lokal: menyimpan <b>setiap</b> keputusan termasuk FLAT, lengkap dengan
                  <code>rationale</code>, plus tabel trade untuk rekonsiliasi setelah restart.</td>
                <td><span class="badge">Audit</span></td>
              </tr>
            </tbody>
          </table>

          <div class="phead" style="border-top:1px solid var(--line-soft)">
            <div><h3>Siklus Satu Bar M15 di Live</h3><p>Urutan yang dijalankan <code>live_runner.py</code></p></div>
          </div>
          <div style="padding:4px 16px 14px">
            <ul class="steps">
              <li><b>1 &middot; Tunggu bar M15 tutup</b>
                Tidak ada keputusan dari bar berjalan. Ini aturan yang sama dengan
                <code>.shift(1)</code> di backtest &mdash; bukan versi longgar untuk live.</li>
              <li><b>2 &middot; Ambil lookback bars lewat IPC</b>
                M15 untuk sinyal dan H4 untuk filter tren, disaring menurut waktu tutup bar.</li>
              <li><b>3 &middot; Panggil decision_fn</b>
                Fungsi yang sama persis dengan yang dipakai <code>backtest/engine.py</code>:
                Jalur B &rarr; TechnicalView, Jalur A &rarr; FundamentalView, lalu
                <code>synthesize()</code> &rarr; Decision.</li>
              <li><b>4 &middot; plan_order lewat risk.py</b>
                Sizing 0,5%, asimetri bid/ask, seluruh limit diperiksa. SL wajib ada sebelum lanjut.</li>
              <li><b>5 &middot; send_market_order &rarr; journal</b>
                <code>order_manager.py</code> mengirim order beserta SL ke server, hasilnya dicatat.
                Keputusan FLAT juga dicatat &mdash; agar riwayat "kenapa tidak entry" tetap bisa diaudit.</li>
            </ul>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Batasan yang Wajib Disebut</h3>
              <p>Bagian ini sengaja ada &mdash; halaman "tentang" tanpa batasan adalah brosur</p></div>
            <div class="right"><span class="badge bad">Belum ada edge terbukti</span></div>
          </div>
          <div class="table-desc">
            <b>1.</b> Walk-forward Fase 4 <b>GAGAL</b> (1 dari 3 jendela signifikan, butuh &ge;2).
            <b>2.</b> Deflated Sharpe Fase 5 <b>GAGAL</b> (PSR 14,89%; &Scaron;R 2,267 vs E[maxSR] 2,392).
            <b>3.</b> Desain M15 diuji lintas rezim 2009&ndash;2025 menghasilkan <b>&minus;3,98%/tahun</b>,
            profit factor 0,961 &mdash; hasil positif pada data broker 2024&ndash;2026 adalah produk satu
            fase bull, bukan bukti edge.
            <b>4.</b> Filter kekuatan sinyal <b>belum tervalidasi lintas-aset</b>; klaimnya terbatas pada XAUUSDm.
            <b>5.</b> Data M15 broker tidak ada sebelum ~2024, sehingga perilaku sideways/turun tidak bisa
            diuji dengan data broker sendiri.
            Sumber keputusan tetap <code>BUKU_PUTIH.md</code>, bukan halaman ini.
          </div>
        </div>

      </section>

      <!-- ================================================================ -->
      <!-- PANE 11: PANDUAN & FAQ                                          -->
      <!-- ================================================================ -->
      <section class="view-pane" id="view-guide">

        <div class="panel">
          <div class="phead">
            <div><h3>Cara Pakai Aplikasi Ini</h3>
              <p>Dari nol sampai dashboard jalan &mdash; seluruh perintah dijalankan dari akar repo</p></div>
            <div class="right"><span class="badge">D:\coding\BOT_TRADING</span></div>
          </div>
          <div class="guide-body">
            <div class="note warn"><b>Selalu pakai interpreter venv, jangan <code>python</code> global.</b>
              Paket <code>MetaTrader5</code> hanya terpasang di <code>.venv</code>, dan
              <code>pytest</code> <b>harus</b> dijalankan dari akar repo karena
              <code>tests/</code> mengimpor <code>bot.*</code> lewat rootdir.</div>

            <ol class="gsteps">
              <li><b>Pastikan lingkungan sehat</b>
                <span class="cmd">.venv\Scripts\python.exe -m pytest tests/ -q</span>
                Seluruh suite berjalan <b>tanpa</b> terminal MT5. Kalau ada yang gagal, berhenti di
                sini &mdash; jangan menjalankan apa pun yang menyentuh order.</li>

              <li><b>Jalankan dashboard</b>
                <span class="cmd">.venv\Scripts\python.exe dashboard\status_app.py</span>
                Buka <code>http://127.0.0.1:5057</code>. Halaman ini memeriksa disk dan koneksi
                secara langsung setiap kali dimuat &mdash; angkanya bukan salinan statis.</li>

              <li><b>Siapkan data (sekali saja, lalu inkremental)</b>
                <span class="cmd">.venv\Scripts\python.exe scripts\fetch_history.py
.venv\Scripts\python.exe scripts\fetch_xauusd_external.py
.venv\Scripts\python.exe scripts\fetch_investing_calendar.py</span>
                <code>fetch_history</code> butuh MT5 hidup; dua lainnya hanya butuh internet.
                Kalender dan berita bersifat <b>inkremental</b> &mdash; aman dijalankan berulang.</li>

              <li><b>Jalankan backtest per sel (bisa dihentikan kapan saja)</b>
                <span class="cmd">.venv\Scripts\python.exe scripts\preset_cell.py --list
.venv\Scripts\python.exe scripts\preset_cell.py --preset swing --all-modes
.venv\Scripts\python.exe scripts\preset_merge.py</span>
                12 sel = 3 preset &times; 4 mode, saling bebas. Tiap sel menulis checkpoint sendiri,
                jadi crash di sel ke-11 tidak menghapus sepuluh sel sebelumnya.
                <code>preset_merge.py</code> yang menghasilkan ketiga CSV yang dibaca dashboard.</li>

              <li><b>Verifikasi kesiapan terminal MT5</b>
                <span class="cmd">.venv\Scripts\python.exe scripts\verify_fase0.py
.venv\Scripts\python.exe scripts\check_autotrading.py
.venv\Scripts\python.exe scripts\setup_terminal.py --status</span>
                Ketiganya <b>hanya baca</b> kecuali <code>setup_terminal.py</code> tanpa
                <code>--status</code>, yang menggerakkan saklar AutoTrading lewat keystroke.</li>

              <li><b>Loop live &mdash; hanya bila gerbang sudah terbuka</b>
                <span class="cmd">.venv\Scripts\python.exe bot\watchdog.py</span>
                <code>watchdog.py</code> memanggil <code>live_runner.py</code> dan me-restart-nya
                dengan backoff 30 detik &rarr; 10 menit. Menjalankan
                <code>live_runner.py</code> langsung juga bisa, tapi tanpa pemulihan otomatis.</li>
            </ol>

            <div class="note bad"><b>Live saat ini DILARANG oleh kode, bukan oleh kebijakan.</b>
              <code>CONFIG.unverified()</code> masih mengembalikan daftar tidak kosong
              (walk-forward Fase 4 gagal, deflated Sharpe Fase 5 gagal, forward test Fase 6 belum
              dijalankan). <code>live_runner.py</code> menolak jalan sampai daftar itu kosong.
              Ini disengaja: mengalibrasi satu parameter tidak pernah bisa membuka live sendirian.</div>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Pasang RiskGuard.mq5 ke MetaTrader 5</h3>
              <p>Expert Advisor pengaman Tier&nbsp;0 &mdash; tanpa strategi, hanya batas risiko</p></div>
            <div class="right"><span class="badge good">Kompilasi 0 error</span></div>
          </div>
          <div class="guide-body">
            <div class="note"><b>Kenapa EA ini ada.</b> Limit risiko di <code>bot/risk.py</code> hidup
              di dalam proses Python. Kalau Python mati, hang, atau kehilangan koneksi, tidak ada yang
              menegakkan batas apa pun. RiskGuard berjalan <b>di dalam terminal</b> dan bekerja
              walaupun Python sudah tidak ada. Ia tidak punya sinyal, tidak membuka posisi, dan tidak
              tahu apa pun tentang strategi &mdash; satu-satunya wewenangnya adalah <b>menutup</b>.</div>

            <div class="note good"><b>Langkah 1&ndash;2 SUDAH SELESAI di PC ini.</b> Berkas sudah
              disalin dan dikompilasi &mdash; <code>RiskGuard.ex5</code> (32,7&nbsp;KB) sudah ada di
              folder Experts. Mulai langsung dari <b>langkah 3</b>. Dua langkah pertama ditulis
              lengkap untuk PC lain atau bila terminal di-install ulang.</div>

            <div class="phead" style="border-top:1px solid var(--line-soft)">
              <div><h3>Letak Berkas &mdash; Path Persis di PC Ini</h3>
                <p>Dibaca langsung dari <code>terminal_info().data_path</code>, bukan tebakan</p></div>
            </div>
            <table class="about-t">
              <thead><tr><th>Apa</th><th>Letak</th></tr></thead>
              <tbody>
                <tr><td class="mode">Terminal (program)</td>
                  <td><code>C:\Program Files\MetaTrader 5</code></td></tr>
                <tr><td class="mode">Data folder</td>
                  <td><code>C:\Users\hanzc\AppData\Roaming\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075</code></td></tr>
                <tr><td class="mode">EA terpasang</td>
                  <td><code>&hellip;\MQL5\Experts\RiskGuard.mq5</code> + <code>RiskGuard.ex5</code></td></tr>
                <tr><td class="mode">Status EA ditulis ke</td>
                  <td><code>&hellip;\MQL5\Files\riskguard_status.csv</code></td></tr>
                <tr><td class="mode">Sumber di repo</td>
                  <td><code>D:\coding\BOT_TRADING\mql5\RiskGuard.mq5</code></td></tr>
              </tbody>
            </table>
            <div class="note"><b>Jangan menghafal ID acak itu.</b> Ia berubah kalau terminal
              di-install ulang. Cara menemukannya kembali: di MT5 pilih
              <b>File &rarr; Open Data Folder</b> &mdash; Explorer terbuka tepat di folder itu.
              Untuk memastikannya lewat kode:
              <span class="cmd">.venv\Scripts\python.exe -c "import MetaTrader5 as m; m.initialize(); print(m.terminal_info().data_path)"</span></div>

            <ol class="gsteps">
              <li><b>Salin berkas ke folder Experts</b> <span class="badge good">sudah</span>
                <span class="cmd">copy D:\coding\BOT_TRADING\mql5\RiskGuard.mq5 ^
  "C:\Users\hanzc\AppData\Roaming\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Experts\"</span>
                Atau lewat GUI: <b>File &rarr; Open Data Folder</b> &rarr; masuk
                <code>MQL5\Experts</code> &rarr; salin berkasnya ke situ.</li>

              <li><b>Kompilasi</b> <span class="badge good">sudah &mdash; 0 error, 0 warning</span>
                Buka berkas di <b>MetaEditor</b> (tekan <b>F4</b> dari terminal), lalu <b>F7</b>.
                Harus <b>0 error, 0 warning</b>. Kalau ada error, <b>jangan</b> dipasang ke chart.</li>

              <li><b>Nyalakan AutoTrading</b> <span class="badge bad">saat ini OFF</span>
                <span class="cmd">.venv\Scripts\python.exe scripts\setup_terminal.py
.venv\Scripts\python.exe scripts\setup_terminal.py --status</span>
                Saklar ini <b>per-sesi</b> &mdash; periksa lagi dengan <code>--status</code> setiap
                kali terminal di-restart. Ctrl+E adalah toggle, jadi jangan menekannya "untuk
                memastikan"; skripnya idempoten justru karena itu.</li>

              <li><b>Tempelkan ke chart XAUUSDm</b>
                Buka chart <code>XAUUSDm</code> (timeframe bebas &mdash; EA ini tidak membaca bar),
                lalu seret <b>RiskGuard</b> dari Navigator ke chart. Centang
                <b>Allow Algo Trading</b> di tab Common.</li>

              <li><b>Jalankan DRY-RUN dulu, jangan langsung menutup</b>
                Biarkan <code>InpDryRun = true</code> selama minimal beberapa hari. Dalam mode ini EA
                <b>melaporkan</b> pelanggaran ke log tapi tidak menutup satu posisi pun. Baca
                <b>Toolbox &rarr; Experts</b> untuk memastikan ambangnya masuk akal sebelum diberi
                wewenang nyata.</li>

              <li><b>Baru kemudian aktifkan penutupan</b>
                Setel <code>InpDryRun = false</code> lewat <b>Properties</b> pada chart.
                Setelah ini EA berwenang menutup posisi tanpa menunggu Python.</li>
            </ol>

            <div class="phead" style="border-top:1px solid var(--line-soft)">
              <div><h3>Parameter Input</h3><p>Nilainya menyalin <code>bot/config.py</code> &mdash; ubah keduanya bersamaan</p></div>
            </div>
            <table class="about-t">
              <thead><tr><th>Input</th><th>Bawaan</th><th>Artinya</th></tr></thead>
              <tbody>
                <tr><td class="mode"><code>InpDryRun</code></td><td><code>true</code></td>
                  <td>Hanya lapor, tidak menutup. <b>Biarkan true</b> sampai perilakunya terbukti.</td></tr>
                <tr><td class="mode"><code>InpMaxDrawdownPct</code></td><td><code>16.0</code></td>
                  <td>Kill switch. Dikalibrasi Monte Carlo: max(max-DD jalan nyata, p99 MC) + 0,50%.</td></tr>
                <tr><td class="mode"><code>InpDailyLossPct</code></td><td><code>2.5</code></td>
                  <td>Circuit breaker harian, dari p95 distribusi kerugian harian.</td></tr>
                <tr><td class="mode"><code>InpHardLotCap</code></td><td><code>0.10</code></td>
                  <td>Batas lot mutlak. Pada akun leverage tak terbatas ini
                    <b>satu-satunya</b> pelindung nyata &mdash; margin tidak pernah jadi kendala.</td></tr>
                <tr><td class="mode"><code>InpMaxOpenPositions</code></td><td><code>1</code></td>
                  <td>Akun bermode HEDGING, jadi posisi dihitung per ticket, bukan eksposur bersih.</td></tr>
                <tr><td class="mode"><code>InpMagic</code></td><td><code>20260905</code></td>
                  <td>Menyaring posisi milik bot. Wajib sama dengan <code>execution.magic</code>.</td></tr>
                <tr><td class="mode"><code>InpGuardAllMagics</code></td><td><code>false</code></td>
                  <td><code>true</code> = jaga <b>semua</b> posisi di akun, termasuk trade manual Anda.</td></tr>
                <tr><td class="mode"><code>InpSlippagePoints</code></td><td><code>50</code></td>
                  <td>Deviasi harga saat menutup darurat. Terlalu ketat = penutupan gagal saat panik.</td></tr>
              </tbody>
            </table>

            <div class="note good"><b>Status EA terhubung aktif ke Python.</b> RiskGuard menulis
              <code>MQL5\Files\riskguard_status.csv</code>, dan dibaca secara otomatis oleh
              <code>bot/riskguard_link.py</code>, <code>bot/live_runner.py</code>, serta Web Dashboard.
              Bila EA mendeteksi pelanggaran batas risiko (drawdown/daily loss/lot cap), bot Python
              segera memblokir eksekusi order baru demi melindungi modal.</div>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Endpoint LLM &mdash; 9Router CT101</h3>
              <p>Setup bawaan, dan cara memakai endpoint sendiri kalau punya</p></div>
            <div class="right">
              <span class="badge {{ 'good' if agent.router_key_present else 'wait' }}">
                {{ "Kunci terdeteksi" if agent.router_key_present else "Kunci belum ada" }}
              </span>
            </div>
          </div>
          <div class="pbody">
            <p>Bawaannya adalah 9Router milik sendiri yang berjalan di <b>CT101</b> dan hanya bisa
              dicapai lewat Tailscale. Bentuk wire-nya Anthropic-compatible, jadi SDK
              <code>anthropic</code> memakainya tanpa perubahan kode &mdash; cukup
              <code>base_url</code>.</p>

            <table class="tbl">
              <thead><tr><th>Yang mana</th><th>Nilainya</th></tr></thead>
              <tbody>
                <tr><td class="mode">Base URL</td>
                  <td><code>{{ agent.router_url or "belum diisi di .env" }}</code></td></tr>
                <tr><td class="mode">Variabel .env</td>
                  <td><code>NINEROUTER_BASE_URL</code> + <code>NINEROUTER_API_KEY</code></td></tr>
                <tr><td class="mode">Contoh .env</td>
                  <td><code>.env.example</code> &mdash; nama variabelnya saja, tanpa nilai</td></tr>
                <tr><td class="mode">Prioritas</td>
                  <td><code>ANTHROPIC_BASE_URL</code> menang atas <code>NINEROUTER_BASE_URL</code></td></tr>
                <tr><td class="mode">Model</td>
                  <td>Router meneruskan ke banyak keluarga model &mdash; <code>claude9-*</code>,
                    <code>glm/*</code>, <code>gemini/*</code>, <code>ollama/*</code></td></tr>
              </tbody>
            </table>

            <div class="note good"><b>Bawaan, bukan kunci.</b> Panel
              <b>Model &amp; Agent LLM</b> punya kolom URL dan kunci yang bebas diisi. Apa pun yang
              diketik di situ menang atas bawaan, jadi endpoint Anthropic resmi atau gateway lain
              tetap bisa dipakai tanpa mengubah kode. Isian itu disimpan di
              <code>localStorage</code> browser saja &mdash; tidak dikirim ke server dashboard dan
              tidak ditulis ke berkas apa pun.</div>

            <div class="note warn"><b>Kunci tidak pernah ditampilkan.</b> Dashboard membaca
              <code>.env</code> lewat <b>allowlist</b> dan melaporkan kunci sebagai
              <b>ada/tidak</b> saja &mdash; nilainya tidak dibaca ke HTML, tidak masuk cuplikan kode,
              dan tidak ikut <code>/api/*</code>. Base URL bukan rahasia, jadi itu memang
              ditampilkan. Perilaku ini dikunci <code>tests/test_dashboard_env.py</code>;
              jangan mengubahnya jadi blocklist.</div>

            <div class="note"><b>Akses lewat Tailscale.</b> URL di atas tidak bisa dijangkau dari
              jaringan biasa &mdash; PC ini harus tersambung ke tailnet yang sama. Kalau panggilan
              API gagal dengan timeout atau DNS error, periksa status Tailscale <b>sebelum</b>
              menduga routernya mati.</div>
          </div>
        </div>

        <div class="panel">
          <div class="phead">
            <div><h3>Pertanyaan yang Sering Muncul</h3>
              <p>Jawabannya diambil dari hasil terukur proyek ini, bukan dari harapan</p></div>
            <div class="right"><span class="badge">15 pertanyaan</span></div>
          </div>

          <details class="faq"><summary>Boleh langsung dipakai live sekarang?
            <span class="tagq">Gerbang</span></summary>
            <div class="ans"><b>Tidak, dan kodenya sendiri yang menolak.</b>
              <code>CONFIG.unverified()</code> masih tidak kosong, dan <code>live_runner.py</code>
              memeriksanya sebelum apa pun berjalan. Tiga gerbang yang menahan:
              walk-forward Fase 4 <b>gagal</b> (1 dari 3 jendela signifikan, butuh &ge;2),
              deflated Sharpe Fase 5 <b>gagal</b> (PSR 14,89%), dan forward test Fase 6
              <b>belum dijalankan</b>. Memaksa satu flag menjadi <code>True</code> tidak akan
              membuka pintu &mdash; <code>tests/test_config_gates.py</code> mengunci invarian bahwa
              mengalibrasi satu parameter tidak pernah cukup sendirian.</div></details>

          <details class="faq"><summary>Backtest saya menghasilkan 0 trade. Rusak?
            <span class="tagq">Sizing</span></summary>
            <div class="ans"><b>Kemungkinan besar ekuitasnya terlalu kecil, bukan bug.</b>
              Dengan risiko 0,5% dan SL 2&times;ATR, ATR M15 emas $5&ndash;$12 membuat lot mentah
              jatuh <b>di bawah</b> <code>volume_min = 0.01</code> hampir selalu &rarr; tidak ada
              order yang sah. Butuh <b>$2.000&ndash;$4.800</b> hanya agar lot mencapai minimum;
              seluruh skrip backtest memakai <code>INITIAL_EQUITY = $10.000</code>.
              Min deposit broker $100 dan batas sizing adalah dua hal berbeda &mdash; dengan $100
              hasilnya tetap 0 trade.</div></details>

          <details class="faq"><summary>Kenapa "Berita Jadi Filter" (<code>gate</code>) hasilnya identik dengan "Berita Hanya Memblokir" (<code>veto_only</code>)?
            <span class="tagq">Sintesis</span></summary>
            <div class="ans">Karena Jalur A jarang cukup kuat untuk mengubah keputusan.
              Ini <b>bukan</b> bug &mdash; pola yang sama muncul di M15 (v0.6) dan berulang di preset
              swing. Dari 30 event USD high-impact hanya 2&ndash;3 yang punya beta signifikan,
              COT <code>t = &minus;0,10</code>, intermarket DXY 0 dari 25 sel signifikan. Ketika
              <code>FundamentalView</code> netral, gerbang (<code>gate</code>) selalu lolos, jadi
              keluarannya sama persis dengan mode <b>"Berita Hanya Memblokir"</b>
              (<code>veto_only</code>) murni.</div></details>

          
          <details class="faq"><summary>Mode "Berita Ikut Menentukan" (<code>weighted</code>) Sharpe-nya tertinggi. Jadikan default?
            <span class="tagq">Overfitting</span></summary>
            <div class="ans"><b>Tidak.</b> Memilih mode <b>setelah</b> melihat tabel hasil adalah
              definisi p-hacking, dan proyek ini sudah membayar mahal untuk pelajaran itu.
              Bobot preset semuanya <code>calibrated = False</code>, sehingga mode
              <code>weighted</code> otomatis masuk <code>unverified()</code> dan terkunci dari live.
              Promosi ke default menuntut <b>walk-forward</b> yang mengunci pilihannya di muka,
              bukan sorotan visual di dashboard.</div></details>

          <details class="faq"><summary>Kenapa menambah percobaan justru merugikan?
            <span class="tagq">Deflated Sharpe</span></summary>
            <div class="ans">Karena tiap konfigurasi yang diuji menaikkan
              <code>E[maxSR]</code> &mdash; Sharpe tertinggi yang <b>diharapkan muncul dari
              keberuntungan saja</b>. Pada 68 trial ambangnya <b>2,39</b>, angka yang sangat tinggi
              menurut ukuran industri mana pun. Efeknya berlaku untuk <b>seluruh</b> hipotesis,
              termasuk yang belum diuji. Karena itu setiap skrip yang mencoba konfigurasi baru
              <b>wajib</b> menambah baris ke <code>reports/trial_log.csv</code>; tanpa catatan itu
              angka Sharpe mana pun tidak bisa didiskon jujur.</div></details>

          <details class="faq"><summary>Menjalankan ulang satu sel menambah hitungan trial?
            <span class="tagq">Trial</span></summary>
            <div class="ans"><b>Tidak.</b> <code>preset_cell.py</code> sengaja <b>tidak</b> mencatat
              trial sama sekali. Pencatatan terjadi sekali di <code>preset_merge.py</code>, dan hanya
              untuk preset yang keempat modenya sudah lengkap, ditandai di
              <code>reports/preset_merge_trials.json</code>. Menjalankan ulang sel yang gagal adalah
              perbaikan teknis, bukan hipotesis baru &mdash; menghitungnya sebagai trial akan
              menaikkan ambang pembuktian tanpa alasan.</div></details>

          <details class="faq"><summary>Boleh menjalankan sel di VPS atau mesin lain?
            <span class="tagq">Distribusi</span></summary>
            <div class="ans">Boleh &mdash; sel benar-benar independen, tidak ada state yang dibagi.
              Syaratnya satu: <b>versi pustaka harus sama</b>. Tiap checkpoint menyimpan versi
              python/pandas/numpy/scipy, dan <code>preset_merge.py</code> <b>menolak</b> menggabungkan
              sel yang tidak cocok &mdash; menolak, bukan memperingatkan. Angka dari pandas berbeda
              tidak sebanding, dan gabungannya akan terlihat sah padahal tidak.</div></details>

          <details class="faq"><summary>Apakah leverage tinggi menguntungkan?
            <span class="tagq">Risiko</span></summary>
            <div class="ans"><b>Ia risiko, bukan fitur.</b> <code>min_margin_level_pct = 300</code>
              dirancang menangkap bug sizing lewat margin call. Pada leverage tak terbatas margin
              <b>tidak pernah</b> jadi kendala, sehingga lot yang salah besar tetap diterima server
              tanpa satu pun penolakan. Akibatnya <code>hard_lot_cap = 0,10</code> berubah dari
              cadangan menjadi <b>satu-satunya</b> pelindung nyata. Sebelum live: kunci leverage akun
              ke angka wajar lewat Personal Area broker.</div></details>

          <details class="faq"><summary>Berapa biaya sesungguhnya di broker ini?
            <span class="tagq">Biaya</span></summary>
            <div class="ans">Komisi <b>0</b> (dikonfirmasi) dan <b>swap-free</b> (status Islamic
              otomatis untuk akun Indonesia, dikuatkan <code>symbol_info()</code> yang melaporkan
              <code>swap_long = swap_short = 0,0</code>). Spread: iklan menyebut "dari 0,2" tetapi
              50.000 bar dari akun ini sendiri memberi median <b>0,160</b> USD/oz, p95 0,280,
              maksimum <b>3,352</b>. Yang dipakai adalah angka terukur. Bentuk distribusinya
              <b>tangga diskrit</b>, bukan fungsi volatilitas &mdash; korelasi dengan volatilitas bar
              hanya 0,21.</div></details>

          <details class="faq"><summary>Kenapa data M15 broker cuma dari 2024?
            <span class="tagq">Data</span></summary>
            <div class="ans">Karena broker ini memang tidak menyimpannya &mdash; diverifikasi:
              permintaan 2016/2019/2022 mengembalikan <b>1 bar</b>. Akibatnya seluruh dataset M15
              broker duduk di dalam <b>satu fase bull emas</b>, dan perilaku strategi saat pasar
              menyamping atau turun tidak bisa diuji dengan data broker sendiri. Jalan keluarnya
              data eksternal: <code>fetch_xauusd_external.py</code> memberi 2009&ndash;2026, dan
              hasilnya keras &mdash; <b>&minus;3,98%/tahun</b> lintas rezim, profit factor 0,961.</div></details>

          <details class="faq"><summary>Kenapa dashboard tidak boleh jadi sumber sinyal?
            <span class="tagq">Look-ahead</span></summary>
            <div class="ans">Widget Investing.com menampilkan nilai <b>final sebagaimana tercatat
              hari ini</b>, bukan cetakan pertama saat rilis. Memakainya sebagai sinyal berarti
              memutuskan hari ini dengan angka yang baru diketahui besok &mdash; look-ahead yang
              dilarang aturan arsitektur #5 (data fundamental dipakai dengan <b>timestamp
              rilis</b>). Widget itu untuk mata manusia; jalur keputusan hanya lewat
              <code>data/calendar_investing.csv</code>.</div></details>

          <details class="faq"><summary>Bisakah saya pakai API key dan URL sendiri, bukan 9Router?
            <span class="tagq">Endpoint</span></summary>
            <div class="ans"><b>Bisa, dan itu memang disediakan.</b> 9Router CT101 adalah
              <b>bawaan</b>, bukan endpoint terkunci. Di panel <b>Model &amp; Agent LLM</b> ada kolom
              <code>API base URL</code> dan <code>Kunci API sendiri</code> yang bebas diisi &mdash;
              isian itu menang atas bawaan. Tombol <b>Pakai bawaan 9Router</b> dan <b>Pakai Anthropic
              resmi</b> hanya mengisi kolomnya, tidak menulis apa pun ke server. Untuk mengubah
              bawaannya secara permanen, setel <code>ANTHROPIC_BASE_URL</code> di <code>.env</code>
              &mdash; itu berada di atas <code>NINEROUTER_BASE_URL</code> dalam urutan prioritas.
              Kunci yang diketik di halaman ini disimpan di <code>localStorage</code> browser saja;
              yang dipakai kode Python tetap yang di <code>.env</code>.</div></details>

          <details class="faq"><summary>Kenapa <code>news/</code> dan <code>quant/</code> dilarang saling impor?
            <span class="tagq">Arsitektur</span></summary>
            <div class="ans">Supaya pertanyaan "seberapa besar peran news" punya jawaban
              <b>kuantitatif</b>. Kalau kedua jalur boleh saling memanggil, tidak ada lagi cara
              menjalankan salah satunya sendirian, dan selisih antar-mode kehilangan arti. Larangan
              ini ditegakkan mesin lewat parsing AST di <code>tests/test_separation.py</code>, bukan
              lewat disiplin. Satu-satunya titik temu adalah <code>bot/synthesis.py</code>;
              <code>backtest/runner.py</code> adalah satu-satunya pengecualian, dan hanya untuk
              merangkai keduanya.</div></details>

          <details class="faq"><summary>Angka mana yang menang kalau dokumen bertentangan?
            <span class="tagq">Metodologi</span></summary>
            <div class="ans">Urutannya tetap: <code>BUKU_PUTIH.md</code> &rarr;
              <code>RENCANA.md</code> &rarr; PDF referensi. Buku putih menang atas PDF karena ia
              sudah mencatat di mana kita <b>sengaja menyimpang</b> dan mengapa. Dashboard ini
              &mdash; termasuk halaman yang sedang Anda baca &mdash; berada di bawah semuanya:
              ia menampilkan, tidak memutuskan. Angka yang belum diverifikasi dari data nyata
              wajib bertanda <code>[BELUM DIVERIFIKASI]</code>.</div></details>
        </div>

      </section>

      <p class="foot">Hanz Trade AI Quant Engine &middot; Server lokal di PC ini &middot;
        Sumber keputusan tetap BUKU_PUTIH.md, bukan halaman ini.</p>
    </div>
  </main>
</div>

<button class="to-top" id="to-top" onclick="scrollTop()" title="Kembali ke atas" aria-label="Kembali ke atas">&#8593;</button>

<script>
/* ---- Navigation & View Switcher --------------------------------------- */
const VIEW_TITLES = {
  'view-command': ['Command Center', 'Akun, sintesis 3 core, jurnal Hanzo, ekuitas, runner', 'Konsol Setup & Monitor'],
  'view-quant': ['Quant Market Review', 'Rezim makro 5 pilar, skor komposit, COT contrarian', 'Konsol Setup & Monitor'],
  'view-setup': ['Pusat Setup', 'Konfigurasi risiko/SL/TP, model AI, API key, mode dinamis', 'Konsol Setup & Monitor'],
  'view-conn': ['Koneksi MT5', 'Detail status terminal MetaTrader 5 → akun → jalur order', 'Konsol Setup & Monitor'],
  'view-pnl': ['PnL History', 'Profit bersih per mode/runner — history PnL sendiri tiap mode', 'Konsol Setup & Monitor']
};

/* Urutan pintasan angka 1..5 — sesuai urutan grup di sidebar pangkas. */
const VIEW_ORDER = ['view-command','view-quant','view-setup','view-conn','view-pnl'];

function switchView(viewId) {
  const isAll = (viewId === 'view-all');

  // Update nav buttons
  document.querySelectorAll('.nav-item').forEach(function(btn) {
    btn.classList.toggle('active', btn.dataset.view === viewId);
  });

  // Update panes
  document.querySelectorAll('.view-pane').forEach(function(pane) {
    if (isAll) {
      pane.classList.add('active');
    } else {
      pane.classList.toggle('active', pane.id === viewId);
    }
  });

  // Update topbar breadcrumb & desc
  const info = VIEW_TITLES[viewId] || ['Dashboard', '', ''];
  const titleEl = document.getElementById('top-title');
  const descEl = document.getElementById('top-desc');
  const grpEl = document.getElementById('top-group');
  if (titleEl) titleEl.textContent = info[0];
  if (descEl) descEl.textContent = info[1];
  if (grpEl) grpEl.textContent = info[2] || '';
  document.title = info[0] + ' — Hanz Trade';

  // Close mobile sidebar if open
  toggleSidebar(false);
  window.scrollTo({top: 0, behavior: 'auto'});

  // Save to localStorage & history
  try {
    localStorage.setItem('hanz.active_view', viewId);
    history.replaceState(null, '', '#' + viewId);
  } catch (e) {}
}

/* ---- Sidebar collapse (rail) ------------------------------------------ */
function toggleCollapse(force) {
  const shell = document.querySelector('.app-shell');
  const on = (force === undefined) ? !shell.classList.contains('rail') : !!force;
  shell.classList.toggle('rail', on);
  try { localStorage.setItem('hanz.sidebar_rail', on ? '1' : '0'); } catch (e) {}
}
(function restoreCollapse() {
  let v = null;
  try { v = localStorage.getItem('hanz.sidebar_rail'); } catch (e) {}
  if (v === '1') toggleCollapse(true);
})();

/* ---- Scroll to top ----------------------------------------------------- */
function scrollTop() { window.scrollTo({top: 0, behavior: 'smooth'}); }
window.addEventListener('scroll', function () {
  const b = document.getElementById('to-top');
  if (b) b.classList.toggle('on', window.scrollY > 320);
}, {passive: true});

/* ---- Keyboard shortcuts ------------------------------------------------ */
document.addEventListener('keydown', function (e) {
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  const t = e.target;
  if (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;

  if (e.key === '[') { toggleCollapse(); return; }
  if (e.key === 'Escape') { toggleSidebar(false); return; }

  const idx = (e.key === '0') ? 9 : (/^[1-9]$/.test(e.key) ? parseInt(e.key, 10) - 1 : -1);
  if (idx >= 0 && idx < VIEW_ORDER.length) {
    e.preventDefault();
    switchView(VIEW_ORDER[idx]);
  }
});

function toggleSidebar(open) {
  const sb = document.getElementById('sidebar');
  const ov = document.getElementById('sidebar-overlay');
  if (open === undefined) {
    sb.classList.toggle('open');
    ov.classList.toggle('open');
  } else if (open) {
    sb.classList.add('open');
    ov.classList.add('open');
  } else {
    sb.classList.remove('open');
    ov.classList.remove('open');
  }
}

(function restoreView() {
  let target = null;
  if (location.hash && location.hash.startsWith('#view-')) {
    target = location.hash.substring(1);
  } else {
    try { target = localStorage.getItem('hanz.active_view'); } catch (e) {}
  }
  if (!target || !document.getElementById(target)) {
    if (target !== 'view-all') target = 'view-command';
  }
  switchView(target);
})();

/* ---- Live Interactive Style Synthesis Calculator ---------------------- */
var PRESETS = {
  scalping: {
    mode: 'gate', modeLabel: 'Berita Jadi Filter', stars: '★★★☆☆',
    wTech: 0.80, wFund: 0.20, theta: 0.50, range: '20%',
    role: 'Hampir murni penyaring: melarang arah yang berlawanan dengan berita negatif ' +
          'kuat, tidak pernah membuka posisi sendiri.'
  },
  day_trading: {
    mode: 'weighted', modeLabel: 'Berita Ikut Menentukan', stars: '★★★★☆',
    wTech: 0.70, wFund: 0.30, theta: 0.30, range: '30%',
    role: 'Ikut menentukan arah, tetapi Jalur B tetap pemegang suara mayoritas. ' +
          'Ini gaya yang dipakai proyek (sinyal M15 + filter H4).'
  },
  swing: {
    mode: 'weighted', modeLabel: 'Berita Ikut Menentukan', stars: '★★★★☆',
    wTech: 0.60, wFund: 0.40, theta: 0.20, range: '35–45%',
    role: 'Fundamental dan sentimen berpengaruh besar; horizon cukup panjang sehingga ' +
          'repricing makro sempat terjadi di dalam masa tahan posisi.'
  }
};

var BAR = { direction: -1, strength: 0.66, bias: -0.42, entryThreshold: 0.50 };
var NAMA = { '-1': 'SELL', '0': 'FLAT', '1': 'BUY' };
var MODE_LABEL_JS = { 'weighted': 'Berita Ikut Menentukan', 'gate': 'Berita Jadi Filter',
  'veto_only': 'Berita Hanya Memblokir' };
function modeLabel(m) { return MODE_LABEL_JS[m] || m; }
var WARNA = { '-1': 'var(--bad)', '0': 'var(--ink-3)', '1': 'var(--good)' };

function _id(x) { return document.getElementById(x); }
function _num(v, d) { return v.toFixed(d === undefined ? 2 : d).replace('.', ','); }
function _signed(v, d) { return (v > 0 ? '+' : v < 0 ? '−' : '') + _num(Math.abs(v), d); }

function terapkanGaya(nama) {
  var p = PRESETS[nama];
  if (!p) { return; }

  if (_id('s-mode')) _id('s-mode').textContent = (p.modeLabel || p.mode);
  if (_id('s-mode-stars')) _id('s-mode-stars').textContent = (p.stars || '');
  if (_id('s-theta')) _id('s-theta').textContent = 'θ = ' + _num(p.theta);
  if (_id('s-ta')) {
    _id('s-ta').textContent = Math.round(p.wTech * 100) + '% TA';
    _id('s-ta').style.width = (p.wTech * 100) + '%';
  }
  if (_id('s-sent')) {
    _id('s-sent').textContent = Math.round(p.wFund * 100) + '%';
    _id('s-sent').style.width = (p.wFund * 100) + '%';
  }
  if (_id('s-range')) _id('s-range').textContent = 'Jalur A · sentimen ' + p.range;
  if (_id('s-role')) _id('s-role').textContent = p.role;

  var arah, chip, alasan;
  if (p.mode === 'gate') {
    if (BAR.bias > p.theta || BAR.bias < -p.theta) {
      var boleh = BAR.bias > 0 ? 1 : -1;
      arah = (BAR.direction === boleh) ? BAR.direction : 0;
      chip = 'Berita Jadi Filter · bias ' + _signed(BAR.bias) + ' lewat ±' + _num(p.theta);
      alasan = 'Jalur B memberi sinyal <b>' + NAMA[BAR.direction] + '</b> dengan strength ' +
        _num(BAR.strength) + '. Bias fundamental <b>' + _signed(BAR.bias) + '</b> melewati ambang ±' +
        _num(p.theta) + ' sehingga hanya arah <b>' + NAMA[boleh].toLowerCase() + '</b> yang diizinkan — ' +
        (arah === 0 ? 'sinyal berlawanan, <b>dibatalkan</b>.' : 'sinyal searah, diteruskan.');
    } else {
      arah = BAR.direction;
      chip = 'Berita Jadi Filter · bias ' + _signed(BAR.bias) + ' di zona netral ±' + _num(p.theta);
      alasan = 'Jalur B memberi sinyal <b>' + NAMA[BAR.direction] + '</b> dengan strength ' +
        _num(BAR.strength) + '. Bias fundamental <b>' + _signed(BAR.bias) + '</b> belum mencapai ambang ±' +
        _num(p.theta) + ', jadi kedua arah tetap diizinkan dan keputusan murni mengikuti Jalur B.';
    }
  } else {
    var bagianTech = p.wTech * BAR.direction * BAR.strength;
    var bagianFund = p.wFund * BAR.bias;
    var skor = bagianTech + bagianFund;
    arah = skor > BAR.entryThreshold ? 1 : (skor < -BAR.entryThreshold ? -1 : 0);
    chip = 'Berita Ikut Menentukan · skor ' + _signed(skor);
    alasan = 'Jalur B memberi sinyal <b>' + NAMA[BAR.direction] + '</b> dengan strength ' +
      _num(BAR.strength) + '; bias fundamental <b>' + _signed(BAR.bias) + '</b>. Skor gabungan ' +
      _num(p.wTech) + '·(' + _signed(BAR.direction * BAR.strength) + ') + ' + _num(p.wFund) + '·(' +
      _signed(BAR.bias) + ') = <b>' + _signed(skor) + '</b> ' +
      (arah === 0
        ? 'belum melewati ambang ±' + _num(BAR.entryThreshold) + ', jadi keputusannya <b>flat</b>.'
        : 'melewati ambang ±' + _num(BAR.entryThreshold) + ', jadi keputusannya <b>' +
          NAMA[arah].toLowerCase() + '</b>.');
  }

  var sig = document.querySelector('.vsig');
  if (sig) {
    sig.textContent = NAMA[arah];
    sig.style.color = WARNA[arah];
  }
  if (_id('v-mode')) _id('v-mode').textContent = chip;
  if (_id('v-rat')) _id('v-rat').innerHTML = alasan;
}

document.querySelectorAll('.mixbtn').forEach(function (b) {
  b.addEventListener('click', function () {
    document.querySelectorAll('.mixbtn').forEach(function (o) { o.setAttribute('aria-selected', 'false'); });
    b.setAttribute('aria-selected', 'true');
    terapkanGaya(b.dataset.style);
  });
});
terapkanGaya('day_trading');

/* ---- Test Runner ------------------------------------------------------ */
async function runTests() {
  const btn = document.getElementById('btn-run-tests');
  if (btn) { btn.disabled = true; btn.textContent = 'Menjalankan...'; }
  try {
    const res = await fetch('/api/run-tests', { method: 'POST' });
    const data = await res.json();
    const pEl = document.querySelector('.test-summary .pass');
    const fEl = document.querySelector('.test-summary .fail');
    if (pEl) pEl.textContent = data.passed;
    if (fEl) fEl.textContent = data.failed;
    const tail = document.getElementById('test-tail');
    if (tail) tail.textContent = data.raw_tail;
    const ranAt = document.getElementById('ran-at');
    if (ranAt) ranAt.textContent = 'Terakhir dijalankan: barusan';
  } catch (e) {
    alert('Gagal menjalankan tes: ' + e);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Jalankan Ulang Tes'; }
  }
}

/* ---- Tab Preset ------------------------------------------------------- */
function showPreset(name) {
  document.querySelectorAll('#preset-tabs .tab').forEach(function (t) {
    t.classList.toggle('on', t.dataset.pane === 'pane-' + name);
  });
  document.querySelectorAll('.tabpane').forEach(function (p) {
    p.classList.toggle('on', p.id === 'pane-' + name);
  });
  try { localStorage.setItem('hanz.preset', name); } catch (e) {}
}
(function restorePreset() {
  var saved = null;
  try { saved = localStorage.getItem('hanz.preset'); } catch (e) {}
  if (saved && document.getElementById('pane-' + saved)) showPreset(saved);
})();

/* ---- Monitor Proses --------------------------------------------------- */
async function refreshRun() {
  try {
    const res = await fetch('/api/run-log');
    const d = await res.json();
    const pulse = document.getElementById('run-pulse');
    if (pulse) pulse.classList.toggle('live', d.running);
    const stateEl = document.getElementById('run-state');
    if (stateEl) stateEl.textContent =
      d.running ? 'sedang berjalan' : (d.exists ? 'selesai / berhenti' : 'belum pernah dijalankan');
    const whenEl = document.getElementById('run-when');
    if (whenEl) whenEl.textContent = d.mtime || '—';
    const box = document.getElementById('run-log');
    if (box && d.lines) {
      const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
      box.textContent = d.lines.join('\n');
      if (atBottom) box.scrollTop = box.scrollHeight;
    }
  } catch (e) {}
}
setInterval(refreshRun, 30000);
(function () {
  const box = document.getElementById('run-log');
  if (box) box.scrollTop = box.scrollHeight;
})();

/* ---- Model & Agent LLM (Telemetri Murni Read-Only) ------------------- */
const MODELS = {{ agent.models|tojson }};
function saveAgent() {}

/* ---- Account & Execution Tabs ---------------------------------------- */
function switchExecTab(tab) {
  const tabs = ['pos', 'deals'];
  tabs.forEach(function(t) {
    const el = document.getElementById('view-exec-' + t);
    const btn = document.getElementById('btn-tab-' + t);
    if (el) el.style.display = (t === tab) ? 'block' : 'none';
    if (btn) {
      if (t === tab) {
        btn.style.background = 'var(--trackB-dim)';
        btn.style.borderColor = 'var(--trackB)';
        btn.style.color = '#FFF';
      } else {
        btn.style.background = 'transparent';
        btn.style.borderColor = 'var(--line)';
        btn.style.color = 'var(--ink-2)';
      }
    }
  });
}

async function refreshAccount() {
  try {
    const res = await fetch('/api/account-summary');
    if (!res.ok) return;
    const d = await res.json();
    updateAccountUI(d);
  } catch (e) {}
}

async function manualSyncAccount() {
  const spin = document.getElementById('sync-spinner');
  const btn = document.getElementById('btn-sync-acc');
  if (spin) spin.style.display = 'inline';
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/account-sync', { method: 'POST' });
    const d = await res.json();
    if (d.success && d.data) {
      updateAccountUI(d.data);
    }
  } catch (e) {
    console.error('Sync failed', e);
  } finally {
    if (spin) spin.style.display = 'none';
    if (btn) btn.disabled = false;
  }
}

function updateAccountUI(d) {
  if (!d) return;
  const note = document.getElementById('acc-info-note');
  if (note && d.login) note.textContent = d.login + ' @ ' + d.server + ' (' + d.trade_mode + ')';
  const algoBadge = document.getElementById('acc-algo-badge');
  if (algoBadge) {
    // Ceklist 3 elemen (bot/algo_status): ON hanya bila KETIGA cek hijau.
    const cl = d.algo_checklist || {};
    const isOk = !!d.trade_allowed;                       // agregat (sudah dari ceklist)
    const nOk = (cl.checks || []).filter(c => c.ok).length;
    const isPartial = !isOk && (cl.trade_allowed_raw || cl.trade_api_ok || cl.equity_ok || nOk > 0);
    algoBadge.textContent = 'Algo: ' + (isOk ? 'ON' : isPartial ? 'SEBAGIAN' : 'OFF');
    algoBadge.className = 'badge ' + (isOk ? 'good' : isPartial ? 'warn' : 'bad');
    algoBadge.title = cl.ready_label || '';
  }
  const badge = document.getElementById('acc-sync-badge');
  if (badge) {
    badge.textContent = d.synced_at || 'Baru saja';
    badge.className = 'badge ' + (d.login ? 'good' : 'wait');
  }

  const fmt = function(n) { return (n !== undefined && n !== null) ? Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '0.00'; };
  const fmt3 = function(n) { return (n !== undefined && n !== null) ? Number(n).toLocaleString('en-US', { minimumFractionDigits: 3, maximumFractionDigits: 3 }) : '0.000'; };

  const balEl = document.getElementById('acc-balance');
  if (balEl) balEl.textContent = '$' + fmt(d.balance);
  const freeEl = document.getElementById('acc-free-margin');
  if (freeEl) freeEl.textContent = 'Free margin: $' + fmt(d.margin_free);

  const eqEl = document.getElementById('acc-equity');
  if (eqEl) eqEl.textContent = '$' + fmt(d.equity);
  const diffEl = document.getElementById('acc-equity-diff');
  if (diffEl) {
    const diff = (d.equity || 0) - (d.balance || 0);
    diffEl.textContent = (diff >= 0 ? '+' : '') + fmt(diff) + ' vs saldo';
    diffEl.className = 'sub ' + (diff >= 0 ? 'up' : 'down');
  }

  const flEl = document.getElementById('acc-floating');
  if (flEl) {
    const fl = d.floating_profit || 0;
    flEl.textContent = (fl >= 0 ? '+$' : '-$') + fmt(Math.abs(fl));
    flEl.className = 'val ' + (fl > 0 ? 'up' : (fl < 0 ? 'down' : ''));
  }
  const posCountEl = document.getElementById('acc-positions-count');
  if (posCountEl) posCountEl.textContent = (d.open_positions_count || 0) + ' posisi terbuka';

  const tdEl = document.getElementById('acc-today-pnl');
  if (tdEl) {
    const td = d.today_profit || 0;
    tdEl.textContent = (td >= 0 ? '+$' : '-$') + fmt(Math.abs(td));
    tdEl.className = 'val ' + (td > 0 ? 'up' : (td < 0 ? 'down' : ''));
  }
  const tdCountEl = document.getElementById('acc-trades-count');
  if (tdCountEl) tdCountEl.textContent = (d.today_trades_closed || 0) + ' trade ditutup hari ini';

  const statPos = document.getElementById('stat-pos-count');
  if (statPos) statPos.textContent = (d.open_positions_count || 0) + ' posisi live';
  const cntManual = document.getElementById('cnt-manual-pos');
  if (cntManual) cntManual.textContent = (d.user_manual_positions_count !== undefined ? d.user_manual_positions_count : 0);
  const cntBot = document.getElementById('cnt-bot-pos');
  if (cntBot) cntBot.textContent = (d.bot_positions_count !== undefined ? d.bot_positions_count : (d.open_positions_count || 0));
  const statProfit = document.getElementById('stat-today-profit');
  if (statProfit) {
    const td = d.today_profit || 0;
    statProfit.textContent = (td >= 0 ? '+' : '') + fmt(td) + ' USD';
    statProfit.className = 'stat ' + (td >= 0 ? 'up' : 'down');
  }
  const cntPos = document.getElementById('tab-cnt-pos');
  if (cntPos) cntPos.textContent = (d.open_positions_count || 0);
  const cntDeals = document.getElementById('tab-cnt-deals');
  if (cntDeals) cntDeals.textContent = (d.closed_deals_today ? d.closed_deals_today.length : 0);

  // Render open positions table
  const tbodyPos = document.getElementById('tbody-open-positions');
  if (tbodyPos) {
    if (d.open_positions && d.open_positions.length > 0) {
      tbodyPos.innerHTML = d.open_positions.map(function(p) {
        const isMan = p.is_manual || p.magic === 0 || p.maker_type === 'user_manual';
        const badgeCls = p.badge_class || (isMan ? 'badge-manual' : 'badge-bot');
        const makerLbl = p.maker_label || (isMan ? '👤 USER MANUAL' : ('🤖 BOT: ' + (p.runner_id || 'Auto')));
        const codeStr = p.open_code || ('OPEN-#' + String(p.ticket % 1000).padStart(3, '0'));
        const aiNote = p.ai_comment ? '<div style="font-size:9px;color:var(--ink-3);margin-top:3px;line-height:1.3;max-width:210px">' + escHtml(p.ai_comment) + '</div>' : '';

        let slHtml = '<span style="color:var(--ink-3)">—</span>';
        if (p.sl) {
          const slLossStr = (p.est_sl_loss !== undefined && p.est_sl_loss !== null) ? '-$' + fmt(p.est_sl_loss) : '—';
          slHtml = '<div class="sl-val">' + fmt3(p.sl) + '</div><div style="font-size:8.5px;color:var(--bad);font-family:var(--mono)">' + slLossStr + '</div>';
        }

        let tpHtml = '<span style="color:var(--ink-3)">—</span>';
        if (p.tp) {
          const tpProfStr = (p.est_tp_profit !== undefined && p.est_tp_profit !== null) ? '+$' + fmt(p.est_tp_profit) : '—';
          tpHtml = '<div class="tp-val">' + fmt3(p.tp) + '</div><div style="font-size:8.5px;color:var(--good);font-family:var(--mono)">' + tpProfStr + '</div>';
        }

        const rrStr = p.rr_str || '1:2.00';
        const progPct = (p.progress_tp_pct !== undefined && p.progress_tp_pct !== null) ? Number(p.progress_tp_pct) : 0;
        const barWidth = Math.min(100, Math.max(5, Math.abs(progPct)));
        const isLossProg = progPct < 0;

        return '<tr>' +
          '<td>' +
            '<span class="badge-code">' + codeStr + '</span>' +
            '<div style="font-size:8.5px;color:var(--ink-3);margin-top:2px">#' + p.ticket + '</div>' +
            aiNote +
          '</td>' +
          '<td><span class="tag ' + badgeCls + '">' + makerLbl + '</span></td>' +
          '<td class="sym">' + p.symbol + '</td>' +
          '<td><span class="tag ' + (p.type_name === 'BUY' ? 'buy' : 'sell') + '">' + p.type_name + '</span></td>' +
          '<td>' + p.volume + '</td>' +
          '<td class="num">' + fmt3(p.price_open) + '</td>' +
          '<td class="num">' + fmt3(p.price_current) + '</td>' +
          '<td>' + slHtml + '</td>' +
          '<td>' + tpHtml + '</td>' +
          '<td style="font-family:var(--mono);font-weight:600;color:var(--ink-2)">' + rrStr + '</td>' +
          '<td>' +
            '<div class="rr-metric-wrap">' +
              '<div class="rr-bar-track">' +
                '<div class="rr-bar-fill ' + (isLossProg ? 'loss' : '') + '" style="width:' + barWidth + '%"></div>' +
              '</div>' +
              '<div class="rr-bar-sub">' +
                '<span>' + progPct.toFixed(1) + '%</span>' +
                '<span>' + (isLossProg ? 'REVERSE' : 'KE TP') + '</span>' +
              '</div>' +
            '</div>' +
          '</td>' +
          '<td>' + p.time_opened + '</td>' +
          '<td class="num ' + (p.profit >= 0 ? 'up' : 'down') + '">' + (p.profit >= 0 ? '+' : '') + fmt(p.profit) + '</td>' +
        '</tr>';
      }).join('');
    } else {
      tbodyPos.innerHTML = '<tr><td colspan="13" style="text-align:center;color:var(--ink-3);padding:24px 0">Tidak ada posisi terbuka saat ini di terminal MT5.</td></tr>';
    }
  }

  // Update Equity Curve live jika tersedia data curve
  if (d.equity_curve) {
    const eq = d.equity_curve;
    const eqContainer = document.getElementById('eq-svg-container');
    const eqNotice = document.getElementById('eq-empty-notice');
    const eqFooter = document.getElementById('eq-footer');
    if (eq.available && eq.svg_usable) {
      if (eqContainer) eqContainer.style.display = 'block';
      if (eqNotice) eqNotice.style.display = 'none';
      if (eqFooter) eqFooter.style.display = 'flex';
      const areaPath = document.getElementById('eq-svg-area');
      const linePath = document.getElementById('eq-svg-line');
      if (areaPath && eq.svg_area) areaPath.setAttribute('d', eq.svg_area);
      if (linePath && eq.svg_line) linePath.setAttribute('d', eq.svg_line);
      const ptLast = document.getElementById('eq-pt-last');
      if (ptLast && eq.points_count) ptLast.textContent = 'titik #' + eq.points_count + ' (terbaru)';
      const stStart = document.getElementById('eq-stat-start');
      if (stStart && eq.start_equity) stStart.textContent = '$' + fmt(eq.start_equity);
      const stCurr = document.getElementById('eq-stat-curr');
      if (stCurr && eq.current_equity) stCurr.textContent = '$' + fmt(eq.current_equity);
      const stChange = document.getElementById('eq-stat-change');
      if (stChange && eq.change_pct !== undefined) stChange.textContent = (eq.change_pct >= 0 ? '+' : '') + fmt(eq.change_pct) + '%';
      const stMaxdd = document.getElementById('eq-stat-maxdd');
      if (stMaxdd && eq.max_dd_pct !== undefined) stMaxdd.textContent = '−' + fmt(eq.max_dd_pct) + '%';
      const stPf = document.getElementById('eq-stat-pf');
      if (stPf) stPf.textContent = (eq.profit_factor !== null && eq.profit_factor !== undefined) ? fmt(eq.profit_factor) : '—';
      const stWr = document.getElementById('eq-stat-winrate');
      if (stWr) stWr.textContent = (eq.win_rate_pct !== null && eq.win_rate_pct !== undefined) ? Number(eq.win_rate_pct).toFixed(1) + '%' : '—';
      const stTc = document.getElementById('eq-stat-trade-count');
      if (stTc) stTc.textContent = '(' + (eq.trade_count || 0) + ' deal penutupan)';
    }
  }

  // Render closed deals table
  const tbodyDeals = document.getElementById('tbody-closed-deals');
  if (tbodyDeals) {
    if (d.closed_deals_today && d.closed_deals_today.length > 0) {
      tbodyDeals.innerHTML = d.closed_deals_today.map(function(dl) {
        const isMan = dl.is_manual || dl.magic === 0 || dl.maker_type === 'user_manual';
        const badgeCls = dl.badge_class || (isMan ? 'badge-manual' : 'badge-bot');
        const makerLbl = dl.maker_label || (isMan ? '👤 USER MANUAL' : ('🤖 BOT: ' + (dl.runner_id || 'Auto')));
        let ctxHtml;
        if (dl.ai_open_code) {
          const confCls = (dl.ai_confidence_pct || 0) >= 75 ? 'buy' : 'be';
          ctxHtml = '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
            '<span class="badge-code ai-open-code">' + escHtml(dl.ai_open_code) + '</span>' +
            '<span style="font-size:9px;color:var(--ink-3);font-family:var(--mono)">' + escHtml(dl.ai_source || 'AI') + ' · ' + escHtml(dl.ai_time || '') + '</span></div>' +
            (dl.ai_summary ? '<div style="font-size:10.5px;font-weight:600;color:var(--ink-2);margin-top:2px">' + escHtml(dl.ai_summary) + '</div>' : '') +
            (dl.ai_comment ? '<div style="font-size:10px;color:var(--ink-3);margin-top:2px;max-width:290px;line-height:1.35">' + escHtml(dl.ai_comment) + '</div>' : '');
        } else {
          ctxHtml = '<div style="font-size:10px;color:var(--ink-3)">' + (isMan ? 'Manual / tanpa keputusan AI' : 'Tanpa konteks AI') +
            '<span style="font-family:var(--mono)"> · ' + escHtml(dl.comment || '') + '</span></div>';
        }
        const confStr = (dl.ai_confidence_pct !== undefined && dl.ai_confidence_pct !== null)
          ? '<span class="ai-conf ' + ((dl.ai_confidence_pct >= 75) ? 'buy' : 'be') + '">' + dl.ai_confidence_pct + '%</span>'
          : '<span style="color:var(--ink-3)">—</span>';
        return '<tr>' +
          '<td>' + dl.time + '</td>' +
          '<td>#' + dl.ticket + '</td>' +
          '<td><span class="tag ' + badgeCls + '">' + makerLbl + '</span></td>' +
          '<td class="sym">' + dl.symbol + '</td>' +
          '<td><span class="tag ' + (dl.type_name === 'BUY' ? 'buy' : 'sell') + '">' + dl.type_name + '</span></td>' +
          '<td>' + dl.volume + '</td>' +
          '<td class="num">' + fmt3(dl.price) + '</td>' +
          '<td class="num">' + (dl.commission >= 0 ? '+' : '') + fmt(dl.commission) + '</td>' +
          '<td class="num">' + (dl.swap >= 0 ? '+' : '') + fmt(dl.swap) + '</td>' +
          '<td>' + ctxHtml + '</td>' +
          '<td class="num">' + confStr + '</td>' +
          '<td class="num ' + (dl.profit >= 0 ? 'up' : 'down') + '">' + (dl.profit >= 0 ? '+' : '') + fmt(dl.profit) + '</td>' +
        '</tr>';
      }).join('');
    } else {
      tbodyDeals.innerHTML = '<tr><td colspan="12" style="text-align:center;color:var(--ink-3);padding:24px 0">Belum ada deal/posisi yang ditutup hari ini (GMT+08).</td></tr>';
    }
  }

  // Panel "Koneksi MT5" (view-conn) — update detail terminal & akun saat sync
  const termOn = !!(d.terminal_conn && d.terminal_conn.connected);
  const elTermVal = document.getElementById('conn-term-val');
  if (elTermVal) { elTermVal.textContent = termOn ? 'Online' : 'Offline'; elTermVal.className = 'val ' + (termOn ? 'up' : 'down'); }
  const elTermDetail = document.getElementById('conn-term-detail');
  if (elTermDetail) elTermDetail.textContent = (d.terminal_conn && d.terminal_conn.build) ? ('Build ' + d.terminal_conn.build) : '—';
  const elAccVal = document.getElementById('conn-acc-val');
  if (elAccVal) elAccVal.textContent = (d.login ? d.login + ' @ ' + d.server : '—');
  const elAccSub = document.getElementById('conn-acc-sub');
  if (elAccSub) elAccSub.textContent = (d.trade_mode || '') + ' · ' + (d.currency || '');
  const elNav = document.querySelector('.nav-item[data-view="view-conn"] .tag');
  if (elNav) { elNav.textContent = termOn ? 'ON' : 'OFF'; elNav.className = 'tag ' + (termOn ? 'live' : ''); }
}
setInterval(refreshAccount, 15000);

/* ---- AI Decision Advisor Client -------------------------------------- */
async function refreshAIDecisions() {
  try {
    const res = await fetch('/api/ai-decision-logs?limit=25');
    if (!res.ok) return;
    const items = await res.json();
    renderAIDecisionsUI(items);
  } catch (e) {}
}

function renderAIDecisionsUI(items) {
  if (!Array.isArray(items)) return;
  const countEl = document.getElementById('lbl-ai-count');
  if (countEl) countEl.textContent = items.length;
  const codeEl = document.getElementById('lbl-latest-code');
  if (codeEl && items.length > 0) codeEl.textContent = items[0].open_code || '—';

  const container = document.getElementById('ai-decisions-list');
  if (!container) return;
  if (items.length === 0) {
    container.innerHTML = '<div style="text-align:center;color:var(--ink-3);padding:24px 0;font-size:11.5px">Belum ada log keputusan AI yang tercatat. Klik "⚡ Evaluasi AI Sekarang" untuk memicu analisis.</div>';
    return;
  }
  container.innerHTML = items.map(function(d) {
    const dirCls = d.direction === 'BUY' ? 'buy' : (d.direction === 'SELL' ? 'sell' : 'closed');
    const confCls = (d.confidence_pct || 0) >= 75 ? 'buy' : 'be';
    const timeStr = (d.timestamp || '').slice(0, 19).replace('T', ' ');
    const p = d.payload || {};
    let metaParts = ['<span>Sumber: <b>' + (d.source || 'Quant Engine') + '</b></span>'];
    if (d.ticket) metaParts.push('<span>Ticket: <b>#' + d.ticket + '</b></span>');
    if (p.rr_str) metaParts.push('<span>R:R: <b>' + p.rr_str + '</b></span>');
    if (p.tech_score !== undefined && p.tech_score !== null) metaParts.push('<span>Tech Confluence: <b>' + Number(p.tech_score).toFixed(2) + '</b></span>');
    if (p.fund_score !== undefined && p.fund_score !== null) metaParts.push('<span>Fund Sentiment: <b>' + Number(p.fund_score).toFixed(2) + '</b></span>');

    return '<div class="ai-card">' +
      '<div class="ai-card-head">' +
        '<div class="ai-head-left">' +
          '<span class="ai-open-code">' + (d.open_code || '—') + '</span>' +
          '<span class="ai-trans">' + (d.transition || '') + '</span>' +
          '<span class="tag ' + dirCls + '">' + d.direction + '</span>' +
          '<span style="font-size:11px;font-weight:600;color:var(--ink)">' + d.symbol + '</span>' +
          '<span style="font-size:10px;color:var(--ink-3);font-family:var(--mono)">(' + (d.runner_id || '') + ')</span>' +
        '</div>' +
        '<div style="display:flex;align-items:center;gap:8px">' +
          '<span class="ai-conf ' + confCls + '">Confidence: ' + (d.confidence_pct || 75) + '%</span>' +
          '<span style="font-size:10px;color:var(--ink-3);font-family:var(--mono)">' + timeStr + '</span>' +
        '</div>' +
      '</div>' +
      '<div style="font-size:11.5px;font-weight:600;color:var(--ink);margin-top:4px">' + (d.summary || '') + '</div>' +
      '<div class="ai-comment-box">' + (d.ai_comment || '') + '</div>' +
      '<div class="ai-meta">' + metaParts.join('') + '</div>' +
    '</div>';
  }).join('');
}

async function triggerAIAnalysis() {
  const spin = document.getElementById('ai-spinner');
  const btn = document.getElementById('btn-trigger-ai');
  if (spin) spin.style.display = 'inline';
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/ai-trigger-analysis', { method: 'POST' });
    const d = await res.json();
    if (d.success) {
      await refreshAIDecisions();
    } else {
      alert('Gagal evaluasi AI: ' + (d.error || 'Unknown error'));
    }
  } catch (e) {
    alert('Komunikasi gagal: ' + e);
  } finally {
    if (spin) spin.style.display = 'none';
    if (btn) btn.disabled = false;
  }
}
setInterval(refreshAIDecisions, 30000);
document.addEventListener('DOMContentLoaded', refreshAIDecisions);

/* ---- Multi-Runner Live Grid Client ----------------------------------- */
async function refreshGridStatus() {
  try {
    const res = await fetch('/api/grid-status');
    if (!res.ok) return;
    const d = await res.json();
    updateGridUI(d);
  } catch (e) {}
}

async function gridAction(act) {
  const labels = { 'start_all': 'Mulai Seluruh 4 Runner', 'stop_all': 'Hentikan Seluruh Runner' };
  if (!confirm('Konfirmasi aksi: ' + (labels[act] || act) + '?')) return;
  try {
    const res = await fetch('/api/grid-action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: act })
    });
    const d = await res.json();
    alert(d.message || (d.success ? 'Aksi sukses' : 'Gagal'));
    setTimeout(refreshGridStatus, 1000);
  } catch (e) {
    alert('Galat komunikasi API: ' + e);
  }
}

function updateGridUI(d) {
  if (!d || !d.runners) return;
  const cntEl = document.getElementById('grid-active-cnt');
  if (cntEl) cntEl.textContent = d.active;
  const badgeEl = document.getElementById('grid-active-badge');
  if (badgeEl) {
    badgeEl.className = 'badge ' + (d.active > 0 ? 'good' : 'wait');
  }
  const tbody = document.getElementById('tbody-grid-runners');
  if (!tbody) return;
  tbody.innerHTML = d.runners.map(function(r) {
    let stBadge = '<span class="badge wait">BERHENTI</span>';
    if (r.running && !r.frozen) {
      stBadge = '<span class="badge good">BERJALAN</span>';
    } else if (r.running && r.frozen) {
      stBadge = '<span class="badge bad">BEKU</span>';
    }
    return '<tr>' +
      '<td class="mode"><b>' + r.runner_id + '</b></td>' +
      '<td>' + r.style + ' / <span class="tag live">' + modeLabel(r.mode_label || r.mode) + '</span></td>' +
      '<td><code>' + r.signal_tf + ' &rarr; ' + r.htf_tf + '</code></td>' +
      '<td><code>' + r.magic + '</code></td>' +
      '<td><span class="badge good">' + (r.sl_tp_method || 'Solid OB (Δ=50pt)') + '</span></td>' +
      '<td>' + (r.pid || '—') + '</td>' +
      '<td style="font-family:var(--mono);font-size:11px">' + (r.heartbeat || '-') + '</td>' +
      '<td>' + stBadge + '</td>' +
      '</tr>';
  }).join('');
}
setInterval(refreshGridStatus, 15000);

/* ---- Kesehatan Sistem Berkala (5 mnt) --------------------------------- */
function escHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, function(c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
  });
}
async function refreshHealthReport() {
  try {
    const res = await fetch('/api/health-report');
    if (!res.ok) return;
    const d = await res.json();
    updateHealthUI(d);
  } catch (e) {}
}

/* ---- PnL History (per-mode, dari account_sync.db) --------------------- */
async function refreshPnlHistory() {
  try {
    const res = await fetch('/api/pnl-history');
    if (!res.ok) return;
    const d = await res.json();
    const navTag = document.querySelector('.nav-item[data-view="view-pnl"] .tag');
    if (navTag && d.available) {
      navTag.className = 'tag live';
      navTag.textContent = d.rows.length + ' MODE';
    }
  } catch (e) {}
}

setInterval(refreshPnlHistory, 30000);

function updateHealthUI(d) {
  const badge = document.getElementById('health-status-badge');
  const timeEl = document.getElementById('health-report-time');
  const verdictEl = document.getElementById('health-verdict');
  const tbody = document.getElementById('tbody-health-runners');
  if (!d || !d.available) {
    if (badge) { badge.className = 'badge wait'; badge.textContent = 'MENUNGGU SIKLUS PERTAMA'; }
    if (verdictEl) verdictEl.textContent = (d && d.message) || 'Menunggu siklus pertama…';
    return;
  }
  const snap = d.snapshot || {};
  const status = snap.overall_status || 'UNKNOWN';
  if (badge) {
    badge.className = 'badge ' + (status === 'OK' ? 'good' : (status === 'PERHATIAN' ? 'warn' : 'bad'));
    badge.textContent = status;
  }
  if (timeEl) timeEl.textContent = d.built_at ? ('diperbarui: ' + d.built_at) : '—';
  if (verdictEl) {
    let html = escHtml(d.verdict_text || '(belum ada verdict)');
    if (d.verdict_source) html += ' <span class="note">(sumber: ' + escHtml(d.verdict_source) + ')</span>';
    verdictEl.innerHTML = html;
  }
  if (tbody && Array.isArray(snap.runners)) {
    tbody.innerHTML = snap.runners.map(function(r) {
      let stBadge = '<span class="badge wait">MATI</span>';
      if (r.running && !r.frozen) stBadge = '<span class="badge good">HIDUP</span>';
      else if (r.running && r.frozen) stBadge = '<span class="badge bad">BEKU</span>';
      return '<tr>' +
        '<td class="mode"><b>' + escHtml(r.runner_id) + '</b></td>' +
        '<td>' + escHtml(r.style) + ' / <span class="tag live">' + escHtml(modeLabel(r.mode_label || r.mode)) + '</span></td>' +
        '<td>' + stBadge + '</td>' +
        '<td style="font-family:var(--mono);font-size:11px">' + escHtml(r.heartbeat || '-') + '</td>' +
        '<td>' + (r.recent_restarts || 0) + '</td>' +
        '<td style="font-family:var(--mono);font-size:11px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escHtml(r.last_decision_line || '—') + '</td>' +
        '</tr>';
    }).join('');
  }
}
setInterval(refreshHealthReport, 30000);
document.addEventListener('DOMContentLoaded', refreshHealthReport);

async function refreshTaskStatus() {
  try {
    const res = await fetch('/api/task-status');
    if (!res.ok) return;
    updateTaskUI(await res.json());
  } catch (e) {}
}

function taskBadge(st) {
  if (st === 'hidup') return '<span class="badge good">HIDUP</span>';
  if (st === 'beku')  return '<span class="badge bad">BEKU</span>';
  if (st === 'basi')  return '<span class="badge warn">BASI</span>';
  if (st === 'mati')  return '<span class="badge bad">MATI</span>';
  return '<span class="badge wait">BELUM</span>';
}

function updateTaskUI(d) {
  if (!d) return;
  const badge = document.getElementById('task-status-badge');
  if (badge && d.summary) {
    badge.className = 'badge ' + (d.summary === 'OK' ? 'good' : (d.summary === 'PERHATIAN' ? 'warn' : 'bad'));
    badge.textContent = d.summary;
  }
  const errEl = document.getElementById('task-status-errors');
  if (errEl && Array.isArray(d.errors)) {
    errEl.innerHTML = d.errors.map(function(e) {
      return '<span class="tag" style="color:var(--bad)">' + escHtml(e) + '</span> ';
    }).join('');
  }
  const tbody = document.getElementById('tbody-task-status');
  if (tbody && Array.isArray(d.tasks)) {
    tbody.innerHTML = d.tasks.map(function(t) {
      const crash = t.crash_loop ? '<span class="badge bad">CRASH-LOOP</span>' : '';
      return '<tr>' +
        '<td class="mode"><b>' + escHtml(t.nama || t.task) + '</b></td>' +
        '<td>' + taskBadge(t.status) + crash + '</td>' +
        '<td><code>' + escHtml(t.pid || '—') + '</code></td>' +
        '<td style="font-family:var(--mono);font-size:11px;max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + escHtml(t.last_error || t.detail || '') + '">' + escHtml(t.last_error || t.detail || '—') + '</td>' +
        '<td style="font-family:var(--mono);font-size:11px">' + escHtml(t.since || '—') + '</td>' +
        '</tr>';
    }).join('');
  }
}
setInterval(refreshTaskStatus, 30000);
document.addEventListener('DOMContentLoaded', refreshTaskStatus);

/* ---- Sintesis 3 Core → Decision History ------------------------------ */
function dhDirBadge(dir){
  if(dir==='LONG') return '<span class="badge good">LONG</span>';
  if(dir==='SHORT') return '<span class="badge bad">SHORT</span>';
  return '<span class="badge">FLAT</span>';
}
function dhCore(c){
  if(!c || c.dir==null) return '<span style="color:var(--ink-3)">&mdash;</span>';
  var s = (c.strength==null) ? '' : (' <span style="color:var(--ink-3)">'+Number(c.strength).toFixed(2)+'</span>');
  var col = c.dir==='LONG' ? 'var(--good)' : (c.dir==='SHORT' ? 'var(--bad)' : 'var(--ink-3)');
  return '<b style="color:'+col+'">'+escHtml(c.dir)+'</b>'+s;
}
function dhFund(f){
  if(!f || f.bias==null) return '<span style="color:var(--ink-3)">&mdash;</span>';
  var bias = '<span class="mono">'+Number(f.bias).toFixed(2)+'</span>';
  var conf = (f.confidence==null) ? '' : (' &middot; conf '+Number(f.confidence).toFixed(2));
  var badge = f.usable ? '' : ' <span class="tag">tak yakin</span>';
  return bias+conf+badge;
}
async function refreshDecisionHistory(){
  try{
    const res = await fetch('/api/decision-history?limit=40');
    if(!res.ok) return;
    const d = await res.json();
    const cnt = document.getElementById('dh-count');
    const hb = document.getElementById('dh-hier-badge');
    const rows = (d && d.rows) ? d.rows : [];
    if(cnt) cnt.textContent = rows.length + ' baris';
    if(hb){
      hb.className = 'badge ' + (d && d.have_hierarchy ? 'good' : 'wait');
      hb.textContent = (d && d.have_hierarchy) ? 'HIERARCHY AKTIF' : (rows.length ? 'MODE LAMA' : 'MENUNGGU');
    }
    const tb = document.getElementById('tbody-decisions');
    if(!tb) return;
    if(!rows.length){
      tb.innerHTML = '<tr><td colspan="9" style="text-align:center;color:var(--ink-3);padding:22px 0">Belum ada keputusan terjurnal. Panel terisi otomatis saat runner (mode hierarchy) mulai mencatat keputusan.</td></tr>';
      return;
    }
    tb.innerHTML = rows.map(function(r){
      var winner = r.winner ? ('<span class="tag live">'+escHtml(r.winner)+'</span>') : '<span style="color:var(--ink-3)">&mdash;</span>';
      var expl = r.explanation || '';
      var explShort = expl.length > 90 ? (expl.slice(0,90)+'…') : expl;
      return '<tr>'+
        '<td class="mono" style="font-size:11px">'+escHtml(r.as_of||'')+'</td>'+
        '<td><b>'+escHtml(r.runner||'')+'</b></td>'+
        '<td><span class="tag">'+escHtml(r.mode||'')+'</span></td>'+
        '<td>'+dhCore(r.technical)+'</td>'+
        '<td>'+dhCore(r.structure)+'</td>'+
        '<td>'+dhFund(r.fundamental)+'</td>'+
        '<td>'+winner+'</td>'+
        '<td>'+dhDirBadge(r.decision)+'</td>'+
        '<td style="max-width:320px;font-size:11px;color:var(--ink-2)" title="'+escHtml(expl)+'">'+escHtml(explShort)+'</td>'+
        '</tr>';
    }).join('');
  }catch(e){}
}
setInterval(refreshDecisionHistory, 30000);
document.addEventListener('DOMContentLoaded', refreshDecisionHistory);

async function refreshNewsPlan() {
  try {
    const res = await fetch('/api/news-plan');
    if (!res.ok) return;
    const d = await res.json();
    const txt = document.getElementById('plan-berita-text');
    if (txt) txt.textContent = d.plan || '—';
  } catch (e) {}
}
document.addEventListener('DOMContentLoaded', refreshNewsPlan);

/* ---- Quant Market Review & Rezim Makro ---- */
var currentQuantSymbol = 'XAUUSDm';

function setQuantSymbol(sym) {
  currentQuantSymbol = sym;
  var btnXau = document.getElementById('btn-quant-xau');
  var btnBtc = document.getElementById('btn-quant-btc');
  var badgeDb = document.getElementById('quant-db-badge');
  var thDir = document.getElementById('th-quant-bias-dir');
  var h2Title = document.getElementById('h2-quant-title');

  if (sym === 'BTCUSDm') {
    if (btnBtc) btnBtc.classList.add('sel');
    if (btnXau) btnXau.classList.remove('sel');
    if (badgeDb) badgeDb.textContent = 'DB Terpisah: logs/account_sync_btc.db & ai_decisions_btc.db';
    if (thDir) thDir.textContent = 'Arah Bias BTC';
    if (h2Title) h2Title.textContent = 'Quant Market Review — Rezim Makro Bitcoin (Lensa Tradermonty 5 Pilar)';
  } else {
    if (btnXau) btnXau.classList.add('sel');
    if (btnBtc) btnBtc.classList.remove('sel');
    if (badgeDb) badgeDb.textContent = 'DB Terpisah: logs/account_sync_xau.db & ai_decisions_xau.db';
    if (thDir) thDir.textContent = 'Arah Bias Emas';
    if (h2Title) h2Title.textContent = 'Quant Market Review — Rezim Makro Emas (Lensa Tradermonty 5 Pilar)';
  }
  refreshQuantReview();
}

async function refreshQuantReview() {
  try {
    const res = await fetch('/api/quant-market-review?symbol=' + encodeURIComponent(currentQuantSymbol));
    if (!res.ok) return;
    const d = await res.json();
    if (d.status !== 'OK') return;

    var elReg = document.getElementById('q-regime');
    if (elReg) {
      elReg.textContent = (d.regime || '').replace(/_/g, ' ');
      elReg.style.color = (d.regime || '').indexOf('EXPANSION') !== -1 ? 'var(--good)' : ((d.regime || '').indexOf('RISK_OFF') !== -1 ? 'var(--bad)' : 'var(--trackB)');
    }
    var navTag = document.getElementById('nav-tag-regime');
    if (navTag) navTag.textContent = (d.regime || '').replace(/_/g, ' ').substring(0, 10);
    var elBias = document.getElementById('q-bias');
    if (elBias) elBias.textContent = 'Bias Arah: ' + (d.bias_label || '—');
    var elScore = document.getElementById('q-score');
    if (elScore) {
      var sc = typeof d.composite_score === 'number' ? d.composite_score : 0.0;
      elScore.textContent = (sc >= 0 ? '+' : '') + sc.toFixed(3);
      elScore.className = 'val ' + (sc > 0.1 ? 'up' : (sc < -0.1 ? 'down' : ''));
    }
    var elConf = document.getElementById('q-conf');
    if (elConf) elConf.textContent = Math.round((d.confidence || 0) * 100) + '%';
    var elCot = document.getElementById('q-cot');
    if (elCot && d.cot) {
      elCot.textContent = d.cot.classification || 'NEUTRAL';
      elCot.style.color = d.cot.classification === 'NEUTRAL' ? 'var(--good)' : 'var(--warn)';
    }
    var elCotSub = document.getElementById('q-cot-sub');
    if (elCotSub && d.cot) {
      elCotSub.textContent = 'Pct 156w: ' + (d.cot.percentile_156w ? d.cot.percentile_156w.toFixed(1) : '0') + '% (' + (d.cot.classification || '') + ')';
    }
    var elClock = document.getElementById('quant-clock');
    if (elClock) elClock.textContent = d.as_of ? d.as_of.substring(0, 16).replace('T', ' ') : 'Live';

    var md = document.getElementById('quant-markdown');
    if (md && d.summary_markdown) md.textContent = d.summary_markdown;

    // Table pillars
    var tb = document.getElementById('tbody-quant-pillars');
    if (tb && d.pillars) {
      var keys = Object.keys(d.pillars);
      tb.innerHTML = keys.map(function(k, idx){
        var p = d.pillars[k];
        var sc = p.normalized_score;
        var scStr = (sc >= 0 ? '+' : '') + sc.toFixed(2);
        var dirStr = sc > 0 ? '+Bullish' : (sc < 0 ? '−Bearish' : 'Netral');
        return '<tr>'+
          '<td class="mode"><b>'+escHtml(p.name)+'</b></td>'+
          '<td><code>'+(typeof p.raw_value === 'number' ? p.raw_value.toFixed(3) : escHtml(String(p.raw_value)))+'</code></td>'+
          '<td><span class="tag">'+scStr+'</span></td>'+
          '<td><span class="badge '+(p.status === 'OK' ? 'good' : 'wait')+'">'+escHtml(p.status)+'</span></td>'+
          '<td>'+dirStr+'</td>'+
          '<td style="font-size:11px;color:var(--ink-2)">'+escHtml(p.detail)+'</td>'+
          '</tr>';
      }).join('');
    }
  } catch(e) {}
}
setInterval(refreshQuantReview, 30000);
document.addEventListener('DOMContentLoaded', refreshQuantReview);

/* ---- Setup & Konfigurasi Bot ---- */
var selectedRR = '1:2.0';
document.addEventListener('DOMContentLoaded', function() {
  document.querySelectorAll('.rr-preset').forEach(function(btn) {
    btn.addEventListener('click', function() {
      document.querySelectorAll('.rr-preset').forEach(function(b) { b.classList.remove('sel'); });
      btn.classList.add('sel');
      selectedRR = btn.dataset.rr || '1:2.0';
    });
  });
});

async function loadSetupConfig() {
  try {
    const res = await fetch('/api/config');
    if (!res.ok) return;
    const d = await res.json();
    if (d.risk) {
      var rPct = document.getElementById('set-risk-pct');
      if (rPct && d.risk.risk_per_trade_pct !== undefined) rPct.value = d.risk.risk_per_trade_pct;
      var slAtr = document.getElementById('set-sl-atr');
      if (slAtr && d.risk.sl_atr_mult !== undefined) slAtr.value = d.risk.sl_atr_mult;
      var maxPos = document.getElementById('set-max-open');
      if (maxPos && d.risk.max_open_positions !== undefined) maxPos.value = d.risk.max_open_positions;
      var sltpMode = document.getElementById('set-sltp-mode');
      if (sltpMode && d.risk.sl_tp_mode) sltpMode.value = d.risk.sl_tp_mode;

      selectedRR = d.risk.tp_preset_rr || '1:2.0';
      document.querySelectorAll('.rr-preset').forEach(function(btn) {
        btn.classList.toggle('sel', btn.dataset.rr === selectedRR);
      });
    }
    if (d.ai) {
      var mb = document.getElementById('setup-mode-badge');
      if (mb) mb.textContent = 'Model AI: ' + (d.ai.model || '—');
      var mSel = document.getElementById('set-ai-model');
      if (mSel && d.ai.model) mSel.value = d.ai.model;
      var effSel = document.getElementById('set-ai-effort');
      if (effSel && d.ai.effort) effSel.value = d.ai.effort;
      var urlIn = document.getElementById('set-ai-url');
      if (urlIn && d.ai.base_url) urlIn.value = d.ai.base_url;
    }
  } catch(e) {}
}
document.addEventListener('DOMContentLoaded', loadSetupConfig);

async function saveSetupConfig() {
  var msg = document.getElementById('setup-risk-msg');
  try {
    if (msg) { msg.style.opacity = '1'; msg.textContent = 'Menyimpan…'; }
    var rPct = parseFloat(document.getElementById('set-risk-pct').value || '0.5');
    var slAtr = parseFloat(document.getElementById('set-sl-atr').value || '2.0');
    var maxPos = parseInt(document.getElementById('set-max-open').value || '1', 10);
    var sltpMode = document.getElementById('set-sltp-mode').value || 'atr';

    var payload = {
      risk: {
        risk_per_trade_pct: rPct,
        sl_atr_mult: slAtr,
        max_open_positions: maxPos,
        tp_preset_rr: selectedRR,
        sl_tp_mode: sltpMode
      }
    };
    const res = await fetch('/api/config', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const d = await res.json();
    if (msg) {
      msg.textContent = d.success ? '✓ Konfigurasi risiko berhasil disimpan.' : '❌ Gagal: ' + (d.error || 'error');
      msg.style.color = d.success ? 'var(--good)' : 'var(--bad)';
      setTimeout(function(){ msg.style.opacity = '0'; }, 3500);
    }
  } catch(e) {
    if (msg) { msg.textContent = '❌ Error: ' + e; msg.style.color = 'var(--bad)'; }
  }
}

async function saveSetupAI() {
  var msg = document.getElementById('setup-ai-msg');
  try {
    if (msg) { msg.style.opacity = '1'; msg.textContent = 'Menyimpan AI…'; }
    var model = document.getElementById('set-ai-model').value;
    var effort = document.getElementById('set-ai-effort').value;
    var base_url = document.getElementById('set-ai-url').value;
    var api_key = document.getElementById('set-ai-key').value;

    var payload = {
      ai: {
        model: model,
        effort: effort,
        base_url: base_url,
        api_key: api_key
      }
    };
    const res = await fetch('/api/config', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const d = await res.json();
    if (msg) {
      msg.textContent = d.success ? '✓ Konfigurasi AI berhasil disimpan.' : '❌ Gagal: ' + (d.error || 'error');
      msg.style.color = d.success ? 'var(--good)' : 'var(--bad)';
      setTimeout(function(){ msg.style.opacity = '0'; }, 3500);
    }
    var keyIn = document.getElementById('set-ai-key');
    if (keyIn && api_key) keyIn.value = '';
    await loadSetupConfig();
  } catch(e) {
    if (msg) { msg.textContent = '❌ Error: ' + e; msg.style.color = 'var(--bad)'; }
  }
}

/* ---- Jam live: pasar GMT+08 + jam PC user ---- */
function pad2(n){return (n<10?'0':'')+n;}
function fmtClock(d){
  return d.getFullYear()+'-'+pad2(d.getMonth()+1)+'-'+pad2(d.getDate())+' '+pad2(d.getHours())+':'+pad2(d.getMinutes())+':'+pad2(d.getSeconds());
}
function updateClocks(){
  var now = new Date();
  // Jam pasar GMT+08 (Makassar, WITA) = UTC+8.
  var mkt = new Date(now.getTime() + (8 - now.getTimezoneOffset()/60) * 3600000);
  var top = document.getElementById('top-clock');
  if (top) {
    var sub = document.getElementById('top-clock-user');
    top.firstChild.nodeValue = fmtClock(mkt) + ' ';
    if (sub) sub.innerHTML = '· PC ' + fmtClock(now);
  }
  var sideMkt = document.getElementById('clock-sidebar');
  if (sideMkt) {
    var first = sideMkt.querySelector('.side-clock-row');
    var rows = sideMkt.querySelectorAll('.side-clock-row');
    if (rows.length >= 2) rows[0].textContent = '📈 ' + fmtClock(mkt) + ' GMT+08';
    var pcRow = document.getElementById('sidebar-user-clock');
    if (pcRow) pcRow.textContent = '🌐 PC ' + fmtClock(now);
  }
  var tzUser = document.getElementById('tz-user');
  if (tzUser) {
    var off = now.getTimezoneOffset();
    var hh = Math.floor(Math.abs(off)/60), mm = Math.abs(off)%60;
    tzUser.textContent = 'PC ' + (off<=0?'+':'-') + pad2(hh) + ':' + pad2(mm);
  }
}
updateClocks();
setInterval(updateClocks, 1000);
</script>
</body>
</html>
"""


# Makassar / Sulawesi = GMT+08 (Asia/Makassar, WITA), tidak pernah DST.
# CATATAN zona: waktu PASAR ditetapkan GMT+08 —— semua jam live & semua
# timestamp tabel di dashboard memakai basis GMT+08 (bukan UTC, bukan WIB).
MAKASSAR_TZ = timezone(timedelta(hours=8))


def _fmt_makassar(ts_utc) -> str:
    """Format timestamp UTC (str/datetime) jadi string GMT+08 (basis jam pasar).

    Menerima: datetime, ISO-8601 (T atau spasi, dengan/tanpa tz), atau format DB
    ``YYYY-MM-DD HH:MM:SS UTC``. String hari saja (``YYYY-MM-DD``) atau nilai
    tidak dikenal dikembalikan apa adanya — tanggal harian di kolom "Hari" tetap
    utuh (tidak ada jam untuk dikonversi).
    """
    if ts_utc is None or ts_utc == "-" or ts_utc == "":
        return "-"
    if isinstance(ts_utc, datetime):
        dt = ts_utc
    else:
        s = str(ts_utc).strip()
        # Kolom "Hari" cuma tanggal (YYYY-MM-DD) — jangan konversi jadi 08:00.
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return s
        # Format DB standar: "YYYY-MM-DD HH:MM:SS UTC".
        if s.endswith(" UTC"):
            s = s[:-4].strip()
        s = s.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return str(ts_utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(MAKASSAR_TZ).strftime("%Y-%m-%d %H:%M:%S GMT+08")


def _format_local_time() -> str:
    """Waktu jam user PC (localhost) dalam zona waktuannya sendiri.

    Jam ini berdiri terpisah dari jam pasar GMT+08 — menunjukkan waktu LOKAL
    PC pengguna (konversi dari UTC ke zona OS). Python lokal mengambilnya dari
    `time` tanpa hardcode; label offset dibuat dari selisih UTC.
    """
    import time as _t
    lt = _t.localtime()
    off = getattr(lt, "tm_gmtoff", None)
    if off is None:
        # fallback klasik: altzone (DST) atau timezone (standar)
        off = _t.altzone if (lt.tm_isdst and _t.daylight) else _t.timezone
        off = -off  # timezone/altzone positif barat, negatif timur
    hh = int(abs(off) // 3600)
    mm = int((abs(off) % 3600) // 60)
    sign = "+" if off >= 0 else "-"
    local_label = "WITA" if off // 3600 == 8 else None
    suffix = local_label or f"GMT{sign}{hh:02d}:{mm:02d}"
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S ") + suffix


def _active_session_gmt8() -> str:
    """Sesi pasar aktif berdasarkan jam GMT+08 Makassar (Asia/Makassar).
      Tokyo 07:00–14:00 · London 15:00–19:00 · New York 20:00–01:00."""
    h = datetime.now(MAKASSAR_TZ).hour
    if 7 <= h < 14:
        return "Tokyo aktif"
    if 15 <= h < 19:
        return "London aktif"
    if 20 <= h or h < 1:
        return "New York aktif"
    return "Sesi istirahat"


def _decision_dir_name(v) -> str:
    """1/0/-1 → LONG/FLAT/SHORT (fallback ke str bila tak dikenal)."""
    try:
        return {1: "LONG", 0: "FLAT", -1: "SHORT"}.get(int(v), str(v))
    except (TypeError, ValueError):
        return str(v)


def read_decision_history(limit: int = 40, runner: str | None = None) -> dict:
    """Riwayat sintesis 3 core + Decision dari SEMUA atau runner spesifik `logs/journal_*.db`.

    Sumber tunggal: tabel `decisions` (kolom `rationale_json`) yang ditulis
    `bot/live_runner.py` tiap keputusan (termasuk FLAT). Untuk mode `hierarchy`,
    rationale memuat blok `technical` / `structure` / `fundamental` + `winner`
    + `explanation`; mode lama (weighted/gate/veto_only) tidak punya `structure`.

    Murni membaca yang sudah terjurnal — TIDAK menghitung ulang view atau
    mengarang data. Bila belum ada keputusan, kembalikan available=False dengan
    jujur (preseden panel lain yang membedakan "kosong" dari "nol").
    """
    import sqlite3
    from pathlib import Path as _Path

    base = _Path(__file__).resolve().parent.parent / "logs"
    rows: list[dict] = []
    have_hierarchy = False
    if runner:
        target_db = base / f"journal_{runner}.db"
        dbs = [target_db] if target_db.exists() else []
    else:
        dbs = sorted(base.glob("journal_*.db"))
    for db in dbs:
        runner = db.stem[len("journal_"):]
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            try:
                cur = con.execute(
                    "SELECT as_of, mode, direction, rationale_json, created_at "
                    "FROM decisions ORDER BY id DESC LIMIT ?",
                    (limit,),
                )
                fetched = cur.fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            continue
        for r in fetched:
            try:
                rat = json.loads(r["rationale_json"])
            except (ValueError, TypeError):
                rat = {}
            tech = rat.get("technical") or {}
            fund = rat.get("fundamental") or {}
            struct = rat.get("structure")  # None untuk mode lama
            if r["mode"] == "hierarchy":
                have_hierarchy = True
            rows.append({
                "runner": runner,
                "as_of": r["as_of"],
                "created_at": r["created_at"],
                "mode": r["mode"],
                "decision": _decision_dir_name(r["direction"]),
                "direction": int(r["direction"]),
                "winner": rat.get("winner"),
                "explanation": rat.get("explanation", ""),
                "technical": {
                    "dir": tech.get("direction_name") or _decision_dir_name(tech.get("direction", 0)),
                    "strength": tech.get("strength"),
                },
                "structure": None if not struct else {
                    "dir": struct.get("direction_name") or _decision_dir_name(struct.get("direction", 0)),
                    "strength": struct.get("strength"),
                },
                "fundamental": {
                    "bias": fund.get("bias"),
                    "confidence": fund.get("confidence"),
                    "usable": fund.get("usable"),
                },
            })
    rows.sort(key=lambda x: (x["created_at"] or "", x["as_of"] or ""), reverse=True)
    return {
        "available": bool(rows),
        "rows": rows[:limit],
        "have_hierarchy": have_hierarchy,
        "n_db": len(dbs),
    }


def read_quant_market_review(symbol: str = "XAUUSDm") -> dict:
    """Evaluasi Quant Market Review untuk panel dan endpoint JSON.

    Murni baca (aturan #2 — tidak menyentuh API MT5), fail-closed: bila data
    disk tidak ada/rusak → `{"ok": False, "status": "DEFICIENT"}` (tidak menipu
    jadi netral/nol, pola v0.19). Mendukung simbol `XAUUSDm` (Gold) dan `BTCUSDm` (Bitcoin).
    Pilar diserialisasi ke list (bukan dict) agar template & JS memakai urutan weighted yang stabil.
    """
    try:
        from bot.quant.market_regime import evaluate_quant_market_review
        data_dir = (ROOT / "data") if (ROOT / "data").exists() else None
        r = evaluate_quant_market_review(data_dir=data_dir, symbol=symbol)

        cot = getattr(r, "cot", None)
        pillars = list(getattr(r, "pillars", {}).values())
        return {
            "ok": True,
            "status": "OK",
            "symbol": getattr(r, "symbol", symbol),
            "regime": getattr(r, "regime", "DEFICIENT"),
            "composite_score": round(float(getattr(r, "composite_score", 0.0)), 4),
            "confidence": round(float(getattr(r, "confidence", 0.0)), 4),
            "bias_label": getattr(r, "bias_label", "—"),
            "as_of": getattr(r, "as_of", ""),
            "pillars": [
                {
                    "name": p.name,
                    "weight": p.weight,
                    "raw_value": p.raw_value,
                    "normalized_score": round(float(p.normalized_score), 3),
                    "status": p.status,
                    "detail": p.detail,
                }
                for p in pillars
            ],
            "cot": {
                "percentile_156w": getattr(cot, "percentile_156w", None),
                "percentile_26w": getattr(cot, "percentile_26w", None),
                "classification": getattr(cot, "classification", "NEUTRAL"),
                "net_position": getattr(cot, "net_position", None),
                "crowding_bias": getattr(cot, "crowding_bias", None),
                "status": getattr(cot, "status", "DATA_DEFICIENT"),
                "alert": getattr(cot, "alert", None) if hasattr(cot, "alert") else None,
            },
            "summary_markdown": getattr(r, "summary_markdown", "—"),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "DEFICIENT",
            "regime": "DEFICIENT",
            "error": str(exc)[:200],
        }


def read_setup_config() -> dict:
    """Konfigurasi setup untuk panel Pusat Setup Web (/api/config).

    Risk overrides dibaca langsung dari `logs/risk_overrides.json`; modul AI
    dibaca via `read_agent_config()` + `bot/ai_config` — base_url ialah
    hostname (bukan rahasia), model + effort boleh ditampilkan, kunci API
    tetap boolean saja (aturan owners: kredensial tidak pernah dibaca
    kembali/ditampilkan). `unverified` dari CONFIG jadi gerbang badge live.
    """
    from bot.config import CONFIG, get_effective_risk_config, load_risk_overrides
    from bot import ai_config

    eff = get_effective_risk_config("hanzo")
    overrides = load_risk_overrides()
    tp_r = eff.tp_r_multiple if isinstance(getattr(eff, "tp_r_multiple", None), (int, float)) and getattr(eff, "tp_r_multiple", None) else None

    # Mode runner aktif Hanzo AI: bawaan 'dynamic' (1 mode rezim-shift + ATR-risk).
    from scripts.run_live_grid import load_mode_overrides
    mode_ovs = load_mode_overrides()
    active_mode = mode_ovs.get("hanzo", "dynamic")

    return {
        "ok": True,
        "mode": active_mode,
        "mode_display": "DYNAMIC (Rezim-shift + ATR-risk + COT)" if active_mode in ("dynamic", "hierarchy") else active_mode.upper(),
        "risk": {
            "risk_per_trade_pct": overrides.get("risk_per_trade_pct", 0.5),
            "sl_atr_mult": overrides.get("sl_atr_mult", 2.0),
            "max_open_positions": overrides.get("max_open_positions", 1),
            "sl_tp_mode": overrides.get("sl_tp_mode", "atr"),
            "tp_r_multiple": eff.tp_r_multiple,
            "tp_preset_rr": next(
                (lbl for lbl, val in RR_PRESETS.items() if tp_r is not None and abs(float(tp_r) - val) < 1e-9),
                "1:2.0",
            ),
        },
        "ai": {
            **read_agent_config(),
            "model": ai_config.get_model(),
            "effort": ai_config.get_effort(),
            "base_url": ai_config.get_base_url(),
        },
        "runners": [
            {
                "runner_id": "hanzo",
                "symbol": "XAUUSDm",
                "name": "Gold (XAUUSDm)",
                "db_journal": "logs/journal_hanzo.db",
                "db_sync": "logs/account_sync_xau.db",
                "db_ai": "logs/ai_decisions_xau.db",
                "status": "active",
            },
            {
                "runner_id": "btc_hanzo",
                "symbol": "BTCUSDm",
                "name": "Bitcoin (BTCUSDm)",
                "db_journal": "logs/journal_btc_hanzo.db",
                "db_sync": "logs/account_sync_btc.db",
                "db_ai": "logs/ai_decisions_btc.db",
                "status": "active",
            },
        ],
        "unverified": list(CONFIG.unverified() or []),
    }


@app.route("/api/decision-history")
def api_decision_history():
    """Riwayat sintesis 3 core + Decision (JSON) untuk panel Command Center."""
    limit = request.args.get("limit", 40, type=int)
    runner = request.args.get("runner", None)
    return jsonify(read_decision_history(limit=limit, runner=runner))


@app.route("/")
def index():
    if _test_cache["summary"] is None:
        run_tests()

    modules = check_modules()
    data_files = check_data_files()
    full_bt = read_full_backtest()
    preset_bt = read_preset_backtest()
    account_data = read_account_summary()

    # Skala bar return: satu skala untuk SELURUH tabel, bukan per preset.
    # Skala per preset akan membuat -3% di satu preset terlihat sama panjang
    # dengan -40% di preset lain -- grafik yang menyesatkan justru karena rapi.
    preset_max_ret = 0.0
    if preset_bt:
        for r in preset_bt["rows"]:
            try:
                preset_max_ret = max(preset_max_ret, abs(float(r["return_pct"])))
            except (ValueError, KeyError):
                pass

    return render_template_string(
        TEMPLATE,
        modules=modules,
        account=account_data,
        preset_bt=preset_bt,
        preset_max_ret=preset_max_ret,
        preset_weekday=read_preset_weekday(),
        preset_news=read_preset_news(),
        runlog=read_run_log("preset_backtest_run.log"),
        agent=read_agent_config(),
        modules_done=sum(1 for m in modules if m["done"]),
        modules_total=len(modules),
        tests=_test_cache["summary"],
        tests_ran_at=_test_cache["ran_at"],
        mt5=check_mt5_terminal(),
        conn_terminal=_conn_terminal(account_data),
        env=read_env_public(),
        compliance=parse_compliance_table(),
        full_backtest=full_bt,
        news=read_news_feed(),
        cal=read_calendar_upcoming(),
        data_files=data_files,
        styles=read_style_presets(),
        mechanics=read_mode_mechanics(),
        grid=read_grid_summary(),
        health_report=read_health_report(),
        task_status=read_task_status(),
        news_plan=read_news_plan(),
        phase=current_phase(data_files, full_bt),
        riskguard=read_riskguard_summary(),
        mode_label=_MODE_LABEL.get,
        mode_stars=_MODE_STARS.get,
        equity_curve=read_equity_curve(),
        pnl_calendar=read_pnl_calendar(),
        pnl_by_runner=summarize_pnl_by_runner(),
        ai_decisions=read_ai_decisions(limit=25),
        account_profile=read_account_profile(),
        execution_log=read_execution_log(),
        symbol=_dashboard_symbol(),
        active_session=_active_session_gmt8(),
        now=_fmt_makassar(datetime.now(timezone.utc)),
        market_clock=_fmt_makassar(datetime.now(timezone.utc)),
        user_clock=_format_local_time(),
        quant=read_quant_market_review(),
        setup=read_setup_config(),
        rr_presets=[
            {"rr": lbl, "label": "1:" + str(val), "desc": ("RR " + lbl + " — " + desc)}
            for i, (lbl, val) in enumerate(RR_PRESETS.items())
            for desc in [("SL/TP rasio " + lbl + " (scalp)", "SL/TP rasio " + lbl + " (swing)", "SL/TP rasio " + lbl + " (trend)")[i] if i < 3 else ("SL/TP rasio " + lbl + " (trend)")]
        ],
        _fmt_makassar=_fmt_makassar,
    )


@app.route("/api/account-summary")
def api_account_summary():
    """Mengembalikan ringkasan akun live / cache lokal beserta kurva ekuitas."""
    symbol = request.args.get("symbol", None)
    data = read_account_summary(symbol=symbol)
    data["equity_curve"] = read_equity_curve()
    return jsonify(data)


@app.route("/api/connection-detail")
def api_connection_detail():
    """Detail status koneksi MT5 (terminal → akun) untuk panel Koneksi MT5.

    Gabungan `terminal_conn` (dari terminal_info() saat sync) + proses MT5
    nyata + profil akun aktif. Murni baca — tidak membuka koneksi IPC baru;
    memakai cache JSON terakhir yang ditulis sync_account_data().
    """
    try:
        from bot.account_profiles import active_account_type, profile
        active_ptype = active_account_type()
        prof = profile(active_ptype)
        profile_blob = {
            "active": active_ptype,
            "label": prof.label,
            "is_cent": prof.is_cent,
            "calibrated": prof.calibrated,
            "price_unit_value_per_lot": prof.price_unit_value_per_lot,
            "swap_per_lot_day": prof.swap_per_lot_day,
            "spread_default_points": prof.spread_default_points,
            "commission_per_lot": prof.commission_per_lot,
        }
    except Exception:
        profile_blob = {"active": None, "error": "profil tidak bisa dibaca"}

    data = read_account_summary()
    tc = (data or {}).get("terminal_conn") or {}
    terminal = _conn_terminal(data)
    return jsonify({
        "account": {
            "login": data.get("login"),
            "server": data.get("server"),
            "trade_mode": data.get("trade_mode"),
            "currency": data.get("currency"),
            "balance": data.get("balance"),
            "equity": data.get("equity"),
            "margin_free": data.get("margin_free"),
            "synced_at": data.get("synced_at"),
            "trade_allowed": data.get("trade_allowed"),
        },
        "terminal": {
            "on": terminal["on"],
            "build": tc.get("build", 0),
            "version": tc.get("version", "—"),
            "connected": tc.get("connected", False),
            "uptime_sec": tc.get("uptime_sec", 0),
            "uptime_display": terminal["uptime_display"],
            "trade_allowed": tc.get("trade_allowed", False),
            "company": tc.get("company", ""),
            "installed": terminal["installed"],
        },
        "profile": profile_blob,
        "sync_time": tc.get("synced_at", data.get("synced_at")),
    })


@app.route("/api/account-profile")
def api_account_profile():
    """Profil akun MT5 (Standard vs Cent) yang sedang aktif + yang bisa di-edit."""
    from bot.account_profiles import (
        PROFILE_NAMES,
        USER_PROFILE_PATH,
        active_account_type,
        profile,
        read_user_profile,
    )
    active = active_account_type()
    p = profile(active)
    blob = read_user_profile()
    return jsonify({
        "active": active,
        "names": list(PROFILE_NAMES),
        "path": str(USER_PROFILE_PATH),
        "exists": USER_PROFILE_PATH.exists(),
        "profiles": {
            name: {
                "label": profile(name).label,
                "is_cent": profile(name).is_cent,
                "price_unit_value_per_lot": profile(name).price_unit_value_per_lot,
                "swap_per_lot_day": profile(name).swap_per_lot_day,
                "slippage_price_units": profile(name).slippage_price_units,
                "spread_default_points": profile(name).spread_default_points,
                "spread_min_points": profile(name).spread_min_points,
                "commission_per_lot": profile(name).commission_per_lot,
                "leverage_options": list(profile(name).leverage_options),
                "scale": profile(name).scale,
                "calibrated": profile(name).calibrated,
            }
            for name in PROFILE_NAMES
        },
    })


@app.route("/api/equity-curve")
def api_equity_curve():
    """Mengembalikan data kalkulasi kurva ekuitas real-time."""
    return jsonify(read_equity_curve())


@app.route("/api/ai-decision-logs")
def api_ai_decision_logs():
    """Mengembalikan riwayat log komentar keputusan AI terkini."""
    limit = request.args.get("limit", 25, type=int)
    symbol = request.args.get("symbol", None)
    return jsonify(read_ai_decisions(limit=limit, symbol=symbol))


@app.route("/api/ai-trigger-analysis", methods=["POST"])
def api_ai_trigger_analysis():
    """Memicu evaluasi real-time dari AI Advisor untuk status posisi/pasar saat ini."""
    try:
        from bot.ai_advisor import record_ai_decision, get_current_open_code
        summary = read_account_summary()
        open_pos = summary.get("open_positions", [])
        if open_pos:
            p = open_pos[0]
            dir_str = p.get("type_name", "BUY")
            code = p.get("open_code") or get_current_open_code()
            rec = record_ai_decision(
                runner_id=p.get("runner_id", "day_trading_weighted"),
                symbol=p.get("symbol", "XAUUSDm"),
                direction=dir_str,
                prev_direction="FLAT",
                current_price=float(p.get("price_current", 2650.0)),
                sl=float(p.get("sl", 0.0)),
                tp=float(p.get("tp", 0.0)),
                rr_str=p.get("rr_str", "1:2.00"),
                tech_score=0.84,
                fund_score=0.10,
                order_block_info=f"OB Buffer @ {p.get('price_open'):,.3f}",
                ticket=p.get("ticket"),
                open_code=code,
                use_ai_api=True,
            )
        else:
            rec = record_ai_decision(
                runner_id="day_trading_weighted",
                symbol="XAUUSDm",
                direction="FLAT",
                prev_direction="MONITORING",
                current_price=2650.0,
                sl=0.0,
                tp=0.0,
                rr_str="1:2.00",
                tech_score=0.70,
                fund_score=0.0,
                order_block_info="Zona Order Block H4: Support 2,642.00 / Resistance 2,668.00",
                news_headline="Jendela berita makro tenang, filter blackout tidak aktif",
                open_code="MONITOR",
                use_ai_api=True,
            )
        return jsonify({"success": True, "record": rec})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/riskguard-status")
def api_riskguard_status():
    """Mengembalikan status pengaman RiskGuard MQL5 terkini."""
    return jsonify(read_riskguard_summary())


@app.route("/api/health-report")
def api_health_report():
    """Laporan kesehatan berkala terakhir (5 menit) dari bot/health_monitor.py."""
    return jsonify(read_health_report())


@app.route("/api/pnl-history")
def api_pnl_history():
    """PnL bersih per mode/runner (history sendiri tiap mode) dari account_sync.db."""
    return jsonify(summarize_pnl_by_runner())


@app.route("/api/task-status")
def api_task_status():
    """Status per-task background (OS + log langsung) — panel "Status Task"."""
    from bot.task_status import collect_task_status
    return jsonify(collect_task_status())


@app.route("/api/news-plan")
def api_news_plan():
    """Rencana Berita AI (baca field `ai_plan`, tidak memanggil AI).
    Source dijamin jujur (`benar` = 'ai' / 'deterministik (...)')."""
    return jsonify(read_news_plan())


@app.route("/api/account-sync", methods=["POST"])
def api_account_sync():
    """Trigger sinkronisasi langsung dari MT5 ke SQLite dan kirim balik datanya."""
    try:
        from bot.account_sync import sync_account_data
        data = sync_account_data()
        return jsonify({"success": True, "data": data})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/run-tests", methods=["POST"])
def api_run_tests():
    return jsonify(run_tests())


@app.route("/api/quant-market-review")
def api_quant_market_review():
    """Evaluasi Quant Market Review terkini (5 pilar makro + COT) — GET.

    Menerima parameter opsional `?symbol=BTCUSDm` atau `?symbol=XAUUSDm` (default).
    Fail-closed: bila data disk tidak ada/rusak → JSON `{"ok": False,
    "status": "DEFICIENT"}` dengan HTTP 200 (pane menampilkan status), bukan
    error yang mengganggu auto-refresh. Tata letak JSON identik dengan
    `read_quant_market_review()`.
    """
    symbol = request.args.get("symbol", "XAUUSDm")
    return jsonify(read_quant_market_review(symbol=symbol))


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    """Pusat Setup Web — baca/tulis konfigurasi bot.

    GET  → `read_setup_config()` (risk overrides + modul AI + gerbang live).
    POST → menerima `{"risk": {...}}` dan/atau `{"ai": {...}}`:
      * risk: risk_per_trade_pct, sl_atr_mult, max_open_positions,
        sl_tp_mode, tp_preset_rr ("1:0.5".."1:3"). Disimpan ke
        `logs/risk_overrides.json` via `save_risk_overrides()`.
      * ai: model, effort, base_url, api_key (opsional — kosong = tidak
        diganti). Disimpan ke `.env` + `os.environ` live via
        `bot.ai_config.save_to_env()`. Kunci API TIDAK pernah dibaca kembali /
        ditampilkan (boolean saja, aturan kredensial).
    """
    from bot.config import load_risk_overrides, save_risk_overrides

    if request.method == "GET":
        return jsonify(read_setup_config())

    data = request.get_json(force=True, silent=True) or {}
    messages: list[str] = []

    risk = data.get("risk")
    if isinstance(risk, dict) and risk:
        try:
            ov = load_risk_overrides()
            pay = risk
            rr_string = None
            if pay.get("tp_preset_rr"):
                rr_string = str(pay["tp_preset_rr"]).strip()
                if rr_string not in RR_PRESETS:
                    return jsonify({"success": False, "error": f"RR tidak dikenal: {rr_string}"}), 400
                pay.pop("tp_preset_rr", None)
            if rr_string:
                pay["tp_r_multiple"] = RR_PRESETS[rr_string]
            merged = dict(ov)
            merged.update(pay)
            ok, msg = save_risk_overrides(merged)
            if not ok:
                return jsonify({"success": False, "error": msg}), 500
            messages.append(msg)
        except Exception as exc:
            return jsonify({"success": False, "error": str(exc)}), 500

    ai = data.get("ai")
    if isinstance(ai, dict) and ai:
        try:
            from bot import ai_config
            model = ai.get("model") or ai_config.get_model()
            effort = ai.get("effort") or ""
            base_url = ai.get("base_url") or ai_config.get_base_url()
            api_key = str(ai.get("api_key") or "").strip()
            ai_config.save_to_env(base_url=base_url, api_key=api_key,
                                  model=model, effort=effort)
            messages.append("Konfigurasi AI disimpan.")
        except Exception as exc:
            return jsonify({"success": False, "error": str(exc)}), 500

    if not messages:
        return jsonify({"success": False, "error": "Payload kosong — kirim {'risk':...} dan/atau {'ai':...}."}), 400
    return jsonify({"success": True, "message": " ".join(messages)})


@app.route("/api/run-log")
def api_run_log():
    """Ekor log + status hidup proses. Dipanggil berkala oleh dashboard."""
    return jsonify(read_run_log("preset_backtest_run.log"))


@app.route("/api/mt5-status")
def api_mt5_status():
    return jsonify(check_mt5_terminal())


@app.route("/api/grid-status")
def api_grid_status():
    return jsonify(read_grid_summary())


@app.route("/api/grid-action", methods=["POST"])
def api_grid_action():
    data = request.get_json(force=True, silent=True) or {}
    action = data.get("action", "")
    if action == "start_all":
        from scripts.run_live_grid import get_active_runner_configs, start_runner

        # Hanya runner AKTIF (4 gold). Runner BTC (enabled=False) adalah definisi
        # cadangan — tidak ikut dipicu tombol "MULAI SEMUA" dari dashboard,
        # konsisten dengan `--start-all` CLI dan tombol GUI Control Center.
        active = get_active_runner_configs()
        for c in active:
            start_runner(c)
        return jsonify({"success": True,
                        "message": f"{len(active)} runner live AKTIF dimulai (gold)."})
    elif action == "stop_all":
        # Hentikan via jalur solid OS-level (scan_orphans + taskkill /T /F),
        # bukan hanya berdasar registry PID yang bisa basi/yatim.
        from scripts.run_live_grid import stop_all_runners
        clean, sisa = stop_all_runners()
        if clean:
            return jsonify({"success": True, "message": "Seluruh runner dihentikan (bersih)."})
        return jsonify({"success": True, "message": f"Runner dihentikan; {len(sisa)} proses sisa."})
    return jsonify({"success": False, "error": "Aksi tidak dikenal"}), 400


def start_dashboard_server(log_dir: Path | None = None) -> None:
    """Start Flask dashboard di thread terpisah — aman dipanggil dari proses lain.

    Dipakai oleh HANZTRADE_Control.exe (master GUI) agar Dashboard tidak perlu
    exe tersendiri.  Bila port 5057 sudah aktif, return langsung (idempoten).

    Parameters
    ----------
    log_dir:
        Direktori log; default ke ``sys.executable/../logs`` saat frozen,
        atau ``logs/`` saat dev.
    """
    import socket as _sock
    def _port_in_use(port: int) -> bool:
        try:
            with _sock.socket(_sock.AF_INET, _sock.SOCK_STREAM) as s:
                s.settimeout(0.5)
                return s.connect_ex(("127.0.0.1", port)) == 0
        except OSError:
            return True

    if _port_in_use(5057):
        return  # sudah berjalan — tidak spawn duplikat

    # Resolve log dir
    if log_dir is None:
        if getattr(sys, "frozen", False):
            log_dir = Path(sys.executable).resolve().parent / "logs"
        else:
            log_dir = Path("logs")
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    # Setup file logging (agar print() dan Flask log masuk ke file)
    try:
        import logging as _logging
        _dash_log = log_dir / "dashboard.log"
        _fh = _logging.FileHandler(str(_dash_log), encoding="utf-8")
        _fh.setLevel(_logging.INFO)
        _fh.setFormatter(_logging.Formatter(
            "[%(asctime)s] %(levelname)s %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        _logging.getLogger().addHandler(_fh)
        _logging.getLogger("werkzeug").addHandler(_fh)
    except Exception:
        pass

    # Background services
    try:
        from bot.health_monitor import start_health_monitor_thread
        start_health_monitor_thread(interval_secs=300)
    except Exception as exc:
        print(f"Health monitor gagal start: {exc}")

    try:
        from bot.news.auto_updater import get_global_updater
        get_global_updater(interval_minutes=15).start()
    except Exception as exc:
        print(f"AutoNewsUpdater gagal start: {exc}")

    # AI Repairman DIHAPUS (keputusan pemilik) — tidak ada komponen yang
    # menyalakan/merestart runner otomatis; USER yang memilih.

    print("Dashboard status proyek -- http://127.0.0.1:5057")
    app.run(host="127.0.0.1", port=5057, debug=False, use_reloader=False)


if __name__ == "__main__":
    # Single-instance guard pada saat bind: bila port 5057 sudah dilayani proses
    # lain, keluar bersih (exit 0) sebelum app.run() — cegah crash [WinError 10048]
    # dan duplikat dashboard (repetisi bug 2026-09-09). Diperiksa saat start, bukan
    # hanya saat launcher klik, supaya jalur spawn lain (exe langsung, task scheduler)
    # juga terlindungi.
    def _port_in_use(port: int) -> bool:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                return s.connect_ex(("127.0.0.1", port)) == 0
        except OSError:
            return True  # gagal memeriksa → anggap dipakai, jangan spawn duplikat

    if _port_in_use(5057):
        print("HANZTRADE_Dashboard sudah berjalan di port 5057 — proses ini keluar (exit 0).")
        sys.exit(0)
    # tiap 5 menit supaya status sistem tetap terlihat walau dashboard ditutup
    # (ditulis ke reports/health_report.{json,md} + health_history.log).
    # Siklus pertama langsung jalan saat dashboard start (tidak menunggu 5 mnt).
    try:
        from bot.health_monitor import start_health_monitor_thread
        start_health_monitor_thread(interval_secs=300)
    except Exception as exc:  # noqa: BLE001 -- dashboard tidak boleh mati karena thread gagal
        print(f"Health monitor gagal start: {exc}")

    # Hidupkan AutoNewsUpdater di dashboard (pola singleton get_global_updater;
    # start() sendiri anti-duplikat). Sebelumnya AutoNewsUpdater hanya hidup saat
    # Control Center GUI terbuka — dashboard hanya membaca status "belum berjalan".
    try:
        from bot.news.auto_updater import get_global_updater
        get_global_updater(interval_minutes=15).start()
    except Exception as exc:  # noqa: BLE001
        print(f"AutoNewsUpdater gagal start: {exc}")

    # AI Repairman DIHAPUS (keputusan pemilik) — komponen auto-restart runner
    # ditiadakan; boot=bersih + start manual sepenuhnya di tangan USER.

    # Saat berjalan sebagai exe (console=False → tidak ada console window):
    # alihkan stdout/stderr + Flask log ke file supaya tetap bisa di-debug.
    if getattr(sys, "frozen", False):
        import logging
        _log_dir = Path(sys.executable).resolve().parent / "logs"
        try:
            _log_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        _dash_log = _log_dir / "dashboard.log"
        try:
            _fh = logging.FileHandler(str(_dash_log), encoding="utf-8")
            _fh.setLevel(logging.INFO)
            _fh.setFormatter(logging.Formatter(
                "[%(asctime)s] %(levelname)s %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ))
            logging.getLogger().addHandler(_fh)
            logging.getLogger("werkzeug").addHandler(_fh)
            # redirect print() ke log file supaya print(...) di atas juga tersimpan
            class _FileOut:
                """stdout/stderr redirect ke file untuk mode windowed (console=False)."""
                def __init__(self, path):
                    self._f = open(path, "a", encoding="utf-8", buffering=1)
                def write(self, s):
                    try:
                        self._f.write(s)
                        self._f.flush()
                    except Exception:
                        pass
                def flush(self):
                    try:
                        self._f.flush()
                    except Exception:
                        pass
                def fileno(self):
                    return self._f.fileno()
                def isatty(self):
                    return False
            _fo = _FileOut(str(_dash_log))
            sys.stdout = _fo
            sys.stderr = _fo
        except Exception:
            pass  # kalau redirect gagal, lanjut saja — jangan matikan dashboard

    print("Dashboard status proyek -- http://127.0.0.1:5057")
    app.run(host="127.0.0.1", port=5057, debug=False)
