"""Satu sumber kebenaran untuk seluruh parameter bot.

Aturan dari BUKU_PUTIH.md: angka yang belum diverifikasi dari data nyata ditandai
BELUM_DIVERIFIKASI. Jangan menuliskan angka tebakan tanpa penanda itu, dan jangan
memakai parameter bertanda itu di jalur live.

Setiap parameter yang bisa dioptimasi menambah risiko overfitting. Catat jumlah
konfigurasi yang diuji (lihat TRIAL_LOG_PATH) untuk perhitungan deflated Sharpe.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from bot.account_profiles import (
    active_account_type as active_profile_type_name,
    is_calibrated as account_profile_calibrated,
    is_cent as account_profile_is_cent,
)

from bot.trailing import TrailingConfig

# Penanda untuk nilai yang wajib dikalibrasi dari data nyata sebelum dipakai live.
BELUM_DIVERIFIKASI = None

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
TRIAL_LOG_PATH = ROOT / "reports" / "trial_log.csv"

# Nama simbol emas berbeda per broker. Exness-MT5Trial17 (akun standard) memakai
# akhiran "m" -- diverifikasi via scripts/verify_fase0.py, JANGAN diasumsikan
# sama di broker lain.
SYMBOL = "XAUUSDm"
TIMEFRAME = "M15"
HTF_TIMEFRAME = "H4"


@dataclass(frozen=True)
class TechnicalConfig:
    """Jalur B — kuantitatif/teknikal.

    Nilai awal, bukan hasil optimasi. EMA 20/50 dan ADX 20 adalah konvensi umum;
    PDF #1 sendiri mengingatkan ambang indikator bergantung konteks.
    """

    ema_fast: int = 20
    ema_slow: int = 50
    htf_ema: int = 200
    adx_period: int = 14
    adx_min: float = 20.0
    atr_period: int = 14
    # Jarak EMA (dinormalisasi ATR) yang dianggap strength = 1.0
    strength_atr_span: float = 1.5


@dataclass(frozen=True)
class FundamentalConfig:
    """Jalur A — news & fundamental."""

    # Peluruhan pengaruh kejutan makro. 48 jam = pengaruh tinggal separuh setelah 2 hari.
    half_life_hours: float = 48.0
    # Jumlah rilis sebelumnya untuk menormalisasi kejutan menjadi z-score.
    z_window: int = 20
    # Jendela event-study: return berapa menit setelah rilis yang diregresikan.
    event_window_min: int = 60
    currencies: tuple[str, ...] = ("USD",)
    impacts: tuple[str, ...] = ("high",)
    # Event dengan |t-stat| di bawah ini dibuang — pengaruhnya tidak terbukti.
    min_beta_tstat: float = 2.0
    cot_percentile_window_years: int = 3
    # Umur maksimum data sebelum confidence mulai turun.
    calendar_staleness_hours: float = 24.0
    cot_staleness_days: float = 10.0
    # Pembagi sebelum tanh saat memetakan skor mentah ke bias -1..+1. Makin kecil,
    # makin cepat bias menjenuh. Dikalibrasi walk-forward, bukan ditebak.
    bias_scale: float = 2.0
    # Batas |z| agar satu rilis ekstrem tidak mendominasi seluruh bias.
    z_clip: float = 3.0
    # Bobot antar komponen. None = belum ditentukan walk-forward; sementara dibagi rata
    # di antara komponen yang tersedia.
    w_macro: float | None = BELUM_DIVERIFIKASI
    w_cot: float | None = BELUM_DIVERIFIKASI
    w_intermarket: float | None = BELUM_DIVERIFIKASI
    w_news: float | None = BELUM_DIVERIFIKASI

    # ── Komponen D: sentimen berita hasil scraping (skor pra-hitung LLM) ───────
    # Skor sentimen artikel (data/news_sentiment.csv) dibuat DI LUAR jalur
    # keputusan oleh scripts/score_news_sentiment.py (LLM). build_fundamental_view
    # HANYA membaca skor jadi — tetap fungsi murni & deterministik (aturan #2),
    # backtest reproducible, dan bila AI/URL mati keputusan memakai skor TERAKHIR
    # (STALE), tidak abstain (keputusan pemilik 2026-09-17). Look-ahead dijaga:
    # hanya artikel dengan published_at <= as_of yang dipakai (aturan #5).
    # Peluruhan pengaruh berita: 12 jam = pengaruh tinggal separuh setelah 12 jam.
    news_half_life_hours: float = 12.0
    # Umur maksimum skor sebelum confidence mulai turun (ditandai STALE).
    news_staleness_hours: float = 24.0
    # Horizon pemakaian: artikel lebih tua dari ini tidak lagi diperhitungkan.
    news_horizon_hours: float = 72.0

    # ── Komponen C: rezim intermarket (DXY) ───────────────────────────────────
    # Panjang jendela rolling untuk skor rezim, dalam bar M15. 96 bar = 24 jam.
    # Titik awal, bukan hasil optimasi.
    intermarket_window_bars: int = 96
    # Ambang signifikansi koefisien DXY→emas. Sengaja disamakan dengan
    # min_beta_tstat: satu standar bukti untuk seluruh Jalur A.
    intermarket_min_tstat: float = 2.0

    # ── Bobot ketersediaan untuk perhitungan confidence ───────────────────────
    # Ini BUKAN bobot penggabungan bias (w_* di atas), melainkan seberapa besar
    # tiap komponen menyumbang keyakinan bahwa FundamentalView layak dipercaya.
    # Dibagi rata karena belum ada kalibrasi walk-forward — prinsip yang sama
    # dengan penggabungan bias: tanpa bukti, membagi tak rata berarti menebak.
    # Sebelum v0.7 nilainya dihardcode 0,5/0,3/0,2 di bot/news/view.py; angka itu
    # tebakan yang tidak pernah diuji dan membuat Komponen C sendirian tidak
    # pernah melewati decision.min_fund_confidence.
    conf_w_macro: float = 1.0 / 3.0
    conf_w_cot: float = 1.0 / 3.0
    conf_w_intermarket: float = 1.0 / 3.0
    # Komponen D (sentimen berita) diberi bobot ketersediaan yang sama besar,
    # sehingga berita SENDIRIAN (saat kalender/COT/DXY kosong) tetap melewati
    # decision.min_fund_confidence (0.25) → Fundamental tidak abstain. Ini yang
    # menutup celah "3 core tak seimbang" saat bundel tanpa data kalender.
    conf_w_news: float = 1.0 / 3.0


@dataclass(frozen=True)
class DecisionConfig:
    """Sintesis kedua jalur.

    mode "gate" adalah default karena hanya menambah satu parameter bebas (theta),
    sementara "weighted" menambah dua atau lebih dan lebih rentan overfitting.
    """

    mode: str = "gate"  # veto_only | gate | weighted | hierarchy
    gate_theta: float = 0.30
    # Hanya dipakai di mode "weighted".
    w_tech: float = 0.70
    w_fund: float = 0.30
    entry_threshold: float = 0.50
    # Di bawah confidence ini, Jalur A diabaikan dan sintesis bersandar ke Jalur B.
    min_fund_confidence: float = 0.25
    # w_tech/w_fund berasal dari STYLE_PRESETS (praktik trading), belum dari
    # walk-forward. Selama False, mode "weighted" dilarang live -- lihat unverified().
    weights_calibrated: bool = False
    # Preset gaya trading yang menurunkan bobot di atas. Hanya untuk jejak audit.
    style: str = "day_trading"
    # ── Mode "hierarchy" (sistem 3-engine, prioritas absolut) ──────────────────
    # Urutan override: Fundamental > Pola/Struktur > Teknikal. Ambang di bawah
    # menentukan kapan sebuah lapisan cukup "yakin" untuk menimpa lapisan bawah.
    struct_min_strength: float = 0.35   # StructureView.strength minimum untuk override Teknikal
    fund_min_bias: float = 0.30         # |FundamentalView.bias| minimum untuk override
    # Dikunci pra-registrasi; selama False, mode "hierarchy" dilarang live.
    hierarchy_calibrated: bool = False
    # ── Mode "dynamic" (1 mode tunggal rezim-shift + ATR-risk + disiplin COT) ──
    # setup di web dashboard. Dikunci pra-registrasi; selama False, mode
    # "dynamic" dilarang live (sama dengan "hierarchy"/"weighted").
    dynamic_calibrated: bool = False


@dataclass(frozen=True)
class HanzoConfig:
    """Master AI Arbiter (lapisan LIVE — bukan jalur keputusan murni).

    Hanzo AI menimbang laporan 3-core (Teknikal, Pola/Struktur, Fundamental)
    lalu memutuskan entry (layak / arah / SL-TP). Selama calibrated=False,
    live REAL terkunci CONFIG.unverified().
    """

    arbiter_active: bool = True           # Master AI aktif di live
    news_fresh_hours: float = 6.0         # Ambang kesegaran berita saat setup (jam)
    timeout_sec: int = 20                 # Timeout panggilan LLM
    sl_min_atr_mult: float = 2.0          # Lantai SL minimal (x ATR)
    calibrated: bool = False              # Pra-registrasi: belum lolos walk-forward


@dataclass(frozen=True)
class StructureConfig:
    """Parameter Engine Pola/Struktur (engine analisis ke-3, terpisah).

    Semua nilai DIKUNCI pra-registrasi. `calibrated=False` → mode "hierarchy"
    otomatis masuk Config.unverified() sehingga live terblokir sampai lolos
    walk-forward + deflated Sharpe + forward test.
    """

    # Komponen aktif (semua dipakai sesuai arahan pemilik).
    use_candles: bool = True
    use_hhll: bool = True
    use_bos: bool = True
    use_sr: bool = True
    use_supply_demand: bool = True
    use_rsi: bool = True
    use_stoch: bool = True

    # Parameter komponen.
    swing_n: int = 2
    sr_window: int = 50
    sd_window: int = 50
    rsi_period: int = 14
    stoch_k: int = 14
    stoch_d: int = 3
    stoch_smooth: int = 3
    # Kedekatan ke level S/R & zona sebagai fraksi lebar rentang agar dianggap "di level".
    level_proximity: float = 0.10

    # trust per timeframe — MONOTONIK naik terhadap ukuran TF. Arahan pemilik:
    # timeframe besar lebih dipercaya, timeframe pendek low-trust. Parametrik.
    tf_trust: dict = field(default_factory=lambda: {
        "M1": 0.20, "M5": 0.30, "M10": 0.45, "M15": 0.60,
        "M30": 0.70, "H1": 0.80, "H4": 1.00, "D1": 1.00,
    })
    # Skor bersih ternormalisasi minimum agar arah tidak FLAT.
    min_score: float = 0.15
    # Kalibrasi walk-forward belum ada → ikut memblokir live di mode hierarchy.
    calibrated: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# Preset bobot dua jalur menurut gaya trading
# ─────────────────────────────────────────────────────────────────────────────
# Pembagian TA : Sentimen di bawah ini berasal dari praktik trading umum, BUKAN
# dari kalibrasi walk-forward pada data proyek ini. Buku putih 8.4 menetapkan
# bobot yang sah hanya boleh keluar dari perbandingan empat mode pada data yang
# sama; karena itu setiap preset ditandai calibrated=False dan memakainya di mode
# "weighted" akan muncul di Config.unverified().
#
# Logikanya konsisten: makin panjang horizon, makin besar porsi repricing harga
# yang digerakkan aliran makro dan bukan mikrostruktur, jadi porsi Jalur A naik.
# Pada horizon terpendek Jalur A praktis hanya penyaring -- itu persis mode
# "gate", bukan "weighted", sehingga preset juga membawa mode yang sesuai.
#
# gate_theta bergerak berlawanan arah dengan w_fund dan itu memang disengaja:
# makin kecil porsi fundamental, makin ekstrem bias yang dibutuhkan sebelum ia
# boleh membatalkan sinyal teknikal. Ketiga nilainya ditetapkan eksplisit per
# preset, bukan diturunkan dari rumus, supaya tidak ada parameter bebas
# tersembunyi yang ikut dioptimasi tanpa tercatat.


@dataclass(frozen=True)
class StylePreset:
    """Satu gaya trading beserta pembagian bobot dua jalurnya."""

    name: str
    label: str
    timeframes: str
    # Mode sintesis yang cocok dengan peran Jalur A pada gaya ini.
    mode: str
    w_tech: float
    w_fund: float
    # Rentang yang disarankan untuk porsi fundamental; w_fund adalah titik operasinya.
    w_fund_range: tuple[float, float]
    gate_theta: float
    fund_role: str
    # Belum ada preset yang lolos walk-forward. Jangan diubah tanpa bukti + trial log.
    calibrated: bool = False
    # Timeframe sinyal dan HTF filter terurai (machine-readable).
    signal_tf: str = ""
    htf_tf: str = ""

    def __post_init__(self) -> None:
        total = self.w_tech + self.w_fund
        if abs(total - 1.0) > 1e-9:
            raise ValueError(
                f"preset {self.name!r}: w_tech + w_fund harus 1,0, bukan {total}"
            )
        lo, hi = self.w_fund_range
        if not lo <= self.w_fund <= hi:
            raise ValueError(
                f"preset {self.name!r}: w_fund {self.w_fund} di luar rentang {self.w_fund_range}"
            )
        # Turunkan signal_tf dan htf_tf dari string timeframes jika belum disetel eksplisit
        if not self.signal_tf or not self.htf_tf:
            parts = self.timeframes.split("-")
            sig = parts[0].strip() if len(parts) >= 1 else "M15"
            htf = parts[1].strip() if len(parts) >= 2 else "H4"
            if not self.signal_tf:
                object.__setattr__(self, "signal_tf", sig)
            if not self.htf_tf:
                object.__setattr__(self, "htf_tf", htf)

    @property
    def tech_pct(self) -> float:
        return round(self.w_tech * 100.0, 1)

    @property
    def fund_pct(self) -> float:
        return round(self.w_fund * 100.0, 1)

    @property
    def range_label(self) -> str:
        """Misal '35-45%' -- ditampilkan di dashboard sebagai rentang saran."""
        lo, hi = self.w_fund_range
        if abs(hi - lo) < 1e-9:
            return f"{lo * 100:.0f}%"
        return f"{lo * 100:.0f}-{hi * 100:.0f}%"

    def decision_config(self, **overrides) -> DecisionConfig:
        """DecisionConfig yang menerapkan preset ini.

        `weights_calibrated` sengaja diturunkan dari preset, jadi preset yang
        belum terbukti otomatis memblokir live lewat Config.unverified().
        """
        base = {
            "mode": self.mode,
            "gate_theta": self.gate_theta,
            "w_tech": self.w_tech,
            "w_fund": self.w_fund,
            "weights_calibrated": self.calibrated,
            "style": self.name,
        }
        base.update(overrides)
        return DecisionConfig(**base)


STYLE_PRESETS: dict[str, StylePreset] = {
    p.name: p
    for p in (
        StylePreset(
            name="scalping",
            label="Scalping / Intraday",
            timeframes="M1-M15",
            mode="gate",
            w_tech=0.80,
            w_fund=0.20,
            w_fund_range=(0.20, 0.20),
            gate_theta=0.50,
            fund_role=(
                "Hampir murni penyaring: melarang arah yang berlawanan dengan berita "
                "negatif kuat, tidak pernah membuka posisi sendiri."
            ),
            signal_tf="M1",
            htf_tf="M15",
        ),
        StylePreset(
            name="day_trading",
            label="Day Trading / Swing pendek",
            timeframes="M15-H4",
            mode="weighted",
            w_tech=0.70,
            w_fund=0.30,
            w_fund_range=(0.30, 0.30),
            gate_theta=0.30,
            fund_role=(
                "Ikut menentukan arah, tetapi Jalur B tetap pemegang suara mayoritas. "
                "Ini gaya yang dipakai proyek (sinyal M15 + filter H4)."
            ),
            signal_tf="M15",
            htf_tf="H4",
        ),
        StylePreset(
            name="swing",
            label="Swing / Position",
            timeframes="H4-D1",
            mode="weighted",
            w_tech=0.60,
            w_fund=0.40,
            w_fund_range=(0.35, 0.45),
            gate_theta=0.20,
            fund_role=(
                "Fundamental dan sentimen berpengaruh besar; horizon cukup panjang "
                "sehingga repricing makro sempat terjadi di dalam masa tahan posisi."
            ),
            signal_tf="H4",
            htf_tf="D1",
        ),
        # Runner tunggal "hanzo" (2026-09-17, keputusan pemilik): bukan grid
        # multi-runner — semua keputusan entry diambil master AI (Hanzo) di atas
        # laporan 3 core (Teknikal, Pola/Struktur, Fundamental/Berita). Mode
        # "hierarchy" menghasilkan core_status/cores_absen; Hanzo menolak bila
        # salah satu core absen. calibrated=False (komponen keputusan baru →
        # never dibuka ke live REAL via CONFIG.unverified(); demo boleh).
        StylePreset(
            name="hanzo",
            label="Hanzo AI (Master Arbiter)",
            timeframes="M15-H4",
            mode="hierarchy",
            w_tech=0.50,
            w_fund=0.50,
            w_fund_range=(0.50, 0.50),
            gate_theta=0.30,
            fund_role=(
                "Keputusan final oleh master AI (Hanzo) berdasarkan laporan 3-core: "
                "Teknikal, Pola/Struktur, dan Fundamental/Berita. Hanzo menolak entry "
                "bila salah satu core tidak terwakili atau bila AI mati."
            ),
            signal_tf="M15",
            htf_tf="H4",
        ),
    )
}

# Gaya yang dipakai proyek saat ini. Bukan pilihan estetis: timeframe sinyal M15
# dengan filter H4 jatuh persis di rentang gaya ini.
DEFAULT_STYLE = "day_trading"


def get_style_preset(name: str = DEFAULT_STYLE) -> StylePreset:
    try:
        return STYLE_PRESETS[name]
    except KeyError:
        raise ValueError(
            f"gaya trading tidak dikenal: {name!r}. "
            f"Pilihan: {', '.join(STYLE_PRESETS)}"
        ) from None


TIMEFRAME_SECS: dict[str, int] = {
    "M1": 60,
    "M5": 5 * 60,
    "M15": 15 * 60,
    "M30": 30 * 60,
    "H1": 60 * 60,
    "H4": 4 * 60 * 60,
    "D1": 24 * 60 * 60,
}

STYLE_MAGIC_CODES: dict[str, int] = {
    "scalping": 100,
    "day_trading": 200,
    "swing": 300,
    "scalping_pola": 400,
    # Runner tunggal "hanzo" — semua keputusan oleh master AI (Hanzo).
    # Blok magic terpisah (500) supaya tidak bertabrakan dengan runner grid lama
    # yang masih mungkin meninggalkan posisi pada magic 2026xxxx.
    "hanzo": 500,
}

MODE_MAGIC_CODES: dict[str, int] = {
    "veto_only": 1,
    "gate": 2,
    "weighted": 3,
    "hierarchy": 4,  # sistem 3-engine — kode eksplisit, jangan andalkan .get(...,0)
    "dynamic": 5,    # 1 mode tunggal rezim-shift + ATR-risk (kode eksplisit)
}

# Basis blok magic per simbol. Setiap simbol mendapat blok 10000 yang disjoint
# dari blok lain, sehingga kombinasi style(100..400) + mode(1..4) tidak pernah
# bertabrakan antar-simbol pada satu akun MT5. Blok emas 20260xxx adalah nilai
# historis grid; blok BTC 20270xxx sengaja di atasnya.
SYMBOL_MAGIC_BASES: dict[str, int] = {
    "XAUUSDm": 20260000,
    "BTCUSDm": 20270000,
}


def generate_magic(style: str = DEFAULT_STYLE, mode: str = "weighted", base: int = 20260000,
                   symbol: str | None = None) -> int:
    """Hasilkan nomor magic unik per kombinasi style dan mode.

    Mencegah runner multi-mode / multi-timeframe saling menutup posisi saat
    berjalan paralel pada satu akun MT5. Grid live sekarang 3 runner, tetapi
    magic tetap dihitung untuk seluruh 12 kombinasi: posisi lama dari sesi
    12-runner masih memakai magic itu dan tidak boleh bentrok.

    simbol opsional memilih blok melalui SYMBOL_MAGIC_BASES; kwarg ``base``
    eksplisit tetap menang bila diberi (kompatibilitas pemanggil lama).
    """
    s_code = STYLE_MAGIC_CODES.get(style, 0)
    m_code = MODE_MAGIC_CODES.get(mode, 0)
    if symbol is not None:
        base = SYMBOL_MAGIC_BASES.get(symbol, base)
    return base + s_code + m_code


@dataclass(frozen=True)
class RiskConfig:
    """Position sizing dan batas kerugian.

    Dipilih fixed fractional, bukan Kelly: Kelly butuh estimasi probabilitas menang
    dan payoff yang pada sampel kecil sangat tidak stabil dan cenderung menghasilkan
    sizing berlebihan.
    """

    risk_per_trade_pct: float = 0.5
    sl_atr_mult: float = 2.0
    tp_r_multiple: float = 2.0
    max_open_positions: int = 1
    # Dikalibrasi scripts/calibrate_risk_limits.py (2026-09-06) pada data UJI
    # out-of-sample, mode veto_only+gate, limit dimatikan saat mengukur supaya
    # ekornya tidak terpotong oleh limit yang sedang diukur. Rinciannya di
    # reports/risk_calibration.csv dan BUKU_PUTIH.md 7.2.
    #
    # DIKALIBRASI ULANG setelah perbaikan look-ahead bar HTF (v0.10). Angka
    # sebelumnya (killswitch 12,5%) berasal dari kurva ekuitas yang tercemar
    # look-ahead, jadi drawdownnya terlalu kecil dan limitnya terlalu ketat.
    #
    # Kedua angka menjawab pertanyaan berbeda, jadi persentilnya berbeda:
    #  - daily: circuit breaker harian, MEMANG dirancang menyala sesekali ->
    #    p95 kerugian harian (batas atas CI bootstrap) 1,73% + 0,50% kelonggaran
    #    floating loss = 2,23% -> dibulatkan ke atas 2,5%.
    #  - killswitch: gerbang "ada yang rusak", TIDAK boleh menyala pada jalan yang
    #    sehat -> max(max-DD jalan nyata 15,15%; p99 max-drawdown Monte Carlo
    #    13,73%) + 0,50% = 15,65% -> 16,0%.
    # Kelonggaran 0,50% = risk_per_trade_pct x max_open_positions: kurva ekuitas
    # backtest hanya bergerak saat posisi ditutup, sedangkan RiskState.daily_loss_pct
    # di live memakai ekuitas termasuk floating.
    #
    # DIKALIBRASI ULANG KEDUA KALINYA (v0.11): dasarnya bukan lagi p99 Monte Carlo
    # saja. Resampling mengacak urutan trade, dan pengacakan itu membongkar
    # rentetan rugi berturut-turut yang justru menciptakan drawdown - p99-nya
    # (13,73%) ternyata DI BAWAH drawdown jalan yang di-resample itu sendiri
    # (15,15%). Nilai 14,5% karenanya menyala pada data yang dipakai
    # menurunkannya, yang berarti ia bukan gerbang "ada yang rusak" melainkan
    # bagian dari strategi.
    #
    # PERINGATAN yang tidak hilang dengan angka baru ini: 16,0% diturunkan dari
    # potongan UJI 0,62 tahun. Pada seluruh periode M15 (2,11 tahun) max drawdown
    # tanpa limit adalah 28,94% -- jadi kill switch ini TETAP akan menyala di
    # riwayat penuh. Itu temuan tentang profil risiko strateginya, bukan alasan
    # menaikkan limit lagi; jalan keluarnya menurunkan risk_per_trade_pct, dan
    # itu keputusan sadar yang belum diambil.
    daily_loss_limit_pct: float = 2.5
    max_dd_killswitch_pct: float = 16.0
    # Pengaman terakhir terhadap bug sizing. Tidak pernah boleh dilampaui.
    # 2026-09-17 (keputusan pemilik): diturunkan 0.10 → 0.01 (lot MINIMUM broker
    # Exness Standard). Ekuitas demo besar ($149k) membuat sizing fixed-fractional
    # selalu meminta lot > cap, jadi cap inilah yang mengikat — dengan 0.01 setiap
    # posisi = lot terkecil (risiko $ per posisi paling kecil). CATATAN: lot TIDAK
    # menentukan lebar SL/TP (itu dari sl_atr_mult / tp_r_multiple / mode percent);
    # mengecilkan lot hanya memperkecil nilai $/pip, bukan menggeser SL/TP.
    hard_lot_cap: float = 0.01
    min_margin_level_pct: float = 300.0
    flat_before_weekend: bool = True
    limits_calibrated: bool = True
    # Solid Order Block SL/TP (candle body, bukan wick, plus buffer front-running)
    use_solid_order_blocks: bool = True
    order_block_buffer_points: float = 50.0  # front-running buffer Delta (point)
    order_block_swing_n: int = 5             # jendela bar konfirmasi swing
    # Safety trailing SL + partial profit (semua mode). ON default (keputusan
    # pemilik 2026-09-11) dengan tahap 20/40/60/80% + partial 10/20/30/40%.
    # Bisa dimatikan lewat override (trailing: null) atau diubah parameternya.
    trailing: TrailingConfig = TrailingConfig()
    # Mode SL/TP: "atr" (default: ATR/Solid OB) | "percent" (opsional, % harga)
    sl_tp_mode: str = "atr"
    sl_pct: float = 0.001  # SL % harga entry (hanya mode "percent")
    tp_pct: float = 0.002  # TP % harga entry (hanya mode "percent")


RISK_OVERRIDES_PATH = LOG_DIR / "risk_overrides.json"


def load_risk_overrides() -> dict[str, Any]:
    """Baca risk overrides dari logs/risk_overrides.json."""
    if not RISK_OVERRIDES_PATH.exists():
        return {}
    try:
        with open(RISK_OVERRIDES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_risk_overrides(overrides: dict[str, Any]) -> tuple[bool, str]:
    """Simpan risk overrides ke logs/risk_overrides.json."""
    try:
        RISK_OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = RISK_OVERRIDES_PATH.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(overrides, f, indent=2)
        tmp.replace(RISK_OVERRIDES_PATH)
        return True, "Override risiko berhasil disimpan."
    except Exception as exc:
        return False, f"Gagal menyimpan override risiko: {exc}"


def get_effective_risk_config(runner_id: str | None = None, base: RiskConfig | None = None) -> RiskConfig:
    """Ambil RiskConfig efektif dengan menerapkan override (jika ada).

    Mendukung penyesuaian multi-setup:
      - risk_per_trade_pct (0.1% - 2.0%)
      - sl_atr_mult (1.0x - 3.5x)
      - tp_r_multiple (1.0R - 4.0R, rasio Risk:Reward 1:1 s.d 1:4, atau preset
        string RR "1:0.5" s.d "1:3")
      - max_open_positions (1 - 5 posisi repetisi)
      - trailing: dict/null (safety trailing; null = matikan)
      - sl_tp_mode: "atr" (default) | "percent" (% harga), + sl_pct/tp_pct
    """
    cfg = base or RiskConfig()
    overrides = load_risk_overrides()
    if not overrides:
        return cfg

    target: dict[str, Any] = {}
    if runner_id and "runners" in overrides and runner_id in overrides["runners"]:
        target = overrides["runners"][runner_id]
    elif "global" in overrides:
        target = overrides["global"]
    elif any(k in overrides for k in (
        "risk_per_trade_pct", "sl_atr_mult", "tp_r_multiple", "max_open_positions",
        "trailing", "sl_tp_mode", "sl_pct", "tp_pct",
    )):
        target = overrides

    if not target:
        return cfg

    new_kwargs: dict[str, Any] = {}
    if "risk_per_trade_pct" in target and target["risk_per_trade_pct"] is not None:
        new_kwargs["risk_per_trade_pct"] = float(target["risk_per_trade_pct"])
    if "sl_atr_mult" in target and target["sl_atr_mult"] is not None:
        new_kwargs["sl_atr_mult"] = float(target["sl_atr_mult"])
    if "tp_r_multiple" in target and target["tp_r_multiple"] is not None:
        new_kwargs["tp_r_multiple"] = _coerce_rr_multiple(target["tp_r_multiple"])
    if "max_open_positions" in target and target["max_open_positions"] is not None:
        new_kwargs["max_open_positions"] = int(target["max_open_positions"])
    if "trailing" in target:
        new_kwargs["trailing"] = _coerce_trailing(target["trailing"], cfg.trailing)
    if "sl_tp_mode" in target and target["sl_tp_mode"] is not None:
        mode = str(target["sl_tp_mode"])
        if mode in ("atr", "percent"):
            new_kwargs["sl_tp_mode"] = mode
    if "sl_pct" in target and target["sl_pct"] is not None:
        new_kwargs["sl_pct"] = float(target["sl_pct"])
    if "tp_pct" in target and target["tp_pct"] is not None:
        new_kwargs["tp_pct"] = float(target["tp_pct"])

    return replace(cfg, **new_kwargs) if new_kwargs else cfg


def _coerce_rr_multiple(value: Any) -> float:
    """Terima `tp_r_multiple` numerik (1.5) ATAU label preset string ("1:1.5").

    Label preset dipakai GUI (pola slider repetisi) dan override json.
    """
    if isinstance(value, str) and value.startswith("1:"):
        try:
            return float(value[2:])
        except ValueError:
            return CONFIG.risk.tp_r_multiple  # fallback default 2.0
    return float(value)


def _coerce_trailing(value: Any, base: TrailingConfig) -> TrailingConfig:
    """Ubah override JSON `trailing` jadi TrailingConfig.

    Menerima: dict parsial (kunci yang absen diisi dari `base`), bool
    (True → ON dengan parameter base, False → OFF), atau None (OFF).
    Return `base` bila tidak ada perubahan yang dapat diwakili.
    """
    kwargs: dict[str, Any] = {
        "stages_pct": base.stages_pct,
        "close_fractions": base.close_fractions,
        "be_start_pct": base.be_start_pct,
        "trail_buffer_units": base.trail_buffer_units,
        "min_trail_distance": base.min_trail_distance,
    }
    if value is None:
        return TrailingConfig(enabled=False, **kwargs)
    if isinstance(value, bool):
        return TrailingConfig(enabled=bool(value), **kwargs)
    if isinstance(value, dict):
        override_kwargs = dict(kwargs)
        if value.get("enabled") is not None:
            override_kwargs["enabled"] = bool(value["enabled"])
        for f in ("stages_pct", "close_fractions"):
            if f in value and value[f] is not None:
                override_kwargs[f] = tuple(float(x) for x in value[f])
        # Bila hanya satu dari keduanya diberikan, isi pasangannya seimbang
        # supaya __post_init__ (panjang sama) lolos.
        if "stages_pct" in value and "close_fractions" not in value:
            n = len(override_kwargs["stages_pct"])
            override_kwargs["close_fractions"] = tuple(1.0 / n for _ in range(n))
        if "close_fractions" in value and "stages_pct" not in value:
            override_kwargs["stages_pct"] = tuple(
                (i + 1) * 100.0 / len(override_kwargs["close_fractions"])
                for i in range(len(override_kwargs["close_fractions"]))
            )
        if value.get("be_start_pct") is not None:
            override_kwargs["be_start_pct"] = float(value["be_start_pct"])
        elif "stages_pct" in value and value["stages_pct"] is not None:
            # "Breakeven dulu" — tahap pertama adalah pemicu breakeven.
            override_kwargs["be_start_pct"] = min(override_kwargs["stages_pct"])
        if value.get("trail_buffer_units") is not None:
            override_kwargs["trail_buffer_units"] = float(value["trail_buffer_units"])
        if "min_trail_distance" in value:
            override_kwargs["min_trail_distance"] = value["min_trail_distance"]
        return TrailingConfig(**override_kwargs)
    return base


@dataclass(frozen=True)
class NewsGateConfig:
    """Filter eksekusi, BUKAN penentu arah.

    Perannya keselamatan: spread melebar, slippage, dan gap saat rilis high-impact.
    Arah ditentukan Jalur A lewat FundamentalView, bukan di sini.
    """

    before_min: int = 30
    after_min: int = 15
    impacts: tuple[str, ...] = ("high",)
    # close | tighten_sl | hold
    on_open_position: str = "tighten_sl"
    tighten_sl_atr_mult: float = 1.0


@dataclass(frozen=True)
class ExecutionConfig:
    # Dikalibrasi dari scripts/verify_fase0.py pada XAUUSDm, Exness-MT5Trial17
    # (2026-09-05): persentil 50-95 spread konstan di 0,26; p100 0,34. Diambil
    # persentil ke-95 apa adanya -- broker/simbol lain WAJIB dikalibrasi ulang.
    max_spread_points: float | None = 0.26
    deviation: int = 20
    magic: int = 20260905
    # Jam perdagangan yang diizinkan (UTC). Hindari rollover dan likuiditas rendah.
    trading_hours_utc: tuple[int, ...] = tuple(range(7, 21))


@dataclass(frozen=True)
class ValidationConfig:
    """Bukti validasi strategi — terpisah dari parameter, dan itu disengaja.

    Kenapa ada. Sebelum ini, satu-satunya penahan live selain kalibrasi spread
    adalah `risk.limits_calibrated`. Begitu limit risiko dikalibrasi (2026-09-06),
    `unverified()` menjadi kosong dan pintu live terbuka — padahal yang selesai
    hanyalah penetapan limit kerugian, BUKAN pembuktian bahwa strateginya punya
    edge. Mengalibrasi sebuah parameter tidak boleh pernah menjadi cara tidak
    sengaja membuka live.

    Karena itu gerbang fase dicatat eksplisit di sini. Masing-masing hanya boleh
    diubah ke True oleh manusia setelah bukti yang dinamai di komentarnya benar-
    benar ada di repo — bukan oleh skrip, dan tidak "sekalian" saat mengubah yang lain.
    """

    # Fase 4: walk-forward resmi (bukan satu split 70/30) pada beberapa jendela.
    walkforward_passed: bool = False
    # Fase 5: Sharpe terdeflasi terhadap jumlah trial di reports/trial_log.csv.
    deflated_sharpe_passed: bool = False
    # Fase 6: hari berjalan di akun demo tanpa intervensi manual.
    forward_test_days: int = 0
    min_forward_test_days: int = 30


@dataclass(frozen=True)
class Config:
    technical: TechnicalConfig = field(default_factory=TechnicalConfig)
    fundamental: FundamentalConfig = field(default_factory=FundamentalConfig)
    structure: StructureConfig = field(default_factory=StructureConfig)
    decision: DecisionConfig = field(default_factory=DecisionConfig)
    hanzo: HanzoConfig = field(default_factory=HanzoConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    news_gate: NewsGateConfig = field(default_factory=NewsGateConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    # Jenis akun MT5: "standard" | "cent". Sumber: env MT5_ACCOUNT_TYPE (di-load
    # mt5_client), nilai FINAL di-resolve ke profil account_profiles.
    account_type: str = ""

    @property
    def active_profile_type(self) -> str:
        """Nama profil yang aktif (env MT5_ACCOUNT_TYPE bila akun belum di-set)."""
        return self.account_type or active_profile_type_name()

    @property
    def is_cent_active(self) -> bool:
        """Akun cent aktif? (cent menyalakan skala sen dolar di backtest/estimator.)"""
        return account_profile_is_cent(self.active_profile_type)

    def unverified(self) -> list[str]:
        """Parameter yang masih BELUM_DIVERIFIKASI. Live dilarang bila daftar ini tidak kosong."""
        pending: list[str] = []
        if self.execution.max_spread_points is BELUM_DIVERIFIKASI:
            pending.append("execution.max_spread_points")
        if not self.risk.limits_calibrated:
            pending.append("risk.daily_loss_limit_pct / max_dd_killswitch_pct (belum dari Monte Carlo)")
        if not self.validation.walkforward_passed:
            pending.append("validation.walkforward_passed (Fase 4 belum dijalankan)")
        if not self.validation.deflated_sharpe_passed:
            pending.append("validation.deflated_sharpe_passed (Fase 5 belum dijalankan)")
        if self.validation.forward_test_days < self.validation.min_forward_test_days:
            pending.append(
                f"validation.forward_test_days ({self.validation.forward_test_days} dari "
                f"{self.validation.min_forward_test_days} hari demo)"
            )
        # Akun cent menyalakan skala sen dolar: price-unit dan swap menentukan
        # ukuran lot/biaya. Sampai dikalibrasi dari akun cent SEBENARNYA
        # (verify_fase0 menulis profile), profil cent adalah tebakan — blok live.
        if self.is_cent_active and not account_profile_calibrated(self.active_profile_type):
            pending.append(
                f"account_profile '{self.active_profile_type}': price_unit_value_per_lot "
                f"/ swap_per_lot_day belum dikalibrasi dari akun cent nyata - "
                f"jalankan scripts/verify_fase0.py di akun cent itu"
            )
        # Bobot dua jalur hanya dipakai di mode "weighted". Selama berasal dari
        # preset gaya trading dan belum lolos walk-forward, ia parameter tebakan
        # yang ikut menentukan arah order -- jadi harus memblokir live.
        if self.decision.mode == "weighted" and not self.decision.weights_calibrated:
            pending.append(
                f"decision.w_tech/w_fund (preset gaya '{self.decision.style}', belum walk-forward)"
            )
        # Mode "hierarchy" (sistem 3-engine) memakai engine Pola/Struktur + urutan
        # prioritas absolut yang belum lolos walk-forward. Selama salah satu belum
        # dikalibrasi, ia parameter tebakan yang ikut menentukan arah order → blok live.
        if self.decision.mode == "hierarchy" and not (
            self.decision.hierarchy_calibrated and self.structure.calibrated
        ):
            pending.append(
                "decision.hierarchy (engine Pola/Struktur + urutan prioritas, belum walk-forward)"
            )
        # Mode "dynamic" (1 mode tunggal rezim-shift + ATR-risk + disiplin COT)
        # memakai bobot rezim & toleransi ATR yang belum lolos walk-forward.
        # Selama belum dikalibrasi, ia parameter tebakan yang ikut menentukan arah
        # order → blok live (prinsip yang sama dengan hierarchy/weighted).
        if self.decision.mode == "dynamic" and not (
            self.decision.dynamic_calibrated and self.structure.calibrated
        ):
            pending.append(
                "decision.dynamic (1 mode dinamis rezim-shift + ATR-risk, belum walk-forward)"
            )
        # Master AI Arbiter (Hanzo) adalah komponen keputusan baru di lapisan LIVE.
        # Selama belum dikalibrasi (calibrated=False), ia parameter yang ikut
        # menentukan arah order → blok live. Prinsip yang sama: mengalibrasi satu
        # parameter tidak pernah membuka live sendirian.
        if self.hanzo.arbiter_active and not self.hanzo.calibrated:
            pending.append("hanzo.calibrated (master AI arbiter, belum walk-forward)")
        return pending


CONFIG = Config()
