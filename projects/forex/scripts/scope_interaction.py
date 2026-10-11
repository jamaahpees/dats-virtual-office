"""Interaksi antar-skop — apakah filter yang terbukti saling MELENGKAPI atau TUMPANG TINDIH?

DIAGNOSTIK, BUKAN STRATEGI. n_configs = 0.

MASALAH YANG DIJAWAB
--------------------
Proyek ini punya dua komponen dengan bukti positif, pada skop berbeda:

  Skop harian (D1)  : filter tren EMA200 (V1, BUKU_PUTIH v0.17/v0.20)
                      -> terbukti memangkas drawdown lintas aset
                         emas 45,1%->26,4%, BTC 83,4%->65,2%, lulus 5/10 aset
  Skop intraday(M15): filter kekuatan sinyal >= 0,713 (H-6)
                      -> PF 1,057->1,238, DD 27,4%->18,7%, p=0,0012

Godaan alaminya adalah menumpuk keduanya dan berharap manfaatnya bertambah.
Tetapi menumpuk dua filter yang masing-masing terbukti TIDAK otomatis
mempertahankan buktinya. Tiga kemungkinan, dan ketiganya nyata:

  1. REDUNDAN  -- keduanya membuang trade yang SAMA. Menumpuknya tidak menambah
                  apa pun, hanya menambah parameter dan trial.
  2. MELENGKAPI-- masing-masing membuang trade buruk yang BERBEDA. Menumpuknya
                  benar-benar menambah nilai.
  3. MERUSAK   -- bersama-sama membuang hampir semua trade, termasuk yang baik,
                  sampai sampelnya terlalu kecil untuk bermakna.

Skrip ini mengukur yang mana. Ia TIDAK membangun strategi gabungan dan TIDAK
memilih konfigurasi -- keputusan itu wajib jadi pra-registrasi tersendiri.

MENGAPA HANYA DUA SEL, BUKAN TABEL PENUH
-----------------------------------------
Menyilangkan 4 bin strength x 2 rezim D1 menghasilkan 8 sel. Melihat 8 sel lalu
memilih yang terbaik adalah pemindaian 8 trial. Karena itu yang dilaporkan hanya
pemisahan MINIMAL yang menjawab pertanyaannya: trade berkeyakinan tinggi, dibelah
menurut rezim D1. Dua sel.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\scope_interaction.py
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
from bot.news.view import build_fundamental_view
from bot.quant.view import build_technical_view
from bot.risk import RiskState
from bot.synthesis import synthesize
from backtest.engine import run_backtest
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

WARMUP = 3_300
AMBANG_STRENGTH = 0.713     # dari H-6, dikunci -- tidak disetel di sini
D1_EMA = 200                # dari V1, dikunci

CFG = replace(CONFIG,
              risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                           max_dd_killswitch_pct=100.0),
              decision=replace(CONFIG.decision, mode="veto_only"))


def rezim_d1(m15: pd.DataFrame) -> pd.Series:
    """+1 bila close harian di atas EMA200 harian, -1 bila di bawah.

    ANTI-LOOK-AHEAD: EMA dihitung dari penutupan harian, lalu digeser satu hari
    sebelum disematkan ke bar M15. Bar M15 hari-X karena itu hanya melihat rezim
    yang sudah pasti pada penutupan hari-(X-1).
    """
    harian = m15["close"].resample("1D").last().dropna()
    ema = harian.ewm(span=D1_EMA, adjust=False).mean()
    rez = np.where(harian > ema, 1, -1)
    s = pd.Series(rez, index=harian.index).shift(1)
    # Sematkan ke tiap bar M15 menurut tanggalnya.
    return s.reindex(m15.index.normalize()).to_numpy()


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 86)
    print("INTERAKSI ANTAR-SKOP — DIAGNOSTIK (tidak menambah trial)")
    print("=" * 86)
    print("Pertanyaan: filter D1 (tren) dan filter M15 (kekuatan sinyal) —")
    print("apakah keduanya membuang trade yang SAMA (redundan), atau berbeda")
    print("(melengkapi)? Skrip ini TIDAK membangun strategi gabungan.\n")

    m15 = pd.read_csv(DATA / "bars_m15.csv", index_col=0, parse_dates=True)
    h4 = pd.read_csv(DATA / "bars_h4.csv", index_col=0, parse_dates=True)
    print(f"Data : {len(m15):,} bar M15 broker "
          f"({m15.index[0].date()} s.d. {m15.index[-1].date()})")

    rez = rezim_d1(m15)
    rez_map = pd.Series(rez, index=m15.index)
    n_up = int((rez == 1).sum())
    print(f"Rezim D1 : {n_up:,} bar di atas EMA200 ({n_up/len(m15)*100:.1f}%), "
          f"{len(m15)-n_up:,} di bawah")

    # ── Jalankan TANPA filter apa pun, rekam strength tiap keputusan ─────────
    rekaman: dict = {}

    def fn(as_of, m15_hist, h4_hist) -> Decision:
        tech = build_technical_view(m15_hist, h4_hist, CFG.technical)
        fund = build_fundamental_view(
            as_of=as_of.to_pydatetime() if hasattr(as_of, "to_pydatetime") else as_of,
            calendar=pd.DataFrame(), betas={}, cfg=CFG.fundamental)
        rekaman[pd.Timestamp(as_of)] = float(tech.strength)
        return synthesize(tech, fund, CFG.decision)

    print("\nMenjalankan baseline tanpa filter ...", flush=True)
    state = RiskState(day=m15.index[WARMUP].strftime("%Y-%m-%d"),
                      equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)
    hasil = run_backtest(m15=m15, h4=h4, decision_fn=fn, risk_state=state,
                         symbol_spec=SPEC, cost_model=COST, warmup_bars=WARMUP,
                         initial_equity=INITIAL_EQUITY, from_risk_cfg=CFG.risk)
    closed = [t for t in hasil.closed_trades if t.net_pnl is not None]
    print(f"Trade tertutup : {len(closed):,}")

    # ── Sematkan strength (mundur satu bar) dan rezim D1 ke tiap trade ───────
    s_rekam = pd.Series(rekaman).sort_index()
    entry_ts = pd.DatetimeIndex([pd.Timestamp(t.entry_time) for t in closed])
    pos = s_rekam.index.searchsorted(entry_ts, side="left") - 1
    vals = s_rekam.to_numpy(dtype=float)

    rows = []
    for t, p, et in zip(closed, pos, entry_ts):
        if p < 0:
            continue
        r = rez_map.get(et, np.nan)
        if not np.isfinite(r):
            continue
        rows.append({"strength": float(vals[p]), "pnl": float(t.net_pnl),
                     "arah": int(t.direction), "d1_up": int(r == 1)})
    df = pd.DataFrame(rows)
    print(f"Terpasangkan   : {len(df):,} ({len(df)/max(len(closed),1)*100:.1f}%)")
    if len(df) < 200:
        print("GAGAL: terlalu sedikit trade.")
        return 1

    # ── Tumpang tindih kedua filter ──────────────────────────────────────────
    kuat = df["strength"] >= AMBANG_STRENGTH
    # "Searah rezim D1": LONG saat D1 naik, SHORT saat D1 turun.
    searah = ((df["arah"] == 1) & (df["d1_up"] == 1)) | \
             ((df["arah"] == -1) & (df["d1_up"] == 0))

    print("\n" + "=" * 86)
    print("TUMPANG TINDIH — apakah kedua filter membuang trade yang sama?")
    print("=" * 86)
    n = len(df)
    print(f"  Lolos filter M15 (strength >= {AMBANG_STRENGTH}) : "
          f"{int(kuat.sum()):>5,} / {n:,} ({kuat.mean()*100:5.1f}%)")
    print(f"  Lolos filter D1  (searah rezim harian)     : "
          f"{int(searah.sum()):>5,} / {n:,} ({searah.mean()*100:5.1f}%)")
    print(f"  Lolos KEDUANYA                             : "
          f"{int((kuat & searah).sum()):>5,} / {n:,} "
          f"({(kuat & searah).mean()*100:5.1f}%)")

    # Koefisien tumpang tindih: 1,0 = identik, 0,0 = sepenuhnya berbeda.
    jaccard = float((kuat & searah).sum() / max((kuat | searah).sum(), 1))
    phi = float(np.corrcoef(kuat.astype(float), searah.astype(float))[0, 1])
    print(f"\n  Jaccard (irisan/gabungan) : {jaccard:.3f}")
    print(f"  Korelasi phi              : {phi:+.3f}")
    if abs(phi) < 0.2:
        baca = "SALING MELENGKAPI — keduanya menyaring hal yang sebagian besar berbeda"
    elif phi > 0.5:
        baca = "REDUNDAN — keduanya menyaring trade yang sebagian besar sama"
    else:
        baca = "sebagian tumpang tindih"
    print(f"  -> {baca}")

    # ── Dua sel saja: trade berkeyakinan tinggi, dibelah rezim D1 ───────────
    print("\n" + "=" * 86)
    print("P&L TRADE BERKEYAKINAN TINGGI, DIBELAH MENURUT REZIM D1")
    print("(dua sel saja — menyilangkan 4 bin x 2 rezim akan menjadi pindaian 8 sel)")
    print("=" * 86)
    a = df[kuat & searah]["pnl"]
    b = df[kuat & ~searah]["pnl"]
    print(f"{'':<34} {'n':>7} {'P&L rata2':>11} {'total':>11} {'win%':>7}")
    print("-" * 86)
    for label, s in (("strength tinggi + SEARAH D1", a),
                     ("strength tinggi + LAWAN D1", b)):
        if len(s) == 0:
            print(f"{label:<34} {'-':>7}")
            continue
        print(f"{label:<34} {len(s):>7,} {s.mean():>+11.3f} {s.sum():>+11.1f} "
              f"{(s>0).mean()*100:>6.1f}%")

    if len(a) > 10 and len(b) > 10:
        t_stat, p_val = st.ttest_ind(a, b, equal_var=False)
        print(f"\n  Uji-t searah vs lawan : t = {t_stat:+.3f}, p = {p_val:.4f}")
        if p_val < 0.05 and a.mean() > b.mean():
            print("  -> Rezim D1 menambah informasi DI ATAS filter M15.")
            print("     Menumpuk keduanya punya dasar; ia tetap butuh pra-registrasi.")
        elif p_val >= 0.05:
            print("  -> Rezim D1 TIDAK menambah informasi di atas filter M15.")
            print("     Menumpuknya hanya menambah parameter tanpa menambah bukti.")
        else:
            print("  -> Arahnya TERBALIK dari dugaan; jangan ditumpuk.")

    # ── Simpan ───────────────────────────────────────────────────────────────
    ringkas = {
        "n_trades": len(df), "ambang_strength": AMBANG_STRENGTH, "d1_ema": D1_EMA,
        "lolos_m15_pct": round(float(kuat.mean() * 100), 2),
        "lolos_d1_pct": round(float(searah.mean() * 100), 2),
        "lolos_keduanya_pct": round(float((kuat & searah).mean() * 100), 2),
        "jaccard": round(jaccard, 4), "phi": round(phi, 4),
        "pnl_kuat_searah": round(float(a.sum()), 2) if len(a) else None,
        "pnl_kuat_lawan": round(float(b.sum()), 2) if len(b) else None,
    }
    pd.DataFrame([ringkas]).to_csv(REPORTS / "scope_interaction.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'scope_interaction.csv'}")

    # ── Catat sebagai diagnostik ─────────────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    kum = int(existing[-1]["cumulative"]) if existing else 0
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/scope_interaction.py",
            "description": ("DIAGNOSTIK tumpang tindih filter D1 (V1) vs filter M15 (H-6) "
                            "pada broker M15 -- tidak membangun strategi gabungan"),
            "n_configs": 0, "cumulative": kum,
            "notes": (f"Jaccard {jaccard:.3f}, phi {phi:+.3f}. "
                      f"Lolos M15 {kuat.mean()*100:.1f}%, D1 {searah.mean()*100:.1f}%, "
                      f"keduanya {(kuat&searah).mean()*100:.1f}%. "
                      f"0 konfigurasi baru: mengukur interaksi, bukan memilih."),
        })
    print(f"Dicatat sebagai DIAGNOSTIK, trial tetap {kum}")
    print("=" * 86)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
