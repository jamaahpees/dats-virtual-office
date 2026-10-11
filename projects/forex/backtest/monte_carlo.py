"""Monte Carlo — BUKU_PUTIH.md bagian 8.5.

Monte Carlo TIDAK menaikkan akurasi strategi. Ia mengubah satu angka backtest
menjadi distribusi dan mengungkap ketidakpastian yang sudah ada di dalamnya, tapi
tersembunyi di balik satu urutan trade yang kebetulan terjadi.

Dua alat di sini menjawab dua pertanyaan berbeda:

1. resample_drawdown_pct
   "Seberapa buruk drawdown bisa jadi, dari kumpulan trade yang SAMA, seandainya
   urutannya berbeda?" — dipakai menetapkan daily_loss_limit_pct dan
   max_dd_killswitch_pct yang REALISTIS, bukan optimis, karena satu backtest
   hanyalah satu dari banyak urutan yang sama mungkinnya.

2. permutation_test_total_pnl
   "Seberapa besar peluang total profit ini terjadi murni karena kebetulan?" —
   membalik tanda tiap trade secara acak (menjaga besaran, membuang arah) untuk
   mensimulasikan strategi tanpa edge sama sekali, lalu membandingkan hasil nyata
   terhadap distribusi itu.

3. daily_loss_pct_series + bootstrap_percentile
   "Seberapa buruk SATU HARI bisa jadi?" — limit harian tidak bisa diturunkan dari
   distribusi drawdown seluruh periode; satuan waktunya berbeda. Keduanya dipakai
   scripts/calibrate_risk_limits.py.

Syarat lolos (BUKU_PUTIH.md bagian 9, Fase 5): p < 0,05.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

__all__ = [
    "resample_drawdown_pct",
    "PermutationResult",
    "permutation_test_total_pnl",
    "daily_loss_pct_series",
    "bootstrap_percentile",
]


def _max_drawdown_pct(equity_path: np.ndarray) -> float:
    running_max = np.maximum.accumulate(equity_path)
    # Hindari pembagian oleh nol/negatif bila equity awal <= 0 (seharusnya tidak
    # pernah terjadi, tapi dijaga agar tidak menghasilkan NaN/inf yang menyesatkan).
    safe_peak = np.where(running_max > 0, running_max, np.nan)
    drawdown = (running_max - equity_path) / safe_peak
    return float(np.nanmax(drawdown) * 100.0) if len(drawdown) else 0.0


def resample_drawdown_pct(
    trade_pnls: list[float] | np.ndarray,
    initial_equity: float,
    n_iter: int = 10_000,
    seed: int | None = None,
) -> np.ndarray:
    """Acak URUTAN trade (bukan nilainya) sebanyak `n_iter` kali; kembalikan array
    max drawdown (%) tiap urutan.

    Persentil ke-95 dari hasil ini — BUKAN max drawdown dari backtest tunggal —
    yang dipakai menetapkan limit kerugian harian dan kill switch (BUKU_PUTIH.md
    bagian 7.2).
    """
    pnls = np.asarray(trade_pnls, dtype=float)
    if len(pnls) == 0:
        return np.zeros(n_iter)
    if initial_equity <= 0:
        raise ValueError("initial_equity harus positif")

    rng = np.random.default_rng(seed)
    results = np.empty(n_iter, dtype=float)

    for k in range(n_iter):
        order = rng.permutation(len(pnls))
        equity_path = initial_equity + np.concatenate(([0.0], np.cumsum(pnls[order])))
        results[k] = _max_drawdown_pct(equity_path)

    return results


@dataclass(frozen=True)
class PermutationResult:
    observed_total_pnl: float
    p_value: float
    n_iter: int
    null_distribution: np.ndarray

    @property
    def significant(self) -> bool:
        return self.p_value < 0.05


def permutation_test_total_pnl(
    trade_pnls: list[float] | np.ndarray,
    n_iter: int = 10_000,
    seed: int | None = None,
) -> PermutationResult:
    """Uji apakah total profit bisa dijelaskan kebetulan.

    Membalik tanda tiap trade secara acak (probabilitas 0,5) mensimulasikan
    strategi dengan besaran kerugian/keuntungan yang sama tapi TANPA edge arah
    sama sekali — null hypothesis yang wajar untuk satu backtest tunggal tanpa
    pembanding.

        p = (1 + jumlah simulasi acak dengan total >= total asli) / (1 + n_iter)

    Formula ini tidak pernah menghasilkan p = 0 — hasil asli sendiri terhitung
    sebagai satu dari kemungkinan yang diamati.
    """
    pnls = np.asarray(trade_pnls, dtype=float)
    observed = float(pnls.sum())

    if len(pnls) == 0:
        return PermutationResult(0.0, 1.0, n_iter, np.zeros(n_iter))

    rng = np.random.default_rng(seed)
    signs = rng.choice([-1.0, 1.0], size=(n_iter, len(pnls)))
    null_totals = (signs * np.abs(pnls)).sum(axis=1)

    p_value = float((1 + np.sum(null_totals >= observed)) / (1 + n_iter))

    return PermutationResult(
        observed_total_pnl=observed, p_value=p_value, n_iter=n_iter,
        null_distribution=null_totals,
    )


def daily_loss_pct_series(equity: pd.Series, active_only: bool = True) -> pd.Series:
    """Kerugian harian (%) dari ekuitas awal hari — definisi sama seperti `RiskState`.

    `RiskState.daily_loss_pct` mengukur (ekuitas_awal_hari - ekuitas_sekarang) /
    ekuitas_awal_hari. Yang menentukan apakah limit tersentuh adalah titik
    TERBURUK dalam hari itu, bukan hasil akhir harinya — hari yang turun 3% lalu
    pulih ke +1% tetap menyentuh limit.

    Ekuitas awal hari diambil dari penutup hari sebelumnya (persis seperti
    `RiskState.rolled_to` yang mengunci `equity_at_day_start` saat tanggal UTC
    berganti); hari pertama memakai titik pertamanya sendiri.

    `active_only` membuang hari yang ekuitasnya tidak bergerak sama sekali dari
    ekuitas awal hari — akhir pekan, libur, dan hari tanpa trade tertutup.
    Memasukkannya hanya mengisi distribusi dengan nol dan menarik persentil ke
    bawah secara palsu. Perhatikan pembandingnya ekuitas AWAL HARI, bukan sesama
    titik dalam hari itu: hari yang hanya punya satu titik ekuitas tetap hari
    aktif kalau titik itu berbeda dari penutup hari sebelumnya.
    """
    if len(equity) == 0:
        return pd.Series(dtype=float)

    idx = pd.DatetimeIndex(equity.index)
    by_day = equity.groupby(idx.normalize())

    day_first, day_last = by_day.first(), by_day.last()
    day_min, day_max = by_day.min(), by_day.max()

    day_start = day_last.shift(1)
    day_start.iloc[0] = day_first.iloc[0]

    loss = (day_start - day_min) / day_start * 100.0
    if active_only:
        loss = loss[(day_min != day_start) | (day_max != day_start)]
    return loss.clip(lower=0.0)


def bootstrap_percentile(
    sample: np.ndarray | list[float], q: float, n_iter: int = 10_000, seed: int | None = None
) -> tuple[float, float, float]:
    """(persentil, batas bawah CI 95%, batas atas CI 95%) lewat bootstrap.

    Persentil dari ratusan observasi punya galat sampling yang tidak kecil.
    Melaporkan satu angka telanjang menyembunyikan itu; yang dipakai sebagai limit
    adalah batas ATAS CI, supaya circuit breaker tidak dipasang terlalu ketat
    hanya karena sampelnya kebetulan jinak.
    """
    arr = np.asarray(sample, dtype=float)
    if len(arr) == 0:
        return 0.0, 0.0, 0.0
    titik = float(np.percentile(arr, q))
    if len(arr) < 2:
        return titik, titik, titik

    rng = np.random.default_rng(seed)
    draws = rng.choice(arr, size=(n_iter, len(arr)), replace=True)
    sebaran = np.percentile(draws, q, axis=1)
    lo, hi = np.percentile(sebaran, [2.5, 97.5])
    return titik, float(lo), float(hi)
