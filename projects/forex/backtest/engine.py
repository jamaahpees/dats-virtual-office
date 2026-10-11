"""Mesin backtest — replay bar demi bar dengan biaya penuh sejak hari pertama.

BUKU_PUTIH.md bagian 2.2.a: PDF #2 mengabaikan spread, komisi, dan slippage di
SEMUA contoh backtest-nya. Kita tidak mengikutinya — CostModel di bawah wajib
dipakai, tidak ada mode "tanpa biaya".

Engine ini SENGAJA tidak mengimpor bot.news maupun bot.quant. Ia menerima
`decision_fn` sebagai parameter — sebuah fungsi yang mengubah (as_of, riwayat M15,
riwayat H4) menjadi Decision. Pemanggil (backtest/runner.py) yang merangkai
build_technical_view + build_fundamental_view + synthesize sesuai skenario yang
diuji. Dengan begitu, mekanisme replay dan biaya bisa diuji sepenuhnya terpisah
dari logika kedua jalur.

ATURAN WAKTU EKSEKUSI
---------------------
Keputusan diambil dari bar TERTUTUP ke-i (aturan arsitektur #4). Order dieksekusi
pada OPEN bar ke-(i+1) — mensimulasikan jeda nyata antara penutupan bar dan
eksekusi order, bukan mengasumsikan eksekusi instan pada harga close.

Sekali posisi terbuka, SL/TP diuji terhadap high/low tiap bar berikutnya. Bila
kedua level tersentuh pada bar yang sama, SL diasumsikan tersentuh lebih dulu —
asumsi konservatif untuk risiko, sesuai arah PDF #1 soal jangan meremehkan risiko.

BAR HTF DIPILIH MENURUT WAKTU TUTUPNYA
--------------------------------------
MT5 memberi label setiap bar pada waktu BUKA-nya. Karena itu bar H4 berlabel
12:00 baru selesai terbentuk pukul 16:00. Memilih bar HTF dengan `label <= as_of`
— cara yang dipakai sampai v0.9 — berarti pada as_of 13:30 filter tren membaca
`close` bar 12:00, yaitu harga pukul 16:00: look-ahead sampai satu bar HTF penuh.
Karena itu penyaringan di sini memakai waktu TUTUP bar HTF (label + durasi bar)
dibandingkan terhadap waktu tutup bar sinyal, bukan label lawan label.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np
import pandas as pd

from bot.core.contracts import FLAT, LONG, SHORT, Decision
from bot.quant.levels import order_block_sl_tp
from bot.risk import OrderPlan, RiskState, SymbolSpec, plan_order

__all__ = [
    "CostModel", "Trade", "BacktestResult", "DecisionFn", "run_backtest",
    "infer_bar_duration",
]


def infer_bar_duration(index: pd.DatetimeIndex) -> pd.Timedelta:
    """Durasi satu bar, diambil dari MEDIAN selisih antar label.

    Median, bukan minimum atau modus: akhir pekan, libur, dan bar yang hilang
    membuat sebagian selisih jauh lebih besar, tetapi selama mayoritas bar
    berjarak normal median tetap menunjuk durasi sebenarnya.
    """
    if len(index) < 2:
        raise ValueError("butuh minimal 2 bar untuk menyimpulkan durasi bar")
    d = pd.Series(index).diff().dropna().median()
    if pd.isna(d) or d <= pd.Timedelta(0):
        raise ValueError("durasi bar tidak bisa disimpulkan dari indeks ini")
    return pd.Timedelta(d)


class DecisionFn(Protocol):
    def __call__(
        self, as_of: pd.Timestamp, m15_history: pd.DataFrame, h4_history: pd.DataFrame
    ) -> Decision: ...


@dataclass(frozen=True)
class CostModel:
    """Model biaya transaksi. Semua nilai dalam satuan harga atau mata uang akun.

    spread_points        : WAJIB dikalibrasi dari distribusi spread nyata (Fase 0).
                            Ditulis dalam satuan harga (mis. 0,30 untuk XAUUSD),
                            bukan "point" MT5 mentah, agar tidak tercampur dengan
                            digit desimal simbol.
    commission_per_lot    : komisi round-turn per 1,0 lot.
    slippage_points       : slippage tambahan yang merugikan, per eksekusi.
    swap_long_per_lot_day : swap menginap untuk LONG, per lot per hari (bisa negatif).
    swap_short_per_lot_day: swap menginap untuk SHORT, per lot per hari (bisa positif —
                            asimetri yang tidak muncul di ketiga PDF berbasis saham).
    """

    spread_points: float
    commission_per_lot: float = 0.0
    slippage_points: float = 0.0
    swap_long_per_lot_day: float = 0.0
    swap_short_per_lot_day: float = 0.0
    # Bila diisi DAN DataFrame punya kolom 'spread' (dari MT5), spread dihitung
    # per-bar: spread_kolom * nilai ini. Jauh lebih jujur daripada konstanta --
    # pada XAUUSDm nyata, spread median 0,160 tapi maksimum 3,352 (21x median),
    # dan lonjakan itu terjadi persis saat news/likuiditas tipis, yaitu saat
    # sistem tren paling mungkin masuk. Konstanta menyembunyikan biaya ekor itu.
    bar_spread_point_size: float | None = None

    def half_spread(self) -> float:
        return self.spread_points / 2.0


@dataclass
class Trade:
    direction: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp | None
    entry_price: float
    exit_price: float | None
    lot: float
    sl: float
    tp: float
    exit_reason: str | None = None  # "tp" | "sl" | "eod_flat" | "end_of_data"
    swap_paid: float = 0.0
    commission_paid: float = 0.0
    # Diisi run_backtest saat posisi ditutup, dengan money_per_price_unit simbol
    # yang benar. Tidak dihitung sebagai properti agar tidak ada konstanta kontrak
    # yang diam-diam di-hardcode di sini.
    gross_pnl: float | None = None
    rationale: dict = field(default_factory=dict)

    @property
    def is_open(self) -> bool:
        return self.exit_price is None

    @property
    def net_pnl(self) -> float | None:
        if self.gross_pnl is None:
            return None
        return self.gross_pnl - self.commission_paid + self.swap_paid


@dataclass
class BacktestResult:
    trades: list[Trade]
    equity_curve: pd.Series
    initial_equity: float
    final_equity: float
    n_bars_processed: int
    # Field lanjutan untuk backtest tersusun (chunked/resume). Diisi run_backtest
    # hanya saat `stop_bar_loc` dipakai; None di backtest penuh agar pola
    # 'if result.open_trade: ...' tetap aman di pemanggil lama.
    open_trade: Trade | None = None
    risk_state: RiskState | None = None
    segmen_is_final: bool | None = None

    @property
    def closed_trades(self) -> list[Trade]:
        return [t for t in self.trades if not t.is_open]

    def summary(self) -> dict:
        closed = self.closed_trades
        if not closed:
            return {
                "n_trades": 0, "total_pnl": 0.0, "win_rate": float("nan"),
                "profit_factor": float("nan"), "max_drawdown_pct": 0.0, "sharpe": float("nan"),
            }

        pnls = np.array([t.net_pnl for t in closed], dtype=float)
        wins = pnls[pnls > 0]
        losses = pnls[pnls <= 0]

        gross_win = wins.sum() if len(wins) else 0.0
        gross_loss = -losses.sum() if len(losses) else 0.0

        eq = self.equity_curve
        running_max = eq.cummax()
        drawdown = (running_max - eq) / running_max.replace(0, np.nan)
        max_dd = float(drawdown.max(skipna=True) * 100.0) if len(eq) else 0.0

        daily = eq.resample("1D").last().dropna().pct_change().dropna()
        sharpe = (
            float(daily.mean() / daily.std(ddof=1) * np.sqrt(252))
            if len(daily) > 1 and daily.std(ddof=1) > 0
            else float("nan")
        )

        return {
            "n_trades": len(closed),
            "total_pnl": float(pnls.sum()),
            "win_rate": float(len(wins) / len(closed) * 100.0),
            "profit_factor": float(gross_win / gross_loss) if gross_loss > 0 else float("inf"),
            "max_drawdown_pct": max_dd,
            "sharpe": sharpe,
        }


def first_killswitch_breach(
    equity_curve: pd.Series, killswitch_pct: float
) -> tuple[pd.Timestamp | None, float]:
    """Kapan kill switch akan menyala pertama kali, dan berapa drawdown puncaknya.

    Dipakai oleh skrip evaluasi yang sengaja berjalan TANPA limit (lihat
    `BUKU_PUTIH.md` 7.2.2): mengukur strategi dan menerapkan circuit breaker
    adalah dua pertanyaan berbeda, tapi pembaca tetap harus tahu bahwa jalan
    yang baru saja diukur akan dihentikan operator di tengah jalan.

    Mengembalikan `(None, max_dd)` bila ambang tidak pernah tertembus.
    """
    if not len(equity_curve):
        return None, 0.0
    running_max = equity_curve.cummax()
    dd = (running_max - equity_curve) / running_max.replace(0, np.nan) * 100.0
    tembus = dd[dd >= killswitch_pct]
    return (None if tembus.empty else tembus.index[0]), float(dd.max(skipna=True))


def lapor_killswitch(equity_curve: pd.Series, killswitch_pct: float, indent: str = "  ") -> None:
    """Cetak baris standar "kapan operator akan menghentikan ini" untuk skrip evaluasi."""
    saat, dd = first_killswitch_breach(equity_curve, killswitch_pct)
    if saat is None:
        print(f"{indent}Kill switch {killswitch_pct:.1f}%: tidak pernah tertembus "
              f"(max DD {dd:.2f}%).")
        return
    sisa = equity_curve.index[-1]
    print(f"{indent}Kill switch {killswitch_pct:.1f}%: TERTEMBUS pertama kali "
          f"{saat:%Y-%m-%d %H:%M} (max DD {dd:.2f}%).")
    print(f"{indent}  → Di live, perdagangan berhenti di titik itu sampai ada tinjauan "
          f"manual; sisa periode sampai {sisa:%Y-%m-%d} tidak akan pernah diperdagangkan.")


def _apply_daily_swap(trade: Trade, prev_time: pd.Timestamp, curr_time: pd.Timestamp,
                       cost_model: CostModel) -> float:
    """Hitung swap untuk setiap pergantian hari kalender UTC yang dilewati posisi."""
    if prev_time.date() == curr_time.date():
        return 0.0
    days_crossed = (curr_time.normalize() - prev_time.normalize()).days
    if days_crossed <= 0:
        return 0.0
    per_day = (
        cost_model.swap_long_per_lot_day if trade.direction == LONG
        else cost_model.swap_short_per_lot_day
    )
    return per_day * trade.lot * days_crossed


def run_backtest(
    m15: pd.DataFrame,
    h4: pd.DataFrame,
    decision_fn: DecisionFn,
    risk_state: RiskState,
    symbol_spec: SymbolSpec,
    cost_model: CostModel,
    warmup_bars: int,
    initial_equity: float = 10_000.0,
    from_risk_cfg=None,
    max_lookback_bars: int = 1500,
    bar_duration: pd.Timedelta | None = None,
    htf_bar_duration: pd.Timedelta | None = None,
    initial_open_trade: Trade | None = None,
    initial_trades: list[Trade] | None = None,
    initial_equity_points: list[tuple[pd.Timestamp, float]] | None = None,
    stop_bar_loc: int | None = None,
    force_close_at_end: bool = True,
) -> BacktestResult:
    """Jalankan replay bar demi bar.

    PARAMETER LANJUTAN UNTUK BACKTEST TERSUSUN (CHUNKED/RESUME)
    -----------------------------------------------------------
    `initial_open_trade`  : posisi yang MASIH terbuka saat segmen sebelumnya
                            berakhir. Tanpa ini, mengeksekusi segmen berturut-turut
                            akan membuang posisi yang belum ditutup di batas segmen.
    `initial_trades`      : daftar trade yang sudah tercatat dari segmen-segmen
                            sebelumnya. Segmen ini MENAMBAH trade baru ke daftar
                            itu; jangan diisi ulang dengan trade segmen yang sama
                            (duplikasi).
    `initial_equity_points`: titik-titik kurva ekuitas dari segmen sebelumnya.
                            Segmen ini menambah titiknya sendiri setelahnya.

    Bersama `max_lookback_bars`, ketiga parameter ini membuat backtest tersusun
    menjadi bit-identik dengan backtest penuh: setiap segmen hanya perlu diberi
    OVERLAP `max_lookback_bars` bar prefix (sebagai warmup), lalu `decision_fn`
    melihat riwayat yang persis sama dan ekuitas/state risiko/posisi terbuka
    dilanjutkan bukan direset. Bukti determinismenya di
    `tests/test_backtest_chunk.py`.

    m15, h4       : DataFrame OHLC, indeks DatetimeIndex UTC terurut menaik.
    decision_fn   : lihat DecisionFn — dirangkai pemanggil (backtest/runner.py).
    risk_state    : state risiko awal (biasanya RiskState kosong hari ini).
    warmup_bars   : jumlah bar M15 awal yang dilewati sebelum keputusan pertama
                    diambil (menyamai kebutuhan minimum indikator Jalur B).
    from_risk_cfg : bot.config.RiskConfig — dipisah dari parameter lain agar
                    signature tetap jelas parameter mana yang wajib.
    max_lookback_bars : jumlah bar riwayat maksimum yang diteruskan ke
                    decision_fn tiap iterasi.

                    KENAPA DIBATASI: tanpa ini, tiap bar menerima SELURUH riwayat
                    dan indikator dihitung ulang dari nol -- perilaku O(n^2) yang
                    pada 50.000 bar berarti ~1,25 miliar operasi. Walk-forward
                    (Fase 5) menjalankan puluhan backtest, jadi ini penghalang nyata.

                    KENAPA AMAN: EMA/ATR/ADX semuanya rekursi berbobot eksponensial.
                    Dengan burn-in 1500 bar, bobot data yang lebih tua dari itu pada
                    EMA span=200 tinggal ~1e-6 -- di bawah presisi harga mana pun.
                    Pastikan nilai ini beberapa kali lebih besar dari periode
                    indikator terpanjang yang dipakai decision_fn.
    bar_duration, htf_bar_duration :
                    durasi satu bar pada masing-masing timeframe. None = disimpulkan
                    dari median selisih label (lihat infer_bar_duration). Dipakai
                    untuk menentukan bar HTF mana yang sudah TERTUTUP pada saat
                    keputusan diambil — lihat catatan look-ahead di docstring modul.
    stop_bar_loc       : indeks bar (di m15) tempat replay BERHENTI. Bar
                    index[stop_bar_loc] adalah bar TUTUP terakhir yang diproses;
                    eksekusi (enter/exit/SL/TP) di open bar stop_bar_loc+1
                    TIDAK termasuk. None = sampai data habis (perilaku lama).
                    Untuk backtest tersusun: segmen ke-k memakai stop_bar_loc
                    yang sama dengan posisi akhir segmen k-1, sehingga bar
                    terakhir segmen sebelumnya tidak diproses dua kali.
    force_close_at_end : bila True (default), posisi yang masih buka di akhir
                    replay ditutup paksa di close bar index[stop_bar_loc]
                    (exit_reason "end_of_data") dan P&L-nya masuk ekuitas.
                    Untuk segmen non-final backtest tersusun, set False —
                    posisi itu harus menyeberang hidup ke segmen berikutnya
                    lewat return `open_trade`, bukan ditutup lalu dibuka ulang
                    (yang akan salah menghitung spread/komisi/slip).
    """
    if from_risk_cfg is None:
        raise ValueError("from_risk_cfg (RiskConfig) wajib diisi")
    risk_cfg = from_risk_cfg

    if warmup_bars < 1 or warmup_bars >= len(m15) - 1:
        raise ValueError("warmup_bars tidak valid untuk panjang data ini")

    if len(h4) < 2:
        raise ValueError("h4 butuh minimal 2 bar")

    sig_dur = bar_duration if bar_duration is not None else infer_bar_duration(m15.index)
    htf_dur = htf_bar_duration if htf_bar_duration is not None else infer_bar_duration(h4.index)

    # Waktu TUTUP tiap bar HTF (label MT5 = waktu buka). Di-cache di luar loop:
    # penjumlahan indeks pada 16.000 baris tidak boleh diulang tiap bar sinyal.
    htf_close_times = h4.index + htf_dur

    # Spread per-bar bila diminta DAN datanya ada; kalau tidak, pakai konstanta.
    bar_spreads = None
    if cost_model.bar_spread_point_size is not None:
        if "spread" not in m15.columns:
            raise ValueError(
                "bar_spread_point_size diisi tapi DataFrame M15 tidak punya kolom 'spread'"
            )
        bar_spreads = (
            m15["spread"].to_numpy(dtype=float) * cost_model.bar_spread_point_size
        )

    equity = initial_equity
    equity_points: list[tuple[pd.Timestamp, float]] = []
    if initial_equity_points is not None:
        # Lanjutan backtest tersusun: kurva ekuitas memakai titik-titik dari
        # segmen sebelumnya. Titik pertama segmen Ini (di bar warmup = dalam
        # wilayah overlap) TIDAK dikeluarkan lagi — ekuitynya sudah tercatat
        # oleh segmen sebelumnya; mengeluarkannya lagi akan menaruh nilai basi
        # pada timestamp yang sama, lalu dedupe keep="last" akan menimpanya
        # dengan nilai yang SALAH.
        equity_points = list(initial_equity_points)
        equity = equity_points[-1][1]
    else:
        equity_points = [(m15.index[warmup_bars], equity)]

    trades: list[Trade] = list(initial_trades) if initial_trades is not None else []
    open_trade = initial_open_trade
    state = risk_state

    n = len(m15)
    if stop_bar_loc is not None and not (0 <= stop_bar_loc <= n):
        raise ValueError(f"stop_bar_loc {stop_bar_loc} di luar [0, {n})")
    stop_i = n - 1 if stop_bar_loc is None else (n - 1 if stop_bar_loc > n - 1 else stop_bar_loc)
    for i in range(warmup_bars, stop_i):
        as_of = m15.index[i]
        next_time = m15.index[i + 1]
        next_open = float(m15["open"].iloc[i + 1])

        if bar_spreads is not None:
            half = float(bar_spreads[i + 1]) / 2.0
        else:
            half = cost_model.half_spread()
        bid = next_open - half
        ask = next_open + half

        # ── Kelola posisi terbuka: cek sentuh SL/TP pada bar berjalan ─────────
        if open_trade is not None:
            swap = _apply_daily_swap(open_trade, open_trade.entry_time, next_time, cost_model)
            open_trade.swap_paid += swap

            bar_high = float(m15["high"].iloc[i + 1])
            bar_low = float(m15["low"].iloc[i + 1])

            hit_sl = (bar_low <= open_trade.sl) if open_trade.direction == LONG else (bar_high >= open_trade.sl)
            hit_tp = (bar_high >= open_trade.tp) if open_trade.direction == LONG else (bar_low <= open_trade.tp)

            exit_reason = None
            exit_price = None
            if hit_sl:  # SL diprioritaskan bila keduanya tersentuh — asumsi konservatif.
                exit_reason = "sl"
                exit_price = open_trade.sl
            elif hit_tp:
                exit_reason = "tp"
                exit_price = open_trade.tp

            if exit_reason is not None:
                slip = cost_model.slippage_points * (1 if open_trade.direction == LONG else -1)
                open_trade.exit_price = exit_price - slip if exit_reason == "sl" else exit_price
                open_trade.exit_time = next_time
                open_trade.exit_reason = exit_reason
                open_trade.commission_paid = cost_model.commission_per_lot * open_trade.lot
                open_trade.gross_pnl = (
                    (open_trade.exit_price - open_trade.entry_price)
                    * open_trade.direction
                    * open_trade.lot
                    * symbol_spec.money_per_price_unit
                )
                equity += open_trade.net_pnl
                state = replace_open_positions(state, state.open_positions - 1)
                open_trade = None

        # ── State risiko ikut bergerak bersama ekuitas ────────────────────────
        # Tanpa baris ini `state` tetap memakai peak_equity dan
        # equity_at_day_start dari modal awal selamanya: `plan_order` memanggil
        # `rolled_to(...).with_equity(...)` di atas salinan basi itu, sehingga
        # drawdown selalu diukur dari MODAL AWAL, bukan dari puncak berjalan,
        # dan hari tidak pernah benar-benar berganti. Akibatnya kill switch dan
        # limit harian jadi kode mati di backtest — hasil yang dilaporkan
        # menggambarkan strategi TANPA limit, padahal live memakainya. Itu
        # melanggar janji "kode identik di backtest dan live".
        state = state.rolled_to(next_time, equity).with_equity(equity)

        # ── Cari peluang entry baru bila tidak sedang berposisi ───────────────
        if open_trade is None:
            lo = max(0, i + 1 - max_lookback_bars)
            m15_hist = m15.iloc[lo : i + 1]

            # Bar HTF dipakai hanya bila SUDAH TUTUP saat bar sinyal tutup
            # (as_of + sig_dur). Perbandingan label-lawan-label akan memasukkan
            # bar HTF yang masih berjalan -- lihat docstring modul.
            #
            # searchsorted (O(log n)), BUKAN h4[mask] -- boolean mask memindai
            # seluruh indeks H4 tiap bar; pada 50.000 iterasi x 16.147 baris H4
            # jadi ~800 juta operasi dan mendominasi total waktu backtest.
            h4_end = htf_close_times.searchsorted(as_of + sig_dur, side="right")
            h4_start = max(0, h4_end - max_lookback_bars)
            h4_hist = h4.iloc[h4_start:h4_end]
            if len(h4_hist) == 0:
                equity_points.append((next_time, equity))
                continue

            decision = decision_fn(as_of, m15_hist, h4_hist)
            atr_value = _last_atr(m15_hist)

            plan: OrderPlan | None = None
            if decision.direction != FLAT and atr_value is not None:
                structural_sl = None
                structural_tp = None
                if getattr(risk_cfg, "use_solid_order_blocks", False):
                    spread_val = cost_model.spread_points * symbol_spec.point
                    ob = order_block_sl_tp(
                        price=ask if decision.direction == LONG else bid,
                        direction=decision.direction,
                        df=m15_hist,
                        n=getattr(risk_cfg, "order_block_swing_n", 5),
                        front_run_buffer=getattr(risk_cfg, "order_block_buffer_points", 50.0) * symbol_spec.point,
                        spread_buffer=spread_val,
                    )
                    if np.isfinite(ob["sl"]):
                        structural_sl = ob["sl"]
                    if np.isfinite(ob["tp"]):
                        structural_tp = ob["tp"]

                plan = plan_order(
                    direction=decision.direction, equity=equity, bid=bid, ask=ask,
                    atr=atr_value, spec=symbol_spec, cfg=risk_cfg, state=state, now=next_time,
                    structural_sl=structural_sl,
                    structural_tp=structural_tp,
                )

            if plan is not None:
                open_trade = Trade(
                    direction=plan.direction, entry_time=next_time, exit_time=None,
                    entry_price=plan.entry_price, exit_price=None, lot=plan.lot,
                    sl=plan.sl, tp=plan.tp, rationale=decision.rationale,
                )
                trades.append(open_trade)
                state = replace_open_positions(state, state.open_positions + 1)

        equity_points.append((next_time, equity))

    if force_close_at_end and open_trade is not None and open_trade.is_open:
        # Tutup paksa posisi yang masih buka di akhir replay. Berlaku untuk
        # backtest penuh maupun segmen FINAL backtest tersusun. Segmen non-final
        # memanggil dengan force_close_at_end=False — posisi menyeberang hidup ke
        # segmen berikutnya lewat return `open_trade`.
        last_close = float(m15["close"].iloc[stop_i])
        last_time = m15.index[stop_i]
        open_trade.exit_price = last_close
        open_trade.exit_time = last_time
        open_trade.exit_reason = "end_of_data"
        open_trade.commission_paid = cost_model.commission_per_lot * open_trade.lot
        open_trade.gross_pnl = (
            (open_trade.exit_price - open_trade.entry_price)
            * open_trade.direction * open_trade.lot * symbol_spec.money_per_price_unit
        )
        equity += open_trade.net_pnl
        equity_points[-1] = (equity_points[-1][0], equity)

    idx, vals = zip(*equity_points)
    equity_curve = pd.Series(vals, index=pd.DatetimeIndex(idx), name="equity")
    equity_curve = equity_curve[~equity_curve.index.duplicated(keep="last")]

    result = BacktestResult(
        trades=trades, equity_curve=equity_curve, initial_equity=initial_equity,
        final_equity=equity, n_bars_processed=stop_i - warmup_bars,
    )
    # Field lanjutan untuk backtest tersusun (lihat docstring CHUNKED/RESUME).
    # Dipakai runner `scripts/preset_backtest_chunked.py`: segmen k menyimpan
    # state ini ke disk, segmen k+1 memuatnya lewat parameter initial_*.
    result.open_trade = open_trade
    result.risk_state = state
    result.segmen_is_final = None if stop_bar_loc is None else (stop_bar_loc >= n - 1)
    return result


def replace_open_positions(state: RiskState, value: int) -> RiskState:
    from dataclasses import replace
    return replace(state, open_positions=max(0, value))


def _last_atr(m15_hist: pd.DataFrame, period: int = 14) -> float | None:
    """ATR bar terakhir. Perataan Wilder valid begitu ada `period + 1` bar — nilainya
    memang belum "settled" sedini itu, tetapi engine memberi m15_hist SELURUH
    riwayat sampai bar saat ini (bukan jendela tetap), sehingga makin lama
    backtest berjalan, makin stabil nilainya. Ambang ini hanya menjaga dari bar
    yang jelas tidak cukup, bukan mensyaratkan pemanasan yang tidak realistis."""
    from bot.quant.indicators import atr as compute_atr

    if len(m15_hist) < period + 1:
        return None
    a = compute_atr(m15_hist, period).iloc[-1]
    return float(a) if np.isfinite(a) and a > 0 else None
