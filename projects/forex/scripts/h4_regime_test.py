"""Uji ketahanan lintas rezim versi H4 — backlog RENCANA.md 5.1 #1.

KENAPA ADA. Seluruh data M15 broker ini hanya mencakup satu fase bull emas
(2024–2026). Karena itu pertanyaan "apakah logikanya bertahan saat pasar
menyamping atau turun?" tidak bisa dijawab dengan data M15, dan itu batasan yang
tidak bisa diperbaiki dengan kode. Berkas `data/bars_h4.csv` mundur jauh lebih
lama dan memuat 2018 (turun lalu naik) serta 2021–2022 (menyamping/koreksi),
sehingga bisa menjawabnya — tapi untuk STRATEGI YANG BERBEDA.

APA YANG BOLEH DAN TIDAK BOLEH DISIMPULKAN. Sinyal di sini dihitung pada bar H4
dengan filter D1, bukan M15 dengan filter H4. Parameternya sama (EMA 20/50,
ADX 20, ATR 14, SL 2xATR, TP 2R) tetapi horizonnya 16 kali lebih panjang, jadi
angka yang keluar TIDAK boleh diklaim sebagai hasil desain M15. Nilainya hanya
pada satu pertanyaan: apakah logika inti — ikuti tren timeframe sinyal selama
timeframe atasnya searah dan ADX cukup — bertahan sama sekali di rezim selain
bull, atau runtuh begitu tren hilang.

TIGA KEPUTUSAN YANG MENENTUKAN HASIL

1. **Bagian awal berkas dibuang dari kerangka sinyal.** Meski ada di berkas H4,
   bar 2014–2016 berjarak 24 jam (bukan 4 jam) dan kolom `spread`-nya nol — itu
   bar HARIAN tanpa data biaya, dan 2017 masih 24% bar tanpa spread. Mencampurnya
   berarti menguji dua timeframe sekaligus dengan biaya nol di sebagian besarnya.

   Batasnya dicari dari data, bukan ditulis tangan: tahun paling awal yang jarak
   antar-barnya sama dengan timeframe berkas DAN yang seluruh tahun sesudahnya
   juga demikian, dengan bar tanpa spread di bawah `MAKS_SPREAD_NOL_PCT`.

   Kriteria "spread tidak pernah nol lagi setelah titik ini" sempat dipakai dan
   **salah** — beberapa bar rusak yang tersebar (0,1% di 2019/2021/2023) menggeser
   batas ke Feb 2023, membuang 2018–2022, yaitu justru satu-satunya rezim non-bull
   yang membuat uji ini ada. Bar rusak yang tersisa tidak diperdagangkan dengan
   biaya nol: spread-nya diganti median potongan, karena `engine.py` mengalikan
   kolom itu langsung menjadi biaya per bar.

2. **Kerangka D1 tetap diturunkan dari SELURUH berkas**, termasuk bagian harian
   2014–2016. Filter tren butuh 200 bar D1; mengambilnya dari 2014 berarti
   pemanasan sudah selesai jauh sebelum bar sinyal pertama, sehingga tidak ada
   periode uji yang terbuang hanya untuk memanaskan indikator.

3. **Hanya Jalur B (`veto_only`).** Kalender ekonomi baru mulai 2020 dan COT 2021,
   jadi Jalur A tidak bisa diterapkan pada rezim-rezim awal. Menjalankan `gate`
   akan membuat tahun-tahun itu tidak sebanding satu sama lain — persis yang
   ingin diperbandingkan di sini.

4. **Tahun yang tidak bisa di-sizing dikeluarkan dari agregat rezim.** ATR H4 dalam
   dolar tumbuh seiring harga emas: pada 2018 ATR ≈ 4,3 (SL 8,7) tetapi pada 2026
   ATR ≈ 38,9 (SL 77,8). Dengan risiko 0,5% dari ekuitas ~$11.000, lot mentah 2026
   jatuh ke ≈ 0,007 — di bawah `volume_min = 0,01` — sehingga `plan_order`
   mengembalikan `None` hampir di setiap bar dan tahun itu hanya menghasilkan
   1 trade dari 1.084 bar.

   Angka tahun seperti itu mengukur **batas ukuran lot**, bukan perilaku strategi di
   rezimnya, jadi memasukkannya ke rata-rata rezim akan mengencerkan temuan dengan
   artefak. Tahun tersebut tetap dicetak dan tetap masuk CSV — ditandai kolom
   `sizing_layak` — supaya keputusan membuangnya terlihat, bukan tersembunyi.
   Kelayakannya diuji dengan `calculate_lot` yang sama persis dengan yang dipakai
   `plan_order`, bukan dengan menebak dari jumlah trade (yang akan melingkar: tahun
   yang buruk juga sedikit trade-nya).

Rezim TIDAK dipakai strategi. Label rezim di laporan diturunkan dari return
beli-dan-tahan tahun itu sendiri, artinya diketahui setelah tahunnya lewat. Itu
sah karena label hanya membagi LAPORAN; tidak satu pun masuk ke `decision_fn`.

Jalankan:
    .venv/Scripts/python.exe scripts/h4_regime_test.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.quant.indicators import atr as atr_series
from bot.risk import RiskState, calculate_lot
from backtest.engine import infer_bar_duration, lapor_killswitch, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC
from backtest.runner import make_decision_fn

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")

# 250 bar H4 ≈ 6 minggu perdagangan. Minimum teknis hanya 50 bar (ema_slow), tapi
# EMA/ADX/ATR baru stabil setelah beberapa kali periodenya; 250 memberi marjin
# tanpa memakan bagian data yang berarti (total > 14.000 bar).
WARMUP_BARS = 250

# Ambang label rezim, dalam persen return beli-dan-tahan setahun. Dipilih sebelum
# melihat hasil strategi dan TIDAK dipindai — mengubahnya sampai tabelnya enak
# dilihat akan mengubah ini dari deskripsi menjadi pencarian.
REGIME_UP_PCT = 5.0
REGIME_DOWN_PCT = -5.0

MC_ITER = 10_000
SEED = 42

# Sebuah tahun dianggap "punya data spread" bila bar tanpa spread di bawah ambang
# ini. Bukan nol: 0,1% bar rusak yang tersebar adalah cacat data biasa, sedangkan
# menuntut kesempurnaan membuang tahun-tahun rezim yang justru dicari (lihat
# keputusan #1 di docstring modul).
MAKS_SPREAD_NOL_PCT = 1.0


def split_real_h4(h4: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Potongan yang benar-benar berjarak satu timeframe DAN punya data spread.

    Mengembalikan (potongan, penjelasan). Batasnya dicari dari data: tahun paling
    awal yang jarak antar-barnya sama dengan timeframe berkas dan yang seluruh
    tahun sesudahnya juga memenuhi syarat itu. Bar tanpa spread yang tersisa
    diganti median — dibiarkan nol berarti memperdagangkannya tanpa biaya.
    """
    per_tahun: dict[int, tuple[pd.Timedelta, float]] = {}
    for tahun, sub in h4.groupby(h4.index.year):
        jarak = pd.Series(sub.index).diff().dropna().median()
        per_tahun[int(tahun)] = (jarak, float((sub["spread"] <= 0).mean() * 100.0))

    tahun_urut = sorted(per_tahun)
    # Timeframe berkas = jarak yang paling sering muncul sebagai median tahunan.
    # Disimpulkan, bukan ditulis tangan, supaya berkas D1/H1 pun terbaca benar.
    durasi_berkas = pd.Series([per_tahun[t][0] for t in tahun_urut]).mode().iloc[0]

    def layak(t: int) -> bool:
        jarak, nol_pct = per_tahun[t]
        return jarak == durasi_berkas and nol_pct < MAKS_SPREAD_NOL_PCT

    mulai_tahun = next(
        (t for i, t in enumerate(tahun_urut) if all(layak(u) for u in tahun_urut[i:])),
        None,
    )
    if mulai_tahun is None:
        raise ValueError(
            "tidak ada rentang tahun yang berjarak seragam dengan data spread memadai"
        )

    potongan = h4[h4.index.year >= mulai_tahun].copy()
    nol = potongan["spread"] <= 0
    n_nol = int(nol.sum())
    if n_nol:
        potongan.loc[nol, "spread"] = float(potongan.loc[~nol, "spread"].median())

    durasi = infer_bar_duration(potongan.index)
    penjelasan = (
        f"{len(h4) - len(potongan):,} bar sebelum {mulai_tahun} dibuang "
        f"(jarak bukan {durasi_berkas} dan/atau spread nol >= {MAKS_SPREAD_NOL_PCT}% bar); "
        f"sisa {len(potongan):,} bar berjarak {durasi}"
        + (f"; {n_nol} bar tanpa spread diganti median" if n_nol else "")
    )
    return potongan, penjelasan


def to_daily(h4: pd.DataFrame) -> pd.DataFrame:
    """Bar D1 dari bar H4. Label di waktu BUKA, sama seperti konvensi MT5 —
    `run_backtest` sendiri yang menyaring menurut waktu TUTUP."""
    d1 = h4.resample("1D").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    return d1.dropna()


def label_regime(bh_pct: float) -> str:
    if bh_pct > REGIME_UP_PCT:
        return "naik"
    if bh_pct < REGIME_DOWN_PCT:
        return "turun"
    return "menyamping"


def sizing_layak_per_tahun(
    sinyal: pd.DataFrame, ekuitas: pd.Series, cfg
) -> dict[int, bool]:
    """Tahun mana yang lot-nya masih bisa dibentuk pada risiko & ekuitas berlaku.

    Memakai `calculate_lot` yang sama dengan `plan_order`, jadi jawabannya persis
    aturan yang menolak entry di backtest — bukan perkiraan terpisah yang bisa
    menyimpang diam-diam. ATR memakai median tahun itu (kokoh terhadap lonjakan)
    dan ekuitas memakai nilai di awal tahun, sehingga jawabannya menggambarkan
    kondisi tipikal tahun tersebut, bukan satu bar ekstrem.
    """
    a = atr_series(sinyal, cfg.technical.atr_period)
    hasil: dict[int, bool] = {}
    for tahun, sub in sinyal.groupby(sinyal.index.year):
        atr_median = float(a.loc[sub.index].median())
        eq_tahun = ekuitas[ekuitas.index.year == tahun]
        eq0 = float(eq_tahun.iloc[0]) if len(eq_tahun) else INITIAL_EQUITY
        if not np.isfinite(atr_median) or atr_median <= 0:
            hasil[int(tahun)] = False
            continue
        lot, _ = calculate_lot(eq0, atr_median * cfg.risk.sl_atr_mult, SPEC, cfg.risk)
        hasil[int(tahun)] = lot > 0
    return hasil


def metrics_for_slice(
    equity: pd.Series, trades: list, harga: pd.Series
) -> dict | None:
    """Metrik satu potongan waktu, memakai ekuitas AWAL potongan sebagai basis.

    Return dihitung relatif terhadap ekuitas di awal potongan, bukan terhadap
    modal awal — kalau tidak, tahun yang datang belakangan otomatis terlihat lebih
    besar hanya karena ekuitasnya sudah tumbuh.
    """
    if len(equity) < 2 or len(harga) < 2:
        return None

    eq0 = float(equity.iloc[0])
    eq1 = float(equity.iloc[-1])
    puncak = equity.cummax()
    max_dd = float(((puncak - equity) / puncak).max() * 100.0)

    harian = equity.resample("1D").last().dropna().pct_change().dropna()
    sharpe = (
        float(harian.mean() / harian.std(ddof=1) * np.sqrt(252))
        if len(harian) > 1 and harian.std(ddof=1) > 0
        else float("nan")
    )

    pnls = np.array([t.net_pnl for t in trades], dtype=float)
    menang = pnls[pnls > 0]
    kalah = pnls[pnls <= 0]
    gross_win = float(menang.sum()) if len(menang) else 0.0
    gross_loss = float(-kalah.sum()) if len(kalah) else 0.0

    bh_pct = (float(harga.iloc[-1]) / float(harga.iloc[0]) - 1.0) * 100.0

    return {
        "n_trades": len(pnls),
        "return_pct": round((eq1 / eq0 - 1.0) * 100.0, 2),
        "max_dd_pct": round(max_dd, 2),
        "win_rate_pct": round(len(menang) / len(pnls) * 100.0, 1) if len(pnls) else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "sharpe": round(sharpe, 2) if np.isfinite(sharpe) else None,
        "buy_hold_pct": round(bh_pct, 2),
        "rezim": label_regime(bh_pct),
    }


def main() -> int:
    print("=" * 78)
    print("UJI KETAHANAN LINTAS REZIM — VERSI H4 (sinyal H4, filter D1, Jalur B saja)")
    print("HASILNYA TIDAK BERLAKU UNTUK DESAIN M15 — lihat docstring skrip ini.")
    print("=" * 78)

    h4_penuh = pd.read_csv(DATA_DIR / "bars_h4.csv", index_col=0, parse_dates=True)
    sinyal, penjelasan = split_real_h4(h4_penuh)
    d1 = to_daily(h4_penuh)

    print(f"\nBerkas H4     : {len(h4_penuh):,} bar ({h4_penuh.index[0]} s.d. {h4_penuh.index[-1]})")
    print(f"Kerangka sinyal: {penjelasan}")
    print(f"               {sinyal.index[0]} s.d. {sinyal.index[-1]} "
          f"({(sinyal.index[-1] - sinyal.index[0]).days / 365.25:.2f} tahun)")
    print(f"Kerangka D1    : {len(d1):,} bar sejak {d1.index[0]} (termasuk bagian harian 2014-2016)")

    cfg = replace(CONFIG, decision=replace(CONFIG.decision, mode="veto_only"))
    # Limit risiko dimatikan selama mengukur (BUKU_PUTIH.md 7.2.2). Di uji lintas
    # rezim alasannya paling tajam: kill switch adalah keadaan menyerap, jadi satu
    # tahun buruk di awal akan membuat SEMUA tahun sesudahnya nol trade — persis
    # tahun-tahun yang ingin diuji. Yang terukur akan jadi "kapan berhenti", bukan
    # "bagaimana perilakunya di rezim berbeda".
    kill_pct = cfg.risk.max_dd_killswitch_pct
    cfg = replace(cfg, risk=replace(
        cfg.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))
    kalender_kosong = pd.DataFrame(columns=["released_at", "event_id", "event_name", "z"])
    decision_fn = make_decision_fn(calendar=kalender_kosong, betas={}, cfg=cfg)

    hari0 = sinyal.index[WARMUP_BARS].strftime("%Y-%m-%d")
    state = RiskState(day=hari0, equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)

    print("\nMenjalankan backtest H4 (satu jalan, tanpa optimasi parameter)...")
    hasil = run_backtest(
        m15=sinyal, h4=d1, decision_fn=decision_fn, risk_state=state,
        symbol_spec=SPEC, cost_model=COST, warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY, from_risk_cfg=cfg.risk,
    )

    ringkas = hasil.summary()
    print("\nSeluruh periode:")
    for k, v in ringkas.items():
        print(f"  {k:20s}: {v}")

    ekuitas = hasil.equity_curve
    print("\nOverlay operasional (limit tidak aktif saat mengukur di atas):")
    lapor_killswitch(ekuitas, kill_pct)

    tertutup = hasil.closed_trades
    harga = sinyal["close"].loc[ekuitas.index[0]:]

    # ── Per tahun kalender ────────────────────────────────────────────────────
    # Tahun kalender dipilih justru karena tidak ada satu pun parameter yang bisa
    # digeser di dalamnya. Membagi menurut ambang tren akan menambah knob yang
    # bisa dipindai sampai hasilnya bagus.
    layak = sizing_layak_per_tahun(sinyal, ekuitas, cfg)

    baris: list[dict] = []
    for tahun, eq_tahun in ekuitas.groupby(ekuitas.index.year):
        trades_tahun = [t for t in tertutup if t.exit_time.year == tahun]
        harga_tahun = harga[harga.index.year == tahun]
        m = metrics_for_slice(eq_tahun, trades_tahun, harga_tahun)
        if m is None:
            continue
        baris.append({
            "periode": str(tahun), **m, "sizing_layak": layak.get(int(tahun), True)
        })

    df = pd.DataFrame(baris)
    print("\n" + "-" * 78)
    print("PER TAHUN KALENDER")
    print(df.to_string(index=False))

    dibuang = df[~df["sizing_layak"]]
    if not dibuang.empty:
        print("\n  Tahun dengan sizing_layak=False DIKELUARKAN dari agregat rezim:")
        for _, r in dibuang.iterrows():
            print(f"    {r['periode']}: lot mentah < volume_min={SPEC.volume_min} pada ATR "
                  f"tipikal tahun itu -> hampir setiap entry ditolak plan_order "
                  f"({r['n_trades']} trade). Angkanya mengukur batas lot, bukan rezim.")

    # ── Agregat per rezim ─────────────────────────────────────────────────────
    print("\n" + "-" * 78)
    print("AGREGAT PER REZIM (label dari return beli-dan-tahan tahun itu sendiri)")
    dinilai = df[df["sizing_layak"]]
    agg_rows = []
    for rezim in ("naik", "menyamping", "turun"):
        bagian = dinilai[dinilai["rezim"] == rezim]
        if bagian.empty:
            print(f"  {rezim:12s}: tidak ada tahun berlabel ini")
            continue
        agg = {
            "periode": f"REZIM {rezim}",
            "n_trades": int(bagian["n_trades"].sum()),
            "return_pct": round(float(bagian["return_pct"].mean()), 2),
            "max_dd_pct": round(float(bagian["max_dd_pct"].max()), 2),
            "win_rate_pct": round(float(bagian["win_rate_pct"].mean()), 1),
            "profit_factor": round(float(bagian["profit_factor"].mean()), 2)
            if bagian["profit_factor"].notna().all() else None,
            "sharpe": round(float(bagian["sharpe"].mean()), 2),
            "buy_hold_pct": round(float(bagian["buy_hold_pct"].mean()), 2),
            "rezim": rezim,
            "sizing_layak": True,
        }
        agg_rows.append(agg)
        print(f"  {rezim:12s}: {len(bagian)} tahun, return rata-rata {agg['return_pct']:+.2f}%/th "
              f"(beli-tahan {agg['buy_hold_pct']:+.2f}%/th), maxDD terburuk {agg['max_dd_pct']:.2f}%, "
              f"Sharpe rata-rata {agg['sharpe']:.2f}")

    # ── Monte Carlo seluruh periode ───────────────────────────────────────────
    pnls = np.array([t.net_pnl for t in tertutup], dtype=float)
    if len(pnls):
        dd = resample_drawdown_pct(pnls, INITIAL_EQUITY, n_iter=MC_ITER, seed=SEED)
        perm = permutation_test_total_pnl(pnls, n_iter=MC_ITER, seed=SEED)
        print("\n" + "-" * 78)
        print(f"Monte Carlo ({MC_ITER:,} iterasi, seluruh periode):")
        print(f"  max drawdown p95    : {np.percentile(dd, 95):.2f}%")
        print(f"  permutation p-value : {perm.p_value:.4f} "
              f"({'signifikan' if perm.significant else 'TIDAK signifikan'})")
    else:
        perm = None

    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "h4_regime_test.csv"
    pd.concat([df, pd.DataFrame(agg_rows)], ignore_index=True).to_csv(out, index=False)
    print(f"\nDetail disimpan ke {out}")

    catat_trial(df, ringkas, perm)

    print("\n" + "=" * 78)
    print("YANG TETAP TIDAK DIJAWAB UJI INI:")
    print("  - Ini strategi H4, bukan M15. Angka apa pun di atas TIDAK boleh dipakai")
    print("    sebagai bukti untuk desain M15 yang dipakai proyek.")
    print("  - Satu jalan tanpa walk-forward. Parameter tidak dioptimasi di sini, jadi")
    print("    tidak ada overfitting dari proses ini sendiri — tapi juga tidak ada")
    print("    bukti stabilitas parameter.")
    print("  - Jalur A tidak aktif sama sekali (kalender baru mulai 2020).")
    print("=" * 78)
    return 0


def catat_trial(df: pd.DataFrame, ringkas: dict, perm) -> None:
    """Wajib per CLAUDE.md: skrip yang mencoba konfigurasi baru menambah satu baris.

    Append-only lewat csv.writer — round-trip pandas akan menulis ulang seluruh
    berkas dan mengubah tanda kutip baris lama.

    Menjalankan ULANG konfigurasi yang sama dicatat dengan `n_configs = 0` sehingga
    `cumulative` tidak naik. Kumulatif itu dipakai menghitung deflated Sharpe —
    yang dihitungnya adalah berapa banyak konfigurasi PERNAH DICOBA, bukan berapa
    kali skripnya dieksekusi. Menaikkannya karena perbaikan pelaporan akan
    mendiskon Sharpe lebih dalam dari yang sebenarnya pantas.
    """
    path = REPORTS_DIR / "trial_log.csv"
    lama = pd.read_csv(path) if path.exists() else pd.DataFrame()
    sudah_pernah = (
        len(lama) > 0 and (lama["script"] == "scripts/h4_regime_test.py").any()
    )
    n_configs = 0 if sudah_pernah else 1
    kumulatif = int(lama["cumulative"].max()) + n_configs if len(lama) else 1

    dinilai = df[df["sizing_layak"]] if "sizing_layak" in df else df
    per_rezim = ", ".join(
        f"{r}: {dinilai[dinilai['rezim'] == r]['return_pct'].mean():+.1f}%/th"
        for r in ("naik", "menyamping", "turun")
        if not dinilai[dinilai["rezim"] == r].empty
    )
    p_txt = f"{perm.p_value:.4f}" if perm is not None else "n/a"

    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        if not len(lama):
            writer.writerow(["date", "script", "description", "n_configs", "cumulative", "notes"])
        writer.writerow([
            date.today().isoformat(),
            "scripts/h4_regime_test.py",
            "Uji ketahanan lintas rezim versi H4 (sinyal H4 + filter D1, veto_only, "
            "parameter default tanpa optimasi; batas potongan dari jarak bar per tahun)"
            + ("" if n_configs else " - JALAN ULANG, konfigurasi sama"),
            n_configs,
            kumulatif,
            f"{'Satu konfigurasi, tidak ada pencarian parameter' if n_configs else 'Tidak menambah konfigurasi: eksekusi ulang parameter yang sama, hanya pelaporan yang berubah'}. "
            f"Sharpe seluruh periode {ringkas['sharpe']:.2f}, p={p_txt}. Per rezim "
            f"(tahun sizing_layak saja): {per_rezim}. Strategi H4, "
            f"BUKAN desain M15 - tidak boleh diklaim untuk M15.",
        ])
    print(f"Trial dicatat ke {path} (n_configs={n_configs}, kumulatif {kumulatif}).")


if __name__ == "__main__":
    raise SystemExit(main())
