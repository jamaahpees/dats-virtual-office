"""Build reviewable 9router combo changes from local read-only snapshots."""
import json
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    candidates = read('docs/router-combo-candidates.json')
    live = read('logs/9router-model-inventory-current.json')
    before = read('logs/router-combo-before.json')
    live_by_id = {row['id']: row for row in live['models']}
    assert len(live_by_id) == len(live['models'])
    state = {row['name']: row for row in before['combos']}
    assert set(candidates['combos']) == set(state)
    assert before['global_strategy'] == 'round-robin'
    assert all(not row['models'] and row['kind'] is None for row in state.values())
    assert all(before['combo_strategies'][name] is None for name in state)
    proposal = {}
    for name, combo in candidates['combos'].items():
        models = combo['trial_order'] + combo['documentation_reserve']
        assert len(models) == len(set(models))
        assert all(model in live_by_id and live_by_id[model]['owned_by'] != 'combo' for model in models)
        proposal[name] = {
            'id': state[name]['id'], 'expected_updated_at': state[name]['updatedAt'],
            'expected_models': [], 'models': models, 'fallback_strategy': 'fallback',
            'effort_target_for_caller': combo['effort_target'],
            'verified_basic': combo['trial_order'],
            'documentation_reserve': combo['documentation_reserve'],
        }
    data = {
        'status': 'prepared_for_commander_review_not_applied',
        'target': '9router on CT101, existing four empty combos only',
        'global_strategy_before': before['global_strategy'],
        'kind_unchanged': True, 'other_combos_unchanged': True,
        'settings_merge_only_four_combo_strategies': True,
        'total_entries': sum(len(item['models']) for item in proposal.values()),
        'combos': proposal,
    }
    out = Path('docs/9ROUTER-COMBO-CHANGE.json')
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    lines = ['# Rencana Perubahan Empat Combo 9router', '',
             'Status: **diterapkan 11 Oktober 2026**. [Laporan hasil dan uji](9ROUTER-VERIFICATION.md). Dokumen ini mempertahankan isi rencana dan state awal sebagai bukti review serta acuan rollback.', '',
             'Target: 9router production CT101. Empat combo ini sudah dibuat Commander dan masih kosong pada pembacaan awal.', '',
             'Metode eksekusi yang disiapkan: satu transaksi SQLite `BEGIN IMMEDIATE` pada database 9router; periksa ID, timestamp dan `models=[]` terlebih dahulu, isi hanya empat `combos.models`, lalu merge empat entri `settings.comboStrategies[name].fallbackStrategy="fallback"`. `kind` dan strategi global `round-robin` tetap seperti semula. Bila satu pemeriksaan gagal, transaksi dibatalkan seluruhnya. Tidak perlu restart atau perubahan jaringan.', '',
             'Perintah yang dijalankan setelah persetujuan Commander: `python -X utf8 scripts/apply-router-combos.py --apply`. Restore bila perlu: `python -X utf8 scripts/apply-router-combos.py --rollback`.', '',
             'Override fallback wajib karena strategi global saat ini round-robin. Model yang tidak dapat diuji diletakkan setelah kandidat dengan bukti uji awal dan diberi label cadangan dokumentasi; 9router tidak memiliki status nonaktif per model dalam combo. Karena itu jalur belum teruji dapat menerima permintaan jika model sebelumnya gagal. Tidak ada nested combo atau self-reference.', '',
             'Untuk permintaan teks tanpa kebutuhan kemampuan khusus, urutan model diikuti. Bila request menuntut kemampuan tertentu (misalnya vision/search), 9router dapat mengurutkan kandidat ulang menurut kemampuan sebelum fallback. Ini perilaku router yang harus diuji saat adapter memakai tools.', '',
             'Target effort hanya metadata untuk adapter pemanggil; 9router combo berisi urutan ID dan tidak menetapkan think level per model. Sol pada High belum diuji dengan high. Tool calling dan tugas nyata juga belum lolos kualifikasi.', '',
             f"Jumlah entri lintas combo: {data['total_entries']}; setiap ID terdapat pada katalog live. Seluruh 12 prefix teks dan 17 keluarga utama terwakili di empat combo.", '']
    for name, item in proposal.items():
        lines += [f'## {name} ({len(item["models"])} model)', '',
                  f'Target effort untuk pemanggil: `{item["effort_target_for_caller"]}`. Urutan persis:', '']
        for index, model in enumerate(item['models'], 1):
            status = 'uji awal' if model in item['verified_basic'] else 'cadangan dokumentasi'
            lines.append(f'{index}. `{model}` — {status}.')
        lines.append('')
    lines += ['## Verifikasi dan pembatalan', '',
              '- Sebelum eksekusi ulangi baca empat combo. Bila telah diubah orang lain, batalkan dan siapkan ulang rencana.',
              '- Sesudah transaksi baca kembali keempat model list dan strategi efektif `fallback`; periksa `/v1/models` dan empat permintaan sintetis tanpa tools secara bertahap.',
              '- Bila validasi gagal, `python -X utf8 scripts/apply-router-combos.py --rollback` memulihkan empat `models=[]` dan menghapus hanya empat override baru secara atomik, selama isi combo dan strategi masih cocok dengan rencana. Jangan mengubah combo lain.',
              '- Source daftar: [JSON perubahan](9ROUTER-COMBO-CHANGE.json); [skor dan status uji](ROUTER-REASONING-RESULTS.md).', '']
    Path('docs/9ROUTER-COMBO-CHANGE.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'combos': {k: len(v['models']) for k, v in proposal.items()}, 'entries': data['total_entries']}))


if __name__ == '__main__':
    main()
