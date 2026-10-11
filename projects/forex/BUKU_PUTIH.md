# Buku Putih — Bot Trading XAUUSD M15

**Status:** v0.28 — **CATATAN REVALUASI WAJIB (2026-09-10): sesi permintaan arsitektur 3 lapis terganggu rate-limit, dan temuan yang keluar BELUM DIVALIDASI.** Lihat "CATATAN REVALUASI WAJIB" di bagian paling bawah. Temuan P1–P12 di bawahnya adalah **bukti awal dari agen yang sebagian gagal** — AI (model apa pun) yang melanjutkan pekerjaan ini WAJIB menverifikasi ulang setiap angka dari file sebelum memakainya. Tidak ada verdict baru yang dinyatakan lolos oleh catatan ini. Live DILARANG.

---

## KOREKSI AUDIT — 2026-09-07

Dua agen audit independen (satu untuk kebocoran/look-ahead, satu untuk validitas
uji) memeriksa seluruh kode dan klaim sesi ini. Bagian ini mencatat koreksinya.
**Tidak satu pun verdict berubah — semuanya tetap GAGAL — tetapi beberapa angka
yang menjadi headline salah, dan seluruh koreksinya menguntungkan klaim lama.**

### Angka yang dikoreksi

| Besaran | Dilaporkan | **Benar** | Sebab |
|---|---|---|---|
| Carry H-2 Sharpe | 0,266 | **0,135** | bug propagasi bobot |
| Carry H-3 Sharpe | 0,299 | **0,149** | bug propagasi bobot |
| PSR tanpa filter | 0,00% | **41,91%** | pencampuran satuan |
| PSR terfilter | 14,89% | **44,82%** | pencampuran satuan |
| Walk-forward baseline Sharpe | 1,026 | **1,210** | penempelan level ekuitas |
| Trial kumulatif (preseden proyek) | 68 | **74** | kurva sensitivitas tak terhitung |

### Bug 1 — `carry_sim.py`: strategi yang dijalankan ≠ yang dipra-registrasikan

`bobot.replace(0.0, np.nan).ffill()` — nol adalah bobot yang **disengaja** untuk
mata uang peringkat tengah, bukan data hilang. Mengubahnya jadi NaN lalu ffill
membuat posisi **tidak pernah ditutup** saat mata uang keluar dari tertile.
Eksposur bruto terukur **3,77** (H-2) dan **3,16** (H-3), padahal pra-registrasi
menetapkan 2,0 tetap.

Setelah diperbaiki: bruto persis 2,000, memegang tepat 2 dari 4 (H-2) dan 6 dari
10 (H-3) mata uang.

**Konsekuensi pada klaim:** pernyataan "H-3 meleset **0,001** dari ambang 0,300"
adalah artefak bug. Meleset sebenarnya **0,151**. Klaim itu juga dipakai ulang
sebagai pelajaran moral di catatan H-8 ("pelajaran yang sama persis dengan H-3") —
rujukan itu ikut gugur.

### Bug 2 — `deflated_sharpe.py`: pencampuran satuan pada PSR

Sharpe **teranualisasi** (×√252) dimasukkan ke rumus PSR bersama T = observasi
**harian**. Rumus Bailey & López de Prado didefinisikan dengan SR per-observasi.
Pencampuran itu menggelembungkan |z| dan menekan PSR mendekati nol.

Dihitung dengan satuan konsisten: **41,91% → 44,82%**, bukan 0,00% → 14,89%.

**Konsekuensi pada klaim:** narasi "PSR dari **mustahil** (0,00%) menjadi sekadar
tidak cukup (14,89%)" **palsu**. Perbaikan sebenarnya kecil dan kuantitatif, bukan
kualitatif. Skrip kini melaporkan kedua konvensi berdampingan dan memperingatkan
bila verdict bergantung pada pilihan satuan (di sini tidak — keduanya gagal).

Terkait: `expected_max_sharpe()` hanya mengimplementasikan kurung siku persamaan 2
dan **menghilangkan pengali σ(SR)**. Efektifnya mengasumsikan σ(SR) = 1,0 — asumsi
model yang kini dinyatakan eksplisit di kode, bukan tersembunyi.

### Cacat data 1 — `bars_xauusd_ext_*.csv` salah zona waktu 6 jam

`fetch_xauusd_external.py` mengasumsikan sumber UTC+2 dan **mengurangi** 2 jam;
buktinya sumbernya US Eastern dan seharusnya **ditambah** 6.

| Dataset | bar terakhir sebelum jeda akhir pekan |
|---|---|
| ext XAUUSD | **Jumat 14:45** |
| broker XAUUSDm | **Jumat 20:45** |

Diverifikasi mandiri; selisihnya persis 6 jam. Korelasi return ext-vs-broker
memuncak tajam di geseran +360 menit (0,668) dibanding 0,029 apa adanya.

**Ini bukan look-ahead** — M15 dan H4 ext berasal dari berkas M1 yang sama sehingga
konsisten satu sama lain. Yang rusak adalah semua yang bergantung pada **jam
dinding**: grid H4 bergeser 2–3 jam, dan `flat_before_weekend` **tidak pernah
menyala** di data ext (tidak ada bar Jumat berjam ≥ 15) padahal **aktif** di data
broker. H-5 memperdagangkan akhir pekan; H-6/H-8 tidak.

**Konsekuensi:** ambang 0,713 diturunkan di lingkungan yang secara mekanis berbeda
dari tempat ia diuji. Mencemari juga trial 41 (hedge_sim), 57–59 (biased_grid), dan
seluruh `ext_regime_test`.

### Cacat data 2 — `bars_btcusdt_m15.csv` tidak lengkap dan tidak seragam

| Tahun | Jam UTC yang hilang |
|---|---|
| 2018 | jam 0 |
| 2022, 2024 | **jam 0, 16–23** (9 jam/hari) |
| 2025 | lengkap |

Median **54 bar/hari** dari 96 yang seharusnya. **H-7 dihentikan sebelum selesai**
— menjalankannya akan menghasilkan angka optimistis sistematis dan membakar satu
trial atas hasil yang tidak sah.

### Klaim yang dikoreksi (bukan bug, tetapi salah)

**1. "Data uji H-6 tidak pernah menyentuh penemuan ambang" — SALAH.**
Diverifikasi: **33.935 dari 50.000 bar (67,9%)** jatuh di dalam jendela sampel H-5
(yang berakhir 2025-12-31). Periode yang benar-benar belum tersentuh hanya
2026-01-01 → 2026-09-04, yaitu **16.065 bar (0,68 tahun)**. Klaim "instrumen
berbeda" juga tidak akurat — XAUUSD ext dan XAUUSDm adalah emas spot yang sama,
hanya feed broker berbeda. H-6 tetap sah sebagai uji feed/biaya berbeda, tetapi
klaim independensinya jauh lebih lemah dari yang tertulis, dan H-8 serta Fase 5
mewarisi kelemahan itu.

**2. "Max DD turun monoton 27%→11%" — SALAH.** Isi `strength_filter_curve.csv`:

    0,000: 27,44   0,200: 24,51   0,400: 16,33   0,500: 17,87
    0,600: 17,87   0,713: 18,69   0,800: 13,40   0,900: 11,25

Tidak monoton, dan ambang terkunci 0,713 punya drawdown **lebih tinggi** (18,69%)
daripada tiga ambang di bawahnya. Klaim ini dipakai sebagai bukti mekanisme; ia
dicabut. P&L juga tidak "mendatar" — ia turun di 0,5 dan **jatuh 34%** setelah 0,8.

**3. Filter bukan penyaring — ia strategi berbeda.** Hanya **680 dari 1.498** trade
baseline yang ber-`strength ≥ 0,713` (45,4%), tetapi versi terfilter menghasilkan
**887** trade. Sebabnya `max_open_positions = 1`: menekan entry lemah membebaskan
slot sehingga entry lain yang tadinya terblokir jadi terjadi. Filter **membuang
sekaligus menciptakan** trade. Angka "59,2% lolos" bukan tingkat lolos dan tidak
sebanding dengan "40,0%" di H-5.

**4. Angka H-5 diatribusikan ke H-6.** Hierarki butir 2.1 menulis "H-6 menunjukkan
(−6.928 −5.636 −1.188 vs +6.982)". Angka itu milik **H-5**, dari XAUUSD eksternal,
**in-sample**, instrumen berbeda.

**5. Penghitungan trial menyimpang dari presedennya sendiri.** Kurva sensitivitas
H-6 menjalankan **8 backtest pada data uji**; hanya 2 yang dipra-registrasi.
Preseden proyek: `diagnose_intermarket` mencatat 25 dan `diagnose_us10y` mencatat
12 untuk pemindaian yang tidak mengadopsi apa pun — keduanya pada data **latih**,
lebih jauh dari keputusan. Menurut preseden itu kumulatif setelah H-6 adalah **73**
dan N di Fase 5 adalah **74**, sehingga E[maxSR] ≈ **2,406**. Arahnya: PSR yang
dilaporkan **optimistis**.

> **DITUTUP 2026-09-10 — dikoreksi, kumulatif 77 → 82, E[maxSR] = 2,4600.**
> Koreksinya **+6**, bukan +8: `reports/strength_filter_curve.csv` memuat 8 ambang,
> tetapi 0,0 (baseline) dan 0,713 (terkunci) sudah tercakup baris `cumulative` 67.
> Yang tak pernah tercatat adalah 6 sisanya — 0,2 / 0,4 / 0,5 / 0,6 / 0,8 / 0,9.
>
> Rekonsiliasi menemukan kesalahan **kedua yang arahnya berlawanan**: baris
> `diagnose_swing_structure.py` pada `cumulative` 73 dan 74 identik byte-per-byte
> (tanggal, deskripsi, dan notes sama persis). Itu satu skrip yang dijalankan dua
> kali, bukan dua konfigurasi — dikoreksi **−1**. Sebabnya di kode: `log_trial()`
> tidak punya penjaga idempotensi seperti `strength_filter_oos.py:247`, sehingga
> eksekusi ulang menaikkan ambang pembuktian tanpa mencoba apa pun yang baru.
> Penjaga sudah dipasang, dan kumulatif kini dibaca dari baris **terakhir** (bukan
> `max()`) agar sepakat dengan `deflated_sharpe.py:184` — `max()` akan mengabaikan
> baris koreksi bernilai negatif dan diam-diam membatalkan koreksi ini.
>
> Keduanya dicatat sebagai **baris baru** di `reports/trial_log.csv` (`n_configs`
> +6 dan −1), bukan dengan menyunting baris lama. Log audit yang bisa ditulis ulang
> bukan log audit; baris 73/74 sengaja dibiarkan pada tempatnya. Aritmetika sesudahnya
> diverifikasi konsisten: Σ`n_configs` = 82 = `cumulative` terakhir.
>
> Akibatnya pada klaim yang berdiri: ŜR terfilter 2,2668 kini **0,193 di bawah**
> ambang (sebelumnya 0,125 pada 68 trial). Fase 5 tetap **GAGAL**, dan jaraknya
> melebar — bukan menyempit.
>
> **LANJUTAN (audit 2026-09-13):** setelah rekonsiliasi itu, `prasyarat_bos_structure.py`
> (pra-registrasi H-9, 2026-09-11) diuji dan GAGAL → **+1** → kumulatif kini **83**.
> `expected_max_sharpe_bracket(82)=2,45997` (persis kutipan ↔ 2,46); pada N=83 bernilai
> **2,46434** — ambang naik lagi (δ≈0,0044). E[maxSR] yang terdokumentasi (2,46) tetap
> batas bawah aman; setiap trial baru selalu menaikkannya.

**6. Warmup tidak seragam.** H-5/H-6 memakai 3.300 bar; `walkforward.py` dan
`deflated_sharpe.py` memakai 60. H-8 sebanding dengan v0.15 (klaimnya benar) tetapi
**tidak** sebanding dengan H-6. Ditambah, H-6 berjalan dengan Jalur A inert
(`calendar` kosong) sementara H-8/Fase 5 memakai Jalur A penuh.

### Yang dinyatakan BERSIH oleh audit

- **Tidak ada bug look-ahead baru** di jalur kode inti. Perbaikan v0.10 (waktu tutup
  HTF), v0.11 (`RiskState` diputar), dan H-5 (pencocokan mundur satu bar) semuanya
  masih benar dan diverifikasi ulang.
- `backtest/engine.py`, `bot/quant/view.py`, `backtest/oos_data.py`, seluruh
  `bot/news/*`, dan `scope_interaction.rezim_d1` bersih.
- H-6 menerapkan ketiga kriteria persis seperti dikunci. H-4 versi terkoreksi sah.
  H-2/H-3 menerapkan ambang persis. Aritmetika `trial_log.csv` konsisten 1–68.
- Satu konfound H-5 yang tidak terpikirkan sebelumnya diuji dan **tidak terbukti**:
  apakah `strength` punya tren waktu yang mencemari basis dolar. Spearman
  strength-vs-waktu = **−0,0002 (p = 0,95)**. Basis H-5 sah.

### Pelajaran

Audit ini menemukan hal-hal yang **tidak ditemukan sendiri** meski kode diperiksa
berulang kali dalam sesi yang sama. Pembagian dua agen dengan remit berbeda bekerja
seperti dirancang: agen kebocoran menemukan cacat data, agen validitas menemukan
kesalahan metodologi — **nol tumpang tindih di temuan berat**.

Yang paling layak diingat: **seluruh koreksi bergerak melawan klaim sebelumnya.**
Tidak satu pun menguntungkan. Itu pola khas bias yang tidak disadari — bukan
kebohongan, melainkan kecenderungan berhenti memeriksa saat angkanya sudah terlihat
mendukung.

---
**Tanggal:** 2026-09-05 · **Revisi terakhir:** 2026-09-06
**Instrumen:** XAUUSDm — instrumen **pertama**, bukan satu-satunya yang direncanakan (§10 butir 3)
**Timeframe:** M15 · **Platform:** MetaTrader 5 (Python)

---

## Tentang Dokumen Ini

Dokumen ini adalah **kontrak metodologi**, bukan dokumentasi. Ia ditulis **sebelum** ada kode dan
sebelum ada hasil backtest, dengan satu tujuan utama: **menetapkan kriteria sukses sebelum kita
melihat hasilnya**, sehingga standar tidak bisa digeser diam-diam saat backtest mengecewakan.

Aturan mainnya: setiap angka yang belum diverifikasi ditandai `[BELUM DIVERIFIKASI]`. Setiap
revisi karena temuan data harus dicatat di riwayat revisi di bagian akhir, beserta alasannya.
Menggeser kriteria go/no-go setelah melihat hasil adalah pelanggaran terhadap dokumen ini.

---

## 1. Tesis Strategi

### 1.1 Hipotesis

> Pada horizon beberapa jam hingga beberapa hari, harga XAUUSD dipengaruhi secara sistematis oleh
> **kejutan data makro AS** yang mengubah ekspektasi real yield, dan oleh **posisi spekulatif yang
> ekstrem**. Sinyal tren teknikal pada M15 menangkap kelanjutan momentum setelah repricing tersebut.
>
> **Klaim yang diuji:** menggabungkan arah tren teknikal dengan bias fundamental menghasilkan
> risk-adjusted return yang lebih baik dibanding tren teknikal saja — karena bias fundamental
> menyaring sinyal tren yang berlawanan dengan arah repricing makro.

Ini dirumuskan mengikuti tuntutan PDF #1 bahwa hipotesis harus **spesifik dan testable**, bukan
pernyataan umum seperti "emas naik saat krisis".

### 1.2 Kenapa XAUUSD

Emas dipilih justru karena penggerak fundamentalnya jelas dan terukur: real yield AS, ekspektasi
kebijakan Fed, kekuatan USD, dan arus safe haven. Ini membuat lapis fundamental punya dasar
ekonomi yang bisa dipertanggungjawabkan — bukan sekadar mencari korelasi.

Konsekuensinya juga harus diterima: spread XAUUSD jauh lebih lebar daripada pasangan forex mayor,
dan biaya ini menghukum kesalahan desain lebih keras.

### 1.3 Kriteria falsifikasi

Hipotesis ini **ditolak** bila, pada data out-of-sample:

- Sintesis (`gate`) tidak mengungguli baseline teknikal-saja pada Sharpe **dan** max drawdown, atau
- Mayoritas `β_event` tidak signifikan secara statistik (`|t| < 2`), yang berarti kejutan makro
  tidak punya pengaruh terukur pada XAUUSD dalam periode uji

Bila ditolak, buku putih ini direvisi dan desainnya diubah — bukan kriterianya yang dilonggarkan.

---

## 2. Landasan Kuantitatif & Rujukan

### 2.1 Teknik yang diadopsi dari ketiga PDF

| Teknik | Sumber | Penerapan di sini |
|---|---|---|
| Arsitektur Data Adapter → Strategy Engine → ORS, risk check di lapis ORS | PDF #1 Bab 4 | Menjadi `quant/` + `synthesis.py` + `risk.py` + `order_manager.py` |
| Proses 6 langkah (hipotesis → formalisasi → backtest → paper → live → riset) | PDF #1 Bab 9 | Menjadi Fase 0–6 di bagian 9 |
| Trend following: EMA crossover, ADX sebagai filter rezim | PDF #1 Bab 10, PDF #2 (ADX sebagai fitur) | Jalur B |
| Sharpe > 2 sebelum biaya = indikasi overfitting | PDF #1 | Ambang kecurigaan di protokol validasi |
| Out-of-sample 20–30%, disentuh sekali saja | PDF #1 | Protokol validasi |
| Walk-forward testing | PDF #1, PDF #2 | Protokol validasi |
| Look-ahead bias, survivorship bias, point-in-time data | PDF #1, PDF #2 | Aturan arsitektur #4 & #5 |
| Position sizing: fixed fractional, Kelly, volatility-adjusted | PDF #1 | Dipilih **fixed fractional**; alasan di 7.1 |
| Daily loss limit & kill switch | PDF #1 | `risk.py` |
| "Automated ≠ unattended" — logging & monitoring wajib | PDF #1 | `journal.py`, watchdog |
| Cek stationarity via ADF (p ≤ 0,05) | PDF #2 | Diterapkan pada fitur turunan, bukan harga mentah |
| Buang fitur dengan korelasi berpasangan > 0,7 | PDF #2 | Seleksi driver di Jalur A |
| `shuffle=False` pada split time series | PDF #2 | Wajib di seluruh validasi |
| Jangan pakai accuracy sebagai metrik tunggal | PDF #2 | Metrik evaluasi di 8.3 |
| Surprise/sentiment sebagai fitur, bobot ditentukan data | PDF #2 Bab 20 | Prinsip inti Jalur A |
| Kriteria retraining berbasis threshold | PDF #2 | Kriteria peninjauan ulang di 9.7 |
| pandas/NumPy untuk manipulasi data | PDF #3 Bab 10–11 | Seluruh data layer |

### 2.2 Di mana kita **menyimpang** dari PDF, dan alasannya

Bagian ini sama pentingnya dengan yang di atas. Menyimpang tanpa alasan tertulis adalah bagaimana
proyek kehilangan disiplinnya.

**a. Biaya transaksi dimodelkan penuh sejak hari pertama.**
PDF #2 secara eksplisit mengabaikan komisi, spread, dan slippage di **semua** contoh backtest-nya.
Itu simplifikasi pedagogis. PDF #1 justru menyebut mengabaikan biaya sebagai kegagalan retail
paling umum. Untuk XAUUSD dengan spread lebar, mengikuti PDF #2 di sini akan menghasilkan backtest
yang menyesatkan. **Kita ikut PDF #1.**

**b. Instrumen berbeda: CFD emas, bukan saham.**
Ketiga PDF berbasis ekuitas. Konsekuensi yang harus ditambahkan sendiri:
- Asimetri bid/ask — SL short diuji terhadap **ask**, long terhadap **bid**
- Swap/rollover menginap, yang berbeda arah untuk long dan short
- Leverage sebagai pengganda risiko
- Gap akhir pekan yang bisa melompati SL
- Tidak ada survivorship bias (instrumen tunggal), tapi ada risiko perubahan spesifikasi kontrak broker

**c. News/fundamental ikut menentukan arah.**
PDF #1 menempatkan alternative-data sebagai *keluarga strategi terpisah*. Kita menggabungkannya
dengan trend following dalam satu keputusan. Ini keputusan desain yang diambil sadar, dan justru
karena itu kontribusinya harus **diukur** (bagian 8.4), bukan diasumsikan.

**d. Pencatatan jumlah trial untuk deflated Sharpe.**
Tidak dibahas di ketiga PDF. Ditambahkan karena tanpa mencatat berapa banyak konfigurasi yang
diuji, Sharpe terbaik tidak bisa dibedakan dari keberuntungan (lihat 8.2).

**e. Rekayasa perangkat lunak untuk sistem live.**
PDF #3 tidak membahas OOP, `logging`, exception handling produksi, threading, maupun timezone —
padahal semuanya tulang punggung bot yang harus hidup berminggu-minggu tanpa pengawasan.
Ditambahkan dari luar ketiga referensi.

**f. Sentimen NLP headline ditunda.**
PDF #2 Bab 20 mengajarkan sentiment scoring dari teks. Kita menundanya — alasan di bagian 10.

---

## 3. Arsitektur Keputusan

Dua jalur analisis **independen**, disintesis di satu titik.

```
JALUR A — NEWS & FUNDAMENTAL          JALUR B — KUANTITATIF/TEKNIKAL
Kalender ekonomi (surprise)            XAUUSD M15 bars
COT CFTC (posisi spekulan)             EMA 20/50, ADX, ATR
Intermarket (DXY, US10Y)               Filter tren H4 EMA200
        │                                      │
        ▼                                      ▼
  FundamentalView                        TechnicalView
  {bias, confidence, drivers}            {direction, strength, components}
        │                                      │
        └──────────────┬───────────────────────┘
                       ▼
                  SYNTHESIS  ──> Decision {direction, rationale}
                       ▼
              Filters — news blackout, spread, jam, rezim ATR
                       ▼
                  Risk ──> Order
```

**Aturan yang menjaga pemisahan tetap nyata:**

1. Paket `news/` dan `quant/` **tidak boleh saling impor**. Ditegakkan lewat unit test, bukan
   sekadar konvensi. Satu-satunya titik temu adalah `synthesis.py`.
2. `news/`, `quant/`, dan `synthesis.py` adalah **fungsi murni** — tidak menyentuh API MT5. Inilah
   yang membuat kode identik berjalan di backtest, demo, dan live.
3. **Semua order lewat `risk.py`.** Tidak ada jalur pintas ke `order_send()`.
4. Sinyal selalu dari **bar tertutup** (`.shift(1)`).
5. Data fundamental dipakai dengan **timestamp rilis**, bukan timestamp periode datanya. Ini sumber
   look-ahead bias paling halus dalam desain ini — data CPI bulan Januari baru boleh dipakai pada
   tanggal rilisnya di Februari.

**Kenapa dipisah:** karena tiap jalur bisa dibacktest sendiri, kontribusi masing-masing menjadi
terukur. Ini yang mengubah pertanyaan "berapa persen peran news" dari tebakan menjadi hasil
pengukuran.

---

## 4. Spesifikasi Jalur A — News & Fundamental

Output: `FundamentalView {bias ∈ [−1,+1], confidence ∈ [0,1], drivers, as_of}`

### 4.1 Komponen A — Kejutan makro

Sumber: kalender ekonomi MT5, diekspor ke CSV lewat script MQL5 (`CalendarValueHistory()`), karena
**paket Python `MetaTrader5` tidak mengekspos kalender**. Kalender MT5 menyimpan actual, forecast,
previous, dan importance secara historis — inilah yang menyelesaikan masalah arsip point-in-time.

Normalisasi kejutan per jenis event:

```
z_i = (actual − forecast) / rolling_std(actual − forecast, N rilis terakhir event tsb)
```

Arah dan kekuatan pengaruh **diestimasi dari data**, lewat regresi event-study per jenis event:

```
r_XAUUSD[t → t+h] = α + β_event · z_i + ε
```

Ini poin metodologis terpenting di seluruh dokumen: **tanda `β` tidak boleh dihardcode.** Asumsi
umum "CPI panas → emas turun" tidak selalu berlaku, karena emas juga berperan sebagai lindung nilai
inflasi. Biarkan data yang menentukan. Event dengan `|t-stat| < 2` dibuang dari perhitungan.

Peluruhan pengaruh terhadap waktu:

```
bias_A(t) = tanh( Σ_i  β_event_i · z_i · exp(−λ (t − t_i)) )
```

### 4.2 Komponen B — Sentimen/posisi pasar

Sumber: laporan **COT CFTC** (posisi bersih non-commercial pada emas, mingguan, gratis, arsip
panjang). Diukur sebagai *COT index* — persentil posisi bersih terhadap jendela 3 tahun.

Posisi ekstrem secara tradisional dibaca sebagai kontra-indikator, tetapi seperti Komponen A,
**arah efeknya diukur, tidak diasumsikan**.

Karena COT mingguan dan strategi berjalan di M15, komponen ini diperlakukan sebagai **bias rezim
jangka panjang**, bukan pemicu entry.

### 4.3 Komponen C — Rezim intermarket

*Direvisi v0.7. Spesifikasi lama ("tren DXY dan US10Y bila simbolnya tersedia") terlalu longgar
untuk diimplementasikan — ia tidak menyebutkan bagaimana "tren" diukur maupun bagaimana arahnya
ditentukan.*

**Sumber.** DXY saja (`DXYm` di broker ini). US10Y **tidak mungkin**: broker ini tidak punya satu
pun simbol obligasi atau yield (0 dari 356, diverifikasi 2026-09-05). Ini kompromi yang diakui,
bukan pilihan pertama — emas berkorelasi negatif dengan *real yield*, dan DXY hanya proksi
sebagiannya. Dasar ekonomisnya tetap ada: emas dihargakan dalam dolar, jadi dolar kuat menekan
harga emas.

**Peran struktural.** Komponen A hidup hanya di sekitar rilis dan meluruh dalam hitungan hari;
Komponen B mingguan. Keduanya *sporadis*. Komponen C berdenyut di **setiap bar M15**, sehingga ia
satu-satunya komponen Jalur A yang bisa membuat `confidence` tidak nol di antara rilis. Tanpa
komponen kontinu, mode `gate` merosot menjadi identik dengan `veto_only` di hampir seluruh bar —
yang memang terjadi pada backtest v0.6.

**Pengukuran rezim.** Skor rezim dolar adalah z-score posisi harga DXY terhadap rerata bergeraknya
sendiri, dinormalisasi volatilitas periode yang sama, lalu dipangkas ke rentang −1..+1:

```
z(t)    = (close_DXY(t) − mean_N(t)) / std_N(t)
skor(t) = clip(z(t), −k, +k) / k          dengan N = 96 bar (24 jam), k = z_clip = 3
```

Normalisasi volatilitas wajib: tanpanya, satu pekan bergejolak akan mendominasi seluruh kontribusi
komponen ini. Skor selalu digeser satu bar (`.shift(1)`) — bar DXY berlabel `T` baru selesai pada
`T+15` menit, jadi nilainya tidak boleh dipakai untuk keputusan pada `T` (aturan arsitektur #4).

**Arah.** Sama seperti Komponen A, **tanda tidak dihardcode.** Arah hubungan diestimasi lewat OLS
pada data latih:

```
r_XAUUSD[t → t+h] = α + β_dxy · skor(t) + ε          dengan h = 16 bar (4 jam)
```

Hanya **tanda** `β_dxy` yang dipakai; besarnya tidak. Besar `β_dxy` tidak sebanding dengan `β_event`
Komponen A — regresornya beda satuan dan beda horizon — sehingga memakainya sebagai bobot berarti
membandingkan dua hal yang tidak setara. Besaran bias sepenuhnya dari skor rezim yang sudah
ternormalisasi:

```
bias_C(t) = sign(β_dxy) · skor(t)
```

**Sampel tidak bertumpang tindih.** Observasi diambil satu tiap `h` bar. Jendela return yang
bertumpang tindih membuat residu berkorelasi kuat dan menggelembungkan t-stat — resep klasik
menemukan hubungan yang tidak ada, terutama dengan regresor persisten seperti skor rolling. Ini
memangkas jumlah observasi drastis, dan itu memang harganya.

**Ambang bukti.** `|t| ≥ 2`, disamakan dengan `min_beta_tstat` Komponen A: satu standar bukti untuk
seluruh Jalur A. Bila tidak lolos, komponen ini **menonaktifkan dirinya sendiri** — `bias_C` menjadi
NaN dan `build_fundamental_view` memperlakukannya sebagai tidak tersedia.

**Status empiris (2026-09-06): TIDAK LOLOS.** Pada data latih (35.000 bar M15, Jul 2024 – Jan 2026),
`β_dxy = −0,000298`, `t = −1,38`, n = 2.031. Tandanya benar secara ekonomis (dolar kuat → emas
turun) tetapi buktinya tidak cukup. Pemindaian diagnostik 5 window × 5 horizon (`scripts/
diagnose_intermarket.py`) menghasilkan **0 dari 25 sel** yang lolos bahkan ambang naif `|t| ≥ 2`,
dengan `|t|` terbesar 1,90 — sementara ambang setara setelah koreksi Bonferroni untuk 25 uji adalah
`|t| ≥ 3,09`. Lebih menentukan lagi: **tanda `β` tidak konsisten** antar sel (36% negatif pada
horizon pendek, 64% positif pada horizon panjang). Hubungan yang nyata tidak berganti tanda saat
horizonnya digeser; yang berganti tanda adalah derau.

Kodenya tetap ada dan teruji, dan gerbangnya bekerja: komponen ini gugur sendiri tanpa perlu
intervensi. Ke-25 sel diagnostik dicatat sebagai trial di `reports/trial_log.csv` untuk perhitungan
deflated Sharpe. **Tidak ada sel yang diadopsi** — memilih `|t|` terbesar dari 25 percobaan lalu
memperlakukannya sebagai hipotesis tunggal adalah p-hacking.

### 4.4 Penggabungan & confidence

```
bias = tanh( (a·bias_A + b·bias_B + c·bias_C) / bias_scale )
```

Bobot `a`, `b`, `c` ditentukan lewat walk-forward, **tidak ditebak**. Selama belum dikalibrasi
(`w_macro`/`w_cot`/`w_intermarket` = `BELUM_DIVERIFIKASI`), komponen yang tersedia **dibagi rata**.
Ini pilihan sadar: tanpa kalibrasi, memberi bobot tak seimbang berarti menebak.

**Confidence.** Dua faktor dikalikan:

```
confidence = availability × freshness
```

`availability` menjumlahkan bobot ketersediaan tiap komponen yang benar-benar hidup pada bar itu.
Bobot ini **dibagi rata (⅓ masing-masing)** dengan alasan yang sama seperti bobot penggabungan di
atas — prinsipnya satu, penerapannya harus konsisten.

> *Direvisi v0.7.* Sebelumnya bobot ini dihardcode 0,5 / 0,3 / 0,2 di `bot/news/view.py`. Angka itu
> tebakan yang tidak pernah diuji, dan akibatnya struktural: Komponen C sendirian menghasilkan
> `availability = 0,2`, yang bahkan sebelum dikalikan `freshness` masih di bawah
> `decision.min_fund_confidence = 0,25`. Artinya komponen kontinu satu-satunya di Jalur A **secara
> matematis tidak pernah bisa berdiri sendiri** — cacat desain, bukan temuan pasar.

`freshness` turun bila CSV kalender basi atau COT terlambat rilis. Penalti "tidak ada rilis makro
terkini" (× 0,6) sekarang hanya berlaku bila **tidak ada** komponen kontinu yang hidup.

> *Direvisi v0.7.* Sebelumnya penalti itu berlaku tanpa syarat, sehingga absennya makro dihukum dua
> kali: sekali lewat `availability` yang memang sudah tidak menghitung bobot makro, sekali lagi
> lewat `freshness`. Bila Komponen C hidup, pandangan ini punya dasar yang segar di setiap bar, jadi
> tidak ada alasan menghukumnya karena rilis makro sedang sepi.

`confidence` rendah membuat sintesis lebih bersandar ke Jalur B — lebih baik daripada memakai data
usang seolah masih valid. Di bawah `min_fund_confidence`, `effective_bias` dipaksa nol dan `gate`
merosot menjadi `veto_only`.

---

## 5. Spesifikasi Jalur B — Kuantitatif/Teknikal

Output: `TechnicalView {direction ∈ {−1,0,+1}, strength ∈ [0,1], components, as_of}`

| Elemen | Spesifikasi | Nilai awal |
|---|---|---|
| Sinyal tren | EMA fast × EMA slow pada M15 | 20 / 50 |
| Filter tren HTF | Harga relatif terhadap EMA pada H4 | EMA 200 |
| Filter rezim | ADX minimum — di bawah ini pasar dianggap ranging | ADX(14) > 20 |
| Volatilitas | ATR untuk penentuan SL dan filter rezim | ATR(14) |

*Ditulis lengkap v0.7 — sebelumnya hanya tabel di atas, sehingga urutan penerapan filter dan
definisi `strength` tidak terdokumentasi.*

**Urutan keputusan** (`bot/quant/view.py`, dijalankan pada bar TERTUTUP terakhir):

1. **Arah mentah** dari perpotongan EMA: `ema_fast > ema_slow` → kandidat LONG, sebaliknya SHORT.
   Tidak ada keadaan "netral" di tahap ini — netral datang dari filter, bukan dari sinyal.
2. **Filter rezim ADX.** `ADX(14) < 20` → `FLAT`, dengan `blocked_by = "adx"`. Ini filter pertama
   karena pertanyaan "apakah ada tren sama sekali" mendahului pertanyaan "tren ke arah mana".
   Strategi ini strategi tren; pada pasar ranging ia harus diam, bukan menebak.
3. **Filter tren H4.** Bila arah mentah berlawanan dengan posisi harga H4 terhadap EMA 200-nya →
   `FLAT`, dengan `blocked_by = "htf"`. Tidak melawan tren jangka lebih panjang.
4. **Strength** hanya dihitung bila arah lolos kedua filter:

```
strength = clip( |ema_fast − ema_slow| / ATR(14) / strength_atr_span , 0, 1 )
```

Normalisasi ATR membuat `strength` sebanding antar rezim volatilitas — jarak EMA $3 berarti sangat
berbeda saat ATR $2 dibanding saat ATR $12. Saat `FLAT`, `strength = 0`: tidak ada sinyal, tidak ada
kekuatan. `strength_atr_span = 1,5` adalah jarak yang dianggap kekuatan penuh.

**Semua indikator memakai perataan Wilder** (`bot/quant/indicators.py`), bukan SMA — ini yang membuat
ADX dan ATR di sini cocok dengan definisi bakunya, dan yang membuat `max_lookback_bars = 1500` di
mesin backtest aman: bobot meluruh eksponensial, sehingga riwayat terpotong menghasilkan angka yang
identik sampai presisi 1e-9 (ada tesnya).

Semua nilai di atas adalah **titik awal, bukan hasil optimasi**. Angka EMA 20/50 dan ADX 20 adalah
konvensi umum — PDF #1 sendiri mengingatkan bahwa ambang indikator seperti RSI 70/30 bergantung
konteks dan bukan aturan tetap. Belum satu pun dari angka ini pernah dicari lewat optimasi, dan itu
disengaja sampai Fase 4: setiap parameter yang dioptimasi menambah trial yang harus dibayar di
deflated Sharpe.

**Status empiris (angka v0.10, setelah perbaikan look-ahead).** Jalur B tetap satu-satunya jalur
yang menunjukkan sesuatu out-of-sample, tetapi jauh lebih lemah daripada yang tercatat sampai v0.9:
`veto_only` menghasilkan Sharpe **2,11** dengan p = **0,011** pada periode uji Jan–Sep 2026
(sebelumnya tercatat 3,30 / p = 0,0001 — angka itu tercemar look-ahead bar HTF), sementara
beli-dan-tahan −5,1%. Pada SELURUH periode M15 tanpa split, edge-nya bahkan tidak signifikan
(Sharpe 0,62, p = 0,12), dan versi H4 dari logika yang sama rugi di setiap tahun pasar menyamping.
Lihat bagian 11 (riwayat revisi v0.10) untuk tabel lengkapnya dan untuk daftar alasan mengapa
angka ini **tetap belum** lampu hijau.

---

## 6. Aturan Sintesis

Tiga mode, dipilih lewat config, semuanya diuji pada data yang sama:

| Mode | Perilaku | Parameter tambahan |
|---|---|---|
| `veto_only` | Teknikal saja + news blackout. **Baseline.** | 0 |
| `gate` | `bias > +θ` → hanya long diizinkan; `bias < −θ` → hanya short; di antaranya → keduanya | 1 (`θ`) |
| `weighted` | `skor = w_t·direction·strength + w_f·bias`; entry bila `|skor| > threshold` | 2+ |

**`gate` adalah default.** Alasannya bukan estetika melainkan statistik: ia hanya menambah satu
parameter bebas, sementara `weighted` menambah dua atau lebih. Setiap parameter tambahan
melipatgandakan ruang pencarian dan menaikkan Sharpe yang bisa dicapai murni karena keberuntungan
(lihat 8.2).

Setiap `Decision` membawa `rationale` — jejak audit berisi apa yang dikatakan kedua jalur saat itu.
Ini masuk ke trade journal, sehingga saat evaluasi, penyebab kerugian bisa ditelusuri ke jalur mana.

---

## 7. Manajemen Risiko

### 7.1 Position sizing

Dipilih **fixed fractional**, bukan Kelly. PDF #1 menyebut ketiganya (fixed fractional, Kelly,
volatility-adjusted), tetapi Kelly membutuhkan estimasi probabilitas menang dan payoff yang akurat —
estimasi yang pada sampel kecil justru sangat tidak stabil dan cenderung menghasilkan sizing
berlebihan. Fixed fractional lebih konservatif dan lebih mudah diverifikasi lewat unit test.

```
lot = (equity × risk_pct) / (SL_points × point_value)
```
lalu dibulatkan ke `volume_step` dan diklem ke `volume_min` / `volume_max` dari `symbol_info()`.

### 7.2 Parameter awal

| Parameter | Nilai awal | Catatan |
|---|---|---|
| Risiko per trade | 0,5% equity | Konservatif untuk fase awal |
| SL | 2,0 × ATR(14) | Selalu dikirim ke server, tidak pernah hanya di logika bot |
| TP | 2R | |
| Maks posisi bersamaan | 1 | Instrumen tunggal, hindari eksposur berlipat |
| Daily loss limit | 2,5% | Dikalibrasi Monte Carlo (lihat 7.2.1). Trading berhenti sampai hari berikutnya |
| Kill switch drawdown | 16,0% | Dikalibrasi ulang dua kali (lihat 7.2.1): v0.10 setelah perbaikan look-ahead, v0.11 setelah dasarnya diubah ke `max(max-DD nyata, p99 MC)`. Bot berhenti total, perlu intervensi manual |
| Hard lot cap | 0,10 | Pengaman terakhir terhadap bug sizing |
| Flat sebelum weekend | Ya | Emas rentan gap akhir pekan |
| Max spread | 0,26 point | Dikalibrasi dari p95 spread nyata XAUUSDm, 50.000 tick (2026-09-05) |

#### 7.2.1 Kalibrasi limit kerugian (2026-09-06, dihitung ulang di v0.10 dan v0.11)

> **Angka di bagian ini sudah diperbarui dua kali.** Kalibrasi pertama (v0.9) memakai kurva ekuitas
> yang tercemar look-ahead bar HTF — drawdown-nya terlalu kecil, sehingga kill switch keluar
> terlalu ketat di 12,5%. Perbaikan bug (v0.10) menaikkannya ke 14,5%; itu perubahan **data**,
> metodologinya sama. Perbaikan kedua (v0.11) mengubah **metodologinya**: dasar kill switch bukan
> lagi p99 Monte Carlo saja melainkan `max(max-DD jalan nyata, p99 MC)`, sehingga nilainya menjadi
> **16,0%**. Limit harian tetap **2,5%** di ketiga versi. Tabel di bawah memuat angka terakhir.

Versi sebelumnya menuliskan `daily_loss_limit = 2%` dan `kill_switch = 10%` sebagai nilai
**sementara**, dengan catatan bahwa nilai finalnya harus datang dari persentil ke-95 max drawdown
Monte Carlo (bagian 8.5). `scripts/calibrate_risk_limits.py` menurunkannya; rinciannya di
`reports/risk_calibration.csv`. Lima keputusan metodologis membentuk hasilnya.

**Pertama, kedua limit menjawab pertanyaan berbeda, jadi persentilnya berbeda.** Catatan versi
lama menyebut "persentil ke-95" untuk keduanya, dan itu terlalu kasar. Kill switch adalah gerbang
*"ada yang rusak"* — ia tidak boleh menyala pada jalannya strategi yang sehat, sehingga dipakai
**persentil ke-99** distribusi max-drawdown Monte Carlo (≈1% jalan sehat kena false stop). Limit
harian adalah *circuit breaker* — ia memang dirancang menyala sesekali, sehingga dipakai
**persentil ke-95** distribusi kerugian harian (≈1 kali sebulan). Memakai p95 untuk kill switch
akan menghentikan bot total pada 1 dari 20 jalan yang sepenuhnya normal.

**Kedua, limit harian tidak bisa diturunkan dari distribusi drawdown seluruh periode.** Keduanya
punya satuan waktu berbeda; mengambil p95 max-drawdown 8 bulan lalu memakainya sebagai batas satu
hari adalah kesalahan kategori. Distribusi hariannya dibangun sendiri dari kurva ekuitas, memakai
definisi yang sama persis dengan `RiskState.daily_loss_pct` (titik terburuk dalam hari, terhadap
penutup hari sebelumnya) — `backtest/monte_carlo.py::daily_loss_pct_series`.

**Ketiga, backtest kalibrasi dijalankan dengan limit dimatikan.** Kalau limit lama tetap aktif, ia
sudah memotong ekor distribusi yang justru sedang diukur. Circuit breaker harus dikalibrasi
terhadap proses yang belum direm. Keputusan ini terbukti bukan formalitas: setelah perbaikan
look-ahead, max drawdown periode uji naik ke 15,15% — di atas kill switch lama 12,5% maupun angka
sementara 10%. Kalau kalibrasi dijalankan dengan limit menyala, ekor yang sedang diukur justru
dipotong oleh limit yang sedang dikalibrasi, dan hasilnya akan membenarkan dirinya sendiri.

**Keempat, kill switch tidak boleh lebih rendah dari drawdown yang benar-benar terjadi.**
*(ditambahkan v0.11)* Persentil Monte Carlo saja ternyata meremehkannya secara sistematis, dan
alasannya struktural: `resample_drawdown_pct` mengacak **urutan** trade, sedangkan drawdown
diciptakan justru oleh urutan itu — rentetan rugi berturut-turut. Mengacak urutan membongkar
rentetan tersebut, jadi distribusi hasil resampling lebih jinak daripada jalan aslinya. Buktinya
ada di angka proyek ini sendiri: p99 dari 10.000 resample adalah **13,73%**, padahal jalan tunggal
yang di-resample itu mencatat **15,15%**. Kill switch 14,5% yang diturunkan dari p99 karenanya
menyala pada data yang dipakai menurunkannya — dan gerbang yang menyala pada jalan sehat bukan
lagi gerbang "ada yang rusak", melainkan bagian dari strategi. Dasarnya kini `max(max-DD jalan
nyata, p99 MC)`, dan pada data ini yang mengikat adalah max-DD nyata.

**Kelima, ditambah kelonggaran floating loss.** Kurva ekuitas backtest hanya bergerak saat posisi
ditutup, sedangkan `RiskState.daily_loss_pct` di live memakai ekuitas akun yang sudah termasuk
posisi mengambang. Dengan `max_open_positions = 1` dan SL selalu terpasang di server, floating loss
maksimum yang bisa menggantung persis `risk_per_trade_pct`. Kelonggaran itu **dihitung dari config**
(`risk_per_trade_pct × max_open_positions = 0,50%`), bukan angka bulat pilihan tangan, supaya ikut
bergerak kalau parameter risikonya berubah.

Hasilnya, dari mode yang berhak live saja (`veto_only` dan `gate`; `weighted` masih terkunci
`weights_calibrated=False`, `fundamental_only` murni diagnostik):

| Besaran | veto_only | gate | Dipakai |
|---|---|---|---|
| **Max DD backtest tunggal** | **15,15%** | 15,14% | + 0,50% → **16,0%** (mengikat) |
| Max DD Monte Carlo p95 | 11,09% | 11,04% | — |
| Max DD Monte Carlo p99 | 13,73% | 13,58% | — (di bawah max-DD nyata) |
| Kerugian harian terburuk | 1,88% | 1,88% | — |
| Kerugian harian p95 (batas atas CI bootstrap) | **1,73%** | 1,72% | + 0,50% → **2,5%** |

(Angka v0.9, sebelum perbaikan look-ahead, sebagai pembanding: max DD tunggal 6,39%, p99 Monte
Carlo 11,81% → kill switch 12,5%. Selisih itulah ukuran seberapa jauh look-ahead memperhalus
kurva ekuitas.)

Diambil mode **terburuk**, bukan rata-rata: limit harus menahan mode mana pun yang benar-benar
dijalankan. Persentil harian dilaporkan sebagai batas atas selang kepercayaan 95% hasil bootstrap
(10.000 resample) karena persentil dari ~146 hari punya galat sampling yang tidak kecil; memakai
estimasi titik telanjang akan memasang circuit breaker terlalu ketat kalau sampelnya kebetulan
jinak. Pembulatan ke kelipatan 0,5% ke atas — dua desimal pada limit risiko adalah ketelitian semu.

Perhatikan arah perubahannya: kedua limit menjadi **lebih longgar**, bukan lebih ketat. Angka
sementara 2%/10% ternyata lebih ketat daripada yang didukung data, artinya ia akan memotong
jalannya strategi yang masih normal.

**Kill switch 16,0% pun belum tentu cukup longgar.** Angka itu diturunkan dari potongan **uji**
selebar 0,62 tahun. Pada **seluruh** periode M15 (2,11 tahun), max drawdown tanpa limit adalah
**28,94%** — hampir dua kali lipatnya. Artinya kill switch ini tetap akan menyala kalau bot
dijalankan sepanjang riwayat yang tersedia. Itu **temuan tentang profil risiko strateginya**, bukan
alasan menaikkan limit lagi sampai berhenti mengganggu; menaikkan kill switch sampai ia tidak
pernah menyala sama saja dengan tidak memilikinya. Jalan keluar yang benar adalah menurunkan
`risk_per_trade_pct` — pada sizing fixed-fractional, drawdown turun kira-kira sebanding dengannya,
begitu pula returnnya. Itu keputusan selera risiko yang **belum diambil** dan sengaja tidak diambil
sepihak di sini.

**Yang tidak selesai dengan kalibrasi ini.** Distribusi harian hanya dari ~145 hari aktif (0,62
tahun) — cukup untuk p95, tidak cukup untuk p99 harian. Dan seluruh data M15 broker ini hanya
mencakup satu fase bull emas, sehingga drawdown di rezim sideways/turun belum pernah terlihat:
angka ini batas bawah dari yang seharusnya, bukan angka final selamanya. Uji H4 lintas rezim
(v0.10) memberi alasan konkret untuk tidak menganggapnya final: pada tahun-tahun menyamping,
drawdown terburuk versi H4 hampir dua kali lipat tahun-tahun naik (10,76% vs 7,05%). Keduanya
wajib dihitung ulang setelah walk-forward Fase 4 dan setelah data rezim lain tersedia.

**Kalibrasi ini tidak membuka pintu live.** Sebelum perubahan ini, satu-satunya penahan di
`CONFIG.unverified()` selain kalibrasi spread adalah `risk.limits_calibrated`; menyetelnya ke
`True` akan mengosongkan daftar itu dan membuka live — padahal yang selesai hanyalah penetapan
limit kerugian, bukan pembuktian edge. Karena itu `ValidationConfig` ditambahkan ke `bot/config.py`
dengan tiga gerbang eksplisit: `walkforward_passed` (Fase 4), `deflated_sharpe_passed` (Fase 5),
dan `forward_test_days ≥ 30` (Fase 6). Ketiganya `False`/0, jadi live tetap terkunci.
`tests/test_config_gates.py` menjaga invarian itu: mengalibrasi satu parameter tidak boleh pernah
menjadi cara tidak sengaja membuka live.

#### 7.2.2 Limit risiko adalah *overlay operasional*, bukan bagian dari sinyal *(ditambahkan v0.11)*

Dua temuan yang muncul bersamaan memaksa pemisahan ini, dan keduanya layak dicatat sebagai
kesalahan yang pernah kita buat.

**Temuan pertama: seluruh limit risiko ternyata kode mati di backtest.** `plan_order` memanggil
`state.rolled_to(now, equity).with_equity(equity)`, tetapi salinan hasil pemutaran itu bersifat
lokal dan dibuang begitu fungsinya selesai. `state` milik `backtest/engine.py` sendiri hanya pernah
berubah pada `open_positions`. Akibatnya `peak_equity` tetap bernilai modal awal selamanya dan
`equity_at_day_start` tidak pernah maju: drawdown selalu diukur dari **modal awal**, bukan dari
puncak berjalan, dan "hari" tidak pernah benar-benar berganti. Kill switch dan limit harian karena
itu tidak pernah menyala satu kali pun di backtest mana pun yang pernah kita jalankan. **Setiap
angka sebelum v0.11 menggambarkan strategi tanpa rem, padahal live memakainya** — pelanggaran
langsung terhadap janji "kode identik berjalan di backtest, demo, dan live". Perbaikannya satu
baris di `backtest/engine.py` (state diputar ulang tiap bar), dan dijaga oleh
`tests/test_backtest_engine.py::test_kill_switch_mengikat_terhadap_puncak_berjalan_bukan_modal_awal`,
yang sudah dibuktikan **gagal** pada kode sebelum perbaikan.

**Temuan kedua: kill switch adalah keadaan menyerap (*absorbing state*).** Setelah perbaikan di
atas, backtest dijalankan ulang dengan limit aktif, dan hasilnya menyingkap sesuatu yang tidak
disengaja siapa pun. Begitu drawdown menembus ambang, tidak ada entry baru; tanpa entry baru
ekuitas berhenti bergerak; dengan ekuitas beku drawdown terhadap puncak lama **tidak pernah
pulih** — jadi blokirnya permanen tanpa perlu flag apa pun. Uji lintas rezim H4 memperlihatkannya
paling telanjang: dengan limit aktif, backtest berhenti di 2021 dan tahun **2022–2026 seluruhnya
nol trade**. Empat dari sembilan tahun yang justru ingin diuji lenyap.

Untuk live, perilaku itu **benar dan memang diinginkan** — docstring `RiskState.rolled_to` sudah
menyatakannya: kill switch tidak ikut direset, pemulihannya lewat intervensi manual. Untuk
*mengukur* strategi, perilaku itu merusak: yang terukur setelah pelanggaran pertama bukan lagi
strategi melainkan **tanggal berhentinya**. Sampelnya terpotong, dan potongannya bias — tepat pada
periode terburuk.

Karena itu kedua pertanyaan dipisah, dan pemisahannya konsisten dengan keputusan #3 di 7.2.1 yang
sudah lebih dulu memakai aturan sama untuk kalibrasi:

- **Skrip evaluasi** (`real_backtest.py`, `full_backtest.py`, `h4_regime_test.py`) mengukur
  strategi dengan `daily_loss_limit_pct = max_dd_killswitch_pct = 100%`. Yang diukur adalah
  perilaku sinyal, bukan perilaku operator.
- **Overlay operasional** dilaporkan terpisah di setiap skrip lewat
  `backtest.engine.first_killswitch_breach` — kapan ambang sungguhan pertama kali tertembus, dan
  bahwa sisa periode tidak akan pernah diperdagangkan di live. `full_backtest.py` menuliskannya
  sebagai kolom `killswitch_tembus` di `reports/full_backtest_comparison.csv`.
- **Live** memakai limit sungguhan, aktif, dan menyerap.

Konsekuensi yang harus dibaca bersamaan: kolom `killswitch_tembus` yang berisi tanggal berarti
**jalan itu tidak akan pernah selesai di live**. Return yang dilaporkan di baris yang sama adalah
return yang hanya bisa diraih oleh operator yang me-*reset* kill switch dan melanjutkan — jadi ia
batas atas, bukan ekspektasi. Sebuah mode yang unggul di kolom return tetapi tertembus lebih awal
daripada mode lain **belum tentu** pilihan yang lebih baik.

### 7.3 Prinsip yang tidak bisa ditawar

- **SL selalu ada di server broker.** Bot bisa crash, PC bisa mati, koneksi bisa putus — SL yang
  hanya hidup di logika Python tidak melindungi apa pun.
- **Semua order lewat `risk.py`.** Tidak ada pengecualian.
- Asimetri XAUUSD dihormati: SL/TP short dihitung dari **ask**, long dari **bid**.
- News blackout berlaku untuk entry baru; posisi terbuka ditangani sesuai `on_open_position`.

---

## 8. Protokol Validasi

### 8.1 Aturan dasar

- Split time series **tanpa shuffle**, selalu (PDF #2).
- Out-of-sample 20–30% terakhir, **disentuh satu kali saja** di akhir (PDF #1). Menguji banyak
  varian lalu memilih yang terbaik pada seluruh data bukan backtest — itu optimasi in-sample.
- Walk-forward untuk seluruh penentuan parameter.
- Biaya penuh: spread, komisi, swap, slippage.

### 8.2 Pencatatan jumlah trial

Setiap konfigurasi yang diuji **dicatat jumlahnya**. Ini wajib karena expected max Sharpe dari
keberuntungan murni tumbuh seiring jumlah percobaan:

```
E[max SR] ≈ σ_SR · [ (1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e)) ],   γ ≈ 0,5772
```

Dengan `σ_SR ≈ 1/√(jumlah tahun data)`, menguji 100 konfigurasi pada data 3 tahun menghasilkan
Sharpe terbaik ≈ **1,46** bahkan bila semua strategi tidak punya edge sama sekali. Sharpe hasil
backtest harus dibandingkan terhadap ambang ini, bukan terhadap nol.

### 8.3 Metrik evaluasi

Bukan hanya satu angka (PDF #2): cumulative return, annualized return & volatility, **max
drawdown**, Sharpe, jumlah trade, win rate, profit factor, dan rata-rata R per trade.

Untuk komponen fundamental, tambahan: tabel `β_event` beserta t-statistic, dan korelasi COT index
terhadap forward return.

### 8.4 Pengukuran kontribusi tiap jalur

Empat skenario dijalankan pada **data yang persis sama**:

| Skenario | Isi |
|---|---|
| B saja | Jalur kuantitatif murni + news blackout — baseline |
| A saja | Jalur fundamental murni, tanpa sinyal teknikal |
| Sintesis `gate` | Kedua jalur, bias membatasi arah |
| Sintesis `weighted` | Kedua jalur, skor berbobot |

**Selisih antar skenario inilah jawaban atas pertanyaan seberapa besar peran news** — dinyatakan
dalam Sharpe, max drawdown, jumlah trade, dan win rate. Bukan persentase yang ditetapkan di muka.

#### 8.4.1 Preset bobot menurut gaya trading *(ditambahkan v0.8)*

Aturan di atas tetap berlaku dan tidak dilonggarkan: bobot yang **sah** hanya keluar dari
perbandingan empat skenario. Yang ditambahkan di sini adalah **titik awal yang eksplisit dan
tercatat**, bukan pengganti kalibrasi. Tanpa ini, `w_tech`/`w_fund` tetap ada di kode sebagai
angka default tanpa asal-usul yang tertulis — dan angka tanpa asal-usul lebih berbahaya daripada
angka yang jelas ditandai belum teruji.

| Gaya | Timeframe | TA : Sentimen | Mode | θ | Peran Jalur A |
|---|---|---|---|---|---|
| Scalping / Intraday | M1–M15 | 80 : 20 | `gate` | 0,50 | hampir murni penyaring |
| Day Trading / Swing pendek | M15–H4 | 70 : 30 | `weighted` | 0,30 | ikut menentukan arah, Jalur B mayoritas |
| Swing / Position | H4–D1 | 60 : 40 *(rentang 55–65 : 35–45)* | `weighted` | 0,20 | fundamental berpengaruh besar |

Alasan ekonomisnya monotonik: makin panjang horizon, makin besar porsi pergerakan harga yang
berasal dari repricing makro dan bukan dari mikrostruktur, sehingga porsi Jalur A naik. Proyek ini
memakai gaya kedua — sinyal M15 dengan filter H4 jatuh persis di rentangnya, dan angkanya kebetulan
sama dengan `DecisionConfig` default yang sudah ada sejak awal (0,70/0,30).

Tiga hal yang membuat tabel ini tidak menjadi pintu belakang bagi angka tebakan:

1. **Preset membawa mode, bukan hanya bobot.** Peran "hampir hanya filter" pada horizon terpendek
   adalah definisi mode `gate`, bukan `weighted` dengan `w_fund` kecil. Menyamakan keduanya akan
   menyembunyikan perbedaan mekanisme di balik satu angka persen.
2. **`gate_theta` bergerak berlawanan arah dengan `w_fund`, dan ditetapkan eksplisit per preset**
   — tidak diturunkan dari rumus. Rumus akan menyembunyikan satu parameter bebas tambahan yang
   ikut dioptimasi tanpa tercatat di trial log.
3. **Setiap preset `calibrated=False`.** Selama itu, memilih mode `weighted` memasukkan
   `decision.w_tech/w_fund` ke `CONFIG.unverified()` dan **live tetap diblokir**. Menaikkan
   `calibrated` menjadi `True` hanya sah setelah walk-forward Fase 4 dan penambahan trial ke
   `reports/trial_log.csv`.

Implementasi: `bot/config.py` (`StylePreset`, `STYLE_PRESETS`, `get_style_preset`), ditegakkan
`tests/test_style_presets.py`. Ditampilkan di kedua dashboard — panel "Mode Decision — Bobot Dua
Jalur" pada `dashboard/status_app.py` (dibaca langsung dari config, bukan disalin), dan pemilih
gaya pada `dashboard/index.html` yang **menghitung ulang keputusan** dengan rumus `bot/synthesis.py`
sehingga terlihat bahwa bobot benar-benar mengubah hasil, bukan sekadar label.

### 8.5 Monte Carlo

Monte Carlo **tidak menaikkan akurasi strategi** — ia mengubah estimasi titik menjadi distribusi
dan mengungkap ketidakpastian yang sudah ada.

- **Resampling urutan trade** (≥ 10.000 iterasi) → distribusi max drawdown. **Persentil ke-95 dari
  distribusi ini**, bukan angka dari backtest tunggal, yang dipakai menetapkan `daily_loss_limit`
  dan `kill_switch`.
- **Permutation test** → `p = (1 + jumlah simulasi acak yang ≥ hasil nyata) / (1 + total simulasi)`.
  Syarat lolos: `p < 0,05`.

---

## 9. Kriteria Go/No-Go per Fase

Ditulis sebelum melihat hasil. Tidak boleh dilonggarkan setelahnya.

**Fase 0 — Setup & kelayakan data.** Lolos bila: `mt5.initialize()` dan `account_info()` berhasil;
`symbol_info("XAUUSD")` terbaca lengkap; kalender terekspor dengan actual/forecast beriwayat ≥ 2
tahun; arsip COT emas terunduh; distribusi spread XAUUSD terukur dan `max_spread` terkalibrasi.
**Bila kalender tidak memadai, desain Jalur A direvisi sebelum kode lain ditulis.**

**Fase 1 — Data layer.** Lolos bila: 2–3 tahun bar M15 tersimpan & tervalidasi (tanpa gap tak
terjelaskan, tanpa bar duplikat); waktu server broker terpetakan ke UTC secara eksplisit dan diuji.

**Fase 2 — Jalur A.** Lolos bila: minimal beberapa jenis event menghasilkan `|t-stat| ≥ 2`.
**Bila mayoritas tidak signifikan, hipotesis di bagian 1.1 gugur sebagian** — dilaporkan apa adanya
dan dokumen ini direvisi.

**Fase 3 — Jalur B & sintesis.** Lolos bila: `pytest` hijau, termasuk uji yang gagal bila `quant/`
mengimpor `news/` atau sebaliknya.

**Fase 4 — Backtest jujur.** Lolos bila: backtest berjalan dengan biaya penuh dan hasilnya
konsisten saat dijalankan ulang.

**Fase 5 — Validasi.** Lolos bila: sintesis mengungguli baseline B-saja pada Sharpe **dan** max
drawdown di out-of-sample; `p < 0,05` pada permutation test; Sharpe melampaui ambang keberuntungan
dari 8.2. **Sharpe > 2 sebelum biaya diperlakukan sebagai indikasi overfitting, bukan keberhasilan**
(PDF #1).

**Fase 6 — Demo.** Lolos bila: berjalan 4–8 minggu tanpa crash tak tertangani; deviasi live-vs-backtest
kecil dan bisa dijelaskan; reconnect terbukti bekerja; tidak ada duplikasi order setelah restart.

**Live.** Hanya setelah semua di atas lolos. Mulai dengan modal minimum dan lot terkecil.

**Peninjauan ulang setelah live** (mengadopsi kriteria retraining PDF #2): dipicu bila kerugian
melewati cutoff yang ditetapkan, atau metrik performa jatuh di bawah ambang yang disepakati.

---

## 10. Batasan yang Diakui

Ditulis eksplisit agar tidak ada klaim berlebihan di kemudian hari.

1. **Sentimen NLP headline tidak dicakup.** PDF #2 Bab 20 mengajarkannya, tetapi tanpa arsip berita
   point-in-time, backtest-nya pasti bocor look-ahead bias. Ditunda sampai ada sumber arsip yang
   memadai. Yang dipakai sebagai "sentimen" adalah data terukur beriwayat: kejutan kalender dan
   posisi COT.
2. **Data historis broker ≠ data live.** Bar historis berbeda antar broker, dan spread historis
   akurat umumnya tidak tersedia — sehingga backtest memakai model spread, bukan spread sebenarnya
   pada tiap bar.
3. **Instrumen tunggal — batasan tahap ini, bukan keputusan permanen.** XAUUSDm adalah instrumen
   *pertama*, bukan satu-satunya yang direncanakan. Selama tahap ini tidak ada diversifikasi dan
   kegagalan rezim pada emas berdampak penuh. Perluasan ke instrumen lain punya syarat yang jelas:
   seluruh spesifikasi simbol (`digits`, `point`, `tick_value`, `volume_min`, `stops_level`, swap)
   wajib dikalibrasi ulang per simbol — angka XAUUSDm tidak boleh diwarisi — dan `bot/config.py`
   masih memakai `SYMBOL` sebagai konstanta tunggal, jadi perluasan menuntut refactor konfigurasi
   per simbol lebih dulu. Bobot dua jalur per gaya trading (§8.4.1) sudah disiapkan untuk itu:
   instrumen dengan horizon berbeda memakai preset berbeda.
4. **COT mingguan, strategi M15.** Ada ketidaksesuaian frekuensi yang inheren; COT hanya bisa
   berperan sebagai bias rezim.
5. **Strategi mengalami decay** (PDF #1). Hasil backtest yang baik tidak menjamin apa pun ke depan;
   monitoring dan riset lanjutan bersifat permanen.
6. **Tidak ada ML pada fase ini.** Baseline rule-based dibangun lebih dulu agar ada pembanding yang
   jujur bila model ML ditambahkan kelak.
7. **Dokumen ini bukan nasihat investasi.** Keputusan menaruh modal riil sepenuhnya di tangan
   pemilik proyek.
8. **Logika inti terbukti bergantung rezim, dan datanya hanya memuat satu rezim.** Ini batasan
   paling serius yang diketahui saat ini, ditambahkan di v0.10 karena akhirnya terukur, bukan
   sekadar dicurigai. Versi H4 dari logika yang sama (2018–2026, 600 trade) untung di **setiap**
   tahun naik dan rugi di **setiap** tahun menyamping, tanpa pengecualian, dengan drawdown lebih
   dalam justru di tahun-tahun rugi itu. Seluruh data M15 broker ini (2024–2026) berada di dalam
   satu fase bull, jadi angka M15 mana pun — termasuk hasil out-of-sample yang masih signifikan —
   belum pernah diuji di kondisi yang diketahui merugikan bagi logika ini. Batasan ini **tidak
   bisa diperbaiki dengan kode**; ia hanya bisa ditutup oleh data rezim lain atau oleh forward
   test yang cukup panjang untuk melewati satu.
9. **Angka backtest mengukur strategi tanpa rem, dan kill switch akan menyala.** Ditambahkan di
   v0.11 setelah ditemukan bahwa limit risiko selama ini tidak pernah aktif di backtest sama sekali
   (§7.2.2). Sekarang pemisahannya disengaja dan dinyatakan: skrip evaluasi mengukur sinyal dengan
   limit dimatikan, live memakai limit aktif. Konsekuensinya harus dibaca terang-terangan — max
   drawdown seluruh periode M15 tanpa limit adalah **28,94%**, jauh di atas kill switch 16,0%,
   sehingga bot yang dijalankan sepanjang riwayat itu **akan berhenti di tengah jalan** dan return
   yang dilaporkan tidak akan pernah terealisasi utuh. Angka backtest karena itu adalah **batas
   atas**, bukan ekspektasi. Menutup batasan ini menuntut keputusan sadar tentang
   `risk_per_trade_pct`, dan keputusan itu belum diambil.
10. **Ukuran lot minimum broker membuat "modal minimum" bergantung harga instrumen.** Dengan
   `volume_min = 0,01` lot, lot yang dihitung `risk_per_trade_pct × ekuitas ÷ (SL × nilai per
   poin)` bisa jatuh di bawah batas itu dan setiap entry ditolak. Karena SL dinyatakan dalam ATR
   dan ATR dalam dolar ikut naik bersama harga emas, ambangnya bergerak: pada H4 2018 (ATR ≈ 4,3)
   ekuitas $10.000 memberi lot 0,05, sedangkan pada 2026 (ATR ≈ 38,9) lot mentahnya 0,007 —
   **di bawah `volume_min`**, sehingga tahun itu menghasilkan nol trade dan angkanya mengukur batas
   lot, bukan pasar. Angka "$10.000 modal minimum realistis" karena itu bukan konstanta; ia naik
   bersama harga instrumen, dan wajib dihitung ulang per simbol saat proyek diperluas
   (bandingkan butir 3). `scripts/h4_regime_test.py` mendeteksinya lewat `sizing_layak_per_tahun`
   dan mengeluarkan tahun-tahun itu dari agregat rezim alih-alih diam-diam merata-ratakannya.

---

## 11. Riwayat Revisi

| Versi | Tanggal | Perubahan | Alasan |
|---|---|---|---|
| v0.1 | 2026-09-05 | Draf awal | Fase 0 — sebelum verifikasi data |
| v0.2 | 2026-09-05 | Verifikasi sebagian Fase 0 selesai (lihat catatan) | Terminal MT5 terpasang & terhubung |

**Catatan revisi v0.2 — hasil `scripts/verify_fase0.py` pada Exness-MT5Trial17 (akun DEMO,
terverifikasi objektif dari `trade_mode`):**

- **Nama simbol emas broker ini adalah `XAUUSDm`**, bukan `XAUUSD` — dikoreksi di `bot/config.py`
  dan `scripts/verify_fase0.py`. Broker lain kemungkinan berbeda lagi; jangan diasumsikan sama.
- Spesifikasi `XAUUSDm`: `digits=3, point=0.001` (bukan 2 desimal seperti asumsi awal),
  `volume_min/step=0.01`, `volume_max=200`, `trade_stops_level=0` (broker ini **tidak**
  memberlakukan jarak SL/TP minimum), `trade_contract_size=100`, `trade_tick_value=0.1` dengan
  `trade_tick_size=0.001` (→ `money_per_price_unit=100`, konsisten dengan contract size).
- **`swap_long = swap_short = 0,0`** pada akun ini — berbeda dari asumsi asimetri swap di bagian
  2.2.b. Perlu dikonfirmasi apakah ini akun swap-free atau karakteristik server trial ini secara
  umum sebelum dipakai sebagai asumsi permanen.
- Spread `XAUUSDm` sangat stabil: persentil 50–95 konstan di **0,26**, p100 di 0,34 (50.000 tick,
  3 hari terakhir). `execution.max_spread_points` di `bot/config.py` dikalibrasi ke **0,26**.
- **Belum terverifikasi:** kedalaman riwayat kalender ekonomi (skrip `mql5/ExportCalendar.mq5`
  belum dibuat), arsip COT, ketersediaan simbol DXY/US10Y di broker ini, dan saldo akun demo
  (`balance = 0,00` — perlu diisi dana virtual sebelum Fase 6 paper trading).

| v0.3 | 2026-09-05 | Data historis nyata terunduh; simbol intermarket terverifikasi | Lanjutan Fase 0 → Fase 1 |

**Catatan revisi v0.3 — hasil eksekusi langsung terhadap broker:**

- **Riwayat harga nyata sudah ada di `data/`** (gitignored): M15 **50.000 bar** (2024-07-24 s.d.
  2026-09-04, ±772 hari) dan H4 **16.147 bar** (2014-01-14 s.d. 2026-09-04, ±12,6 tahun rentang
  berkas — tetapi hanya **8,67 tahun** yang benar-benar berjarak 4 jam dengan data spread;
  2014–2016 sebetulnya bar harian tanpa spread dan 2017 masih 24% bar tanpa spread, lihat v0.10).
  Validasi dasar lolos: nol duplikat, terurut menaik, nol nilai kosong; kesenjangan >48 jam
  konsisten dengan penutupan akhir pekan (110 gap / 110 minggu di M15).
- **Batas teknis `copy_rates_from_pos` ditemukan:** permintaan 50.000 bar berhasil, 100.000 gagal
  (`-2 Invalid params`). Simbol juga **wajib** `symbol_select()` lebih dulu — tanpa itu panggilan
  gagal walau koneksi normal. Keduanya sudah ditangani di `bot/quant/data_feed.py`.
- **Komponen C (intermarket) hanya sebagian tersedia:** `DXYm` dan `USDXOFm` ADA, tetapi
  **tidak ada satu pun simbol obligasi/yield** di broker ini (0 dari 356 simbol cocok dengan
  pola bond/yield/treasury/US10Y). Artinya proksi real yield lewat US10Y **tidak bisa** dipakai
  di broker ini; `build_fundamental_view()` sudah menangani ini lewat `intermarket_bias=None`
  yang menurunkan confidence, sesuai desain *degrade gracefully* bagian 4.3.
- **`mql5/ExportCalendar.mq5` terbukti kompilasi bersih** — `MetaEditor64.exe /compile` melaporkan
  **0 error, 0 warning**; `ExportCalendar.ex5` sudah ada di folder Scripts terminal. Yang tersisa
  hanyalah menempelkannya ke chart (langkah GUI manual, di luar jangkauan otomatisasi).
- **Arsip COT CFTC sudah masuk** (`data/cot.csv`): 296 laporan mingguan 2021-01-05 s.d. 2026-09-01,
  dari `deacot*.zip` resmi cftc.gov. Validasi silang: posisi bersih terakhir **228.124** cocok
  persis dengan angka yang tertera di kalender Investing.com (228,1K) — dua sumber independen.

| v0.4 | 2026-09-05 | Backtest pertama dengan data nyata (Jalur B) + batasan rezim | Fase 4 parsial |

**Catatan revisi v0.4 — hasil backtest data nyata pertama (ekuitas $1.000 — TIDAK VALID):**

⚠️ Hasil v0.4 dengan `INITIAL_EQUITY=$1.000` tidak valid: ekuitas terlalu kecil. Lihat v0.5.

**Catatan revisi v0.5 — backtest ulang dengan ekuitas realistis $10.000 (2026-09-06):**

> ⚠️ **Seluruh angka di bawah TIDAK VALID** — dihasilkan sebelum bug look-ahead bar HTF
> ditemukan dan diperbaiki. Angka yang benar ada di v0.10. Dipertahankan apa adanya karena
> selisihnya adalah bukti kuantitatif seberapa besar look-ahead sehari-hari bisa membohongi:
> Sharpe 1,88 → 0,62 dan p 0,0003 → 0,12 pada data dan parameter yang persis sama.

Konfigurasi: XAUUSDm M15, 50.000 bar (2024-07-24 s.d. 2026-09-04), mode `veto_only`
(Jalur B saja — kalender belum aktif di mode ini), parameter default TANPA optimasi, spread NYATA
per-bar dari kolom `spread`, slippage 0,05, komisi 0 (asumsi akun standard, `[BELUM DIVERIFIKASI]`),
**`INITIAL_EQUITY=$10.000`** (modal minimum realistis untuk lot-mini emas dengan ATR M15 ≈ 5–12).

| Metrik | Strategi | Beli-dan-tahan |
|---|---|---|
| Return (2,11 th) | **+155,5%** | +83,0% |
| Max drawdown | 13,6% | 29,2% |
| Return / max DD | **11,45** | 2,85 |
| Sharpe | 1,88 | — |
| Profit factor | 1,22 | — |
| Win rate | 38,0% (1.610 trade) | — |
| Max DD p95 Monte Carlo | 20,6% | — |
| Permutation p-value | **0,0003** | — |

**Tiga alasan angka ini TETAP belum lampu hijau:**

1. **Seluruh data M15 hanya mencakup SATU rezim pasar (bull emas 2024–2026).** Mustahil menguji
   perilaku saat pasar sideways/turun dengan data broker ini. Profit factor 1,22 rendah — dalam
   rezim yang berbeda bisa dengan mudah turun di bawah 1.
2. **Ini in-sample penuh.** Seluruh 50.000 bar dipakai sekaligus, bukan walk-forward. Hasil
   out-of-sample sejati ada di `reports/full_backtest_comparison.csv` (lihat v0.6).
3. **Jalur A belum aktif.** `veto_only` mengabaikan kalender — ini baseline teknikal murni.
   Keunggulan strategi (return/DD 11,45) BELUM diuji apakah meningkat atau menurun dengan Jalur A.

Konsekuensi: mekanisme terbukti menghasilkan banyak trade (1.610) dengan sizing benar. Return/DD
melampaui tolok ukur. Tapi ini in-sample satu rezim — lampu hijau menunggu v0.6 (out-of-sample
4 skenario dengan Jalur A aktif).

**Catatan revisi v0.5 — Jalur A aktif dan temuan ekuitas minimum (2026-09-06):**

Data kalender `data/calendar.csv` berhasil diekspor via `mql5/ExportCalendarEA.mq5` (60.848 baris,
2020–2026). Jalur A kini aktif dengan pipeline penuh.

**Temuan event-study (data latih, Jul 2024 – Jan 2026):** dari 30 jenis event USD high-impact,
hanya 2 lolos |t-stat| ≥ 2:

| Event | β | t-stat | n | R² |
|---|---|---|---|---|
| GDP q/q | −0.0026 | −4.33 | 16 | 0.57 |
| GDP Sales q/q | −0.0010 | −3.31 | 16 | 0.44 |

Tanda negatif: GDP lebih baik dari perkiraan → emas turun. Ini konsisten secara ekonomis (GDP kuat
→ ekspektasi kenaikan suku bunga → emas tertekan). 28 event lain tidak signifikan pada ambang |t|≥2.
COT coefficient OLS tidak signifikan (t=−0,10, n=78) → komponen COT dinonaktifkan secara otomatis.

**Temuan ekuitas minimum:** `real_backtest.py` sebelumnya (v0.4) memakai `INITIAL_EQUITY=$1000`.
Hasil 40,9% diperoleh karena ATR M15 di periode latih cukup kecil (mean ≈ 5) sehingga beberapa
persen bar menghasilkan `raw_lot ≥ 0.01` (volume_min). Di periode uji (Jan–Sep 2026), ATR M15
naik ke mean ≈ 12 (emas di rentang $4000–$5500) → 0% bar valid → 0 trade. Ini **bukan bug
strategi** — `plan_order` benar menolak order yang would melanggar batas risiko. Namun angka
40,9% di v0.4 perlu dipandang kritis: sebagian besar trade terjadi di ATR rendah (likuiditas
tinggi, volatilitas rendah) yang bukan kondisi representatif.

**Perbaikan:** semua skrip backtest kini memakai `INITIAL_EQUITY=$10.000` — modal minimum realistis
untuk trading emas lot-mini (0.01 lot) pada ATR M15 yang realistis.

**Catatan revisi v0.6 — hasil 4 skenario out-of-sample, Jalur A aktif (2026-09-06):**

> ⚠️ **Tabel hasil di bawah TIDAK VALID** — sama seperti v0.5, dihitung sebelum bug look-ahead
> bar HTF diperbaiki. Tabel penggantinya ada di v0.10. Yang **tetap berlaku** dari catatan ini
> adalah bagian non-numeriknya: temuan event-study (2 dari 30 beta signifikan), COT tidak
> signifikan, dan kesimpulan bahwa `gate` tidak mengungguli `veto_only` — ketiganya bertahan
> setelah perbaikan.

Konfigurasi: split 70/30. Latih: 35.000 bar (Jul 2024 – Jan 2026). Uji: 15.000 bar (Jan–Sep 2026,
0,62 tahun). Beta diestimasi dari latih saja. COT tidak signifikan (t=−0,10) → dinonaktifkan.
Dua beta aktif: GDP q/q (t=−4,33) dan GDP Sales q/q (t=−3,31).

| Mode | Trade | Return | Max DD | Sharpe | p-value |
|---|---|---|---|---|---|
| veto_only | 462 | **+59,7%** | 6,4% | **3,30** | 0,0001 |
| gate | 466 | +59,4% | 6,4% | 3,29 | 0,0003 |
| weighted | 266 | +36,6% | 6,2% | 2,92 | 0,0006 |
| fundamental_only | 35 | −2,4% | 5,0% | −0,68 | 0,77 |
| **beli-dan-tahan** | — | −5,1% | **29,2%** | — | — |

**Interpretasi empat temuan:**

1. **Jalur B (teknikal) kuat secara out-of-sample.** `veto_only` +59,7% saat emas malah turun
   −5,1% — strategi menangkap kenaikan ke puncak $5.585 dan berhasil keluar sebelum koreksi.
   Sharpe 3,30 dan p=0,0001 sangat kuat untuk hanya 0,62 tahun data uji.

2. **Jalur A tidak menambah nilai nyata di periode ini (`gate` ≈ `veto_only`).** Selisih −0,3%
   antara gate dan veto_only secara statistik tidak berarti. Penyebabnya:
   - Hanya 2 event aktif (GDP q/q, GDP Sales q/q)
   - Di antara rilis GDP (~30 hari), `confidence=0` → `effective_bias=0` → gate identik veto_only
   - GDP events cukup jarang sehingga pengaruhnya terlalu kecil untuk terukur dalam 0,62 tahun

3. **`weighted` lebih lemah (266 trade, +36,6%).** Mode ini selalu mencampur fundamental (meski
   bernilai nol antara rilis GDP) dengan bobot w_tech=0,7, mengurangi kekuatan sinyal teknikal
   murni. Dengan sedikit beta aktif, ini justru mendegradasi performa.

4. **`fundamental_only` gagal total (35 trade, −2,4%, p=0,77).** Hanya bergantung pada
   GDP events yang sedikit — tidak cukup trade untuk menjadi strategi mandiri.

**Kesimpulan metodologis:** Hipotesis bahwa menggabungkan Jalur A meningkatkan kinerja Jalur B
**TIDAK TERKONFIRMASI** pada test period ini — gate tidak lebih baik dari veto_only. Ini bukan
bukti bahwa Jalur A tidak berguna; ini bisa berarti kalender USD kurang relevan untuk emas
dibanding ekspektasi awal, atau 0,62 tahun data uji terlalu pendek.

**Apa yang TERKONFIRMASI:** mekanisme seluruh pipeline bekerja benar end-to-end. Jalur B punya
edge yang nyata secara statistik bahkan out-of-sample. Kriteria Fase 5 yang tersisa adalah
walk-forward lintas rezim (tidak bisa dengan data broker ini — satu fase bull saja).

---

| Versi | Tanggal | Perubahan | Alasan |
|---|---|---|---|
| v0.7 | 2026-09-06 | Komponen C dispesifikasikan penuh & diimplementasikan; Jalur B ditulis lengkap; bobot confidence dibagi rata | Respons terhadap kondisi falsifikasi 1.3 yang terpenuhi di v0.6 |
| v0.8 | 2026-09-06 | §8.4.1 preset bobot dua jalur per gaya trading; §10 butir 3 diubah dari batasan permanen menjadi batasan tahap | Permintaan pemilik proyek: dashboard harus menampilkan pembagian TA:sentimen menurut gaya trading, dan XAUUSD dinyatakan sebagai instrumen pertama dari banyak |
| v0.9 | 2026-09-06 | §7.2 limit kerugian dikalibrasi dari Monte Carlo (2%→2,5%, 10%→12,5%) + §7.2.1 baru; `ValidationConfig` memisahkan gerbang fase dari kalibrasi parameter | Menutup butir backlog RENCANA §5.1 #4; gerbang live dipisahkan agar kalibrasi limit tidak membuka live sebagai efek samping |
| v0.10 | 2026-09-06 | **Bug look-ahead bar HTF ditemukan & diperbaiki**; SELURUH hasil backtest dihitung ulang; kill switch 12,5%→14,5%; uji ketahanan lintas rezim versi H4 dijalankan | Aturan arsitektur #4 (sinyal hanya dari bar tertutup) ternyata dilanggar diam-diam oleh filter tren H4; setiap angka yang diturunkan darinya harus dicabut, bukan dikoreksi seperlunya |
| v0.11 | 2026-09-06 | **`RiskState` tidak pernah diputar di backtest — seluruh limit risiko ternyata kode mati**; §7.2.2 baru memisahkan pengukuran strategi dari overlay operasional; dasar kill switch diubah ke `max(max-DD nyata, p99 MC)` → 14,5%→16,0% | Janji "kode identik di backtest dan live" ternyata tidak dipenuhi pada lapisan risiko; dan kill switch yang menyala pada data yang dipakai menurunkannya bukan gerbang melainkan bagian dari strategi |
| v0.13 | 2026-09-06 | Simulasi Grid Hedge H4-biased (trial 41) — hasilnya negatif; pola DD membaik tapi edge tidak ada | Menutup pertanyaan "hedging BUY+SELL bersamaan bisa profit?"; hasilnya konsisten dengan temuan v0.12 bahwa masalah bersifat struktural |
| v0.14 | 2026-09-06 | US10Y Treasury 10Y diunduh (16.154 obs, 1962–2026) dan didiagnosis sebagai Komponen C alternatif (trial 42–53, 12 sel) — 1/12 signifikan, 0/12 lolos Bonferroni; tidak diadopsi | Menutup kandidat Komponen C terakhir yang gratis; arah koefisien benar (yield↑→emas↓) tapi efeknya terlalu lemah setelah koreksi multi-hipotesis |

**Catatan revisi v0.11 — limit risiko yang tidak pernah menyala, dan kill switch yang menyerap
(2026-09-06):**

*Catatan ini menutup dua cacat yang ditemukan berurutan sewaktu memverifikasi ulang angka v0.10.
Uraian lengkapnya ada di §7.2.2; di sini hanya ringkasan dan konsekuensinya terhadap angka.*

**Cacat 1 — limit risiko tidak pernah aktif di backtest mana pun.** `backtest/engine.py` tidak
pernah menyimpan kembali `RiskState` yang sudah diputar, sehingga `peak_equity` membeku di modal
awal dan pergantian hari tidak pernah terjadi. Kill switch dan limit harian karena itu tidak pernah
menyala sekali pun. Setiap angka backtest sebelum revisi ini — v0.4 sampai v0.10 — menggambarkan
strategi **tanpa rem**. Perbaikan: satu baris pemutaran ulang state per bar, dijaga tes regresi yang
sudah dibuktikan gagal pada kode lama.

**Cacat 2 — kill switch adalah keadaan menyerap, dan itu merusak pengukuran.** Menjalankan ulang
dengan limit aktif memperlihatkan akibatnya: pada M15 seluruh periode, trade turun dari 1.609 ke
653 dan return dari +32,0% ke +9,8%; pada uji lintas rezim H4, backtest berhenti di 2021 dan
**2022–2026 seluruhnya nol trade** — empat tahun yang justru ingin diuji lenyap. Sebabnya
struktural: tanpa entry baru ekuitas beku, dan dengan ekuitas beku drawdown tidak pernah pulih.
Perilaku itu **benar untuk live** dan **merusak untuk pengukuran**. Karena itu skrip evaluasi kini
mengukur dengan limit dimatikan dan melaporkan overlay operasionalnya terpisah (§7.2.2).

**Akibatnya untuk angka utama:** angka strategi v0.10 **tetap berlaku** — ia memang mengukur
strategi tanpa rem, dan itu sekarang menjadi definisi yang eksplisit, bukan kecelakaan. Yang
**bertambah** adalah kolom `killswitch_tembus`: kapan operator akan menghentikan jalan itu.

**Akibatnya untuk kill switch:** dasarnya diperbaiki dari p99 Monte Carlo menjadi
`max(max-DD jalan nyata, p99 MC)`, karena resampling mengacak urutan trade dan urutan itulah yang
menciptakan drawdown — p99 (13,73%) ternyata di bawah drawdown jalan aslinya (15,15%). Nilai baru
**16,0%**. Angka itu pun belum tentu cukup: max drawdown seluruh periode M15 tanpa limit adalah
**28,94%**, jadi kill switch tetap akan menyala di riwayat penuh. Jalan keluarnya menurunkan
`risk_per_trade_pct`, bukan menaikkan limit lagi — dan itu keputusan selera risiko pemilik proyek
yang sengaja tidak diambil sepihak.

**Pelajaran yang digeneralisasi.** v0.10 mencatat bahwa tes anti-look-ahead bisa lolos karena
menyalin asumsi kode yang dijaganya. v0.11 menambahkan pasangannya: **parameter risiko yang
dikalibrasi rapi tidak membuktikan bahwa ia pernah dieksekusi.** Kedua kali, yang gagal bukan
perhitungannya melainkan asumsi diam-diam bahwa jalur kodenya berjalan. Setiap limit dan setiap
gerbang mulai sekarang butuh tes yang membuktikan ia **mengikat** — bahwa ada masukan yang
ditolaknya — bukan sekadar tes bahwa nilainya benar.

**Catatan revisi v0.12 — uji lintas rezim desain M15 eksternal, dan kesimpulannya (2026-09-06):**

`scripts/ext_regime_test.py` menjalankan desain M15 yang identik dengan live (`veto_only`,
parameter default tanpa optimasi) pada dataset XAUUSD eksternal 2009–2026 (368.414 bar M15,
spread tetap 260 poin, timezone dikoreksi UTC+2→UTC). Ini menjawab pertanyaan yang sebelumnya
tidak bisa dijawab karena broker tidak menyediakan M15 sebelum ~2024.

| Rezim | Tahun | Return rata-rata | Tahun positif | Sharpe rata-rata | Max DD terburuk |
|---|---|---|---|---|---|
| Naik | 11 (2009,10,11,12,16,17,19,20,23,24,25) | **−4,10%/th** | 3/11 | −0,29 | 24,93% |
| Menyamping | 5 (2014,18,21,22,2026-parsial) | **−8,37%/th** | 1/5 | −1,84 | 37,22% |
| Turun | 2 (2013,2015) | +9,54%/th | 1/2 | +0,49 | 23,99% |

**Keseluruhan 2009–2025** (17 tahun penuh): return rata-rata **−3,98%/tahun**, tahun positif **5/17**,
profit factor rata-rata **0,961**, return kumulatif **−55%**, Sharpe rata-rata **−0,35**.

**Temuan kritis.** Desain M15 saat ini **tidak memiliki edge yang tergeneralisasi** lintas rezim.
Profit factor < 1,0 secara rata-rata berarti strategi ini secara struktural merugi di sebagian
besar kondisi pasar yang pernah ada. Ini bukan "buruk di beberapa rezim" — ini kalah di 12 dari
17 tahun, termasuk 8 dari 11 tahun bull (ketika emas naik seharusnya menguntungkan).

**Mengapa hasil OOS broker tampak bagus?** Data broker mencakup 2024–Sep 2026, periode di mana
emas naik +27% (2024) dan +64,5% (2025) — satu fase bull yang sangat ekstrem. Desain M15
menangkap sebagian dari momentum ini dalam satu window sempit, tapi berulang kali gagal
menangkapnya di bull run yang lain (2009, 2010, 2016, 2017, 2019, 2020, 2023 semuanya merugi
meskipun emas naik). Kesimpulan paling jujur: hasil +32,6% OOS adalah **produk keberuntungan
dalam satu fase spesifik**, bukan bukti edge.

**Pengecualian 2013.** Satu-satunya tahun turun yang positif (+27,66% saat emas turun −28,03%)
menunjukkan strategi mungkin ada edge di pasar turun yang tajam (momentum reversal short). Tapi
n = 1 (dari dua tahun turun, satu negatif juga) — tidak bisa disimpulkan apa pun.

**Konsekuensi desain.** Data ini mengubah status proyek dari "belum diverifikasi lintas rezim"
menjadi "diketahui tidak bekerja di sebagian besar rezim". Implikasinya:

1. **Live trading tidak direkomendasikan** sampai ada desain yang positif di lebih dari 50%
   tahun pada data lintas rezim — bukan hanya di window broker 2024–2026.
2. **Walk-forward (Fase 4) akan membuktikan ini** secara lebih formal: deflated Sharpe dari
   40 trial dengan profil distribusi seperti ini kemungkinan mendekati atau di bawah nol.
3. **Redesain, bukan parameter tuning.** Profit factor rata-rata 0,961 bukan masalah yang
   bisa diperbaiki dengan menggeser ambang. Ini masalah struktural — kemungkinan karena
   strategi trend-following M15 terlalu sensitif terhadap noise intraday dan tidak memiliki
   cukup filter untuk membedakan tren yang berkelanjutan dari pullback.
4. **Pengecualian 2013 adalah petunjuk.** Apakah ada sinyal short yang lebih kuat pada bear
   market emas? Apakah H4 filter tren bekerja terbaik di tren yang sangat jelas, bukan di
   tren yang ambigu? Ini pertanyaan yang sebaiknya dijawab dengan eksperimen terstruktur di
   data lintas rezim, bukan di data broker yang terlalu sempit.

Hasil ini akan dicatat di `reports/trial_log.csv` sebagai trial ke-40. Detail per tahun ada
di `reports/ext_regime_test.csv`.

**Catatan revisi v0.13 — simulasi Grid Hedge H4-biased, dan apa yang bisa dan tidak bisa diperbaiki oleh hedging (2026-09-06):**

Pertanyaan yang diuji: *jika BUY dan SELL dibuka bersamaan di level berbeda di sekitar H4 EMA,
apakah mean-reversion bisa menghasilkan profit?* Ini berbeda dari hedging lot-setara di harga sama
(yang secara matematis nol setelah spread) — grid ini membuka posisi di zona berbeda sehingga
pergerakan harga akan menutup salah satu sisi terlebih dulu.

`scripts/hedge_sim.py` (trial ke-41) menjalankan strategi ini pada data XAUUSD eksternal 2009–2026
(368.414 bar M15, data yang sama dengan ext_regime_test). Parameter: grid 3 level, step = 0,5×ATR,
TP = 0,5×ATR per posisi. Saat ADX > 25 (tren kuat), hanya buka posisi ke arah EMA slope; saat
ADX ≤ 25 (range), buka kedua sisi.

| Tahun | Return | Max DD | Win Rate | PF | Sharpe | Baseline |
|---|---|---|---|---|---|---|
| 2009 | −4,37% | 4,85% | 77,0% | 0,626 | −0,90 | −15,85% |
| 2010 | −5,84% | 6,96% | 77,2% | 0,711 | −0,84 | −16,77% |
| 2011 | −8,55% | 9,71% | 75,5% | 0,707 | −0,88 | +9,25% |
| 2012 | −0,17% | 3,49% | 82,6% | 1,068 | −0,05 | +1,77% |
| 2013 | −1,37% | 5,88% | 79,0% | 0,989 | −0,23 | +27,66% |
| 2014 | −1,90% | 4,16% | 78,9% | 0,925 | −0,46 | −5,71% |
| 2015 | −1,89% | 3,82% | 80,9% | 0,945 | −0,49 | −8,57% |
| 2016 | −2,41% | 4,66% | 79,4% | 0,888 | −0,52 | −4,83% |
| 2017 | −3,48% | 4,66% | 77,4% | 0,681 | −0,75 | −2,83% |
| 2018 | **+0,33%** | 1,84% | 85,3% | 1,212 | +0,18 | −23,15% |
| 2019 | **+2,94%** | 2,32% | 85,2% | 1,645 | +1,27 | −3,32% |
| 2020 | **+6,73%** | 3,21% | 85,6% | 1,510 | +2,09 | −6,81% |
| 2021 | −2,22% | 5,07% | 82,6% | 0,955 | −0,44 | −14,01% |
| 2022 | −5,79% | 7,16% | 83,6% | 0,824 | −0,81 | +1,20% |
| 2023 | −10,59% | 10,61% | 73,4% | 0,508 | −1,00 | −3,37% |
| 2024 | −1,68% | 6,89% | 82,8% | 0,978 | −0,24 | −2,46% |
| 2025 | −4,94% | 8,31% | 79,0% | 0,860 | −0,59 | +0,08% |

**Agregat 2009–2025:** return rata-rata **−2,66%/th** (baseline −3,98%), tahun positif **3/17**
(baseline 5/17), PF rata-rata **0,943** (baseline 0,961), kumulatif **−37,6%** (baseline −55%),
max DD terburuk **10,61%** (baseline 37,22%).

**Apa yang berhasil.** Drawdown jauh lebih kecil — tahun terburuk baseline −23,15% (2018)
berubah jadi +0,33% grid, dan 37,22% (2021) jadi 5,07%. Win rate 75–85% membuktikan logika
mean-reversion bekerja secara mekanis: kebanyakan posisi grid memang kena TP. Dalam tahun
ranging terbatas (2018–2020), grid menghasilkan profit nyata sementara baseline kehilangan uang
besar.

**Apa yang tetap tidak berhasil.** Win rate tinggi tapi PF < 1,0 di mayoritas tahun artinya:
rata-rata kerugian per trade lebih besar dari rata-rata keuntungan. Saat harga bergerak jauh
dari H4 EMA untuk waktu lama (tren kuat atau bull run panjang seperti 2023), posisi yang
berlawanan arah menumpuk tanpa kena TP — sementara TP yang kecil (0,5×ATR) tidak cukup
menutup biaya akumulasi. Tahun positif grid (2018, 2019, 2020) bukan karena mean-reversion
lebih baik dari baseline, tapi karena baseline di tiga tahun itu terburuk di seluruh dataset
(−23% / −3% / −7%) sementara grid tidak kehilangan sebanyak itu.

**Mengapa ini bukan "desain ulang yang tepat".** Perbandingan menunjukkan grid memindahkan risiko,
bukan menghilangkannya: baseline rugi di tren kuat (2013: −16%, 2011: +9% → grid membalik),
grid rugi di tren persisten (2023: −10,59% vs baseline −3,37%) dan di pasar yang mengikuti
tren dengan noise rendah (2009–2011). Keduanya beta terhadap struktur pasar yang berbeda, tapi
tidak ada yang positif secara rata-rata lintas rezim.

**Pelajaran metodologis.** Menambahkan hedging ke strategi yang tidak punya edge **tidak menciptakan
edge** — ia hanya mengubah profil risiko. Jika sinyal arah tidak bisa mengidentifikasi pasar
yang akan range vs tren sebelumnya, membuka kedua sisi sekaligus hanya menjamin bahwa salah
satu sisi selalu salah. ADX sebagai filter (buka kedua sisi saat ADX ≤ 25) tidak cukup karena
ADX yang rendah tidak memastikan pasar akan *tetap* ranging cukup lama untuk posisi kena TP.

**Satu-satunya jalan keluar yang logis:** edge harus datang dari sinyal arah yang lebih akurat
(direction filter yang lebih baik), bukan dari struktur order. Detail di RENCANA.md §5.2.

**PRA-REGISTRASI H-8 — walk-forward Fase 4 atas strategi TERFILTER (ditulis 2026-09-07, SEBELUM dijalankan):**

**Mengapa uji ini tajam.** Walk-forward tanpa filter sudah pernah dijalankan (v0.15,
trial 54–56) dan **GAGAL**: hanya 1 dari 3 jendela signifikan, dan itulah salah satu
alasan `validation.walkforward_passed` masih False. Sekarang **jendela yang sama, data
yang sama, kriteria yang sama** — satu-satunya yang berubah adalah filter kekuatan
sinyal ≥ 0,713.

Karena hanya satu variabel yang berbeda, selisih hasilnya bisa diatribusikan ke filter
itu dan bukan ke apa pun yang lain. Ini perbandingan terkendali, bukan konfigurasi baru
yang dibandingkan dengan sesuatu yang tidak setara.

**Jendela — SALIN PERSIS dari `scripts/walkforward.py`, tidak boleh diubah:**

    W1: latih [0:25.000], uji [25.000:33.000]   ≈ 0,34 tahun
    W2: latih [0:33.000], uji [33.000:41.000]   ≈ 0,34 tahun
    W3: latih [0:41.000], uji [41.000:50.000]   ≈ 0,38 tahun

Beta Jalur A tetap diestimasi dari potongan LATIH tiap jendela, sehingga tidak ada
look-ahead di sisi parameter — mekanisme yang sudah ada dan tidak disentuh.

**Yang dikunci dan tidak boleh disetel:** ambang 0,713 (dari H-5, data eksternal),
mode `veto_only`, warmup, ekuitas $10.000, limit risiko dimatikan saat mengukur.

**Kriteria LULUS — SALIN PERSIS dari walk-forward v0.15. Ketiganya wajib:**

1. **Mayoritas jendela signifikan** — ≥ 2 dari 3 dengan permutation p < 0,05
2. **Sharpe gabungan > 0**
3. **p gabungan < 0,05**

Menggeser ambang ini sekarang — misalnya menerima 1/3 jendela karena "filternya bagus" —
adalah pelanggaran paling telanjang terhadap dokumen ini. Angka pembandingnya sudah ada
di v0.15 dan tidak bergerak.

**Pembanding yang dilaporkan berdampingan:** hasil tanpa filter per jendela (W1 Sharpe
−0,41 p=0,654 · W2 Sharpe 1,11 p=0,216 · W3 Sharpe 2,91 p=0,0098 · gabungan Sharpe 1,03
p=0,0447). Setiap jendela dibandingkan langsung.

**Batasan yang berlaku apa pun hasilnya, disebut sekarang:**

- Data broker hanya 2,11 tahun dan **89,7% bar berada di atas EMA200 harian** — satu
  fase bull. Walk-forward menguji ketahanan lintas WAKTU, bukan lintas REZIM. Lulus di
  sini tidak menjawab pertanyaan "bagaimana di pasar menyamping atau turun".
- Filter belum tervalidasi lintas-aset (H-7 ditunda). Lulus H-8 tidak mengubah itu.
- Sharpe berapa pun yang muncul masih harus melewati Fase 5 terhadap E[maxSR](68) ≈ 2,35.

**Konsekuensi kedua arah, ditetapkan sekarang:**

- **LULUS** → `validation.walkforward_passed` menjadi kandidat untuk disetel True, tetapi
  **hanya oleh manusia** setelah membaca laporannya (aturan `ValidationConfig`). Fase 5
  menjadi gerbang berikutnya.
- **GAGAL** → filter memperbaiki agregat tetapi tidak bertahan lintas waktu. Itu berarti
  hasil H-6 kemungkinan besar didorong oleh satu potongan periode, dan klaimnya harus
  diturunkan dari "filter bekerja" menjadi "filter bekerja pada agregat 2024–2026".

Trial yang akan ditambahkan: **1** → kumulatif 67 → 68.

---

**HASIL H-8 (dijalankan 2026-09-07) — GAGAL, tetapi setiap metrik lain membaik:**

**Bug ditemukan dan diperbaiki lebih dulu; ia juga mencemari angka v0.15.**
Sharpe gabungan dihitung dengan menyambung kurva ekuitas antar-jendela lewat
`pd.concat`. Tiap jendela mulai dari $10.000, sehingga peralihan W1→W2 terbaca
sebagai terjun dari ~$11.080 ke $10.000 — **kerugian −9,7% yang tidak pernah
terjadi**. Dua batas jendela menyuntikkan dua guncangan palsu.

Gejalanya mustahil diabaikan: ketiga jendela masing-masing ber-Sharpe 1,86–2,05
tetapi "gabungan"-nya dilaporkan 0,618. Diperbaiki dengan merantai **return**
antar-jendela alih-alih menempel **level**: Sharpe gabungan yang benar **1,954**.

**Angka Sharpe gabungan v0.15 (1,026) mengandung cacat yang sama dan juga terlalu
rendah.** Perbandingan lama antara keduanya tidak sah dan dicabut. Kriteria 1 dan 3
tidak terpengaruh — yang pertama dihitung per-jendela, yang ketiga dari P&L trade.

**Hasil per jendela — hanya filter yang berbeda dari v0.15:**

| Jendela | Periode | n | Return | Sharpe | Sharpe v0.15 | Max DD | PF | p | p v0.15 |
|---|---|---|---|---|---|---|---|---|---|
| W1 | 2025-08→2025-12 | 156 | +10,8% | **+1,856** | −0,410 | 5,5% | 1,240 | 0,1048 | 0,6536 |
| W2 | 2025-12→2026-04 | 143 | +12,7% | **+1,888** | +1,110 | 6,0% | 1,338 | **0,0537** | 0,2162 |
| W3 | 2026-04→2026-09 | 165 | +14,2% | +2,053 | +2,910 | 4,6% | 1,328 | 0,0472 | 0,0098 |
| **Gabungan** | 1,05 tahun | 464 | **+37,7%** | **1,954** | 1,026 *(cacat)* | — | — | **0,0047** | 0,0447 |

| Kriteria (disalin persis dari v0.15) | Hasil | |
|---|---|---|
| Mayoritas jendela signifikan (≥2/3) | **1/3** | **GAGAL** |
| Sharpe gabungan > 0 | 1,954 | LULUS |
| p gabungan < 0,05 | 0,0047 | LULUS |

**VERDICT H-8: GAGAL.**

**Yang gagal, dan yang tidak — keduanya harus dibaca bersama.**

Gagal pada kriteria yang paling menuntut: **konsistensi antar-jendela**. Itu memang
yang dirancang diuji, dan 1/3 bukan mayoritas. Ambangnya tidak digeser.

Tetapi setiap metrik lain membaik, dan sebagiannya besar:
- **W1 berbalik tanda**: Sharpe −0,410 → **+1,856**. Jendela yang tadinya merugi
  menjadi jendela terbaik kedua.
- W2 naik 1,110 → 1,888.
- **Ketiga jendela kini Sharpe positif** (sebelumnya 2/3).
- Profit factor per jendela **1,240 · 1,338 · 1,328** — ketiganya di atas 1,0.
- Max drawdown per jendela **5,5% · 6,0% · 4,6%** — sangat rendah.
- p gabungan membaik sepuluh kali lipat: 0,0447 → **0,0047**.

**W2 meleset 0,0037 dari ambang** (p = 0,0537 lawan 0,05). Bila W2 lolos, hasilnya
2/3 dan H-8 lulus. Dicatat apa adanya; **tidak** dibulatkan dan tidak dipakai
mengklaim keberhasilan. Ambang ditetapkan di muka justru supaya jarak sedekat ini
tidak bisa diperdebatkan setelah fakta — pelajaran yang sama persis dengan H-3
(Sharpe 0,299 lawan 0,300).

**Soal daya uji.** Tiap jendela hanya berisi 156/143/165 trade. Menuntut p < 0,05
pada sampel sekecil itu adalah ambang yang berat, dan kegagalan di sini sebagian
bersifat kekurangan daya — sama seperti carry H-2/H-3. Itu penjelasan, **bukan**
alasan melonggarkan kriteria: memperlebar jendela sekarang berarti mengubah desain
setelah melihat hasil.

**Status yang berlaku:** `validation.walkforward_passed` tetap **False**. Live tetap
**DILARANG**. Sharpe gabungan 1,954 masih di bawah E[maxSR](68) ≈ 2,35, sehingga
Fase 5 pun belum terlewati.

Trial kumulatif: 67 → **68** (koreksi implementasi tidak menambah).

---

**HASIL FASE 5 ATAS STRATEGI TERFILTER (dijalankan 2026-09-07) — GAGAL:**

`scripts/deflated_sharpe.py --filter-strength 0.713`, potongan OOS 70/30 yang sama
dengan Fase 5 v0.15. Tidak menambah trial — ia mengevaluasi hasil yang sudah ada.

| | v0.15 (tanpa filter) | terfilter |
|---|---|---|
| Trade OOS | 457 | **270** |
| Return OOS | +32,6% | +26,9% |
| **Sharpe (ŜR)** | 2,1076 | **2,2668** |
| **Max drawdown** | 15,15% | **8,56%** |
| Skewness | 1,3574 | 2,2362 |
| Excess kurtosis | 2,8228 | 6,3431 |
| N trial | 56 | **68** |
| **E[maxSR]** | 2,3194 | **2,3918** |
| **PSR** | **0,00%** | **14,89%** |

**VERDICT FASE 5: GAGAL** (ambang PSR ≥ 95%).

**Sharpe 2,2668 meleset 0,125 dari E[maxSR] 2,3918.** Sharpe yang diamati masih
**di bawah** yang diharapkan muncul secara kebetulan dari 68 percobaan.

**Filter memperbaiki setiap komponen, dan tetap tidak cukup:**
- Sharpe naik 2,1076 → 2,2668
- Max drawdown turun hampir separuh, 15,15% → 8,56%
- PSR naik dari **0,00%** ke **14,89%** — dari mustahil menjadi sekadar tidak cukup

**Tetapi ambangnya juga naik**, dari 2,3194 (56 trial) ke 2,3918 (68 trial). Enam
percobaan tambahan menaikkan bar sebesar 0,072 — dan perbaikan Sharpe sebesar 0,159
sebagian termakan olehnya.

**Ini konsekuensi struktural yang harus dinamai dengan jujur.**

Setiap trial yang dijalankan proyek ini menaikkan ambang pembuktian untuk **seluruh**
hipotesis, termasuk yang belum diuji. Di 68 trial, ambangnya 2,39 — Sharpe yang
sangat tinggi menurut ukuran industri mana pun. Konsekuensinya: **proyek ini telah
mencari dirinya sendiri ke sudut.** Bahkan perbaikan yang nyata dan terukur konsisten
tidak lagi bisa dibuktikan dengan jumlah data yang dimiliki.

Itu bukan alasan meragukan metodologinya — deflated Sharpe justru ada untuk mencegah
klaim yang tidak tertahankan. Ia pernyataan tentang **kecukupan data**, bukan tentang
kualitas filternya.

**Hanya ada dua jalan keluar, dan keduanya berarti data baru:**

1. **Data out-of-sample yang belum tersentuh.** Untuk emas M15 ini praktis habis:
   data broker sudah dipakai H-6/H-8, data eksternal sudah dipakai H-5 menurunkan
   ambang. Yang tersisa adalah instrumen lain — yaitu H-7, yang ditunda.
2. **Forward test.** Menjalankan strategi ke depan menghasilkan data yang **secara
   definisi** belum pernah dilihat siapa pun, termasuk oleh proses yang merancangnya.
   Inilah satu-satunya sumber data perawan yang tidak akan habis.

Jalan kedua adalah Fase 6, dan ia terhalang dua hal yang keduanya tindakan pemilik
proyek: pendanaan akun demo ke ~$10.000 dan pemilihan VPS.

**Status gerbang setelah seluruh rangkaian ini:**

| Gerbang | Status |
|---|---|
| Fase 4 walk-forward | **GAGAL** — 1/3 jendela signifikan |
| Fase 5 deflated Sharpe | **GAGAL** — PSR 14,89% |
| Validasi silang-aset (H-7) | **belum dijalankan** (ditunda) |
| Fase 6 forward test | belum mulai |

`validation.walkforward_passed` = False · `deflated_sharpe_passed` = False ·
**Live DILARANG.**

---

**PRA-REGISTRASI H-7 — validasi SILANG-ASET filter kekuatan sinyal — ⚠️ DITULIS, DITUNDA, BELUM DIJALANKAN (2026-09-07):**

> **STATUS: DITUNDA atas keputusan pemilik proyek.** Pra-registrasi ini lengkap dan
> siap dijalankan, tetapi fokus dialihkan ke XAUUSDm lebih dulu. **Tidak ada hasil.
> Trial tidak bertambah.** Bagian ini dipertahankan utuh justru karena ia ditulis
> sebelum data disentuh — bila kelak dijalankan, ia tetap sah sebagai pra-registrasi.
>
> **Konsekuensi yang berlaku selama ini ditunda, dan harus disebut setiap kali filter
> kekuatan sinyal dibicarakan:** filter itu **BELUM tervalidasi lintas-aset**. Statusnya
> identik dengan V3 sebelum V3 gugur — lulus telak pada satu aset, satu periode bull,
> belum diuji di tempat lain. Klaim yang boleh dibuat terbatas pada **XAUUSDm**, dan
> menerapkannya ke instrumen lain tanpa menjalankan H-7 tidak punya dasar.
>
> **Catatan tentang rencana "menambah parameter bila BTC tidak cocok".** Menambahkan
> komponen (mis. volume) SETELAH melihat BTC gagal adalah p-hacking — itu menyetel
> desain sampai datanya cocok, dan menghasilkan sistem yang tidak bekerja di mana pun.
> Yang sah adalah kebalikan urutannya: bila ada alasan struktural mengapa kripto
> menuntut komponen berbeda — dan alasan itu memang ada, karena kripto punya **volume
> bursa yang nyata** sementara spot gold CFD `real_volume` nol di 100% bar — maka
> komponen itu ditetapkan di **pra-registrasi tersendiri SEBELUM** data BTC disentuh,
> lengkap dengan ambangnya. Bukan sesudah.

**Ini uji yang menggugurkan H-1.** V3 lulus ketiga ambang di emas lalu gugur 4/10 pada
validasi silang-aset. Filter kekuatan sinyal (H-6) sekarang berada di posisi yang persis
sama: lulus telak pada satu aset, satu periode bull 2,11 tahun. Sebelum ia boleh disebut
edge, ia harus melewati uji yang sama.

**Aset uji: BTC/USDT M15, `data/bars_btcusdt_m15.csv` — 152.442 bar, 2017–2025.**
Data ini **tidak pernah** menyentuh penemuan ambang 0,713 (yang berasal dari XAUUSD
eksternal), tidak menyentuh H-6, dan tidak menyentuh kalibrasi apa pun di proyek ini.
Ia satu-satunya data intraday yang benar-benar perawan untuk hipotesis ini.

**Alasan ex-ante mengapa prior H-7 lebih baik daripada H-1 — dinyatakan SEBELUM hasil.**
H-1 gugur di BTC karena `TARGET_VOL_ANNUAL = 15%` adalah **angka absolut**: volatilitas
BTC 4–5× emas, sehingga target itu memaksa eksposur turun ke 0,21 dan sistemnya praktis
tidak ikut serta. Kegagalannya bersifat skala, bukan mekanisme.

`TechnicalView.strength` berbeda secara struktural: ia **jarak EMA dinormalisasi ATR**
(`strength_atr_span = 1,5`). Karena pembaginya volatilitas aset itu sendiri, ia
**bebas skala** dan tidak membawa asumsi tentang tingkat volatilitas mana pun. Itu
alasan teoretis untuk memperkirakan ia berpindah lebih baik — dan bila ia tetap gugur,
kegagalannya berarti mekanismenya memang spesifik-emas, bukan sekadar salah skala.

**Parameter dikunci — tidak satu pun boleh disetel setelah hasil terlihat:**

| | Nilai | Asal |
|---|---|---|
| Ambang strength | **0,713** | H-5, tidak diturunkan ulang |
| Mode | `veto_only` | sama dengan H-6 |
| Warmup | 3.300 bar M15 | sama dengan H-6 |
| Ekuitas awal | $10.000 | baku proyek |
| Limit risiko | dimatikan saat mengukur | BUKU_PUTIH §7.2.2 |

**Biaya — dikonfigurasi eksplisit, dan ini kewajiban CLAUDE.md.** Dataset BTC punya
kolom `spread` bernilai NOL di sumbernya. Membiarkannya berarti memperdagangkan tanpa
biaya, dan hasilnya fiksi. Karena harga BTC bergerak dari ~$3.000 ke ~$100.000 dalam
periode ini, spread konstan dalam satuan harga akan berarti 0,5% di awal dan 0,02% di
akhir — tidak masuk akal. Karena itu spread dimodelkan **proporsional**: kolom `spread`
diisi harga penutupan dan `bar_spread_point_size = 0,0005`, menghasilkan biaya
**0,05% dari harga per bar** — setara spread+fee taker bursa kripto utama.

**Masalah sizing yang harus disebut di muka, bukan ditemukan belakangan.** Dengan
1 lot = 1 BTC dan ekuitas tetap $10.000, harga yang bergerak 25× membuat lot hasil
perhitungan risiko 0,5% membentang dari ~2,0 (awal periode, harga rendah) sampai ~0,05
(akhir periode). `hard_lot_cap = 0,10` karena itu akan mengikat keras di paruh awal dan
tidak mengikat di paruh akhir — distorsi yang bervariasi sepanjang waktu dan akan
mencemari perbandingan.

Karena yang diuji di sini adalah **kualitas pemilihan trade**, bukan aturan sizing,
maka `hard_lot_cap` dan `volume_min` dibuat **tidak mengikat** untuk uji ini. Baseline
dan versi terfilter memakai pengaturan yang sama persis, sehingga perbandingannya tetap
adil. Ini keputusan pengujian, **bukan** rekomendasi live — di live kedua batas itu tetap
berlaku penuh (Tingkat 0 hierarki prioritas). Berapa sering cap akan mengikat tetap
dilaporkan sebagai catatan.

**Kriteria LULUS — SAMA PERSIS dengan H-6, ketiganya wajib:**

1. **Profit factor terfilter > 1,0**
2. **Total P&L terfilter > total P&L tanpa filter**
3. **Permutation test p < 0,05 pada trade terfilter**

Menurunkan ambang karena "BTC aset berbeda" adalah pelanggaran telanjang. Ambangnya
tidak bergerak.

**Kurva sensitivitas dilaporkan sebagai diagnostik**, sama seperti H-6. Bila hanya
0,713 yang bekerja dan tetangganya tidak, itu tanda kebetulan dan akan dinyatakan
demikian meski verdict formalnya lulus.

**Konsekuensi kedua arah, ditetapkan sekarang:**

- **LULUS** → filter kekuatan sinyal adalah mekanisme lintas-aset, bukan artefak emas.
  Ia menjadi komponen pertama proyek ini yang lolos uji yang membunuh H-1. Langkah
  berikutnya: walk-forward Fase 4 dan deflated Sharpe Fase 5 atas strategi terfilter.
- **GAGAL** → filter diperlakukan **spesifik-emas**, persis seperti V3. Ia boleh tetap
  dipakai untuk XAUUSDm dengan status "belum tergeneralisasi", tetapi klaim bahwa ia
  mekanisme umum dicabut, dan tidak boleh diterapkan ke instrumen lain tanpa uji baru.

Trial yang akan ditambahkan: **1** → kumulatif 67 → 68.

---

## HIERARKI PRIORITAS LAPISAN — ABSOLUT DAN TIDAK BISA DITAWAR (2026-09-07)

Ditetapkan atas permintaan pemilik proyek: urutan prioritas antar-lapisan harus jelas
dan absolut, sehingga saat lapisan bertentangan, jelas mana yang didahulukan. Ini
**menolak** penyelesaian konflik lewat pembobotan kabur di mana hasil akhirnya tidak
bisa ditelusuri ke lapisan mana yang sebenarnya memutuskan.

**Aturan pokok: lapisan di atas MEMVETO lapisan di bawah. Veto bersifat final —
lapisan bawah tidak pernah bisa membatalkannya dengan skor yang lebih tinggi.**

### Tingkat 0 — KESELAMATAN MODAL. Mengalahkan segalanya, tanpa pengecualian.

| # | Gerbang | Sumber |
|---|---|---|
| 0.1 | `CONFIG.unverified()` tidak kosong → **live DILARANG** | `bot/config.py` |
| 0.2 | Kill switch drawdown 16,0% tertembus → berhenti total sampai tinjauan manusia | `risk.py` |
| 0.3 | Limit kerugian harian 2,5% tertembus → berhenti sampai hari berikutnya | `risk.py` |
| 0.4 | `hard_lot_cap = 0,10` → tidak pernah boleh dilampaui | `risk.py` |
| 0.5 | `min_margin_level_pct = 300` | `risk.py` |

Sinyal sesempurna apa pun **tidak** boleh menembus tingkat ini. Butir 0.4 naik
kepentingannya sejak leverage akun diketahui *unlimited*: margin call tidak lagi bisa
menangkap bug sizing, sehingga `hard_lot_cap` menjadi pelindung terakhir yang nyata.

### Tingkat 1 — GERBANG EKSEKUSI. Keselamatan operasional, bukan alpha.

| # | Gerbang |
|---|---|
| 1.1 | `terminal_info().trade_allowed` harus True |
| 1.2 | Spread ≤ `max_spread_points` (0,26 — dikalibrasi dari p95 tick nyata) |
| 1.3 | Jam perdagangan 07:00–21:00 UTC |
| 1.4 | Blackout news high-impact (30 mnt sebelum, 15 mnt sesudah) |
| 1.5 | `flat_before_weekend = True` |

Gagal salah satu → FLAT, apa pun kata analisis. Tingkat ini **tidak menilai kualitas
sinyal**; ia menilai apakah eksekusi aman.

### Tingkat 2 — LAPISAN ANALISIS. Diurutkan menurut KEKUATAN BUKTI, bukan selera.

Urutan di sini bukan pendapat: ia mengikuti seberapa keras tiap komponen telah diuji.

| Urutan | Lapisan | Peran | Bukti |
|---|---|---|---|
| **2.1** | Filter kekuatan sinyal M15 (≥ 0,713) | "entry ini layak atau tidak" | **H-6: PF 1,057→1,238, p=0,0012, kokoh 5/5 ambang, diuji OOS** |
| **2.2** | Filter tren D1 (EMA200) | "boleh ada eksposur atau tidak" | V1: DD emas 45%→26%, BTC 83%→65%, lulus 5/10 aset |
| **2.3** | Arah teknikal (EMA/ADX) | sisi posisi | dasar seluruh desain; sendirian PF 0,961 |
| **2.4** | Bias fundamental | menggeser arah | **lemah** — 2/30 event signifikan; mode `gate` inert (22,6% minggu, +71) |

**Konsekuensi yang harus dijalankan konsisten:**

- **2.1 memveto 2.3.** Bila kekuatan sinyal di bawah ambang, arah teknikal tidak
  dipakai sama sekali — bukan diperkecil lotnya. H-6 menunjukkan trade berkeyakinan
  rendah bukan sekadar kurang menguntungkan, melainkan **menghapus** seluruh untung
  dari trade berkeyakinan tinggi (−6.928 −5.636 −1.188 vs +6.982).
- **2.4 tidak pernah memveto 2.1 atau 2.2.** Bukti fundamental terlalu lemah untuk
  membatalkan keputusan yang buktinya lebih kuat. Ia boleh menggeser arah, tidak boleh
  memaksa masuk.
- **Posisi 2.2 — DIUKUR (2026-09-07), hasilnya bernuansa dan diputuskan begini.**
  `scripts/scope_interaction.py` menjalankan dua uji yang memberi jawaban berbeda:

  | Uji | Hasil | |
  |---|---|---|
  | Redundansi terhadap 2.1 | phi = **+0,002**, Jaccard 0,403 | **LOLOS** — statistik independen, menyaring hal yang berbeda |
  | Nilai tambah di atas 2.1 | keyakinan tinggi searah D1 **+9,127**/trade (n=530) vs lawan D1 +3,348 (n=150), **t=0,989, p=0,3237** | **GAGAL** — arah benar, tidak signifikan |

  **Kegagalan uji kedua BUKAN bukti melawan 2.2, melainkan batasan data ujinya.**
  Pada data broker, **89,7% bar berada di atas EMA200 harian** — periode 2024–2026
  adalah bull emas, sehingga keranjang "lawan D1" hanya berisi 150 trade dan ujinya
  kekurangan daya. Filter tren memang dirancang bekerja di rezim yang **tidak ada**
  di data ini; bukti V1 yang sudah dimiliki (DD emas 45%→26%, BTC 83%→65%) justru
  berasal dari 2009–2025 yang memuat bear 2012–2015.

  **Keputusan:** 2.2 **tetap** dalam hierarki dengan peran yang dipersempit menjadi
  **pengurang drawdown di rezim bear**, bukan penambah return. Ia **tidak** boleh
  diklaim menambah nilai pada rezim bull, dan klaim itu tidak akan bisa diuji dengan
  data broker. Menghapusnya juga tidak benar: uji redundansi lolos telak, jadi ia
  bukan parameter mubazir.

  Aturan yang berlaku ke depan: **komponen yang perannya di rezim tertentu tidak boleh
  dinilai pada data yang tidak memuat rezim itu** — hasil "tidak signifikan" di sana
  adalah pernyataan tentang datanya, bukan tentang komponennya.

### Yang DILARANG masuk hierarki ini

Bukan karena selera, melainkan karena sudah diuji dan gugur:

| Ditolak | Alasan |
|---|---|
| Grid & turunannya | gagal geometris, makin bias makin buruk (v0.16) |
| Musiman Sep–Nov | p = 0,61, tidak ada efek (H-4) |
| `fundamental_only` | rugi, konsentrasi 100%, hanya aktif 6 minggu/tahun |
| Mode `gate` | praktis inert — 22,6% minggu, +71 total |
| Carry | dua kali gagal, ditutup sebagai kelas desain (H-2, H-3) |
| Sizing berskala keyakinan | H-5 menunjukkan yang bekerja adalah FILTER, bukan sizing |

**Aturan penjagaan:** menambahkan lapisan baru ke hierarki ini menuntut pra-registrasi
tersendiri yang lulus ambangnya sendiri. Lapisan tanpa bukti tidak boleh masuk "supaya
lengkap" — setiap lapisan tambahan adalah derajat kebebasan baru yang menaikkan
E[maxSR] dan memperberat pembuktian seluruh sistem.

---

**PRA-REGISTRASI H-6 — filter kekuatan sinyal, uji OUT-OF-SAMPLE (ditulis 2026-09-07, SEBELUM dijalankan):**

**Apa yang sedang diuji, dan mengapa ia sah.** H-5 menemukan hubungan monoton antara
`TechnicalView.strength` dan P&L, dengan bin teratas (strength ≥ 0,713) menghasilkan
+1,528 per trade sementara tiga bin di bawahnya merugi. Temuan itu **in-sample**:
ambang 0,713 adalah batas kuartil yang ditemukan DARI data XAUUSD eksternal 2009–2025.

Memakai ambang itu sebagai aturan dagang lalu melaporkan hasilnya pada data yang sama
adalah p-hacking. Yang sah adalah **mengunci ambangnya sekarang** lalu mengujinya pada
data yang **tidak pernah dipakai menemukannya**.

**Data uji: `data/bars_m15.csv` — broker XAUUSDm, 50.000 bar, 2024-07-24 s.d. 2026-09-04.**
Data ini memang sudah dipakai untuk hal lain (backtest 4 skenario, walk-forward, deflated
Sharpe, kalibrasi limit). Tetapi ia **tidak pernah menyentuh penemuan ambang 0,713** —
ambang itu murni berasal dari dataset eksternal, instrumen berbeda (XAUUSD spot vs
XAUUSDm broker), periode berbeda. Untuk hipotesis SPESIFIK ini, ia out-of-sample.
Batasan itu dinyatakan sekarang, bukan dijelaskan belakangan.

**Parameter dikunci — tidak boleh disetel setelah hasil terlihat:**

| | Nilai | Asal |
|---|---|---|
| Ambang strength | **0,713** | batas kuartil teratas H-5, dikunci apa adanya |
| Mode | `veto_only` | sama dengan seluruh uji desain M15 |
| Warmup | 3.300 bar M15 | agar EMA200 H4 terbentuk |
| Ekuitas awal | $10.000 | baku proyek |
| Limit risiko | dimatikan saat mengukur | BUKU_PUTIH §7.2.2 |

**Aturan filter.** Bila `strength < 0,713` pada bar keputusan, `Decision` dipaksa FLAT.
Tidak ada perubahan lain: arah, SL, TP, sizing tetap identik. Yang diuji **hanya**
apakah membuang trade berkeyakinan rendah memperbaiki hasil.

**Kriteria LULUS — ketiganya wajib:**

1. **Profit factor terfilter > 1,0** — strategi harus benar-benar menghasilkan uang,
   bukan sekadar rugi lebih sedikit.
2. **Total P&L terfilter > total P&L tanpa filter** — filternya harus menambah nilai,
   bukan hanya mengurangi aktivitas.
3. **Permutation test p < 0,05 pada trade terfilter** — hasilnya bukan kebetulan.

Gagal salah satu = gagal.

**Yang diharapkan terjadi bila temuan H-5 nyata:** jumlah trade turun drastis (di data
eksternal hanya 40% trade lolos ambang), profit factor naik melewati 1,0, dan total P&L
membaik meski trade jauh lebih sedikit.

**Kurva sensitivitas ambang akan dilaporkan sebagai DIAGNOSTIK, bukan untuk memilih.**
Verdict ditentukan **hanya** oleh ambang 0,713 yang dikunci di atas. Kurva itu ada untuk
menunjukkan apakah hasilnya rapuh terhadap pilihan ambang — bila hanya 0,713 yang bekerja
dan tetangganya tidak, itu tanda kebetulan, dan akan dinyatakan demikian meski verdict
formalnya lulus.

**Yang TIDAK boleh dilakukan bila gagal:** mencoba ambang lain, mengganti mode, memakai
`FundamentalView.confidence` sebagai gantinya, atau berpindah ke potongan periode yang
lebih menguntungkan. Semua itu pemindaian. Bila gagal, filter kekuatan sinyal ditutup
sebagai kelas desain dan temuan H-5 dicatat sebagai artefak in-sample.

Trial yang akan ditambahkan: **1** → kumulatif 66 → 67.

---

**HASIL H-6 (dijalankan 2026-09-07) — LULUS, dan kokoh terhadap pilihan ambang:**

Data uji: broker XAUUSDm 50.000 bar M15, 2024-07-24 s.d. 2026-09-04.

| | tanpa filter | terfilter (≥ 0,713) | selisih |
|---|---|---|---|
| Jumlah trade | 1.498 | 887 | −611 |
| Total P&L | +$2.435,1 | **+$7.591,5** | +$5.156,4 |
| Return | +24,35% | **+75,91%** | +51,56% |
| Profit factor | 1,057 | **1,238** | +0,181 |
| Win rate | 34,5% | 38,1% | +3,6 |
| Max drawdown | 27,44% | **18,69%** | −8,75 |
| Sharpe | 0,557 | **1,552** | +0,995 |
| permutation p | 0,1575 | **0,0012** | signifikan |

| Kriteria (dikunci di muka) | Hasil | |
|---|---|---|
| PF terfilter > 1,0 | 1,238 | **LULUS** |
| P&L terfilter > tanpa filter | +7.591,5 vs +2.435,1 | **LULUS** |
| permutation p < 0,05 | 0,0012 | **LULUS** |

**VERDICT H-6: LULUS.**

**Kurva sensitivitas — pengaman yang paling menentukan, dan ia lolos.**
Pra-registrasi menetapkan bahwa bila hanya ambang terkunci yang bekerja sementara
tetangganya tidak, itu tanda kebetulan dan harus dinyatakan demikian meski verdict
formalnya lulus. Yang terjadi sebaliknya:

| ambang | trade | P&L | PF | maxDD | p |
|---|---|---|---|---|---|
| 0,000 | 1.498 | +2.435 | 1,057 | 27,44% | 0,1575 |
| 0,200 | 1.360 | +4.664 | 1,106 | 24,51% | 0,0439 |
| 0,400 | 1.194 | +5.694 | 1,139 | 16,33% | 0,0198 |
| 0,500 | 1.101 | +4.741 | 1,132 | 17,87% | 0,0275 |
| 0,600 | 1.022 | +6.469 | 1,177 | 17,87% | 0,0065 |
| **0,713** | **887** | **+7.592** | **1,238** | 18,69% | **0,0012** |
| 0,800 | 807 | +6.644 | 1,240 | 13,40% | 0,0024 |
| 0,900 | 682 | +5.044 | 1,215 | 11,25% | 0,0067 |

**5 dari 5 ambang di rentang 0,5–0,9 menghasilkan PF > 1,0**, dan perbaikannya
kurang-lebih monoton dari 0,0 sampai ~0,713–0,8 lalu mendatar. Ini bukan artefak
satu titik. Drawdown juga turun monoton seiring ambang naik — konsisten dengan
mekanisme "buang sinyal lemah", bukan dengan kebetulan.

P&L per tahun terfilter: 2024 +477,5 · 2025 +2.940,6 · 2026 +4.173,4 — ketiganya positif.

**EMPAT KEBERATAN YANG HARUS DISEBUT, DAN TIDAK BOLEH DIKALAHKAN OLEH ANGKA DI ATAS:**

1. **Sharpe 1,552 masih JAUH di bawah E[maxSR](67 trial) ≈ 2,35.** Menurut standar
   Fase 5 proyek ini sendiri, hasil ini belum melewati koreksi multiple-testing.
   Ia lulus H-6, ia belum lulus Fase 5.

2. **Data broker bukan data perawan.** Ia tidak pernah menyentuh penemuan ambang
   0,713 — itu benar dan itulah yang membuat H-6 sah. Tetapi ia sudah dipakai untuk
   backtest 4 skenario, walk-forward, deflated Sharpe, dan kalibrasi limit. Ada
   bentuk kontaminasi yang lebih halus: karakteristik data ini sudah diketahui.

3. **2,11 tahun, satu fase bull.** Batasan yang sudah dikenal sejak v0.12 tetap
   berlaku penuh. Filter yang membuang sinyal lemah akan tampak baik di pasar
   trending; belum ada bukti ia bertahan di pasar menyamping.

4. **Ini pola kegagalan H-1 yang persis.** V3 lulus di emas lalu gugur di validasi
   silang-aset 4/10. Lulus pada satu aset dalam satu periode bull **bukan** bukti
   generalisasi, dan proyek ini sudah pernah tertipu olehnya.

**Langkah yang WAJIB sebelum ini boleh disebut edge**, berurut:
(a) validasi silang-aset pada `data/bars_btcusdt_m15.csv` — 152.442 bar M15, aset
    berbeda total, dan **belum pernah menyentuh ambang maupun desain ini**;
(b) walk-forward Fase 4 atas strategi terfilter;
(c) deflated Sharpe Fase 5 terhadap trial kumulatif.

Sebelum ketiganya, `validation.walkforward_passed` dan `deflated_sharpe_passed`
tetap **False** dan live tetap **DILARANG**.

Trial kumulatif: 66 → **67**.

---

**PRA-REGISTRASI H-5 — apakah kekuatan sinyal memprediksi hasil? (ditulis 2026-09-07, SEBELUM dijalankan):**

**Celah yang ditemukan di kode, bukan di ide.** `TechnicalView.strength` (0..1) dan
`FundamentalView.confidence` (0..1) dihitung di setiap bar, tetapi `Decision`
**tidak punya field untuk keduanya** — nilainya dibuang di batas sintesis. Akibatnya
`bot/risk.py` menetapkan `risk_per_trade_pct = 0,5` yang sama untuk setiap trade,
dan `max_open_positions = 1` melarang repetisi. Ukuran posisi karena itu **buta
terhadap keyakinan sinyalnya sendiri**, dan itu tidak pernah diuji.

**Mengapa prasyarat ini diuji lebih dulu, bukan strateginya.** Godaan alaminya adalah
langsung membangun sizing berskala keyakinan atau membuka posisi berulang saat
keyakinan tinggi. Tetapi bila `strength` tidak berhubungan dengan hasil, maka setiap
skema sizing berbasis `strength` **dijamin gagal secara aritmetika** — memperbesar
taruhan pada sinyal yang tidak prediktif hanya memperbesar variansnya, dan bila
ekspektasinya negatif (PF 0,961) ia memperbesar kerugian. Menguji prasyaratnya
menjawab seluruh keluarga desain dengan 1 trial, bukan satu per satu.

**Hipotesis tunggal.**

> Trade yang dibuka pada `strength` tinggi menghasilkan P&L rata-rata lebih baik
> daripada trade yang dibuka pada `strength` rendah.

**Metode.** Jalankan backtest M15 `veto_only` pada data eksternal XAUUSD 2009–2025
(desain yang sama dengan `ext_regime_test.py`), catat `strength` pada bar masuk tiap
trade, lalu bandingkan P&L bersih antar **kuintil strength**. Uji: korelasi Spearman
antara strength dan P&L, plus uji-t Welch kuintil teratas lawan terbawah.

**Kriteria LULUS — keduanya wajib:**

1. **Spearman ρ > 0 dengan p < 0,05** — hubungan monoton yang nyata, bukan kebetulan.
2. **P&L rata-rata kuintil teratas > kuintil terbawah, uji-t p < 0,05.**

**Prior yang harus disebut sekarang, bukan setelah hasil.** Bukti proyek sudah
mengarah ke kegagalan: uji grid berbias (trial 57–59) menemukan bahwa menaikkan
alokasi berdasarkan kekuatan tren memperburuk hasil **secara monoton** di tiga
tingkat kekuatan. Itu konteks geometri yang berbeda, tetapi arahnya sama. Bila H-5
gagal, ia mengkonfirmasi dan memperluas temuan itu — dan **seluruh keluarga
"perbesar/perbanyak posisi saat keyakinan tinggi" ditutup**, termasuk piramida,
scaling-in, dan sizing berskala confidence.

**Yang TIDAK boleh dilakukan bila gagal:** mencoba definisi strength lain, mengganti
jumlah kuintil, atau berpindah ke `FundamentalView.confidence` lalu melaporkan angka
yang lebih baik. Itu pemindaian. Bila gagal, keluarga ini ditutup.

Trial yang akan ditambahkan: **1** → kumulatif 65 → 66.

---

**HASIL H-5 (dijalankan 2026-09-07) — LULUS, pra-registrasi pertama yang lolos:**

**Dua bug ditemukan dan diperbaiki lebih dulu; keduanya wajib dicatat.**

*Bug 1 — warmup.* Jalan pertama gagal: `build_technical_view` butuh 200 bar H4
sementara warmup 60 bar M15 hanya menghasilkan 3. Diperbaiki ke 3.300 bar M15,
disamakan dengan `ext_regime_test.py` agar sebanding.

*Bug 2 — pencocokan meleset satu bar, dan ini yang mengubah kesimpulan.* Keputusan
diambil pada bar tertutup ke-i, tetapi order dieksekusi pada open bar ke-(i+1),
sehingga `trade.entry_time` menunjuk bar i+1. Versi pertama mencocokkan strength
langsung pada `entry_time` — mengambil bar yang keliru, dan karena engine hanya
memanggil `decision_fn` saat posisi datar, hanya **2.457 dari 11.426 trade (21,5%)**
yang terpasangkan. Sampel terpotong 79% dan bias. Diperbaiki dengan `searchsorted`
mundur satu langkah → **11.426 dari 11.426 (100%)**.

Perbedaan hasilnya besar dan menunjukkan mengapa bug itu material:

| | Versi ber-bug (21,5% sampel) | Versi benar (100% sampel) |
|---|---|---|
| Bin terkuat | −0,819 (rugi) | **+1,528 (untung)** |
| Bin terlemah | −25,115 | −3,031 |
| Spearman ρ | +0,229 | +0,051 |

Versi ber-bug melaporkan seluruh bin merugi. Versi benar menunjukkan bin teratas
**menguntungkan**. Kesimpulan yang ditarik dari sampel terpotong itu keliru arah.

**Hasil terkoreksi (XAUUSD ext 2009–2025, 11.426 trade, `veto_only`):**

| Bin | Rentang strength | n | P&L rata-rata | Total | Win% |
|---|---|---|---|---|---|
| Q1 | 0,000–0,188 | 2.286 | −3,031 | −6.928,5 | 29,4% |
| Q2 | 0,188–0,452 | 2.285 | −2,467 | −5.636,3 | 31,5% |
| Q3 | 0,452–0,713 | 2.285 | −0,520 | −1.188,3 | 33,3% |
| **Q4** | **0,713–1,000** | **4.570** | **+1,528** | **+6.982,1** | **36,0%** |

*(Empat bin, bukan lima: batas kuintil teratas berimpit karena banyak trade pada
strength = 1,0, sehingga dua bin teratas menyatu.)*

| Kriteria (dikunci di muka) | Hasil | |
|---|---|---|
| Spearman ρ > 0, p < 0,05 | ρ = +0,0513, p ≈ 0,0000 | **LULUS** |
| Q teratas > Q1, uji-t p < 0,05 | +1,528 vs −3,031, t = +4,594, p ≈ 0,0000 | **LULUS** |

**VERDICT H-5: LULUS.** Ini hipotesis pra-registrasi **pertama** yang lolos setelah
H-1 ditolak validasi silang-aset, H-2 dan H-3 gagal, dan H-4 gagal.

**Apa yang sebenarnya ditemukan — dan apa yang TIDAK.**

Yang ditemukan: kekuatan sinyal berhubungan monoton dengan hasil, dan bin teratas
menguntungkan. Aritmetika totalnya menjelaskan kegagalan desain M15 selama ini:
−6.928 − 5.636 − 1.188 + 6.982 = **−6.771**. Strategi rugi bukan karena sinyalnya
tidak punya isi, melainkan karena **tiga perempat trade diambil pada keyakinan yang
terlalu rendah**, dan kerugiannya menelan keuntungan sepertiga sisanya.

Yang TIDAK ditemukan, dan harus dinyatakan tegas:

1. **Ini BUKAN temuan tentang sizing.** Ia temuan tentang **filter**. Q1–Q3
   seharusnya tidak diperdagangkan sama sekali, bukan diperkecil lotnya. Pertanyaan
   awal — "buka posisi lebih banyak saat keyakinan tinggi" — tidak terjawab oleh ini
   dan masih memerlukan ujinya sendiri.
2. **Ambang 0,713 DITEMUKAN DARI DATA.** Ia batas kuartil, bukan angka yang
   ditetapkan di muka. Memakainya sebagai aturan dagang adalah persis p-hacking yang
   dokumen ini ada untuk mencegah. Mengubah temuan ini menjadi strategi menuntut
   **pra-registrasi baru** dengan ambang dikunci lebih dulu dan diuji pada data yang
   belum membentuknya — data broker M15 2024–2026 adalah kandidat, karena periodenya
   berbeda dan tidak dipakai menemukan ambang ini.
3. **ρ = 0,0513 sangat lemah.** Signifikansinya datang dari n = 11.426, bukan dari
   besarnya efek. Dengan sampel sebesar itu, hubungan yang nyaris tidak berarti
   secara ekonomi tetap akan lolos uji statistik. Jangan membaca p ≈ 0 sebagai
   "efeknya besar".

Trial kumulatif: 65 → **66** (kedua koreksi implementasi tidak menambah trial).

---

**PRA-REGISTRASI H-4 — musiman emas Sep–Nov (ditulis 2026-09-07, SEBELUM dijalankan):**

**Celah yang nyata.** Dari 64 trial, tidak satu pun menguji pola berulang tahunan.
Itu kelalaian, bukan keputusan sadar.

**Mengapa ini wilayah paling rawan p-hacking, dan bagaimana dihindari.** Memindai 12
bulan pada data 17–21 tahun berarti tiap bulan hanya punya 17–21 observasi. Pada
ambang 5%, memindai 12 sel menghasilkan ~0,6 "temuan" palsu semata-mata karena
kebetulan, dan bulan yang tampak terkuat hampir selalu lolos bila tidak dikoreksi.
Proyek ini sudah membayar pelajaran itu: diagnostik US10Y memindai 12 sel, menemukan
satu yang lolos |t| ≥ 2, dan catatan v0.14 menyimpulkan bahwa memilih sel setelah
melihat tabel adalah p-hacking meski arahnya masuk akal secara teori. Dua belas trial
habis tanpa satu pun diadopsi.

Karena itu **satu hipotesis ditetapkan di muka, bukan pindaian.** Biayanya 1 trial.

**Hipotesis tunggal.** Klaim musiman emas yang paling banyak dikutip adalah kekuatan
**September–November**: permintaan fisik musim pernikahan dan festival India (Diwali)
memuncak pada periode itu, ditambah pembangunan posisi setelah likuiditas tipis musim
panas. Mekanismenya dinyatakan lebih dulu, dan jendelanya ditetapkan dari mekanisme itu
— bukan dipilih karena terlihat bagus di data.

> Return emas pada jendela **1 September – 30 November** melebihi return pada sisa
> tahun, secara statistik dan secara ekonomi.

**Data.** `GC=F` emas berjangka harian 2005–2025 (21 pengamatan jendela) sebagai uji
utama — riwayat terpanjang yang dimiliki repo untuk emas. `XAUUSD` eksternal 2009–2025
dilaporkan sebagai pendamping, TETAPI ia bukan validasi independen karena periodenya
sebagian besar bertumpang tindih; disebut apa adanya, bukan diklaim sebagai konfirmasi.

**Kriteria LULUS — ketiganya wajib:**

1. **Return rata-rata Sep–Nov > return rata-rata sisa tahun**, dengan uji-t dua sampel
   **p < 0,05**.
2. **Positif di ≥ 60% tahun** (≥ 13 dari 21).
3. **Return rata-rata Sep–Nov > 2%** — ambang ekonomi, bukan hanya statistik. Di bawah
   ini efeknya tidak menutup biaya dan slippage untuk strategi yang hanya aktif 3 bulan.

**Uji plasebo lintas-aset — falsifikasi, bukan trial tambahan.** Jendela Sep–Nov yang
sama diterapkan ke perak, tembaga, minyak, dan S&P 500. Bila mekanismenya benar-benar
permintaan fisik emas India, efeknya harus **lebih kuat di emas** daripada di aset yang
tidak berhubungan. Bila Sep–Nov ternyata kuat merata di semua aset, itu bukan cerita
emas melainkan musiman pasar umum — dan klaim mekanismenya gugur meski angkanya lolos.

**Catatan yang harus disebut sekarang, bukan setelah hasil terlihat.** Dengan 21
observasi, daya ujinya rendah: efek sebesar 2% dengan simpangan baku jendela ~8% hanya
punya peluang kecil terdeteksi. Kegagalan karena kurang daya uji sudah bisa diperkirakan
dari sekarang, dan itu **bukan** alasan memperbesar jendela, mengganti bulan, atau
menambah aset setelah melihat hasil.

**Soal siklus 4 tahun BTC, yang juga ditanyakan.** Halving punya **3** pengamatan
lengkap (2012, 2016, 2020; 2024 belum selesai). Tiga titik tidak bisa diuji secara
statistik — pola apa pun dengan n = 3 tidak bisa dibedakan dari kebetulan. Ini tidak
menyatakan siklusnya tidak nyata; ia menyatakan proyek ini tidak punya cara
membuktikannya. Karena itu **tidak diuji**, dan ketiadaan uji itu dicatat di sini
supaya tidak dikira terlewat.

Trial yang akan ditambahkan: **1** → kumulatif 64 → 65.

---

**HASIL H-4 (dijalankan 2026-09-07) — dan satu bug yang harus dicatat lebih dulu:**

**Cacat spesifikasi pada jalan pertama.** Versi pertama `seasonality_sim.py`
membandingkan return **3 bulan** (Sep–Nov) dengan return **9 bulan** (sisa tahun)
secara mentah. Perbandingan itu dijamin timpang oleh panjang periodenya sendiri,
bukan oleh musiman. Hasilnya tampak dramatis dan menyesatkan: selisih −7,79% dengan
**p = 0,0441** — seolah Sep–Nov secara signifikan LEBIH BURUK.

Yang membongkarnya adalah **uji plasebo**: seluruh lima aset menghasilkan "efek
negatif" seragam (emas −7,79%, perak −10,46%, tembaga −8,30%, minyak −15,42%,
S&P −3,48%). Keseragaman lintas aset yang tidak berhubungan itu adalah tanda khas
artefak, bukan temuan. Uji plasebo dipasang untuk memfalsifikasi klaim mekanismenya,
dan yang pertama ia falsifikasi justru kode saya sendiri.

Diperbaiki ke perbandingan **return bulanan**, netral terhadap panjang periode:
63 bulan jendela lawan 188 bulan sisanya, bukan 21 lawan 21. Ini koreksi implementasi
atas hipotesis yang SAMA, sehingga **tidak menambah trial** — kumulatif tetap 65.

**Hasil terkoreksi (GC=F 2005–2025, 21 tahun):**

| | Sep–Nov | Sisa tahun |
|---|---|---|
| Return per bulan | **+0,743%** | **+1,149%** |
| Simpangan baku | 5,69% | 4,51% |

Selisih **−0,406%/bulan**, t = −0,514, **p = 0,6083**. Tahun positif **11/21 = 52%**.

| Kriteria | Ambang | Hasil | |
|---|---|---|---|
| Sep–Nov > sisa tahun, p < 0,05 | | −0,406%/bln, p = 0,6083 | **GAGAL** |
| tahun positif ≥ 60% | | 52% | **GAGAL** |
| rata-rata jendela > 2% | | +2,25% | LULUS |

**VERDICT H-4: GAGAL.**

**Perbedaan antara versi ber-bug dan versi benar adalah temuannya sendiri.** Yang
ber-bug melaporkan efek negatif yang signifikan (p = 0,044); yang benar melaporkan
**tidak ada efek sama sekali** (p = 0,61). Sep–Nov tidak lebih baik dan tidak lebih
buruk dari bulan mana pun — 52% tahun positif adalah lemparan koin.

**Uji plasebo pada versi terkoreksi, dan ini menutup klaim mekanismenya:**

| Aset | Selisih Sep–Nov | p |
|---|---|---|
| Emas | −0,406%/bln | 0,608 |
| Perak | −0,811%/bln | 0,557 |
| Tembaga | −0,979%/bln | 0,412 |
| Minyak | −3,541%/bln | 0,023 |
| S&P 500 | +0,085%/bln | 0,903 |

**Tidak satu pun aset menunjukkan efek Sep–Nov positif.** Satu-satunya yang
signifikan adalah minyak, arahnya negatif, dan dari lima uji satu temuan pada
p ≈ 0,02 adalah persis yang diperkirakan muncul secara kebetulan.

**Kesimpulan.** Klaim "September bulan kuat untuk emas" — salah satu klaim musiman
paling banyak dikutip di media trading — **tidak ada dalam data 2005–2025**. Bukan
lemah, bukan terbalik: tidak ada. Cerita permintaan pernikahan India tidak terbaca
sama sekali pada harga.

Ini hasil yang berguna meski negatif: ia menutup satu kelas klaim yang beredar luas,
dengan biaya 1 trial dan bukan 12 seperti bila keduabelas bulan dipindai.

**Siklus 4 tahun BTC tetap TIDAK diuji**, sesuai yang sudah dinyatakan di
pra-registrasi: n = 3 tidak bisa diuji secara statistik.

Trial kumulatif: 64 → **65** (koreksi implementasi tidak menambah).

---

**PRA-REGISTRASI H-3 — FX carry semesta G10 (ditulis 2026-09-07, SEBELUM dijalankan):**

*Ditulis setelah H-2 gagal, dan justru karena itu setiap pilihan di bawah harus bisa
dibenarkan tanpa merujuk hasil H-2. Yang boleh menjadi alasan hanyalah dua hal:
spesifikasi baku literatur, atau ketersediaan data. Bukan angka yang baru dilihat.*

**Mengapa uji ini sah, dan kapan ia menjadi tidak sah.** H-2 gagal dengan Sharpe
0,266 — hanya 0,034 di bawah ambang. Menambah mata uang sampai lulus adalah
p-hacking, dan H-2 sendiri melarangnya. Yang membuat H-3 berbeda: **keterbatasan
semesta 4 mata uang sudah ditulis sebagai kelemahan di pra-registrasi H-2 SEBELUM
data disentuh**, dan semesta 10–20 mata uang adalah spesifikasi baku carry di
literatur sejak Lustig–Verdelhan, bukan angka yang ditemukan setelah melihat hasil.

Uji ini menjadi tidak sah bila gagal lalu diulang lagi dengan semesta yang diperbesar
kembali. **H-3 adalah kesempatan terakhir untuk carry di proyek ini.** Bila gagal,
kesimpulannya ditulis apa adanya dan carry ditutup sebagai kelas desain.

**Yang diubah dari H-2: HANYA ukuran semesta.** Rebalans, biaya, aturan `.shift(1)`,
dan ketiga ambang kelulusan dipertahankan identik, supaya yang diuji benar-benar satu
variabel — apakah kegagalan H-2 disebabkan kurangnya daya uji.

| | H-2 | H-3 |
|---|---|---|
| Semesta | 4 mata uang | **10 (G10)** |
| Posisi | long 1 / short 1 | **long 3 / short 3** |
| Rebalans | mingguan | mingguan *(sama)* |
| Biaya | 0,02%/perubahan | 0,02% *(sama)* |
| Ambang | Sharpe>0,30, p<0,05, tahun+ ≥60% | *(sama persis)* |

Long-3/short-3 bukan pilihan bebas: dengan 10 mata uang, 1-lawan-1 tetap
terkonsentrasi dan tidak memanfaatkan semestanya, sementara tertile adalah bentuk
baku di literatur. Ditetapkan sekarang, bukan setelah melihat hasil.

**Semesta G10:** USD, EUR, JPY, GBP, AUD, NZD, CAD, CHF, SEK, NOK.

**Suku bunga — SATU definisi seragam untuk semua, dan ini koreksi metodologis atas H-2.**
Semuanya memakai `IR3TIB01*M156N` (interbank 3 bulan, OECD). H-2 mencampur Fed Funds,
ECB deposit facility, dan OECD immediate rate; definisi yang berbeda punya premi
berjangka dan premi kredit yang berbeda, sehingga mata uang yang diukur dengan seri
"lebih tinggi" akan **sistematis naik peringkat** tanpa alasan ekonomi. Itu bias yang
langsung menyentuh sinyalnya. Diperbaiki di sini bukan karena hasilnya buruk melainkan
karena konstruksinya memang keliru.

**Periode: 2006-05-15 s.d. 2026-01-01** (≈19,6 tahun). Kedua batas ditentukan
**ketersediaan data**, bukan hasil: AUDUSD baru mulai 2006-05-15, dan seri suku bunga
EUR/GBP berakhir 2026-01. Menarik lebih jauh menuntut forward-fill 8 bulan pada masa
suku bunga bergerak — itu mengarang data.

**Konstruksi (identik H-2 kecuali jumlah posisi):**

    return memegang mata uang X (dalam USD) = perubahan kurs X/USD + bunga X
    Tiap rebalans mingguan, dari suku bunga bar TERTUTUP kemarin:
      LONG 3 mata uang berimbal hasil tertinggi (bobot 1/3 masing-masing)
      SHORT 3 mata uang berimbal hasil terendah (bobot 1/3 masing-masing)

**Kriteria LULUS — sama persis dengan H-2, ketiganya wajib:**

1. **Sharpe > 0,30**
2. **permutation p < 0,05**
3. **tahun positif ≥ 60%**

Menurunkan ambang setelah H-2 nyaris lolos adalah pelanggaran paling telanjang
terhadap dokumen ini. Ambangnya tidak bergerak.

**Yang diharapkan tetap terjadi:** carry crash 2008 dan 2020. Drawdown besar di
tahun-tahun itu adalah karakteristik premi, bukan alasan menolak — sama seperti H-2.

Trial yang akan ditambahkan: **1** → kumulatif 63 → 64.

---

**HASIL H-3 (dijalankan 2026-09-07, setelah pra-registrasi di atas dikunci):**

Periode 2006-05-15 s.d. 2025-12-31 — 5.083 hari, 20,2 tahun, 10 mata uang.

Peringkat imbal hasil rata-rata: NZD 3,41% · AUD 3,19% · NOK 2,49% · GBP 1,95% ·
USD 1,88% · CAD 1,67% · EUR 1,14% · SEK 1,06% · **JPY 0,26% · CHF 0,13%**. Struktur
pendanaan klasik muncul apa adanya — yen dan franc di dasar, dolar Australia dan
Selandia Baru di puncak.

| Kriteria (dikunci di muka) | Ambang | Hasil | |
|---|---|---|---|
| Sharpe | > 0,30 | **0,299** | **GAGAL** |
| permutation p | < 0,05 | **0,0921** | **GAGAL** |
| tahun positif | ≥ 60% | 15/20 = 75% | LULUS |

Return kumulatif +71,14%, CAGR +2,77%, max DD 27,07%, turnover 0,3/th.

**VERDICT H-3: GAGAL.**

**Sharpe meleset 0,001 dari ambang. Itu tetap gagal, dan pembulatan apa pun ke arah
"praktis lolos" akan meruntuhkan seluruh dasar metodologi dokumen ini.** Ambang
ditetapkan sebelum data disentuh justru supaya jarak sedekat ini tidak bisa
diperdebatkan setelah fakta. Angka 0,299 dicatat apa adanya.

**Tetapi kegagalan yang sebenarnya bukan di situ, dan ini penting agar tidak salah
dibaca.** Yang menentukan adalah p = 0,0921. Seandainya Sharpe 0,31 sekalipun,
p sebesar itu berarti hasilnya **tidak bisa dibedakan dari keberuntungan**. Jadi ini
bukan "nyaris berhasil" melainkan "arahnya benar, besarannya tidak terbukti".

**Hipotesis daya uji TERKONFIRMASI — dan tetap tidak cukup.** H-2 memperkirakan
kegagalannya disebabkan semesta yang terlalu kecil. Memperbesar semesta memperbaiki
**setiap** dimensi, persis seperti diperkirakan:

| | H-2 (4 mata uang) | H-3 (G10) |
|---|---|---|
| Sharpe | 0,266 | **0,299** |
| p-value | 0,1056 | **0,0921** |
| tahun positif | 68% | **75%** |
| max drawdown | 50,96% | **27,07%** |
| kerugian 2008 | −32,2% | **−18,9%** |

Diversifikasi bekerja: drawdown terburuk hampir separuh, dan carry crash 2008 jauh
lebih ringan. Arahnya benar di enam dari enam dimensi. Preminya tetap terlalu tipis
untuk dibuktikan pada periode ini.

**Konteks yang layak dicatat, dan bukan pembelaan.** Periode 2006–2025 didominasi
suku bunga nol di hampir seluruh dunia setelah 2008. Carry membutuhkan **dispersi**
suku bunga, dan dispersi itu memang menyempit drastis — terlihat langsung di tabel
peringkat: JPY 0,26% dan CHF 0,13% berhadapan dengan NZD 3,41%, jauh lebih rapat
daripada era 1980–2007 yang menjadi dasar literatur carry. Ini penjelasan mekanis,
bukan alasan menolak verdict. Pra-registrasi menetapkan periodenya dari ketersediaan
data, dan hasil pada periode itu adalah hasil.

**CARRY DITUTUP SEBAGAI KELAS DESAIN.** Pra-registrasi H-3 menetapkan sendiri bahwa
ini kesempatan terakhir. Semesta sudah G10 dengan definisi suku bunga seragam —
spesifikasi baku literatur. Memperbesar semesta lagi (menambah mata uang berkembang
berimbal tinggi) setelah dua kegagalan berturut-turut adalah p-hacking, dan
konsekuensinya akan langsung terlihat: E[maxSR] naik lagi sementara buktinya tidak.
**Jangan diulang oleh sesi berikutnya.**

Trial kumulatif: 63 → **64**.

---

**PRA-REGISTRASI H-2 — FX carry (ditulis 2026-09-07, SEBELUM skrip dijalankan):**

*Ditulis sebelum `scripts/carry_sim.py` ada hasilnya. H-1 sudah membuktikan disiplin
ini bekerja: ia tidak mencegah hasil positif palsu muncul, ia mencegahnya dipercaya.*

**Mengapa carry, dan mengapa ia berbeda kelas dari 62 trial sebelumnya.**
Seluruh percobaan proyek ini — tren M15, grid, grid berbias, vol targeting, event
study makro, DXY, COT, US10Y — menebak **arah harga**. Semuanya gagal, dan
kegagalannya konsisten lintas rezim dan lintas aset.

Carry tidak menebak apa pun. Ia memungut **selisih suku bunga**: memegang mata uang
berimbal hasil tinggi, didanai mata uang berimbal hasil rendah. Imbalannya datang
bukan dari prediksi yang benar melainkan dari premi risiko yang dibayar pihak lain —
kompensasi karena menanggung risiko bahwa mata uang berimbal tinggi anjlok.

Dasar empirisnya adalah **forward premium puzzle**, salah satu anomali paling banyak
direplikasi dalam literatur keuangan internasional sejak 1980-an: mata uang berbunga
tinggi secara sistematis TIDAK terdepresiasi cukup untuk menghapus keunggulan
bunganya. Ini bukan pola yang ditemukan lewat pencarian pada data proyek ini; ia
sudah ada di literatur jauh sebelum proyek ini dimulai.

**Semesta.** Empat mata uang: USD, EUR, JPY, GBP. Terbatas pada yang bisa
diperdagangkan lewat tiga pasangan yang datanya sudah ada (EURUSD, USDJPY, GBPUSD).
Ini semesta yang KECIL — carry klasik memakai 10–20 mata uang — dan keterbatasan itu
dicatat di muka sebagai kelemahan, bukan dijelaskan belakangan bila hasilnya buruk.

**Sumber suku bunga (FRED, semuanya sudah diunduh):**

| Mata uang | Seri | Frekuensi |
|---|---|---|
| USD | `DFF` Fed Funds efektif | harian |
| EUR | `ECBDFR` ECB deposit facility | harian |
| JPY | `IRSTCI01JPM156N` immediate rate | bulanan |
| GBP | `IRSTCI01GBM156N` immediate rate | bulanan |

Keempatnya suku bunga jangka sangat pendek yang terkait kebijakan, tetapi **tidak
persis definisi yang sama** — itu sumber galat yang disebut di muka. Seri bulanan
di-forward-fill ke harian; suku bunga kebijakan memang bergerak lambat sehingga
interpolasi tidak menyembunyikan informasi, tetapi ia tetap asumsi.

**Konstruksi, ditetapkan penuh sebelum dijalankan:**

    return memegang mata uang X (dalam USD) = perubahan kurs X/USD + bunga X
    USD sendiri                              = bunga USD saja

    Tiap rebalans mingguan:
      - peringkatkan 4 mata uang menurut suku bunga bar TERTUTUP kemarin
      - LONG mata uang peringkat teratas, SHORT peringkat terbawah
      - bobot sama, eksposur bruto tetap

Sinyal memakai `.shift(1)` — aturan arsitektur #4. Rebalans mingguan disamakan
dengan H-1 supaya keduanya sebanding, bukan karena mingguan terlihat lebih baik.

**Biaya.** 0,02% per perubahan eksposur, angka seragam yang sama seperti uji
silang-aset H-1. Konservatif: spread EURUSD nyata jauh di bawah itu.

**Kriteria LULUS — dikunci sekarang, ketiganya wajib:**

1. **Sharpe > 0,30** — di bawah ini premi terlalu tipis untuk layak diperdagangkan
   setelah biaya nyata dan risiko operasional.
2. **permutation test p < 0,05** — returnnya bukan kebetulan.
3. **tahun positif ≥ 60%** — konsistensi, bukan satu periode beruntung.

Gagal salah satu = gagal. Tidak ada pembanding beli-dan-tahan di sini karena carry
adalah strategi long-short: returnnya SUDAH merupakan kelebihan di atas kas.

**Yang diharapkan gagal, dan itu bagian dari hipotesisnya.** Carry runtuh keras saat
krisis — 2008 dan 2020 adalah *carry crash* terkenal, ketika mata uang pendanaan
(JPY) menguat tajam. Jendela 2005–2026 memuat keduanya dengan sengaja. Drawdown
besar di tahun-tahun itu BUKAN alasan menolak hasil; ia karakteristik premi ini.
Yang akan menolak hasil adalah gagal memenuhi ketiga ambang di atas.

**Yang TIDAK boleh dilakukan setelah melihat hasil:** mengganti sumber suku bunga,
mengubah frekuensi rebalans, menambah/mengurangi mata uang, atau menyaring periode
krisis. Semua itu mengubah satu hipotesis menjadi pemindaian.

Trial yang akan ditambahkan: **1** → kumulatif 62 → 63.

---

**HASIL H-2 (dijalankan 2026-09-07, setelah pra-registrasi di atas dikunci):**

Periode 2005-01-03 s.d. 2026-09-07 — 5.618 hari, 22,3 tahun.

Suku bunga rata-rata: USD 1,86% · GBP 1,96% · EUR 0,81% · **JPY 0,11%**. JPY nyaris
selalu menjadi mata uang pendanaan, persis seperti yang diperkirakan literatur.

| Metrik | Nilai |
|---|---|
| Return kumulatif | **+103,15%** |
| CAGR | +3,32% |
| Sharpe | **0,266** |
| Sortino | 0,319 |
| Max drawdown | **50,96%** |
| Turnover/tahun | 0,4 (biaya total hanya 0,20% modal) |

**Terhadap ketiga ambang yang dikunci di muka:**

| Kriteria | Ambang | Hasil | |
|---|---|---|---|
| Sharpe | > 0,30 | 0,266 | **GAGAL** |
| permutation p | < 0,05 | 0,1056 | **GAGAL** |
| tahun positif | ≥ 60% | 15/22 = 68% | LULUS |

**VERDICT H-2: GAGAL.**

**Bentuk kegagalannya perlu dicatat dengan tepat, dan itu bukan pembelaan.**
Ketiga angka mengarah ke arah yang BENAR — return positif, 68% tahun positif,
Sharpe positif — tetapi besarannya tidak bisa dibedakan dari keberuntungan
(p = 0,1056). Ini kegagalan karena **kurang daya uji**, bukan karena preminya
bergerak berlawanan arah. Perbedaan itu faktual dan bisa dibaca langsung dari
tabel; ia tetap tidak mengubah verdict.

**Perilaku krisisnya persis seperti yang dinyatakan di muka.** Pra-registrasi
menulis bahwa carry runtuh keras saat krisis dan bahwa itu karakteristik, bukan
alasan menolak. Yang terjadi: **2008 −32,2%**, 2010 −22,5%, 2016 −17,3% — carry
unwind klasik ketika JPY sebagai mata uang pendanaan menguat tajam. Max drawdown
50,96% adalah harga dari premi ini, dan ia muncul apa adanya.

**Keterbatasan yang sudah disebut SEBELUM dijalankan, dan karenanya boleh dikutip
sekarang:** semesta 4 mata uang jauh lebih kecil dari carry klasik yang memakai
10–20. Dengan hanya satu posisi long dan satu short, portofolionya tidak
terdiversifikasi sama sekali dan seluruh hasil bergantung pada segelintir pasangan.
Itu menjelaskan Sharpe rendah dan p besar tanpa perlu mengarang penjelasan baru.

**Yang TIDAK dilakukan.** Sharpe 0,266 hanya 0,034 di bawah ambang, dan menambah
satu-dua mata uang kemungkinan besar membuatnya lulus. **Itu tidak dijalankan.**
Menyetel semesta setelah melihat hasil mengubah satu hipotesis menjadi pemindaian,
dan pra-registrasi ini sendiri melarangnya secara eksplisit.

**Jalan yang sah bila carry ingin diuji dengan benar:** pra-registrasi BARU dengan
semesta 10–20 mata uang — spesifikasi baku di literatur, bukan sesuatu yang
ditemukan setelah melihat hasil ini. Itu menuntut data FX tambahan (AUD, NZD, CAD,
CHF, SEK, NOK, dan mata uang berkembang) yang belum ada di repo. Ia menjadi trial
baru dengan ambangnya sendiri, dan harus ditulis sebagai H-3 sebelum data disentuh.

Trial kumulatif: 62 → **63**.

---

**PRA-REGISTRASI H-1 — overlay vol targeting + filter tren harian (ditulis 2026-09-07, SEBELUM skrip dijalankan):**

*Bagian ini ditulis sebelum `scripts/vol_target_sim.py` ada hasilnya. Tujuannya persis
seperti tujuan dokumen ini sejak awal: mengunci kriteria sebelum melihat angka. Bila
hasilnya nanti mengecewakan, yang boleh berubah adalah kesimpulan, bukan ambang di bawah.*

**Mengapa arah ini, dan mengapa sekarang.** Setelah 59 trial, pembanding yang paling penting
ternyata belum pernah diukur dengan benar. Beli-dan-tahan emas 2009–2025: **+368,6% kumulatif,
CAGR +9,63%/th, Sharpe 0,658, max DD 45,1%, return/DD 8,18.** Strategi M15 pada periode yang
sama: −55%. Selisihnya 423 poin persentase.

Dua hal membuat perbandingan itu makin timpang. Pertama, beli-dan-tahan adalah **hipotesis
tunggal tanpa pencarian**, sehingga ia tidak membayar denda multiple-testing sama sekali —
sementara strategi hasil pencarian sekarang harus melewati E[maxSR](59) ≈ 2,33. Kedua, ada
hubungan monoton di data proyek sendiri yang belum pernah dinamai:

| Timeframe sinyal | Trade/tahun | Sharpe |
|---|---|---|
| M15 | ~760 | −0,35 |
| H4 | ~69 | +0,248 |
| Beli-tahan (0 trade) | 0 | +0,658 |

Setiap penurunan frekuensi menaikkan Sharpe tanpa pengecualian. Itu tanda seretan biaya yang
berskala dengan frekuensi, bukan derau. D1 adalah titik yang belum diuji di antara keduanya.

**Hipotesis yang diuji (satu, ditetapkan di muka).**

> Eksposur long emas yang disaring filter tren harian dan diukur dengan vol targeting
> menghasilkan **return/max-DD** yang lebih baik daripada beli-dan-tahan pada 2009–2025,
> karena filter tren menghindari fase bear panjang (sumber DD 45,1%) dan vol targeting
> menstabilkan risiko per satuan waktu.

Ini bukan klaim menemukan inefisiensi. Ia klaim bahwa **profil risiko** dari drift yang sudah
terbukti ada bisa diperbaiki — kategori yang berbeda dari 59 trial sebelumnya, yang semuanya
memburu alpha arah intraday.

**Parameter ditetapkan di muka, bukan dicari.** Semua angka berikut dipilih dari praktik
standar industri (managed futures/CTA, risk parity), bukan dari pemindaian pada data ini:

| Parameter | Nilai | Alasan penetapan |
|---|---|---|
| Timeframe sinyal | D1 | titik yang belum diuji pada hubungan monoton di atas |
| Filter tren | `close > EMA200` harian | konvensi paling umum untuk rezim bull/bear jangka panjang |
| Jendela vol realisasi | 20 hari | ±1 bulan bursa, konvensi standar |
| Target volatilitas | 15% tahunan | mendekati vol jangka panjang emas; bukan hasil fitting |
| Batas eksposur | 1,5× | mencegah leverage absurd saat vol sangat rendah |
| Rebalans | mingguan | memotong turnover ~5× dibanding harian; biaya tetap dimodelkan |

**Tiga varian, untuk memisahkan sumbangan tiap komponen** — logika yang sama dengan
perbandingan empat mode di §8.4, yaitu selisih antar-baris pada data yang sama adalah
kontribusi terukur, bukan angka yang ditebak:

    V1  filter tren saja      (ukuran tetap)
    V2  vol targeting saja    (selalu long)
    V3  keduanya

**Kriteria lulus — dikunci sekarang.** Varian dinyatakan berhasil hanya bila melewati
**ketiganya** terhadap beli-dan-tahan pada periode yang sama:

1. return/DD > **8,18**
2. Sharpe > **0,658**
3. max DD < **45,1%**

Gagal salah satu = gagal. Bila ketiga varian gagal, kesimpulan yang diambil adalah bahwa
bot ini tidak menambah nilai di atas memegang emas — dan itu ditulis apa adanya, bukan
diikuti percobaan ke-63.

**Yang TIDAK boleh dilakukan setelah melihat hasil:** menyetel target volatilitas, panjang
EMA, jendela vol, atau frekuensi rebalans lalu melaporkan angka yang lebih baik. Itu akan
mengubah satu hipotesis pra-registrasi menjadi pemindaian, dan menambah trial ke penyebut
deflated Sharpe. Bila penyetelan memang diinginkan, ia harus dijalankan sebagai walk-forward
terpisah dengan data uji yang belum tersentuh.

Trial yang akan ditambahkan: **3** (V1, V2, V3) → kumulatif 59 → 62.

---

**HASIL H-1 (dijalankan 2026-09-07, setelah pra-registrasi di atas dikunci):**

| Varian | Return | CAGR | Sharpe | Sortino | Max DD | Return/DD | Turnover/th |
|---|---|---|---|---|---|---|---|
| beli-dan-tahan | +368,6% | +9,63% | 0,658 | 0,909 | 45,08% | 8,18 | 0 |
| V1 filter tren | +299,4% | +8,59% | 0,698 | 0,767 | **26,39%** | 11,34 | 4,2 |
| V2 vol target | **+577,9%** | +12,07% | 0,764 | **1,073** | 49,14% | 11,76 | 5,3 |
| V3 keduanya | +477,8% | +11,01% | **0,829** | 0,946 | 31,81% | **15,02** | 8,3 |

**Terhadap kriteria yang dikunci:** V1 **LULUS** ketiganya. V3 **LULUS** ketiganya
(return/DD 15,02 > 8,18; Sharpe 0,829 > 0,658; max DD 31,81% < 45,1%). V2 **GAGAL** —
max DD 49,14% melewati ambang, karena tanpa filter tren ia justru menaikkan eksposur
saat volatilitas rendah di tengah penurunan.

**Mekanismenya bekerja persis seperti yang dihipotesiskan.** Uji bear emas Okt-2012 s.d.
Des-2015, periode yang menjadi sumber DD 45% pada beli-dan-tahan:

| | Return periode bear | Max DD |
|---|---|---|
| beli-dan-tahan | −40,3% | 41,2% |
| V1 filter tren | **−13,5%** | **14,5%** |
| V2 vol target | −48,2% | 49,1% |
| V3 keduanya | −15,6% | 16,4% |

Tahun 2013 paling menonjol: emas −28,4%, V1 −1,2%, V3 −1,4%. Filter tren menghindari
hampir seluruh keruntuhan itu. Ini bukan artefak fitting — EMA200 ditetapkan di muka.

**BATASAN YANG MEMBUAT KLAIM INI BERSYARAT, dan harus disebut lebih dulu daripada
angka bagusnya.** Hasil dipecah ke sub-periode:

| Periode | beli-tahan (r/DD) | V3 (r/DD) | Kesimpulan |
|---|---|---|---|
| Penuh 2009–2025 | 8,18 | **15,02** | V3 unggul |
| Tanpa 2025 | 4,10 | **6,88** | V3 unggul |
| 2009–2020 | 2,35 | **7,38** | V3 unggul kuat |
| **2016–2025** | **14,07** | 7,30 | **V3 KALAH** |

Pada 2016–2025 — periode tanpa bear emas berkelanjutan — beli-dan-tahan menang telak.
Ini konsisten dengan mekanismenya, bukan bertentangan: **filter tren adalah asuransi.**
Ia memungut premi berupa whipsaw dan masuk-kembali yang terlambat di pasar bull
berkepanjangan, lalu membayar klaim saat bear datang. Bila tidak pernah ada bear di
periode itu, yang tercatat hanyalah preminya.

Dua biaya lain yang jelas terlihat dan tidak boleh disembunyikan:

- **Median return tahunan V3 (+5,9%) LEBIH RENDAH dari beli-dan-tahan (+10,6%),** dan
  tahun positifnya lebih sedikit (11/17 vs 12/17). Keunggulannya datang dari menghindari
  bencana, bukan dari return tipikal yang lebih tinggi. Di sebagian besar tahun, pemegang
  emas biasa akan mengungguli sistem ini.
- **Whipsaw nyata dan mahal.** 2021: emas −5,7% tapi V3 **−23,8%** karena harga berosilasi
  di sekitar EMA200. 2017: emas +12,5% tapi V3 −5,0%. Ini modus kegagalan baku trend
  following, hadir penuh di sini.

**Status: BUKAN edge yang terbukti.** Sharpe 0,829 jauh di bawah E[maxSR](62) ≈ 2,34.
Deflated Sharpe dirancang mengoreksi "terbaik dari N pencarian", dan V3 memang
pra-registrasi sehingga penalti itu tidak berlaku penuh — tetapi seleksi tetap ada di
tingkat *keluarga strategi*: arah ini dipilih setelah menyaksikan 59 kegagalan, dan diuji
pada data yang sudah berkali-kali dipakai. Karena itu ia belum boleh disebut edge.

**Yang TIDAK dilakukan, dan itu disengaja.** V2 unggul return/DD di **keempat** sub-periode
(termasuk 2016–2025: 16,37 vs 14,07) dan hanya gagal karena batas eksposur 1,5× menaikkan
DD-nya. Menurunkan `MAX_EXPOSURE` ke 1,0 kemungkinan besar membuatnya lulus. **Itu tidak
dilakukan**, karena menyetel parameter setelah melihat hasil akan membatalkan status
pra-registrasi dan mengubahnya menjadi pemindaian. Bila ingin diuji, ia harus jadi
pra-registrasi baru dengan data uji yang belum tersentuh.

**Langkah wajib berikutnya sebelum status naik:** terapkan desain yang **identik dan tanpa
perubahan parameter apa pun** pada BTC/USDT 2017–2025 (`data/bars_btcusdt_m15.csv`) —
satu-satunya data yang belum pernah tersentuh di proyek ini. Bila parameter yang sama
bekerja pada aset berbeda, itu bukti mekanismenya nyata dan bukan hasil penyesuaian
terhadap emas. Bila gagal, V3 harus diperlakukan sebagai spesifik-emas.

---

**VALIDASI SILANG-ASET — DIJALANKAN DAN GAGAL (2026-09-07):**

Desain identik, nol perubahan parameter, pada BTCUSDT 2017-08 s.d. 2025-03 (2.770 hari,
data yang belum pernah dipakai untuk apa pun di proyek ini). Biaya dikonfigurasi eksplisit
0,05% spread + 0,02% slippage karena kolom spread dataset itu nol — sesuai kewajiban di
CLAUDE.md agar hasilnya bukan fiksi.

| Varian | Return | CAGR | Sharpe | Max DD | Return/DD | Eksposur rata-rata |
|---|---|---|---|---|---|---|
| beli-dan-tahan | +1.905,5% | +48,49% | **0,761** | 83,42% | **22,84** | 1,00 |
| V1 filter tren | +1.209,4% | +40,38% | 0,747 | 65,20% | 18,55 | 0,59 |
| V2 vol target | +296,2% | +19,91% | 0,764 | 39,72% | 7,46 | 0,36 |
| V3 keduanya | +160,4% | +13,45% | 0,712 | 26,17% | 6,13 | **0,21** |

**Tidak ada satu pun varian yang mengungguli beli-dan-tahan BTC.** V3 — yang lulus di emas —
kalah telak: return/DD 6,13 lawan 22,84.

**Diagnosisnya, dan mengapa ia mengoreksi klaim saya sendiri di atas.** Kolom eksposur
rata-rata menjelaskan semuanya: V3 hanya memegang **0,21** eksposur di BTC, versus 0,73 di
emas. Sebabnya `TARGET_VOL_ANNUAL = 15%`. Volatilitas tahunan emas berkisar 15–20%, jadi
target 15% menghasilkan eksposur mendekati penuh. Volatilitas BTC berkisar 60–80%, jadi
target yang sama memaksa eksposur turun ke seperlima — sistem itu praktis tidak ikut serta
dalam kenaikan 1.905%.

Artinya klaim pra-registrasi bahwa parameter "ditetapkan dari praktik standar industri,
bukan dari data ini" **hanya sebagian benar**. Vol targeting sebagai *teknik* memang standar.
Tetapi angka 15% adalah target yang masuk akal **untuk emas** — ia membawa informasi tentang
rezim volatilitas emas, dan karenanya bersifat spesifik-aset meskipun tidak pernah dioptimasi
pada data emas. Ini bentuk penyesuaian yang halus dan layak dicatat sebagai pelajaran: sebuah
parameter bisa "tidak di-fitting" namun tetap tidak generik.

**Yang tetap bertahan, dan itu bukan nol.** Filter tren saja (V1) hampir menyamai
beli-dan-tahan di BTC pada dasar risiko — Sharpe 0,747 lawan 0,761 — sambil memangkas max DD
dari **83,42% menjadi 65,20%**. Ia tidak menang, tapi ia juga tidak runtuh seperti V2/V3.
Komponen yang tidak generik adalah **vol targeting dengan angka absolut**, bukan filter tren.

**Yang TIDAK dilakukan, dan itu inti disiplinnya.** Perbaikan yang jelas ada di depan mata:
jadikan target volatilitas **relatif terhadap volatilitas aset itu sendiri** (mis. target =
0,8 × vol median aset) alih-alih angka absolut 15%. Itu kemungkinan besar membuat BTC ikut
lulus. **Itu tidak dijalankan.** Menyetel parameter setelah melihat kegagalan lalu melaporkan
angka yang lebih baik adalah persis p-hacking yang dokumen ini ada untuk mencegahnya. Bila
versi relatif itu ingin diuji, ia wajib menjadi **pra-registrasi baru** dengan data uji yang
belum tersentuh — dan data belum-tersentuh proyek ini sekarang sudah habis.

---

**VALIDASI SILANG-ASET DIPERLUAS — 10 ASET, DAN HIPOTESIS H-1 GUGUR (2026-09-07):**

*Ini catatan tentang hasil positif proyek yang dibatalkan oleh validasinya sendiri.
Ditulis lengkap justru karena itu.*

Biaya: broker mengonfirmasi **komisi 0**, dan akun demo/trial melaporkan
`swap_long = swap_short = 0,0` (meskipun akun real non-Islamic membawa beban swap riil
seperti `swap_long = -501.5` point ≈ -$50.15/lot/hari pada XAUUSDm).
Karena itu V3 diuji pada skenario biaya terbaiknya (swap 0), dan tetap gugur.

Desain identik — nol perubahan parameter — pada 10 aset:

| Aset | BH r/DD | V3 r/DD | BH Sharpe | V3 Sharpe | V3 eksposur | Lulus? |
|---|---|---|---|---|---|---|
| XAUUSD spot 2009–2025 | 8,18 | **15,02** | 0,658 | 0,829 | 0,73 | **LULUS** |
| **GC=F emas berjangka 2005–2026** | **21,28** | **13,04** | 0,683 | 0,675 | 0,70 | **gagal** |
| SI=F perak | 12,27 | 4,22 | 0,487 | 0,433 | 0,34 | gagal |
| HG=F tembaga | 4,88 | 4,47 | 0,385 | 0,440 | 0,37 | gagal |
| CL=F minyak | −0,65 | −0,46 | 0,062 | −0,097 | 0,36 | gagal |
| ^GSPC S&P 500 | 9,55 | 12,94 | 0,548 | 0,562 | 0,96 | LULUS |
| EUR/USD | −0,34 | 1,02 | −0,006 | 0,177 | 0,71 | LULUS |
| USD/JPY | 1,34 | 2,04 | 0,221 | 0,293 | 0,82 | LULUS |
| GBP/USD | −0,59 | −0,80 | −0,121 | −0,271 | 0,74 | gagal |
| BTCUSDT | 22,84 | 6,13 | 0,761 | 0,712 | 0,21 | gagal |

**4 dari 10.** Itu lemparan koin.

**Baris yang membunuh hipotesis: emas spot LULUS, emas berjangka GAGAL.** Aset dasar
yang sama, eksposur rata-rata praktis sama (0,73 vs 0,70), periode sebagian besar
bertumpang tindih — verdict berlawanan. Sebuah mekanisme yang nyata tidak berperilaku
begitu.

**Sebabnya terlihat begitu tabelnya diurutkan menurut kekuatan pembanding.** V3 lulus
persis ketika beli-dan-tahan LEMAH (EUR/USD −0,34; USD/JPY 1,34; ^GSPC 9,55; XAUUSD
8,18) dan gagal persis ketika beli-dan-tahan KUAT (BTC 22,84; GC=F 21,28; SI=F 12,27).
Hubungan itu mekanis, bukan kebetulan: overlay de-risking selalu tampak baik terhadap
pembanding yang buruk dan buruk terhadap pembanding yang baik. **Ia tidak menemukan
alpha; ia mengurangi eksposur.** Apakah itu terlihat menguntungkan sepenuhnya ditentukan
oleh seberapa buruk aset dan periode yang kebetulan dipilih.

Perbedaan XAUUSD (8,18) versus GC=F (21,28) pada pembandingnya sendiri menjelaskan
sisanya: jendela GC=F memuat bull emas 2005–2008 dengan drawdown ringan, yang menaikkan
return/DD beli-dan-tahan dan sekaligus mengencerkan satu-satunya sumber keunggulan V3 —
menghindari bear 2012–2015. **Geser tanggal mulai empat tahun, verdictnya terbalik.**

Kolom eksposur menegaskan diagnosis v0.17 yang sudah dicatat: 0,21 di BTC sampai 0,96
di ^GSPC. Target volatilitas 15% absolut memetakan sangat berbeda antar aset, dan itu
membuat "parameter yang tidak pernah di-fitting" tetap bersifat spesifik-aset.

**KESIMPULAN.** Hipotesis H-1 **ditolak**. V3 bukan edge dan bukan mekanisme umum; ia
overlay de-risking yang keunggulannya bergantung pada dua syarat yang tidak bisa
diketahui di muka — pembanding yang kebetulan lemah, dan jendela yang kebetulan memuat
bear market. Angka +477,8% pada XAUUSD tetap benar sebagai catatan sejarah, tetapi ia
bukan bukti apa pun tentang masa depan maupun tentang aset lain.

Yang bertahan, dan itu bukan nol: **V1 (filter tren saja) lulus 5/10** dan secara
konsisten memangkas drawdown — di BTC dari 83,4% ke 65,2%, di XAUUSD dari 45,1% ke
26,4%. Sebagai alat **pengurang risiko** ia bekerja lintas aset; sebagai penghasil
**imbal hasil lebih tinggi** ia tidak.

Trial tidak bertambah: hipotesis dan parameternya identik, hanya datanya yang berbeda —
itu definisi validasi out-of-sample. Kumulatif tetap **62**.

**Pelajaran metodologis yang paling mahal sejauh ini.** Pra-registrasi bekerja persis
seperti seharusnya: ia tidak mencegah hasil positif palsu muncul, ia mencegahnya
DIPERCAYA. Tanpa kewajiban menguji silang-aset yang ditulis di muka pada catatan H-1,
V3 akan tercatat sebagai temuan, masuk ke live, dan gagal dengan uang sungguhan.
Biaya menemukan ini sekarang: satu sesi. Biaya menemukannya nanti: modal.

**STATUS AKHIR H-1.** Hipotesis **lulus di emas, gagal digeneralisasi.** V3 harus diperlakukan
sebagai **overlay spesifik-emas yang belum tervalidasi**, bukan mekanisme umum, dan bukan edge:

- lulus ketiga ambang emas yang dikunci di muka — nyata, tapi bersyarat pada adanya bear market
  di dalam periode uji (kalah beli-dan-tahan pada 2016–2025)
- gagal validasi silang-aset dengan parameter yang sama
- Sharpe 0,829 masih jauh di bawah E[maxSR](62) ≈ 2,34
- Fase 4 (walk-forward) dan Fase 5 (deflated Sharpe) **belum** dijalankan untuk desain ini

`validation.walkforward_passed` dan `validation.deflated_sharpe_passed` tetap **False**.
Live tetap **DILARANG**.

**Catatan revisi v0.16 — bias arah tren pada grid: diuji di tiga kekuatan, semuanya gagal, dan alasannya geometris (2026-09-07):**

*Catatan ini penting bukan karena hasilnya negatif, melainkan karena ia menutup satu
kelas desain secara menyeluruh, bukan satu konfigurasi.*

**Usulan yang diuji.** Pemilik proyek menetapkan bahwa arah tren wajib ikut menentukan
berapa banyak posisi dibuka di tiap sisi grid — grid boleh memanen volatilitas, tetapi
tidak boleh "percaya pada gelombang statis" dan buta arah. Diminta secara eksplisit
sebagai **liniarisasi**: pemetaan kontinu dari kekuatan tren ke alokasi level, bukan
saklar biner seperti `ADX > 25` di `hedge_sim.py`.

Diimplementasikan di `scripts/biased_grid_sim.py`:

    slope_norm   = ema_slope / atr                       (bebas skala harga)
    dir_strength = tanh(slope_norm / 0,5)                ∈ [−1, +1]
    adx_conf     = clip((adx − 15)/(35 − 15), 0, 1)      pengali keyakinan
    trend_bias   = dir_strength × adx_conf

    n_buy  = clip(round(3 × (1 + 0,67 × trend_bias)), 1, 5)
    n_sell = clip(round(3 × (1 − 0,67 × trend_bias)), 1, 5)

Kedua sisi selalu ≥ 1 level sehingga keunggulan grid terhadap volatilitas tidak hilang.
ADX berubah peran: bukan lagi saklar arah, melainkan pengali keyakinan — ADX rendah
berarti "arahnya tidak meyakinkan, kembalikan alokasi ke seimbang", bukan "pasti ranging".
Ditambah TP asimetris (sisi searah tren 1,5× step, sisi lawan 0,6× step) untuk menyerang
PF < 1,0 secara langsung.

**Bug look-ahead pada pembanding.** `scripts/hedge_sim.py` memilih bar H4 dengan
`h4.index <= ts` — label lawan label, kekeliruan yang identik dengan bug yang diperbaiki
di `backtest/engine.py` pada v0.10 dan yang catatan v0.10 sendiri sudah memperingatkan
akan berulang setiap kali dua timeframe bertemu. Ia membocorkan sampai 4 jam harga masa
depan ke penempatan grid. **Angka trial 41 (−2,66%/th, PF 0,943) karenanya tercemar dan
merupakan batas ATAS, bukan pembanding setara.** `biased_grid_sim.py` memakai aturan
waktu tutup yang benar (`h4_label + 4 jam <= ts + 15 menit`) lewat `merge_asof`.

**Tiga varian, satu pertanyaan diagnostik.** Hasil negatif pada bias lemah selalu bisa
dibantah dengan "biasnya kurang kuat". Karena itu varian C sengaja dijalankan dengan bias
**disaturasi penuh** (±1 menurut tanda kemiringan saja, tanpa peredaman tanh maupun ADX)
— bukan sebagai kandidat desain, melainkan untuk memisahkan dua hipotesis yang berbeda.

| Metrik (2009–2025) | A: jangkar EMA | B: pusat bergeser | C: bias maksimum | simetris (tercemar) | veto_only |
|---|---|---|---|---|---|
| Return rata-rata | −4,13%/th | −4,20%/th | **−5,43%/th** | −2,66%/th | −3,98%/th |
| Tahun positif | 3/17 | 3/17 | 4/17 | 3/17 | 5/17 |
| Profit factor | 0,802 | 0,803 | 0,823 | 0,943 | 0,961 |
| Return kumulatif | −53,3% | −54,1% | **−65,4%** | −37,6% | −55,0% |
| Max DD terburuk | 37,79% | 37,25% | **50,64%** | 10,61% | 37,22% |

**Arah hasilnya adalah temuannya.** Menambah kekuatan bias membuat hasilnya lebih
**buruk**, bukan lebih baik — monoton di ketiga varian. Tahun 2025 (tren naik terkuat
dalam sampel) memberi hasil terburuk di setiap varian, dan makin buruk seiring bias
dinaikkan: −27,25% (A) → −28,67% (B) → **−40,90%** (C, DD 50,64%). Sebuah desain yang
memburuk persis ketika sinyalnya paling kuat dan paling benar arahnya tidak sedang
kekurangan penyetelan.

**Sebabnya geometris, dan itu sebabnya tidak bisa ditambal.** Grid mean-reversion
berjangkar di sekitar rata-rata bergerak. Dalam tren naik, harga berada **di atas** EMA,
sehingga:

- zona SELL (`pusat + n×step`) berada di jalur harga → **terus tersentuh**, dan posisinya
  melawan tren sehingga tidak pernah kembali ke TP;
- zona BUY (`pusat − n×step`) berada di bawah EMA, yaitu jauh di bawah harga → **hampir
  tidak pernah tercapai**, hanya pada koreksi dalam.

Jadi sisi yang terisi secara mekanis selalu sisi lawan-tren, terlepas dari alokasi.
Menaikkan jatah level BUY tidak menghasilkan posisi BUY — zonanya tidak dilewati harga.
Menurunkan jatah level SELL memang mengurangi pendarahan, tetapi menuju **nol**, bukan
menuju untung. Bias alokasi hanya bisa mengurangi partisipasi di sisi yang rugi; ia tidak
punya mekanisme untuk menciptakan isian di sisi yang untung.

Varian B menguji tambalan yang paling jelas — menggeser pusat grid searah tren sebesar
`trend_bias × 1,0 × ATR` — dan itu pun tidak menolong (−4,13% → −4,20%). Alasannya sama:
pergeseran maksimum yang dihasilkan masih kecil dibanding `grid_step = 0,5 × ATR`, dan
menggesernya lebih jauh lagi hanya memindahkan seluruh grid ke jalur harga sehingga kedua
sisi terisi lebih cepat.

**Kesimpulan yang ditutup oleh catatan ini.** Grid tidak gagal karena parameternya salah
setel. Ia gagal karena **grid adalah taruhan pada mean reversion**, dan XAUUSD pada H4/M15
sepanjang 2009–2025 tidak berbalik arah cukup sering untuk menutup spread. Menambahkan
bias arah pada struktur mean-reversion tidak mengubah taruhannya; ia hanya mengecilkan
ukurannya. Karena itu tiga penyetelan berikut **tidak perlu dicoba lagi** oleh sesi
berikutnya: kekuatan bias (sudah diuji sampai saturasi), `SLOPE_ATR_SPAN`/ambang ADX
(keduanya hanya menskala besaran yang sama), dan pergeseran pusat grid (varian B).

Catat juga bahwa PF ketiga varian (0,80–0,82) lebih **rendah** dari grid simetris (0,943)
maupun strategi arah biasa (0,961). TP asimetris yang dimaksudkan memperbaiki PF justru
menurunkannya: memperlebar TP di sisi searah tren membuat posisi sisi itu menahan slot
lebih lama, sementara sisi lawan tren tetap menumpuk.

Trial kumulatif: 56 → **59** (A = 57, B = 58, C = 59).

**Catatan revisi v0.15 — Walk-forward Fase 4 dan Deflated Sharpe Fase 5 GAGAL (2026-09-06):**

Dua tes validasi formal dijalankan lewat `scripts/walkforward.py` dan `scripts/deflated_sharpe.py`.
Hasilnya dicatat di `reports/walkforward_results.csv` dan `reports/deflated_sharpe.csv`. Keduanya
GAGAL. Ini konfirmasi formal dari apa yang sudah ditunjukkan secara empiris oleh uji lintas rezim.

**Walk-forward Fase 4** — 3 jendela expanding pada data broker M15 (50.000 bar, mode `veto_only`):

| Jendela | Periode | Return | Sharpe | p-value | Signifikan? |
|---|---|---|---|---|---|
| W1 | 2025-08-14 → 2025-12-16 | −3,9% | −0,41 | 0,6536 | tidak |
| W2 | 2025-12-16 → 2026-04-21 | +7,3% | 1,11 | 0,2162 | tidak |
| W3 | 2026-04-21 → 2026-09-04 | +26,7% | 2,91 | 0,0098 | **ya** |
| GABUNGAN | 2025-08 → 2026-09 (1,05 th) | +30,1% | 1,03 | 0,0447 | tipis |

Hanya 1 dari 3 jendela signifikan. Kriteria lulus: mayoritas (≥2/3). **GAGAL.**

Pola ini sangat informasional: W1 (2025-08 hingga 2025-12) merugi, W2 (2025-12 hingga 2026-04)
sedikit untung, W3 (2026-04 hingga 2026-09) sangat untung. Ini konsisten dengan analisis lintas
rezim — strategi mengikuti beta tren emas, dan W3 kebetulan masuk ke periode kenaikan emas yang
tajam. W1 adalah periode di mana emas tidak tren cukup kuat → strategi rugi.

**Deflated Sharpe Fase 5** — Bailey & López de Prado (2014), N = 56 trial:

| Metrik | Nilai |
|---|---|
| N trial kumulatif | 56 |
| E[maxSR] dari 56 trial | 2,3194 |
| Sharpe diamati (ŜR) | 2,1076 |
| T (hari return OOS) | 195 |
| Skewness | 1,3574 |
| Excess kurtosis | 2,8228 |
| PSR (deflated) | **0,00%** |

Sharpe yang diamati (2,11) berada **di bawah** E[maxSR] (2,32). Ini berarti setelah mencoba 56
konfigurasi berbeda, Sharpe terbaik yang ditemukan masih lebih buruk dari yang diharapkan secara
kebetulan. Ini bukan "lulus tapi tipis" — ini gagal secara fundamental.

PSR = 0,00% (dibulatkan) terjadi karena:
1. SR_hat < SR* → z-score negatif
2. Skewness tinggi (1,36) dan excess kurtosis tinggi (2,82) membuat penyebut kecil → |z| besar
3. Φ(−7,3) ≈ 0

**Implikasi gabungan.** Dua dari tiga indikasi sudah ada dari uji lintas rezim (v0.12) — desain
M15 merugi di 12/17 tahun. Walk-forward dan deflated Sharpe sekarang menambahkan konfirmasi
formal: (a) kinerja tidak konsisten antar jendela waktu, (b) Sharpe yang dilaporkan bukan bukti
edge setelah koreksi multiple-testing.

`validation.walkforward_passed` dan `validation.deflated_sharpe_passed` **tetap False**.
Live **DILARANG**. Jalan keluar satu-satunya adalah redesain fundamental — bukan penyetelan
parameter, bukan struktur order berbeda. Sinyal arah perlu lebih akurat secara struktural.
(Trial kumulatif bertambah 3 dari walk-forward → total 56. Deflated Sharpe tidak menambah trial.)

**Catatan revisi v0.14 — US10Y Treasury Yield sebagai Komponen C alternatif (2026-09-06):**

DXY gagal sebagai Komponen C (v0.7): 0/25 sel signifikan, tanda beta tidak konsisten, tidak ada
hubungan terukur antara skor rezim DXY dan return emas ke depan. Namun DXY adalah proksi tidak
langsung. Hipotesis yang lebih tepat secara teoritis adalah: **real yield → emas**. Ketika
real yield turun (atau yield nominal turun sementara inflasi stabil), oportunity cost memegang
emas berkurang dan harganya naik.

`scripts/fetch_us10y.py` mengunduh data TREASURY_YIELD 10-year daily dari Alpha Vantage (gratis,
tier dasar): **16.154 observasi, 1962–2026**, disimpan ke `data/us10y_daily.csv`.
`scripts/diagnose_us10y.py` (trial 42–53, 12 sel) menguji tiga variasi sinyal:

| Sinyal | Horizon | n | Beta | t-stat | Sig? |
|---|---|---|---|---|---|
| level | 1d | 3.058 | +0,000182 | +0,752 | tidak |
| level | 5d | 611 | +0,001216 | +1,020 | tidak |
| level | 10d | 305 | +0,002737 | +1,169 | tidak |
| level | 20d | 152 | +0,006116 | +1,232 | tidak |
| **change1d** | **1d** | **3.058** | **−0,007075** | **−2,108** | *** (tidak Bonferroni)** |
| change1d | 5d | 611 | +0,003862 | +0,234 | tidak |
| change1d | 10d | 305 | +0,030014 | +0,912 | tidak |
| change1d | 20d | 152 | +0,109485 | +1,689 | tidak |
| change5d | 1d | 3.058 | −0,003090 | −1,962 | tidak |
| change5d | 5d | 611 | −0,012863 | −1,604 | tidak |
| change5d | 10d | 305 | −0,005103 | −0,321 | tidak |
| change5d | 20d | 152 | +0,030197 | +0,856 | tidak |

**Perbedaan dengan DXY.** Dua sel level pendek (change1d 1d: t=−2,108; change5d 1d: t=−1,962)
punya tanda yang **benar secara ekonomi** (yield naik → emas turun) — hal yang tidak terjadi
pada DXY (36% sel tandanya terbalik). Ini berarti hipotesis US10Y → emas punya landasan
empiris yang lebih kuat dari DXY, sekalipun tidak signifikan setelah Bonferroni.

**Mengapa tidak diadopsi.** Hasil `change1d × 1d` (t = −2,108) terlihat dari scan 12 sel.
Setelah melihat seluruh tabel baru memilih satu sel adalah p-hacking, bahkan jika arahnya
masuk akal secara teoritis — karena keputusannya dibuat setelah melihat data. Koreksi Bonferroni
kasar menuntut |t| ≥ 2,807, dan sel terbaik hanya −2,108. Tidak ada sel yang lolos.

**Jalan keluar yang benar untuk US10Y.** Bila ingin menguji hipotesis spesifik "yield_change1d
terhadap return emas 1 hari ke depan", ini harus dilakukan sebagai **hipotesis tunggal yang
ditetapkan SEBELUM melihat data** — misalnya dideklarasikan dalam dokumen ini sebelum skrip
baru dijalankan. Kami sudah terlambat untuk iterasi ini. Jika ingin, bisa didefinisikan sebagai
hipotesis untuk iterasi berikutnya dan diuji pada data yang belum dipakai.

**Status kandidat Komponen C.** Semua sumber gratis yang tersedia sudah diuji:
- DXY via broker: 0/25 sel signifikan, tanda tidak konsisten (v0.7)
- US10Y via Alpha Vantage: 1/12 sel signifikan (tidak Bonferroni), arah benar (v0.14)
- COT CFTC: t = −0,10 (v0.6)
- Kalender USD high-impact: 2/30 event signifikan (GDP q/q, GDP Sales q/q) (v0.6)

Tidak ada sumber gratis yang memberikan Komponen C yang kuat dan konsisten. Ini menjawab satu
pertanyaan yang dibiarkan terbuka sejak v0.7: kegagalan DXY bukan karena DXY adalah proksi
yang buruk — US10Y yang lebih tepat secara teori juga gagal dengan margin yang sama. Kegagalan
mungkin bersifat inheren pada frekuensi M15 (terlalu banyak noise) atau pada cakupan data
(2009–2020 mungkin tidak mewakili rezim tren sekarang). Data lebih banyak dan/atau frekuensi
lebih rendah (sinyal harian) mungkin mengubah kesimpulan.

**Catatan revisi v0.10 — look-ahead di filter tren HTF, dan apa yang tersisa setelahnya (2026-09-06):**

*Ini catatan tentang bug yang membatalkan sebagian besar angka di dokumen ini. Ditulis panjang
justru karena itu.*

**Bugnya.** MT5 memberi label setiap bar pada waktu **buka**-nya. Bar H4 berlabel 12:00 karena itu
baru selesai terbentuk pukul 16:00. `backtest/engine.py` sampai v0.9 memilih bar H4 dengan
`label <= as_of` — perbandingan label lawan label. Akibatnya, pada bar sinyal M15 pukul 13:30,
filter tren membaca `close` bar H4 berlabel 12:00, yaitu harga pukul 16:00: **dua setengah jam
ke depan**. Karena satu bar H4 memuat 16 bar M15, look-ahead ini terjadi pada 15 dari setiap 16
bar sinyal, rata-rata ±2 jam dan maksimum 4 jam.

Yang membuatnya bertahan begitu lama: ada tes yang memang menjaga hal ini
(`test_decision_fn_never_receives_future_bars`), tetapi tes itu memeriksa
`h4_hist.index.max() <= as_of` — label lawan label, kekeliruan yang sama persis dengan kode yang
diujinya. Tes yang menyalin asumsi kodenya tidak menguji apa pun. Versi barunya membandingkan
waktu **tutup**: `htf_label + 4 jam <= as_of + 15 menit`, ditambah
`test_htf_bar_that_is_still_forming_is_never_visible` yang memeriksa pasangan (bar sinyal → bar
HTF terpakai) satu per satu.

**Perbaikannya.** Bar HTF sekarang dipilih menurut waktu tutupnya:
`htf_label + htf_duration <= as_of + signal_duration`. Durasi kedua kerangka disimpulkan dari
**median** selisih label, bukan minimum atau modus — akhir pekan, libur, dan bar hilang
menggelembungkan sebagian selisih tapi tidak menggeser mediannya. Waktu tutup HTF dihitung sekali
di luar loop; menghitungnya per bar sinyal akan mengulang penjumlahan 16.000 baris puluhan ribu kali.

**Harganya — inilah bagian yang penting.** Backtest Jalur B seluruh periode (50.000 bar M15,
parameter identik, hanya pemilihan bar HTF yang berubah):

| Metrik | v0.5 (dengan look-ahead) | v0.10 (setelah perbaikan) |
|---|---|---|
| Trade | 1.610 | 1.609 |
| Return (2,11 th) | +155,5% | **+32,0%** |
| Sharpe | 1,88 | **0,62** |
| Max drawdown | 13,6% | **28,9%** |
| Profit factor | 1,22 | **1,06** |
| Win rate | 38,0% | 34,9% |
| Permutation p-value | 0,0003 | **0,1214 (tidak signifikan)** |
| Return / max DD | 11,45 | **1,11** (beli-tahan: 2,85) |

Jumlah trade nyaris tak berubah (1.610 → 1.609) — sinyalnya sama, yang berubah adalah kualitas
keputusan pada tiap sinyal. Look-ahead dua jam pada filter tren tidak membuat bot berdagang lebih
sering; ia membuat bot berdagang **lebih benar** dengan informasi yang tidak akan pernah ada di
live. Dan hasilnya membalik kesimpulan: strategi yang tampak mengungguli beli-dan-tahan
(return/DD 11,45 vs 2,85) ternyata **kalah** darinya (1,11 vs 2,85), dan edge-nya tidak lagi
signifikan secara statistik.

**Empat skenario out-of-sample, dihitung ulang** (data uji Jan–Sep 2026, 15.000 bar, 0,62 tahun,
beta dari data latih saja — pengganti tabel v0.6):

| Mode | Trade | Return | Max DD | Sharpe | p-value |
|---|---|---|---|---|---|
| veto_only | 457 | +32,6% | 15,1% | 2,11 | 0,0110 |
| gate | 462 | +32,7% | 15,1% | 2,12 | 0,0119 |
| weighted | 274 | +31,0% | **7,9%** | **2,50** | **0,0045** |
| fundamental_only | 28 | −2,0% | 4,7% | −0,68 | 0,7501 |
| **beli-dan-tahan** | — | −5,1% | 29,2% | — | — |

Tiga catatan atas tabel ini. *Pertama*, periode uji tetap mengalahkan beli-dan-tahan dan tetap
signifikan (p ≈ 0,01), jauh lebih lemah dari v0.6 (p = 0,0001) tapi tidak nol. *Kedua*, urutannya
berubah: `weighted` sekarang punya Sharpe tertinggi (2,50) dan drawdown separuh mode lain (7,9%
vs 15,1%) dengan return praktis sama. Itu **tidak** cukup untuk mengangkat `weighted` menjadi
default — bobot presetnya masih `calibrated=False`, perbedaannya berasal dari 274 vs 457 trade
dalam 0,62 tahun, dan memilih mode berdasarkan tabel out-of-sample yang sudah dilihat adalah cara
lain untuk overfit. Yang layak dicatat: sebelum perbaikan, `weighted` terlihat jelas lebih buruk
(Sharpe 2,92 vs 3,30); look-ahead menguntungkan mode yang paling banyak berdagang. *Ketiga*,
`gate ≈ veto_only` bertahan — kesimpulan v0.6 tentang Jalur A tidak berubah oleh perbaikan ini.

**Uji ketahanan lintas rezim versi H4** (`scripts/h4_regime_test.py`, backlog RENCANA §5.1 #1).
Pertanyaan yang dijawab: apakah logika inti — ikuti tren timeframe sinyal selama timeframe
atasnya searah dan ADX cukup — bertahan di luar pasar naik? Sinyal H4 + filter D1, `veto_only`,
parameter default tanpa optimasi, 2018–2026 (8,67 tahun, 13.859 bar, 600 trade). Ini **strategi
berbeda** dari desain M15 dan angkanya tidak boleh diklaim untuk M15; nilainya hanya pada
perbandingan antar rezim di dalam tabel ini sendiri.

| Rezim (label dari beli-tahan tahun itu) | Tahun | Return strategi | Max DD terburuk | Sharpe rata-rata |
|---|---|---|---|---|
| naik (2019, 2020, 2023, 2024, 2025) | 5 | **+5,65%/th** | 7,05% | +0,83 |
| menyamping (2018, 2021, 2022, 2026) | 4 | **−3,77%/th** | 10,76% | −0,90 |
| turun | 0 | — | — | — |

Seluruh periode: Sharpe 0,25, permutation p = 0,1976 (tidak signifikan). Polanya konsisten dan
tidak ambigu: **setiap** tahun naik menghasilkan untung, **setiap** tahun menyamping menghasilkan
rugi, tanpa satu pun pengecualian dalam 9 tahun. Drawdown di rezim menyamping juga lebih dalam
(10,76% vs 7,05%) — kerugiannya bukan hanya lebih kecil untungnya, tapi lebih berbahaya.

Ini menjawab pertanyaan yang dibiarkan terbuka di v0.7, yaitu apakah kegagalan Jalur A disebabkan
(a) periode data satu rezim atau (b) hubungan fundamental→emas yang memang terlalu lemah. Uji ini
tidak menyelesaikan (a) versus (b) untuk Jalur A, tetapi menetapkan sesuatu yang lebih mendesak
tentang **Jalur B**: sifat regime-dependent-nya nyata dan besar. Hasil M15 out-of-sample yang
tersisa (+32,6%, p = 0,011) diperoleh seluruhnya di dalam fase bull. Cara paling jujur membaca
kedua hasil bersama-sama: yang terukur bukan "edge", melainkan **beta terhadap tren emas** yang
dibayar mahal saat trennya hilang.

**Yang berubah di kode dan config.** `backtest/engine.py` (pemilihan bar HTF menurut waktu tutup
+ `infer_bar_duration`), `bot/quant/view.py` (docstring memperingatkan pemanggil live wajib
menyaring dengan cara yang sama — engine tidak bisa menjaganya untuk jalur live),
`tests/test_backtest_engine.py` (+2 tes, suite 205 → 207), `bot/config.py`
(`max_dd_killswitch_pct` 12,5 → **14,5**, hasil kalibrasi ulang di §7.2.1; limit harian tetap
2,5%), dan `scripts/h4_regime_test.py` (baru).

**Yang TIDAK berubah, dan itu disengaja.** Gerbang live tetap tertutup — `walkforward_passed`,
`deflated_sharpe_passed`, dan `forward_test_days` masih semuanya kosong, jadi `CONFIG.unverified()`
tetap terisi. Tidak ada parameter strategi yang disetel ulang untuk memperbaiki angka yang jatuh:
menemukan hasil memburuk lalu segera mencari parameter yang mengembalikannya adalah cara tercepat
mengubah bug menjadi overfitting. EMA 20/50 dan ADX 20 tetap nilai awal yang sama seperti sebelum
bug ditemukan.

**Pelajaran metodologis yang layak dibawa ke instrumen berikutnya.** Look-ahead yang berbahaya
bukan yang terlihat seperti kecurangan, melainkan yang terlihat seperti pekerjaan rapi: menyaring
riwayat dengan `<= as_of` adalah persis yang seharusnya dilakukan, dan tetap salah begitu kerangka
waktunya berbeda dari kerangka sinyal. Setiap kali dua timeframe bertemu — HTF, resample, data
mingguan seperti COT — pertanyaannya bukan "apakah labelnya sudah lewat" melainkan **"apakah bar
ini sudah tutup saat keputusan diambil"**. Dan tes yang menjaganya harus menyatakan syarat itu
dalam bentuk waktu tutup, bukan menyalin ekspresi filter dari kode yang diujinya.

**Catatan revisi v0.9 — limit kerugian dikalibrasi, dan gerbang live dipisahkan (2026-09-06):**

Dua perubahan yang terlihat kecil di config tapi mengubah sifat gerbang live, jadi ditulis
bersama karena yang kedua ada **justru karena** yang pertama.

*Yang pertama* — `daily_loss_limit_pct` dan `max_dd_killswitch_pct` akhirnya diturunkan dari data,
bukan ditebak: 2% → **2,5%** dan 10% → **12,5%**. Derivasi lengkapnya di §7.2.1. Poin yang paling
layak diingat: catatan lama menyebut "persentil ke-95" untuk **kedua** limit, dan itu ternyata
salah kategori di dua sisi sekaligus. Kill switch dan limit harian menjawab pertanyaan berbeda
(gerbang "ada yang rusak" versus circuit breaker yang memang sesekali menyala), dan limit harian
sama sekali tidak bisa diturunkan dari distribusi drawdown seluruh periode karena satuan waktunya
berbeda. Perhatikan juga arah hasilnya: kedua limit menjadi lebih **longgar**. Angka sementara
2%/10% lebih ketat daripada yang didukung data — ia akan memotong jalannya strategi yang normal.

*Yang kedua* — `ValidationConfig` di `bot/config.py`. Ini konsekuensi yang hampir terlewat.
Sebelum perubahan ini, `CONFIG.unverified()` hanya memeriksa kalibrasi spread, kalibrasi limit
risiko, dan bobot mode `weighted`. Spread sudah dikalibrasi (v0.2), mode default `gate` tidak
menyentuh pemeriksaan bobot — sehingga begitu `limits_calibrated` disetel `True`, daftar itu
menjadi **kosong** dan pintu live terbuka. Padahal yang selesai hanyalah penetapan limit kerugian:
walk-forward Fase 4 belum berjalan, deflated Sharpe Fase 5 belum dihitung, forward test Fase 6
belum dimulai. Gerbang yang bisa terbuka sebagai efek samping kalibrasi parameter lain bukan
gerbang. Karena itu ketiga fase itu sekarang tercatat sebagai bendera eksplisit
(`walkforward_passed`, `deflated_sharpe_passed`, `forward_test_days ≥ min_forward_test_days`),
masing-masing hanya boleh diubah manusia setelah buktinya ada di repo, dan `tests/test_config_gates.py`
menjaga bahwa `unverified()` tidak pernah kosong selama ketiganya belum lulus.

Prinsipnya berlaku ke depan, bukan hanya untuk kasus ini: **mengalibrasi satu parameter tidak
boleh pernah menjadi cara tidak sengaja membuka live.** Setiap kali sebuah `*_calibrated` disetel
`True`, periksa apa lagi yang ikut terbuka.

**Catatan revisi v0.8 — preset bobot per gaya trading (2026-09-06):**

Pemilik proyek menetapkan pembagian TA : sentimen menurut horizon (80:20 scalping, 70:30 day
trading, 55–65 : 35–45 swing) dan meminta dashboard menampilkannya sebagai mode decision dua jalur.

Ada ketegangan nyata dengan §8.4, yang menyatakan bobot ditentukan dari perbandingan data dan
**bukan** persentase yang ditetapkan di muka. Ketegangan itu diselesaikan tanpa melonggarkan §8.4:
angka-angka tersebut masuk sebagai **preset bertanda `calibrated=False`**, bukan sebagai temuan.
Konsekuensinya dijalankan sampai ke kode — mode `weighted` dengan preset yang belum terkalibrasi
otomatis muncul di `CONFIG.unverified()`, dan selama daftar itu tidak kosong live dilarang. Jadi
tabel ini tidak bisa dipakai untuk menembus gerbang; ia hanya membuat titik awal yang selama ini
tersembunyi sebagai default `0,70/0,30` menjadi tertulis dan berasal-usul.

Yang justru diperkuat oleh revisi ini: pemetaan gaya → **mode**, bukan sekadar gaya → angka.
"Sentimen hampir hanya filter" pada horizon terpendek adalah mode `gate`; menyatakannya sebagai
`weighted` dengan `w_fund = 0,20` akan menyamarkan perbedaan mekanisme di balik satu persen.

Perlu dicatat jujur: secara empiris Jalur A sampai v0.7 **belum terbukti** (2 dari 30 event
signifikan, 0 dari 25 sel DXY). Memberi Jalur A porsi 20–40% hari ini berarti memberi bobot pada
komponen yang belum punya edge terukur. Karena itu default proyek tetap mode `gate` — yang membuat
Jalur A hanya bisa membatalkan, tidak bisa membuka posisi — sampai walk-forward Fase 4 memberi
bukti sebaliknya. Preset `weighted` tersedia, terlihat, teruji secara mekanis, dan tetap terkunci.

**Catatan revisi v0.7 — Komponen C dispesifikasikan, diimplementasikan, dan GUGUR (2026-09-06):**

*Ini catatan tentang sebuah percobaan yang gagal. Ia ditulis lengkap justru karena gagal —
percobaan yang tidak dicatat akan diulang oleh sesi berikutnya.*

**Masalah yang hendak diselesaikan.** Bagian 1.3 menetapkan dua kondisi falsifikasi, dan v0.6
memenuhi **keduanya**: `gate` (Sharpe 3,29) tidak mengungguli `veto_only` (3,30) pada drawdown yang
sama, dan 28 dari 30 event tidak signifikan. Sesuai bagian 1.3, jawabannya adalah **merevisi desain
Jalur A, bukan melonggarkan kriteria.**

Diagnosis mekanisnya jelas: kedua beta aktif adalah varian GDP kuartalan, `half_life_hours = 48`
meluruhkannya dalam hitungan hari, dan di antara rilis `availability = 0` → `confidence = 0` →
`effective_bias = 0`. **Jalur A tidak punya satu pun komponen kontinu**, sehingga `gate` merosot
menjadi `veto_only` di ~97% bar. Selisih antar mode bukan mengukur nilai Jalur A; ia mengukur
segelintir rilis GDP.

**Tiga opsi yang dipertimbangkan, dan mengapa dua ditolak:**

| Opsi | Keputusan | Alasan |
|---|---|---|
| Turunkan ambang `\|t\| ≥ 2` agar lebih banyak beta lolos | **Ditolak** | Ambang itu justru penjaga utama terhadap beta palsu. Menurunkannya adalah menggeser standar agar hasilnya keluar. |
| Turunkan Jalur A menjadi *news blackout* saja (filter risiko) | **Ditolak** | Bertentangan dengan definisi produk: fundamental harus ikut menentukan **arah**, bukan sekadar menyaring risiko. |
| Tambah komponen kontinu (Komponen C, DXY) | **Dipilih** | Menyerang penyebabnya langsung — ketiadaan sinyal kontinu — tanpa menyentuh standar bukti. |

**Dua cacat desain yang ditemukan saat implementasi, dan diperbaiki.** Menyambungkan DXY saja tidak
cukup, karena Komponen C secara matematis tidak akan pernah bisa berdiri sendiri:

1. Bobot ketersediaan dihardcode 0,5 / 0,3 / 0,2 di `bot/news/view.py`. Komponen C sendirian →
   `availability = 0,2`, di bawah `min_fund_confidence = 0,25` bahkan sebelum dikalikan `freshness`.
   **Perbaikan:** bobot dipindahkan ke `FundamentalConfig` dan dibagi rata (⅓), konsisten dengan
   prinsip yang sudah dipakai untuk bobot penggabungan bias.
2. Penalti `freshness × 0,6` untuk "tidak ada rilis makro terkini" berlaku tanpa syarat, sehingga
   absennya makro dihukum dua kali — sekali di `availability`, sekali lagi di `freshness`.
   **Perbaikan:** penalti itu kini bersyarat `not has_intermarket`.

Perbaikan ini **mengubah uji hipotesis**, jadi harus dicatat di sini dan masuk hitungan trial —
bukan diselipkan sebagai "perbaikan bug". Yang membedakannya dari melonggarkan ambang: keduanya
memperbaiki inkonsistensi internal yang bisa ditunjukkan tanpa melihat hasil backtest sama sekali,
sementara menurunkan `|t|` hanya bisa dibenarkan dengan menunjuk hasil.

**Hasil empiris: Komponen C TIDAK LOLOS ambang buktinya sendiri.**

Data: `DXYm` M15, 50.000 bar (Ags 2024 – Sep 2026), diunduh `scripts/fetch_dxy.py`. Estimasi hanya
dari data latih.

Konfigurasi yang ditetapkan di muka (window 96 bar, horizon 16 bar):
`β = −0,000298`, `t = −1,38`, n = 2.031, R² = 0,0009. Tanda benar secara ekonomis, bukti tidak cukup.

Pemindaian diagnostik (`scripts/diagnose_intermarket.py`, 5 window × 5 horizon):

| Ukuran | Hasil |
|---|---|
| Sel yang lolos `\|t\| ≥ 2` (ambang naif) | **0 dari 25** |
| Sel yang lolos `\|t\| ≥ 3,09` (Bonferroni, α 0,05 / 25) | **0 dari 25** |
| `\|t\|` terbesar yang ditemukan | 1,90 (window 384, horizon 192) |
| Konsistensi tanda β | **36% negatif / 64% positif** |

Baris terakhir yang paling menentukan. Nilai `|t|` maksimum 1,90 dari 25 percobaan adalah persis
yang diharapkan dari derau murni. Dan hubungan yang nyata **tidak berganti tanda** saat horizonnya
digeser — β negatif pada horizon pendek lalu positif pada horizon panjang bukan struktur ekonomi,
melainkan derau yang kebetulan tersusun.

**Yang tidak dilakukan, dan mengapa.** Sel dengan `|t|` terbesar **tidak diadopsi**. Memilih pemenang
dari 25 percobaan lalu memperlakukannya sebagai hipotesis tunggal adalah p-hacking; ke-25 sel dicatat
sebagai trial di `reports/trial_log.csv` (kumulatif 34 trial) untuk perhitungan deflated Sharpe.
Tabel diagnostik itu sengaja dibuat agar godaan tersebut kelihatan, bukan tersembunyi.

**Status kode.** Komponen C tetap ada, teruji (`tests/test_intermarket.py`, 164/164 tes lolos),
dan **gerbangnya bekerja**: koefisien tidak signifikan → `bias_C` = NaN → `build_fundamental_view`
memperlakukannya tidak tersedia → tidak ada kontribusi. Tidak diperlukan intervensi manual. Hasil
backtest empat skenario karenanya **tidak berubah** dari v0.6.

**Posisi hipotesis sekarang.** Jalur A masih belum menambah nilai terukur. Tiga komponennya sudah
diuji pada data yang ada: makro 2 dari 30 signifikan, COT tidak signifikan (t = −0,10), intermarket
tidak signifikan (0 dari 25). Ini bukan sekadar "belum berhasil" — ini tiga kegagalan independen
pada tiga sumber data berbeda. Penjelasan yang paling mungkin bukan bug, melainkan salah satu dari:
(a) periode data terlalu pendek dan hanya mencakup satu rezim (satu fase bull, batasan broker yang
**tidak bisa diperbaiki dengan kode**); atau (b) hubungan fundamental→emas pada horizon menit-jam
memang terlalu lemah dibanding biaya transaksi.

Membedakan (a) dari (b) memerlukan data lintas rezim yang broker ini tidak punya. Sampai itu ada,
**bagian 1.3 tetap berlaku apa adanya**: kondisi falsifikasi terpenuhi, dan buku putih mencatatnya
sebagai terpenuhi. Jalur B berjalan sendiri untuk sementara — bukan karena desain dua jalur
dibatalkan, melainkan karena bukti untuk jalur satunya belum ada.

---

# CATATAN REVALUASI WAJIB — 2026-09-10 (v0.27)

**Baca ini dulu sebelum mengerjakan apa pun terkait permintaan "arsitektur 3 lapis".**

## Konteks

Pemilik proyek meminta (pesan diterima dua kali, 2026-09-10):
1. **Penyederhanaan parameter positif** — parameter yang *meningkatkan PnL* dijadikan bagian metode; AI tetap di dalamnya.
2. **Pola menjadi indikator awal utama** (supply/demand, Change of Character, Break of Structure, support/resistance) sebagai **pendekatan safety**; backtest **mundur dari terbaru ke lama, 5 tahun**.
3. **Scalping dibatalkan sepenuhnya**; pencapaian yang sudah ada dilipat ke poin 1.

Hasil yang diminta: **aplikasi fundamental 3 lapis** — (1) news = indikator tren, (2) teknikal = pendekatan pola, (3) teknikal = backtest yang sudah berjalan.

Permintaan ini **belum dikerjakan**. Sesi perencanaan terganggu **rate-limit** pada gateway
(`API Error: 503 [claude-opus-5] [429]` dari `ct101-router9`): 9 dari 14 agen Ultracode **gagal
sebelum menghasilkan output**, termasuk ketiga agen perancang. Blok "tiga rancangan" yang kosong
masuk ke juri, sehingga **tidak ada rancangan pun yang pernah dinilai**.

## Aturan wajib untuk AI yang melanjutkan (model apa pun)

**Jangan percaya satu angka pun di bawah ini. Verifikasi ulang dari file** (`grep`/`read`) sebelum
memakainya — beberapa dihasilkan agen yang perengannya gagal, dan semuanya berstatus **bukti awal**.

1. **Fase 0 WAJIB dijalankan oleh AI bebas-rate-limit** sebelum implementasi: re-review seluruh
   temuan P1–P12 dari source, tulis laporan pendek, putuskan nasib juri lookahead yang terputus.
2. Juri **LOOK-AHEAD & KASUALITAS** (agent `a89d4ff0221dd1475` pada run `wf_b80391dd-710`, transcript
   `C:/Users/hanzc/.claude/projects/D--coding-BOT-TRADING/ab29f619-52be-4f8a-b7e8-d3beae2687ec/
   subagents/workflows/wf_b80391dd-710/`) **terputus di tengah evaluasi** dan belum mengeluarkan
   verdict. Jalankan ulang atau serap verifikasinya.
3. Prioritas bug (Fase 1) sebelum membangun lapis pola: **dtype `*_confirmed`** dan **`nearest_levels`**
   (P1/P2 di bawah) — dengan tes pembuktian-gagal-dulu.
4. Batas metodologis dari bukti yang bertahan (P4–P7) **bukan opini, melainkan batas uji yang
   sudah dihukum proyek ini**. Rancangan apa pun yang menerobosnya = p-hacking menurut BUKU_PUTIH.md
   dan `scripts/run_live_grid.py:76-82`.

## Temuan yang Bertahan dari Workflow (BUKTI AWAL — WAJIB diverifikasi ulang AI baru)

| # | Isi | File/kunci | Status |
|---|---|---|---|
| **P1** | **BUG dtype `*_confirmed`.** `.shift(n)` pada bool Series masukkan NaN → dtype naik ke `object`; `.fillna(False)` tidak menurunkannya → `~col` = NOT Python = `-2/-1` selalu truthy. Termanifestasi: `diagnose_swing_structure.py:462` `bos_bull & (~bos_bull.shift(1))` → **setiap hari dalam zona breakout dihitung sebagai "entry baru"** (reproduksi: 4 entry dari 2 breakout sejati). → **angka H3 trial 73 tidak valid** (Bull BOS n=1.171, +1,33%/20d, p=6,9e-21 = sampel salah definisi). | `bot/quant/levels.py:134-135`, `bot/quant/indicators.py:318-319` | ⚠️ agen `a6864fc` |
| **P2** | `nearest_levels(price, levels)` terima dict tanpa protes & pakai **key-nya, bukan value** → mangkir tenang (pola "galat dipetakan ke nilai sah"). | `bot/quant/levels.py:164-179` | ⚠️ agen `a6864fc` |
| **P3** | BOS/CHoCH/supply-demand **tidak ada di `bot/quant/`** (grep 0 hit). Hanya diagnosta di `scripts/`. Lapis pola = bangun baru di atas fondasi kausal: `pivot_points` aman-by-construction · `last_*_confirmed` (ffill) = "level swing terakhir yang pasti" · `rolling_support_resistance` float64 aman · `swing_levels`/`williams_fractals` butuh `*_confirmed`. | `bot/quant/levels.py`, `bot/quant/indicators.py` | ✅ agen `a6864fc` (grep + read) |
| **P4** | **Struktur ≠ sinyal arah berdiri sendiri.** H1: hanya W1 60d signifikan (ρ=+0,063, p=3,2e-5) tapi **NEUTRAL (+3,10%) > BULLISH (+2,72%)** → ρ digerakkan "hindari bearish"; mean bullish ≈ drift emas (+2,40%). H2: baseline −80,96% → filter W1-Strict −15,67%, DD 87,38%→36,93% hanya krn potong 64% trade → **GAGAL**. H3 (lawan drift): sisa 10d/20d Bull BOS (p=0,015/0,001), **hilang** begitu jendela overlap dibuang (p=0,45). Daya uji ~17,5 event non-overlap @20d. | `reports/swing_structure_results.csv`, `scripts/diagnose_swing_structure.py` | ✅ agen `a42d15a` (replikasi ulang) |
| **P5** | **"5 tahun terakhir" BUKAN data virgin.** Broker 2024–2026 = persis data H-6; ext 2021–2026 dipakai banyak trial → menguji ulang di sana = p-hacking. Cadangan: **M1 2009–2026 = 2,44 juta bar** untuk irisan non-tumpang-tindih. | — | ✅ agen `ab7094c` + audit |
| **P6** | **Hitungan trial 82 tak solid.** Pasangan koreksi `trial_log.csv:43/44` (20 sel swing = 1 trial) & `:47` (−1) tak terverifikasi → **E[maxSR] sejati > 2,46**. | `reports/trial_log.csv` | ⚠️ agen `a83506f` |
| **P7** | **0,713 bukan OOS terhadap H-6** (67,9% bar uji tumpang tindih sampel H-5; XAUUSD ext ≅ XAUUSDm). Memakainya lagi di jendela 5 tahun = uji di data pembentuknya. | audit H-6 | ⚠️ agen `a83506f` |
| **P8** | Jalur integrasi lapis ketiga: `DecisionFn` = `Protocol` di `backtest/engine.py:66-69` → **wrapper `_decision_fn`** di `make_decision_fn` (`backtest/runner.py`) = satu-satunya titik sisip sah. `synthesize()` (2 view) & `Decision` (frozen, 4 field) **tidak punya slot ketiga**. | `backtest/engine.py`, `backtest/runner.py` | ✅ agen `ab7094c` |
| **P9** | News: **2/30 event signifikan** → hanya sah sebagai **bias lemah**, bukan pemicu arah (konsisten lapis 1 = "indikator tren"). | `reports/full_backtest_comparison.csv` | ✅ |
| **P10** | Volume XAUUSD ext **konstan** → supply/demand berbasis volume tidak terverifikasi → harga-based saja. | `data/bars_xauusd_ext_*` | ✅ agen `ab7094c` |
| **P11** | **1.261 bar spread-nol di `bars_h4.csv`** (2014-16 100% nol, 2017 24,3%) — perlu penanganan bila H4 dipakai. | `data/bars_h4.csv` | ✅ agen `ab7094c` |
| **P12** | Hasil swing H2/H3 **tidak pernah masuk `BUKU_PUTIH.md`** (satu-satunya sebutan: baris 138 re: koreksi trial). Rufuk "bukti BOS/SMC didukung dokumen" tidak berdasar. | `BUKU_PUTIH.md` | ✅ agen `ab7094c` |

## Rancangan yang diusulkan (PENGAJUAN, belum dinilai — AI baru wajib re-review)

- **Lapis 1 — News → indikator tren.** Sudah ada (`build_fundamental_view`, event-study β, mode
  sintesis). Peran dipertegas: *bias lemah*, bukan pemicu. Tanpa perubahan struktural.
- **Lapis 2 — Teknikal → pola (indikator awal utama / pendekatan safety).** Baru: bangun
  `bot/quant/structure.py` (BOS/CHoCH/supply_demand kausal, semua kolom `*_confirmed` `astype("bool")`;
  harga-based, P10). Pola **tidak berdiri sendiri sebagai entry** (P4): diukur via **event-study
  lawan drift** dengan **kriteria LULUS/GAGAL dikunci di muka**; mundur terbaru→lama 5 tahun;
  terkondisi S/R (KEPUTUSAN PEMILIK, lihat pertanyaan terbuka). Output = **filter/kondisi safety**.
- **Lapis 3 — Teknikal → backtest eksisting.** Jalur B + preset (V1 filter tren = pengurang risiko
  lintas aset; H-6 = pra-registrasi yang LULUS OOS). Integrasi via wrapper `_decision_fn` (P8).

**Poin 1 ("parameter positif → part metode") TIDAK DITERIMA LITERAL** = seleksi pasca-fakta
(P7, `BUKU_PUTIH.md` + `run_live_grid.py:76-82`). Pengganti sah: strength filter (H-5/H-6) & V1 tren
lintas aset diadopsi sebagai **lapis safety melalui pra-registrasi baru**, bukan dengan memilih angka
PnL terbaik. AI tetap di dalamnya: llm_review sebagai *checker* (validasi mekanisme, bukan pemilih).

## Urutan implementasi (AI baru, SETELAH Fase 0 re-review)

- **Fase 0:** re-review P1–P12 dari source; laporan pendek here; putuskan nasib juri lookahead.
- **Fase 1:** fix dtype `*_confirmed` (`.astype("bool")`) + tes pengunci; fix `nearest_levels`
  (tolak dict / pakai `.values()`); tes pembuktian-gagal-dulu. **353 tes tetap lolos.**
- **Fase 2:** bangun `bot/quant/structure.py`.
- **Fase 3:** pra-registrasi lapis 2 di BUKU_PUTIH.md (data, ambang, kriteria bernomor ≥3,
  machine-evaluable, "trial yang akan ditambahkan: N → kumulatif X → Y") — dikunci SEBELUM data.
- **Fase 4:** event-study pola lawan drift; mundur 5 tahun; newest→oldest; `reports/` + 1 baris
  `trial_log.csv` **per konfigurasi** (P6).
- **Fase 5:** integrasi wrapper `_decision_fn` + walk-forward + deflated Sharpe dengan **E[maxSR]
  dihitung ulang** terhadap audit trial yang jujur. Live DILARANG sampai gerbang lolos.

## Biaya trial yang jujur

Baseline **82** (audit ulang baris `trial_log.csv:43/44/47`). Kenaikan yang wajib dicatat:
pra-registrasi lapis 2 (1) + event-study per pola berikut variasinya (preseden `diagnose_intermarket`
25 + `diagnose_us10y` 12, BUKAN "1 baris per skrip"). E[maxSR] dihitung ulang tiap penambahan.
**Dilarang:** memilih pola/horizon terbaik setelah melihat tabel (P4/P5/P7).

## Pertanyaan terbuka untuk pemilik (belum dijawab)

(a) sumber data uji jendela 5 tahun · (b) pola mentah vs terkondisi posisi S/R · (d) timeframe
pembawa struktur (M15 / H4 / D1).

---

## KEPUTUSAN PEMILIK — DESAIN SCALPING sebagai MODE BARU (2026-09-10, v0.27)

**Latar.** Scalping yang sempat dibatalkan poin-3 dihidupkan kembali sebagai **mode baru
`scalping_pola`** (bukan dilipat ke poin-1). Tiga keputusan pemilik, ditanyakan lewat
AskUserQuestion lalu **diralat** lewat pesan berikut ini. Rekamannya verbatim supaya AI
penerus (model apa pun) tidak menafsirkan ulang.

**Keputusan 1 — target TP: pip TIPIS + keyakinan tren tinggi + repetisi tinggi.**
Jawaban awal salah ketik ("pip tinggi"), lalu **Ralat** (pesan pemilik, persis):

> "keyakinan trend tinggi dengan pip tipis tetap repetisi open posisi banya itu jauh lebih
> penting dibandingnan pip terlau besar tdk prediktibel dan rawan gagal"

dan (kalimat lanjutan yang memperjelas mekanisme repetisi):

> "repetisi open posisi misal 20 open karena yakin tren mencapai beberapa pip yng terukur
> jauh lebih baik dibanding pengambilan posisi yng tdk tercapai karna incar pip besar"

Yang terukur itu **bukan** memilih per posisi; ia menjual **banyak posisi kecil** pada target
yang hampir selalu tercapai dalam tren yang diyakini. Prioritas desain: **TP tipis & hampir
selalu tercapai**, bukan TP sekali-sekali terbesar.

**Keputusan 2 — Part-TP (TP1/TP2/TP3) DIKUNCI DI MUKA sebagai aturan tunai.**
Proporsi TP1/TP2/TP3 dan jaraknya **tidak dioptimasi sebagai trial**; menjadi aturan cash
yang tetap, dicanangkan sebelum backtest `scalping_pola` dijalankan.

**Keputusan 3 — status: mode baru `scalping_pola`, bukan lipatan poin-1.**

**⚠️ Kendala mekanis yang mengikat (dari data broker, 50.000 bar M15 2024–2026):**
spread median **160 point** (=160 tick, 0,160 USD/oz), p95 280, maks 3.352. ATR(14) M15
median **5,735** price-units = **5.735 point**.
Satuan "pip" tidak boleh dibiarkan ambigu:

| Satuan pip | 50 pip = | vs spread 160 pt | Verdict |
|---|---|---|---|
| 0,001 (point) | 50 pt | **0,31×  → DI BAWAH biaya entry** | MUSTAHIL — rugi penuh spread sejak open |
| **0,01 (=10 pt)** | 500 pt | **3,1×** (8,7% ATR M15) | **VIABLE** |
| 0,05 (=50 pt) | 2.500 pt | **15,6×** (~44% ATR M15) | VIABLE |

Implikasi untuk 20-open-repetisi: tiap open membayar ≥160 point friksi → 20 open = ≥3.200
point biaya total. TP tipis di satuan 0,01/0,05 bisa menutupnya karena trending, *jika*
filter trennya nyata memprediksi langkah M15 berikutnya — itu yang harus diuji, bukan
diasumsikan. Keputusan unit pip (0,01 vs 0,05) **belum diputuskan pemilik** — bagian dari
pra-registrasi `scalping_pola`.

---

## LAPORAN WORKFLOW "Peta Bukti + Rancang 3 Lapis + Pra-registrasi" (selesai 2026-09-10)

7/13 agent hidup; **6 gagal rate-limit 503** (peta:data, peta:parameter-positif, peta:mesin-backtest,
rancang:falsifikasi-dulu, rancang:jalur-tersempit, rancang:integrasi-berlapis). Arsitektur
final = sintesis atas **3 arah yang direkonstruksi dari nama task** (karena 3 teks rancangan
mati saat 503). Verdict di bawah adalah **bukti awal untuk dire-review AI baru (Fase 0)**,
bukan keputusan final pemilik.

**Inti yang selamat dari sintesis:**

- **H-9** — pra-registrasi prasyarat lapis-2 (BOS bullish → forward 20d, lawan **drift** bukan
  nol, event **non-overlap** jarak ≥ 20d, n ≥ 30, Welch + permutation p<0,05 seed=1, biaya
  penuh seed=20260907, mode veto_only). Data `data/bars_xauusd_ext_d1.csv` (4.371 bar,
  2009→2025-12-31, **disentuh H-3 — dicatat in-sample**; hanya 548 bar 2026-01-01..09 yang
  bersih sebagai terminal sanity). Trial **+1 → 83**, E[maxSR]=2,4643. Gagal → lapis-2
  ditutup sebagai pemicu, jadi konteks/filter (pola penutupan kelas carry H-3). Ada uji
  plasebo pola lilin (hammer/shooting_star) tanpa trial tambahan.
- **6 peran AI konkret**, semua DI LUAR jalur order: penulis pra-registrasi · auditor
  look-ahead (tes gagal-dulu) · kurator data · pencatat trial (idempoten) · penerjemah
  "ditemukan-dari-data vs dikunci-di-muka" · pelapor diagnosis pasca-hasil n_configs=0.
  **AI TIDAK**: memilih parameter dari hasil, menilai verdict, menyetel validation flags.
- **3 penyimpangan dari permintaan pemilik** (alasan masing-masing tercatat): poin-1 TIDAK
  literal (tindakan p-hacking — dipakai nilai terkunci 0,713 + EMA/ADX default sebagai
  safety, nol parameter baru dari PnL); poin-2 pattern jadi pemicu HANYA bila H-9 lulus +
  safety 5-tahun DIBATASI (jendela 2021–2026 tercemar pembentuk 0,713, tak bisa
  dikalibrasi-ulang tanpa look-ahead data); poin-3 yang dihentikan = backtest **pencarian**
  (12 sel scalping 0/4) sedangkan backtest **verifikasi** (H-9, H-10) tetap jalan.
- **Keputusan pemilik yang masih WAJIB** (tidak boleh diputus AI): **koridor data H-10**
  — (a) jalankan H-7 BTC (pra-registrasi lengkap, tertunda) sebagai validasi lintas-aset,
  dan/atau (b) forward test demo Fase 6 (butuh VPS Windows + dana demo). Rekomendasi agen:
  H-7 dulu + paralel belanja Fase 6. Biaya H-9+H-10 = +2 → kumulatif 84, E[maxSR]=2,4686.
- **Defect terbuka terberat:** audit trial 82 (pasangan baris 43/44 + koreksi −1 baris 47)
  belum independen → E[maxSR] sah bisa jauh di atas 2,46; bar H4 2014–2017 rusak tak
  disadari di uji lama; model spread stokastik seed-dependent.

Urutan kerja yang diusulkan agen (semua menambah_trial=False kecuali H-9/H-10): fix dtype
`*_confirmed` `.astype(bool)` → tes pengunci gagal-dulu + tes tepi kanan → fix `nearest_levels`
tolak dict → bangun `bot/quant/structure.py` → tulis blok PRA-REGISTRASI H-9 di sini →
jalankan `scripts/prasyarat_bos_structure.py` → blok HASIL H-9 → wrapper strength (pola
`deflated_sharpe.py:208-218`) → skrip integral H-10 (siap, TIDAK dijalankan sampai koridor
data diputus) → rekonsiliasi trial + E[maxSR] sah.

**Catatan untuk AI penerus (Fase 0, tersisa):** juri lookahead `a89d4ff` masih belum
diserap — putuskan jalan-ulang vs re-review; re-konfirmasi angka H-9/H-10 di atas dari file
sebelum menjalankan apa pun (grade data H-9 = in-sample terhadap insight H-3, bukan virgin).

## MTF CONFLUENCE HEATMAP — PANEL MONITORING (v0.28, 2026-09-10)

Permintaan pemilik (2026-09-10): *"PENAMBAHAN MTF CONFLUENCE HEATMAP monitoring, M5 M15 H1 H4,
Tren zone Momentum CVD FLOW Breakout, Volume Flow Bullish or Bearish, Buy Vol>Net CVD Sell Vol
based last 20 candle."*

**Status: TIDAK menambah trial (0).** Heatmap adalah panel **monitoring konteks visual di luar
jalur order** — tidak dipanggil `build_technical_view`, `synthesis.py`, maupun
`backtest/engine.py` (keputusan pemilik: "ya, tampilan saja"). Empat pilihan konfigurasi
diputus dari awal:

| Aspek | Keputusan (rekomendasi diterima) |
|---|---|
| Peran | Context-only display; tidak ada `decision_fn` baru, tidak ada trial |
| Sumber data | M5/H1: resample dari cache M1 live (`data/m1_live_cache.csv`); M15/H4: file deposit `bars_*.csv` (`tick_volume` nyata) |
| Flow/CVD | **Proxy delta** 20 bar (vol candle naik vs turun) + CVD terakumulasi; berlabel jujur proxy/terakumulasi |
| Skope | Panel `view-heatmap` di `dashboard/status_app.py` + modul murni `bot/quant/confluence.py` |

**Fakta data yang mengikat (diverifikasi):** `bars_xauusd_ext_m1.csv` memiliki volume
`nuniq=1` (semua nol) → CVD/arah bid-ask SEJATI tidak tersedia dari file mana pun. Yang
dihitung: proxy delta. `tick_volume` adalah jumlah tick agregat per bar tanpa arah. Label
"N/A" muncul saat data TF tidak tersedia (M5/H1 sebelum runner live menulis cache M1).

**Anti look-ahead:** semua sel memakai bar tertutup (`.shift(1)`); kolom boolean ber-dtype
`bool` (P1); `flow_rows` menghitung konfirmasi pecahan setelah total bar. Uji di
`tests/test_confluence.py` (11 tes hermetic via `data_dir` injeksi).

**Penulisan cache M1 — `live_runner.py` (v0.29, 2026-09-10):** loop live kini menulis
`data/m1_live_cache.csv` setiap iterasi lewat `data_feed.save_m1_cache()` — sehingga M5/H1
(di-resample) tidak lagi "N/A" selama runner hidup. Aturan yang dipegang:

- Hanya bar **tertutup** yang masuk cache — bar terakhir MT5 (masih terbentuk)
  dibuang (`iloc[:-1]`) sebelum disimpan; konsisten dengan aturan arsitektur #4.
- **Menulis atomic** (temp + rename): pembaca (dashboard, `confluence.fetch_mtf_data`)
  tidak pernah melihat file setengah tertulis.
- **Menolak file kosong**: ketiadaan file = "belum ada data"; kosong-live tidak boleh
  menyamar jadi file berisi (pola galat-dipetakan-ke-kosong, v0.19).
- Gagal menulis cache TIDAK menghentikan loop keputusan — monitoring hanya konteks visual.
- **TIDAK menambah trial**: menulis file cache bukan konfigurasi yang diuji; trial tetap 82.

**Status implementasi:** `bot/quant/confluence.py` + 11 tes hijau; `data_feed.save_m1_cache`
+ 5 tes hermetic (`tests/test_m1_cache.py`, termasuk integrasi: cache → M5/H1 hidup). Panel
dashboard ter-render (HTTP 200, M15/H4 bernilai nyata offline, M5/H1 "N/A" sebelum runner
live menulis cache). Suite penuh **374/374** lolos.

---

## PRA-REGISTRASI H-11: RUNNER 4 PREDIKTIF-LIMIT STRADDLE (v0.30, 2026-09-10)

**Mengapa uji sah:**
Keputusan pemilik (2026-09-10) mengganti model reactive market-order runner 4 menjadi model prediktif-limit order: straddle BUY LIMIT dan SELL LIMIT dipasang bersamaan di level pola terkonfirmasi (S/R, swing terakhir). Workflow `praregistrasi-h11-limit-straddle` (6 agent, 507k token) menghasilkan verdict LAYAK DENGAN SYARAT. Rancangan terpilih: `fractal_swing`.

**Hipotesis tunggal:**
> "Memasang BUY LIMIT di swing low terkonfirmasi dan SELL LIMIT di swing high terkonfirmasi M15 dengan TP 300 point dan SL 300 point (R:R 1:1), dibatalkan setelah 3 bar M15 tanpa fill (TIF=3) dan pembatalan OCO seketika saat salah satu sisi terisi, menghasilkan Profit Factor > 1,15 dan Win Rate >= 55,0% pada data out-of-sample broker XAUUSDm dengan model biaya penuh."

**Data:**
Broker `data/bars_m15.csv` (50.000 bar, 2024-07-24 s.d. 2026-09-04, 19 nilai spread unik, median 160pt, p95 280pt) dan resolusi eksekusi sub-bar M1 dari `data/bars_xauusd_ext_m1.csv` untuk memecahkan kebutaan urutan intrabar (path-dependency failure).

**Parameter dikunci di muka:**

| Parameter | Nilai | Asal |
|---|---|---|
| Level Buy Limit | `last_low_confirmed` | `bot.quant.levels.swing_levels(m15_hist, n=5)`, shift(5), dtype bool |
| Level Sell Limit | `last_high_confirmed` | `bot.quant.levels.swing_levels(m15_hist, n=5)`, shift(5), dtype bool |
| Offset minimum | 160 point (0,160 USD) | 1,0× spread median broker XAUUSDm; order batal bila jarak ke open < 160pt |
| Take Profit (TP) | 300 point (0,300 USD) | Keputusan pemilik terkunci di muka |
| Stop Loss (SL) | 300 point (0,300 USD) | Rasio R:R 1:1 proporsional; menolak mutlak SL 2×ATR (R:R 1:38 bunuh diri) |
| Time-In-Force (TIF) | 3 bar M15 (45 menit) | Keputusan pemilik; order unfilled expired otomatis pada open bar ke-4 |
| OCO Logic | Instant Sibling Cancel | Satu sisi terisi → sisi lawan dibatalkan seketika pada bar/tick yang sama |
| Sizing risiko | 0,25% per sisi | Total risiko maksimum bila kedua sisi terisi = 0,50% per trade |
| Resolusi eksekusi | Sub-bar M1 | Mencegah path-dependency bias pada bar M15 yang median range-nya 2.469–5.735pt |
| Rumus fill Buy Limit | `low + spread <= limit` | OHLC MT5 berbasis Bid; Buy Limit eksekusi di Ask = Bid + Spread |
| Rumus fill Sell Limit | `high >= limit` | Sell Limit eksekusi di Bid |

**Kriteria LULUS (semua wajib lolos):**
1. Profit Factor (PF) > 1,15 pada data out-of-sample dengan model biaya penuh (spread terdistribusi + komisi 0).
2. Win Rate >= 55,0% dengan jumlah sampel eksekusi n_trades >= 100 trade (menutup defisit asimetri spread MT5).
3. Maximum Drawdown (Max DD) < 12,0% sepanjang periode pengujian out-of-sample (di bawah circuit breaker 16,0%).
4. Permutation test p-value < 0,05 atas 1.000 permutasi acak (Sharpe signifikan di atas nol).
*Gagal salah satu = GAGAL.*

**Batasan disebut sekarang:**
Erosi spread median 160pt menggerus 53,3% dari target keuntungan 300pt. Asimetri MT5 membuat jarak Bid ke TP menjadi 460pt dan ke SL hanya 140pt pada Buy Limit; win rate impas random walk rontok ke 23,3%. Strategi ini sangat bergantung pada elastisitas pantulan swing high/low untuk mengatasi hambatan friksi.

**Trial yang akan ditambahkan:**
1 trial tunggal → kumulatif 82 → 83. E[maxSR](83) = 2,4643 (tahunan 39,12).

---

## PRA-REGISTRASI H-9: POTENSI PRASYARAT LAPIS-2 STRUKTUR (BOS) SEBAGAI PEMICU (ditulis 2026-09-11, SEBELUM dijalankan)

**Apa yang sedang diuji, dan mengapa ia sah.** H-3 (subset dari `diagnose_swing_structure.py`) menemukan bahwa **Break of Structure (BOS) bullish** — close > `last_high_confirmed` — diikuti forward return positif (+1,33%/20d, p&nbsp;≈&nbsp;3,2e-5) dan **BOS bearish** diikuti mean reversion (+0,97%/20d). Temuan itu **in-sample**: berasal dari data XAUUSD eksternal 2009–2025 yang sama jenuh dengan puluhan trial lain (`ext_regime_test`, `hedge_sim`, `biased_grid_sim`, `vol_target_sim`, `preset_cell`...). Memakai BOS sebagai aturan dagang → melaporkan performanya pada data yang sama adalah p-hacking.

Yang sah adalah **mengunci parameter di muka** lalu menguji pada data yang **tidak pernah dipakai membentuk** insight-nya. `data/bars_xauusd_ext_d1.csv` (4.370 bar, 2009-03-16 → 2026) memang **sudah disentuh H-3** — jadi ia **in-sample terhadap insight BOS** dan grade-nya dicatat jujur sebagai in-sample. Satu-satunya potongan yang bersih adalah 548 bar 2026-01-01 → 2026-09 (terminal sanity, tidak menentukan verdict). Karena itu H-9 adalah **prasyarat**: menguji apakah mekanisme (BOS bullish → tren 20 hari) ada pada data yang sama menelurkan insight — bila gagal di sini, ia tak akan lulus di mana pun, dan lapis-2 ditutup sebagai **pemicu** dan diturunkan jadi konteks/filter. Bila lulus, H-10 dijalankan pada koridor data yang berbeda (keputusan pemilik) untuk membuktikan keluar dari data yang membentuk temuan.

**Hipotesis tunggal (pra-registrasi — tidak akan dimodifikasi setelah hasil terlihat):**
> "Close menembus `last_high_confirmed` (BOS bullish, n_swing=2) pada bar D1 yang sudah tutup memprediksi return **20 hari ke depan** LEBIH BESAR dari drift (ekspektasi kondisi tak-kejadian pada data yang sama), dengan event non-overlap berjarak ≥ 20 hari dan n ≥ 30."

**Data:**
- `data/bars_xauusd_ext_d1.csv` — 4.370 bar, 2009-03-16 → 2026-01-09. Grade **in-sample terhadap insight H-3** (jujur dinyatakan); 548 bar 2026 hanya terminal sanity.
- Kolom: open/high/low/close/volume/spread (spread = 260 tetap dari sumber; biaya model penuh dipakai di langkah konfirmasi, seed=20260907).

**Parameter dikunci — tidak boleh disetel setelah hasil terlihat:**

| | Nilai | Asal |
|---|---|---|
| Pemicu | **BOS bullish** (close > `last_high_confirmed`) | `bot/quant/structure.detect_bos`, n_swing=2, kolom `bos_bull_entry` |
| Fragmentasi swing | `n_swing = 2` | baku H-3 / swing_levels |
| Horizon | **20 hari** | horizongagal H-3 yang paling kuat (rho=+0,063, p=3,2e-5) |
| Arah uji | **lawan drift** (vs ekspektasi kondisi non-kejadian) | bukan vs return nol — H-3 mengukur vs drift |
| Event non-overlap | **jarak ≥ 20 hari** | horizon — peristiwa ganda terlalu dekat tidak independen |
| n minimum | **n ≥ 30 event** | bicara daya uji — di bawah ini hasil tak bisa dibedakan dari kebetulan |
| Uji | **Welch t-test + permutation test** | seed=**1** |
| Ambang p | **p < 0,05** (dua-ekor) | dikunci |
| Biaya | **model biaya penuh** (spread seed 20260907) | di langkah konfirmasi performa, bukan pembanding drift mentah |
| Mode | `veto_only` | baku proyek |

**Perbandingan — bukan return nol, melainkan lawan drift.** Return 20 hari setelah event dibandingkan dengan *ekspektasi* dari seluruh kondisi tak-kejadian pada data yang sama (prosedur blok bootstrap tetap menghormati overlap dan korelasi). Ini mencegah BOS "lulus" hanya karena emas umumnya naik di 2009–2026.

**Kriteria LULUS — keduanya wajib:**
1. **Welch t-test p < 0,05** (mean return 20d pasca-event > drift) dengan n ≥ 30 event non-overlap.
2. **Permutation test p < 0,05** (seed=1, blok 20 hari, 1.000 permutasi) — hasil bukan artefak pemilihan event.

Plus **diagnostik** (tidak menentukan verdict): uji plasebo pola lilin `hammer`/`shooting_star` dijalankan pada data yang sama — jika plasebo menunjukkan "efek" sebesar BOS, itu sinyal seluruh pendekatan ini sensitif terhadap kebetulan, dan dinyatakan demikian meski H-9 lulus.

**Yang TIDAK boleh dilakukan bila gagal:** mencoba horizon lain, memakai `n_swing` lain, pindah ke BOS bearish, menyetel ulang ambang, atau berpindah potongan periode. Semua itu pemindaian. Bila gagal → **lapis-2 ditutup sebagai pemicu BOS** dan diturunkan menjadi konteks/filter (pola penutupan kelas carry H-3).

**Trial yang akan ditambahkan:** **1** → kumulatif 82 → **83**. E[maxSR](83) = **2,4643** (tahunan 39,12). *RENCANA.md:3249 menyatakan "H-9 → trial +1 → 83, E[maxSR]=2,4643"; kumulatif saat H-9 dijalankan dibaca dari baris TERAKHIR trial_log (82), jadi +1 → 83. H-16 lain (H-10) jika dijalankan menambah 83 → 84 (E[maxSR]=2,4686).*

**HASIL H-9 (dijalankan 2026-09-11, `scripts/prasyarat_bos_structure.py`) — GAGAL, signs-arah BOS justru TERBALIK dari H-3:**

| Ukuran | Nilai | |
|---|---|---|
| BOS bullish (n_swing=2) | 258 event | |
| Setelah non-overlap ≥ 20d | **132** (≥ N_MIN=30) | daya uji terpenuhi |
| Mean return 20d pasca-event | **+0,48%** | |
| Drift (semua bar, blok bootstrap) | **+0,81%** | |
| Selisih vs drift | **−0,33%** | arah SALAH |
| Welch t | **−1,1453** | |
| Welch p | **0,2542** | GAGAL (perlu <0,05) |
| permutation p (seed=1, 1000 permutasi) | **0,5215** | GAGAL |
| **VERDICT** | **GAGAL** | |

**Placebo (diagnostik, bukan verdict):** hammer `n=108 mean=+1,02% p=0,0192` · shooting_star `n=93 mean=+0,84% p=0,0468` — keduanya muncul "signifikan" terhadap return nol → bukti **fragilitas event-based**: efek sebesar itu muncul untuk pola lilin acak sekalipun bila dibandingkan lawan nol. H-9 sabar membandingkan lawan **drift**, dan perbandingan itulah yang membalikkan kesimpulan.

**Apa yang gagal — dan mengapa ia bukan "nyaris":** H-3 menemukan BOS bullish → +1,33%/20d. Uji prasyarat pada data yang sama menelurkan temuan itu justru memberi **−0,33%** vs drift. **Selisih+1,33% H-3 adalah drift emas 2009–2026 (+0,81%/20d ditambah seleksi event), bukan efek BOS.** Momentum kecil yang terukur (mean &gt; 0) tidak lebih tinggi dari keseluruhan pasar; event BOS bullish sedikit *mengungguli rata-rata* — arah yang dalam literatur SMC dibaca sebagai sinyal "breakout lonjakan", ternyata dalam data ini rata-rata piggyback, bukan out-performance.

**Sesuai "Yang TIDAK boleh dilakukan bila gagal" (tidak digeser):** tidak mencoba `n_swing` lain, horizon lain, BOS bearish, ambang lain, potongan periode lain. ***Lapis-2 ditutup sebagai PEMICU BOS.*** BOS tetap sah sebagai **konteks/filter** (CHoCH, S-D zone, Dow structure tetap dipakai sebagai konteks di `bot/quant/structure.py`) — tetapi **BOS tidak pernah dijadikan pemicu order**, dan H-10 (uji terpisah, koridor data berbeda) **tidak dijalankan** untuk mekanisme ini: prasyaratnya sudah gagal pada data yang sama yang menelurkannya, sehingga uji terpisah di koridor berbeda kehilangan makna. History ditutup, bukan gagal; tidak akan di-rewrite.

**Trial:** +1 → kumulatif **82 → 83** (tercatat Di `reports/trial_log.csv`, row terakhir `cumulative=83`). E[maxSR](83) = **2,4643** (tahunan 39,12) — ambang pembuktian untuk seluruh hipotesis selanjutnya ikut naik. Hasil mentah: `reports/prasyarat_bos_structure.csv`.

---



---

## Riwayat Revisi — Sistem Dashboard & Infrastruktur

### v0.27 — Panel Analisis Teknikal XAU/USD Komprehensif + AI Warren Advisor (2026-09-10)

**Latar belakang.** Dashboard monitoring sebelumnya menampilkan status proses, backtest preset, dan heatmap konfluensi, tetapi tidak menyajikan analisis teknikal gaya platform institusional. Pemilik proyek meminta tampilan identik dengan panel Analisis Teknikal Investing.com — tiga speedometer gauge, matriks ringkasan 9 timeframe, tabel 12 indikator teknikal, tabel 12 moving average, dan tabel pivot 5 metode.

**Komponen yang dibangun.**

*1. `bot/quant/investing_tech_summary.py` — mesin analisis teknikal murni.*

Mengimplementasikan seluruh perhitungan tanpa TA-Lib, murni NumPy/Pandas. Arsitektur file:

- `fetch_investing_tech_data()` — membaca `data/bars_m15.csv` dan meresampling ke 9 timeframe: `1m`, `5m`, `15m`, `30m`, `1h`, `5h`, `1D`, `1W`, `1M`.
- `compute_indicators(df)` — 12 indikator teknikal: RSI(14), STOCH(9,6), STOCHRSI(14), MACD(12,26), ADX(14), Williams %R, CCI(14), ATR(14), Highs/Lows(14), Ultimate Oscillator, ROC, Bull/Bear Power(13). Semua kausal — `.shift(1)` ketat, sinyal dari bar tertutup.
- `compute_moving_averages(df, price)` — SMA & EMA periode 5, 10, 20, 50, 100, 200 vs harga saat ini.
- `compute_pivot_points(df)` — 5 metode industri: Klasik, Fibonacci, Camarilla, Woodie's, DeMark's — S3, S2, S1, Pivot, R1, R2, R3.
- `compute_gauge_angle(indicators, mas)` — rank komposit indikator dan MA (−2 s.d. +2) dipetakan ke sudut −72° s.d. +72° secara linier.
- `build_investing_technical_analysis(ohlc_dict, active_tf)` — menyusun semua komponen menjadi dict tunggal siap konsumsi API.

*2. `bot/ai/warren_advisor.py` — reverse-engineering penalaran AI Warren Investing.com.*

Mengimplementasikan `generate_warren_analysis(tech_data, sync_status)` yang menghasilkan:

- **Deteksi rezim pasar** — divergensi struktural multi-timeframe: bila 1H & 1D `Sangat Jual` tetapi 1W `Sangat Beli` → "Pullback dalam Uptrend, bukan pembalikan tren besar". Bila sebaliknya → "Relief Rally dalam Downtrend".
- **Evaluasi osilator** — RSI di zona 35/65, MACD histogram arah dan magnitude, ADX ≥ 25 sebagai konfirmator kekuatan tren.
- **Level pertahanan kritis** — Pivot S1, S2, Pivot, R1, R2 dari metode Klasik disorot sebagai target pantauan.
- **Sorotan makro** — placeholder FOMC/CPI/NFP siap diisi scraper kalender.
- **Markdown laporan penuh** — `full_report_markdown` berisi "Rangkuman Eksekutif AI Warren", "Konfluensi & Divergensi Multi-Timeframe", "Level Pertahanan Kritis", dan "Kesimpulan Bias".

Output:

```python
{
  "headline": "Bearish Jangka Pendek, namun Bullish Struktural",
  "regime": "Pullback dalam Uptrend",
  "bias_action": "NETRAL-WASPADA",
  "summary": "...",
  "key_levels": {"s1": "...", "s2": "...", "pivot": "...", "r1": "...", "r2": "..."},
  "indicators": [...],
  "multi_timeframe": [...],
  "full_report_markdown": "..."
}
```

*3. `dashboard/status_app.py` — helper + cache + endpoint + UI.*

Cache memori 15 detik (`_tech_cache`) mencegah latensi resample I/O berulang; perpindahan tab timeframe di frontend berjalan < 0,02 s setelah hit pertama.

Endpoint baru:
- `GET /api/technical-summary?tf=<tf>` — 9 pilihan timeframe.
- `GET /api/warren-advisor?tf=<tf>` — analisis Warren berbasis data timeframe terpilih.

Panel UI `#view-technical`:
- **3 Speedometer Gauge SVG** — Indikator Teknikal (kiri), Rangkuman (tengah, lebih besar), Moving Average (kanan). Busur semi-lingkaran 180° dibagi 5 segmen 36° dengan gap 1,4°: Sangat Jual (`#df2929`), Jual (`#f57272`), Netral (`#ffd15c`), Beli (`#68d391`), Sangat Beli (`#10b981`). Jarum pivot `(120, 120)` dengan animasi CSS `transform: rotate(${angle}deg)` transisi 0,65 s cubic-bezier(0.34, 1.56, 0.64, 1).
- **Tombol 9 Timeframe** — switching AJAX tanpa reload halaman.
- **Matriks Ringkasan Multi-Timeframe** — 9 sel berwarna sesuai sentimen.
- **Tabel Rincian Indikator Teknikal** — 12 baris dengan nilai dan tindakan.
- **Tabel Moving Average** — SMA & EMA 6 periode, warna Beli/Jual.
- **Tabel Pivot Points** — 5 metode × 7 level (S3–Pivot–R3).
- **Kartu AI Warren Advisor** — headline rezim, bias tindakan, level kritis, laporan narasi.

*4. `tests/test_dashboard_technical_panel.py` — suite 5 tes.*

Menguji: helper teknikal, helper Warren, endpoint `/api/technical-summary`, endpoint `/api/warren-advisor`, dan render DOM `#view-technical`. Semua 5 lulus tanpa MT5.

**Geometri gauge — desain yang ditetapkan.**

| Zona | Busur (°) | Warna | Sudut jarum |
|---|---|---|---|
| Sangat Jual | 180° – 145,4° | `#df2929` | −72° |
| Jual | 144° – 109,4° | `#f57272` | −36° |
| Netral | 108° – 73,4° | `#ffd15c` | 0° |
| Beli | 72° – 37,4° | `#68d391` | +36° |
| Sangat Beli | 36° – 1,4° | `#10b981` | +72° |

**Aturan yang berlaku.** Panel ini adalah visualisasi, bukan jalur keputusan. Data yang ditampilkan gauge dan tabel Warren **tidak pernah** dipakai sebagai sinyal live — sumber keputusan tetap `build_technical_view` yang sudah melalui pra-registrasi dan uji. Gauge Investing.com memakai harga real-time (bukan bar tertutup), sehingga memakai nilainya langsung sebagai sinyal melanggar aturan #4 (`sinyal selalu dari bar tertutup`) dan #5 (`data fundamental dipakai dengan timestamp rilis`).

**Silent test koneksi tiga komponen (2026-09-10).**

Workflow `wf_a50cbf88-b23` menjalankan 3 agen paralel:

| Komponen | Status | Detail |
|---|---|---|
| MetaTrader 5 | **TERHUBUNG** | Akun 463922932, Exness-MT5Trial17, DEMO, saldo $101.503,76, AutoTrading `trade_allowed=True` |
| Dashboard | **28/28 TES LULUS** | Semua endpoint 200 OK — payload `technical-summary`, `warren-advisor`, `account-summary` terverifikasi |
| Python Control Center | ⚠️ Agen error | Bukan kegagalan koneksi — agen workflow memakai `effort='xhigh'` yang ditolak `claude-sonnet-4-6` (400 invalid_request_error); koneksi aktual runner grid terpisah dari error ini |

**Jumlah tes setelah v0.27: 396/396 passed.**

### v0.31 — Konsistensi Display–Analisis Struktur SMC: Satu Definisi + Konteks Aktif (2026-09-11)

**Latar belakang.** Uji H-9 (trial 83) GAGAL membuktikan BOS/CHoCH/Order Block/FVG **bukan**
sinyal arah: BOS bullish justru membawa forward 20d −0,33% (vs drift +0,81%), Welch p 0,2542.
Menampilkan struktur sebagai "sinyal SMC" di indicator akan menyesatkan pemakai. Kesimpulan
pemilik (2026-09-11): **"Satu definisi + konteks aktif"** — struktur dihitung dari **satu
definisi** (swing n=2) di ketiga lapisan, ditampilkan hanya sebagai **konteks pasif**,
tidak pernah masuk `direction`/`strength`, SL, atau TP.

**Komponen yang dibangun.**

*1. `dashboard/status_app.py` — `read_structure_context()` + endpoint + panel.*

`read_structure_context()` memakai **sumber keputusan yang sama** dengan panel: ia memanggil
`build_technical_view(m15, h4, CONFIG.technical)` seperti jalur live, lalu membaca
`tv.components["structure"]`. Nilai yang tampil = nilai yang dipakai sistem — bukan panel
Investing.com (visual, harga real-time) dan bukan duplikasi perhitungan.

- **Sinkronisasi live:** menggabungkan `data/bars_m15.csv` (deposit) dengan
  `data/m1_live_cache.csv` (ditulis `live_runner` tiap iterasi — bar tertutup, atomic).
  M1 di-resample ke 15 menit (aturan waktu TUTUP), dibatasi ≤ bar M1 terakhir, lalu H4
  di-resample dari gabungan. `as_of` = **2026-09-11T02:00:00 UTC** — sinkron dengan display
  MQL5, bukan beku di akhir file deposit (2026-09-04).
- **Kausal ketat:** butuh ≥200 bar M15 dan ≥200 bar H4; bila kurang → `None` → panel
  menampilkan catatan cadangan.
- **Cache memori 15 detik** (`_structure_cache`, pola `_tech_cache`).
- **Endpoint:** `GET /api/structure-context` → 404 bila data struktur tak tersedia.
- **Panel `#view-technical` — "Struktur SMC — Nilai yang Dipakai Sistem":** pill
  BULLISH/BEARISH/NEUTRAL (`struct-verdict`), penanda BOS↑/BOS↓/CHoCH↑/CHoCH↓
  (`struct-bos` — tag "tidak" diredupkan), sisi PREMIUM/DISCOUNT/EQ + `% dari EQ`
  (`struct-side`), zona Supply/Demand top–bottom (`struct-zones`), pill arah keputusan
  `struct-dir` + strength, dan deklarasi H-9 GAGAL di catatan kaki.

*2. Satu definisi n=2 di ketiga lapisan.*

| Lapisan | Lokasi | Definisi struktur |
|---|---|---|
| Python (kanonik) | `bot/quant/structure.py:144` (`n=2`) | BULLISH = HH+HL, BEARISH = LH+LL, NEUTRAL = campuran |
| Python view | `_compute_structure_context()` (`bot/quant/view.py`) | status + nama, `bos_*`/`choch_*`, zona Supply/Demand (window 50), premium/discount (lookback 100, `(price−eq)/(high−low)×100`) |
| MQL5 | `AlgoDashboard.mq5` (`InpSwingSMC=2`, komentar "spec kanonik structure.py:144") | loop swing E-series, `market_phase`, formula premium/discount **identik** |
| Dashboard | `read_structure_context()` → `build_technical_view` | sumber yang sama dengan jalur keputusan |

Nuansa yang didokumentasikan: `direction` (EMA cross + gerbang ADX + HTF) dan
`structure_name` (Dow HH/HL) **bisa berbeda** di pasar campuran satu langkah — keduanya
konteks, keduanya ditampilkan, perbedaan direkonsiliasi lewat pill arah terpisah. (Pada
render 2026-09-11 02:00: structure BULLISH, `direction` −1.)

*3. `tests/test_structure_context.py` — suite 5 tes.*

Mengunci kontrak "konteks pasif": (1) struktur tersimpan di `components["structure"]`
dengan field inti (`n_swing`, struktur ±1/0, `bos_*`/`choch_*`, zona, `premium_discount`);
(2) menambah kunci struktur **tidak mengubah** `direction`/`strength`; (3) `synthesize`
hanya membaca `components["blocked_by"]` — struktur tak mengubah keputusan mode mana pun;
(4) kunci struktur dibatasi — bidang yang bisa terbaca sebagai sinyal (`buy_signal`/
`sell_breaker`) membuat tes **gagal**; (5) kausalitas dari bar tertutup — `pct_from_eq`
tidak NaN, `low ≤ price ≤ high`.

**Aturan yang berlaku.** Struktur = konteks pasif dari bar tertutup, konsekuensi H-9 GAGAL
(trial 83). Ia **tidak pernah** jadi pemicu order, SL, atau TP, dan **tidak menambah trial**
(preseden `confluence.py` — tidak dipanggil sintesis/engine). Trial kumulatif tetap **83**,
E[maxSR](83) = 2,4643. Hasil H-9: `reports/prasyarat_bos_structure.csv`.

**Jumlah tes setelah v0.31: 474/474 passed (215,75 s).**

### v0.34 — Sistem Hanzo AI: Master Arbiter 1 Runner di atas Laporan 3 Core (2026-09-17)

**Latar belakang & keputusan pemilik (2026-09-17).** Pemilik merevisi arsitektur eksekusi:
bukan grid multi-runner independen, melainkan **SATU runner master AI ("hanzo")**, dengan
seluruh keputusan entry diambil oleh AI arbiter (Hanzo AI) di atas laporan 3 core.

**Arsitektur 3 Core + Master Arbiter:**
1. **2 Mesin Deterministik:**
   - *Teknikal* (`build_technical_view` — EMA cross, ADX filter, HTF H4).
   - *Pola/Struktur* (`build_structure_view` — SMC swing n=2, HH/LL, BOS, Supply/Demand).
2. **AI Wartawan (Fundamental):**
   - Komponen berita (Komponen D, `news_sentiment.py` + `score_news_sentiment.py`),
     skor LLM pra-hitung di luar jalur keputusan, peluruhan eksponensial.
   - Mengisi laporan berita lengkap + driver + status kalender/COT/DXY.
3. **Sintesis Deterministik:**
   - `synthesize(mode="hierarchy")` menghasilkan `Decision` + `core_status`
     (AKTIF/LEMAH/ABSEN per core) + `cores_absen`.
4. **Hanzo AI (Master Arbiter, lapisan LIVE — `bot/ai/hanzo.py`):**
   - **Aturan bahan masakan:** "Bahan masakan harus ketiganya terlapor — jika tidak,
     Hanzo MENOLAK." Bila `cores_absen` tidak kosong → verdict `TOLAK` secara deterministik
     SEBELUM memanggil LLM (hemat token, aman, tidak mungkin meloloskan bahan kurang).
   - **AI mati → TIDAK entry:** bila LLM gagal / URL mati / JSON rusak / arah dibantah →
     verdict `TOLAK` (`tolak(ai_mati)` / `tolak(parse_gagal)` / `tolak(arah_dibantah)`).
     Tidak ada fallback deterministik untuk MEMBUKA posisi. (Posisi terbuka tetap dijaga
     exit-management server-side).
   - **Eksekusi:** MARKET order + SL/TP absolut dari Hanzo (diteruskan via `structural_sl`
     dan `structural_tp` ke `plan_order` → `send_market_order`).
   - **Audit trail:** setiap keputusan mencatat `diputuskan_oleh = hanzo | tolak(bahan_tidak_lengkap) | tolak(ai_mati) | tolak(parse_gagal) | tolak(arah_dibantah)`.

**Pra-Registrasi & Kunci Metodologi:**
- Hanzo adalah komponen keputusan baru di lapisan LIVE (`live_runner.py`).
- Fungsi murni (`synthesis.py`, `view.py`) **tidak tersentuh LLM** (aturan #2 terjaga).
- `HanzoConfig(calibrated=False)` → `CONFIG.unverified()` mengunci live REAL; akun DEMO boleh berjalan.
- Backtest tetap memakai jalur deterministik 3-core (`synthesize(mode="hierarchy")`); live bisa menyimpang karena intervensi Hanzo — dinyatakan jujur apa adanya.
- Magic number: **20260504** (gold `hanzo`, style 500 + mode 4) dan **20270504** (BTC `btc_hanzo`), disjoint dari blok grid lama.
- Runner aktif: **1 runner tunggal** (`get_active_runner_configs()` = `[hanzo]`). Grid lama tetap ada di `get_all_runner_configs()` (10 total: 5 gold + 5 BTC) untuk kompatibilitas registry & status.

**Verifikasi:**
- `tests/test_hanzo.py` (10 tes): penolakan bahan kurang tanpa LLM, penolakan saat AI mati, penolakan saat arah dibantah, persetujuan entry saat lengkap + validasi SL/TP, pemetaan ke `plan_order`, dan perakitan laporan 3-core.
- `tests/test_live_runner_config.py`: 1 runner aktif (hanzo, magic 20260504), 10 total runner cermin BTC.
- Seluruh suite unit test lulus tanpa terminal MT5.


