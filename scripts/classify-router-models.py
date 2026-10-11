"""Generate a complete, documented tier proposal. Reads local results; no inference."""
from collections import Counter, defaultdict
import json
from pathlib import Path

SOURCES = {
    'OpenAI': ('https://developers.openai.com/api/docs/guides/model-selection', 'Luna untuk tugas ringan; Sol untuk coding/reasoning; Astra untuk keputusan sulit. Versi lama memakai inferensi keluarga, bukan ekuivalensi kualitas.'),
    'GPT OSS': ('https://developers.openai.com/api/docs/models/gpt-oss-120b', 'Model open-weight reasoning; target Medium, High perlu pembuktian terpisah.'),
    'Claude': ('https://platform.claude.com/docs/en/models/overview', 'Haiku ringan, Sonnet coding seimbang, Opus tugas sulit, Fable reasoning paling menuntut. ID lama tidak disamakan dengan versi terbaru.'),
    'Gemini': ('https://ai.google.dev/gemini-api/docs/latest-model', 'Gemini 3.8 Flash mendukung low/medium/high; versi lama dan alias agent ditempatkan sementara menurut keluarga.'),
    'Gemma': ('https://ai.google.dev/gemma/docs/core', 'Gemma 4 31B mendukung reasoning/coding; target Low/Medium, bukan Oracle berdasarkan ukuran saja.'),
    'GLM': ('https://docs.z.ai/guides/llm/glm-5.3', 'GLM-5.3 ditujukan untuk engineering kompleks; versi 5.x lama merupakan kandidat High yang perlu verifikasi tersendiri.'),
    'GLM Flash': ('https://docs.z.ai/guides/vlm/glm-5.3-flash', 'GLM-5.3 Flash mendukung coding multimodal; target Medium/High. Nama Flash bukan berarti hanya model ringan.'),
    'DeepSeek': ('https://api-docs.deepseek.com/quick_start/pricing/', 'V4 Pro kandidat High/Oracle; Flash kandidat Medium/High. Placement adalah usulan, bukan hasil benchmark vendor yang dibandingkan langsung.'),
    'Kimi': ('https://forum.moonshot.ai/t/meet-kimi-k2-6-advancing-open-source-coding/369', 'K2.6 ditujukan untuk coding panjang. K2.5 dan ID K2.7-code memakai inferensi keluarga; versi/varian tersebut belum diverifikasi dari sumber ini.'),
    'MiniMax': ('https://www.minimax.io/blog/minimax-m3', 'M3 ditujukan untuk coding, agent dan konteks panjang; kandidat High. M2.7 ditempatkan Medium/High berdasarkan keluarga.'),
    'Qwen': ('https://qwen.ai/blog?id=qwen3.7&locale=en', '3.7 Max untuk engineering sulit, Plus untuk workflow umum. ID qwen3.5 tanpa ukuran/checkpoint belum dapat dipastikan kapasitasnya.'),
    'Nemotron': ('https://research.nvidia.com/labs/nemotron/Nemotron-3/', 'Nano efisien, Super untuk agent kolaboratif, Ultra untuk reasoning lebih sulit; berturut-turut Low, Medium, High/Oracle.'),
    'Grok': ('https://docs.x.ai/developers/grok-4-7', 'Grok 4.7 mendukung coding/agent dan effort low/medium/high/xhigh; kandidat High/Oracle.'),
    'Muse Spark': ('https://dev.meta.ai/models/muse-spark', 'Spark 1.3 ditujukan untuk coding dan agent kompleks; kandidat High/Oracle. 1.2 serta label bridge/contributor perlu verifikasi pemetaan upstream.'),
    'Muse Glimmer': ('https://research.meta.ai/blog/introducing-muse-glimmer-open-agentic-model', 'Glimmer adalah model agent yang lebih ringan; kandidat Medium. Jalur router tidak membuktikan eksekusi lokal.'),
    'MiMo': ('https://huggingface.co/XiaomiMiMo/MiMo-V2.5-Pro', 'V2.5 Pro untuk engineering/agent panjang: High/Oracle. Varian non-Pro ditempatkan Medium/High secara inferensi keluarga.'),
    'Solar': ('https://www.upstage.ai/blog/en/solar-pro-4', 'Solar Pro 4 ditujukan untuk workflow agent, dokumen dan reasoning; kandidat Medium/High.'),
    'Laguna': ('https://www.poolside.ai/models', 'Laguna S 2.1 ditujukan untuk coding agent; target Medium/High. Hasil jalur saat ini membatasi rekomendasi operasional.'),
    'Atria': ('https://huggingface.co/internlm/Atria-Dawn-Preview', 'Preview agent untuk riset/engineering multilangkah; kandidat High/Oracle dengan kualifikasi tambahan.'),
    'Unknown': (None, 'Identitas/komposisi belum diketahui. Placement eksperimen sementara tidak menyatakan kemampuan upstream.'),
    'Alias': (None, 'Combo existing belum dibuka komposisinya; jangan dimasukkan ke combo baru sebelum pemeriksaan siklus.'),
    'ASR': (None, 'Transkripsi audio, di luar empat tier reasoning teks.'),
}


def classify(model):
    name = model['id'].lower()
    if model['owned_by'] == 'combo': return 'Alias', None, [], 'alias_unmapped'
    if 'parakeet' in name: return 'ASR', None, [], 'specialized_audio'
    if 'gpt-oss' in name: return 'GPT OSS', 'medium', ['medium', 'high'], 'text'
    if 'gpt-daybreak' in name: return 'Unknown', 'high', ['high'], 'specialized_unverified'
    if 'gpt-reserve' in name: return 'Unknown', 'medium', ['medium'], 'alias_unverified'
    if 'codex-auto-review' in name: return 'OpenAI', 'high', ['high'], 'specialized_review'
    if 'gpt-' in name:
        if 'astra' in name: return 'OpenAI', 'oracle', ['high', 'oracle'], 'text'
        if 'luna' in name: return 'OpenAI', 'low', ['low', 'medium'], 'text'
        if '6.1-sol' in name: return 'OpenAI', 'medium', ['medium', 'high', 'oracle'], 'text'
        return 'OpenAI', 'high' if 'review' in name else 'medium', ['medium', 'high'], 'text'
    if 'claude' in name:
        if 'fable' in name: return 'Claude', 'oracle', ['high', 'oracle'], 'text'
        if 'opus' in name: return 'Claude', 'high', ['high', 'oracle'], 'text'
        if 'haiku' in name: return 'Claude', 'low', ['low', 'medium'], 'text'
        return 'Claude', 'medium', ['medium', 'high'], 'text'
    if 'gemma' in name: return 'Gemma', 'low', ['low', 'medium'], 'text'
    if 'gemini' in name:
        if 'lite' in name or 'low' in name: return 'Gemini', 'low', ['low', 'medium'], 'text'
        if 'pro' in name: return 'Gemini', 'high', ['medium', 'high', 'oracle'], 'text'
        return 'Gemini', 'high' if 'high' in name else 'medium', ['low', 'medium', 'high'], 'text'
    if 'glm' in name:
        if '4.6v' in name: return 'GLM', 'medium', ['medium'], 'specialized_vision'
        if 'flash' in name: return 'GLM Flash', 'medium', ['low', 'medium', 'high'], 'text'
        return 'GLM', 'high', ['medium', 'high', 'oracle'], 'text'
    if 'deepseek' in name or name == 'free/free':
        return 'DeepSeek', 'high' if 'pro' in name else 'medium', ['high', 'oracle'] if 'pro' in name else ['medium', 'high'], 'text'
    if 'kimi' in name: return 'Kimi', 'high', ['medium', 'high', 'oracle'], 'text'
    if 'minimax' in name: return 'MiniMax', 'high', ['medium', 'high'], 'text'
    if 'qwen' in name: return 'Qwen', 'high' if 'max' in name else 'medium', ['medium', 'high'], 'text'
    if 'nemotron' in name:
        if 'nano' in name: return 'Nemotron', 'low', ['low', 'medium'], 'text'
        if 'super' in name: return 'Nemotron', 'medium', ['medium', 'high'], 'text'
        return 'Nemotron', 'high', ['high', 'oracle'], 'text'
    if 'grok' in name: return 'Grok', 'high', ['high', 'oracle'], 'text'
    if 'muse' in name:
        if 'glimmer' in name: return 'Muse Glimmer', 'medium', ['low', 'medium'], 'text'
        if 'spark' in name: return 'Muse Spark', 'high', ['medium', 'high', 'oracle'], 'text'
        return 'Unknown', 'medium', ['medium'], 'alias_unverified'
    if 'mimo' in name: return 'MiMo', 'high' if 'pro' in name else 'medium', ['high', 'oracle'] if 'pro' in name else ['medium', 'high'], 'text'
    if 'solar' in name: return 'Solar', 'medium', ['medium', 'high'], 'text'
    if 'laguna' in name: return 'Laguna', 'medium', ['medium', 'high'], 'text'
    if 'atria' in name: return 'Atria', 'high', ['high', 'oracle'], 'text'
    return 'Unknown', 'low', ['low'], 'identity_unverified'


def label(row):
    if not row: return 'tidak diuji'
    if row.get('evaluation') == 'scored': return str(row['score']) + '/100'
    if row.get('http_status'): return 'HTTP ' + str(row['http_status'])
    return row.get('evaluation', row['status'])


def main():
    inventory = json.loads(Path('logs/9router-model-inventory.json').read_text(encoding='utf-8'))['models']
    smoke = json.loads(Path('logs/router-reasoning-results.json').read_text(encoding='utf-8'))
    hardpath = Path('logs/router-reasoning-hard-results.json')
    hard = json.loads(hardpath.read_text(encoding='utf-8')) if hardpath.exists() else {}
    base = {r['id']: r for r in smoke['results']}
    extra = {r['id']: r for r in hard.get('results', [])}
    entries = []
    for model in inventory:
        family, primary, tiers, kind = classify(model)
        row = base.get(model['id'], {})
        trial = extra.get(model['id'], {})
        scored = row.get('evaluation') == 'scored'
        if kind == 'alias_unmapped': readiness = 'unmapped'
        elif kind == 'specialized_audio': readiness = 'outside_text_tiers'
        elif not scored: readiness = 'unqualified_route'
        elif row['score'] < 85 or (trial.get('evaluation') == 'scored' and trial['score'] < 70): readiness = 'needs_quality_review'
        elif trial and trial.get('evaluation') != 'scored': readiness = 'basic_only_hard_unmeasured'
        elif trial.get('score', 0) >= 85: readiness = 'passed_two_synthetic_suites'
        else: readiness = 'basic_only'
        entries.append({
            'id': model['id'], 'route': model['owned_by'], 'family': family,
            'primary_tier_proposal': primary, 'eligible_tiers_proposal': tiers,
            'kind': kind, 'readiness': readiness,
            'placement_basis': 'measured_and_documentation' if scored and SOURCES[family][0] else 'measured_only' if scored else 'documentation_only' if SOURCES[family][0] else 'provisional_identity_unverified',
            'documentation_scope': 'family_baseline_not_router_upstream_verification',
            'source': SOURCES[family][0], 'smoke_result': label(row), 'hard_result': label(trial),
            'reported_model': row.get('reported_model'),
            'smoke_score': row.get('score'), 'hard_score': trial.get('score'),
            'reasoning_effort_tested': row.get('effort'),
        })
    aliases = [m['id'] for m in inventory if m['owned_by'] == 'combo']
    proposals = {
        'dashboard-low': {'effort_target': 'low', 'trial_order': ['ag/gemini-3.8-flash-low', 'free/clinepass-glm-5.3-flash', 'cx/gpt-6-luna'],
                          'documentation_reserve': ['cc/claude-haiku-4-5-20251001', 'ollama/nemotron-3-nano:30b', 'ollama/glm-4.7-flash']},
        'dashboard-medium': {'effort_target': 'medium', 'trial_order': ['cx/gpt-6.1-sol', 'ag/gemini-3.8-flash-medium', 'free/10router-deepseek-v4-flash', 'gemini/gemini-3.8-flash', 'free/clinepass-glm-5.3-flash', 'ollama/gpt-oss:120b'],
                           'documentation_reserve': ['cc/claude-sonnet-5', 'free/clinepass/cline-pass/qwen3.7-plus', 'free/clinepass/cline-pass/mimo-v2.5', 'sh/elf/solar-pro4', 'muse/muse-bridge-glimmer-30b']},
        'dashboard-high': {'effort_target': 'high', 'trial_order': ['cx/gpt-6.1-sol', 'cx/gpt-6-astra', 'ag/gemini-3.8-flash-high', 'free/clinepass-glm-5.3-flash', 'free/10router-deepseek-v4.1-flash', 'atr/Atria-Dawn-Preview'],
                           'documentation_reserve': ['cc/claude-opus-5', 'glm/glm-5.3', 'nvidia/moonshotai/kimi-k2.6', 'ollama/minimax-m3', 'free/clinepass/cline-pass/qwen3.7-max', 'free/clinepass/cline-pass/mimo-v2.5-pro', 'sh/elf/solar-pro4', 'muse/muse-bridge-spark-1.3', 'gcli/grok-4.7']},
        'dashboard-ceo-oracle': {'effort_target': 'high', 'trial_order': ['cx/gpt-6-astra', 'cx/gpt-6.1-sol'],
                                 'documentation_reserve': ['cc/claude-fable-5-1', 'glm/glm-5.3', 'gcli/grok-4.7', 'nvidia/nemotron-3-ultra-550b-a55b', 'nvidia/deepseek-ai/deepseek-v4-pro', 'nvidia/moonshotai/kimi-k2.6', 'muse/muse-bridge-spark-1.3', 'free/clinepass/cline-pass/mimo-v2.5-pro', 'atr/Atria-Dawn-Preview']},
    }
    ids = {m['id'] for m in inventory}
    assert len(ids) == len(entries) == len(inventory)
    byid = {r['id']: r for r in entries}
    for combo, proposal in proposals.items():
        desired = {'dashboard-low': 'low', 'dashboard-medium': 'medium', 'dashboard-high': 'high', 'dashboard-ceo-oracle': 'oracle'}[combo]
        candidates = proposal['trial_order'] + proposal['documentation_reserve']
        assert len(candidates) == len(set(candidates)), combo
        assert all(m in ids and m not in aliases and desired in byid[m]['eligible_tiers_proposal'] for m in candidates), combo
    data = {'status': 'proposal_only_not_router_import_format', 'date': '2026-10-11',
            'all_models_covered': len(entries), 'model_order_is_not_universal_intelligence_ranking': True,
            'activation_requires_health_format_transport_and_task_qualification': True,
            'combos': proposals, 'sources': {k: {'url': v[0], 'placement_reason': v[1]} for k, v in SOURCES.items()}, 'models': entries}
    Path('docs/router-combo-candidates.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    lines = ['# Peta Semua Ekosistem dan Tier Model', '',
             'Tanggal: 11 Oktober 2026. Seluruh 144 ID katalog dipetakan sekali, termasuk alias dan model khusus. Ini usulan penempatan, bukan konfigurasi yang diaktifkan.', '',
             '## Cara membaca', '',
             '- Low: ekstraksi, klasifikasi dan ringkasan. Medium: coding terarah dan diagnosis. High: debugging/review sulit. Oracle: keputusan arsitektur, konflik dan eskalasi CEO.',
             '- Tier target adalah penilaian kecocokan tugas dari kemampuan dasar dan hasil lokal. Tier tambahan bersyarat: effort, tools, format dan tugas representatif harus lolos kualifikasi. Model berstatus HTTP error/timeout tetap mendapat tier dari dokumentasi; tidak dianggap mendapat skor nol.',
             '- passed_two_synthetic_suites hanya berarti dua sampel sintetis lolos; basic_only hanya uji awal. unqualified_route berarti jalur belum memberi jawaban yang bisa dinilai. needs_quality_review dikeluarkan dari shortlist utama karena hasil lokal kurang memadai.',
             '- basic_only_hard_unmeasured: uji awal dapat dinilai, pembeda gagal/terpotong. unmapped: combo belum dibuka. outside_text_tiers: model audio. Status ini menggambarkan sampel yang diperiksa, bukan kesehatan jalur saat ini.',
             '- placement_basis membedakan measured_and_documentation, documentation_only, measured_only dan provisional_identity_unverified. Sumber keluarga tidak membuktikan setiap versi, suffix, alias atau upstream router identik. Varian tanpa sumber tepat tetap provisional.',
             '- Semua worker live, tool calling, biaya dan fallback otomatis masih perlu kualifikasi tersendiri. Keempat combo belum dibuat/diubah pada router.', '',
             '## Dasar penempatan per keluarga', '', '| Keluarga | Dasar kemampuan dan batas penempatan | Sumber primer |', '| --- | --- | --- |']
    for family, (url, reason) in SOURCES.items():
        lines.append(f"| {family} | {reason} | {'[Dokumentasi](' + url + ')' if url else 'Belum diverifikasi / di luar reasoning'} |")
    groups = defaultdict(list)
    for row in entries: groups[row['route']].append(row)
    for route, rows in groups.items():
        lines += ['', f'## Jalur {route} ({len(rows)} ID)', '', '| ID persis | Keluarga | Tier target / kandidat tambahan | Awal | Pembeda | Status |', '| --- | --- | --- | --- | --- | --- |']
        for row in rows:
            target = row['primary_tier_proposal'] or 'di luar combo teks'
            others = ', '.join(t for t in row['eligible_tiers_proposal'] if t != row['primary_tier_proposal'])
            lines.append(f"| `{row['id']}` | {row['family']} | {target}{' / ' + others if others else ''} | {row['smoke_result']} | {row['hard_result']} | {row['readiness']} |")
    lines += ['', '## Artefak', '',
              '- [Urutan empat combo dan batas fallback](MODEL-ROUTING.md).',
              '- [JSON seluruh ID, sumber dan usulan combo](router-combo-candidates.json): format internal dokumentasi, bukan format impor 9router.',
              '- [Hasil pengukuran lengkap](ROUTER-REASONING-RESULTS.md).',
              '- Regenerasi lokal: `python scripts/classify-router-models.py`; membaca logs lokal dan tidak memanggil model.', '']
    Path('docs/MODEL-ECOSYSTEMS.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'covered': len(entries), 'readiness': dict(Counter(r['readiness'] for r in entries))}))


if __name__ == '__main__':
    main()
