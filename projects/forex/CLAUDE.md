# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# BOT_TRADING — Panduan Proyek

Bot trading MetaTrader 5 dengan arsitektur dua jalur analisis independen (fundamental/news dan
kuantitatif/teknikal) yang disintesis menjadi satu keputusan.

Instrumen pertama adalah **XAUUSDm M15** — pertama, bukan satu-satunya. Multi-instrumen adalah
tahap yang direncanakan, jadi jangan menambah asumsi baru yang mengunci kode ke emas: spesifikasi
simbol, biaya, dan ukuran kontrak harus datang dari parameter atau `symbol_info()`, bukan dari
angka yang ditulis langsung di logika. `SYMBOL = "XAUUSDm"` di `bot/config.py` masih konstanta
tingkat modul dan itulah penghalang utama yang harus dibongkar saat perluasan (`RENCANA.md` §1.3).

## Perintah

Tidak ada build step — Python murni. Selalu pakai interpreter venv (jangan `python` global;
paket `MetaTrader5` hanya terpasang di venv):

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q      # seluruh suite
.venv\Scripts\python.exe -m pytest tests/test_synthesis.py -q          # satu file
.venv\Scripts\python.exe -m pytest tests/test_risk.py::test_nama -q    # satu tes
.venv\Scripts\python.exe -m pytest -k "separation" -q                  # per pola nama
```

Tidak ada linter/formatter yang dikonfigurasi, tidak ada `pytest.ini`/`pyproject.toml` —
`tests/` mengimpor `bot.*` lewat rootdir, jadi pytest **harus** dijalankan dari akar repo.

Skrip (semuanya tanpa argumen CLI, dijalankan langsung):

```powershell
.venv\Scripts\python.exe scripts\verify_fase0.py     # checklist Fase 0, hanya baca — butuh MT5
.venv\Scripts\python.exe scripts\check_autotrading.py  # kesiapan kirim order, hanya baca — butuh MT5
.venv\Scripts\python.exe scripts\setup_terminal.py     # nyalakan AutoTrading (--off / --status)
.venv\Scripts\python.exe scripts\fetch_history.py    # unduh bar M15+H4 -> data/
.venv\Scripts\python.exe scripts\fetch_cot.py        # arsip COT cftc.gov -> data/cot.csv
.venv\Scripts\python.exe scripts\fetch_dxy.py        # bar DXYm -> data/bars_dxy_m15.csv — butuh MT5
.venv\Scripts\python.exe scripts\real_backtest.py    # backtest harga nyata, Jalur B saja
.venv\Scripts\python.exe scripts\full_backtest.py    # 4 skenario, Jalur A+B, split latih/uji 70/30
.venv\Scripts\python.exe scripts\diagnose_intermarket.py  # matriks 25 sel DXY, MENCATAT trial
.venv\Scripts\python.exe scripts\calibrate_risk_limits.py # limit risiko dari Monte Carlo, MENCATAT trial
.venv\Scripts\python.exe scripts\h4_regime_test.py   # uji lintas rezim H4 2018-2026, MENCATAT trial
.venv\Scripts\python.exe scripts\fetch_xauusd_external.py  # XAUUSD M1 2009-2026 → data/bars_xauusd_ext_*.csv (HuggingFace)
.venv\Scripts\python.exe scripts\fetch_btcusdt_external.py # BTC/USDT M1 2017-2025 → data/bars_btcusdt_*.csv (HuggingFace)
.venv\Scripts\python.exe scripts\ext_regime_test.py  # uji lintas rezim desain M15 pada data ekst. 2009-2026, MENCATAT trial
.venv\Scripts\python.exe scripts\hedge_sim.py        # simulasi Grid Hedge H4-biased BUY+SELL bersamaan, data ekst. 2009-2026, MENCATAT trial
.venv\Scripts\python.exe scripts\fetch_us10y.py      # US Treasury 10Y yield harian 1962-sekarang → data/us10y_daily.csv (Alpha Vantage gratis)
.venv\Scripts\python.exe scripts\diagnose_us10y.py   # uji korelasi US10Y yield → return emas, data latih saja, MENCATAT trial
.venv\Scripts\python.exe scripts\biased_grid_sim.py  # grid + bias arah tren terliniarisasi, 3 varian, MENCATAT trial
.venv\Scripts\python.exe scripts\vol_target_sim.py   # overlay vol targeting + filter tren D1, emas & BTC, MENCATAT trial
.venv\Scripts\python.exe scripts\calibrate_spread_model.py # model spread empiris dari data broker, TIDAK menambah trial
.venv\Scripts\python.exe scripts\carry_sim.py        # FX carry USD/EUR/JPY/GBP, pra-registrasi H-2, MENCATAT trial
.venv\Scripts\python.exe scripts\swap_sensitivity.py # sensitivitas V3 thd swap, TIDAK menambah trial
.venv\Scripts\python.exe scripts\fetch_yahoo.py      # 8 instrumen harian 2005-2026 -> data/bars_*_d1.csv
.venv\Scripts\python.exe scripts\fetch_fred.py       # 6 deret makro termasuk DFII10 real yield -> data/fred_*.csv
.venv\Scripts\python.exe scripts\fetch_dukascopy.py  # TERBLOKIR Cloudflare bot-protection — lihat catatan v0.19
.venv\Scripts\python.exe scripts\walkforward.py      # walk-forward Fase 4: 3 jendela expanding, veto_only, MENCATAT trial
.venv\Scripts\python.exe scripts\deflated_sharpe.py  # deflated Sharpe Fase 5: PSR vs E[maxSR] dari trial_log, TIDAK menambah trial
.venv\Scripts\python.exe scripts\convert_investing_calendar.py # arsip Investing.com -> data/calendar_investing.csv, TIDAK menambah trial
.venv\Scripts\python.exe scripts\fetch_investing_calendar.py # kalender Investing.com INKREMENTAL -> data/calendar_investing.csv, TIDAK menambah trial
.venv\Scripts\python.exe scripts\fetch_investing_news.py     # artikel analisis XAUUSD INKREMENTAL -> data/news_analysis.csv, TIDAK menambah trial
.venv\Scripts\python.exe scripts\preset_backtest.py  # 3 preset x 4 mode + weekday + conditioning news, MENCATAT trial
.venv\Scripts\python.exe dashboard\status_app.py     # status build, http://127.0.0.1:5057
.venv\Scripts\python.exe bot\live_runner.py          # loop live (butuh MT5, CONFIG.unverified() kosong)
.venv\Scripts\python.exe bot\watchdog.py             # restart otomatis live_runner dengan backoff
```

Tes berjalan penuh **tanpa** terminal MT5 — hanya `verify_fase0.py`, `fetch_history.py`,
`fetch_dxy.py`, dan jalur live yang memerlukannya.

Setiap skrip yang mencoba konfigurasi baru **wajib** menambah baris ke `reports/trial_log.csv`
(dikecualikan dari `.gitignore` supaya ikut ter-commit). Tanpa catatan itu jumlah konfigurasi yang
pernah diuji tidak bisa direkonstruksi, dan angka Sharpe mana pun tidak bisa didiskon jujur.

## Aliran Data

Satu arah, tanpa siklus:

```
data/bars_*.csv ─→ quant/indicators ─→ quant/view.build_technical_view ─→ TechnicalView ┐
data/calendar,cot ─→ news/{calendar,sentiment}_feed + event_study ─→ FundamentalView ────┤
                                                                                          ↓
                                                              synthesis.synthesize → Decision
                                                                                          ↓
                                                              risk.py (sizing + semua limit)
                                                                            ↓                ↓
                                                        backtest/engine.py       order_manager.py
                                                                                  (satu-satunya
                                                                                   order_send)
```

`bot/core/contracts.py` mendefinisikan ketiga dataclass beku (`TechnicalView`, `FundamentalView`,
`Decision`) dan konstanta arah `LONG/FLAT/SHORT` (1/0/-1) — jangan pernah pakai string
`"buy"`/`"sell"` di logika. Modul ini sengaja tidak mengimpor `news/` maupun `quant/` supaya tidak
jadi pintu belakang yang menyatukan keduanya.

`backtest/runner.py` adalah satu-satunya modul selain `synthesis.py` yang boleh mengimpor kedua
jalur — tugasnya merangkai keduanya jadi `decision_fn` untuk `backtest/engine.py`, lalu menjalankan
keempat mode pada data yang sama (`comparison_table`). Selisih antar-mode inilah jawaban kuantitatif
"seberapa besar peran news", bukan bobot yang ditetapkan di muka.

`bot/config.py` adalah satu sumber kebenaran seluruh parameter. `CONFIG.unverified()` mengembalikan
daftar parameter yang belum dikalibrasi dari data nyata — **live dilarang bila daftar itu tidak
kosong**. Nilai `BELUM_DIVERIFIKASI` adalah `None`, jadi cek dengan `is`, bukan truthiness.
`unverified()` juga memeriksa `ValidationConfig` (walk-forward Fase 4, deflated Sharpe Fase 5,
lama forward test Fase 6), sehingga **mengalibrasi satu parameter tidak pernah bisa membuka live
sendirian** — pelajaran dari v0.9, ketika menyetel `limits_calibrated = True` sempat mengosongkan
daftarnya padahal Fase 4–6 belum dikerjakan.

`STYLE_PRESETS` di modul yang sama memetakan gaya trading → (mode sintesis, `w_tech`/`w_fund`,
`gate_theta`): `scalping` M1–M15 80/20 mode `gate`, `day_trading` M15–H4 70/30 mode `weighted`
(default proyek), `swing` H4–D1 60/40 mode `weighted`. Presetnya membawa **mode**, bukan sekadar
angka bobot — "sentimen hanya jadi filter" pada horizon pendek adalah definisi mode `gate`, bukan
`weighted` dengan `w_fund` kecil. Semua preset `calibrated=False`, sehingga mode `weighted`
otomatis masuk `unverified()` dan mengunci live sampai ada walk-forward. Dua dashboard membaca
preset ini langsung dari config — jangan menyalin angkanya ke HTML.

## Baca Ini Dulu

Sebelum merancang atau menulis kode apa pun di proyek ini, baca tiga dokumen berikut:

1. **`BUKU_PUTIH.md`** — kontrak metodologi. Ini **sumber keputusan** proyek. Bila ada
   pertentangan antara buku putih dan referensi PDF, buku putih yang menang, karena ia sudah
   mencatat di mana kita sengaja menyimpang dan mengapa.
2. **`RENCANA.md`** — PRD, tech stack, status tujuh gerbang fase, dan **backlog berurutan**.
   Ini yang menjawab "apa yang dikerjakan berikutnya dan apa yang menahannya". Tunduk pada
   buku putih bila bertentangan.
3. **`knowledge/INDEX.md`** — matriks penelusuran 47 bab dari tiga PDF referensi, lengkap dengan
   status penerapan tiap bab. **Cek dokumen ini sebelum mengusulkan teknik baru** — kemungkinan
   besar teknik itu sudah punya disposisi (dipakai, terjadwal, sengaja disimpang, atau di luar
   lingkup).

`ANALISIS_DASAR.md` berisi analisis awal proyek dan kondisi lingkungan.

## Basis Pengetahuan

Tiga PDF referensi sudah diekstrak ke `knowledge/raw/*.txt` dengan penanda halaman
`===== [HAL n] =====` yang sesuai nomor halaman PDF asli.

**Jangan membaca file mentah secara utuh** — totalnya 649 halaman / ±137.000 kata. Gunakan `grep`
bertarget, lalu baca dengan `offset`/`limit` di sekitar hasilnya. Resep pencarian ada di
`knowledge/INDEX.md`.

## Aturan Arsitektur yang Tidak Bisa Ditawar

1. **`bot/news/` dan `bot/quant/` tidak boleh saling impor.** Ditegakkan lewat unit test. Satu-satunya
   titik temu kedua jalur adalah `bot/synthesis.py`.
2. **`news/`, `quant/`, dan `synthesis.py` adalah fungsi murni** — tidak menyentuh API MT5. Inilah
   yang membuat kode identik berjalan di backtest, demo, dan live.
3. **Semua order lewat `bot/risk.py`.** Tidak ada jalur pintas ke `order_send()`.
4. **Sinyal selalu dari bar tertutup** (`.shift(1)`).
5. **Data fundamental dipakai dengan timestamp rilis**, bukan timestamp periode datanya. Ini sumber
   look-ahead bias paling halus di desain ini.
6. **Biaya transaksi selalu dimodelkan** — spread, komisi, swap, slippage — sejak backtest pertama.
   PDF #2 mengabaikannya di semua contoh; kita tidak mengikutinya.
7. **SL selalu dikirim ke server broker**, tidak pernah hanya hidup di logika Python.
8. **Kredensial tidak pernah masuk kode atau git** — gunakan `.env` yang di-gitignore. Ini berlaku
   untuk akun MT5 maupun akses VPS.

## Konvensi

- Bahasa dokumen dan komentar: **Indonesia**. Nama variabel, fungsi, dan modul: **Inggris**.
- Angka yang belum diverifikasi dari data nyata ditandai `[BELUM DIVERIFIKASI]` — jangan menuliskan
  angka tebakan tanpa penanda ini.
- Setiap parameter baru yang bisa dioptimasi menambah risiko overfitting. Catat jumlah konfigurasi
  yang diuji untuk perhitungan deflated Sharpe.

## Status Saat Ini

**609/609 tes lolos** (`.venv\Scripts\python.exe -m pytest tests/ -q`). Seluruh kode fungsi murni
berjalan tanpa terminal MT5 sama sekali:

- `bot/core/contracts.py` — `TechnicalView`, `FundamentalView`, `Decision`
- `bot/quant/investing_tech_summary.py` — **Panel Analisis Teknikal XAU/USD Komprehensif (v0.27)**.
  12 indikator teknikal (RSI/STOCH/STOCHRSI/MACD/ADX/Williams%R/CCI/ATR/Highs-Lows/UltOsc/ROC/
  Bull-Bear), 12 MA (SMA+EMA 5/10/20/50/100/200), 5 metode pivot (Klasik/Fibonacci/Camarilla/
  Woodie/DeMark), sudut gauge 3 speedometer (−72° s.d. +72°), matriks 9 timeframe. Murni
  NumPy/Pandas tanpa TA-Lib. Kausal ketat — `.shift(1)`. Cache memori 15 detik di status_app.py.
  **Visualisasi saja — BUKAN jalur keputusan live.**
- `bot/ai/warren_advisor.py` — **AI Warren Advisor (v0.27)**. `generate_warren_analysis()` mendeteksi
  divergensi struktural multi-timeframe (1H+1D Sangat Jual vs 1W Sangat Beli → "Pullback dalam
  Uptrend"), mengevaluasi RSI/MACD/ADX, menyorot level S1/S2/Pivot/R1/R2, menghasilkan laporan
  Markdown naratif. Endpoint: `/api/warren-advisor?tf=<tf>`.
- `bot/quant/` — indikator (EMA/ATR/ADX Wilder) + `build_technical_view`
- `bot/quant/confluence.py` — **MTF Confluence Heatmap** (M5/M15/H1/H4 × tren/momentum/
  volume-flow/CVD/breakout). Context-only: TIDAK dipanggil sintesis/engine → tidak menambah
  trial. Sel di-shift(1) (bar tertutup). Volume = `tick_volume` agregat tanpa arah, jadi VOLU
  FLOW/NET CVD adalah **proxy delta** (vol candle naik vs turun, 20 bar) + CVD terakumulasi —
  berlabel jujur 'proxy/terakumulasi'. Sumber: M5/H1 dari `data/m1_live_cache.csv` (di-resample,
  ditulis per iterasi oleh `live_runner.py` lewat `data_feed.save_m1_cache` — hanya bar tertutup,
  menulis atomic), M15/H4 dari file deposit. Panel `view-heatmap` di dashboard. Menulis cache
  TIDAK menambah trial.
- `bot/quant/structure.py` (`n=2`) + `_compute_structure_context()` di `bot/quant/view.py`
  + panel "Struktur SMC — Nilai yang Dipakai Sistem" (`dashboard/status_app.py`,
  `/api/structure-context`) — **konsistensi display–analisis (v0.31, keputusan pemilik
  "Satu definisi + konteks aktif").** Definisi struktur sama di Python (`structure.py:144`),
  MQL5 (`AlgoDashboard.mq5: InpSwingSMC=2`, formula premium/discount identik) dan dashboard
  (sumber `build_technical_view` — bukan panel visual Investing.com). Live-sync lewat
  `m1_live_cache.csv` di-resample (as_of 2026-09-11 02:00). **Konteks pasif dari bar
  tertutup — konsekuensi H-9 GAGAL (trial 83).** Ia TIDAK pernah jadi pemicu order/SL/TP
  dan TIDAK menambah trial (preseden `confluence.py`); trial kumulatif tetap 83. Dikunci
  `tests/test_structure_context.py` (5 tes; kunci yang terbaca sinyal membuat tes gagal).

**SISTEM HANZO AI — 1 RUNNER, MASTER AI PENGAMBIL KEPUTUSAN (2026-09-17, keputusan pemilik).**

Arsitektur eksekusi direvisi: **bukan grid multi-runner**, melainkan **SATU runner
(`runner_id="hanzo"`)** dengan seluruh keputusan entry diambil master AI.

```
2 mesin deterministik (Teknikal + Pola/Struktur)  ─┐
AI Wartawan (berita, skor LLM pra-hitung)          ─┤→ synthesize(mode="hierarchy")
                                                    │    → Decision + core_status + cores_absen
                                                    │    (deterministik, murni — laporan 3 core)
                                                    ↓
                                             HANZO AI (LLM, LIVE bot/ai/hanzo.py)
                                              ├─ semua 3 core TERLAPOR & AI hidup → ENTRY
                                              │    (verdict arah + SL/TP) → MARKET order
                                              └─ 1 core absen / AI mati → TOLAK (tidak entry)
```

- **Aturan bahan masakan (keras, SEBELUM LLM):** `cores_absen` tak kosong → verdict
  `TOLAK` (`diputuskan_oleh="tolak(bahan_tidak_lengkap)"`). LLM **tidak dipanggil**.
- **AI mati → TIDAK ada entry baru:** LLM gagal / URL mati → `TOLAK` (`tolak(ai_mati)`);
  jawaban rusak → `TOLAK (tolak(parse_gagal))`; arah dibantah → `TOLAK
  (tolak(arah_dibantah))`. Tidak ada fallback deterministik untuk membuka posisi.
  Posisi terbuka tetap dijaga exit-management server-side.
- **Eksekusi:** MARKET order + **SL/TP absolut dari Hanzo** (`structural_sl`/`structural_tp`
  → `plan_order` → `send_market_order`).
- **Lapisan murni terjaga:** Hanzo (LLM) HANYA di `bot/ai/hanzo.py` + `live_runner.py`;
  `synthesis.py`/`view.py`/`news/`/`quant/` tidak menyentuh LLM. Backtest tetap deterministik
  3-core; live bisa menyimpang karena Hanzo — dinyatakan jujur (see BUKU_PUTIH.md v0.34).
- **`HanzoConfig` di `bot/config.py`** (`arbiter_active=True`, `news_fresh_hours=6.0`,
  `timeout_sec=20`, `sl_min_atr_mult=2.0`, `calibrated=False`). `calibrated=False` →
  `CONFIG.unverified()` mengunci live REAL; demo boleh. Dikunci
  `tests/test_hanzo.py` (10 tes) + `tests/test_config_gates.py`.
- **Runner aktif = persis 1:** `get_active_runner_configs()` → `[hanzo]`. `get_all_runner_configs()`
  → 10 (5 gold + 5 BTC cermin) agar grid lama & registry tidak rusak. Magic: **20260504**
  (gold) / **20270504** (BTC).
- **Saat setup** (`_ensure_hanzo_readiness`): pastikan `data/news_sentiment.csv` ada &
  segar (fetch+score bila basi) dan **ping AI** (`_call_ai_api_for_commentary("ping")`) —
  bila AI mati, tidak entry baru.

**GRID LIVE LEGACY — 4 RUNNER (untuk kompatibilitas registry, BUKAN "MULAI SEMUA").**
Grid lama (3 gaya dagang + 1 pola struktur SMC) masih ada di `get_all_runner_configs()`
tetapi `get_active_runner_configs()` menolaknya: hanya `hanzo` yang aktif.
`scalping_gate` (gate, M1-M15, magic 20260102) · `day_trading_weighted` (weighted, M15-H4,
magic 20260203) · `swing_weighted` (weighted, H4-D1, magic 20260303) · `scalping_pola`
(gate, M1-M15, magic 20260402). Runner keempat ditambahkan 2026-09-12 (task H-11) dengan
pemicu pola struktur dari `bot/quant/structure.py` — konteks pasif bar tertutup, BUKAN
sumber order langsung.

⚠️ **Mode diambil dari `preset.mode`, BUKAN dari hasil backtest.** `bot/config.py` sudah
mendeklarasikan scalping→`gate`, day_trading→`weighted`, swing→`weighted` **sebelum** backtest
per-preset dijalankan. Memilih mode dengan return tertinggi setelah melihat tabel di bawah =
seleksi pasca-fakta, dan angkanya berhenti out-of-sample terhadap pilihan itu. Alasan ini
ditulis di docstring fungsinya supaya tidak diam-diam "diperbaiki" jadi pilihan berbasis hasil.

Magic number tetap dihitung untuk **seluruh 12 kombinasi** dan ke-12 entri `RUNNER_GUIDE`
dipertahankan: posisi lama dari sesi 12-runner masih memakai magic itu, dan
`logs/live_grid_pids.json` masih bisa berisi runner_id lama.

**BACKTEST PRESET — 8 dari 12 sel selesai (2026-09-10).** `reports/cells/*.json`, dirangkai
`scripts/preset_backtest_chunked.py --by-year --finalize` dari 150 chunk per-tahun di
`reports/chunks/`. Data XAUUSD eksternal, $10.000, biaya penuh. **Scalping 0/4 — belum jalan.**

| Preset | Mode | Tahun | Return rata²/th | Sharpe | PF | DD rata² | DD terburuk | Tahun + |
|---|---|---|---|---|---|---|---|---|
| day_trading | veto_only | 2009–2025 (17) | −4,95% | −0,296 | 0,966 | 19,73% | 30,94% | 5/17 |
| day_trading | gate | 2009–2025 (17) | −4,51% | −0,270 | 0,968 | 19,59% | 29,71% | 4/17 |
| **day_trading** | **weighted** ← live | 2009–2025 (17) | **+1,69%** | +0,173 | 1,022 | 11,77% | 18,72% | 8/17 |
| day_trading | fundamental_only | 2009–2025 (17) | −0,18% | +0,019 | 1,051 | 6,22% | 15,32% | 8/17 |
| swing | veto_only | 2010–2025 (16) | +0,92% | +0,106 | 1,070 | 6,28% | 11,97% | 10/16 |
| swing | gate | 2010–2025 (16) | +0,92% | +0,106 | 1,070 | 6,28% | 11,97% | 10/16 |
| **swing** | **weighted** ← live | 2010–2025 (16) | **+1,65%** | **+0,290** | **1,183** | **3,93%** | **7,65%** | 8/16 |
| swing | fundamental_only | 2010–2025 (16) | 0,00% | — | — | — | — | **0 trade** |

⚠️ **BUG DIPERBAIKI SEBELUM TABEL INI DITULIS — setiap sel melaporkan max DD 0,00%.**
`backtest/engine.py` memancarkan kunci `max_drawdown_pct`; `preset_backtest_chunked.py` membaca
`max_dd_pct` — kunci yang **tidak pernah ada** — sehingga `dd_vals` selalu `[]` dan `_mean([])`
mengembalikan `0.0`. Nol itu bukan hasil pengukuran melainkan **ketiadaan data yang menyamar
jadi nilai sah**, pola yang sama dengan galat-dipetakan-ke-kosong di v0.19. Diperbaiki lewat
`_dd_of()` yang membaca kedua nama dan mengembalikan `None` bila keduanya absen — sengaja
**tanpa** `or`/`get(..., 0.0)`, supaya DD nol yang benar tetap bisa dibedakan dari DD yang tidak
tercatat. Chunk per-tahun menyimpan nilai aslinya, jadi perbaikannya cukup finalisasi ulang —
tidak ada backtest yang perlu diulang. Tabel di atas adalah hasil setelah perbaikan.

Dua hal yang tabel ini ungkap dan **tidak boleh dibaca sebagai hasil**:
- **swing `gate` identik dengan `veto_only`** — jumlah trade dan P&L sama persis di ke-16 tahun.
  Pada `gate_theta=0,20` gerbang fundamental tidak pernah menolak satu sinyal pun, jadi mode
  `gate` di preset swing **tidak sedang diuji**; ia menjalankan `veto_only` dengan nama lain.
- **swing `fundamental_only` menghasilkan 0 trade** di seluruh 16 tahun. Angka +0,00%/1,183/0,00%
  yang muncul di sel itu adalah `_mean([])`, bukan hasil — sel itu kosong, bukan netral.

Semua angka ini **bukan bukti edge**: `walkforward_passed` dan `deflated_sharpe_passed` masih
False, dan Sharpe tertinggi di tabel (0,290) jauh di bawah E[maxSR] ≈ **2,46** pada hitungan
trial sekarang (**83**, direkonsiliasi 2026-09-10 + amandemen H-9 2026-09-13). Baris ber-Sharpe tertinggi disorot hanya
sebagai penanda visual.

**KALENDER INVESTING.COM menggantikan Forex Factory (v0.26) — TIDAK menambah trial.**
`scripts/convert_investing_calendar.py` mengubah arsip lokal
`economic calender/investing_economic_calendar_{1970_1989,1990_2026}.csv` →
`data/calendar_investing.csv` (350.636 baris, 1970–2026, 23,2 MB, 1.423 event unik).

Alasannya **diukur, bukan preferensi** (`reports/` scratch, sudah dihapus setelah dicatat):

| | Forex Factory | Investing.com |
|---|---|---|
| `event_id` | MD5 hash dari nama (kami karang) | **kolom asli sumber** |
| Waktu | +03:30 Tehran, dikonversi | **sudah UTC** |
| Nilai | string "167K"/"0.5%", diurai | **sudah float + kolom `unit`** |
| Rentang | 2007-01-03 s.d. **2025-04-03** | 2008-02-13 s.d. **2026-09-04** |
| USD high 2009–2026 dgn z valid | 4.117 | **6.343 (+54%)** |

⚠️ **Penemuan yang menentukan: FF berhenti 2025-04-03 sedangkan data harga eksternal
sampai 2025-12-31.** Delapan bulan terakhir jendela uji akan berjalan dengan **nol event** —
Jalur A mati diam-diam di ujung sampel, tanpa satu pun pesan. Ini pola yang sama dengan
"galat dipetakan ke nilai kosong yang juga punya arti sah" (v0.19).

`event_id` asli itu yang paling penting: `add_surprise_z()` mengelompokkan per event_id untuk
simpangan baku rolling. Hash dari nama pecah begitu sumber mengubah ejaan
("Non-Farm Payrolls" vs "Nonfarm Payrolls") — deret terpotong dua, riwayat hilang, z jadi NaN
tanpa galat. Efeknya sudah terlihat: **3 beta signifikan** (vs 2 dengan FF).

Dua batasan yang **tidak bisa dihilangkan** dan wajib disebut tiap dipakai: (1) `occurrence_time`
adalah waktu rilis **terjadwal**, bukan aktual — rilis tertunda tidak terwakili; (2) `actual`/
`forecast` adalah nilai **final sebagaimana tercatat hari ini**, bukan cetakan pertama. Kolom
`revised` terpisah adalah indikasi kuat sumber membedakan keduanya, tapi **tidak dibuktikan**.
263.557 baris (75%) tanpa `forecast` — disaring `load_calendar()`, bukan di konverter, supaya
penyaringan terjadi sekali di satu tempat dan file konversi tetap superset.

**DASHBOARD diperbarui (v0.27)** — `dashboard/status_app.py`, panel baru v0.27:
- **Analisis Teknikal XAU/USD Komprehensif** (`#view-technical`) — tiga speedometer gauge SVG
  (Indikator Teknikal / Rangkuman / Moving Average), tombol 9 timeframe (1m/5m/15m/30m/1h/5h/1D/1W/1M),
  matriks multi-timeframe berwarna, tabel 12 indikator teknikal, tabel 12 MA (SMA+EMA), tabel
  pivot 5 metode. Endpoint: `/api/technical-summary?tf=<tf>`. Cache memori 15 detik di backend.
- **AI Warren Advisor** — kartu narasi divergensi multi-timeframe, rezim pasar, level kritis S1/S2/Pivot/R1/R2,
  bias tindakan, laporan Markdown penuh. Endpoint: `/api/warren-advisor?tf=<tf>`. Sumber: `bot/ai/warren_advisor.py`.
  **Konteks analisis saja — bukan sumber sinyal live.**
- **Mekanisme Bot — Cara Kerja Tiap Mode** (`view-styles`) — tabel READ-ONLY per 4 mode decision
  (veto_only / gate / weighted / fundamental_only): peran Jalur A, kapan LONG/SHORT, kapan FLAT,
  formula sintesis, parameter aktif (θ, w_tech/w_fund, entry_threshold, min_fund_confidence),
  trailing SL + partial profit (stage 20/40/60/80% · close 10/20/30/40% · ON), dan preset RR
  dari `risk_overrides.json`. **Sumber Tunggal: `bot/mechanics.py`** (`MODE_MECHANICS` +
  `RR_PRESETS` + `read_mode_mechanics()`), murni tanpa Flask — dipakai BERSAMA oleh web
  dashboard (`status_app.py` re-export) DAN tombol "📖 MEKANISME BOT" di Control Center GUI
  (`launcher_gui.py::_action_open_mechanics`). Membaca langsung dari `bot/config.py` +
  `bot/synthesis.py` + `bot/trailing.py` — bukan angka yang disalin ke HTML/GUI. Dikunci
  `tests/test_dashboard_mode_mechanics.py` (5 tes).

**Ceklist status ALGO (v0.32, 2026-09-12) — dibereskan lewat 3 elemen, bukan 1 saklar.**
Laporan "status algo terbalik" lahir karena badge GUI/dashboard hanya membaca satu
saklar `terminal_info().trade_allowed` — ternyata **tidak** mewakili "bisa kirim
order": toolbar ON + ekuitas nol tetap tampil ON padahal order ditolak
`10019 NO_MONEY`. Sumber tunggal baru `bot/algo_status.py` (MURNI, tidak mengirim
order, dipakai BERSAMA GUI `_action_open_algo_checklist` dan badge dashboard)
mengevaluasi 3 elemen yang bisa diverifikasi tanpa kirim order:
1. **Saklar AutoTrading** — `terminal_info().trade_allowed` (toolbar hijau).
2. **Izin Trade API** — `terminal_info().tradeapi_disabled` (satu kata, persis MT5;
   celah nama `trade_api_disabled` membuat tes ikut salah dan laporan terbalik).
3. **Ekuitas minimal lot 0.01** — `account_info().equity` ≥ ambang sizing
   formula `risk.py` (2000–4800 USD utk ATR 5–12; `equity_ok` = ≥ floor TINGGI).
`AlgoStatus.ok` = **KETIGA** hijau; tanpa koneksi semua merah (tak menipu ON).
Badge GUI: ON(SIAP) hijau / sebagian jingga / OFF merah. Dialog ⚡ = ceklist
+rinci panduan per elemen + tombol nyalakan AutoTrading. Dikunci
`tests/test_algo_status.py` (7 tes), termasuk kasus "toolbar ON + ekuitas nol
wajib NON-SIAP". Ini lapisan kesehatan, BUKAN pencarian strategi — tidak menambah
trial. Status live saat v0.32: saklar & API hijau, **ekuitas GAGAL** (balance 0)
→ verdict `SIAP SEBAGIAN` (bukan ON menipu).

**EXIT MANAGEMENT v2 DIKUNCI (2026-09-13, keputusan pemilik) — trailing SL + partial
close + % SL/TP + preset RR, aktif di keempat runner.** `bot/trailing.py` +
`bot/quant/trail_logic.py` + `bot/order_manager.py` diuji akhir end-to-end di MT5
demo. Parameter default yang dikunci:
- **SL selalu ke server broker** (aturan #7) — `modify_position_sltp` retry untuk
  retcode transien (termasuk **FROZEN 10029**, ditemukan nyata 2026-09-13: partial
  close 0.02→0.01 tepat 2 detik setelah BUY ditolak FROZEN).
- **TP default = preset RR** (`1:0.5 / 1:1.5 / 1:2.0 / 1:3.0`) dari Control Center /
  `logs/risk_overrides.json`; dukungan `sl_tp_mode=percent` (jarak % harga).
- **Trailing bertingkat**: pada 20/40/60/80% jarak ke TP, SL ditarik bertahap +
  partial close 10/20/30/40%, breakeven di tahap pertama. (Pemilik 2026-09-13
  mempertahankan 20/40/60/80 — bukan 25/50/70/90.)
- **Dua-fase kuat** — `plan_trailing_state()` menulis "best" tanpa pernah commit;
  `commit_trailing_state()` mencatat stage/hasil partial HANYA setelah broker OK.
- **State per runner** di `data/trailing_<runner_id>.json` (bukan file shared) —
  restart runner tidak memicu ulang stage yang sudah berjalan (P0 fix A1).
- **No-TP guard + `min_trail_distance`**: tanpa TP trailing nonaktif; SL tidak
  ditarik terlalu dekat ke harga.
Dikunci `tests/test_trailing_logic.py`, `tests/test_order_manager.py` (FROZEN
retryable, `close_position` menerima `max_retries`, `positions_get=None` → raise,
bukan "posisi kosong"). Detail: memory `[[exit-management-v2]]`, `bot/mechanics.py`.

**SINTESIS 3-CORE TIDAK BOLEH ABSTAIN + KOMPONEN D SENTIMEN BERITA
(2026-09-17, keputusan pemilik).** Dua perubahan terkait pada jalur keputusan
`hierarchy`:
- **Larang abstain + laporkan status ketiga core.** `bot/synthesis.py` kini
  menambahkan `core_status` (AKTIF/LEMAH/ABSEN + detail) dan `cores_absen` ke
  `rationale` mode hierarchy. Core yang tidak punya data (mis. Fundamental tanpa
  kalender/COT/DXY/berita) **WAJIB dilaporkan** — bukan hilang diam-diam jadi
  nol. `terwakili=False` membedakan "tak ada data" dari "netral yang sah"
  (perluasan aturan "jangan memetakan galat ke nilai kosong yang juga sah").
  Dikunci `tests/test_synthesis.py`.
- **Komponen D — sentimen berita (Jalur A).** `bot/news/news_sentiment.py`
  (`load_news_sentiment` + `resolve_news_sentiment`, murni pandas, kausal
  `published_at <= as_of`, peluruhan eksponensial) → `build_fundamental_view`
  memakainya sebagai komponen keempat (`w_news`/`conf_w_news`). Saat
  kalender/COT/DXY kosong, **berita sendirian membuat Fundamental tetap
  terwakili** (confidence ≥ min_fund_confidence) — tidak abstain. Skor
  dibuat **DI LUAR** jalur keputusan oleh `scripts/score_news_sentiment.py`
  (LLM → `data/news_sentiment.csv`, inkremental); `view.py` HANYA membaca skor
  jadi → tetap fungsi murni (aturan #2), backtest reproducible, dan **AI/URL
  mati ≠ Fundamental mati** (pakai skor terakhir, ditandai STALE lewat umur).
  Dikunci `tests/test_news_sentiment.py`.
  ⚠️ **Biaya metodologi (jujur):** ini KOMPONEN KEPUTUSAN BARU — wajib
  pra-registrasi + menambah hitungan trial (menaikkan E[maxSR]) saat di-backtest;
  parameternya `calibrated=False` → live REAL tetap terkunci. Demo boleh jalan.
  Skor historis untuk backtest belum di-generate (butuh scoring massal LLM).

**AI REPAIRMAN / BOT REPAIR DIHAPUS (2026-09-17, keputusan pemilik) — dan
GUI "buka = bersih".** Pemilik menolak komponen apa pun yang menyalakan/
merestart runner **otomatis**: "USER yang memilih". Dua perubahan terkait:
- **`bot/repairman.py` dihapus** beserta seluruh UI-nya: tab "🩹 Bot Repair"
  di Control Center (`launcher_gui.py`) dan pane "AI Repairman"/`view-repair`
  di dashboard (`dashboard/status_app.py`, termasuk `/api/repair-report`,
  `read_repairman_report`, dan hidden-import `bot.repairman` di kedua `.spec`).
  `tests/test_repairman.py` ikut dihapus (599→589 tes). Alasannya bukan
  sekadar UI: repairman auto-`restart_watchdog` akan **membangkitkan ulang**
  runner tepat setelah clean-slate di bawah — bertentangan dengan kendali user.
- **`launcher_gui.py` boot = BERSIH:** saat `HANZTRADE_Control.exe` dibuka,
  runner/watchdog **sisa sesi sebelumnya dihentikan otomatis** (`_boot_clean_slate`
  → `stop_all_runners()` watchdog-dulu + taskkill orphan), bukan lagi dialog
  yang default "biarkan berjalan". Sebabnya: runner dispawn **detached** dengan
  watchdog auto-restart yang **survive** shutdown GUI, sehingga membuka exe
  memperlihatkan "semua mode langsung running" (proses lama tak pernah mati).
  Kini app selalu mulai STOP; user memilih & START runner sendiri (per-runner
  "MULAI RUNNER INI", atau "MULAI SEMUA" yang tetap ada dengan peringatan
  double-exposure). Dikunci `_gui_finalize_test.py` (t09 no-op saat tak ada
  sisa, t10 sisa → auto-stop).

**STATUS TASK + RENCANA BERITA AI (2026-09-13, keputusan pemilik).**
`bot/task_status.py` (MURNI, OS+log, tanpa Flask/MT5 API) mengagregasi status
per-task: 4× runner, 4× watchdog, health-monitor, AutoNewsUpdater, AI advisor,
dashboard — hidup/beku/basi/mati/belum. Panel dashboard "Status Task"
(`/api/task-status` + auto-refresh 10 dtk) + baris status di GUI Control Center.
`bot/health_monitor.py` ditambah `generate_news_plan()` → jawaban
"Rencana Berita AI" (3–5 baris, Indonesia) ditulis ke
`reports/ai_news_plan.{json,md}` + field `ai_plan` di `logs/news_sync_status.json`;
sumber jujur `benar = ai | deterministik (AI offline)`. Panel dashboard
"Rencana Berita AI" (`/api/news-plan`) + baris di GUI Control Center. Also
(`ai_advisor.py`) **fix AI_MODEL dibaca dari `.env`** — sebelum ini `.env` berisi
`AI_MODEL='claude9-opus-5'` tapi semua AI memakai default `claude-opus-5`.
Dikunci `tests/test_task_status.py`, `tests/test_ai_news_plan.py`
(+ update `tests/test_health_monitor.py`).

**Silent test koneksi 3 komponen (2026-09-10, workflow `wf_a50cbf88-b23`):**
- MT5: ✅ Akun 463922932 @ Exness-MT5Trial17, DEMO, $101.503,76, `trade_allowed=True`.
- Dashboard: ✅ 28/28 tes lulus, semua endpoint 200 OK.
- Python CC runner: ⚠️ Agen workflow error (`effort='xhigh'` ditolak sonnet-4-6) — bukan kegagalan koneksi runner grid aktual.

**DASHBOARD diperbarui (v0.26)** — `dashboard/status_app.py`, empat panel baru:
- **Backtest Seluruh Style Preset** — tab per preset, bar return berskala **tunggal lintas
  preset** (skala per preset akan membuat −3% terlihat sepanjang −40%), heatmap hari minggu,
  dan tabel conditioning news. Baris ber-Sharpe tertinggi disorot **hanya sebagai penanda
  visual**; promosi ke default tetap menuntut walk-forward.
- **Monitor Proses & Agent** — status hidup dibaca dari daftar proses OS (`Win32_Process`),
  **bukan** dari umur file log; log macet dan proses mati menghasilkan mtime yang sama.
  Auto-refresh 10 detik lewat `/api/run-log`.
- **Model & Agent LLM** — pemilih base URL + model (`claude-opus-5` bawaan) + `output_config.effort`,
  disimpan di `localStorage` browser saja. Cuplikan kode menyesuaikan bentuk `thinking` per
  keluarga model (`adaptive` vs `budget_tokens`) karena bentuk yang salah ditolak 400.
  **Panel konfigurasi, bukan jalur eksekusi** — tidak ada panggilan API dari halaman ini.
- **Pasar Langsung (Investing.com)** — tiga widget iframe. Diberi catatan eksplisit bahwa
  widget **tidak pernah** jadi sumber keputusan: ia menampilkan nilai final hari ini, memakainya
  sebagai sinyal = look-ahead yang dilarang aturan #5.

`read_agent_config()` tunduk aturan yang sama dengan `read_env_public()`: kunci API dilaporkan
**boolean saja**, nilainya tidak pernah dibaca atau ditampilkan. Dikunci
`tests/test_dashboard_preset_panel.py` (13 tes) bersama invarian "file belum ada ≠ nol baris".

**H-6 LULUS & H-8 GAGAL (v0.25, trial 67–68) — filter kekuatan sinyal.**

**H-6 (trial 67) — uji OOS pada data broker, LULUS ketiganya.** `scripts/strength_filter_oos.py`.
Ambang 0,713 dari H-5 (data XAUUSD *eksternal*) diuji pada broker XAUUSDm 2024–2026 —
instrumen & periode berbeda, tidak pernah menyentuh penemuan ambang.

| | tanpa filter | terfilter | |
|---|---|---|---|
| Trade | 1.498 | 887 | |
| Total P&L | +$2.435 | **+$7.592** | |
| Profit factor | 1,057 | **1,238** | LULUS >1,0 |
| Max DD | 27,44% | **18,69%** | |
| Sharpe | 0,557 | **1,552** | |
| permutation p | 0,1575 | **0,0012** | LULUS <0,05 |

Kurva sensitivitas **kokoh**: 5/5 ambang di 0,5–0,9 menghasilkan PF > 1,0 (1,132 · 1,177 ·
1,238 · 1,240 · 1,215), dan max DD turun monoton 27%→11% seiring ambang naik. Bukan artefak
satu titik.

**H-8 (trial 68) — walk-forward Fase 4 atas strategi terfilter, GAGAL.**
`scripts/walkforward.py --filter-strength 0.713`. Jendela, mode, warmup, dan **kriteria
disalin persis** dari walk-forward v0.15 yang gagal — hanya filter yang berbeda.

| Jendela | Sharpe terfilter | Sharpe v0.15 | PF | Max DD | p | p v0.15 |
|---|---|---|---|---|---|---|
| W1 | **+1,856** | −0,410 | 1,240 | 5,5% | 0,1048 | 0,6536 |
| W2 | **+1,888** | +1,110 | 1,338 | 6,0% | **0,0537** | 0,2162 |
| W3 | +2,053 | +2,910 | 1,328 | 4,6% | 0,0472 | 0,0098 |
| Gabungan | **1,954** | 1,026 *(cacat)* | — | — | **0,0047** | 0,0447 |

**GAGAL pada kriteria mayoritas: 1/3 jendela signifikan** (butuh ≥2/3). Ambang tidak digeser.
**W2 meleset 0,0037** (p=0,0537 vs 0,05) — dicatat apa adanya, tidak dibulatkan. Tiap jendela
hanya 143–165 trade, jadi kegagalannya sebagian kekurangan daya uji.

Tetapi semua metrik lain membaik: **W1 berbalik tanda** (−0,41 → +1,86), ketiga jendela kini
Sharpe positif, PF 1,24–1,34 semuanya >1,0, max DD 4,6–6,0%, p gabungan membaik 10× .

⚠️ **BUG DIPERBAIKI — mencemari juga angka v0.15.** Sharpe gabungan disambung lewat
`pd.concat` atas kurva ekuitas; tiap jendela mulai dari $10.000, sehingga batas W1→W2 terbaca
sebagai **kerugian −9,7% yang tidak pernah terjadi**. Gejalanya: tiga jendela ber-Sharpe
1,86–2,05 tetapi "gabungan" dilaporkan 0,618. Diperbaiki dengan merantai **return**, bukan
menempel **level** → Sharpe gabungan benar **1,954**. Angka v0.15 (1,026) juga cacat dan
terlalu rendah; perbandingan lama dicabut. Kriteria 1 & 3 tidak terpengaruh.

**FASE 5 atas strategi terfilter — GAGAL (v0.25).** `deflated_sharpe.py --filter-strength 0.713`,
potongan OOS 70/30 yang sama dengan v0.15. Tidak menambah trial.

| | v0.15 tanpa filter | terfilter |
|---|---|---|
| Sharpe (ŜR) | 2,1076 | **2,2668** |
| Max DD OOS | 15,15% | **8,56%** |
| N trial | 56 | **68** |
| E[maxSR] | 2,3194 | **2,3918** |
| **PSR** | **0,00%** | **14,89%** |

Filter memperbaiki **setiap** komponen — Sharpe +0,159, DD hampir separuh, PSR dari mustahil
(0,00%) menjadi sekadar tidak cukup (14,89%). **Tetapi ambangnya juga naik** 2,3194→2,3918
karena 12 trial tambahan, memakan sebagian perbaikannya. ŜR 2,2668 masih **0,125 di bawah**
E[maxSR].

⚠️ **KONSEKUENSI STRUKTURAL YANG HARUS DINAMAI:** setiap trial menaikkan ambang pembuktian
untuk **seluruh** hipotesis, termasuk yang belum diuji. Di 68 trial ambangnya 2,39 — sangat
tinggi menurut ukuran industri mana pun.

> **Angka 68 di tabel ini adalah keadaan saat v0.25 dijalankan, bukan keadaan sekarang.**
> **Hitungan trial sudah direkonsiliasi 2026-09-10 → kumulatif `82`**, E[maxSR] **2,4600**
> (tahunan 39,05). PSR terfilter 14,89% di atas dihitung terhadap ambang 2,3918 dan **tidak
> dihitung ulang** — menjalankan ulang `deflated_sharpe.py` hanya akan menurunkannya, karena
> ŜR tidak berubah sementara ambangnya naik. ŜR 2,2668 kini **0,193 di bawah** ambang (dari
> 0,125 pada 68 trial).
>
> Rekonsiliasinya: dua kesalahan berlawanan arah, keduanya diverifikasi dari file dan
> **dikoreksi lewat baris baru, bukan dengan menulis ulang riwayat** — log audit yang bisa
> disunting bukan log audit.
>
> | Koreksi | n | kumulatif | dasar |
> |---|---|---|---|
> | 77 (sebelum) | — | 77 | — |
> | Kurva sensitivitas H-6 tak tercatat | **+6** | 83 | audit #5, `BUKU_PUTIH.md:124-130` |
> | Baris `diagnose_swing_structure` duplikat | **−1** | **82** | `cumulative` 73 & 74 identik byte-per-byte |
>
> **Amandemen (audit 2026-09-13):** setelah rekonsiliasi itu, `prasyarat_bos_structure.py`
> (pra-registrasi H-9, 2026-09-11) diuji → **+1** → kumulatif kini **`83`** (baris terakhir
> `reports/trial_log.csv`). E[maxSR] **2.4600 / tahunan 39,05 di atas masih untuk N=82** dan
> BELUM dihitung ulang — setiap trial menaikkan ambang, jadi angka 2.4600 tetap batas bawah
> yang aman. N=83 dipakai `deflated_sharpe.py` (baca baris terakhir, `cumulative`).
>
> **+6, bukan +8:** `strength_filter_curve.csv` berisi 8 ambang, tetapi 0,0 (baseline) dan
> 0,713 (terkunci) **sudah** tercatat di baris `cumulative` 67. Yang belum tercatat adalah
> 6 sisanya (0,2/0,4/0,5/0,6/0,8/0,9), semuanya dijalankan pada data **UJI** — lebih dekat ke
> keputusan daripada `diagnose_intermarket` (25 trial) dan `diagnose_us10y` (12 trial) yang
> berjalan pada data latih, jadi tidak mungkin dihitung lebih murah.
>
> **−1 karena eksekusi ulang bukan konfigurasi baru.** `log_trial()` di
> `diagnose_swing_structure.py` tidak punya penjaga idempotensi, sehingga menjalankan skrip
> dua kali menaikkan E[maxSR] tanpa mencoba apa pun yang baru. Penjaganya sudah ditambahkan
> (pola sama dengan `strength_filter_oos.py:247`), dan kumulatif kini dibaca dari baris
> **terakhir** — bukan `max()` — supaya sepakat dengan `deflated_sharpe.py:184`; `max()` akan
> mengabaikan setiap baris koreksi bernilai negatif. **Proyek ini telah mencari dirinya ke sudut:** bahkan
perbaikan yang nyata dan konsisten terukur tidak lagi bisa dibuktikan dengan data yang ada.
Ini pernyataan tentang **kecukupan data**, bukan tentang kualitas filternya.

**Dua jalan keluar, keduanya berarti data baru:** (1) OOS belum tersentuh — untuk emas M15
praktis habis, yang tersisa instrumen lain (H-7, ditunda); (2) **forward test** — menghasilkan
data yang menurut definisi belum pernah dilihat, satu-satunya sumber perawan yang tidak habis.
Jalan kedua = Fase 6, terhalang pendanaan demo ~$10.000 dan pemilihan VPS (keduanya tindakan
pemilik proyek).

**Status:** `walkforward_passed` = False · `deflated_sharpe_passed` = False · live **DILARANG**.
⚠️ **Filter BELUM tervalidasi lintas-aset** — H-7 (BTC) ditulis lengkap tetapi **ditunda atas
keputusan pemilik proyek**. Statusnya identik dengan V3 sebelum V3 gugur: lulus telak di satu
aset, satu periode bull. **Klaim terbatas pada XAUUSDm.**
Detail: BUKU_PUTIH.md "HASIL H-6"/"HASIL H-8", `reports/strength_filter_oos.csv`,
`reports/walkforward_results_filtered.csv`.

**H-5 LULUS (v0.24, trial 66) — pra-registrasi PERTAMA yang lolos.**
`scripts/strength_diagnostic.py`. Celah yang ditemukan di kode: `TechnicalView.strength`
dan `FundamentalView.confidence` dihitung tiap bar tetapi **`Decision` tidak punya field
untuk keduanya** — dibuang di batas sintesis. `risk.py` memakai 0,5% tetap untuk setiap
trade, `max_open_positions = 1`. Ukuran posisi buta terhadap keyakinan sinyalnya sendiri.

Diuji **prasyaratnya** dulu, bukan strateginya: bila strength tidak memprediksi hasil,
setiap skema sizing/repetisi berbasis strength gagal secara aritmetika. 1 trial menjawab
seluruh keluarga desain.

**Hasil (XAUUSD ext 2009–2025, 11.426 trade, veto_only):**

| Bin | strength | n | P&L rata² | Total | Win% |
|---|---|---|---|---|---|
| Q1 | 0,000–0,188 | 2.286 | −3,031 | −6.928 | 29,4% |
| Q2 | 0,188–0,452 | 2.285 | −2,467 | −5.636 | 31,5% |
| Q3 | 0,452–0,713 | 2.285 | −0,520 | −1.188 | 33,3% |
| **Q4** | **0,713–1,000** | **4.570** | **+1,528** | **+6.982** | **36,0%** |

Spearman ρ = **+0,0513** (p≈0) · Q4 vs Q1 t = **+4,594** (p≈0) → **kedua kriteria LULUS**.

**Aritmetika total menjelaskan kegagalan desain M15:** −6.928−5.636−1.188+6.982 = **−6.771**.
Strategi rugi bukan karena sinyalnya kosong, melainkan karena **¾ trade diambil pada
keyakinan terlalu rendah** dan kerugiannya menelan untung sepertiga sisanya.

⚠️ **DUA BUG diperbaiki, yang kedua mengubah kesimpulan.** (1) Warmup 60 bar M15 hanya
memberi 3 bar H4, butuh 200 → dinaikkan ke 3.300. (2) **Pencocokan meleset satu bar**:
keputusan di bar i, eksekusi di open bar i+1, tapi strength dicocokkan pada `entry_time`
— hanya **21,5%** trade terpasangkan, sampel bias. Diperbaiki dengan `searchsorted` mundur
satu langkah → **100%**. Versi ber-bug melaporkan SEMUA bin merugi (bin teratas −0,819);
versi benar menunjukkan bin teratas **+1,528 (untung)**. Kesimpulan dari sampel terpotong
itu **keliru arah**.

**Yang ditemukan adalah FILTER, bukan sizing.** Q1–Q3 seharusnya tidak diperdagangkan sama
sekali, bukan diperkecil lot. Pertanyaan "buka posisi lebih banyak saat keyakinan tinggi"
belum terjawab dan butuh ujinya sendiri.

⚠️ **Ambang 0,713 DITEMUKAN DARI DATA** (batas kuartil), bukan ditetapkan di muka.
Memakainya sebagai aturan dagang = p-hacking. Mengubah ini jadi strategi menuntut
**pra-registrasi baru** dengan ambang dikunci lebih dulu, diuji pada data yang belum
membentuknya — kandidat: data broker M15 2024–2026 (periode berbeda, tidak dipakai di sini).
⚠️ **ρ = 0,0513 sangat lemah**; signifikansi datang dari n=11.426, bukan besar efek.
Detail: BUKU_PUTIH.md "HASIL H-5", `reports/strength_quintiles.csv`.

**MUSIMAN Sep–Nov: TIDAK ADA (v0.23, trial 65) — pra-registrasi H-4.**
`scripts/seasonality_sim.py`. Satu jendela ditetapkan dari mekanisme (permintaan festival
India), **bukan pindaian 12 bulan** — memindai 12 bulan pada 21 observasi menghasilkan ~0,6
temuan palsu murni kebetulan, pelajaran yang sudah dibayar 12 trial di `diagnose_us10y.py`.

⚠️ **Bug spesifikasi ditemukan dan diperbaiki — ini bagian terpentingnya.** Versi pertama
membandingkan return **3 bulan** dengan **9 bulan** secara mentah; timpang oleh panjang
periode, bukan musiman. Hasilnya tampak dramatis: selisih −7,79%, **p = 0,0441**.
Yang membongkarnya adalah **uji plasebo** — kelima aset menghasilkan "efek negatif" seragam,
tanda khas artefak. Uji plasebo dipasang untuk memfalsifikasi mekanismenya; yang pertama ia
falsifikasi adalah kodenya sendiri. Diperbaiki ke return **bulanan** (63 bulan jendela vs 188
bulan sisanya). Koreksi implementasi hipotesis yang sama → **tidak menambah trial**.

**Hasil terkoreksi (GC=F 2005–2025):** Sep–Nov **+0,743%/bulan** vs sisa tahun
**+1,149%/bulan**; selisih −0,406%/bln, **p = 0,6083**; tahun positif **11/21 = 52%**.

| Kriteria | Hasil | |
|---|---|---|
| Sep–Nov > sisa tahun, p<0,05 | p = 0,6083 | GAGAL |
| tahun positif ≥ 60% | 52% | GAGAL |
| rata-rata jendela > 2% | +2,25% | LULUS |

**Selisih versi ber-bug vs benar adalah temuannya sendiri:** p = 0,044 (efek signifikan) →
p = 0,61 (**tidak ada efek sama sekali**). Plasebo terkoreksi: emas p=0,61 · perak 0,56 ·
tembaga 0,41 · minyak **0,023 (negatif)** · S&P 0,90. **Tidak satu pun aset menunjukkan
Sep–Nov positif**; satu temuan p≈0,02 dari lima uji persis yang diperkirakan muncul kebetulan.

**Klaim "September bulan kuat untuk emas" tidak ada dalam data 2005–2025.** Bukan lemah,
bukan terbalik — tidak ada. Biaya menutupnya: 1 trial, bukan 12.

**Siklus 4 tahun BTC TIDAK diuji dan itu disengaja:** halving punya n=3 pengamatan lengkap.
Pola apa pun dengan n=3 tidak bisa dibedakan dari kebetulan. Ketiadaan uji dicatat agar tidak
dikira terlewat. Detail: BUKU_PUTIH.md "HASIL H-4", `reports/seasonality_results.csv`.

**FX CARRY DITUTUP SEBAGAI KELAS DESAIN (v0.22, trial 64) — pra-registrasi H-3.**
`scripts/carry_sim.py --universe g10`. Semesta G10 (USD/EUR/JPY/GBP/AUD/NZD/CAD/CHF/SEK/NOK),
suku bunga **definisi seragam** interbank 3 bulan (`IR3TIB01*`) — koreksi metodologis atas
H-2 yang mencampur Fed Funds + ECB deposit + OECD immediate rate; definisi berbeda punya
premi berjangka berbeda sehingga membiaskan peringkat. Long 3 tertinggi / short 3 terendah,
rebalans mingguan, 2006-05-15 s.d. 2025-12-31 (20,2 th). Hanya ukuran semesta yang diubah
dari H-2 — rebalans, biaya, dan ketiga ambang identik.

| Kriteria | Ambang | H-2 (4 ccy) | H-3 (G10) |
|---|---|---|---|
| Sharpe | > 0,30 | 0,266 | **0,299** GAGAL |
| permutation p | < 0,05 | 0,1056 | **0,0921** GAGAL |
| tahun positif | ≥ 60% | 68% | **75%** LULUS |
| max drawdown | — | 50,96% | **27,07%** |
| kerugian 2008 | — | −32,2% | **−18,9%** |

**Sharpe meleset 0,001. Itu tetap GAGAL** — ambang dikunci sebelum data disentuh justru
supaya jarak sedekat ini tidak bisa diperdebatkan setelah fakta. Tapi kegagalan yang
sebenarnya adalah **p = 0,0921**: seandainya Sharpe 0,31 pun, hasilnya tidak bisa dibedakan
dari keberuntungan. Ini bukan "nyaris berhasil", melainkan "arah benar, besaran tidak terbukti".

**Hipotesis daya uji terkonfirmasi:** memperbesar semesta memperbaiki **6 dari 6** dimensi,
persis seperti diperkirakan H-2. Diversifikasi bekerja — DD terburuk hampir separuh. Preminya
tetap terlalu tipis. Konteks mekanisnya: 2006–2025 didominasi suku bunga nol pasca-2008, dan
carry butuh **dispersi** suku bunga yang justru menyempit drastis (JPY 0,26% / CHF 0,13% vs
NZD 3,41% — jauh lebih rapat dari era 1980–2007 yang mendasari literatur).

⚠️ **JANGAN DIULANG.** Pra-registrasi H-3 menetapkan sendiri ini kesempatan terakhir untuk
carry. Menambah mata uang berkembang berimbal tinggi setelah dua kegagalan berturut-turut
adalah p-hacking — E[maxSR] naik lagi sementara buktinya tidak. Detail: BUKU_PUTIH.md
"HASIL H-3", `reports/carry_results_g10.csv`.

**FX CARRY DIUJI DAN GAGAL (v0.21, trial 63) — pra-registrasi H-2.**
`scripts/carry_sim.py`. Kategori berbeda dari 62 trial sebelumnya: carry tidak menebak
arah, ia memungut selisih suku bunga (forward premium puzzle, terdokumentasi sejak 1980-an).
Semesta USD/EUR/JPY/GBP, suku bunga dari FRED, long imbal tertinggi vs short terendah,
rebalans mingguan, 2005–2026 (22,3 tahun).

| Kriteria (dikunci di muka) | Ambang | Hasil | |
|---|---|---|---|
| Sharpe | > 0,30 | **0,266** | GAGAL |
| permutation p | < 0,05 | **0,1056** | GAGAL |
| tahun positif | ≥ 60% | 15/22 = 68% | LULUS |

Return kumulatif +103,15%, CAGR +3,32%, max DD **50,96%**, turnover 0,4/th.

**Bentuk kegagalannya: kurang daya uji, bukan arah yang salah.** Ketiga angka mengarah
benar (return positif, 68% tahun positif, Sharpe positif) tetapi tidak bisa dibedakan
dari keberuntungan. Perilaku krisis persis seperti dinyatakan di muka — **2008 −32,2%**,
2010 −22,5%, 2016 −17,3% (carry unwind saat JPY menguat). JPY rata-rata 0,11% menjadi
mata uang pendanaan hampir sepanjang periode, seperti diperkirakan literatur.

**Sharpe 0,266 hanya 0,034 di bawah ambang, dan menambah 1–2 mata uang kemungkinan
membuatnya lulus. ITU TIDAK DIJALANKAN** — menyetel semesta setelah melihat hasil
mengubah hipotesis menjadi pemindaian. Jalan yang sah: pra-registrasi BARU (H-3) dengan
semesta 10–20 mata uang (spesifikasi baku literatur, bukan temuan pasca-hasil), yang
menuntut data FX tambahan (AUD, NZD, CAD, CHF, SEK, NOK) yang belum ada di repo.
Detail: BUKU_PUTIH.md "HASIL H-2", `reports/carry_results.csv`.

**SPESIFIKASI BROKER DIKONFIRMASI (2026-09-07) — Exness Standard.**
Komisi **0** (dikonfirmasi), min deposit $100, leverage sampai **unlimited**, spread "dari 0,2".

- **Komisi 0 tidak mengubah satu angka pun.** Backtest sudah memakai
  `commission_per_lot=0.0` sejak awal. Yang terhapus adalah *risiko* bahwa komisi
  membatalkan semuanya; hasilnya tidak membaik. PF lintas rezim tetap 0,961.
- **Spread: pengukuran mengalahkan iklan.** Iklan menyebut "dari 0,2"; 50.000 bar dari
  akun ini sendiri memberi median **0,160** USD/oz, p95 0,280, maks 3,352. Angka terukur
  yang dipakai — kemungkinan "0,2" adalah lantai lintas-instrumen, bukan spesifik emas.
- **Min deposit $100 tidak mengubah aritmetika sizing.** Batas broker dan batas sizing
  dua hal berbeda: 0,5% risiko + SL 2×ATR tetap menuntut $2.000–4.800 agar lot ≥
  `volume_min`. Dengan $100 hasilnya tetap 0 trade.
- ⚠️ **Leverage unlimited adalah RISIKO, bukan fitur.** `risk.min_margin_level_pct = 300`
  dirancang menangkap bug sizing lewat margin call; pada leverage tak terbatas margin
  tidak pernah jadi kendala, sehingga lot yang salah besar tetap diterima server.
  `risk.hard_lot_cap = 0,10` berubah dari cadangan menjadi **satu-satunya** pelindung
  nyata. Sebelum live: kunci leverage akun ke angka wajar dari Personal Area.

**SWAP: STATUS DIKLARIFIKASI (2026-09-08) — SWAP REAL TIDAK SELALU NOL.**
Akun demo/trial tertentu melaporkan `swap_long = swap_short = 0,0`, tetapi akun non-Islamic
atau spesifikasi real broker membawa beban swap riil (misal `swap_long = -501.5` point pada
XAUUSDm ≈ -$50.15/lot/hari). Pada horizon M15/H4 intraday, beban ini minimal karena posisi
ditutup dalam hari (`flat_before_weekend=True`), tetapi strategi swing berbulan-bulan (V3)
sangat rentan terhadap erosi biaya swap. Asumsi swap-free tidak boleh diandalkan secara buta.

**⚠️ HIPOTESIS H-1 DITOLAK OLEH VALIDASI SILANG-ASET (v0.20) — 4/10 aset.**
Desain identik, nol perubahan parameter, biaya terbaik (komisi 0 + swap 0):

| Aset | BH r/DD | V3 r/DD | V3 expo | Lulus? |
|---|---|---|---|---|
| XAUUSD spot 2009–2025 | 8,18 | **15,02** | 0,73 | **LULUS** |
| **GC=F emas berjangka** | **21,28** | **13,04** | 0,70 | **gagal** |
| ^GSPC S&P 500 | 9,55 | 12,94 | 0,96 | LULUS |
| EUR/USD | −0,34 | 1,02 | 0,71 | LULUS |
| USD/JPY | 1,34 | 2,04 | 0,82 | LULUS |
| SI=F perak | 12,27 | 4,22 | 0,34 | gagal |
| HG=F tembaga | 4,88 | 4,47 | 0,37 | gagal |
| CL=F minyak | −0,65 | −0,46 | 0,36 | gagal |
| GBP/USD | −0,59 | −0,80 | 0,74 | gagal |
| BTCUSDT | 22,84 | 6,13 | 0,21 | gagal |

**Baris pembunuhnya: emas spot LULUS, emas berjangka GAGAL** — aset dasar sama, eksposur
praktis sama (0,73 vs 0,70), periode bertumpang tindih, verdict berlawanan.

**Sebabnya mekanis:** V3 lulus persis saat beli-dan-tahan LEMAH (EUR/USD −0,34; USD/JPY 1,34;
^GSPC 9,55; XAUUSD 8,18) dan gagal persis saat beli-dan-tahan KUAT (BTC 22,84; GC=F 21,28;
SI=F 12,27). **Ia tidak menemukan alpha; ia mengurangi eksposur** — dan itu tampak untung
hanya bila pembandingnya kebetulan buruk. Jendela GC=F memuat bull 2005–2008 yang menaikkan
r/DD beli-dan-tahan sekaligus mengencerkan satu-satunya sumber keunggulan V3 (menghindari
bear 2012–2015). **Geser tanggal mulai 4 tahun, verdictnya terbalik.**

**Yang bertahan:** V1 (filter tren saja) lulus 5/10 dan konsisten memangkas drawdown —
BTC 83,4%→65,2%, XAUUSD 45,1%→26,4%. Sebagai **pengurang risiko** ia bekerja lintas aset;
sebagai penghasil **imbal hasil lebih tinggi** tidak.

Trial tetap **62** (hipotesis & parameter identik, hanya data berbeda = validasi OOS).
Detail: BUKU_PUTIH.md v0.20, `reports/vol_target_results.csv`.

**~~SWAP BELUM DIKONFIRMASI~~ (sudah terjawab di atas) — analisis sensitivitasnya tetap berlaku:**
`scripts/swap_sensitivity.py` (bukan trial baru; sensitivitas atas hasil yang sudah ada).
Taruhannya terbalik dari dugaan: desain M15 yang gagal hampir kebal swap (posisi ditutup
dalam jam, `flat_before_weekend=True`), sedangkan **desain yang lulus ambang (V3, v0.17)
menahan eksposur 0,73 bertahun-tahun** — justru yang paling terpapar.

| Swap %/hari | ≈ %/tahun | V3 Return | Sharpe | Ret/DD | vs beli-tahan |
|---|---|---|---|---|---|
| 0,000 | 0,00 | +477,8% | 0,829 | 15,02 | UNGGUL |
| −0,005 | −0,92 | +392,8% | 0,760 | 11,99 | UNGGUL |
| −0,010 | −1,84 | +320,3% | 0,691 | 9,36 | UNGGUL |
| **−0,0125** | **−2,30** | — | — | — | **titik impas** |
| −0,015 | −2,76 | +258,5% | 0,622 | 7,03 | kalah |
| −0,020 | −3,68 | +205,7% | 0,552 | 5,02 | kalah |

**Titik impas −0,0125%/hari berada DI DALAM rentang tarif ritel lazim (0 s.d. −0,02%).**
Swap sendirian bisa membatalkan satu-satunya hasil positif proyek ini. `symbol_info()`
melaporkan `swap_long = swap_short = 0,0` untuk XAUUSDm — mendukung swap-free, tetapi bisa
spesifik server trial dan tetap butuh konfirmasi manusia. V3 adalah varian paling tahan
swap dari ketiganya (V1 patah ≈ −0,004%, V2 ≈ −0,007%).

**Data baru yang BELUM TERSENTUH (v0.19) — 8 instrumen + 6 deret makro, semuanya gratis.**
`scripts/fetch_yahoo.py` dan `scripts/fetch_fred.py`. TIDAK menambah trial (mengunduh, bukan
menguji). Ini menjawab kebuntuan "data holdout sudah habis": E[maxSR](62) ≈ 2,34 dan setiap
hipotesis baru butuh data yang belum membentuknya.

`data/bars_*_d1.csv` — harian 2005–2026, ~5.450 bar per instrumen (21,7 tahun):
GC=F emas berjangka, SI=F perak, HG=F tembaga, CL=F minyak, ^GSPC S&P 500,
EURUSD=X, USDJPY=X, GBPUSD=X. Dipilih karena keragaman **kelas aset dan rezim
volatilitas** — bukan karena ada yang tampak menjanjikan. Ini langsung menjawab
kegagalan silang-aset v0.17: satu kegagalan (BTC) tidak bisa membedakan "desain
spesifik-emas" dari "BTC aset yang tidak cocok"; delapan aset bisa.

⚠️ **Kualitas data Yahoo diukur, bukan diasumsikan.** Futures logam punya bar yang high-nya
di bawah close: GC=F **5,5%** bar (pelanggaran median 0,25%, maks 7,8%), SI=F 4,5%, HG=F 3,7%.
Ini merusak deteksi sentuhan SL/TP di `backtest/engine.py`. `perbaiki_ohlc()` menjepit ke
rentang tersempit yang konsisten — sengaja minimal, karena ekstrem sebenarnya tidak diketahui
dan mengarangnya lebih buruk. Akibatnya backtest sedikit **optimis** soal jangkauan intrabar.
`^GSPC` bersih total (0 bar); FX hanya noise pembulatan (0,01%). **Strategi ber-SL/TP intrabar
sebaiknya tidak memakai futures dari sumber ini**; strategi berbasis close (seperti overlay
v0.17) tidak tersentuh masalah ini. `CL=F` punya close **negatif** 2020-04-20 — itu peristiwa
nyata (WTI −$37), bukan data rusak, tapi `pct_change`/log tidak terdefinisi di situ.
Tidak ada kolom `spread`: biaya WAJIB dikonfigurasi eksplisit per simbol.

`data/fred_*.csv` — makro harian, tanpa kunci API. **Temuan terpenting: `DFII10`** =
imbal hasil TIPS 10 tahun, yaitu **real yield yang sebenarnya**, 5.923 obs sejak 2003.
`fetch_us10y.py` mencatat ini sebagai batasan yang tidak teratasi ("kita pakai nominal
sebagai proksi") dan `verify_nasdaq.py` menemukannya 403 di Nasdaq. Teori oportunity cost
emas berbicara tentang real yield, bukan nominal — jadi variabel yang benar secara teori
**belum pernah diuji**; diagnostik US10Y (trial 42–53) memakai proksi. Juga diunduh: DGS10,
T10YIE, DTWEXBGS (dolar broad, lebih luas dari DXY), VIXCLS, DGS2. Identitas Fisher
(nominal − breakeven = real) terverifikasi selisih 0,0000 pada 5.923 observasi.

⚠️ **Menguji DFII10 MENAMBAH trial.** Diagnostik US10Y menghabiskan 12 trial tanpa hasil
justru karena dijalankan sebagai matriks 3×4 lalu sel terbaiknya dilihat belakangan. Bila
DFII10 diuji: **hipotesis tunggal**, satu sinyal, satu horizon, arah diharapkan (β < 0)
disebut di muka, ambang dikunci sebelum data disentuh. Kedua skrip sengaja tidak menguji apa pun.

**Stooq TIDAK dipakai** — proof-of-work JS challenge (mining SHA-256), sekelas Cloudflare.

**Model spread empiris (v0.19) — mengganti konstanta 0,26 dengan distribusi terukur.**
`backtest/spread_model.py` + `scripts/calibrate_spread_model.py`. TIDAK menambah trial
(mengukur biaya, bukan mencari sinyal). Dikalibrasi dari `data/bars_m15.csv` — 50.000 bar,
satu-satunya data di repo yang punya kolom spread SUNGGUHAN.

Temuan pengukuran pada XAUUSDm broker:

| | point | USD/oz |
|---|---|---|
| median | 160 | 0,160 |
| p95 | 280 | 0,280 |
| p99 | 360 | 0,360 |
| **maksimum** | **3.352** | **3,352** (**21× median**) |

**Bentuknya tangga diskrit, bukan fungsi volatilitas.** Korelasi spread vs volatilitas bar
hanya **0,21**; median 160 di SETIAP desil volatilitas; hanya 47 nilai unik (160 pada 43%
bar); efek jam UTC praktis nol (188–192 sepanjang hari). Karena itu modelnya **menyalin
distribusi empiris per desil volatilitas**, bukan regresi — regresi menghasilkan garis mulus
yang menghapus ekornya, dan ekor itulah yang menentukan.

Konstanta 260 point yang dipakai `ext_regime_test`/`hedge_sim`/`biased_grid_sim` ternyata
salah **di dua arah sekaligus**: terlalu mahal pada **86,9%** bar (rata-rata model 182 vs 260
point, −30%), tetapi terlalu murah pada 8,9% bar — dan di bar terparah ia meleset **3,09
USD/oz**. Jadi backtest lama membayar terlalu banyak di bar tenang dan terlalu sedikit persis
di bar bergejolak tempat sistem tren masuk.

⚠️ **Batasan wajib disebut tiap dipakai:** kalibrasi dari 2024–2026, diterapkan ke 2009–2025
mengandaikan perilaku spread broker tak berubah 17 tahun — hampir pasti keliru, dan arahnya
**optimis** karena spread umumnya menyempit seiring waktu. Hasilnya stokastik; `seed` wajib
dicatat (default `20260907`). `apply_to()` menolak menimpa kolom spread yang sudah berisi —
data nyata selalu menang atas data model.

**Dukascopy TERBLOKIR (v0.19).** `scripts/fetch_dukascopy.py` sudah lengkap dan benar
(format .bi5 LZMA, bulan 0-indeks, bid/ask terpisah), tetapi `datafeed.dukascopy.com`
mengembalikan tantangan Cloudflare (`Cf-Mitigated: challenge`) dan sertifikat TLS-nya tidak
cocok hostname. Host lain (Alpha Vantage, HuggingFace, CFTC) normal 200 — jaringannya tidak
bermasalah, sumbernya yang menolak akses otomatis. **Tidak ditembus: melewati bot-detection
di luar yang dikerjakan proyek ini.** Skrip dipertahankan kalau-kalau proteksinya berubah.
Bug yang ditemukan saat diagnosis dan sudah diperbaiki: `fetch_hour` memetakan `SSLError`
ke `[]`, sama dengan "tidak ada data" — 48 kegagalan dilaporkan sebagai "0 tick" tanpa satu
pun pesan. Pola yang sama sudah menghukum proyek ini dua kali (look-ahead v0.10, RiskState
v0.11). **Aturan: jangan pernah memetakan galat ke nilai kosong yang juga punya arti sah.**

**Fondasi quant engine dibangun (v0.18) — LIBRARY, bukan sinyal baru.**
Empat modul menutup kurikulum quant standar (QuantInsti/EPAT). Pembedaan yang wajib
dipegang: **membangun fungsi tidak menambah trial; memakainya untuk mencari strategi
menambah trial.** Tidak satu pun dari ini masuk ke `build_technical_view`, jadi trial
tetap 62 dan `E[maxSR](62) ≈ 2,34` tidak bergerak.

| Modul | Isi |
|---|---|
| `bot/quant/indicators.py` | +SMA, RSI (Wilder), MACD, ROC, Stochastic, CCI, Williams %R, Bollinger, ±DI, Parabolic SAR, Williams Fractals, **Hurst exponent** |
| `bot/quant/patterns.py` | Engulfing, Hammer, Shooting Star, Marubozu, Doji + primitif geometri lilin |
| `bot/quant/levels.py` | Fibonacci retracement/extension, pivot points (classic & fibonacci), swing levels, rolling S/R, `nearest_levels` |
| `bot/quant/econometrics.py` | OLS + dekomposisi SST=SSE+RSS, Durbin-Watson, ACF/PACF, **Ljung-Box**, Breusch-Pagan, ADF, log-linear trend, ARIMA (statsmodels), **GARCH(1,1) MLE tulis sendiri** |
| `bot/analytics.py` | Sharpe, **Sortino**, **Calmar**, max DD, profit factor, win rate, expectancy, `summarize_equity`/`summarize_trades` |

Tanpa TA-Lib dan tanpa paket `arch` — keduanya menambah permukaan kegagalan; GARCH(1,1)
dipasang sendiri lewat `scipy.optimize`. `statsmodels` 0.15 sudah ada di venv (dipakai
ARIMA + ADF saja).

**Dua fungsi yang paling relevan dengan temuan proyek, bukan sekadar kelengkapan:**
- `econometrics.ljung_box()` — menjawab "apakah return deret ini punya autokorelasi yang
  bisa dieksploitasi sama sekali". Menjalankan ini **sebelum** memilih keluarga strategi
  akan menghemat sebagian besar dari 59 trial pertama.
- `econometrics.fit_garch11()` + `forecast_volatility()` — vol targeting v0.17 memakai
  simpangan baku 20 hari ke BELAKANG; GARCH mem-forecast ke depan. ⚠️ Menukarnya pada
  overlay yang sudah dipra-registrasi **membatalkan status pra-registrasi** — wajib jadi
  pra-registrasi baru.
- `indicators.hurst_exponent()` — H > 0,5 trending, H < 0,5 mean-reverting. Kegagalan grid
  v0.16 adalah taruhan mean-reversion pada deret yang tidak cukup mean-reverting; besaran
  ini mengukur persis hal itu.

**Look-ahead ditangani eksplisit di dua tempat berbahaya.** `williams_fractals()` dan
`swing_levels()` butuh n bar di sebelah KANAN untuk didefinisikan, jadi keduanya
memisahkan kolom pivot (untuk menggambar) dari kolom `*_confirmed` (satu-satunya yang
boleh masuk logika keputusan). Tesnya dinyatakan lewat posisi indeks, bukan dengan
menyalin ekspresi shift dari kode yang diuji — pelajaran v0.10.

**Sengaja TIDAK dibangun:** modul options (BSM, Greeks, delta-neutral, gamma scalping) —
broker ini tidak menyediakan options, jadi kodenya akan jadi beban tanpa pemakai; dan
lapisan Blueshift — jalur live MT5 (`live_runner.py`, `order_manager.py`, `watchdog.py`)
sudah menjawab kebutuhan yang sama.
- `bot/news/` — surprise z-score (anti-lookahead teruji eksplisit), event-study OLS
  (β + t-stat), COT index, `intermarket.py` (regresi return DXY → return emas, dengan gerbang
  signifikansi), `build_fundamental_view` dengan decay & confidence
- `bot/synthesis.py` — 4 mode (`veto_only`/`gate`/`weighted`/`fundamental_only`), matriks 3×3 teruji
- `bot/risk.py` — fixed-fractional sizing, asimetri bid/ask, semua limit
- `backtest/engine.py` — replay bar-demi-bar, biaya penuh (spread/komisi/slippage/swap),
  eksekusi di open bar-berikutnya (bukan close bar-sinyal), SL diprioritaskan bila SL&TP
  tersentuh bar sama. **`max_lookback_bars` (default 1500)** membatasi riwayat yang
  diteruskan ke `decision_fn` — tanpa ini perilakunya O(n²) (50.000 bar ≈ 1,25 miliar
  operasi). Aman karena EMA/ATR/ADX bobotnya meluruh eksponensial; ada tes yang
  membuktikan hasilnya identik dengan riwayat penuh (presisi 1e-9).
  **Bar timeframe-tinggi disaring menurut waktu TUTUP, bukan label** — label MT5 adalah
  waktu BUKA, jadi `label <= as_of` (versi lama) meloloskan bar H4 yang belum tutup dan
  membocorkan sampai 4 jam harga masa depan ke filter tren. Aturan yang benar:
  `htf_label + htf_duration <= as_of + signal_duration`. Jangan pernah menulis ulang
  perbandingan ini dalam bentuk label-lawan-label
- `backtest/monte_carlo.py` — resampling drawdown + permutation test, plus `daily_loss_pct_series`
  (kerugian harian memakai definisi `RiskState`: titik terburuk dalam hari, ekuitas awal hari =
  penutup hari sebelumnya) dan `bootstrap_percentile` (persentil + CI 95%)
- `backtest/oos_data.py` — **satu-satunya** penyiapan data uji out-of-sample (split 70/30, beta
  event-study dari data latih saja, gerbang signifikansi COT/intermarket). `full_backtest.py` dan
  `calibrate_risk_limits.py` memanggilnya, jadi keduanya tidak bisa memakai data yang berbeda diam-diam
- `tests/test_separation.py` — menegakkan `news/`↔`quant/` tidak saling impor lewat parsing AST
- `tests/test_config_gates.py` — mengunci invarian bahwa mengalibrasi satu parameter tidak pernah
  membuka pintu live secara tidak sengaja

Venv `.venv/` sudah terisi (`requirements.txt`, termasuk `MetaTrader5` 5.0.6180).

**`bot/mt5_client.py` sudah ada** — koneksi via context manager (`connect()`), `get_account_summary()`
memverifikasi `trade_mode` OBJEKTIF dari terminal (DEMO/REAL sesungguhnya, bukan tebakan dari nama
server). `bot/quant/data_feed.py` juga sudah ada — adaptor `copy_rates_from_pos` → DataFrame,
fungsi konversinya (`rates_to_dataframe`) murni dan teruji tanpa koneksi sama sekali.

**`backtest/runner.py` sudah ada dan teruji** — merangkai Jalur A + Jalur B + sintesis menjadi
`decision_fn` untuk `backtest.engine`, menjalankan 4 skenario (`veto_only`/`gate`/`weighted`/
`fundamental_only`) pada data yang sama, plus diagnostik Monte Carlo per skenario
(`comparison_table`).

**`scripts/verify_fase0.py`** — checklist Fase 0, HANYA baca (tidak ada order). Sudah dites: tanpa
terminal terpasang, gagal bersih dengan pesan jelas ("MetaTrader 5 x64 not found"), bukan crash.


**`bot/live_runner.py` dan `bot/watchdog.py` sekarang ada (v0.11):**
- `bot/live_runner.py` — loop live: tunggu bar M15 tutup → ambil lookback bars → decision_fn
  (identik dengan backtest) → plan_order → send_market_order → journal. Verifikasi akun DEMO
  lewat `trade_mode` objektif sebelum berjalan; gerbang `CONFIG.unverified()` wajib kosong.
  Reconnect ditangani watchdog; live_runner berhenti bersih bila koneksi putus.
- `bot/watchdog.py` — restart otomatis dengan exponential backoff (30s → 10 menit); heartbeat
  timeout 5 menit; `SIGTERM` ditangkap supaya proses bisa diminta berhenti bersih.
  `write_heartbeat()` dipanggil di setiap loop live_runner untuk deteksi beku.
**BELUM PERNAH mengirim order sungguhan** — hanya jalur kegagalan bersih yang teruji tanpa
koneksi live. Menahan Fase 6 bersama demo account yang belum didanai.

**Fase 4 (walk-forward) dan Fase 5 (deflated Sharpe) SELESAI DIJALANKAN, KEDUANYA GAGAL (2026-09-06):**
`scripts/walkforward.py` dan `scripts/deflated_sharpe.py`. Hasilnya di `reports/walkforward_results.csv`
dan `reports/deflated_sharpe.csv`. `validation.walkforward_passed` = False, `validation.deflated_sharpe_passed` = False.
Live tetap **DILARANG** (`CONFIG.unverified()` masih tidak kosong). Detail di BUKU_PUTIH.md v0.15.

**Fase 0 SEBAGIAN terverifikasi (2026-09-05)** — terminal MT5 terpasang, `scripts/verify_fase0.py`
sudah dijalankan sukses:
- Akun `463922932` @ `Exness-MT5Trial17` terverifikasi **objektif DEMO** (`trade_mode=0`), bukan
  tebakan dari nama server. Balance/equity per 2026-09-06 `1.000,00 USD` — masih **di bawah**
  ambang sizing; `scripts/check_autotrading.py` menghitung ambangnya dari parameter risiko
  (0,5% risiko + SL 2×ATR ⇒ butuh 2.000–4.800 USD hanya agar lot ≥ `volume_min`; target 10.000).
- **Nama simbol emas broker ini adalah `XAUUSDm`** (bukan `XAUUSD`) — sudah dikoreksi di
  `bot/config.py` dan `scripts/verify_fase0.py`.
- Spesifikasi `XAUUSDm` tercatat lengkap (digits=3, point=0.001, tick_value=0.1, tick_size=0.001,
  contract_size=100, stops_level=0, **swap_long=swap_short=0,0** — perlu dikonfirmasi apakah
  swap-free atau spesifik server trial ini).
- `execution.max_spread_points` di `bot/config.py` **sudah dikalibrasi ke 0,26** (dari p95 spread
  nyata, 50.000 tick) — tidak lagi `BELUM_DIVERIFIKASI`.
- Detail lengkap & implikasinya ada di `BUKU_PUTIH.md` riwayat revisi v0.2.

**Semua 18 modul dari checklist arsitektur sekarang ada:**
- `bot/order_manager.py` — satu-satunya pemanggil `mt5.order_send()`. Cek `terminal_info().trade_allowed`
  wajib sebelum kirim order apa pun. Retry hanya untuk retcode transien (requote/timeout/price
  changed); retcode fatal langsung gagal tanpa diulang. Filling mode dipilih dari bitmask broker
  (IOC diutamakan). **TERVERIFIKASI end-to-end di akun DEMO (2026-09-11):** `send_market_order`
  (BUY + SL + TP, retcode DONE), `modify_position_sltp` (SL+TP sekaligus → DONE, dan SL-only →
  TP tersimpan), `close_position` (partial close 0.02→0.01 lot → DONE). ⚠️ **BUG DIPERBAIKI
  2026-09-11:** `modify_position_sltp` mengirim `tp=0.0` saat `tp=None` → broker HAPUS TP. Fix:
  field None dibaca dari `mt5.positions_get(ticket)` dan dikirim balik ke server. Tanpa fix ini
  trailing SL akan menghapus TP setiap kali menarik SL.
- `bot/journal.py` — SQLite lokal, menyimpan SETIAP keputusan (termasuk FLAT) dengan `rationale`
  lengkap untuk audit, plus tabel trade untuk rekonsiliasi restart.
- `mql5/ExportCalendar.mq5` — ekspor kalender via `CalendarValueHistory()`. Sudah terbukti
  kompilasi bersih; versi yang benar-benar dipakai untuk menghasilkan `data/calendar.csv` adalah
  `mql5/ExportCalendarEA.mq5` (EA, bukan Script — lihat Fase 2 di bawah).

**AutoTrading sudah AKTIF (2026-09-06)** — `terminal_info().trade_allowed == True`, diverifikasi
lewat IPC. Sebelumnya `False` dan itu menolak setiap order di `order_manager.py`.

Saklar ini **sengaja tidak diekspos** paket Python MT5 (menurut desain MetaQuotes hanya boleh
digerakkan manusia), jadi `scripts/setup_terminal.py` menggerakkannya lewat keystroke Ctrl+E —
pintasan yang sama dengan tombol "Algo Trading" di toolbar. Tiga aturan yang dipegang skrip itu
dan tidak boleh dilonggarkan: keystroke hanya dikirim **setelah** dipastikan jendela MT5 yang
sedang fokus (kalau gagal fokus, skrip berhenti, tidak mengirim apa pun ke aplikasi lain);
**idempoten**, karena Ctrl+E adalah toggle sehingga menekannya "untuk memastikan" justru
mematikan; dan hasilnya **dibaca ulang lewat IPC**, bukan diasumsikan dari fakta keystroke
terkirim. Saklar toolbar bersifat per-sesi — cek lagi dengan `--status` setelah terminal restart.

Akun bermode **HEDGING** (`margin_mode=2`) — posisi dilacak per ticket, bukan eksposur bersih.

**Fase 1 (data layer) SEBAGIAN selesai (2026-09-05):**
- `scripts/fetch_history.py` — unduh bar historis. **Sudah dijalankan**: `data/bars_m15.csv`
  (50.000 bar, 2024-07-24 s.d. 2026-09-04) dan `data/bars_h4.csv` (16.147 bar, sejak 2014-01-14).
  Validasi dasar lolos: nol duplikat/null, terurut, gap >48 jam konsisten dengan akhir pekan.
- **Batas API ditemukan & ditangani:** `copy_rates_from_pos` maksimal <100.000 bar per panggilan
  (50.000 aman), dan simbol **wajib** `symbol_select()` dulu. Keduanya sudah di `data_feed.py`.
- **Simbol intermarket:** `DXYm` tersedia, tapi **tidak ada simbol obligasi/yield sama sekali**
  (0 dari 356) — proksi US10Y tidak mungkin di broker ini. Sudah ditangani lewat
  `intermarket_bias=None` (degrade gracefully).
- `mql5/ExportCalendar.mq5` **terbukti kompilasi bersih** (0 error/0 warning via
  `MetaEditor64.exe /compile`); `.ex5` sudah ada di folder Scripts terminal. Tersisa: tempelkan
  ke chart (langkah GUI manual).
- `scripts/real_backtest.py` — backtest pertama dengan HARGA NYATA, Jalur B saja (veto_only),
  parameter default tanpa optimasi. Ini sanity check mekanisme, BUKAN validasi Fase 4-5.

- `scripts/fetch_cot.py` — **sudah dijalankan**: `data/cot.csv` berisi 296 laporan COT mingguan
  (2021–2026) dari cftc.gov. `released_at` DITURUNKAN (as_of + 3 hari @ 20:30 UTC) karena file
  CFTC hanya punya tanggal "as of" — memakai tanggal itu langsung = look-ahead 3 hari.

**Hasil backtest data nyata (Jalur B saja, `veto_only`, $10.000, SELURUH periode M15 tanpa
split) — angka v0.11, limit dimatikan saat mengukur (lihat BUKU_PUTIH.md 7.2.2):**
+32,0% dalam 2,11 tahun, Sharpe 0,62, max DD 28,94%, **p = 0,1214 (tidak signifikan)**,
1.609 trade, profit factor 1,064, win rate 34,9%. **Beli-dan-tahan emas +83,0% dengan DD 29,2%**
— jadi strategi ini **kalah** dari beli-dan-tahan pada return maupun return/DD (1,11 vs 2,85).

**Kill switch overlay:** di live, kill switch 16,0% tertembus pertama kali 2025-06-25. Sisa
periode tidak akan diperdagangkan — return +32,0% adalah batas atas, bukan ekspektasi.

Angka lama (+155,5%, Sharpe 1,88, PF 1,22, p = 0,0003, return/DD 11,45) **dicabut seluruhnya** —
itu produk bug look-ahead, bukan revisi turun sedikit.

**⚠️ Hasil real_backtest.py versi lama ($1.000 ekuitas) TIDAK VALID** — ekuitas terlalu kecil,
ATR M15 ≈ 5–12 membuat `raw_lot < volume_min=0.01` hampir selalu → trade sangat jarang.
Semua skrip backtest sekarang memakai `INITIAL_EQUITY=$10.000`.

**⚠️ BATASAN REZIM YANG TIDAK BISA DIPERBAIKI DENGAN DATA BROKER:** broker ini tidak punya data M15
sebelum ~2024 (diverifikasi: permintaan 2016/2019/2022 mengembalikan 1 bar). Seluruh dataset M15
hanya mencakup satu fase bull emas. Perilaku strategi saat pasar sideways/turun **tidak bisa
diuji** dengan data M15 ini.

**Uji lintas rezim desain M15 dengan data eksternal SUDAH DIJALANKAN dan hasilnya kritis (v0.12):**
`scripts/ext_regime_test.py` menjalankan desain M15 identik dengan live (`veto_only`, parameter
default) pada XAUUSD 2009–2026 (368.414 bar M15, spread 260 poin). Detail per tahun di
`reports/ext_regime_test.csv`. Agregat:

| Rezim | Tahun | Return rata-rata | Positif | Sharpe |
|---|---|---|---|---|
| Naik | 11 tahun | −4,10%/th | 3/11 | −0,29 |
| Menyamping | 5 tahun | −8,37%/th | 1/5 | −1,84 |
| Turun | 2 tahun | +9,54%/th | 1/2 | +0,49 |
| **Keseluruhan** | **17 tahun (2009–2025)** | **−3,98%/th** | **5/17** | **−0,35** |

Profit factor rata-rata **0,961**, return kumulatif 2009–2025 **−55%**. Desain M15 saat ini
**tidak memiliki edge yang tergeneralisasi** — ini bukan "buruk di beberapa rezim" melainkan
merugi secara struktural di sebagian besar kondisi pasar. Hasil +32,6% OOS data broker adalah
produk satu fase bull ekstrem 2024–2026, bukan bukti edge. Lihat BUKU_PUTIH.md v0.12.

**Grid Hedge H4-biased SUDAH DISIMULASIKAN dan juga gagal (v0.13, trial 41):**
`scripts/hedge_sim.py` membuka BUY di bawah H4 EMA dan SELL di atas H4 EMA secara bersamaan
(grid 3 level, step = 0,5×ATR, TP = 0,5×ATR). Hasil 2009–2025 (data yang sama dengan ext_regime_test):
- Return rata-rata: **−2,66%/th** (vs baseline −3,98%) — marginal lebih baik, tetap negatif
- Tahun positif: **3/17** (baseline: 5/17) — lebih sedikit, bukan lebih banyak
- PF rata-rata: **0,943** (baseline: 0,961) — sedikit lebih buruk
- Kumulatif: **−37,6%** (baseline: −55%) — lebih sedikit rugi tapi tetap negatif
- Max DD terburuk: **10,61%** (baseline: 37,22%) — ini keunggulan nyata
- Win rate: 75–85% tapi PF < 1,0 di 14/17 tahun = rata-rata loss > rata-rata win
Detail hasil per tahun di `reports/hedge_sim_results.csv`. Artifact: https://claude.ai/code/artifact/06b886cc-1fef-4f82-89ff-eb9a2d8e01f1
**Kesimpulan: hedging memindahkan profil risiko, tidak menciptakan edge. Masalah struktural.**
**⚠️ Angka trial 41 TERCEMAR look-ahead** — `hedge_sim.py` memilih bar H4 dengan
`h4.index <= ts` (label lawan label), bug yang identik dengan yang diperbaiki di
`backtest/engine.py` v0.10. Perlakukan −2,66%/th sebagai batas ATAS, bukan pembanding.

**Bias arah tren pada grid DITUTUP sebagai kelas desain (v0.16, trial 57–59):**
`scripts/biased_grid_sim.py` menguji liniarisasi bias arah (alokasi level kontinu sebagai
fungsi kekuatan tren + TP asimetris) di **tiga kekuatan**, memakai aturan waktu tutup H4
yang benar (`merge_asof` pada `h4_label + 4 jam <= ts + 15 menit`):

| Metrik 2009–2025 | A: jangkar EMA | B: pusat bergeser | C: bias maksimum |
|---|---|---|---|
| Return rata-rata | −4,13%/th | −4,20%/th | **−5,43%/th** |
| Profit factor | 0,802 | 0,803 | 0,823 |
| Kumulatif | −53,3% | −54,1% | **−65,4%** |
| Max DD | 37,79% | 37,25% | **50,64%** |

**Menaikkan kekuatan bias membuat hasilnya makin BURUK, monoton.** Tahun 2025 (tren naik
terkuat) terburuk di setiap varian dan memburuk seiring bias naik: −27,25% → −28,67% →
−40,90%. Sebabnya **geometris**: grid mean-reversion berjangkar di rata-rata bergerak,
jadi dalam tren harga hanya melewati zona LAWAN-tren; menaikkan jatah level searah tren
tidak menghasilkan posisi karena zonanya tidak dilewati harga, dan menurunkan jatah sisi
lawan hanya mengurangi pendarahan menuju nol, bukan menuju untung.
**JANGAN dicoba lagi:** kekuatan bias (sudah sampai saturasi), `SLOPE_ATR_SPAN`/ambang
ADX, pergeseran pusat grid. Detail: BUKU_PUTIH.md v0.16, `reports/biased_grid_results.csv`.

**HASIL POSITIF PERTAMA — overlay vol targeting + filter tren D1 (v0.17, trial 60–62):**
`scripts/vol_target_sim.py`, hipotesis **dipra-registrasi di BUKU_PUTIH.md sebelum dijalankan**
(parameter EMA200/vol 20h/target 15%/batas 1,5×/rebalans mingguan ditetapkan di muka).
Pembanding yang selama ini tidak pernah diukur: **beli-dan-tahan emas 2009–2025 = +368,6%,
Sharpe 0,658, DD 45,1%, return/DD 8,18** — jauh mengungguli seluruh 59 trial sebelumnya.

| Emas 2009–2025 | Return | Sharpe | Max DD | Return/DD |
|---|---|---|---|---|
| beli-dan-tahan | +368,6% | 0,658 | 45,08% | 8,18 |
| V1 filter tren | +299,4% | 0,698 | **26,39%** | 11,34 ✓ |
| V2 vol target | +577,9% | 0,764 | 49,14% | 11,76 ✗ (DD) |
| V3 keduanya | +477,8% | **0,829** | 31,81% | **15,02** ✓ |

V1 dan V3 **lulus ketiga ambang** yang dikunci di muka. Mekanismenya terbukti di bear emas
2012–2015: emas −40,3%, V3 −15,6%; tahun 2013 emas −28,4% tapi V3 hanya −1,4%.

**TIGA BATASAN yang membuat ini BUKAN edge:**
1. **Kalah beli-dan-tahan pada 2016–2025** (r/DD 7,30 vs 14,07) — periode tanpa bear. Filter
   tren adalah asuransi: memungut premi di bull panjang, membayar klaim saat bear.
2. **Median return tahunan lebih RENDAH** (V3 +5,9% vs beli-tahan +10,6%), tahun positif
   11/17 vs 12/17. Whipsaw mahal: 2021 emas −5,7% tapi V3 **−23,8%**.
3. **GAGAL validasi silang-aset.** Desain identik pada BTCUSDT 2017–2025: tidak ada varian
   yang mengungguli beli-dan-tahan (V3 r/DD 6,13 vs 22,84). Sebabnya eksposur rata-rata
   V3 di BTC hanya **0,21** — target vol 15% absolut cocok untuk emas (vol 15–20%) tapi
   memaksa under-exposure ekstrem di BTC (vol 60–80%). **Pelajaran: parameter bisa "tidak
   di-fitting" namun tetap spesifik-aset.** Yang bertahan: filter tren saja (V1) memangkas
   DD BTC 83,4% → 65,2% dengan Sharpe hampir sama.

Sharpe 0,829 masih jauh di bawah E[maxSR](62) ≈ 2,34. **Fase 4 & 5 belum dijalankan untuk
desain ini.** Perbaikan yang jelas (target vol relatif terhadap vol aset, bukan angka absolut)
**sengaja TIDAK dijalankan** — itu akan membatalkan status pra-registrasi. Ia wajib jadi
pra-registrasi baru dengan data belum-tersentuh, dan data semacam itu sudah habis di proyek ini.
Detail: BUKU_PUTIH.md v0.17, `reports/vol_target_results.csv`.

**US10Y Treasury Yield didiagnosis sebagai Komponen C alternatif (v0.14, trial 42–53):**
`scripts/fetch_us10y.py` mengunduh 16.154 observasi harian 1962–2026 → `data/us10y_daily.csv`.
`scripts/diagnose_us10y.py` menguji 3 variasi sinyal × 4 horizon = 12 sel:
- **1/12 sel signifikan** (|t|≥2): yield_change1d × 1d (t = −2,108, beta < 0 — arah BENAR ekonomi)
- **0/12 lolos Bonferroni** (|t|≥2,807)
- Bedanya dari DXY: arah koefisien konsisten (yield naik → emas turun) — DXY tidak konsisten
- **Tidak diadopsi** (dilihat dari scan, bukan hipotesis tunggal yang ditetapkan di muka)
Semua Komponen C gratis sudah diuji: DXY 0/25, COT t=−0,10, US10Y 1/12. Tidak ada yang kuat.

**Walk-forward Fase 4 GAGAL dan Deflated Sharpe Fase 5 GAGAL (v0.15, trial 54–56):**
`scripts/walkforward.py` menjalankan 3 jendela expanding (veto_only, data broker M15):
- W1 (2025-08 → 2025-12): Sharpe −0,41, p=0,654 → tidak sig
- W2 (2025-12 → 2026-04): Sharpe 1,11, p=0,216 → tidak sig
- W3 (2026-04 → 2026-09): Sharpe 2,91, p=0,0098 → **signifikan**
- Gabungan: Sharpe 1,03, p=0,0447 — hanya 1/3 jendela sig → **GAGAL** (perlu ≥2/3)
`scripts/deflated_sharpe.py`: E[maxSR](56 trial) = 2,32 > ŜR = 2,11 → PSR = 0,00% → **GAGAL**
Trial kumulatif: 53 → **56** (3 jendela walk-forward). `validation.walkforward_passed` dan
`validation.deflated_sharpe_passed` tetap False. Live **DILARANG**. Detail: `reports/walkforward_results.csv`,
`reports/deflated_sharpe.csv`, BUKU_PUTIH.md v0.15.

**Dataset eksternal yang digunakan:**
`scripts/fetch_xauusd_external.py` mengunduh XAUUSD M1 2009–2026 dari HuggingFace
(`fokan/xauusd-2009-2026`) dan mengkonversinya ke M15/H4 (`data/bars_xauusd_ext_m15.csv`,
`data/bars_xauusd_ext_h4.csv`). Catatan: spread tetap (0,26), timezone diasumsikan UTC+2, XAUUSD bukan XAUUSDm.
`scripts/fetch_btcusdt_external.py` mengunduh BTC/USDT 2017-2025 untuk R&D multi-instrumen:
2.263.000 bar M1 → `data/bars_btcusdt_m15.csv` (152.442 bar, 11,3 MB) dan
`data/bars_btcusdt_h4.csv` (11.242 bar). BTC 24/7 — tidak ada filter weekend. Spread=0 (tidak ada
di sumber; wajib dikonfigurasi eksplisit di CostModel per simbol sebelum backtest).

`data/bars_h4.csv` membentang sejak 2014, tapi **tidak seragam**: 2014–2016 sebenarnya bar harian
(dan 100% spread nol), 2017 sudah 4 jam tapi 24,3% barnya spread nol. Bagian yang benar-benar
berjarak 4 jam DAN punya data spread dimulai **2018** — jadi rentang yang jujur dipakai adalah
**8,67 tahun**, bukan "12,6 tahun" seperti yang tertulis di dokumen sebelum v0.10. Ini penting
karena `backtest/engine.py` menghitung biaya per bar dari kolom `spread`, sehingga bar
spread-nol akan diperdagangkan **tanpa biaya sama sekali** — bar rusak harus diganti (substitusi
median), tidak boleh dibiarkan nol.

**Fase 2 (Jalur A + backtest 4 skenario) selesai (2026-09-06):**
- `data/calendar.csv` — 60.848 baris, 2020–2026, dihasilkan `mql5/ExportCalendarEA.mq5` (EA,
  bukan Script — auto-dipasang via `mql5/startup_calendar.ini`). Encoding: **latin-1** (MQL5
  `FILE_CSV | FILE_ANSI` = Windows-1252). Nilai tampak terskala besar (NFP: 145.000.000 vs 145.000)
  tapi z-score **tidak terpengaruh** karena skala konstan per event_id (z = surprise/std-surprise,
  faktor konstan terhapus). Bug encoding di `bot/news/calendar_feed.py` sudah diperbaiki
  (`encoding='latin-1'`).
- `scripts/full_backtest.py` — backtest 4 skenario dengan Jalur A aktif, split train/test 70/30,
  beta event-study diestimasi dari data LATIH saja.
- **Temuan penting: ekuitas minimum realistis.** Dengan `volume_min=0.01` lot dan ATR M15 emas
  di rentang $5–$12 (harga emas $2500–$5500), ekuitas `$1000` menghasilkan `raw_lot < 0.01`
  hampir selalu → 0 trade. Semua skrip backtest kini memakai **`INITIAL_EQUITY = $10.000`**
  sebagai modal minimum realistis untuk trading emas lot-mini.
- **Hasil event-study:** dari 30 event USD high-impact, hanya 2 yang signifikan pada data latih
  (|t| ≥ 2): `GDP q/q` (β = −0.0026, t = −4.33) dan `GDP Sales q/q` (β = −0.001, t = −3.31).
  GDP positif → emas turun, sesuai ekonomis. COT tidak signifikan (t = −0.10) → dinonaktifkan.
- **Hasil 4 skenario out-of-sample (Jan–Sep 2026, $10.000 ekuitas) — angka v0.11, limit dimatikan
  saat mengukur, kill switch overlay di kolom terakhir:**

  | Mode | Trade | Return | Sharpe | Max DD | p-value | Kill switch (16,0%) |
  |---|---|---|---|---|---|---|
  | veto_only | 457 | +32,6% | 2,11 | 15,2% | 0,0110 | tidak tertembus |
  | gate | 462 | +32,7% | 2,12 | 15,1% | 0,0119 | tidak tertembus |
  | weighted | 274 | +31,0% | **2,50** | **7,9%** | 0,0045 | tidak tertembus |
  | fundamental_only | 28 | −2,0% | −0,68 | 4,7% | 0,7501 | tidak tertembus |
  | beli-tahan | — | −5,1% | — | 29,2% | — | — |

  Kesimpulan v0.6 tentang Jalur A **selamat**: `gate` masih praktis identik dengan `veto_only`.
  `weighted` Sharpe tertinggi tapi **tidak dipromosikan** ke default (bobotnya masih
  `calibrated=False`, sampelnya 0,62 tahun, memilih setelah melihat tabel = overfitting).
  Lihat `reports/full_backtest_comparison.csv`.

  Tabel lama (veto_only Sharpe 3,30 / DD 6,4%) **tidak valid** — lihat bagian perbaikan
  look-ahead di bawah.

**Komponen intermarket diuji dan GAGAL — sengaja tidak diadopsi (v0.7, 2026-09-06):**
`scripts/fetch_dxy.py` mengambil bar `DXYm`, `bot/news/intermarket.py` meregresi returnnya ke
return emas, `scripts/diagnose_intermarket.py` menguji matriks 5×5 (horizon × lookback).
Hasil: **0 dari 25 sel signifikan** (|t| maks 1,90), dan tandanya berganti-ganti antar horizon
(36% negatif / 64% positif) — pola derau, bukan struktur ekonomi. Sel terbaik **tidak diadopsi**;
memilih pemenang dari 25 percobaan lalu memperlakukannya sebagai hipotesis tunggal adalah p-hacking.
Ke-25 sel dicatat sebagai trial di `reports/trial_log.csv` (kumulatif 34 trial). Gerbang
signifikansi bekerja sendiri: koefisien tak signifikan → `bias_C` = NaN → tidak berkontribusi,
jadi tidak ada intervensi manual dan hasil backtest tidak berubah dari v0.6.

Dengan ini ketiga komponen Jalur A sudah diuji dan tidak ada yang menambah nilai terukur: makro
2 dari 30 signifikan, COT t = −0,10, intermarket 0 dari 25. Itu **bukan alasan membuang Jalur A** —
persyaratan fundamental ikut menentukan arah tetap berlaku — tapi default proyek tetap mode `gate`
sampai walk-forward Fase 4 memberi bukti sebaliknya. Argumennya lengkap di `BUKU_PUTIH.md` v0.7–v0.8.

**Preset bobot per gaya trading (v0.8, 2026-09-06):** `StylePreset`/`STYLE_PRESETS` di
`bot/config.py` (lihat bagian Aliran Data di atas), diuji di `tests/test_style_presets.py`,
dan ditampilkan oleh kedua dashboard. Angkanya berasal dari praktik trading, **bukan** dari
walk-forward — karenanya `calibrated=False` dan mode `weighted` terkunci dari live lewat
`CONFIG.unverified()`. Dicatat di `BUKU_PUTIH.md` §8.4.1 lengkap dengan alasannya.

**Limit risiko dikalibrasi dari Monte Carlo (v0.9→v0.11):** `scripts/calibrate_risk_limits.py`
menjalankan mode yang layak-live (`veto_only`, `gate`) pada data uji **dengan limit dimatikan**
(100%/100%) — kalau limitnya aktif, ekor distribusi yang sedang diukur sudah terpotong lebih dulu.
Dua limit menjawab dua pertanyaan berbeda: `daily_loss_limit_pct` circuit breaker → **p95**
distribusi kerugian harian (batas atas CI bootstrap); `max_dd_killswitch_pct` gerbang "ada yang
rusak" → **max(max-DD jalan nyata, p99 MC)** (v0.11: p99 Monte Carlo bisa DI BAWAH jalan nyata
karena resampling membongkar urutan trade — kill switch 14,5% menyala pada data yang dipakai
menurunkannya). Keduanya ditambah kelonggaran floating 0,50%. Hasilnya (**v0.11**):
**`daily_loss_limit_pct = 2,5`, `max_dd_killswitch_pct = 16,0`**. Rincian di `BUKU_PUTIH.md`
§7.2.1–7.2.2; angka di `reports/risk_calibration.csv`; dikunci `tests/test_config_gates.py`.

**⚠️ BUG LOOK-AHEAD BAR HTF — diperbaiki v0.10 (2026-09-06), SELURUH angka lama dicabut:**
`backtest/engine.py` memilih bar H4 untuk filter tren dengan `label <= as_of`. Label MT5 adalah
waktu **buka** bar, jadi bar berlabel 12:00 baru tutup pukul 16:00 — perbandingan itu meloloskan
bar yang masih terbentuk dan membocorkan sampai 4 jam harga masa depan, pada **15 dari 16** bar
sinyal M15. Diperbaiki menjadi `htf_label + htf_duration <= as_of + signal_duration` (durasi bar
disimpulkan dari **median** selisih indeks, karena akhir pekan menggelembungkan sebagian selisih
tapi tidak medianya).

Yang membuat ini layak diingat: **tes regresi anti-look-ahead yang lama tetap lolos**, karena ia
menuliskan `h4_hist.index.max() <= as_of` — membandingkan label dengan label, persis asumsi keliru
yang sedang dijaganya. Tes yang menyalin asumsi subjeknya tidak menguji apa pun. Aturan yang
berlaku sejak sekarang: setiap tes anti-look-ahead dinyatakan dalam **waktu tutup bar**, dan wajib
dibuktikan gagal lebih dulu pada kode yang salah. Dua tes regresi baru (205 → **208**) melakukan itu.

**`RiskState` tidak pernah diputar di backtest — diperbaiki v0.11:** `backtest/engine.py` membuang
salinan state yang sudah diputar, sehingga `peak_equity` membeku di modal awal dan kill switch/limit
harian tidak pernah menyala sekali pun. Perbaikan: satu baris per bar; dijaga tes regresi yang
dibuktikan gagal dulu. Akibat: skrip evaluasi kini mengukur sinyal **tanpa rem** (eksplisit) dan
melaporkan overlay operasional terpisah (`backtest.engine.first_killswitch_breach`). Setiap angka
backtest sebelum v0.11 menggambarkan strategi tanpa limit — bukan yang ada di BUKU_PUTIH.md §7.2.2.

**Uji ketahanan lintas rezim versi H4 — dijalankan dan GAGAL (v0.10):**
`scripts/h4_regime_test.py`, 2018–2026 (8,67 tahun, 13.859 bar, 600 trade, `veto_only`, tanpa
optimasi parameter apa pun). Label rezim diturunkan dari return beli-dan-tahan tahun kalender itu
sendiri dan **hanya dipakai untuk memilah laporan** — tidak pernah masuk ke `decision_fn`. Tahun
kalender dipilih justru karena tidak mengandung satu pun parameter yang bisa disetel.

| Rezim | Tahun | Return/tahun | DD terburuk | Sharpe rata-rata |
|---|---|---|---|---|
| naik | 2019, 2020, 2023, 2024, 2025 | **+5,65%** | 7,05% | +0,83 |
| menyamping | 2018, 2021, 2022, 2026 | **−3,77%** | 10,76% | −0,90 |
| turun | — | — | — | — |

Untung di **semua** tahun naik, rugi di **semua** tahun menyamping, tanpa satu pun pengecualian
dalam sembilan tahun, dan drawdownnya justru lebih dalam di tahun-tahun rugi. Seluruh periode:
Sharpe 0,248, max DD 20,47%, p = 0,1976 (**tidak signifikan**). Yang terukur bukan "edge"
melainkan **beta terhadap tren emas** — dan seluruh hasil M15 yang selamat duduk di dalam satu
fase bull. Ini batasan paling serius yang diketahui proyek ini; jalan keluar satu-satunya adalah
data intraday lintas rezim dari sumber non-broker (backlog `RENCANA.md` §5.1 nomor 1).

Dashboard status build (`dashboard/status_app.py`, jalankan lokal port 5057) mencerminkan status
ini secara live — cek disk & koneksi langsung, bukan angka statis. Menampilkan: panel "Data
Tersedia" (bars M15/H4, calendar, COT), panel "Mode Decision — Bobot Dua Jalur" yang dibaca
langsung dari `STYLE_PRESETS`, panel "Backtest Empat Skenario OOS" dari
`reports/full_backtest_comparison.csv`, dan indikator fase otomatis (Fase 0/1/2 selesai).

**Kredensial tersimpan di `.env`** (gitignored, tidak pernah di git/kode/dokumen): akun MT5,
`ALPHAVANTAGE_API_KEY`, dan `NASDAQ_DATA_LINK_API_KEY`. Nama kuncinya ada di `.env.example`
tanpa nilai. `dashboard/status_app.py` membaca `.env` lewat **allowlist**, bukan blocklist, dan
hanya melaporkan kunci API sebagai boolean "ada/tidak" — kunci baru yang ditambahkan nanti
otomatis tidak ikut terbaca. Dikunci oleh `tests/test_dashboard_env.py`; jangan ubah jadi
blocklist. Kedua API itu **belum diverifikasi kemampuannya** — lihat backlog `RENCANA.md` §5.1.
