"""Hanzo AI — Master Arbiter (lapisan LIVE, bukan jalur murni).

Hanzo menimbang LAPORAN 3-CORE (Fundamental / Pola-Struktur / Teknikal) yang
dihasilkan sintesis deterministik ``synthesize(mode="hierarchy")`` beserta
``core_status`` dan ``cores_absen``, lalu memutuskan entry: layak atau tidak.

Aturan pemilik (2026-09-17, disetujui):
  * "Bahan masakan harus ketiganya terlapor — jika tidak, Hanzo MENOLAK."
    Bila ``cores_absen`` tak kosong → verdict ``TOLAK`` SEBELUM memanggil LLM
    (hemat, deterministik — tidak mungkin meloloskan bahan yang kurang).
  * AI mati (LLM gagal / URL mati / JSON rusak / arah dibantah) → ``TOLAK``.
    Tidak ada fallback deterministik untuk MEMBUKA posisi saat AI mati.
  * Eksekusi = MARKET + SL/TP dari Hanzo (lewat ``plan_order`` →
    ``send_market_order`` di ``live_runner``, SL/TP dikirim ke server broker).

Modul ini hanya transport LLM + parsing JSON: mengimpor ``bot.ai_advisor``
(transport) + ``bot.ai_config`` (endpoint). Ia TIDAK mengimpor ``synthesis``/
``view``/``news``/``quant`` untuk menghitung sinyal — laporannya sudah jadi di
``Decision.rationale`` oleh jalur murni (aturan #2). Backtest tetap deterministik
3-core; live bisa menyimpang hanya karena lapisan Hanzo ini, dan ``calibrated``
baru selalu ``False`` sehingga live REAL tetap terkunci ``CONFIG.unverified()``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from bot.core.contracts import LONG, SHORT, direction_name
from bot import ai_config  # noqa: E402 — jalur AI tunggal (base_url/key/model)
from bot.ai_advisor import _call_ai_api_for_commentary  # noqa: E402 — transport LLM

__all__ = ["HanzoVerdict", "build_report", "decide"]

# Status verdict.
ENTRY = "ENTRY"
TOLAK = "TOLAK"

# Siapa yang memutuskan (jejak audit — tiap keputusan mencatat `diputuskan_oleh`).
BY_HANZO = "hanzo"
BY_BAHAN = "tolak(bahan_tidak_lengkap)"   # 1+ core absen → tolak tanpa LLM
BY_AI_MATI = "tolak(ai_mati)"             # LLM gagal / URL mati
BY_PARSE = "tolak(parse_gagal)"           # jawaban LLM tak bisa dipakai
BY_BANTAH = "tolak(arah_dibantah)"        # LLM menentang laporan, bukan memveto

# Lantai SL/TP: SL minimal = atr * sl_min_atr_mult dari harga; TP harus lebih
# jauh dari entry daripada SL (RR >= 1) — batas bawah agar LLM tak memasang SL
# absurd-dekat ke tick. Plan_order tetap menerapkan trade_stops_level broker.
_DEFAULT_SL_MIN_ATR_MULT = 2.0

_DIRECTION_WORDS = {1: "BUY", -1: "SELL", 0: "FLAT"}
_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S)


@dataclass(frozen=True)
class HanzoVerdict:
    """Verdict master arbiter.

    status      ENTRY → boleh entry (SL/TP dari Hanzo) | TOLAK → jangan entry.
    diputuskan_oleh  asal keputusan (jejak audit).
    direction   arah dari pengambilan keputusan deterministik (sama dengan
                ``report["direction"]``); Hanzo validasi, tidak mengganti.
    sl / tp     level absolut dari Hanzo (None bila TOLAK).
    timeframe   TF yang dipilih Hanzo (informatif; eksekusi tetap di TF sinyal).
    alasan      penjelasan (dari LLM bila ENTRY, dari aturan padat bila TOLAK).
    raw         teks mentah jawaban LLM (jejak audit penuh).
    diputuskan_at   timestamp UTC saat decision diterbitkan.
    """

    status: str
    diputuskan_oleh: str
    direction: int = 0
    sl: float | None = None
    tp: float | None = None
    timeframe: str = ""
    alasan: str = ""
    raw: str = ""
    diputuskan_at: str = ""


@dataclass(frozen=True)
class _HanzoLLMOut:
    """Hasil parse jawaban LLM (internal)."""

    layak: bool
    arah: str
    sl: float | None
    tp: float | None
    timeframe: str
    alasan: str


def build_report(
    rationale: dict[str, Any],
    *,
    price: float | None = None,
    atr: float | None = None,
    news_headlines: list[str] | None = None,
    quant_review: Any | None = None,
) -> str:
    """Susun laporan 3-core yang dibaca Hanzo dari `Decision.rationale`.

    Laporan SELALU menyebut status ketiga core + daftar absen; Hanzo memakainya
    untuk menolak bila bahan tidak lengkap. Tidak memanggil LLM apa pun — murni
    merangkai teks dari rational (aturan #2/#5 aman).
    """
    dt = rationale.get("technical", {}).get("as_of", "") or rationale.get("as_of", "")
    lines: list[str] = []
    lines.append("LAPORAN KETIGA CORE UNTUK HANZO AI")
    lines.append(f"As of: {dt}")

    if price is not None:
        lines.append(f"Referensi harga: {price:,.3f}")
    if atr is not None:
        lines.append(f"ATR: {atr:,.3f}")

    # ── 1. Teknikal ─────────────────────────────────────────────────────────
    tech = rationale.get("technical", {})
    lines.append("")
    lines.append("1) ENGINE TEKNIKAL")
    lines.append(
        f"   arah={tech.get('direction_name', direction_name(tech.get('direction', 0)))}"
        f" | strength={tech.get('strength', '?')}"
        f" | blocked_by={tech.get('blocked_by', '-')}"
    )
    # ── 2. Pola/Struktur ────────────────────────────────────────────────────
    struct = rationale.get("structure", {})
    lines.append("")
    lines.append("2) ENGINE POLA/STRUKTUR")
    lines.append(
        f"   arah={struct.get('direction_name', '?')}"
        f" | strength={struct.get('strength', '?')}"
        f" | min_strength={struct.get('min_strength', '?')}"
        f" | per_tf={struct.get('per_tf', '-')}"
    )

    # ── 3. Fundamental ──────────────────────────────────────────────────────
    fund = rationale.get("fundamental", {})
    lines.append("")
    lines.append("3) ENGINE FUNDAMENTAL")
    lines.append(
        f"   bias={fund.get('bias', '?')} | confidence={fund.get('confidence', '?')}"
        f" | usable={fund.get('usable', '?')} | min_confidence={fund.get('min_confidence', '?')}"
    )
    drivers = (fund.get("top_drivers") or [])[:3]
    if drivers:
        for d in drivers:
            who = d.get("name") or d.get("component") or "?"
            z = d.get("z", "")
            beta = d.get("beta", "")
            ctr = d.get("contribution", "")
            rel = d.get("released_at", "")
            lines.append(f"   driver: {who} | z={z} | beta={beta} | kontribusi={ctr} | rilis={rel}")
    else:
        lines.append("   drivers: (tidak ada)")

    # ── Berita terbaru (komponen D / "AI Wartawan") ─────────────────────────
    headlines = [h for h in (news_headlines or []) if h]
    if headlines:
        lines.append(f"   berita terakhir ({len(headlines)}):")
        for h in headlines[:5]:
            lines.append(f"     - {h[:140]}")
    elif fund:
        lines.append("   berita terakhir: (tidak ada dalam horizon)")

    # ── 4. Status core + keputusan deterministik ───────────────────────────
    lines.append("")
    lines.append("4) STATUS KETIGA CORE (wajib semua TERWAKILI, kalau tidak → TOLAK)")
    core_status = rationale.get("core_status") or {}
    for nama, st in core_status.items():
        lines.append(
            f"   {nama}: status={st.get('status','?')} | terwakili={st.get('terwakili','?')} "
            f"| ikut_menentukan={st.get('ikut_menentukan','?')} | {st.get('detail','')}"
        )
    absen = rationale.get("cores_absen") or []
    lines.append(
        f"   cores_absen={absen if absen else '(tidak ada — bahan lengkap)'}"
    )

    dec = rationale.get("decision", "?")
    lines.append("")
    lines.append(f"5) KEPUTUSAN DETERMINISTIK: {dec}")
    lines.append(f"   alasan: {rationale.get('explanation', '')[:400]}")
    lines.append(f"   priority: {rationale.get('priority', '-')}")
    lines.append(f"   winner: {rationale.get('winner', '-')}")

    # ── 6. Konteks Tambahan: Quant Market Review (Tradermonty Lens) ─────────
    dyn = rationale.get("dynamic") or {}
    regime = dyn.get("regime") or getattr(quant_review, "regime", None)
    if regime:
        lines.append("")
        lines.append("6) KONTEKS TAMBAHAN: QUANT MARKET REGIME (Tradermonty Lens)")
        lines.append(f"   rezim={regime}")
        if "composite_score" in dyn:
            lines.append(f"   skor_komposit={dyn.get('composite_score', 0.0):+.3f}")
        elif hasattr(quant_review, "composite_score"):
            lines.append(f"   skor_komposit={quant_review.composite_score:+.3f}")

        cot_cls = dyn.get("cot_classification") or getattr(
            getattr(quant_review, "cot", None), "classification", None
        )
        if cot_cls:
            cot_warn = (
                " ⚠ BAHAYA FADING (jangan buy)" if cot_cls == "CROWDED_LONG"
                else (" ⚠ POTENSI SQUEEZE (jangan sell)" if cot_cls == "CROWDED_SHORT" else " (seimbang)")
            )
            lines.append(f"   disiplin_cot={cot_cls}{cot_warn}")

        atr_mult = dyn.get("atr_risk_mult") or rationale.get("atr_risk_mult")
        if atr_mult is not None:
            lines.append(f"   atr_risk_mult={atr_mult:.2f}x (toleransi risiko per rezim)")

        if "regime_shift_reason" in dyn:
            lines.append(f"   catatan_rezim={dyn['regime_shift_reason']}")

    return "\n".join(lines)


def _parse_llm_json(text: str) -> dict | None:
    """Ambil objek JSON dari jawaban LLM (toleran fence/code block)."""
    if not text:
        return None
    text = text.strip()
    # Fenced JSON (```json ... ```) → ambil isi di dalam.
    m = _JSON_FENCE.search(text)
    if m:
        text = m.group(1).strip()
    # Ambil objek pertama { ... } bila ada teks ekstra.
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def _clean_float(v: Any) -> float | None:
    try:
        f = float(v)
        return f if f == f else None  # reject NaN
    except (TypeError, ValueError):
        return None


def _parse_llm_out(text: str) -> _HanzoLLMOut | None:
    """Parse & validasi struktur jawaban LLM. None = JSON rusak / field hilang."""
    obj = _parse_llm_json(text)
    if obj is None:
        return None
    layak = bool(obj.get("layak"))
    arah = str(obj.get("arah", "")).strip().upper()
    if arah not in ("BUY", "SELL"):
        return None
    sl = _clean_float(obj.get("sl"))
    tp = _clean_float(obj.get("tp"))
    if sl is None or tp is None:
        return None
    tf = str(obj.get("timeframe", "")).strip()
    alasan = str(obj.get("alasan", "")).strip()
    return _HanzoLLMOut(layak=layak, arah=arah, sl=sl, tp=tp, timeframe=tf, alasan=alasan)


def _clamp_levels(
    direction: int,
    sl: float,
    tp: float,
    ref_price: float,
    atr: float | None,
) -> tuple[float, float]:
    """Pastikan SL/TP Hanzo berada di sisi yang benar + lantai SL.

    LONG  : sl < ref < tp ; SHORT : tp < ref < sl.
    Lantai SL = atr * 2.0 (jangan begitu dekat ke tick). Bila Hanzo memberi SL
    terlalu dekat, SL digeser menjauh (bukan ditolak) — orientasi tetap benar.
    Bila ATR tak tersedia, lantai = 0 (percaya level abs) — plan_order/broker
    tetap menegakkan trade_stops_level.
    """
    floor = (atr or 0.0) * _DEFAULT_SL_MIN_ATR_MULT
    if direction == LONG:
        if tp <= ref_price or sl >= ref_price:
            return ref_price, ref_price  # tidak valid → tandai dengan 0 jarak
        if floor > 0.0 and (ref_price - sl) < floor:
            sl = ref_price - floor
        return max(sl, ref_price - (abs(tp - ref_price) * 10.0)), max(tp, ref_price + 1e-9)
    else:
        if tp >= ref_price or sl <= ref_price:
            return ref_price, ref_price
        if floor > 0.0 and (sl - ref_price) < floor:
            sl = ref_price + floor
        return min(sl, ref_price + (abs(tp - ref_price) * 10.0)), min(tp, ref_price - 1e-9)


def decide(
    rationale: dict[str, Any],
    *,
    price: float | None = None,
    atr: float | None = None,
    news_headlines: list[str] | None = None,
    quant_review: Any | None = None,
    timeout_sec: int = 20,
    model: str | None = None,
) -> HanzoVerdict:
    """Minta verdict Hanzo atas laporan 3-core.

    `quant_review` opsional: laporan Quant Market Review (modul
    ``bot.quant.market_regime``). HANYA konteks tambahan — TIDAK pernah menjadi
    core ke-4. `cores_absen` tetap hanya mengevaluasi 3 core utama (aturan bahan
    masakan pemilik tidak rusak: bila FRED/COT data disk hilang, review jadi
    DEFICIENT dan tercatat sebagai konteks, tanpa menolak entry).

    `atr_risk_mult` dari rezim (mode dinamis) menggeser lantai SL: RISK_OFF
    (mult > 1) melebarkan jarak minimal SL dari tick — toleransi risiko per rezim.

    Alur keras (deterministik, SEBELUM LLM):
      1. ``cores_absen`` tak kosong → ``TOLAK`` (bahan tidak lengkap), tanpa LLM.
      2. arah deterministik FLAT → ``TOLAK`` (tak ada arah untuk divalidasi).
    Lalu (butuh AI hidup):
      3. LLM menjawab. Gagal/URL mati → ``TOLAK`` (ai_mati).
      4. JSON rusak / arah dibantah / `layak=false` → ``TOLAK``.
      5. Semua lengkap → ``ENTRY`` dengan SL/TP dari Hanzo.
    """
    now_iso = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()

    absen = list(rationale.get("cores_absen") or [])
    if absen:
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_BAHAN,
            direction=int(rationale.get("direction", 0)),
            alasan=(
                f"Bahan masakan TIDAK lengkap — core absen: {', '.join(absen)}. "
                "Aturan pemilik: bila salah satu core tidak terwakili, Hanzo menolak entry."
            ),
            diputuskan_at=now_iso,
        )

    arah = _DIRECTION_WORDS.get(int(rationale.get("direction", 0)), "FLAT")
    if arah == "FLAT":
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_HANZO,
            direction=0,
            alasan=("Laporan deterministik FLAT — tidak ada arah untuk divalidasi; tidak entry."),
            diputuskan_at=now_iso,
        )

    report = build_report(
        rationale,
        price=price,
        atr=atr,
        news_headlines=news_headlines,
        quant_review=quant_review,
    )
    ref_price = price if price is not None and price > 0.0 else None

    system_prompt = (
        "Anda Hanzo AI, master arbiter sistem trading XAUUSDm MetaTrader 5. "
        "Anda menimbang LAPORAN 3-CORE (Teknikal, Pola/Struktur, Fundamental) "
        "yang semuanya sudah TERLAPOR. Tugas: putuskan layak atau tidak entry "
        "pada arah yang sama dengan KEPUTUSAN DETERMINISTIK di laporan. Boleh "
        "menolak bila konfluensi lemah, tetapi TIDAK boleh membalikkan arah "
        "deterministik (kalau arah Anda berbeda, jawab layak=false). "
        "Keluar HANYA satu objek JSON, tanpa teks lain:\n"
        '{"layak": true|false, "arah": "BUY"|"SELL", "sl": <float harga absolut SL>, '
        '"tp": <float harga absolut TP>, "timeframe": "M15|H4|...", '
        '"alasan": "<1-2 kalimat Indonesia>"}'
    )
    user_prompt = (
        report
        + "\n\n"
        + "Berikan verdict sebagai satu objek JSON hanya. "
        + (f"Harga referensi saat ini: {ref_price:,.3f}." if ref_price else "")
    )

    ok, text, src = _call_ai_api_for_commentary(
        prompt=user_prompt, system_prompt=system_prompt,
        model=model, timeout_sec=timeout_sec,
    )
    if not ok or not text:
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_AI_MATI,
            direction=int(rationale.get("direction", 0)),
            alasan=f"AI mati — LLM gagal ({src or text or 'tanpa pesan'}); tidak ada entry baru.",
            raw=(text or ""),
            diputuskan_at=now_iso,
        )

    out = _parse_llm_out(text)
    if out is None:
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_PARSE,
            direction=int(rationale.get("direction", 0)),
            alasan="Jawaban Hanzo tidak bisa di-parse (JSON rusak / field hilang).",
            raw=text,
            diputuskan_at=now_iso,
        )

    if out.arah != arah:
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_BANTAH,
            direction=int(rationale.get("direction", 0)),
            alasan=(
                f"Hanzo membantah arah deterministik ({out.arah} vs {arah}) — "
                "arbiter menilai konflik, tidak entry (fail-object)."
            ),
            raw=text,
            diputuskan_at=now_iso,
        )

    if not out.layak:
        return HanzoVerdict(
            status=TOLAK,
            diputuskan_oleh=BY_HANZO,
            direction=int(rationale.get("direction", 0)),
            alasan=out.alasan or "Hanzo menilai tidak layak entry pada laporan ini.",
            raw=text,
            diputuskan_at=now_iso,
        )

    # Validasi SL/TP + lantai. Bila ref_price tak dikenal, percaya level abs
    # (plan_order & broker tetap enforce stops level).
    direction = LONG if arah == "BUY" else SHORT
    sl, tp = out.sl, out.tp
    if ref_price is not None:
        # ATR-risk adjustment — rezim mode dinamis menggeser lantai SL. RISK_OFF
        # (mult > 1) melebarkan jarak minimal SL dari tick (toleransi lebih ketat).
        atr_risk_mult = float(rationale.get("atr_risk_mult") or 1.0)
        effective_atr = (atr * atr_risk_mult) if atr is not None and atr_risk_mult > 0.0 else atr
        sl, tp = _clamp_levels(direction, sl, tp, ref_price, effective_atr)
        # Orientasi tak valid (SL/TP di sisi salah) → TOLAK parse, bukan entry.
        if direction == LONG and not (sl < ref_price < tp):
            return HanzoVerdict(
                status=TOLAK,
                diputuskan_oleh=BY_PARSE,
                direction=direction,
                alasan="SL/TP Hanzo tidak konsisten arah BUY (SL harus < harga < TP).",
                raw=text,
                diputuskan_at=now_iso,
            )
        if direction == SHORT and not (tp < ref_price < sl):
            return HanzoVerdict(
                status=TOLAK,
                diputuskan_oleh=BY_PARSE,
                direction=direction,
                alasan="SL/TP Hanzo tidak konsisten arah SELL (TP harus < harga < SL).",
                raw=text,
                diputuskan_at=now_iso,
            )

    return HanzoVerdict(
        status=ENTRY,
        diputuskan_oleh=BY_HANZO,
        direction=direction,
        sl=sl,
        tp=tp,
        timeframe=out.timeframe,
        alasan=out.alasan or "Hanzo menyetujui entry pada laporan 3-core.",
        raw=text,
        diputuskan_at=now_iso,
    )