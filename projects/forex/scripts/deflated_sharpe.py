"""Deflated Sharpe Ratio — FASE 5 VALIDASI (BUKU_PUTIH.md §9, RENCANA.md §5.1 #5).

LATAR BELAKANG
--------------
Sharpe yang dilaporkan dari backtest adalah BEST Sharpe setelah mencoba banyak
konfigurasi. Bila ada 53 trial (seperti sekarang — lihat reports/trial_log.csv),
sebagian Sharpe tinggi itu mungkin sekadar keberuntungan.

Deflated Sharpe Ratio (DSR) — Bailey & López de Prado (2014) — mengoreksi bias ini
dengan dua komponen:

1. Probabilistic Sharpe Ratio (PSR):
   PSR(SR*) = Φ[(ŜR - SR*) × √(T-1) / √(1 - γ̂₃ × ŜR + (γ̂₄-1)/4 × ŜR²)]
   T     = jumlah observasi return
   γ̂₃   = skewness return (per bar harian)
   γ̂₄   = kurtosis excess (per bar harian)

2. Benchmark SR* (expected maximum Sharpe dari N trial independen):
   E[maxSR] ≈ (1−γ) × Φ⁻¹(1 − 1/N) + γ × Φ⁻¹(1 − 1/(N×e))
   γ ≈ 0,5772 (konstanta Euler-Mascheroni)

DSR = PSR dengan SR* = E[maxSR] dari jumlah trial yang dicatat.

INTERPRETASI
------------
DSR > 0,95 (PSR > 95%): Sharpe yang diamati signifikan bahkan setelah koreksi
   multiple-testing — kemungkinan bukan artefak trial berganda.
DSR < 0,95: Sharpe tidak terbukti nyata setelah koreksi trial — bisa jadi
   sekadar keberuntungan dari pencarian konfigurasi.

IMPLEMENTASI
------------
Skrip ini:
1. Membaca trial_log.csv untuk menghitung N total trial.
2. Menjalankan ulang backtest OOS (70/30 split, veto_only) untuk mendapatkan
   equity curve dan return series.
3. Menghitung momen return harian (mean, std, skewness, kurtosis).
4. Menghitung E[maxSR] dan DSR.
5. Melaporkan hasilnya dan merekam ke trial_log.csv.

PENTING
-------
Skrip ini HANYA mengukur. Ia TIDAK mengubah bot/config.py.
validation.deflated_sharpe_passed hanya boleh diubah oleh manusia
setelah membaca laporan ini.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\deflated_sharpe.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from backtest.oos_data import (
    COST,
    INITIAL_EQUITY,
    SPEC,
    WARMUP_BARS,
    prepare_oos_inputs,
)
from backtest.engine import run_backtest, lapor_killswitch
from backtest.runner import make_decision_fn
from dataclasses import replace as dc_replace

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")

# Konstanta Euler-Mascheroni
EULER_GAMMA = 0.5772156649
# Hari perdagangan per tahun — dipakai konsisten untuk anualisasi DAN untuk
# mengubah bracket ke satuan harian. Sebelumnya 252 ditulis langsung di satu
# tempat dan tidak dipakai di tempat lain; itu akar bug pencampuran satuan.
TRADING_DAYS_PER_YEAR = 252

MODE = "veto_only"
CFG_UKUR = replace(CONFIG, risk=replace(
    CONFIG.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))

# Ambang filter kekuatan sinyal (H-5/H-6). None = tanpa filter, yaitu Fase 5 asli
# v0.15 yang GAGAL (PSR 0,00%). Diisi 0,713 untuk mengevaluasi strategi terfilter.
FILTER_STRENGTH: float | None = None


def expected_max_sharpe_bracket(n_trials: int) -> float:
    """Kurung siku persamaan 2 Bailey & López de Prado (2014).

    (1−γ)·Φ⁻¹(1 − 1/N) + γ·Φ⁻¹(1 − 1/(N·e))

    PENTING — INI BUKAN E[maxSR] YANG LENGKAP. Nilai ini adalah ekspektasi
    maksimum dari N tarikan normal baku, jadi satuannya "simpangan baku penduga
    Sharpe", bukan satuan Sharpe. E[maxSR] yang sebenarnya adalah

        E[maxSR] = σ(SR) × bracket

    dengan σ(SR) simpangan baku Sharpe lintas trial. Versi lama fungsi ini
    mengembalikan bracket saja lalu membandingkannya langsung dengan Sharpe
    TERANUALISASI — yaitu diam-diam mengasumsikan σ(SR) = 1,0 dalam satuan
    tahunan, asumsi kuat yang tidak pernah dinyatakan.
    """
    from scipy.special import ndtri  # inverse normal CDF
    if n_trials <= 0:
        return 0.0
    t1 = (1.0 - EULER_GAMMA) * ndtri(1.0 - 1.0 / n_trials)
    t2 = EULER_GAMMA * ndtri(1.0 - 1.0 / (n_trials * np.e))
    return float(t1 + t2)


def probabilistic_sharpe_ratio(
    sr_hat: float,
    sr_star: float,
    n_obs: int,
    skewness: float,
    excess_kurtosis: float,
) -> float:
    """PSR(SR*) — probabilitas bahwa SR yang diamati lebih besar dari SR*.

    Mengembalikan nilai antara 0 dan 1.
    sr_hat, sr_star: dalam satuan yang sama (annualized).
    n_obs: jumlah observasi yang dipakai menghitung sr_hat.
    """
    from scipy.special import ndtr  # normal CDF
    if n_obs <= 2:
        return float("nan")

    # Pembagi di bawah akar kuadrat
    denom_inner = (
        1.0
        - skewness * sr_hat
        + (excess_kurtosis - 1.0) / 4.0 * sr_hat**2
    )
    if denom_inner <= 0:
        denom_inner = 1e-12  # cegah pembagian nol / bilangan kompleks

    z = (sr_hat - sr_star) * np.sqrt(n_obs - 1) / np.sqrt(denom_inner)
    return float(ndtr(z))


def main() -> int:
    global FILTER_STRENGTH
    import argparse
    ap = argparse.ArgumentParser(description="Deflated Sharpe Fase 5")
    ap.add_argument("--filter-strength", type=float, default=None,
                    help="ambang TechnicalView.strength; kosong = tanpa filter (v0.15)")
    args = ap.parse_args()
    FILTER_STRENGTH = args.filter_strength

    print("=" * 74)
    print("DEFLATED SHARPE RATIO — FASE 5 VALIDASI")
    print("Bailey & López de Prado (2014)")
    if FILTER_STRENGTH is None:
        print("Filter kekuatan sinyal: TIDAK AKTIF (replikasi v0.15)")
    else:
        print(f"Filter kekuatan sinyal: strength >= {FILTER_STRENGTH}")
    print("=" * 74)

    # ── 1. Baca jumlah trial dari trial_log.csv ────────────────────────────────
    log_path = REPORTS_DIR / "trial_log.csv"
    if not log_path.exists():
        print(f"GAGAL: {log_path} tidak ada.")
        return 1

    with log_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        print("GAGAL: trial_log.csv kosong.")
        return 1

    n_trials = int(rows[-1]["cumulative"])
    print(f"\nJumlah trial kumulatif dari trial_log.csv: {n_trials}")

    # ── 2. Jalankan backtest OOS (split 70/30) ─────────────────────────────────
    print("\nMenyiapkan data OOS (split 70/30) ...")
    data = prepare_oos_inputs(DATA_DIR, CONFIG)

    cfg_w = replace(CFG_UKUR, decision=replace(CFG_UKUR.decision, mode=MODE))
    decision_fn = make_decision_fn(
        calendar=data.calendar,
        betas=data.betas,
        cfg=cfg_w,
        cot=data.cot if not data.cot.empty else None,
        cot_coefficient=data.cot_coefficient,
        intermarket_bias=data.intermarket_bias,
    )

    if FILTER_STRENGTH is not None:
        # Bungkus dengan gerbang kekuatan sinyal. TechnicalView dihitung ulang di
        # sini agar `make_decision_fn` tidak berubah sama sekali, sehingga jalan
        # tanpa-filter tetap identik dengan Fase 5 v0.15 yang jadi pembandingnya.
        from bot.core.contracts import FLAT, Decision
        from bot.quant.view import build_technical_view

        _inner = decision_fn

        def decision_fn(as_of, m15_hist, h4_hist):      # noqa: F811 - sengaja menimpa
            tech = build_technical_view(m15_hist, h4_hist, cfg_w.technical)
            keputusan = _inner(as_of, m15_hist, h4_hist)
            if tech.strength < FILTER_STRENGTH:
                return Decision(direction=FLAT, mode=keputusan.mode,
                                as_of=keputusan.as_of,
                                rationale={**keputusan.rationale,
                                           "filter_strength": f"{tech.strength:.4f}"})
            return keputusan

    from bot.risk import RiskState
    day0 = data.m15_test.index[WARMUP_BARS].strftime("%Y-%m-%d")
    risk_state = RiskState(
        day=day0, equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY
    )

    result = run_backtest(
        m15=data.m15_test, h4=data.h4, decision_fn=decision_fn,
        risk_state=risk_state, symbol_spec=SPEC, cost_model=COST,
        warmup_bars=WARMUP_BARS, initial_equity=INITIAL_EQUITY,
        from_risk_cfg=CFG_UKUR.risk,
    )

    s = result.summary()
    print(f"\nBacktest OOS selesai:")
    print(f"  Trade     : {s['n_trades']}")
    print(f"  Return    : {s['total_pnl']/INITIAL_EQUITY*100:+.1f}%")
    print(f"  Sharpe    : {s['sharpe']:.3f}")
    print(f"  Max DD    : {s['max_drawdown_pct']:.2f}%")

    if s["n_trades"] < 2:
        print("\nGAGAL: terlalu sedikit trade untuk menghitung momen return.")
        return 1

    # ── 3. Hitung momen return HARIAN ──────────────────────────────────────────
    equity = result.equity_curve
    daily_ret = equity.resample("1D").last().dropna().pct_change().dropna()
    T = len(daily_ret)

    if T < 10:
        print(f"\nGAGAL: hanya {T} hari return — kurang dari minimum (10).")
        return 1

    sr_ann = float(daily_ret.mean() / daily_ret.std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))
    skew = float(scipy_stats.skew(daily_ret.values))
    kurt_excess = float(scipy_stats.kurtosis(daily_ret.values, fisher=True))

    print(f"\nMomen return harian (T={T} hari):")
    print(f"  Sharpe annualized (ŜR) : {sr_ann:.4f}")
    print(f"  Skewness (γ̂₃)          : {skew:.4f}")
    print(f"  Excess kurtosis (γ̂₄)   : {kurt_excess:.4f}")

    # ── 4. Hitung E[maxSR] dan PSR/DSR ────────────────────────────────────────
    #
    # BUG SATUAN YANG DIPERBAIKI 2026-09-07. Versi lama memasukkan Sharpe
    # TERANUALISASI (×√252) ke rumus PSR sambil memakai T = jumlah observasi
    # HARIAN. Rumus Bailey & López de Prado didefinisikan dengan SR per-observasi
    # dan T observasi dalam satuan yang sama; mencampur keduanya menggelembungkan
    # |z| secara buatan dan menekan PSR mendekati nol.
    #
    # Akibatnya angka headline salah: PSR dilaporkan 0,00% (tanpa filter) dan
    # 14,89% (terfilter), sehingga terbaca sebagai "dari mustahil menjadi sekadar
    # tidak cukup". Dihitung dengan satuan konsisten, keduanya ~42% dan ~45% —
    # perbaikan kecil, bukan perubahan kualitatif. Verdict tidak berubah: keduanya
    # jauh di bawah ambang 95%.
    bracket = expected_max_sharpe_bracket(n_trials)

    # Dua konvensi dilaporkan berdampingan, karena literatur tidak seragam soal
    # satuan bracket. Verdict tidak boleh bergantung pada pilihan ini — bila ia
    # bergantung, itu sendiri temuan yang harus disebut.
    sr_harian = sr_ann / np.sqrt(TRADING_DAYS_PER_YEAR)
    skew_h, kurt_h = skew, kurt_excess          # momen sudah dari return harian

    # (a) satuan HARIAN — konsisten dengan T observasi harian
    e_max_harian = bracket / np.sqrt(TRADING_DAYS_PER_YEAR)
    psr_harian = probabilistic_sharpe_ratio(sr_harian, e_max_harian, T, skew_h, kurt_h)

    # (b) satuan TAHUNAN — cara lama, dipertahankan untuk pembanding historis
    psr_tahunan = probabilistic_sharpe_ratio(sr_ann, bracket, T, skew, kurt_excess)

    psr = psr_harian                            # yang dipakai untuk verdict
    e_max_sr = e_max_harian
    dsr_pct = psr * 100.0

    print(f"\nDeflated Sharpe Ratio:")
    print(f"  N trial                      : {n_trials}")
    print(f"  Bracket persamaan 2          : {bracket:.4f}")
    print(f"  --- satuan HARIAN (dipakai untuk verdict) ---")
    print(f"  Sharpe harian (ŜR)           : {sr_harian:.4f}")
    print(f"  E[maxSR] harian              : {e_max_harian:.4f}")
    print(f"  PSR                          : {psr_harian*100:.2f}%")
    print(f"  --- satuan TAHUNAN (cara lama, pembanding) ---")
    print(f"  Sharpe tahunan               : {sr_ann:.4f}")
    print(f"  bracket sebagai E[maxSR]     : {bracket:.4f}")
    print(f"  PSR                          : {psr_tahunan*100:.2f}%")
    if (psr_harian >= 0.95) != (psr_tahunan >= 0.95):
        print("  ⚠  VERDICT BERGANTUNG PADA KONVENSI SATUAN — ini sendiri temuan.")
    else:
        print("  Kedua konvensi memberi verdict yang sama.")
    print(f"\n  CATATAN: E[maxSR] lengkap = σ(SR) × bracket, dengan σ(SR) simpangan")
    print(f"  baku Sharpe lintas trial. σ(SR) tidak diestimasi di sini karena")
    print(f"  trial_log.csv tidak mencatat Sharpe tiap trial secara konsisten.")
    print(f"  Keduanya di atas mengasumsikan σ(SR) = 1 dalam satuannya masing-masing.")

    # ── 5. Verdict ─────────────────────────────────────────────────────────────
    ambang_psr = 95.0  # ambang baku: PSR > 95%
    lulus = psr >= (ambang_psr / 100.0)

    print(f"\n  Ambang lulus : PSR ≥ {ambang_psr:.0f}%")
    print(f"  Hasil        : PSR = {dsr_pct:.2f}%")
    print(f"\n  VERDICT FASE 5: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")

    if sr_ann < e_max_sr:
        print(f"\n  PERHATIAN: Sharpe diamati ({sr_ann:.4f}) di BAWAH E[maxSR] ({e_max_sr:.4f})")
        print(f"  Ini berarti Sharpe yang dilaporkan lebih buruk dari yang diharapkan")
        print(f"  secara kebetulan dari {n_trials} trial. Kualifikasi sebagai edge: TIDAK ADA.")
    elif not lulus:
        print(f"\n  Sharpe di atas E[maxSR] tapi PSR < {ambang_psr}%.")
        print(f"  Kemungkinan besar artefak multiple-testing, bukan edge nyata.")
    else:
        print(f"\n  Sharpe melewati koreksi Bonferroni implisit dari {n_trials} trial.")
        print(f"  Langkah selanjutnya: Fase 6 (demo forward test).")

    # ── 6. Bandingkan dengan walk-forward jika tersedia ────────────────────────
    wf_path = REPORTS_DIR / "walkforward_results.csv"
    if wf_path.exists():
        wf = pd.read_csv(wf_path)
        combined_row = wf[wf["window"] == "COMBINED"]
        if not combined_row.empty:
            wf_sharpe = combined_row["sharpe"].values[0]
            wf_p = combined_row["permutation_p"].values[0]
            print(f"\n  Konteks walk-forward (Fase 4):")
            print(f"    Sharpe gabungan : {wf_sharpe}")
            print(f"    p gabungan      : {wf_p}")

    # ── 7. Simpan hasil ────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out_path = (REPORTS_DIR / "deflated_sharpe_filtered.csv"
                if FILTER_STRENGTH is not None else REPORTS_DIR / "deflated_sharpe.csv")
    pd.DataFrame([{
        "n_trials": n_trials,
        "n_obs_daily": T,
        "sr_observed": round(sr_ann, 4),
        "e_max_sr": round(e_max_sr, 4),
        "skewness": round(skew, 4),
        "excess_kurtosis": round(kurt_excess, 4),
        "psr_pct": round(dsr_pct, 2),
        "threshold_pct": ambang_psr,
        "verdict": "LULUS" if lulus else "GAGAL",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }]).to_csv(out_path, index=False)
    print(f"\nHasil disimpan ke {out_path}")

    # ── 8. Catat trial ─────────────────────────────────────────────────────────
    with log_path.open("r", encoding="utf-8") as f:
        existing = list(csv.DictReader(f))
    cumulative_before = int(existing[-1]["cumulative"]) if existing else 0
    # Deflated Sharpe bukan trial baru (tidak ada konfigurasi baru yang dicoba)
    # tapi backtest yang dijalankan ulang untuk mendapatkan distribusi return
    # adalah satu evaluasi tambahan — catat 0 konfigurasi baru.
    new_cumulative = cumulative_before  # tidak menambah trial count

    with log_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                               "n_configs", "cumulative", "notes"])
        writer.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/deflated_sharpe.py",
            "description": (f"Deflated Sharpe Ratio — PSR dengan E[maxSR] dari {n_trials} trial"
                            + (f", strategi TERFILTER strength>={FILTER_STRENGTH}"
                               if FILTER_STRENGTH is not None else "")),
            "n_configs": 0,
            "cumulative": new_cumulative,
            "notes": (
                f"Fase 5: {('LULUS' if lulus else 'GAGAL')}. "
                f"ŜR={sr_ann:.4f}, E[maxSR]={e_max_sr:.4f}, PSR={dsr_pct:.2f}%. "
                f"N_trial={n_trials}, T={T} hari."
            ),
        })

    print(f"Trial dicatat: 0 konfigurasi baru (evaluasi formula bukan pencarian parameter)")
    print("=" * 74)
    return 0 if lulus else 1


if __name__ == "__main__":
    raise SystemExit(main())
