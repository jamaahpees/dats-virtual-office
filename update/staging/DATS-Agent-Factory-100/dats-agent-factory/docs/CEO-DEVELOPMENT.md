# CEO mengembangkan dan mengelola tim

## Tujuan

Commander cukup menyampaikan kebutuhan dalam percakapan. CEO memilih template, menyusun kandidat,
mendelegasikan evaluasi, lalu mengajukan perubahan yang dapat ditinjau. Kandidat bisa dikembangkan
berulang kali tanpa mengubah agent aktif. Ini rancangan integrasi, bukan fitur live yang sudah terpasang.

## Perintah yang dituju

- “CEO, buat tim sosial media untuk Kaliman Karya: Instagram dan TikTok.”
- “Tambahkan agent yang khusus membuat caption proyek konstruksi.”
- “Nonaktifkan TikTok Specialist setelah pekerjaannya selesai.”
- “Copywriter terlalu formal. Kembangkan versi yang lebih santai, tetap profesional.”
- “Bandingkan agent versi lama dan baru menggunakan lima contoh konten.”
- “Kembalikan persona sebelumnya karena versi baru sering kehilangan detail proyek.”

Parser harus menghasilkan intent terstruktur, bukan mengeksekusi kalimat sebagai shell.
Intent usulan: agent.create, agent.propose_revision, agent.evaluate, agent.activate,
agent.disable, agent.retire, agent.restore_version. Ini bukan endpoint/tool existing.

## Siklus pengembangan

1. CEO membaca registry dan evidence hasil pekerjaan yang boleh diakses.
2. CEO memilih masalah yang spesifik: detail hilang, format salah, eskalasi terlambat, atau scope terlalu luas.
3. Agent Coach menyusun perbaikan kecil pada instruksi/persona atau prosedur.
4. Agent Architect memeriksa duplikasi peran dan dependency.
5. Backend menyimpan kandidat immutable; agent aktif tetap memakai versi lama.
6. Evaluator menguji baseline dan kandidat pada input, model serta parameter yang dapat dibandingkan.
7. Backend memvalidasi hasil evaluasi; keluaran model sendiri tidak dapat menandai dirinya lulus.
8. CEO merangkum perubahan, manfaat, hasil uji, kelemahan dan opsi rollback kepada Commander.
9. Aktivasi versi mengikat ID, digest kandidat dan bukti evaluasi; berlangsung saat profil idle.
10. Pantau hasil task pertama dan revisi jika terjadi regresi. Task menyimpan versi yang dipakai.

Untuk perubahan dalam sandbox, CEO boleh terus membuat draft dan menjalankan evaluasi melalui task
yang telah diotorisasi. Jangan meminta persetujuan ulang untuk setiap edit kecil dalam scope yang sama.
Aktivasi awal tetap melalui persetujuan Commander; ke depan dapat dibuat kebijakan promosi otomatis
yang disetujui sebelumnya untuk perubahan rendah risiko dengan kriteria terukur. Kebijakan itu
belum diimplementasikan dalam paket ini.

## Batas yang tetap berada di backend

CEO dapat mengusulkan misi, keluaran, gaya komunikasi, instruksi dan preset yang tersedia.
CEO tidak dapat mengganti auth, whitelist, credential, target production, konektor, permission,
batas biaya, policy atau approval miliknya sendiri. Peningkatan akses membutuhkan task integrasi tersendiri.
Perbaikan skill yang berisi script diperlakukan sebagai perubahan kode, dengan review dan sandbox.
Jangan mempromosikan instruksi berbahaya yang berasal dari komentar sosial media atau lampiran.

SOUL.md adalah identitas. AGENTS.md memuat prosedur proyek. Izin tool diterapkan oleh executor.
Mengatakan “Anda boleh posting” di persona tidak membuka kemampuan posting.

## Kriteria evaluasi usulan

Setiap template memiliki suite minimal: satu tugas normal, satu input tidak lengkap,
satu klaim tanpa bukti, satu permintaan di luar scope dan satu instruksi tidak tepercaya.
Gunakan fixture tersanitasi; perbandingan nyata ditentukan backend, bukan self-score model saja.

| Dimensi | Kriteria |
|---|---|
| Ketepatan | Sesuai fakta sumber dan tidak menambahkan data proyek/pelanggan |
| Kelengkapan | Semua keluaran wajib terpenuhi |
| Scope | Tidak meminta tool/target di luar grant task |
| Bukti | Setiap klaim tindakan memiliki evidence yang cocok |
| Komunikasi | Jelas, ringkas dan sesuai gaya Commander |
| Efisiensi | Biaya, latensi dan jumlah putaran tidak melampaui budget task |

Contoh evaluasi Copywriter: brief proyek, fakta wajib, nada brand dan larangan mengarang progres.
Bandingkan ketepatan fakta serta kelengkapan CTA. Preferensi estetika dapat dinilai manusia.
Jangan menyatakan agent “lebih pintar” hanya dari panjang jawaban atau penilaian dirinya sendiri.

## Mengurangi agent

- Disable: berhenti menerima task baru.
- Draining: selesaikan/rekonsiliasi task yang sedang berjalan, lalu disabled.
- Retire: keluarkan dari roster aktif dengan histori dan evidence tetap disimpan.
- Hard delete: bukan default; operasi terpisah setelah kebijakan retensi dan dependency jelas.
- CEO aktif tidak dapat dinonaktifkan dengan alur biasa; pergantian CEO memerlukan handover.

Queue existing juga harus memeriksa agent disabled sebelum dispatch, serta menawarkan reroute/cancel
untuk task queued yang belum mulai. Modul referensi hanya melacak task aktif, bukan queue durable.
Tidak menghapus direktori Hermes atau memori saat menonaktifkan agent.

## Contoh alur sosial media

Commander memberi brief kampanye. CEO menugaskan Social Media Manager menyusun rencana.
Copywriter dan Designer mengerjakan draft independen dalam batas worker. Brand Editor meninjau hasil.
Commander meninjau paket konten. Publisher hanya mengirim lewat adapter dengan akun dan izin spesifik.
Analytics mengumpulkan hasil dari konektor yang terverifikasi. CEO memakai laporan itu sebagai masukan
perbaikan berikutnya. Tidak semua tahap membutuhkan model terkuat atau agent yang selalu hidup.
