"""Safety trailing SL + partial close — logika MURNI (bot/quant/trail_logic.py).

Aturan #2 proyek: `news/`, `quant/`, dan `synthesis.py` adalah fungsi murni —
tidak menyentuh API MT5. Modul ini hanya mengkalkulasi; pemakai satu-satunya
(`bot/live_runner.py`) yang berhak mengirim modify/close ke broker.

Geometri perjalanan harga (asimetri long/short, konvensi `bot/core/contracts.py`):
- LONG:  f = (price - entry) / (tp - entry), price = bid
- SHORT: f = (entry - price) / (entry - tp), price = ask

Tahapan (TrailingConfig.stages_pct, default 20/40/60/80):
- stage <= be_start_pct (20) → SL ditarik ke titik impas (entry) dulu.
- stage >  be_start_pct (40/60/80) → SL "mengejar" harga terbaik sejak masuk
  (max bid utk LONG / min ask utk SHORT), dikurangi/menambah buffer.

Partial close "bagi empat tetapi porsi tutup terbalik semakin pendek semakin
dibesarkan": 10/20/30/40% posisi **asli** ditutup pada tahap 20/40/60/80.
Jatah kumulatif sampai tahap sekarang dibandingkan dengan yang sudah ditutup,
jadi bila harga melompati beberapa tahap, seluruh sisa jatah ditutup sekaligus
("yang terakhir berlaku").

PENTING — volume asli vs residual: MT5 `positions_get()` mengembalikan volume
**sisa** (residual) setelah tiap partial close. Pecahan 10/20/30/40% harus
dikali **volume asli**, bukan residual, kalau tidak total tutup tidak pernah
mencapai 100%. Volume asli dilacak di state (s.d. panggilan pertama).

State dipertahankan per ticket dalam dict yang dilewatkan pemakai:
{ticket: {"best": float, "orig_vol": float, "cum_closed": float,
          "stages": [float, ...]}}.

Dua-fase SAFE (v0.20): `plan_trailing_state` HANYA menghitung — ia
memperbarui `best` (monotonik, aman) tapi TIDAK mencatat tahap atau menaikkan
`cum_closed`. Pencatatan itu FASE KOMIT, `commit_trailing_state`, yang wajib
dipanggil pemakai HANYA setelah broker MENGONFIRMASI kesuksesan close + modify.
Bila salah satu gagal → tahap TIDAK tercatat → dicoba ulang di bar berikutnya
(utang partial tidak pernah hilang diam-diam). State boleh diserialkan ke disk
(diperbarui saat komit) sehingga watchdog restart tidak mengosongkannya — kalau
tidak, posisi yang sudah lewat tahap awal akan melikuidasi semua sekaligus.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bot.core.contracts import LONG, SHORT
from bot.trailing import TrailingConfig


@dataclass(frozen=True)
class TrailAction:
    """Aksi yang harus dieksekusi pemakai (triggered=True) atau no-op.

    `close_due_frac` adalah pecahan volume ASLI untuk tahap ini — dipakai
    `commit_trailing_state` agar cum_closed maju PERSIS sebesar rencana.
    `cum_closed` di sini adalah PROYEKSI setelah tahap: pemakai menampilkan
    untuk log, bukan nilai yang sudah terikat.
    """

    triggered: bool
    stage_pct: float = 0.0
    f: float = 0.0
    sl_to: float | None = None  # SL baru utk modify; None → tidak perlu modify
    partial_volume: float = 0.0  # lot residual utk ditutup sekarang
    close_due_frac: float = 0.0  # pecahan volume ASLI (bukan residual)
    cum_closed: float = 0.0  # PROYEKSI porsi volume ASLI tertutup setelah tahap
    reason: str = ""


def progress_fraction(position: dict, price: float) -> float:
    """Fraksi perjalanan harga dari entry menuju TP (0.0 = entry, 1.0 = TP).

    Negatif bila harga berada di sisi rugi (dibiarkan, pemanggil yang memilih
    kapan memicu). Bisa > 1.0 bila harga melewati TP sebelum close broker.
    """
    direction = position["direction"]
    entry = position["entry"]
    tp = float(position["tp"])
    if direction == LONG:
        denom = tp - entry
        if denom <= 0:
            return 0.0
        return (price - entry) / denom
    # SHORT
    denom = entry - tp
    if denom <= 0:
        return 0.0
    return (entry - price) / denom


def _best_price(position: dict, price: float, prev_best: float | None) -> float:
    """Ekstrem harga terbaik sejak posisi masuk (basis trailing)."""
    is_long = position["direction"] == LONG
    if prev_best is None:
        return price
    return max(prev_best, price) if is_long else min(prev_best, price)


def _clamp_sl(position: dict, price: float, raw_sl: float, sl_tp: float | None,
              cfg: TrailingConfig) -> float:
    """SL tidak boleh mundur melampaui SL broker saat ini, dan utk tahap trailing
    tidak boleh melewati entry (profit minimum 0) atau menyentuh harga (butuh
    jarak minimum)."""
    if cfg.min_trail_distance is not None:
        if position["direction"] == LONG:
            raw_sl = min(raw_sl, price - cfg.min_trail_distance)
        else:
            raw_sl = max(raw_sl, price + cfg.min_trail_distance)
    if position["direction"] == LONG:
        if sl_tp is not None and math.isfinite(sl_tp):
            raw_sl = max(raw_sl, sl_tp)
        return max(raw_sl, position["entry"])
    # SHORT
    if sl_tp is not None and math.isfinite(sl_tp):
        raw_sl = min(raw_sl, sl_tp)
    return min(raw_sl, position["entry"])


def plan_trailing_state(position: dict, price: float, cfg: TrailingConfig,
                        state: dict) -> TrailAction:
    """FASE 1 (hitung) — satu panggilan per posisi per iterasi loop live.

    `position` wajib berisi kunci: `ticket`, `direction` (LONG/SHORT), `entry`,
    `tp`, `volume` (sisa/residual saat ini), dan opsional `sl_tp`.
    `price` = bid utk LONG, ask utk SHORT (asimetri — kontrak `plan_order`).

    Tidak mencatat tahap — hanya memperbarui `best` (monotonik). Bila
    `triggered=True`, pemakai WAJIB mengeksekusi `sl_to`/`partial_volume` ke
    broker lalu memanggil `commit_trailing_state` HANYA setelah konfirmasi; bila
    broker gagal, jangan commit — tahap akan hetry di bar berikutnya.
    """
    ticket = position.get("ticket", 0)
    entry_state = state.setdefault(ticket, {})
    if "orig_vol" not in entry_state:
        entry_state["orig_vol"] = float(position.get("volume", 0.0))
    entry_state.setdefault("best", None)
    entry_state.setdefault("cum_closed", 0.0)
    entry_state.setdefault("stages", [])

    if not cfg.enabled:
        return TrailAction(triggered=False, reason="trailing nonaktif")

    # Posisi tanpa TP (0.0 / None / NaN) tidak punya target kemajuan — LONG
    # membuat f selalu 0 (trailing mati), SHORT membuat f positif yang MUSTIL
    # (mengejar target hantu). Jangan berlagak; berhenti bersih.
    tp = position.get("tp")
    if tp is None or not math.isfinite(float(tp)) or float(tp) <= 0.0:
        return TrailAction(
            triggered=False,
            reason="posisi tanpa TP (tp=%.2f) — trailing tidak bisa mengukur "
                   "kemajuan; nonaktif untuk tiket %s" % (
                       float(tp or 0.0), ticket),
        )

    f = progress_fraction(position, price)
    best = _best_price(position, price, entry_state["best"])
    entry_state["best"] = best
    if f < 0:
        return TrailAction(triggered=False, reason=f"harga di sisi rugi (f={f:.3f})")

    pct = f * 100.0
    fires = [s for s in cfg.stages_pct if s <= pct and s not in entry_state["stages"]]
    if not fires:
        nxt = _next_stage(cfg, entry_state["stages"])
        return TrailAction(
            triggered=False,
            reason=f"f={f:.3f} belum mencapai tahap berikutnya ({nxt:.0f}%)"
            if nxt else f"f={f:.3f}, seluruh tahap sudah dijalankan",
        )

    stage = max(fires)
    orig_vol = entry_state["orig_vol"]
    residual = float(position.get("volume", orig_vol))
    cum_target = _cumulative_fraction(cfg, stage)
    due_frac = min(cum_target - entry_state["cum_closed"], 1.0 - entry_state["cum_closed"])
    if due_frac <= 1e-12:
        return TrailAction(
            triggered=False,
            reason=f"jatah kumulatif tahap {stage:.0f}% sudah terpenuhi "
                   f"(cum={entry_state['cum_closed']:.3f})",
        )
    partial = min(due_frac * orig_vol, max(residual, 0.0))

    sl_to = None
    if stage == cfg.be_start_pct:
        # "Breakeven dulu" — SL ke titik impas, bukan ke harga terbaik.
        sl_to = position["entry"]
    elif stage > cfg.be_start_pct:
        # "Lalu kejar" — SL mengejar harga terbaik sejak masuk.
        raw = best - cfg.trail_buffer_units if position["direction"] == LONG \
            else best + cfg.trail_buffer_units
        sl_to = _clamp_sl(position, price, raw, position.get("sl_tp"), cfg)

    return TrailAction(
        triggered=True,
        stage_pct=stage,
        f=f,
        sl_to=sl_to,
        partial_volume=round(partial, 4),
        close_due_frac=round(due_frac, 6),
        cum_closed=round(entry_state["cum_closed"] + due_frac, 6),
        reason=(
            f"Tahap {stage:.0f}% tercapai (f={f:.3f}); tutup {due_frac * 100:.1f}%"
            f" dari {orig_vol:.2f} lot, SL -> {sl_to}"
        ),
    )


def commit_trailing_state(state: dict, ticket: int, action: TrailAction) -> None:
    """FASE 2 (komit) — catat tahap & cum_closed SETELAH broker mengonfirmasi.

    Satu-satunya cara `stages`/`cum_closed` maju. Dipanggil pemakai HANYA bila
    SEMUA operasi broker untuk tahap ini sukses (close partial DAN modify SL).
    Gagal salah satu → jangan panggil → tahap hetry di bar berikutnya.
    """
    if not action.triggered or action.close_due_frac <= 0.0:
        return
    es = state.setdefault(ticket, {})
    es["stages"] = sorted(set(es.setdefault("stages", []) + [action.stage_pct]))
    es["cum_closed"] = min(es.setdefault("cum_closed", 0.0) + action.close_due_frac, 1.0)


# ── Serialisasi state (ketahanan watchdog restart) ───────────────────────────

def serialize_trail_state(state: dict) -> dict:
    """Health checkable JSON view of the in-memory state."""
    return {
        str(ticket): {
            "best": es.get("best"),
            "orig_vol": es.get("orig_vol"),
            "cum_closed": es.get("cum_closed", 0.0),
            "stages": list(es.get("stages", [])),
        }
        for ticket, es in state.items()
    }


def load_trail_state(raw: object) -> dict:
    """Restore per-ticket state from a persisted dict (keys are strings)."""
    if not isinstance(raw, dict):
        return {}
    state: dict = {}
    for key, es in raw.items():
        if not isinstance(es, dict):
            continue
        try:
            ticket = int(key)
        except (TypeError, ValueError):
            continue
        state[ticket] = {
            "best": es.get("best"),
            "orig_vol": float(es.get("orig_vol", 0.0)),
            "cum_closed": float(es.get("cum_closed", 0.0)),
            "stages": [float(s) for s in es.get("stages", [])],
        }
    return state


def _cumulative_fraction(cfg: TrailingConfig, stage: float) -> float:
    """Porsi volume asli yang wajib tertutup kumulatif sampai tahap ini."""
    return round(
        sum(c for s, c in zip(cfg.stages_pct, cfg.close_fractions) if s <= stage),
        6,
    )


def _next_stage(cfg: TrailingConfig, done: list[float]) -> float | None:
    """Tahap berikutnya yang belum dijalankan (untuk pesan menunggu)."""
    for s in cfg.stages_pct:
        if s not in done:
            return s
    return None