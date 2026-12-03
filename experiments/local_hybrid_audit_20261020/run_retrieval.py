"""Offline frozen-score exploratory selectors. No model imports or network calls."""
from pathlib import Path
from collections import defaultdict
import csv, io, json, hashlib, re, sys, math, time
import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
H3 = ROOT / 'experiments/h3_selectors/runs/v1'
MECH = ROOT / 'experiments/research_direction/mechanism_validation/runs/v1'
sys.path.insert(0, str(ROOT / 'experiments/h2_gold_restore'))
import experiment as helper

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(name, x): (OUT/name).write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def csvtext(rows):
    s=io.StringIO(); csv.writer(s).writerows(rows); return s.getvalue()

def main():
    start=time.monotonic(); OUT.mkdir(exist_ok=True)
    specs=[dict(name='TinyBERT',family='baseline')]
    specs += [dict(name=f'RRF_k{k}_l{v}',family='A',k=k,lam=v) for k in [10,30,60] for v in [.1,.25,.5,1,2]]
    specs += [dict(name=f'Quota_{mode}_m{m}',family='B',mode=mode,m=m) for mode in ['query_top1','query_top3_nonhub','top8_nonhub'] for m in [1,2]]
    specs += [dict(name='TinyBERT_month_first',family='C',mode='month_first')]
    specs += [dict(name=f'Diversity_{mode}_a{a}',family='C',mode=mode,alpha=a) for mode in ['day','month','anchor'] for a in [.1,.25,.5,1]]
    specs += [dict(name=f'RRF_month_k{k}_l{v}',family='A+C',k=k,lam=v) for k in [10,30,60] for v in [.1,.25,.5,1,2]]
    paths=[ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',MECH/'rankings.json',ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml',ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json']+list((H3/'inputs').glob('*.json'))
    fingerprints={str(p.relative_to(ROOT)):sha(p) for p in paths}
    write('protocol.json',dict(stage='EXPLORATORY_STAGE2_FULL_RRF_MONTH_PRODUCT_AFTER_STAGE1_RESULTS',stage1_preserved='stage1/',specs=specs,max_chunks=30,
        budget='same Original per-query o200k serialized prompt cap; complete chunks; exact final count',
        novelty='greedy semantic reciprocal-rank utility multiplied by 1+alpha*new_feature_fraction',
        quota='round-robin CE-top-m distinct chunks per anchor; then global CE fill; infeasible chunks skipped',
        nonhub='entity graph degree <100; no Gold in inference; query candidates and counters frozen',
        no_remote_calls=True,no_neural_forward=True,input_sha256=fingerprints))
    ranks=read(MECH/'rankings.json'); chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    graph=nx.read_graphml(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml')
    docs=read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    dates={d:re.search(r'Time:\s*(\d{8})',v['content']).group(1) for d,v in docs.items()}
    months='January February March April May June July August September October November December'.split()
    month_re=re.compile(r'\b(?:in|during)\s+(?:the\s+month\s+of\s+)?('+'|'.join(months)+r')\b',re.I)
    enc=helper.init_tokens(); tok=lambda s:len(enc.encode(s,disallowed_special=()))
    template=helper.prompt_template(); rowcost={c:[tok(csvtext([[i,v['content']]])) for i in [0,10]] for c,v in chunks.items()}
    allrows=[]
    for qp in sorted((H3/'inputs').glob('*.json'),key=lambda p:int(p.stem)):
        q=read(qp); qid=q['query_id']; pool=[r['chunk_id'] for r in q['global_rank']]; tie={c:i for i,c in enumerate(pool)}
        ce=sorted(pool,key=lambda c:(-ranks[qid]['tinybert'][c],tie[c])); cr={c:i+1 for i,c in enumerate(ce)}; gr={c:i+1 for i,c in enumerate(pool)}
        empty=q['prefix']+'-----Sources-----\n```csv\n'+csvtext([['id','content']])+'\n```\n'
        base=tok(template.format(context_data=empty,response_type='Multiple Paragraphs'))+tok(q['question'])
        count_cache={}
        def count(ids):
            key=tuple(ids)
            if key in count_cache:return count_cache[key]
            ctx=q['prefix']+'-----Sources-----\n```csv\n'+csvtext([['id','content']]+[[i,chunks[c]['content']] for i,c in enumerate(ids)])+'\n```\n'
            value=tok(template.format(context_data=ctx,response_type='Multiple Paragraphs'))+tok(q['question'])
            count_cache[key]=value
            return value
        assert count(q['original_ids'])==q['original_prompt_tokens']
        candidate=read(ROOT/f'experiments/motivation_audit/candidates/{qid}.json')
        queryanchors=[]
        for group in candidate['entity_results'].values():
            names=[r['entity_name'] for r in group if r['entity_name'] in q['anchors']]
            queryanchors.append(names)
        wanted={months.index(x.capitalize())+1 for x in month_re.findall(q['question'])}
        anchororder=sorted(q['anchors'],key=lambda n:-q['anchors'][n]['score'])
        feat={c:set() for c in pool}
        # Specific query entities, not every peripheral graph entity.
        for group in queryanchors:
            for n in [n for n in group if graph.degree(n)<100][:3]:
                for r in q['anchors'][n]['counter']:
                    if r['chunk_id'] in feat:feat[r['chunk_id']].add(n)
        for spec in specs:
            chosen=[]; skipped=[]; used=base; covered=set(); available=set(pool)
            def add(c):
                nonlocal used
                if c not in available:return
                available.remove(c)
                estimate=used+rowcost[c][int(len(chosen)>=10)]
                if estimate>q['original_prompt_tokens']+64:
                    skipped.append(c);return
                # Exact serialization near budget. A generous guard covers BPE joins.
                if estimate>q['original_prompt_tokens']-64:
                    exact=count(chosen+[c])
                    if exact>q['original_prompt_tokens']:skipped.append(c);return
                    used=exact
                else:used=estimate
                chosen.append(c)
            order=ce
            if spec['family'] in ['A','A+C']:
                order=sorted(pool,key=lambda c:(-(1/(spec['k']+cr[c])+spec['lam']/(spec['k']+gr[c])),tie[c]))
            if spec['family']=='A+C' or spec.get('mode')=='month_first':
                if wanted:order=sorted(order,key=lambda c:-int(int(dates[chunks[c]['full_doc_id']][4:6]) in wanted))
            if spec['family']=='B':
                mode=spec['mode']
                if mode=='query_top1': anchors=list(dict.fromkeys(g[0] for g in queryanchors if g))
                elif mode=='query_top3_nonhub':anchors=list(dict.fromkeys(n for g in queryanchors for n in [n for n in g if graph.degree(n)<100][:3]))
                else: anchors=[n for n in anchororder if graph.degree(n)<100][:8]
                own={n:sorted({r['chunk_id'] for r in q['anchors'][n]['counter']} & set(pool),key=lambda c:cr[c]) for n in anchors}
                seeds=list(dict.fromkeys(own[n][i] for i in range(spec['m']) for n in anchors if len(own[n])>i))
                order=seeds+[c for c in ce if c not in set(seeds)]
            if spec['family']=='C' and spec.get('mode')!='month_first':
                mode=spec['mode']
                def features(c):
                    d=dates[chunks[c]['full_doc_id']]
                    return {d if mode=='day' else d[:6]} if mode in ['day','month'] else feat[c]
                while available and len(chosen)<30:
                    c=max(available,key=lambda c:((1+spec['alpha']*len(features(c)-covered)/max(1,len(features(c))))/(60+cr[c]),-tie[c]))
                    before=len(chosen);add(c)
                    if len(chosen)>before:covered.update(features(c))
            else:
                for c in order:
                    if len(chosen)>=30:break
                    add(c)
            exact=count(chosen)
            assert exact<=q['original_prompt_tokens'] and len(chosen)<=30 and len(set(chosen))==len(chosen)
            allrows.append(dict(qid=qid,method=spec['name'],selected_chunk_ids=chosen,prompt_tokens=exact,cap=q['original_prompt_tokens'],skipped_ids=skipped))
        print('selected',qid,flush=True)
    write('selections.json',allrows)
    write('selection_seal.json',dict(selections_sha256=sha(OUT/'selections.json'),protocol_sha256=sha(OUT/'protocol.json'),code_sha256=sha(__file__),rows=len(allrows),elapsed_seconds=time.monotonic()-start))
    # Gold read only after selections are frozen. Protocol remains exploratory.
    gold=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    cohorts=read(ROOT/'experiments/tinybert_answer_validation/runs/v1/cohorts.json')
    evaluated=read(MECH/'evaluated.json'); oldtiny={r['query_id']:r for r in evaluated if r['family']=='ranking' and r['method']=='TinyBERT' and r['budget']=='original'}
    summary=[]
    for r in allrows:
        hits=set(gold[r['qid']]['doc_ids']) & {chunks[c]['full_doc_id'] for c in r['selected_chunk_ids']}
        r.update(recall=len(hits)/len(set(gold[r['qid']]['doc_ids'])),complete=hits==set(gold[r['qid']]['doc_ids']),gold_misses=sorted(set(gold[r['qid']]['doc_ids'])-hits))
        if r['method']=='TinyBERT':assert r['selected_chunk_ids']==oldtiny[r['qid']]['selected_chunk_ids'],('baseline mismatch',r['qid'])
    for spec in specs:
        rr=[r for r in allrows if r['method']==spec['name']]; good={r['qid'] for r in rr if r['complete']}
        summary.append(dict(**spec,macro_recall=sum(r['recall'] for r in rr)/66,complete=len(good),complete_qids=sorted(good,key=int),
            rescued_degraded=sorted(good & set(cohorts['degraded7']),key=int),rescued_still_incomplete=sorted(good & set(cohorts['still_incomplete6']),key=int),
            lost_tinybert_complete=sorted({q for q,v in oldtiny.items() if v['complete']}-good,key=int),recovered24_preserved=len(good & set(cohorts['recovered24']))))
    write('evaluated_selections.json',allrows);write('retrieval_grid.json',summary)
    with (OUT/'retrieval_grid.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in summary for k in r)));w.writeheader();w.writerows(summary)
    qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json');residual=[]
    for cohort in ['degraded7','still_incomplete6']:
        for qid in cohorts[cohort]:
            q=read(H3/f'inputs/{qid}.json');o={r['chunk_id']:i+1 for i,r in enumerate(q['original_rank'])};gg={r['chunk_id']:i+1 for i,r in enumerate(q['global_rank'])};ce=sorted(gg,key=lambda c:(-ranks[qid]['tinybert'][c],gg[c]));cc={c:i+1 for i,c in enumerate(ce)};missing=set(oldtiny[qid]['gold_misses']);detail=[]
            for d in sorted(missing):
                for c,v in chunks.items():
                    if v['full_doc_id']==d:detail.append(dict(evidence_id=re.search(r'Time:\s*(\d{8}_\d{2}:\d{2})',docs[d]['content']).group(1),doc_id=d,chunk_id=c,in_pool=c in gg,original_rank=o.get(c),global_rank=gg.get(c),tinybert_rank=cc.get(c),tinybert_logit=ranks[qid]['tinybert'].get(c),budget_skipped=c in oldtiny[qid]['skipped_ids'],text=v['content']))
            residual.append(dict(qid=qid,cohort=cohort,question=qa[qid]['question'],gold_evidence=qa[qid]['evidence'],missing=detail,tinybert_selected=oldtiny[qid]['selected_chunk_ids']))
    write('residual13.json',residual)
    assert all(sha(ROOT/p)==v for p,v in fingerprints.items())
    print(json.dumps(sorted(summary,key=lambda r:(-r['complete'],-r['macro_recall']))[:6],ensure_ascii=False,indent=2))
    print('TOTAL_SECONDS',time.monotonic()-start)

if __name__=='__main__':main()
