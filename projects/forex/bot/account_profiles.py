"""Profil akun MT5 — Standard vs Standard Cent.

Satu-satunya sumber parameter yang bergantung pada JENIS AKUN (bukan simbol):

- ``price_unit_value_per_lot`` — nilai uang pergerakan harga sebesar 1,0 untuk
  1 lot. XAUUSDm standard ≈ 100 (contract 100 oz); akun cent lebih kecil (tick
  value berbanding lurus dengan ukuran kontrak yang diskalakan). Sumber FINAL
  tetap ``get_symbol_spec().money_per_price_unit`` dari MT5 saat live; angka di
  profil hanyalah nilai yang dipakai estimator/backtest sampai pengguna
  memverifikasi di akun sebenarnya.
- ``swap_per_lot_day`` — beban swap per lot per hari. Akun trial tertentu
  melaporkan 0,0, tetapi akun non-Islamic atau spesifikasi real broker membawa
  beban swap riil. Nilai nyata hanya bisa diambil dari MT5 akun itu sendiri.
- ``slippage_price_units`` — asumsi slippage dalam satuan harga. Tidak terbaca
  dari ``symbol_info()`` sama sekali — jadi selamanya prasetel ``[BELUM
  TERKALIBRASI]`` sampai pengguna mengisi dari pengalaman akun.
- ``spread_default_points`` — spread default dalam poin harga (nominal sama di
  Standard dan Cent karena spread diukur dalam satuan harga, bukan mata uang).

Struktur: prasetel ``ACCOUNT_PROFILES`` (angka sengaja dipakai sekarang, diberi
label jujur) ditumpuk override pengguna dari ``reports/account_profile.json``
yang boleh diedit manual agar sesuai akun broker. Modul ini MURNI (tanpa API
MT5, tanpa Flask) dan TIDAK mengimpor ``bot.config`` — supaya ``config`` boleh
memakai ``account_profiles`` untuk gerbang ``unverified()`` tanpa lingkaran.

Menulis profil memakai penulisan atomik (file temp + rename) supaya edit
pengguna tidak pernah meninggalkan JSON setengah jadi.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

# Tanda nilai prasetel yang belum diverifikasi dari akun sebenarnya.
# Dipakai oleh config.unverified() untuk memblokir live pada akun cent yang
# belum dikalibrasi. (Karakter ASCII supaya tidak bermasalah di Windows cp1252.)
BELUM_TERKALIBRASI = None

# Konvensi proyek: angka tebakan diberi penanda ini ketika masih berupa
# perkiraan, dan cek dijalankan dengan `is`, bukan truthiness.
UNVERIFIED = BELUM_TERKALIBRASI

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
USER_PROFILE_PATH = REPORTS_DIR / "account_profile.json"

# Nama-nama profil yang dimengerti. Login akun bisa berganti-ganti, jadi profil
# dikelompokkan per JENIS akun (grup broker), bukan per login.
PROFILE_NAMES = ("standard", "cent")

# Default masing-masing komponen per jenis akun. Nilai prasetel DIDAPAT dengan
# asumsi dolar nominal; cent menandai yang wajib terkalibrasi dengan None.
_PROFILE_DEFAULTS: dict[str, dict[str, Any]] = {
    "standard": {
        "label": "Standard / Standard Cent (dolar nominal)",
        "currency_hint": "USD",
        "is_cent": False,
        "price_unit_value_per_lot": 100.0,
        "swap_per_lot_day": 0.0,          # trial ini swap-free; bukan asumsi umum
        "slippage_price_units": 0.05,     # [BELUM TERKALIBRASI] — tak terbaca MT5
        "spread_default_points": 0.26,    # p95 spread terukur 50k tike (Fase 0)
        "spread_min_points": 0.2,         # klaim broker "dari 0,2 pip" (info saja)
        "commission_per_lot": 0.0,        # komisi 0 (dikonfirmasi akun Exness Standard)
        "leverage_options": [2, 20, 50, 100, 200, 400, 500, 600, 800, 1000, 2000, None],
        "scale": 1.0,                     # backtest: komisi/swap/slippage pun ka USD
    },
    "cent": {
        "label": "Standard Cent (sen mata uang akun)",
        "currency_hint": "CNY",
        "is_cent": True,
        "price_unit_value_per_lot": BELUM_TERKALIBRASI,  # wajib dari akun cent nyata
        "swap_per_lot_day": BELUM_TERKALIBRASI,          # wajib dari akun cent nyata
        "slippage_price_units": 0.05,     # [BELUM TERKALIBRASI]
        "spread_default_points": 0.26,    # sama nominal di cent (satuan harga)
        "spread_min_points": 0.2,
        "commission_per_lot": 0.0,
        "leverage_options": [2, 20, 50, 100, 200, 400, 500, 600, 800, 1000, 2000, None],
        "scale": 0.01,                    # komisi/swap/slippage skala sen
    },
}


@dataclass(frozen=True)
class AccountProfile:
    """Profil akun yang sudah ditumpuk override pengguna.

    Field opsional (None) berarti komponen itu BELUM dikalibrasi untuk akun ini
    — nyatakan dalam gate ``unverified()``, jangan pakai sebagai nilai.
    """

    name: str
    label: str
    currency_hint: str
    is_cent: bool
    price_unit_value_per_lot: float | None
    swap_per_lot_day: float | None
    slippage_price_units: float | None
    spread_default_points: float | None
    spread_min_points: float
    commission_per_lot: float
    leverage_options: tuple[float | None, ...]
    scale: float
    # Override eksplisit spek/biaya backtest (default kosong = pakai literal proyek).
    spec_override: dict[str, Any] = field(default_factory=dict)
    cost_override: dict[str, Any] = field(default_factory=dict)

    @property
    def calibrated(self) -> bool:
        """Akun ini siap dipakai bila komponen penentu skala sudah diisi.

        Sprinter: slippage sengaja TIDAK ikut menentukan — ia tidak pernah bisa
        dikalibrasi dari MT5 dan hanya menyimpulkan backtest (estimator); gate
        live membedakannya dari yang wajib (price_unit + swap).
        """
        return (
            self.price_unit_value_per_lot is not None
            and self.swap_per_lot_day is not None
        )


def _normalize_name(account_type: str) -> str:
    name = (account_type or "standard").strip().lower()
    if name not in PROFILE_NAMES:
        raise ValueError(
            f"MT5_ACCOUNT_TYPE tidak dikenal: {account_type!r}. "
            f"Pilih salah satu dari {', '.join(PROFILE_NAMES)}."
        )
    return name


def _merge_overrides(d: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Tumpuk override di atas prasetel — hanya kunci yang dikenal yang ikut.

    Kunci opsional (None) ikut dipakai prasetel; ``spec_override``/
    ``cost_override`` diambil VERBATIM (dict) bila ada — kosong berarti backtest
    memakai spek/biaya literal proyek.
    """
    out = dict(d)
    for key in ("price_unit_value_per_lot", "swap_per_lot_day",
                "slippage_price_units", "spread_default_points", "spread_min_points",
                "commission_per_lot", "leverage_options", "scale"):
        if key in overrides and overrides[key] is not None:
            out[key] = overrides[key]
    for key in ("spec_override", "cost_override"):
        if key in overrides and overrides[key]:
            out[key] = dict(overrides[key])
    return out


def read_user_profile() -> dict[str, Any]:
    """Baca reports/account_profile.json. Bila tak ada, kembalikan prasetel murni.

    Override dapat di-edit manual: nilai None atau kunci absen = pakai prasetel.
    """
    if USER_PROFILE_PATH.exists():
        try:
            blob = json.loads(USER_PROFILE_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # JSON rusak/terkunci saat ditulis — jangan pernah mengangkat di
            # jalur baca kritikal; pakai prasetel dan biarkan pengguna sadar.
            blob = {}
        profiles = {
            name: _merge_overrides(_PROFILE_DEFAULTS[name], overrides)
            for name, overrides in blob.get("profiles", {}).items()
            if name in PROFILE_NAMES
        }
        # Kunci yang tidak disebut override = prasetel penuh.
        for name in PROFILE_NAMES:
            profiles.setdefault(name, dict(_PROFILE_DEFAULTS[name]))
        return {
            "account_type": blob.get("account_type", "standard"),
            "profiles": profiles,
        }
    return {
        "account_type": "standard",
        "profiles": {name: dict(_PROFILE_DEFAULTS[name]) for name in PROFILE_NAMES},
    }


def write_profile(account_type: str, overrides: dict[str, Any]) -> Path:
    """Tulis/koreksi profil pengguna secara atomik, kembali jalurnya."""
    name = _normalize_name(account_type)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    blob = read_user_profile()
    blob["account_type"] = name
    blob["profiles"][name] = _merge_overrides(
        dict(_PROFILE_DEFAULTS[name]),
        {**blob["profiles"].get(name, {}), **overrides},
    )
    fd, tmp = tempfile.mkstemp(
        prefix="account_profile.", suffix=".json", dir=str(REPORTS_DIR)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(blob, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, USER_PROFILE_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return USER_PROFILE_PATH


def active_account_type() -> str:
    """Jenis akun yang dipakai SEKARANG — dari env `MT5_ACCOUNT_TYPE`.

    Dibaca saat dievaluasi (bukan snapshot import) supaya mengikuti `.env` yang
    di-load oleh ``mt5_client.load_credentials()`` sebelum jalur live/backtest
    berjalan. Bila tidak disebut, aman ke ``standard``.
    """
    return _normalize_name(os.getenv("MT5_ACCOUNT_TYPE", "standard") or "standard")


def _resolve_name(account_type: str | None) -> str:
    """Nama profil: argumen eksplisit menang; None = profil yang AKTIF di env."""
    if account_type:
        return _normalize_name(account_type)
    return active_account_type()


def profile(account_type: str | None = None) -> AccountProfile:
    """Profil aktif (prasetel + override pengguna) sebagai object beku.

    ``account_type`` boleh kosong -> pakai profil yang aktif di env
    ``MT5_ACCOUNT_TYPE`` (standard bila tidak disebut). Dengan begini seluruh
    pembaca estimator/gate yang memanggil tanpa argumen otomatis mengikuti
    akun yang sedang login, tidak terkunci ke "standard".
    """
    name = _resolve_name(account_type)
    blob = read_user_profile()
    p = blob["profiles"].get(name, dict(_PROFILE_DEFAULTS[name]))
    lev = p.get("leverage_options") or ()
    return AccountProfile(
        name=name,
        label=p["label"],
        currency_hint=p.get("currency_hint", ""),
        is_cent=bool(p.get("is_cent", False)),
        price_unit_value_per_lot=p.get("price_unit_value_per_lot"),
        swap_per_lot_day=p.get("swap_per_lot_day"),
        slippage_price_units=p.get("slippage_price_units"),
        spread_default_points=p.get("spread_default_points"),
        spread_min_points=float(p.get("spread_min_points", 0.2)),
        commission_per_lot=float(p.get("commission_per_lot", 0.0)),
        leverage_options=tuple(lev) if isinstance(lev, list) else (),
        scale=float(p.get("scale", 1.0)),
        spec_override=dict(p.get("spec_override") or {}),
        cost_override=dict(p.get("cost_override") or {}),
    )


def price_unit_value(
    account_type: str | None = None,
    symbol: str = "XAUUSDm",
    default: float = 100.0,
) -> float:
    """Nilai UANG pergerakan harga 1,0 untuk 1 lot pada akun ini.

    Default (100) adalah XAUUSDm standard (contract 100 oz). Akun cent biasanya
    ~10x lebih kecil; bila profil cent belum dikalibrasi, fallback default tetap
    dipakai estimator — tetapi gate unverified() mencegat live sampai terisi.
    Tidak menyebut ``account_type`` = pakai profil yang aktif di env.
    """
    p = profile(account_type)
    if p.price_unit_value_per_lot is not None:
        return float(p.price_unit_value_per_lot)
    return default


def is_cent(account_type: str | None = None) -> bool:
    return profile(account_type).is_cent


def is_calibrated(account_type: str | None = None) -> bool:
    """Akun cent hanya layak live bila komponen penentu skala telah diisi."""
    return profile(account_type).calibrated


def swap_per_lot_day(
    account_type: str | None = None,
    symbol: str = "XAUUSDm",
    default: float = 0.0,
) -> float:
    p = profile(account_type)
    if p.swap_per_lot_day is not None:
        return float(p.swap_per_lot_day)
    return default


def apply_scale(account_type: str | None = None) -> float:
    """Koefisien konversi backtest ke mata uang akun (1.0 standard, 0.01 cent)."""
    return profile(account_type).scale