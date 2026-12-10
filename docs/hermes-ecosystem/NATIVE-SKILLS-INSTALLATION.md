# Instalasi skill Hermes development

Pilihan A Commander dilaksanakan pada 14 Oktober 2026 melalui SSH LAN dengan host key terpin. Target development: `192.168.1.38` / Tailscale `100.67.150.84`, source Hermes revision `d3b25b52ad1318c526bdb259b600eeca3d5f38e6`. CT105 produksi, layanan gateway, konfigurasi toolset dan kredensial tidak diubah. Tidak ada commit/push/deploy dashboard.

## Hasil dan cakupan

12 adaptasi dipasang di `/root/.hermes/profiles/<nativeProfile>/skills/dats-<skill>/` pada seluruh 15 profil yang sudah diprovision dalam `native-profile-map.json`. Ini katalog panduan yang tersedia per profil, bukan 180 proses/request model. Role/tag selection tetap harus diterapkan dispatcher; helper routing belum dipanggil otomatis backend.

Skill: grill-me, grilling, improve-codebase-architecture, codebase-design, domain-modeling, frontend-design, performance, accessibility, core-web-vitals, web-quality-audit, seo, best-practices. Setiap nama native memakai awalan `dats-`. Body merupakan adaptasi perilaku ringkas; support-only entries bukan keseluruhan panduan upstream.

`security-review` tetap quarantine karena tujuh referensi hilang dan temuan lokal blocked. `web-design-guidelines` tetap quarantine karena notice lisensi standalone belum tersedia. Tidak ada bypass guard, trusted-source override atau pemaksaan promosi.

## Provenance dan perubahan adaptasi

Bundle SHA-256: `75ef6875b45f0b8c56f4934766ac9dcc9e491e0506ed5c63503c20644f8ccef9`.

Installer memverifikasi lock, seluruh byte upstream, receipt mirror, lisensi, dependency closure, body hasil generator, profil allowlist, serta checksum setiap berkas sebelum upload/promosi. Quarantine, mirror dan receipt staging tidak diedit. `installation.json` mencatat body mirror dan body terpasang secara terpisah.

Revisi instalasi V2 mengganti referensi dependency dengan nama native `dats-*` dan memperjelas kalimat budget kumulatif. Scanner pertama menandai frasa “share the remaining context” dalam penjelasan budget sebagai `context_exfil`; [receipt penolakan](evidence/native-skills-scan-v1-rejected.json) tetap tersimpan. Kutipan temuan ditempatkan pada evidence terpisah, bukan di metadata skill yang juga dipindai. Semua larangan dan batas tiga body tetap berlaku. Guard Hermes tidak dimodifikasi; [kontrol negatif](evidence/native-skills-negative-controls.json) membuktikan prompt injection dan transfer konteks masih ditolak.

## Bukti verifikasi

- [Instalasi](evidence/native-skills-install-live.json): 12 hasil scanner `safe` dengan trust `community`, tanpa temuan; 180 penemuan/pemuatan native pada 15 proses profil baru.
- `skills_list()` dan `skill_view(name, preprocess=False)` benar-benar dipanggil dari source Hermes; body serta lokasi pemuatan dibandingkan dengan checksum/rute yang diharapkan. Preprocessing shell tidak dijalankan.
- Seluruh konfigurasi profil dan byte skill lama dibandingkan sebelum/sesudah. Dua nama DATS yang dikarantina tidak ditemukan loader.
- [Replay](evidence/native-skills-install-replay.json): berkas identik dipakai ulang, berkas konflik ditolak sebelum promosi; histori tidak ditimpa.
- [Regresi lokal](evidence/native-skills-local-verification.json): `npm test` exit 0; installer 6 pass/1 skip, bundle 17 pass/1 skip. Fixture symlink dilewati karena izin Windows; pengecekan native tetap dijalankan pada Linux development.

API/CLI toolsets tetap kosong. Canary ini memanggil loader lewat maintenance Python, bukan model melalui API. Ini belum membuktikan model memilih/menggunakan skill, menghasilkan artifact, memakai routing budget otomatis atau menyelesaikan task. Tidak ada klaim performa/token savings atau penerimaan seluruh HEP.

## Menjalankan dan memeriksa ulang

Dari root repository, PowerShell:

```powershell
python -B -X utf8 tests/hermes-skill-install.test.py
python -B -X utf8 tests/hermes-skill-bundle.test.py
python -B -X utf8 scripts/hermes-skill-install.py prepare --plan env/reviewed-skills-plan.json
```

`prepare` menolak overwrite file plan. Transfer hanya script installer dan plan yang ditinjau melalui maintenance SSH terpin; jangan memasukkan key ke command/plan/browser. Di host development yang sama:

```sh
/usr/local/lib/hermes-agent/venv/bin/python -B /path/to/installer.py native --plan /path/to/plan.json
```

Tanpa `--apply`, hanya scan dan preflight. Tambahkan `--apply` untuk promosi yang telah diotorisasi. Source revision/profil/toolset drift, symlink, path di luar allowlist, checksum atau konflik file menghentikan proses. Kegagalan setelah sebagian promosi tidak otomatis menghapus berkas; periksa checksum lalu lanjutkan plan yang sama. Replay memakai kembali hanya direktori dengan file set dan hash yang identik. Receipt host berada di `/root/.hermes/.dats-skill-install/`.

## Recovery dan pekerjaan tersisa

Rollback belum dilatih live. Untuk recovery, gunakan daftar `installed` pada receipt pertama, bukan daftar profil umum. Verifikasi file set dan checksum skill persis sama dengan receipt serta tidak ada symlink/perubahan runtime. Pindahkan hanya direktori baru tersebut ke staging privat di luar `skills/`; hentikan bila ada drift. Pertahankan receipt, konfigurasi, skill lain dan seluruh histori. Jangan menghapus rekursif seluruh `skills/` atau mengganti home profil.

Berikutnya: task canary Grill Me/architecture dengan ledger/artifact, frontend dengan sandbox serta rendered evidence, enforcement routing/budget, rollback rehearsal dan token benchmark. Prasyarat sandbox rootless/image tetap belum tersedia. Instalasi ini tidak menambah izin shell/network/deploy/transaksi atau mengaktifkan backend produksi.
