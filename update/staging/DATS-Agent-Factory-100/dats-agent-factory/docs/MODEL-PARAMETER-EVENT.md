# Combo 9Router, parameter dan setup event

## Keputusan terbaru pengguna

Empat combo sudah dibuat pada 9Router:
`dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, `dashboard-high`.
Gunakan persis nama tersebut pada adapter existing. Jangan membuat ulang combo atau mengubah isi mereka.
Nama Astra, Sol, Claude Code, Atria, Gemini Pro 3.1, Flash High, 3.8, Big Pickel dan Luna adalah
informasi tentang pilihan model pengguna, bukan ID endpoint yang boleh ditebak.

Claude Code adalah lingkungan agent yang memiliki konfigurasi model tersendiri. Jika menjadi anggota
combo, identitas model aktual dan jalur harness perlu dicatat adapter. Tidak ada jaminan tool calling,
vision, output schema atau context budget hanya berdasarkan nama brand/alias.

Rujukan: https://support.claude.com/en/articles/11940350-claude-code-model-configuration
dan https://ai.google.dev/gemini-api/docs/models (ditinjau 12 Oktober 2026).
Rujukan publik tidak membuktikan bahwa route tersebut tersedia pada 9Router CT105 pengguna.

## Pembagian kecerdasan secara operasional

Penugasan berdasarkan kompleksitas, banyaknya ketidakpastian dan kemampuan yang teruji.
Tier bukan skor IQ atau ranking model universal. Model yang kuat pada teks belum tentu memadai
untuk inspeksi gambar, patch kode atau pemanggilan tool yang presisi.

| Tier / combo | Scope default | Input / output maksimum usulan | Panggilan model | Deadline task |
|---|---|---|---|---|
| CEO / dashboard-ceo-oracle | Rencana lintas divisi, trade-off, eskalasi dan ringkasan keputusan | 64.000 / 8.000 token | 8 | 900 detik |
| Advanced / dashboard-high | Bug kompleks, security review, evaluasi agent, keputusan berisiko | 48.000 / 6.000 token | 6 | 900 detik |
| Standard / dashboard-medium | Analisis terarah, produksi draft, koordinasi lokal | 24.000 / 4.000 token | 4 | 480 detik |
| Light / dashboard-low | Satu transformasi, ekstraksi, draft pendek, format laporan | 12.000 / 2.000 token | 2 | 240 detik |

Nilai ini budget awal usulan per task, bukan batas yang diklaim dari provider. Adapter perlu menghitung
system prompt, pesan, tool schema, lampiran dan output dalam context limit model aktual.
Jika rute di belakang combo memiliki context lebih kecil, gunakan pemecahan task atau eskalasi;
jangan membuang fakta penting diam-diam. Batas efektif harus aman untuk seluruh fallback internal
yang mungkin dipilih oleh combo, atau adapter harus mengikat invocation ke kapabilitas yang diverifikasi.

`reasoningHint=inherit-9router-combo`: paket tidak menimpa effort internal yang telah Anda konfigurasi.
`temperature=null`: tidak mengirim parameter yang tidak terverifikasi dukungannya.
`maxCostUSDPerTask=null`: belum ada angka budget dari pengguna; backend wajib menyediakan budget
terpercaya sebelum mengizinkan kerja live. Null bukan unlimited. Untuk flat subscription, policy biaya
tetap perlu mendefinisikan kuota panggilan/rate limit sebagai batas yang dapat dipantau.

## Cara mencegah worker ringan kewalahan

CEO memberi unit tugas berisi tujuan tunggal, sourceRefs relevan, field keluaran dan kriteria selesai.
Worker ringan tidak menerima seluruh percakapan kantor. Reviewer memeriksa hasil sebelum dipakai
di keputusan penting. Jika satu revisi gagal atau sumber bertentangan, eskalasi dilakukan dengan
ringkasan blocker serta evidence, bukan mengulang prompt panjang berkali-kali.

Contoh:

- Low: ubah lima fakta proyek yang diberikan menjadi tiga alternatif caption; tidak riset klaim baru.
- Medium: susun kalender konten dari brief yang lengkap dan pilih kebutuhan aset per kanal.
- High: telaah risiko klaim, bandingkan data beberapa sumber atau rancang patch integrasi.
- Oracle: putuskan prioritas lintas proyek, pecah scope, pilih reviewer dan tangani konflik.

Copywriter default low untuk tugas sederhana; kampanye kompleks dapat memakai medium setelah
otorisasi preset yang berlaku. Preset tidak mengubah kepribadian atau menambah tool/izin.

Eskalasi low → medium → high → CEO merupakan proposal task baru/lanjutan terkontrol.
Pertahankan correlationId dan simpan attempts agar tidak terjadi loop.
Oracle CEO terkunci; outage Oracle menghasilkan blocked/escalation kepada Commander, bukan turun ke low.

## Uji combo sebelum digunakan

Untuk setiap combo, rekam waktu uji, endpoint tepercaya, requested combo, identitas model respons
bila provider mengungkapnya, kemampuan output terstruktur, tool calling, context limit dan errors.
HTTP 200 saja bukan bukti bahwa model/fitur yang diperlukan tersedia.

Aktifkan binding hanya sesudah role benchmark dan probe kemampuan lulus. Semua tes kritis wajib lulus.
Ambang 0,85 pada role contract adalah target awal usulan untuk kasus nonkritis, bukan angka akurasi
model yang sudah diukur. Simpan suite serta hasil baseline agar perbandingan bermakna.

`selectRoute()` pada referensi memeriksa binding, feature, context dan budget. Ia tidak memanggil
provider atau mengukur biaya. Production adapter harus menegakkan budget selama eksekusi, termasuk
tool call dan retry. Jangan hanya memeriksa budget pada awal task.

## Setup event

`config/events.json` memuat 100 event khusus role (`agent.<id>.requested`) dan 22 event workflow.
Setiap event terhubung pada satu target agent dan default nonaktif.
Contoh schedule: briefing CEO 08.00 WITA Senin–Jumat dan kalender sosial media Senin 09.00 WITA.
Schedule hanyalah contoh konfigurasi; paket tidak memasang cron atau membuat automasi aktif.

| Event | Target | Perilaku awal |
|---|---|---|
| commander.goal.received | ceo | Susun rencana dan dependency |
| social.campaign.requested | social-media-manager | Susun brief/kalender dan usulan produksi |
| social.copy.requested | social-copywriter | Draft caption dari sourceRefs |
| social.design.requested | graphic-designer | Brief aset atau tool generation jika telah tersedia |
| social.package.review.requested | brand-editor | Review editorial; bukan approval manusia |
| social.publish.requested | content-publisher | Validasi paket; default draft-only |
| social.inbox.batch.received | community-manager | Kategorisasi dan draft jawaban |
| social.metrics.received | social-analytics | Laporan performa berdasarkan data |
| infra.alert.received | noc | Triase dan usulan observasi |
| agent.regression.detected | agent-coach | Kandidat perbaikan perilaku |
| agent.candidate.evaluation.requested | agent-evaluator | Ajukan evaluasi baseline/kandidat |
| task.escalated | ceo | Review blocker dan rencana berikutnya |

Payload minimum: eventId, eventType, occurredAt, expiresAt, idempotencyKey, correlationId,
payload.brief dan payload.sourceRefs. Sumber event wajib diautentikasi backend.
Jangan percaya `trustedSource` yang dikirim browser, webhook atau model; itu hasil verifikasi adapter.
Verifikasi signature webhook provider sebelum mengubahnya menjadi event internal.

`routeEvent()` memvalidasi freshness, tujuan, source, kedalaman loop dan deduplikasi, kemudian
menghasilkan proposal task. Ia tidak melakukan enqueue atau menandai pekerjaan selesai.
Simpan ledger dedup/cooldown dan enqueue secara atomik dalam storage existing; jangan menandai
event sudah diproses sebelum task tersimpan. Retensi dedup usulan 24 jam; sesuaikan dengan horizon retry.

Event berikutnya dibuat backend hanya setelah artifact tahap sebelumnya lolos. Review model tidak
dapat menghasilkan event approval manusia. Rangkaian otomatis harus memiliki grant workflow eksplisit
dengan daftar aksi dan batas; tanpa grant, event hanya mengantrekan proposal untuk ditinjau.

## Scope dan guard efektif

Setiap kontrak mempunyai `capabilityCeiling` (potensi role), `effectiveCapabilities=[]` awal,
`allowedTargetIds=[]` awal, serta maksimum mutasi eksternal nol. Dengan demikian profil yang baru
dibuat tidak memperoleh akses akun/server hanya karena namanya Publisher, SRE atau TrueNAS.
Daftar deny adalah policy awal profil yang harus ditinjau melalui perubahan policy backend terpisah
ketika suatu konektor ditambahkan; CEO tidak bisa menghapus deny melalui perubahan persona.
Larangan existing DATS seperti transaksi crypto live dan shell production bebas tetap dipertahankan.

Untuk mengaktifkan aksi terbatas seperti repair tunnel, pertahankan executor dan gate existing README,
bukan mengandalkan kontrak generik ini. Mapping template TrueNAS tidak mengganti allowlist existing.
Untuk posting sosial media baru, bangun grant yang mengikat account, teks/media digest, jadwal,
budget dan aksi tertentu. Default draft-only tetap berlaku sampai integrasi tersebut diuji.

## Integrasi empat lapisan

1. SOUL: identitas konsisten, gaya, spesialisasi dan cara menangani ketidakpastian.
2. Role contract: scope, parameter, events, output, memory dan acceptance criteria.
3. Backend policy: izin efektif, target, queue, budget, auth, approval, retry dan recovery.
4. Adapter 9Router/Hermes: nama combo, sesi/profile, tool exposure, provider compatibility dan evidence.

Hermes otomatis memuat SOUL sesuai profile. `dats-role-contract.json` tidak otomatis ditegakkan:
backend DATS harus membaca, memvalidasi, menyisipkan bagian task-relevant ke context, lalu menerapkan
batas teknis di executor. Menyalin JSON ke profile saja tidak membuat fitur event/guard aktif.
