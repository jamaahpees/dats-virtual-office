# Runbook Perbaikan Tunnel TrueNAS

## Tujuan dan batas kemampuan

Alur mengikuti cara kerja CLI coding: inspeksi bukti, tentukan perubahan, jalankan tindakan terukur, uji hasil, lalu laporkan. Oracle memutuskan; backend memvalidasi dan menjalankan operasi yang sudah dibatasi. Model tidak memperoleh shell production atau credential.

Kemampuan ini khusus `infra_repair` untuk dua container tunnel **existing**:

| Parameter `connector` | Container |
| --- | --- |
| `nas` | `dats-nas-truenas-root-tunnel` |
| `docker` | `dats-docker-trunas-tunnel` |
| `all` | Kedua container di atas |

Perbaikan source umum menggunakan `development_fix` pada workspace terisolasi dari snapshot yang tersedia. Jalur itu belum berarti coding bebas, pengujian production, atau deployment otomatis. Lihat [DEVELOPMENT-FIXER.md](DEVELOPMENT-FIXER.md).

## Menjalankan tugas

1. Kirim tujuan eksplisit, misalnya **“Perbaiki kedua tunnel TrueNAS”**, pada chat CEO. Permintaan cek kondisi saja tetap memakai `application_health`.
2. Tinjau target dan scope dalam **Pekerjaan Hermes**, kemudian klik **Konfirmasi delegasi**. Rencana belum menjalankan operasi. Konfirmasi ini mengizinkan alur otomatis terbatas; tidak diperlukan konfirmasi kedua untuk tindakan yang memenuhi semua guard.
3. Agent menginspeksi identitas container, status, koneksi tunnel, log, dan origin Nextcloud. Oracle menerima bukti terpilih, lalu mengembalikan `start`, `restart`, atau `none`. Backend menolak keputusan yang tidak cocok dengan bukti terbaru.
4. Executor menyimpan operation ID, identitas container, dan checkpoint **sebelum** mengirim mutasi. Hanya `start` pada container berhenti atau `restart` pada container berjalan dengan bukti gangguan koneksi/log yang boleh dikirim. Container sehat tidak dimutasi.
5. Verifikasi ulang memerlukan identitas yang sama, container berjalan, koneksi terdaftar, log terbaca tanpa error terbaru, serta origin Nextcloud sehat. Maksimal tiga pemeriksaan dengan jeda lima detik. Laporan menautkan task ID, keputusan, operasi, dan bukti; keputusan model sendiri tidak membuktikan pemulihan.

Tidak perlu menjadikan health check yang gagal sebagai dependency repair: diagnosis dan verifikasi sudah bagian `infra_repair`.

`originHealthy` selalu memeriksa Nextcloud internal, termasuk pada scope `nas`. Hasil sukses membuktikan konektor dalam scope dan Nextcloud; UI administrasi NAS serta URL publik belum diverifikasi.

## Penghentian dan pemulihan

- **Jeda tugas** menyimpan status dan menghentikan langkah berikutnya. **Lanjutkan tugas** memakai scope persetujuan dan checkpoint semula; tunggu invocation sebelumnya benar-benar berhenti. Tidak ada konfirmasi delegasi berulang untuk resume scope yang sama.
- **Batalkan tugas** menghentikan kelanjutan tugas. Jeda/batal tidak menarik kembali operasi yang sudah terkirim ke host.
- Receipt `sent` atau hasil `unverified` dipulihkan dengan inspeksi. Operasi tidak dikirim ulang secara spekulatif setelah timeout, koneksi putus, atau restart backend.
- Maksimal satu `start` dan satu `restart` per connector per insiden, dengan cooldown sepuluh menit lintas tugas. Batas ini bukan loop retry otomatis. Kegagalan verifikasi, bukti tidak lengkap, identitas berubah, cooldown aktif, atau keputusan di luar scope menghentikan repair ke `awaiting_commander`.
- Eksekusi hanya terjadi per event tugas; tidak ada polling monitoring otomatis.

## Safeguard wajib

SSH hanya melalui target Tailscale terdaftar dengan pin host key. Credential diselesaikan backend dari konfigurasi terlindungi; token, key, raw log, dan isi file secret tidak dikirim ke model, browser, laporan, atau Git. Executor memeriksa image digest, read-only root filesystem/mount, dropped capabilities, serta permission file token.

Tidak ada instalasi/recreation container, penghapusan, perubahan credential/DNS, tindakan pada data, dataset, storage, database, aplikasi Nextcloud, atau SMB. Kebutuhan tersebut memerlukan tugas terpisah dengan scope dan otorisasi yang sesuai. Jangan menghentikan tunnel sehat untuk menguji repair.

## Peta perubahan dan risiko yang dicegah

| File | Peran dan alasan safeguard |
| --- | --- |
| `scripts/office-planner.cjs` | Schema `infra_repair` membatasi target/connector; mencegah shell atau parameter buatan model menjadi operasi. |
| `scripts/hermes-workers.cjs`, `scripts/hermes-worker-ssh.py` | Keputusan Oracle terstruktur dan tools kosong; model memilih aksi terbatas tanpa credential. |
| `scripts/truenas-repair.cjs` | Diagnosis, receipt sebelum dispatch, dan postcondition terbaru; mencegah replay setelah hasil tidak pasti dan klaim sehat tanpa bukti. |
| `scripts/truenas-tunnel-ssh.py` | Argumen Docker tetap, identitas terpin, lock, serta ledger privat; mencegah injeksi, container salah, dan operasi bersamaan/berulang. |
| `scripts/vps-observer-ssh.py`, `scripts/vps-observer.cjs` | Gabungkan stderr log dan deteksi error sebelum redaksi; log gagal dibaca atau mengandung secret tidak boleh menutupi kegagalan. |
| `scripts/office-orchestrator.cjs` | Semua pemeriksaan wajib harus lolos; checkpoint, cooldown lintas tugas, jeda/lanjutkan, dan bukti executor mengendalikan lifecycle. |
| `dist/orchestration.js` | Tombol jeda/lanjutkan/batal dan detail fase membaca snapshot backend; UI tidak menciptakan hasil kerja sendiri. |
| `scripts/check.cjs`, `scripts/test.cjs`, `tests/` | Daftarkan syntax check dan regresi repair, recovery, observer, API, serta UI; uji lokal tidak membuktikan mutasi live. |

## Verifikasi

Jalankan `npm ci`, `node tests/truenas-repair.test.cjs`, lalu `npm test`. Suite executor memerlukan interpreter Python; set `HERMES_PYTHON` bila executable berbeda dari default `python` pada Windows atau `python3` pada Unix. Paramiko diperlukan untuk akses live, bukan mock unit test. State kanonik berada di `logs/office-runtime/state.json`; receipt executor tersimpan privat di host.

Hasil insiden lama berada di [spec insiden](specs/TRUENAS-NEXTCLOUD-TUNNEL.md). Smoke live cukup inspeksi/no-op saat sehat; hostname publik tidak diuji karena jalur operasional wajib Tailscale. Catat hasil aktual terpisah dari kemampuan implementasi dan hasil uji historis.
