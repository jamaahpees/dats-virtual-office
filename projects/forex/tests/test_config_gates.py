"""Gerbang live di `Config.unverified()` — yang menentukan boleh/tidaknya live.

Tes di sini menjaga satu invarian yang mudah rusak tanpa disadari: mengalibrasi
SATU parameter tidak boleh pernah menjadi cara tidak sengaja membuka pintu live.
Sebelum `ValidationConfig` ada, menyetel `risk.limits_calibrated = True` membuat
`unverified()` kosong — padahal yang selesai hanya penetapan limit kerugian,
bukan pembuktian bahwa strateginya punya edge.
"""

from __future__ import annotations

from dataclasses import replace

from bot.config import CONFIG, BELUM_DIVERIFIKASI, Config, ValidationConfig


def test_limit_risiko_sudah_dikalibrasi_dari_monte_carlo():
    """Hasil scripts/calibrate_risk_limits.py, lihat BUKU_PUTIH 7.2.

    Angka ini dikalibrasi ULANG dua kali. Pertama (v0.10) setelah perbaikan
    look-ahead bar HTF: kurva ekuitas yang lama drawdown-nya terlalu kecil,
    sehingga kill switch 12,5% terlalu ketat. Kedua (v0.11) setelah dasarnya
    diperbaiki dari "p99 Monte Carlo" menjadi "max(max-DD jalan nyata, p99 MC)":
    resampling membongkar rentetan rugi berurutan sehingga p99-nya (13,73%)
    justru di bawah drawdown jalan yang di-resample (15,15%), dan kill switch
    14,5% menyala pada data yang dipakai menurunkannya.
    """
    r = CONFIG.risk
    assert r.limits_calibrated is True
    assert r.daily_loss_limit_pct == 2.5
    assert r.max_dd_killswitch_pct == 16.0
    # Kill switch harus di atas drawdown yang benar-benar terjadi pada potongan
    # yang dipakai mengalibrasinya; kalau tidak, ia bukan gerbang "ada yang
    # rusak" melainkan bagian dari strategi.
    assert r.max_dd_killswitch_pct > 15.15
    assert not any("daily_loss_limit_pct" in p for p in CONFIG.unverified())


def test_kill_switch_di_atas_limit_harian():
    """Kalau kill switch <= limit harian, limit harian jadi kode mati: kill switch
    akan selalu menyala lebih dulu."""
    assert CONFIG.risk.max_dd_killswitch_pct > CONFIG.risk.daily_loss_limit_pct


def test_live_masih_terkunci_walau_limit_sudah_dikalibrasi():
    """Fase 4-6 belum dijalankan, jadi unverified() WAJIB masih berisi."""
    pending = CONFIG.unverified()
    assert pending, "unverified() kosong -> pintu live terbuka tanpa walk-forward"
    assert any("walkforward" in p for p in pending)
    assert any("deflated_sharpe" in p for p in pending)
    assert any("forward_test_days" in p for p in pending)


def test_default_validasi_semua_belum_lulus():
    v = ValidationConfig()
    assert v.walkforward_passed is False
    assert v.deflated_sharpe_passed is False
    assert v.forward_test_days == 0
    assert v.min_forward_test_days > 0


def test_semua_gerbang_lulus_baru_membuka_live():
    """Satu-satunya jalan unverified() kosong: setiap gerbang benar-benar lulus.

    Termasuk gerbang Hanzo (master AI arbiter): selama `hanzo.calibrated=False`,
    unverified() tidak pernah kosong sekalipun validation lulus.
    """
    cfg = Config(
        validation=ValidationConfig(
            walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=30
        ),
        hanzo=replace(CONFIG.hanzo, calibrated=True),
    )
    assert cfg.unverified() == []


def test_hanzo_calibrated_false_memblokir_live():
    """Master AI arbiter yang belum terkalibrasi harus menahan live.

    Komponen keputusan baru (Hanzo) memakai aturan yang sama dengan hierarki:
    selama calibrated=False ia masuk unverified() dan memblokir live, dan
    mengalibrasi satu gerbang lain TIDAK bisa membukanya sendirian.
    """
    # validation lulus tapi Hanzo belum → tetap ada di pending.
    cfg = Config(
        validation=ValidationConfig(
            walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=30
        ),
    )
    pending = cfg.unverified()
    assert any("hanzo" in p for p in pending)

    # Hanzo lulus sendirian tidak membuka live: validation jalur lain masih blokir.
    cfg2 = Config(hanzo=replace(CONFIG.hanzo, calibrated=True))
    pending2 = cfg2.unverified()
    assert pending2, "hanzo.calibrated saja tidak boleh membuka live"
    assert not any("hanzo" in p for p in pending2)


def test_forward_test_kurang_dari_minimum_tetap_memblokir():
    v = ValidationConfig(
        walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=29
    )
    pending = Config(validation=v, hanzo=replace(CONFIG.hanzo, calibrated=True)).unverified()
    assert len(pending) == 1
    assert "forward_test_days" in pending[0]


def test_spread_belum_dikalibrasi_tetap_memblokir():
    """Gerbang lama tidak boleh hilang saat gerbang baru ditambahkan."""
    cfg = Config(
        execution=replace(CONFIG.execution, max_spread_points=BELUM_DIVERIFIKASI),
        validation=ValidationConfig(
            walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=30
        ),
        hanzo=replace(CONFIG.hanzo, calibrated=True),
    )
    assert cfg.unverified() == ["execution.max_spread_points"]


def test_limit_belum_dikalibrasi_tetap_memblokir():
    cfg = Config(
        risk=replace(CONFIG.risk, limits_calibrated=False),
        validation=ValidationConfig(
            walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=30
        ),
        hanzo=replace(CONFIG.hanzo, calibrated=True),
    )
    pending = cfg.unverified()
    assert len(pending) == 1
    assert "daily_loss_limit_pct" in pending[0]
