"""Fresh full637 five-arm reader study, using unchanged legacy evaluator adapters."""
from __future__ import annotations
import copy,csv,json,math,os,random,sys
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.path.insert(0,str(LI))
import source_scope_acc as trial
import source_scope_review as review
import source_scope_io as io

app=trial.app
SELECTED=BASE/'runs/unifiedv1';OUT=BASE/'runs/unified_acc_v1'
SOURCE=LI/'source_scope_acc_v1'
METHODS=('B','SourceOnly','DirectOnly','ReplyOnly','Unified')
ROUND='unified-witness-full637-fresh-20261028-v1'
DISCLOSURE=('Fresh full637 five-arm contemporaneous automatic evaluation. Exact identical payloads are deduplicated within this new run; no historical generation/review cache is used. '
    'All637 previously used for development; same-model provisional A/B and adjudication labels, not human gold. '
    'No independent graph-versus-strong-text quality contrast: equal Unified inputs share output. Server/backend changes during this batch cannot be excluded.')


def prepare(run):
    if (run/'protocol.json').exists():app.protocol(run);return app.ev.read(run/'preflight.json')
    assert app.ev.read(SELECTED/'independent_verification.json')['queries']==637
    selection=app.ev.read(SELECTED/'selection_seal.json')
    assert all(app.runner.sha(SELECTED/p)==h for p,h in selection['files_sha256'].items())
    app.copy_exact(SOURCE/'queries.json',run/'queries.json')
    queries=app.ev.read(run/'queries.json');assert len(queries)==637
    old={j['query_id']:j for j in app.ev.read(SOURCE/'generation_plan.json')['jobs'] if j['method']=='StrictScope'}
    rng=random.Random(20261028);order=list(queries);rng.shuffle(order);jobs=[];contexts={};randomization=[]
    for n,q in enumerate(order,1):
        qid=q['id'];selected=app.ev.read(SELECTED/'contexts'/(qid+'.json'));previous=app.ev.read(SOURCE/'contexts'/(qid+'.json'))['methods']['StrictScope']
        assert selected['question']==q['question'] and selected['methods']['B']['context']==previous['context']
        methods={}
        for method in METHODS:
            info=copy.deepcopy(selected['methods'][method]);info.setdefault('context_sha256',app.ev.digest(info['context']))
            methods[method]=info
        record=dict(qid=qid,question=q['question'],type=q['type'],budget=selected['budget'],methods=methods)
        cp=run/'contexts'/(qid+'.json');app.ev.freeze(cp,record);contexts[str(cp.relative_to(run))]=app.runner.sha(cp)
        method_order=list(METHODS);rng.shuffle(method_order);randomization.append(dict(qid=qid,methods=method_order))
        for method in method_order:
            payload=copy.deepcopy(old[qid]['payload']);original=previous['context']
            assert payload['messages'][0]['content'].count(original)==1
            payload['messages'][0]['content']=payload['messages'][0]['content'].replace(original,methods[method]['context'],1)
            assert payload['model']==app.runner.MODEL and payload['temperature']==0 and payload['max_tokens']==4096
            assert methods[method]['prompt_tokens']<=record['budget'] and len(methods[method]['selected_chunk_ids'])<=30
            assert app.ev.token_estimate(payload)==methods[method]['prompt_tokens']
            jobs.append(dict(kind='generation',query_id=qid,method=method,payload=payload,payload_sha256=app.ev.digest(payload),context_path=str(cp.relative_to(run)),response_subdir='responses'))
        if n%100==0:print(f'prepare reader {n}/637',flush=True)
    protected={}
    files=[Path(__file__),BASE/'READER_PROTOCOL.md',SELECTED/'selection_seal.json',SELECTED/'independent_verification.json',
        SOURCE/'generation_plan.json',SOURCE/'protocol.json',ROOT/'dataset/LiHua-World/qa/query_set.json']
    files += [LI/f for f in ['source_scope_acc.py','source_scope_review.py','source_scope_io.py','typed_join_acc.py','run_event_binding_acc.py','recover_source_scope_reviews.py']]
    files += [app.LEGACY/f for f in ['evaluation.py','experiment.py','finish_full_acc.py','finish_indexed_acc.py','indexed_witnesses.py','original_baseline.py','audit_review_receipts.py','verify_full637_acc.py']]
    files += [ROOT/'experiments/qa_blind_review_20261018/rubric.json',ROOT/'minirag/prompt.py']
    for p in files:
        protected[str(p.relative_to(ROOT))]=app.runner.sha(p)
        dest=run/'source_snapshot'/p.name;app.copy_exact(p,dest)
    protocol=dict(methods=list(METHODS),model=app.runner.MODEL,provider=app.runner.PROVIDER,temperature=0,max_tokens=4096,
        protected_inputs=protected,round=ROUND,cohort_qids=[q['id'] for q in queries],randomization_seed=20261028,
        created_at=app.now(),disclosure=DISCLOSURE,price='unknown',fresh_generation_all637=True,
        recovery='At most3 indexed format requests including initial, then2 validation formats; bounded transport; first valid labels retained.')
    app.ev.freeze(run/'protocol.json',protocol)
    app.ev.freeze(run/'generation_plan.json',dict(model=app.runner.MODEL,provider=app.runner.PROVIDER,
        protocol_sha256=app.runner.sha(run/'protocol.json'),context_sha256=contexts,jobs=jobs))
    app.ev.freeze(run/'generation_reuse_manifest.json',dict(rows=[]))
    app.ev.freeze(run/'randomization.json',dict(seed=20261028,order=randomization))
    app.ev.freeze(run/'adjudication_token_overrides.json',{})
    app.free.install_policy(run);app.indexed.install_protocol(run)
    unique={j['payload_sha256']:j for j in jobs}
    pre=dict(queries=637,methods=list(METHODS),logical_generation_jobs=len(jobs),new_generation_unique=len(unique),
        maximum_initial_review_requests=2*len(unique),maximum_adjudication_cases=len(unique),
        exact_review_unique_after_answers_frozen=True,model=app.runner.MODEL,provider=app.runner.PROVIDER,
        temperature=0,max_tokens=4096,price='unknown',remote_calls_by_prepare=0,disclosure=DISCLOSURE)
    app.ev.freeze(run/'preflight.json',pre);return pre


def finish(run):
    result=app.ev.read(run/'evaluation_summary.json');assert trial.publish(run,result)
    app.validator.verify(run,methods=METHODS)
    rows={(r['query_id'],r['method']):r for r in result['rows']};jobs={(j['query_id'],j['method']):j for j in app.ev.read(run/'generation_plan.json')['jobs']}
    predictions=[];pairs={}
    for q in app.ev.read(run/'queries.json'):
        for method in METHODS:
            j=jobs[q['id'],method];rec=app.ev.valid_receipt(run/'responses'/(j['payload_sha256']+'.json'),j);assert rec is not None
            rating=rows[q['id'],method]['rating']['rating']
            predictions.append(dict(qid=q['id'],type=q['type'],method=method,question=q['question'],answer=rec['answer'],task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict']))
    for baseline in METHODS[:-1]:
        wins=[];losses=[];jointwins=[];jointlosses=[]
        for q in app.ev.read(run/'queries.json'):
            a=rows[q['id'],baseline]['rating']['rating'];b=rows[q['id'],'Unified']['rating']['rating']
            ac=a['task_verdict']=='correct';bc=b['task_verdict']=='correct'
            aj=ac and a['support_verdict']=='fully_supported';bj=bc and b['support_verdict']=='fully_supported'
            if bc and not ac:wins.append(q['id'])
            if ac and not bc:losses.append(q['id'])
            if bj and not aj:jointwins.append(q['id'])
            if aj and not bj:jointlosses.append(q['id'])
        n=len(wins)+len(losses);p=min(1,2*sum(math.comb(n,k) for k in range(min(len(wins),len(losses))+1))/2**n) if n else 1
        pairs[baseline+'_to_Unified']=dict(task_wins=wins,task_losses=losses,joint_wins=jointwins,joint_losses=jointlosses,mcnemar_unclustered_exploratory=p)
    app.ev.write(run/'predictions.json',predictions);app.ev.write(run/'paired_cases.json',pairs)
    with io.native(run/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(predictions[0]));w.writeheader();w.writerows(predictions)
    lines=['# 全637题五组统一Reader结果','',DISCLOSURE,'','|方法|ACC|完整支持率|正确且完整支持率|','|---|---:|---:|---:|']
    for m in METHODS:
        c=result['groups']['all'][m]['counts'];lines.append('|'+m+'|'+ '|'.join(f'{c[k]}/637 ({100*c[k]/637:.2f}%)' for k in ['correct','fully_supported','joint'])+'|')
    lines+=['','全量分母固定637；子集见evaluation_summary.json；配对胜负见paired_cases.json。','自动评分不是人工金标准；同一数据反复开发、重复问题相关、批次内后端漂移仍需披露。']
    io.native(run/'FINAL_RESULTS.md').write_text('\n'.join(lines)+'\n','utf-8')
    app.ev.write(run/'completion_verification.json',dict(status='PASS_FULL637_FIVE_ARM_FRESH',methods=list(METHODS),denominator=637,completed_at=app.now()))
    app.state(run,'complete',status='PASS',final_scores={m:result['groups']['all'][m]['counts'] for m in METHODS})


def configure(use_cache=True):
    trial.METHODS=METHODS;trial.OUT=OUT;trial.CURRENT=SOURCE;trial.PARENTS=[];trial.ROUND=ROUND;trial.DISCLOSURE=DISCLOSURE
    review.ROUND=ROUND;trial.prepare=prepare;trial.finish=finish
    trial.configure(use_cache=use_cache)
    app.prepare=prepare;app.finish=finish
    io.install(app)


if __name__=='__main__':configure();trial.main()
