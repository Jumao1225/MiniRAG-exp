"""Seal blinded judgments before unmasking paired answer statistics."""
from collections import Counter,defaultdict
import csv
import io
import json
from pathlib import Path
import sys
import numpy as np
import qa_experiment as q

ROOT=q.ROOT;RUN=q.RUN;REVIEW=ROOT/'experiments/qa_blind_review_20261018'
sys.path.insert(0,str(ROOT/'experiments/h2_gold_restore'))
from analyze import paired,holm
sys.path.insert(0,str(ROOT/'reproduce'))
from evaluate_results import score
SEED=20261018
TASK={'correct','incorrect','partial','abstain','uncertain'}
SUPPORT={'fully_supported','partially_supported','unsupported','faithful_abstention','uncertain'}

def reviews(folder):return {p.stem:q.read(p) for p in (REVIEW/folder).glob('*.json')}
def agreement(a,b):
    n=len(a);labels=set(a)|set(b);ca=Counter(a);cb=Counter(b)
    observed=sum(x==y for x,y in zip(a,b))/n;expected=sum(ca[k]*cb[k] for k in labels)/n**2
    return dict(n=n,agreement=observed,kappa=(observed-expected)/(1-expected) if expected<1 else None)

def seal():
    index=q.read(REVIEW/'index.json');assert index['complete'],'Generation/blind inputs incomplete'
    expected=set(index['expected_case_ids']);a=reviews('reviewer_A');b=reviews('reviewer_B');ad=reviews('adjudicated')
    assert set(a)==set(b)==expected,f'Review coverage incomplete: A={len(a)} B={len(b)} expected={len(expected)}'
    disputes={c for c in expected if (a[c]['task_verdict'],a[c]['support_verdict'])!=(b[c]['task_verdict'],b[c]['support_verdict'])}
    assert disputes<=set(ad),f'Unadjudicated cases: {sorted(disputes-set(ad))}'
    final=[]
    for c in sorted(expected):
        packet=q.read(REVIEW/'cases'/f'{c}.json')
        for r in [a[c],b[c]]+([ad[c]] if c in disputes else []):
            assert r['case_id']==c and r['task_verdict'] in TASK and r['support_verdict'] in SUPPORT
            assert r['rationale'].strip() and r['confidence'] in ['high','medium','low'] and isinstance(r['source_ids'],list)
        chosen=ad[c] if c in disputes else a[c]
        final.append(dict(**chosen,answer_sha256=q.vh(packet['answer']),packet_sha256=q.sha(REVIEW/'cases'/f'{c}.json'),
            decision_origin='masked_third_adjudication' if c in disputes else 'two_masked_reviewers_agree'))
    # This function never opens the private method key or aggregates by method.
    q.write(RUN/'final_reviews_MASKED.json',final)
    cc=sorted(expected)
    agree={field:agreement([a[c][field] for c in cc],[b[c][field] for c in cc]) for field in ['task_verdict','support_verdict']}
    agree['task_binary']=agreement([a[c]['task_verdict']=='correct' for c in cc],[b[c]['task_verdict']=='correct' for c in cc])
    agree['support_binary']=agreement([a[c]['support_verdict']=='fully_supported' for c in cc],[b[c]['support_verdict']=='fully_supported' for c in cc])
    q.write(RUN/'review_seal.json',dict(status='COMPLETE_MASKED_DOUBLE_REVIEW',unique_cases=len(expected),logical_cases=132,
        disagreements=len(disputes),adjudicated_applied=len(disputes),extra_adjudications_retained=len(set(ad)-disputes),
        final_reviews_sha256=q.sha(RUN/'final_reviews_MASKED.json'),agreement=agree,
        reviewer_file_sha256={str(p.relative_to(ROOT)):q.sha(p) for folder in ['reviewer_A','reviewer_B','adjudicated'] for p in (REVIEW/folder).glob('*.json')},
        masked_case_sha256={str(p.relative_to(ROOT)):q.sha(p) for p in (REVIEW/'cases').glob('*.json')},
        protocol_sha256=q.sha(q.BASE/'PROTOCOL.md'),reviewer_identity='Fresh isolated native AI contexts, inherited runtime model; not human or cross-family review. Content and streaming availability may hint at experimental conditions.'))
    print('Sealed independent blinded double review:',len(expected),'disagreements',len(disputes))

def cluster_effect(before,after,clusters):
    before=np.asarray(before);after=np.asarray(after);d=after-before
    sizes=np.array([len(c) for c in clusters]);sums=np.array([sum(d[c]) for c in clusters]);rng=np.random.default_rng(SEED)
    ix=rng.integers(0,len(clusters),size=(20000,len(clusters)));boots=sums[ix].sum(axis=1)/sizes[ix].sum(axis=1)
    observed=d.mean();extreme=0
    for _ in range(10):
        signs=rng.integers(0,2,size=(10000,len(clusters)))*2-1
        extreme+=int(sum(abs((signs*sums).sum(axis=1)/len(d))>=abs(observed)-1e-15))
    return dict(n_questions=len(d),n_clusters=len(clusters),delta=float(observed),ci95=np.percentile(boots,[2.5,97.5]).tolist(),p_raw=(extreme+1)/100001)

def analyze():
    seal=q.read(RUN/'review_seal.json');assert seal['status']=='COMPLETE_MASKED_DOUBLE_REVIEW'
    assert q.sha(RUN/'final_reviews_MASKED.json')==seal['final_reviews_sha256']
    assert all(q.sha(ROOT/p)==h for p,h in seal['reviewer_file_sha256'].items())
    assert all(q.sha(ROOT/p)==h for p,h in seal['masked_case_sha256'].items())
    plan=q.read(RUN/'plan.json');assert all(q.sha(ROOT/p)==h for p,h in plan['input_sha256'].items())
    private=q.read(RUN/'private_case_key.json')
    final={r['case_id']:r for r in q.read(RUN/'final_reviews_MASKED.json')}
    logical={(j['query_id'],j['method']):c for c,v in private.items() for j in v['logical_jobs']}
    assert len(logical)==132
    qa=q.read(ROOT/'dataset/LiHua-World/qa/query_set.json');cohorts=q.read(RUN/'cohorts.json')
    frozen=q.read(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/evaluated.json')
    tiny={r['query_id']:r for r in frozen if r['family']=='ranking' and r['method']=='TinyBERT' and r['budget']=='original'}
    cards={r['query_id']:r for r in q.read(ROOT/'experiments/research_direction/question_evidence_cards.json')}
    rows=[];index={};unique_receipts={}
    for j in plan['jobs']:
        qid=j['query_id']
        for method,path in [('Original',ROOT/j['original_response_path']),('TinyBERT',RUN/'responses'/f"{j['payload_sha256']}.json")]:
            receipt=q.read(path);assert receipt['status']=='returned';digest=q.vh(receipt['payload'])
            case=logical[qid,method];review=final[case]
            assert private[case]['payload_sha256']==digest and private[case]['answer_sha256']==q.vh(receipt['answer'])==review['answer_sha256']
            em,f1,rouge=score(receipt['answer'],qa[qid]['answer'])
            evidence=tiny[qid] if method=='TinyBERT' else cards[qid]['methods']['Original']
            r=dict(query_id=qid,method=method,question=qa[qid]['question'],reference_answer=qa[qid]['answer'],
                answer=receipt['answer'],case_id=case,payload_sha256=digest,EM=em,F1=f1,ROUGE_L=rouge,
                task_correct=int(review['task_verdict']=='correct'),fully_supported_answer=int(review['support_verdict']=='fully_supported'),
                correct_and_supported=int(review['task_verdict']=='correct' and review['support_verdict']=='fully_supported'),
                task_verdict=review['task_verdict'],support_verdict=review['support_verdict'],review=review,
                Gold_Recall=evidence['recall'] if method=='TinyBERT' else evidence['Gold_Recall'],
                Gold_complete=int(evidence['complete'] if method=='TinyBERT' else evidence['gold_complete']),
                cohort=next(k for k,v in cohorts.items() if qid in v),
                local_prompt_tokens=j['prompt_tokens_o200k'] if method=='TinyBERT' else j['original_cap'],
                provider_prompt_tokens=(receipt.get('usage') or {}).get('prompt_tokens'),
                finish_reason=receipt.get('finish_reason'),reported_model=receipt.get('reported_model') or json.loads(receipt['raw_response']).get('model'),
                response_reused=method=='Original',started_utc=receipt.get('started_utc'),returned_utc=receipt.get('returned_utc'))
            rows.append(r);index[qid,method]=r;unique_receipts[method,digest]=receipt
    qids=sorted({r['query_id'] for r in rows},key=int);assert len(qids)==66 and len(rows)==132
    metrics=['task_correct','F1','fully_supported_answer','EM','correct_and_supported']
    summaries=[];effects=[]
    subsets=dict(all66=qids,**cohorts,h1_incomplete30=sorted(cohorts['recovered24']+cohorts['still_incomplete6'],key=int))
    for group,qq in subsets.items():
        for method in ['Original','TinyBERT']:
            rr=[index[x,method] for x in qq]
            summaries.append(dict(group=group,method=method,n=len(rr),**{m:float(np.mean([r[m] for r in rr])) for m in metrics},
                task_counts=dict(Counter(r['task_verdict'] for r in rr)),support_counts=dict(Counter(r['support_verdict'] for r in rr)),
                task_correct_n=sum(r['task_correct'] for r in rr),fully_supported_n=sum(r['fully_supported_answer'] for r in rr),
                correct_supported_n=sum(r['correct_and_supported'] for r in rr),uncertain_upper=sum(r['task_verdict'] in ['correct','uncertain'] for r in rr)/len(rr)))
        for metric in metrics:
            effects.append(dict(group=group,metric=metric,**paired([index[x,'Original'][metric] for x in qq],[index[x,'TinyBERT'][metric] for x in qq],seed=SEED)))
    primary=[r for r in effects if r['group']=='all66' and r['metric'] in ['task_correct','F1','fully_supported_answer']];holm(primary)
    clusters_map=defaultdict(list)
    for i,x in enumerate(qids):clusters_map[qa[x]['question']].append(i)
    clusters=list(clusters_map.values());assert len(clusters)==64
    cluster=[dict(metric=m,**cluster_effect([index[x,'Original'][m] for x in qids],[index[x,'TinyBERT'][m] for x in qids],clusters)) for m in ['task_correct','F1','fully_supported_answer']];holm(cluster)
    sensitivity=[]
    for folder in ['reviewer_A','reviewer_B']:
        ri=reviews(folder)
        for metric,field,positive in [('task_correct','task_verdict','correct'),('fully_supported_answer','support_verdict','fully_supported')]:
            before=[int(ri[logical[x,'Original']][field]==positive) for x in qids]
            after=[int(ri[logical[x,'TinyBERT']][field]==positive) for x in qids]
            sensitivity.append(dict(reviewer=folder,metric=metric,**paired(before,after,seed=SEED)))
    historical={r['query_id']:r for r in q.read(ROOT/'experiments/h3_answer_validation/runs/v1/per_query_answers.json') if r['method']=='Original'}
    original_regrade=dict(old_correct=sum(r['task_correct'] for r in historical.values()),new_correct=sum(index[x,'Original']['task_correct'] for x in qids),
        old_fully_supported=sum(r['fully_supported_answer'] for r in historical.values()),new_fully_supported=sum(index[x,'Original']['fully_supported_answer'] for x in qids),
        changed_task_qids=[x for x in qids if historical[x]['task_verdict']!=index[x,'Original']['task_verdict']],
        changed_support_qids=[x for x in qids if historical[x]['support_verdict']!=index[x,'Original']['support_verdict']])
    contingency=[]
    for method in ['Original','TinyBERT']:
        rr=[r for r in rows if r['method']==method]
        contingency.append(dict(method=method,gold_complete_correct=sum(r['Gold_complete'] and r['task_correct'] for r in rr),
            gold_complete_not_correct=sum(r['Gold_complete'] and not r['task_correct'] for r in rr),
            gold_incomplete_correct=sum(not r['Gold_complete'] and r['task_correct'] for r in rr),
            gold_incomplete_not_correct=sum(not r['Gold_complete'] and not r['task_correct'] for r in rr)))
    before_correct=np.mean([index[x,'Original']['task_correct'] for x in qids]);after_correct=np.mean([index[x,'TinyBERT']['task_correct'] for x in qids])
    before_unknown=np.mean([index[x,'Original']['task_verdict']=='uncertain' for x in qids]);after_unknown=np.mean([index[x,'TinyBERT']['task_verdict']=='uncertain' for x in qids])
    uncertainty=dict(main_uncertain_is_incorrect=True,Original_correct_lower=float(before_correct),Original_correct_upper=float(before_correct+before_unknown),
        TinyBERT_correct_lower=float(after_correct),TinyBERT_correct_upper=float(after_correct+after_unknown),
        delta_conservative_lower=float(after_correct-before_correct-before_unknown),delta_conservative_upper=float(after_correct+after_unknown-before_correct),
        caveat='Identification bounds, not confidence intervals or rejudged outcomes; may assign uncertain arms differently.')
    attempts=[q.read(p) for p in (RUN/'attempts').glob('*.json')]
    new=list({j['payload_sha256']:q.read(RUN/'responses'/f"{j['payload_sha256']}.json") for j in plan['jobs']}.values())
    usage={k:sum((r.get('usage') or {}).get(k,0) or 0 for r in new) for k in ['prompt_tokens','completion_tokens','total_tokens']}
    audit=q.read(RUN/'generation_audit.json');assert audit['status']=='PASS_COMPLETE_GENERATION'
    excluded=set(q.read(RUN/'budget_sensitivity_definition.json')['excluded_qids']);budget_ids=[x for x in qids if x not in excluded]
    budget_effects=[dict(metric=m,**paired([index[x,'Original'][m] for x in budget_ids],[index[x,'TinyBERT'][m] for x in budget_ids],seed=SEED)) for m in ['task_correct','F1','fully_supported_answer']];holm(budget_effects)
    q.write(RUN/'per_query_answers.json',rows)
    q.write(RUN/'answer_analysis.json',dict(status='COMPLETE',n=66,unique_question_texts=64,logical_answers=132,unique_cases=len(final),
        summaries=summaries,effects=effects,primary_family='Three all66 comparisons Holm corrected: task_correct,F1,fully_supported_answer',
        cluster_sensitivity=cluster,reviewer_sensitivity=sensitivity,review_agreement=seal['agreement'],review_seal=seal,
        historical_original_regrade=original_regrade,gold_answer_contingency=contingency,
        uncertainty_bounds=uncertainty,
        provider_budget_sensitivity=dict(n=len(budget_ids),excluded_qids=sorted(excluded,key=int),effects=budget_effects),
        calls=dict(local_preconnect_blocks=sum('WinError 10013' in r.get('error','') for r in attempts),
            preconnect_refusals=sum('WinError 10061' in r.get('error','') for r in attempts),
            provider_attempts=sum(not any(c in r.get('error','') for c in ['WinError 10013','WinError 10061']) for r in attempts),successful_unique_new=len(new),
            reused_original_logical=66,new_usage=usage,reported_models=dict(Counter(r['reported_model'] for r in rows)),
            truncated_logical=sum(r['finish_reason']=='length' for r in rows),monetary_cost=None)))
    fields=['query_id','method','cohort','F1','EM','task_correct','fully_supported_answer','correct_and_supported','Gold_Recall','Gold_complete','task_verdict','support_verdict','local_prompt_tokens','provider_prompt_tokens','case_id']
    with (RUN/'per_query_answers.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:r[k] for k in fields} for r in rows)
    print('All66 summaries:',[r for r in summaries if r['group']=='all66'])
    print('Primary paired comparisons:',primary)

if __name__=='__main__':
    assert len(sys.argv)==2 and sys.argv[1] in ['seal','analyze']
    globals()[sys.argv[1]]()
