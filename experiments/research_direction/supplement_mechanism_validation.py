"""Post-hoc alternative-explanation probes, separately sealed; no neural calls."""
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_mechanism_validation as m

def main():
    dest=m.RUN/'supplement';dest.mkdir(parents=True,exist_ok=True)
    protocol=dict(stage='POST_HOC_AFTER_MAIN_RESULTS_AND_RESIDUAL_INSPECTION',
        motivation='Q36 scored facts at CE ranks39/41; explicit month May not modeled by generic ranker. Exclude simple date handling/slot explanations before dependency claims.',
        rule='Question has in/during [the month of] MONTH: stable sort matching source Time month before others, then original BM25/TinyBERT score; no Gold/no event decomposition.',
        specs=[dict(method='BM25_month_first',global_k=30),dict(method='TinyBERT_month_first',global_k=30),dict(method='TinyBERT_slots50',global_k=50)],
        budgets=['original','uncapped'],candidate_pool='unchanged complete effective pool',new_neural_calls=0,
        caution='Exploratory diagnostic, not confirmatory evidence or selected deployable policy. 50-slot and uncapped results separate from fixed30/B.')
    m.write(dest/'protocol.json',protocol)
    ranks=m.read(m.RUN/'rankings.json');shared=m.read(m.H3/'shared.json');chunks=m.read(m.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    docs=m.read(m.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json');pack=m.Packer(shared['texts'])
    months=['January','February','March','April','May','June','July','August','September','October','November','December']
    month_by_doc={d:int(re.search(r'^Time:\s*\d{4}(\d{2})\d{2}',v['content']).group(1)) for d,v in docs.items()}
    pattern=re.compile(r'\b(?:in|during)\s+(?:the\s+month\s+of\s+)?('+ '|'.join(months)+r')\b',re.I)
    selected=[];applied={}
    for qp in sorted((m.H3/'inputs').glob('*.json'),key=lambda p:int(p.stem)):
        q=m.read(qp);qid=q['query_id'];pool=[r['chunk_id'] for r in q['global_rank']];tie={c:i for i,c in enumerate(pool)}
        wanted={months.index(x.capitalize())+1 for x in pattern.findall(q['question'])}
        if wanted:applied[qid]=sorted(wanted)
        for spec in protocol['specs']:
            key='bm25' if spec['method'].startswith('BM25') else 'tinybert'
            signal=ranks[qid][key]
            order=sorted(pool,key=lambda c:(-(int(month_by_doc[chunks[c]['full_doc_id']] in wanted)) if wanted and spec['method'].endswith('month_first') else 0,-signal[c],tie[c]))
            assert set(order)==set(pool)
            for budget in protocol['budgets']:
                ids,nt,skip=pack.pack(q,order,spec['global_k'],budget)
                selected.append(dict(query_id=qid,method=spec['method'],global_k=spec['global_k'],budget=budget,
                    selected_chunk_ids=ids,prompt_tokens=nt,cap=q['original_prompt_tokens'],skipped_ids=skip,months=sorted(wanted)))
        pack.cache.clear()
    m.write(dest/'selections.json',selected)
    m.write(dest/'selection_seal.json',dict(status='FROZEN_BEFORE_SUPPLEMENT_GOLD_EVALUATION',
        protocol_sha256=m.sha(dest/'protocol.json'),selections_sha256=m.sha(dest/'selections.json'),main_rankings_sha256=m.sha(m.RUN/'rankings.json'),
        chunks_sha256=m.sha(m.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json'),docs_sha256=m.sha(m.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json'),code_sha256=m.sha(__file__),month_rule_applied=applied))
    # Gold is loaded only after this supplementary selection is sealed.
    labels=m.read(m.ROOT/'experiments/motivation_audit/support_mapping.json')
    bad=set(m.read(m.RUN/'recovery.json')['original_incomplete']);summary=[]
    for r in selected:
        gold=set(labels[r['query_id']]['doc_ids']);hits=gold&{chunks[c]['full_doc_id'] for c in r['selected_chunk_ids']}
        r.update(recall=len(hits)/len(gold),complete=hits==gold,gold_misses=sorted(gold-hits))
        if r['budget']=='original':assert r['prompt_tokens']<=r['cap']
    for spec in protocol['specs']:
        for budget in protocol['budgets']:
            rr=[r for r in selected if r['method']==spec['method'] and r['budget']==budget]
            summary.append(dict(method=spec['method'],global_k=spec['global_k'],budget=budget,
                macro_recall=sum(r['recall'] for r in rr)/66,complete=sum(r['complete'] for r in rr),
                recovered=sorted([r['query_id'] for r in rr if r['complete'] and r['query_id'] in bad],key=int),
                regressed=sorted([r['query_id'] for r in rr if not r['complete'] and r['query_id'] not in bad],key=int),
                mean_prompt=sum(r['prompt_tokens'] for r in rr)/66,mean_chunks=sum(len(r['selected_chunk_ids']) for r in rr)/66))
    m.write(dest/'evaluated.json',selected);m.write(dest/'summary.json',summary)
    print(json.dumps(dict(applied=applied,summary=summary,residual5=[{k:r[k] for k in ['query_id','method','global_k','budget','recall','complete','prompt_tokens','gold_misses']} for r in selected if r['query_id'] in ['7','9','12','36','56']]),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
