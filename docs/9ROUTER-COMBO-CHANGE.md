# Rencana Perubahan Empat Combo 9router

Status: **diterapkan 11 Oktober 2026**. [Laporan hasil dan uji](9ROUTER-VERIFICATION.md). Dokumen ini mempertahankan isi rencana dan state awal sebagai bukti review serta acuan rollback.

Target: 9router production CT101. Empat combo ini sudah dibuat Commander dan masih kosong pada pembacaan awal.

Metode eksekusi yang disiapkan: satu transaksi SQLite `BEGIN IMMEDIATE` pada database 9router; periksa ID, timestamp dan `models=[]` terlebih dahulu, isi hanya empat `combos.models`, lalu merge empat entri `settings.comboStrategies[name].fallbackStrategy="fallback"`. `kind` dan strategi global `round-robin` tetap seperti semula. Bila satu pemeriksaan gagal, transaksi dibatalkan seluruhnya. Tidak perlu restart atau perubahan jaringan.

Perintah yang dijalankan setelah persetujuan Commander: `python -X utf8 scripts/apply-router-combos.py --apply`. Restore bila perlu: `python -X utf8 scripts/apply-router-combos.py --rollback`.

Override fallback wajib karena strategi global saat ini round-robin. Model yang tidak dapat diuji diletakkan setelah kandidat dengan bukti uji awal dan diberi label cadangan dokumentasi; 9router tidak memiliki status nonaktif per model dalam combo. Karena itu jalur belum teruji dapat menerima permintaan jika model sebelumnya gagal. Tidak ada nested combo atau self-reference.

Untuk permintaan teks tanpa kebutuhan kemampuan khusus, urutan model diikuti. Bila request menuntut kemampuan tertentu (misalnya vision/search), 9router dapat mengurutkan kandidat ulang menurut kemampuan sebelum fallback. Ini perilaku router yang harus diuji saat adapter memakai tools.

Target effort hanya metadata untuk adapter pemanggil; 9router combo berisi urutan ID dan tidak menetapkan think level per model. Sol pada High belum diuji dengan high. Tool calling dan tugas nyata juga belum lolos kualifikasi.

Jumlah entri lintas combo: 43; setiap ID terdapat pada katalog live. Seluruh 12 prefix teks dan 17 keluarga utama terwakili di empat combo.

## dashboard-low (6 model)

Target effort untuk pemanggil: `low`. Urutan persis:

1. `ag/gemini-3.8-flash-low` — uji awal.
2. `free/clinepass-glm-5.3-flash` — uji awal.
3. `cx/gpt-6-luna` — uji awal.
4. `cc/claude-haiku-4-5-20251001` — cadangan dokumentasi.
5. `ollama/nemotron-3-nano:30b` — cadangan dokumentasi.
6. `ollama/glm-4.7-flash` — cadangan dokumentasi.

## dashboard-medium (11 model)

Target effort untuk pemanggil: `medium`. Urutan persis:

1. `cx/gpt-6.1-sol` — uji awal.
2. `ag/gemini-3.8-flash-medium` — uji awal.
3. `free/10router-deepseek-v4-flash` — uji awal.
4. `gemini/gemini-3.8-flash` — uji awal.
5. `free/clinepass-glm-5.3-flash` — uji awal.
6. `ollama/gpt-oss:120b` — uji awal.
7. `cc/claude-sonnet-5` — cadangan dokumentasi.
8. `free/clinepass/cline-pass/qwen3.7-plus` — cadangan dokumentasi.
9. `free/clinepass/cline-pass/mimo-v2.5` — cadangan dokumentasi.
10. `sh/elf/solar-pro4` — cadangan dokumentasi.
11. `muse/muse-bridge-glimmer-30b` — cadangan dokumentasi.

## dashboard-high (15 model)

Target effort untuk pemanggil: `high`. Urutan persis:

1. `cx/gpt-6.1-sol` — uji awal.
2. `cx/gpt-6-astra` — uji awal.
3. `ag/gemini-3.8-flash-high` — uji awal.
4. `free/clinepass-glm-5.3-flash` — uji awal.
5. `free/10router-deepseek-v4.1-flash` — uji awal.
6. `atr/Atria-Dawn-Preview` — uji awal.
7. `cc/claude-opus-5` — cadangan dokumentasi.
8. `glm/glm-5.3` — cadangan dokumentasi.
9. `nvidia/moonshotai/kimi-k2.6` — cadangan dokumentasi.
10. `ollama/minimax-m3` — cadangan dokumentasi.
11. `free/clinepass/cline-pass/qwen3.7-max` — cadangan dokumentasi.
12. `free/clinepass/cline-pass/mimo-v2.5-pro` — cadangan dokumentasi.
13. `sh/elf/solar-pro4` — cadangan dokumentasi.
14. `muse/muse-bridge-spark-1.3` — cadangan dokumentasi.
15. `gcli/grok-4.7` — cadangan dokumentasi.

## dashboard-ceo-oracle (11 model)

Target effort untuk pemanggil: `high`. Urutan persis:

1. `cx/gpt-6-astra` — uji awal.
2. `cx/gpt-6.1-sol` — uji awal.
3. `cc/claude-fable-5-1` — cadangan dokumentasi.
4. `glm/glm-5.3` — cadangan dokumentasi.
5. `gcli/grok-4.7` — cadangan dokumentasi.
6. `nvidia/nemotron-3-ultra-550b-a55b` — cadangan dokumentasi.
7. `nvidia/deepseek-ai/deepseek-v4-pro` — cadangan dokumentasi.
8. `nvidia/moonshotai/kimi-k2.6` — cadangan dokumentasi.
9. `muse/muse-bridge-spark-1.3` — cadangan dokumentasi.
10. `free/clinepass/cline-pass/mimo-v2.5-pro` — cadangan dokumentasi.
11. `atr/Atria-Dawn-Preview` — cadangan dokumentasi.

## Verifikasi dan pembatalan

- Sebelum eksekusi ulangi baca empat combo. Bila telah diubah orang lain, batalkan dan siapkan ulang rencana.
- Sesudah transaksi baca kembali keempat model list dan strategi efektif `fallback`; periksa `/v1/models` dan empat permintaan sintetis tanpa tools secara bertahap.
- Bila validasi gagal, `python -X utf8 scripts/apply-router-combos.py --rollback` memulihkan empat `models=[]` dan menghapus hanya empat override baru secara atomik, selama isi combo dan strategi masih cocok dengan rencana. Jangan mengubah combo lain.
- Source daftar: [JSON perubahan](9ROUTER-COMBO-CHANGE.json); [skor dan status uji](ROUTER-REASONING-RESULTS.md).
