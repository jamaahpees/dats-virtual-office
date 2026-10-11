# Shortlist GPT Combo Dashboard

Pada 11 Oktober 2026, Commander meminta maksimal tiga GPT per combo serta mengecualikan Astra karena preferensi penggunaan token. Varian `[1m]` dan `review` juga tidak dimasukkan karena combo campuran tidak menjamin fallback dengan konteks panjang. Model non-GPT dan urutan relatifnya dipertahankan.

| Combo | GPT yang dipertahankan | Total seluruh model |
| --- | --- | ---: |
| `dashboard-low` | `cx/gpt-6-luna`, `cx/gpt-5.6-luna` | 7 |
| `dashboard-medium` | `cx/gpt-6.1-sol`, `cx/gpt-6-luna`, `cx/gpt-6-sol` | 12 |
| `dashboard-high` | `cx/gpt-6.1-sol`, `cx/gpt-6-sol`, `cx/gpt-5.6-sol` | 16 |

Low hanya memiliki dua jalur GPT yang sesuai tier dan telah memberi respons pada uji awal; kandidat Luna lain melalui jalur `free` sebelumnya HTTP 503, sehingga tidak dipertahankan demi memenuhi angka tiga. Ketiga combo tetap memakai override `fallback`, 9router health HTTP 200, dan `dashboard-ceo-oracle` tidak diubah. [Snapshot live lengkap](../logs/router-combo-gpt-shortlist.json).
