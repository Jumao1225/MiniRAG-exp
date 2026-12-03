"""Run fixed paired Reader calls, masked grading and support audits for the frozen sample."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from math import ceil, comb
from statistics import median
import random
import re

from evaluate import read, sha, write
from selector_auto import (ARMS, GRADE, OUT, PROXY_AUDIT, RUN, SEED, batch, call, frozen)
from summarize_selector_answers import normalize, quote_present


INDEPENDENT_GRADE = GRADE.replace(
    'all parts agree with reference; no unsupported guesses or abstention for answerable questions;',
    'all answer parts agree with reference; judge correctness independently from evidence support. '
    'Count a matching direct answer as correct even if the excerpts do not support it. '
    'Abstention is incorrect for answerable questions;')


def text_id(text):
    return hashlib.sha256(text.encode()).hexdigest()


def in_parallel(items, function):
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(function, items))


def audit_proxy(cases):
    extractions = read(OUT/'extraction_dev.json')
    chunks = {c['id']: c for c in read(RUN/'chunks.json')}
    population = {'selected': [], 'unselected': []}
    for qid,r in cases.items():
        selected = set(r['arms']['D_auto']['selected'])
        for cid, matches in r['proxy_matches'].items():
            stratum = 'selected' if cid in selected else 'unselected'
            for index, match in matches.items():
                condition = extractions[qid]['extraction']['conditions'][int(index)]
                population[stratum].append(dict(qid=qid,cid=cid,condition_index=index,
                    question=r['question'],condition=condition['claim'],source_required=condition['source'],
                    binding=extractions[qid]['extraction']['binding'],source=match['source'],
                    excerpt=match['excerpt'], block=chunks[cid]['text']))
    rng = random.Random(SEED)
    sampled = {}
    for stratum, rows in population.items():
        for index,r in enumerate(rng.sample(rows,min(30,len(rows)))):
            sampled[f'{stratum}-{index}'] = r
    frozen(OUT/'proxy_sample.json',dict(population={k:len(v) for k,v in population.items()},
                                      rows=sampled))
    ratings = batch('proxy_audit',PROXY_AUDIT,sampled,2400,8)
    write(OUT/'proxy_audit.json',ratings)


def jobs(cases):
    protocol = read(OUT/'protocol.json')
    rng = random.Random(SEED)
    unique = {}
    mapping = {}
    for qid in read(OUT/'sample.json')['ids']:
        row = cases[qid]
        order = list(ARMS)
        rng.shuffle(order)
        for arm in order:
            data = f"Question: {row['question']}\n\n{row['arms'][arm]['context']}"
            key = text_id(data)
            unique.setdefault(key,data)
            mapping.setdefault(qid,{})[arm] = key
    reader_plan = dict(protocol_sha256=sha(OUT/'protocol.json'),
        selection_sha256=sha(OUT/'selection_dev.json'), jobs=list(unique), mapping=mapping,
        dedup='Identical full Reader input shares one response within the paired comparison.')
    plan_path = OUT/'reader_plan.json'
    if plan_path.exists():
        assert {k:v for k,v in read(plan_path).items() if k!='runner_sha256'} == reader_plan
    else:
        frozen(plan_path, dict(reader_plan, runner_sha256=sha(__file__)))
    return unique,mapping,protocol


def reader_and_grade(cases):
    unique,mapping,protocol = jobs(cases)
    references = {str(r['qid']):r['answer'] for r in read(RUN/'data/dev_evaluation.json')}
    answer_keys = {key:(qid,arm) for qid,arms in mapping.items() for arm,key in arms.items()}
    def invoke_reader(item):
        key,data = item
        return call('reader',key,protocol['reader'],data,protocol['reader_cap'])
    in_parallel(unique.items(),invoke_reader)
    grading_inputs = {}
    for key in unique:
        answer = read(OUT/'receipts/reader'/f'{key}.json')
        if answer['status'] != 'returned':
            continue
        qid,arm = answer_keys[key]
        row=cases[qid]
        grading_inputs[key] = dict(question=row['question'], reference=references[qid],
            answer=answer['output'], excerpts=row['arms'][arm]['context'])
    grade_in_batches(grading_inputs)


def grade_in_batches(grading_inputs):
    pending = {key:data for key,data in grading_inputs.items()
               if not (OUT/'receipts/grade'/f'{key}.json').exists()
               or read(OUT/'receipts/grade'/f'{key}.json').get('status') != 'returned'}
    items = list(pending.items())
    random.Random(SEED).shuffle(items)
    batches = []
    for key, data in items:
        batch = next((b for b in batches if len(b) < 3 and
                      all(v['question'] != data['question'] for v in b.values())), None)
        if batch is None:
            batch = {}
            batches.append(batch)
        batch[key] = data
    prompt = INDEPENDENT_GRADE + (' Each input key is a separate independent case. '
                      'Return only a JSON object mapping every key to its assessment. '
                      'Never use excerpts or answers from another case.')
    frozen(OUT/'scoring_protocol.json',dict(
        reader_plan_sha256=sha(OUT/'reader_plan.json'), single_prompt=INDEPENDENT_GRADE,
        batch_prompt=prompt, batch_cap=4300, single_cap=2200,
        reason='Separate strict correctness from source support before any grade request.'))
    def invoke(data):
        encoded = json.dumps(data,ensure_ascii=False)
        receipt = call('grade_batch',text_id(encoded),prompt,encoded,4300)
        parsed = receipt.get('parsed') or {}
        for key in data:
            rating = parsed.get(key) if isinstance(parsed,dict) else None
            if isinstance(rating,dict) and type(rating.get('correct')) is bool and type(rating.get('fully_supported')) is bool:
                write(OUT/'receipts/grade'/f'{key}.json',dict(status='returned',
                    parsed=rating, batch_receipt=receipt['key']))
    in_parallel(batches,invoke)
    def retry(item):
        key,data = item
        if not (OUT/'receipts/grade'/f'{key}.json').exists() or read(OUT/'receipts/grade'/f'{key}.json').get('status') != 'returned':
            call('grade',key,INDEPENDENT_GRADE,json.dumps(data,ensure_ascii=False),2200)
    in_parallel(pending.items(),retry)


def summary(cases):
    mapping = read(OUT/'reader_plan.json')['mapping']
    counts = {arm:Counter(planned=len(cases)) for arm in ARMS}
    rows = {}
    for qid,r in cases.items():
        rows[qid] = {}
        for arm,key in mapping[qid].items():
            data = r['arms'][arm]
            counts[arm]['gold_hits'] += sum(data['hits'])
            counts[arm]['gold_complete'] += bool(data['hits']) and all(data['hits'])
            counts[arm]['gold_facts'] += len(data['hits'])
            counts[arm]['gold_questions'] += bool(data['hits'])
            counts[arm]['context_tokens'] += data['tokens']
            for old,new in zip(r['arms']['A']['hits'],data['hits']):
                counts[arm]['gold_regained'] += new and not old
                counts[arm]['gold_displaced'] += old and not new
            ap=OUT/'receipts/reader'/f'{key}.json'
            gp=OUT/'receipts/grade'/f'{key}.json'
            answer=read(ap) if ap.exists() else {}
            grade=read(gp).get('parsed') if gp.exists() else None
            counts[arm]['generated'] += answer.get('status')=='returned'
            if not isinstance(grade,dict) or type(grade.get('correct')) is not bool or type(grade.get('fully_supported')) is not bool:
                rows[qid][arm] = dict(correct=None,supported=None)
                continue
            witnesses=grade.get('witnesses') or []
            sources=dict(re.findall(r'^\[Source ([^\]]+)\]\n(.*?)(?=^\[Source |\Z)',data['context'],re.M|re.S))
            verified = [quote_present(normalize(str(w.get('quote',''))),
                        normalize(sources.get(str(w.get('source_id','')).strip('[]').removeprefix('Source '),'')))
                        for w in witnesses if isinstance(w,dict)]
            complete = grade['correct'] and grade['fully_supported'] and (
                not data['hits'] or bool(verified) and len(verified)==len(witnesses) and all(verified))
            counts[arm]['rated'] += 1
            counts[arm]['correct'] += grade['correct']
            counts[arm]['correct_supported'] += complete
            rows[qid][arm] = dict(correct=grade['correct'],supported=complete,
                grade=grade,quote_checks=verified,answer=answer.get('output'),payload_key=key)
    paired={}
    for arm in ('A_dedup','D_auto'):
        paired[arm] = {}
        for field in ('correct','supported'):
            comparisons = Counter()
            for r in rows.values():
                a,d=r['A'][field],r[arm][field]
                comparisons['unrated' if None in (a,d) else
                            'improved' if d>a else 'degraded' if d<a else 'tied'] += 1
            pairs = comparisons['improved']+comparisons['degraded']
            tail = min(comparisons['improved'],comparisons['degraded'])
            scored = len(rows)-comparisons['unrated']
            paired[arm][field] = dict(comparisons,
                rate_difference=(comparisons['improved']-comparisons['degraded'])/scored if scored else None,
                exact_mcnemar_p=min(1,2*sum(comb(pairs,k) for k in range(tail+1))/2**pairs) if scored else None)
    cost = {}
    for folder in (OUT/'attempts').iterdir():
        attempts = [read(p) for p in folder.glob('*.json')]
        usage = [r['usage'] for r in attempts if isinstance(r.get('usage'),dict)]
        latencies = sorted(r['latency_seconds'] for r in attempts if 'latency_seconds' in r)
        cost[folder.name] = dict(attempts=len(attempts),with_usage=len(usage),
            median_latency_seconds=median(latencies) if latencies else None,
            p95_latency_seconds=latencies[ceil(.95*len(latencies))-1] if latencies else None,
            actual_tokens={field:sum(u.get(field) or 0 for u in usage)
                           for field in ('prompt_tokens','completion_tokens','total_tokens')},
            latency_seconds=sum(r.get('latency_seconds',0) for r in attempts))
    extract=read(OUT/'extraction_dev.json')
    ext_audit=read(OUT/'extraction_audit_dev.json')
    proxy_audit=read(OUT/'proxy_audit.json')
    diagnostics=dict(fallback=Counter(r['error'] or 'none' for r in extract.values()),
        extraction_audited=sum(type(x.get('error')) is bool for x in ext_audit.values()),
        extraction_errors=sum(x.get('error') is True for x in ext_audit.values()),
        extraction_error_types=Counter(t for x in ext_audit.values() if x.get('error') is True
                                      for t in x.get('types',[])),
        proxy={stratum:dict(audited=sum(type(v.get('supported')) is bool for k,v in proxy_audit.items() if k.startswith(stratum+'-')),
            errors=Counter(v.get('type','other') for k,v in proxy_audit.items()
                           if k.startswith(stratum+'-') and v.get('supported') is False))
               for stratum in ('selected','unselected')})
    result=dict(counts=counts,paired=paired,diagnostics=diagnostics,cost=cost,rows=rows)
    write(OUT/'summary.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False),flush=True)


if __name__=='__main__':
    cases=read(OUT/'selection_dev.json')
    assert len(cases)==100 and set(cases)==set(read(OUT/'sample.json')['ids'])
    parser = argparse.ArgumentParser()
    parser.add_argument('--status', action='store_true')
    if not parser.parse_args().status:
        audit_proxy(cases)
        reader_and_grade(cases)
    summary(cases)
