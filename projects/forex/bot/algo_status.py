"""Ceklist gete kesehatan ALGO MT5 — 3 elemen kebenaran pengiriman order.

Sumber tunggal status "ALGO" yang dipakai BERSAMA oleh:
  - Control Center GUI (`launcher_gui.py`) — badge + tombol ⚡ + dialog ceklist
  - web dashboard (`dashboard/status_app.py`) — badge Algo

Kenapa 3 elemen, bukan 1. Laporan lama "status algo terbalik" lahir karena GUI/
dashboard hanya membaca `terminal_info().trade_allowed` (tombol AutoTrading di
toolbar). Satu saklar itu tidak pernah menjawab "bisa kirim order":
  - toolbar ON  + ekuitas 0  -> `order_send` ditolak 10019 NO_MONEY, tapi tampil ON;
  - toolbar OFF -> semua order ditolak 10018, tampil OFF (satu-satunya kasus yang
    betul).
Artinya badge yang dibangun dari 1 saklar menampilkan "AKTIF" di demo yang
ekuitasnya habis — persis laporan "terbalik". Ceklist 3 elemen di bawah adalah
kebenaran minimal yang bisa diverifikasi tanpa mengirim order nyata.

Nilai di sini HANYA keterangan/evaluasi — TIDAK pernah mengirim order (aturan
arsitektur #3: semua order lewat bot/risk.py), tidak menyentuh visual, dan cocok
untuk backtest/demo/live. Sumber rujukan: `scripts/check_autotrading.py`
(ekuitas_minimum) + `bot/risk.py::calculate_lot` (volume_min gate).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bot.account_profiles import price_unit_value  # noqa: E402  -- profil akun MURNI
from bot.config import CONFIG  # noqa: E402  -- satu-satunya sumber parameter
from bot.risk import SymbolSpec  # noqa: E402  -- spesifikasi simbol.id

# Estimasi ATR M15 XAUUSDm (USD/oz) yang dipakai kalau ATR live tak dapat dihitung.
# Sumber klaim "2.000-4.800" — rentang konservatif dari ATR terukur 5 s.d. 12.
ATR_EST_UNIT_VALUE = 8.5
ATR_EST_LOW = 5.0
ATR_EST_HIGH = 12.0


def equity_floor(
    sl_atr_mult: float,
    risk_per_trade_pct: float,
    volume_min: float,
    price_unit_value: float,
    atr: float,
) -> float:
    """Ekuitas terkecil agar lot hasil hitung >= volume_min (formula risk.py).

    lot = (equity * risk%) / (jarak_SL * nilai_uang_per_satuan_harga).
    Dibalik pada lot = volume_min -> equity minimal.

    ``price_unit_value`` adalah nilai UANG pergerakan harga 1,0 untuk 1,0 lot —
    pada akun cent lebih kecil (tick_value diskalakan), sehingga ambang ekuitas
    ikut turun. Sumber final saat live: ``get_symbol_spec().money_per_price_unit``
    lewat ``symbol_spec`` di caller; profil akun dipakai sebagai default.
    """
    jarak_sl = sl_atr_mult * atr
    # lot = equity * risk / (jarak_sl * uang_per_satuan)
    # lot_min -> equity_min = lot_min * jarak_sl * uang_per_satuan / risk
    return volume_min * jarak_sl * price_unit_value / (risk_per_trade_pct / 100.0)


# ── tipe hasil ceklist ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AlgoCheck:
    """Hasil satu elemen ceklist kesehatan ALGO."""
    name: str            # "AutoTrading" / "Izin Trade API" / "Ekuitas minimal"
    ok: bool
    detail: str          # pesan yang menjelaskan nilai aktual
    guide: str = ""      # langkah perbaikan manual bila gagal


@dataclass(frozen=True)
class AlgoStatus:
    """Tiga elemen cek + status agregat yang jujur untuk badge/dashboard."""
    checks: list[AlgoCheck]
    trade_allowed: bool          # element 1: saklar toolbar
    trade_api_ok: bool           # element 2: ekspert permission
    equity_ok: bool              # element 3: ekuitas cukup utk lot 0.01
    equity: float
    equity_floor_lo: float       # ambang bawah (ATR rendah)
    equity_floor_hi: float       # ambang atas (ATR tinggi)
    active_mode: str = ""
    active_preset: str = ""

    @property
    def ok(self) -> bool:
        """ALGO benar-benar siap = KETIGA elemen hijau.

        Satu saja gagal berarti status agregat harus dianggap 'belum siap' —
        itulah yang menghapus tampilan terbalik
        (toolbar ON + ekuitas nol tetap tampil belum-siap).
        """
        return all(c.ok for c in self.checks)

    @property
    def ready_label(self) -> str:
        if self.ok:
            return "SIAP — semua cek hijau"
        ok_n = sum(1 for c in self.checks if c.ok)
        if ok_n >= 2:
            return "SIAP SEBAGIAN — periksa cek merah"
        if ok_n == 0:
            return "TIDAK SIAP"
        return "SIAP SEBAGIAN"


def _eval_checks(trade_allowed: bool, trade_api_disabled: bool, equity: float,
                 floor_lo: float, floor_hi: float,
                 mode: str = "", preset: str = "") -> AlgoStatus:
    """Komposisi 3 cek tanpa menyentuh MT5 — murni, untuk test & CLI."""
    checks: list[AlgoCheck] = []

    # 1. Saklar AutoTrading
    if trade_allowed:
        checks.append(AlgoCheck(
            "AutoTrading", True,
            "Terminal mengizinkan trading programmer (tombol toolbar hijau)."))
    else:
        checks.append(AlgoCheck(
            "AutoTrading", False,
            "Saklar toolbar AutoTrading MATI — semua order dari program ditolak.",
            "Klik tombol 'Algo Trading' hijau di toolbar MT5, atau jalankan "
            "`scripts/setup_terminal.py` (klik 'NYALAKAN ALGO MT5' di Control)."))

    # 2. Trade API (ekspert permission)
    #    terminal_info().tradeapi_disabled == True  -> API trading dimatikan
    if trade_api_disabled:
        checks.append(AlgoCheck(
            "Izin Trade API", False,
            "terminal blokir permintaan trading dari program (tradeapi_disabled).",
            "Tools > Options > Expert Advisors > 'Allow algorithmic trading' "
            "harus dicentang, sebab tradeapi_disabled mematikan API terpisah."))
    else:
        checks.append(AlgoCheck(
            "Izin Trade API", True,
            "Ekspert permission aktif; API trading tidak diblokir terminal."))

    # 3. Ekuitas minimal utk lot 0.01
    min_eq = floor_lo
    target_eq = floor_hi
    if equity >= target_eq:
        checks.append(AlgoCheck(
            "Ekuitas minimal", True,
            f"Ekuitas {equity:,.0f} >= ambang size {target_eq:,.0f} "
            f"(ATR tinggi)."))
    elif equity >= min_eq:
        checks.append(AlgoCheck(
            "Ekuitas minimal", False,
            f"Ekuitas {equity:,.0f} masih < ambang atas {target_eq:,.0f} "
            f"(minimal {min_eq:,.0f} pada ATR rendah). Order barisan ditolak "
            f"oleh risk.py karena lot < volume_min.",
            f"Top up dana virtual ke minimal {target_eq:,.0f} supaya runner "
            f"bisa sizing normal."))
    else:
        checks.append(AlgoCheck(
            "Ekuitas minimal", False,
            f"Ekuitas {equity:,.0f} < ambang bawah {min_eq:,.0f} — risk.py "
            f"menolak SETIAP order (lot < volume_min). Tampilan 'ON' dari "
            f"toolbar ini menipu: order tetap NO_MONEY.",
            f"Top up dana ke minimal {min_eq:,.0f} (ATR rendah) / "
            f"{target_eq:,.0f} (ATR tinggi)."))

    return AlgoStatus(checks=checks, trade_allowed=trade_allowed,
                      trade_api_ok=not trade_api_disabled, equity_ok=equity >= target_eq,
                      equity=equity, equity_floor_lo=min_eq, equity_floor_hi=target_eq,
                      active_mode=mode, active_preset=preset)


def read_algo_status(
    terminal_info: Any | None = None,
    account_info: Any | None = None,
    symbol_spec: SymbolSpec | None = None,
    atr: float | None = None,
    manual_override: bool | None = None,
) -> AlgoStatus:
    """Baca ceklist dari objek MT5 yang diINJEKSIKAN — nol koneksi di sini.

    GUI/dashboard meneruskan `mt5.terminal_info()`, `mt5.account_info()`, dan
    `bot.mt5_client.symbol_spec()` yang sudah terkoneksi (atau None). Parameter
    risiko & formula ekuitas dibaca dari `CONFIG` — bukan disalin ke HTML/GUI.
    `atr` optional; None -> pakai estimasi ATR XAUUSDm.

    `manual_override` optional -- pernyataan MANUAL user via checkbox GUI:
    True = "saya sudah aktifkan AutoTrading di MT5" (paksa hijau);
    False = "saya belum aktifkan" (paksa merah);
    None = pakai flag `terminal.trade_allowed` (perilaku otomatis).
    Diperlukan karena MT5 build 6182+ (Exness) melaporkan flag mentah tidak
    sinkron dgn toolbar — user meminta ceklist manual sebagai KEBENARAN.
    """
    # Perilaku saat tidak ada koneksi = semua cek merah (tidak menipu ON).
    flag_trade_allowed = bool(
        getattr(terminal_info, "trade_allowed", False)) if terminal_info else False
    # Manual override user > flag mentah MT5 (flag terbukti tak dapat dipercaya).
    trade_allowed = bool(manual_override) if manual_override is not None else flag_trade_allowed
    # tradeapi_disabled (SATU kata, tanpa underscore bawah) — nama persisnya di
    # MT5 (lihat scripts/check_autotrading.py:91). Saat tanpa koneksi, anggap
    # API ikut tak terverifikasi -> merah.
    trade_api_disabled = bool(
        getattr(terminal_info, "tradeapi_disabled", False)) if terminal_info else True

    equity = 0.0
    if account_info is not None:
        equity = float(getattr(account_info, "equity", 0.0))

    # Nilai uang pergerakan 1,0 harga utk 1,0 lot. Live membaca dari
    # get_symbol_spec().money_per_price_unit; profil akun jadi default & fallback
    # (akun cent: nilai lebih kecil -> ambang ekuitas ikut turun). Nama argumen
    # equity_floor tetap price_unit_value untuk konsisten dgn account_profiles.
    price_unit = float(
        price_unit_value(symbol="XAUUSDm", default=100.0))
    volume_min = 0.01           # default XAUUSDm
    if symbol_spec is not None:
        price_unit = float(getattr(symbol_spec, "money_per_price_unit", price_unit))
        volume_min = float(getattr(symbol_spec, "volume_min", volume_min))

    slm = float(CONFIG.risk.sl_atr_mult)
    risk = float(CONFIG.risk.risk_per_trade_pct)
    atr_lo, atr_hi = (atr or ATR_EST_LOW), (atr or ATR_EST_HIGH)
    if atr is not None:
        atr_lo = atr_hi = atr

    floor_lo = equity_floor(slm, risk, volume_min, price_unit, atr_lo)
    floor_hi = equity_floor(slm, risk, volume_min, price_unit, max(atr_lo, atr_hi))

    return _eval_checks(trade_allowed, trade_api_disabled, equity,
                        floor_lo, floor_hi,
                        mode=str(CONFIG.decision.mode), preset=str(CONFIG.decision.style))


def summary_map(status: AlgoStatus) -> dict[str, Any]:
    """Ringkasan JSON ringan utk dashboard & GUI (TIDAK mengirim order)."""
    return {
        "ok": status.ok,
        "ready_label": status.ready_label,
        "checks": [
            {"name": c.name, "ok": c.ok, "detail": c.detail, "guide": c.guide}
            for c in status.checks
        ],
        "trade_allowed": status.trade_allowed,
        "trade_api_ok": status.trade_api_ok,
        "equity_ok": status.equity_ok,
        "equity": round(status.equity, 2),
        "equity_floor_lo": round(status.equity_floor_lo, 2),
        "equity_floor_hi": round(status.equity_floor_hi, 2),
        "active_mode": status.active_mode,
        "active_preset": status.active_preset,
    }