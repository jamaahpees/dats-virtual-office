"""Sintesis — satu-satunya tempat kedua jalur bertemu.

Modul ini mengimpor bot.news dan bot.quant; keduanya TIDAK BOLEH saling mengimpor.
Pemisahan itu ditegakkan oleh tests/test_separation.py.

Empat mode, semuanya diuji pada data yang sama di Fase 5. Selisih performa antar
mode inilah jawaban kuantitatif atas pertanyaan seberapa besar peran news —
bukan persentase yang ditetapkan di muka.

    veto_only        Teknikal saja. Baseline pembanding.
    gate             Bias fundamental menentukan arah mana yang boleh diambil.
    weighted         Skor gabungan berbobot.

Mode "gate" adalah default. Alasannya statistik, bukan estetika: ia hanya menambah
satu parameter bebas (theta), sementara "weighted" menambah dua atau lebih, dan
setiap parameter tambahan menaikkan Sharpe yang bisa dicapai murni karena
keberuntungan.
"""

from __future__ import annotations

from typing import Any

from bot.config import DecisionConfig
from bot.core.contracts import (
    FLAT,
    LONG,
    SHORT,
    Decision,
    FundamentalView,
    StructureView,
    TechnicalView,
    direction_name,
)

__all__ = ["synthesize", "MODES"]

MODES = ("veto_only", "gate", "weighted", "hierarchy", "dynamic")


def synthesize(
    technical: TechnicalView,
    fundamental: FundamentalView,
    cfg: DecisionConfig,
    structure: StructureView | None = None,
    quant_review: Any | None = None,
) -> Decision:
    """Gabungkan view menjadi satu keputusan berarah.

    `structure` (engine ke-3) opsional: hanya dipakai mode "hierarchy" dan "dynamic".
    Mode lama (veto_only/gate/weighted) mengabaikannya sepenuhnya, sehingga jalur
    dua-engine lama tetap identik.

    `quant_review` opsional: laporan makro rezim & COT (dipakai mode "dynamic").
    Bila None pada mode "dynamic", dievaluasi otomatis dari berkas disk secara kausal.

    Waktu keputusan memakai `technical.as_of` — waktu bar tertutup yang memicunya.
    FundamentalView adalah state yang meluruh; bar-lah yang menentukan kapan
    keputusan diambil.
    """
    if cfg.mode not in MODES:
        raise ValueError(f"mode tidak dikenal: {cfg.mode!r}. Pilihan: {MODES}")

    # Fundamental dengan keyakinan rendah diperlakukan sebagai netral, bukan dipakai
    # apa adanya. Lebih baik bersandar ke Jalur B daripada memakai data usang.
    fund_usable = fundamental.confidence >= cfg.min_fund_confidence
    effective_bias = fundamental.bias if fund_usable else 0.0

    rationale: dict[str, Any] = {
        "mode": cfg.mode,
        "technical": {
            "direction": technical.direction,
            "direction_name": direction_name(technical.direction),
            "strength": round(technical.strength, 4),
            "blocked_by": technical.components.get("blocked_by"),
            "as_of": technical.as_of.isoformat(),
        },
        "fundamental": {
            "bias": round(fundamental.bias, 4),
            "confidence": round(fundamental.confidence, 4),
            "usable": fund_usable,
            "effective_bias": round(effective_bias, 4),
            "min_confidence": cfg.min_fund_confidence,
            "top_drivers": fundamental.drivers[:3],
            "as_of": fundamental.as_of.isoformat(),
        },
    }

    if cfg.mode == "veto_only":
        direction = technical.direction
        rationale["explanation"] = (
            f"Mode veto_only: fundamental diabaikan sepenuhnya. "
            f"Arah mengikuti Jalur B ({direction_name(direction)})."
        )

    elif cfg.mode == "gate":
        direction, why = _gate(technical, effective_bias, cfg)
        rationale["explanation"] = why
        rationale["gate_theta"] = cfg.gate_theta

    elif cfg.mode == "weighted":
        direction, why, score = _weighted(technical, effective_bias, cfg)
        rationale["explanation"] = why
        rationale["score"] = round(score, 4)
        rationale["entry_threshold"] = cfg.entry_threshold
        rationale["weights"] = {"tech": cfg.w_tech, "fund": cfg.w_fund}

    elif cfg.mode == "hierarchy":  # sistem 3-engine, prioritas absolut
        struct = structure if structure is not None else StructureView.empty(technical.as_of)
        rationale["structure"] = {
            "direction": struct.direction,
            "direction_name": direction_name(struct.direction),
            "strength": round(struct.strength, 4),
            "min_strength": cfg.struct_min_strength,
            "per_tf": struct.per_tf,
            "as_of": struct.as_of.isoformat(),
        }
        direction, why, winner = _hierarchy(
            technical, struct, fundamental, fund_usable, effective_bias, cfg
        )

        # Aturan pemilik: sintesis TIDAK BOLEH abstain — ketiga core wajib
        # terwakili, dan core yang tidak terwakili WAJIB DILAPORKAN (bukan
        # hilang diam-diam sebagai nol). Ini perluasan aturan proyek "jangan
        # memetakan galat ke nilai kosong yang juga punya arti sah".
        core_status = _core_status(
            technical=technical,
            struct=struct,
            fundamental=fundamental,
            fund_usable=fund_usable,
            effective_bias=effective_bias,
            cfg=cfg,
        )
        absen = [nama for nama, st in core_status.items() if not st["terwakili"]]
        rationale["core_status"] = core_status
        rationale["cores_absen"] = absen

        if absen:
            why = (
                f"{why} ⚠ Core TIDAK TERWAKILI: {', '.join(absen)} "
                f"(dilaporkan, bukan diabaikan diam-diam)."
            )

        rationale["explanation"] = why
        rationale["priority"] = "Fundamental > Pola/Struktur > Teknikal"
        rationale["winner"] = winner
        rationale["fund_min_bias"] = cfg.fund_min_bias

    else:  # dynamic — 1 mode tunggal, bobot geser mengikuti rezim makro
        struct = structure if structure is not None else StructureView.empty(technical.as_of)
        rationale["structure"] = {
            "direction": struct.direction,
            "direction_name": direction_name(struct.direction),
            "strength": round(struct.strength, 4),
            "min_strength": cfg.struct_min_strength,
            "per_tf": struct.per_tf,
            "as_of": struct.as_of.isoformat(),
        }

        # Quant Market Review: bila pemanggil tidak menyediakan, evaluasi sendiri
        # secara kausal (as_of = bar tertutup). Fail-closed: bila gagal, lanjut
        # sebagai rezim transisi netral — deterministik, bukan crash.
        if quant_review is None:
            try:
                from bot.quant.market_regime import evaluate_quant_market_review

                quant_review = evaluate_quant_market_review(as_of=technical.as_of)
            except Exception:
                quant_review = None

        direction, why, dyn_info = _dynamic(
            technical, struct, fundamental, fund_usable, effective_bias,
            quant_review, cfg,
        )

        # Aturan pemilik yang sama dengan hierarchy: TIDAK BOLEH abstain —
        # ketiga core wajib dilaporkan (terwakili / tidak).
        core_status = _core_status(
            technical=technical,
            struct=struct,
            fundamental=fundamental,
            fund_usable=fund_usable,
            effective_bias=effective_bias,
            cfg=cfg,
        )
        absen = [nama for nama, st in core_status.items() if not st["terwakili"]]
        rationale["core_status"] = core_status
        rationale["cores_absen"] = absen

        if absen:
            why = (
                f"{why} ⚠ Core TIDAK TERWAKILI: {', '.join(absen)} "
                f"(dilaporkan, bukan diabaikan diam-diam)."
            )

        rationale["explanation"] = why
        rationale["regime"] = dyn_info["regime"]
        rationale["dynamic"] = dyn_info
        rationale["atr_risk_mult"] = dyn_info["atr_risk_mult"]

    rationale["decision"] = direction_name(direction)

    return Decision(
        direction=direction,
        mode=cfg.mode,
        as_of=technical.as_of,
        rationale=rationale,
    )


def _gate(technical: TechnicalView, bias: float, cfg: DecisionConfig) -> tuple[int, str]:
    """Bias fundamental membatasi arah mana yang boleh diambil.

    bias > +theta  -> hanya LONG diizinkan
    bias < -theta  -> hanya SHORT diizinkan
    di antaranya   -> keduanya boleh, arah murni dari Jalur B

    Fundamental di sini tidak pernah membuka posisi sendiri — ia menyaring sinyal
    teknikal yang berlawanan dengan arah repricing makro.
    """
    if technical.direction == FLAT:
        blocker = technical.components.get("blocked_by") or "tidak ada sinyal"
        return FLAT, f"Jalur B tidak memberi sinyal ({blocker}); tidak ada yang bisa disaring."

    if bias > cfg.gate_theta:
        allowed, label = LONG, "hanya LONG"
    elif bias < -cfg.gate_theta:
        allowed, label = SHORT, "hanya SHORT"
    else:
        return (
            technical.direction,
            f"Bias {bias:+.3f} berada dalam zona netral (±{cfg.gate_theta:.2f}); "
            f"kedua arah diizinkan, keputusan mengikuti Jalur B "
            f"({direction_name(technical.direction)}).",
        )

    if technical.direction == allowed:
        return (
            technical.direction,
            f"Jalur B memberi {direction_name(technical.direction)} dan bias {bias:+.3f} "
            f"melewati ambang sehingga {label} diizinkan — sinyal searah, diteruskan.",
        )

    return (
        FLAT,
        f"Jalur B memberi {direction_name(technical.direction)}, tetapi bias {bias:+.3f} "
        f"hanya mengizinkan {label} — sinyal berlawanan arah fundamental, dibatalkan.",
    )


def _weighted(
    technical: TechnicalView, bias: float, cfg: DecisionConfig
) -> tuple[int, str, float]:
    """Skor gabungan berbobot.

    skor = w_tech * direction * strength + w_fund * bias

    Entry hanya bila |skor| melewati ambang. Mode ini menambah lebih banyak parameter
    bebas daripada gate, jadi hasilnya harus dinilai dengan deflated Sharpe.
    """
    tech_part = cfg.w_tech * technical.direction * technical.strength
    fund_part = cfg.w_fund * bias
    score = tech_part + fund_part

    if score > cfg.entry_threshold:
        direction = LONG
    elif score < -cfg.entry_threshold:
        direction = SHORT
    else:
        direction = FLAT

    why = (
        f"Skor {score:+.3f} = teknikal {tech_part:+.3f} + fundamental {fund_part:+.3f}; "
        f"ambang ±{cfg.entry_threshold:.2f} menghasilkan {direction_name(direction)}."
    )
    return direction, why, score


def _hierarchy(
    technical: TechnicalView,
    structure: StructureView,
    fundamental: FundamentalView,
    fund_usable: bool,
    effective_bias: float,
    cfg: DecisionConfig,
) -> tuple[int, str, str]:
    """Prioritas ABSOLUT: Fundamental > Pola/Struktur > Teknikal (override).

    Arah akhir = lapisan berprioritas TERTINGGI yang punya sinyal cukup yakin
    menimpa lapisan di bawahnya. Bukan bobot yang di-fit — murni urutan aturan.

      1. Teknikal  : basis (selalu dipakai bila lapisan atas diam).
      2. Struktur  : menimpa Teknikal bila strength ≥ struct_min_strength & tidak FLAT.
      3. Fundamental: menimpa semua bila usable & |bias| ≥ fund_min_bias.

    Fundamental di puncak = ia ikut MENENTUKAN arah (bukan sekadar filter), sesuai
    kontrak metodologi proyek; saat fundamental tak yakin, keputusan turun ke
    struktur lalu teknikal.
    """
    # Lapis 1 — Teknikal (basis).
    direction = technical.direction
    winner = "teknikal"
    reason = f"Teknikal {direction_name(technical.direction)} (basis)"

    # Lapis 2 — Pola/Struktur menimpa Teknikal.
    if structure.direction != FLAT and structure.strength >= cfg.struct_min_strength:
        direction = structure.direction
        winner = "struktur"
        reason = (
            f"Pola/Struktur {direction_name(structure.direction)} "
            f"(strength {structure.strength:.2f} ≥ {cfg.struct_min_strength:.2f}) "
            f"menimpa Teknikal"
        )

    # Lapis 3 — Fundamental menimpa semua (prioritas tertinggi).
    if fund_usable and abs(effective_bias) >= cfg.fund_min_bias:
        fund_dir = LONG if effective_bias > 0 else SHORT
        direction = fund_dir
        winner = "fundamental"
        reason = (
            f"Fundamental {direction_name(fund_dir)} (bias {effective_bias:+.3f}, "
            f"|bias| ≥ {cfg.fund_min_bias:.2f}) menimpa semua lapisan"
        )

    why = f"Hierarki override → {reason}. Keputusan: {direction_name(direction)}."
    return direction, why, winner


def _dynamic(
    technical: TechnicalView,
    structure: StructureView,
    fundamental: FundamentalView,
    fund_usable: bool,
    effective_bias: float,
    quant_review: Any | None,
    cfg: DecisionConfig,
) -> tuple[int, str, dict[str, Any]]:
    """Mode dinamis kuantitatif: Rezim-shift 3 core + ATR-risk + disiplin COT.

    1. Bobot ketiga core (Teknikal, Pola/Struktur, Fundamental) bergeser mengikuti
       rezim makro dari QuantMarketReview:
       - INFLATIONARY_EXPANSION / MONETARY_CONTRACTION: Fundamental & Tren menguat
       - GOLDILOCKS_EXPANSION / Hurst < 0.45: Pola/Struktur S/R (range-bound) menguat
       - RISK_OFF_FLIGHT: Toleransi ATR diperketat (mult 1.5x), filter safe-haven
       - TRANSITIONAL_NEUTRAL: Bobot seimbang
    2. Disiplin COT contrarian:
       - CROWDED_LONG (>=90% persentil spekulan) -> DILARANG BUY baru
       - CROWDED_SHORT (<=10% persentil spekulan) -> DILARANG SELL baru
    """
    regime = getattr(quant_review, "regime", "TRANSITIONAL_NEUTRAL") if quant_review is not None else "TRANSITIONAL_NEUTRAL"
    composite = getattr(quant_review, "composite_score", 0.0) if quant_review is not None else 0.0
    cot_obj = getattr(quant_review, "cot", None) if quant_review is not None else None
    cot_class = getattr(cot_obj, "classification", "NEUTRAL") if cot_obj is not None else "NEUTRAL"

    # Pergeseran bobot (Rezim-shift) & penyesuaian ATR-risk
    if regime in ("INFLATIONARY_EXPANSION", "MONETARY_CONTRACTION"):
        w_fund = 0.45
        w_tech = 0.40
        w_struct = 0.15
        atr_mult = 1.10
        regime_note = "Rezim Makro Trend (Real Yield / Inflasi / Dolar) → bobot Fundamental & Trend diperkuat."
    elif regime == "GOLDILOCKS_EXPANSION":
        w_fund = 0.15
        w_tech = 0.30
        w_struct = 0.55
        atr_mult = 0.85
        regime_note = "Rezim Goldilocks (Range-bound) → bobot Pola/Struktur S/R diperkuat."
    elif regime == "RISK_OFF_FLIGHT":
        w_fund = 0.45
        w_tech = 0.40
        w_struct = 0.15
        atr_mult = 1.50
        regime_note = "Rezim Risk-Off Flight (VIX tinggi / Safe-Haven) → toleransi ATR diperketat (1.5x), filter safe-haven."
    else:  # TRANSITIONAL_NEUTRAL
        w_fund = 0.30
        w_tech = 0.35
        w_struct = 0.35
        atr_mult = 1.00
        regime_note = "Rezim Transisi Netral → bobot seimbang 3 core."

    # Sinyal masing-masing core
    tech_part = float(technical.direction * technical.strength)
    struct_part = float(structure.direction * structure.strength)

    if fund_usable:
        if quant_review is not None and getattr(quant_review, "confidence", 0.0) > 0.1:
            fund_input = 0.5 * effective_bias + 0.5 * composite
        else:
            fund_input = effective_bias
    else:
        if quant_review is not None and getattr(quant_review, "confidence", 0.0) > 0.1:
            fund_input = composite
        else:
            fund_input = 0.0

    total_score = (w_tech * tech_part) + (w_struct * struct_part) + (w_fund * fund_input)
    threshold = cfg.entry_threshold

    if total_score > threshold:
        direction = LONG
    elif total_score < -threshold:
        direction = SHORT
    else:
        direction = FLAT

    # Disiplin COT contrarian: pemblokiran arah saat crowding ekstrim
    cot_blocked = False
    cot_block_reason = ""
    if direction == LONG and cot_class == "CROWDED_LONG":
        direction = FLAT
        cot_blocked = True
        cot_block_reason = "BLOCKED oleh Disiplin COT: CROWDED_LONG spekulan ekstrim (≥90%), dilarang membuka BUY baru."
    elif direction == SHORT and cot_class == "CROWDED_SHORT":
        direction = FLAT
        cot_blocked = True
        cot_block_reason = "BLOCKED oleh Disiplin COT: CROWDED_SHORT spekulan ekstrim (≤10%), dilarang membuka SELL baru."

    why_parts = [
        f"Mode dynamic [{regime}]: skor {total_score:+.3f} (teknikal {w_tech * tech_part:+.3f} "
        f"+ struktur {w_struct * struct_part:+.3f} + fundamental {w_fund * fund_input:+.3f}; "
        f"ambang ±{threshold:.2f}) → {direction_name(direction)}."
    ]
    if cot_blocked:
        why_parts.append(f"⚠ {cot_block_reason}")
    else:
        why_parts.append(regime_note)

    why = " ".join(why_parts)

    dyn_info = {
        "regime": regime,
        "composite_score": round(composite, 4),
        "atr_risk_mult": atr_mult,
        "weights": {"tech": w_tech, "struct": w_struct, "fund": w_fund},
        "raw_scores": {
            "tech": round(tech_part, 4),
            "struct": round(struct_part, 4),
            "fund": round(fund_input, 4),
        },
        "weighted_score": round(total_score, 4),
        "entry_threshold": threshold,
        "cot_classification": cot_class,
        "cot_blocked": cot_blocked,
        "regime_shift_reason": regime_note,
    }

    return direction, why, dyn_info


def _status_entry(has_data: bool, decides: bool, detail: str) -> dict[str, Any]:
    """Satu baris status core. ABSEN = tidak punya data → WAJIB dilaporkan."""
    if not has_data:
        status = "ABSEN"
    elif decides:
        status = "AKTIF"
    else:
        status = "LEMAH"
    return {
        "status": status,
        "terwakili": has_data,
        "ikut_menentukan": decides,
        "detail": detail,
    }


def _core_status(
    *,
    technical: TechnicalView,
    struct: StructureView,
    fundamental: FundamentalView,
    fund_usable: bool,
    effective_bias: float,
    cfg: DecisionConfig,
) -> dict[str, dict[str, Any]]:
    """Status ketiga core: AKTIF / LEMAH / ABSEN, dengan alasan eksplisit.

    Aturan pemilik: sintesis TIDAK BOLEH abstain. Core tanpa data sama sekali
    wajib dilaporkan (`terwakili=False`) — bukan diam-diam bernilai nol. Nol
    yang SAH (netral, data ada tapi seimbang) dan nol karena TIDAK ADA DATA
    harus bisa dibedakan; ini aturan proyek "jangan memetakan galat/ketiadaan
    ke nilai kosong yang juga punya arti sah".

    Field:
      terwakili       — engine punya data untuk dinilai (False → dilaporkan)
      ikut_menentukan — suaranya cukup kuat menimpa lapisan di bawahnya
    """
    out: dict[str, dict[str, Any]] = {}

    # ── Fundamental (prioritas tertinggi) ────────────────────────────────────
    fund_has = bool(fundamental.drivers) or fundamental.confidence > 0.0
    fund_decides = fund_usable and abs(effective_bias) >= cfg.fund_min_bias
    if not fund_has:
        fund_detail = (
            "TIDAK ADA DATA fundamental (kalender/COT/DXY/sentimen berita kosong)"
        )
    elif not fund_usable:
        fund_detail = (
            f"data ada, tapi confidence {fundamental.confidence:.2f} "
            f"< min {cfg.min_fund_confidence:.2f} → diperlakukan netral"
        )
    elif not fund_decides:
        fund_detail = (
            f"bias {fundamental.bias:+.3f} (|bias| < {cfg.fund_min_bias:.2f}) "
            f"→ tidak menimpa lapisan bawah"
        )
    else:
        fund_detail = (
            f"bias {fundamental.bias:+.3f}, confidence {fundamental.confidence:.2f}"
        )
    out["fundamental"] = _status_entry(fund_has, fund_decides, fund_detail)

    # ── Pola/Struktur ────────────────────────────────────────────────────────
    struct_has = bool(struct.per_tf) or bool(struct.components)
    struct_decides = (
        struct.direction != FLAT and struct.strength >= cfg.struct_min_strength
    )
    if not struct_has:
        struct_detail = "TIDAK ADA DATA struktur (tak ada timeframe yang dinilai)"
    elif struct.direction == FLAT:
        struct_detail = f"FLAT (strength {struct.strength:.2f}) → tidak menimpa"
    elif not struct_decides:
        struct_detail = (
            f"{direction_name(struct.direction)} strength {struct.strength:.2f} "
            f"< min {cfg.struct_min_strength:.2f} → tidak menimpa"
        )
    else:
        struct_detail = (
            f"{direction_name(struct.direction)} strength {struct.strength:.2f}"
        )
    out["struktur"] = _status_entry(struct_has, struct_decides, struct_detail)

    # ── Teknikal (basis) ─────────────────────────────────────────────────────
    tech_has = bool(technical.components)
    tech_decides = technical.direction != FLAT
    blocked = technical.components.get("blocked_by") if tech_has else None
    if not tech_has:
        tech_detail = "TIDAK ADA DATA teknikal (indikator tidak terhitung)"
    elif blocked:
        tech_detail = f"FLAT — diblokir filter '{blocked}'"
    elif not tech_decides:
        tech_detail = f"FLAT (strength {technical.strength:.2f})"
    else:
        tech_detail = (
            f"{direction_name(technical.direction)} strength {technical.strength:.2f}"
        )
    out["teknikal"] = _status_entry(tech_has, tech_decides, tech_detail)

    return out
