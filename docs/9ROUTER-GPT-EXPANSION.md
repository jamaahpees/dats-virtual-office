# Ekspansi GPT pada Combo Dashboard

Catatan historis: daftar di bawah kemudian dipilah menurut tier dan varian `review` dihapus. [Lihat state terkini](9ROUTER-GPT-TIER-FIX.md).

Pada 11 Oktober 2026, sesuai instruksi Commander, seluruh **23 ID yang mengandung `gpt`** dalam katalog model teks live 9router CT101 dimasukkan ke `dashboard-low`, `dashboard-medium`, dan `dashboard-high`. Ini mencakup model `cx`, `gpt-oss`, dan satu jalur `free/fb/openai`. Urutan model lama dipertahankan; ID yang belum ada ditambahkan di belakang untuk disortir atau dihapus kemudian oleh Commander.

| Combo | Jumlah model sekarang | ID GPT di dalam combo |
| --- | ---: | ---: |
| `dashboard-low` | 28 | 23 |
| `dashboard-medium` | 32 | 23 |
| `dashboard-high` | 36 | 23 |

Ketiganya tetap memakai override `fallback`; strategi global 9router tetap `round-robin`. Penambahan ke daftar tidak berarti semua model telah diuji atau dijamin cocok dengan tier. Model baru akan dicoba jika kandidat sebelumnya gagal. [Snapshot lengkap sesudah perubahan](../logs/router-combo-all-gpt.json) mencatat urutan persis.

Perubahan terbatas pada tiga combo tersebut. Saat verifikasi, `dashboard-ceo-oracle` sudah berbeda dari snapshot sebelum pekerjaan ini (9 model, bukan 11); perubahan itu tidak dibuat oleh skrip ekspansi ini. Endpoint `/api/health` mengembalikan HTTP 200 dengan `{"ok":true}`. Tidak ada uji permintaan tiap model baru, sehingga kelayakan model tetap perlu disaring sebelum menjadi fallback penting.
