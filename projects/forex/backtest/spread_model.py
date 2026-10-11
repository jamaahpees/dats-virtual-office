"""Model spread empiris — mengisi kolom spread pada data yang tidak punya.

MASALAH YANG DISELESAIKAN
-------------------------
`data/bars_xauusd_ext_m15.csv` (2009-2026) dan `data/bars_btcusdt_m15.csv` tidak
punya data spread, sehingga seluruh backtest di atasnya memakai KONSTANTA 0,26.
Konstanta itu menyembunyikan biaya ekor: pada XAUUSDm nyata, spread median 0,160
tetapi maksimumnya 3,352 — **21x median** — dan pelebaran itu terjadi persis saat
rilis berita dan likuiditas tipis, yaitu saat sistem tren paling mungkin masuk.

BUKU_PUTIH.md 2.2.a sudah menetapkan bahwa biaya transaksi selalu dimodelkan.
`backtest/engine.py` mematuhi itu untuk data broker lewat kolom `spread` nyata.
Data eksternal selama ini melanggarnya diam-diam. Modul ini menutup celah itu.

MENGAPA DISTRIBUSI EMPIRIS, BUKAN REGRESI
------------------------------------------
Diukur pada 50.000 bar broker (2024-2026):

    korelasi spread vs volatilitas bar : 0,21 (Pearson) -- lemah
    median spread per desil volatilitas: 160 di SEMUA desil
    rata-rata per desil                : 165 (terendah) -> 215 (tertinggi)
    nilai unik                         : hanya 47
    efek jam UTC                       : praktis nol (188-192 sepanjang hari)

Bentuknya bukan hubungan kontinu melainkan **tangga diskrit**: broker mematok satu
tingkat baku (160 point pada 43% bar) lalu sesekali melompat ke tingkat lain.
Regresi linier akan menghasilkan garis mulus yang tidak pernah menyentuh nilai
yang benar-benar terjadi, dan yang jauh lebih buruk — ia akan menghapus ekornya.

Karena itu pendekatannya: kelompokkan bar kalibrasi menurut desil volatilitas,
simpan seluruh spread yang benar-benar teramati di tiap desil, lalu untuk data
tanpa spread ambil sampel dari kelompok yang volatilitasnya sepadan. Median,
bentuk tangga, dan ekornya ikut terbawa apa adanya.

BATASAN YANG HARUS DISEBUT SETIAP KALI MODEL INI DIPAKAI
---------------------------------------------------------
Kalibrasinya dari 2024-2026. Menerapkannya ke 2009-2025 mengandaikan perilaku
spread broker tidak berubah selama 17 tahun — hampir pasti keliru; spread umumnya
MENYEMPIT seiring waktu, sehingga model ini kemungkinan besar TERLALU OPTIMIS
untuk 2009-2015. Ia perbaikan atas konstanta, bukan pengganti data sungguhan.

Sifatnya juga stokastik: hasil backtest akan berubah bila `seed` berubah. Untuk
laporan yang bisa direproduksi, seed WAJIB ditetapkan dan dicatat.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

__all__ = ["SpreadModel", "relative_range", "calibrate_from_bars"]


def relative_range(df: pd.DataFrame) -> pd.Series:
    """Volatilitas bar sebagai fraksi harga: (high − low) / close.

    Dinormalisasi terhadap harga supaya sebanding lintas instrumen dan lintas
    tingkat harga — emas $900 pada 2009 dan $4.300 pada 2025 tidak boleh masuk
    ke desil berbeda hanya karena angkanya lebih besar (syarat multi-instrumen,
    RENCANA.md §1.3).
    """
    close = df["close"].astype(float).replace(0.0, np.nan)
    return ((df["high"].astype(float) - df["low"].astype(float)) / close).abs()


@dataclass(frozen=True)
class SpreadModel:
    """Distribusi spread empiris, terkondisi pada desil volatilitas bar.

    edges        : batas desil volatilitas relatif (panjang n_bins+1)
    pools        : untuk tiap bin, array spread yang benar-benar teramati di sana
    source       : keterangan asal kalibrasi, ikut tercetak di laporan
    n_calibration: jumlah bar yang dipakai kalibrasi
    """

    edges: np.ndarray
    pools: list[np.ndarray]
    source: str
    n_calibration: int
    point_size: float = 0.001

    # ── Ringkasan untuk pelaporan ────────────────────────────────────────────
    def summary(self) -> dict:
        semua = np.concatenate(self.pools) if self.pools else np.array([])
        if semua.size == 0:
            return {"n_calibration": 0}
        return {
            "n_calibration": self.n_calibration,
            "n_bins": len(self.pools),
            "median_points": float(np.median(semua)),
            "p95_points": float(np.percentile(semua, 95)),
            "p99_points": float(np.percentile(semua, 99)),
            "max_points": float(semua.max()),
            "tail_ratio_p99_median": float(
                np.percentile(semua, 99) / np.median(semua)),
            "tail_ratio_max_median": float(semua.max() / np.median(semua)),
            "source": self.source,
        }

    # ── Penerapan ────────────────────────────────────────────────────────────
    def sample(self, df: pd.DataFrame, seed: int = 20260907) -> pd.Series:
        """Hasilkan Series spread (satuan POINT) untuk bar yang tidak punya.

        Bar ditempatkan ke bin menurut volatilitas relatifnya, lalu satu nilai
        diambil acak dari kumpulan spread bin tersebut. Bar dengan volatilitas
        di luar rentang kalibrasi dijepit ke bin terdekat — ekstrapolasi ke bin
        yang tidak pernah diamati akan mengarang distribusi.

        seed WAJIB tetap agar backtest bisa direproduksi. Nilai defaultnya
        sengaja sebuah tanggal, bukan angka yang terlihat seperti hasil pilihan
        yang dioptimasi.
        """
        if not self.pools:
            raise ValueError("model belum dikalibrasi")

        rng = np.random.default_rng(seed)
        vol = relative_range(df).to_numpy(dtype=float)

        # NaN (bar pertama, data rusak) diarahkan ke bin tengah -- pilihan netral
        # yang tidak menggeser biaya ke arah optimis maupun pesimis.
        bin_idx = np.digitize(vol, self.edges[1:-1])
        bin_idx = np.clip(bin_idx, 0, len(self.pools) - 1)
        bin_idx[~np.isfinite(vol)] = len(self.pools) // 2

        out = np.empty(len(df), dtype=float)
        for b in range(len(self.pools)):
            mask = bin_idx == b
            n = int(mask.sum())
            if n:
                out[mask] = rng.choice(self.pools[b], size=n, replace=True)
        return pd.Series(out, index=df.index, name="spread")

    def apply_to(self, df: pd.DataFrame, seed: int = 20260907) -> pd.DataFrame:
        """Salinan `df` dengan kolom `spread` terisi.

        Menolak menimpa kolom spread yang sudah ada — data nyata selalu menang
        atas data model, dan menimpanya diam-diam akan menghapus pengukuran
        dengan simulasi tanpa jejak.
        """
        if "spread" in df.columns and df["spread"].notna().any() and (df["spread"] != 0).any():
            raise ValueError(
                "df sudah punya kolom spread berisi. Model tidak boleh menimpa "
                "data nyata — hapus kolomnya dulu bila memang disengaja."
            )
        out = df.copy()
        out["spread"] = self.sample(df, seed=seed)
        return out


def calibrate_from_bars(
    df: pd.DataFrame,
    n_bins: int = 10,
    source: str = "",
    point_size: float = 0.001,
    min_per_bin: int = 50,
) -> SpreadModel:
    """Kalibrasi dari DataFrame yang PUNYA kolom `spread` nyata (mis. data MT5).

    Bar dengan spread nol dibuang: pada `data/bars_h4.csv` sebagian bar lama
    berspread nol karena data rusak, bukan karena perdagangan benar-benar gratis.
    Membiarkannya masuk akan menarik seluruh distribusi ke bawah dan menghasilkan
    backtest yang memperdagangkan sebagian bar tanpa biaya sama sekali.
    """
    if "spread" not in df.columns:
        raise ValueError("df tidak punya kolom 'spread' untuk dikalibrasi")

    vol = relative_range(df)
    spread = df["spread"].astype(float)
    work = pd.DataFrame({"vol": vol, "spread": spread}).dropna()
    work = work[(work["spread"] > 0) & (work["vol"] > 0)]

    if len(work) < n_bins * min_per_bin:
        raise ValueError(
            f"hanya {len(work)} bar layak; butuh minimal {n_bins * min_per_bin} "
            f"untuk {n_bins} bin"
        )

    quantiles = np.linspace(0.0, 1.0, n_bins + 1)
    edges = np.unique(np.quantile(work["vol"].to_numpy(), quantiles))
    if len(edges) < 3:
        raise ValueError("volatilitas terlalu seragam untuk membentuk bin")

    idx = np.clip(np.digitize(work["vol"].to_numpy(), edges[1:-1]), 0, len(edges) - 2)
    pools = []
    for b in range(len(edges) - 1):
        vals = work["spread"].to_numpy()[idx == b]
        # Bin yang terlalu tipis digabung ke seluruh sampel, daripada menghasilkan
        # distribusi yang ditentukan segelintir observasi.
        pools.append(vals if len(vals) >= min_per_bin else work["spread"].to_numpy())

    return SpreadModel(
        edges=edges, pools=pools,
        source=source or f"{len(work):,} bar",
        n_calibration=len(work), point_size=point_size,
    )
