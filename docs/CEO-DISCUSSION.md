# CEO Discussion Room

Ruang Diskusi CEO adalah sesi ideasi terpisah dari percakapan operasional. Gunakan untuk membahas improvisasi dashboard, arsitektur, evaluasi risiko, atau rancangan aplikasi baru.

## Batas Perilaku

- Pesan disimpan pada `OfficeCore.s.chats.ceoDiscussion`.
- Konsultasi memakai combo `dashboard-ceo-oracle` melalui endpoint advisory `/api/router/chat`.
- Jawaban Oracle hanya menjadi analisis teks. Sesi ini tidak membuat `request`, `task`, `approval`, deployment, transaksi, atau perubahan server.
- Isi pesan dan jawaban ditampilkan dengan escaping HTML. Credential, private key, dan seed phrase tidak boleh dikirim ke ruang ini.
- Riwayat tersimpan bersama snapshot `dats-office-v2` dan dipulihkan saat halaman dibuka kembali.

## Mengubah Ide Menjadi Pekerjaan

Setelah rancangan matang, salin tujuan yang sudah jelas ke tab `Percakapan`. Di sana CEO Oracle menyusun rencana terstruktur. Commander meninjau parameter, safeguard, dependency, serta worker sebelum delegasi. Ruang Diskusi tetap menjadi arsip keputusan dan tidak menjadi pemicu eksekusi.

## Verifikasi

Perubahan dijaga oleh:

- `tests/office-core.test.cjs` untuk isolasi state dan deduplikasi jawaban.
- `tests/ceo-discussion-ui.test.cjs` untuk endpoint advisory, escaping output, keyboard form, dan bukti tidak ada task/approval production.

Jalankan `npm test` setelah mengubah alur chat, state, atau endpoint router.
