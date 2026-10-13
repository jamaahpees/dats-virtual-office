# DATS Agent Factory — 100 profil siap create

Paket 1 CEO + 99 karyawan spesialis untuk DATS Command Center milik Achmad.
15 ID dari README dipertahankan, ditambah 85 template baru. Ada 20 profil sosial media.
Tanggal: 12 Oktober 2026. Bahasa kerja default: Indonesia.

## Apa yang sudah tersedia

- `config/catalog.json`: 100 template terstruktur, misi, keluaran, preset usulan, capability dan dependency.
- `personas/`: 100 SOUL rinci, berisi identitas, ukuran keberhasilan, watak kerja, disiplin role dan eskalasi.
- `profiles/`: 100 kontrak scope, guard, input/output, budget, routing, event, memory dan evaluasi.
- `config/model-routing.json`: pemetaan empat combo existing 9Router dan kontrak probe kemampuan.
- `config/events.json`: 122 jenis event usulan dan dua contoh jadwal berzona Asia/Makassar.
- `src/office-animation.js`: antrean animasi nonblocking terpisah dari task, jam WITA dan fase suasana kantor.
- `docs/ANIMASI-NONBLOCKING-WITA.md`: kontrak integrasi animasi bekerja/melapor/idle yang tidak menahan worker.
- `docs/PERINTAH-MASJID-DAN-ANIMASI-SALAT.md`: perintah lengkap untuk masjid bergaya Arab di lantai dua kanan, transparansi, aset interior/eksterior, jadwal salat lokasi dan animasi nonblocking. Masih spesifikasi, belum aset/fitur yang terpasang.
- `create_profiles.py`: preview/create profile Hermes pilihan; melewati profile existing dan tidak menjalankan worker.
- `config/policy.json`: contoh batas capability dan preset untuk modul referensi; bukan konfigurasi Hermes native.
- `src/agent-factory.cjs`: modul lifecycle lokal untuk draft, revisi oleh CEO, evaluasi, aktivasi, disable/drain, retire dan kandidat rollback.
- `tests/`: pengujian katalog, lifecycle dan provisioner dengan CLI Hermes tiruan.
- `docs/KATALOG.md`: daftar lengkap karyawan dan hasil pekerjaan masing-masing.
- `docs/CEO-DEVELOPMENT.md`: alur CEO memperbaiki agent yang sudah dibuat.
- `docs/INTEGRASI-DATS.md`: rancangan UI, API, izin, konektor dan migrasi.
- `docs/LANJUTKAN-DI-CODEX.md`: instruksi implementasi pada repository asli.

## Batas kesiapan yang harus dipahami

Paket ini siap membuat **direktori profil dan persona** melalui CLI Hermes yang sudah terpasang.
Paket ini belum terhubung ke server CT105, 9Router, akun sosial media, atau source repository DATS.
Pengguna telah menyiapkan combo `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, dan `dashboard-high` pada 9Router.
Paket menggunakan nama combo tersebut sebagai request model melalui adapter 9Router existing.
Tidak membuat ulang combo atau mengganti model/fallback internalnya. Kredensial, tools dan kemampuan runtime
tetap perlu diverifikasi saat integrasi; tidak ada akses CT105/9Router dari sesi pembuatan paket ini.

Profile tidak sama dengan proses aktif. Memiliki 100 profile tidak berarti menjalankan 100 worker.
Pertahankan maksimum tiga worker global sesuai README. Tambahkan penguncian per profil untuk chat/worker yang menulis state sama.

## 1. Pilih karyawan

Jalankan dari direktori paket setelah ekstraksi:

```bash
python3 create_profiles.py --list
python3 create_profiles.py --division "Sosial Media"
python3 create_profiles.py --ids social-media-manager,social-copywriter,graphic-designer
python3 create_profiles.py --all
```

Semua perintah di atas hanya preview dan tidak memanggil Hermes. Tanpa selector, yang dipilih adalah 85 template baru.

## 2. Create profil di mesin Hermes

Jalankan sebagai OS user pemilik instalasi Hermes, setelah memastikan CLI `hermes` tersedia.
`--hermes-home` harus menunjuk root Hermes yang benar, bukan home milik satu profil anak.

```bash
# Tim sosial media terlebih dahulu
python3 create_profiles.py --division "Sosial Media" --apply --hermes-home "$HOME/.hermes"

# Atau seluruh 100 profil, dengan skip otomatis untuk nama yang sudah ada
python3 create_profiles.py --all --apply --hermes-home "$HOME/.hermes"
```

Pada Windows gunakan `python`, path root absolut milik instalasi Hermes, dan CLI yang tersedia pada environment itu.
Jika CLI berada di tempat khusus, tambahkan `--hermes-bin /path/ke/hermes`.

Skrip memanggil `hermes profile create dats-<id>` satu per satu, lalu mengisi SOUL.md **hanya pada profil yang baru berhasil dibuat**.
SOUL bawaan profil baru disimpan sebagai `SOUL.before-dats.md`. Profil yang sudah ada tidak ditimpa atau dimutakhirkan.
`dats-template.json` dan `dats-role-contract.json` menyimpan metadata integrasi; Hermes tidak otomatis
menganggapnya konfigurasi native. Hanya SOUL yang langsung menjadi identitas profile ketika dimuat Hermes.
Skrip tidak menggunakan `--clone`, sehingga tidak bermaksud menyalin memori atau kredensial dari profil lama.
Perilaku default CLI installed tetap perlu diverifikasi. Jalankan provisioning saat tidak ada proses lain yang membuat profil.

Status keluaran:

| Status | Arti |
|---|---|
| planned | Preview saja |
| skipped-existing | Path profil sudah ada; tidak disentuh |
| created-unverified | Profile dan template ditulis, runtime belum diuji |
| failed | Pembuatan gagal |
| partial | Profile dibuat tetapi template belum lengkap; periksa manual |

Skrip mengembalikan exit code nonzero jika ada `failed` atau `partial`. Tidak menghapus profil yang sudah dibuat saat sebagian batch gagal.
Jika skrip terputus, periksa proses dan lock `.dats-profile-create.lock`; tidak ada penghapusan lock otomatis.

## 3. Hubungkan model dan DATS

1. Cocokkan version/commit Hermes dengan instalasi CT105 dan uji satu profil baru.
2. Integrasikan record ke format `config/agent-profiles.json` existing menggunakan importer yang mempertahankan 15 record lama.
3. Gunakan empat combo existing melalui adapter 9Router. Jangan menyimpan provider key dalam JSON/persona.
4. Atur tools, workspace, sesi dan credential runtime per role melalui adapter backend existing.
5. Verifikasi invocation, kemampuan baca lampiran, output terstruktur serta evidence pada satu task sandbox.
6. Baru tandai agent sebagai runtime-verified dan izinkan menerima task nyata sesuai scope.

Jangan mengganti `config/agent-profiles.json` existing dengan `catalog.json`: kedua schema belum dibandingkan.
Jangan menganggap capability `analyze`, `observe` atau `patch` sebagai nama tool native Hermes.
Template sosial media default bekerja sebagai planner/drafter. Posting, reply, pengambilan data akun, rendering gambar/video dan anggaran iklan memerlukan adapter terpisah.

## 4. Coba lifecycle CEO secara offline

Persyaratan modul referensi: Node.js 22+ dan Python 3.10+. Tidak membutuhkan npm install.

```bash
npm run catalog
npm run demo
npm test
python3 -m unittest discover -s tests -p 'test_*.py'
```

Demo membuat agent sosial media untuk PT Kaliman Karya, mengusulkan revisi, memberi hasil evaluasi **fixture**, mengaktifkan hanya di registry memori, kemudian disable setelah tugas selesai.
Tidak ada panggilan AI, Hermes, SSH, posting, scheduling nyata atau perubahan production dalam demo.

`AgentFactory` adalah referensi dalam memori. Belum ada database, HTTP auth, CSRF, lock lintas proses, durable audit, runtime health atau orkestrasi terdistribusi.
Parameter actor hanya menunjukkan kontrak; backend harus menurunkannya dari identitas tepercaya, bukan menerima string role dari request/model.
Laporan evaluasi fixture pada demo tidak boleh dipakai sebagai bukti kelayakan production.

## 5. Tingkat pekerjaan dan event

| Kelompok | Combo existing | Penugasan |
|---|---|---|
| CEO | dashboard-ceo-oracle | Perencanaan, keputusan lintas divisi, eskalasi |
| Spesialis kompleks | dashboard-high | Coding, review kritis, evaluasi agent, pekerjaan dengan konflik bukti |
| Pekerja standar | dashboard-medium | Analisis dan produksi dengan scope terukur |
| Pekerja ringan | dashboard-low | Ekstraksi, draft singkat dan transformasi yang mudah diperiksa |

Mapping per role adalah usulan baseline, bukan perubahan langsung pada 15 profil existing.
Task kompleks dapat naik tingkat; jangan otomatis turun tingkat saat rute utama gagal.
Selengkapnya: `docs/MODEL-PARAMETER-EVENT.md` dan `docs/MATRIKS-ROUTING-EVENT.md`.
Semua event/schedule default nonaktif. Event hanya membuat proposal task; tidak melewati gate DATS.

## Susunan tim awal yang praktis

Tetap gunakan CEO dan 14 profil existing. Untuk tim sosial media, aktifkan bertahap:
Social Media Manager, Copywriter, Graphic Designer, Brand Editor, Publisher dan Analyst.
Untuk pengembangan agent, siapkan Agent Architect, Agent Coach, Agent Evaluator dan Kurator Prosedur.
Aktifkan spesialis kanal atau proyek tambahan hanya ketika ada task yang sesuai.

## Rujukan teknis

- Sumber kebutuhan: README(1).md yang dilampirkan pengguna, dibaca 12 Oktober 2026.
- [Hermes profiles](https://hermes-agent.nousresearch.com/docs/user-guide/profiles)
- [Hermes SOUL.md](https://hermes-agent.nousresearch.com/docs/guides/use-soul-with-hermes)
- [Hermes configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration)

Dokumentasi upstream ditinjau pada sesi ini; runtime lokal CT105 belum diperiksa.
