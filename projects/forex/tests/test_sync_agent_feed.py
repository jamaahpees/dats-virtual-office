"""Unit test mapping feed Forex Factory → CSV kalender (`scripts/sync_agent_feed.py`).

Murni — tidak menyentuh jaringan. Memverifikasi:
  - parsing waktu UTC (`datetime_utc` → `released_at`),
  - normalisasi nilai numerik ("162K" / "0.3%" / "-" / "Tentative"),
  - pemetaan impact FF (red/orange/yellow/gray → high/moderate/low/holiday),
  - `event_id` stabil per (currency, event, tz, waktu),
  - dedup per (released_at, event_id), baris lama dipertahankan,
  - kompatibilitas kolom dengan `load_calendar()` di jalur keputusan.
"""

from __future__ import annotations

import json

from scripts.sync_agent_feed import (
    _merge_dedup,
    _parse_number,
    _parse_utc,
    _stable_event_id,
    _to_rows,
    load_existing_agent_csv,
)
import pandas as pd


def _feed_event(**overrides) -> dict:
    base = {
        "time": "07:00",
        "timezone": "Asia/Karachi",
        "currency": "EUR",
        "impact": "orange",
        "impact_level": "medium",
        "event": "Core CPI Flash Estimate y/y",
        "detail": "https://www.forexfactory.com/calendar?month=September#detail=151304",
        "actual": "2.4%",
        "forecast": None,
        "previous": None,
        "day": "Tue",
        "date": "01/09/2026",
        "datetime_utc": "2026-09-01T02:00:00Z",
        "scraped_at": "2026-09-11T12:37:10.138967+00:00",
    }
    base.update(overrides)
    return base


def test_parse_utc_normal_and_naive():
    t = _parse_utc("2026-09-01T02:00:00Z")
    assert t is not None and t.tzinfo is not None
    assert t.tz_convert("UTC").isoformat().startswith("2026-09-01T02:00:00")

    naive = _parse_utc("2026-09-01T02:00:00")
    assert naive is not None and naive.tzinfo is not None  # dilokalkan ke UTC

    assert _parse_utc("") is None
    assert _parse_utc(None) is None
    assert _parse_utc("bukan-tanggal") is None


def test_parse_number():
    assert _parse_number("162K") == 162_000.0
    assert _parse_number("0.3%") == 0.3
    assert _parse_number("1.5M") == 1_500_000.0
    assert _parse_number("2B") == 2_000_000_000.0
    assert _parse_number("-0.2%") == -0.2
    assert _parse_number("1,234") == 1234.0
    assert _parse_number(None) is None
    assert _parse_number("") is None
    assert _parse_number("-") is None
    assert _parse_number("Tentative") is None


def test_impact_mapping():
    ev = _feed_event()
    # semua warna FF → grade internal
    for warna, grade in [
        ("red", "high"),
        ("orange", "moderate"),
        ("yellow", "low"),
        ("gray", "holiday"),
    ]:
        rows = _to_rows([_feed_event(impact=warna, impact_level=None, datetime_utc="2026-09-01T02:00:00Z")])
        assert rows[0]["impact"] == grade, (warna, rows[0]["impact"])

    # impact_level fallback bila `impact` kosong
    rows = _to_rows([_feed_event(impact=None, impact_level="high", datetime_utc="2026-09-01T02:00:00Z")])
    assert rows[0]["impact"] == "high"


def test_utc_source_of_truth():
    ev = _feed_event(datetime_utc="2026-09-10T20:30:00Z")
    rows = _to_rows([ev])
    # `str(utc)` pandas Timestamp → "2026-09-10 20:30:00+00:00"
    assert rows[0]["released_at"].startswith("2026-09-10")
    assert rows[0]["released_at"].endswith("20:30:00+00:00")
    assert rows[0]["tz_source"] == "Asia/Karachi"


def test_event_id_stable_and_deterministic():
    a = _stable_event_id("EUR", "Core CPI Flash Estimate y/y", "Asia/Karachi", "07:00|01/09/2026")
    b = _stable_event_id("EUR", "Core CPI Flash Estimate y/y", "Asia/Karachi", "07:00|01/09/2026")
    c = _stable_event_id("EUR", "Core CPI Flash Estimate y/y (Diubah)", "Asia/Karachi", "07:00|01/09/2026")
    assert a == b
    assert a != c
    assert a.startswith("ff_") and len(a) == 19


def test_merge_dedup_keeps_old_and_dedup():
    lama = pd.DataFrame(
        [
            {"released_at": "2026-08-30 12:00:00+00:00", "event_id": "ff_old", "event_name": "Lama", "currency": "USD", "impact": "high", "actual": 1.0, "forecast": 0.5, "previous": 0.4, "tz_source": "", "scraped_at": ""},
        ]
    )
    baru = [
        {"released_at": "2026-08-30 12:00:00+00:00", "event_id": "ff_old", "event_name": "Lama", "currency": "USD", "impact": "high", "actual": 1.2, "forecast": 0.5, "previous": 0.4, "tz_source": "Asia/Karachi", "scraped_at": "x"},
        {"released_at": "2026-09-01 02:00:00+00:00", "event_id": "ff_new", "event_name": "Baru", "currency": "EUR", "impact": "moderate", "actual": 2.4, "forecast": None, "previous": None, "tz_source": "Asia/Karachi", "scraped_at": "x"},
    ]
    df = _merge_dedup(lama, baru)

    assert len(df) == 2  # ff_old dedup (keep last = yang baru), ff_new masuk
    assert df.shape[1] == 10  # AGENT_COLUMNS lengkap
    # cek pasangan yang tersisa
    keys = set(zip(df["released_at"].astype(str), df["event_id"]))
    assert ("2026-08-30 12:00:00+00:00", "ff_old") in keys
    assert ("2026-09-01 02:00:00+00:00", "ff_new") in keys

    # event yang versi barunya interned — nilai actual yang dipertahankan
    row_old = df[(df["event_id"] == "ff_old")].iloc[0]
    assert float(row_old["actual"]) == 1.2
    assert str(row_old["scraped_at"]) == "x"


def test_sync_agent_feed_local_roundtrip(tmp_path, monkeypatch):
    """End-to-end murni: `_to_rows` + write CSV + `load_existing_agent_csv()`."""
    import scripts.sync_agent_feed as mod

    events = [
        _feed_event(datetime_utc="2026-09-01T02:00:00Z"),
        _feed_event(datetime_utc="2026-09-11T09:00:00Z"),
    ]
    baris = _to_rows(events)

    # simpan ke tmp config
    target = tmp_path / "calendar_agent.csv"
    df = _merge_dedup(None, baris)
    df.to_csv(target, index=False, encoding="latin-1")

    monkeypatch.setattr(mod, "AGENT_CSV", target)
    loaded = load_existing_agent_csv()
    assert loaded is not None and len(loaded) == 2
    assert loaded["released_at"].isna().sum() == 0


def test_columns_match_calendar_feed():
    """Kolom CSV feed ⊆ CALENDAR_COLUMNS — `load_calendar()` bisa langsung baca."""
    from bot.news.calendar_feed import CALENDAR_COLUMNS
    from scripts.sync_agent_feed import AGENT_COLUMNS

    assert set(CALENDAR_COLUMNS) <= set(AGENT_COLUMNS)