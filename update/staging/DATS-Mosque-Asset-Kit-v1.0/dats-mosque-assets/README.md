# DATS Golden Mosque — Modular Asset Kit

Paket aset 3D nyata untuk masjid lantai 2 sisi kanan dashboard DATS. Model bergaya game/isometrik, dengan batu krem, kubah emas, karpet emerald, dan ornamen geometris Arab. Dibangun ulang secara prosedural berdasarkan referensi pengguna; bukan rekonstruksi fotorealistis gambar.

## Mulai dari sini

1. Ekstrak ZIP.
2. Buka terminal di folder `dats-mosque-assets`.
3. Jalankan `python3 -m http.server 8080`.
4. Buka `http://localhost:8080/preview/` di browser.

Preview menggunakan Three.js r128 yang sudah disertakan. Setelah diekstrak, tidak membutuhkan CDN atau koneksi internet. Membuka HTML melalui `file://` dapat membuat GLB diblokir browser.

## Isi paket

| Lokasi | Kegunaan |
| --- | --- |
| `models/mosque-standard.glb` | Masjid lengkap, material/tekstur tertanam |
| `models/mosque-low.glb` | Masjid lengkap dengan geometri lebih ringan |
| `models/modules/` | 29 jenis komponen GLB yang dapat ditambah/dihapus |
| `materials/` | PNG material dan medallion; SVG medallion untuk edit teks |
| `config/asset-manifest.json` | Daftar komponen, instance, posisi, batas, dan statistik |
| `config/placement-right-wing.json` | Konfigurasi area kanan dan asumsi posisi |
| `config/navigation.json` | 24 titik saf, imam, pintu, sepatu, wudu, jalur tengah |
| `integration/dats-mosque.js` | Loader, transparansi, interior, world anchors, jam WITA |
| `integration/visual-event-queue.js` | Antrean event visual terpisah dari pekerjaan agen |
| `preview/` | Viewer interaktif; `preview/images/` berisi 3 render PNG langsung dari model |
| `source/build_assets.py` | Generator sumber untuk improvisasi/rebuild |
| `docs/AI-INTEGRATION-PROMPT.md` | Perintah siap diberikan ke AI developer |
| `docs/ASSET-CATALOG.csv` | Inventaris dimensi/segitiga setiap komponen |
| `docs/VALIDATION.json` | Hasil pemeriksaan GLB dan integrasi viewer |
| `references/` | Tiga gambar referensi yang disediakan pengguna |

## Ukuran dan posisi

| Parameter | Nilai |
| --- | --- |
| Platform keseluruhan | lebar 68, x = −34 hingga +34; kedalaman sekitar 20 |
| Alokasi sisi kanan | 20 × 16 unit scene |
| Batas aset lokal | x = −9..+9; z = −7,25..+7,25; y = 0..10,144 |
| Tapak aset | 18 × 14,5 unit; margin area 1 unit kiri/kanan dan 0,75 depan/belakang |
| Posisi root usulan | x = +24, z = 0; **y harus diisi elevasi lantai 2 sebenarnya** |
| Batas dunia jika root x=24 | x = 15..33; z = −7,25..7,25 |
| Arah | Y atas; pintu depan +Z; mihrab/arah saf visual −Z |

Posisi x=24 mengasumsikan area kanan berada pada x=14..34. Ini belum diverifikasi terhadap kode scene atau kamera aplikasi. Platform preview berbentuk persegi agar menjadi pengukur ukuran; potongan sudut bagian depan tengah **belum dimodelkan**, karena koordinat poligonnya belum tersedia. Periksa seluruh tapak terhadap polygon platform asli, termasuk potongan sudut. Jangan menganggap empat sudut yang masuk otomatis aman untuk polygon cekung.

Tinggi sekitar 10,144 unit termasuk finial/bulan sabit; cek ruang vertikal lantai 2 sebelum pemasangan. Unit ini mengikuti scene, bukan spesifikasi struktur bangunan. Orientasi −Z hanya arah saf visual; kalibrasikan arah kiblat sesuai orientasi peta jika dashboard menampilkan arah geografis.

## Aset dan gaya

Kubah emas besar berusuk, dua menara, kubah kecil, sabit, portal runcing, jendela kisi bintang, kolom, cornice, lantai, tangga, mihrab geometris tanpa tulisan di tengah, mimbar, sajadah, rehal, rak buku, rak sepatu, bangku, lampu gantung, lentera, palem, tempat wudu, pintu berengsel, panel jam dan jam dekoratif.

Medallion Muhammad ditempatkan di kiri dan Allah di kanan sedikit lebih tinggi, dilihat dari depan masing-masing bidang. Teks menggunakan huruf Arab yang dirender, bukan kaligrafi hasil salinan foto. PNG tertanam digunakan oleh GLB; SVG adalah sumber edit terpisah dan dapat berbeda penataan menurut font perangkat. Jam dekoratif dan panel dinding polos termasuk modul tambahan, tidak semua modul wajib muncul di bangunan utuh.

29 jenis komponen dirangkai menjadi 80 instance. Standard 74.004 segitiga instanced; low 42.924. File GLB masing-masing di bawah 1 MB, tetapi ukuran file bukan ukuran kinerja GPU: uji bersama avatar/scene DATS. Varian low dipilih saat memuat; pergantian otomatis berdasarkan jarak belum disediakan. Shadow, transparansi berlapis, dan jumlah draw call tetap berdampak pada frame rate.

## Memasang pada Three.js r128

Muat `three.min.js`, `GLTFLoader.js`, lalu `integration/dats-mosque.js`, atau gunakan THREE dan GLTFLoader r128 yang sudah dimiliki aplikasi. Jangan memuat dua salinan Three.js. Contoh:

```js
const mosque = await DatsMosqueAssets.mount({
  THREE,
  GLTFLoader: THREE.GLTFLoader,
  scene,
  assetRoot: '/assets/dats-mosque-assets/',
  floor2Y: actualFloor2SurfaceY, // wajib dari scene; jangan tebak
  centerX: 24,
  centerZ: 0,
  yaw: 0,
  quality: 'low',
  validateFootprint: corners => hostPolygonContainsFootprint(corners)
});
mosque.setMode('transparent'); // exterior | transparent | interior
const slots = mosque.getPrayerSlots(); // posisi dan arah dalam world-space
const entry = mosque.worldPoint(mosque.navigation.waypoints.entry);
// Host boleh memanggil sekali/detik, terpisah dari task runner:
const clockTimer = setInterval(() => mosque.updateClock(), 1000);
// Saat scene dilepas:
// clearInterval(clockTimer); mosque.dispose();
```

`hostPolygonContainsFootprint` adalah fungsi milik aplikasi yang perlu dibuat berdasarkan geometri aslinya, bukan fungsi bawaan paket. Untuk cek polygon cekung, periksa juga perpotongan sisi footprint dengan batas polygon dan area lantai kosong.

Material metal membutuhkan pencahayaan/environment yang memadai. Preview menyediakan hemisphere, directional lights, dan environment sederhana. Lantern menggunakan emissive material; GLB tidak membawa sumber cahaya dinamis. Tambahkan sedikit PointLight hanya bila diperlukan host. Mode interior menyembunyikan atap, muka, pintu, dan menara; mode transparan memakai salinan material agar warna karpet/perabot tidak ikut berubah. Transparansi dapat menampilkan artefak sorting; mode interior adalah pilihan lebih ringan untuk melihat saf.

## Event sholat dan pekerjaan agen

- Jam menggunakan `Asia/Makassar` (UTC+8). Jam WITA berbeda fungsi dengan perhitungan jadwal sholat.
- Jadwal sholat harus berasal dari layanan/data yang dipilih pengguna dan lokasi yang benar. Paket tidak menanam jam sholat tetap ataupun jadwal fiktif.
- Terbitkan event visual `prayer.started` / `prayer.ended` dari scheduler host; event berisi `eventId`, `occurredAt` ber-offset/UTC, `prayerName`, dan daftar ID agen yang memang diaktifkan animasinya.
- Gunakan antrean visual sebagai proyeksi event saja. Jangan `await` animasi sebelum memulai/menyelesaikan job Hermes. Jangan mengubah status backend menjadi idle karena avatar sedang sholat.
- Batasi peserta visual ke 24 saf + imam; sisanya tetap bekerja secara normal atau ditampilkan pada batch visual berikutnya. Tidak ada batas jumlah agen backend.
- Waypoint dan saf disediakan sebagai anchor. Pathfinding, avoidance, reservasi saf, rig avatar, wudu, berdiri/rukuk/sujud, dan transisi gerak perlu dihubungkan ke sistem karakter DATS yang sebenarnya. Tidak ada clip karakter dalam paket ini.

## Rebuild dan improvisasi

Gunakan Python 3.12+ dengan `trimesh`, `numpy`, `Pillow`, `networkx`; versi build tercatat di `source/requirements.txt`. Pillow harus mendukung RAQM untuk huruf Arab. Generator menggunakan `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`; sesuaikan `font_path` jika berbeda.

```sh
python3 -m venv .venv
.venv/bin/pip install -r source/requirements.txt
.venv/bin/python source/build_assets.py
```

Ubah `build_library()` untuk bentuk modul, `layout()` untuk penempatan, dan `make_textures()` untuk warna/pola. Rebuild akan menimpa GLB, material, serta konfigurasi hasil generator. Simpan perubahan manual terlebih dahulu. Perbarui katalog/validasi setelah perubahan. `source/validate_glb.cjs` memakai paket npm `gltf-validator` untuk pemeriksaan struktur GLB.

Paket ini belum dipasang pada aplikasi DATS pengguna. Loader dan viewer adalah contoh integrasi yang dapat dipakai; cocokkan dengan lifecycle/render loop/pathfinder aplikasi. Validasi mencakup format 31 GLB, parsing loader r128 dan mode tampilan di Node, serta tiga render EGL yang diperiksa. Viewer belum diuji secara interaktif di browser karena batas lingkungan pengujian; performa pada scene DATS harus diukur saat pemasangan.

Tiga gambar di `preview/images/` merupakan render langsung dari GLB, bukan foto referensi atau mockup. Render ulang opsional memakai `source/render_preview.py`, dengan dependensi tambahan `pyrender==0.1.45`, `PyOpenGL==3.1.10`, dan EGL/OpenGL; instal PyOpenGL 3.1.10 setelah pyrender untuk kompatibilitas runtime modern. Preview Three.js dapat memberi tampilan pencahayaan berbeda dari PNG.

Lihat `LICENSES.md` untuk aset dan dependensi.
