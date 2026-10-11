# Hasil Uji Reasoning dan Ketersediaan 9router

Mulai: 2026-10-11T03:46:45.040360+00:00. Selesai tahap awal: 2026-10-11T03:57:25.487619+00:00. Semua waktu UTC.

Katalog: 144 ID. Percobaan tahap awal: 128. Respons HTTP sukses: 55; dapat dinilai: 49; HTTP error: 70; gangguan transport: 3.

Uji pembeda: 10 percobaan; 3 dapat dinilai. Mulai: 2026-10-11T03:58:31.902983+00:00; selesai: 2026-10-11T04:03:04.081464+00:00. Total permintaan kedua tahap: 138.

## Metode dan batas hasil

- Tahap awal: satu permintaan berisi 10 soal sintetis per ID teks, dua koneksi bersamaan, tanpa retry otomatis. Jawaban dibandingkan program dengan jawaban pasti; bobot tercantum dalam JSON hasil.
- Uji pembeda: satu permintaan tambahan berisi delapan soal lebih sulit untuk finalis terpilih. Jawaban numerik/kode diperiksa secara lokal; prompt ada pada fixture dan solver pembanding terpisah tersedia di scripts/verify-router-fixture.py. Pilihan protokol concurrency direview, bukan dihitung sebagai benchmark eksekusi.
- Sepuluh finalis dipilih untuk mencakup keluarga yang merespons serta dua kandidat utama OpenAI; bukan sepuluh ID terbaik dari peringkat penuh. Sebagian besar model dengan skor awal 100 belum mengikuti uji pembeda.
- Batas output yang diminta: 2.048 token tahap awal dan 4.096 token uji pembeda. Ini parameter request, bukan bukti router/upstream membatasi seluruh reasoning atau pemakaian. Timeout socket 45 detik tahap awal dan 90 detik uji pembeda; bukan deadline absolut jika upstream terus mengirim data.
- Skor adalah hasil satu sampel pada konfigurasi yang dicatat, bukan peringkat kecerdasan universal, uptime, kemampuan coding agent, dukungan tools, atau jaminan keselamatan. Tugas sulit/soal berbeda dapat mengubah urutan. Tidak ada tool atau eksekusi production oleh model.
- HTTP 503/429, timeout, dan keluaran yang tidak dapat diparse tidak diberi skor reasoning nol. Statusnya belum terukur. Kegagalan format merupakan kendala jalur/konfigurasi pada permintaan ini.
- Reasoning cx: Astra high, Luna low, lainnya medium; jalur lainnya memakai konfigurasi/default provider atau varian ID. Jadi perbandingan menilai konfigurasi yang disajikan router, bukan effort identik antar-model.
- Model ID serta reported_model berasal dari router; tidak membuktikan identitas upstream secara independen. Beberapa alias melaporkan model yang sama. Prefix berbeda juga belum membuktikan akun/kuota yang berbeda.
- Statistik token adalah usage yang dilaporkan router. Reasoning tokens dan total_tokens tidak selalu mempunyai konvensi yang sama antar-jalur; angka tersebut tidak cukup untuk menghitung tagihan.
- Lima belas combo lama dan satu model ASR dikecualikan dari uji reasoning teks. Combo lama tetap tercatat, tetapi komposisinya belum dipetakan. Jangan memasukkannya ke combo baru tanpa pemeriksaan siklus.

## Ringkasan per jalur ekosistem

| Prefix | Dicoba | Dinilai | HTTP error | Transport/format/lain |
| --- | ---: | ---: | ---: | ---: |
| glm | 7 | 0 | 7 | 0 |
| cc | 8 | 0 | 8 | 0 |
| cx | 21 | 20 | 1 | 0 |
| ollama | 12 | 2 | 7 | 3 |
| ag | 20 | 12 | 4 | 4 |
| free | 29 | 8 | 21 | 0 |
| nvidia | 7 | 0 | 7 | 0 |
| sh | 6 | 0 | 6 | 0 |
| atr | 1 | 1 | 0 | 0 |
| gcli | 1 | 0 | 0 | 1 |
| muse | 8 | 0 | 8 | 0 |
| gemini | 8 | 6 | 1 | 1 |

## Finalis: uji pembeda

Urut berdasarkan skor pembeda menurun, lalu skor awal. Latensi hanya pemecah seri operasional, bukan bukti kemampuan reasoning lebih tinggi. Model dengan skor sama tetap seri kualitas.

| ID | Awal | Pembeda | Detik pembeda | Model dilaporkan |
| --- | ---: | --- | ---: | --- |
| `cx/gpt-6.1-sol` | 100 | 100/100 | 69.307 | `gpt-6.1-sol` |
| `cx/gpt-6-astra` | 100 | 100/100 | 78.03 | `gpt-6-astra` |
| `ollama/gemma4:31b` | 95 | 20/100 | 2.5 | `gemma4:31b` |
| `ollama/gpt-oss:120b` | 100 | invalid_json / length | 15.151 | `gpt-oss:120b` |
| `gemini/gemini-3.8-flash` | 100 | invalid_json / max_tokens | 31.505 | `gemini-3.8-flash` |
| `free/10router-deepseek-v4.1-flash` | 100 | HTTP 503 | 48.931 | `—` |
| `free/clinepass-glm-5.3-flash` | 100 | HTTP 503 | 67.006 | `—` |
| `atr/Atria-Dawn-Preview` | 100 | transport_error | 91.368 | `—` |
| `ag/gemini-3.8-flash-high` | 100 | transport_error | 91.449 | `—` |
| `ag/claude-opus-4-6-thinking` | 85 | invalid_json / stop | 12.33 | `claude-opus-4-6-thinking` |

## Semua ID yang diuji

Urutan tahap awal: skor menurun, kemudian detik respons. Uji pembeda tidak dijalankan pada seluruh ID; skor kosong tidak boleh dianggap lebih rendah dari finalis.

| ID | Hasil awal | Pembeda | Detik awal | Model dilaporkan |
| --- | --- | --- | ---: | --- |
| `ag/gemini-3.8-flash-low` | 100/100 | — | 4.795 | `gemini-3.8-flash-n` |
| `cx/gpt-6-sol[1m]` | 100/100 | — | 6.357 | `gpt-6-sol` |
| `ag/gemini-3-flash` | 100/100 | — | 6.753 | `gemini-3-flash` |
| `cx/gpt-6-sol` | 100/100 | — | 6.772 | `gpt-6-sol` |
| `ollama/gpt-oss:120b` | 100/100 | invalid_json / length | 6.976 | `gpt-oss:120b` |
| `cx/gpt-6.1-sol` | 100/100 | 100/100 | 7.278 | `gpt-6.1-sol` |
| `cx/gpt-6-astra` | 100/100 | 100/100 | 7.551 | `gpt-6-astra` |
| `cx/gpt-5.5` | 100/100 | — | 7.569 | `gpt-5.5` |
| `cx/gpt-5.6-sol-review` | 100/100 | — | 7.97 | `gpt-5.6-sol-review` |
| `cx/gpt-5.6-sol[1m]` | 100/100 | — | 8.113 | `gpt-5.6-sol` |
| `ag/gemini-3.1-pro-low` | 100/100 | — | 8.412 | `gemini-3.8-flash-n` |
| `ag/gemini-3.6-flash-high` | 100/100 | — | 8.76 | `gemini-3.6-flash-tiered` |
| `gemini/gemini-3.8-flash` | 100/100 | invalid_json / max_tokens | 8.813 | `gemini-3.8-flash` |
| `gemini/gemini-3.7-flash` | 100/100 | — | 8.848 | `gemini-3.8-flash` |
| `cx/gpt-6-astra[1m]` | 100/100 | — | 9.757 | `gpt-6-astra` |
| `gemini/gemini-3-flash-preview` | 100/100 | — | 10.176 | `gemini-3-flash-preview` |
| `ag/gemini-pro-agent` | 100/100 | — | 10.26 | `gemini-3.8-flash-n` |
| `cx/gpt-5.6-sol` | 100/100 | — | 10.304 | `gpt-5.6-sol` |
| `cx/gpt-5.6-terra` | 100/100 | — | 10.431 | `gpt-5.6-terra` |
| `free/10router-deepseek-v4-flash` | 100/100 | — | 10.998 | `deepseek/deepseek-v4-flash-0731` |
| `free/10router-deepseek-v4.1-flash` | 100/100 | HTTP 503 | 11.522 | `deepseek/deepseek-v4.1-flash` |
| `cx/gpt-5.5-review` | 100/100 | — | 11.656 | `gpt-5.5-review` |
| `gemini/gemini-3.6-flash` | 100/100 | — | 11.935 | `gemini-3.6-flash` |
| `cx/codex-auto-review` | 100/100 | — | 11.995 | `codex-auto-review` |
| `free/clinepass-glm-5.3-flash` | 100/100 | HTTP 503 | 12.961 | `z-ai/glm-5.3-flash` |
| `free/clinepass/z-ai/glm-5.3-flash` | 100/100 | — | 13.258 | `z-ai/glm-5.3-flash` |
| `ag/gemini-3.8-flash-medium` | 100/100 | — | 13.493 | `gemini-3.8-flash-n` |
| `free/free` | 100/100 | — | 13.735 | `deepseek/deepseek-v4-flash-0731` |
| `ag/gemini-3.6-flash-medium` | 100/100 | — | 14.176 | `gemini-3.6-flash-tiered` |
| `ag/gpt-oss-120b-medium` | 100/100 | — | 15.801 | `gpt-oss-120b-medium` |
| `ag/gemini-3.8-flash-high` | 100/100 | transport_error | 21.434 | `gemini-3.8-flash-n` |
| `atr/Atria-Dawn-Preview` | 100/100 | transport_error | 40.917 | `Atria-Dawn-Preview` |
| `ollama/gemma4:31b` | 95/100 | 20/100 | 3.092 | `gemma4:31b` |
| `cx/gpt-reserve` | 90/100 | — | 5.939 | `gpt-reserve` |
| `cx/gpt-5.6-luna` | 90/100 | — | 6.171 | `gpt-5.6-luna` |
| `cx/gpt-6-luna[1m]` | 90/100 | — | 6.533 | `gpt-6-luna` |
| `cx/gpt-5.6-luna[1m]` | 90/100 | — | 7.214 | `gpt-5.6-luna` |
| `cx/gpt-6-luna` | 90/100 | — | 7.425 | `gpt-6-luna` |
| `cx/gpt-5.6-terra[1m]` | 90/100 | — | 8.775 | `gpt-5.6-terra` |
| `cx/gpt-5.6-luna-review` | 90/100 | — | 12.401 | `gpt-5.6-luna-review` |
| `cx/gpt-5.6-terra-review` | 90/100 | — | 15.774 | `gpt-5.6-terra-review` |
| `ag/gemini-3.6-flash-low` | 85/100 | — | 5.173 | `gemini-3.6-flash-tiered` |
| `gemini/gemini-3.1-flash-lite-preview` | 85/100 | — | 5.582 | `gemini-3.1-flash-lite` |
| `ag/claude-opus-4-6-thinking` | 85/100 | invalid_json / stop | 6.246 | `claude-opus-4-6-thinking` |
| `gemini/gemini-3.5-flash-lite` | 60/100 | — | 3.967 | `gemini-3.5-flash-lite` |
| `ag/claude-sonnet-4-6` | 60/100 | — | 5.934 | `claude-sonnet-4-6` |
| `free/router10-oc-big-pickle` | 60/100 | — | 7.263 | `big-pickle` |
| `free/clinepass/poolside/laguna-s-2.1:free` | 45/100 | — | 3.973 | `poolside/laguna-s-2.1:free` |
| `free/clinepass-laguna-s-2.1.free` | 45/100 | — | 6.168 | `poolside/laguna-s-2.1:free` |
| `ag/gemini-3.5-flash-extra-low` | invalid_json / stop | — | 1.529 | `gemini` |
| `cx/gpt-daybreak-blue-latest` | HTTP 503 | — | 1.608 | `—` |
| `nvidia/minimaxai/minimax-m3` | HTTP 503 | — | 1.777 | `—` |
| `nvidia/deepseek-ai/deepseek-v4-flash` | HTTP 503 | — | 1.783 | `—` |
| `nvidia/z-ai/glm-5.2` | HTTP 503 | — | 1.793 | `—` |
| `glm/glm-5` | HTTP 503 | — | 1.811 | `—` |
| `muse/muse-bridge-spark-1.2-contributor` | HTTP 503 | — | 1.845 | `—` |
| `muse/muse-bridge-spark-1.3-contributor-free` | HTTP 503 | — | 1.918 | `—` |
| `gemini/gemini-3.1-pro-preview` | HTTP 503 | — | 2.01 | `—` |
| `nvidia/nemotron-3-ultra-550b-a55b` | HTTP 503 | — | 2.048 | `—` |
| `glm/glm-5.1` | HTTP 503 | — | 2.084 | `—` |
| `ag/gemini-3-flash-agent` | invalid_json / stop | — | 2.129 | `gemini` |
| `muse/muse-middleware` | HTTP 503 | — | 2.169 | `—` |
| `nvidia/minimaxai/minimax-m2.7` | HTTP 503 | — | 2.177 | `—` |
| `muse/muse-bridge-glimmer-30b` | HTTP 503 | — | 2.193 | `—` |
| `ag/gemini-3.5-flash-low` | invalid_json / stop | — | 2.205 | `gemini` |
| `muse/muse-bridge-spark-1.2-contributor-free` | HTTP 503 | — | 2.243 | `—` |
| `glm/glm-4.7` | HTTP 503 | — | 2.32 | `—` |
| `glm/glm-5.3-flash` | HTTP 503 | — | 2.33 | `—` |
| `nvidia/moonshotai/kimi-k2.6` | HTTP 503 | — | 2.386 | `—` |
| `glm/glm-4.6v` | HTTP 503 | — | 2.39 | `—` |
| `muse/muse-bridge-spark-1.3-contributor` | HTTP 503 | — | 2.454 | `—` |
| `glm/glm-5.2` | HTTP 503 | — | 2.573 | `—` |
| `muse/muse-bridge-spark-1.3` | HTTP 503 | — | 2.837 | `—` |
| `glm/glm-5.3` | HTTP 503 | — | 2.853 | `—` |
| `muse/muse-bridge-spark-1.2` | HTTP 503 | — | 2.872 | `—` |
| `nvidia/deepseek-ai/deepseek-v4-pro` | HTTP 503 | — | 4.253 | `—` |
| `ag/gemini-3.7-flash-medium` | HTTP 503 | — | 5.848 | `—` |
| `cc/claude-sonnet-4-6` | HTTP 503 | — | 6.048 | `—` |
| `ag/gemini-3.7-flash-high` | HTTP 503 | — | 6.193 | `—` |
| `cc/claude-fable-5-1` | HTTP 503 | — | 6.329 | `—` |
| `cc/claude-opus-4-8` | HTTP 503 | — | 6.556 | `—` |
| `cc/claude-opus-5` | HTTP 503 | — | 6.721 | `—` |
| `cc/claude-opus-4-7` | HTTP 503 | — | 6.751 | `—` |
| `free/fb/anthropic/claude-fable-5` | HTTP 503 | — | 7.022 | `—` |
| `cc/claude-haiku-4-5-20251001` | HTTP 503 | — | 7.247 | `—` |
| `free/fb/z-ai/glm-5.3-flash` | HTTP 503 | — | 7.251 | `—` |
| `cc/claude-fable-5` | HTTP 503 | — | 7.295 | `—` |
| `ag/gemini-3.7-flash-low` | HTTP 503 | — | 7.299 | `—` |
| `free/clinepass/cline-pass/kimi-k2.7-code` | HTTP 503 | — | 7.712 | `—` |
| `free/clinepass/cline-free/solar-pro4` | HTTP 503 | — | 7.714 | `—` |
| `cc/claude-sonnet-5` | HTTP 503 | — | 7.728 | `—` |
| `free/fb/deepseek/deepseek-v4-flash` | HTTP 503 | — | 7.736 | `—` |
| `free/clinepass/cline-pass/glm-5.2` | HTTP 503 | — | 7.862 | `—` |
| `free/clinepass/cline-pass/kimi-k2.6` | HTTP 503 | — | 8.109 | `—` |
| `free/fb/meta/muse-spark-1.2-contributor` | HTTP 503 | — | 8.158 | `—` |
| `free/fb/upstage/solar-pro4` | HTTP 503 | — | 8.233 | `—` |
| `free/clinepass/cline-pass/deepseek-v4-flash` | HTTP 503 | — | 8.32 | `—` |
| `free/clinepass-cline-free-solar-pro4` | HTTP 503 | — | 8.34 | `—` |
| `ollama/nemotron-3-nano:30b` | invalid_json / length | — | 8.392 | `nemotron-3-nano:30b` |
| `free/fb/mimo/mimo-v2.5` | HTTP 503 | — | 8.437 | `—` |
| `free/fb/openai/gpt-5.6-luna` | HTTP 503 | — | 8.53 | `—` |
| `sh/elf/muse-spark-1.3-contributor` | HTTP 503 | — | 10.508 | `—` |
| `free/clinepass/cline-pass/qwen3.7-plus` | HTTP 503 | — | 10.649 | `—` |
| `sh/elf/claude-opus-4-8-mt` | HTTP 503 | — | 10.822 | `—` |
| `free/clinepass/cline-pass/qwen3.7-max` | HTTP 503 | — | 11.221 | `—` |
| `free/clinepass/cline-pass/mimo-v2.5` | HTTP 503 | — | 11.228 | `—` |
| `free/clinepass/cline-pass/mimo-v2.5-pro` | HTTP 503 | — | 11.295 | `—` |
| `ag/gemini-3.5-flash-high` | HTTP 503 | — | 11.307 | `—` |
| `sh/elf/solar-pro4` | HTTP 503 | — | 11.334 | `—` |
| `free/clinepass/cline-pass/deepseek-v4-pro` | HTTP 503 | — | 11.371 | `—` |
| `sh/elf/laguna-s-2.1` | HTTP 503 | — | 11.674 | `—` |
| `sh/elf/claude-opus-4-7-mt` | HTTP 503 | — | 11.75 | `—` |
| `free/clinepass/cline-pass/minimax-m3` | HTTP 503 | — | 11.874 | `—` |
| `ollama/deepseek-v4-flash:cloud` | HTTP 503 | — | 11.899 | `—` |
| `ollama/qwen3.5` | HTTP 503 | — | 12.183 | `—` |
| `ollama/kimi-k2.5` | HTTP 503 | — | 12.881 | `—` |
| `sh/elf/claude-opus-4-6-mt` | HTTP 503 | — | 13.745 | `—` |
| `ollama/glm-4.7-flash` | HTTP 503 | — | 14.149 | `—` |
| `ollama/minimax-m3:cloud` | HTTP 503 | — | 15.091 | `—` |
| `ollama/nemotron-3-super` | invalid_json / length | — | 15.926 | `nemotron-3-super` |
| `ollama/minimax-m3` | HTTP 503 | — | 16.66 | `—` |
| `ollama/glm-5` | HTTP 503 | — | 19.907 | `—` |
| `free/clinepass/deepseek/deepseek-v4-flash` | HTTP 503 | — | 20.52 | `—` |
| `free/clinepass/deepseek/deepseek-v4.1-flash` | HTTP 503 | — | 25.819 | `—` |
| `ollama/nemotron-3-ultra` | invalid_json / length | — | 33.498 | `nemotron-3-ultra` |
| `gcli/grok-4.7` | transport_error | — | 45.971 | `—` |
| `gemini/gemma-4-31b-it` | transport_error | — | 46.0 | `—` |
| `ag/gemini-3.8-flash` | transport_error | — | 46.25 | `—` |

## ID yang dikecualikan

- `9router`: combo belum dipetakan.
- `openclaw9`: combo belum dipetakan.
- `smart-agent9`: combo belum dipetakan.
- `claude9-opus-5`: combo belum dipetakan.
- `claude9-haiku-4-5`: combo belum dipetakan.
- `claude9-sonnet-5`: combo belum dipetakan.
- `noc-server`: combo belum dipetakan.
- `hermes-aftershock`: combo belum dipetakan.
- `naration-model`: combo belum dipetakan.
- `muse-spark-1.2`: combo belum dipetakan.
- `muse-bridge`: combo belum dipetakan.
- `muse-spark`: combo belum dipetakan.
- `muse`: combo belum dipetakan.
- `muse-middleware`: combo belum dipetakan.
- `middleware-muse`: combo belum dipetakan.
- `nvidia/parakeet-ctc-1.1b-asr`: ASR, bukan reasoning teks.

## Artefak dan reproduksi

- [Data hasil terstruktur](router-model-evaluation.json), tanpa credential dan tanpa jawaban bebas model.
- [Runner evaluasi](../scripts/evaluate-router-models.py), [fixture pembeda](../scripts/router-hard-v1.json), dan [generator laporan](../scripts/report-router-evaluation.py).
- Verifikasi jawaban tanpa inference: `python scripts/verify-router-fixture.py`. Regenerasi laporan: `python scripts/report-router-evaluation.py` (memerlukan logs lokal).
- Runner menggunakan dokumen SSH eksternal, pin host CT105, dan credential provider yang tetap di CT105. Laporan mentah lokal berada dalam logs/ yang diabaikan Git.
- Menjalankan ulang runner mengonsumsi kuota inference. Tidak dijalankan otomatis oleh npm test.

Usage yang dilaporkan (bukan tagihan):

```json
{
  "awal": {
    "calls": 128,
    "reported_total_tokens": 165264,
    "reported_prompt_tokens": 139130,
    "reported_completion_tokens": 26134
  },
  "pembeda": {
    "calls": 10,
    "reported_total_tokens": 27952,
    "reported_prompt_tokens": 18430,
    "reported_completion_tokens": 9522
  }
}
```
