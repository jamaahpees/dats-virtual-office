"""FX carry — memungut selisih suku bunga, BUKAN menebak arah.

HIPOTESIS INI SUDAH DIPRA-REGISTRASI di BUKU_PUTIH.md ("PRA-REGISTRASI H-2")
SEBELUM skrip ini dijalankan. Seluruh parameter, konstruksi, dan ketiga ambang
kelulusan ditetapkan di sana lebih dulu. Menyetel apa pun setelah melihat hasil
membatalkan status itu.

MENGAPA INI KATEGORI YANG BERBEDA
----------------------------------
62 trial sebelumnya semuanya menebak ARAH harga dan semuanya gagal — konsisten
lintas rezim (17 tahun) dan lintas aset (10 instrumen). Carry tidak menebak apa
pun. Ia memungut premi risiko yang dibayar pihak lain: kompensasi karena bersedia
menanggung risiko bahwa mata uang berimbal hasil tinggi anjlok.

Dasar empirisnya (forward premium puzzle) sudah ada di literatur sejak 1980-an,
jauh sebelum proyek ini. Jadi ia bukan pola yang ditemukan lewat pencarian pada
data ini — dan itulah bedanya dengan 62 trial sebelumnya.

KONSTRUKSI
----------
    return memegang mata uang X (dalam USD) = perubahan kurs X/USD + bunga X
    USD                                      = bunga USD saja

    Tiap rebalans mingguan:
      peringkatkan 4 mata uang menurut suku bunga bar TERTUTUP kemarin
      LONG peringkat teratas, SHORT peringkat terbawah, bobot sama

Jalankan:
    .venv\\Scripts\\python.exe scripts\\carry_sim.py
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

from bot import analytics as an
from backtest.monte_carlo import permutation_test_total_pnl

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Parameter PRA-REGISTRASI — jangan disetel setelah melihat hasil ─────────
REBALANCE_DAYS = 5        # mingguan, disamakan dengan H-1 agar sebanding
BIAYA_FRAC = 0.0002       # 0,02% per perubahan eksposur, sama dengan uji H-1
TRADING_DAYS = 252
MULAI = "2005-01-01"

# Ambang lulus, dikunci di BUKU_PUTIH.md sebelum dijalankan. Ketiganya wajib.
AMBANG_SHARPE = 0.30
AMBANG_P = 0.05
AMBANG_TAHUN_POSITIF = 0.60

# ── Semesta H-2 (4 mata uang) ───────────────────────────────────────────────
# Suku bunga di sini definisinya TIDAK seragam (Fed Funds efektif vs ECB deposit
# facility vs OECD immediate rate). Itu cacat konstruksi yang diperbaiki di H-3;
# dipertahankan apa adanya di sini supaya hasil H-2 tetap bisa direproduksi persis.
RATE_FILES_G4 = {
    "USD": "fred_dff.csv",
    "EUR": "fred_ecbdfr.csv",
    "JPY": "fred_irstci01jpm156n.csv",
    "GBP": "fred_irstci01gbm156n.csv",
}

# ── Semesta H-3 (G10) ───────────────────────────────────────────────────────
# SATU definisi seragam untuk semua: interbank 3 bulan (OECD). Mencampur definisi
# membuat mata uang yang diukur dengan seri berpremi lebih tinggi naik peringkat
# secara sistematis tanpa alasan ekonomi -- bias yang langsung menyentuh sinyalnya.
RATE_FILES_G10 = {
    "USD": "fred_ir3tib01usm156n.csv", "EUR": "fred_ir3tib01ezm156n.csv",
    "JPY": "fred_ir3tib01jpm156n.csv", "GBP": "fred_ir3tib01gbm156n.csv",
    "AUD": "fred_ir3tib01aum156n.csv", "NZD": "fred_ir3tib01nzm156n.csv",
    "CAD": "fred_ir3tib01cam156n.csv", "CHF": "fred_ir3tib01chm156n.csv",
    "SEK": "fred_ir3tib01sem156n.csv", "NOK": "fred_ir3tib01nom156n.csv",
}

# Kurs. Tanda menyatakan apakah mata uang menguat saat kurs NAIK.
#   EURUSD naik -> EUR menguat  -> tanda +1
#   USDJPY naik -> JPY MELEMAH  -> tanda -1
FX_FILES_G4 = {
    "EUR": ("bars_eurusdx_d1.csv", +1),
    "JPY": ("bars_usdjpyx_d1.csv", -1),
    "GBP": ("bars_gbpusdx_d1.csv", +1),
}
FX_FILES_G10 = {
    **FX_FILES_G4,
    "AUD": ("bars_audusdx_d1.csv", +1),
    "NZD": ("bars_nzdusdx_d1.csv", +1),
    "CAD": ("bars_usdcadx_d1.csv", -1),
    "CHF": ("bars_usdchfx_d1.csv", -1),
    "SEK": ("bars_usdsekx_d1.csv", -1),
    "NOK": ("bars_usdnokx_d1.csv", -1),
}

SEMESTA = {
    # nama: (rate_files, fx_files, n_posisi_per_sisi, mulai, selesai, label)
    "g4": (RATE_FILES_G4, FX_FILES_G4, 1, "2005-01-01", None,
           "H-2 — 4 mata uang, long 1 / short 1"),
    "g10": (RATE_FILES_G10, FX_FILES_G10, 3, "2006-05-15", "2026-01-01",
            "H-3 — G10, long 3 / short 3"),
}


def muat_harian(path: Path, kolom: str) -> pd.Series:
    d = pd.read_csv(path, index_col=0, parse_dates=True)[kolom]
    d.index = pd.to_datetime(d.index, utc=True).normalize()
    return d[~d.index.duplicated(keep="last")].dropna()


def bangun_panel(rate_files: dict, fx_files: dict, mulai: str,
                 selesai: str | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Kembalikan (suku bunga harian %, return memegang mata uang dalam USD)."""
    rates = {}
    for ccy, f in rate_files.items():
        p = DATA / f
        if not p.exists():
            raise FileNotFoundError(f"{p} tidak ada — jalankan scripts/fetch_fred.py")
        rates[ccy] = muat_harian(p, "value")

    fx_ret = {}
    for ccy, (f, tanda) in fx_files.items():
        p = DATA / f
        if not p.exists():
            raise FileNotFoundError(f"{p} tidak ada — jalankan scripts/fetch_yahoo.py")
        px = muat_harian(p, "close")
        px = px[px > 0]
        fx_ret[ccy] = px.pct_change() * tanda
    fx_ret["USD"] = pd.Series(0.0, index=fx_ret["EUR"].index)  # USD adalah numeraire

    # Kalender bersama: hari di mana SEMUA kurs ada.
    idx = None
    for s in fx_ret.values():
        idx = s.index if idx is None else idx.intersection(s.index)
    idx = idx.sort_values()
    idx = idx[idx >= pd.Timestamp(mulai, tz="UTC")]
    if selesai:
        idx = idx[idx <= pd.Timestamp(selesai, tz="UTC")]

    # Suku bunga bulanan (JPY, GBP) di-forward-fill ke harian. Suku bunga kebijakan
    # bergerak lambat sehingga ini tidak menyembunyikan informasi -- tapi tetap asumsi.
    R = pd.DataFrame({c: s.reindex(idx, method="ffill") for c, s in rates.items()})
    F = pd.DataFrame({c: s.reindex(idx) for c, s in fx_ret.items()}).fillna(0.0)

    layak = R.notna().all(axis=1)
    return R[layak], F[layak]


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="FX carry, pra-registrasi H-2 / H-3")
    ap.add_argument("--universe", default="g10", choices=list(SEMESTA))
    args = ap.parse_args()

    rate_files, fx_files, n_sisi, mulai, selesai, label = SEMESTA[args.universe]

    REPORTS.mkdir(exist_ok=True)
    print("=" * 86)
    print(f"FX CARRY — {label}")
    print("Hipotesis pra-registrasi di BUKU_PUTIH.md, dikunci sebelum dijalankan")
    print("=" * 86)

    R, F = bangun_panel(rate_files, fx_files, mulai, selesai)
    ccys = list(R.columns)
    print(f"Periode  : {R.index[0].date()} s.d. {R.index[-1].date()} "
          f"({len(R):,} hari, {len(R)/TRADING_DAYS:.1f} tahun)")
    print(f"Semesta  : {len(ccys)} mata uang — {', '.join(ccys)}")
    print(f"Posisi   : long {n_sisi} tertinggi / short {n_sisi} terendah")
    print(f"Rebalans : tiap {REBALANCE_DAYS} hari | biaya {BIAYA_FRAC:.2%} per perubahan")
    print("\nSuku bunga rata-rata sepanjang periode (%):")
    for c in sorted(ccys, key=lambda x: -R[x].mean()):
        print(f"  {c}: {R[c].mean():5.2f}   (min {R[c].min():6.2f}, maks {R[c].max():5.2f})")

    # ── Sinyal: peringkat suku bunga dari bar TERTUTUP kemarin ────────────────
    R_lag = R.shift(1)

    # BUG YANG DIPERBAIKI 2026-09-07 — versi lama menjalankan strategi yang BERBEDA
    # dari yang dipra-registrasikan.
    #
    # Versi lama:  bobot.replace(0.0, np.nan).ffill()
    # NOL adalah bobot yang DISENGAJA untuk mata uang peringkat tengah — ia berarti
    # "jangan pegang", bukan "tidak ada data". Mengubahnya menjadi NaN lalu ffill
    # mengembalikan bobot ekstrem terakhir tiap mata uang, sehingga posisi TIDAK
    # PERNAH DITUTUP saat sebuah mata uang keluar dari tertile.
    #
    # Akibatnya terukur: eksposur bruto 3,77 (H-2) dan 3,16 (H-3) padahal
    # pra-registrasi menetapkan 2,0 tetap. Sharpe yang dilaporkan karenanya salah:
    # H-2 0,266 -> 0,135 dan H-3 0,299 -> 0,149 setelah diperbaiki. Verdict kedua
    # hipotesis tetap GAGAL, tetapi klaim "H-3 meleset 0,001 dari ambang" adalah
    # artefak bug ini — meleset sebenarnya 0,151.
    #
    # Perbaikannya: baris NON-rebalans diberi NaN SELURUHNYA, lalu di-ffill sebagai
    # satu vektor utuh. Dengan begitu nol yang disengaja ikut terbawa, dan rebalans
    # yang dilewati (data kurang) mempertahankan posisi lama alih-alih memaksa flat.
    bobot = pd.DataFrame(np.nan, index=R.index, columns=ccys)
    hari_rebal = R.index[::REBALANCE_DAYS]
    for t in hari_rebal:
        baris = R_lag.loc[t].dropna()
        if len(baris) < 2 * n_sisi:
            continue                      # baris tetap NaN -> ffill posisi sebelumnya
        urut = baris.sort_values(ascending=False)
        w = pd.Series(0.0, index=ccys)    # nol = sengaja tidak dipegang
        w[urut.index[:n_sisi]] = 1.0 / n_sisi
        w[urut.index[-n_sisi:]] = -1.0 / n_sisi
        bobot.loc[t] = w
    bobot = bobot.ffill().fillna(0.0)
    # Bar pertama tiap posisi belum boleh menghasilkan return -> geser sekali lagi.
    bobot = bobot.shift(1).fillna(0.0)

    # ── Return: perubahan kurs + bunga harian yang diperoleh ─────────────────
    bunga_harian = R / 100.0 / TRADING_DAYS
    total_ret_ccy = F + bunga_harian

    # ── Pemeriksaan eksposur — menangkap bug propagasi bobot ─────────────────
    # Pra-registrasi menetapkan eksposur bruto TETAP 2,0 (n_sisi long + n_sisi
    # short, masing-masing berbobot 1/n_sisi). Bila angka ini menyimpang, berarti
    # posisi tidak ditutup sebagaimana mestinya — persis bug yang lolos di H-2/H-3
    # dan membuat Sharpe terlaporkan hampir dua kali lipat.
    bruto = bobot.abs().sum(axis=1)
    aktif = bruto[bruto > 0]
    print(f"\nPemeriksaan eksposur (pra-registrasi: bruto tetap 2,0):")
    print(f"  bruto rata-rata      : {aktif.mean():.3f}")
    print(f"  bruto maks           : {aktif.max():.3f}")
    print(f"  hari bruto > 2,01    : {(aktif > 2.01).mean()*100:.1f}%")
    print(f"  mata uang dipegang   : {(bobot.abs() > 1e-9).sum(axis=1).mean():.2f} "
          f"dari {len(ccys)}  (seharusnya {2*n_sisi})")
    if aktif.max() > 2.01:
        print("  ⚠  MENYIMPANG dari spesifikasi — periksa propagasi bobot.")

    kotor = (bobot * total_ret_ccy).sum(axis=1)
    turnover = bobot.diff().abs().sum(axis=1).fillna(0.0)
    biaya = turnover * BIAYA_FRAC
    bersih = kotor - biaya

    equity = (1.0 + bersih).cumprod()
    m = an.summarize_equity(equity)

    print("\n" + "=" * 86)
    print("HASIL")
    print("=" * 86)
    print(f"  Return kumulatif : {m.total_return_pct:+.2f}%")
    print(f"  CAGR             : {m.cagr_pct:+.2f}%")
    print(f"  Sharpe           : {m.sharpe:.3f}")
    print(f"  Sortino          : {m.sortino:.3f}")
    print(f"  Max drawdown     : {m.max_drawdown_pct:.2f}%")
    print(f"  Calmar           : {m.calmar:.3f}")
    print(f"  Turnover/tahun   : {turnover.sum()/(len(R)/TRADING_DAYS):.1f}")
    print(f"  Biaya total      : {biaya.sum()*100:.2f}% dari modal")

    # ── Return per tahun ─────────────────────────────────────────────────────
    per_tahun = equity.resample("1YE").last().pct_change().dropna() * 100.0
    awal = equity[equity.index.year == equity.index[0].year]
    if len(awal) > 1:
        r0 = (awal.iloc[-1] / awal.iloc[0] - 1) * 100.0
        per_tahun = pd.concat([pd.Series([r0], index=[awal.index[-1]]), per_tahun])
    print("\n  Return per tahun (%):")
    baris = ""
    for ts, v in per_tahun.items():
        baris += f"  {ts.year}: {v:+6.1f}"
        if len(baris) > 70:
            print(f"   {baris}")
            baris = ""
    if baris:
        print(f"   {baris}")

    n_pos = int((per_tahun > 0).sum())
    frac_pos = n_pos / len(per_tahun) if len(per_tahun) else 0.0

    # ── Uji permutasi pada return harian bukan-nol ───────────────────────────
    aktif = bersih[bersih != 0.0].to_numpy()
    p_val = 1.0
    if len(aktif) > 10:
        p_val = permutation_test_total_pnl(aktif, n_iter=10_000, seed=42).p_value

    # ── Penilaian terhadap ambang yang dikunci ───────────────────────────────
    print("\n" + "=" * 86)
    print("PENILAIAN — ambang dikunci di BUKU_PUTIH.md SEBELUM dijalankan")
    print("=" * 86)
    c1 = np.isfinite(m.sharpe) and m.sharpe > AMBANG_SHARPE
    c2 = p_val < AMBANG_P
    c3 = frac_pos >= AMBANG_TAHUN_POSITIF
    print(f"  1. Sharpe > {AMBANG_SHARPE}          : "
          f"{'LULUS' if c1 else 'GAGAL'}  (Sharpe = {m.sharpe:.3f})")
    print(f"  2. permutation p < {AMBANG_P}     : "
          f"{'LULUS' if c2 else 'GAGAL'}  (p = {p_val:.4f})")
    print(f"  3. tahun positif >= {AMBANG_TAHUN_POSITIF:.0%}    : "
          f"{'LULUS' if c3 else 'GAGAL'}  ({n_pos}/{len(per_tahun)} = {frac_pos:.0%})")

    lulus = c1 and c2 and c3
    kode = "H-2" if args.universe == "g4" else "H-3"
    print(f"\n  VERDICT {kode}: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")
    if lulus:
        print("\n  Premi carry terukur pada semesta ini. WAJIB sebelum disebut edge:")
        print("    1. Walk-forward jendela terpisah (Fase 4)")
        print("    2. Deflated Sharpe terhadap trial kumulatif (Fase 5)")
        print("    3. JANGAN menyetel parameter -- itu membatalkan pra-registrasi.")
    elif args.universe == "g4":
        print("\n  Sesuai pra-registrasi, hasil ini ditulis apa adanya. Semesta 4 mata")
        print("  uang memang kecil (carry klasik memakai 10-20) dan keterbatasan itu")
        print("  sudah disebut di muka -- ia penjelasan, BUKAN alasan menyetel ulang")
        print("  lalu melaporkan angka yang lebih baik.")
    else:
        print("\n  H-3 adalah kesempatan TERAKHIR untuk carry di proyek ini; itu")
        print("  ditetapkan di pra-registrasinya sendiri. Semesta sudah G10 dengan")
        print("  definisi suku bunga seragam -- spesifikasi baku literatur. Memperbesar")
        print("  semesta lagi setelah kegagalan kedua adalah p-hacking, bukan ilmu.")
        print("  Carry ditutup sebagai kelas desain.")

    # ── Simpan ───────────────────────────────────────────────────────────────
    out = REPORTS / f"carry_results_{args.universe}.csv"
    pd.DataFrame([{
        "return_pct": round(m.total_return_pct, 2), "cagr_pct": round(m.cagr_pct, 2),
        "sharpe": round(m.sharpe, 3), "sortino": round(m.sortino, 3),
        "max_dd_pct": round(m.max_drawdown_pct, 2), "calmar": round(m.calmar, 3),
        "permutation_p": round(p_val, 4), "tahun_positif": n_pos,
        "tahun_total": len(per_tahun), "verdict": "LULUS" if lulus else "GAGAL",
        "n_hari": len(R), "seed": 42,
    }]).to_csv(out, index=False)
    per_tahun.to_csv(REPORTS / f"carry_yearly_{args.universe}.csv",
                     header=["return_pct"])
    print(f"\nHasil disimpan ke {out}")

    # ── Catat trial ──────────────────────────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    # Jalan ulang untuk KOREKSI implementasi tidak menambah trial — hipotesisnya
    # sama, hanya kodenya yang diperbaiki. Tanpa penjaga ini, memperbaiki bug
    # justru menghukum proyek dengan trial tambahan.
    sudah = any(f"PRA-REGISTRASI {kode}" in r.get("description", "") for r in existing)
    n_baru = 0 if sudah else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/carry_sim.py",
            "description": (f"FX carry {len(ccys)} mata uang ({', '.join(ccys)}), "
                            f"long {n_sisi} imbal tertinggi vs short {n_sisi} terendah, "
                            f"rebalans mingguan -- PRA-REGISTRASI {kode}"
                            + (" [KOREKSI: propagasi bobot, nol tidak lagi di-ffill]"
                               if sudah else "")),
            "n_configs": n_baru, "cumulative": kum,
            "notes": (f"{'LULUS' if lulus else 'GAGAL'}. Sharpe {m.sharpe:.3f}, "
                      f"p {p_val:.4f}, tahun positif {n_pos}/{len(per_tahun)}, "
                      f"CAGR {m.cagr_pct:+.2f}%, maxDD {m.max_drawdown_pct:.2f}%."),
        })
    if n_baru:
        print(f"Trial dicatat: 1 konfigurasi (pra-registrasi), kumulatif {kum}")
    else:
        print(f"Trial TIDAK bertambah (koreksi implementasi, hipotesis sama), "
              f"kumulatif tetap {kum}")
    print("=" * 86)
    return 0 if lulus else 1


if __name__ == "__main__":
    raise SystemExit(main())
