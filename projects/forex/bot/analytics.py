"""Analitik kinerja strategi. Fungsi murni — tidak menyentuh API MT5 maupun broker.

Modul ini menjawab satu pertanyaan berulang di proyek ini: "seberapa bagus jalan
ekuitas ini, dan dibandingkan apa?" Sampai sekarang jawabannya tersebar — sebagian
di `backtest/engine.py::BacktestResult.summary()`, sebagian dihitung ulang di tiap
skrip evaluasi. Perhitungan yang disalin akan menyimpang; satu definisi di sini
membuat penyimpangan itu tidak mungkin.

MENGAPA MODUL INI ADA DI `bot/`, BUKAN DI `backtest/`
------------------------------------------------------
Metrik yang sama harus bisa dipakai untuk mengevaluasi jalan ekuitas LIVE, bukan
hanya hasil backtest. Menaruhnya di `backtest/` akan memaksa jalur live mengimpor
paket backtest hanya untuk menghitung Sharpe.

Modul ini tidak mengimpor `bot.news` maupun `bot.quant`, sehingga tidak menjadi
pintu belakang yang menyatukan kedua jalur (aturan arsitektur #1).

CATATAN KEJUJURAN ANGKA
-----------------------
Semua rasio di sini adalah statistik SAMPEL. Pada sampel pendek ia sangat tidak
stabil, dan Sharpe tinggi dari periode singkat adalah indikasi overfitting sampai
terbukti sebaliknya. Untuk menilai apakah sebuah Sharpe layak dipercaya setelah
banyak percobaan, pakai `scripts/deflated_sharpe.py` — bukan angka di sini apa
adanya. Per revisi terakhir, E[maxSR] untuk 62 trial ≈ 2,34.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

__all__ = [
    "TRADING_DAYS",
    "PerformanceSummary",
    "to_returns",
    "sharpe_ratio",
    "sortino_ratio",
    "calmar_ratio",
    "max_drawdown_pct",
    "drawdown_series_pct",
    "profit_factor",
    "win_rate_pct",
    "expectancy",
    "cagr_pct",
    "summarize_equity",
    "summarize_trades",
]

# Hari perdagangan per tahun untuk annualisasi. Instrumen 24/7 seperti kripto
# secara teknis punya 365; angka 252 dipertahankan sebagai default supaya seluruh
# laporan proyek memakai satu penyebut dan bisa dibandingkan. Pemanggil yang
# menghitung kripto sebaiknya menyebut `periods_per_year` secara eksplisit.
TRADING_DAYS = 252


@dataclass(frozen=True)
class PerformanceSummary:
    """Ringkasan kinerja satu jalan ekuitas."""

    n_periods: int
    total_return_pct: float
    cagr_pct: float
    sharpe: float
    sortino: float
    calmar: float
    max_drawdown_pct: float
    return_over_dd: float
    volatility_pct: float
    best_period_pct: float
    worst_period_pct: float

    def as_dict(self) -> dict:
        return asdict(self)


# ─────────────────────────────────────────────────────────────────────────────
# Dasar
# ─────────────────────────────────────────────────────────────────────────────

def to_returns(equity: pd.Series) -> pd.Series:
    """Return periodik dari kurva ekuitas.

    Ekuitas non-positif menghasilkan return yang tidak bermakna (dan bisa
    menghasilkan inf), jadi titik semacam itu dibuang lebih dulu — kejadiannya
    berarti akun sudah habis, dan metrik apa pun setelah titik itu fiktif.
    """
    eq = pd.Series(equity).astype(float)
    eq = eq[eq > 0]
    return eq.pct_change().dropna()


def drawdown_series_pct(equity: pd.Series) -> pd.Series:
    """Drawdown berjalan dalam persen dari puncak sebelumnya."""
    eq = pd.Series(equity).astype(float)
    peak = eq.cummax().replace(0.0, np.nan)
    return (peak - eq) / peak * 100.0


def max_drawdown_pct(equity: pd.Series) -> float:
    dd = drawdown_series_pct(equity)
    return float(dd.max(skipna=True)) if len(dd) else 0.0


def cagr_pct(equity: pd.Series, periods_per_year: int = TRADING_DAYS) -> float:
    """Laju pertumbuhan majemuk tahunan.

    Bila indeksnya DatetimeIndex, lama periode diambil dari tanggal sebenarnya —
    lebih jujur daripada mengasumsikan tiap baris adalah satu hari perdagangan,
    karena akhir pekan dan libur membuat kedua angka itu berbeda jauh.
    """
    eq = pd.Series(equity).astype(float)
    eq = eq[eq > 0]
    if len(eq) < 2:
        return float("nan")

    if isinstance(eq.index, pd.DatetimeIndex):
        years = (eq.index[-1] - eq.index[0]).days / 365.25
    else:
        years = len(eq) / periods_per_year
    if years <= 0:
        return float("nan")

    return float(((eq.iloc[-1] / eq.iloc[0]) ** (1.0 / years) - 1.0) * 100.0)


# ─────────────────────────────────────────────────────────────────────────────
# Rasio risiko-imbal hasil
# ─────────────────────────────────────────────────────────────────────────────

def sharpe_ratio(
    returns: pd.Series,
    periods_per_year: int = TRADING_DAYS,
    risk_free_rate: float = 0.0,
) -> float:
    """Sharpe teranualisasi.

    risk_free_rate dinyatakan TAHUNAN lalu dibagi ke satuan periode. Default 0
    dipertahankan konsisten dengan seluruh laporan proyek; mengubahnya akan
    membuat angka baru tidak sebanding dengan angka lama di BUKU_PUTIH.md.
    """
    r = pd.Series(returns).dropna().astype(float)
    if len(r) < 2:
        return float("nan")
    sd = r.std(ddof=1)
    if not np.isfinite(sd) or sd <= 0:
        return float("nan")
    excess = r - risk_free_rate / periods_per_year
    return float(excess.mean() / sd * np.sqrt(periods_per_year))


def sortino_ratio(
    returns: pd.Series,
    periods_per_year: int = TRADING_DAYS,
    target: float = 0.0,
) -> float:
    """Sortino — seperti Sharpe tetapi hanya menghukum volatilitas SISI BAWAH.

    Pembedanya penting untuk strategi yang sengaja asimetris: sebuah sistem yang
    sesekali melonjak naik dihukum oleh Sharpe karena lonjakan itu menaikkan
    simpangan baku, padahal lonjakan naik bukan risiko bagi pemegangnya.

    Penyebutnya memakai simpangan baku dari deviasi negatif saja. Bila tidak ada
    satu pun periode di bawah target, rasionya tidak terdefinisi (bukan tak
    hingga) dan dikembalikan sebagai NaN — melaporkan inf akan tampak seperti
    kinerja sempurna padahal yang terjadi hanyalah sampel terlalu pendek.
    """
    r = pd.Series(returns).dropna().astype(float)
    if len(r) < 2:
        return float("nan")
    downside = r[r < target]
    if len(downside) < 2:
        return float("nan")
    dd_std = downside.std(ddof=1)
    if not np.isfinite(dd_std) or dd_std <= 0:
        return float("nan")
    return float((r.mean() - target) / dd_std * np.sqrt(periods_per_year))


def calmar_ratio(equity: pd.Series, periods_per_year: int = TRADING_DAYS) -> float:
    """Calmar — CAGR dibagi max drawdown.

    Berbeda dari Sharpe dan Sortino, penyebutnya bukan volatilitas melainkan
    kerugian terburuk yang benar-benar terjadi. Inilah yang paling dekat dengan
    pertanyaan operasional "seberapa dalam lubang yang harus saya tahan untuk
    mendapat imbal hasil ini", dan karenanya paling relevan bagi keputusan
    menjalankan atau menghentikan bot.
    """
    mdd = max_drawdown_pct(equity)
    if mdd <= 0:
        return float("nan")
    return float(cagr_pct(equity, periods_per_year) / mdd)


# ─────────────────────────────────────────────────────────────────────────────
# Metrik berbasis trade
# ─────────────────────────────────────────────────────────────────────────────

def profit_factor(pnls) -> float:
    """Total untung dibagi total rugi (nilai mutlak).

    PF < 1,0 berarti rata-rata rugi melebihi rata-rata untung — kondisi yang
    berulang kali ditemukan di proyek ini dan tidak pernah bisa diperbaiki oleh
    penyetelan parameter. Trade nol P&L dihitung sebagai bukan-untung, sejalan
    dengan `backtest/engine.py`.
    """
    p = np.asarray(list(pnls), dtype=float)
    p = p[np.isfinite(p)]
    if len(p) == 0:
        return float("nan")
    gross_win = float(p[p > 0].sum())
    gross_loss = float(-p[p <= 0].sum())
    if gross_loss <= 0:
        return float("inf") if gross_win > 0 else float("nan")
    return gross_win / gross_loss


def win_rate_pct(pnls) -> float:
    """Persentase trade dengan P&L positif.

    Sengaja dilaporkan berdampingan dengan profit factor dan tidak pernah
    sendirian: proyek ini sudah menemukan sistem dengan win rate 97% dan PF 0,80
    (BUKU_PUTIH.md v0.16). Win rate tanpa PF menyesatkan secara sistematis.
    """
    p = np.asarray(list(pnls), dtype=float)
    p = p[np.isfinite(p)]
    if len(p) == 0:
        return float("nan")
    return float((p > 0).sum() / len(p) * 100.0)


def expectancy(pnls) -> float:
    """Ekspektasi P&L per trade dalam satuan mata uang akun.

    Angka inilah yang menentukan apakah menambah frekuensi memperbaiki atau
    memperburuk hasil: ekspektasi negatif yang dikalikan lebih banyak trade
    hanya mempercepat kerugian.
    """
    p = np.asarray(list(pnls), dtype=float)
    p = p[np.isfinite(p)]
    return float(p.mean()) if len(p) else float("nan")


# ─────────────────────────────────────────────────────────────────────────────
# Ringkasan
# ─────────────────────────────────────────────────────────────────────────────

def summarize_equity(
    equity: pd.Series, periods_per_year: int = TRADING_DAYS
) -> PerformanceSummary:
    """Ringkasan lengkap dari satu kurva ekuitas."""
    eq = pd.Series(equity).astype(float)
    r = to_returns(eq)
    mdd = max_drawdown_pct(eq)
    total = (
        float((eq.iloc[-1] / eq.iloc[0] - 1.0) * 100.0)
        if len(eq) >= 2 and eq.iloc[0] > 0 else float("nan")
    )
    return PerformanceSummary(
        n_periods=len(eq),
        total_return_pct=total,
        cagr_pct=cagr_pct(eq, periods_per_year),
        sharpe=sharpe_ratio(r, periods_per_year),
        sortino=sortino_ratio(r, periods_per_year),
        calmar=calmar_ratio(eq, periods_per_year),
        max_drawdown_pct=mdd,
        return_over_dd=total / mdd if mdd > 0 and np.isfinite(total) else float("nan"),
        volatility_pct=(
            float(r.std(ddof=1) * np.sqrt(periods_per_year) * 100.0)
            if len(r) > 1 else float("nan")
        ),
        best_period_pct=float(r.max() * 100.0) if len(r) else float("nan"),
        worst_period_pct=float(r.min() * 100.0) if len(r) else float("nan"),
    )


def summarize_trades(pnls) -> dict:
    """Ringkasan metrik berbasis trade (bukan berbasis kurva ekuitas)."""
    p = np.asarray(list(pnls), dtype=float)
    p = p[np.isfinite(p)]
    wins, losses = p[p > 0], p[p <= 0]
    return {
        "n_trades": int(len(p)),
        "total_pnl": float(p.sum()) if len(p) else 0.0,
        "profit_factor": profit_factor(p),
        "win_rate_pct": win_rate_pct(p),
        "expectancy": expectancy(p),
        "avg_win": float(wins.mean()) if len(wins) else float("nan"),
        "avg_loss": float(losses.mean()) if len(losses) else float("nan"),
        "largest_win": float(wins.max()) if len(wins) else float("nan"),
        "largest_loss": float(losses.min()) if len(losses) else float("nan"),
    }
