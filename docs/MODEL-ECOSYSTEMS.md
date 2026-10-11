# Peta Semua Ekosistem dan Tier Model

Tanggal: 11 Oktober 2026. Seluruh 144 ID katalog dipetakan sekali, termasuk alias dan model khusus. Ini usulan penempatan, bukan konfigurasi yang diaktifkan.

## Cara membaca

- Low: ekstraksi, klasifikasi dan ringkasan. Medium: coding terarah dan diagnosis. High: debugging/review sulit. Oracle: keputusan arsitektur, konflik dan eskalasi CEO.
- Tier target adalah penilaian kecocokan tugas dari kemampuan dasar dan hasil lokal. Tier tambahan bersyarat: effort, tools, format dan tugas representatif harus lolos kualifikasi. Model berstatus HTTP error/timeout tetap mendapat tier dari dokumentasi; tidak dianggap mendapat skor nol.
- passed_two_synthetic_suites hanya berarti dua sampel sintetis lolos; basic_only hanya uji awal. unqualified_route berarti jalur belum memberi jawaban yang bisa dinilai. needs_quality_review dikeluarkan dari shortlist utama karena hasil lokal kurang memadai.
- basic_only_hard_unmeasured: uji awal dapat dinilai, pembeda gagal/terpotong. unmapped: combo belum dibuka. outside_text_tiers: model audio. Status ini menggambarkan sampel yang diperiksa, bukan kesehatan jalur saat ini.
- placement_basis membedakan measured_and_documentation, documentation_only, measured_only dan provisional_identity_unverified. Sumber keluarga tidak membuktikan setiap versi, suffix, alias atau upstream router identik. Varian tanpa sumber tepat tetap provisional.
- Semua worker live, tool calling, biaya dan fallback otomatis masih perlu kualifikasi tersendiri. Keempat combo belum dibuat/diubah pada router.

## Dasar penempatan per keluarga

| Keluarga | Dasar kemampuan dan batas penempatan | Sumber primer |
| --- | --- | --- |
| OpenAI | Luna untuk tugas ringan; Sol untuk coding/reasoning; Astra untuk keputusan sulit. Versi lama memakai inferensi keluarga, bukan ekuivalensi kualitas. | [Dokumentasi](https://developers.openai.com/api/docs/guides/model-selection) |
| GPT OSS | Model open-weight reasoning; target Medium, High perlu pembuktian terpisah. | [Dokumentasi](https://developers.openai.com/api/docs/models/gpt-oss-120b) |
| Claude | Haiku ringan, Sonnet coding seimbang, Opus tugas sulit, Fable reasoning paling menuntut. ID lama tidak disamakan dengan versi terbaru. | [Dokumentasi](https://platform.claude.com/docs/en/models/overview) |
| Gemini | Gemini 3.8 Flash mendukung low/medium/high; versi lama dan alias agent ditempatkan sementara menurut keluarga. | [Dokumentasi](https://ai.google.dev/gemini-api/docs/latest-model) |
| Gemma | Gemma 4 31B mendukung reasoning/coding; target Low/Medium, bukan Oracle berdasarkan ukuran saja. | [Dokumentasi](https://ai.google.dev/gemma/docs/core) |
| GLM | GLM-5.3 ditujukan untuk engineering kompleks; versi 5.x lama merupakan kandidat High yang perlu verifikasi tersendiri. | [Dokumentasi](https://docs.z.ai/guides/llm/glm-5.3) |
| GLM Flash | GLM-5.3 Flash mendukung coding multimodal; target Medium/High. Nama Flash bukan berarti hanya model ringan. | [Dokumentasi](https://docs.z.ai/guides/vlm/glm-5.3-flash) |
| DeepSeek | V4 Pro kandidat High/Oracle; Flash kandidat Medium/High. Placement adalah usulan, bukan hasil benchmark vendor yang dibandingkan langsung. | [Dokumentasi](https://api-docs.deepseek.com/quick_start/pricing/) |
| Kimi | K2.6 ditujukan untuk coding panjang. K2.5 dan ID K2.7-code memakai inferensi keluarga; versi/varian tersebut belum diverifikasi dari sumber ini. | [Dokumentasi](https://forum.moonshot.ai/t/meet-kimi-k2-6-advancing-open-source-coding/369) |
| MiniMax | M3 ditujukan untuk coding, agent dan konteks panjang; kandidat High. M2.7 ditempatkan Medium/High berdasarkan keluarga. | [Dokumentasi](https://www.minimax.io/blog/minimax-m3) |
| Qwen | 3.7 Max untuk engineering sulit, Plus untuk workflow umum. ID qwen3.5 tanpa ukuran/checkpoint belum dapat dipastikan kapasitasnya. | [Dokumentasi](https://qwen.ai/blog?id=qwen3.7&locale=en) |
| Nemotron | Nano efisien, Super untuk agent kolaboratif, Ultra untuk reasoning lebih sulit; berturut-turut Low, Medium, High/Oracle. | [Dokumentasi](https://research.nvidia.com/labs/nemotron/Nemotron-3/) |
| Grok | Grok 4.7 mendukung coding/agent dan effort low/medium/high/xhigh; kandidat High/Oracle. | [Dokumentasi](https://docs.x.ai/developers/grok-4-7) |
| Muse Spark | Spark 1.3 ditujukan untuk coding dan agent kompleks; kandidat High/Oracle. 1.2 serta label bridge/contributor perlu verifikasi pemetaan upstream. | [Dokumentasi](https://dev.meta.ai/models/muse-spark) |
| Muse Glimmer | Glimmer adalah model agent yang lebih ringan; kandidat Medium. Jalur router tidak membuktikan eksekusi lokal. | [Dokumentasi](https://research.meta.ai/blog/introducing-muse-glimmer-open-agentic-model) |
| MiMo | V2.5 Pro untuk engineering/agent panjang: High/Oracle. Varian non-Pro ditempatkan Medium/High secara inferensi keluarga. | [Dokumentasi](https://huggingface.co/XiaomiMiMo/MiMo-V2.5-Pro) |
| Solar | Solar Pro 4 ditujukan untuk workflow agent, dokumen dan reasoning; kandidat Medium/High. | [Dokumentasi](https://www.upstage.ai/blog/en/solar-pro-4) |
| Laguna | Laguna S 2.1 ditujukan untuk coding agent; target Medium/High. Hasil jalur saat ini membatasi rekomendasi operasional. | [Dokumentasi](https://www.poolside.ai/models) |
| Atria | Preview agent untuk riset/engineering multilangkah; kandidat High/Oracle dengan kualifikasi tambahan. | [Dokumentasi](https://huggingface.co/internlm/Atria-Dawn-Preview) |
| Unknown | Identitas/komposisi belum diketahui. Placement eksperimen sementara tidak menyatakan kemampuan upstream. | Belum diverifikasi / di luar reasoning |
| Alias | Combo existing belum dibuka komposisinya; jangan dimasukkan ke combo baru sebelum pemeriksaan siklus. | Belum diverifikasi / di luar reasoning |
| ASR | Transkripsi audio, di luar empat tier reasoning teks. | Belum diverifikasi / di luar reasoning |

## Jalur combo (15 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `9router` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `openclaw9` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `smart-agent9` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `claude9-opus-5` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `claude9-haiku-4-5` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `claude9-sonnet-5` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `noc-server` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `hermes-aftershock` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `naration-model` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `muse-spark-1.2` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `muse-bridge` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `muse-spark` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `muse` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `muse-middleware` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |
| `middleware-muse` | Alias | di luar combo teks | tidak diuji | tidak diuji | unmapped |

## Jalur ag (20 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `ag/gemini-3.8-flash-high` | Gemini | high / low, medium | 100/100 | transport_error | basic_only_hard_unmeasured |
| `ag/gemini-3.8-flash-medium` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3.8-flash-low` | Gemini | low / medium | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3.8-flash` | Gemini | medium / low, high | transport_error | tidak diuji | unqualified_route |
| `ag/gemini-3.7-flash-high` | Gemini | high / low, medium | HTTP 503 | tidak diuji | unqualified_route |
| `ag/gemini-3.7-flash-medium` | Gemini | medium / low, high | HTTP 503 | tidak diuji | unqualified_route |
| `ag/gemini-3.7-flash-low` | Gemini | low / medium | HTTP 503 | tidak diuji | unqualified_route |
| `ag/gemini-3.6-flash-high` | Gemini | high / low, medium | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3.6-flash-medium` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3.6-flash-low` | Gemini | low / medium | 85/100 | tidak diuji | basic_only |
| `ag/gemini-3.5-flash-high` | Gemini | high / low, medium | HTTP 503 | tidak diuji | unqualified_route |
| `ag/gemini-3-flash-agent` | Gemini | medium / low, high | invalid_json | tidak diuji | unqualified_route |
| `ag/gemini-3.5-flash-low` | Gemini | low / medium | invalid_json | tidak diuji | unqualified_route |
| `ag/gemini-3.5-flash-extra-low` | Gemini | low / medium | invalid_json | tidak diuji | unqualified_route |
| `ag/gemini-pro-agent` | Gemini | high / medium, oracle | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3.1-pro-low` | Gemini | low / medium | 100/100 | tidak diuji | basic_only |
| `ag/claude-sonnet-4-6` | Claude | medium / high | 60/100 | tidak diuji | needs_quality_review |
| `ag/claude-opus-4-6-thinking` | Claude | high / oracle | 85/100 | invalid_json | basic_only_hard_unmeasured |
| `ag/gpt-oss-120b-medium` | GPT OSS | medium / high | 100/100 | tidak diuji | basic_only |
| `ag/gemini-3-flash` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |

## Jalur glm (7 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `glm/glm-5.3` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-5.3-flash` | GLM Flash | medium / low, high | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-5.2` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-5.1` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-5` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-4.7` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `glm/glm-4.6v` | GLM | medium | HTTP 503 | tidak diuji | unqualified_route |

## Jalur ollama (12 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `ollama/gpt-oss:120b` | GPT OSS | medium / high | 100/100 | invalid_json | basic_only_hard_unmeasured |
| `ollama/kimi-k2.5` | Kimi | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/glm-5` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/glm-4.7-flash` | GLM Flash | medium / low, high | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/qwen3.5` | Qwen | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/minimax-m3` | MiniMax | high / medium | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/deepseek-v4-flash:cloud` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `ollama/gemma4:31b` | Gemma | low / medium | 95/100 | 20/100 | needs_quality_review |
| `ollama/nemotron-3-ultra` | Nemotron | high / oracle | invalid_json | tidak diuji | unqualified_route |
| `ollama/nemotron-3-super` | Nemotron | medium / high | invalid_json | tidak diuji | unqualified_route |
| `ollama/nemotron-3-nano:30b` | Nemotron | low / medium | invalid_json | tidak diuji | unqualified_route |
| `ollama/minimax-m3:cloud` | MiniMax | high / medium | HTTP 503 | tidak diuji | unqualified_route |

## Jalur cc (8 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `cc/claude-opus-5` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-fable-5-1` | Claude | oracle / high | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-fable-5` | Claude | oracle / high | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-sonnet-5` | Claude | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-haiku-4-5-20251001` | Claude | low / medium | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-sonnet-4-6` | Claude | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-opus-4-7` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `cc/claude-opus-4-8` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |

## Jalur free (29 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `free/free` | DeepSeek | medium / high | 100/100 | tidak diuji | basic_only |
| `free/10router-deepseek-v4-flash` | DeepSeek | medium / high | 100/100 | tidak diuji | basic_only |
| `free/10router-deepseek-v4.1-flash` | DeepSeek | medium / high | 100/100 | HTTP 503 | basic_only_hard_unmeasured |
| `free/clinepass-glm-5.3-flash` | GLM Flash | medium / low, high | 100/100 | HTTP 503 | basic_only_hard_unmeasured |
| `free/clinepass-laguna-s-2.1.free` | Laguna | medium / high | 45/100 | tidak diuji | needs_quality_review |
| `free/clinepass-cline-free-solar-pro4` | Solar | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/router10-oc-big-pickle` | Unknown | low | 60/100 | tidak diuji | needs_quality_review |
| `free/clinepass/cline-pass/glm-5.2` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/kimi-k2.7-code` | Kimi | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/kimi-k2.6` | Kimi | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/deepseek-v4-pro` | DeepSeek | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/deepseek-v4-flash` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/mimo-v2.5` | MiMo | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/mimo-v2.5-pro` | MiMo | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/minimax-m3` | MiniMax | high / medium | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/qwen3.7-max` | Qwen | high / medium | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/cline-pass/qwen3.7-plus` | Qwen | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/deepseek/deepseek-v4-flash` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/z-ai/glm-5.3-flash` | GLM Flash | medium / low, high | 100/100 | tidak diuji | basic_only |
| `free/clinepass/cline-free/solar-pro4` | Solar | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/clinepass/poolside/laguna-s-2.1:free` | Laguna | medium / high | 45/100 | tidak diuji | needs_quality_review |
| `free/clinepass/deepseek/deepseek-v4.1-flash` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/z-ai/glm-5.3-flash` | GLM Flash | medium / low, high | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/deepseek/deepseek-v4-flash` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/openai/gpt-5.6-luna` | OpenAI | low / medium | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/mimo/mimo-v2.5` | MiMo | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/upstage/solar-pro4` | Solar | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/meta/muse-spark-1.2-contributor` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `free/fb/anthropic/claude-fable-5` | Claude | oracle / high | HTTP 503 | tidak diuji | unqualified_route |

## Jalur sh (6 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `sh/elf/muse-spark-1.3-contributor` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `sh/elf/solar-pro4` | Solar | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `sh/elf/laguna-s-2.1` | Laguna | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `sh/elf/claude-opus-4-6-mt` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `sh/elf/claude-opus-4-7-mt` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `sh/elf/claude-opus-4-8-mt` | Claude | high / oracle | HTTP 503 | tidak diuji | unqualified_route |

## Jalur nvidia (8 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `nvidia/minimaxai/minimax-m2.7` | MiniMax | high / medium | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/minimaxai/minimax-m3` | MiniMax | high / medium | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/z-ai/glm-5.2` | GLM | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/deepseek-ai/deepseek-v4-pro` | DeepSeek | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/deepseek-ai/deepseek-v4-flash` | DeepSeek | medium / high | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/moonshotai/kimi-k2.6` | Kimi | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/nemotron-3-ultra-550b-a55b` | Nemotron | high / oracle | HTTP 503 | tidak diuji | unqualified_route |
| `nvidia/parakeet-ctc-1.1b-asr` | ASR | di luar combo teks | tidak diuji | tidak diuji | outside_text_tiers |

## Jalur gcli (1 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `gcli/grok-4.7` | Grok | high / oracle | transport_error | tidak diuji | unqualified_route |

## Jalur atr (1 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `atr/Atria-Dawn-Preview` | Atria | high / oracle | 100/100 | transport_error | basic_only_hard_unmeasured |

## Jalur gemini (8 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `gemini/gemini-3.8-flash` | Gemini | medium / low, high | 100/100 | invalid_json | basic_only_hard_unmeasured |
| `gemini/gemini-3.7-flash` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |
| `gemini/gemini-3.6-flash` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |
| `gemini/gemini-3.5-flash-lite` | Gemini | low / medium | 60/100 | tidak diuji | needs_quality_review |
| `gemini/gemini-3.1-pro-preview` | Gemini | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `gemini/gemini-3.1-flash-lite-preview` | Gemini | low / medium | 85/100 | tidak diuji | basic_only |
| `gemini/gemini-3-flash-preview` | Gemini | medium / low, high | 100/100 | tidak diuji | basic_only |
| `gemini/gemma-4-31b-it` | Gemma | low / medium | transport_error | tidak diuji | unqualified_route |

## Jalur muse (8 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `muse/muse-bridge-spark-1.2` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-spark-1.3` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-spark-1.2-contributor` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-spark-1.3-contributor` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-spark-1.2-contributor-free` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-spark-1.3-contributor-free` | Muse Spark | high / medium, oracle | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-bridge-glimmer-30b` | Muse Glimmer | medium / low | HTTP 503 | tidak diuji | unqualified_route |
| `muse/muse-middleware` | Unknown | medium | HTTP 503 | tidak diuji | unqualified_route |

## Jalur cx (21 ID)

| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |
| --- | --- | --- | --- | --- | --- |
| `cx/gpt-6.1-sol` | OpenAI | medium / high, oracle | 100/100 | 100/100 | passed_two_synthetic_suites |
| `cx/gpt-6-astra` | OpenAI | oracle / high | 100/100 | 100/100 | passed_two_synthetic_suites |
| `cx/gpt-6-astra[1m]` | OpenAI | oracle / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-6-sol` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-6-sol[1m]` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-6-luna` | OpenAI | low / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-6-luna[1m]` | OpenAI | low / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-sol` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-sol[1m]` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-sol-review` | OpenAI | high / medium | 100/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-terra` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-terra[1m]` | OpenAI | medium / high | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-terra-review` | OpenAI | high / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-luna` | OpenAI | low / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-luna[1m]` | OpenAI | low / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.6-luna-review` | OpenAI | low / medium | 90/100 | tidak diuji | basic_only |
| `cx/gpt-5.5` | OpenAI | medium / high | 100/100 | tidak diuji | basic_only |
| `cx/gpt-5.5-review` | OpenAI | high / medium | 100/100 | tidak diuji | basic_only |
| `cx/gpt-daybreak-blue-latest` | Unknown | high | HTTP 503 | tidak diuji | unqualified_route |
| `cx/gpt-reserve` | Unknown | medium | 90/100 | tidak diuji | basic_only |
| `cx/codex-auto-review` | OpenAI | high | 100/100 | tidak diuji | basic_only |

## Artefak

- [Urutan empat combo dan batas fallback](MODEL-ROUTING.md).
- [JSON seluruh ID, sumber dan usulan combo](router-combo-candidates.json): format internal dokumentasi, bukan format impor 9router.
- [Hasil pengukuran lengkap](ROUTER-REASONING-RESULTS.md).
- Regenerasi lokal: `python scripts/classify-router-models.py`; membaca logs lokal dan tidak memanggil model.
