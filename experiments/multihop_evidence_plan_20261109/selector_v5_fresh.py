"""Fresh paired development evaluation for the frozen v5 matcher."""
import argparse
from collections import Counter, defaultdict
import json
from math import comb
import random

from evaluate import fact_covered,read,sha,write
from selector_ablation import RUN,inputs,pack,tokens
import selector_auto as auto
import selector_auto_answers as answer
import selector_auto_strict as strict
import selector_auto_v4 as api
import selector_v5 as v5
from selector_proxy import map_candidates

OUT=v5.OUT/'fresh'
ARMS=('A','v4','v5')
N=30


def sample():
    old=read(RUN/'selector_auto/sample.json')
    excluded=set(old['excluded'])|set(old['ids'])
    groups=defaultdict(list)
    for r in read(RUN/'data/dev_evaluation.json'):
        qid=str(r['qid'])
        if qid not in excluded:
            groups[r['question_type']].append(qid)
    total=sum(map(len,groups.values()))
    quotas={k:N*len(v)//total for k,v in groups.items()}
    for k in sorted(groups,key=lambda k:(-(N*len(groups[k])%total),k))[:N-sum(quotas.values())]:
        quotas[k]+=1
    rng=random.Random(v5.SEED)
    ids=[q for k in sorted(groups) for q in rng.sample(sorted(groups[k],key=int),quotas[k])]
    split=read(RUN/'data/split_manifest.json')
    assert len(ids)==len(set(ids))==N and not set(ids)&excluded
    assert set(ids)<=set(map(str,split['dev_ids'])) and not set(ids)&set(map(str,split['test_ids']))
    result=dict(ids=ids,seed=v5.SEED,quotas=quotas,excluded=sorted(excluded,key=int),
                population={k:len(v) for k,v in groups.items()})
    auto.frozen(OUT/'sample.json',result)
    return ids


def extract(ids,traces):
    api.OUT=OUT/'extraction'
    questions={q:traces[q]['question'] for q in ids}
    items=list(questions.items())
    batches=[dict(items[i:i+5]) for i in range(0,len(items),5)]
    def invoke(item):
        i,batch=item
        parsed=v5.dispatch('batch',str(i),auto.EXTRACT,batch)
        return {q:parsed[q] for q in batch if isinstance(parsed,dict) and q in parsed}
    raw={q:r for x in v5.parallel(invoke,enumerate(batches)) for q,r in x.items()}
    old={}
    for q,text in questions.items():
        adapted,error=api.validate(text,raw.get(q))
        old[q]=dict(question=text,extraction=raw.get(q),adapted=adapted,error=error)
    repaired=dict(v5.parallel(api.repair,((q,r,{}) for q,r in old.items())))
    api.OUT=OUT/'extraction_semantic'
    audit=api.audit_all(repaired,{})
    flagged=[(q,r,audit[q]) for q,r in repaired.items() if q in audit and audit[q].get('error') is True]
    revised={**repaired,**dict(v5.parallel(api.repair,flagged))}
    write(OUT/'extraction.json',revised)
    write(OUT/'extraction_semantic_audit.json',audit)
    return revised


def select():
    ids=sample()
    ev,traces,chunks,bodies=inputs()
    evidence={str(r['qid']):r['evidence'] for r in ev}
    records=extract(ids,traces)
    api.OUT=OUT
    locations={q:v5.locate(r['adapted'],traces[q]['stages']['reranked100'],chunks) if r['adapted'] else {}
               for q,r in records.items()}
    judgments=dict(v5.parallel(lambda q:v5.classify(q,locations[q],records,chunks,'fresh'),ids))
    cases={}
    for q,r in records.items():
        pool=traces[q]['stages']['reranked100']
        matches=map_candidates(r['adapted'],pool,chunks) if r['adapted'] else {}
        v4_proxy={cid:set(m) for cid,m in matches.items()} if matches else None
        bounded=v5.bound_support(judgments[q],r,pool)
        v5_proxy=v5.proxy(k.split(':',1) for k in bounded)
        arms={}
        for arm,proxy in [('A',None),('v4',v4_proxy),('v5',v5_proxy)]:
            chosen,_,context,spans=pack(pool,chunks,bodies,6000,proxy=proxy or None)
            length=tokens(context)
            assert length<=6000
            if arm=='A':
                assert context==traces[q]['context']
            arms[arm]=dict(selected=chosen,context=context,tokens=length,hits=[
                fact_covered(f,spans,bodies) for f in evidence[q]])
        cases[q]=dict(question=r['question'],arms=arms,locations=locations[q],judgments=judgments[q],
                      accepted_pairs=list(bounded))
    auto.frozen(OUT/'selection_dev.json',cases)
    return cases


def summarize(cases):
    plan=read(OUT/'reader_plan.json')
    strict_ratings=read(OUT/'strict_ratings.json')
    counts={a:Counter(planned=N) for a in ARMS}
    rows={}
    for q,case in cases.items():
        rows[q]={}
        for arm in ARMS:
            ctx=case['arms'][arm]
            before=case['arms']['A']['hits']
            c=counts[arm]
            c.update(dict(gold_hits=sum(ctx['hits']),gold_complete=bool(ctx['hits']) and all(ctx['hits']),
                          gold_facts=len(ctx['hits']),gold_questions=bool(ctx['hits']),
                          gold_gained=sum(y and not x for x,y in zip(before,ctx['hits'])),
                          gold_lost=sum(x and not y for x,y in zip(before,ctx['hits'])),
                          changed=ctx['context']!=case['arms']['A']['context']))
            key=plan['mapping'][q][arm]
            reader=OUT/'receipts/reader'/f'{key}.json'
            grade=OUT/'receipts/grade'/f'{key}.json'
            output=read(reader) if reader.exists() else {}
            r=strict_ratings.get(key)
            support=read(grade).get('parsed') if grade.exists() else None
            checks=[]
            if support:
                import re
                blocks=dict(re.findall(r'^\[Source ([^\]]+)\]\n(.*?)(?=^\[Source |\Z)',ctx['context'],re.M|re.S))
                for w in support.get('witnesses') or []:
                    if isinstance(w,dict):
                        cid=str(w.get('source_id') or '').strip('[]').removeprefix('Source ')
                        checks.append(v5.quote_present(v5.normalize(str(w.get('quote') or '')),
                                                       v5.normalize(blocks.get(cid,''))))
            correct=r.get('correct') if r else None
            supported=(correct and support['fully_supported'] and
                (not ctx['hits'] or bool(checks) and all(checks))) if r and support else None
            c.update(dict(generated=output.get('status')=='returned',rated=correct is not None,
                          supported_rated=supported is not None,
                          correct=correct is True,correct_supported=supported is True))
            rows[q][arm]=dict(key=key,correct=correct,supported=supported,strict=r,
                              support=support,quote_checks=checks,answer=output.get('output'))
    paired={}
    for baseline in ('A','v4'):
        paired[baseline]={}
        for field in ('correct','supported'):
            c=Counter()
            for row in rows.values():
                a,b=row[baseline][field],row['v5'][field]
                c['unrated' if None in (a,b) else 'improved' if b>a else 'degraded' if b<a else 'tied']+=1
            n=c['improved']+c['degraded']
            p=min(1,2*sum(comb(n,k) for k in range(min(c['improved'],c['degraded'])+1))/2**n)
            paired[baseline][field]=dict(c,exact_mcnemar_p=p)
    cost={}
    for path in OUT.rglob('attempts'):
        for kind in path.iterdir():
            receipts=[read(p) for p in kind.glob('*.json')]
            usage=[r['usage'] for r in receipts if isinstance(r.get('usage'),dict)]
            cost[str(kind.relative_to(OUT))]=dict(attempts=len(receipts),with_usage=len(usage),
                tokens={k:sum(u.get(k) or 0 for u in usage) for k in ('prompt_tokens','completion_tokens','total_tokens')})
    write(OUT/'summary.json',dict(counts=counts,paired=paired,cost=cost,rows=rows))
    print(json.dumps(dict(counts=counts,paired=paired,cost=cost),ensure_ascii=False),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sample-only',action='store_true')
    parser.add_argument('--summary-only',action='store_true')
    args=parser.parse_args()
    sample()
    if args.sample_only:
        return
    if args.summary_only:
        summarize(read(OUT/'selection_dev.json'))
        return
    diag=v5.OUT/'summary.json'
    assert diag.exists()
    auto.frozen(OUT/'protocol.json',dict(reader=auto.GENERATOR,reader_cap=1200,budget=6000,
        model=auto.CFG['MODEL_NAME'],temperature=0,diagnostic_summary_sha256=sha(diag),
        matcher_sha256=sha(v5.__file__),sample_sha256=sha(OUT/'sample.json'),runner_sha256=sha(__file__)))
    cases=read(OUT/'selection_dev.json') if (OUT/'selection_dev.json').exists() else select()
    auto.OUT=answer.OUT=strict.OUT=OUT
    answer.ARMS=ARMS
    answer.reader_and_grade(cases)
    strict.evaluate()
    summarize(cases)


if __name__=='__main__':
    main()
