"""Apakah kekuatan sinyal memprediksi hasil trade? — pra-registrasi H-5.

HIPOTESIS INI SUDAH DIPRA-REGISTRASI di BUKU_PUTIH.md ("PRA-REGISTRASI H-5")
SEBELUM skrip ini dijalankan.

MENGAPA PRASYARAT INI, BUKAN LANGSUNG STRATEGINYA
--------------------------------------------------
`TechnicalView.strength` dihitung tiap bar tetapi dibuang: `Decision` tidak punya
field untuk itu, `risk.py` memakai 0,5% tetap untuk setiap trade, dan
`max_open_positions = 1` melarang repetisi. Ukuran posisi buta terhadap keyakinan
sinyalnya sendiri.

Godaan alaminya adalah langsung membangun sizing berskala keyakinan atau membuka
posisi berulang saat keyakinan tinggi. Tetapi bila `strength` tidak berhubungan
dengan hasil, setiap skema semacam itu **dijamin gagal secara aritmetika** —
memperbesar taruhan pada sinyal tak prediktif hanya memperbesar varians, dan bila
ekspektasinya negatif ia memperbesar kerugian.

Menguji prasyaratnya menjawab SELURUH keluarga desain dengan 1 trial.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\strength_diagnostic.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.core.contracts import Decision
from bot.quant.view import build_technical_view
from bot.risk import RiskState, SymbolSpec
from bot.synthesis import synthesize
from bot.news.view import build_fundamental_view
from backtest.engine import CostModel, run_backtest

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

M15_FILE = DATA / "bars_xauusd_ext_m15.csv"
H4_FILE = DATA / "bars_xauusd_ext_h4.csv"

# Spesifikasi & biaya identik ext_regime_test.py agar sebanding.
SPEC = SymbolSpec(name="XAUUSD", digits=3, point=0.001, volume_min=0.01,
                  volume_step=0.01, volume_max=200.0, trade_tick_value=0.1,
                  trade_tick_size=0.001, trade_stops_level=0)
COST = CostModel(spread_points=0.26, commission_per_lot=0.0, slippage_points=0.05,
                 swap_long_per_lot_day=0.0, swap_short_per_lot_day=0.0)
INITIAL_EQUITY = 10_000.0
# Filter tren memakai EMA200 pada H4, dan tiap bar H4 = 16 bar M15 -> butuh
# 200 x 16 = 3.200 bar M15 sebelum TechnicalView bisa dibentuk sama sekali.
# Disamakan dengan ext_regime_test.py (3.300) agar hasilnya sebanding.
WARMUP = 3_300
N_KUINTIL = 5
AMBANG_P = 0.05

# Limit dimatikan saat mengukur (BUKU_PUTIH 7.2.2): kill switch adalah keadaan
# menyerap dan akan memotong sampel sebelum pertanyaannya terjawab.
CFG = replace(CONFIG,
              risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                           max_dd_killswitch_pct=100.0),
              decision=replace(CONFIG.decision, mode="veto_only"))


def decision_fn_perekam(rekaman: dict):
    """DecisionFn yang identik dengan live, tetapi MENCATAT strength tiap bar.

    Perekaman dilakukan di sini, bukan dengan mengubah `Decision`, supaya kontrak
    antar-jalur tidak berubah hanya demi satu diagnostik.
    """
    def _fn(as_of, m15_hist, h4_hist) -> Decision:
        tech = build_technical_view(m15_hist, h4_hist, CFG.technical)
        fund = build_fundamental_view(
            as_of=as_of.to_pydatetime() if hasattr(as_of, "to_pydatetime") else as_of,
            calendar=pd.DataFrame(), betas={}, cfg=CFG.fundamental)
        rekaman[pd.Timestamp(as_of)] = float(tech.strength)
        return synthesize(tech, fund, CFG.decision)
    return _fn


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 84)
    print("H-5 — APAKAH KEKUATAN SINYAL MEMPREDIKSI HASIL TRADE?")
    print("Pra-registrasi di BUKU_PUTIH.md, dikunci sebelum dijalankan")
    print("=" * 84)

    if not M15_FILE.exists():
        print(f"GAGAL: {M15_FILE} tidak ada.")
        return 1

    m15 = pd.read_csv(M15_FILE, parse_dates=["datetime"], index_col="datetime")
    h4 = pd.read_csv(H4_FILE, parse_dates=["datetime"], index_col="datetime")
    m15 = m15[m15.index.year <= 2025]
    print(f"Data  : {len(m15):,} bar M15 "
          f"({m15.index[0].date()} s.d. {m15.index[-1].date()})")
    print(f"Mode  : {CFG.decision.mode}, limit dimatikan saat mengukur")
    print("\nMenjalankan backtest sambil merekam strength ...", flush=True)

    rekaman: dict = {}
    state = RiskState(day=m15.index[WARMUP].strftime("%Y-%m-%d"),
                      equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)
    hasil = run_backtest(m15=m15, h4=h4, decision_fn=decision_fn_perekam(rekaman),
                         risk_state=state, symbol_spec=SPEC, cost_model=COST,
                         warmup_bars=WARMUP, initial_equity=INITIAL_EQUITY,
                         from_risk_cfg=CFG.risk)

    closed = hasil.closed_trades
    print(f"Trade tertutup : {len(closed):,}")
    if len(closed) < 100:
        print("GAGAL: terlalu sedikit trade untuk analisis kuintil.")
        return 1

    # ── Sematkan strength pada tiap trade ────────────────────────────────────
    # PENTING — PENCOCOKAN HARUS MUNDUR SATU BAR. Keputusan diambil pada bar
    # TERTUTUP ke-i, tetapi order dieksekusi pada OPEN bar ke-(i+1), sehingga
    # `trade.entry_time` menunjuk bar i+1. Mencocokkan langsung pada entry_time
    # mengambil strength bar yang KELIRU -- dan karena engine hanya memanggil
    # decision_fn saat posisi datar, sebagian besar entry_time bahkan tidak ada
    # di rekaman sama sekali (versi pertama hanya memasangkan 2.457 dari 11.426
    # trade, sampel yang terpotong 79% dan bias).
    #
    # `asof` mengambil rekaman TERAKHIR yang waktunya < entry_time, yaitu persis
    # keputusan yang menyebabkan order itu.
    if not rekaman:
        print("GAGAL: tidak ada strength terekam.")
        return 1
    s_rekam = pd.Series(rekaman).sort_index()
    idx_rekam = s_rekam.index
    val_rekam = s_rekam.to_numpy(dtype=float)

    # searchsorted side="left" memberi posisi rekaman pertama yang >= entry_time;
    # satu langkah sebelumnya adalah keputusan TERAKHIR yang waktunya < entry_time,
    # yaitu keputusan yang menyebabkan order ini. Dikerjakan vektor sekaligus --
    # memanggil asof() 11.426 kali lambat, dan aritmetika timedelta pada indeks
    # beresolusi kasar melempar "Cannot losslessly convert units".
    dipakai = [t for t in closed if t.net_pnl is not None]
    entry_ts = pd.DatetimeIndex([pd.Timestamp(t.entry_time) for t in dipakai])
    pos = idx_rekam.searchsorted(entry_ts, side="left") - 1

    baris, tak_cocok = [], 0
    for t, p in zip(dipakai, pos):
        if p < 0:
            tak_cocok += 1
            continue
        s = val_rekam[p]
        if not np.isfinite(s):
            tak_cocok += 1
            continue
        baris.append({"strength": float(s), "pnl": float(t.net_pnl),
                      "arah": t.direction, "entry": t.entry_time})
    df = pd.DataFrame(baris)
    print(f"Trade terpasangkan dengan strength : {len(df):,} "
          f"({len(df)/max(len(closed),1)*100:.1f}%)  tak cocok: {tak_cocok:,}")
    if len(df) < 100:
        print("GAGAL: terlalu sedikit trade terpasangkan.")
        return 1
    if len(df) < 0.9 * len(closed):
        print(f"  PERINGATAN: {100-len(df)/len(closed)*100:.1f}% trade tidak")
        print(f"  terpasangkan. Sampel mungkin bias — periksa sebelum menyimpulkan.")

    print(f"\nSebaran strength: min {df['strength'].min():.3f}  "
          f"median {df['strength'].median():.3f}  maks {df['strength'].max():.3f}")

    # ── Analisis kuintil ─────────────────────────────────────────────────────
    df["kuintil"] = pd.qcut(df["strength"], N_KUINTIL, labels=False, duplicates="drop")
    n_bin = int(df["kuintil"].nunique())

    print("\n" + "=" * 84)
    print("P&L PER KUINTIL KEKUATAN SINYAL")
    print("=" * 84)
    print(f"{'Kuintil':<9} {'rentang strength':<22} {'n':>6} {'P&L rata2':>11} "
          f"{'total':>11} {'win%':>7}")
    print("-" * 84)
    ringkas = []
    for b in range(n_bin):
        sub = df[df["kuintil"] == b]
        lo, hi = sub["strength"].min(), sub["strength"].max()
        wr = (sub["pnl"] > 0).mean() * 100.0
        print(f"Q{b+1:<8} {f'{lo:.3f} - {hi:.3f}':<22} {len(sub):>6,} "
              f"{sub['pnl'].mean():>+11.3f} {sub['pnl'].sum():>+11.1f} {wr:>6.1f}%")
        ringkas.append({"kuintil": b + 1, "lo": lo, "hi": hi, "n": len(sub),
                        "pnl_mean": sub["pnl"].mean(), "pnl_total": sub["pnl"].sum(),
                        "win_rate": wr})

    # ── Uji 1: korelasi Spearman ─────────────────────────────────────────────
    rho, p_rho = st.spearmanr(df["strength"], df["pnl"])

    # ── Uji 2: kuintil teratas vs terbawah ───────────────────────────────────
    atas = df[df["kuintil"] == n_bin - 1]["pnl"].to_numpy()
    bawah = df[df["kuintil"] == 0]["pnl"].to_numpy()
    t_stat, p_t = st.ttest_ind(atas, bawah, equal_var=False)

    print("\n" + "=" * 84)
    print("PENILAIAN — ambang dikunci SEBELUM data disentuh")
    print("=" * 84)
    c1 = rho > 0 and p_rho < AMBANG_P
    c2 = atas.mean() > bawah.mean() and p_t < AMBANG_P
    print(f"  1. Spearman rho > 0, p < {AMBANG_P}      : "
          f"{'LULUS' if c1 else 'GAGAL'}  (rho = {rho:+.4f}, p = {p_rho:.4f})")
    print(f"  2. Q{n_bin} > Q1, uji-t p < {AMBANG_P}        : "
          f"{'LULUS' if c2 else 'GAGAL'}  (Q{n_bin} {atas.mean():+.3f} vs "
          f"Q1 {bawah.mean():+.3f}, t = {t_stat:+.3f}, p = {p_t:.4f})")

    lulus = c1 and c2
    print(f"\n  VERDICT H-5: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")

    if lulus:
        print("\n  Kekuatan sinyal MEMANG memprediksi hasil. Sizing berskala keyakinan")
        print("  punya dasar, dan langkah berikutnya adalah membangunnya sebagai")
        print("  pra-registrasi TERSENDIRI dengan ambangnya sendiri.")
    else:
        print("\n  Kekuatan sinyal TIDAK memprediksi hasil. Konsekuensinya aritmetika,")
        print("  bukan pendapat: setiap skema yang memperbesar atau memperbanyak posisi")
        print("  saat keyakinan tinggi hanya memperbesar varians di sekitar ekspektasi")
        print("  yang tidak membaik — dan ekspektasi desain ini negatif (PF 0,961).")
        print()
        print("  KELUARGA DESAIN INI DITUTUP: sizing berskala confidence, piramida,")
        print("  scaling-in, dan repetisi posisi saat keyakinan tinggi. Ini memperluas")
        print("  temuan grid berbias (trial 57-59) yang menemukan hal sama di konteks")
        print("  geometri berbeda: menaikkan alokasi menurut kekuatan tren memperburuk")
        print("  hasil secara monoton.")

    # ── Simpan ───────────────────────────────────────────────────────────────
    pd.DataFrame(ringkas).to_csv(REPORTS / "strength_quintiles.csv", index=False)
    pd.DataFrame([{
        "spearman_rho": round(float(rho), 5), "spearman_p": round(float(p_rho), 5),
        "q_top_mean": round(float(atas.mean()), 4),
        "q_bot_mean": round(float(bawah.mean()), 4),
        "t_stat": round(float(t_stat), 4), "t_p": round(float(p_t), 5),
        "n_trades": len(df), "n_bins": n_bin,
        "verdict": "LULUS" if lulus else "GAGAL",
    }]).to_csv(REPORTS / "strength_diagnostic.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'strength_diagnostic.csv'}")

    # ── Catat trial ──────────────────────────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    # Koreksi implementasi atas hipotesis yang SAMA tidak menambah trial.
    sudah_h5 = any("PRA-REGISTRASI H-5" in r.get("description", "") for r in existing)
    n_baru = 0 if sudah_h5 else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/strength_diagnostic.py",
            "description": ("Apakah TechnicalView.strength memprediksi P&L trade? "
                            "Kuintil + Spearman, XAUUSD ext 2009-2025 -- PRA-REGISTRASI H-5"),
            "n_configs": n_baru, "cumulative": kum,
            "notes": (f"{'LULUS' if lulus else 'GAGAL'}. Spearman rho={rho:+.4f} "
                      f"(p={p_rho:.4f}); Q{n_bin} {atas.mean():+.3f} vs Q1 "
                      f"{bawah.mean():+.3f} (p={p_t:.4f}); n={len(df)} trade. "
                      f"Menentukan apakah sizing/repetisi berskala keyakinan layak."),
        })
    if n_baru:
        print(f"Trial dicatat: 1 konfigurasi (pra-registrasi), kumulatif {kum}")
    else:
        print(f"Trial TIDAK bertambah (koreksi implementasi, hipotesis sama), "
              f"kumulatif tetap {kum}")
    print("=" * 84)
    return 0 if lulus else 1


if __name__ == "__main__":
    raise SystemExit(main())
