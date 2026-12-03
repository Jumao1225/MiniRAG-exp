"""Source-grounded diagnosis of frozen v4 matching failures."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import log
import random
import re

from evaluate import fact_covered, intervals_for, read, sha, write
from selector_ablation import RUN, inputs
import selector_auto_v4 as transport
from selector_proxy import normalized, pattern
from summarize_selector_answers import normalize, quote_present

V4 = RUN/'selector_auto_v4'
OUT = RUN/'selector_auto_v5_audit'
SEED = 20261112
PROMPT = """Audit each item independently. You receive the question, one extracted condition, binding, and candidate excerpts with source and publication metadata. Judge whether the condition faithfully represents the question; use faithful, extraction_error, or uncertain. Separately decide supports, refutes, or insufficient for the best candidate. Refutes requires explicit contrary evidence. Check requested source, event date versus publication date, identity, event and polarity. A shared name alone cannot establish identity across conditions. Do not infer absence in the full pool from these inspected excerpts.
If there is a supported/refuted witness, return its candidate ID and a short verbatim excerpt. Give one primary reason code: extraction_error, expression_difference, window_or_group_strictness, source_time_constraint, wrong_entity_event_polarity, or unresolved. Explain the precise failure (look at matched groups, source and window flags) and preserve material ambiguity. If checking a prior match, judge only the supplied block. Output only a JSON object mapping EVERY input short ID to {"faithfulness":"...","relation":"...","reason_code":"...","cid":"...","quote":"...","reason":"..."}. Use an empty cid and quote if insufficient. Do not use other items' candidates."""
REASONS = {'extraction_error','expression_difference','window_or_group_strictness',
           'source_time_constraint','wrong_entity_event_polarity','unresolved'}
STOP = set('a an and are as at be been being by did do does for from had has have how in is it its of on or that the their they to was were what which who will with would'.split())


def words(text):
    return {word for word in re.findall(r'[^\W_]+',normalized(text)) if len(word)>1 and word not in STOP}


def inspect(condition,pool,chunks,wordsets,idf):
    source,claim,*groups=condition
    terms=words(claim)|set().union(*(words(' '.join(g)) for g in groups))
    compiled=[pattern(g) for g in groups]
    rows=[]
    for rank,cid in enumerate(pool,1):
        chunk=chunks[cid]
        body=normalized(chunk['body'])
        metadata=chunk['text'][:-len(chunk['body'])]
        outlet=next(line[8:] for line in metadata.splitlines() if line.startswith('Source: '))
        matching=[i for i,p in enumerate(compiled) if p.search(body)]
        matched=terms & wordsets[cid]
        rows.append(dict(cid=cid,rank=rank,source=outlet,source_ok=not source or normalized(outlet)==normalized(source),
                         block_group_hits=matching,claim_score=round(sum(idf[t] for t in matched),6)))
    return rows


def shortlist(rows, gold_ids):
    ranked=sorted(rows,key=lambda r:(-r['claim_score'],-len(r['block_group_hits']),r['rank']))
    constrained=[r for r in ranked if r['source_ok']]
    choices=[*constrained[:2],*ranked[:2]]
    by_gold=[r for r in ranked if r['cid'] in gold_ids]
    if by_gold:
        choices.append(by_gold[0])
    return list({r['cid']:r for r in choices}.values())


def prepare():
    seal=read(V4/'seal.json')
    assert all(sha(V4/name)==digest for name,digest in seal['inputs'].items())
    ext=read(V4/'extraction.json')
    sel=read(V4/'selection.json')
    sem=read(V4/'semantic_audit.json')
    evaluations,traces,chunks,bodies=inputs()
    evidence={str(r['qid']):r['evidence'] for r in evaluations}
    misses=[qid for qid,r in ext.items() if r['adapted'] and not sel[qid]['proxy_matches']]
    assert len(misses)==51
    items={}
    pools={}
    for qid in misses:
        pool=traces[qid]['stages']['reranked100']
        assert len(pool)==100 and ext[qid]['question']==traces[qid]['question']
        by_doc=intervals_for(pool,chunks)
        gold=evidence[qid]
        hits=[fact_covered(f,by_doc,bodies) for f in gold]
        gold_ids={cid for cid in pool for f in gold if chunks[cid]['doc_id']==f['doc_id']
                  and any(chunks[cid]['start'] < hi and lo < chunks[cid]['end'] for lo,hi in f['spans'])}
        vocab={cid:words(chunks[cid]['text']) for cid in pool}
        df=Counter(t for terms in vocab.values() for t in terms)
        idf={t:log(101/(freq+1))+1 for t,freq in df.items()}
        r=ext[qid]
        pools[qid]=dict(question=r['question'],prior_semantic=sem[qid],gold_pool_hits=hits,conditions=[])
        for index,condition in enumerate(r['adapted']):
            condition_rows=inspect(condition,pool,chunks,vocab,idf)
            candidates=shortlist(condition_rows,gold_ids)
            pools[qid]['conditions'].append(dict(index=index,screened=condition_rows,
                                                inspected=[c['cid'] for c in candidates]))
            key=f'm{qid}-{index}'
            items[key]=dict(qid=qid,index=index,question=r['question'],binding=r['extraction']['binding'],
                condition=r['extraction']['conditions'][index], candidates=[
                    dict(c,text=chunks[c['cid']]['text'],v4_local_match=False) for c in candidates])
    strata={'selected':[],'unselected':[]}
    for qid,r in sel.items():
        selected=set(r['selected'])
        for cid,matches in r['proxy_matches'].items():
            for idx in matches:
                strata['selected' if cid in selected else 'unselected'].append((qid,cid,int(idx)))
    rng=random.Random(SEED)
    sampled={}
    for stratum,rows in strata.items():
        for index,(qid,cid,idx) in enumerate(rng.sample(sorted(rows),min(20,len(rows)))):
            key=f'{stratum}-{index}'
            r=ext[qid]
            sampled[key]=dict(qid=qid,cid=cid,index=idx)
            items[key]=dict(qid=qid,index=idx,question=r['question'],binding=r['extraction']['binding'],
                condition=r['extraction']['conditions'][idx],
                candidates=[dict(cid=cid,text=chunks[cid]['text'],v4_local_match=True)])
    transport.prior.frozen(OUT/'plan.json',dict(v4_seal=sha(V4/'seal.json'),seed=SEED,prompt=PROMPT,
        misses=misses,matched_sample=sampled,matched_population={k:len(v) for k,v in strata.items()},
        locator='All 100 blocks screened with IDF lexical overlap and group/source metadata; inspect up to two same-source, two unrestricted and one Gold-overlap witness per condition. Gold-overlap is diagnosis only.',
        cap=transport.CAP,model=transport.prior.CFG['MODEL_NAME']))
    transport.prior.frozen(OUT/'pool_screen.json',pools)
    transport.prior.frozen(OUT/'review_inputs.json',items)
    return pools,items,sampled


def review(items):
    # Each request carries independent condition checks. Keep the payload small.
    entries=list(items.items())
    batches=[dict(entries[i:i+3]) for i in range(0,len(entries),3)]
    def call(batch):
        key=sha256(json.dumps(batch,sort_keys=True).encode()).hexdigest()[:24]
        parsed=transport.request('review',key,PROMPT,batch).get('parsed')
        if not isinstance(parsed,dict):
            return {}
        accepted = {}
        for k,r in parsed.items():
            if k not in batch or not isinstance(r,dict):
                continue
            relation = {'supported':'supports','refuted':'refutes'}.get(r.get('relation'),r.get('relation'))
            if relation not in ('supports','refutes','insufficient') or r.get('faithfulness') not in (
                    'faithful','extraction_error','uncertain'):
                continue
            reported = r.get('reason_code')
            accepted[k] = dict(r,relation=relation,reason_code_reported=reported,
                               reason_code=reported if reported in REASONS else 'unresolved')
        return accepted
    with ThreadPoolExecutor(max_workers=5) as workers:
        answers={k:r for x in workers.map(call,batches) for k,r in x.items()}
        for x in workers.map(call,({k:v} for k,v in items.items() if k not in answers)):
            answers.update(x)
    return answers


def aggregate(pools,items,sampled,ratings):
    for key,r in ratings.items():
        passages={c['cid']:c['text'] for c in items[key]['candidates']}
        quote=r.get('quote')
        passage=passages.get(r.get('cid'),'')
        r['verified_witness']=(r['relation'] in ('supports','refutes') and isinstance(quote,str)
                               and quote_present(normalize(quote),normalize(passage)))
    extraction=read(V4/'extraction.json')
    mechanical=Counter()
    for qid,pool in pools.items():
        for condition in pool['conditions']:
            idx=condition['index']
            size=len(extraction[qid]['adapted'][idx])-2
            rows=condition['screened']
            same_source=[r for r in rows if r['source_ok']]
            bucket=('no_exact_source' if not same_source else
                    'whole_block_all_groups' if any(len(r['block_group_hits'])==size for r in same_source) else
                    'all_groups_wrong_source_only' if any(len(r['block_group_hits'])==size for r in rows) else
                    'group_gap')
            mechanical[bucket]+=1
            condition['screen_reason']=bucket
            rating=ratings.get(f'm{qid}-{idx}')
            if rating and rating['verified_witness'] and rating['faithfulness']=='faithful':
                witness=next(r for r in rows if r['cid']==rating['cid'])
                rating['witness_failure']=('source_exact_match' if not witness['source_ok'] else
                    'short_window' if len(witness['block_group_hits'])==size else 'required_group_missing')
                rating['witness_group_hits']=witness['block_group_hits']
    groups={}
    for qid,pool in pools.items():
        checks=[ratings.get(f'm{qid}-{r["index"]}') for r in pool['conditions']]
        ok=[x for x in checks if x and x['verified_witness'] and x['faithfulness']=='faithful']
        groups[qid]=dict(conditions=len(checks),rated=sum(x is not None for x in checks),
            extracted_flag=pool['prior_semantic']['error'] or any(x and x['faithfulness']=='extraction_error' for x in checks),
            prior_extraction_flag=pool['prior_semantic']['error'],
            witnessed_reasons=sorted({x['witness_failure'] for x in ok}),
            verified_faithful_witnesses=len(ok),
            gold_missing_in_pool=sum(not x for x in pool['gold_pool_hits']),
            total_gold=len(pool['gold_pool_hits']))
    matched={}
    for prefix in ('selected','unselected'):
        keys=[k for k in sampled if k.startswith(prefix+'-')]
        relevant=[ratings[k] for k in keys if k in ratings]
        matched[prefix]=dict(planned=len(keys),rated=len(relevant),
            verified_support=sum(x['verified_witness'] and x['relation']=='supports' for x in relevant),
            verified_refutation=sum(x['verified_witness'] and x['relation']=='refutes' for x in relevant),
            insufficient=sum(x['relation']=='insufficient' for x in relevant),
            extraction_flags=sum(x['faithfulness']=='extraction_error' for x in relevant),
            reasons=Counter(x['reason_code'] for x in relevant))
    attempts=[read(p) for p in (OUT/'attempts/review').glob('*.json')]
    usage=[x['usage'] for x in attempts if isinstance(x.get('usage'),dict)]
    result=dict(questions=len(groups),condition_checks=len(items)-len(sampled),
        completed_checks=sum(k not in sampled for k in ratings),
        witnessed_questions=sum(bool(x['verified_faithful_witnesses']) for x in groups.values()),
        extraction_flags=sum(x['extracted_flag'] for x in groups.values()),
        prior_extraction_flags=sum(x['prior_extraction_flag'] for x in groups.values()),
        gold_pool_gap_questions=sum(bool(x['gold_missing_in_pool']) for x in groups.values()),
        reasons=Counter(reason for x in groups.values() for reason in x['witnessed_reasons']),
        mechanical=mechanical,matched=matched,groups=groups,cost=dict(attempts=len(attempts),with_usage=len(usage),
          tokens={k:sum(u.get(k) or 0 for u in usage) for k in ('prompt_tokens','completion_tokens','total_tokens')}))
    write(OUT/'ratings.json',ratings)
    write(OUT/'summary.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='groups'},ensure_ascii=False),flush=True)


if __name__=='__main__':
    transport.OUT=OUT
    pools,items,sampled=prepare()
    ratings=review(items)
    write(OUT/'ratings_model.json',ratings)
    adjudication=OUT/'source_adjudication.json'
    if adjudication.exists():
        ratings.update(read(adjudication))
    aggregate(pools,items,sampled,ratings)
