# Verifikasi paket source V4

Diperiksa pada 11 Oktober 2026 dengan Node.js 24.19.0.

- Source dist/ identik dengan commit situs versi 8 yang tercatat di SOURCE-SNAPSHOT.json.
- npm ci berhasil memasang dependency dari package-lock.json pada folder ekspor.
- npm test lulus: syntax/config, 26 aturan/alur core, 11 alur CEO, geometri/rute Three.js, renderer quality profiles dan workflow UI DOM.
- Test DOM sudah memakai path relatif proyek; tidak bergantung pada workspace asal.
- ZIP memiliki satu root dats-office-v4, aset/vendor lokal, source, pengujian, tooling, panduan dan lisensi.
- .git, node_modules, identitas deployment aktif dan state browser tidak masuk ZIP.

Rendering WebGL, responsif/performa GPU dan server development belum diuji dalam browser nyata. Geometri, jalur, state dan interaksi DOM sudah diuji; pemeriksaan tersebut tidak dianggap visual QA. npm run dev tersedia untuk pemeriksaan lokal pada komputer pengguna.

FILES.sha256 adalah checksum snapshot awal ekspor. Perubahan source saat melanjutkan coding akan mengubah checksum file yang diedit.
