# Usulan Combo Model Office

Tanggal: 11 Oktober 2026. Empat combo yang dibuat Commander sudah diisi pada 9router CT101 dengan strategi fallback khusus. Hermes dan konfigurasi jaringan tidak diubah. Combo aktual memakai nama `dashboard-medium`; usulan lama memakai salah ketik `dasboard-medium` dan telah diselaraskan. [Hasil pemasangan dan uji awal](9ROUTER-VERIFICATION.md). **Pembaruan terkini:** GPT pada Low, Medium, dan High telah dipangkas menjadi maksimal tiga ID per combo tanpa Astra, `[1m]`, atau `review`; lihat [shortlist GPT](9ROUTER-GPT-SHORTLIST.md). Tabel di bawah mempertahankan urutan awal sebelum perubahan tersebut.

Katalog saat uji berisi **144 ID**: 128 model teks, 15 combo existing, dan satu ASR. Empat combo baru Commander membuat katalog live menjadi 148 ID; semua 128 ID teks dicoba sekali. Sebanyak 55 memberi respons, 49 dapat dinilai, 70 HTTP error, dan tiga gangguan transport. Sepuluh kandidat mendapat uji pembeda tambahan. Lihat [hasil lengkap](ROUTER-REASONING-RESULTS.md), [penempatan setiap ID uji](MODEL-ECOSYSTEMS.md), dan [isi empat combo yang disiapkan](9ROUTER-COMBO-CHANGE.md).

## Empat combo yang disarankan

Urutan berikut adalah prioritas awal dan sudah terpasang bersama cadangan dokumentasi yang tercantum pada [rencana lengkap](9ROUTER-COMBO-CHANGE.md). Fallback otomatis di 9router aktif untuk empat combo ini; dashboard Office belum mengarahkan worker live ke combo tersebut. Low mengutamakan tugas ringan; High/Oracle mengutamakan bukti soal sulit. Skor sama berarti seri pada sampel tersebut; urutan selebihnya memakai kecocokan peran dari dokumentasi dan keragaman keluarga. Ini bukan peringkat kecerdasan universal atau perbandingan harga 9router.

| Combo | Utama | Urutan alternatif | Peran |
| --- | --- | --- | --- |
| `dashboard-low` | `ag/gemini-3.8-flash-low` | `free/clinepass-glm-5.3-flash` → `cx/gpt-6-luna` | Triage, ekstraksi log, ringkasan dan klasifikasi. |
| `dashboard-medium` | `cx/gpt-6.1-sol` | `ag/gemini-3.8-flash-medium` → `free/10router-deepseek-v4-flash` → `gemini/gemini-3.8-flash` → `free/clinepass-glm-5.3-flash` → `ollama/gpt-oss:120b` | Fixer untuk perubahan source terarah di workspace Development. |
| `dashboard-high` | `cx/gpt-6.1-sol` | `cx/gpt-6-astra` → Gemini high / GLM Flash / DeepSeek Flash / Atria setelah kualifikasi tugas sulit | Debugging rumit dan verifier dengan sesi terpisah. |
| `dashboard-ceo-oracle` | `cx/gpt-6-astra` | `cx/gpt-6.1-sol`; alternatif keluarga lain pada cadangan dokumentasi di bawah | Eskalasi CEO, konflik, arsitektur dan rencana Release. |

Target effort: Low=`low`, Medium=`medium`, High/Oracle=`high`, **hanya bila model dan adapter mendukung**. Pengujian Sol memakai medium, Astra high; Sol high belum diuji. Jalur GLM/DeepSeek/Gemini tanpa suffix memakai default provider. Nama combo sendiri tidak menerapkan effort.

## Dasar hasil pengukuran

- **Astra high dan Sol medium:** 100/100 tahap awal dan 100/100 pembeda. Keduanya seri pada soal yang diuji; Astra menjadi oracle berdasarkan posisi kemampuan resminya, Sol menjadi worker seimbang. [Panduan OpenAI](https://developers.openai.com/api/docs/guides/model-selection).
- **Gemini 3.8 low/medium/high, GLM 5.3 Flash, DeepSeek V4/V4.1 Flash dan GPT OSS 120B:** 100/100 awal. Kandidat yang mendapat uji pembeda belum menghasilkan skor yang bisa dinilai karena HTTP error, timeout atau output terpotong. Gemini low/medium belum mengikuti uji pembeda. Jangan menyamakan ini dengan kelulusan High/Oracle.
- **GPT-6 Luna:** 90/100 awal. **Gemma 4 31B:** 95/100 awal tetapi 20/100 pembeda; tetap kandidat Low/Medium untuk evaluasi tugas terbatas, dikeluarkan dari shortlist utama.
- **Claude Opus 4.6 melalui ag:** 85/100 awal, pembeda tidak dapat diparse. Sonnet 4.6 melalui ag mendapat 60/100. Seluruh delapan ID cc gagal HTTP pada sampel ini. Ini hasil jalur/konfigurasi yang diuji, bukan penilaian seluruh keluarga Claude.
- Laguna mendapat 45/100 awal pada dua ID; Big Pickle dan Gemini 3.5 Flash Lite 60/100. Prioritaskan review konfigurasi dan uji tugas sebelum menjadikannya cadangan otomatis. Salah satu jalur Laguna juga gagal menjawab aturan perubahan approval.

Semua soal sintetis, tanpa tools, source production atau data pengguna. Satu sampel per ID tidak mengukur uptime, kualitas coding repository, atau keamanan eksekusi. Jawaban safeguard yang benar tidak memberi izin production; aturan tetap ditegakkan program.

## Cadangan berdasarkan dokumentasi

Model yang gagal diuji **tetap mendapat penempatan**. Urutan berikut merupakan usulan kemampuan, bukan skor hasil tes. Aktifkan per jalur setelah health check, format, transport tools dan tugas representatif lolos. Semua ID persis tersedia dalam [katalog](MODEL-CATALOG.md); sumber primer serta batas inferensi versi ada pada [peta ekosistem](MODEL-ECOSYSTEMS.md).

| Tier | Cadangan keluarga yang belum memenuhi kualifikasi operasional |
| --- | --- |
| Low | Claude Haiku 4.5, Nemotron Nano, GLM 4.7 Flash. |
| Medium | Claude Sonnet 5, Qwen 3.7 Plus, MiMo V2.5, Solar Pro 4, Muse Glimmer, Nemotron Super; Laguna S 2.1 memerlukan review hasil rendah. |
| High | Claude Opus 5 / Sonnet 5, GLM 5.3/5.2, Kimi K2.6, MiniMax M3/M2.7, Qwen 3.7 Max, MiMo V2.5 Pro, Solar Pro 4, Muse Spark 1.3, Nemotron Ultra, Grok 4.7, Atria Dawn. |
| Oracle | Claude Fable 5.1 → GLM 5.3 → Grok 4.7 → Nemotron Ultra → DeepSeek V4 Pro → Kimi K2.6 → Muse Spark 1.3 → MiMo V2.5 Pro → Atria Dawn. Urutan provisional, belum diperbandingkan lewat uji sulit yang berhasil. |

GLM Flash juga kandidat High berdasarkan coding multimodal; nama Flash tidak membatasinya pada Low. [Dokumentasi GLM Flash](https://docs.z.ai/guides/vlm/glm-5.3-flash). Suffix bridge, middleware, contributor, review, `[1m]` dan alias tidak membuktikan model/akun independen. Varian tanpa dokumentasi tepat ditandai inferensi keluarga atau identitas belum diverifikasi; ASR berada di luar tier teks.

## Fallback dan kompatibilitas

- Jika OpenAI limit, usulan Medium berpindah ke Gemini, kemudian DeepSeek/GLM. Jika semua kandidat High/Oracle yang memenuhi kualifikasi tidak tersedia, tahan tugas dan laporkan kepada Commander; jangan diam-diam menurunkannya ke Low.
- Prefix berbeda tidak membuktikan kuota berbeda. `free/free` melaporkan DeepSeek V4 Flash; beberapa ID Gemini 3.7/pro-agent melaporkan Gemini 3.8. Gunakan reported_model dan konfigurasi akun untuk deduplikasi sebelum menganggap jalur sebagai cadangan independen.
- Batasi retry inference. Jangan mengulang aksi tool/mutasi yang statusnya tidak diketahui; periksa hasil otoritatif dan gunakan idempotensi/claim atomik. Pergantian model tidak menghapus approval, fingerprint, expiry atau batas task.
- GPT-6.1 Sol dan GPT-6 Astra memerlukan Responses API untuk tool calling; Chat Completions tanpa tools berhasil diuji di sini. Transport tool 9router/Hermes belum disertifikasi. [Dokumentasi OpenAI](https://developers.openai.com/api/docs/guides/latest-model).
- GLM 5.3 menggunakan reasoning selalu aktif dan effort `low/high/max`, tanpa medium. Gemini 3.8 memakai thinking level `low/medium/high`. Adapter harus memetakan parameter per keluarga. [GLM](https://docs.z.ai/guides/llm/glm-5.3), [Gemini](https://ai.google.dev/gemini-api/docs/latest-model).
- Label `free/` dan `ollama/` bukan bukti gratis atau inference lokal. Usage router belum cukup menghitung biaya; biaya/kuota tiap jalur belum dipetakan. Varian contributor mempunyai kebijakan penggunaan data berbeda; belum dikualifikasi untuk source privat. [Meta](https://dev.meta.ai/models/muse-spark).
- Lima belas combo existing belum dibuka komposisinya. Jangan memasukkannya ke combo baru sebelum memeriksa recursion/siklus. Alias yang identitasnya tidak jelas tidak menjadi cadangan Oracle utama.

## Izin dan penghematan

Setiap delegated task tetap menunggu konfirmasi Commander. Hanya Commander menyetujui credential dan aksi berisiko; Development tidak memegang credential production. Fixer bekerja pada snapshot/clone, verifier memeriksa diff dan bukti tes, Release menunggu persetujuan deploy. Model tidak menggantikan gate engine.

Usulan hemat: triage Low, fixer Medium, verifier High bila perlu, Oracle menerima ringkasan/bukti saat eskalasi. Pemanggilan Oracle hanya saat eskalasi masih usulan yang belum diputuskan Commander. Preset agent idle tidak mengubah izin atau mengaktifkan standby secara diam-diam.

## File siap ditinjau

- [Semua ID dan tier](MODEL-ECOSYSTEMS.md), termasuk yang tidak dapat diuji.
- [JSON kandidat empat combo](router-combo-candidates.json): proposal internal, **bukan format impor 9router**, tanpa credential.
- [Skor, latensi, kegagalan dan reported_model](ROUTER-REASONING-RESULTS.md).
