"""Modul Otomatisasi Background Scraping & Sync Kalender Ekonomi & Berita XAUUSD.

Tanggung jawab:
  1. Sinkronisasi inkremental kalender ekonomi Investing.com secara berkala
     (endpoints.investing.com/pd-instruments/v1/calendars/economic/events/occurrences).
  2. Sinkronisasi inkremental berita & analisis XAUUSD Investing.com secara berkala.
  3. Deteksi peristiwa berbobot tinggi (High Impact) & FOMC yang akan datang dalam 24–48 jam.
  4. Penyimpanan status berkala ke `logs/news_sync_status.json` untuk dashboard dan GUI.
  5. Thread worker daemon (AutoNewsUpdater) yang berjalan tanpa memblokir aplikasi utama.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Saat frozen (PyInstaller onedir), `__file__` berada di _internal/ sehingga
# resolusi naive .parent.parent.parent menunjuk ke _internal/ (tanpa data/ dan
# logs/): AutoNewsUpdater akan menulis ke _internal/logs/ yang basi, dan status
# yang dibaca dashboard (dist/logs/) tetap kosong. Cari folder aplikasi bersama
# yang memuat data/ + logs/ (pola yang sama dengan status_app.ROOT).
ROOT = Path(__file__).resolve().parent.parent.parent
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

import pandas as pd

from bot.scraping.http import HttpError, fetch_json, fetch_text

logger = logging.getLogger("bot.news.auto_updater")

CALENDAR_CSV = ROOT / "data" / "calendar_investing.csv"
NEWS_CSV = ROOT / "data" / "news_analysis.csv"
STATUS_JSON = ROOT / "logs" / "news_sync_status.json"

CALENDAR_ENDPOINT = (
    "https://endpoints.investing.com/pd-instruments/v1/calendars/economic"
    "/events/occurrences"
)
NEWS_PATH = "currencies/xau-usd-opinion"
NEWS_FIELDS = [
    "article_id", "title", "url", "provider", "writer_id",
    "published_at", "updated_at", "date",
    "article_type", "news_type", "editors_pick", "featured",
    "instrument_ids", "category_ids", "country_ids", "economic_event_ids",
    "comments_count", "keywords", "summary",
]

IMPACT_MAP = {"high": "high", "medium": "moderate", "low": "low"}
DEFAULT_COUNTRIES = "25,32,6,37,72,22,17,39,14,10,35,43,56,36,110,11,26,12,4,5"
HEADERS = {
    "Referer": "https://www.investing.com/",
    "Origin": "https://www.investing.com",
    "Accept": "application/json, text/plain, */*",
}


def sync_calendar_incremental(
    lookback_days: int = 3,
    forward_days: int = 14,
    country_ids: str = DEFAULT_COUNTRIES,
) -> dict[str, Any]:
    """Ambil data kalender ekonomi terbaru dan gabungkan secara inkremental."""
    sekarang = datetime.now(timezone.utc)
    lama: pd.DataFrame | None = None
    if CALENDAR_CSV.exists():
        try:
            lama = pd.read_csv(CALENDAR_CSV, encoding="latin-1", low_memory=False)
            lama["released_at"] = pd.to_datetime(lama["released_at"], errors="coerce", utc=True)
        except Exception as e:
            logger.warning("Gagal membaca %s lama: %s", CALENDAR_CSV.name, e)

    # Tentukan jangkar waktu mulai dari kejadian lampau
    if lama is None or lama.empty or lama["released_at"].isna().all():
        mulai_dt = sekarang - timedelta(days=30)
    else:
        past = lama[lama["released_at"] <= sekarang]
        if past.empty or past["released_at"].isna().all():
            terakhir = sekarang
        else:
            terakhir = past["released_at"].max().to_pydatetime()
        mulai_dt = min(sekarang, terakhir) - timedelta(days=lookback_days)

    akhir_dt = sekarang + timedelta(days=forward_days)
    if mulai_dt >= akhir_dt:
        akhir_dt = mulai_dt + timedelta(days=max(1, forward_days))

    mulai_str = mulai_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    akhir_str = akhir_dt.strftime("%Y-%m-%dT%H:%M:%S.999Z")

    baris: list[dict[str, Any]] = []
    cache: dict[str, Any] = {}
    cursor: str | None = None
    halaman = 0

    while True:
        params = [
            "domain_id=1",
            "limit=200",
            f"start_date={mulai_str}",
            f"end_date={akhir_str}",
            f"country_ids={country_ids}",
        ]
        if cursor:
            params.append(f"cursor={cursor}")

        url = f"{CALENDAR_ENDPOINT}?{'&'.join(params)}"
        data = fetch_json(url, headers=HEADERS)

        for e in data.get("events", []):
            cache[e["event_id"]] = e

        occs = data.get("occurrences", [])
        cursor = data.get("next_page_cursor")
        halaman += 1

        for o in occs:
            eid = o.get("event_id")
            meta = cache.get(eid, {})
            baris.append({
                "released_at": o.get("occurrence_time"),
                "event_id": eid,
                "event_name": (meta.get("event_translated") or meta.get("short_name") or ""),
                "currency": (meta.get("currency") or "").strip().upper(),
                "impact": IMPACT_MAP.get(str(meta.get("importance", "")).lower()),
                "actual": o.get("actual"),
                "forecast": o.get("forecast"),
                "previous": o.get("previous"),
            })

        if not cursor or not occs:
            break
        # Jaring pengaman anti-hang: paginasi tak berujung bisa memblokir thread
        # AutoNewsUpdater selamanya (siklus macet 240s+). Batasan halaman keras —
        # 3 halaman × 200 = 600 baris sudah jauh melebihi jendela 3+14 hari.
        if halaman >= 5:
            logger.warning("Paginate kalender dihentikan di %s halaman (anti-hang).", halaman)
            break
        time.sleep(0.3)

    if not baris:
        return {
            "success": True,
            "rows_added": 0,
            "rows_updated": 0,
            "total_rows": len(lama) if lama is not None else 0,
            "message": "Tidak ada occurrence baru pada jendela waktu.",
        }

    # Bersihkan dan validasi
    df_raw = pd.DataFrame(baris)
    df_raw["released_at"] = pd.to_datetime(df_raw["released_at"], utc=True, errors="coerce", format="ISO8601")
    for c in ("actual", "forecast", "previous"):
        df_raw[c] = pd.to_numeric(df_raw[c], errors="coerce")
    df_raw["event_name"] = (
        df_raw["event_name"].astype(str).str.strip()
        .str.replace("’", "'", regex=False)
        .str.replace("‘", "'", regex=False)
        .str.replace("“", '"', regex=False)
        .str.replace("”", '"', regex=False)
        .str.replace("–", "-", regex=False)
        .str.replace("—", "-", regex=False)
    )
    baru = df_raw[df_raw["released_at"].notna() & df_raw["impact"].notna()]

    if lama is not None and not lama.empty:
        n_lama = len(lama)
        idx = ["event_id", "released_at"]
        ref = lama.drop_duplicates(subset=idx, keep="last").set_index(idx)
        b = baru.set_index(idx)

        # Pertahankan data lama jika balasan API terbaru null
        for kolom in ("actual", "forecast", "previous"):
            if kolom in ref.columns and kolom in b.columns:
                sejajar = ref[kolom].reindex(b.index)
                perlu = b[kolom].isna() & sejajar.notna()
                b.loc[perlu, kolom] = sejajar[perlu]
        baru = b.reset_index()

        gabung = pd.concat([lama, baru], ignore_index=True)
        gabung = gabung.drop_duplicates(subset=idx, keep="last")
        n_tambah = len(gabung) - n_lama
        n_perbarui = len(baru) - n_tambah
    else:
        gabung = baru
        n_tambah = len(baru)
        n_perbarui = 0

    gabung = gabung.sort_values("released_at").reset_index(drop=True)
    CALENDAR_CSV.parent.mkdir(parents=True, exist_ok=True)
    gabung.to_csv(CALENDAR_CSV, index=False, encoding="latin-1")

    return {
        "success": True,
        "rows_added": int(n_tambah),
        "rows_updated": int(n_perbarui),
        "total_rows": len(gabung),
        "latest_release": str(gabung["released_at"].max()),
        "message": f"Sukses update kalender: +{n_tambah} baru, {n_perbarui} diperbarui.",
    }


def _dapatkan_build_id() -> str:
    html = fetch_text(
        f"https://www.investing.com/{NEWS_PATH}",
        headers={"Accept": "text/html,application/xhtml+xml"},
    )
    m = re.search(r'"buildId":"([^"]+)"', html)
    if not m:
        raise HttpError(NEWS_PATH, "buildId tidak ditemukan di HTML halaman awal")
    return m.group(1)


def _ratakan_artikel(a: dict[str, Any]) -> dict[str, Any]:
    url = a.get("href") or a.get("url") or ""
    if url and not url.startswith("http"):
        url = f"https://www.investing.com{url}"
    return {
        "article_id": str(a.get("id", "")),
        "title": a.get("title") or "",
        "url": url,
        "provider": a.get("provider") or a.get("source") or "",
        "writer_id": a.get("author_id") or a.get("writer_id"),
        "published_at": a.get("published_date") or a.get("published_at"),
        "updated_at": a.get("updated_date") or a.get("updated_at"),
        "date": a.get("date"),
        "article_type": a.get("article_type"),
        "news_type": a.get("news_type"),
        "editors_pick": a.get("editors_pick", False),
        "featured": a.get("featured", False),
        "instrument_ids": str(a.get("instrument_ids") or ""),
        "category_ids": str(a.get("category_ids") or ""),
        "country_ids": str(a.get("country_ids") or ""),
        "economic_event_ids": str(a.get("economic_event_ids") or ""),
        "comments_count": a.get("comments_count", 0),
        "keywords": str(a.get("keywords") or ""),
        "summary": (a.get("summary") or a.get("content") or "")[:300].strip(),
    }


def sync_news_incremental(max_pages: int = 5) -> dict[str, Any]:
    """Ambil data artikel berita & opini XAUUSD terbaru dan simpan secara inkremental."""
    lama: pd.DataFrame | None = None
    dikenal: set[str] = set()

    if NEWS_CSV.exists():
        try:
            lama = pd.read_csv(NEWS_CSV, low_memory=False)
            if "article_id" in lama.columns:
                dikenal = set(lama["article_id"].dropna().astype(str))
        except Exception as e:
            logger.warning("Gagal membaca %s lama: %s", NEWS_CSV.name, e)

    build_id = _dapatkan_build_id()
    slug = NEWS_PATH.rsplit("/", 1)[-1]
    baru: list[dict[str, Any]] = []

    for hal in range(1, max_pages + 1):
        akhiran = "" if hal == 1 else f"/{hal}"
        url = (
            f"https://www.investing.com/_next/data/{build_id}/"
            f"{NEWS_PATH}{akhiran}.json"
            f"?currency[0]={slug}&currency[1]={hal}"
        )
        data = fetch_json(url, headers=HEADERS)
        artikel = (
            data.get("pageProps", {})
            .get("state", {})
            .get("analysisStore", {})
            .get("_analysis")
            or []
        )
        if not artikel:
            break

        belum = [a for a in artikel if str(a.get("id")) not in dikenal]
        for a in belum:
            dikenal.add(str(a.get("id")))
            baru.append(_ratakan_artikel(a))

        # Jika satu halaman penuh sudah dikenal semua, arsip sudah terkejar
        if not belum:
            break
        time.sleep(0.3)

    if not baru:
        return {
            "success": True,
            "articles_added": 0,
            "total_articles": len(lama) if lama is not None else 0,
            "message": "Arsip berita sudah up-to-date.",
        }

    df_baru = pd.DataFrame(baru)[NEWS_FIELDS]

    if lama is not None and not lama.empty:
        gabung = pd.concat([lama, df_baru], ignore_index=True)
    else:
        gabung = df_baru

    gabung = (
        gabung.drop_duplicates(subset=["article_id"], keep="last")
        .sort_values("published_at", ascending=False)
        .reset_index(drop=True)
    )

    NEWS_CSV.parent.mkdir(parents=True, exist_ok=True)
    gabung.to_csv(NEWS_CSV, index=False)

    return {
        "success": True,
        "articles_added": len(df_baru),
        "total_articles": len(gabung),
        "latest_article": str(gabung["title"].iloc[0]) if not gabung.empty else "",
        "message": f"Sukses update berita: +{len(df_baru)} artikel baru.",
    }


AGENT_CSV = ROOT / "data" / "calendar_agent.csv"


def get_upcoming_high_impact(hours_ahead: int = 48) -> list[dict[str, Any]]:
    """Ambil daftar peristiwa kalender berbobot tinggi (FOMC, CPI, NFP, Fed) mendatang.

    Sumber data BARU (keputusan pemilik 2026-09-11): feed agent
    `data/calendar_agent.csv` (`joor0x/forex-factory-agent-feed`, di-scrape tiap
    jam). Historis `calendar_investing.csv` hanya dipakai bila feed belum ada —
    diarsipkan (bukan sinyal utama).
    """
    path = AGENT_CSV if AGENT_CSV.exists() else CALENDAR_CSV
    if not path.exists():
        return []

    try:
        df = pd.read_csv(path, encoding="latin-1", low_memory=False)
        df["released_at"] = pd.to_datetime(df["released_at"], errors="coerce", utc=True)
    except Exception:
        return []

    now = datetime.now(timezone.utc)
    until = now + timedelta(hours=hours_ahead)

    mask_time = (df["released_at"] >= now) & (df["released_at"] <= until)
    df_sub = df[mask_time].copy()
    if df_sub.empty:
        return []

    # Filter High Impact atau event FOMC / Fed / CPI / NFP / GDP / Powell (non-capturing group)
    pola_fomc = r"(?:fomc|fed interest|federal funds|powell|nonfarm|non-farm|cpi|pce|gdp)"
    is_fomc = df_sub["event_name"].str.contains(pola_fomc, case=False, na=False)
    is_usd_high = (df_sub["currency"] == "USD") & (df_sub["impact"] == "high")

    target_df = df_sub[is_fomc | is_usd_high].sort_values("released_at").head(15)

    hasil: list[dict[str, Any]] = []
    for _, row in target_df.iterrows():
        rel_time = row["released_at"].to_pydatetime()
        diff_secs = int((rel_time - now).total_seconds())
        jam = diff_secs // 3600
        menit = (diff_secs % 3600) // 60

        countdown = f"{jam}j {menit}m" if jam > 0 else f"{menit} menit"

        hasil.append({
            "event_name": str(row["event_name"]),
            "currency": str(row.get("currency", "USD")),
            "impact": str(row.get("impact", "high")),
            "released_at": rel_time.strftime("%Y-%m-%d %H:%M UTC"),
            "countdown": countdown,
            "forecast": row.get("forecast") if pd.notna(row.get("forecast")) else None,
            "previous": row.get("previous") if pd.notna(row.get("previous")) else None,
            "is_fomc": bool(re.search(r"fomc|fed|powell", str(row["event_name"]), re.IGNORECASE)),
        })

    return hasil


def run_full_update_cycle() -> dict[str, Any]:
    """Eksekusi satu siklus sinkronisasi lengkap dan simpan status ke disk.

    Sumber data BARU (keputusan pemilik 2026-09-11): feed agent
    `joor0x/forex-factory-agent-feed/calendar.json` (di-scrape tiap jam oleh
    GitHub Actions, dikonsumsi via raw URL). Arsip history `calendar_investing.csv`
    TIDAK disentuh — hanya feed yang mengisi data baru. Berita analisis tetap dari
    Investing.com (`sync_news_incremental`), dan status ditulis ke JSON untuk
    dashboard + warren_advisor.
    """
    now_utc = datetime.now(timezone.utc).isoformat()
    status: dict[str, Any] = {
        "timestamp": now_utc,
        "calendar": {"success": False, "message": "Belum dijalankan"},
        "news": {"success": False, "message": "Belum dijalankan"},
        "agent_feed": {"success": False, "message": "Belum dijalankan"},
        "upcoming_events": [],
    }

    # 0. Update kalender feed agent (sumber data BARU — mutlak, keputusan pemilik).
    #    Ditulis ke `data/calendar_agent.csv`. Kalau gagal (mis. offline), feed
    #    lama tetap utuh — tidak pernah menimpa dengan data kosong.
    try:
        from scripts.sync_agent_feed import sync_agent_feed
        agent_res = sync_agent_feed()
        status["agent_feed"] = agent_res
        logger.info("Agent feed sync selesai: %s", agent_res.get("message"))
    except Exception as e:
        status["agent_feed"] = {"success": False, "error": str(e)}
        logger.error("Agent feed sync gagal: %s", e)

    # 1. Ambil upcoming FOMC & High Impact — HANYA dari feed agent (sumber data
    #    BARU). Dihitung SEJAK sekarang sebelum scrape Investing yang lambat, supaya
    #    status + rencana berita terisi event masa kini walau scrape gagal/macet.
    try:
        events = get_upcoming_high_impact(hours_ahead=48)
        status["upcoming_events"] = events
    except Exception as e:
        logger.warning("Gagal memuat upcoming events: %s", e)

    # 1b. Tulis TULANGAN status segera (jalur cepat) — rencana berita di
    #     dashboard/GUI berisi event mendatang TERKINI bahkan sebelum scrape
    #     Investing selesai/macet. Scrape di bawah menimpa file bila sukses.
    try:
        _write_status_json(status)
    except Exception as e:
        logger.error("Gagal menulis status AJAR (fast path): %s", e)

    # 2. Update Kalender history (arsip — tidak mengganti data baru, hanya
    #    melengkapi; TIDAK menjadi sumber sinyal utama lagi).
    try:
        cal_res = sync_calendar_incremental(lookback_days=3, forward_days=14)
        status["calendar"] = cal_res
        logger.info("Kalender sync selesai: %s", cal_res.get("message"))
    except Exception as e:
        status["calendar"] = {"success": False, "error": str(e)}
        logger.error("Kalender sync gagal: %s", e)

    # 3. Update Berita
    try:
        news_res = sync_news_incremental(max_pages=3)
        status["news"] = news_res
        logger.info("Berita sync selesai: %s", news_res.get("message"))
    except Exception as e:
        status["news"] = {"success": False, "error": str(e)}
        logger.error("Berita sync gagal: %s", e)

    # 4. Simpan ke logs/news_sync_status.json (hasil scrape terkini).
    try:
        _write_status_json(status)
    except Exception as e:
        logger.error("Gagal menulis status JSON: %s", e)

    return status


def _write_status_json(status: dict[str, Any]) -> None:
    """Tulis status sinkronisasi ke `logs/news_sync_status.json` (atomik)."""
    STATUS_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATUS_JSON)


def read_sync_status() -> dict[str, Any]:
    """Baca status sinkronisasi terbaru dari file JSON."""
    if not STATUS_JSON.exists():
        return {
            "timestamp": None,
            "calendar": {"success": False, "message": "Belum ada siklus"},
            "news": {"success": False, "message": "Belum ada siklus"},
            "upcoming_events": [],
        }
    try:
        return json.loads(STATUS_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}


class AutoNewsUpdater:
    """Thread daemon background untuk scraping & update kalender/news berkala."""

    def __init__(self, interval_minutes: int = 15) -> None:
        self.interval_secs = max(60, interval_minutes * 60)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.last_run_time: datetime | None = None

    def start(self) -> None:
        """Mulai thread background."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, name="AutoNewsUpdater", daemon=True)
            self._thread.start()
            logger.info("AutoNewsUpdater thread dimulai (interval: %d menit)", self.interval_secs // 60)

    def stop(self) -> None:
        """Hentikan thread background secara bersih."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
            logger.info("AutoNewsUpdater thread dihentikan.")

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def trigger_sync_now(self) -> dict[str, Any]:
        """Picuan sinkronisasi instan di luar interval timer."""
        return run_full_update_cycle()

    def _run_loop(self) -> None:
        # Guard: jangan pernah jalankan loop tak terbatas di thread utama (misal saat testing di-mock)
        if threading.current_thread() is threading.main_thread():
            return

        # Jalankan sekali saat startup (dengan jeda 5 detik agar inisialisasi utama tuntas)
        if self._stop_event.wait(5.0):
            return

        while not self._stop_event.is_set():
            try:
                run_full_update_cycle()
                self.last_run_time = datetime.now(timezone.utc)
            except Exception as e:
                logger.error("Galat pada loop AutoNewsUpdater: %s", e)

            # Tunggu interval atau sampai diminta stop
            if self._stop_event.wait(self.interval_secs):
                break


# Instance global singleton
_global_updater: AutoNewsUpdater | None = None


def get_global_updater(interval_minutes: int = 15) -> AutoNewsUpdater:
    global _global_updater
    if _global_updater is None:
        _global_updater = AutoNewsUpdater(interval_minutes=interval_minutes)
    return _global_updater
