"""Uji Komponen D — sentimen berita pra-hitung (loader + resolusi kausal +
integrasi ke FundamentalView tanpa abstain)."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import pytest

from bot.config import FundamentalConfig
from bot.news.news_sentiment import load_news_sentiment, resolve_news_sentiment
from bot.news.view import build_fundamental_view

UTC = timezone.utc


def _write_csv(tmp_path, rows) -> str:
    p = tmp_path / "news_sentiment.csv"
    pd.DataFrame(rows).to_csv(p, index=False)
    return str(p)


def test_load_missing_file_returns_empty(tmp_path):
    df = load_news_sentiment(tmp_path / "tidak_ada.csv")
    assert df.empty
    assert list(df.columns) == ["article_id", "published_at", "sentiment", "title"]


def test_load_filters_bad_rows_and_clamps(tmp_path):
    path = _write_csv(tmp_path, [
        {"article_id": "1", "published_at": "2026-09-16T10:00:00Z", "sentiment": 0.5, "title": "a"},
        {"article_id": "2", "published_at": "bukan-tanggal", "sentiment": 0.5, "title": "b"},
        {"article_id": "3", "published_at": "2026-09-16T11:00:00Z", "sentiment": 9.9, "title": "c"},  # di luar -1..1
        {"article_id": "4", "published_at": "2026-09-16T12:00:00Z", "sentiment": "x", "title": "d"},
    ])
    df = load_news_sentiment(path)
    assert list(df["article_id"]) == ["1"]  # hanya baris valid & dalam rentang


def test_resolve_is_causal_ignores_future(tmp_path):
    """Aturan #5: artikel published_at > as_of tidak boleh dipakai."""
    cfg = FundamentalConfig()
    df = load_news_sentiment(_write_csv(tmp_path, [
        {"article_id": "past", "published_at": "2026-09-16T06:00:00Z", "sentiment": 0.8, "title": "p"},
        {"article_id": "future", "published_at": "2026-09-16T20:00:00Z", "sentiment": -0.9, "title": "f"},
    ]))
    as_of = datetime(2026, 9, 16, 10, tzinfo=UTC)
    score, age_h, n = resolve_news_sentiment(df, as_of, cfg)
    assert n == 1                 # hanya 'past'
    assert score > 0             # tidak tercemar 'future' yang negatif
    assert age_h == pytest.approx(4.0, abs=0.1)


def test_resolve_empty_returns_none(tmp_path):
    cfg = FundamentalConfig()
    assert resolve_news_sentiment(None, datetime(2026, 9, 16, tzinfo=UTC), cfg) == (None, None, 0)
    df = load_news_sentiment(tmp_path / "kosong.csv")
    assert resolve_news_sentiment(df, datetime(2026, 9, 16, tzinfo=UTC), cfg) == (None, None, 0)


def test_resolve_beyond_horizon_returns_none():
    cfg = FundamentalConfig(news_horizon_hours=72.0)
    df = pd.DataFrame({
        "article_id": ["old"],
        "published_at": [pd.Timestamp("2026-09-01T00:00:00Z")],
        "sentiment": [0.7],
        "title": ["t"],
    })
    as_of = datetime(2026, 9, 16, tzinfo=UTC)  # jauh di luar 72 jam
    assert resolve_news_sentiment(df, as_of, cfg) == (None, None, 0)


def test_fundamental_represented_by_news_when_no_other_data():
    """Inti aturan pemilik: berita SENDIRIAN (kalender/COT/DXY kosong) membuat
    Fundamental TERWAKILI (confidence > 0, usable) — tidak abstain."""
    cfg = FundamentalConfig()
    view = build_fundamental_view(
        as_of=datetime(2026, 9, 16, 10, tzinfo=UTC),
        calendar=pd.DataFrame(columns=["released_at", "event_id", "z"]),
        betas={},
        cfg=cfg,
        news_sentiment=0.6,
        news_age_hours=2.0,
    )
    assert view.confidence >= 0.25   # ≥ decision.min_fund_confidence default → usable
    assert view.bias > 0             # arah mengikuti sentimen bullish
    assert any(d["component"] == "news" for d in view.drivers)


def test_stale_news_lowers_but_keeps_confidence():
    """Berita basi menurunkan confidence tapi TIDAK menghilangkannya (jangan abstain)."""
    cfg = FundamentalConfig(news_staleness_hours=24.0, news_horizon_hours=72.0)
    fresh = build_fundamental_view(
        as_of=datetime(2026, 9, 16, 10, tzinfo=UTC),
        calendar=pd.DataFrame(columns=["released_at", "event_id", "z"]),
        betas={}, cfg=cfg, news_sentiment=0.6, news_age_hours=2.0,
    )
    stale = build_fundamental_view(
        as_of=datetime(2026, 9, 16, 10, tzinfo=UTC),
        calendar=pd.DataFrame(columns=["released_at", "event_id", "z"]),
        betas={}, cfg=cfg, news_sentiment=0.6, news_age_hours=60.0,
    )
    assert stale.confidence < fresh.confidence
    assert stale.confidence > 0.0


def test_no_news_still_zero_confidence_when_nothing_else():
    """Tanpa data apa pun (termasuk berita) confidence tetap 0 — regresi kontrak lama."""
    cfg = FundamentalConfig()
    view = build_fundamental_view(
        as_of=datetime(2026, 9, 5, tzinfo=UTC),
        calendar=pd.DataFrame(columns=["released_at", "event_id", "z"]),
        betas={}, cfg=cfg,
    )
    assert view.confidence == 0.0
    assert view.bias == 0.0
