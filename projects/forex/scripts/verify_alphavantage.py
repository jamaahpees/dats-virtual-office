"""Verifikasi kemampuan Alpha Vantage lewat panggilan API sungguhan.

Menjawab empat pertanyaan RENCANA.md §5.1 #1:
  (a) Seberapa jauh ke belakang riwayat intraday XAU tersedia?
      → ini satu-satunya kandidat jalan keluar dari batasan "M15 hanya satu rezim"
  (b) Apakah ada proksi yield/obligasi (US10Y) yang tidak dipunyai broker?
  (c) Instrumen apa saja yang tersedia untuk tahap multi-instrumen?
  (d) Apakah NEWS_SENTIMENT punya timestamp rilis point-in-time?

PENTING: Tier gratis = 25 req/hari, 5 req/menit.
Skrip ini memakai ≤10 panggilan. Jalankan maksimum SEKALI per hari.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\verify_alphavantage.py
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
API_KEY = os.getenv("ALPHAVANTAGE_API_KEY", "").strip()
BASE_URL = "https://www.alphavantage.co/query"
REPORTS_DIR = Path("reports")
PAUSE_SECS = 13  # > 12 s = 5 req/min pada tier gratis

_call_count = 0


def _get(params: dict, label: str) -> dict | None:
    global _call_count
    params["apikey"] = API_KEY
    _call_count += 1
    print(f"\n[{_call_count}] {label} ...", flush=True)
    try:
        r = requests.get(BASE_URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        print(f"  ERROR: {exc}")
        return None
    if "Information" in data or "Note" in data:
        msg = data.get("Information") or data.get("Note")
        print(f"  LIMIT/INFO: {msg}")
        return None
    if "Error Message" in data:
        print(f"  ERROR API: {data['Error Message']}")
        return None
    return data


def _pause() -> None:
    time.sleep(PAUSE_SECS)


# ─────────────────────────────────────────────────────────────────────────────
# (a) Riwayat intraday XAU/USD
# ─────────────────────────────────────────────────────────────────────────────

def cek_forex_intraday_xau() -> dict:
    """FX_INTRADAY XAU/USD — outputsize=compact (100 data points terbaru).
    Lihat timestamp terlama untuk menilai kedalaman riwayat.
    """
    data = _get({
        "function": "FX_INTRADAY",
        "from_symbol": "XAU",
        "to_symbol": "USD",
        "interval": "15min",
        "outputsize": "compact",
    }, "FX_INTRADAY XAU/USD 15min (compact)")

    result = {"tersedia": False, "timestamp_terlama": None, "timestamp_terbaru": None,
               "jumlah_bar": 0, "sample_bar": None}

    if data is None:
        return result

    key = "Time Series FX (15min)"
    ts = data.get(key, {})
    if not ts:
        print(f"  Kunci {key!r} tidak ada. Kunci yang ada: {list(data.keys())}")
        return result

    dates = sorted(ts.keys())
    result["tersedia"] = True
    result["timestamp_terlama"] = dates[0] if dates else None
    result["timestamp_terbaru"] = dates[-1] if dates else None
    result["jumlah_bar"] = len(dates)
    if dates:
        first = dates[0]
        result["sample_bar"] = {first: ts[first]}

    print(f"  Tersedia: {result['jumlah_bar']} bar compact")
    print(f"  Terlama : {result['timestamp_terlama']}")
    print(f"  Terbaru : {result['timestamp_terbaru']}")
    return result


def cek_forex_intraday_xau_full() -> dict:
    """FX_INTRADAY XAU/USD — outputsize=full (sejauh mungkin).
    Ini yang menentukan apakah batasan rezim bisa diperbaiki.
    """
    data = _get({
        "function": "FX_INTRADAY",
        "from_symbol": "XAU",
        "to_symbol": "USD",
        "interval": "15min",
        "outputsize": "full",
    }, "FX_INTRADAY XAU/USD 15min (FULL — menentukan kedalaman riwayat)")

    result = {"tersedia": False, "timestamp_terlama": None, "timestamp_terbaru": None,
               "jumlah_bar": 0}

    if data is None:
        return result

    key = "Time Series FX (15min)"
    ts = data.get(key, {})
    if not ts:
        return result

    dates = sorted(ts.keys())
    result["tersedia"] = True
    result["timestamp_terlama"] = dates[0] if dates else None
    result["timestamp_terbaru"] = dates[-1] if dates else None
    result["jumlah_bar"] = len(dates)

    print(f"  Tersedia: {result['jumlah_bar']} bar FULL")
    print(f"  Terlama : {result['timestamp_terlama']}")
    print(f"  Terbaru : {result['timestamp_terbaru']}")

    if dates:
        try:
            tahun_terlama = int(result["timestamp_terlama"][:4])
            print(f"  → {'MENUTUP BATASAN REZIM' if tahun_terlama <= 2015 else 'TIDAK cukup jauh (butuh < 2015 untuk mencakup bear/sideways)'}")
        except (ValueError, TypeError):
            pass

    return result


# ─────────────────────────────────────────────────────────────────────────────
# (b) Proksi yield/obligasi US10Y
# ─────────────────────────────────────────────────────────────────────────────

def cek_treasury_yield() -> dict:
    """TREASURY_YIELD — kurva imbal hasil AS, termasuk 10-year."""
    data = _get({
        "function": "TREASURY_YIELD",
        "interval": "daily",
        "maturity": "10year",
    }, "TREASURY_YIELD 10-year daily")

    result = {"tersedia": False, "timestamp_terlama": None, "timestamp_terbaru": None,
               "jumlah_bar": 0}

    if data is None:
        return result

    ts = data.get("data", [])
    if not ts:
        print(f"  Kunci 'data' kosong. Kunci: {list(data.keys())}")
        return result

    dates = sorted(r["date"] for r in ts if "date" in r)
    result["tersedia"] = True
    result["timestamp_terlama"] = dates[0] if dates else None
    result["timestamp_terbaru"] = dates[-1] if dates else None
    result["jumlah_bar"] = len(dates)

    print(f"  Tersedia: {result['jumlah_bar']} observasi")
    print(f"  Terlama : {result['timestamp_terlama']}")
    print(f"  Terbaru : {result['timestamp_terbaru']}")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# (c) Instrumen yang tersedia — pasar forex
# ─────────────────────────────────────────────────────────────────────────────

def cek_fx_currency_list() -> dict:
    """FX_CURRENCY_LIST — daftar semua simbol forex yang tersedia."""
    # Bukan endpoint standar JSON — coba cek beberapa pasangan penting
    pairs_to_check = [
        ("EUR", "USD"),
        ("GBP", "USD"),
        ("USD", "JPY"),
        ("XAG", "USD"),  # Perak
        ("BTC", "USD"),  # Bitcoin — mungkin tidak ada di FX
    ]

    tersedia = []
    tidak_tersedia = []

    for from_sym, to_sym in pairs_to_check[:2]:  # batasi 2 untuk hemat rate limit
        key = f"{from_sym}/{to_sym}"
        data = _get({
            "function": "CURRENCY_EXCHANGE_RATE",
            "from_currency": from_sym,
            "to_currency": to_sym,
        }, f"CURRENCY_EXCHANGE_RATE {key}")
        _pause()

        if data and "Realtime Currency Exchange Rate" in data:
            tersedia.append(key)
            print(f"  {key}: TERSEDIA")
        else:
            tidak_tersedia.append(key)

    return {"tersedia": tersedia, "tidak_tersedia": tidak_tersedia}


def cek_xag_intraday() -> dict:
    """Cek apakah XAG/USD (perak) tersedia — kandidat instrumen kedua."""
    data = _get({
        "function": "FX_INTRADAY",
        "from_symbol": "XAG",
        "to_symbol": "USD",
        "interval": "15min",
        "outputsize": "compact",
    }, "FX_INTRADAY XAG/USD 15min (perak — kandidat multi-instrumen)")

    result = {"tersedia": False, "timestamp_terlama": None, "jumlah_bar": 0}
    if data is None:
        return result

    key = "Time Series FX (15min)"
    ts = data.get(key, {})
    if not ts:
        return result

    dates = sorted(ts.keys())
    result["tersedia"] = True
    result["timestamp_terlama"] = dates[0] if dates else None
    result["jumlah_bar"] = len(dates)
    print(f"  XAG/USD tersedia: {result['jumlah_bar']} bar, terlama {result['timestamp_terlama']}")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# (d) NEWS_SENTIMENT — apakah ada timestamp rilis point-in-time?
# ─────────────────────────────────────────────────────────────────────────────

def cek_news_sentiment() -> dict:
    """NEWS_SENTIMENT — ambil beberapa artikel dan periksa struktur timestamp."""
    data = _get({
        "function": "NEWS_SENTIMENT",
        "tickers": "FOREX:XAUUSD",
        "limit": "5",
    }, "NEWS_SENTIMENT FOREX:XAUUSD (5 artikel)")

    result = {
        "tersedia": False,
        "jumlah_artikel": 0,
        "ada_time_published": False,
        "contoh_timestamp": None,
        "catatan_lookahead": None,
    }

    if data is None:
        return result

    feed = data.get("feed", [])
    if not feed:
        print(f"  'feed' kosong. Kunci: {list(data.keys())}")
        return result

    result["tersedia"] = True
    result["jumlah_artikel"] = len(feed)

    # Periksa apakah ada field timestamp rilis
    first = feed[0] if feed else {}
    has_tp = "time_published" in first
    result["ada_time_published"] = has_tp
    if has_tp:
        result["contoh_timestamp"] = first.get("time_published")
        print(f"  time_published: {result['contoh_timestamp']}")

        # Alpha Vantage time_published adalah waktu artikel diterbitkan, BUKAN
        # waktu kejadian yang diberitakan. Untuk news sentiment, ini berbeda dari
        # timestamp rilis ekonomi — jadi tidak bisa dipakai sebagai "as_of" langsung.
        result["catatan_lookahead"] = (
            "time_published = waktu artikel diterbitkan (umumnya beberapa jam/hari "
            "SETELAH kejadian yang diberitakan). Untuk sinyal entry, ini TIDAK sama "
            "dengan timestamp rilis ekonomi. Bisa dipakai bila dipakai apa adanya — "
            "bukan look-ahead — tapi bukan pengganti kalender rilis yang presisi."
        )
        print(f"  Catatan look-ahead: {result['catatan_lookahead']}")

    # Tampilkan field yang tersedia
    print(f"  Field artikel: {list(first.keys())}")

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> int:
    if not API_KEY:
        print("GAGAL: ALPHAVANTAGE_API_KEY tidak ada di .env")
        return 1

    print("=" * 70)
    print("VERIFIKASI ALPHA VANTAGE — Panggilan API Sungguhan")
    print(f"Kunci: ...{API_KEY[-4:]} (hanya 4 karakter terakhir)")
    print("=" * 70)

    hasil: dict = {}

    # (a) Intraday XAU/USD
    print("\n── (a) RIWAYAT INTRADAY XAU/USD ──────────────────────────────────────")
    hasil["xau_compact"] = cek_forex_intraday_xau()
    _pause()
    hasil["xau_full"] = cek_forex_intraday_xau_full()
    _pause()

    # (b) US10Y
    print("\n── (b) PROXY YIELD US10Y ──────────────────────────────────────────────")
    hasil["treasury_10y"] = cek_treasury_yield()
    _pause()

    # (c) Instrumen lain
    print("\n── (c) INSTRUMEN LAIN ─────────────────────────────────────────────────")
    hasil["xag_perak"] = cek_xag_intraday()
    _pause()

    # (d) News sentiment
    print("\n── (d) NEWS_SENTIMENT — TIMESTAMP RILIS ──────────────────────────────")
    hasil["news_sentiment"] = cek_news_sentiment()

    # ── Ringkasan ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RINGKASAN:")
    xau = hasil.get("xau_full", {})
    if xau.get("tersedia"):
        terlama = xau.get("timestamp_terlama", "?")
        try:
            tahun = int(str(terlama)[:4])
            menutup = tahun <= 2015
        except (ValueError, TypeError):
            tahun, menutup = "?", False
        print(f"  XAU/USD 15min FULL: tersedia, terlama {terlama} "
              f"({'menutup batasan rezim' if menutup else 'TIDAK menutup batasan'})")
    else:
        print("  XAU/USD 15min FULL: TIDAK tersedia")

    us10y = hasil.get("treasury_10y", {})
    if us10y.get("tersedia"):
        print(f"  US10Y harian: tersedia, {us10y['jumlah_bar']} observasi, "
              f"sejak {us10y['timestamp_terlama']}")
    else:
        print("  US10Y harian: TIDAK tersedia")

    xag = hasil.get("xag_perak", {})
    print(f"  XAG/USD (perak): {'tersedia' if xag.get('tersedia') else 'tidak tersedia'}")

    news = hasil.get("news_sentiment", {})
    if news.get("tersedia"):
        print(f"  NEWS_SENTIMENT: tersedia, time_published ADA — "
              f"{'tapi bukan pengganti kalender rilis presisi' if news.get('ada_time_published') else 'format tidak jelas'}")
    else:
        print("  NEWS_SENTIMENT: tidak tersedia atau tidak ada artikel")

    print(f"\nTotal panggilan API dipakai: {_call_count} dari 25 jatah harian")

    # ── Simpan ke file ─────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "alphavantage_verification.json"
    with out.open("w", encoding="utf-8") as f:
        json.dump(hasil, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nDetail disimpan ke {out}")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
