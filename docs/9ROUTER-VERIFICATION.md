# Hasil Pemasangan Combo 9router

Pada 11 Oktober 2026, empat combo kosong milik Commander pada 9router CT101 diisi lewat satu transaksi SQLite. Transaksi memeriksa ID, timestamp, isi `models=[]`, dan strategi global terlebih dahulu; perubahan lain akan membatalkannya. Total 43 entri dipasang, semuanya ID provider/model yang ada di katalog live. Empat override `fallback` ditambahkan karena strategi global adalah `round-robin`.

| Combo | Entri | Model utama yang menjawab uji teks | Hasil |
| --- | ---: | --- | --- |
| `dashboard-low` | 6 | Gemini 3.8 Flash Control (dari `ag/gemini-3.8-flash-low`) | HTTP sukses, jawaban tepat `OK` |
| `dashboard-medium` | 11 | `cx/gpt-6.1-sol` | HTTP sukses, jawaban tepat `OK` |
| `dashboard-high` | 15 | `cx/gpt-6.1-sol` | HTTP sukses, jawaban tepat `OK` |
| `dashboard-ceo-oracle` | 11 | `cx/gpt-6-astra` | HTTP sukses, jawaban tepat `OK` |

Pembacaan ulang database memastikan urutan keempat combo sama persis dengan [rencana 43 entri](9ROUTER-COMBO-CHANGE.md) dan strategi efektif masing-masing `fallback`. Endpoint `/v1/models` menampilkan 148 ID, termasuk keempat combo, serta semua ID provider yang dipakai. Container 9router berstatus **healthy** dan `/api/health` mengembalikan HTTP 200. Permintaan uji memakai teks sintetis singkat, tanpa tools, melalui rute 9router yang digunakan Hermes CT105.

Uji singkat membuktikan model utama merespons, tetapi tidak menguji pemilihan cadangan saat model utama gagal, penerusan tool calling, think level High/Oracle pada setiap provider, biaya, atau kualitas pada tugas coding nyata. Beberapa cadangan memang berasal dari dokumentasi setelah jalur uji awal gagal; model tersebut dapat menerima permintaan saat fallback mencapai posisinya. Guard Commander dan izin production tetap wajib diterapkan oleh sistem pemanggil.

Rencana rollback tersedia pada [script perubahan](../scripts/apply-router-combos.py) dengan `--rollback`. Script hanya memulihkan empat combo dan override baru bila isinya masih sama dengan rencana; perubahan pihak lain menghentikan rollback.
