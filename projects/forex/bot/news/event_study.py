"""Event study: mengukur arah dan kekuatan pengaruh tiap jenis event terhadap harga.

Ini poin metodologis terpenting di Jalur A. Tanda beta TIDAK BOLEH dihardcode.
Asumsi umum "CPI panas maka emas turun" tidak selalu berlaku, karena emas juga
berperan sebagai lindung nilai inflasi. Biarkan data yang menentukan.

Model per jenis event (regresi OLS, PDF #2 Bab 9):

    r[t -> t+h] = alpha + beta * z + eps

di mana r adalah return XAUUSD pada jendela `event_window_min` menit setelah rilis,
dan z adalah kejutan yang sudah dinormalisasi.

Event dengan |t-stat| di bawah ambang dibuang — pengaruhnya tidak terbukti secara
statistik, dan memakainya sama saja menambah derau ke dalam keputusan.

PENTING: beta HARUS diestimasi hanya pada data latih (in-sample). Memakai beta yang
diestimasi dari seluruh data lalu membacktest pada data yang sama adalah look-ahead
bias, dan hasilnya akan tampak jauh lebih baik dari kenyataan.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from bot.config import FundamentalConfig

__all__ = ["EventBeta", "forward_returns", "estimate_betas", "betas_to_frame"]


@dataclass(frozen=True)
class EventBeta:
    event_id: str
    event_name: str
    beta: float
    tstat: float
    n: int
    r_squared: float

    @property
    def significant(self) -> bool:
        return np.isfinite(self.tstat) and abs(self.tstat) >= 2.0


def forward_returns(
    releases: pd.Series,
    prices: pd.Series,
    window_min: int,
) -> pd.Series:
    """Return harga dari saat rilis sampai `window_min` menit sesudahnya.

    releases : Series timestamp rilis (UTC)
    prices   : Series harga close berindeks DatetimeIndex (UTC)

    Harga pada saat rilis diambil dengan pencarian mundur (bar terakhir yang sudah
    tertutup pada atau sebelum waktu rilis), sehingga tidak pernah memakai bar yang
    belum terbentuk.
    """
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise ValueError("prices harus berindeks DatetimeIndex (UTC)")
    if not prices.index.is_monotonic_increasing:
        raise ValueError("prices harus terurut menaik")

    rel = pd.DatetimeIndex(pd.to_datetime(releases, utc=True))
    after = rel + pd.Timedelta(minutes=window_min)

    # 'ffill' = ambil bar terakhir pada atau sebelum waktu target. Tidak pernah maju.
    idx0 = prices.index.get_indexer(rel, method="ffill")
    idx1 = prices.index.get_indexer(after, method="ffill")

    p0 = np.where(idx0 >= 0, prices.to_numpy()[idx0], np.nan)
    p1 = np.where(idx1 >= 0, prices.to_numpy()[idx1], np.nan)

    with np.errstate(divide="ignore", invalid="ignore"):
        ret = np.where((idx0 >= 0) & (idx1 >= 0) & (p0 != 0), (p1 - p0) / p0, np.nan)

    # Jendela yang tidak benar-benar maju (mis. rilis di akhir pekan saat pasar tutup)
    # tidak memberi informasi apa pun.
    ret = np.where(idx1 > idx0, ret, np.nan)
    return pd.Series(ret, index=releases.index, name="fwd_ret")


def _ols_slope(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    """OLS sederhana dengan intersep. Kembalikan (beta, tstat, r_squared)."""
    n = len(x)
    if n < 3:
        return float("nan"), float("nan"), float("nan")

    x_mean, y_mean = x.mean(), y.mean()
    sxx = ((x - x_mean) ** 2).sum()
    if sxx <= 0:
        return float("nan"), float("nan"), float("nan")

    beta = ((x - x_mean) * (y - y_mean)).sum() / sxx
    alpha = y_mean - beta * x_mean
    resid = y - (alpha + beta * x)

    dof = n - 2
    sse = (resid**2).sum()
    if dof <= 0 or sse <= 0:
        return float(beta), float("nan"), float("nan")

    se_beta = np.sqrt((sse / dof) / sxx)
    tstat = beta / se_beta if se_beta > 0 else float("nan")

    sst = ((y - y_mean) ** 2).sum()
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")

    return float(beta), float(tstat), float(r2)


def estimate_betas(
    calendar: pd.DataFrame,
    prices: pd.Series,
    cfg: FundamentalConfig,
    min_observations: int = 8,
) -> dict[str, EventBeta]:
    """Estimasi beta per jenis event.

    calendar : keluaran add_surprise_z(), sudah berisi kolom z
    prices   : close XAUUSD berindeks UTC, HANYA periode latih

    Mengembalikan hanya event yang signifikan (|t| >= cfg.min_beta_tstat) dan punya
    cukup observasi. Event yang gugur sengaja tidak dikembalikan — bukan dikembalikan
    dengan beta nol — agar pemanggil bisa melaporkan berapa banyak yang tersaring.
    """
    if calendar.empty:
        return {}

    work = calendar.copy()
    work["fwd_ret"] = forward_returns(work["released_at"], prices, cfg.event_window_min)
    work = work[work["z"].notna() & work["fwd_ret"].notna()]

    result: dict[str, EventBeta] = {}
    for event_id, group in work.groupby("event_id", sort=False):
        if len(group) < min_observations:
            continue

        beta, tstat, r2 = _ols_slope(
            group["z"].to_numpy(dtype=float),
            group["fwd_ret"].to_numpy(dtype=float),
        )
        if not np.isfinite(beta) or not np.isfinite(tstat):
            continue
        if abs(tstat) < cfg.min_beta_tstat:
            continue

        result[str(event_id)] = EventBeta(
            event_id=str(event_id),
            event_name=str(group["event_name"].iloc[0]),
            beta=beta,
            tstat=tstat,
            n=len(group),
            r_squared=r2,
        )

    return result


def betas_to_frame(betas: dict[str, EventBeta]) -> pd.DataFrame:
    """Tabel diagnostik wajib Fase 2 — beta dan t-statistic per event."""
    if not betas:
        return pd.DataFrame(columns=["event_id", "event_name", "beta", "tstat", "n", "r_squared"])
    return (
        pd.DataFrame([b.__dict__ for b in betas.values()])
        .sort_values("tstat", key=lambda s: s.abs(), ascending=False)
        .reset_index(drop=True)
    )
