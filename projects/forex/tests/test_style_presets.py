"""Preset bobot dua jalur menurut gaya trading.

Yang diuji di sini bukan "apakah 70:30 angka yang benar" -- itu pertanyaan
empiris yang hanya bisa dijawab walk-forward Fase 4. Yang diuji adalah bahwa
presetnya konsisten secara internal, terhubung ke sintesis dengan benar, dan
tidak bisa lolos ke live selama belum terkalibrasi.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from bot.config import (
    DEFAULT_STYLE,
    STYLE_PRESETS,
    Config,
    DecisionConfig,
    StylePreset,
    get_style_preset,
)
from bot.core.contracts import FLAT, LONG, SHORT, FundamentalView, TechnicalView
from bot.synthesis import MODES, synthesize

NOW = datetime(2026, 9, 6, 12, 0, tzinfo=timezone.utc)


def tv(direction: int, strength: float = 0.8) -> TechnicalView:
    return TechnicalView(direction=direction, strength=strength, as_of=NOW, components={})


def fv(bias: float, confidence: float = 0.9) -> FundamentalView:
    return FundamentalView(bias=bias, confidence=confidence, as_of=NOW, drivers=[])


# ── Konsistensi internal preset ──────────────────────────────────────────────

def test_ketiga_gaya_tersedia():
    # "hanzo" = preset master AI (runner tunggal, mode hierarchy + w_tech/w_fund 50/50).
    assert set(STYLE_PRESETS) == {"scalping", "day_trading", "swing", "hanzo"}


def test_bobot_setiap_preset_berjumlah_satu():
    for preset in STYLE_PRESETS.values():
        assert preset.w_tech + preset.w_fund == pytest.approx(1.0)


def test_persentase_sesuai_saran_praktik_trading():
    """Angka yang diminta user: 80/20, 70/30, 60/40 (rentang 55-65 : 35-45)."""
    assert (STYLE_PRESETS["scalping"].tech_pct, STYLE_PRESETS["scalping"].fund_pct) == (80.0, 20.0)
    assert (STYLE_PRESETS["day_trading"].tech_pct, STYLE_PRESETS["day_trading"].fund_pct) == (70.0, 30.0)
    assert (STYLE_PRESETS["swing"].tech_pct, STYLE_PRESETS["swing"].fund_pct) == (60.0, 40.0)
    assert STYLE_PRESETS["swing"].w_fund_range == (0.35, 0.45)
    assert STYLE_PRESETS["swing"].range_label == "35-45%"


def test_porsi_fundamental_naik_seiring_horizon():
    """Klaim desainnya monotonik; kalau urutannya rusak, presetnya tidak koheren."""
    urut = ["scalping", "day_trading", "swing"]
    porsi = [STYLE_PRESETS[n].w_fund for n in urut]
    assert porsi == sorted(porsi)
    assert len(set(porsi)) == len(porsi)


def test_gate_theta_bergerak_berlawanan_dengan_porsi_fundamental():
    """Porsi fundamental kecil -> bias harus lebih ekstrem sebelum boleh memveto."""
    urut = ["scalping", "day_trading", "swing"]
    theta = [STYLE_PRESETS[n].gate_theta for n in urut]
    assert theta == sorted(theta, reverse=True)


def test_setiap_preset_memakai_mode_sintesis_yang_dikenal():
    for preset in STYLE_PRESETS.values():
        assert preset.mode in MODES


def test_scalping_memakai_gate_karena_perannya_penyaring():
    """User menyebut sentimen di scalping 'hampir hanya dipakai sebagai filter'.
    Itu definisi mode gate, bukan weighted."""
    assert STYLE_PRESETS["scalping"].mode == "gate"


def test_tidak_ada_preset_yang_mengaku_terkalibrasi():
    for preset in STYLE_PRESETS.values():
        assert preset.calibrated is False


def test_gaya_default_adalah_gaya_proyek():
    """Proyek memakai sinyal M15 + filter H4, jadi presetnya harus day_trading."""
    assert DEFAULT_STYLE == "day_trading"
    assert "M15" in get_style_preset().timeframes


def test_bobot_default_decision_config_sama_dengan_preset_default():
    """Kalau keduanya berbeda, dashboard akan menampilkan angka yang tidak dipakai kode."""
    preset = get_style_preset()
    default = DecisionConfig()
    assert (default.w_tech, default.w_fund) == (preset.w_tech, preset.w_fund)
    assert default.style == preset.name


# ── Validasi konstruksi ──────────────────────────────────────────────────────

def test_bobot_yang_tidak_berjumlah_satu_ditolak():
    with pytest.raises(ValueError, match="harus 1,0"):
        StylePreset(
            name="rusak", label="Rusak", timeframes="M5", mode="weighted",
            w_tech=0.8, w_fund=0.3, w_fund_range=(0.3, 0.3),
            gate_theta=0.3, fund_role="-",
        )


def test_w_fund_di_luar_rentangnya_sendiri_ditolak():
    with pytest.raises(ValueError, match="di luar rentang"):
        StylePreset(
            name="rusak", label="Rusak", timeframes="M5", mode="weighted",
            w_tech=0.5, w_fund=0.5, w_fund_range=(0.3, 0.4),
            gate_theta=0.3, fund_role="-",
        )


def test_nama_gaya_tak_dikenal_memberi_pesan_yang_menyebut_pilihannya():
    with pytest.raises(ValueError) as exc:
        get_style_preset("position_trading")
    pesan = str(exc.value)
    assert "position_trading" in pesan
    for nama in STYLE_PRESETS:
        assert nama in pesan


# ── Hubungan ke sintesis ─────────────────────────────────────────────────────

def test_decision_config_membawa_seluruh_isi_preset():
    preset = STYLE_PRESETS["swing"]
    cfg = preset.decision_config()
    assert (cfg.mode, cfg.w_tech, cfg.w_fund, cfg.gate_theta) == (
        preset.mode, preset.w_tech, preset.w_fund, preset.gate_theta
    )
    assert cfg.style == "swing"
    assert cfg.weights_calibrated is False


def test_override_decision_config_tetap_dihormati():
    cfg = STYLE_PRESETS["swing"].decision_config(entry_threshold=0.7, mode="veto_only")
    assert cfg.entry_threshold == 0.7
    assert cfg.mode == "veto_only"
    assert cfg.w_fund == 0.40  # sisanya tidak ikut berubah


def test_bobot_preset_benar_benar_mengubah_keputusan():
    """Bukti bahwa angka di dashboard bukan hiasan.

    Situasi yang sama persis -- teknikal lemah ke LONG, fundamental yakin ke
    SHORT -- dan ambang entry yang sama pula. Satu-satunya yang berbeda adalah
    porsi bobotnya, dan itu sudah cukup membalik keputusan.
    """
    tech = tv(LONG, strength=0.30)
    fund = fv(-0.95)
    ambang = 0.15  # disamakan supaya yang diuji benar-benar bobotnya

    # 0,8*0,30 - 0,2*0,95 = +0,05 -> di bawah ambang, FLAT
    scalping = STYLE_PRESETS["scalping"].decision_config(
        mode="weighted", entry_threshold=ambang
    )
    assert synthesize(tech, fund, scalping).direction == FLAT

    # 0,6*0,30 - 0,4*0,95 = -0,20 -> melewati ambang, SHORT
    swing = STYLE_PRESETS["swing"].decision_config(entry_threshold=ambang)
    assert synthesize(tech, fund, swing).direction == SHORT


def test_mode_weighted_dengan_preset_belum_terkalibrasi_memblokir_live():
    cfg = Config(decision=STYLE_PRESETS["day_trading"].decision_config())
    pending = cfg.unverified()
    assert any("w_tech/w_fund" in p for p in pending)
    assert any("day_trading" in p for p in pending)


def test_mode_gate_tidak_terblokir_oleh_bobot_yang_tidak_ia_pakai():
    """Mode gate tidak menyentuh w_tech/w_fund sama sekali, jadi bobot yang belum
    terkalibrasi tidak boleh ikut memblokirnya."""
    cfg = Config(decision=STYLE_PRESETS["scalping"].decision_config())
    assert not any("w_tech/w_fund" in p for p in cfg.unverified())


def test_bobot_terkalibrasi_menghapus_penghalang():
    cfg = Config(
        decision=STYLE_PRESETS["swing"].decision_config(weights_calibrated=True)
    )
    assert not any("w_tech/w_fund" in p for p in cfg.unverified())
