"""Komponen D (Jalur A) — sentimen berita hasil scraping, skor PRA-HITUNG.

`data/news_sentiment.csv` dibuat DI LUAR jalur keputusan oleh
`scripts/score_news_sentiment.py` (penilai LLM). Modul ini HANYA membaca skor
yang sudah jadi lalu mengagregasinya secara **kausal** — hanya artikel dengan
`published_at <= as_of` (aturan arsitektur #5) — dengan peluruhan eksponensial.

Murni `pandas`/`numpy`: tidak mengimpor `bot.quant` (aturan #1), tidak menyentuh
jaringan/MT5 (aturan #2). Inilah yang membuat: (a) backtest tetap reproducible,
dan (b) bila AI/URL mati, keputusan tetap memakai skor TERAKHIR yang tersimpan
(ditandai STALE lewat umurnya) — Fundamental tidak abstain.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = ["load_news_sentiment", "resolve_news_sentiment"]

_COLS = ["article_id", "published_at", "sentiment", "title"]


def load_news_sentiment(path: str | Path) -> pd.DataFrame:
    """Baca `news_sentiment.csv` → DataFrame terurut waktu (UTC).

    Toleran: file tak ada / kolom kurang / nilai rusak → DataFrame kosong
    (bukan galat). Sentimen dibatasi -1..+1; baris tanpa waktu/skor dibuang.
    """
    p = Path(path)
    if not p.exists():
        return pd.DataFrame(columns=_COLS)
    try:
        df = pd.read_csv(p)
    except Exception:
        return pd.DataFrame(columns=_COLS)
    if "published_at" not in df.columns or "sentiment" not in df.columns:
        return pd.DataFrame(columns=_COLS)

    df = df.copy()
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
    df["sentiment"] = pd.to_numeric(df["sentiment"], errors="coerce")
    df = df.dropna(subset=["published_at", "sentiment"])
    df = df[(df["sentiment"] >= -1.0) & (df["sentiment"] <= 1.0)]
    if "title" not in df.columns:
        df["title"] = ""
    if "article_id" not in df.columns:
        df["article_id"] = ""
    # article_id selalu string — id numerik/campur jangan sampai memecah
    # keanggotaan set saat dedup di scripts/score_news_sentiment.py.
    df["article_id"] = df["article_id"].astype(str)
    df["title"] = df["title"].fillna("").astype(str)
    df = df.sort_values("published_at").reset_index(drop=True)
    return df[_COLS]


def resolve_news_sentiment(
    df: pd.DataFrame | None,
    as_of,
    cfg,
) -> tuple[float | None, float | None, int]:
    """Skor sentimen kausal pada `as_of`.

    Return `(skor, umur_jam_artikel_terbaru, n_artikel)`:
      - skor  : rata-rata sentimen berbobot peluruhan (-1..+1), atau None bila
                tidak ada artikel yang layak.
      - umur  : jam sejak artikel TERBARU (≤ as_of) — dipakai menandai STALE.
      - n     : jumlah artikel yang berkontribusi.

    Kausal ketat: hanya `published_at <= as_of`, dan hanya dalam
    `cfg.news_horizon_hours`. Bobot = exp(-ln2/half_life * umur).
    """
    if df is None or df.empty:
        return None, None, 0

    now = pd.Timestamp(as_of)
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    else:
        now = now.tz_convert("UTC")

    avail = df[df["published_at"] <= now]
    if avail.empty:
        return None, None, 0

    cutoff = now - pd.Timedelta(hours=float(cfg.news_horizon_hours))
    recent = avail[avail["published_at"] >= cutoff]
    if recent.empty:
        return None, None, 0

    lam = math.log(2.0) / max(float(cfg.news_half_life_hours), 1e-9)
    ages_h = (now - recent["published_at"]).dt.total_seconds().to_numpy() / 3600.0
    ages_h = np.clip(ages_h, 0.0, None)
    weights = np.exp(-lam * ages_h)
    sent = recent["sentiment"].to_numpy(dtype=float)

    denom = float(weights.sum())
    if denom <= 0.0:
        return None, None, 0
    score = float(np.clip((sent * weights).sum() / denom, -1.0, 1.0))
    latest_age_h = float(ages_h.min())
    return score, latest_age_h, int(len(recent))
