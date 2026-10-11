"""Diagnostik Komponen C (alternatif) — apakah US Treasury 10-Year Yield
punya hubungan terukur dengan return emas pada data latih?

KONTEKS DAN ATURAN
------------------
DXY sebagai Komponen C gagal total: 0 dari 25 sel signifikan, tandanya
tidak konsisten, dan tidak satu pun sel diadopsi (v0.7). DXY adalah proksi
tidak langsung — dolar kuat → emas tertekan, tapi melalui banyak faktor
perantara. US10Y lebih langsung: teori oportunity cost menyatakan bahwa
emas naik saat real yield turun karena cost of carry emas (tidak ada kupon)
relatif lebih murah. Ini hipotesis tunggal yang bisa diuji.

ATURAN SAMPLING YANG SAMA DENGAN diagnose_intermarket.py:
  - Estimasi HANYA dari data latih (70%). Data uji tidak disentuh.
  - Setiap kombinasi (horizon × variasi US10Y) dihitung sebagai satu trial.
  - Memilih kombinasi terbaik = p-hacking. Ambang Bonferroni ditampilkan.
  - Semua trial dicatat di reports/trial_log.csv.

VARIASI YANG DIUJI:
  Horizon: 1, 5, 10, 20 hari ke depan (return emas harian)
  Sinyal yield: level, 1-hari-perubahan, 5-hari-perubahan
  → 4 horizon × 3 sinyal = 12 sel

Jalankan:
    .venv\\Scripts\\python.exe scripts\\diagnose_us10y.py
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
TRAIN_RATIO = 0.70
MIN_OBS = 30

US10Y_FILE = DATA_DIR / "us10y_daily.csv"
GOLD_FILE = DATA_DIR / "bars_xauusd_ext_m15.csv"

HORIZONS_DAYS = (1, 5, 10, 20)
SIGNAL_KINDS = ("level", "change1d", "change5d")


def load_us10y() -> pd.Series:
    """Muat data yield harian. Index: DatetimeIndex UTC. Values: yield %."""
    df = pd.read_csv(US10Y_FILE, index_col=0, parse_dates=True)
    df.index = pd.to_datetime(df.index, utc=True)
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()
    return df["value"].rename("yield_10y")


def load_gold_daily(train_only: bool, train_ratio: float) -> pd.Series:
    """Muat data emas eksternal M15, resample ke HARIAN (close).

    Harga harian yang dipakai: close bar M15 terakhir tiap hari.
    UTC date bisa berbeda dari date label tergantung session — ambil
    tanggal UTC apa adanya.
    """
    m15 = pd.read_csv(GOLD_FILE, parse_dates=["datetime"], index_col="datetime")
    m15.index = pd.to_datetime(m15.index, utc=True)
    daily = m15["close"].resample("1D").last().dropna()

    if train_only:
        n = int(len(daily) * train_ratio)
        daily = daily.iloc[:n]

    return daily


def compute_signal(yield_series: pd.Series, kind: str) -> pd.Series:
    """Hitung sinyal dari deret yield."""
    if kind == "level":
        return yield_series
    elif kind == "change1d":
        return yield_series.diff(1)
    elif kind == "change5d":
        return yield_series.diff(5)
    else:
        raise ValueError(f"kind tidak dikenal: {kind!r}")


def ols_tstat(x: np.ndarray, y: np.ndarray):
    """OLS sederhana. Kembalikan (beta, t_stat, n, r2)."""
    n = len(x)
    if n < MIN_OBS:
        return None, None, n, None

    x_m = x.mean()
    y_m = y.mean()
    sxx = ((x - x_m) ** 2).sum()
    if sxx <= 0:
        return None, None, n, None

    beta = ((x - x_m) * (y - y_m)).sum() / sxx
    alpha = y_m - beta * x_m
    resid = y - (alpha + beta * x)

    dof = n - 2
    sse = float((resid ** 2).sum())
    if dof <= 0 or sse <= 0:
        return beta, float("nan"), n, None

    se_beta = np.sqrt((sse / dof) / sxx)
    tstat = beta / se_beta

    sst = float(((y - y_m) ** 2).sum())
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")

    return float(beta), float(tstat), n, float(r2)


def merge_yield_gold(
    yield_sig: pd.Series,
    gold_daily: pd.Series,
    horizon_days: int,
) -> pd.DataFrame:
    """Gabungkan sinyal yield (harian) dengan return emas ke depan (harian).

    Return emas: r(t) = gold(t + horizon) / gold(t) - 1 — forward return.
    Yield diselaraskan ke hari yang sama (reindex lalu ffill).
    Sampling tidak bertumpang tindih: satu observasi tiap `horizon_days` baris.
    """
    gold_return = gold_daily.shift(-horizon_days) / gold_daily - 1.0
    common_dates = gold_daily.index.tz_localize(None)

    sig_reindexed = yield_sig.copy()
    sig_reindexed.index = sig_reindexed.index.tz_localize(None)
    sig_aligned = sig_reindexed.reindex(common_dates, method="ffill")
    sig_aligned.index = gold_return.index

    df = pd.DataFrame({"x": sig_aligned, "y": gold_return}).dropna()
    df = df.iloc[::horizon_days]
    return df


def main() -> int:
    print("=" * 78)
    print("DIAGNOSTIK US10Y YIELD → EMAS (DATA LATIH SAJA)")
    print("=" * 78)

    if not US10Y_FILE.exists():
        print(f"GAGAL: {US10Y_FILE} tidak ada — jalankan scripts/fetch_us10y.py dulu")
        return 1

    if not GOLD_FILE.exists():
        print(f"GAGAL: {GOLD_FILE} tidak ada — jalankan scripts/fetch_xauusd_external.py dulu")
        return 1

    print("Memuat data ...")
    yield_daily = load_us10y()
    gold_daily = load_gold_daily(train_only=True, train_ratio=TRAIN_RATIO)

    gold_idx_utc = gold_daily.index.tz_convert("UTC") if gold_daily.index.tz else gold_daily.index.tz_localize("UTC")
    overlap_start = max(yield_daily.index.min(), gold_idx_utc.min())
    overlap_end   = min(yield_daily.index.max(), gold_idx_utc.max())

    print(f"  Yield data : {yield_daily.index[0].date()} s.d. {yield_daily.index[-1].date()}")
    print(f"  Gold train : {gold_daily.index[0].date()} s.d. {gold_daily.index[-1].date()} (70%)")
    print(f"  Tumpang    : {overlap_start.date()} s.d. {overlap_end.date()}")

    n_cells = len(HORIZONS_DAYS) * len(SIGNAL_KINDS)
    bonferroni_t = 2.807  # |t| untuk p=0.005 bilateral — koreksi Bonferroni kasar (N=12)

    print(f"\nMatriks {len(SIGNAL_KINDS)} sinyal × {len(HORIZONS_DAYS)} horizon = {n_cells} sel")
    print(f"Ambang asli : |t| ≥ 2.000 (hipotesis tunggal)")
    print(f"Bonferroni  : |t| ≥ {bonferroni_t:.3f} (koreksi kasar untuk {n_cells} sel)")

    hdr = f"{'Sinyal':<12} {'Hor':>4} {'n':>5} {'beta':>10} {'t-stat':>8} {'R²':>7}  Sig?"
    sep = "-" * 60
    print(f"\n{hdr}\n{sep}")

    results = []
    for kind in SIGNAL_KINDS:
        signal_series = compute_signal(yield_daily, kind).dropna()

        for h in HORIZONS_DAYS:
            df_pair = merge_yield_gold(signal_series, gold_daily, h)

            if len(df_pair) < MIN_OBS:
                print(f"{'yield_'+kind:<12} {h:>4d}d: kurang observasi ({len(df_pair)})")
                results.append({"kind": kind, "horizon": h, "n": len(df_pair),
                                 "beta": None, "tstat": None, "r2": None, "sig": False})
                continue

            x = df_pair["x"].to_numpy(dtype=float)
            y = df_pair["y"].to_numpy(dtype=float)
            beta, tstat, n, r2 = ols_tstat(x, y)

            sig = tstat is not None and abs(tstat) >= 2.0
            sig_bon = tstat is not None and abs(tstat) >= bonferroni_t
            tstat_str = f"{tstat:8.3f}" if tstat is not None else "       ?"
            beta_str  = f"{beta:10.6f}" if beta is not None else "         ?"
            r2_str    = f"{r2:7.4f}"    if r2 is not None else "      ?"
            mark = ("** SIGNIFIKAN (Bonferroni)" if sig_bon
                    else "* signifikan" if sig
                    else "")
            print(f"{'yield_'+kind:<12} {h:>4d}d {n:>5d} {beta_str} {tstat_str} {r2_str}  {mark}")

            results.append({
                "kind": kind, "horizon": h, "n": n,
                "beta": beta, "tstat": tstat, "r2": r2,
                "sig": sig, "sig_bonferroni": sig_bon,
            })

    # ── Ringkasan ──────────────────────────────────────────────────────────────
    n_sig = sum(1 for r in results if r.get("sig"))
    n_sig_bon = sum(1 for r in results if r.get("sig_bonferroni"))

    print(f"\n{sep}")
    print(f"Signifikan |t| ≥ 2.000 : {n_sig}/{n_cells}")
    print(f"Signifikan |t| ≥ {bonferroni_t} : {n_sig_bon}/{n_cells}")

    if n_sig == 0:
        print("\n→ Tidak ada sel yang lolos ambang asli. Komponen C tidak diadopsi.")
    elif n_sig_bon == 0:
        print(f"\n→ {n_sig} sel lolos |t| ≥ 2 tapi TIDAK lolos Bonferroni ({bonferroni_t}).")
        print("  Temuan ini kemungkinan adalah noise dari pencarian multi-sel.")
        print("  Komponen C tidak diadopsi tanpa teori kuat yang membenarkan sel tertentu.")
    else:
        best = max((r for r in results if r.get("sig_bonferroni")), key=lambda r: abs(r["tstat"] or 0))
        print(f"\n→ {n_sig_bon} sel lolos Bonferroni. Terbaik: kind={best['kind']!r}, "
              f"horizon={best['horizon']}d, t={best['tstat']:.3f}")
        print("  PERINGATAN: tetap satu hipotesis pre-spesified yang diadopsi, bukan scan.")

    # ── Catat trial ───────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    log_path = REPORTS_DIR / "trial_log.csv"
    existing = []
    if log_path.exists():
        with log_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            existing = list(reader)

    cumulative_before = int(existing[-1]["cumulative"]) if existing else 0
    new_cumulative = cumulative_before + n_cells

    with log_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                               "n_configs", "cumulative", "notes"])
        writer.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/diagnose_us10y.py",
            "description": f"Scan US10Y yield (level/change1d/change5d) × horizon (1/5/10/20 hari) → return emas, data latih saja",
            "n_configs": n_cells,
            "cumulative": new_cumulative,
            "notes": (f"{n_sig}/{n_cells} sel lolos |t|>=2, {n_sig_bon}/{n_cells} lolos Bonferroni. "
                      f"{'Tidak ada sel diadopsi.' if n_sig_bon == 0 else 'Lihat output terminal untuk sel signifikan.'}")
        })

    print(f"\nTrial dicatat: {n_cells} sel baru, kumulatif {new_cumulative}")
    print(f"  → reports/trial_log.csv")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
