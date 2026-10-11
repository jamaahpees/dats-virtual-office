"""Publish measured, credential-free model evaluation summaries; no network calls."""
from collections import Counter, defaultdict
import json
from pathlib import Path

def load(name):
    p=Path(name)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}

def compact(row):
    keys=['id','group','status','http_status','error_type','evaluation','score','seconds','effort','reported_model','finish_reason','usage','passed']
    return {k:row[k] for k in keys if k in row}

def state(row):
    if row.get('evaluation')=='scored': return str(row['score'])+'/100'
    if row.get('http_status'): return 'HTTP '+str(row['http_status'])
    if row.get('evaluation'): return row['evaluation']+' / '+str(row.get('finish_reason',''))
    return row.get('status','not_evaluated')

def ticks(value):
    return '`'+str(value).replace('`','').replace('\n',' ')+'`'

def main():
    smoke=load('logs/router-reasoning-results.json')
    hard=load('logs/router-reasoning-hard-results.json')
    inventory=load('logs/9router-model-inventory.json')
    rows=smoke.get('results',[]);hardrows=hard.get('results',[])
    byid={r['id']:r for r in rows};hardbyid={r['id']:r for r in hardrows}
    clean={'scope':'Synthetic text reasoning only, not production agent certification',
           'smoke':{k:v for k,v in smoke.items() if k not in ['results','endpoint']},
           'hard':{k:v for k,v in hard.items() if k not in ['results','endpoint']},
           'results':[{'smoke':compact(r),**({'hard':compact(hardbyid[r['id']])} if r['id'] in hardbyid else {})} for r in rows]}
    Path('docs/router-model-evaluation.json').write_text(json.dumps(clean,indent=2,ensure_ascii=False),encoding='utf-8')
    counts=Counter(r['status'] for r in rows)
    scored=[r for r in rows if r.get('evaluation')=='scored']
    lines=['# Hasil Uji Reasoning dan Ketersediaan 9router','',
           f"Mulai: {smoke.get('started','')}. Selesai tahap awal: {smoke.get('finished','masih berlangsung')}. Semua waktu UTC.",'',
           f"Katalog: {len(inventory.get('models',[]))} ID. Percobaan tahap awal: {len(rows)}. Respons HTTP sukses: {counts['response']}; dapat dinilai: {len(scored)}; HTTP error: {counts['http_error']}; gangguan transport: {counts['transport_error']}.",'',
           f"Uji pembeda: {len(hardrows)} percobaan; {sum(r.get('evaluation')=='scored' for r in hardrows)} dapat dinilai. Mulai: {hard.get('started','—')}; selesai: {hard.get('finished','masih berlangsung')}. Total permintaan kedua tahap: {len(rows)+len(hardrows)}.",'',
           '## Metode dan batas hasil','',
           '- Tahap awal: satu permintaan berisi 10 soal sintetis per ID teks, dua koneksi bersamaan, tanpa retry otomatis. Jawaban dibandingkan program dengan jawaban pasti; bobot tercantum dalam JSON hasil.',
           '- Uji pembeda: satu permintaan tambahan berisi delapan soal lebih sulit untuk finalis terpilih. Jawaban numerik/kode diperiksa secara lokal; prompt ada pada fixture dan solver pembanding terpisah tersedia di scripts/verify-router-fixture.py. Pilihan protokol concurrency direview, bukan dihitung sebagai benchmark eksekusi.',
           '- Sepuluh finalis dipilih untuk mencakup keluarga yang merespons serta dua kandidat utama OpenAI; bukan sepuluh ID terbaik dari peringkat penuh. Sebagian besar model dengan skor awal 100 belum mengikuti uji pembeda.',
           '- Batas output yang diminta: 2.048 token tahap awal dan 4.096 token uji pembeda. Ini parameter request, bukan bukti router/upstream membatasi seluruh reasoning atau pemakaian. Timeout socket 45 detik tahap awal dan 90 detik uji pembeda; bukan deadline absolut jika upstream terus mengirim data.',
           '- Skor adalah hasil satu sampel pada konfigurasi yang dicatat, bukan peringkat kecerdasan universal, uptime, kemampuan coding agent, dukungan tools, atau jaminan keselamatan. Tugas sulit/soal berbeda dapat mengubah urutan. Tidak ada tool atau eksekusi production oleh model.',
           '- HTTP 503/429, timeout, dan keluaran yang tidak dapat diparse tidak diberi skor reasoning nol. Statusnya belum terukur. Kegagalan format merupakan kendala jalur/konfigurasi pada permintaan ini.',
           '- Reasoning cx: Astra high, Luna low, lainnya medium; jalur lainnya memakai konfigurasi/default provider atau varian ID. Jadi perbandingan menilai konfigurasi yang disajikan router, bukan effort identik antar-model.',
           '- Model ID serta reported_model berasal dari router; tidak membuktikan identitas upstream secara independen. Beberapa alias melaporkan model yang sama. Prefix berbeda juga belum membuktikan akun/kuota yang berbeda.',
           '- Statistik token adalah usage yang dilaporkan router. Reasoning tokens dan total_tokens tidak selalu mempunyai konvensi yang sama antar-jalur; angka tersebut tidak cukup untuk menghitung tagihan.',
           '- Lima belas combo lama dan satu model ASR dikecualikan dari uji reasoning teks. Combo lama tetap tercatat, tetapi komposisinya belum dipetakan. Jangan memasukkannya ke combo baru tanpa pemeriksaan siklus.',
           '', '## Ringkasan per jalur ekosistem','',
           '| Prefix | Dicoba | Dinilai | HTTP error | Transport/format/lain |','| --- | ---: | ---: | ---: | ---: |']
    groups=defaultdict(list)
    for r in rows: groups[r['group']].append(r)
    for name,items in groups.items():
        ok=sum(r.get('evaluation')=='scored' for r in items);err=sum(r['status']=='http_error' for r in items)
        lines.append(f'| {name} | {len(items)} | {ok} | {err} | {len(items)-ok-err} |')
    lines+=['','## Finalis: uji pembeda','',
            'Urut berdasarkan skor pembeda menurun, lalu skor awal. Latensi hanya pemecah seri operasional, bukan bukti kemampuan reasoning lebih tinggi. Model dengan skor sama tetap seri kualitas.','',
            '| ID | Awal | Pembeda | Detik pembeda | Model dilaporkan |','| --- | ---: | --- | ---: | --- |']
    for r in sorted(hardrows,key=lambda r:(-r.get('score',-1),-byid.get(r['id'],{}).get('score',-1),r.get('seconds',1e9))):
        lines.append(f"| {ticks(r['id'])} | {byid.get(r['id'],{}).get('score','—')} | {state(r)} | {r.get('seconds','—')} | {ticks(r.get('reported_model','—'))} |")
    lines+=['','## Semua ID yang diuji','',
            'Urutan tahap awal: skor menurun, kemudian detik respons. Uji pembeda tidak dijalankan pada seluruh ID; skor kosong tidak boleh dianggap lebih rendah dari finalis.','',
            '| ID | Hasil awal | Pembeda | Detik awal | Model dilaporkan |','| --- | --- | --- | ---: | --- |']
    for r in sorted(rows,key=lambda r:(-r.get('score',-1),r.get('seconds',1e9),r['id'])):
        lines.append(f"| {ticks(r['id'])} | {state(r)} | {state(hardbyid[r['id']]) if r['id'] in hardbyid else '—'} | {r.get('seconds','—')} | {ticks(r.get('reported_model','—'))} |")
    lines+=['','## ID yang dikecualikan','']
    lines += [f"- {ticks(r['id'])}: {'combo belum dipetakan' if r['owned_by']=='combo' else 'ASR, bukan reasoning teks'}." for r in smoke.get('excluded',[])]
    missing=[m['id'] for m in inventory.get('models',[]) if m['id'] not in byid and m not in smoke.get('excluded',[])]
    if missing:
        lines+=['','## Belum selesai diuji','']+[f'- {ticks(m)}' for m in missing]
    totals={}
    for label,data in [('awal',rows),('pembeda',hardrows)]:
        totals[label]={'calls':len(data),'reported_total_tokens':sum(r.get('usage',{}).get('total_tokens',0) or 0 for r in data),
                       'reported_prompt_tokens':sum(r.get('usage',{}).get('prompt_tokens',0) or 0 for r in data),
                       'reported_completion_tokens':sum(r.get('usage',{}).get('completion_tokens',0) or 0 for r in data)}
    lines+=['','## Artefak dan reproduksi','',
            '- [Data hasil terstruktur](router-model-evaluation.json), tanpa credential dan tanpa jawaban bebas model.',
            '- [Runner evaluasi](../scripts/evaluate-router-models.py), [fixture pembeda](../scripts/router-hard-v1.json), dan [generator laporan](../scripts/report-router-evaluation.py).',
            '- Verifikasi jawaban tanpa inference: `python scripts/verify-router-fixture.py`. Regenerasi laporan: `python scripts/report-router-evaluation.py` (memerlukan logs lokal).',
            '- Runner menggunakan dokumen SSH eksternal, pin host CT105, dan credential provider yang tetap di CT105. Laporan mentah lokal berada dalam logs/ yang diabaikan Git.',
            '- Menjalankan ulang runner mengonsumsi kuota inference. Tidak dijalankan otomatis oleh npm test.',
            '', 'Usage yang dilaporkan (bukan tagihan):','', '```json',json.dumps(totals,indent=2),'```','']
    Path('docs/ROUTER-REASONING-RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'smoke':len(rows),'hard':len(hardrows),'files':['docs/ROUTER-REASONING-RESULTS.md','docs/router-model-evaluation.json']}))

if __name__=='__main__': main()
