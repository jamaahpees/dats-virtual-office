# TEMUAN.md — Apa yang Sudah Mapan, dan Apa yang Belum

**Per 2026-09-07 · 68 trial · 299 tes lolos · live DILARANG**

> ## ⚠️ SELURUH DOKUMEN INI SEDANG DIREVISI — AUDIT 2026-09-07
>
> Dua agen audit independen menemukan **2 bug kode, 2 berkas data cacat, dan
> beberapa klaim yang overstated**. Tidak ada verdict yang berubah (semuanya tetap
> GAGAL), tetapi beberapa angka headline salah — dan **seluruh koreksinya bergerak
> melawan klaim sebelumnya**. Rincian lengkap: `BUKU_PUTIH.md` bagian "KOREKSI AUDIT".
>
> **Angka yang sudah dikoreksi:**
>
> | Besaran | Lama | Benar |
> |---|---|---|
> | Carry H-2 Sharpe | 0,266 | **0,135** |
> | Carry H-3 Sharpe | 0,299 | **0,149** |
> | PSR tanpa filter | 0,00% | **41,91%** |
> | PSR terfilter | 14,89% | **44,82%** |
> | Walk-forward baseline Sharpe | 1,026 | **1,210** |
> | Trial (preseden proyek) | 68 | **74** |
>
> **Klaim yang DICABUT:**
> - "Data uji H-6 tidak pernah menyentuh ambang" → **67,9% tumpang tindih**
> - "Max DD turun monoton" → tidak monoton; 0,713 justru lebih tinggi dari tiga
>   ambang di bawahnya
> - "Filter membuang trade lemah" → filter **membuang sekaligus menciptakan** trade
>   (680 dari 1.498 baseline lolos ambang, tetapi hasilnya 887 trade)
> - "H-3 meleset 0,001 dari ambang" → meleset **0,151**
>
> **Data emas eksternal sudah diunduh ulang** dengan zona waktu terkoreksi
> (US/Eastern → UTC dengan DST, bukan offset tetap UTC+2 yang salah arah).
> Korelasi terhadap data broker naik dari **+0,029 ke +0,942**.
>
> **Konsekuensinya belum selesai:** ambang 0,713 diturunkan dari data yang cacat,
> sehingga H-5 sedang dijalankan ulang. Angka di bagian 1 dan 1b di bawah berasal
> dari data lama dan **belum diperbarui**.

Dokumen ini adalah ringkasan cepat. Ia **tunduk pada `BUKU_PUTIH.md`** bila bertentangan,
dan tidak menggantikan catatan revisi di sana. Gunanya: sesi berikutnya bisa tahu posisi
proyek tanpa membaca 1.500 baris.

---

## 1. Satu-satunya komponen dengan bukti positif

**Filter kekuatan sinyal** — buang trade saat `TechnicalView.strength < 0,713`.

| Pengukuran | Tanpa filter | Terfilter |
|---|---|---|
| Profit factor (data broker penuh) | 1,057 | **1,238** |
| Total P&L | +$2.435 | **+$7.592** |
| Max drawdown | 27,44% | **18,69%** |
| permutation p | 0,1575 | **0,0012** |
| Sharpe OOS (split 70/30) | 2,1076 | **2,2668** |
| Max DD OOS | 15,15% | **8,56%** |
| Walk-forward W1 | Sharpe −0,410 | **+1,856** |
| PSR (deflated Sharpe) | 0,00% | **14,89%** |

**Memperbaiki di SETIAP pengukuran, tanpa kecuali.** Kurva sensitivitas kokoh: 5/5 ambang
di rentang 0,5–0,9 menghasilkan PF > 1,0, dan drawdown turun monoton 27%→11% seiring ambang
naik. Bukan artefak satu titik.

**Mengapa ia bekerja** (H-5, 11.426 trade): P&L naik monoton menurut kuintil kekuatan sinyal,
dan hanya bin teratas yang menguntungkan. Aritmetikanya menjelaskan kegagalan desain M15
selama ini — −6.928 −5.636 −1.188 **+6.982** = −6.771. Sinyalnya punya isi; ¾ trade diambil
pada keyakinan terlalu rendah dan kerugiannya menelan seluruh untung sepertiga sisanya.

**Yang ditemukan adalah FILTER, bukan sizing.** Trade berkeyakinan rendah harus **tidak
diambil**, bukan diperkecil lotnya.

---

## 1b. TABEL PnL — semua angka BACKTEST, PnL nyata masih NOL

> **Bot ini belum pernah mengirim satu pun order.** Tidak di live, tidak di demo.
> Seluruh angka di bawah adalah simulasi memutar ulang harga masa lalu. Modal
> sungguhan yang dipertaruhkan sampai hari ini: **$0**.

### A. Periode broker XAUUSDm — 2024-07-24 s.d. 2026-09-04 (2,11 tahun, modal $10.000)

| | Tanpa filter | **Terfilter** | Beli-dan-tahan emas |
|---|---|---|---|
| Trade | 1.498 | 887 | 0 |
| Total P&L | +$2.435 | **+$7.592** | +$8.300 |
| Return | +24,35% | **+75,91%** | +83,0% |
| **CAGR** | +10,9%/th | **+30,7%/th** | +33,2%/th |
| Profit factor | 1,057 | **1,238** | — |
| Max drawdown | 27,44% | **18,69%** | 29,2% |
| **Return / DD** | 0,89 | **4,06** | 2,84 |
| Sharpe | 0,557 | **1,552** | — |
| permutation p | 0,1575 | **0,0012** | — |

**Bacaan jujur:** versi terfilter **kalah tipis** dari beli-dan-tahan pada return
absolut (+75,9% vs +83,0%), tetapi **unggul jelas** pada return/DD (4,06 vs 2,84)
karena drawdownnya jauh lebih dangkal. Ia menghasilkan hampir sebanyak memegang
emas, dengan lubang yang lebih dangkal 10 poin persentase.

### B. Walk-forward terfilter — 3 jendela, 1,05 tahun gabungan

| Jendela | Trade | Return | Sharpe | Max DD | PF | p |
|---|---|---|---|---|---|---|
| W1 2025-08→12 | 156 | +10,8% | 1,856 | 5,5% | 1,240 | 0,1048 |
| W2 2025-12→2026-04 | 143 | +12,7% | 1,888 | 6,0% | 1,338 | 0,0537 |
| W3 2026-04→09 | 165 | +14,2% | 2,053 | 4,6% | 1,328 | 0,0472 |
| **Gabungan** | **464** | **+37,7%** | **1,954** | — | — | **0,0047** |

Setara **≈ +35%/tahun** dengan drawdown per jendela hanya 4,6–6,0%.

### C. Kenyataan jangka panjang — desain yang SAMA, 17 tahun

| XAUUSD eksternal 2009–2025, **tanpa filter** | |
|---|---|
| Return rata-rata | **−3,98%/tahun** |
| Profit factor | 0,961 |
| Tahun positif | **5 dari 17** |
| Kumulatif | **−55%** |

**Ini angka yang paling penting di seluruh tabel.** Desain yang sama, diputar 17
tahun melintasi bull, bear, dan sideways, **kehilangan separuh modal**. Hasil
+30,7%/tahun di bagian A berasal dari satu fase bull 2024–2026 (89,7% bar di atas
EMA200 harian).

⚠️ **Versi TERFILTER belum pernah diuji lintas rezim secara bersih** — ambang 0,713
diturunkan dari data 2009–2025 itu sendiri, sehingga mengujinya di sana bersifat
in-sample dan tidak sah sebagai bukti.

### D. Angka mana yang realistis?

| Skenario | Perkiraan |
|---|---|
| Backtest terbaik (satu fase bull, gagal validasi) | +30,7%/th |
| Walk-forward terfilter (1,05 th, gagal 1/3 jendela) | ≈ +35%/th |
| Desain sama tanpa filter, 17 tahun lintas rezim | **−3,98%/th** |
| **PnL nyata sampai hari ini** | **$0** |

**Perkiraan yang bertanggung jawab: TIDAK ADA.** Kedua gerbang formal gagal
(Fase 4: 1/3 jendela; Fase 5: PSR 14,89%), dan deflated Sharpe menyatakan bahwa
setelah 68 percobaan, Sharpe ini **tidak bisa dibedakan dari keberuntungan**.

Angka +30,7%/th bukan ekspektasi — ia hasil pada periode yang **gagal** membuktikan
dirinya bukan kebetulan.

---

## 2. Gerbang formal — semuanya masih tertutup

| Gerbang | Status | Angka |
|---|---|---|
| Fase 4 walk-forward | **GAGAL** | 1/3 jendela signifikan (butuh ≥2/3); W2 meleset 0,0037 |
| Fase 5 deflated Sharpe | **GAGAL** | PSR 14,89% (butuh ≥95%); ŜR 2,2668 vs E[maxSR] 2,3918 |
| Validasi silang-aset (H-7) | **belum dijalankan** | pra-registrasi lengkap, ditunda |
| Fase 6 forward test | belum mulai | terhalang pendanaan demo & VPS |

`validation.walkforward_passed` = False · `deflated_sharpe_passed` = False · **live DILARANG**.

---

## 3. Masalah struktural yang paling menentukan

**Setiap trial menaikkan ambang pembuktian untuk SELURUH hipotesis**, termasuk yang belum
diuji. Di 68 trial, E[maxSR] = 2,39 — sangat tinggi menurut ukuran industri mana pun.

Konsekuensinya: **proyek ini sudah mencari dirinya ke sudut.** Bahkan perbaikan yang nyata
dan konsisten terukur (filter di atas) tidak lagi bisa dibuktikan dengan data yang dimiliki.
Ini pernyataan tentang **kecukupan data**, bukan tentang kualitas filternya.

**Dua jalan keluar, keduanya berarti data baru:**

1. **OOS belum tersentuh** — untuk emas M15 praktis habis. Data broker dipakai H-6/H-8,
   data eksternal dipakai H-5 menurunkan ambang. Yang tersisa: instrumen lain (H-7).
2. **Forward test** — menghasilkan data yang menurut definisi belum pernah dilihat siapa
   pun, termasuk oleh proses yang merancangnya. Satu-satunya sumber perawan yang tak habis.

---

## 4. Hierarki prioritas lapisan (absolut)

Detail lengkap di `BUKU_PUTIH.md` bagian "HIERARKI PRIORITAS LAPISAN".

    Tingkat 0  keselamatan modal    kill switch, limit harian, hard_lot_cap, margin
                                    -> mengalahkan sinyal apa pun, tanpa pengecualian
    Tingkat 1  gerbang eksekusi     AutoTrading, spread, jam, blackout news, flat weekend
    Tingkat 2.1 filter kekuatan M15  MEMVETO 2.3
    Tingkat 2.2 filter tren D1       pengurang drawdown REZIM BEAR saja
    Tingkat 2.3 arah teknikal        sisi posisi
    Tingkat 2.4 bias fundamental     menggeser arah; TIDAK PERNAH memveto 2.1/2.2

`hard_lot_cap = 0,10` naik kepentingannya sejak leverage akun diketahui **unlimited** —
margin call tidak lagi bisa menangkap bug sizing.

---

## 5. Yang sudah DITUTUP — jangan diulang

| Ditutup | Bukti |
|---|---|
| Grid & grid berbias | gagal geometris; makin kuat bias makin buruk, monoton (v0.16) |
| Carry FX | dua pra-registrasi gagal (H-2 4 mata uang, H-3 G10); ditutup sebagai kelas |
| Musiman Sep–Nov | p = 0,61; tidak ada efek. Plasebo: 0/5 aset positif (H-4) |
| Sizing berskala keyakinan | H-5 menunjukkan yang bekerja adalah FILTER, bukan sizing |
| Mode `gate` | praktis inert — berbeda hanya 22,6% minggu, +71 total |
| `fundamental_only` | rugi, konsentrasi 100%, aktif hanya 6 minggu/tahun |
| Komponen C (DXY, COT, US10Y) | 0/25, t=−0,10, 1/12 sel — tidak ada yang kuat |
| Vol targeting (V3) | lulus di emas, **gugur 4/10** validasi silang-aset (v0.20) |

---

## 6. Batasan yang tidak hilang

- **Data broker 2,11 tahun, 89,7% bar di atas EMA200 harian** — satu fase bull. Tidak ada
  pengujian rezim menyamping atau turun untuk M15.
- **Filter belum tervalidasi lintas-aset.** Statusnya identik dengan V3 sebelum V3 gugur.
  **Klaim terbatas pada XAUUSDm.**
- **Komponen yang perannya di rezim tertentu tidak boleh dinilai pada data yang tidak
  memuat rezim itu** — hasil "tidak signifikan" di sana adalah pernyataan tentang datanya.
- Biaya sudah bukan penghalang: **komisi 0 dan swap-free** dikonfirmasi dua sumber
  independen. Sisa yang layak ditanya: biaya administrasi pengganti swap, bila ada.

---

## 7. Pelajaran metodologis yang dibayar mahal

**Empat bug sejenis, semuanya "kegagalan yang menyamar sebagai hasil sah":**

1. **Look-ahead bar HTF (v0.10)** — label lawan label; seluruh angka lama dicabut
2. **`RiskState` tidak diputar (v0.11)** — kill switch dead code di setiap backtest
3. **Pencocokan meleset satu bar (H-5)** — hanya 21,5% trade terpasangkan; versi ber-bug
   melaporkan SEMUA bin merugi, versi benar menunjukkan bin teratas untung. **Kesimpulannya
   keliru arah.**
4. **Sharpe gabungan ditempel, bukan dirantai (H-8)** — batas jendela terbaca sebagai
   kerugian −9,7% yang tidak pernah terjadi; mencemari juga angka v0.15

**Aturan yang berlaku sejak sekarang:** jangan pernah memetakan galat ke nilai kosong yang
juga punya arti sah. Dan setiap tes anti-look-ahead dinyatakan dalam **waktu tutup bar**,
wajib dibuktikan gagal dulu pada kode yang salah.

**Pra-registrasi bekerja.** Ia tidak mencegah hasil positif palsu muncul — ia mencegahnya
dipercaya. V3 lulus ketiga ambang di emas lalu gugur 4/10 lintas-aset; tanpa kewajiban uji
silang-aset yang ditulis di muka, ia akan masuk live dan gagal dengan uang sungguhan.
