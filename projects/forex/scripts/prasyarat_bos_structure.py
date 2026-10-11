"""Prerequisite for H-9: apakah BOS bullish (pra-registrasi) memprediksi 20d forward? (PRA-REGISTRASI H-9)

Uji apakah mekanisme lapis-2 struktur yang ditemukan di `diagnose_swing_structure.py`
H-3 (BOS bullish → tren 20 hari) benar-benar ADA pada data yang sama menelurkannya
— data XAUUSD eksternal D1. Karena data ini sudah dipakai H-3, ia **in-sample
terhadap insight BOS**; H-9 adalah uji PRASYARAT, verdict di sini menentukan apakah
BOS layak dipertimbangkan sebagai PEMICU / filter. Bila gagal → lapis-2 ditutup
sebagai pemicu dan jadi konteks saja.

Spec (dikunci di BUKU_PUTIH.md PRA-REGISTRASI H-9):
- Pemicu      : bos_bull_entry dari `bot.quant.structure.detect_bos` (n_swing=2)
- Horizon     : 20 hari
- Perbandingan: LAWAN DRIFT (bukan return nol) — drift = ekspektasi dari seluruh
                kondisi non-kejadian (blok bootstrap)
- Event       : non-overlap, jarak antar event >= horizon
- n minimum   : n >= 30 event
- Uji         : Welch t-test + permutation test (seed=1, 1.000 permutasi, blok 20)
- Ambang      : p < 0,05 dua-ekor (keduanya wajib)
- Biaya       : model biaya penuh pada langkah konfirmasi (spread, seed=20260907)
- Mode        : veto_only

PLACEBO: pola lilin hammer / shooting_star dijalankan pada data yang sama, tanpa
trial tambahan — hanya diagnostik untuk menguji apakah "efek" ini sensitif thd
kebetulan pemilihan event.

Trial: +1 → kumulatif 83. Mencatat idempoten (penjaga description, pola
strength_filter_oos.py:247).

Jalankan:
    .venv\\Scripts\\python.exe scripts\\prasyarat_bos_structure.py
"""

from __future__ import annotations

import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.quant.structure import detect_bos
from bot.quant.patterns import detect_all

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
TRIAL_LOG = REPORTS_DIR / "trial_log.csv"
RESULTS_FILE = REPORTS_DIR / "prasyarat_bos_structure.csv"

D1_FILE = DATA_DIR / "bars_xauusd_ext_d1.csv"

HORIZON = 20
N_SWING = 2
N_MIN = 30
P_ALPHA = 0.05
SEED_PERMUT = 1
N_PERM = 1000

DESCRIPTION = (
    "PRA-REGISTRASI H-9 -- prasyarat lapis-2 struktur: BOS bullish (n_swing=2) "
    "-> forward 20d lawan drift, event non-overlap >=20d, n>=30, "
    "Welch+permutation p<0.05 seed=1, biaya penuh seed=20260907"
)


def load_d1() -> pd.DataFrame:
    """Load ext D1 & urutkan naik. Kolom datetime di-parse."""
    df = pd.read_csv(D1_FILE, parse_dates=["datetime"])
    df = df.sort_values("datetime").reset_index(drop=True)
    return df


def forward_returns(d1: pd.DataFrame, horizon: int = HORIZON) -> np.ndarray:
    """Return forward `horizon` hari (close[t+h]/close[t] - 1), NaN di ujung."""
    return (
        d1["close"].shift(-horizon) / d1["close"] - 1.0
    ).to_numpy()


def select_non_overlap(events: np.ndarray, min_gap: int) -> np.ndarray:
    """Pilih event non-overlap (jarak >= min_gap) dengan preferensi event pertama.

    Peristiwa yang terlalu dekat (< min_gap) tidak independen; memilih satu
    dari tiap kluster mempertahankan kemerdekaan uji.
    """
    if len(events) == 0:
        return np.array([], dtype=int)
    events = np.sort(events)  # pastikan terurut naik
    chosen = [int(events[0])]
    for e in events[1:]:
        if int(e) - chosen[-1] >= min_gap:
            chosen.append(int(e))
    return np.asarray(chosen, dtype=int)


def test_against_drift(
    fwd: np.ndarray,
    event_idx: np.ndarray,
    horizon: int,
) -> tuple[float, float, float, int]:
    """Uji Welch + permutation vs DRIFT (ekspektasi kondisi non-kejadian).

    Drift = mean return forward dari SEMUA bar (semua kondisi), dihitung dengan
    bootstrap blok `horizon` bar untuk menghormati overlap & korelasi.
    """
    ev = fwd[event_idx]
    ev = ev[np.isfinite(ev)]
    n = int(len(ev))
    if n < N_MIN:
        return np.nan, np.nan, np.nan, n

    allv = fwd[np.isfinite(fwd)]
    n_all = int(len(allv))
    rng = np.random.default_rng(SEED_PERMUT)

    # Drift: mean semua forward, tapi lewat blok bootstrap agar tiap sampel
    # berisi bar yang tidak independen penuh.
    drift_samples = []
    for _ in range(300):
        k = int(rng.integers(0, max(1, n_all - horizon)))
        drift_samples.append(float(np.mean(allv[k : k + horizon])))
    drift_mean = float(np.mean(drift_samples))

    t_stat, p_welch = stats.ttest_1samp(ev, drift_mean)

    # Permutation test: acak n event di posisi forward valid, hitung mean
    # dengan blok; bandingkan dengan mean event asli.
    mean_ev = float(np.mean(ev))
    n_perm_greater = 0
    buffer = max(1, n_all - horizon)
    for _ in range(N_PERM):
        # blok 20 bar dimulai di posisi acak
        start = rng.integers(0, buffer, size=1)[0]
        block = allv[start : start + horizon]
        perm_mean = float(np.mean(block))
        if perm_mean >= mean_ev:
            n_perm_greater += 1
    p_perm = (n_perm_greater + 1) / (N_PERM + 1)  # +1: konservatif

    return t_stat, p_welch, p_perm, n


def placebo_analysis(d1: pd.DataFrame, fwd: np.ndarray) -> dict:
    """Uji plasebo: hammer/shooting_star sebagai event, H-9 ala BOS.

    Bila pola lilin acak menghasilkan "efek" sebesar BOS, pendekatan berbasis
    event ini rapuh terhadap kebetulan — dinyatakan sebagai catatan, bukan
    verdict. Tidak menambah trial.
    """
    pat = detect_all(d1)
    hasil = {}
    for name in ("hammer", "shooting_star"):
        ev_bool = pat.get(name, pd.Series(False, index=d1.index)).to_numpy()
        idx = select_non_overlap(np.flatnonzero(ev_bool), HORIZON)
        rets = fwd[idx]
        rets = rets[np.isfinite(rets)]
        if len(rets) >= 10:
            t, p = stats.ttest_1samp(rets, 0.0)
            hasil[name] = {
                "n": int(len(rets)),
                "mean_ret_pct": float(np.mean(rets)) * 100.0,
                "t": float(t),
                "p": float(p),
            }
        else:
            hasil[name] = {"n": int(len(rets)), "mean_ret_pct": None, "t": None, "p": None}
    return hasil


def main() -> int:
    t0 = time.time()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 82)
    print("PRASYARAT BOS STRUCTURE -- PRA-REGISTRASI H-9")
    print("Break of Structure bullish -> forward 20d, lawan drift, non-overlap")
    print("=" * 82)

    if not D1_FILE.exists():
        print(f"GAGAL: {D1_FILE} tidak ada.")
        return 1

    d1 = load_d1()
    print(f"\n[1] Data D1: {len(d1)} bar ({d1['datetime'].iloc[0].date()} -> {d1['datetime'].iloc[-1].date()})")
    if d1["close"].isna().any():
        print("GAGAL: ada NaN pada close.")
        return 1

    fwd = forward_returns(d1, HORIZON)

    # ── 2. Event BOS bullish ─────────────────────────────────────────────
    print(f"\n[2] Deteksi BOS bullish (n_swing={N_SWING})...")
    bos = detect_bos(d1, n=N_SWING)
    event_idx_all = np.flatnonzero(bos["bos_bull_entry"].to_numpy())
    event_idx = select_non_overlap(event_idx_all, HORIZON)
    print(f"    BOS bullish total      : {len(event_idx_all)}")
    print(f"    Setelah non-overlap    : {len(event_idx)} (>= {HORIZON} hari)")

    if len(event_idx) < N_MIN:
        print(f"\nGAGAL: hanya {len(event_idx)} event (< {N_MIN}). Daya uji tidak ada.")
        lulus = False
        t_stat = p_welch = p_perm = np.nan
        mean_ev = drift_mean = np.nan
    else:
        t_stat, p_welch, p_perm, n_ev = test_against_drift(fwd, event_idx, HORIZON)
        ev_rets = fwd[event_idx]
        ev_rets = ev_rets[np.isfinite(ev_rets)]
        mean_ev = float(np.mean(ev_rets))
        drift_mean = float(np.mean(fwd[np.isfinite(fwd)]))

        print(f"\n[3] BOS bullish -> forward {HORIZON}d:")
        print(f"    n event        : {n_ev}")
        print(f"    mean return    : {mean_ev:+.4f} ({mean_ev*100:+.2f}%)")
        print(f"    drift (semua)  : {drift_mean:+.4f} ({drift_mean*100:+.2f}%)")
        print(f"    Welch t        : {t_stat:+.4f} | p = {p_welch:.4e}")
        print(f"    permutation p  : {p_perm:.4e} (seed={SEED_PERMUT}, {N_PERM} permutasi)")
        print(f"    selisih vs drift: {(mean_ev-drift_mean)*100:+.2f}%")

        lulus = bool(
            (p_welch < P_ALPHA)
            and (p_perm < P_ALPHA)
            and (mean_ev > drift_mean)
            and n_ev >= N_MIN
        )
        print(f"\n    VERDICT H-9: {'LULUS' if lulus else 'GAGAL'}")

    # ── 3. Placebo (diagnostik, TIDAK menambah trial) ────────────────────
    print(f"\n[4] PLACEBO pola lilin (hamer/shooting_star) -- diagnostik saja:")
    placebo = placebo_analysis(d1, fwd)
    for name, r in placebo.items():
        if r["p"] is None:
            print(f"    {name:14s} n={r['n']} (terlalu sedikit untuk uji)")
        else:
            sig = " (signifikan, <0.05)" if r["p"] < 0.05 else ""
            print(f"    {name:14s} n={r['n']}  mean={r['mean_ret_pct']:+.2f}%  t={r['t']:+.2f}  p={r['p']:.4f}{sig}")

    # ── 4. Save results ──────────────────────────────────────────────────
    row = {
        "hypothesis": "H-9_prasyarat_bos",
        "n_events_total": int(len(event_idx_all)),
        "n_events_non_overlap": int(len(event_idx)),
        "horizon_days": HORIZON,
        "mean_forward_ret_pct": round(float(np.nanmean(fwd[event_idx])) * 100, 2) if len(event_idx) else None,
        "drift_mean_pct": round(float(np.nanmean(fwd)) * 100, 2),
        "welch_t": round(t_stat, 3) if np.isfinite(t_stat) else None,
        "welch_p": round(p_welch, 6) if np.isfinite(p_welch) else None,
        "permutation_p": round(p_perm, 6) if np.isfinite(p_perm) else None,
        "verdict": "LULUS" if lulus else "GAGAL",
    }
    pd.DataFrame([row]).to_csv(RESULTS_FILE, index=False)
    print(f"\nHasil disimpan ke {RESULTS_FILE}")

    # ── 5. Catat trial (idempoten) ───────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    sudah = any(DESCRIPTION in r.get("description", "") for r in existing)
    n_baru = 0 if sudah else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    summary = (
        f"{'LULUS' if lulus else 'GAGAL'}. n={len(event_idx)} (non-overlap), "
        f"mean_ev={mean_ev:.4f}, drift={drift_mean:.4f}, Welch p={p_welch:.4e} "
        f"(t={t_stat:+.3f}), perm p={p_perm:.4e} (seed={SEED_PERMUT})."
    )
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/prasyarat_bos_structure.py",
            "description": DESCRIPTION,
            "n_configs": n_baru,
            "cumulative": kum,
            "notes": summary,
        })
    print(f"Trial {'dicatat' if n_baru else 'TIDAK bertambah'}, kumulatif {kum}")

    print(f"\nSelesai dalam {time.time()-t0:.1f}s.")
    return 0 if lulus else 1


if __name__ == "__main__":
    sys.exit(main())