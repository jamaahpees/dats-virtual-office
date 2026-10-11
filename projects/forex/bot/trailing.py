"""Safety trailing SL + partial profit — konfigurasi (v1.0).

Menjawab instruksi pemilik: *"saya ingin ada safety sl trailing artinya bernilai
selalu positif, dibuat bertujuan dari prediksi yang menuju benar tetapi mulai
terjadi pembalikan, seperti trailing yang dinamis. Ini penting karena jika nilai
sudah positif bisa kembali ke minus jika profit tidak diamankan."*

Mekanik (diputuskan pemilik 2026-09-11, lihat plan `hello-apa-kabar-swift-puddle`):
- Pemicu bertingkat pada 20% / 40% / 60% / 80% perjalanan harga menuju TP1
  (ralat pemilik: "20% 40% 60% 80% ralat gunakan ini partial profit").
- Tahap 20% → SL ditarik ke titik impas (breakeven) dulu.
- Tahap 40% / 60% / 80% → SL "mengejar" harga terbaik, menjaga profit tetap positif.
- Partial close "bagi empat tetapi porsi tutup terbalik semakin pendek semakin
  dibesarkan": 10% / 20% / 30% / 40% posisi ditutup di tiap tahap (total 100%).

Semua nilai punya default — modul ini TIDAK mengubah perilaku trading kecuali
diaktifkan eksplisit lewat `RiskConfig.trailing`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TrailingConfig:
    """Parameter exit dinamis per posisi.

    `stages_pct` dan `close_fractions` wajib sepanjang sama; tiap index i berarti:
    "pada saat harga mencapai `stages_pct[i]`% perjalanan ke TP, tutup
    `close_fractions[i]` bagian posisi dan tarik SL".

    Pemilik awalnya menetapkan 25/50/70/90%, namun keputusan final (2026-09-13,
    konfirmasi pemilik) mempertahankan **20/40/60/80%** — breakeven lebih awal
    dan partial lebih sering = exposure lebih rendah; "breakeven dulu, lalu
    kejar" tetap tercapai di tahap 20% pertama. Porsi tutup "terbalik"
    **10/20/30/40%**. `trail_buffer_units` dalam satuan harga (untuk XAUUSD:
    dollar/oz). 0.0 berarti SL tepat di belakang harga terbaik.
    """

    enabled: bool = True
    stages_pct: tuple[float, ...] = (20.0, 40.0, 60.0, 80.0)
    close_fractions: tuple[float, ...] = (0.10, 0.20, 0.30, 0.40)
    be_start_pct: float = 20.0  # tahap pertama → SL ke titik impas
    trail_buffer_units: float = 0.0
    # Jarak minimum SL dari harga untuk tahap trailing (None → atr * sl_atr_mult
    # live_runner, dengan batas min_stop_distance broker).
    min_trail_distance: float | None = None

    def __post_init__(self) -> None:
        if not self.stages_pct or not self.close_fractions:
            raise ValueError("stages_pct dan close_fractions tidak boleh kosong")
        if len(self.stages_pct) != len(self.close_fractions):
            raise ValueError(
                "stages_pct dan close_fractions harus sama panjang: "
                f"{len(self.stages_pct)} != {len(self.close_fractions)}"
            )
        if any(s <= 0 or s > 100 for s in self.stages_pct):
            raise ValueError(f"stages_pct di luar rentang (0, 100]: {self.stages_pct}")
        # Harus naik — tahap berikutnya selalu lebih dalam menuju TP.
        if any(b < a for a, b in zip(self.stages_pct, self.stages_pct[1:])):
            raise ValueError(f"stages_pct harus menaik: {self.stages_pct}")
        if any(f <= 0 for f in self.close_fractions):
            raise ValueError(f"close_fractions harus positif: {self.close_fractions}")
        sisa = 1.0 - sum(self.close_fractions)
        if sisa < -1e-9:
            raise ValueError(
                f"jumlah close_fractions melebihi 1.0: {sum(self.close_fractions)}"
            )
        if self.be_start_pct not in self.stages_pct:
            raise ValueError(
                f"be_start_pct ({self.be_start_pct}) harus salah satu dari stages_pct"
            )
        if self.trail_buffer_units < 0:
            raise ValueError("trail_buffer_units tidak boleh negatif")


# Maksimum tahap yang boleh berjalan sebelum harga menyentuh TP1 benar-benar.
# 100.0 bukan stage yang sah (f >= 1.0 berarti harga sudah di TP) — dipakai
# live_runner hanya sebagai batas loop, bukan nilai pemicu.
_FULL_PROGRESS = 100.0