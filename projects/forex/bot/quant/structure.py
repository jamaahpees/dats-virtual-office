"""Struktur pasar kausal: Dow Theory, Break of Structure (BOS), Change of Character (CHoCH).

Fungsi murni atas DataFrame OHLC — tidak menyentuh API MT5 (aturan arsitektur #2).

KONSEP EMAS YANG DIPEGANG MODUL INI
-----------------------------------
Lapisan ini memakai **harga saja** (price-based only, P10) dan **hanya bar yang
sudah tutup** (closed bars): tidak ada indikator arah, tidak ada volume, tidak ada
look-ahead. Seluruh kolom ``*_confirmed`` ber-dtype ``bool``.

- ``compute_dow_structure`` — Dow Theory: status +1 (bullish HH+HL), -1 (bearish
  LH+LL), 0 (netral). Sama persis dengan `scripts/diagnose_swing_structure.py`
  yang di-promote ke library agar satu sumber untuk semua pemakai.
- ``detect_bos`` — Break of Structure: close bar TUTUP menembus level swing
  terkonfirmasi (`last_high_confirmed` / `last_low_confirmed`). Ini pemaknaan
  arah DATA, bukan sekadar sifat satu lilin. ``*_entry`` menandai bar pertama
  penembusan supaya sebuah event dihitung satu kali.
- ``detect_choch`` — Change of Character: BOS yang **melawan** struktur yang
  sedang berjalan (pembalikan dari tren). Bukan sinyal tersendiri melainkan
  pelabelan BOS dalam konteks — "ini BOS yang mengubah watak, bukan kelanjutan."
- ``supply_demand_zones`` — pita supply/demand kausal dari ekstrem bar tertutup
  dengan ``.shift(1)`` supaya bar berjalan tidak membuat levelnya sendiri.

PELAJARAN DTYPE BOOL (P1)
-------------------------
Swing high/low telat dikonfirmasi ``n`` bar. ``.shift()`` pada Series bool
memasukkan NaN sehingga dtype naik ke ``object``; ``~col`` pada object lalu
memakai NOT Python yang **selalu truthy** — bug nyata yang termanifestasi di
`scripts/diagnose_swing_structure.py:462`. Karena itu setiap kolom boolean di
modul ini dipaksa kembali ke ``bool`` secara eksplisit, dan tes menegakkannya.

MODUL INI TIDAK MENAMBAH TRIAL
------------------------------
Membangun fungsi struktur tidak menambah trial (`reports/trial_log.csv`).
Menjadikannya aturan dagang (filter/sinyal) menambah trial dan wajib lewat
pra-registrasi (mis. H-9).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot.quant.levels import rolling_support_resistance, swing_levels

__all__ = [
    "STRUCT_BULLISH",
    "STRUCT_BEARISH",
    "STRUCT_NEUTRAL",
    "compute_dow_structure",
    "detect_bos",
    "detect_choch",
    "supply_demand_zones",
]

# Status struktur Dow Theory. 0 = netral juga berarti "belum punya dua ayunan
# berurutan untuk dibandingkan" — lihat compute_dow_structure.
STRUCT_BULLISH = 1
STRUCT_BEARISH = -1
STRUCT_NEUTRAL = 0


def compute_dow_structure(df: pd.DataFrame, n: int = 2) -> pd.DataFrame:
    """Dow Theory market structure dari swing high/low TERCKONFIRMASI.

    Status (+1 / -1 / 0) dihitung pada saat bar TUTUP, memakai hanya level swing
    yang sudah terkonfirmasi (``n`` bar kemudian) — kausal sepenuhnya. Kolom
    ``structure``:

    +1  Bullish  (Higher High DAN Higher Low)
    -1  Bearish  (Lower High DAN Lower Low)
     0  Netral   (campuran, atau belum ada 2 ayunan berurutan)

    Kolom ``high_curr/high_prev/low_curr/low_prev`` melaporkan level yang
    dipakai untuk menyimpulkan status — berguna untuk debugging dan bagi
    pemanggil yang perlu "M&M" (high/low berurutan) sendiri.

    Loop baris (stateful berurutan) sengaja: Status Dow tidak bisa divektorisasi
    polos karena harus mempertahankan dua ayunan terakhir. Loop ini identik
    dengan `diagnose_swing_structure.py:111` sehingga hasil kuantitatifnya satu
    sumber — semua pemakai kini menunjuk ke satu definisi.
    """
    if n < 1:
        raise ValueError(f"n harus >= 1, bukan {n!r}")

    sl = swing_levels(df, n=n)
    out = pd.concat([df, sl], axis=1)

    h_curr = h_prev = l_curr = l_prev = np.nan
    high_curr = np.full(len(out), np.nan)
    high_prev = np.full(len(out), np.nan)
    low_curr = np.full(len(out), np.nan)
    low_prev = np.full(len(out), np.nan)
    structure = np.zeros(len(out), dtype=np.int8)

    high_conf = out["swing_high_confirmed"].to_numpy()
    low_conf = out["swing_low_confirmed"].to_numpy()
    last_h = out["last_high_confirmed"].to_numpy()
    last_l = out["last_low_confirmed"].to_numpy()

    for i in range(len(out)):
        # Di bar konfirmasi (awal baris), ayunan baru jadi data; perbarui
        # pasangan h_curr/h_prev bila lalu menggeser. `last_*_confirmed` sudah
        # di-ffill, jadi bila nilainya TIDAK berubah dari bar sebelumnya berarti
        # ayunan yang sama — sengaja dilewati supaya h_prev benar "ayunan yang
        # sudah lewat", bukan salinan h_curr yang bergeser satu bar.
        if high_conf[i]:
            val = float(last_h[i])
            if np.isnan(h_curr):
                h_curr = val
            elif val != h_curr:
                h_prev, h_curr = h_curr, val

        if low_conf[i]:
            val = float(last_l[i])
            if np.isnan(l_curr):
                l_curr = val
            elif val != l_curr:
                l_prev, l_curr = l_curr, val

        hh = (not np.isnan(h_curr) and not np.isnan(h_prev) and h_curr > h_prev)
        lh = (not np.isnan(h_curr) and not np.isnan(h_prev) and h_curr < h_prev)
        hl = (not np.isnan(l_curr) and not np.isnan(l_prev) and l_curr > l_prev)
        ll = (not np.isnan(l_curr) and not np.isnan(l_prev) and l_curr < l_prev)

        if hh and hl:
            structure[i] = STRUCT_BULLISH
        elif lh and ll:
            structure[i] = STRUCT_BEARISH

        high_curr[i] = h_curr
        high_prev[i] = h_prev
        low_curr[i] = l_curr
        low_prev[i] = l_prev

    out["structure"] = structure
    out["high_curr"] = high_curr
    out["high_prev"] = high_prev
    out["low_curr"] = low_curr
    out["low_prev"] = low_prev
    return out


def detect_bos(
    df: pd.DataFrame,
    n: int = 2,
    threshold_units: float = 0.0,
) -> pd.DataFrame:
    """Break of Structure murni-harga: close menembus level swing terkonfirmasi.

    Perbandingan memakai CLOSE bar yang sudah tutup terhadap level swing yang
    terkonfirmasi ``n`` bar lalu (`last_*_confirmed`). Tidak ada ekstrem yang
    masih terbentuk; tidak ada indikator.

    Pemaknaan::

        bos_bull          close > last_high_confirmed
        bos_bear          close < last_low_confirmed
        bos_bull_entry    bar PERTAMA bos_bull (event dihitung sekali)
        bos_bear_entry    bar PERTAMA bos_bear

    ``threshold_units > 0`` menaikkan ambang (opsional): penembusan hanya sah
    bila melewati level SWING SEBELUMNYA juga (gap antara dua ayunan terakhir
    yang sudah terkonfirmasi) sebesar ambang itu. Default 0,0 = penembusan
    penuh — perilaku identik dengan `diagnose_swing_structure.py:458`.
    """
    sl = swing_levels(df, n=n)
    df2 = pd.concat([df, sl], axis=1)

    bos_bull = (df2["close"] > df2["last_high_confirmed"]).fillna(False)
    bos_bear = (df2["close"] < df2["last_low_confirmed"]).fillna(False)

    if threshold_units and threshold_units > 0.0:
        # Gap antar dua ayunan terakhir dari struktur (menghindari duplikasi
        # penembusan semu yang hanya melewati ayunan terakhir setipis wick).
        dow = compute_dow_structure(df, n=n)
        hh_gap = dow["high_curr"] - dow["high_prev"]
        ll_gap = dow["low_prev"] - dow["low_curr"]
        bos_bull = bos_bull & (hh_gap >= threshold_units).fillna(False)
        bos_bear = bos_bear & (ll_gap >= threshold_units).fillna(False)

    # P1: shift() memasukkan NaN sehingga dtype naik ke object; `~` pada object
    # = NOT Python. Paksa kembali bool SEBELUM komplemen.
    prev_bull = bos_bull.shift(1).fillna(False).astype(bool)
    prev_bear = bos_bear.shift(1).fillna(False).astype(bool)

    out = pd.DataFrame(
        {
            "bos_bull": bos_bull.astype(bool),
            "bos_bear": bos_bear.astype(bool),
            "bos_bull_entry": (bos_bull & ~prev_bull).astype(bool),
            "bos_bear_entry": (bos_bear & ~prev_bear).astype(bool),
        },
        index=df.index,
    )
    _pastikan_bool(out)
    return out


def detect_choch(
    df: pd.DataFrame,
    n: int = 2,
) -> pd.DataFrame:
    """Change of Character: BOS yang MELAWAN struktur yang sedang berjalan.

    CHoCH bukan indikator ketiga melainkan pelabelan BOS dalam konteks: bar BOS
    yang berlawanan arah dengan struktur Dow saat itu menandai *perubahan
    watak* — potensi pembalikan, bukan kelanjutan tren.

        bull_choch   BOS naik (close > last_high_confirmed) saat struktur
                     bukan bullish (bearish atau netral)  → pembalikan turun→naik
        bear_choch   BOS turun (close < last_low_confirmed) saat struktur
                     bukan bearish (bullish atau netral)  → pembalikan naik→turun

    Netral ikut terhitung sebagai "bukan bull/bear": CHoCH pertama dari kondisi
    tanpa arah tetap layak ditandai sebagai perubahan watak. Kontruksi memakai
    ``compute_dow_structure`` + ``detect_bos`` (masing-masing kausal sendiri),
    jadi kolom keluaran hanya bergantung pada data sampai bar itu tutup.
    """
    dow = compute_dow_structure(df, n=n)
    bos = detect_bos(df, n=n)

    st = dow["structure"]
    out = pd.DataFrame(
        {
            "bull_choch": ((st != STRUCT_BULLISH) & bos["bos_bull"]).astype(bool),
            "bear_choch": ((st != STRUCT_BEARISH) & bos["bos_bear"]).astype(bool),
        },
        index=df.index,
    )
    _pastikan_bool(out)
    return out


def supply_demand_zones(
    df: pd.DataFrame,
    window: int = 50,
) -> pd.DataFrame:
    """Pita supply/demand kausal dari ekstrem `window` bar TERTUTUP terakhir.

    Sudah meniru disiplin `rolling_support_resistance`: semua ekstrem diambil
    dari ``.shift(1)`` supaya bar yang sedang berjalan tidak membuat levelnya
    sendiri. Zonanya adalah BAND, bukan garis tunggal:

        supply_top      = ekstrem high window            (tepi atas resistance)
        supply_bottom   = median high window             (tepi bawah resistance)
        demand_top      = median low window              (tepi atas support)
        demand_bottom   = ekstrem low window             (tepi bawah support)

    Median dipakai sebagai pusat "gugusan" cetakan harga (statistik kokoh,
    tetap — bukan parameter yang di-fit). Semua ini aproksimasi murni-harga (P10):
    zona supply/demand SEJATI butuh data order-flow yang modul ini sengaja
    tidak pakai. Kolom `resistance`/`support` dari rolling_support_resistance
    ikut dipertahankan untuk pemakai yang butuh level garis tunggal.
    """
    if window < 2:
        raise ValueError(f"window harus >= 2, bukan {window!r}")

    base = rolling_support_resistance(df, window=window)

    h1 = df["high"].shift(1).rolling(window, min_periods=window)
    l1 = df["low"].shift(1).rolling(window, min_periods=window)

    out = pd.DataFrame(
        {
            "resistance": base["resistance"],
            "support": base["support"],
            "supply_top": h1.max(),
            "supply_bottom": h1.median(),
            "demand_top": l1.median(),
            "demand_bottom": l1.min(),
        },
        index=df.index,
    )
    return out


def _pastikan_bool(df: pd.DataFrame) -> None:
    """Invariant: seluruh kolom boolean ber-dtype bool (P1)."""
    for c in df.columns:
        if df[c].dtype != bool:
            raise TypeError(f"Kolom {c!r} harus bool, dtype-nya {df[c].dtype!r}")