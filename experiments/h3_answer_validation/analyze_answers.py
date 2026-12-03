"""Complete H3 answer metrics after masked judgments have been sealed."""
from collections import Counter
import csv
import io
import sys
import numpy as np
import run_generation as g
sys.path.insert(0,str(g.ROOT/'experiments/h2_gold_restore'))
from analyze import paired,holm
sys.path.insert(0,str(g.ROOT/'reproduce'))
from evaluate_results import score

METHODS=['Original','Global','Adaptive','MMR','Coverage']
SEED=20261017

def agreement(a,b,labels):
    n=len(a);observed=sum(x==y for x,y in zip(a,b))/n
    ca,cb=Counter(a),Counter(b);expected=sum(ca[l]*cb[l] for l in labels)/n**2
    return dict(n=n,agreement=observed,kappa=(observed-expected)/(1-expected) if expected<1 else None)

def main():
    run=g.RUN;seal=g.read(run/'review_seal.json');assert seal['status']=='COMPLETE_MASKED_REVIEW'
    assert seal['final_reviews_sha256']==g.sha(run/'final_reviews_MASKED.json')
    assert all(g.sha(run/'reviews'/n)==h for n,h in seal['review_file_sha256'].items())
    plan=g.read(g.PLAN);key=g.read(run/'blind_key_PRIVATE.json')
    reviews=g.read(run/'final_reviews_MASKED.json');ri={r['payload_sha256']:r for r in reviews}
    assert len(ri)==325
    qa=g.read(g.ROOT/'dataset/LiHua-World/qa/query_set.json')
    evidence={(r['query_id'],r['method']):r for r in g.read(g.ROOT/'experiments/h3_selectors/runs/v1/per_query_results.json') if r['regime']=='token_cap'}
    cohort={r['query_id'] for r in evidence.values() if r['h2_cohort']};qids=sorted({j['query_id'] for j in plan['jobs']},key=int)
    assert len(qids)==66 and len(cohort)==30
    rows=[];lookup={};unique_receipts={}
    for j in plan['jobs']:
        digest=j['payload_sha256'];receipt=g.read(run/'responses'/f'{digest}.json')
        assert receipt['status']=='returned' and receipt['payload']==j['payload'] and g.vh(receipt['payload'])==digest
        review=ri[digest];assert review['answer_sha256']==g.vh(receipt['answer'])
        qid,method=j['query_id'],j['method'];em,f1,_=score(receipt['answer'],qa[qid]['answer']);er=evidence[qid,method]
        r=dict(query_id=qid,method=method,question=qa[qid]['question'],reference_answer=qa[qid]['answer'],answer=receipt['answer'],
            case_id=review['case_id'],payload_sha256=digest,EM=em,F1=f1,
            Gold_Recall=er['recall'],Gold_complete=int(er['complete']),gold_hits=len(er['gold_hits']),gold_total=len(er['gold_doc_ids']),
            task_correct=int(review['task_verdict']=='correct'),fully_supported_answer=int(review['support_verdict']=='fully_supported'),
            correct_and_supported=int(review['task_verdict']=='correct' and review['support_verdict']=='fully_supported'),
            task_verdict=review['task_verdict'],support_verdict=review['support_verdict'],review=review,h2_cohort=qid in cohort,
            provider_prompt_tokens=(receipt.get('usage') or {}).get('prompt_tokens'),local_prompt_tokens=j['prompt_tokens_o200k'],
            finish_reason=receipt.get('finish_reason'),reported_model=g.read_response_model(receipt) if hasattr(g,'read_response_model') else __import__('json').loads(receipt['raw_response']).get('model'),
            origin=receipt['h3_origin'])
        rows.append(r);lookup[qid,method]=r;unique_receipts[digest]=receipt
    assert len(rows)==330 and len(unique_receipts)==325
    metrics=['task_correct','F1','EM','Gold_Recall','Gold_complete','fully_supported_answer','correct_and_supported']
    summaries=[];effects=[];main_family=[];support_family=[]
    for subset,qq in [('all_66',qids),('h1_loss_30',sorted(cohort,key=int))]:
        for method in METHODS:
            rr=[lookup[q,method] for q in qq]
            summaries.append(dict(subset=subset,method=method,n=len(qq),
                **{m:float(np.mean([r[m] for r in rr])) for m in metrics},
                gold_hits=sum(r['gold_hits'] for r in rr),gold_total=sum(r['gold_total'] for r in rr),
                gold_micro_recall=sum(r['gold_hits'] for r in rr)/sum(r['gold_total'] for r in rr),
                task_verdict_counts=dict(Counter(r['task_verdict'] for r in rr)),support_verdict_counts=dict(Counter(r['support_verdict'] for r in rr)),
                uncertain_correctness_upper_bound=sum(r['task_verdict'] in ['correct','uncertain'] for r in rr)/len(rr)))
            if method=='Original':continue
            for metric in metrics:
                result=dict(subset=subset,method=method,comparison=method+'-Original',metric=metric,
                    **paired([lookup[q,'Original'][metric] for q in qq],[lookup[q,method][metric] for q in qq],seed=SEED))
                effects.append(result)
                if subset=='all_66' and metric in ['task_correct','F1']:main_family.append(result)
                if subset=='all_66' and metric=='fully_supported_answer':support_family.append(result)
    holm(main_family);holm(support_family)
    pi={r['case_id']:r for r in g.read(run/'reviews/primary0.json')+g.read(run/'reviews/primary1.json')}
    si={r['case_id']:r for r in g.read(run/'reviews/secondary.json')};cc=sorted(pi)
    agreement_stats={field:agreement([pi[c][field] for c in cc],[si[c][field] for c in cc],
        sorted({x[field] for x in list(pi.values())+list(si.values())})) for field in ['task_verdict','support_verdict']}
    for name,field,positive in [('task_binary','task_verdict','correct'),('support_binary','support_verdict','fully_supported')]:
        agreement_stats[name]=agreement([pi[c][field]==positive for c in cc],[si[c][field]==positive for c in cc],[False,True])
    common=dict(
        all_methods_gold_incomplete=[q for q in qids if all(not lookup[q,m]['Gold_complete'] for m in METHODS)],
        all_methods_not_task_correct=[q for q in qids if all(not lookup[q,m]['task_correct'] for m in METHODS)],
        all_methods_strict_incorrect=[q for q in qids if all(lookup[q,m]['task_verdict']=='incorrect' for m in METHODS)],
        all_methods_not_correct_and_supported=[q for q in qids if all(not lookup[q,m]['correct_and_supported'] for m in METHODS)])
    attempts=[g.read(p) for p in (run/'attempts').glob('*.json')]
    new=[r for r in unique_receipts.values() if r['h3_origin']=='new_request']
    usage=lambda rr:{k:sum((r.get('usage') or {}).get(k,0) or 0 for r in rr) for k in ['prompt_tokens','completion_tokens','total_tokens']}
    calls=dict(new_attempts=len(attempts),new_successes=len(new),failed=sum(r['status']=='failed' for r in attempts),
        reused_unique=sum(r['h3_origin']=='reused_exact_payload' for r in unique_receipts.values()),
        new_usage=usage(new),unique_response_usage_including_reused=usage(unique_receipts.values()),monetary_cost=None,
        reported_models=dict(Counter(r['reported_model'] for r in rows)),truncated_logical=sum(r['finish_reason']=='length' for r in rows))
    conditional=[]
    for method in METHODS:
        rr=[r for r in rows if r['method']==method]
        conditional.append(dict(method=method,
            gold_complete_task_correct=sum(r['Gold_complete'] and r['task_correct'] for r in rr),
            gold_complete_task_not_correct=sum(r['Gold_complete'] and not r['task_correct'] for r in rr),
            gold_incomplete_task_correct=sum(not r['Gold_complete'] and r['task_correct'] for r in rr),
            gold_incomplete_task_not_correct=sum(not r['Gold_complete'] and not r['task_correct'] for r in rr),
            correct_but_not_fully_supported=sum(r['task_correct'] and not r['fully_supported_answer'] for r in rr),
            local_prompt_tokens_mean=float(np.mean([r['local_prompt_tokens'] for r in rr])),
            provider_prompt_tokens_mean=float(np.mean([r['provider_prompt_tokens'] for r in rr if r['provider_prompt_tokens'] is not None]))))
    result=dict(status='COMPLETE',n=66,logical_answers=330,unique_responses=325,summaries=summaries,effects=effects,
        agreement=agreement_stats,review_seal=seal,common_failure_sets=common,calls=calls,
        gold_answer_contingency=conditional,
        primary_family='8 all66 tests: four methods vsOriginal, task_correct and F1',support_family='4 all66 support tests')
    g.write(run/'per_query_answers.json',rows);g.write(run/'answer_analysis.json',result)
    fields=['query_id','method','h2_cohort']+metrics+['task_verdict','support_verdict','provider_prompt_tokens','local_prompt_tokens','case_id','origin']
    buff=io.StringIO(newline='');w=csv.DictWriter(buff,fieldnames=fields);w.writeheader()
    for r in rows:w.writerow({k:r[k] for k in fields})
    (run/'per_query_answers.csv').write_text(buff.getvalue(),encoding='utf-8-sig')
    print('Analysis COMPLETE; main summaries:',[r for r in summaries if r['subset']=='all_66'])

if __name__=='__main__':main()
