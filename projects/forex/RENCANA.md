# RENCANA.md — PRD, Tech Stack, dan Peta Eksekusi

**Revisi:** 2026-09-07 (keenam) · **Status gerbang:** Fase 4 & 5 **GAGAL** (v0.15); bias arah tren pada grid **ditutup sebagai kelas desain** (v0.16, sebab geometris); live DILARANG sampai redesain

Dokumen ini adalah **rencana eksekusi**: apa yang dibangun, dengan apa, dalam urutan apa, dan
apa yang menahan tiap langkah. Ia melengkapi — bukan menggantikan — dokumen lain:

| Dokumen | Peran | Bila bertentangan |
|---|---|---|
| `BUKU_PUTIH.md` | Kontrak metodologi, **sumber keputusan** | buku putih menang |
| `RENCANA.md` (ini) | PRD, tech stack, urutan kerja, backlog | tunduk pada buku putih |
| `CLAUDE.md` | Status ringkas untuk sesi berikutnya | ringkasan, bukan otoritas |
| `knowledge/INDEX.md` | Matriks 47 bab PDF + disposisinya | rujukan teknik |

Versi visualnya ada sebagai artifact:
- PRD & roadmap — https://claude.ai/code/artifact/e7501fbd-3479-4fa2-8ef4-30456fa59daa
- Mindmap anatomi — https://claude.ai/code/artifact/e2535463-785f-4216-85e7-e86bda0cc113

---

## 1. Definisi Produk

Bot trading otomatis untuk emas spot (XAUUSDm) di M15, berjalan di atas terminal MetaTrader 5.
Yang membedakannya dari bot tren biasa: **arah trade ikut ditentukan analisis fundamental**,
bukan hanya indikator harga. Fundamental bukan filter risiko yang menempel di belakang — ia
salah satu dari dua jalur analisis yang setara.

### 1.1 Hipotesis yang diuji

> Menggabungkan arah tren teknikal dengan bias fundamental menghasilkan risk-adjusted return
> yang lebih baik dibanding tren teknikal saja — karena bias fundamental menyaring sinyal tren
> yang berlawanan dengan arah repricing makro.

### 1.2 Kriteria falsifikasi — dan statusnya

Kriteria ini dikunci **sebelum** backtest pertama, supaya standar tidak bisa digeser saat
hasilnya mengecewakan.

| Hipotesis ditolak bila… | Status | Hasil terukur |
|---|---|---|
| `gate` tidak mengungguli baseline teknikal pada Sharpe **dan** max DD | **TERPENUHI** | gate 2,12 vs veto_only 2,11; DD identik 15,1% (angka v0.10, setelah perbaikan look-ahead — kesimpulannya sama seperti sebelum perbaikan) |
| Mayoritas β_event tidak signifikan (\|t\| < 2) | **TERPENUHI** | 28 dari 30 event tidak signifikan |

**Konsekuensi:** kedua kondisi terpenuhi. Menurut `BUKU_PUTIH.md` §1.3, yang direvisi adalah
**desain Jalur A** — bukan kriterianya. Penyelesaiannya di bagian 4.

### 1.3 Lingkup

**Dalam lingkup tahap ini:** satu instrumen (XAUUSDm), satu timeframe sinyal (M15 + filter H4),
satu posisi terbuka pada satu waktu, eksekusi otomatis penuh dengan SL di sisi server broker,
jurnal audit setiap keputusan termasuk FLAT.

**Direncanakan, belum dikerjakan — multi-instrumen.** XAUUSDm adalah instrumen *pertama*, bukan
satu-satunya. Ia dikerjakan sendirian lebih dulu karena satu instrumen sudah cukup untuk
membuktikan atau menggugurkan metodologi dua jalur, dan menambah instrumen sebelum itu terjawab
hanya melipatgandakan permukaan overfitting. Syarat perluasan sudah diketahui: `bot/config.py`
masih memakai `SYMBOL` sebagai konstanta tunggal sehingga menuntut refactor konfigurasi per simbol;
seluruh spesifikasi simbol wajib dikalibrasi ulang per instrumen (angka XAUUSDm tidak boleh
diwarisi); Jalur A perlu peta mata uang → instrumen, karena kalender USD tidak berarti sama untuk
setiap pasar; dan tiap instrumen memilih preset gaya trading sendiri (bagian 2.2).

**Di luar lingkup:** sentimen NLP dari headline (tidak ada arsip point-in-time, backtest-nya pasti
bocor); machine learning (baseline rule-based dibangun dulu sebagai pembanding jujur); scalping
sub-menit; manajemen dana pihak ketiga.

### 1.4 Kriteria sukses

Semua angka "terukur" di bawah adalah hasil **v0.10**, dihitung ulang setelah bug look-ahead bar
HTF diperbaiki. Angka lama (Sharpe 3,30 / p 0,0001) dicabut — bukan direvisi turun sedikit,
melainkan tidak valid; lihat `BUKU_PUTIH.md` catatan revisi v0.10.

| Dimensi | Ambang lulus | Terukur | Status |
|---|---|---|---|
| Signifikansi statistik | permutation p < 0,05 | 0,011 (uji OOS) — tapi 0,12 pada seluruh periode M15 | lulus tipis |
| Sharpe vs ambang keberuntungan | > E[max SR] dari jumlah trial | 2,11 (OOS); 0,62 seluruh periode | belum dihitung formal |
| Return / max drawdown | > beli-dan-tahan | 2,15 vs −0,2 (OOS); **1,11 vs 2,85** seluruh periode | **gagal** di seluruh periode |
| Sintesis > baseline teknikal | Sharpe dan maxDD, keduanya | +0,01 Sharpe, DD identik | **gagal** |
| Ketahanan lintas rezim | walk-forward ≥ 2 rezim | 1 rezim di M15; uji H4 pengganti **gagal** (rugi di semua tahun menyamping) | **gagal** |
| Stabilitas demo | 4–8 minggu tanpa crash | belum jalan | belum |

> **Catatan kejujuran angka.** Sampai v0.9 baris ini berbunyi "Sharpe 3,30 mencurigakan justru
> karena terlalu tinggi". Kecurigaan itu ternyata benar, dan sebabnya bukan overfitting parameter
> melainkan look-ahead: filter tren H4 membaca bar yang belum tutup. Yang tersisa setelah
> perbaikan — Sharpe 2,11 pada 0,62 tahun uji — masih di atas ambang kecurigaan PDF #1 (Sharpe > 2
> diperlakukan sebagai indikasi overfitting sampai terbukti sebaliknya), masih dari satu fase bull,
> dan sekarang ditemani bukti langsung bahwa logika intinya rugi di pasar menyamping (uji H4,
> bagian 4.6). Tidak satu pun dari itu adalah bukti edge.

---

## 2. Tech Stack

Dipilih seminimal mungkin. Tiap dependensi tambahan adalah permukaan kegagalan baru pada bot
yang harus hidup berminggu-minggu tanpa pengawasan.

| Lapisan | Komponen | Alasan |
|---|---|---|
| Eksekusi | MetaTrader 5 · `MetaTrader5` 5.0.6180 · MQL5 | Terminal desktop Windows sebagai gerbang broker. Paket Python bicara lewat **IPC**, bukan REST — terminal wajib hidup dan login. MQL5 khusus untuk ekspor kalender, karena API Python tidak mengeksposnya sama sekali. |
| Bahasa | Python 3.x · venv lokal · tanpa build step | Interpreter venv wajib — `MetaTrader5` hanya terpasang di sana. |
| Data | pandas ≥2.2 · numpy ≥1.26 | Bar OHLCV, CSV kalender, arsip COT. Indeks UTC di mana-mana. |
| Statistik | scipy ≥1.13 · statsmodels ≥0.14 | Event-study, t-stat. Monte Carlo & permutation test ditulis tangan di `backtest/monte_carlo.py` agar asumsinya bisa diaudit baris per baris. |
| Persistensi | SQLite (stdlib) · CSV di `data/` · `.env` via python-dotenv | Nol server, nol dependensi jaringan. Kredensial hanya di `.env` yang di-gitignore. |
| Uji | pytest ≥8.0 · 208 tes | Seluruh suite jalan tanpa terminal MT5. |
| Observasi | Flask ≥3.1 · `dashboard/status_app.py` port 5057 | Cek disk & koneksi langsung tiap request, bukan angka hardcode yang bisa basi. |
| **Belum dipilih** | VPS Windows · scheduler · notifikasi | Terminal MT5 butuh Windows. Diputuskan di Fase 6. |

### 2.1 Spesifikasi simbol terverifikasi

Diambil langsung dari `symbol_info()`, bukan asumsi. Broker lain wajib dikalibrasi ulang.

| Properti | Nilai | Implikasi |
|---|---|---|
| Simbol | `XAUUSDm` | akhiran "m", bukan `XAUUSD` |
| digits / point | 3 / 0,001 | tiga desimal |
| volume_min / step | 0,01 / 0,01 | menentukan modal minimum $10.000 |
| tick_value / tick_size | 0,1 / 0,001 | money_per_price_unit = 100 |
| trade_stops_level | 0 | tidak ada jarak SL/TP minimum |
| swap long / short | 0,0 / 0,0 | **BELUM DIVERIFIKASI** — swap-free atau artefak server trial |
| spread p95 | 0,26 | `execution.max_spread_points` dikalibrasi ke angka ini |
| margin_mode | HEDGING | posisi dilacak per ticket, bukan eksposur bersih |

> **Batas keras — modal minimum.** Dengan `volume_min = 0,01` dan ATR M15 emas $5–12, ekuitas
> $1.000 menghasilkan `raw_lot < 0,01` hampir sepanjang waktu → nol trade. Ini bukan bug:
> `risk.py` benar menolak order yang melanggar batas risiko. Konsekuensinya **$10.000 adalah
> modal minimum realistis**, dan seluruh skrip backtest memakai angka itu.

### 2.2 Preset bobot dua jalur menurut gaya trading

Mode decision di kedua dashboard menampilkan pembagian ini. Sumbernya `bot/config.py`
(`STYLE_PRESETS`) — dashboard membacanya, tidak menyalinnya, supaya angka di layar tidak pernah
bisa berbeda dari angka yang dipakai kode.

| Gaya | Timeframe | TA : Sentimen | Mode sintesis | θ | Kalibrasi |
|---|---|---|---|---|---|
| Scalping / Intraday | M1–M15 | 80 : 20 | `gate` | 0,50 | belum |
| **Day Trading / Swing pendek** | **M15–H4** | **70 : 30** | `weighted` | 0,30 | belum |
| Swing / Position | H4–D1 | 60 : 40 *(55–65 : 35–45)* | `weighted` | 0,20 | belum |

Baris tebal adalah gaya proyek saat ini. Porsi Jalur A naik seiring horizon karena makin panjang
horizon, makin besar bagian pergerakan harga yang berasal dari repricing makro dan bukan
mikrostruktur.

Preset membawa **mode**, bukan hanya bobot: pada horizon terpendek peran sentimen yang "hampir
hanya filter" adalah definisi mode `gate`, bukan `weighted` dengan `w_fund` kecil.

> **Belum terkalibrasi, dan itu punya konsekuensi di kode.** Angka-angka ini dari praktik trading,
> bukan dari walk-forward pada data proyek. Selama `calibrated = False`, memilih mode `weighted`
> memasukkan `decision.w_tech/w_fund` ke `CONFIG.unverified()` dan **live tetap terkunci**. Default
> proyek karena itu tetap mode `gate` — Jalur A hanya bisa membatalkan sinyal, tidak bisa membuka
> posisi — sampai Fase 4 memberi bukti. Rinciannya di `BUKU_PUTIH.md` §8.4.1.

---

## 3. Status Fase

Tujuh gerbang berurutan. Satu fase tidak boleh dilewati; gerbang yang gagal menghentikan
yang di bawahnya.

| Fase | Gerbang | Status | Bukti |
|---|---|---|---|
| **0** Setup | trade_mode terverifikasi objektif, spec simbol terbaca, spread terkalibrasi | lulus | akun 463922932 `trade_mode=0` DEMO; spread p95 0,26 dari 50.000 tick |
| **1** Data layer | bar M15 tervalidasi, tanpa gap tak terjelaskan | lulus | M15 50.000 bar; H4 16.147 bar; nol duplikat/null; 110 gap = 110 akhir pekan |
| **2** Jalur A | beberapa event \|t\| ≥ 2 | lulus tipis | 2/30: GDP q/q (β −0,0026, t −4,33), GDP Sales q/q (β −0,0010, t −3,31); COT t −0,10 → nonaktif |
| **3** Jalur B & sintesis | pytest hijau termasuk uji pemisahan jalur | lulus | 207/207; `test_separation.py` parsing AST |
| **4** Backtest jujur | biaya penuh, hasil reproducible, **tanpa look-ahead** | lulus (setelah perbaikan v0.10) | spread NYATA per-bar (median 0,160, maks 3,352); slippage 0,05; eksekusi di open bar berikutnya; bar HTF disaring menurut waktu TUTUP, dijaga `test_htf_bar_that_is_still_forming_is_never_visible` |
| **5** Validasi | sintesis > baseline pada Sharpe **dan** maxDD | **GAGAL** | `gate` 2,12 vs `veto_only` 2,11, DD identik → gagal; ketahanan lintas rezim juga gagal (uji H4, bagian 4.6) |
| **5R** Revisi Jalur A | perbaiki desain lalu uji ulang Fase 5 — kriteria tidak dilonggarkan | percobaan 1 **gugur** | Komponen C (DXY) diimplementasikan; koefisien t = −1,38, 0/25 sel diagnostik lolos → komponen menonaktifkan diri. Lihat bagian 4. |
| **6** Demo | 4–8 minggu tanpa crash; reconnect terbukti; tidak ada order ganda pasca-restart | belum | terblokir: balance $1.000 (butuh $10.000); `bot/live_runner.py` dan `bot/watchdog.py` sekarang ada — BELUM pernah kirim order sungguhan |
| **Live** | semua gerbang lulus; modal & lot minimum | belum | syarat kode: `CONFIG.unverified()` harus kosong |

### 3.1 Hasil backtest empat skenario (out-of-sample, Jan–Sep 2026, $10.000)

| Mode | Trade | Return | Sharpe | max DD | p-value |
|---|---|---|---|---|---|
| veto_only | 457 | +32,6% | 2,11 | 15,1% | 0,0110 |
| gate | 462 | +32,7% | 2,12 | 15,1% | 0,0119 |
| weighted | 274 | +31,0% | **2,50** | **7,9%** | 0,0045 |
| fundamental_only | 28 | −2,0% | −0,68 | 4,7% | 0,7501 |
| beli-dan-tahan | — | −5,1% | — | 29,2% | — |

Sumber: `reports/full_backtest_comparison.csv`. Ini angka **v0.10** — dihitung ulang setelah bug
look-ahead bar HTF diperbaiki. Tabel sebelumnya (veto_only Sharpe 3,30 / DD 6,4%) tidak valid.

Dua hal yang layak dibaca dari tabel ini. Pertama, kesimpulan tentang Jalur A **tidak berubah**:
`gate` masih praktis identik dengan `veto_only`. Kedua, urutan mode berubah — `weighted` sekarang
punya Sharpe tertinggi dengan drawdown separuh mode lain. Itu **bukan** alasan mengganti default:
bobotnya masih `calibrated=False`, sampelnya 0,62 tahun, dan memilih mode setelah melihat tabel
out-of-sample adalah overfitting dengan langkah tambahan. Dicatat sebagai hipotesis untuk
walk-forward Fase 4, bukan sebagai temuan.

Pada SELURUH periode M15 tanpa split (`scripts/real_backtest.py`, 2,11 tahun) angkanya jauh lebih
suram dan itu yang paling jujur dipakai sebagai patokan: +32,0%, Sharpe 0,62, max DD 28,9%,
p = 0,1214 (**tidak signifikan**), sementara beli-dan-tahan +83,0% dengan DD 29,2%.

---

## 4. Keputusan Fase 5 — memperkuat Jalur A

### 4.1 Diagnosis: kenapa `gate` ≈ `veto_only`

Selisihnya bukan kebetulan statistik — ia konsekuensi mekanis desain saat ini:

1. Hanya **2 event aktif** lolos ambang \|t\| ≥ 2, keduanya varian GDP yang rilis triwulanan.
2. `half_life_hours = 48` membuat bias meluruh habis dalam hitungan hari.
3. Di antara rilis GDP — **hampir sepanjang waktu** — tidak ada driver aktif, sehingga
   `availability = 0` dan `confidence = 0`.
4. Confidence di bawah `min_fund_confidence = 0,25` membuat `effective_bias = 0`, dan `gate`
   berperilaku persis seperti `veto_only`.

**Inti masalahnya:** yang gagal bukan gagasan menggabungkan fundamental — yang gagal adalah
**Jalur A tidak punya sinyal kontinu**. Ia hanya bisa berbicara beberapa hari dalam setahun.

### 4.2 Fork dan putusannya

| Opsi | Konsekuensi | Putusan |
|---|---|---|
| Turunkan Jalur A jadi news blackout saja | Produk jadi bot teknikal murni. Bertentangan dengan syarat produk bahwa fundamental ikut menentukan arah. | **ditolak** |
| Longgarkan ambang \|t\| ≥ 2 | Menaikkan jumlah driver dengan cara paling rentan overfitting. Ambang itu justru pelindung utama terhadap β palsu. | **ditolak** |
| Beri Jalur A sinyal **kontinu** lewat Komponen C (DXY) | DXY punya bar setiap M15 → bias fundamental hidup sepanjang waktu, bukan tiga hari per kuartal. Dasarnya ekonomis: emas berkorelasi negatif kuat dengan kekuatan dolar. | **diambil** |

**Batasan yang tetap diakui:** proksi real yield lewat US10Y **tidak mungkin** di broker ini —
nol dari 356 simbol cocok dengan pola bond/yield/treasury. DXY adalah proksi terbaik yang
tersedia, dan itu kompromi yang dicatat, bukan desain ideal yang disamarkan.

### 4.3 Dua hambatan yang ditemukan — dan bagaimana diselesaikan

**(a) `intermarket_bias` adalah skalar, bukan deret waktu.** Di `backtest/runner.py` ia dipasang
sekali untuk seluruh backtest. **Selesai:** `make_decision_fn` kini menerima `float | Series | None`;
bila Series, tiap bar melakukan lookup lewat `bias_at()` yang selalu mengambil bar tertutup terakhir
`<= as_of` — tidak ada nilai masa depan yang bocor.

**(b) Menyambungkan DXY apa adanya tidak cukup.** Aritmetika `_confidence()` lama, saat tidak ada
rilis makro aktif dan COT nonaktif:

```
availability = 0.2   (bobot intermarket, dihardcode)
freshness    = 0.6   (penalti n_macro_drivers == 0)
confidence   = 0.12  →  di bawah min_fund_confidence 0,25
```

Artinya komponen kontinu satu-satunya di Jalur A **secara matematis tidak pernah bisa berdiri
sendiri**. Itu cacat desain, bukan temuan pasar.

**Selesai, dan bukan dengan menurunkan `min_fund_confidence`.** Dua perbaikan yang keduanya bisa
dibenarkan tanpa melihat hasil backtest sama sekali — itu ujinya:

1. Bobot ketersediaan dipindahkan ke `FundamentalConfig` dan **dibagi rata (⅓)**, konsisten dengan
   prinsip yang sudah dipakai untuk bobot penggabungan bias: tanpa kalibrasi, membagi tak rata
   berarti menebak.
2. Penalti `freshness × 0,6` kini bersyarat `not has_intermarket`. Sebelumnya absennya makro dihukum
   **dua kali** — sekali di `availability` yang memang sudah tidak menghitung bobot makro, sekali
   lagi di `freshness`.

Menurunkan `min_fund_confidence` ditolak karena hanya bisa dibenarkan dengan menunjuk hasil.
Keduanya tetap **mengubah uji hipotesis**, jadi tercatat di `BUKU_PUTIH.md` v0.7 dan masuk hitungan
trial.

### 4.4 Hasil: Komponen C gugur di ambang buktinya sendiri

| Ukuran | Hasil |
|---|---|
| Konfigurasi yang ditetapkan di muka (window 96, horizon 16) | β = −0,000298 · **t = −1,38** · n = 2.031 · R² = 0,0009 |
| Sel diagnostik lolos \|t\| ≥ 2 (ambang naif) | **0 dari 25** |
| Sel lolos \|t\| ≥ 3,09 (Bonferroni, α 0,05 / 25) | **0 dari 25** |
| \|t\| terbesar yang ditemukan | 1,90 |
| Konsistensi tanda β antar sel | **36% negatif / 64% positif** |

Baris terakhir yang paling menentukan. Hubungan yang nyata tidak berganti tanda saat horizonnya
digeser — β negatif pada horizon pendek lalu positif pada horizon panjang adalah derau, bukan
struktur ekonomi. Sel dengan \|t\| terbesar **tidak diadopsi**; ke-25 sel tercatat sebagai trial di
`reports/trial_log.csv`.

**Gerbangnya bekerja tanpa intervensi:** koefisien tidak signifikan → `bias_C` = NaN → komponen
dianggap tidak tersedia. Tabel empat skenario karenanya identik dengan v0.6.

### 4.5 Posisi hipotesis sekarang

Tiga komponen Jalur A sudah diuji pada data yang ada, dan **ketiganya gagal secara independen**:

| Komponen | Sumber | Hasil |
|---|---|---|
| A — kejutan makro | kalender MT5, 30 event USD high-impact | 2 dari 30 signifikan, keduanya varian GDP triwulanan |
| B — sentimen posisi | COT CFTC mingguan | t = −0,10, tidak signifikan |
| C — rezim intermarket | DXY M15 | 0 dari 25 sel signifikan, tanda tidak konsisten |

Tiga kegagalan pada tiga sumber data berbeda mempersempit penjelasannya ke dua kemungkinan:

- **(a)** periode data terlalu pendek dan hanya satu rezim — batasan broker yang **tidak bisa
  diperbaiki dengan kode**; atau
- **(b)** hubungan fundamental→emas pada horizon menit-jam memang terlalu lemah dibanding biaya
  transaksi.

Membedakan keduanya butuh data lintas rezim yang broker ini tidak punya. Sampai itu ada, kondisi
falsifikasi §1.3 tetap **terpenuhi** dan dicatat apa adanya. Jalur B berjalan sendiri untuk
sementara — bukan karena desain dua jalur dibatalkan, melainkan karena bukti untuk jalur satunya
belum ada.

### 4.6 Uji ketahanan lintas rezim versi H4 — dan temuan yang lebih penting tentang Jalur B

`scripts/h4_regime_test.py` menjalankan logika inti yang sama (ikuti tren kerangka sinyal selama
kerangka atasnya searah dan ADX cukup) pada sinyal H4 + filter D1, `veto_only`, parameter default
tanpa optimasi. Periode 2018–2026: 8,67 tahun, 13.859 bar, 600 trade. Ini **strategi berbeda**
dari desain M15 — angkanya tidak boleh diklaim untuk M15; yang berarti hanya perbandingan
antar-rezim di dalam tabelnya sendiri.

| Rezim (label dari return beli-tahan tahun itu) | Tahun | Return strategi | Max DD terburuk | Sharpe rata-rata |
|---|---|---|---|---|
| naik (2019, 2020, 2023, 2024, 2025) | 5 | **+5,65%/th** | 7,05% | +0,83 |
| menyamping (2018, 2021, 2022, 2026) | 4 | **−3,77%/th** | 10,76% | −0,90 |
| turun | 0 | — | — | — |

Seluruh periode: Sharpe 0,25, permutation p = 0,1976 (tidak signifikan).

**Hasilnya tidak ambigu.** Setiap tahun naik untung, setiap tahun menyamping rugi, tanpa satu pun
pengecualian dalam 9 tahun — dan drawdown justru lebih dalam di tahun-tahun yang rugi. Label
rezim tidak pernah masuk ke `decision_fn`; ia hanya membagi laporan setelah tahunnya lewat.

**Konsekuensinya bukan tentang Jalur A, melainkan tentang Jalur B.** Uji ini dijadwalkan untuk
membedakan (a) dari (b) di bagian 4.5 dan tidak menyelesaikannya — 2018–2019 di luar jangkauan
kalender, jadi Jalur A tidak bisa diaktifkan di sana. Yang ia tetapkan justru lebih mendesak:
sifat regime-dependent Jalur B nyata, besar, dan konsisten. Seluruh hasil M15 yang tersisa
(+32,6% OOS, p = 0,011) diperoleh di dalam satu fase bull. Pembacaan paling jujur atas kedua
hasil bersama-sama: yang terukur bukan "edge", melainkan **beta terhadap tren emas** yang dibayar
mahal begitu trennya hilang. Ini menaikkan bobot butir backlog Alpha Vantage (§5.1 #2): data
intraday lintas rezim bukan lagi sekadar "kalau ada", melainkan syarat untuk menilai Fase 5 sama
sekali. Tidak ada parameter yang disetel ulang sebagai respons — lihat catatan v0.10 buku putih.

Batasan uji ini sendiri: satu jalan tanpa walk-forward, Jalur A nonaktif, dan tidak ada satu pun
tahun berlabel "turun" (emas tidak pernah turun >5% dalam satu tahun kalender 2018–2026), sehingga
perilaku di pasar turun tetap belum teramati.

**Hasil `ext_regime_test.py` — desain M15 identik dengan live, data XAUUSD 2009–2026 (v0.12):**

`scripts/ext_regime_test.py` (`veto_only`, tanpa optimasi, 368.414 bar M15, spread 260 poin):

| Rezim | Tahun | Return rata-rata | Tahun positif | Sharpe | Max DD terburuk |
|---|---|---|---|---|---|
| Naik | 11 tahun | **−4,10%/th** | 3/11 | −0,29 | 24,93% |
| Menyamping | 5 tahun | **−8,37%/th** | 1/5 | −1,84 | 37,22% |
| Turun | 2 tahun | +9,54%/th | 1/2 | +0,49 | 23,99% |
| **Keseluruhan** | **17 tahun (2009–2025)** | **−3,98%/th** | **5/17** | **−0,35** | 37,22% |

Profit factor rata-rata: **0,961**. Return kumulatif 2009–2025: **−55%**.

Ini jauh lebih buruk dari uji H4 (Sharpe 0,248 meskipun tidak signifikan). Perbedaannya masuk
akal: H4 menangkap tren multi-hari lebih bersih; M15 terlalu sensitif terhadap noise intraday.
Desain M15 saat ini **tidak memiliki edge yang tergeneralisasi** — hasil +32,6% OOS broker
adalah produk satu window bull 2024–2026, bukan bukti edge. Analisis lengkap: BUKU_PUTIH.md v0.12.

---

## 5. Backlog Berurutan

Diurutkan berdasarkan apa yang membuka gerbang berikutnya, bukan kemudahan.

### 5.1 Bisa dikerjakan sekarang — tanpa menunggu siapa pun

| # | Pekerjaan | Membuka |
|---|---|---|
| 1 | **Data lintas rezim dari sumber non-broker** ✓ selesai — lihat §5.1.1. **Alpha Vantage terverifikasi** (`scripts/verify_alphavantage.py`): `FX_INTRADAY` XAU/USD & XAG/USD → premium only; **`TREASURY_YIELD` 10-year harian → gratis, 16.154 observasi sejak 1962** — diunduh ke `data/us10y_daily.csv` dan didiagnosis (`scripts/diagnose_us10y.py`): 1/12 sel signifikan (|t|≥2), 0/12 lolos Bonferroni (2,807). Arah koefisien BENAR (yield naik → emas turun, t=−2,108 untuk change1d × 1d), tapi tidak cukup kuat. US10Y tidak diadopsi (trial 42–53, 12 sel); `NEWS_SENTIMENT` dengan `topics=` bekerja tapi `time_published` adalah waktu artikel terbit, bukan timestamp rilis ekonomi presisi. Temuan kunci: batasan rezim sudah ditutup oleh dataset HuggingFace, US10Y dari Alpha Vantage adalah jalur Komponen C yang paling layak. | Fase 5 · multi-instrumen |
| 2 | **Evaluasi Nasdaq Data Link** ✓ selesai (`scripts/verify_nasdaq.py`): **semua 5 dataset yang relevan → 403 FORBIDDEN (premium)** — CFTC COT gold (066651 & GC_FO_ALL), FRED DGS10, DFII10, DTWEXBGS. Tier gratis Nasdaq tidak memberikan akses apa pun ke dataset yang diinginkan. Konsekuensi: (a) perkiraan `released_at` COT +3 hari tetap berlaku — tidak ada sumber gratis yang menggantinya; (b) US10Y tersedia **dari Alpha Vantage** (gratis), bukan dari Nasdaq. Hasil disimpan di `reports/nasdaq_verification.json`. | Jalur A · Fase 5 |
| 3 | **`bot/live_runner.py`** ✓ selesai — loop utama sudah ditulis: tunggu bar M15 tertutup, fetch lookback bars, panggil `decision_fn` (identik dengan backtest), `plan_order`, `send_market_order`, catat ke journal. Rekonsiliasi posisi saat startup; berhenti bersih bila koneksi putus. Gerbang wajib: `CONFIG.unverified()` kosong dan akun terverifikasi DEMO. | Fase 6 |
| 4 | **`bot/watchdog.py`** ✓ selesai — restart otomatis dengan exponential backoff (30 s–10 mnt); heartbeat timeout 5 mnt; `write_heartbeat()` dipanggil tiap bar di live_runner. | Fase 6 |
| 5 | **Walk-forward resmi + deflated Sharpe** ✓ selesai — **KEDUANYA GAGAL (v0.15)**. `scripts/walkforward.py` (3 jendela expanding, veto_only): 1/3 jendela signifikan (W3 2026-04→2026-09: p=0,0098; W1 2025-08→2025-12: p=0,654; W2 2025-12→2026-04: p=0,216). Gabungan Sharpe 1,03, p=0,0447. `scripts/deflated_sharpe.py`: E[maxSR](56 trial)=2,3194 > ŜR=2,1076 → PSR=0,00% → **GAGAL**. Trial kumulatif bertambah 3 (jendela walk-forward) → total **56**. `validation.walkforward_passed` dan `validation.deflated_sharpe_passed` tetap False. Detail: `reports/walkforward_results.csv`, `reports/deflated_sharpe.csv`, BUKU_PUTIH.md v0.15. | — |

### 5.1.1 Sudah selesai di revisi ini

| Pekerjaan | Hasil |
|---|---|
| Plumbing `intermarket_bias` jadi deret waktu | selesai (`backtest/runner.py`, `bot/news/intermarket.py`) |
| Bias intermarket DXY | selesai & teruji; **gugur** di ambang bukti (bagian 4.4) |
| Uji ulang empat skenario dengan Jalur A kontinu | dijalankan; Komponen C nonaktif sehingga tidak mengubah apa pun. (Tabel hasilnya sendiri kemudian dicabut oleh perbaikan look-ahead — lihat baris di bawah.) |
| Aktifkan AutoTrading di terminal | selesai & terverifikasi IPC (`scripts/setup_terminal.py`, `trade_allowed = True`) |
| Kalibrasi limit risiko dari Monte Carlo (v0.10) | selesai (`scripts/calibrate_risk_limits.py`): daily 2% → **2,5%**, kill switch 10% → **14,5%**. Dihitung ULANG setelah perbaikan look-ahead — kalibrasi pertama menghasilkan 12,5% dari kurva yang tercemar |
| **Perbaikan bug look-ahead bar HTF (v0.10)** | `backtest/engine.py` memilih bar H4 dengan `label <= as_of`, padahal label MT5 adalah waktu BUKA — filter tren membaca bar yang belum tutup, sampai 4 jam ke depan, pada 15 dari 16 bar sinyal. Diperbaiki menjadi penyaringan menurut waktu TUTUP; +2 tes regresi (205 → 207). SELURUH hasil backtest dihitung ulang. Rinciannya di BUKU_PUTIH catatan revisi v0.10 |
| Uji ketahanan lintas rezim versi H4 | selesai (`scripts/h4_regime_test.py`, backlog lama #1): untung di **semua** tahun naik, rugi di **semua** tahun menyamping, p seluruh periode 0,1976. Bagian 4.6 |
| Pisahkan gerbang fase dari kalibrasi parameter | `ValidationConfig` baru di `bot/config.py` — tanpa ini, menyetel `limits_calibrated = True` akan mengosongkan `CONFIG.unverified()` dan membuka live padahal Fase 4–6 belum jalan. Dijaga `tests/test_config_gates.py` |
| Ekstraksi penyiapan data OOS | `backtest/oos_data.py` — satu definisi split 70/30 & estimasi beta, dipakai bersama `full_backtest.py` dan `calibrate_risk_limits.py` supaya limit tidak dikalibrasi terhadap backtest yang berbeda dari yang dilaporkan |
| **Perbaikan `RiskState` dead code (v0.11)** | `backtest/engine.py` membuang salinan rolled `RiskState`; `peak_equity` stagnan di ekuitas awal, sehingga kill switch dan daily limit adalah dead code di setiap backtest. Diperbaiki dengan `state = state.rolled_to(...).with_equity(equity)` tiap bar. +1 tes (207 → 208) |
| **Rekalibrasi kill switch (v0.11)** | Basis berubah dari `p99_MC` menjadi `max(max-DD_nyata, p99_MC)`: resampling MC mengacak urutan trade dan menghancurkan losing streak yang *membentuk* drawdown, sehingga p99 MC (13,73%) bisa di bawah DD nyata run (15,15%). Kill switch 14,5% → **16,0%**; daily limit tetap 2,5% |
| **Ukur sinyal, laporkan overlay terpisah (v0.11)** | Semua skrip evaluasi (`real_backtest.py`, `full_backtest.py`, `h4_regime_test.py`) kini mematikan limit saat mengukur (`daily_loss_limit=100%`, `max_dd_killswitch=100%`) dan melaporkan kapan operator live akan berhenti lewat `lapor_killswitch()`. Keduanya didokumentasikan di BUKU_PUTIH §7.2.2 |
| **Dataset XAUUSD eksternal 2009–2026** | `scripts/fetch_xauusd_external.py` mengunduh 5.889.220 bar M1 dari HuggingFace (`fokan/xauusd-2009-2026`), meresample ke M15 (368.414 bar, 24,4 MB) dan H4 (24.235 bar). Spread tetap 260 points, timezone dikoreksi UTC+2→UTC. Menutup batasan "M15 hanya satu rezim" yang sebelumnya tidak bisa diperbaiki |
| **Dataset BTC/USDT eksternal 2017–2025** | `scripts/fetch_btcusdt_external.py` mengunduh 2.263.000 bar M1 dari HuggingFace (`WinkingFace/CryptoLM-Bitcoin-BTC-USDT`), meresample ke M15 (152.442 bar, 11,3 MB) dan H4 (11.242 bar). Spread 0 (tidak tersedia di sumber). R&D multi-instrumen, bukan validasi strategi |
| **Verifikasi Alpha Vantage** | `scripts/verify_alphavantage.py`: `FX_INTRADAY` premium; `TREASURY_YIELD` 10Y gratis (16.873 obs, sejak 1962); `NEWS_SENTIMENT` bekerja via `topics=` tapi timestamp adalah waktu artikel, bukan rilis ekonomi. Detail: `reports/alphavantage_verification.json` |
| **Verifikasi Nasdaq Data Link** | `scripts/verify_nasdaq.py`: semua dataset relevan (CFTC COT, FRED DGS10/DFII10/DTWEXBGS) → 403 FORBIDDEN. Tier gratis tidak punya akses. Perkiraan released_at COT +3 hari tetap berlaku. Detail: `reports/nasdaq_verification.json` |
| **Uji lintas rezim desain M15 eksternal** | `scripts/ext_regime_test.py` **selesai (v0.12)**. Desain M15 identik dengan live (`veto_only`, tanpa optimasi), data XAUUSD 2009–2026 (368.414 bar). Hasil: profit factor rata-rata **0,961**, return kumulatif 2009–2025 **−55%**, tahun positif **5/17**. Per rezim: naik −4,10%/th (3/11), menyamping −8,37%/th (1/5), turun +9,54%/th (1/2). **Desain M15 tidak memiliki edge yang tergeneralisasi.** Detail per tahun: `reports/ext_regime_test.csv`. Analisis lengkap: BUKU_PUTIH.md v0.12 |
| **`bot/live_runner.py`** | Loop live yang identik kodenya dengan backtest. Verifikasi akun DEMO objektif, gerbang `CONFIG.unverified()`, rekonsiliasi posisi saat startup, heartbeat untuk watchdog |
| **`bot/watchdog.py`** | Restart otomatis dengan exponential backoff, heartbeat timeout, propagasi `--allow-real` ke live_runner |

### 5.3 Web Interface — Stack & Roadmap

Pada tahap ini dashboard Flask (`dashboard/status_app.py`) hanya monitoring pasif.
Untuk deployment demo dan live, diperlukan web interface penuh yang bisa diakses
dari mana saja. Stack yang dipilih:

| Lapisan | Teknologi | Alasan |
|---|---|---|
| Backend API | **FastAPI** + Uvicorn | async native, WebSocket built-in, validasi Pydantic konsisten dengan bot/ |
| Frontend | **Next.js** + TailwindCSS + shadcn/ui | SSR + live update; TradingView Lightweight Charts untuk OHLCV |
| Database | **PostgreSQL + TimescaleDB** | hypertable untuk 368K+ bar OHLCV; relasional untuk trade journal & equity curve |
| Real-time bridge | **Redis** pub/sub | bot publish sinyal/posisi → FastAPI subscribe → push WebSocket ke browser; memisahkan bot dari web server |
| ORM + migration | SQLAlchemy + Alembic | satu ORM untuk SQLite (dev) dan Postgres (prod) |

**Arsitektur data-flow:**

```
bot/live_runner.py
      │ publish signal/position JSON
      ▼
  Redis pub/sub
      │ subscribe
      ▼
FastAPI + Uvicorn
      │ WebSocket push
      ▼
Next.js browser (chart, equity curve, open positions, decision log)
      │
      └─ read-only query → PostgreSQL/TimescaleDB
              ▲
              │ write: bot menyimpan setiap bar + keputusan + trade
      bot/journal.py (SQLite lokal) ← saat dev / demo awal
```

**Prioritas pengerjaan:** web interface dikerjakan SETELAH Fase 6 (demo live berjalan
stabil). Dashboard Flask yang ada cukup untuk monitoring Fase 3–5. Stack di atas
dipilih sekarang supaya arsitektur bot tidak perlu diubah nanti: `bot/live_runner.py`
hanya perlu menambah satu publish ke Redis di akhir setiap loop — kode keputusannya
tidak berubah sama sekali.

**Syarat sebelum mulai:** Redis dan PostgreSQL belum terinstal. Keduanya bisa dipakai
lokal (dev) dan di VPS yang sama dengan terminal MT5 (prod).

---

### 5.2 Terblokir — menunggu tindakan manual

| Pekerjaan | Detail |
|---|---|
| **Top up dana virtual akun demo** | Balance akun 463922932 sudah terisi `1.000,00 USD` — masih di bawah ambang. `scripts/check_autotrading.py` menghitung ambangnya dari parameter risiko: 0,5% risiko + SL 2×ATR menuntut **$2.000–4.800** hanya agar lot ≥ `volume_min`; targetkan **$10.000** supaya sizing tidak selalu mentok di lot terkecil. **Min deposit broker $100 TIDAK mengubah aritmetika ini** — batas broker dan batas sizing adalah dua hal berbeda; $100 tetap menghasilkan 0 trade. Harus lewat Personal Area broker (login akun), bukan dari dalam terminal. |
| ~~**Konfirmasi komisi**~~ ✓ **SELESAI (2026-09-07)** | Broker mengonfirmasi akun **Exness Standard: tanpa komisi**. Backtest sudah memakai `commission_per_lot=0.0`, jadi **tidak ada satu angka pun yang berubah** — risiko "komisi membatalkan semuanya" terhapus, tetapi hasilnya tidak membaik. PF lintas rezim tetap 0,961 (di bawah 1). Spec lain: min deposit $100, leverage sampai unlimited, spread "dari 0,2". Catatan spread: **pengukuran mengalahkan iklan** — 50.000 bar dari akun ini sendiri memberi median **0,160** USD/oz, p95 0,280, maks 3,352. Angka terukur itu yang dipakai proyek. |
| **Konfirmasi SWAP ke broker** — sekarang lebih mendesak dari sebelumnya | Komisi sudah terjawab; swap belum. Taruhannya bergeser: desain M15 hampir tidak terpapar swap (posisi ditutup dalam jam, `flat_before_weekend=True`), tetapi **desain yang akhirnya lulus ambang (V3, BUKU_PUTIH.md v0.17) menahan eksposur 0,73 bertahun-tahun** — ia justru yang paling terpapar. `scripts/swap_sensitivity.py`: **V3 berhenti mengungguli beli-dan-tahan pada swap −0,0125%/hari (≈ −2,30%/tahun)**, dan itu **DI DALAM** rentang tarif ritel lazim (0 s.d. −0,02%/hari). Jadi swap sendirian bisa membatalkan satu-satunya hasil positif proyek ini. `symbol_info()` melaporkan `swap_long = swap_short = 0,0` — mendukung swap-free, tapi bisa spesifik server trial. Pertanyaan persisnya ada di keluaran skrip itu. |
| **Pilih VPS Windows** | Terminal MT5 butuh Windows. Diputuskan sebelum Fase 6, karena demo 4–8 minggu tidak boleh bergantung pada PC yang bisa dimatikan. |

---

## 6. Risiko & Batasan yang Diakui

| Risiko | Dampak | Mitigasi — atau pengakuan bahwa tidak ada |
|---|---|---|
| Desain M15 tanpa edge lintas rezim **(v0.12)** | **KRITIS** | `scripts/ext_regime_test.py` pada data XAUUSD 2009–2026 (368.414 bar): profit factor rata-rata **0,961**, return kumulatif **−55%**, tahun positif **5/17**. Per rezim: naik −4,10%/th (3/11), menyamping −8,37%/th (1/5). **Desain M15 saat ini merugi secara struktural di sebagian besar kondisi pasar.** Hasil +32,6% OOS broker adalah produk satu fase bull ekstrem 2024–2026. Ini bukan masalah parameter — perlu redesain fundamental sebelum live. Lihat BUKU_PUTIH.md v0.12. |
| Sharpe 2,11 pada 0,62 tahun | tinggi | **DIKONFIRMASI tidak cukup (v0.15)**. Jumlah trial: **56** (`reports/trial_log.csv`; 3 jendela walk-forward ditambahkan). Deflated Sharpe (Bailey & López de Prado 2014): E[maxSR](56 trial) = 2,32 > Sharpe diamati 2,11 → PSR = 0,00% → bukan bukti edge setelah koreksi multiple-testing. Walk-forward: 1/3 jendela signifikan. Angka pembanding lintas rezim: H4 Sharpe 0,248 (p = 0,197); M15 eksternal Sharpe rata-rata −0,35 selama 17 tahun. |
| Grid Hedge tidak menciptakan edge **(v0.13, trial 41)** | tinggi | `scripts/hedge_sim.py` pada data yang sama (2009–2026): return rata-rata **−2,66%/th** (vs baseline −3,98%), tahun positif **3/17** (baseline 5/17), PF rata-rata **0,943** (baseline 0,961), kumulatif **−37,6%** (baseline −55%). Win rate 75–85% tapi PF < 1,0 = rata-rata loss > rata-rata win. DD jauh lebih kecil (max 10,61% vs 37,22%) tapi edge tetap nol. **⚠️ Angka ini TERCEMAR look-ahead** — lihat baris berikutnya. |
| Bias arah tren pada grid ditutup sebagai kelas desain **(v0.16, trial 57–59)** | **KRITIS** | `scripts/biased_grid_sim.py` menguji liniarisasi bias arah di **tiga kekuatan** pada data yang sama: A jangkar EMA **−4,13%/th** PF 0,802; B pusat grid bergeser **−4,20%/th** PF 0,803; C bias disaturasi penuh **−5,43%/th** PF 0,823, kumulatif −65,4%, DD 50,64%. **Menaikkan kekuatan bias membuat hasilnya makin buruk, monoton** — 2025 (tren terkuat) memberi −27,25% → −28,67% → −40,90%. Sebabnya geometris: grid mean-reversion berjangkar di rata-rata bergerak, sehingga dalam tren hanya zona LAWAN-tren yang dilewati harga; bias alokasi bisa mengecilkan partisipasi sisi rugi menuju nol tapi tidak bisa menciptakan isian di sisi untung. **Tidak perlu dicoba lagi:** kekuatan bias, span tanh/ambang ADX, pergeseran pusat grid. Juga menemukan `hedge_sim.py` memakai `h4.index <= ts` (label lawan label) → trial 41 tercemar look-ahead sampai 4 jam. Detail: BUKU_PUTIH.md v0.16, `reports/biased_grid_results.csv`. |
| **Leverage unlimited melumpuhkan satu lapis pengaman** *(2026-09-07)* | **tinggi** | Akun Exness Standard menyediakan leverage sampai **unlimited**. Ini bukan keuntungan melainkan hilangnya rem: `risk.min_margin_level_pct = 300` dirancang menangkap bug sizing lewat margin call, dan pada leverage tak terbatas margin **tidak pernah** menjadi kendala — lot yang salah besar tetap diterima server. Konsekuensinya `risk.hard_lot_cap = 0,10` berubah dari cadangan menjadi **satu-satunya** pelindung nyata terhadap bug sizing. Sebelum live: kunci leverage akun ke angka wajar (mis. 1:100) dari Personal Area, dan perlakukan `hard_lot_cap` sebagai invarian yang wajib diuji, bukan sekadar konstanta. |
| **Swap bisa membatalkan satu-satunya hasil positif** *(2026-09-07)* | **tinggi** | Komisi sudah dikonfirmasi 0, swap belum. `scripts/swap_sensitivity.py`: V3 (overlay v0.17) berhenti mengungguli beli-dan-tahan pada swap **−0,0125%/hari ≈ −2,30%/tahun**, dan itu berada **di dalam** rentang tarif ritel lazim (0 s.d. −0,02%/hari). Ironinya struktural: desain M15 yang gagal hampir kebal swap (posisi ditutup dalam jam), sedangkan desain yang lulus menahan eksposur 0,73 bertahun-tahun. `symbol_info()` melaporkan swap 0,0 — mendukung swap-free, belum dikonfirmasi manusia. |
| Profit factor 1,06 tipis (data broker) | **tinggi** | Setelah perbaikan look-ahead, margin di atas 1,0 tinggal 6%. Profit factor rata-rata data eksternal 0,961 (di bawah 1,0). Komisi per lot yang belum dikonfirmasi (bagian 5.2) sendirian bisa mendorongnya ke bawah 1. |
| Instrumen tunggal *(batasan tahap, bukan permanen)* | sedang | Nol diversifikasi selama tahap ini. Dibatasi kill switch DD 16,0% dan limit harian 2,5% (keduanya dikalibrasi Monte Carlo, BUKU_PUTIH §7.2.1 & §7.2.2). Perluasan ke instrumen lain sudah direncanakan — syaratnya di bagian 1.3. |
| Look-ahead halus lolos dari tes | tinggi | Bug bar HTF (v0.10) lolos berbulan-bulan karena tes regresinya menyalin asumsi kode yang dijaganya (membandingkan label dengan label). Mitigasi: setiap tes anti-look-ahead baru wajib dinyatakan dalam **waktu tutup bar**, bukan label, dan wajib gagal lebih dulu pada kode yang salah sebelum dianggap menjaga apa pun. |
| Sumber data hanya broker | sedang | Broker tidak punya M15 sebelum ~2024 dan tidak punya simbol obligasi sama sekali. **Alpha Vantage terverifikasi** (`scripts/verify_alphavantage.py`): intraday XAU premium, tapi `TREASURY_YIELD` 10Y **gratis** (1962–sekarang) → calon Komponen C. **Nasdaq Data Link terverifikasi** (`scripts/verify_nasdaq.py`): seluruh tier gratis 403 FORBIDDEN — bukan sumber pengganti. Batasan M15 broker ditutup oleh dataset HuggingFace eksternal (368K bar, 2009–2026). Perkiraan `released_at` COT +3 hari tetap berlaku. |
| Ketergantungan terminal desktop | sedang | IPC, bukan REST — terminal harus hidup dan login. Watchdog + VPS mengurangi, tidak menghilangkan. |
| Backtest memakai model spread | sedang | Dikurangi dengan memakai kolom spread NYATA per bar, bukan konstanta — konstanta menyembunyikan biaya ekor. |
| Gap akhir pekan melompati SL | sedang | `flat_before_weekend = True`. |
| Strategi mengalami decay | permanen | Tidak ada mitigasi, hanya pemantauan. Peninjauan ulang dipicu bila kerugian melewati cutoff atau metrik jatuh di bawah ambang. |
