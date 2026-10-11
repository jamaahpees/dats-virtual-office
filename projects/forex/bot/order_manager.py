"""Eksekusi order ke MT5 -- SATU-SATUNYA modul yang memanggil mt5.order_send().

Aturan arsitektur #3: modul ini menerima `OrderPlan` yang SUDAH lolos seluruh
pemeriksaan `bot.risk` -- ia tidak menghitung risiko sendiri, hanya mengeksekusi
apa yang sudah diputuskan.

Sebelum mengirim apa pun, WAJIB mengecek `mt5.terminal_info().trade_allowed` --
tombol "AutoTrading" di toolbar terminal bisa mati kapan saja (manual oleh
pengguna, atau kebijakan broker), dan tanpa pengecekan eksplisit, order_send()
akan gagal dengan retcode yang membingungkan alih-alih pesan yang jelas.

Akun `Exness-MT5Trial17` yang dipakai proyek ini bermode HEDGING
(account_info().margin_mode == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING) -- posisi
dilacak per ticket, bukan sekadar eksposur bersih per simbol.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from bot.core.contracts import LONG, SHORT, direction_name
from bot.execution_log import trace
from bot.risk import OrderPlan

__all__ = [
    "OrderExecutionError",
    "ExecutionResult",
    "check_autotrading_enabled",
    "send_market_order",
    "close_position",
    "modify_position_sltp",
    "get_open_positions_by_magic",
]

# Retcode transient -- layak dicoba ulang dengan harga/waktu baru.
RETRYABLE_RETCODES = {
    10004,  # REQUOTE
    10012,  # TIMEOUT
    10020,  # PRICE_CHANGED
    10024,  # TOO_MANY_REQUESTS
    10031,  # CONNECTION
    10029,  # FROZEN — posisi/order dibekukan sesaat (mis. sehabis dibuka);
            #         dilarang trade ops sementara, retry setelah <detik> lolos.
            #         Terlihat nyata di demo (2026-09-13): partial close 2 detik
            #         setelah BUY → FROZEN; lengah ini membuat close_position
            #         "bertabrakan" posisi yang baru ditutup SL tanpa bisa retry.
}


class OrderExecutionError(RuntimeError):
    """Order gagal dieksekusi -- baik karena tidak bisa mengirim sama sekali,
    maupun retcode fatal yang tidak layak diulang."""


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    retcode: int
    retcode_name: str
    ticket: int | None
    volume: float | None
    price: float | None
    comment: str
    retries: int


def _retcode_name(code: int) -> str:
    """Introspeksi konstanta TRADE_RETCODE_* -- tidak butuh koneksi live, hanya
    membaca nilai statis yang sudah dikompilasi ke paket."""
    import MetaTrader5 as mt5

    for name in dir(mt5):
        if name.startswith("TRADE_RETCODE_") and getattr(mt5, name) == code:
            return name.removeprefix("TRADE_RETCODE_")
    return f"UNKNOWN({code})"


def _pick_filling_mode(symbol_filling_mode: int) -> int:
    """Bitmask symbol_info().filling_mode: bit0=FOK(1), bit1=IOC(2).

    IOC lebih disukai (izinkan partial fill, batalkan sisa yang tidak
    terpenuhi) -- turun ke FOK bila broker hanya mendukung itu, dan RETURN
    sebagai fallback terakhir untuk broker/mode lama yang tidak mengisi bitmask
    ini sama sekali.
    """
    import MetaTrader5 as mt5

    if symbol_filling_mode & 2:
        return mt5.ORDER_FILLING_IOC
    if symbol_filling_mode & 1:
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_RETURN


def check_autotrading_enabled() -> None:
    """Gerbang wajib sebelum order_send() apa pun. Ini BUKAN bagian dari
    bot.risk (yang menjawab "apakah boleh entry secara finansial") -- ini
    murni pemeriksaan operasional bahwa terminal siap mengeksekusi sama sekali.
    """
    import MetaTrader5 as mt5

    ti = mt5.terminal_info()
    if ti is None:
        code, desc = mt5.last_error()
        raise OrderExecutionError(
            f"mt5.terminal_info() gagal (kode {code}: {desc}). Pastikan sudah connect()."
        )
    if not ti.trade_allowed:
        raise OrderExecutionError(
            "AutoTrading tidak aktif di terminal -- klik tombol 'AutoTrading' di "
            "toolbar MT5, dan pastikan 'Allow Algo Trading' dicentang di "
            "Tools > Options > Expert Advisors. Order TIDAK dikirim."
        )


def send_market_order(
    plan: OrderPlan,
    symbol: str,
    deviation: int,
    magic: int,
    max_retries: int = 3,
    retry_delay_sec: float = 1.0,
) -> ExecutionResult:
    """Kirim order pasar sesuai `plan`.

    Retry HANYA untuk retcode transient (requote, timeout, price changed,
    connection, too many requests). Retcode fatal (no money, invalid stops,
    market closed, dsb.) langsung dikembalikan sebagai kegagalan tanpa diulang
    -- mengulang error permanen hanya membuang waktu di kondisi pasar bergerak.
    """
    import MetaTrader5 as mt5

    check_autotrading_enabled()

    info = mt5.symbol_info(symbol)
    if info is None:
        raise OrderExecutionError(f"symbol_info({symbol!r}) mengembalikan None")

    order_type = mt5.ORDER_TYPE_BUY if plan.direction == LONG else mt5.ORDER_TYPE_SELL
    filling = _pick_filling_mode(info.filling_mode)
    trace(
        "open",
        symbol=symbol, magic=magic, direction="LONG" if plan.direction == LONG else "SHORT",
        lot=plan.lot, entry=plan.entry_price, sl=plan.sl, tp=plan.tp, deviation=deviation,
    )

    for attempt in range(1, max_retries + 1):
        request: dict[str, Any] = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": plan.lot,
            "type": order_type,
            "price": plan.entry_price,
            "sl": plan.sl,
            "tp": plan.tp,
            "deviation": deviation,
            "magic": magic,
            "comment": f"hanztrade-{plan.name.lower()}",
            "type_filling": filling,
            "type_time": mt5.ORDER_TIME_GTC,
        }
        trace("open_attempt", attempt=attempt, price=plan.entry_price)
        result = mt5.order_send(request)

        if result is None:
            code, desc = mt5.last_error()
            if attempt < max_retries:
                time.sleep(retry_delay_sec)
                continue
            trace("open_fail", last_error=desc, attempts=attempt)
            raise OrderExecutionError(
                f"order_send() mengembalikan None setelah {attempt} percobaan "
                f"(kode {code}: {desc})"
            )

        if result.retcode == mt5.TRADE_RETCODE_DONE:
            trace("open_done", ticket=result.order, volume=result.volume,
                  price=result.price, retries=attempt - 1)
            return ExecutionResult(
                success=True, retcode=result.retcode, retcode_name="DONE",
                ticket=result.order, volume=result.volume, price=result.price,
                comment=result.comment, retries=attempt - 1,
            )

        if result.retcode in RETRYABLE_RETCODES and attempt < max_retries:
            trace("open_retry", attempt=attempt, retcode=_retcode_name(result.retcode))
            time.sleep(retry_delay_sec)
            continue

        trace("open_fail", retcode=_retcode_name(result.retcode), attempts=attempt,
              retryable=False)
        return ExecutionResult(
            success=False, retcode=result.retcode,
            retcode_name=_retcode_name(result.retcode),
            ticket=None, volume=None, price=None,
            comment=result.comment, retries=attempt - 1,
        )

    trace("open_fail", error="max_retries_exceeded", attempts=max_retries)
    raise OrderExecutionError(f"Gagal mengirim order setelah {max_retries} percobaan")


def close_position(
    ticket: int, symbol: str, volume: float, position_direction: int,
    deviation: int, magic: int,
    max_retries: int = 3,
    retry_delay_sec: float = 1.0,
) -> ExecutionResult:
    """Tutup posisi via ticket -- arah order penutup adalah KEBALIKAN posisi asal
    (tutup LONG = SELL, tutup SHORT = BUY).

    Retry sama dengan `send_market_order` (HANYA retcode transient, termasuk
    FROZEN/REQUOTE/TIMEOUT/PRICE_CHANGED/CONNECTION). Ditemukan pada uji nyata
    demo 2026-09-13: `close_position` dulu TIDAK punya retry (send & modify
    punya) — saat partial close memukul posisi yang baru saja dipindah SL dan
    broker membekukan sementara, ia gagal permanen tanpa percobaan ulang.
    """
    import MetaTrader5 as mt5

    # Validasi argumen dulu -- prasyarat murni pemanggil, tidak bergantung
    # koneksi, jadi harus gagal duluan sebelum cek konektivitas apa pun.
    if position_direction == LONG:
        close_type_name = "SELL"
    elif position_direction == SHORT:
        close_type_name = "BUY"
    else:
        raise ValueError(f"position_direction harus LONG/SHORT, bukan {position_direction!r}")

    check_autotrading_enabled()

    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        raise OrderExecutionError(f"symbol_info_tick({symbol!r}) mengembalikan None")

    info = mt5.symbol_info(symbol)
    if info is None:
        raise OrderExecutionError(f"symbol_info({symbol!r}) mengembalikan None")

    close_type, price = (
        (mt5.ORDER_TYPE_SELL, tick.bid) if close_type_name == "SELL"
        else (mt5.ORDER_TYPE_BUY, tick.ask)
    )

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": close_type,
        "position": ticket,
        "price": price,
        "deviation": deviation,
        "magic": magic,
        "comment": "hanztrade-close",
        "type_filling": _pick_filling_mode(info.filling_mode),
        "type_time": mt5.ORDER_TIME_GTC,
    }
    trace("close", ticket=ticket, symbol=symbol, volume=volume,
          direction=close_type_name, price=price, magic=magic)

    for attempt in range(1, max_retries + 1):
        trace("close_attempt", attempt=attempt, price=price)
        result = mt5.order_send(request)

        if result is None:
            code, desc = mt5.last_error()
            if attempt < max_retries:
                time.sleep(retry_delay_sec)
                continue
            trace("close_fail", ticket=ticket, last_error=desc, attempts=attempt)
            raise OrderExecutionError(
                f"order_send() (close) mengembalikan None setelah {attempt} percobaan "
                f"(kode {code}: {desc})"
            )

        if result.retcode == mt5.TRADE_RETCODE_DONE:
            trace("close_done", ticket=result.order, volume=result.volume,
                  price=result.price, retries=attempt - 1)
            return ExecutionResult(
                success=True, retcode=result.retcode, retcode_name="DONE",
                ticket=result.order, volume=result.volume, price=result.price,
                comment=result.comment, retries=attempt - 1,
            )

        # Retcode transien (REQUOTE/TIMEOUT/PRICE_CHANGED/TOO_MANY/FROZEN/CONNECTION)
        # → coba lagi dengan harga tick paling segar. Untuk menghindari mengulang
        # harga yang menyebabkan FROZEN pada posisi baru, BACA ULANG tick tiap
        # retry: cette `price` di atas adalah snapshot saat masuk fungsi.
        if result.retcode in RETRYABLE_RETCODES and attempt < max_retries:
            trace("close_retry", ticket=ticket, retcode=_retcode_name(result.retcode))
            time.sleep(retry_delay_sec)
            tick = mt5.symbol_info_tick(symbol)
            if tick is not None:
                price = tick.bid if close_type_name == "SELL" else tick.ask
                request["price"] = price
            continue

        trace("close_fail", ticket=ticket, retcode=_retcode_name(result.retcode),
              attempts=attempt, retryable=False)
        return ExecutionResult(
            success=False, retcode=result.retcode,
            retcode_name=_retcode_name(result.retcode),
            ticket=None, volume=None, price=None,
            comment=result.comment, retries=attempt - 1,
        )

    trace("close_fail", ticket=ticket, error="max_retries_exceeded", attempts=max_retries)
    raise OrderExecutionError(f"Gagal menutup posisi {ticket} setelah {max_retries} percobaan")


def modify_position_sltp(
    ticket: int,
    symbol: str,
    sl: float | None,
    tp: float | None,
    deviation: int,
    magic: int,
    max_retries: int = 3,
    retry_delay_sec: float = 1.0,
) -> ExecutionResult:
    """Ubah SL/TP posisi terbuka via `TRADE_ACTION_SLTP` (trailing SL).

    Backing & asimetri: tidak ada `type` di request (order ini bukan deal buku
    order — hanya menyetel stop), dan broker menolak SL/TP di sisi yang salah
    dari harga pasar, jadi pemanggil wajib menyetor harga bid/ask yang benar.

    Retry sama dengan `send_market_order` ( hanya retcode transient ). SL/TP
    ditarik ke server (aturan #7) — tidak pernah hanya hidup di logika Python.
    """
    import MetaTrader5 as mt5

    # Validasi argumen dulu — prasyarat murni pemanggil, tidak bergantung
    # koneksi, jadi harus gagal duluan sebelum cek konektivitas apa pun.
    if sl is None and tp is None:
        raise ValueError("modify_position_sltp: sl dan tp keduanya None — tidak ada yang diubah")

    check_autotrading_enabled()

    # MT5 `TRADE_ACTION_SLTP`: mengirim 0.0 pada salah satu field = HAPUS stop itu
    # dari server, bukan "biarkan seperti sekarang". Karena itu field yang TIDAK
    # diubah (None) wajib diisi nilai stop yang masih berjalan di server, supaya
    # modify SL saja tidak menghapus TP (dan sebaliknya).
    if sl is None or tp is None:
        positions = mt5.positions_get(ticket=ticket)
        # positions_get() mengembalikan None pada GALAT transient (terminal
        # sedang busy, IPC contention antara 3 runner + GUI + dashboard).
        # Aturan v0.19: galat TIDAK boleh dipet ke nilai kosong yang punya arti
        # sah. Memetakan None -> "posisi tidak ada" berarti sl/tp tidak bisa
        # diisi balik, dan request akan mengirim `tp=0.0` yang bagi broker sama
        # dengan HAPUS TP pada posisi profit. Lebih baik gagal bersih daripada
        # diam-diam menghapus TP.
        if positions is None:
            code, desc = mt5.last_error()
            raise OrderExecutionError(
                f"positions_get(ticket={ticket}) gagal membaca SL/TP aktual "
                f"(kode {code}: {desc}) — TP tidak diubah; tahap ini dilewati."
            )
        if positions:
            cur = positions[0]
            if sl is None:
                sl = float(cur.sl)
            if tp is None:
                tp = float(cur.tp)

    # Masih kosong (posisi sudah tertutup antara baca dan kirim) → gagal bersih.
    if not sl and not tp:
        raise OrderExecutionError(
            f"modify_position_sltp: posisi tiket {ticket} tidak ditemukan — "
            "tidak ada SL/TP yang bisa dipertahankan"
        )

    request: dict[str, Any] = {
        "action": mt5.TRADE_ACTION_SLTP,
        "symbol": symbol,
        "position": ticket,
        "sl": sl if sl is not None else 0.0,
        "tp": tp if tp is not None else 0.0,
        "deviation": deviation,
        "magic": magic,
        "comment": "hanztrade-trail",
        "type_filling": mt5.ORDER_FILLING_IOC,
        "type_time": mt5.ORDER_TIME_GTC,
    }
    trace("modify", ticket=ticket, symbol=symbol, sl=sl, tp=tp, magic=magic,
          deviation=deviation)

    for attempt in range(1, max_retries + 1):
        trace("modify_attempt", ticket=ticket, attempt=attempt, sl=sl, tp=tp)
        result = mt5.order_send(request)

        if result is None:
            code, desc = mt5.last_error()
            if attempt < max_retries:
                time.sleep(retry_delay_sec)
                continue
            trace("modify_fail", ticket=ticket, last_error=desc, attempts=attempt)
            raise OrderExecutionError(
                f"order_send() (sltp) mengembalikan None setelah {attempt} percobaan "
                f"(kode {code}: {desc})"
            )

        if result.retcode == mt5.TRADE_RETCODE_DONE:
            trace("modify_done", ticket=result.order, price=result.price,
                  retries=attempt - 1)
            return ExecutionResult(
                success=True, retcode=result.retcode, retcode_name="DONE",
                ticket=result.order, volume=None, price=result.price,
                comment=result.comment, retries=attempt - 1,
            )

        if result.retcode in RETRYABLE_RETCODES and attempt < max_retries:
            trace("modify_retry", ticket=ticket, retcode=_retcode_name(result.retcode))
            time.sleep(retry_delay_sec)
            continue

        trace("modify_fail", ticket=ticket, retcode=_retcode_name(result.retcode),
              attempts=attempt, retryable=False)
        return ExecutionResult(
            success=False, retcode=result.retcode,
            retcode_name=_retcode_name(result.retcode),
            ticket=None, volume=None, price=None,
            comment=result.comment, retries=attempt - 1,
        )

    trace("modify_fail", ticket=ticket, error="max_retries_exceeded", attempts=max_retries)
    raise OrderExecutionError(f"Gagal modify SL/TP setelah {max_retries} percobaan")


def get_open_positions_by_magic(symbol: str, magic: int) -> list[dict]:
    """Rekonsiliasi posisi saat startup -- bot yang restart harus tahu posisi
    mana yang miliknya (magic number cocok), bukan menganggap tidak ada posisi
    sama sekali dan berpotensi entry ganda."""
    import MetaTrader5 as mt5

    positions = mt5.positions_get(symbol=symbol)
    # None = GALAT (IPC contention), BUKAN "tidak ada posisi". Memetakannya ke
    # [] membuat pemanggil (rekonsiliasi, loop live) menganggap posisi kosong
    # dan bisa entry ganda di akun HEDGING. Aturan v0.19: galat → gagal bersih.
    if positions is None:
        code, desc = mt5.last_error()
        raise OrderExecutionError(
            f"positions_get(symbol={symbol!r}) gagal (kode {code}: {desc}) — "
            "tidak bisa memastikan posisi terbuka"
        )
    return [p._asdict() for p in positions if p.magic == magic]
