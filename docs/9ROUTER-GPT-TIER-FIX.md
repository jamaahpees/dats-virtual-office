# Pemilahan GPT menurut Tier

Catatan historis: daftar ini kemudian dipangkas lagi. [Lihat shortlist GPT terkini](9ROUTER-GPT-SHORTLIST.md).

Pada 11 Oktober 2026, sesuai koreksi Commander, model GPT pada tiga combo CT101 dipilah berdasarkan [peta tier](MODEL-ECOSYSTEMS.md). Low hanya menyimpan Luna (termasuk jalur 5.6 Luna); Medium menyimpan Luna, Sol, Terra, GPT OSS, GPT 5.5 dan Reserve; High menyimpan Sol, Astra, Terra, GPT OSS dan GPT 5.5. Semua varian bernama `review` dihapus dari ketiga combo. Model non-GPT dan urutannya tetap.

| Combo | Total model | GPT sesuai tier | Contoh yang dihapus |
| --- | ---: | ---: | --- |
| `dashboard-low` | 10 | 5 | Astra, Sol, Terra, GPT OSS, varian `review` |
| `dashboard-medium` | 25 | 16 | Astra, Daybreak, varian `review` |
| `dashboard-high` | 24 | 11 | Luna, Reserve, varian `review` |

High telah berubah di luar skrip ini sebelum pemilahan: `cx/gpt-6-astra` reguler, Daybreak, dan Reserve sudah tidak ada. Pemilahan tidak menambahkan kembali model yang sebelumnya dihapus. `cx/gpt-6-astra[1m]` masih ada di High. CEO tidak disentuh. Ketiga combo tetap memakai override `fallback`, dan health endpoint 9router mengembalikan HTTP 200. [Snapshot live setelah pemilahan](../logs/router-combo-tiered.json) memuat urutan lengkap.
