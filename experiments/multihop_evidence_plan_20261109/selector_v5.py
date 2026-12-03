"""Frozen-v4 semantic matching experiment. Gold is used only after selection."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import log
import random
import re

from evaluate import fact_covered, read, sha, write
from selector_ablation import RUN, inputs, pack, tokens
import selector_auto_v4 as api
from selector_v5_audit import V4, words
from selector_proxy import normalized
from summarize_selector_answers import normalize, quote_present

OUT = RUN/'selector_auto_v5'
SEED = 20261112
TOP = 2
ARMS = ('A','v4','v5_locator','v5')
GENERIC = set('individual person people company firm entity organization article publication outlet source report reported reporting allegedly alleged accused according states says claim claims discuss discussed suggests indicated information verify check same target named'.split())
JUDGE = """The input is one question and a mapping of short IDs to condition/block pairs. For each pair inspect the complete block, its source/date metadata, and the exact condition and question binding. Return a JSON object keyed by EVERY pair ID. Each value has relation ('supports','refutes','insufficient'), quote (one short exact body excerpt or empty), entity (canonical named target if identifiable, otherwise empty), event (event name or empty), and reason (short). Different entities or events, ambiguous coreference, source mismatch, and missing information are insufficient. Refutes requires a passage explicitly contradicting the same proposition about the same target, with matching source and event. Separate publication from event date. A report of an allegation is evidence that the allegation was made, and distinguish speakers and fact status. For a shared unknown target, state the identified target if the text ties it to the proposition. Do not connect people just because they have the same name. Do not use evidence from other blocks to fill gaps. Quote verbatim."""
AUDIT = """Independently adjudicate every pair in the supplied mapping against the original question, condition and full block. Output only JSON mapping the same short IDs to objects containing relation ('supports','refutes','insufficient'), faithful (boolean about whether the extracted condition reflects the question), quote (short verbatim body quote or empty), and reason. Check source, publication vs event date, entity, event, speaker and polarity. Different identity or event is insufficient. Refutation needs explicit contradiction about the same target proposition. An ambiguous condition can be marked unfaithful. Do not assume other pairs establish missing facts."""


def source_name(text):
    text=normalized(text).strip(" '\u2018\u2019\"")
    text=re.sub(r"[ '\u2018\u2019\"]+(?:article|report|publication|outlet)$",'',text)
    return text.strip(" '\u2018\u2019\"")


def stem(term):
    for suffix in ('ing','ed','es','s'):
        if term.endswith(suffix) and len(term)-len(suffix)>=4:
            return term[:-len(suffix)]
    return term


def anchors(text):
    return {stem(t) for t in words(text)-GENERIC}


def locate(conditions,pool,chunks):
    # IDF overlap on body and title; the outlet is a hard metadata constraint.
    vocab={cid:anchors(chunks[cid]['body']+' '+chunks[cid]['text'].splitlines()[0]) for cid in pool}
    freq=Counter(t for terms in vocab.values() for t in terms)
    results={}
    for idx,(source,claim,*groups) in enumerate(conditions):
        query=anchors(claim)
        synonyms=anchors(' '.join(w for group in groups for w in group))
        scored=[]
        for rank,cid in enumerate(pool):
            outlet=chunks[cid]['text'].splitlines()[1].removeprefix('Source: ')
            if source and source_name(source)!=source_name(outlet):
                continue
            terms=(query|synonyms)&vocab[cid]
            if not terms:
                continue
            score=sum((2 if t in query else 1)*(log((len(pool)+1)/(freq[t]+1))+1) for t in terms)
            scored.append((-score,rank,cid))
        results[idx]=[r[2] for r in sorted(scored)[:TOP]]
    return results


def dispatch(kind,key,prompt,data):
    r=api.request(kind,key,prompt,data)
    if r['status']=='transport_error':
        r=api.request(kind+'_retry',key,prompt,data)
    return r.get('parsed')


def parallel(function,items):
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(function,items))


def pair(qid,index,cid,records,chunks):
    row=records[qid]
    return dict(question=row['question'],binding=row['extraction']['binding'],
                condition=row['extraction']['conditions'][index],block=chunks[cid]['text'])


def checked(value,body):
    return isinstance(value,dict) and value.get('relation') in ('supports','refutes') and isinstance(value.get('quote'),str) and quote_present(normalize(value['quote']),normalize(body))


def classify(qid,proposals,records,chunks,stage):
    pairs=[(idx,cid) for idx,cids in proposals.items() for cid in cids]
    if not pairs:
        return qid,{}
    data={str(i):pair(qid,idx,cid,records,chunks) for i,(idx,cid) in enumerate(pairs)}
    answers={}
    for start in range(0,len(data),6):
        batch=dict(list(data.items())[start:start+6])
        # All pairs refer to the same question; explicit IDs separate their evidence.
        parsed=dispatch('support_'+stage,f'{qid}-{start}',JUDGE,batch)
        if isinstance(parsed,dict):
            answers.update({i:parsed[i] for i in batch if isinstance(parsed.get(i),dict)
                            and parsed[i].get('relation') in ('supports','refutes','insufficient')})
        missing={i:v for i,v in batch.items() if i not in answers}
        if missing:
            parsed=dispatch('support_'+stage,f'{qid}-{start}-missing',JUDGE,missing)
            if isinstance(parsed,dict):
                answers.update({i:parsed[i] for i in missing if isinstance(parsed.get(i),dict)})
    result={}
    for i,(idx,cid) in enumerate(pairs):
        row=answers.get(str(i),{})
        result[f'{idx}:{cid}']=dict(row,accepted=checked(row,chunks[cid]['body']))
    return qid,result


def proxy(pairs):
    result=defaultdict(set)
    for idx,cid in pairs:
        result[cid].add(int(idx))
    return result


def bound_support(judgments, record, pool):
    accepted={k:v for k,v in judgments.items() if v['accepted']}
    binding=record['extraction']['binding'] if record['adapted'] else ''
    same_target=re.search(r'(?i)\b(?:same|shared|single)\s+(?:target|entity|company|person|individual|organization)\b',binding)
    if not same_target:
        return accepted
    ranks={cid:i for i,cid in enumerate(pool)}
    groups=defaultdict(dict)
    for key,row in accepted.items():
        entity=row.get('entity')
        if isinstance(entity,str) and anchors(entity):
            groups[normalized(entity)][key]=row
    if not groups:
        return {}
    return min(groups.values(),key=lambda items:(
        -len({k.split(':',1)[0] for k in items}),
        min(ranks[k.split(':',1)[1]] for k in items)))


def sealed_dev():
    seal=read(V4/'seal.json')
    assert all(sha(V4/n)==d for n,d in seal['inputs'].items())
    return read(V4/'extraction.json'),read(V4/'selection.json')


def run_diagnostic():
    records,previous=sealed_dev()
    evaluations,traces,chunks,bodies=inputs()
    evidence={str(r['qid']):r['evidence'] for r in evaluations}
    locations={q:locate(r['adapted'],traces[q]['stages']['reranked100'],chunks) if r['adapted'] else {}
               for q,r in records.items()}
    api.prior.frozen(OUT/'diagnostic_plan.json',dict(v4_seal=sha(V4/'seal.json'),locator_per_condition=TOP,
        selection_budget=6000,seed=SEED,support_prompt=JUDGE,audit_prompt=AUDIT,source_sha256=sha(__file__)))
    judgments=dict(parallel(lambda q:classify(q,locations[q],records,chunks,'diagnostic'),records))
    write(OUT/'support_diagnostic.json',judgments)
    results={}
    for q,r in records.items():
        trace=traces[q]
        pool=trace['stages']['reranked100']
        assert r['question']==trace['question']
        loose=proxy((idx,cid) for idx,cids in locations[q].items() for cid in cids)
        bounded=bound_support(judgments[q],r,pool)
        strict=proxy(k.split(':',1) for k in bounded)
        arms={}
        for arm,matches in [('A',None),('v5_locator',loose),('v5',strict)]:
            ids,_,context,spans=pack(pool,chunks,bodies,6000,proxy=matches or None)
            if arm=='A':
                assert context==trace['context']
            length=tokens(context)
            assert length<=6000
            arms[arm]=dict(selected=ids,context=context,tokens=length,hits=[
                fact_covered(f,spans,bodies) for f in evidence[q]])
        old=previous[q]
        arms['v4']={k:old[k] for k in ('selected','context','tokens','hits')}
        results[q]=dict(question=r['question'],arms=arms,locations=locations[q],
                        v4_matches=old['proxy_matches'],support=judgments[q],v5_pairs=list(bounded))
    write(OUT/'selection_diagnostic.json',results)
    return records,chunks,results


def audit(records,chunks,results):
    # Sample from the union plus pool negatives; reuse pair decisions across all arms.
    pools=defaultdict(list)
    audit_plan=read(RUN/'selector_auto_v5_audit/plan.json')
    old_inputs=read(RUN/'selector_auto_v5_audit/review_inputs.json')
    for q,row in results.items():
        old={(int(idx),cid) for cid,indices in row['v4_matches'].items() for idx in indices}
        new={(int(idx),cid) for idx,cids in row['locations'].items() for cid in cids}
        full={(int(k.split(':',1)[0]),k.split(':',1)[1]) for k in row['v5_pairs']}
        for idx,cid in sorted(old|new):
            signature=''.join('1' if (idx,cid) in group else '0' for group in (old,new,full))
            pools[signature].append((q,idx,cid))
    negative=set()
    for k,item in old_inputs.items():
        if not k.startswith('m'):
            continue
        q,idx=item['qid'],item['index']
        for c in item['candidates']:
            cid=c['cid']
            if cid not in results[q]['locations'].get(str(idx),results[q]['locations'].get(idx,[])):
                negative.add((q,idx,cid))
    pools['000']=sorted(negative)
    rng=random.Random(SEED)
    sample={str(i):dict(signature=s,qid=q,index=idx,cid=cid)
            for i,(s,q,idx,cid) in enumerate((s,*item) for s,items in sorted(pools.items())
                  for item in rng.sample(items,min(16,len(items))))}
    api.prior.frozen(OUT/'quality_plan.json',dict(seed=SEED,population={s:len(x) for s,x in pools.items()},sample=sample,
                     negative_source=sha(RUN/'selector_auto_v5_audit/plan.json')))
    items=list(sample.items())
    batches=[dict(items[i:i+4]) for i in range(0,len(items),4)]
    def call(batch):
        data={k:pair(v['qid'],v['index'],v['cid'],records,chunks) for k,v in batch.items()}
        key=sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:24]
        raw=dispatch('quality',key,AUDIT,data)
        return {k:raw[k] for k in batch if isinstance(raw,dict) and isinstance(raw.get(k),dict)
                and raw[k].get('relation') in ('supports','refutes','insufficient')}
    ratings={k:v for row in parallel(call,batches) for k,v in row.items()}
    for row in parallel(call,({k:v} for k,v in sample.items() if k not in ratings)):
        ratings.update(row)
    counts=defaultdict(Counter)
    for k,v in sample.items():
        r=ratings.get(k,{})
        counter=counts[v['signature']]
        counter['planned']+=1
        if not r:
            continue
        counter['rated']+=1
        verdict='verified_'+r['relation'] if checked(r,chunks[v['cid']]['body']) else (
            'insufficient' if r['relation']=='insufficient' else 'quote_unverified')
        counter[verdict]+=1
        counter['unfaithful']+=r.get('faithful') is False
    write(OUT/'quality_ratings.json',ratings)
    return counts


def summarize(results,quality):
    counts={a:Counter() for a in ARMS}
    flags=read(V4/'semantic_audit.json')
    sub=defaultdict(lambda:defaultdict(Counter))
    for q,r in results.items():
        before=r['arms']['A']
        status='unparsed' if q not in flags else 'extraction_flagged' if flags[q]['error'] else 'extraction_passed'
        for arm in ARMS:
            row=r['arms'][arm]
            diff=dict(questions=1,changed=row['context']!=before['context'],
                hits=sum(row['hits']),complete=bool(row['hits']) and all(row['hits']),
                gained=sum(y and not x for x,y in zip(before['hits'],row['hits'])),
                lost=sum(x and not y for x,y in zip(before['hits'],row['hits'])))
            counts[arm].update(diff)
            sub[status][arm].update(diff)
    cost={}
    for path in (OUT/'attempts').iterdir():
        rows=[read(p) for p in path.glob('*.json')]
        usage=[r['usage'] for r in rows if isinstance(r.get('usage'),dict)]
        cost[path.name]=dict(attempts=len(rows),usage_receipts=len(usage),
             tokens={k:sum(u.get(k) or 0 for u in usage) for k in ('prompt_tokens','completion_tokens','total_tokens')})
    result=dict(selection=counts,by_extraction_audit=sub,quality=quality,cost=cost,
        questions_with_match=dict(v4=sum(bool(r['v4_matches']) for r in results.values()),
            v5_locator=sum(any(r['locations'].values()) for r in results.values()),
            v5=sum(bool(r['v5_pairs']) for r in results.values())))
    write(OUT/'summary.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':
    api.OUT=OUT
    records,chunks,results=run_diagnostic()
    summarize(results,audit(records,chunks,results))
