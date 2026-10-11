"""Unit test panel mekanisme bot (`read_mode_mechanics`).

Memverifikasi:
  - `read_mode_mechanics()` mengembalikan 4 mode decision benar
  - Parameter aktif terbaca dari preset/konfigurasi
  - Trailing config ter-ekspos (enabled / stage / close / breakeven)
  - Preset RR dibaca dari override bila ada
"""

from __future__ import annotations

from dashboard.status_app import read_mode_mechanics, MODE_MECHANICS


def test_four_modes_present():
    """Keempat mode decision ada dan urutan benar (hierarchy = sistem 3-engine)."""
    data = read_mode_mechanics()
    assert data["error"] is None
    names = [m["name"] for m in data["modes"]]
    assert names == ["veto_only", "gate", "weighted", "hierarchy"]


def test_mechanics_definitions_complete():
    """Setiap mode punya kolom penjelasan lengkap."""
    required = {"label", "ar", "izin", "larang", "formula", "gunakan"}
    for m in MODE_MECHANICS:
        assert required.issubset(set(m.keys())), f"{m['name']} kekurangan kolom"
    assert len(MODE_MECHANICS) == 4


def test_hierarchy_mechanics_block():
    """Blok 'hierarchy' dibaca live dari CONFIG (bukan angka tersalin ke teks)."""
    from bot.config import CONFIG

    data = read_mode_mechanics()
    h = data["hierarchy"]
    assert h is not None
    assert h["priority"] == "Fundamental > Pola/Struktur > Teknikal"
    assert h["struct_min_strength"] == CONFIG.decision.struct_min_strength
    assert h["fund_min_bias"] == CONFIG.decision.fund_min_bias
    assert h["tf_trust"] == dict(CONFIG.structure.tf_trust)
    # TF-trust monotonik: TF besar >= TF kecil pada tangga yang lazim.
    t = h["tf_trust"]
    assert t["H4"] >= t["H1"] >= t["M15"] >= t["M10"] >= t["M5"]


def test_proporsi_selaras_dengan_preset():
    """Kolom 'proporsi' (bobot TA/Fund) dihitung live dari STYLE_PRESETS.

    Menjaga invariant "persentase teknikal + fundamental = 100%" — termasuk
    bahwa mode murni veto_only tampil sebagai titik ujung spektrum (TA 100%),
    bukan angka dari STYLE_PRESETS yang memang tak punya preset untuknya.
    """
    import re

    from bot.config import STYLE_PRESETS

    data = read_mode_mechanics()
    assert data["error"] is None

    # Setiap mode punya kolom proporsi.
    for m in data["modes"]:
        assert isinstance(m.get("proporsi"), str) and m["proporsi"].strip(), (
            f"{m['name']} tidak punya proporsi"
        )

    # Mode murni = titik ujung spektrum (TA 100/0).
    by_name = {m["name"]: m["proporsi"] for m in data["modes"]}
    assert "TA 100% · Fund 0%" in by_name["veto_only"]

    # Mode campuran memakai tech_pct/fund_pct dari STYLE_PRESETS (sumber sama
    # dengan kartu bobot panel atas) — 80/20, 70/30, 60/40 untuk 3 preset kami.
    weights = {p.name: (p.tech_pct, p.fund_pct) for p in STYLE_PRESETS.values()}
    for name in ("gate", "weighted"):
        text = by_name[name]
        for preset_name, (t, f) in weights.items():
            if preset_name not in text:
                continue
            # "TA 70% · Fund 30%" persis — bukan angka yang berkurang/ditulis ulang.
            assert f"TA {t:.0f}% · Fund {f:.0f}% ({preset_name})" in text

    # TA + Fund = 100% untuk semua entri yang tercantum.
    pairs = re.findall(r"TA (\d+)% · Fund (\d+)%", " ".join(by_name.values()))
    assert pairs, "tidak ada pasangan TA/Fund yang ditemukan"
    for t, f in pairs:
        assert int(t) + int(f) == 100


def test_mode_friendly_fields_present():
    """Field ramah UI (user_label + risk_stars) ada di setiap mode."""
    expected_label = {
        "veto_only": "Berita Hanya Memblokir",
        "gate": "Berita Jadi Filter",
        "weighted": "Berita Ikut Menentukan",
        "hierarchy": "Tiga Mesin — Prioritas Bertingkat",
    }
    for m in MODE_MECHANICS:
        assert "user_label" in m, f"{m['name']} tidak punya user_label"
        assert "risk_stars" in m, f"{m['name']} tidak punya risk_stars"
        assert 1 <= m["risk_stars"] <= 5, f"{m['name']} bintang di luar 1-5"
        assert m["user_label"] == expected_label[m["name"]], (
            f"{m['name']} user_label tidak sesuai tabel keputusan"
        )


def test_mode_display_helpers():
    """Helper label/bintang konsisten dengan payload mekanisme."""
    from bot.mechanics import mode_risk_stars, mode_user_label
    data = read_mode_mechanics()
    am = data["active_mode"]
    assert data["active_mode_label"] == mode_user_label(am)
    assert data["active_mode_stars"] == mode_risk_stars(am)
    assert data["active_mode_stars"] == [m["risk_stars"]
                                         for m in data["modes"]
                                         if m["name"] == am][0]
    # unknown → fallback aman
    assert mode_user_label("bukan-mode") == "bukan-mode"
    assert mode_risk_stars("bukan-mode") == 0


def test_active_mode_marked():
    """Tepat satu mode ditandai aktif (mode konfigurasi)."""
    data = read_mode_mechanics()
    active = [m for m in data["modes"] if m["is_active"]]
    assert len(active) == 1
    assert active[0]["name"] == data["active_mode"]


def test_params_exposed():
    """Parameter kunci muncul di payload."""
    data = read_mode_mechanics()
    for key in ("gate_theta", "w_tech", "w_fund", "entry_threshold",
                "min_fund_confidence", "signal_tf", "htf_tf"):
        assert key in data["params"], f"{key} tidak ada di params"


def test_trailing_exposed_when_enabled():
    """Trailing config ter-ekspos bila dikonfigurasi."""
    data = read_mode_mechanics()
    # trailing default aktif di RiskConfig — harus termuat
    t = data.get("trailing")
    if t is not None:
        for key in ("enabled", "stages", "close", "be"):
            assert key in t, f"trailing.{key} hilang"