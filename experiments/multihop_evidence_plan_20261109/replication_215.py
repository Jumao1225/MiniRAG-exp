"""Run the frozen 215-question replication with resumable stage receipts."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random

from evaluate import read, sha, write
from selector_ablation import RUN, pack, tokens
import selector_auto as auto
import selector_auto_v4 as api
import selector_v5 as v5
import selector_v5_fresh as fresh
import selector_v5_unified as unified

OUT=RUN/'replication_215'
BASE=OUT.parents[2]
FRESH=v5.OUT/'fresh'
REVIEW=v5.OUT/'unified_review'
ARMS=('A','locator','v5')
SEED=20261112


def mark(stage, **kwargs):
    write(OUT/'status.json',dict(stage=stage,updated_utc=datetime.now(timezone.utc).isoformat(),**kwargs))


def preflight():
    manifest=read(OUT/'manifest.json')
    assert not manifest['test_set_unlocked'] and tuple(manifest['arms'])==ARMS
    for filename,digest in manifest['source_sha256'].items():
        assert sha(BASE/filename)==digest,filename
    queries=read(OUT/'queries.json')
    assert all(set(r)=={'qid','question'} for r in queries)
    ids=[str(r['qid']) for r in queries]
    assert ids==manifest['ids'] and len(set(ids))==215
    old=read(RUN/'selector_auto/sample.json')
    omitted=set(old['ids'])|set(old['excluded'])|set(read(FRESH/'sample.json')['ids'])
    split=read(RUN/'data/split_manifest.json')
    assert len(omitted)==190 and set(ids)==set(map(str,split['dev_ids']))-omitted
    assert not set(ids)&set(map(str,split['test_ids'])) and len(split['test_ids'])==2151
    assert all(str(q) in split['group_ids'] for q in ids)
    reader=read(REVIEW/'reader_plan.json')
    assert reader['provider']==auto.CFG['MODEL_BASE_URL'] and reader['model']==auto.CFG['MODEL_NAME']
    assert reader['temperature']==0 and reader['cap']==1200 and auto.CFG.get('MODEL_API_KEY')
    support=read(REVIEW/'single_review_protocol.json')
    retrieval=read(RUN/'retrieval_seal.json')
    assert sha(RUN/'retrieval_manifest.json')==retrieval['manifest_sha256']
    assert sha(RUN/'chunks.json')==read(RUN/'retrieval_manifest.json')['chunks_sha256']
    traces={}
    for query in queries:
        q=str(query['qid']); path=RUN/'traces'/f'{q}.json'
        assert sha(path)==retrieval['trace_hashes'][q]
        trace=read(path)
        assert trace['question']==query['question'] and len(set(trace['stages']['reranked100']))==100
        traces[q]=trace
    files=[OUT/'manifest.json',OUT/'queries.json',OUT/'PLAN.md',RUN/'retrieval_seal.json',
           RUN/'data/split_manifest.json',REVIEW/'reader_plan.json',REVIEW/'single_review_protocol.json']
    auto.frozen(OUT/'execution_protocol.json',dict(inputs={str(p.relative_to(BASE)):sha(p) for p in files},
        adapter_sha256=sha(__file__),seed=SEED,arms=list(ARMS),questions=len(ids),budget=6000,
        reader=dict(model=reader['model'],provider=reader['provider'],temperature=0,
                    max_tokens=reader['cap'],prompt=reader['prompt']),
        scoring=dict(correct=unified.CORRECT,support=support['prompt'],support_cap=support['cap'],
          correct_batch_size=8,correct_cap=3000,support_batch_size=1),
        bootstrap=dict(replicates=10000,seed=SEED,confidence=.95),
        failure_policy='Retry unchanged payloads through the existing clients. Reader failure counts as no correct or supported answer; missing or disputed evaluations require adjudication before inference.'))
    return ids,traces


def selection(ids,traces):
    path=OUT/'selection.json'
    if path.exists():
        rows=read(path)
        assert list(rows)==ids
        return rows
    fresh.OUT=OUT
    extracted=OUT/'extraction.json'
    if extracted.exists():
        records=read(extracted)
    else:
        mark('extraction',questions=len(ids))
        records=fresh.extract(ids,traces)
    assert list(records)==ids
    chunks={c['id']:c for c in read(RUN/'chunks.json')}
    root=BASE.parents[1]
    docs={r['url']:r['body'] for r in read(root/'dataset/MultiHop-RAG/raw/corpus.json')}
    bodies={r['id']:docs[r['url']] for r in read(root/'dataset/MultiHop-RAG/document_manifest.json')}
    assert all(bodies[c['doc_id']][c['start']:c['end']]==c['body'] for c in chunks.values())
    proposals={q:v5.locate(records[q]['adapted'],traces[q]['stages']['reranked100'],chunks)
               if records[q]['adapted'] else {} for q in ids}
    api.OUT=OUT
    mark('support_matching',questions=len(ids))
    judges=dict(v5.parallel(lambda q:v5.classify(q,proposals[q],records,chunks,'replication'),ids))
    rows={}
    for q in ids:
        trace=traces[q]
        pool=trace['stages']['reranked100']
        loose=v5.proxy((idx,cid) for idx,cids in proposals[q].items() for cid in cids)
        bound=v5.bound_support(judges[q],records[q],pool)
        strict=v5.proxy(k.split(':',1) for k in bound)
        arms={}
        for a,proxy in [('A',None),('locator',loose),('v5',strict)]:
            chosen,_,context,spans=pack(pool,chunks,bodies,6000,proxy=proxy or None)
            length=tokens(context)
            assert length<=6000 and set(chosen)<=set(pool)
            if a=='A':
                assert context==trace['context'] and chosen==trace['stages']['selected']
            arms[a]=dict(selected=chosen,context=context,tokens=length)
        rows[q]=dict(question=trace['question'],arms=arms,locations=proposals[q],
                     judgments=judges[q],accepted_pairs=list(bound))
    auto.frozen(path,rows)
    auto.frozen(OUT/'selection_seal.json',dict(selection_sha256=sha(path),
                extraction_sha256=sha(extracted),protocol_sha256=sha(OUT/'execution_protocol.json')))
    return rows


def generate(cases):
    config=read(OUT/'execution_protocol.json')['reader']
    plan={}
    jobs={}
    rng=random.Random(SEED)
    for q,row in cases.items():
        order=list(ARMS)
        rng.shuffle(order)
        for a in order:
            text=f"Question: {row['question']}\n\n{row['arms'][a]['context']}"
            key=sha256(text.encode()).hexdigest()
            jobs.setdefault(key,text)
            plan.setdefault(q,{})[a]=key
    auto.frozen(OUT/'reader_plan.json',dict(mapping=plan,order=list(jobs),
                 selection_sha256=sha(OUT/'selection.json'),config=config))
    auto.OUT=OUT
    mark('reader',logical_jobs=645,unique_jobs=len(jobs))
    def invoke(item):
        key,text=item
        return key,auto.call('reader',key,config['prompt'],text,config['max_tokens'])
    replies=dict(v5.parallel(invoke,jobs.items()))
    if any(r['status']!='returned' for r in replies.values()):
        missing=[(k,jobs[k]) for k,r in replies.items() if r['status']!='returned'
                 and r.get('http_status') not in (400,401,403,404)]
        replies.update(v5.parallel(invoke,missing))
    assert all(r.get('model')==config['model'] for r in replies.values() if r['status']=='returned')
    auto.frozen(OUT/'reader_completion.json',dict(
        returned=[k for k,r in replies.items() if r['status']=='returned'],
        failed=[k for k,r in replies.items() if r['status']!='returned'],
        reader_plan_sha256=sha(OUT/'reader_plan.json')))
    return plan,replies


def score(cases,plan,replies):
    protocol=read(OUT/'execution_protocol.json')['scoring']
    refs={str(r['qid']):r for r in read(RUN/'data/dev_evaluation.json') if str(r['qid']) in cases}
    assert set(refs)==set(cases) and Counter(r['question_type'] for r in refs.values())==read(OUT/'manifest.json')['question_types']
    correct={}
    support={}
    for q,arms in plan.items():
        for a,key in arms.items():
            if replies[key]['status']!='returned':
                continue
            item=dict(question=cases[q]['question'],response=replies[key]['output'])
            correct[key]=dict(item,reference=refs[q]['answer'])
            support[key]=dict(item,context=cases[q]['arms'][a]['context'])
    auto.frozen(OUT/'scoring_seal.json',dict(correct=unified.digest(correct),
                  support=unified.digest(support),reader_completion=sha(OUT/'reader_completion.json')))
    unified.OUT=OUT
    mark('scoring',unique_answers=len(correct))
    unified.score_cases('correct',protocol['correct'],correct,8,3000,
        lambda x:isinstance(x,dict) and type(x.get('correct')) is bool)
    raw=unified.score_cases('support_single',protocol['support'],support,1,protocol['support_cap'],
        lambda x:isinstance(x,dict) and type(x.get('supported')) is bool and
            x.get('citation') in ('accurate','inaccurate','missing','not_applicable'))
    # One-item requests may return the same schema directly rather than wrapped in "0".
    recovered=[]
    for key,data in support.items():
        if key in raw:
            continue
        receipt=read(OUT/'receipts/support_single'/f'{unified.digest({"0":data})}.json')
        obj=receipt.get('parsed') or {}
        if type(obj.get('supported')) is bool and obj.get('citation') in (
                'accurate','inaccurate','missing','not_applicable'):
            raw[key]=obj
            recovered.append(key)
    write(OUT/'support_single_recovered.json',raw)
    write(OUT/'flat_recovered_keys.json',recovered)
    mark('review_pending',unique_answers=len(correct),scored_support=len(raw))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args()
    ids,traces=preflight()
    if args.preflight:
        print(f'Verified {len(ids)} development questions, original ranks, model and hashes.')
        return
    cases=selection(ids,traces)
    completed=OUT/'reader_completion.json'
    if completed.exists():
        plan=read(OUT/'reader_plan.json')['mapping']
        keys=set(read(completed)['returned'])|set(read(completed)['failed'])
        assert keys=={k for arms in plan.values() for k in arms.values()}
        replies={k:read(OUT/'receipts/reader'/f'{k}.json') for k in keys}
        auto.OUT=OUT
    else:
        plan,replies=generate(cases)
    score(cases,plan,replies)


if __name__=='__main__':
    main()
