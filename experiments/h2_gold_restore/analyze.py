"""Analyze stored H2 responses with unchanged lexical metrics and paired CIs."""
from collections import Counter
import csv
import io
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
import experiment as e
sys.path.insert(0,str(e.ROOT/'reproduce'))
from evaluate_results import score


def paired(a,b,seed=e.SEED):
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float);delta=b-a;n=len(delta)
    rng=np.random.default_rng(seed)
    idx=rng.integers(0,n,size=(20000,n));samples=delta[idx].mean(axis=1)
    ci=np.percentile(samples,[2.5,97.5]).tolist()
    nonzero=delta[np.abs(delta)>1e-12]
    if not len(nonzero):p=1.0
    elif set(np.round(nonzero,12))<={-1.,1.}:
        wins=int(sum(nonzero>0));m=len(nonzero)
        p=min(1.0,2*sum(math.comb(m,k) for k in range(min(wins,m-wins)+1))/2**m)
    else:
        target=abs(delta.mean());extreme=0
        for _ in range(10):
            signs=rng.integers(0,2,size=(10000,n))*2-1
            extreme+=int(sum(np.abs((signs*delta).mean(axis=1))>=target-1e-15))
        p=(extreme+1)/100001
    return dict(n=n,mean_before=float(a.mean()),mean_after=float(b.mean()),delta=float(delta.mean()),
        ci95=ci,p_raw=p,improved=int(sum(delta>1e-12)),degraded=int(sum(delta< -1e-12)),unchanged=int(sum(abs(delta)<=1e-12)))


def holm(entries):
    previous=0;m=len(entries)
    for index,item in enumerate(sorted(entries,key=lambda x:x['p_raw'])):
        adjusted=min(1,max(previous,(m-index)*item['p_raw']));item['p_holm']=adjusted;previous=adjusted


def exact_sign_p(before,after):
    """Post-analysis numerical sensitivity: enumerate all signs via meet-in-middle."""
    d=np.asarray(after,dtype=float)-np.asarray(before,dtype=float)
    d=d[np.abs(d)>1e-12]
    if not len(d):return 1.0
    assert len(d)<=30
    left=np.array([0.]);right=np.array([0.]);middle=len(d)//2
    for w in d[:middle]:left=np.concatenate((left+w,left-w))
    for w in d[middle:]:right=np.concatenate((right+w,right-w))
    left.sort();target=abs(d.sum())
    count=np.sum(len(left)-np.searchsorted(left,target-right-1e-13,'left')+
        np.searchsorted(left,-target-right+1e-13,'right'))
    return min(1.,int(count)/2**len(d))


def blind_id(qid,arm):return e.vh(['h2-review-mask',e.SEED,qid,arm])[:10]


def review_pack():
    plan=e.read(e.RUN/'plan.json');specs={r['query_id']:r for r in e.read(e.RUN/'contexts.json')}
    audit={r['query_id']:r for r in e.read(e.RUN/'source_audit.json')}
    packets=[];keys={}
    for job in plan['jobs']:
        path=e.RUN/'responses'/f"{job['query_id']}_{job['arm']}.json"
        if not path.exists():continue
        answer=e.read(path)
        if answer['status']!='returned':continue
        qid,arm=job['query_id'],job['arm'];key=blind_id(qid,arm)
        keys[key]=dict(query_id=qid,arm=arm,payload_sha256=job['payload_sha256'])
        context=specs[qid]['contexts'][arm]
        texts=list(csv.reader(io.StringIO(context.split('-----Sources-----\n```csv\n',1)[1].rsplit('\n```',1)[0])))[1:]
        packets.append(dict(case_id=key,query_id=qid,question=specs[qid]['question'],
            answer=answer['answer'],context_sources=texts,source_audit=audit[qid],
            finish_reason=answer['finish_reason'],payload_sha256=job['payload_sha256']))
    packets.sort(key=lambda x:(int(x['query_id']),x['case_id']))
    e.write(e.RUN/'review_packets.json',packets);e.write(e.RUN/'review_key.json',keys)
    print('Review packets:',len(packets))


def main():
    plan=e.read(e.RUN/'plan.json');specs={r['query_id']:r for r in e.read(e.RUN/'contexts.json')}
    audit={r['query_id']:r for r in e.read(e.RUN/'source_audit.json')}
    assert all(e.sha(e.ROOT/p)==h for p,h in plan['input_sha256'].items())
    gold=e.read(e.ROOT/'dataset/LiHua-World/qa/query_set.json')
    rows=[];receipts=[]
    for qid in plan['query_ids']:
        row=dict(query_id=qid,question=specs[qid]['question'],gold_answer=gold[qid]['answer'],
            source_issue=audit[qid]['annotation_issue'])
        for arm in ['A','B','C']:
            path=e.RUN/'responses'/f'{qid}_{arm}.json';r=e.read(path)
            assert r['status']=='returned',f'Missing response Q{qid}/{arm}'
            job=next(j for j in plan['jobs'] if j['query_id']==qid and j['arm']==arm)
            assert r['payload']==job['payload'] and r['payload_sha256']==e.vh(r['payload'])==job['payload_sha256']
            em,f1,_=score(r['answer'],gold[qid]['answer'])
            row[arm]=dict(answer=r['answer'],EM=em,F1=f1,
                evidence_recall=specs[qid]['evidence'][arm]['recall'],
                timestamp_visibility_proxy=audit[qid]['timestamp_witness_visibility_proxy'][arm],
                provider_prompt_tokens=(r.get('usage') or {}).get('prompt_tokens'),
                local_prompt_tokens=job['prompt_tokens_o200k'],finish_reason=r.get('finish_reason'),
                truncated=r.get('response_truncated',False),blind_id=blind_id(qid,arm),
                started_utc=r.get('started_utc'),returned_utc=r.get('returned_utc'),
                reported_model=json.loads(r['raw_response']).get('model'))
            receipts.append(r)
        assert len({row[a]['local_prompt_tokens'] for a in 'ABC'})==1
        rows.append(row)
    assert len(rows)==30 and len(receipts)==90
    aggregate={arm:dict(n=30,EM=np.mean([r[arm]['EM'] for r in rows]).item(),
        F1=np.mean([r[arm]['F1'] for r in rows]).item(),
        Gold_Evidence_Recall=np.mean([r[arm]['evidence_recall'] for r in rows]).item(),
        truncated=sum(r[arm]['truncated'] for r in rows)) for arm in 'ABC'}
    effects=[];primary=[]
    for comparison,before,after in [('B-A','A','B'),('B-C','C','B'),('C-A','A','C')]:
        for metric in ['EM','F1']:
            result=dict(comparison=comparison,metric=metric,**paired([r[before][metric] for r in rows],[r[after][metric] for r in rows]))
            effects.append(result)
            if comparison!='C-A':primary.append(result)
    holm(primary)
    exact_checks=[]
    for before in ['A','C']:
        for metric in ['EM','F1']:
            exact_checks.append(dict(comparison=f'B-{before}',metric=metric,
                p_raw=exact_sign_p([r[before][metric] for r in rows],[r['B'][metric] for r in rows])))
    holm(exact_checks)
    reviews_path=e.RUN/'source_based_review.json'
    semantic=None
    if reviews_path.exists():
        review_rows=e.read(reviews_path);review_index={r['case_id']:r for r in review_rows}
        assert len(review_index)==90
        for r in rows:
            for arm in 'ABC':
                review=review_index[r[arm]['blind_id']]
                assert review['payload_sha256']==next(j['payload_sha256'] for j in plan['jobs'] if j['query_id']==r['query_id'] and j['arm']==arm)
                assert review['task_verdict'] in ['correct','incorrect','partial','abstain','uncertain']
                assert review['support_verdict'] in ['fully_supported','partially_supported','unsupported','faithful_abstention','uncertain']
                r[arm]['source_review']=review
                r[arm]['task_correct']=int(review['task_verdict']=='correct')
                r[arm]['fully_supported_answer']=int(review['support_verdict']=='fully_supported')
                r[arm]['correct_and_supported']=int(review['task_verdict']=='correct' and review['support_verdict']=='fully_supported')
        sem_aggregate={arm:{key:sum(r[arm][key] for r in rows)/30 for key in
            ['task_correct','fully_supported_answer','correct_and_supported']} for arm in 'ABC'}
        sem_effects=[]
        for comparison,before,after in [('B-A','A','B'),('B-C','C','B'),('C-A','A','C')]:
            for metric in ['task_correct','fully_supported_answer','correct_and_supported']:
                sem_effects.append(dict(comparison=comparison,metric=metric,
                    **paired([r[before][metric] for r in rows],[r[after][metric] for r in rows])))
        holm([r for r in sem_effects if r['comparison']!='C-A'])
        clear=[r for r in rows if r['source_issue'] is None]
        sensitivity=[]
        for before,after in [('A','B'),('C','B')]:
            for metric in ['task_correct','fully_supported_answer','correct_and_supported']:
                sensitivity.append(dict(comparison=f'{after}-{before}',metric=metric,
                    **paired([r[before][metric] for r in clear],[r[after][metric] for r in clear])))
        semantic=dict(aggregate=sem_aggregate,effects=sem_effects,
            preflagged_question_ids=[r['query_id'] for r in rows if r['source_issue'] is not None],
            clear_source_subset_n=len(clear),clear_source_subset_effects=sensitivity,
            verdict_counts={arm:dict(Counter(r[arm]['source_review']['task_verdict'] for r in rows)) for arm in 'ABC'},
            support_verdict_counts={arm:dict(Counter(r[arm]['source_review']['support_verdict'] for r in rows)) for arm in 'ABC'},
            review_type='single-assistant source-based review; partial masking, not human gold or independent review')
    length=[]
    for r in rows:
        a,b,c=(r[x]['provider_prompt_tokens'] for x in 'ABC')
        length.append(dict(query_id=r['query_id'],A=a,B=b,C=c,BC_difference=b-c,
            BC_relative_difference=abs(b-c)/((b+c)/2),
            AB_relative_difference=abs(b-a)/((a+b)/2)))
    usage={k:sum((r.get('usage') or {}).get(k,0) or 0 for r in receipts)
        for k in ['prompt_tokens','completion_tokens','total_tokens']}
    initial=list((e.RUN/'initial_receipts').glob('*.json'));attempts=list((e.RUN/'attempts').glob('*.json'))
    attempt_receipts=[e.read(p) for p in initial+attempts]
    calls=dict(physical_attempts=len(attempt_receipts),successful=sum(r['status']=='returned' for r in attempt_receipts),
        failed=sum(r['status']=='failed' for r in attempt_receipts),usage=usage,monetary_cost=None)
    assert calls['physical_attempts']<=e.read(e.RUN/'connection_retry_authorization.json')['max_total_attempts'] and calls['successful']==90
    result=dict(status='COMPLETE',n=30,aggregate=aggregate,effects=effects,semantic=semantic,
        exact_primary_p_sensitivity=exact_checks,
        reported_models=dict(Counter(r[arm]['reported_model'] for r in rows for arm in 'ABC')),
        cross_UTC_date_question_ids=[r['query_id'] for r in rows if len({(r[arm]['started_utc'] or '')[:10] for arm in 'ABC'})>1],
        length_audit=length,provider_BC_relative_difference_mean=float(np.mean([r['BC_relative_difference'] for r in length])),
        provider_BC_relative_difference_max=max(r['BC_relative_difference'] for r in length),
        BC_provider_length_within_one_percent=sum(r['BC_relative_difference']<=.01 for r in length),calls=calls)
    e.write(e.RUN/'per_query_results.json',rows);e.write(e.RUN/'analysis.json',result)
    buffer=io.StringIO(newline='');fields=['query_id','question','gold_answer']+[f'{a}_{k}' for a in 'ABC' for k in
        ['EM','F1','evidence_recall','provider_prompt_tokens','local_prompt_tokens','task_verdict','support_verdict']]
    writer=csv.DictWriter(buffer,fieldnames=fields);writer.writeheader()
    for r in rows:
        flat={k:r[k] for k in ['query_id','question','gold_answer']}
        for arm in 'ABC':
            flat.update({f'{arm}_{k}':r[arm].get(k) for k in ['EM','F1','evidence_recall','provider_prompt_tokens','local_prompt_tokens']})
            flat[f'{arm}_task_verdict']=r[arm].get('source_review',{}).get('task_verdict')
            flat[f'{arm}_support_verdict']=r[arm].get('source_review',{}).get('support_verdict')
        writer.writerow(flat)
    (e.RUN/'per_query_results.csv').write_text(buffer.getvalue(),encoding='utf-8-sig')
    print(json.dumps({k:v for k,v in result.items() if k in ['status','n','aggregate','effects','calls']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    if '--review-pack' in sys.argv:review_pack()
    else:main()
