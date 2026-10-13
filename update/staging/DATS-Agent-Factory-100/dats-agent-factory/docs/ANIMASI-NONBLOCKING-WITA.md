# Animasi mengikuti task tanpa menahan eksekusi — WITA

Permintaan Commander: karakter boleh idle, working, melapor dan rapat, tetapi aksi visual tidak boleh
menunda task. Seluruh transisi berasal dari event/state tugas. Waktu kantor mengikuti Makassar GMT+8.

## Kontrak utama

Backend task berjalan terpisah dari queue animasi di browser. Tidak ada task yang menunggu karakter
sampai meja, selesai berjalan, selesai rapat atau selesai melapor. Selesainya animasi tidak boleh
memanggil complete/approve/resume/cancel task. Worker tidak menerima callback dari scene.

Status teks, counter dan progress menggunakan snapshot backend kanonik. Gesture boleh tertinggal
sebentar, tetapi UI tidak boleh menyebut agent masih bekerja jika task sudah selesai.
Badge task dan status animasi harus dipisahkan. Misalnya label task sudah selesai sementara karakter
sedang menampilkan gesture pelaporan; laporan sebenarnya sudah tersedia dari backend.

Tidak ada jaminan nol overhead browser: rendering tetap memerlukan CPU/GPU. Modul membatasi kerja
visual dan memisahkan dependensi agar animasi tidak menjadi gate task. Biaya scene Three.js actual
harus diukur saat integrasi browser.

## File yang ditambahkan

- `src/office-animation.js`: modul browser buildless (`window.DatsOfficeAnimation`) dan CommonJS untuk tes.
- `config/animation.json`: queue, durasi, kualitas grafis dan fase waktu.
- `tests/animation.test.cjs`: delapan tes perilaku nonblocking, waktu dan ketahanan visual.

Modul tidak membuat mesh, skeleton, pathfinding atau scene kantor baru. Renderer existing harus
menghubungkan callback dengan animasi karakter. Tidak ada perubahan source DATS live dalam paket ini.

## Pemetaan event normalisasi

| Event UI | Gesture | Status task tetap berasal dari |
|---|---|---|
| task.started | Beralih bekerja / gesture menuju meja | Backend running |
| task.completed | Melapor singkat | Backend completed |
| task.escalated | Melapor/konsultasi CEO | Backend blocked/escalated/running sesuai snapshot |
| task.failed / task.blocked | Meminta perhatian | Backend failed/blocked |
| meeting.started | Gesture rapat | Task/discussion meeting yang benar-benar tercatat |
| agent.idle | Transisi idle | Agent idle pada snapshot backend |

Event ini adalah kontrak normalisasi yang diusulkan, bukan klaim nama event existing sudah tersedia.
Jika aplikasi hanya menyediakan snapshot GET /api/office/state, derive transisi dari snapshot yang
diterima. Gunakan kunci stable berbasis task ID dan revision/status backend; jangan membuat ID acak
setiap polling. Abaikan respons polling lama berdasarkan revision atau urutan request.
Pada load/reconnect awal tampilkan state saat ini; jangan memainkan kembali seluruh histori tugas.

Progress token/log setiap saat tidak perlu menghasilkan gesture baru. Deduplicate/coalesce pada
lapisan normalisasi. Meeting hanya tampil jika ada aktivitas meeting/discussion nyata, bukan event
timer acak yang mengarang pekerjaan.

## Queue yang dibatasi

Default maksimum 80 event pending dan empat gesture bersamaan, satu gesture aktif per agent.
Empat animasi tidak berarti empat worker: queue backend tetap maksimum tiga worker sesuai DATS.
Event lebih tua dari 15 detik dilewati. Event sejenis pada agent yang sama diringkas; kelebihan
queue membuang visual tertua tanpa membuang task, evidence atau log backend.

Durasi awal: working 900 ms, reporting 1800 ms, meeting 1600 ms, idle 600 ms, attention 1000 ms.
Itu panjang gesture transisi, bukan durasi pekerjaan sebenarnya. Pose/loop kerja yang berkelanjutan
mengikuti canonical state, tidak dijadwalkan sebagai ribuan event berulang.
Jika task selesai cepat, gesture working boleh dilewati; completed tidak menunggu animasi awal.
Animasi tidak mengubah jadwal, jumlah worker, dependency, cooldown executor atau approval.

Gunakan loop RAF Three.js existing untuk memanggil `queue.tick(rafTimestamp)`. Tidak perlu loop RAF
kedua. Durasi menggunakan waktu monoton RAF; waktu dinding WITA hanya untuk jam/freshness/suasana.
Budget callback visual default 2 ms per frame; renderer callback harus ringan dan sinkron.
Hindari load GLB, parsing log, network request atau pathfinding mahal dalam callback; preload aset.
Budget hanya bisa diperiksa antarkallback dan tidak bisa menghentikan callback renderer yang lambat.

## Contoh wiring — sesuaikan API scene existing

```javascript
const { AnimationQueue, OfficeClock } = window.DatsOfficeAnimation;
const clock = new OfficeClock();
const visualQueue = new AnimationQueue({
  wallNow: () => clock.now(),
  onFrame: frame => sceneAdapter.drawTaskGesture(frame)
});

// Fungsi sceneAdapter/UI adapter di sini adalah kontrak integrasi, bukan API yang sudah ada.
function applyBackendUpdate(normalized) {
  // Urutan penting: state dan UI kanonik diperbarui dulu.
  stateStore.apply(normalized.snapshot);
  uiAdapter.renderTaskStatus(normalized.snapshot);
  visualQueue.syncStates(normalized.agentStates);
  for (const event of normalized.visualEvents) visualQueue.enqueue(event);
  // Tidak await animasi. Tidak mengubah backend task dari fungsi ini.
}

// Tambahkan ke render loop existing; jangan buat loop paralel baru.
function duringExistingRenderFrame(rafTimestamp) {
  sceneAdapter.applyCanonicalPoses(stateStore.current());
  visualQueue.tick(rafTimestamp);
}

document.addEventListener('visibilitychange', () => {
  visualQueue.setVisible(!document.hidden);
  if (!document.hidden) sceneAdapter.resetTemporaryGestures();
});

const motion = matchMedia('(prefers-reduced-motion: reduce)');
visualQueue.setReducedMotion(motion.matches);
motion.addEventListener('change', event => {
  visualQueue.setReducedMotion(event.matches);
  sceneAdapter.resetTemporaryGestures();
});
```

`normalized.agentStates` berupa array `{agentId, status, taskId}` dengan status visual dasar
`running`, `idle`, atau status backend lain yang ingin ditampilkan. `normalized.visualEvents`
berisi `{id, type, agentId, taskId, at}`; at adalah timestamp asli event backend.
Jangan memasukkan secret, isi prompt, log mentah atau perintah eksekusi ke queue visual.

Sediakan fallback UI jika WebGL mati: task/chat tetap berfungsi. Saat tab hidden, hentikan render
scene dan buang backlog visual. Saat visible, gunakan snapshot terbaru dan canonical poses sebelum
memproses event baru. Callback error dicatat sebagai error visual, bukan error pekerjaan agent.

## Jam Makassar nyata

Semua format tanggal/jam memakai `Intl.DateTimeFormat` dengan `timeZone: 'Asia/Makassar'`.
Jangan menambahkan delapan jam secara manual lalu memformat lagi ke zona Makassar.
Hari/tanggal harus dihitung di zona yang sama, termasuk sesudah tengah malam WITA.

`OfficeClock` default memakai waktu perangkat. Bila respons backend existing menyediakan timestamp
server tepercaya, panggil `clock.sync(serverTime, requestSentAt, responseReceivedAt)` untuk estimasi
offset dengan separuh RTT. Timestamp harus diambil saat respons dibuat. Jika belum ada field ini,
tambahkan melalui perubahan kontrak yang kompatibel; jangan menganggap endpoint sudah menyediakannya.
Sampel lambat di atas 10 detik ditolak; sinkronisasi adalah estimasi, bukan presisi atomik.
Re-sinkronisasi dapat menumpang respons status berkala, tanpa polling ekstra khusus animasi.

Perbarui teks jam sekitar sekali per detik, bukan setiap frame. Tampilkan `WITA · GMT+8` dan sumber
jam (`device` atau `server-estimate`) dalam tooltip diagnostik bila dibutuhkan.

Suasana artistik berdasarkan jam WITA:

| Jam | Suasana |
|---|---|
| 05.00–07.59 | Pagi, cahaya lembut |
| 08.00–16.59 | Siang, pencahayaan kerja |
| 17.00–18.59 | Sore, aksen hangat |
| 19.00–04.59 | Malam, lampu kantor dan aksen futuristik |

Interpolasikan pencahayaan antarfase dengan ringan pada scene existing. Fase tersebut bukan
kalkulasi sunrise/sunset aktual. Jam malam tidak mem-pause worker: aktivitas tetap sesuai task nyata.
Jadwal briefing/event bisnis yang berzona Makassar tetap dikelola scheduler backend, terpisah dari jam visual.

## Acceptance criteria integrasi

1. Task bisa mulai/selesai saat browser ditutup, animasi dimatikan atau WebGL gagal.
2. Banyak event visual tidak menahan dispatch worker, completion atau pembaruan badge.
3. Task cepat tidak menunggu gesture bekerja/melapor selesai.
4. Queue visual bounded, tidak menggandakan event dan tidak memainkan histori lama setelah reconnect.
5. Status UI selalu berasal dari backend; canonical state tidak diubah oleh `onFrame`.
6. Jam WITA dan tanggal tetap benar ketika OS/browser berada di zona lain.
7. Hidden tab, low graphics dan reduced motion tidak mengubah perilaku pekerjaan.
8. Ukur frame time pada scene asli; tes unit bukan bukti FPS, GPU QA atau latensi worker live.
