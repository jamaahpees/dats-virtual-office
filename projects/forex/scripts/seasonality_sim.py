"""Musiman emas Sep-Nov — SATU hipotesis, bukan pindaian 12 bulan.

HIPOTESIS INI SUDAH DIPRA-REGISTRASI di BUKU_PUTIH.md ("PRA-REGISTRASI H-4")
SEBELUM skrip ini dijalankan.

MENGAPA BUKAN MEMINDAI SELURUH BULAN
-------------------------------------
Data emas 2005-2025 memberi 21 pengamatan per bulan. Memindai 12 bulan pada ambang
5% menghasilkan ~0,6 "temuan" palsu semata-mata karena kebetulan, dan bulan terkuat
hampir selalu tampak signifikan bila tidak dikoreksi.

Proyek ini sudah membayar pelajaran itu: `diagnose_us10y.py` memindai 12 sel,
menemukan satu yang lolos |t| >= 2, dan tidak satu pun diadopsi -- 12 trial habis.
Karena itu di sini hanya SATU jendela yang diuji, ditetapkan dari mekanisme
(permintaan fisik musim festival India) sebelum data disentuh. Biayanya 1 trial.

UJI PLASEBO
-----------
Jendela yang sama diterapkan ke perak, tembaga, minyak, dan S&P 500. Bila mekanismenya
benar permintaan emas India, efeknya harus lebih kuat di EMAS. Bila kuat merata di
semua aset, itu musiman pasar umum dan klaim mekanismenya gugur meski angkanya lolos.
Ini falsifikasi atas satu hipotesis, bukan trial tambahan.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\seasonality_sim.py
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# ─── Parameter PRA-REGISTRASI ────────────────────────────────────────────────
BULAN_JENDELA = (9, 10, 11)      # September-November
TAHUN_MULAI, TAHUN_SELESAI = 2005, 2025

# Ambang dikunci di BUKU_PUTIH.md sebelum dijalankan. Ketiganya wajib.
AMBANG_P = 0.05
AMBANG_FRAC_POSITIF = 0.60
AMBANG_RETURN_PCT = 2.0

UTAMA = ("GC=F emas berjangka", "bars_gcf_d1.csv")
PENDAMPING = ("XAUUSD spot", "bars_xauusd_ext_m15.csv")
PLASEBO = [
    ("SI=F perak", "bars_sif_d1.csv"),
    ("HG=F tembaga", "bars_hgf_d1.csv"),
    ("CL=F minyak", "bars_clf_d1.csv"),
    ("^GSPC S&P 500", "bars_idx_gspc_d1.csv"),
]


def muat_harga(fname: str) -> pd.Series:
    p = DATA / fname
    if not p.exists():
        raise FileNotFoundError(p)
    if "xauusd_ext_m15" in fname:
        d = pd.read_csv(p, parse_dates=["datetime"], index_col="datetime")["close"]
        d = d.resample("1D").last()
    else:
        d = pd.read_csv(p, index_col=0, parse_dates=True)["close"]
    d.index = pd.to_datetime(d.index, utc=True).normalize()
    d = d[~d.index.duplicated(keep="last")].dropna()
    return d[d > 0]


def return_bulanan(px: pd.Series) -> pd.Series:
    """Return BULANAN dalam persen.

    KENAPA BULANAN, BUKAN RETURN JENDELA MENTAH. Versi pertama skrip ini
    membandingkan return 3 bulan (Sep-Nov) dengan return 9 bulan (sisa tahun)
    secara mentah -- perbandingan yang dijamin timpang oleh panjang periodenya
    sendiri, bukan oleh musiman. Cacat itu terlihat jelas di uji plasebo: SELURUH
    aset menghasilkan "efek negatif" yang seragam, persis pola yang dihasilkan
    artefak panjang periode.

    Return bulanan netral terhadap panjang: tiap pengamatan mewakili rentang waktu
    yang sama, sehingga rata-ratanya bisa dibandingkan langsung. Ia juga menaikkan
    daya uji -- 21 tahun memberi ~63 bulan jendela lawan ~189 bulan sisanya, bukan
    21 lawan 21.
    """
    bulanan = px.resample("1ME").last().dropna()
    return bulanan.pct_change().dropna() * 100.0


def analisis(nama: str, fname: str, verbose: bool = True) -> dict:
    px = muat_harga(fname)
    mb = return_bulanan(px)
    mb = mb[(mb.index.year >= TAHUN_MULAI) & (mb.index.year <= TAHUN_SELESAI)]
    if len(mb) < 60:
        return {"nama": nama, "n": len(mb), "cukup": False}

    mask = mb.index.month.isin(BULAN_JENDELA)
    j, s = mb[mask].to_numpy(), mb[~mask].to_numpy()
    if len(j) < 20 or len(s) < 40:
        return {"nama": nama, "n": len(mb), "cukup": False}

    # Welch t-test: tidak mengasumsikan varians kedua kelompok sama.
    t_stat, p_dua_sisi = st.ttest_ind(j, s, equal_var=False)

    # Kriteria "tahun positif" tetap diukur per TAHUN (bukan per bulan), sesuai
    # rumusan pra-registrasi: apakah jendela Sep-Nov secara keseluruhan untung.
    per_tahun = {}
    for t in sorted(set(mb.index.year)):
        w = mb[(mb.index.year == t) & mb.index.month.isin(BULAN_JENDELA)]
        if len(w) == 3:
            per_tahun[t] = (np.prod(1.0 + w.to_numpy() / 100.0) - 1.0) * 100.0
    df = pd.DataFrame({"tahun": list(per_tahun), "jendela": list(per_tahun.values())})
    frac_pos = float((df["jendela"] > 0).mean()) if len(df) else float("nan")

    # Rata-rata jendela 3-bulan yang setara, untuk ambang ekonomi (>2%).
    mean_jendela_3bln = ((1.0 + j.mean() / 100.0) ** 3 - 1.0) * 100.0

    if verbose:
        print(f"\n  {nama}  ({len(j)} bulan jendela vs {len(s)} bulan sisanya, "
              f"{len(df)} tahun)")
        print(f"    Sep-Nov  per bulan {j.mean():+6.3f}%   sd {j.std(ddof=1):5.2f}%")
        print(f"    sisa th  per bulan {s.mean():+6.3f}%   sd {s.std(ddof=1):5.2f}%")
        print(f"    selisih  {j.mean()-s.mean():+6.3f}%/bulan   t = {t_stat:+.3f}   "
              f"p = {p_dua_sisi:.4f}")
        print(f"    setara jendela 3 bulan: {mean_jendela_3bln:+.2f}%   "
              f"tahun positif {int((df['jendela']>0).sum())}/{len(df)} ({frac_pos:.0%})")

    return {
        "nama": nama, "n": len(df), "cukup": True,
        "n_bulan_jendela": len(j), "n_bulan_sisa": len(s),
        "mean_bulan_jendela": float(j.mean()), "mean_bulan_sisa": float(s.mean()),
        "mean_jendela": float(mean_jendela_3bln),
        "sd_bulan_jendela": float(j.std(ddof=1)),
        "selisih": float(j.mean() - s.mean()),
        "t_stat": float(t_stat), "p_value": float(p_dua_sisi),
        "frac_positif": frac_pos, "detail": df,
    }


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 84)
    print("MUSIMAN EMAS Sep-Nov — pra-registrasi H-4 (BUKU_PUTIH.md)")
    print("Satu hipotesis, satu jendela. BUKAN pindaian 12 bulan.")
    print("=" * 84)
    print(f"Jendela : 1 September - 30 November")
    print(f"Periode : {TAHUN_MULAI}-{TAHUN_SELESAI}")
    print(f"Ambang  : p < {AMBANG_P} DAN positif >= {AMBANG_FRAC_POSITIF:.0%} "
          f"DAN rata-rata > {AMBANG_RETURN_PCT}%")

    print("\n" + "-" * 84)
    print("UJI UTAMA")
    print("-" * 84)
    utama = analisis(*UTAMA)
    if not utama.get("cukup"):
        print("GAGAL: data tidak cukup.")
        return 1

    print("\n  Return Sep-Nov per tahun (%):")
    d = utama["detail"]
    baris_cetak = ""
    for _, r in d.iterrows():
        baris_cetak += f"  {int(r['tahun'])}:{r['jendela']:+6.1f}"
        if len(baris_cetak) > 68:
            print(f"   {baris_cetak}")
            baris_cetak = ""
    if baris_cetak:
        print(f"   {baris_cetak}")

    # ── Penilaian terhadap ambang yang dikunci ───────────────────────────────
    c1 = utama["p_value"] < AMBANG_P and utama["selisih"] > 0
    c2 = utama["frac_positif"] >= AMBANG_FRAC_POSITIF
    c3 = utama["mean_jendela"] > AMBANG_RETURN_PCT

    print("\n" + "=" * 84)
    print("PENILAIAN — ambang dikunci SEBELUM data disentuh")
    print("=" * 84)
    print(f"  1. Sep-Nov > sisa tahun, p < {AMBANG_P}  : "
          f"{'LULUS' if c1 else 'GAGAL'}  (selisih {utama['selisih']:+.3f}%/bulan, "
          f"p = {utama['p_value']:.4f})")
    print(f"  2. positif >= {AMBANG_FRAC_POSITIF:.0%}                 : "
          f"{'LULUS' if c2 else 'GAGAL'}  ({utama['frac_positif']:.0%})")
    print(f"  3. rata-rata > {AMBANG_RETURN_PCT}%               : "
          f"{'LULUS' if c3 else 'GAGAL'}  ({utama['mean_jendela']:+.2f}%)")

    lulus = c1 and c2 and c3
    print(f"\n  VERDICT H-4: {'*** LULUS ***' if lulus else '*** GAGAL ***'}")

    # ── Pendamping (bukan validasi independen) ───────────────────────────────
    print("\n" + "-" * 84)
    print("PENDAMPING — periode bertumpang tindih, BUKAN validasi independen")
    print("-" * 84)
    try:
        analisis(*PENDAMPING)
    except FileNotFoundError as e:
        print(f"  dilewati: {e}")

    # ── Plasebo lintas-aset ──────────────────────────────────────────────────
    print("\n" + "-" * 84)
    print("UJI PLASEBO — apakah Sep-Nov khas EMAS, atau musiman pasar umum?")
    print("-" * 84)
    hasil_plasebo = []
    for nama, f in PLASEBO:
        try:
            hasil_plasebo.append(analisis(nama, f))
        except FileNotFoundError as e:
            print(f"  {nama}: dilewati ({e})")

    valid = [h for h in hasil_plasebo if h.get("cukup")]
    if valid:
        n_kuat = sum(1 for h in valid if h["selisih"] > utama["selisih"])
        print(f"\n  Aset plasebo dengan efek Sep-Nov LEBIH KUAT dari emas: "
              f"{n_kuat}/{len(valid)}")
        if n_kuat >= len(valid) / 2:
            print("  -> Efeknya TIDAK khas emas. Cerita permintaan India tidak")
            print("     didukung: pola yang sama muncul di aset tak berhubungan.")
        elif utama["selisih"] > 0:
            print("  -> Efek emas relatif lebih kuat dari aset pembanding,")
            print("     konsisten dengan (tapi tidak membuktikan) mekanismenya.")

    # ── Simpan ───────────────────────────────────────────────────────────────
    rows = []
    for h in [utama] + valid:
        rows.append({k: v for k, v in h.items() if k != "detail"})
    pd.DataFrame(rows).to_csv(REPORTS / "seasonality_results.csv", index=False)
    utama["detail"].to_csv(REPORTS / "seasonality_gold_yearly.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'seasonality_results.csv'}")

    if not lulus:
        print("\n  Sesuai pra-registrasi, hasil ditulis apa adanya. Daya uji rendah")
        print("  (21 observasi) sudah disebut SEBELUM dijalankan, dan itu penjelasan —")
        print("  BUKAN alasan mengganti jendela bulan, memperpanjang periode, atau")
        print("  menambah aset lalu melaporkan angka yang lebih baik.")

    # ── Catat trial ──────────────────────────────────────────────────────────
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    # H-4 sudah tercatat? Versi pertama skrip ini membandingkan return 3 bulan
    # dengan 9 bulan secara mentah -- cacat panjang periode. Koreksinya menguji
    # HIPOTESIS YANG SAMA dengan implementasi yang benar, jadi ia TIDAK menambah
    # trial; hanya baris koreksi yang dicatat agar jejaknya tidak hilang.
    sudah_h4 = any("PRA-REGISTRASI H-4" in r.get("description", "") for r in existing)
    n_baru = 0 if sudah_h4 else 1
    kum = (int(existing[-1]["cumulative"]) if existing else 0) + n_baru
    with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                          "n_configs", "cumulative", "notes"])
        w.writerow({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "script": "scripts/seasonality_sim.py",
            "description": ("Musiman emas jendela Sep-Nov vs sisa tahun (return BULANAN, "
                            "netral panjang periode), GC=F 2005-2025 -- PRA-REGISTRASI H-4"),
            "n_configs": n_baru, "cumulative": kum,
            "notes": (f"{'LULUS' if lulus else 'GAGAL'}. Sep-Nov "
                      f"{utama['mean_bulan_jendela']:+.3f}%/bln vs sisa "
                      f"{utama['mean_bulan_sisa']:+.3f}%/bln, selisih "
                      f"{utama['selisih']:+.3f}%/bln, t={utama['t_stat']:+.3f}, "
                      f"p={utama['p_value']:.4f}, tahun positif "
                      f"{utama['frac_positif']:.0%}, n={utama['n']} tahun."),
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
