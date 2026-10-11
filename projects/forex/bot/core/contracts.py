"""Kontrak antar-jalur.

Inilah yang menjaga pemisahan dua jalur analisis tetap nyata. `news/` menghasilkan
FundamentalView, `quant/` menghasilkan TechnicalView, dan hanya `synthesis.py` yang
boleh melihat keduanya sekaligus.

Modul ini sengaja tidak mengimpor apa pun dari `news/` maupun `quant/` agar tidak
menjadi pintu belakang yang menyatukan keduanya.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Arah posisi. Dipakai di seluruh proyek; jangan pakai string "buy"/"sell" di logika.
LONG = 1
FLAT = 0
SHORT = -1

DIRECTION_NAMES = {LONG: "BUY", FLAT: "FLAT", SHORT: "SELL"}


def direction_name(direction: int) -> str:
    return DIRECTION_NAMES.get(direction, f"UNKNOWN({direction})")


@dataclass(frozen=True)
class TechnicalView:
    """Keluaran Jalur B — analisis kuantitatif/teknikal.

    direction  : LONG / FLAT / SHORT
    strength   : 0..1, seberapa kuat sinyalnya (jarak EMA dinormalisasi ATR)
    components : nilai indikator mentah, untuk jejak audit
    as_of      : waktu bar TERTUTUP yang menghasilkan sinyal ini (UTC)
    """

    direction: int
    strength: float
    as_of: datetime
    components: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.direction not in (LONG, FLAT, SHORT):
            raise ValueError(f"direction harus -1/0/1, bukan {self.direction!r}")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError(f"strength harus di rentang 0..1, bukan {self.strength!r}")


@dataclass(frozen=True)
class StructureView:
    """Keluaran Engine Pola/Struktur — engine analisis KETIGA (terpisah).

    Merangkum sintesis multi-timeframe dari komponen: pola candlestick, HH/LL
    (Dow), BOS, support/resistance, supply/demand, RSI, Stochastic. Tiap komponen
    dinilai per timeframe lalu ditimbang oleh trust(TF) yang monotonik (timeframe
    besar = trust lebih tinggi), sehingga "yang paling kuat" mendominasi.

    direction  : LONG / FLAT / SHORT (agregasi trust-tertimbang antar TF & komponen)
    strength   : 0..1, |skor bersih| ternormalisasi
    as_of      : waktu bar TERTUTUP timeframe sinyal yang menghasilkan view ini (UTC)
    components : kontribusi tiap komponen (arah, strength, tf, trust) — jejak audit
    per_tf     : skor agregat per timeframe — jejak audit
    """

    direction: int
    strength: float
    as_of: datetime
    components: dict[str, Any] = field(default_factory=dict)
    per_tf: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.direction not in (LONG, FLAT, SHORT):
            raise ValueError(f"direction harus -1/0/1, bukan {self.direction!r}")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError(f"strength harus di rentang 0..1, bukan {self.strength!r}")

    @classmethod
    def empty(cls, as_of: datetime) -> "StructureView":
        """FLAT tanpa kekuatan — dipakai bila data struktur tidak cukup."""
        return cls(direction=FLAT, strength=0.0, as_of=as_of)


@dataclass(frozen=True)
class FundamentalView:
    """Keluaran Jalur A — analisis news & fundamental.

    bias       : -1..+1. Negatif = condong bearish emas, positif = bullish.
    confidence : 0..1. Turun bila data kalender/COT basi atau komponen tidak tersedia.
                 Sintesis memakai ini untuk bersandar ke Jalur B, bukan memakai data usang.
    drivers    : daftar penyumbang bias, tiap item {name, z, beta, contribution, released_at}
    as_of      : waktu evaluasi (UTC)
    """

    bias: float
    confidence: float
    as_of: datetime
    drivers: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not -1.0 <= self.bias <= 1.0:
            raise ValueError(f"bias harus di rentang -1..1, bukan {self.bias!r}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"confidence harus di rentang 0..1, bukan {self.confidence!r}")

    @classmethod
    def empty(cls, as_of: datetime) -> "FundamentalView":
        """Bias netral tanpa keyakinan — dipakai bila data fundamental tidak tersedia."""
        return cls(bias=0.0, confidence=0.0, as_of=as_of, drivers=[])


@dataclass(frozen=True)
class Decision:
    """Hasil sintesis kedua jalur.

    rationale menyimpan jejak audit: apa kata tiap jalur dan kenapa hasilnya begini.
    Ini ikut tercatat di trade journal, sehingga saat evaluasi, kerugian bisa
    ditelusuri ke jalur penyebabnya.
    """

    direction: int
    mode: str
    as_of: datetime
    rationale: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.direction not in (LONG, FLAT, SHORT):
            raise ValueError(f"direction harus -1/0/1, bukan {self.direction!r}")

    @property
    def name(self) -> str:
        return direction_name(self.direction)
