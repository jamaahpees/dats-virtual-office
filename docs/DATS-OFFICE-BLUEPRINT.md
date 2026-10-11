# DATS Virtual Office — blueprint dan implementasi V2

Tanggal: 10 Oktober 2026 · Pemilik: Achmad / Commander · Zona waktu: Asia/Makassar.

## 1. Keputusan produk

DATS adalah sistem kerja agen dengan representasi visual kantor. Headquarters adalah **desk kerja**: satu kelompok 10 desk tetap dengan area briefing terbuka. Tidak ada halaman interior HQ atau ruangan arsitektural terpisah. Exterior Base mengikuti bentuk aset DATS pengguna. Gambar merupakan referensi pemodelan, bukan pengganti objek 3D interaktif.

UI, monitor desk, task board, aktivitas agen, rapat, jadwal, persetujuan, dan hasil kerja membaca satu state Office Core. Animasi tidak boleh menetapkan pekerjaan selesai. Hanya transisi mesin kerja yang boleh mengubah state operasional.

Versi ini mengimplementasikan simulasi deterministik lokal. Tidak ada koneksi ke server pengguna, shell, transaksi finansial aktual, pengambilan berita internet, atau publikasi sosial eksternal. Kata “berhasil” berarti berhasil dalam skenario dummy. Label mode harus tetap terlihat.

## 2. Temuan audit sumber

Sumber utama adalah berkas pengguna, khususnya:

- `dats-agents/config/agents.yaml`: 10 slot; 6 aktif dan 4 standby; Soul dan safeguard per agen.
- `dats-agents/config/jobs.yaml`: 12 pekerjaan terjadwal.
- `dats_agents/models.py`, `employee.py`, `employees/*.py`: kontrak, schema parameter, skill, dan penerapan aturan.
- `dats_agents/api.py` dan `bridge.py`: board, task, agent, job, meeting, chat, approval.
- `dats-virtual-office/src/types/hermes.ts`, `src/lib/dats/*`, `src/lib/store.ts`, `src/lib/office/*`: adapter, state UI, pergerakan dan layout.
- Aset GLB dan gambar referensi yang diunggah.

| Temuan yang terbaca pada kode | Implikasi perencanaan |
|---|---|
| `bridge.agents()` mengalokasikan desk berdasarkan urutan status dan membatasi indeks di bawah 8 | Ganti dengan `desk_id` stabil untuk seluruh 10 agen; agen tidak pindah desk karena status berubah |
| Runtime agent menggunakan idle/working/alert/offline, adapter memakai idle/working/review/blocked, UI lama memiliki status tambahan | Tetapkan mapping eksplisit; status bukan kumpulan string bebas di setiap panel |
| Task baru di bridge harus diawali nama skill dan parameter diparsing dari teks | UI membentuk parameter terstruktur dari schema skill, bukan meminta pengguna menulis perintah manual |
| Bridge `cancel` menangguhkan agen dan mengubah status, tetapi tidak membatalkan coroutine yang sedang berjalan | Implementasi live perlu cancellation token; hasil terlambat tidak boleh menimpa cancelled. Mesin dummy V2 sudah menjaga invariant ini |
| Task, rapat, chat, approval bridge berada di memori proses; histori task dipangkas di 300 | Produksi memerlukan penyimpanan durabel dan kebijakan retensi yang jelas |
| README agen menyebut approval belum memiliki endpoint, tetapi api.py sudah menyediakan endpoint approve | Kode endpoint menjadi dasar kontrak; klaim README perlu diperbarui saat migrasi |
| Chat biasa memberi respons persona berbasis aturan; briefing dibuat dari state runtime | Jangan mengklaim percakapan atau rapat memakai LLM bila belum dihubungkan |
| Scheduler daily membaca timezone proses | Versi target memakai WITA secara eksplisit; bukan asumsi timezone host |
| Konfigurasi memuat aturan draft-only dan peran CEO, sementara base Employee tidak menerapkan semua deklarasi secara umum | Soul harus diterjemahkan menjadi guard nyata dan diuji, bukan sekadar profil teks |
| Sebagian aksi “promote/unblock” bridge dapat sekaligus menyetujui dan mengulang pekerjaan | UI persetujuan harus terpisah dan bisa ditelusuri; jangan menyamarkannya sebagai perpindahan kolom |

Audit dilakukan melalui pembacaan kode; runtime Python pengguna tidak dijalankan atau dihubungi.

## 3. Soul Core: empat lapisan

| Lapisan | Isi | Implementasi V2 |
|---|---|---|
| Identitas | ID, nama, karakter, jenis agen, desk tetap, atasan | Diimpor dari roster sumber; ID stabil, 10 desk |
| Soul persona | Mission, personality, values, dos, donts, catchphrases, escalation | Terlihat di tab Soul Core; dipakai dalam respons persona dan giliran rapat |
| Kebijakan eksekusi | Allowed skills, schema, autonomy, hard limits, rate limit, error threshold | Guard wajib sebelum pengajuan dan eksekusi; keputusan dicatat |
| Jejak keputusan | Rule, hasil validasi, persetujuan, event, run, artifact | Soul Decision Trace dan histori per task, termasuk penolakan |

Persona tidak disamakan dengan kecerdasan LLM. Respons dummy mengekspresikan karakter melalui kalimat sumber dan aturan yang deterministik. Aturan yang bisa diukur menjadi guard kode; pernyataan nilai yang bersifat umum tetap konteks persona dan panduan implementasi.

### Invariant

1. Hanya skill dalam whitelist agen yang bisa menjadi pekerjaan.
2. Parameter di luar schema ditolak, termasuk parameter perintah bebas.
3. Agen standby atau suspended tidak menjalankan pekerjaan.
4. Satu agen menjalankan maksimal satu run secara bersamaan di simulator.
5. CEO dapat memperketat otonomi; tidak melonggarkannya atau menyetujui atas nama manusia.
6. Draft-only tidak bisa menyetujui atau memublikasikan konten, melakukan order, atau menjalankan heal.
7. Approval terikat task, agen, skill, dan parameter; kedaluwarsa dalam 5 menit simulasi; hanya dipakai sekali.
8. Cancelled tidak dapat kembali done karena hasil terlambat.
9. Kegagalan beruntun mencapai ambang agen menghasilkan auto-suspend dan event eskalasi.
10. Visual, badge, dan statistik berasal dari task/run yang sama.

## 4. Pemetaan organisasi dan desk

| Slot / desk tetap | Agen | Fungsi | Skill inti | Otonomi awal |
|---|---|---|---|---|
| desk-ceo | hackGU | Koordinator | review_team, pending_approvals, suspend_agent, resume_agent, set_autonomy, daily_report | auto |
| desk-vps_ops | Magnamon | NOC / VPS | vps_diagnose, vps_heal | approval |
| desk-trader | Omegamon | Trading | trade_scan, trade_execute, trade_pnl, trade_kill_switch | approval |
| desk-hrd | LordKnightmon | Personel | hr_onboard, hr_attendance, hr_review, hr_warn | auto |
| desk-news_scout | UlforceVeedramon | Newsroom | news_collect, news_digest | auto |
| desk-social | Dukemon | Content studio | social_draft, social_approve, social_publish_due | approval |
| desk-trader_2 | Sleipmon | Trading kedua; standby | Skill trader, whitelist SOL/USDT, batas posisi 1 | approval |
| desk-news_2 | Dynasmon | Sumber berita khusus; standby | news_collect, news_digest | auto |
| desk-vps_2 | Craniamon | NOC kedua; standby | vps_diagnose, vps_heal; maksimal 1 aksi per run | approval |
| desk-social_2 | Gankoomon | Draf komunitas; standby | Draf; approve/publish diblokir oleh kebijakan | draft_only |

Alphamon tersedia sebagai aset model, tetapi belum memiliki slot/peran dalam konfigurasi agen. Jangan otomatis menggantikan agen lain atau membuat agen ke-11 dari keberadaan modelnya saja.

## 5. Skema kanonik

| Entitas | Identitas dan relasi | Data kunci |
|---|---|---|
| AgentSpec | agent_id → desk_id | soul, safeguard, department/kind, active_default |
| AgentRuntime | agent_id | active, suspended, autonomy, heartbeat, done/errors, warnings, kill, hourRuns |
| Task | task_id → agent_id; dependencies → task_id[] | skill, params, title, notes, priority, status, origin, outcome_fixture, soulTrace |
| TaskRun | run_id → task_id | startedAt, completeAt, endedAt, status, simulation mode |
| Approval | approval_id → task_id | fingerprint, expiry, state, actor, risk |
| Job | job_id → agent_id/skill | params, schedule, timezone, enabled, nextAt, lastRun |
| Meeting | meeting_id → participant agent_id[] | moderator, topic, currentSpeaker, turns, minutes |
| ChatThread | agent_id → messages[] | role, text, timestamp; tidak mengeksekusi command |
| Artifact | output_id → task_id/agent_id | typed kind, structured data, mode, timestamp |
| ContentPost | post_id → source news_id/agent_id | text, draft/approved/simulated_published, approvedBy, quota date |
| Portfolio | agent_id | paper equity, positions, daily paper PnL |
| Event | event_id → detail task/run/meeting/job IDs | type, agent, message, timestamp, mode |
| SceneBinding | agent_id → desk_index / object.userData.agentId | status projection, position target, selection handler |

Satu state disimpan sebagai `dats-office-v2` di browser. `dats-command-v1` tetap dipertahankan. Kartu lama diimpor sebagai draf tanpa skill sehingga tidak dieksekusi diam-diam. UI menyediakan pemetaan kembali ke skill melalui form baru; kartu asli tetap tercatat sampai dibatalkan.

### Alur tugas

`draft → queued → running → done`

Aksi yang memerlukan persetujuan melewati `review → approved → queued`. Penolakan, kedaluwarsa, validasi gagal, atau run gagal menghasilkan `blocked`. Pengguna dapat membatalkan menjadi `cancelled`. Pengajuan ulang menciptakan run baru dan, bila diperlukan, approval baru.

Approval adalah entitas sendiri; status card tidak boleh digeser secara bebas untuk melewati guard.

### Asal pekerjaan

`manual`, `cron`, `workflow`, dan `legacy` diterapkan. Meeting minutes menghubungkan langsung ke task sumber yang terblokir. Pembuatan otomatis tugas tindak lanjut dari bahasa bebas tidak dilakukan; perlu mapping skill dan parameter yang tervalidasi.

## 6. Integrasi visualisasi dan UI

| Peristiwa / kondisi | Proyeksi desk dan agen | Permukaan UI |
|---|---|---|
| Agen active/standby | Desk tetap; avatar muncul/hilang; lampu diredupkan saat standby | Roster dan statistik |
| Task queued | Tetap menunggu di desk; tidak ditandai sebagai bekerja | Kolom perencanaan |
| Run started | Label working dan aktivitas tangan proxy | Board, feed, detail run |
| Approval requested | Lampu review / kuning | Inbox Commander dan task |
| Run failed / suspended | Lampu peringatan; status blocked/suspended | Alasan, jejak Soul, event eskalasi |
| Meeting running | Agen yang tidak sedang menjalankan run bergerak ke meja briefing melalui koridor | Giliran bicara dan laporan status |
| Meeting done | Agen kembali ke desk masing-masing | Notulen dan tautan misi |
| Task done | Monitor dan statistik diperbarui | Artifact terhubung ke task |
| Klik monitor atau figur agen | Pilih agent_id yang sama | Drawer desk, Soul Core, skill, chat |

Pekerjaan yang sedang berjalan memiliki prioritas visual di atas meeting, sehingga rapat tidak membuat run seolah berhenti. Partisipasi rapat berbasis laporan asinkron untuk agen yang sedang bekerja.

UI desktop: navigasi tetap, kanvas desk, inspector, daftar aktivitas, dan panel kerja. UI mobile: panel 2D tetap menyediakan seluruh aksi walau 3D tidak tersedia; board dapat digeser horizontal.

### Navigasi produk

- Overview / Headquarters: office desks, status, antrean misi, aktivitas, kontrol simulasi.
- Virtual Base: exterior DATS, office desks, Commander desk, dan galeri model.
- Royal Knights: roster, Soul Core, skill, otonomi, percakapan.
- Mission Board: perencanaan, berjalan, persetujuan, terblokir, selesai; dependency dan run.
- Rapat & briefing: peserta, giliran, laporan, notulen, tindak lanjut.
- Jadwal kerja: 12 preset sumber, job baru, pause/resume, run-now, next-run WITA.
- Persetujuan: parameter spesifik, risiko, expiry, approve/reject.
- Hasil kerja: laporan terstruktur, paper portfolio, berita contoh, content desk, ekspor.
- Activity Log: event lintas modul dengan relasi sumber.

## 7. Alur departemen yang tersedia

### News → Content

`news_collect → news_digest → social_draft` memakai dependency task. News menggunakan fixture dan deduplikasi URL. Hasil draf muncul di Content Desk. Commander mengajukan `social_approve` untuk post tertentu, menyetujui permintaan, kemudian dapat mengajukan `social_publish_due`. Publikasi hanya mengubah status dummy; `realPublications = 0`.

### NOC

`vps_diagnose` menampilkan fixture kondisi server. `vps_heal` hanya pada host dummy yang diizinkan, mematuhi cap agen, membutuhkan approval, dan menghasilkan dry-run dengan `realChanges = 0`. Skenario gagal dapat dipilih untuk menguji eskalasi dan auto-suspend.

### Trading

Whitelist simbol mengikuti agen. Order hanya paper. Kuantitas dihitung dari ekuitas, risk_per_trade, dan stop_loss_pct, dibatasi daya beli. Maksimal posisi, daily loss, dan kill switch diterapkan. Tidak ada harga pasar aktual atau auto-buy dari rekomendasi teks.

### HR

Absensi berasal dari heartbeat simulasi. KPI dihitung dari run dummy, bukan persentase dekoratif; jika belum ada sampel, score null dan pesan belum cukup data. Peringatan menghasilkan rekomendasi; HR tidak menangguhkan secara langsung.

### CEO

Review tim, laporan harian, pending approvals, suspend/resume dan pengurangan otonomi tersedia. Tindakan berisiko tidak disetujui CEO. Semua pekerjaan didelegasikan melalui skill milik agen yang sesuai.

## 8. Model dan aset

| Aset | Hasil inspeksi | Pemakaian V2 |
|---|---|---|
| Craniamon.glb | 0,44 MiB; 3 mesh; tanpa skin/animation/image embedded | Figur di desk Craniamon ketika aktif, juga galeri |
| omegamon_x-antibody.glb | 6,70 MiB; 1 skin; 20 clip; 8 image embedded | Figur Omegamon; clip idle yang namanya teridentifikasi; galeri |
| alphamon_ouryuken.glb | 27,55 MiB; 1 skin; 45 clip; nama clip belum dimapping ke aktivitas office | Galeri; tidak menetapkan peran baru; dimuat sesuai kebutuhan |
| Gambar base | Tampak depan, samping, isometrik | Referensi bentuk exterior; bukan hero foto |
| Gambar karakter / mockup | Referensi penampilan dan komposisi | Panduan asset produksi; nama/identitas dalam gambar tidak menimpa roster |

Agen yang belum memiliki model GLB yang sesuai memakai proxy geometris berlabel dan berwarna sesuai roster. Proxy bukan klaim rekonstruksi karakter final. Agar seluruh karakter konsisten, fase aset berikutnya perlu model final, orientasi, skeleton, skala, dan mapping clip idle/walk/work/meeting per karakter. Clip combat tidak otomatis dipakai sebagai aktivitas kantor. Craniamon membutuhkan rig bila harus memiliki gerak anggota badan.

SkeletonUtils digunakan untuk clone model dengan skin. Model besar lazy-loaded; rendering dijeda saat bukan halaman 3D atau tab tersembunyi. Data kerja tidak bergantung pada keberhasilan model dimuat.

## 9. Kontrak integrasi live — fase berikutnya

Backend nyata tetap Python DATS; frontend tidak menjadi pelaksana aksi. Adapter server menjaga secret `DATS_BRIDGE_TOKEN` dan mengubah request UI ke kontrak `/api/dats/*`. Jangan menaruh token tersebut di file statis atau localStorage.

Endpoint sumber yang sudah ada: `/healthz`, board, agents activate/deactivate, tasks create/detail/actions/purge, jobs/runs/actions, meetings, chat, dan approvals/approve. Penambahan yang dibutuhkan: katalog skill+schema, identitas approver dari sesi terautentikasi, approval reject/revoke, status heartbeat/offline konsisten, cancellation yang benar, histori run terpisah, persistence, snapshot revision dan event stream.

Protokol target:

1. Muat snapshot ber-revision.
2. Kirim command dengan actor dari server, idempotency key, dan expected version.
3. Runtime memvalidasi Soul/safeguard, menyimpan transisi, lalu mengirim event.
4. UI dan scene mengonsumsi event yang sama; reconnect menarik delta/snapshot.
5. Data stale/offline diberi label; tidak dipresentasikan sebagai live sehat.

Mode dummy dan live harus dipisahkan total. Draf, approval dan hasil simulasi tidak boleh otomatis dipromosikan menjadi aksi live. Tidak ada koneksi live yang sudah dikonfigurasi pada rilis ini.

## 10. Tahap implementasi dan kriteria selesai

| Tahap | Cakupan | Status rilis ini |
|---|---|---|
| P0 — Audit dan kontrak | Roster, Soul, skill, jobs, status, asset registry | Selesai; blueprint ini |
| P1 — Soul Core dummy | Validasi, allowed skills, hard limits, approval, lifecycle, persistence | Diimplementasikan; uji invariant |
| P2 — Office terpadu | 10 desk, agent inspector, misi, workflow, rapat, jadwal, outputs, feed | Diimplementasikan dalam simulasi |
| P3 — Asset fidelity | Semua model karakter final; rig/clip office; collision/performance browser | Sebagian; proxy masih dipakai untuk model yang belum tersedia |
| P4 — Live adapter | Server endpoint, auth, token, durable storage, event synchronization | Belum diimplementasikan; memerlukan endpoint runtime yang nyata |
| P5 — Operasional | Restart recovery, concurrent sessions, stale status, staging validation | Belum; prerequisite untuk produksi |

Kriteria penerimaan dummy: setiap task bisa ditelusuri agent → skill → Soul decision → run → output; tidak ada action bypass; avatar/monitor/status konsisten; briefing menghasilkan minutes; jobs membuat task di board yang sama; legacy tidak dieksekusi diam-diam; semua status dummy jelas.

## 11. Verifikasi

- Suite `tests/office-core.test.cjs`: 25 pengujian aturan dan alur, termasuk whitelist, parameter, expiry, single-use approval, actor manusia, draft-only, larangan pelonggaran, cap posisi, kill switch, dependency, cancellation, auto-suspend, timezone, scheduler, rapat, persona, restore, migrasi.
- Pengujian DOM tanpa browser GPU: form skill, Soul tabs, task → approval → output, workflow, rapat, chat, job listing, shared viewer mount, local persistence.
- Pemeriksaan konstruksi scene dan syntax JavaScript.
- Pengujian visual WebGL di browser belum tersedia di lingkungan pengerjaan; model, layout responsif, dan performa GPU masih perlu inspeksi browser nyata.

## 12. Batas implementasi yang perlu tetap jelas

- Dummy lokal satu tab; belum sistem multiuser atau otorisasi produksi.
- Scheduler hanya bekerja ketika tab aktif; tidak berjalan sebagai layanan background. Reload menjeda scheduler. Percepatan waktu menyatukan jadwal yang terlewat menjadi satu pengajuan, bukan replay ribuan run.
- Approval manusia di dummy adalah pemeriksaan role dalam engine; tidak dianggap batas keamanan terhadap pemilik browser/devtools.
- Validasi URL dummy tidak melakukan resolusi DNS atau fetch. Untuk live harus memakai perlindungan jaringan runtime asli.
- Retry/timeout/on_failure lengkap dari runtime Python belum diport ke simulator; run dummy memiliki durasi pendek dan hasil fixture yang dipilih eksplisit.
- Tidak ada LLM live, shell, market feed, posting sosial, atau server monitoring aktual.
- Soul adalah data asli yang diikat ke guard yang terukur; penilaian semantik bebas atas semua nilai/donts memerlukan policy/LLM layer terpisah dan tidak diklaim tersedia.

## 13. V3 — Exterior office / human staff (menggantikan skema scene V2)

Keputusan terbaru: exterior DATS adalah kantor. Semua desk dan furniture berada pada court depan (y=0), bukan ruangan atau galeri model terpisah. Overview dan Office 3D memakai instance scene yang sama. Kamera Office, Exterior, Desk, Briefing, Gate hanya mengubah sudut pandang.

Avatar seluruh staf dibuat sebagai manusia berseragam DATS dari tiga referensi pengguna. Kode/nama Soul tetap; model karakter monster lama dan loader GLB dihapus dari bundle. Objek lingkungan lama dipertahankan, ditambah furniture cyberpunk digital dan DigiEgg display. Directory objek dapat dioperasikan lewat keyboard atau dipilih dari 3D.

Snapshot engine memasok status, task, speech, jenis speech dan current speaker. Balon tidak menghasilkan hasil kerja palsu. Rapat memiliki fase berkumpul 10 detik dan giliran 8 detik. Gerak visual memakai routing grid empat arah yang menghindari workstation/meja/peralatan. Staf idle dapat berjalan ke recharge bar atau membaca di arsip selama 24 detik, lalu kembali. Job/meeting membatalkan leisure; leisure tidak mengubah approval atau output. Jalur belum mensimulasikan avoidance antarmanusia.

Validasi: suite core diperluas untuk speech, status manusia, guard dan timing rapat; konstruksi scene/route diuji tanpa GPU; alur UI diuji di DOM. Inspeksi visual WebGL dan kualitas render pada perangkat nyata tetap belum dilakukan.

## 14. Central command & render quality

CEO dipindahkan ke poros tengah court, desk diperlebar dengan side console dan floating TV. Semua desk memiliki layar melayang. Counter staf/run/review di TV CEO berasal dari snapshot yang sama. DigiEgg dipindah ke posisi samping agar sumbu komando dan gathering bersih.

Gathering center mempunyai 10 pad bernomor, slot tetap menurut desk index, jarak pusat antaranggota lebih dari 2,5 unit lokal, dan arah hadap ke meja briefing. Tombol Kumpulkan tim membuat rapat engine untuk staf aktif yang tidak suspended; tidak memindahkan atau mengaktifkan staf standby secara diam-diam.

Palet: navy/graphite untuk massa bangunan, slate untuk court, teal untuk kaca/inlay, cyan untuk data dan amber untuk komando. Tekstur fasad, papan, paving, cahaya dan langit direkomposisi bersama.

Pilihan Low/Mid/High mengubah pixel ratio cap (0,75/1,25/2), frame cap (30/45/60), shadow map (off/1024/2048), serta efek lingkungan. Pengaturan disimpan pada browser. Kualitas tidak mengubah state, avatar, interaksi atau safeguard. Tes engine, DOM, geometri gathering dan aplikasi renderer setting lolos; visual WebGL belum diperiksa pada browser nyata.

## 15. CEO lantai 2 & statue promenade

Desk CEO berikut kursi, TV dan avatar ditempatkan di tengah teras existing y=4,8, pusat desk world (0;4,88;-1). Rute CEO memakai flight kanan tangga utama x=3,7 dengan 26 tread, tersambung ke grid kantor bawah. Perubahan aktivitas di tengah perjalanan menghitung ulang arah melalui spine tangga; kembali ke home tetap di lantai 2.

Delapan patung chibi dari referensi koleksi ditempatkan pada x=-32,-25,-18,-11,11,18,25,32; y=4,84; z=3,4. Pedestal, label, warna dan rim diseragamkan; geometri setiap Digimon dibedakan berdasarkan ciri referensi. Semua patung berada di belakang railing z=6,9 dan tidak mengisi koridor tangga tengah. Avatar staf tetap manusia. Kamera gallery dan close-up masing-masing patung terintegrasi di UI.

## 16. V4 — Full viewport / komando CEO

Struktur scene V3 tetap berlaku: exterior office, staf manusia, CEO lantai 2, delapan patung, gathering, furniture dan kualitas render. Base sekarang mengisi layar di bawah top bar Base/Tim/Pekerjaan. Panel CEO dan Tim dibuka sesuai kebutuhan; referensi 3d.png mengarahkan komposisi viewport/panel tanpa menghidupkan kembali sidebar.

State engine ditambah `requests` dan `reports`, tetap version 2 agar tugas lama dapat direstore. Rencana CEO menyimpan langkah bertipe task/meeting; delegation mengikat task IDs, prasyarat, origin CEO, acknowledgement staf dan log. Semua guard lama dipakai kembali. Commit plan atomik dan idempotent pada ID request; transaksi teknis yang tidak lengkap tidak ditebak. Intent parsing bersifat deterministik dan tidak mengklaim pemahaman semantik LLM.

Laporan menyimpan task, request opsional, output, hasil, teks sumber, dan fase queued/travelling/presenting/returning/reported. Pengunjung tunggal mengikuti spine tangga existing menuju pad world (-3;4,88;4,8). Callback visual memulai penyerahan lima detik dan mengonfirmasi kembali ke desk. Timeout tiga puluh detik per perjalanan menjaga engine tetap berjalan saat tidak ada WebGL; laporan dikirim melalui data link. Laporan tidak menghasilkan output task baru dan tidak melewati approval.

Meeting mempunyai fase waiting/gathering/discussion/finished. Fase waiting mempertahankan pekerja pada tugas aktif; gathering menahan pengajuan task peserta sampai rapat selesai. Giliran mengambil hasil task sebenarnya dan menyimpan tautan sumber. Notulen masuk ke komando CEO. Animasi dan snapshot menggunakan status reporting yang sama, bukan counter atau pesan acak.

Uji koordinator, guards lama, geometri nyata Three.js, aplikasi quality settings, syntax, dan DOM alur komando telah dilakukan. Referensi visual dibaca, tetapi UI responsif dan rendering GPU belum diinspeksi dalam browser nyata. Review menu final ada di REVIEW-STRUKTUR-MENU.md.
