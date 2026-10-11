"""Pembaca status RiskGuard — jembatan satu arah dari EA MQL5 ke bot Python.

MENGAPA SATU ARAH
-----------------
`mql5/RiskGuard.mq5` adalah lapisan pengaman yang nilainya justru pada
INDEPENDENSINYA: bila bot Python punya bug sizing, pengaman yang hidup di dalam
Python itu sendiri ikut terkena. Karena itu Python **tidak pernah menulis** ke
RiskGuard dan tidak bisa mematikannya — ia hanya membaca.

Aliran informasinya:

    RiskGuard.mq5  --tulis-->  MQL5/Files/riskguard_status.csv  --baca-->  bot Python

Bila EA memblokir, bot Python berhenti bersih pada bar berikutnya. Bila berkasnya
tidak ada atau tidak terbaca, perilakunya ditentukan `require_present`.

PRINSIP GAGAL-AMAN, DAN KAPAN IA TIDAK BERLAKU
-----------------------------------------------
Untuk akun REAL, berkas yang hilang harus dianggap "EA tidak berjalan" dan bot
menolak jalan — pengaman yang tidak diketahui keadaannya sama saja dengan tidak
ada pengaman.

Untuk akun DEMO defaultnya longgar, karena memaksa EA terpasang akan
mengulang kebuntuan melingkar yang baru saja diperbaiki di `live_runner.py`:
gerbang yang menghalangi forward test padahal forward test satu-satunya cara
mengumpulkan datanya.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

__all__ = ["RiskGuardStatus", "baca_status", "cari_berkas_status"]

NAMA_BERKAS = "riskguard_status.csv"


@dataclass(frozen=True)
class RiskGuardStatus:
    """Keadaan RiskGuard sebagaimana dilaporkan EA.

    ada       : berkas status ditemukan dan terbaca
    blocked   : EA sudah memblokir; bot TIDAK boleh mengirim order baru
    state     : "ok" | "violation_dryrun" | "blocked" | "init" | "deinit"
    detail    : alasan, apa adanya dari EA
    """

    ada: bool
    blocked: bool
    state: str = ""
    equity: float | None = None
    peak_equity: float | None = None
    detail: str = ""
    timestamp: str = ""
    catatan: str = ""

    @property
    def boleh_kirim_order(self) -> bool:
        """Satu-satunya pertanyaan yang perlu dijawab jalur live."""
        return not self.blocked

    def ringkas(self) -> str:
        if not self.ada:
            return f"RiskGuard: status tidak ditemukan ({self.catatan})"
        if self.blocked:
            return f"RiskGuard: DIBLOKIR — {self.detail}"
        dd = ""
        if self.equity and self.peak_equity and self.peak_equity > 0:
            dd = f", DD {(self.peak_equity - self.equity) / self.peak_equity * 100:.2f}%"
        return f"RiskGuard: {self.state} (ekuitas {self.equity}{dd})"


def cari_berkas_status(terminal_data_dir: Path | str | None = None) -> Path | None:
    """Temukan `riskguard_status.csv` di folder Files terminal MT5.

    EA menulis ke `<Terminal Data>/MQL5/Files/`. Lokasi folder itu berbeda per
    instalasi dan tidak bisa disimpulkan dari path terminal.exe, jadi ia
    diteruskan sebagai parameter. Bila tidak diberikan, dicoba lokasi lazim
    Windows; kegagalan dikembalikan sebagai None, TIDAK dilempar — pemanggil
    yang memutuskan apakah ketiadaan itu fatal.
    """
    kandidat: list[Path] = []
    if terminal_data_dir:
        kandidat.append(Path(terminal_data_dir) / "MQL5" / "Files" / NAMA_BERKAS)
    else:
        base = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal"
        if base.exists():
            for d in base.iterdir():
                if d.is_dir():
                    kandidat.append(d / "MQL5" / "Files" / NAMA_BERKAS)

    for p in kandidat:
        if p.exists():
            return p
    return None


def baca_status(
    path: Path | str | None = None,
    terminal_data_dir: Path | str | None = None,
    require_present: bool = False,
) -> RiskGuardStatus:
    """Baca status RiskGuard.

    require_present=True  -> berkas hilang diperlakukan sebagai DIBLOKIR.
                             Dipakai untuk akun REAL: pengaman yang tidak
                             diketahui keadaannya sama dengan tidak ada.
    require_present=False -> berkas hilang diperlakukan sebagai "tidak aktif",
                             bot boleh jalan. Default untuk DEMO.
    """
    p = Path(path) if path else cari_berkas_status(terminal_data_dir)

    if p is None or not p.exists():
        catatan = f"{NAMA_BERKAS} tidak ditemukan — EA kemungkinan tidak terpasang"
        return RiskGuardStatus(ada=False, blocked=require_present, catatan=catatan)

    try:
        with p.open("r", encoding="latin-1", newline="") as f:
            baris = list(csv.DictReader(f))
    except OSError as e:
        # Galat baca TIDAK dipetakan ke "tidak ada" — keduanya punya arti
        # berbeda, dan mencampurnya adalah pola yang sudah menghukum proyek ini
        # (SSLError -> [] di fetch_dukascopy, v0.19).
        return RiskGuardStatus(ada=False, blocked=require_present,
                               catatan=f"gagal membaca {p}: {e}")

    if not baris:
        return RiskGuardStatus(ada=False, blocked=require_present,
                               catatan=f"{p} kosong")

    r = baris[-1]

    def _f(kunci: str) -> float | None:
        try:
            return float(r.get(kunci, "") or "")
        except (TypeError, ValueError):
            return None

    # Nilai `blocked` yang tidak bisa ditafsirkan diperlakukan sebagai DIBLOKIR.
    # Gagal-aman: lebih baik berhenti tanpa perlu daripada berdagang tanpa pengaman.
    mentah = (r.get("blocked") or "").strip()
    try:
        blocked = int(float(mentah)) != 0
    except (TypeError, ValueError):
        return RiskGuardStatus(ada=True, blocked=True, state=r.get("state", ""),
                               catatan=f"nilai blocked tidak terbaca: {mentah!r}")

    return RiskGuardStatus(
        ada=True, blocked=blocked,
        state=(r.get("state") or "").strip(),
        equity=_f("equity"), peak_equity=_f("peak_equity"),
        detail=(r.get("detail") or "").strip(),
        timestamp=(r.get("timestamp") or "").strip(),
    )
