"""Sensitivitas hasil V3 terhadap biaya swap yang BELUM dikonfirmasi.

MENGAPA INI MENDESAK SEKARANG
------------------------------
Broker mengonfirmasi **komisi = 0** (Exness Standard, 2026-09-07). Itu menghapus
satu risiko besar: backtest memang sudah memakai `commission_per_lot=0.0`, jadi
tidak ada angka yang berubah — risikonya hilang, hasilnya tidak membaik.

Tetapi konfirmasi itu tidak menyebut **swap**, dan justru di sinilah taruhannya
bergeser. Selama proyek ini berpusat pada desain M15, swap nyaris tidak penting:
posisi ditutup dalam hitungan jam dan `flat_before_weekend=True`. Desain yang
akhirnya lulus ambang (overlay vol targeting + filter tren, BUKU_PUTIH.md v0.17)
justru kebalikannya — eksposur rata-rata **0,73** yang ditahan bertahun-tahun,
rebalans hanya ~8 kali setahun.

Artinya: **strategi yang berhasil adalah strategi yang paling terpapar swap**,
dan seluruh angkanya dihitung dengan asumsi swap = 0.

Skrip ini TIDAK menambah trial. Ia tidak mencari konfigurasi baru; ia menghitung
ulang satu hasil yang sudah ada di bawah beberapa asumsi biaya, yaitu analisis
sensitivitas — pertanyaan "seberapa rapuh angka ini", bukan "adakah yang lebih baik".

CARA BACA HASILNYA
------------------
Swap dinyatakan sebagai persen notional per hari. Untuk emas long di broker ritel,
rentang yang wajar adalah 0 (swap-free) sampai sekitar -0,02%/hari. Kolom terakhir
menjawab pertanyaan yang sebenarnya: pada tingkat swap berapa V3 berhenti
mengungguli beli-dan-tahan?

Jalankan:
    .venv\\Scripts\\python.exe scripts\\swap_sensitivity.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot import analytics as an

REPORTS = Path("reports")
EQ_FILE = REPORTS / "vol_target_equity.csv"

# Ambang beli-dan-tahan emas 2009-2025, dikunci di BUKU_PUTIH.md pra-registrasi H-1.
BH_RETURN_DD = 8.18
BH_SHARPE = 0.658

# Tingkat swap yang diuji, persen notional per hari (negatif = biaya).
# Dipilih membentang dari swap-free sampai lebih buruk dari tarif ritel biasa,
# supaya titik impasnya terlihat, bukan supaya ada yang tampak bagus.
SWAP_HARIAN_PCT = [0.0, -0.002, -0.005, -0.010, -0.015, -0.020, -0.030]

# Eksposur rata-rata tiap varian, dari reports/vol_target_results.csv (emas).
# Swap dibayar atas notional yang BENAR-BENAR dipegang, bukan atas ekuitas.
EXPOSURE = {"V1 filter tren": 0.65, "V2 vol target": 1.13, "V3 keduanya": 0.73}


def terapkan_swap(equity: pd.Series, exposure_mean: float, swap_pct_harian: float) -> pd.Series:
    """Kurangi kurva ekuitas dengan biaya swap harian atas notional yang dipegang.

    Pendekatannya sengaja sederhana dan sedikit KONSERVATIF: memakai eksposur
    RATA-RATA alih-alih eksposur harian yang sebenarnya. Untuk V1 dan V3 yang
    sering flat, ini membebankan swap juga pada hari-hari tanpa posisi, sehingga
    hasilnya lebih buruk dari kenyataan. Itu arah kesalahan yang benar untuk
    analisis sensitivitas — kita ingin tahu batas bawahnya.
    """
    ret = equity.pct_change().fillna(0.0)
    biaya = abs(swap_pct_harian) / 100.0 * exposure_mean
    return (1.0 + ret - biaya).cumprod()


def main() -> int:
    if not EQ_FILE.exists():
        print(f"GAGAL: {EQ_FILE} tidak ada. Jalankan scripts/vol_target_sim.py dulu.")
        return 1

    eq = pd.read_csv(EQ_FILE, index_col=0, parse_dates=True)
    eq.index = pd.to_datetime(eq.index, utc=True)

    print("=" * 88)
    print("SENSITIVITAS TERHADAP SWAP — apakah hasil V3 bertahan?")
    print("=" * 88)
    print("Komisi: 0 (DIKONFIRMASI broker 2026-09-07, Exness Standard)")
    print("Swap  : BELUM DIKONFIRMASI — inilah yang sedang diuji di sini")
    print()
    print(f"Pembanding beli-dan-tahan emas 2009-2025: "
          f"return/DD {BH_RETURN_DD}, Sharpe {BH_SHARPE}")
    print()

    varian = [c for c in eq.columns if c != "beli-dan-tahan"]

    for nama in varian:
        expo = EXPOSURE.get(nama, 1.0)
        print("-" * 88)
        print(f"{nama}   (eksposur rata-rata {expo:.2f})")
        print("-" * 88)
        print(f"{'swap %/hari':>12} {'≈ %/tahun':>11} {'Return':>10} {'Sharpe':>8} "
              f"{'MaxDD':>8} {'Ret/DD':>8}  vs beli-tahan")

        for swap in SWAP_HARIAN_PCT:
            kurva = terapkan_swap(eq[nama], expo, swap)
            m = an.summarize_equity(kurva)
            tahunan = swap * 252 * expo
            unggul = (m.return_over_dd > BH_RETURN_DD and m.sharpe > BH_SHARPE)
            tanda = "UNGGUL" if unggul else "kalah"
            print(f"{swap:>11.3f}% {tahunan:>10.2f}% {m.total_return_pct:>+9.1f}% "
                  f"{m.sharpe:>8.3f} {m.max_drawdown_pct:>7.2f}% "
                  f"{m.return_over_dd:>8.2f}  {tanda}")
        print()

    # ── Titik impas untuk V3 ─────────────────────────────────────────────────
    print("=" * 88)
    print("TITIK IMPAS — pada tingkat swap berapa V3 berhenti unggul?")
    print("=" * 88)
    nama = "V3 keduanya"
    if nama in eq.columns:
        expo = EXPOSURE[nama]
        impas = None
        for swap in np.arange(0.0, -0.0405, -0.0005):
            m = an.summarize_equity(terapkan_swap(eq[nama], expo, float(swap)))
            if not (m.return_over_dd > BH_RETURN_DD and m.sharpe > BH_SHARPE):
                impas = float(swap)
                break
        if impas is None:
            print("  V3 tetap unggul di seluruh rentang swap yang diuji (sampai -0,04%/hari).")
        else:
            print(f"  V3 berhenti mengungguli beli-dan-tahan pada swap "
                  f"{impas:.4f}%/hari")
            print(f"  ≈ {impas * 252 * expo:.2f}%/tahun atas ekuitas")
            print()
            print("  Bandingkan dengan tarif ritel: swap emas long di broker ritel")
            print("  umumnya berkisar 0 (akun swap-free) sampai sekitar -0,02%/hari.")
            if impas > -0.02:
                print("  -> Titik impas berada DI DALAM rentang tarif yang lazim.")
                print("     Swap bisa membatalkan keunggulan V3 sendirian.")
            else:
                print("  -> Titik impas di LUAR rentang tarif yang lazim;")
                print("     keunggulan V3 kemungkinan bertahan terhadap swap normal.")

    print()
    print("=" * 88)
    print("YANG PERLU DIKONFIRMASI KE BROKER — pertanyaan persisnya")
    print("=" * 88)
    print('  "Untuk XAUUSDm di akun Standard saya: berapa swap long dan swap short')
    print('   per lot per malam? Apakah akun ini swap-free? Dan apakah ada biaya')
    print('   tambahan untuk posisi yang ditahan berbulan-bulan?"')
    print()
    print("  Catatan: symbol_info() terminal melaporkan swap_long = swap_short = 0,0")
    print("  untuk XAUUSDm (verify_fase0.py, 2026-09-05). Itu MENDUKUNG swap-free,")
    print("  tetapi bisa juga spesifik server trial — karenanya tetap perlu")
    print("  dikonfirmasi manusia sebelum dipakai sebagai dasar keputusan.")
    print("=" * 88)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
