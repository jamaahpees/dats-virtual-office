"""Verifikasi kemampuan Nasdaq Data Link lewat panggilan API sungguhan.

Menjawab pertanyaan RENCANA.md §5.1 #2:
  (a) Apakah dataset COT membawa timestamp rilis SUNGGUHAN (bukan hanya "as of")?
      → menghilangkan perkiraan 3-hari yang tersisa di jalur A
  (b) Apakah ada deret yield/obligasi (US10Y) untuk Komponen C?
  (c) Apa yang benar-benar terbuka di tier gratis?

PENTING: Tier gratis memiliki batas request. Skrip ini memakai ≤8 panggilan.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\verify_nasdaq.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

load_dotenv()
API_KEY = os.getenv("NASDAQ_DATA_LINK_API_KEY", "").strip()
BASE_URL = "https://data.nasdaq.com/api/v3"
REPORTS_DIR = Path("reports")
PAUSE_SECS = 1

_call_count = 0


def _get(endpoint: str, params: dict, label: str) -> dict | None:
    global _call_count
    params["api_key"] = API_KEY
    url = f"{BASE_URL}/{endpoint}"
    _call_count += 1
    print(f"\n[{_call_count}] {label} ...", flush=True)
    try:
        r = requests.get(url, params=params, timeout=30)
        if r.status_code == 403:
            print(f"  403 FORBIDDEN — premium only atau akses ditolak")
            return None
        if r.status_code == 404:
            print(f"  404 NOT FOUND — dataset tidak ada atau kode salah")
            return None
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        print(f"  ERROR: {exc}")
        return None


def _pause() -> None:
    time.sleep(PAUSE_SECS)


# ─────────────────────────────────────────────────────────────────────────────
# (a) COT — CFTC data dengan timestamp rilis
# ─────────────────────────────────────────────────────────────────────────────

def cek_cot_cftc() -> dict:
    """CFTC/066651 — COT Disaggregated untuk COMEX Gold Futures.

    Kode 066651 = Gold futures di CFTC legacy. Kalau ini ada, periksa apakah
    ada field timestamp rilis (bukan hanya as_of / report_date).
    """
    data = _get("datasets/CFTC/066651", {
        "rows": "3",
        "order": "desc",
    }, "CFTC/066651 — COT Gold Futures Disaggregated (3 baris terbaru)")

    result = {"tersedia": False, "kolom": [], "sample_rows": [],
              "ada_release_date": False, "catatan": ""}

    if data is None:
        return result

    ds = data.get("dataset", {})
    if not ds:
        # Coba format 'dataset_data'
        ds = data.get("dataset_data", {})

    columns = ds.get("column_names", [])
    rows = ds.get("data", [])

    result["tersedia"] = True
    result["kolom"] = columns
    result["jumlah_baris_sample"] = len(rows)

    if rows:
        result["sample_rows"] = [dict(zip(columns, r)) for r in rows[:2]]

    # Cek apakah ada field release_date, timestamp_release, atau sejenisnya
    col_lower = [c.lower() for c in columns]
    release_fields = [c for c in col_lower if "release" in c or "publish" in c or "timestamp" in c]
    result["ada_release_date"] = bool(release_fields)
    result["release_fields"] = release_fields

    print(f"  Kolom: {columns}")
    if rows:
        print(f"  Baris pertama (sample): {dict(zip(columns, rows[0]))}")

    if release_fields:
        print(f"  TIMESTAMP RILIS ADA: {release_fields}")
    else:
        print(f"  Tidak ada field release/publish — hanya 'as_of', perkiraan 3 hari tetap berlaku")

    return result


def cek_cot_cftc_legacy() -> dict:
    """CFTC/GC — COT Legacy untuk Gold (kode alternatif)."""
    data = _get("datasets/CFTC/GC_FO_ALL", {
        "rows": "3",
        "order": "desc",
    }, "CFTC/GC_FO_ALL — COT Gold Legacy (3 baris)")

    result = {"tersedia": False, "kolom": [], "ada_release_date": False}
    if data is None:
        return result

    ds = data.get("dataset", {})
    columns = ds.get("column_names", [])
    rows = ds.get("data", [])

    result["tersedia"] = True
    result["kolom"] = columns
    print(f"  Kolom: {columns}")
    if rows:
        print(f"  Sample: {dict(zip(columns, rows[0]))}")
    col_lower = [c.lower() for c in columns]
    result["ada_release_date"] = any("release" in c or "publish" in c for c in col_lower)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# (b) US10Y yield dari FRED
# ─────────────────────────────────────────────────────────────────────────────

def cek_fred_us10y() -> dict:
    """FRED/DGS10 — US 10-Year Treasury Constant Maturity Rate (harian).

    Ini yang akan dipakai sebagai Komponen C baru menggantikan DXY — korelasi
    emas dengan real yield jauh lebih langsung daripada dengan indeks dolar.
    """
    data = _get("datasets/FRED/DGS10", {
        "rows": "5",
        "order": "desc",
    }, "FRED/DGS10 — US 10-Year Treasury Yield (5 baris terbaru)")

    result = {"tersedia": False, "kolom": [], "sample": [], "terlama": None, "terbaru": None}
    if data is None:
        return result

    ds = data.get("dataset", {})
    columns = ds.get("column_names", [])
    rows = ds.get("data", [])
    oldest = ds.get("oldest_available_date")
    newest = ds.get("newest_available_date")

    result["tersedia"] = True
    result["kolom"] = columns
    result["terlama"] = oldest
    result["terbaru"] = newest
    result["sample"] = [dict(zip(columns, r)) for r in rows[:3]]

    print(f"  Tersedia! Kolom: {columns}")
    print(f"  Terlama: {oldest}  Terbaru: {newest}")
    if rows:
        print(f"  Sample terbaru: {rows[:3]}")

    return result


def cek_fred_realrate() -> dict:
    """FRED/DFII10 — Real US 10-Year Yield (harian, inflation-adjusted).

    Real yield = nominal US10Y - ekspektasi inflasi breakeven. Ini lebih
    langsung korelasinya dengan emas daripada nominal yield.
    """
    data = _get("datasets/FRED/DFII10", {
        "rows": "5",
        "order": "desc",
    }, "FRED/DFII10 — Real US 10-Year Yield TIPS (5 baris)")

    result = {"tersedia": False, "terlama": None, "terbaru": None}
    if data is None:
        return result

    ds = data.get("dataset", {})
    result["tersedia"] = True
    result["terlama"] = ds.get("oldest_available_date")
    result["terbaru"] = ds.get("newest_available_date")
    rows = ds.get("data", [])
    cols = ds.get("column_names", [])
    print(f"  Tersedia! Terlama: {result['terlama']}  Terbaru: {result['terbaru']}")
    if rows:
        print(f"  Sample: {[dict(zip(cols, r)) for r in rows[:2]]}")
    return result


def cek_fred_dxy() -> dict:
    """FRED/DTWEXBGS — Nominal Broad USD Index (DXY proxy harian dari FRED).

    Sebagai pembanding: apakah FRED punya DXY yang lebih jauh ke belakang
    daripada DXYm dari broker?
    """
    data = _get("datasets/FRED/DTWEXBGS", {
        "rows": "5",
        "order": "desc",
    }, "FRED/DTWEXBGS — Nominal Broad USD Index (5 baris)")

    result = {"tersedia": False, "terlama": None, "terbaru": None}
    if data is None:
        return result

    ds = data.get("dataset", {})
    result["tersedia"] = True
    result["terlama"] = ds.get("oldest_available_date")
    result["terbaru"] = ds.get("newest_available_date")
    rows = ds.get("data", [])
    cols = ds.get("column_names", [])
    print(f"  Tersedia! Terlama: {result['terlama']}  Terbaru: {result['terbaru']}")
    if rows:
        print(f"  Sample: {[dict(zip(cols, r)) for r in rows[:2]]}")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> int:
    if not API_KEY:
        print("GAGAL: NASDAQ_DATA_LINK_API_KEY tidak ada di .env")
        return 1

    print("=" * 70)
    print("VERIFIKASI NASDAQ DATA LINK — Panggilan API Sungguhan")
    print(f"Kunci: ...{API_KEY[-4:]} (hanya 4 karakter terakhir)")
    print("=" * 70)

    hasil: dict = {}

    # (a) COT
    print("\n── (a) COT — TIMESTAMP RILIS SUNGGUHAN? ──────────────────────────────")
    hasil["cot_066651"] = cek_cot_cftc()
    _pause()
    hasil["cot_gc_legacy"] = cek_cot_cftc_legacy()
    _pause()

    # (b) US10Y dan turunannya
    print("\n── (b) YIELD / OBLIGASI ───────────────────────────────────────────────")
    hasil["fred_us10y"] = cek_fred_us10y()
    _pause()
    hasil["fred_realrate"] = cek_fred_realrate()
    _pause()
    hasil["fred_dxy"] = cek_fred_dxy()

    # ── Ringkasan ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RINGKASAN:")

    cot = hasil.get("cot_066651", {})
    if cot.get("tersedia"):
        has_rel = cot.get("ada_release_date", False)
        print(f"  COT CFTC/066651: tersedia, "
              f"{'PUNYA release timestamp' if has_rel else 'hanya as_of — perkiraan 3 hari tetap berlaku'}")
    else:
        cot2 = hasil.get("cot_gc_legacy", {})
        if cot2.get("tersedia"):
            print("  COT CFTC/GC_FO_ALL: tersedia (lihat detail)")
        else:
            print("  COT: TIDAK tersedia (dataset 066651 dan GC_FO_ALL sama-sama gagal)")

    for key, label in [("fred_us10y", "US10Y nominal"), ("fred_realrate", "US10Y real TIPS"),
                        ("fred_dxy", "USD broad index FRED")]:
        v = hasil.get(key, {})
        if v.get("tersedia"):
            print(f"  {label}: tersedia, {v.get('terlama')} s.d. {v.get('terbaru')}")
        else:
            print(f"  {label}: TIDAK tersedia")

    print(f"\nTotal panggilan API: {_call_count}")

    # ── Simpan ─────────────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "nasdaq_verification.json"
    with out.open("w", encoding="utf-8") as f:
        json.dump(hasil, f, ensure_ascii=False, indent=2, default=str)
    print(f"Detail disimpan ke {out}")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
