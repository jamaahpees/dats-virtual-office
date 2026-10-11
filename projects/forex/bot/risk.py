"""Lapis risiko — gerbang terakhir sebelum order.

Aturan arsitektur #3: SEMUA order lewat modul ini. Tidak ada jalur pintas dari
synthesis.py ke order_send().

Position sizing memakai fixed fractional, bukan Kelly. PDF #1 menyebut ketiganya
(fixed fractional, Kelly, volatility-adjusted), tetapi Kelly membutuhkan estimasi
probabilitas menang dan payoff yang pada sampel kecil sangat tidak stabil dan
cenderung menghasilkan sizing berlebihan.

ASIMETRI LONG/SHORT
-------------------
Ketiga PDF referensi berbasis saham dan tidak membahas ini. Untuk CFD seperti XAUUSD:

  LONG  : masuk di ASK, keluar di BID. SL di bawah, diuji terhadap BID.
  SHORT : masuk di BID, keluar di ASK. SL di atas, diuji terhadap ASK.

Akibatnya SL short tersentuh lebih cepat sebesar spread dalam satuan bid — pada
instrumen ber-spread lebar seperti emas, ini bukan detail kecil.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime

from bot.config import RiskConfig
from bot.core.contracts import FLAT, LONG, SHORT, direction_name

__all__ = [
    "SymbolSpec",
    "OrderPlan",
    "RiskState",
    "calculate_lot",
    "compute_levels",
    "plan_order",
]


@dataclass(frozen=True)
class SymbolSpec:
    """Spesifikasi simbol dari mt5.symbol_info().

    JANGAN mengasumsikan nilainya — spesifikasi XAUUSD berbeda antar broker.
    Diisi saat runtime oleh mt5_client, atau manual di test.
    """

    name: str
    digits: int
    point: float
    volume_min: float
    volume_step: float
    volume_max: float
    trade_tick_value: float  # nilai uang per tick per 1,0 lot
    trade_tick_size: float   # besar satu tick dalam satuan harga
    trade_stops_level: int = 0  # jarak minimum SL/TP dari harga, dalam point

    @property
    def money_per_price_unit(self) -> float:
        """Nilai uang dari pergerakan harga sebesar 1,0 untuk 1,0 lot.

        Untuk XAUUSD dengan contract size 100 oz, nilainya 100 — tapi diturunkan
        dari tick_value/tick_size agar berlaku untuk simbol apa pun.
        """
        if self.trade_tick_size <= 0:
            raise ValueError(f"{self.name}: trade_tick_size tidak valid")
        return self.trade_tick_value / self.trade_tick_size

    @property
    def min_stop_distance(self) -> float:
        return self.trade_stops_level * self.point


@dataclass(frozen=True)
class OrderPlan:
    """Rencana order yang sudah lolos seluruh pemeriksaan risiko."""

    direction: int
    lot: float
    entry_price: float
    sl: float
    tp: float
    risk_amount: float
    sl_distance: float
    reasons: list[str]

    @property
    def name(self) -> str:
        return direction_name(self.direction)


@dataclass(frozen=True)
class RiskState:
    """State risiko harian. Dipersist ke disk agar restart tidak mereset limit."""

    day: str                      # YYYY-MM-DD (UTC)
    equity_at_day_start: float
    peak_equity: float
    realized_pnl_today: float = 0.0
    open_positions: int = 0
    killed: bool = False

    def rolled_to(self, now: datetime, equity: float) -> "RiskState":
        """Mulai hari baru bila tanggal UTC berganti. Kill switch TIDAK ikut direset —
        pemulihannya harus lewat intervensi manual."""
        today = now.strftime("%Y-%m-%d")
        if today == self.day:
            return self
        return RiskState(
            day=today,
            equity_at_day_start=equity,
            peak_equity=max(self.peak_equity, equity),
            realized_pnl_today=0.0,
            open_positions=self.open_positions,
            killed=self.killed,
        )

    def with_equity(self, equity: float) -> "RiskState":
        return replace(self, peak_equity=max(self.peak_equity, equity))

    def daily_loss_pct(self, equity: float) -> float:
        if self.equity_at_day_start <= 0:
            return 0.0
        return (self.equity_at_day_start - equity) / self.equity_at_day_start * 100.0

    def drawdown_pct(self, equity: float) -> float:
        if self.peak_equity <= 0:
            return 0.0
        return (self.peak_equity - equity) / self.peak_equity * 100.0


def _round_to_step(volume: float, step: float) -> float:
    if step <= 0:
        return volume
    # Pembulatan ke bawah: lebih baik berisiko sedikit di bawah target daripada di atas.
    steps = math.floor(round(volume / step, 9))
    return round(steps * step, 8)


def calculate_lot(
    equity: float,
    sl_distance: float,
    spec: SymbolSpec,
    cfg: RiskConfig,
) -> tuple[float, list[str]]:
    """Fixed fractional sizing.

        lot = (equity * risk%) / (jarak_SL * nilai_uang_per_satuan_harga)

    Dibulatkan KE BAWAH ke volume_step, lalu diklem ke volume_min/max dan hard_lot_cap.
    Mengembalikan (lot, catatan). lot = 0,0 berarti tidak boleh entry.
    """
    notes: list[str] = []

    if equity <= 0:
        return 0.0, ["equity tidak positif"]
    if sl_distance <= 0:
        return 0.0, ["jarak SL tidak positif"]

    risk_amount = equity * (cfg.risk_per_trade_pct / 100.0)
    loss_per_lot = sl_distance * spec.money_per_price_unit
    if loss_per_lot <= 0:
        return 0.0, ["nilai kerugian per lot tidak valid"]

    raw_lot = risk_amount / loss_per_lot
    lot = _round_to_step(raw_lot, spec.volume_step)

    if lot > spec.volume_max:
        lot = _round_to_step(spec.volume_max, spec.volume_step)
        notes.append(f"diklem ke volume_max {spec.volume_max}")

    # Pengaman terakhir terhadap bug sizing. Tidak pernah boleh dilampaui.
    if lot > cfg.hard_lot_cap:
        lot = _round_to_step(cfg.hard_lot_cap, spec.volume_step)
        notes.append(f"diklem ke hard_lot_cap {cfg.hard_lot_cap}")

    if lot < spec.volume_min:
        # Menaikkan ke volume_min berarti melanggar batas risiko yang ditetapkan.
        # Lebih baik tidak entry sama sekali.
        return 0.0, notes + [
            f"lot hasil hitung {raw_lot:.4f} di bawah volume_min {spec.volume_min}; "
            f"menaikkannya akan melanggar batas risiko {cfg.risk_per_trade_pct}%"
        ]

    return lot, notes


def compute_levels(
    direction: int,
    bid: float,
    ask: float,
    sl_distance: float,
    spec: SymbolSpec,
    cfg: RiskConfig,
    structural_sl: float | None = None,
    structural_tp: float | None = None,
) -> tuple[float, float, float]:
    """Hitung (harga_entry, SL, TP) dengan menghormati asimetri bid/ask.

    LONG  masuk di ASK; SL di bawah, TP di atas.
    SHORT masuk di BID; SL di atas, TP di bawah.

    Bila structural_sl atau structural_tp diberikan (Solid Order Block method),
    tingkat harga struktural tersebut diprioritaskan dengan tetap mematuhi
    min_stop_distance broker. Bila tidak, fallback ke ATR multiplier.
    """
    if direction not in (LONG, SHORT):
        raise ValueError("compute_levels hanya untuk LONG atau SHORT")
    if sl_distance <= 0:
        raise ValueError("sl_distance harus positif")

    distance = max(sl_distance, spec.min_stop_distance)
    tp_distance = distance * cfg.tp_r_multiple
    digits = spec.digits

    if direction == LONG:
        entry = ask
        if (
            structural_sl is not None
            and not math.isnan(structural_sl)
            and (entry - structural_sl) >= spec.min_stop_distance
        ):
            sl = round(structural_sl, digits)
        else:
            sl = round(entry - distance, digits)

        if (
            structural_tp is not None
            and not math.isnan(structural_tp)
            and structural_tp > entry
        ):
            tp = round(structural_tp, digits)
        else:
            tp = round(entry + tp_distance, digits)
    else:
        entry = bid
        if (
            structural_sl is not None
            and not math.isnan(structural_sl)
            and (structural_sl - entry) >= spec.min_stop_distance
        ):
            sl = round(structural_sl, digits)
        else:
            sl = round(entry + distance, digits)

        if (
            structural_tp is not None
            and not math.isnan(structural_tp)
            and structural_tp < entry
        ):
            tp = round(structural_tp, digits)
        else:
            tp = round(entry - tp_distance, digits)

    return round(entry, digits), sl, tp


def plan_order(
    *,
    direction: int,
    equity: float,
    bid: float,
    ask: float,
    atr: float,
    spec: SymbolSpec,
    cfg: RiskConfig,
    state: RiskState,
    now: datetime,
    margin_level_pct: float | None = None,
    structural_sl: float | None = None,
    structural_tp: float | None = None,
) -> OrderPlan | None:
    """Ubah arah keputusan menjadi rencana order, atau None bila ditolak.

    Mendukung penentuan level SL/TP berbasis Solid Order Block (candle body + front-run
    buffer). Bila structural_sl disediakan, sizing dihitung berdasarkan jarak SL
    struktural tersebut (dibatasi oleh trade_stops_level broker dan hard_lot_cap).
    """
    if direction == FLAT:
        return None

    state = state.rolled_to(now, equity).with_equity(equity)
    reasons: list[str] = []

    # ── Pemeriksaan yang membatalkan entry ────────────────────────────────────
    if state.killed:
        return None
    if state.drawdown_pct(equity) >= cfg.max_dd_killswitch_pct:
        return None
    if state.daily_loss_pct(equity) >= cfg.daily_loss_limit_pct:
        return None
    if state.open_positions >= cfg.max_open_positions:
        return None
    if margin_level_pct is not None and margin_level_pct < cfg.min_margin_level_pct:
        return None
    if cfg.flat_before_weekend and now.weekday() == 4 and now.hour >= 19:
        return None
    if atr <= 0 or bid <= 0 or ask <= 0 or ask < bid:
        return None

    entry_price = ask if direction == LONG else bid

    # ── Mode opsional: SL/TP berbasis % harga (bukan ATR/OB) ──────────────────
    # Hanya aktif bila cfg.sl_tp_mode == "percent". Default tetap "atr"/OB.
    # Keperluan: TF kuat H1/H4 yang jarak ATR relatif kecil scr point; %
    # stabil lintas rezim volatilitas.
    if cfg.sl_tp_mode == "percent":
        sl_distance = max(entry_price * cfg.sl_pct, spec.min_stop_distance)
        tp_distance = max(entry_price * cfg.tp_pct, spec.min_stop_distance)
        if direction == LONG:
            sl = round(entry_price - sl_distance, spec.digits)
            tp = round(entry_price + tp_distance, spec.digits)
        else:
            sl = round(entry_price + sl_distance, spec.digits)
            tp = round(entry_price - tp_distance, spec.digits)

        lot, notes = calculate_lot(equity, sl_distance, spec, cfg)
        reasons.extend(notes)
        if lot <= 0:
            return None

        risk_amount = lot * sl_distance * spec.money_per_price_unit
        return OrderPlan(
            direction=direction,
            lot=lot,
            entry_price=round(entry_price, spec.digits),
            sl=sl,
            tp=tp,
            risk_amount=risk_amount,
            sl_distance=sl_distance,
            reasons=reasons + [
                f"SL/TP mode persen: SL {cfg.sl_pct*100:g}%"
                f" / TP {cfg.tp_pct*100:g}% harga entry"
            ],
        )

    # ── Penentuan jarak SL: utamakan structural_sl bila valid ──────────────────
    sl_distance: float
    if structural_sl is not None and not math.isnan(structural_sl):
        candidate_dist = (entry_price - structural_sl) if direction == LONG else (structural_sl - entry_price)
        if candidate_dist > 0:
            if candidate_dist >= spec.min_stop_distance:
                sl_distance = candidate_dist
                reasons.append(f"SL berbasis solid order block ({structural_sl:.{spec.digits}f})")
            else:
                sl_distance = spec.min_stop_distance
                reasons.append(f"jarak SL order block dinaikkan ke trade_stops_level ({spec.trade_stops_level} point)")
        else:
            sl_distance = max(atr * cfg.sl_atr_mult, spec.min_stop_distance)
            reasons.append("structural_sl tidak valid arah -> fallback ATR")
    else:
        sl_distance = atr * cfg.sl_atr_mult
        if sl_distance < spec.min_stop_distance:
            sl_distance = spec.min_stop_distance
            reasons.append(f"jarak SL dinaikkan ke trade_stops_level ({spec.trade_stops_level} point)")

    lot, notes = calculate_lot(equity, sl_distance, spec, cfg)
    reasons.extend(notes)
    if lot <= 0:
        return None

    entry, sl, tp = compute_levels(
        direction,
        bid,
        ask,
        sl_distance,
        spec,
        cfg,
        structural_sl=structural_sl,
        structural_tp=structural_tp,
    )
    risk_amount = lot * sl_distance * spec.money_per_price_unit

    return OrderPlan(
        direction=direction,
        lot=lot,
        entry_price=entry,
        sl=sl,
        tp=tp,
        risk_amount=risk_amount,
        sl_distance=sl_distance,
        reasons=reasons,
    )
