"""Mekanisme 4 mode decision + trailing + preset RR — GAMBARAN & deskripsi.

Sumber tunggal tersebar yang dipakai DUA antarmuka:
  - dashboard web (`dashboard/status_app.py`) — panel "Mekanisme Bot"
  - Control Center GUI (`launcher_gui.py`) — dialog "Mekanisme Bot"

Modul ini MURNI — tidak mengimpor Flask / dashboard / GUI, jadi aman ditarik
ke exe Control. Nilai di MODE_MECHANICS hanya KETERANGAN; angka operasional
(gate_theta, w_tech/w_fund, ambang entry) tetap dibaca live dari
`bot/config.py` + `bot/trailing.py` lewat `read_mode_mechanics()`, bukan
dikorek dari teks di sini.
"""

from __future__ import annotations

import json
from pathlib import Path

# Preset RR — pintasan perbandingan TP/SL (dipakai dashboard & GUI).
RR_PRESETS = {"1:0.5": 0.5, "1:1.5": 1.5, "1:2.0": 2.0, "1:3.0": 3.0}

# Keterangan 3 mode decision. Kolom: name · label · ar (peran) · izin (kapan
# LONG/SHORT) · larang (kapan FLAT) · formula · gunakan (preset mana yang
# memakainya) · user_label (Bahasa yang dipahami pemilik) · risk_stars
# (1–5). Tabel dashboard menyajikan persis kolom ini.
#
# `risk_stars` = TINGKAT RISIKO mode, skala 1–5 bintang:
#   ★☆☆☆☆ (1) = risiko rendah   ·   ★★★☆☆ (3) = sedang   ·   ★★★★★ (5) = sangat tinggi
# Semakin banyak bintang, semakin besar risiko kerugian per trade yang bisa
# ditanggung (bukan skor kualitas/profit). Dipakai GUI & dashboard sebagai
# label peringatan — jumlah bintang = level risiko.
#
# `user_label` + `risk_stars` adalah face RAMAH untuk UI; `name` tetap kanonik
# (dipakai magic numbers MT5, save_mode_override, ModeGuard, CSV backtest).
MODE_MECHANICS = [
    {
        "name": "veto_only",
        "label": "Veto Only",
        "user_label": "Berita Hanya Memblokir",
        "risk_stars": 2,
        "ar": "Teknikal saja — Jalur A diabaikan sepenuhnya",
        "izin": "Arah = sinyal teknikal (Jalur B) tanpa filter",
        "larang": "Fundamental tidak pernah memblokir",
        "formula": "direction = technical.direction",
        "gunakan": "Baseline pembanding; mode teruji tanpa news",
        "mode_badge": "v {{ 'veto' }}",
    },
    {
        "name": "gate",
        "label": "Gate (Sentimen sebagai Filter)",
        "user_label": "Berita Jadi Filter",
        "risk_stars": 3,
        "ar": "Fundamental hanya MENYARING, tidak membuka posisi",
        "izin": "Sinyal teknikal searah bias fundamental (|bias| > θ)",
        "larang": "Sinyal teknikal berlawanan bias kuat → dibatalkan",
        "formula": "bias > +θ → hanya LONG · bias < −θ → hanya SHORT · |bias| ≤ θ → bebas",
        "gunakan": "Scalping (θ=0.50) — news hanya gerbang, bukan basis sinyal",
        "mode_badge": "g",
    },
    {
        "name": "weighted",
        "label": "Weighted (Skor Gabungan)",
        "user_label": "Berita Ikut Menentukan",
        "risk_stars": 4,
        "ar": "Dua jalur dijumlahkan berbobot, bukan disaring",
        "izin": "|skor| > ambang entry → LONG/SHORT",
        "larang": "|skor| ≤ ambang → FLAT (kedua jalur saling menetralkan)",
        "formula": "skor = w_tech·dir·strength + w_fund·bias",
        "gunakan": "Day trading & Swing (w_fund 0.30–0.40) — news ikut menentukan arah",
        "mode_badge": "w",
    },
    {
        "name": "hierarchy",
        "label": "Hierarchy (3-Engine, Prioritas Absolut)",
        "user_label": "Tiga Mesin — Prioritas Bertingkat",
        "risk_stars": 4,
        "ar": "3 engine TERPISAH (Fundamental / Pola-Struktur / Teknikal) digabung "
              "prioritas absolut — bukan bobot",
        "izin": "Arah = lapisan prioritas TERTINGGI yang yakin (Fund > Pola > Teknikal)",
        "larang": "Tak ada lapisan yang cukup yakin → FLAT",
        "formula": "Fund (|bias|≥fund_min_bias) menimpa Pola/Struktur "
                   "(strength≥struct_min_strength) menimpa Teknikal",
        "gunakan": "Sistem baru 3-engine (semua gaya) — TF-trust monotonik, belum walk-forward",
        "mode_badge": "h",
    },
]


def _BY_NAME() -> dict:
    """Peta name → entri MODE_MECHANICS (tampilan ramah UI)."""
    return {m["name"]: m for m in MODE_MECHANICS}


def mode_user_label(name: str) -> str:
    """Label Bahasa untuk `name` mode (raw internal → ramah UI)."""
    entry = _BY_NAME().get(name)
    return entry["user_label"] if entry else name


def mode_risk_stars(name: str) -> int:
    """Bintang risiko (1–5) untuk `name` mode; 0 bila tak dikenal."""
    entry = _BY_NAME().get(name)
    return entry["risk_stars"] if entry else 0


def _default_payload() -> dict:
    return {
        "gate_theta": None,
        "entry_threshold": None,
        "min_fund_confidence": None,
        "w_tech": None,
        "w_fund": None,
        "trailing": None,
        "rr": None,
    }


def read_mode_mechanics(root: Path | str | None = None) -> dict:
    """Komposisi tabel penjelasan 4 mode decision + parameter aktif.

    Baca parameter AKTIF dari `STYLE_PRESETS`/`CONFIG` dan trailing dari
    `CONFIG.risk.trailing`; preset RR dari `data/risk_overrides.json` bila
    ada. Murni — tidak menyentuh MT5, visual, maupun jaringan.

    `root` (opsional) menimpa direktori data: saat aplikasi di-bundle ke
    onefile exe, `__file__` menunjuk ke folder ekstraksi (MEIPASS), jadi
    `risk_overrides.json` tidak ada di sana — pemanggil (GUI Control) harus
    meneruskan direktori bersama exe. Bila None, dipakai `../data` relatif
    terhadap modul ini.
    """
    default = _default_payload()
    try:
        from bot.config import CONFIG, STYLE_PRESETS  # noqa: PLC0415 -- fungsi-saja
    except Exception as exc:  # noqa: BLE001 -- UI tidak boleh mati
        return {"error": str(exc), **default}

    cfg = CONFIG.decision
    mode_rows = []
    active_preset = None
    try:
        active_preset = STYLE_PRESETS.get(CONFIG.decision.style)
    except (AttributeError, KeyError):
        active_preset = None

    # parameter aktif dari preset yang berjalan
    if active_preset is not None:
        eff = active_preset.decision_config()
        params = {
            "mode": eff.mode,
            "gate_theta": eff.gate_theta,
            "w_tech": eff.w_tech,
            "w_fund": eff.w_fund,
            "entry_threshold": eff.entry_threshold,
            "min_fund_confidence": eff.min_fund_confidence,
            "signal_tf": active_preset.signal_tf,
            "htf_tf": active_preset.htf_tf,
        }
    else:
        params = {
            "mode": cfg.mode,
            "gate_theta": cfg.gate_theta,
            "w_tech": cfg.w_tech,
            "w_fund": cfg.w_fund,
            "entry_threshold": cfg.entry_threshold,
            "min_fund_confidence": cfg.min_fund_confidence,
            "signal_tf": None,
            "htf_tf": None,
        }

    # Proporsi bobot dua jalur per mode, dihitung LIVE dari `STYLE_PRESETS` —
    # sumber yang sama dengan kartu bobot panel atas (read_styles di dashboard).
    presets_by_mode: dict[str, list] = {}
    for p in STYLE_PRESETS.values():
        presets_by_mode.setdefault(p.mode, []).append(p)

    def _proporsi(name: str) -> str:
        if name == "veto_only":
            return "TA 100% · Fund 0% — teknikal saja"
        if name == "hierarchy":
            return "3 engine · prioritas Fund > Pola/Struktur > Teknikal (bukan bobot)"
        parts = [
            f"TA {p.tech_pct:.0f}% · Fund {p.fund_pct:.0f}% ({p.name})"
            for p in presets_by_mode.get(name, [])
        ]
        return " · ".join(parts) if parts else "—"

    for m in MODE_MECHANICS:
        mode_rows.append({
            **m,
            "is_active": m["name"] == params["mode"],
            "proporsi": _proporsi(m["name"]),
        })

    # trailing config
    trailing = None
    try:
        tcfg = CONFIG.risk.trailing
        if tcfg is not None:
            trailing = {
                "enabled": tcfg.enabled,
                "stages": " / ".join(f"{int(s):d}%" for s in tcfg.stages_pct),
                "close": f"{tcfg.close_fractions}",
                "be": f"{tcfg.be_start_pct:.0f}%",
            }
    except (AttributeError, KeyError):
        trailing = None

    # preset RR dari risk_overrides.json bila ada
    rr = None
    root = Path(root) if root is not None else Path(__file__).resolve().parent.parent
    rr_file = root / "data" / "risk_overrides.json"
    try:
        if rr_file.exists():
            ov = json.loads(rr_file.read_text(encoding="utf-8"))
            rr_val = ov.get("tp_r_multiple")
            if rr_val is not None:
                rr = {"raw": rr_val, "label": None}
                for lbl, val in RR_PRESETS.items():
                    if abs(float(rr_val) - val) < 1e-9:
                        rr["label"] = lbl
                        break
    except (OSError, ValueError, TypeError):
        rr = None

    # Parameter mode "hierarchy" (sistem 3-engine) — dibaca LIVE dari CONFIG,
    # bukan disalin ke teks. Ini "landasan mekanisme" yang dibagi dashboard + GUI.
    hierarchy = None
    try:
        hierarchy = {
            "priority": "Fundamental > Pola/Struktur > Teknikal",
            "struct_min_strength": cfg.struct_min_strength,
            "fund_min_bias": cfg.fund_min_bias,
            "min_fund_confidence": cfg.min_fund_confidence,
            "components": {
                "candles": CONFIG.structure.use_candles,
                "hhll": CONFIG.structure.use_hhll,
                "bos": CONFIG.structure.use_bos,
                "sr": CONFIG.structure.use_sr,
                "supply_demand": CONFIG.structure.use_supply_demand,
                "rsi": CONFIG.structure.use_rsi,
                "stoch": CONFIG.structure.use_stoch,
            },
            "tf_trust": dict(CONFIG.structure.tf_trust),
            "min_score": CONFIG.structure.min_score,
            "calibrated": bool(cfg.hierarchy_calibrated and CONFIG.structure.calibrated),
        }
    except (AttributeError, KeyError):
        hierarchy = None

    return {
        "error": None,
        "active_mode": params["mode"],
        "active_mode_label": mode_user_label(params["mode"]),
        "active_mode_stars": mode_risk_stars(params["mode"]),
        "active_preset": str(CONFIG.decision.style),
        "signal_tf": params["signal_tf"],
        "htf_tf": params["htf_tf"],
        "params": params,
        "modes": mode_rows,
        "trailing": trailing,
        "rr": rr,
        "hierarchy": hierarchy,
    }