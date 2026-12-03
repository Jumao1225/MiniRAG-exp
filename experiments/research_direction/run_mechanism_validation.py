"""Frozen-pool, offline selection experiments; Gold only read after selection seal.

Run: python experiments/research_direction/run_mechanism_validation.py select
     python experiments/research_direction/run_mechanism_validation.py evaluate
No provider API, retrieval, indexing, or original algorithm writes.
"""
import ast
from collections import Counter
import copy
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
RUN = BASE / 'mechanism_validation/runs/v1'
H3 = ROOT / 'experiments/h3_selectors/runs/v1'
sys.path.insert(0, str(ROOT / 'experiments/h2_gold_restore'))
import experiment as tokens_only

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p, v):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding='utf-8')
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

PROTOCOL = dict(
    date='2026-10-18',stage='EXPLORATORY_FROZEN_BEFORE_NEW_SELECTION_EVALUATION',
    anchor_k=[1,3,5,10,None],global_k=[15,30,50],
    budgets=['original','double','uncapped'],
    one_factor_baseline=dict(anchor_k=3,global_k=30),
    rank_methods=['OriginalPadded','Global','BM25','TinyBERT'],
    ranking_budget=dict(candidate_set='same full effective Counter pool',chunks=30,prompt_cap='same per-query Original o200k count'),
    bm25=dict(k1=1.5,b=.75,tokenizer='split camelcase, lowercase ASCII words and digit sequences, no stoplist/stemming'),
    cross_encoder=dict(model='cross-encoder/ms-marco-TinyBERT-L-2-v2',max_length=512,
        window='full chunk until 512 total question+passage wordpieces; later text truncated',batch_size=32,device='cpu',local_files_only=True),
    packing='scan score order; skip infeasible complete chunk; exact serialized prompt tokens; no truncation/padding',
    capacity_diagnostic='Oracle only, never used to sort deployable variants; min one chunk per mapped Gold document',
    statistics='descriptive; no post-hoc best-per-query method deployed; all unique configurations retained',
    caution='H1-H3 already seen. Grid frozen now, not an independent preregistration. No new QA outcomes.')

def functions():
    """Execute only two AST-extracted native functions; return all native scores."""
    tree=ast.parse((ROOT/'minirag/operate.py').read_text(encoding='utf-8'))
    fs=[copy.deepcopy(n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ['kwd2chunk','scorednode2chunk']]
    assert len(fs)==2
    for f in fs:
        if f.name=='kwd2chunk':
            ret=f.body[-1]
            assert isinstance(ret,ast.Return) and isinstance(ret.value,ast.Name) and ret.value.id=='final_chunk_id'
            ret.value=ast.Call(func=ast.Attribute(value=ast.Name(id='final_chunk',ctx=ast.Load()),attr='most_common',ctx=ast.Load()),args=[],keywords=[])
    env={'Counter':Counter}
    exec(compile(ast.fix_missing_locations(ast.Module(body=fs,type_ignores=[])),'frozen_native_functions','exec'),env)
    return env

def native_rank(q, candidate, k, env):
    anchors={n:dict(Score=r['score'],Path=[v['chunk_id'] for v in (r['counter'] if k is None else r['counter'][:k])]) for n,r in q['anchors'].items()}
    grouped={key:[v['entity_name'] for v in rows] for key,rows in candidate['entity_results'].items()}
    env['scorednode2chunk'](grouped,anchors)
    return [dict(chunk_id=c,score=float(s)) for c,s in env['kwd2chunk'](grouped,[v['id'] for v in candidate['chunk_results']],30)]

def tokenize(s):
    s=re.sub(r'([a-z])([A-Z])',r'\1 \2',s)
    return re.findall(r'[a-z]+|\d+',s.lower())

def bm25_scores(question, pool, texts):
    docs=[Counter(tokenize(texts[c])) for c in pool]
    lens=[sum(v.values()) for v in docs]; avg=sum(lens)/max(1,len(lens))
    df=Counter(t for d in docs for t in d)
    qt=set(tokenize(question));n=len(docs)
    return {c:sum(math.log(1+(n-df[t]+.5)/(df[t]+.5))*d[t]*2.5/(d[t]+1.5*(.25+.75*ln/avg))
                  for t in qt if d[t]) for c,d,ln in zip(pool,docs,lens)}

class Packer:
    def __init__(self,texts):
        self.texts=texts
        self.enc=tokens_only.init_tokens()
        self.template=tokens_only.prompt_template()
        self.cache={}
    def count(self,q,ids):
        key=(q['query_id'],tuple(ids))
        if key not in self.cache:
            ctx=q['prefix']+'-----Sources-----\n```csv\n'+tokens_only.csv_text([['id','content']]+[[i,self.texts[c]] for i,c in enumerate(ids)])+'\n```\n'
            self.cache[key]=len(self.enc.encode(self.template.format(context_data=ctx,response_type='Multiple Paragraphs'),disallowed_special=()))+len(self.enc.encode(q['question'],disallowed_special=()))
        return self.cache[key]
    def pack(self,q,ordering,k,budget):
        limit={'original':q['original_prompt_tokens'],'double':2*q['original_prompt_tokens'],'uncapped':None}[budget]
        if limit is None:
            ids=ordering[:k];return ids,self.count(q,ids),[]
        chosen=[];skipped=[]
        for c in ordering:
            if len(chosen)>=k:break
            if self.count(q,chosen+[c])<=limit:chosen.append(c)
            else:skipped.append(c)
        return chosen,self.count(q,chosen),skipped

def select():
    RUN.mkdir(parents=True,exist_ok=True)
    if (RUN/'selection_seal.json').exists():
        seal=read(RUN/'selection_seal.json')
        assert sha(RUN/'selections.json')==seal['selections_sha256']
        print('Selections already sealed; use evaluate.');return
    write(RUN/'protocol.json',PROTOCOL)
    shared=read(H3/'shared.json');texts=shared['texts'];packer=Packer(texts);env=functions()
    qpaths=sorted((H3/'inputs').glob('*.json'),key=lambda p:int(p.stem))
    inputs={str(p.relative_to(ROOT)):sha(p) for p in qpaths}
    inputs['minirag/operate.py']=sha(ROOT/'minirag/operate.py')
    inputs['experiments/h3_selectors/runs/v1/shared.json']=sha(H3/'shared.json')
    # The model and tokens are entirely local; no remote code or network access.
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
    import torch
    from transformers import AutoTokenizer,AutoModelForSequenceClassification
    torch.set_num_threads(4)
    modelpath=Path.home()/'.cache/huggingface/hub/models--cross-encoder--ms-marco-TinyBERT-L-2-v2/snapshots/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc'
    tok=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False).eval()
    weights_sha=sha(modelpath/'model.safetensors')
    selected=[];rankings={};timings=[];start=time.time();seen_predictions={}
    for p in qpaths:
        q=read(p);qid=q['query_id'];candidate_path=ROOT/f'experiments/motivation_audit/candidates/{qid}.json'
        candidate=read(candidate_path);inputs[str(candidate_path.relative_to(ROOT))]=sha(candidate_path)
        assert packer.count(q,q['original_ids'])==q['original_prompt_tokens']
        ranks={('all' if k is None else str(k)):native_rank(q,candidate,k,env) for k in PROTOCOL['anchor_k']}
        assert ranks['3']==q['original_rank'],'Original native score/order replay mismatch'
        assert ranks['all']==q['global_rank'],'Global native score/order replay mismatch'
        pool=[r['chunk_id'] for r in q['global_rank']]; assert len(pool)==len(set(pool))
        bm=bm25_scores(q['question'],pool,texts)
        cache_key=(q['question'],tuple(pool))
        ce_path=RUN/'ce_scores'/f'{qid}.json'
        if ce_path.exists():
            cached=read(ce_path)
            assert cached['input_sha256']==sha(p) and cached['weights_sha256']==weights_sha
            ce=cached['scores'];truncated=cached['truncated_pairs']
        elif cache_key in seen_predictions:
            ce,truncated=seen_predictions[cache_key]
        else:
            t0=time.time();ce={};truncated=0
            for i in range(0,len(pool),32):
                ids=pool[i:i+32]
                # Count tokenizer truncation directly, without changing scores/window.
                raw=tok([q['question']]*len(ids),[texts[c] for c in ids],truncation=False,verbose=False)
                truncated+=sum(len(v)>512 for v in raw['input_ids'])
                batch=tok([q['question']]*len(ids),[texts[c] for c in ids],padding=True,truncation='longest_first',max_length=512,return_tensors='pt')
                with torch.inference_mode():scores=model(**batch).logits.squeeze(-1).tolist()
                ce.update(zip(ids,map(float,scores)))
            timings.append(dict(query_id=qid,seconds=time.time()-t0,pairs=len(pool),truncated=truncated))
            write(ce_path,dict(input_sha256=sha(p),weights_sha256=weights_sha,scores=ce,truncated_pairs=truncated))
            seen_predictions[cache_key]=(ce,truncated)
        assert set(ce)==set(pool)
        tie={c:i for i,c in enumerate(pool)}
        orig=[v['chunk_id'] for v in q['original_rank']];origset=set(orig)
        orderings=dict(OriginalPadded=orig+[c for c in pool if c not in origset],Global=pool,
            BM25=sorted(pool,key=lambda c:(-bm[c],tie[c])),TinyBERT=sorted(pool,key=lambda c:(-ce[c],tie[c])))
        rankings[qid]=dict(native=ranks,bm25=bm,tinybert=ce,truncated_pairs=truncated,
            candidate_count=len(pool),original_rank_count=len(orig),all_comparison_orderings_same_set=all(set(v)==set(pool) for v in orderings.values()))
        # Factorial sensitivity, with one-factor tables extracted later.
        for ak,rr in ranks.items():
            for gk in PROTOCOL['global_k']:
                for budget in PROTOCOL['budgets']:
                    ids,nt,skipped=packer.pack(q,[r['chunk_id'] for r in rr],gk,budget)
                    selected.append(dict(query_id=qid,family='native_grid',anchor_k=ak,global_k=gk,budget=budget,
                        selected_chunk_ids=ids,prompt_tokens=nt,cap=q['original_prompt_tokens'],skipped_ids=skipped))
        for method,ordering in orderings.items():
            for budget in PROTOCOL['budgets']:
                ids,nt,skipped=packer.pack(q,ordering,30,budget)
                selected.append(dict(query_id=qid,family='ranking',method=method,anchor_k='all_common_pool',global_k=30,budget=budget,
                    selected_chunk_ids=ids,prompt_tokens=nt,cap=q['original_prompt_tokens'],skipped_ids=skipped))
        print(f"selected Q{qid}: pool={len(pool)}, CE truncated={truncated}, elapsed={time.time()-start:.1f}s",flush=True)
        packer.cache.clear()
    write(RUN/'rankings.json',rankings);write(RUN/'selections.json',selected)
    assert all(sha(ROOT/p)==h for p,h in inputs.items())
    write(RUN/'selection_seal.json',dict(stage='ALL_SELECTIONS_FROZEN_BEFORE_READING_GOLD',selections_sha256=sha(RUN/'selections.json'),
        rankings_sha256=sha(RUN/'rankings.json'),protocol_sha256=sha(RUN/'protocol.json'),code_sha256=sha(__file__),input_sha256=inputs,
        model_weights_sha256=weights_sha,model_class=type(model).__name__,model_parameters=sum(p.numel() for p in model.parameters()),
        selection_rows=len(selected),qids=len(qpaths),model_calls_remote=0,local_neural_inference_pairs=sum(v['candidate_count'] for v in rankings.values()),
        timings=timings,total_seconds=time.time()-start))
    print('SEALED',len(selected),'selection rows',flush=True)

def evaluate():
    seal=read(RUN/'selection_seal.json')
    assert sha(RUN/'selections.json')==seal['selections_sha256'] and sha(RUN/'rankings.json')==seal['rankings_sha256']
    assert all(sha(ROOT/p)==h for p,h in seal['input_sha256'].items())
    # Gold first enters here, after all rankings and selections were sealed.
    mapping=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    rows=read(RUN/'selections.json');rankings=read(RUN/'rankings.json')
    texts=read(H3/'shared.json')['texts'];pack=Packer(texts)
    h1={r['query_id']:r for r in read(ROOT/'experiments/h1_evidence_retention/per_query.json')}
    baseline_bad=set()
    for r in rows:
        q=r['query_id'];gold=set(mapping[q]['doc_ids']);hit=gold & {chunks[c]['full_doc_id'] for c in r['selected_chunk_ids']}
        r.update(gold_doc_ids=sorted(gold),gold_hits=sorted(hit),gold_misses=sorted(gold-hit),recall=len(hit)/len(gold),complete=hit==gold)
        assert len(r['selected_chunk_ids'])<=r['global_k']
        if r['budget']=='original':assert r['prompt_tokens']<=r['cap']
        elif r['budget']=='double':assert r['prompt_tokens']<=2*r['cap']
        if r['family']=='native_grid' and r['anchor_k']=='3' and r['global_k']==30 and r['budget']=='original':
            assert r['recall']==h1[q]['stages']['rendered_context']['recall']
            if not r['complete']:baseline_bad.add(q)
    assert len(baseline_bad)==30
    write(RUN/'evaluated.json',rows)
    groups={}
    def key(r):return (r['family'],r.get('method','Native'),r['anchor_k'],r['global_k'],r['budget'])
    for r in rows:groups.setdefault(key(r),[]).append(r)
    summaries=[]
    for k,rr in groups.items():
        assert len(rr)==66
        sums=dict(zip(['family','method','anchor_k','global_k','budget'],k))
        recovered=sorted([r['query_id'] for r in rr if r['complete'] and r['query_id'] in baseline_bad],key=int)
        regressed=sorted([r['query_id'] for r in rr if not r['complete'] and r['query_id'] not in baseline_bad],key=int)
        sums.update(macro_recall=sum(r['recall'] for r in rr)/66,micro_recall=sum(len(r['gold_hits']) for r in rr)/162,
            complete=sum(r['complete'] for r in rr),complete_rate=sum(r['complete'] for r in rr)/66,
            recovered_original30=recovered,recovered_count=len(recovered),regressed_original36=regressed,regressed_count=len(regressed),
            mean_prompt_tokens=sum(r['prompt_tokens'] for r in rr)/66,mean_chunks=sum(len(r['selected_chunk_ids']) for r in rr)/66,
            prompt_cap_exceeded=sum(r['prompt_tokens']>r['cap'] for r in rr))
        summaries.append(sums)
    write(RUN/'summary.json',summaries)
    # Oracle min-document repair: one missing doc requires at least one changed slot.
    # If a feasible construction attains that LB, minimality is proved even though
    # we do not optimize all possible semantic witness combinations.
    oracle=[]
    for qp in sorted((H3/'inputs').glob('*.json'),key=lambda p:int(p.stem)):
        q=read(qp);qid=q['query_id'];orig=q['original_ids'];gold=set(mapping[qid]['doc_ids']);covered={chunks[c]['full_doc_id'] for c in orig}
        missing=sorted(gold-covered);pool=[r['chunk_id'] for r in q['global_rank']]
        pool_by_doc={d:[c for c in pool if chunks[c]['full_doc_id']==d] for d in gold}
        assert all(pool_by_doc.values())
        cost=lambda c:len(pack.enc.encode(tokens_only.csv_text([[10,texts[c]]]),disallowed_special=()))
        needed=[min(pool_by_doc[d],key=lambda c:(cost(c),c)) for d in missing]
        replaceable=sorted([i for i,c in enumerate(orig) if chunks[c]['full_doc_id'] not in gold],key=lambda i:(-cost(orig[i]),i))
        repaired=list(orig);replacements=[]
        for slot,c in zip(replaceable,sorted(needed,key=lambda c:(-cost(c),c))):
            replacements.append(dict(slot=slot,old=orig[slot],new=c));repaired[slot]=c
        assert len(replacements)==len(missing)
        nt=pack.count(q,repaired);feasible=nt<=q['original_prompt_tokens']
        assert gold<={chunks[c]['full_doc_id'] for c in repaired}
        # Candidate-only all-indexed-Gold capacity vs any-chunk-per-doc definition.
        all_gold=[c for c in pool if chunks[c]['full_doc_id'] in gold]
        one_each=[min(pool_by_doc[d],key=lambda c:(cost(c),c)) for d in sorted(gold)]
        oracle.append(dict(query_id=qid,baseline_missing=missing,lower_bound_replacements=len(missing),
            feasible_at_lower_bound=feasible,min_replacements=len(missing) if feasible else None,
            replacement_slots=replacements,repaired_ids=repaired,repaired_prompt_tokens=nt,original_cap=q['original_prompt_tokens'],
            one_chunk_per_gold_tokens=pack.count(q,one_each),all_candidate_gold_chunks=len(all_gold),all_candidate_gold_tokens=pack.count(q,all_gold)))
        pack.cache.clear()
    write(RUN/'oracle_repair.json',oracle)
    buckets={}
    configs={}
    # Different unions are diagnostic recoverability envelopes, never a selector.
    conditions={
      'anchor_only_fixed':lambda r:r['family']=='native_grid' and r['global_k']==30 and r['budget']=='original',
      'global_only_fixed':lambda r:r['family']=='native_grid' and r['anchor_k']=='3' and r['budget']=='original',
      'native_grid_fixed':lambda r:r['family']=='native_grid' and r['budget']=='original',
      'ranking_fixed':lambda r:r['family']=='ranking' and r['budget']=='original',
      'all_fixed':lambda r:r['budget']=='original',
      'all_double':lambda r:r['budget']=='double',
      'all_uncapped':lambda r:r['budget']=='uncapped',
      'native_all_budgets':lambda r:r['family']=='native_grid',
      'all_configs':lambda r:True}
    for name,test in conditions.items():
        recover={r['query_id'] for r in rows if test(r) and r['complete']} & baseline_bad
        buckets[name]=dict(recovered=sorted(recover,key=int),n=len(recover),remaining=sorted(baseline_bad-recover,key=int),
            fraction_of_original30=len(recover)/30,fraction_of_all66=len(recover)/66)
    perq=[]
    for qid in sorted(h1,key=int):
        rr=[r for r in rows if r['query_id']==qid]
        perq.append(dict(query_id=qid,original_incomplete=qid in baseline_bad,
            recovered_fixed_by_native=any(r['family']=='native_grid' and r['budget']=='original' and r['complete'] for r in rr),
            recovered_fixed_by_ranking=any(r['family']=='ranking' and r['budget']=='original' and r['complete'] for r in rr),
            successful_configurations=[{k:r[k] for k in ['family','anchor_k','global_k','budget']+(['method'] if 'method' in r else [])} for r in rr if r['complete']],
            bm25_gold_ranks={d:min(i+1 for i,c in enumerate(sorted(rankings[qid]['bm25'],key=lambda c:(-rankings[qid]['bm25'][c],list(rankings[qid]['bm25']).index(c)))) if chunks[c]['full_doc_id']==d) for d in mapping[qid]['doc_ids']},
            ce_gold_ranks={d:min(i+1 for i,c in enumerate(sorted(rankings[qid]['tinybert'],key=lambda c:(-rankings[qid]['tinybert'][c],list(rankings[qid]['tinybert']).index(c)))) if chunks[c]['full_doc_id']==d) for d in mapping[qid]['doc_ids']}))
    write(RUN/'recovery.json',dict(original_incomplete=sorted(baseline_bad,key=int),buckets=buckets,per_question=perq))
    # CSV for every configuration and every query, including failures/regressions.
    for filename,data in [('summary.csv',summaries),('per_query.csv',rows)]:
        fields=sorted({k for r in data for k in r})
        with (RUN/filename).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for r in data:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
    assert all(sha(ROOT/p)==h for p,h in seal['input_sha256'].items())
    validation=dict(status='PASS',selection_rows=len(rows),unique_configs=len(groups),queries=66,reference_units=162,
        original_replay_all66=True,global_replay_all66=True,fixed_budget_constraints=True,
        oracle_lower_bound_attained=sum(r['feasible_at_lower_bound'] for r in oracle),
        oracle_repair_changed_original30={str(k):sum(r['min_replacements']==k for r in oracle if r['baseline_missing']) for k in range(1,8)},
        all_gold_fits=sum(r['all_candidate_gold_tokens']<=r['original_cap'] and r['all_candidate_gold_chunks']<=30 for r in oracle),
        selection_seal_verified=True,protected_inputs_unchanged=True,no_remote_model_calls=True,
        semantic_sufficiency_verified=False,code_sha256=sha(__file__))
    write(RUN/'validation.json',validation)
    print(json.dumps(dict(validation=validation,recovery=buckets),ensure_ascii=False,indent=2))

if __name__=='__main__':
    assert len(sys.argv)==2 and sys.argv[1] in ['select','evaluate']
    globals()[sys.argv[1]]()
