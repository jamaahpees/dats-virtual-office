"""Sinkronisasi kalender ekonomi dari feed agent (`calendar.json`) ke CSV lokal.

Sumber: repo `joor0x/forex-factory-agent-feed` — konsolidasi kalender Forex
Factory yang diperbarui tiap jam oleh GitHub Actions dan bisa dikonsumsi lewat
raw URL. Ini menggantikan scraping Investing.com langsung untuk DATA BARU;
arsip history `calendar_investing.csv` dibiarkan apa adanya (keputusan pemilik,
2026-09-11).

Kenapa file terpisah dan bukan digabung ke `calendar_investing.csv`:
  - Data lama (history) tidak boleh bersinggungan dengan data baru dari feed;
    pemilik memutuskan sejarah dibiarkan, baris baru mutlak dari feed.
  - `load_calendar()` di `bot/news/calendar_feed.py` hanya butuh CSV dengan
    kolom CALENDAR_COLUMNS — file terpisah langsung kompatibel.

TIDAK menambah trial: ini pengambilan data, bukan konfigurasi strategi.

FORMAT FEED (calendar.json):
  [
    {
      "time": "07:00",
      "timezone": "Asia/Karachi",
      "currency": "EUR",
      "impact": "orange",
      "impact_level": "medium",
      "event": "Core CPI Flash Estimate y/y",
      "detail": "https://www.forexfactory.com/...",
      "actual": "2.4%",
      "forecast": null,
      "previous": null,
      "day": "Tue",
      "date": "01/09/2026",
      "datetime_utc": "2026-09-01T02:00:00Z",
      "scraped_at": "2026-09-11T12:37:10.138967+00:00"
    },
    ...
  ]

Kolom target (CALENDAR_COLUMNS dari calendar_feed):
  released_at (UTC) · event_id · event_name · currency · impact ·
  actual · forecast · previous

Map ID stabil untuk `event_id`: feed tidak punya id event yang stabil, jadi
dibuat hash stabil dari (currency, event, tz pengarah, waktu asli) supaya event
yang sama di-scrape berulang tetap satu id.

Waktu: `datetime_utc` adalah sumber kebenaran (sudah UTC). `timezone`/`time`
hanya dipakai untuk fallback + dimasukkan ke kolom `tz_source` (dokumentatif).

Nilai numerik: feed memberi string seperti "162K", "0.3%". Normalisasi:
  - akhiran K → ×1000, M → ×1_000_000, B → ×1_000_000_000
  - akhiran % dihapus (nilai sudah dipecah ke unit)
  - 0.1% → 0.1 (bukan 0.001) — mengikuti konvensi CSV existing (unit kolom).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AGENT_CSV = ROOT / "data" / "calendar_agent.csv"

# Kompatibel dengan CALENDAR_COLUMNS di bot/news/calendar_feed.py ditambah
# kolom dokumentatif. Superset — load_calendar hanya membaca sebagian.
AGENT_COLUMNS = (
    "released_at",
    "event_id",
    "event_name",
    "currency",
    "impact",
    "actual",
    "forecast",
    "previous",
    "tz_source",
    "scraped_at",
)

AGENT_FEED_URL = (
    "https://raw.githubusercontent.com/"
    "joor0x/forex-factory-agent-feed/main/news/calendar.json"
)

# Currency → mata uang tunggal. Feed memberi satu kolom `currency` (mis "USD"),
# jadi tidak ada multi.
IMPACT_MAP = {
    "red": "high",
    "orange": "moderate",
    "yellow": "low",
    "gray": "holiday",
    "holiday": "holiday",
    "high": "high",
    "medium": "moderate",
    "moderate": "moderate",
    "low": "low",
}

# Nomor-nomor yang membuat `actual`/`forecast`/`previous` sah (termasuk "-" dan
# kosong). Ekor angka: K/M/B, %, tanda, dan koma ribuan.
_NUM_RE = re.compile(
    r"^\s*([-+]?\d+(?:[.,]\d+)?)\s*([KMB%]?)\s*$", re.IGNORECASE
)


def _parse_number(v: str | None) -> float | None:
    """Urai string numerik gaya Forex Factory menjadi float, atau None bila
    bukan angka (None, "", "-", "Tentative", ...)."""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "--", "N/A", "Tentative", "null"):
        return None
    m = _NUM_RE.match(s)
    if not m:
        return None
    angka_str = m.group(1).replace(",", "")
    try:
        angka = float(angka_str)
    except ValueError:
        return None
    suf = m.group(2).upper()
    if suf == "K":
        angka *= 1_000.0
    elif suf == "M":
        angka *= 1_000_000.0
    elif suf == "B":
        angka *= 1_000_000_000.0
    return angka


def _parse_utc(dt_str: str | None) -> pd.Timestamp | None:
    """Urai datetime_utc IANA/Z → pd.Timestamp UTC (validasi)."""
    if not dt_str:
        return None
    try:
        t = pd.Timestamp(dt_str)
        if t.tzinfo is None:
            t = t.tz_localize("UTC")
        return t.tz_convert("UTC")
    except Exception:
        return None


def _stable_event_id(cur: str, ev: str, tz_source: str, src_time: str) -> str:
    """ID stabil untuk event tanpa id: hash panjang dari penanda unik."""
    origin = f"{cur}|{ev}|{tz_source}|{src_time}".strip().lower()
    raw = hashlib.sha256(origin.encode("utf-8")).hexdigest()[:16]
    return f"ff_{raw}"


def _to_rows(events: list[dict]) -> list[dict]:
    """Konversi list event feed ke baris CSV target."""
    baris: list[dict] = []
    seen: set[tuple] = set()
    for e in events:
        if not isinstance(e, dict):
            continue
        utc = _parse_utc(e.get("datetime_utc"))
        if utc is None:
            continue
        rel = str(utc)
        cur = (e.get("currency") or "").strip().upper()
        ev = (e.get("event") or "").strip()
        if not cur or not ev:
            continue

        imp_raw = (e.get("impact") or e.get("impact_level") or "").strip().lower()
        impact = IMPACT_MAP.get(imp_raw, "low")

        tz_src = (e.get("timezone") or "").strip()
        src_time = str(e.get("time") or "") + "|" + str(e.get("date") or "")
        eid = _stable_event_id(cur, ev, tz_src, src_time)

        key = (rel, eid)
        if key in seen:
            continue
        seen.add(key)

        baris.append({
            "released_at": rel,
            "event_id": eid,
            "event_name": ev,
            "currency": cur,
            "impact": impact,
            "actual": _parse_number(e.get("actual")),
            "forecast": _parse_number(e.get("forecast")),
            "previous": _parse_number(e.get("previous")),
            "tz_source": tz_src,
            "scraped_at": str(e.get("scraped_at") or ""),
        })
    return baris


def _merge_dedup(lama: pd.DataFrame | None, baru: list[dict]) -> pd.DataFrame:
    """Gabung baris baru ke DataFrame lama, dedup per (released_at, event_id).

    `released_at` dinormalisasi ke UTC di sini (bukan di `_to_rows`) supaya
    `lama` (Timestamp) dan `baru` (string) sejenis saat diurutkan.
    """
    df_baru = pd.DataFrame(baru, columns=AGENT_COLUMNS)
    if not df_baru.empty:
        df_baru["released_at"] = pd.to_datetime(df_baru["released_at"], utc=True, errors="coerce")
    if lama is not None and not lama.empty:
        # Pertahanan: apapun bentuk `released_at` di DataFrame lama, samakan ke
        # UTC sebelum digabung (load_existing_agent_csv sudah menormalisasi,
        # tapi pemanggil lain boleh memberi string mentah).
        lama = lama.copy()
        lama["released_at"] = pd.to_datetime(lama["released_at"], utc=True, errors="coerce")
    if lama is None or lama.empty:
        return df_baru.sort_values("released_at").reset_index(drop=True)
    gabung = pd.concat([lama, df_baru], ignore_index=True)
    gabung = (
        gabung.drop_duplicates(subset=["released_at", "event_id"], keep="last")
        .sort_values("released_at")
        .reset_index(drop=True)
    )
    return gabung


def load_existing_agent_csv() -> pd.DataFrame | None:
    if not AGENT_CSV.exists():
        return None
    try:
        df = pd.read_csv(AGENT_CSV, encoding="latin-1", low_memory=False)
    except Exception:
        return None
    if df.empty or not {"released_at", "event_id"}.issubset(df.columns):
        return None
    df["released_at"] = pd.to_datetime(df["released_at"], utc=True, errors="coerce")
    return df


def download_feed(url: str = AGENT_FEED_URL, timeout_s: int = 45) -> list[dict]:
    """Unduh calendar.json dari raw URL feed. Mengembalikan list dict event."""
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        payload = resp.read().decode("utf-8")
    data = json.loads(payload)
    if not isinstance(data, list):
        raise ValueError(f"Feed berbentuk {type(data).__name__}, bukan list")
    return data


def sync_agent_feed(url: str = AGENT_FEED_URL, *, network: bool = True) -> dict:
    """Eksekusi satu siklus sinkronisasi feed agent.

    Bila `network=False` hanya membaca feed dari file lokal (untuk tes).
    """
    now_utc = datetime.now(timezone.utc)
    if network:
        events = download_feed(url)
    else:
        return {
            "success": False,
            "message": "network=False — tidak mengunduh feed.",
            "events": [],
            "now_utc": now_utc.isoformat(),
        }

    baris = _to_rows(events)
    if not baris:
        return {
            "success": True,
            "rows_total": 0,
            "rows_added": 0,
            "rows_updated": 0,
            "message": "Feed kosong atau tidak bisa diurai.",
            "now_utc": now_utc.isoformat(),
            "events": [],
        }

    lama = load_existing_agent_csv()
    gabung = _merge_dedup(lama, baris)

    AGENT_CSV.parent.mkdir(parents=True, exist_ok=True)
    gabung.to_csv(AGENT_CSV, index=False, encoding="latin-1")

    tambah = 0
    if lama is not None:
        kunci_lama = set(zip(lama["released_at"].astype(str), lama["event_id"]))
        kunci_baru = set(zip(gabung["released_at"].astype(str), gabung["event_id"]))
        tambah = len(kunci_baru - kunci_lama)

    return {
        "success": True,
        "rows_total": len(gabung),
        "rows_added": int(tambah),
        "rows_updated": 0,
        "message": f"Agent feed sync: {len(gabung)} baris total, +{int(tambah)} baru.",
        "now_utc": now_utc.isoformat(),
        "scraped_at": str(baris[0].get("scraped_at") or ""),
        "events": events,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--local", metavar="JSON", help="baca feed dari file lokal (tes)")
    parser.add_argument("--status", action="store_true", help="hanya tampilkan isi, jangan simpan")
    args = parser.parse_args()

    if args.local:
        with open(args.local, encoding="utf-8") as f:
            events = json.load(f)
        baris = _to_rows(events)
        out = {
            "rows_total": len(baris),
            "rows_added": len(baris),
            "message": f"Baca dari file lokal: {len(baris)} baris.",
            "released_at_range": (baris[0]["released_at"], baris[-1]["released_at"])
            if baris else None,
        }
        if args.status:
            print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
            return 0
        gabung = _merge_dedup(load_existing_agent_csv(), baris)
        AGENT_CSV.parent.mkdir(parents=True, exist_ok=True)
        gabung.to_csv(AGENT_CSV, index=False, encoding="latin-1")
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
        return 0

    if args.status:
        df = load_existing_agent_csv()
        if df is None or df.empty:
            print("data/calendar_agent.csv belum ada atau kosong.")
            return 0
        print(f"baris: {len(df)}")
        print(df.tail(10).to_string())
        return 0

    res = sync_agent_feed()
    print(json.dumps(res, indent=2, ensure_ascii=False, default=str))
    return 0 if res["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())