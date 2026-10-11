"""Jalur A — menggabungkan kejutan makro, sentimen COT, dan rezim intermarket
menjadi satu FundamentalView.

Paket ini TIDAK BOLEH mengimpor apa pun dari bot.quant (aturan arsitektur #1).

Rumus bias:

    skor(t) = SUM_i  beta_norm_i * clip(z_i) * exp(-lambda * (t - t_i))
    bias(t) = tanh(skor / bias_scale)

dengan lambda = ln(2) / half_life. Peluruhan eksponensial membuat bias menjadi state
kontinu yang memudar, bukan lonjakan sesaat saat rilis.

beta dinormalisasi terhadap |beta| terbesar di antara event yang signifikan, sehingga
skor berada di skala yang masuk akal terlepas dari satuan return.

confidence turun bila data basi atau komponen tidak tersedia. Sintesis memakai ini
untuk bersandar ke Jalur B — lebih baik daripada memakai data usang seolah masih valid.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping

import numpy as np
import pandas as pd

from bot.config import FundamentalConfig
from bot.core.contracts import FundamentalView
from bot.news.event_study import EventBeta

__all__ = ["build_fundamental_view"]


def _as_utc(ts: datetime) -> datetime:
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)


def build_fundamental_view(
    as_of: datetime,
    calendar: pd.DataFrame,
    betas: Mapping[str, EventBeta],
    cfg: FundamentalConfig,
    cot: pd.DataFrame | None = None,
    cot_coefficient: float | None = None,
    intermarket_bias: float | None = None,
    news_sentiment: float | None = None,
    news_age_hours: float | None = None,
) -> FundamentalView:
    """Bangun FundamentalView pada waktu `as_of`.

    calendar         : keluaran add_surprise_z(), boleh berisi seluruh riwayat —
                       modul ini menyaring sendiri ke event yang SUDAH dirilis.
    betas            : hasil estimate_betas() dari data LATIH saja.
    cot              : keluaran add_cot_index(), opsional.
    cot_coefficient  : arah & kekuatan pengaruh COT, diestimasi dari data. None =
                       komponen COT tidak dipakai (belum diukur).
    intermarket_bias : -1..+1 dari rezim dolar (bot/news/intermarket.py), nilai
                       untuk SATU bar. None = tidak tersedia — entah simbolnya
                       tidak ada di broker, koefisiennya tidak signifikan, atau
                       rolling window-nya belum terisi — dan confidence turun.
    news_sentiment   : Komponen D — skor sentimen berita -1..+1 (PRA-HITUNG LLM,
                       lihat bot/news/news_sentiment.resolve_news_sentiment).
                       None = tidak tersedia. Skor jadi (bukan panggilan LLM di
                       sini) → view.py tetap fungsi murni & deterministik.
    news_age_hours   : umur artikel terbaru yang menyumbang skor; > staleness →
                       confidence menurun (ditandai STALE), tapi TIDAK abstain.
    """
    now = _as_utc(as_of)
    drivers: list[dict[str, Any]] = []

    # ── Komponen A: kejutan makro dengan peluruhan ────────────────────────────
    macro_score = 0.0
    latest_release: pd.Timestamp | None = None

    if not calendar.empty and betas:
        max_abs_beta = max(abs(b.beta) for b in betas.values())
        if max_abs_beta > 0:
            lam = math.log(2.0) / max(cfg.half_life_hours, 1e-9)

            # Hanya event yang SUDAH dirilis pada saat `now`. Ini aturan arsitektur #5.
            released = calendar[
                (calendar["released_at"] <= pd.Timestamp(now))
                & calendar["z"].notna()
                & calendar["event_id"].astype(str).isin(betas.keys())
            ]

            # Pengaruh yang sudah meluruh di bawah 1% tidak lagi berarti.
            horizon_hours = cfg.half_life_hours * 7
            cutoff = pd.Timestamp(now) - pd.Timedelta(hours=horizon_hours)
            released = released[released["released_at"] >= cutoff]

            if not released.empty:
                latest_release = released["released_at"].max()

            for row in released.itertuples(index=False):
                eb = betas[str(row.event_id)]
                age_h = (now - row.released_at.to_pydatetime()).total_seconds() / 3600.0
                decay = math.exp(-lam * max(age_h, 0.0))
                z = float(np.clip(row.z, -cfg.z_clip, cfg.z_clip))
                contribution = (eb.beta / max_abs_beta) * z * decay

                macro_score += contribution
                drivers.append(
                    {
                        "component": "macro",
                        "name": eb.event_name,
                        "event_id": eb.event_id,
                        "z": round(z, 3),
                        "beta": eb.beta,
                        "tstat": round(eb.tstat, 2),
                        "decay": round(decay, 3),
                        "contribution": round(contribution, 4),
                        "released_at": row.released_at.isoformat(),
                    }
                )

    # ── Komponen B: sentimen COT ──────────────────────────────────────────────
    cot_score = 0.0
    cot_age_days: float | None = None

    if cot is not None and not cot.empty and cot_coefficient is not None:
        available = cot[cot["released_at"] <= pd.Timestamp(now)]
        available = available[available["cot_centered"].notna()]
        if not available.empty:
            last = available.iloc[-1]
            cot_age_days = (now - last["released_at"].to_pydatetime()).total_seconds() / 86400.0
            cot_score = float(cot_coefficient) * float(last["cot_centered"])
            drivers.append(
                {
                    "component": "cot",
                    "name": "COT non-commercial net (persentil)",
                    "percentile": round(float(last["cot_index"]), 3),
                    "coefficient": cot_coefficient,
                    "contribution": round(cot_score, 4),
                    "released_at": last["released_at"].isoformat(),
                }
            )

    # ── Komponen C: rezim intermarket ─────────────────────────────────────────
    inter_score = 0.0
    if intermarket_bias is not None:
        inter_score = float(np.clip(intermarket_bias, -1.0, 1.0))
        drivers.append(
            {
                "component": "intermarket",
                "name": "Rezim dolar (DXY)",
                "contribution": round(inter_score, 4),
            }
        )

    # ── Komponen D: sentimen berita (skor pra-hitung LLM) ─────────────────────
    news_score = 0.0
    has_news = news_sentiment is not None
    if has_news:
        news_score = float(np.clip(news_sentiment, -1.0, 1.0))
        drivers.append(
            {
                "component": "news",
                "name": "Sentimen berita (scraping, skor LLM pra-hitung)",
                "contribution": round(news_score, 4),
                "age_hours": round(news_age_hours, 1) if news_age_hours is not None else None,
                "stale": (news_age_hours is not None and news_age_hours > cfg.news_staleness_hours),
            }
        )

    # ── Penggabungan ──────────────────────────────────────────────────────────
    # Bobot dari config bila sudah ditentukan walk-forward; kalau belum, komponen
    # yang tersedia dibagi rata. Ini pilihan sadar: tanpa kalibrasi, memberi bobot
    # tak seimbang berarti menebak.
    parts: list[tuple[float, float | None]] = [
        (macro_score, cfg.w_macro),
        (cot_score, cfg.w_cot if cot_coefficient is not None else None),
        (inter_score, cfg.w_intermarket if intermarket_bias is not None else None),
        (news_score, cfg.w_news if has_news else None),
    ]
    active = [
        (score, weight)
        for score, weight in parts
        if score != 0.0 or weight is not None
    ]

    if not active:
        raw = 0.0
    elif all(w is None for _, w in active):
        raw = sum(score for score, _ in active) / len(active)
    else:
        total_w = sum((w if w is not None else 0.0) for _, w in active)
        raw = (
            sum(score * (w or 0.0) for score, w in active) / total_w
            if total_w > 0
            else 0.0
        )

    bias = float(np.tanh(raw / max(cfg.bias_scale, 1e-9)))
    bias = float(np.clip(bias, -1.0, 1.0))

    # ── Confidence ────────────────────────────────────────────────────────────
    confidence = _confidence(
        cfg=cfg,
        now=now,
        latest_release=latest_release,
        cot_age_days=cot_age_days,
        has_cot=cot_coefficient is not None,
        has_intermarket=intermarket_bias is not None,
        n_macro_drivers=sum(1 for d in drivers if d["component"] == "macro"),
        has_news=has_news,
        news_age_hours=news_age_hours,
    )

    return FundamentalView(
        bias=bias,
        confidence=confidence,
        as_of=now,
        drivers=sorted(drivers, key=lambda d: abs(d.get("contribution", 0.0)), reverse=True),
    )


def _confidence(
    *,
    cfg: FundamentalConfig,
    now: datetime,
    latest_release: pd.Timestamp | None,
    cot_age_days: float | None,
    has_cot: bool,
    has_intermarket: bool,
    n_macro_drivers: int,
    has_news: bool = False,
    news_age_hours: float | None = None,
) -> float:
    """Seberapa jauh FundamentalView ini layak dipercaya.

    Menurunkannya: tidak ada event terkini, data COT/berita basi, dan komponen
    yang tidak tersedia sama sekali. Komponen D (berita) menambah ketersediaan
    sehingga saat kalender/COT/DXY kosong, berita SENDIRIAN cukup membuat
    Fundamental terwakili (tidak abstain) — sesuai aturan pemilik.
    """
    # Ketersediaan komponen. Bobotnya dari config dan dibagi rata selama belum
    # ada kalibrasi walk-forward (lihat FundamentalConfig.conf_w_*).
    availability = 0.0
    if n_macro_drivers > 0:
        availability += cfg.conf_w_macro
    if has_cot and cot_age_days is not None:
        availability += cfg.conf_w_cot
    if has_intermarket:
        availability += cfg.conf_w_intermarket
    if has_news:
        availability += cfg.conf_w_news

    if availability == 0.0:
        return 0.0

    freshness = 1.0

    if latest_release is not None:
        age_h = (now - latest_release.to_pydatetime()).total_seconds() / 3600.0
        if age_h > cfg.calendar_staleness_hours:
            # Meluruh menuju 0,3 saat umur mencapai satu horizon peluruhan penuh.
            over = (age_h - cfg.calendar_staleness_hours) / max(cfg.half_life_hours * 4, 1e-9)
            freshness *= float(np.clip(1.0 - 0.7 * over, 0.3, 1.0))
    elif n_macro_drivers == 0 and not has_intermarket and not has_news:
        # Tidak ada rilis makro terkini SEKALIGUS tidak ada komponen kontinu
        # (intermarket/berita). Bila salah satu komponen kontinu hidup, pandangan
        # punya dasar segar tiap bar → tidak dihukum karena makro sedang sepi.
        freshness *= 0.6

    if cot_age_days is not None and cot_age_days > cfg.cot_staleness_days:
        freshness *= 0.75

    # Berita basi (STALE) menurunkan keyakinan, tapi TIDAK menghilangkannya:
    # keputusan tetap memakai skor terakhir (aturan pemilik: jangan abstain).
    if has_news and news_age_hours is not None and news_age_hours > cfg.news_staleness_hours:
        over = (news_age_hours - cfg.news_staleness_hours) / max(cfg.news_horizon_hours, 1e-9)
        freshness *= float(np.clip(1.0 - 0.5 * over, 0.5, 1.0))

    return float(np.clip(availability * freshness, 0.0, 1.0))
