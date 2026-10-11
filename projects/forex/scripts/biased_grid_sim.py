"""scripts/biased_grid_sim.py — Grid Hedge dengan BIAS ARAH TREN YANG DILINIARISASI.

MASALAH YANG DIPECAHKAN
------------------------
`scripts/hedge_sim.py` (trial 41) membuka grid SIMETRIS: jumlah level BUY dan SELL
selalu sama, dengan satu saklar biner (ADX > 25 → arah tunggal). Hasilnya PF 0,943
dan −37,6% kumulatif. Diagnosisnya: di pasar tren, sisi lawan-tren terus menumpuk
kerugian, dan TP yang sama besar di kedua sisi tidak pernah menutup selisih itu.

Dua jalan keluar naif, keduanya salah:
  (a) Arah tunggal saat tren  → membuang keunggulan grid terhadap volatilitas,
      yang justru satu-satunya alasan memakai grid.
  (b) Grid simetris murni     → "percaya pada gelombang statis"; mengabaikan bahwa
      harga punya arah, bukan hanya amplitudo.

Yang diterapkan di sini adalah jalan tengah yang KONTINU: kedua sisi SELALU terbuka
(minimal 1 level), tetapi RASIO jumlah level merupakan fungsi LINIER dari kekuatan
tren. Grid tetap memanen volatilitas; alokasinya tidak lagi buta arah.

LINIARISASI BIAS
----------------
    slope_norm    = ema_slope / atr                     (bebas skala harga)
    dir_strength  = tanh(slope_norm / SLOPE_ATR_SPAN)   ∈ [−1, +1]
    adx_conf      = clip((adx − ADX_FLOOR)/(ADX_CEIL − ADX_FLOOR), 0, 1)
    trend_bias    = dir_strength × adx_conf             ∈ [−1, +1]

    n_buy  = round(BASE_LEVELS × (1 + BIAS_GAIN × trend_bias))   dibatasi [1, MAX]
    n_sell = round(BASE_LEVELS × (1 − BIAS_GAIN × trend_bias))   dibatasi [1, MAX]

ADX tidak lagi jadi saklar arah melainkan **pengali keyakinan**: ADX rendah tidak
berarti "buka kedua sisi sama banyak karena pasti ranging", melainkan "arahnya
tidak meyakinkan, jadi kembalikan alokasi ke seimbang". Ini perbedaan penting —
yang pertama adalah klaim tentang pasar, yang kedua adalah pernyataan ketidaktahuan.

TP ASIMETRIS
------------
Bias alokasi saja tidak cukup: PF < 1,0 berarti rata-rata rugi > rata-rata untung.
Karena itu sisi SEARAH tren diberi TP lebih lebar (biarkan untung berjalan mengikuti
tren) dan sisi LAWAN tren diberi TP lebih sempit (keluar cepat, ia sedang melawan
arah). Ini menyerang penyebab PF rendah secara langsung, bukan lewat alokasi saja.

PERBAIKAN BUG LOOK-AHEAD BAR H4
--------------------------------
`hedge_sim.py` memilih bar H4 dengan `h4.index <= ts` — label lawan label. Label MT5
adalah waktu BUKA, jadi bar H4 berlabel 12:00 baru selesai pukul 16:00; aturan itu
membocorkan sampai 4 jam harga masa depan ke penempatan grid, pada 15 dari 16 bar
M15. Ini kekeliruan yang sama persis dengan yang diperbaiki di `backtest/engine.py`
pada v0.10, dan hasil trial 41 karenanya TERCEMAR.

Aturan yang benar dipakai di sini (CLAUDE.md, aturan arsitektur):
    h4_label + 4 jam  <=  ts + 15 menit
Diimplementasikan lewat `merge_asof` pada waktu TUTUP — sekaligus menghapus
pemindaian O(n²) yang membuat versi lama lambat.

Data  : data/bars_xauusd_ext_m15.csv + data/bars_xauusd_ext_h4.csv (2009-2026)
Output: reports/biased_grid_results.csv + trial_log.csv

Jalankan:
    .venv\\Scripts\\python.exe scripts\\biased_grid_sim.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.quant.indicators import adx, atr, ema as ema_series

# ─── File ────────────────────────────────────────────────────────────────────
M15_FILE = Path("data/bars_xauusd_ext_m15.csv")
H4_FILE = Path("data/bars_xauusd_ext_h4.csv")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Modal & instrumen ───────────────────────────────────────────────────────
INITIAL_EQUITY = 10_000.0
LOT = 0.01
CONTRACT_SIZE = 100          # oz per lot
POINT = 0.001
SPREAD_POINTS = 260          # sama dengan ext_regime_test & hedge_sim
SPREAD_USD = SPREAD_POINTS * POINT * CONTRACT_SIZE * LOT   # 0,26 USD per 0,01 lot

# ─── Durasi bar (untuk aturan waktu tutup) ───────────────────────────────────
M15_DURATION = pd.Timedelta(minutes=15)
H4_DURATION = pd.Timedelta(hours=4)

# ─── Indikator ───────────────────────────────────────────────────────────────
EMA_PERIOD = 50
ATR_PERIOD = 14
ADX_PERIOD = 14
EMA_SLOPE_BARS = 3
H4_WARMUP = 200

# ─── Grid: parameter dasar (sengaja disamakan dengan hedge_sim) ──────────────
BASE_LEVELS = 3
GRID_STEP_ATR = 0.5
MAX_POS_PER_SIDE = 5         # naik dari 3: sisi searah tren boleh lebih banyak
MIN_POS_PER_SIDE = 1         # kedua sisi SELALU terbuka -> keunggulan volatilitas

# ─── Liniarisasi bias arah ───────────────────────────────────────────────────
# Kemiringan EMA dinormalisasi ATR; span ini menentukan kapan tanh menjenuh.
SLOPE_ATR_SPAN = 0.5
# ADX sebagai pengali keyakinan arah, bukan saklar.
ADX_FLOOR = 15.0
ADX_CEIL = 35.0
# Seberapa timpang alokasi boleh menjadi pada tren maksimum.
# BIAS_GAIN=0.67, BASE_LEVELS=3 -> bias penuh menghasilkan 5 lawan 1.
BIAS_GAIN = 0.67

# ─── TP asimetris (menyerang PF < 1,0 secara langsung) ───────────────────────
TP_WITH_TREND_MULT = 1.5     # sisi searah tren: biarkan untung berjalan
TP_AGAINST_TREND_MULT = 0.6  # sisi lawan tren: keluar cepat

# ─── Pergeseran pusat grid mengikuti tren (varian B) ─────────────────────────
# Varian A (shift = 0) menjangkarkan grid pada EMA statis. Konsekuensinya
# terbukti fatal: dalam tren naik harga berada DI ATAS EMA, sehingga zona SELL
# terus tersentuh dan zona BUY tidak pernah tercapai -- grid otomatis terisi
# posisi LAWAN tren, dan membatasi jumlah levelnya hampir tidak menolong.
# Varian B menggeser pusat grid searah tren sebesar trend_bias x konstanta ini,
# sehingga zona searah tren bergerak mendekat ke tempat harga sebenarnya berada
# dan zona lawan tren menjauh (makin sulit tersentuh).
GRID_CENTER_SHIFT_ATR = 1.0

# ─── Limit risiko (sama dengan hedge_sim agar sebanding) ─────────────────────
DAILY_LOSS_PCT = 3.0
MAX_DD_PCT = 20.0


@dataclass
class Position:
    side: int                # +1 = BUY, -1 = SELL
    entry_price: float
    tp_price: float
    zone_level: int

    def pnl(self, price: float) -> float:
        return (price - self.entry_price) * self.side * CONTRACT_SIZE * LOT

    def is_tp_hit(self, bar_high: float, bar_low: float) -> bool:
        return bar_high >= self.tp_price if self.side == 1 else bar_low <= self.tp_price


def _price_pnl(side: int, entry: float, exit_: float) -> float:
    return (exit_ - entry) * side * CONTRACT_SIZE * LOT


def compute_trend_bias(ema_slope: float, atr_val: float, adx_val: float,
                       saturate: bool = False) -> float:
    """Bias arah tren yang diliniarisasi, dalam rentang [-1, +1].

    Positif = tren naik (alokasi condong ke BUY), negatif = tren turun.
    Nol = arah tidak meyakinkan -> alokasi kembali seimbang.

    saturate=True adalah UJI DIAGNOSTIK, bukan kandidat desain: ia memaksa bias
    ke +1/-1 menurut tanda kemiringan saja, tanpa peredaman tanh maupun ADX.
    Gunanya menjawab satu pertanyaan yang harus dipisahkan sebelum menyimpulkan --
    apakah hasil negatif disebabkan bias yang terlalu LEMAH, atau oleh struktur
    grid yang memang salah. Bila bias maksimum pun tetap merugi, menyetel
    kekuatan bias tidak akan pernah menolong.
    """
    if not np.isfinite(ema_slope) or not np.isfinite(atr_val) or atr_val < 1e-9:
        return 0.0
    slope_norm = ema_slope / atr_val
    if saturate:
        return float(np.sign(slope_norm))
    dir_strength = float(np.tanh(slope_norm / SLOPE_ATR_SPAN))
    if not np.isfinite(adx_val):
        return 0.0
    adx_conf = float(np.clip((adx_val - ADX_FLOOR) / (ADX_CEIL - ADX_FLOOR), 0.0, 1.0))
    return dir_strength * adx_conf


def allocate_levels(trend_bias: float) -> tuple[int, int]:
    """Petakan bias tren -> (jumlah level BUY, jumlah level SELL). Linier."""
    raw_buy = BASE_LEVELS * (1.0 + BIAS_GAIN * trend_bias)
    raw_sell = BASE_LEVELS * (1.0 - BIAS_GAIN * trend_bias)
    n_buy = int(np.clip(round(raw_buy), MIN_POS_PER_SIDE, MAX_POS_PER_SIDE))
    n_sell = int(np.clip(round(raw_sell), MIN_POS_PER_SIDE, MAX_POS_PER_SIDE))
    return n_buy, n_sell


def align_h4_to_m15(m15: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
    """Sematkan indikator H4 ke tiap bar M15 memakai aturan WAKTU TUTUP.

    Bar H4 boleh dipakai pada bar sinyal M15 hanya bila ia sudah TUTUP saat
    keputusan diambil:  h4_label + 4 jam  <=  m15_label + 15 menit.
    Membandingkan label dengan label (cara hedge_sim.py) membocorkan sampai
    4 jam harga masa depan.
    """
    h4w = h4.copy()
    h4w["h4_close_time"] = h4w.index + H4_DURATION
    h4w = h4w.sort_values("h4_close_time")

    left = pd.DataFrame({"decision_time": m15.index + M15_DURATION}, index=m15.index)
    left = left.sort_values("decision_time")

    merged = pd.merge_asof(
        left.reset_index().rename(columns={"index": "m15_ts", m15.index.name or "index": "m15_ts"}),
        h4w.reset_index()[["h4_close_time", "ema", "atr", "adx", "ema_slope"]],
        left_on="decision_time",
        right_on="h4_close_time",
        direction="backward",
    )
    merged = merged.set_index("m15_ts").sort_index()
    return merged[["ema", "atr", "adx", "ema_slope"]]


def run_year(year: int, m15: pd.DataFrame, h4_aligned: pd.DataFrame,
             center_shift_atr: float = 0.0, saturate_bias: bool = False) -> dict:
    """Jalankan grid berbias untuk satu tahun kalender.

    center_shift_atr = 0  -> varian A: pusat grid terkunci di EMA (jangkar statis)
    center_shift_atr > 0  -> varian B: pusat grid bergeser searah tren
    saturate_bias = True  -> varian C: bias dipaksa maksimum (uji diagnostik)
    """
    mask = m15.index.year == year
    m15_yr = m15[mask]
    h4_yr = h4_aligned[mask]
    if len(m15_yr) < 50:
        return {}

    positions: list[Position] = []
    equity = INITIAL_EQUITY
    peak_equity = INITIAL_EQUITY
    max_dd = 0.0
    daily_equity_open = INITIAL_EQUITY
    current_day = None
    daily_killed = False

    pnl_list: list[float] = []
    n_tp = 0
    bias_samples: list[float] = []
    alloc_buy_samples: list[int] = []
    alloc_sell_samples: list[int] = []

    highs = m15_yr["high"].to_numpy()
    lows = m15_yr["low"].to_numpy()
    opens = m15_yr["open"].to_numpy()
    closes = m15_yr["close"].to_numpy()
    idx = m15_yr.index

    h4_ema = h4_yr["ema"].to_numpy()
    h4_atr = h4_yr["atr"].to_numpy()
    h4_adx = h4_yr["adx"].to_numpy()
    h4_slope = h4_yr["ema_slope"].to_numpy()

    for i in range(len(m15_yr)):
        ts = idx[i]
        day = ts.date()
        if day != current_day:
            current_day = day
            daily_equity_open = equity
            daily_killed = False
        if daily_killed:
            continue

        mid = (highs[i] + lows[i]) / 2.0

        # ── Kill switch drawdown total ────────────────────────────────────────
        if peak_equity > 0 and (peak_equity - equity) / peak_equity * 100.0 > MAX_DD_PCT:
            for p in positions:
                chg = _price_pnl(p.side, p.entry_price, (opens[i] + closes[i]) / 2.0) - SPREAD_USD
                equity += chg
                pnl_list.append(chg)
            positions.clear()
            break

        # ── Circuit breaker harian ────────────────────────────────────────────
        if (daily_equity_open - equity) / daily_equity_open * 100.0 > DAILY_LOSS_PCT:
            daily_killed = True
            for p in positions:
                chg = _price_pnl(p.side, p.entry_price, (opens[i] + closes[i]) / 2.0) - SPREAD_USD
                equity += chg
                pnl_list.append(chg)
            positions.clear()
            continue

        ema_v, atr_v, adx_v, slope_v = h4_ema[i], h4_atr[i], h4_adx[i], h4_slope[i]
        if not np.isfinite(ema_v) or not np.isfinite(atr_v) or atr_v < 1e-6:
            continue

        # ── TP pada posisi terbuka ────────────────────────────────────────────
        still_open = []
        for p in positions:
            if p.is_tp_hit(highs[i], lows[i]):
                chg = _price_pnl(p.side, p.entry_price, p.tp_price) - SPREAD_USD
                equity += chg
                pnl_list.append(chg)
                n_tp += 1
            else:
                still_open.append(p)
        positions = still_open

        # ── Liniarisasi bias arah -> alokasi level per sisi ───────────────────
        trend_bias = compute_trend_bias(slope_v, atr_v, adx_v, saturate=saturate_bias)
        n_buy_allowed, n_sell_allowed = allocate_levels(trend_bias)
        bias_samples.append(trend_bias)
        alloc_buy_samples.append(n_buy_allowed)
        alloc_sell_samples.append(n_sell_allowed)

        grid_step = atr_v * GRID_STEP_ATR
        if grid_step < 1e-3:
            continue

        # TP asimetris: sisi searah tren dilebarkan, sisi lawan tren dipersempit.
        if trend_bias >= 0:
            tp_buy_mult, tp_sell_mult = TP_WITH_TREND_MULT, TP_AGAINST_TREND_MULT
        else:
            tp_buy_mult, tp_sell_mult = TP_AGAINST_TREND_MULT, TP_WITH_TREND_MULT

        n_buy = sum(1 for p in positions if p.side == 1)
        n_sell = sum(1 for p in positions if p.side == -1)

        # Pusat grid: EMA digeser searah tren (varian B) atau tetap (varian A).
        grid_center = ema_v + trend_bias * center_shift_atr * atr_v

        # ── Buka level BUY yang tersentuh ─────────────────────────────────────
        for level in range(1, n_buy_allowed + 1):
            if n_buy >= n_buy_allowed:
                break
            zone = grid_center - level * grid_step
            if lows[i] <= zone and not any(p.side == 1 and p.zone_level == level for p in positions):
                positions.append(Position(
                    side=1, entry_price=zone,
                    tp_price=zone + grid_step * tp_buy_mult, zone_level=level))
                equity -= SPREAD_USD
                n_buy += 1

        # ── Buka level SELL yang tersentuh ────────────────────────────────────
        for level in range(1, n_sell_allowed + 1):
            if n_sell >= n_sell_allowed:
                break
            zone = grid_center + level * grid_step
            if highs[i] >= zone and not any(p.side == -1 and p.zone_level == level for p in positions):
                positions.append(Position(
                    side=-1, entry_price=zone,
                    tp_price=zone - grid_step * tp_sell_mult, zone_level=level))
                equity -= SPREAD_USD
                n_sell += 1

        # ── Lacak drawdown termasuk floating ──────────────────────────────────
        total_equity = equity + sum(p.pnl(mid) for p in positions)
        if total_equity > peak_equity:
            peak_equity = total_equity
        if peak_equity > 0:
            dd = (peak_equity - total_equity) / peak_equity * 100.0
            if dd > max_dd:
                max_dd = dd

    # ── Tutup sisa posisi di akhir tahun ──────────────────────────────────────
    last_price = float(closes[-1])
    for p in positions:
        chg = _price_pnl(p.side, p.entry_price, last_price) - SPREAD_USD
        equity += chg
        pnl_list.append(chg)

    final_return = (equity - INITIAL_EQUITY) / INITIAL_EQUITY * 100.0
    n_all = len(pnl_list)
    win_rate = n_tp / n_all * 100.0 if n_all else 0.0
    pos_pnl = sum(x for x in pnl_list if x > 0)
    neg_pnl = abs(sum(x for x in pnl_list if x < 0))
    pf = pos_pnl / neg_pnl if neg_pnl > 0 else (float("inf") if pos_pnl > 0 else 0.0)

    return {
        "year": year,
        "n_trades": n_all,
        "return_pct": round(final_return, 2),
        "max_dd_pct": round(max_dd, 2),
        "win_rate_pct": round(win_rate, 1),
        "profit_factor": round(pf, 3) if np.isfinite(pf) else None,
        "n_tp": n_tp,
        "mean_trend_bias": round(float(np.mean(bias_samples)), 3) if bias_samples else 0.0,
        "mean_alloc_buy": round(float(np.mean(alloc_buy_samples)), 2) if alloc_buy_samples else 0.0,
        "mean_alloc_sell": round(float(np.mean(alloc_sell_samples)), 2) if alloc_sell_samples else 0.0,
    }


def load_and_prepare() -> tuple[pd.DataFrame, pd.DataFrame]:
    print("Memuat data ...", flush=True)
    m15 = pd.read_csv(M15_FILE, parse_dates=["datetime"], index_col="datetime")
    h4 = pd.read_csv(H4_FILE, parse_dates=["datetime"], index_col="datetime")

    print("Menghitung indikator H4 ...", flush=True)
    h4["ema"] = ema_series(h4["close"], EMA_PERIOD)
    h4["atr"] = atr(h4, ATR_PERIOD)
    h4["adx"] = adx(h4, ADX_PERIOD)
    h4["ema_slope"] = h4["ema"].diff(EMA_SLOPE_BARS)
    h4 = h4.dropna(subset=["ema", "atr", "adx", "ema_slope"])
    h4 = h4.iloc[H4_WARMUP:]

    print("Menyelaraskan H4 -> M15 menurut WAKTU TUTUP bar ...", flush=True)
    h4_aligned = align_h4_to_m15(m15, h4)
    return m15, h4_aligned


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    m15, h4_aligned = load_and_prepare()

    baseline: dict[int, float] = {}
    bl_path = REPORTS / "ext_regime_test.csv"
    if bl_path.exists():
        bl_df = pd.read_csv(bl_path)
        for _, r in bl_df.iterrows():
            baseline[int(r["periode"])] = float(r["return_pct"])

    hedge_sym: dict[int, float] = {}
    hs_path = REPORTS / "hedge_sim_results.csv"
    if hs_path.exists():
        hs_df = pd.read_csv(hs_path)
        for _, r in hs_df.iterrows():
            hedge_sym[int(r["year"])] = float(r["return_pct"])

    years = [y for y in sorted(m15.index.year.unique()) if y >= 2009]

    def agregat(rows: list[dict]) -> dict:
        d = pd.DataFrame(rows)
        d = d[d["year"] != 2026]
        kum = 1.0
        for x in d["return_pct"]:
            kum *= (1.0 + x / 100.0)
        return {
            "mean_ret": float(d["return_pct"].mean()),
            "n_pos": int((d["return_pct"] > 0).sum()),
            "n_years": len(d),
            "pf_mean": float(d["profit_factor"].dropna().mean()),
            "kum_pct": (kum - 1.0) * 100.0,
            "dd_worst": float(d["max_dd_pct"].max()),
        }

    varian = [
        ("A", "pusat grid TETAP di EMA (jangkar statis)", 0.0, False),
        ("B", f"pusat grid BERGESER searah tren ({GRID_CENTER_SHIFT_ATR}xATR)",
         GRID_CENTER_SHIFT_ATR, False),
        ("C", "DIAGNOSTIK: bias MAKSIMUM (saturasi penuh) + pusat bergeser",
         GRID_CENTER_SHIFT_ATR, True),
    ]

    semua: dict[str, list[dict]] = {}
    agg: dict[str, dict] = {}

    for kode, judul, shift, sat in varian:
        print("\n" + "=" * 92)
        print(f"VARIAN {kode} — {judul}")
        print(f"BASE_LEVELS={BASE_LEVELS}, BIAS_GAIN={BIAS_GAIN}, "
              f"TP searah={TP_WITH_TREND_MULT}x / lawan={TP_AGAINST_TREND_MULT}x step")
        print("=" * 92)
        print(f"{'Tahun':>6} {'Return':>9} {'MaxDD':>8} {'WinRt':>7} {'PF':>7} "
              f"{'bias':>7} {'aloc B/S':>10} {'veto':>9}")
        print("-" * 92)

        rows = []
        for year in years:
            r = run_year(year, m15, h4_aligned, center_shift_atr=shift,
                         saturate_bias=sat)
            if not r:
                continue
            r["varian"] = kode
            rows.append(r)
            bl = baseline.get(year)
            bl_s = f"{bl:>+8.2f}%" if bl is not None else "        ?"
            pf_s = f"{r['profit_factor']:.3f}" if r["profit_factor"] is not None else "  inf"
            alloc = f"{r['mean_alloc_buy']:.1f}/{r['mean_alloc_sell']:.1f}"
            print(f"{year:>6} {r['return_pct']:>+8.2f}% {r['max_dd_pct']:>7.2f}% "
                  f"{r['win_rate_pct']:>6.1f}% {pf_s:>7} {r['mean_trend_bias']:>+7.3f} "
                  f"{alloc:>10} {bl_s}", flush=True)

        if not rows:
            print("Tidak ada hasil.")
            return 1
        semua[kode] = rows
        agg[kode] = agregat(rows)

    a, b, c = agg["A"], agg["B"], agg["C"]

    print("\n" + "=" * 92)
    print("AGREGAT 2009-2025 — LIMA DESAIN PADA DATA YANG SAMA")
    print("=" * 92)
    print(f"{'Metrik':<23} {'A: jangkar':>12} {'B: bergeser':>13} {'C: bias maks':>14} "
          f"{'simetris':>11} {'veto_only':>11}")
    print("-" * 92)
    print(f"{'Return rata-rata':<23} {a['mean_ret']:>+11.2f}% {b['mean_ret']:>+12.2f}% "
          f"{c['mean_ret']:>+13.2f}% {-2.66:>10.2f}% {-3.98:>10.2f}%")
    pos_a = "{}/{}".format(a["n_pos"], a["n_years"])
    pos_b = "{}/{}".format(b["n_pos"], b["n_years"])
    pos_c = "{}/{}".format(c["n_pos"], c["n_years"])
    print(f"{'Tahun positif':<23} {pos_a:>12} {pos_b:>13} {pos_c:>14} "
          f"{'3/17':>11} {'5/17':>11}")
    print(f"{'Profit factor rata-rata':<23} {a['pf_mean']:>12.3f} {b['pf_mean']:>13.3f} "
          f"{c['pf_mean']:>14.3f} {0.943:>11.3f} {0.961:>11.3f}")
    print(f"{'Return kumulatif':<23} {a['kum_pct']:>+11.1f}% {b['kum_pct']:>+12.1f}% "
          f"{c['kum_pct']:>+13.1f}% {-37.6:>10.1f}% {-55.0:>10.1f}%")
    print(f"{'Max DD terburuk':<23} {a['dd_worst']:>11.2f}% {b['dd_worst']:>12.2f}% "
          f"{c['dd_worst']:>13.2f}% {10.61:>10.2f}% {37.22:>10.2f}%")

    print("\nCATATAN: kolom 'simetris' (hedge_sim.py, trial 41) dihitung DENGAN bug look-ahead")
    print("bar H4 (label lawan label), jadi ia batas ATAS dan bukan pembanding setara.")
    print("Varian A, B, dan C memakai aturan waktu tutup bar yang benar.")

    print("\n" + "-" * 92)
    print("JAWABAN PERTANYAAN DIAGNOSTIK: bias terlalu lemah, atau struktur salah?")
    print("-" * 92)
    print(f"  Bias lemah (A/B, |bias| rata-rata < 0,25) : {b['mean_ret']:+.2f}%/th, "
          f"PF {b['pf_mean']:.3f}")
    print(f"  Bias MAKSIMUM (C, |bias| = 1,0 selalu)    : {c['mean_ret']:+.2f}%/th, "
          f"PF {c['pf_mean']:.3f}")
    if c["mean_ret"] <= 0 and c["pf_mean"] <= 1.0:
        print("\n  -> Bias maksimum pun tetap merugi. Penyebabnya BUKAN kekuatan bias,")
        print("     melainkan STRUKTUR grid itu sendiri. Menyetel kekuatan bias, span")
        print("     tanh, atau ambang ADX tidak akan pernah membalik tandanya.")
    else:
        print("\n  -> Bias maksimum membalik tanda. Kekuatan bias adalah parameter yang")
        print("     menentukan; perlu kalibrasi walk-forward, bukan pilihan sembarang.")

    out = REPORTS / "biased_grid_results.csv"
    pd.DataFrame(semua["A"] + semua["B"] + semua["C"]).to_csv(out, index=False)
    print(f"\nHasil disimpan ke {out}")

    # ── Catat trial: B dan C (A sudah tercatat pada eksekusi sebelumnya) ───────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    cumulative_before = int(existing[-1]["cumulative"]) if existing else 0
    sudah_b = any("Varian B" in r.get("description", "") for r in existing)
    baru = [] if sudah_b else [("B", b, "Varian B: pusat grid bergeser searah tren "
                                        f"({GRID_CENTER_SHIFT_ATR}xATR x trend_bias)")]
    baru.append(("C", c, "Varian C DIAGNOSTIK: bias arah disaturasi penuh (+-1) "
                         "untuk memisahkan 'bias lemah' dari 'struktur salah'"))

    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        for kode, m, desc in baru:
            cumulative_before += 1
            w.writerow({
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "script": "scripts/biased_grid_sim.py",
                "description": desc,
                "n_configs": 1,
                "cumulative": cumulative_before,
                "notes": (f"Varian {kode}: mean {m['mean_ret']:+.2f}%/th, PF {m['pf_mean']:.3f}, "
                          f"{m['n_pos']}/{m['n_years']} tahun positif, "
                          f"kumulatif {m['kum_pct']:+.1f}%, max DD {m['dd_worst']:.2f}%."),
            })
    print(f"Trial dicatat: {len(baru)} konfigurasi baru, kumulatif {cumulative_before}")
    print("=" * 92)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
