"""Walk-forward resmi — FASE 4 VALIDASI (BUKU_PUTIH.md §8.3.1 & RENCANA.md §5.1 #5).

PRINSIP
-------
Satu split 70/30 sudah ada di full_backtest.py dan memberikan satu titik Sharpe 2,11.
Walk-forward ini memvalidasi bahwa edge yang sama muncul di jendela waktu BERBEDA:
model dilatih sampai titik t₁, diuji pada [t₁, t₂], lalu dilatih ulang sampai t₂
dan diuji pada [t₂, t₃].

Setiap bar uji betul-betul out-of-sample: pada saat diuji, bar itu belum pernah
dilihat oleh proses estimasi beta apa pun.

STRATEGI 3-JENDELA EXPANDING
-----------------------------
M15 broker: 50.000 bar ≈ 2,11 tahun (2024-07-24 s.d. 2026-09-04).

  W1: latih [0:25000] (50%), uji [25000:33000] (16%) ≈ 0,34 tahun
  W2: latih [0:33000] (66%), uji [33000:41000] (16%) ≈ 0,34 tahun
  W3: latih [0:41000] (82%), uji [41000:50000] (18%) ≈ 0,38 tahun

Gabungan OOS = [25000:50000] = 25.000 bar ≈ 1,06 tahun
Ini lebih luas dari jendela 0,62 tahun yang dilaporkan full_backtest.py.

CATATAN TRIAL
-------------
Walk-forward bukan pencarian parameter. Konfigurasi yang diuji adalah veto_only
(mode paling sederhana dan tidak pernah berubah) dengan parameter default.
Setiap jendela independen dihitung sebagai 1 trial karena memakai potongan
data yang berbeda, tetapi N_configs dicatat 0 karena tidak ada parameter baru
yang dijelajahi.

PENTING
-------
Skrip ini HANYA mengukur dan melaporkan. Ia TIDAK mengubah bot/config.py.
validation.walkforward_passed hanya boleh diubah oleh manusia setelah membaca
laporan ini dan menyimpulkan bahwa hasilnya memenuhi kriteria Fase 4.

Kriteria LULUS (RENCANA.md §1.4): permutation p < 0,05 di mayoritas jendela
DAN Sharpe gabungan > 0 di semua jendela.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\walkforward.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import estimate_betas, betas_to_frame
from bot.news.intermarket import (
    estimate_intermarket_coefficient,
    intermarket_bias_series,
    load_intermarket_bars,
    regime_score,
)
from bot.news.sentiment_feed import add_cot_index, load_cot
from bot.risk import RiskState, SymbolSpec
from backtest.engine import CostModel, lapor_killswitch, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC, WARMUP_BARS
from backtest.runner import make_decision_fn

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")

# Batas train ≥ 50% karena estimasi beta membutuhkan cukup event kalender.
# Setiap jendela dipisahkan ~8.000 bar (≈4 bulan M15).
TRAIN_ENDS = [25_000, 33_000, 41_000]  # batas akhir training per jendela
MODE = "veto_only"  # mode paling sederhana — satu parameter bebas paling sedikit

# Ambang filter kekuatan sinyal (H-5/H-6). None = tanpa filter, yaitu walk-forward
# asli v0.15 yang GAGAL (1/3 jendela signifikan). Nilai 0,713 menjalankan H-8.
# Jendela, mode, warmup, dan kriteria kelulusan SAMA PERSIS di kedua jalan --
# hanya filter yang berbeda, sehingga selisihnya bisa diatribusikan kepadanya.
FILTER_STRENGTH: float | None = None

CFG_UKUR = replace(CONFIG, risk=replace(
    CONFIG.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))


def _chain_equity(curves: list[pd.Series]) -> pd.Series:
    """Sambung kurva ekuitas antar-jendela dengan MERANTAI RETURN, bukan menempel level.

    BUG YANG DIPERBAIKI DI SINI (ditemukan 2026-09-07, memengaruhi juga angka v0.15).
    Tiap jendela walk-forward dimulai dari ekuitas awal yang sama ($10.000). Versi
    sebelumnya menyambung kurvanya lewat `pd.concat` lalu menghitung Sharpe dari
    hasilnya — sehingga peralihan W1→W2 terbaca sebagai terjun dari ~$11.080 ke
    $10.000, yaitu kerugian −9,7% yang TIDAK PERNAH TERJADI. Dua batas jendela
    menyuntikkan dua guncangan palsu ke deret return, menekan Sharpe gabungan.

    Gejalanya terlihat jelas pada jalan H-8: ketiga jendela masing-masing ber-Sharpe
    1,86-2,05, tetapi "gabungan"-nya hanya 0,618. Angka serendah itu mustahil bila
    ketiga komponennya setinggi itu.

    Perbaikannya: ubah tiap jendela menjadi RETURN lebih dulu, gabungkan returnnya,
    baru dimajemukkan. Batas jendela tidak lagi menghasilkan return apa pun.

    Catatan kejujuran: angka Sharpe gabungan v0.15 (1,026) mengandung cacat yang sama
    dan karenanya juga terlalu rendah. Perbandingan lama antara keduanya tidak sah.
    """
    rets = [c.pct_change().dropna() for c in curves if len(c) > 1]
    if not rets:
        return pd.Series(dtype=float)
    gabungan = pd.concat(rets).sort_index()
    return (1.0 + gabungan).cumprod()


def _compute_sharpe_from_equity(equity: pd.Series) -> float:
    daily = equity.resample("1D").last().dropna().pct_change().dropna()
    if len(daily) < 2 or daily.std(ddof=1) <= 0:
        return float("nan")
    return float(daily.mean() / daily.std(ddof=1) * np.sqrt(252))


def run_window(
    m15_full: pd.DataFrame,
    h4: pd.DataFrame,
    calendar: pd.DataFrame,
    cot: pd.DataFrame,
    train_end: int,
    test_end: int,
    window_label: str,
) -> dict:
    """Jalankan satu jendela walk-forward. Semua estimasi dilakukan dari data [0:train_end]."""
    m15_train = m15_full.iloc[:train_end]
    m15_test = m15_full.iloc[train_end - WARMUP_BARS:test_end]
    m15_oos = m15_full.iloc[train_end:test_end]

    if len(m15_oos) == 0:
        return {"window": window_label, "error": "tidak ada bar OOS"}

    split_ts = m15_train.index[-1]
    split_utc = (split_ts.tz_localize("UTC") if split_ts.tzinfo is None
                 else split_ts.tz_convert("UTC"))

    prices_train = m15_train["close"].copy()
    prices_train.index = pd.to_datetime(prices_train.index, utc=True)

    fcfg = CFG_UKUR.fundamental
    cal_train = calendar[calendar["released_at"] <= split_utc]
    betas = estimate_betas(cal_train, prices_train, fcfg)

    cot_coefficient = None
    if not cot.empty and "cot_centered" in cot.columns:
        from backtest.oos_data import estimate_cot_coefficient
        cot_coefficient, _ = estimate_cot_coefficient(cot, m15_train, min_abs_tstat=1.5)

    intermarket_bias = None
    dxy_path = DATA_DIR / "bars_dxy_m15.csv"
    if dxy_path.exists():
        dxy = load_intermarket_bars(dxy_path)
        regime = regime_score(dxy["close"], fcfg)
        coef = estimate_intermarket_coefficient(regime, m15_train["close"], fcfg)
        series = intermarket_bias_series(regime, coef)
        intermarket_bias = series if (series is not None and series.notna().any()) else None

    cfg_w = replace(CFG_UKUR, decision=replace(CFG_UKUR.decision, mode=MODE))
    decision_fn = make_decision_fn(
        calendar=calendar, betas=betas, cfg=cfg_w, cot=cot,
        cot_coefficient=cot_coefficient, intermarket_bias=intermarket_bias,
    )

    if FILTER_STRENGTH is not None:
        # Bungkus decision_fn dengan gerbang kekuatan sinyal. TechnicalView dihitung
        # ulang di sini; itu memang pekerjaan ganda, tetapi menjaga `make_decision_fn`
        # tidak berubah sama sekali sehingga jalan tanpa-filter tetap identik dengan
        # walk-forward v0.15 yang menjadi pembandingnya.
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
                                           "filter_strength": f"{tech.strength:.4f} < "
                                                              f"{FILTER_STRENGTH}"})
            return keputusan

    day0 = m15_test.index[WARMUP_BARS].strftime("%Y-%m-%d")
    risk_state = RiskState(day=day0, equity_at_day_start=INITIAL_EQUITY,
                           peak_equity=INITIAL_EQUITY)

    result = run_backtest(
        m15=m15_test, h4=h4, decision_fn=decision_fn, risk_state=risk_state,
        symbol_spec=SPEC, cost_model=COST, warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY, from_risk_cfg=CFG_UKUR.risk,
    )

    s = result.summary()
    pnls = np.array([t.net_pnl for t in result.closed_trades], dtype=float)
    p_val = 1.0
    if len(pnls) > 1:
        perm = permutation_test_total_pnl(pnls, n_iter=10_000, seed=42)
        p_val = perm.p_value

    oos_years = (m15_oos.index[-1] - m15_oos.index[0]).days / 365.25

    return {
        "window": window_label,
        "train_bars": train_end,
        "test_bars": len(m15_oos),
        "oos_years": round(oos_years, 3),
        "train_from": str(m15_full.index[0].date()),
        "train_to": str(split_ts.date()),
        "test_from": str(m15_oos.index[0].date()),
        "test_to": str(m15_oos.index[-1].date()),
        "n_trades": s["n_trades"],
        "total_pnl": round(s["total_pnl"], 2),
        "return_pct": round(s["total_pnl"] / INITIAL_EQUITY * 100.0, 2),
        "sharpe": round(s["sharpe"], 3) if np.isfinite(s["sharpe"]) else None,
        "max_dd_pct": round(s["max_drawdown_pct"], 2),
        "profit_factor": round(s["profit_factor"], 3) if np.isfinite(s["profit_factor"]) else None,
        "win_rate_pct": round(s["win_rate"], 1) if np.isfinite(s["win_rate"]) else None,
        "permutation_p": round(p_val, 4),
        "significant": p_val < 0.05,
        "betas_found": len(betas),
        "equity_curve": result.equity_curve,
        "closed_pnls": pnls.tolist(),
    }


def main() -> int:
    global FILTER_STRENGTH
    import argparse
    ap = argparse.ArgumentParser(description="Walk-forward Fase 4")
    ap.add_argument("--filter-strength", type=float, default=None,
                    help="ambang TechnicalView.strength; kosong = tanpa filter (v0.15)")
    args = ap.parse_args()
    FILTER_STRENGTH = args.filter_strength

    print("=" * 74)
    print("WALK-FORWARD RESMI — FASE 4 VALIDASI")
    print("Mode: veto_only, 3 jendela expanding, biaya penuh")
    if FILTER_STRENGTH is None:
        print("Filter kekuatan sinyal: TIDAK AKTIF (replikasi v0.15)")
    else:
        print(f"Filter kekuatan sinyal: strength >= {FILTER_STRENGTH}  [H-8]")
        print("Jendela, mode, warmup, dan kriteria SAMA PERSIS dengan v0.15 —")
        print("hanya filter yang berbeda, sehingga selisihnya bisa diatribusikan.")
    print("=" * 74)

    m15_full = pd.read_csv(DATA_DIR / "bars_m15.csv", index_col=0, parse_dates=True)
    h4 = pd.read_csv(DATA_DIR / "bars_h4.csv", index_col=0, parse_dates=True)

    N = len(m15_full)
    print(f"\nM15: {N:,} bar ({m15_full.index[0].date()} s.d. {m15_full.index[-1].date()})")
    print(f"H4:  {len(h4):,} bar")

    fcfg = CFG_UKUR.fundamental
    calendar_path = DATA_DIR / "calendar.csv"
    calendar = add_surprise_z(load_calendar(calendar_path, fcfg), fcfg)

    cot = pd.DataFrame()
    cot_path = DATA_DIR / "cot.csv"
    if cot_path.exists():
        cot = add_cot_index(load_cot(cot_path), fcfg)

    # ── Tentukan batas jendela ──────────────────────────────────────────────────
    windows = []
    prev_end = None
    for i, train_end in enumerate(TRAIN_ENDS):
        test_end = TRAIN_ENDS[i + 1] if i + 1 < len(TRAIN_ENDS) else N
        windows.append((train_end, test_end, f"W{i+1}"))

    print(f"\nJendela walk-forward ({len(windows)} jendela):")
    for train_end, test_end, label in windows:
        train_pct = train_end / N * 100
        test_pct = (test_end - train_end) / N * 100
        print(f"  {label}: latih [0:{train_end:,}] ({train_pct:.0f}%), "
              f"uji [{train_end:,}:{test_end:,}] ({test_pct:.0f}%)")
    print()

    # ── Jalankan setiap jendela ─────────────────────────────────────────────────
    results = []
    all_oos_pnls = []
    all_equity_curves = []

    for train_end, test_end, label in windows:
        print(f"  Menjalankan {label} ...", end=" ", flush=True)
        r = run_window(m15_full, h4, calendar, cot, train_end, test_end, label)
        results.append(r)
        if "error" not in r:
            all_oos_pnls.extend(r["closed_pnls"])
            all_equity_curves.append(r["equity_curve"])
        print(f"selesai ({r.get('n_trades', 0)} trade, "
              f"Sharpe {r.get('sharpe', 'N/A')}, p={r.get('permutation_p', 'N/A')})")

    # ── Ringkasan per jendela ───────────────────────────────────────────────────
    print("\n" + "=" * 74)
    print("HASIL PER JENDELA")
    print("=" * 74)
    hdr = (f"{'Jendela':<8} {'Periode':<24} {'n':>5} {'Return':>8} "
           f"{'Sharpe':>8} {'MaxDD':>7} {'PF':>6} {'p':>7} {'Sig?':<6}")
    print(hdr)
    print("-" * 74)

    # Angka walk-forward v0.15 (TANPA filter) — pembanding tetap, dari
    # reports/walkforward_results.csv. Ditulis di sini agar tiap jendela bisa
    # dibandingkan langsung tanpa membuka berkas lain.
    V015 = {"W1": (-0.41, 0.6536), "W2": (1.11, 0.2162), "W3": (2.91, 0.0098)}

    for r in results:
        if "error" in r:
            print(f"  {r['window']}: {r['error']}")
            continue
        periode = f"{r['test_from'][:10]}→{r['test_to'][:10]}"
        sig = "YA *" if r["significant"] else "tidak"
        pf_str = f"{r['profit_factor']:.3f}" if r["profit_factor"] is not None else "N/A"
        sr_str = f"{r['sharpe']:.3f}" if r["sharpe"] is not None else "N/A"
        print(f"  {r['window']:<6} {periode:<24} {r['n_trades']:>5} "
              f"{r['return_pct']:>+7.1f}% {sr_str:>8} {r['max_dd_pct']:>6.1f}% "
              f"{pf_str:>6} {r['permutation_p']:>7.4f} {sig:<6}")
        if FILTER_STRENGTH is not None and r["window"] in V015:
            sh0, p0 = V015[r["window"]]
            print(f"  {'':<6} {'  ^ tanpa filter (v0.15):':<24} {'':>5} {'':>8} "
                  f"{sh0:>8.3f} {'':>7} {'':>6} {p0:>7.4f}")

    # ── Gabungan OOS ────────────────────────────────────────────────────────────
    print("\n" + "-" * 74)
    valid_results = [r for r in results if "error" not in r]
    n_sig = sum(1 for r in valid_results if r["significant"])
    n_pos_sharpe = sum(1 for r in valid_results if (r["sharpe"] or -999) > 0)
    oos_years_total = sum(r["oos_years"] for r in valid_results)
    total_return = sum(r["total_pnl"] for r in valid_results) / INITIAL_EQUITY * 100.0

    all_pnls = np.array(all_oos_pnls, dtype=float)
    combined_p = 1.0
    if len(all_pnls) > 1:
        perm_combined = permutation_test_total_pnl(all_pnls, n_iter=10_000, seed=42)
        combined_p = perm_combined.p_value

    combined_sharpe = float("nan")
    if all_equity_curves:
        combined_eq = _chain_equity(all_equity_curves)
        if len(combined_eq):
            combined_sharpe = _compute_sharpe_from_equity(combined_eq)

    print(f"  GABUNGAN OOS   n_jendela={len(valid_results)}, "
          f"sig={n_sig}/{len(valid_results)}, "
          f"Sharpe pos={n_pos_sharpe}/{len(valid_results)}")
    print(f"  Periode OOS total  : {oos_years_total:.2f} tahun")
    combined_sharpe_str = f"{combined_sharpe:.3f}" if np.isfinite(combined_sharpe) else "N/A"
    print(f"  Return gabungan    : {total_return:+.1f}% (periode OOS konkaten)")
    print(f"  Sharpe gabungan    : {combined_sharpe_str} (ekuitas dikoncatenasi)")
    print(f"  p-value gabungan   : {combined_p:.4f}")

    # ── Verdict ─────────────────────────────────────────────────────────────────
    print("\n" + "=" * 74)
    print("PENILAIAN FASE 4")
    print("=" * 74)

    # Kriteria lulus: mayoritas jendela (≥2/3) signifikan DAN
    # Sharpe gabungan > 0 DAN combined_p < 0.05
    lulus_sig = n_sig >= 2  # mayoritas jendela
    lulus_sharpe = np.isfinite(combined_sharpe) and combined_sharpe > 0
    lulus_p = combined_p < 0.05

    print(f"  Mayoritas jendela signifikan (p < 0,05) : "
          f"{'LULUS' if lulus_sig else 'GAGAL'} ({n_sig}/{len(valid_results)} jendela)")
    print(f"  Sharpe gabungan > 0                     : "
          f"{'LULUS' if lulus_sharpe else 'GAGAL'} "
          f"(Sharpe = {combined_sharpe_str})")
    print(f"  p gabungan < 0,05                        : "
          f"{'LULUS' if lulus_p else 'GAGAL'} (p = {combined_p:.4f})")

    lulus_keseluruhan = lulus_sig and lulus_sharpe and lulus_p
    print(f"\n  VERDICT KESELURUHAN FASE 4: "
          f"{'*** LULUS ***' if lulus_keseluruhan else '*** GAGAL ***'}")

    if not lulus_keseluruhan:
        gagal_alasan = []
        if not lulus_sig:
            gagal_alasan.append(f"hanya {n_sig}/{len(valid_results)} jendela signifikan")
        if not lulus_sharpe:
            gagal_alasan.append(f"Sharpe gabungan {combined_sharpe_str} ≤ 0")
        if not lulus_p:
            gagal_alasan.append(f"p gabungan {combined_p:.4f} ≥ 0,05")
        print(f"  Alasan: {'; '.join(gagal_alasan)}")
        print()
        print("  IMPLIKASI: validation.walkforward_passed tetap False.")
        print("  Live DILARANG sampai Fase 4 lulus atau desain direvisi.")
    else:
        print()
        print("  Validasi Fase 4 LULUS. Langkah selanjutnya: Fase 5 (deflated Sharpe)")
        print("  Perbarui validation.walkforward_passed = True setelah konfirmasi manusia.")

    # ── Simpan hasil ─────────────────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    out_path = REPORTS_DIR / "walkforward_results.csv"

    rows = []
    for r in valid_results:
        rows.append({
            "window": r["window"],
            "train_bars": r["train_bars"],
            "test_bars": r["test_bars"],
            "oos_years": r["oos_years"],
            "train_from": r["train_from"],
            "train_to": r["train_to"],
            "test_from": r["test_from"],
            "test_to": r["test_to"],
            "n_trades": r["n_trades"],
            "return_pct": r["return_pct"],
            "sharpe": r["sharpe"],
            "max_dd_pct": r["max_dd_pct"],
            "profit_factor": r["profit_factor"],
            "win_rate_pct": r["win_rate_pct"],
            "permutation_p": r["permutation_p"],
            "significant": r["significant"],
            "betas_found": r["betas_found"],
        })
    rows.append({
        "window": "COMBINED",
        "train_bars": None,
        "test_bars": sum(r["test_bars"] for r in valid_results),
        "oos_years": round(oos_years_total, 3),
        "train_from": valid_results[0]["train_from"] if valid_results else None,
        "train_to": None,
        "test_from": valid_results[0]["test_from"] if valid_results else None,
        "test_to": valid_results[-1]["test_to"] if valid_results else None,
        "n_trades": sum(r["n_trades"] for r in valid_results),
        "return_pct": round(total_return, 2),
        "sharpe": round(combined_sharpe, 3) if np.isfinite(combined_sharpe) else None,
        "max_dd_pct": None,
        "profit_factor": None,
        "win_rate_pct": None,
        "permutation_p": round(combined_p, 4),
        "significant": lulus_p,
        "betas_found": None,
    })

    if FILTER_STRENGTH is not None:
        out_path = REPORTS_DIR / "walkforward_results_filtered.csv"
    pd.DataFrame(rows).to_csv(out_path, index=False)
    print(f"\nHasil disimpan ke {out_path}")

    if FILTER_STRENGTH is not None:
        print("\n" + "=" * 74)
        print("PERBANDINGAN LANGSUNG — hanya filter yang berbeda")
        print("=" * 74)
        print(f"{'':<26} {'tanpa filter (v0.15)':>22} {'terfilter (H-8)':>18}")
        print("-" * 74)
        print(f"{'Jendela signifikan':<26} {'1/3':>22} "
              f"{f'{n_sig}/{len(valid_results)}':>18}")
        print(f"{'Sharpe gabungan':<26} {'1.026 (cacat)':>22} "
              f"{combined_sharpe if np.isfinite(combined_sharpe) else float('nan'):>18.3f}")
        print(f"{'p gabungan':<26} {0.0447:>22.4f} {combined_p:>18.4f}")
        print("\n  CATATAN: Sharpe gabungan v0.15 dihitung dengan menempel level")
        print("  ekuitas antar-jendela, sehingga batas jendela terbaca sebagai")
        print("  kerugian ~10% yang tidak pernah terjadi. Angka 1,026 itu CACAT dan")
        print("  terlalu rendah; ia tidak sebanding dengan kolom kanan yang sudah")
        print("  memakai perantaian return. Kriteria 1 dan 3 tidak terpengaruh —")
        print("  keduanya dihitung per-jendela dan dari P&L trade, bukan dari kurva.")

    # ── Catat trial ───────────────────────────────────────────────────────────
    log_path = REPORTS_DIR / "trial_log.csv"
    existing = []
    if log_path.exists():
        with log_path.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    cumulative_before = int(existing[-1]["cumulative"]) if existing else 0
    if FILTER_STRENGTH is None:
        # Jalan tanpa filter: 3 jendela independen, masing-masing peluang tersendiri
        # menemukan Sharpe tinggi secara kebetulan.
        n_new = len(windows)
        desc = (f"Walk-forward {len(windows)} jendela expanding pada data broker M15 "
                f"(mode veto_only)")
        # PENJAGA yang sebelumnya hanya ada di cabang terfilter. Tanpa ini,
        # menjalankan ulang baseline SEMATA-MATA untuk memperbaiki Sharpe gabungan
        # yang cacat akan menambah 3 trial palsu dan menaikkan E[maxSR] untuk
        # SELURUH hipotesis. Akibatnya memperbaiki bug justru menghukum proyek —
        # dan itu membuat bug cenderung dibiarkan. Asimetri itu ditutup di sini.
        if any(r.get("script") == "scripts/walkforward.py"
               and "TERFILTER" not in r.get("description", "")
               for r in existing):
            n_new = 0
            desc += " [KOREKSI: Sharpe gabungan dirantai, bukan ditempel]"
    else:
        # H-8: SATU hipotesis pra-registrasi (filter bertahan lintas waktu?), diuji
        # pada jendela yang sudah ada. Bukan tiga pencarian terpisah.
        n_new = 1
        desc = (f"Walk-forward TERFILTER strength >= {FILTER_STRENGTH} pada 3 jendela "
                f"yang sama dengan v0.15 -- PRA-REGISTRASI H-8")
        # Koreksi implementasi atas hipotesis yang SAMA tidak menambah trial.
        if any("PRA-REGISTRASI H-8" in r.get("description", "") for r in existing):
            n_new = 0
            desc += " [KOREKSI: Sharpe gabungan dirantai, bukan ditempel]"
    new_cumulative = cumulative_before + n_new

    verdict_str = "LULUS" if lulus_keseluruhan else "GAGAL"
    notes_str = (
        f"Fase 4 {'TERFILTER (H-8)' if FILTER_STRENGTH else ''}: {verdict_str}. "
        f"{n_sig}/{len(valid_results)} jendela signifikan (p<0,05). "
        f"Sharpe gabungan {combined_sharpe_str}. p gabungan {combined_p:.4f}."
        + (" Pembanding tanpa filter v0.15: 1/3 sig, Sharpe 1,026, p 0,0447."
           if FILTER_STRENGTH else " Mode veto_only, parameter default.")
    )

    with log_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                               "n_configs", "cumulative", "notes"])
        writer.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/walkforward.py",
            "description": desc,
            "n_configs": n_new,
            "cumulative": new_cumulative,
            "notes": notes_str,
        })

    print(f"Trial dicatat: {n_new}, kumulatif {new_cumulative}")
    print("=" * 74)
    return 0 if lulus_keseluruhan else 1


if __name__ == "__main__":
    raise SystemExit(main())
