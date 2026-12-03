"""Paired original/restored/placebo experiment; original MiniRAG is read-only."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import copy
import csv
import gzip
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import random
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
RUN=BASE/'runs/v1'
H1=ROOT/'experiments/h1_evidence_retention'
AUDIT=ROOT/'experiments/motivation_audit'
SEED=20261016


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def vh(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.pending')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(temporary,path)
def csv_text(rows):
    buffer=io.StringIO();csv.writer(buffer).writerows(rows);return buffer.getvalue()
def load_trace(path):
    with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
def init_tokens():
    folder=ROOT/'experiments/evidence_loss_ablation/cache/tiktoken'
    file=folder/hashlib.sha1(b'https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken').hexdigest()
    assert sha(file)=='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    os.environ['TIKTOKEN_CACHE_DIR']=str(folder)
    import tiktoken
    return tiktoken.get_encoding('o200k_base')
def config():
    from dotenv import dotenv_values
    cfg=dotenv_values(ROOT/'.env',encoding='utf-8-sig')
    return cfg,cfg['MODEL_BASE_URL'].rstrip('/'),cfg['MODEL_NAME']
def prompt_template():
    env={};exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'),'trusted/prompt.py','exec'),env)
    return env['PROMPTS']['rag_response']
def payload(question,context,model):
    return dict(model=model,messages=[dict(role='system',content=prompt_template().format(
        context_data=context,response_type='Multiple Paragraphs')),dict(role='user',content=question)],
        temperature=0,max_tokens=4096)
def coverage(ids,gold,chunks):
    hits={chunks[c]['full_doc_id'] for c in ids}&set(gold)
    return dict(recall=len(hits)/len(gold),hits=sorted(hits),misses=sorted(set(gold)-hits))


def fit_prefix(stream,measure,target):
    """Find a verbatim character prefix with an exact serialized token count."""
    cache={}
    def count(n):
        if n not in cache:cache[n]=measure(stream[:n])
        return cache[n]
    if count(0)>target or count(len(stream))<target:return None
    low,high=0,len(stream)
    while high-low>1:
        middle=(low+high)//2
        if count(middle)<=target:low=middle
        else:high=middle
    for n in range(max(0,low-160),min(len(stream),high+160)+1):
        if count(n)==target:return stream[:n]
    return None


def stream_from(ids,chunks):
    return '\n\n'.join(chunks[c]['content'] for c in ids)


def prepare():
    encoder=init_tokens();tokens=lambda text:len(encoder.encode(text,disallowed_special=()))
    _,provider,model=config()
    h1_manifest=read(H1/'manifest.json')
    assert all(sha(ROOT/p)==h for p,h in h1_manifest['input_sha256'].items())
    rows=read(H1/'per_query.json');cohort=[r for r in rows if not r['stages']['rendered_context']['complete']]
    assert len(cohort)==30
    chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    documents=read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    support=read(AUDIT/'support_mapping.json')
    gold_questions=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    all_ids=sorted(chunks)
    initial_hashes={p:h for p,h in h1_manifest['input_sha256'].items()}
    for path in [Path(__file__),ROOT/'reproduce/evaluate_results.py',H1/'per_query.json',H1/'manifest.json']:
        initial_hashes[str(path.relative_to(ROOT))]=sha(path)
    specs=[];jobs=[];audit=[]
    for r in cohort:
        qid=r['query_id'];rng=random.Random(SEED+int(qid));gold=set(r['gold_doc_ids'])
        tp=AUDIT/'traces/clean'/f'{qid}.json.gz';saved=load_trace(tp)
        initial_hashes[str(tp.relative_to(ROOT))]=sha(tp)
        original=saved['final_context'];selected=saved['selected_chunk_ids']
        contents=[chunks[c]['content'] for c in selected]
        prefix=original.split('-----Sources-----',1)[0]
        def context(texts):return prefix+'-----Sources-----\n```csv\n'+csv_text([['id','content']]+list(enumerate(texts)))+'\n```\n'
        assert context(contents)==original
        question=r['question'];a_payload=payload(question,original,model)
        prompt_count=lambda texts:sum(tokens(m['content']) for m in payload(question,context(texts),model)['messages'])
        target=prompt_count(contents)
        gold_chunks=sorted([c for c in all_ids if chunks[c]['full_doc_id'] in gold],
            key=lambda c:(chunks[c]['full_doc_id'],chunks[c]['chunk_order_index']))
        needed=[c for c in gold_chunks if c not in selected]
        # Source review identified these non-Gold conversations as potentially
        # useful alternatives to the questioned event; retain them in every arm.
        protected_dates={'9':['20260319_16:00'],'12':['20260522_20:00']}.get(qid,[])
        protected_docs={did for did,doc in documents.items()
            if any('Time: '+date in doc['content'] for date in protected_dates)}
        non_gold_slots=[i for i,c in enumerate(selected)
            if chunks[c]['full_doc_id'] not in gold|protected_docs]
        # Large original rows minimize required balancing and token displacement.
        tie={i:rng.random() for i in non_gold_slots}
        non_gold_slots.sort(key=lambda i:(-tokens(csv_text([[i,contents[i]]])),tie[i]))
        needed.sort(key=lambda c:(-tokens(chunks[c]['content']),c))
        slots=non_gold_slots[:len(needed)]
        assert len(slots)==len(needed) and len(non_gold_slots)>len(slots)
        balance=non_gold_slots[len(slots)]
        pool=[c for c in all_ids if chunks[c]['full_doc_id'] not in gold and c not in selected]
        rng.shuffle(pool)
        b=list(contents);c=list(contents);changes=[]
        for slot,new_id in zip(slots,needed):
            gold_text=chunks[new_id]['content'];old_id=selected[slot]
            row_count=lambda text:tokens(csv_text([[slot,text]]))
            old_target=row_count(contents[slot]);base_count=row_count(gold_text)
            filler_text='';filler_ids=[]
            if base_count<old_target:
                filler_ids=[old_id]+pool[:8]
                natural_stream=stream_from(filler_ids,chunks)
                filler=fit_prefix(natural_stream,lambda text:row_count(gold_text+'\n\n'+text),old_target)
                if filler is not None:
                    filler_text=filler;b[slot]=gold_text+'\n\n'+filler
                else:b[slot]=gold_text
            else:b[slot]=gold_text
            # C substitutes only non-Gold text in exactly the same row and length.
            placebo=None
            for attempt in range(40):
                placebo_ids=pool[:8];pool=pool[8:]+placebo_ids
                placebo_stream=stream_from(placebo_ids,chunks)
                placebo=fit_prefix(placebo_stream,row_count,row_count(b[slot]))
                if placebo is not None:break
            assert placebo is not None, ('placebo length unavailable',qid,slot)
            c[slot]=placebo
            changes.append(dict(slot=slot,removed_chunk_id=old_id,restored_chunk_id=new_id,
                original_row_tokens=old_target,restored_row_tokens=row_count(b[slot]),
                placebo_row_tokens=row_count(c[slot]),gold_text_verbatim=True,
                B_non_gold_filler_ids=filler_ids,B_non_gold_filler_text=filler_text,
                C_source_stream_ids=placebo_ids,C_verbatim_prefix_text=placebo))
        # The same non-Gold balancing row is used in B/C; A stays byte-identical.
        assert prompt_count(b)==prompt_count(c), ('row boundary token drift',qid)
        before_balance=prompt_count(b)
        balance_ids=[selected[balance]]+pool[:20]
        if before_balance!=target:
            balance_stream=stream_from(balance_ids,chunks)
            def balance_count(text):
                texts=list(b);texts[balance]=text;return prompt_count(texts)
            fitted=fit_prefix(balance_stream,balance_count,target)
            assert fitted is not None, ('global budget fitting failed',qid,before_balance,target)
            b[balance]=c[balance]=fitted
        assert prompt_count(b)==prompt_count(c)==target
        assert all(contents[i]==b[i]==c[i] for i in range(30) if i not in slots+[balance])
        assert all(contents[i]==b[i]==c[i] for i,x in enumerate(selected) if chunks[x]['full_doc_id'] in gold)
        assert all(chunks[x]['content'] in b[slot] for slot,x in zip(slots,needed))
        b_ids=list(selected)+needed
        c_ids=[x for i,x in enumerate(selected) if i not in slots+[balance]]
        c_ids+=balance_ids+[x for change in changes for x in change['C_source_stream_ids']]
        # Every added C source is non-Gold; original Gold is preserved.
        assert coverage(c_ids,gold,chunks)==coverage(selected,gold,chunks)
        assert coverage(b_ids,gold,chunks)['recall']==1
        def positions(texts):
            return {str(i):tokens(prefix+'-----Sources-----\n```csv\n'+csv_text([['id','content']]+list(enumerate(texts))[:i])) for i in slots}
        pos_a,pos_b,pos_c=positions(contents),positions(b),positions(c)
        assert pos_b==pos_c, ('B/C token-position drift',qid,pos_b,pos_c)
        contexts=dict(A=original,B=context(b),C=context(c))
        origin_cov=coverage(selected,gold,chunks)
        specification=dict(query_id=qid,question=question,gold_doc_ids=sorted(gold),
            target_prompt_tokens_o200k=target,contexts=contexts,changes=changes,balance_slot=balance,
            balance_source_stream_ids=balance_ids,balance_verbatim_prefix_text=b[balance],
            balance_changed=contents[balance]!=b[balance],before_balance_prompt_tokens=before_balance,
            replaced_slots=sorted(slots),positions_o200k=dict(A=pos_a,B=pos_b,C=pos_c),
            evidence=dict(A=origin_cov,B=coverage(b_ids,gold,chunks),C=origin_cov),
            B_all_gold_indexed_chunks=gold_chunks,
            original_trace_sha256=sha(tp))
        specification['protected_non_gold_doc_ids']=sorted(protected_docs)
        specs.append(specification)
        for arm in ['A','B','C']:
            request_payload=payload(question,contexts[arm],model)
            jobs.append(dict(query_id=qid,arm=arm,payload=request_payload,payload_sha256=vh(request_payload),
                prompt_tokens_o200k=target,context_sha256=vh(contexts[arm])))
        audit.append(dict(query_id=qid,question=question,gold_answer=gold_questions[qid]['answer'],
            gold_evidence_units=support[qid]['evidence_units'],
            all_gold_sources=[dict(chunk_id=x,content=chunks[x]['content'],doc_id=chunks[x]['full_doc_id']) for x in gold_chunks],
            original_context=original))
        print(f'prepared Q{qid}: {len(needed)} Gold chunks; A/B/C prompt={target}; B/C positions exact',flush=True)
    reconcile=dict(queries=66,gold_references=162,hits=122,missing=40,
        macro_recall=sum(r['stages']['rendered_context']['recall'] for r in rows)/66,
        micro_recall=122/162,cohort_queries=30,cohort_gold_references=sum(len(r['gold_doc_ids']) for r in cohort),
        cohort_hits=sum(len(r['stages']['rendered_context']['hits']) for r in cohort),
        cohort_macro_recall=sum(r['stages']['rendered_context']['recall'] for r in cohort)/30)
    rng=random.Random(SEED);query_ids=[r['query_id'] for r in cohort];rng.shuffle(query_ids)
    orders=list(itertools.permutations('ABC'))*5;rng.shuffle(orders)
    index={(j['query_id'],j['arm']):j for j in jobs}
    ordered=[index[qid,arm] for qid,order in zip(query_ids,orders) for arm in order]
    plan=dict(run='v1',seed=SEED,provider=provider,model=model,temperature=0,max_tokens=4096,
        query_ids=[r['query_id'] for r in cohort],planned_calls=90,
        prompt_tokens_o200k_sum=sum(j['prompt_tokens_o200k'] for j in jobs),output_token_upper_bound=90*4096,
        generation_order=[dict(query_id=qid,arm_order=list(order)) for qid,order in zip(query_ids,orders)],
        jobs=ordered,input_sha256=initial_hashes,scoring_script_sha256=sha(ROOT/'reproduce/evaluate_results.py'),
        protocol=dict(primary_metrics=['original lexical EM','original lexical token F1'],
            contrasts=['B-A','B-C','C-A'],primary_test_family=['EM B-A','EM B-C','F1 B-A','F1 B-C'],
            confidence_intervals='question-paired percentile bootstrap 20000 resamples, seed 20261016',
            p_values='two-sided paired sign permutation, 100000 draws (+1 correction); Holm across four primary tests',
            support_review='single-assistant source-based review, arm labels masked where practical; no human truth claim',
            repetitions=1,context_length='exact o200k prompt token equality; provider token differences audited',
            position='same replacement row IDs and exact B/C o200k start offsets; A original unchanged',
            no_gold_metadata_in_generation=True,placebo='verbatim non-Gold source excerpts, not guaranteed semantically irrelevant',
            oracle_scope='restores all indexed chunks of all mapped Gold documents; semantic necessity audited separately'))
    for p,h in initial_hashes.items():assert sha(ROOT/p)==h
    if (RUN/'plan.json').exists():
        assert read(RUN/'plan.json')==plan,'Plan changed; preserve existing run'
    write(RUN/'plan.json',plan);write(RUN/'contexts.json',specs)
    write(RUN/'evaluation_only.json',audit);write(RUN/'h1_reconciliation.json',reconcile)
    write(RUN/'preflight.json',dict(status='PASS',queries=30,calls=90,exact_prompt_token_matches=30,
        exact_BC_position_matches=30,B_gold_recall=1,original_Gold_preserved=True,placebo_gold_recall_unchanged=True,
        plan_sha256=sha(RUN/'plan.json')))
    print(json.dumps({k:v for k,v in plan.items() if k in ['provider','model','planned_calls','prompt_tokens_o200k_sum','output_token_upper_bound']},indent=2))


def generate(max_calls,workers=2,timeout=180):
    import urllib.request
    cfg,provider,model=config();plan=read(RUN/'plan.json')
    assert provider==plan['provider'] and model==plan['model']
    assert read(RUN/'preflight.json')['plan_sha256']==sha(RUN/'plan.json')
    assert all(sha(ROOT/p)==h for p,h in plan['input_sha256'].items())
    key=cfg.get('MODEL_API_KEY') or os.environ.get('MODEL_API_KEY');assert key
    pending=[]
    for job in plan['jobs']:
        p=RUN/'responses'/f"{job['query_id']}_{job['arm']}.json"
        if p.exists():
            previous=read(p);assert previous['payload_sha256']==job['payload_sha256']
            assert previous['status']=='returned','Prior failure/uncertain request: inspect before retry'
            continue
        pending.append(job)
    assert len(pending)<=max_calls
    interval=max(6,float(cfg.get('LLM_REQUEST_INTERVAL') or 6))
    def request(job):
        path=RUN/'responses'/f"{job['query_id']}_{job['arm']}.json"
        receipt={**job,'provider':provider,'status':'started','started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
        write(path,receipt)
        req=urllib.request.Request(provider+'/chat/completions',data=json.dumps(job['payload']).encode(),
            headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        try:
            with urllib.request.urlopen(req,timeout=timeout) as response:raw=response.read().decode('utf-8')
            obj=json.loads(raw);choice=obj['choices'][0];answer=choice['message']['content']
            assert isinstance(answer,str)
            receipt.update(status='returned',raw_response=raw.replace(key,'[REDACTED]'),answer=answer,
                usage=obj.get('usage'),finish_reason=choice.get('finish_reason'),
                response_truncated=choice.get('finish_reason')=='length',
                returned_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
            write(path,receipt);return receipt
        except Exception as exc:
            receipt.update(status='failed',error=str(exc).replace(key,'[REDACTED]'));write(path,receipt)
            return receipt
    print(f'provider={provider}; model={model}; pending={len(pending)}; workers={workers}; interval={interval}s',flush=True)
    failed=False;active={};cursor=0;next_launch=0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while active or (cursor<len(pending) and not failed):
            now=time.monotonic()
            if not failed and cursor<len(pending) and len(active)<workers and now>=next_launch:
                job=pending[cursor];cursor+=1;active[pool.submit(request,job)]=job;next_launch=now+interval
            if active:
                done,_=wait(active,timeout=1,return_when=FIRST_COMPLETED)
                for future in done:
                    job=active.pop(future);result=future.result()
                    print(f"{result['status']} Q{job['query_id']}/{job['arm']} finish={result.get('finish_reason')} usage={result.get('usage',{}).get('total_tokens')}",flush=True)
                    if result['status']!='returned':failed=True
            else:time.sleep(min(1,max(0,next_launch-time.monotonic())))
    if failed:raise RuntimeError('Provider request failed; stopped dispatching, retained receipts; no automatic retry')
    print('All pending requests returned',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['prepare','generate'])
    parser.add_argument('--send',action='store_true');parser.add_argument('--max-calls',type=int)
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    if args.mode=='prepare':prepare()
    else:
        assert args.send and args.max_calls is not None,'Explicit send and call budget required'
        generate(args.max_calls,args.workers)
