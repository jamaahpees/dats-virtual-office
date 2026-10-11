"""Uji konfigurasi multi-runner, magic number unik, dan parameter live_runner."""

from __future__ import annotations

import pytest

from bot.config import (
    DEFAULT_STYLE,
    STYLE_PRESETS,
    TIMEFRAME_SECS,
    generate_magic,
    get_style_preset,
    StylePreset,
)
from bot.synthesis import MODES


def test_12_kombinasi_style_dan_mode_memiliki_magic_unik():
    """Seluruh kombinasi (n style x m mode) WAJIB memiliki magic number unik
    agar tidak saling menutup posisi di broker.

    Grid live hanya menjalankan 4 dari semuanya, tetapi generate_magic() tetap
    harus unik untuk seluruhnya: runner mode lain masih bisa dijalankan manual,
    dan posisi lama dari sesi banyak-runner sebelumnya masih memakai magic itu.
    Jumlah kombinasi dihitung dari MODES/STYLE_PRESETS, bukan konstanta keras —
    sejak fundamental_only dihapus, 3 style x 3 mode = 9.
    """
    magics = set()
    total_kombinasi = 0
    expected = len(STYLE_PRESETS) * len(MODES)

    for style_name in STYLE_PRESETS:
        for mode in MODES:
            magic = generate_magic(style=style_name, mode=mode)
            assert isinstance(magic, int)
            assert magic > 0
            assert magic not in magics, f"Magic duplikat: {magic} untuk ({style_name}, {mode})"
            magics.add(magic)
            total_kombinasi += 1

    assert total_kombinasi == expected
    assert len(magics) == expected


def test_grid_live_satu_runner_hanzo(monkeypatch):
    """Grid AKTIF = HANYA 1 runner Hanzo AI (master arbiter).

    Keputusan pemilik 2026-09-17: satu runner tunggal yang seluruh keputusan
    entry diambil master AI (Hanzo) di atas laporan 3 core. Tombol "MULAI SEMUA"
    dan `--start-all` memakai `get_active_runner_configs()` → persis 1 runner:
    `hanzo`, XAUUSDm, mode `hierarchy`, magic 20260504 (blok magic disjoint
    dari grid lama).

    Override mode runtime dinetralkan di sini: tes ini menguji KONTRAK identitas
    default. Efek override diuji terpisah di
    test_grid_active_configs_reflect_mode_override.
    """
    import scripts.run_live_grid as rlg
    monkeypatch.setattr(rlg, "load_mode_overrides", lambda: {})

    configs = rlg.get_active_runner_configs()
    assert len(configs) == 2

    by_id = {c["runner_id"]: c for c in configs}
    assert "hanzo" in by_id
    assert "btc_hanzo" in by_id

    c = by_id["hanzo"]
    assert c["runner_id"] == "hanzo"
    assert c["style"] == "hanzo"
    assert c["mode"] == "hierarchy"
    assert c["symbol"] == "XAUUSDm"
    assert c["enabled"] is True
    assert c["magic"] == 20260504

    b = by_id["btc_hanzo"]
    assert b["runner_id"] == "btc_hanzo"
    assert b["style"] == "hanzo"
    assert b["mode"] == "hierarchy"
    assert b["symbol"] == "BTCUSDm"
    assert b["enabled"] is True
    assert b["magic"] == 20270504


def test_grid_get_all_runner_configs_mirror_btc(monkeypatch):
    """`get_all_runner_configs()` = 10 runner: 5 gold aktif + 5 BTC cermin nonaktif.

    Setiap style/preset (termasuk hanzo & scalping_pola) membentuk pasangan di
    kedua simbol. Runner BTC (`btc_*`, BTCUSDm, blok magic 2027xxxx)
    enabled=False — tidak ikut `--start-all`, tapi siap dipanggil per-id.

    Runner `hanzo` diletakkan paling depan (bagian dari keputusan 1 runner).
    Override mode runtime dinetralkan supaya tes menguji kontrak identitas
    default, bukan state deployment yang bisa berubah.
    """
    import scripts.run_live_grid as rlg
    monkeypatch.setattr(rlg, "load_mode_overrides", lambda: {})
    get_all_runner_configs = rlg.get_all_runner_configs
    get_active_runner_configs = rlg.get_active_runner_configs

    all_c = get_all_runner_configs()
    assert len(all_c) == 10

    active = get_active_runner_configs()
    assert len(active) == 2
    active_ids = {c["runner_id"] for c in active}
    assert active_ids == {"hanzo", "btc_hanzo"}

    gold_ids = {
        "hanzo", "scalping_gate", "day_trading_weighted",
        "swing_weighted", "scalping_pola",
    }
    btc_ids = {
        "btc_hanzo", "btc_scalping_gate", "btc_day_trading_weighted",
        "btc_swing_weighted", "btc_scalping_pola",
    }

    # Runner hanzo didahulukan (urutan list berubah untuk memudahkan GUI).
    assert all_c[0]["runner_id"] == "hanzo"
    assert all_c[1]["runner_id"] == "btc_hanzo"

    seen = set()
    for c in all_c:
        rid = c["runner_id"]
        assert rid not in seen, f"runner_id duplikat: {rid}"
        seen.add(rid)
        if rid in gold_ids:
            assert c["symbol"] == "XAUUSDm"
            assert c["enabled"] is True
            assert 20260000 <= c["magic"] < 20270000, f"{rid} magic bukan blok gold"
        elif rid in btc_ids:
            assert c["symbol"] == "BTCUSDm"
            if rid == "btc_hanzo":
                assert c["enabled"] is True
            else:
                assert c["enabled"] is False
            assert 20270000 <= c["magic"] < 20280000, f"{rid} magic bukan blok BTC"
        else:
            raise AssertionError(f"runner_id tak dikenal: {rid}")

    # Magic gold dan BTC dua-duanya unik dan disjoint terhadap blok lawan.
    magics = [c["magic"] for c in all_c]
    assert len(set(magics)) == 10, "magic 10 runner tidak unik (tumpang tindih blok)"

    # Kesejajaran cermin: tiap style mode yang sama ada di kedua simbol.
    for c in all_c:
        if c["symbol"] != "BTCUSDm":
            continue
        stl = c["style"]
        gold_match = next((g for g in all_c
                           if g["symbol"] == "XAUUSDm" and g["style"] == c["style"]
                           and g["mode"] == c["mode"]), None)
        assert gold_match is not None, f"style {stl} mode {c['mode']} tanpa pasangan gold"

    # Magic Hanzo spesifik: 20260504 (gold) / 20270504 (BTC) — ID unik master AI.
    hanzo_gold = next(c for c in all_c if c["runner_id"] == "hanzo")
    hanzo_btc = next(c for c in all_c if c["runner_id"] == "btc_hanzo")
    assert hanzo_gold["magic"] == 20260504
    assert hanzo_btc["magic"] == 20270504


def test_grid_active_configs_reflect_mode_override(monkeypatch):
    """Override mode legacy → runner_id & magic ikut berubah, tetap di blok gold.

    Aktivasi `hierarchy` untuk ketiga gaya legacy (lewat
    `runner_mode_overrides.json`) membuat `get_all_runner_configs()` berisi
    `scalping_hierarchy` dsb. — identity berubah sesuai mode, TAPI magic tetap
    unik dan di blok gold (20260000–20269999).

    Runner Tunggal `hanzo` TIDAK terpengaruh override: ia tetap di `hierarchy`
    (semua keputusan oleh master AI) dan `get_active_runner_configs()` tetap
    mengembalikan persis 1 runner (hanzo).
    """
    import scripts.run_live_grid as rlg
    monkeypatch.setattr(rlg, "load_mode_overrides", lambda: {
        "scalping": "hierarchy",
        "day_trading": "hierarchy",
        "swing": "hierarchy",
    })

    active = rlg.get_active_runner_configs()
    assert len(active) == 2
    active_ids = {c["runner_id"] for c in active}
    assert active_ids == {"hanzo", "btc_hanzo"}

    all_c = rlg.get_all_runner_configs()
    all_ids = {c["runner_id"] for c in all_c}
    assert "scalping_hierarchy" in all_ids
    assert "day_trading_hierarchy" in all_ids
    assert "swing_hierarchy" in all_ids
    assert "scalping_pola" in all_ids  # tak dioverride → tetap gate
    assert "hanzo" in all_ids
    assert "btc_hanzo" in all_ids

    magics = [c["magic"] for c in all_c]
    assert len(set(magics)) == len(magics), "magic runner override tidak unik"
    for c in all_c:
        if not c["enabled"]:
            continue
        if c["runner_id"] == "hanzo":
            assert c["symbol"] == "XAUUSDm"
            assert 20260000 <= c["magic"] < 20270000, f"{c['runner_id']} magic keluar blok gold"
        elif c["runner_id"] == "btc_hanzo":
            assert c["symbol"] == "BTCUSDm"
            assert 20270000 <= c["magic"] < 20280000, f"{c['runner_id']} magic keluar blok btc"


def test_semua_mode_runner_config_diterima_live_runner():
    """Setiap mode yang bisa diproduksi runner config WAJIB ada di `MODES`.

    Regresi 2026-09-17: `live_runner.py --mode` sempat memakai daftar `choices`
    keras `[veto_only, gate, weighted]` yang KETINGGALAN `hierarchy`, sehingga
    ketiga runner hierarchy crash-loop (argparse exit 2) saat watchdog menstart-
    nya. Perbaikannya `choices=list(MODES)` (sumber kanonik). Tes ini mengunci
    kontrak: mode apa pun yang keluar dari get_all_runner_configs() harus di MODES,
    sehingga live_runner (choices=list(MODES)) pasti menerimanya.
    """
    import scripts.run_live_grid as rlg

    for c in rlg.get_all_runner_configs():
        assert c["mode"] in MODES, (
            f"runner {c['runner_id']} mode {c['mode']!r} tidak ada di MODES {MODES} — "
            f"live_runner --mode akan menolaknya (crash argparse)"
        )


def test_style_preset_memiliki_signal_tf_dan_htf_tf():
    for name, preset in STYLE_PRESETS.items():
        assert preset.signal_tf != "", f"{name} signal_tf kosong"
        assert preset.htf_tf != "", f"{name} htf_tf kosong"
        assert preset.signal_tf in TIMEFRAME_SECS
        assert preset.htf_tf in TIMEFRAME_SECS


def test_timeframe_secs_akurat():
    assert TIMEFRAME_SECS["M1"] == 60
    assert TIMEFRAME_SECS["M5"] == 300
    assert TIMEFRAME_SECS["M15"] == 900
    assert TIMEFRAME_SECS["M30"] == 1800
    assert TIMEFRAME_SECS["H1"] == 3600
    assert TIMEFRAME_SECS["H4"] == 14400
    assert TIMEFRAME_SECS["D1"] == 86400


def test_auto_derivation_signal_tf_htf_tf():
    p = StylePreset(
        name="custom",
        label="Custom",
        timeframes="M5-H1",
        mode="weighted",
        w_tech=0.7,
        w_fund=0.3,
        w_fund_range=(0.3, 0.3),
        gate_theta=0.3,
        fund_role="Test",
    )
    assert p.signal_tf == "M5"
    assert p.htf_tf == "H1"
