"""Prospective source-scope trial: fresh paired3-arm generation and re-review.

All business and previous-run files are read-only. Explicit --send is required.
"""
from __future__ import annotations
import argparse,copy,csv,json,math,os,random,sys
from pathlib import Path
sys.dont_write_bytecode=True
import typed_join_acc as shared
import run_event_binding_acc as app
from source_scope_selector import METHODS
from source_scope_review import ROUND,fresh_packet,schema_payload

BASE=Path(__file__).resolve().parent
SELECTED=BASE/'source_scope_v1'
OUT=BASE/'source_scope_acc_v1'
CURRENT=BASE/'typed_join_acc_v1'
PARENTS=[app.PARENT,BASE/'event_binding_acc_v1',CURRENT]
SEED=20261027
DISCLOSURE=('Prospective source-scope development trial on all637. Intervention questions receive fresh contemporaneous three-arm generations and fresh masked same-model A/B review; unchanged questions share exact cached answers/ratings. '
    'Historical569/637 is a separate comparison, not the primary within-round control. Same-model provisional AI labels, not human gold. Scope changes actual length and can restore original document chunk order; no length/position-matched control.')


def prepare(run):
    if (run/'protocol.json').exists():app.protocol(run);return app.ev.read(run/'preflight.json')
    selection=app.ev.read(SELECTED/'selection_summary.json');cohort=set(selection['cohort_qids'])
    seal=app.ev.read(SELECTED/'selection_seal.json');assert all(app.runner.sha(SELECTED/p)==h for p,h in seal['files_sha256'].items())
    app.copy_exact(CURRENT/'queries.json',run/'queries.json')
    old={j['query_id']:j for j in app.ev.read(CURRENT/'generation_plan.json')['jobs'] if j['method']=='TypedJoin'}
    queries=app.ev.read(run/'queries.json');byid={q['id']:q for q in queries}
    qorder=sorted(cohort,key=int);rng=random.Random(SEED);rng.shuffle(qorder)
    qorder += [q['id'] for q in queries if q['id'] not in cohort]
    jobs=[];contexts={};reuse=[];fresh_order=[]
    for qid in qorder:
        record=app.ev.read(SELECTED/'contexts'/(qid+'.json'));cp=run/'contexts'/(qid+'.json')
        app.copy_exact(SELECTED/'contexts'/(qid+'.json'),cp);contexts[str(cp.relative_to(run))]=app.runner.sha(cp)
        baseline=record['methods']['Current']['context'];old_context=app.ev.read(CURRENT/'contexts'/(qid+'.json'))['methods']['TypedJoin']['context']
        assert baseline==old_context
        order=list(METHODS)
        if qid in cohort:rng.shuffle(order);fresh_order.append(dict(qid=qid,method_order=order))
        for method in order:
            payload=copy.deepcopy(old[qid]['payload']);assert payload['messages'][0]['content'].count(old_context)==1
            value=record['methods'][method];payload['messages'][0]['content']=payload['messages'][0]['content'].replace(old_context,value['context'],1)
            assert payload['model']==app.runner.MODEL and payload['temperature']==0 and payload['max_tokens']==4096
            assert value['prompt_tokens']<=record['budget'] and len(value['selected_chunk_ids'])<=30
            h=app.ev.digest(payload)
            job=dict(kind='generation',query_id=qid,method=method,payload=payload,payload_sha256=h,context_path=str(cp.relative_to(run)),response_subdir='responses')
            jobs.append(job)
            if qid not in cohort:
                assert payload==old[qid]['payload']
                src=CURRENT/'responses'/(h+'.json');assert app.ev.valid_receipt(src,old[qid]) is not None
                app.copy_exact(src,run/'responses'/src.name)
                reuse.append(dict(qid=qid,method=method,source=str(src.relative_to(app.ROOT)),sha256=app.runner.sha(src)))
    protected=dict(app.ev.read(CURRENT/'protocol.json')['protected_inputs'])
    code=[Path(__file__),BASE/'source_scope_selector.py',BASE/'source_scope_review.py',BASE/'run_source_scope.py',
        BASE/'SOURCE_SCOPE_PROTOCOL_V1.md',BASE/'typed_join_acc.py',BASE/'run_event_binding_acc.py',
        SELECTED/'frozen_protocol.json',SELECTED/'selection_seal.json',SELECTED/'selection_summary.json']
    for parent in PARENTS:
        code += [parent/name for name in ['protocol.json','generation_plan.json','full637_verification.json','evaluation_summary.json','review_repair_index.json']]
    for p in code:protected[str(p.relative_to(app.ROOT))]=app.runner.sha(p)
    fresh={j['payload_sha256'] for j in jobs if j['query_id'] in cohort}
    p=dict(methods=list(METHODS),model=app.runner.MODEL,provider=app.runner.PROVIDER,temperature=0,max_tokens=4096,
        protected_inputs=protected,round=ROUND,cohort_qids=sorted(cohort,key=int),randomization_seed=SEED,
        review_initial='prospective indexed+schema,8192 output tokens; exact original span decoder and unchanged rubric',
        recovery='At most3 indexed requests including initial per invalid canonical grade, then at most2 validation-format requests. First valid labels retained.',
        disclosure=DISCLOSURE,price='unknown',created_at=app.now())
    app.ev.freeze(run/'protocol.json',p)
    app.ev.freeze(run/'generation_plan.json',dict(model=app.runner.MODEL,provider=app.runner.PROVIDER,
        protocol_sha256=app.runner.sha(run/'protocol.json'),context_sha256=contexts,jobs=jobs))
    app.ev.freeze(run/'generation_reuse_manifest.json',dict(rows=reuse))
    app.ev.freeze(run/'randomization.json',dict(seed=SEED,cohort_fresh_requests=fresh_order))
    app.free.install_policy(run);app.indexed.install_protocol(run)
    # Unchanged cases use their original adjudication caps and receipts.
    overrides={}
    for parent in PARENTS:
        path=parent/'adjudication_token_overrides.json'
        if path.exists():
            for h,cap in app.ev.read(path).items():
                if h in overrides:assert overrides[h]==cap
                overrides[h]=cap
    app.ev.freeze(run/'adjudication_token_overrides.json',overrides)
    pre=dict(queries=637,methods=list(METHODS),intervention_questions=len(cohort),
        new_generation_unique=len(fresh),new_generation_logical=len(cohort)*len(METHODS),
        maximum_initial_review_requests=2*len(cohort)*len(METHODS),unchanged_shared_questions=637-len(cohort),
        model=app.runner.MODEL,provider=app.runner.PROVIDER,price='unknown',disclosure=DISCLOSURE,
        remote_calls_by_prepare=0)
    app.ev.freeze(run/'preflight.json',pre);return pre


def prepare_reviews(run):
    if (run/'review_plan.json').exists() and app.ev.read(run/'review_plan.json').get('scope_round')==ROUND:return
    app.ev.prepare_review(run)
    raw_plan=app.ev.read(run/'review_plan.json');raw_private=app.ev.read(run/'private_review_key.json')
    app.ev.freeze(run/'protocol_history/pre_namespace_review_plan.json',raw_plan)
    app.ev.freeze(run/'protocol_history/pre_namespace_private_key.json',raw_private)
    cohort=set(app.ev.read(run/'protocol.json')['cohort_qids']);private={};jobs=[]
    rubric=app.ev.read(app.ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    for case,info in raw_private.items():
        original=app.ev.read(run/'masked_review/cases'/(case+'.json'))
        affected=[j for j in info['logical_jobs'] if j['query_id'] in cohort]
        other=[j for j in info['logical_jobs'] if j['query_id'] not in cohort]
        for logical,packet in [(other,original),(affected,fresh_packet(original))]:
            if not logical:continue
            key=packet['case_id'];app.ev.freeze(run/'masked_review/cases'/(key+'.json'),packet)
            private[key]=dict(answer_sha256=info['answer_sha256'],logical_jobs=logical)
            for role in ['A','B']:
                payload=app.ev.review_payload(packet,rubric,app.runner.MODEL,role)
                jobs.append(dict(case_id=key,reviewer=role,kind='review_'+role,response_subdir='reviews',
                    payload=payload,payload_sha256=app.ev.digest(payload),prompt_tokens_o200k=None))
    jobs=list({j['payload_sha256']:j for j in jobs}.values());jobs.sort(key=lambda j:app.ev.digest([ROUND,j['payload_sha256']]))
    app.ev.write(run/'private_review_key.json',private)
    app.ev.write(run/'review_plan.json',dict(**{k:v for k,v in raw_plan.items() if k!='jobs'},jobs=jobs,scope_round=ROUND,
        protocol_sha256=app.runner.sha(run/'protocol.json'),model=app.runner.MODEL,provider=app.runner.PROVIDER))
    app.reuse_reviews(run,['review_plan.json'])
    index_path=run/'review_repair_index.json';index=app.ev.read(index_path);initial=[]
    for job in jobs:
        packet=app.ev.read(run/'masked_review/cases'/(job['case_id']+'.json'))
        try:
            if app.ev.load_rating(run,job,packet) is not None:continue
        except (ValueError,KeyError,TypeError):pass
        assert all(j['query_id'] in cohort for j in private[job['case_id']]['logical_jobs']),'Unexpected uncached noncohort rating'
        payload=schema_payload(packet,rubric,app.runner.MODEL,job['reviewer'],1)
        payload['messages'][0]['content']+='\nThis indexed format was registered before the experiment. This is the first review request, not a replacement of a valid grade.'
        replacement=dict(case_id=job['case_id'],reviewer=job['reviewer'],kind='scope_initial_'+job['reviewer'],
            response_subdir='indexed_reviews',rating_format='indexed-source-lines-v1',original_payload_sha256=job['payload_sha256'],
            indexed_recovery_round=1,prospective_initial=True,payload=payload,payload_sha256=app.ev.digest(payload))
        index.setdefault(job['payload_sha256'],[]).append(replacement);initial.append(replacement)
    app.ev.write(index_path,index)
    app.ev.freeze(run/'indexed_initial_plan.json',dict(model=app.runner.MODEL,provider=app.runner.PROVIDER,
        protocol_sha256=app.runner.sha(run/'protocol.json'),jobs=initial,scope_round=ROUND))
    assert len(initial)<=app.ev.read(run/'preflight.json')['maximum_initial_review_requests']
    print({'new_initial_indexed_reviews':len(initial)},flush=True)


def publish(run,result):
    expected={(q['id'],m) for q in app.ev.read(run/'queries.json') for m in METHODS}
    actual=[(r['query_id'],r['method']) for r in result['rows']]
    complete=(result['status']=='COMPLETE_PROVISIONAL' and len(actual)==len(expected)==637*len(METHODS)
        and set(actual)==expected and all(r['generation_returned'] and r['rating'] for r in result['rows']))
    app.ev.write(run/'full637_acc.json',dict(status='COMPLETE_PROVISIONAL' if complete else 'INCOMPLETE',
        denominator_per_method=637,groups=result['groups'],final_scores=result['groups']['all'] if complete else None,disclosure=DISCLOSURE))
    app.state(run,'scoring',resolved={m:result['groups']['all'][m]['resolved'] for m in METHODS},complete=complete)
    return complete


def finish(run):
    result=app.ev.read(run/'evaluation_summary.json');assert publish(run,result)
    app.validator.verify(run,methods=METHODS)
    cohort=set(app.ev.read(run/'protocol.json')['cohort_qids'])
    jobs={(j['query_id'],j['method']):j for j in app.ev.read(run/'generation_plan.json')['jobs']}
    rows={(r['query_id'],r['method']):r for r in result['rows']}
    historical={r['query_id']:r for r in app.ev.read(CURRENT/'evaluation_summary.json')['rows'] if r['method']=='TypedJoin'}
    predictions=[];pairrows=[];groups={};efficiency={}
    for q in app.ev.read(run/'queries.json'):
        qid=q['id'];record=dict(qid=qid,type=q['type'],question=q['question'],intervention=qid in cohort)
        for method in METHODS:
            job=jobs[(qid,method)];rec=app.ev.valid_receipt(run/'responses'/(job['payload_sha256']+'.json'),job);assert rec is not None
            rating=rows[(qid,method)]['rating']['rating'];record[method]=rating
            predictions.append(dict(qid=qid,type=q['type'],question=q['question'],method=method,intervention=qid in cohort,
                answer=rec['answer'],task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict'],
                payload_sha256=job['payload_sha256']))
            if qid not in cohort:
                assert (rating['task_verdict'],rating['support_verdict'])==(historical[qid]['rating']['rating']['task_verdict'],historical[qid]['rating']['rating']['support_verdict'])
        pairrows.append(record)
    for method in METHODS:
        groups[method]={}
        for subset in ['all','intervention','Multi','Single','Null']:
            items=[r for r in predictions if r['method']==method and (subset=='all' or (subset=='intervention' and r['intervention']) or r['type']==subset)]
            counts=dict(correct=sum(r['task_verdict']=='correct' for r in items),fully_supported=sum(r['support_verdict']=='fully_supported' for r in items),
                joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in items))
            groups[method][subset]=dict(n=len(items),counts=counts,rates={k:100*v/len(items) for k,v in counts.items()})
        fresh=[app.ev.valid_receipt(run/'responses'/(jobs[(qid,method)]['payload_sha256']+'.json'),jobs[(qid,method)]) for qid in cohort]
        efficiency[method]=dict(mean_request_seconds=sum(r['elapsed_seconds'] for r in fresh)/len(fresh),
            mean_prompt_tokens=sum((r.get('usage') or {}).get('prompt_tokens',0) for r in fresh)/len(fresh),
            mean_completion_tokens=sum((r.get('usage') or {}).get('completion_tokens',0) for r in fresh)/len(fresh))
    pairs={}
    for baseline,method in [('Current','DocScope'),('Current','StrictScope'),('DocScope','StrictScope')]:
        wins=[r['qid'] for r in pairrows if r[method]['task_verdict']=='correct' and r[baseline]['task_verdict']!='correct']
        losses=[r['qid'] for r in pairrows if r[baseline]['task_verdict']=='correct' and r[method]['task_verdict']!='correct']
        n=len(wins)+len(losses);p=min(1.0,2*sum(math.comb(n,i) for i in range(min(len(wins),len(losses))+1))/2**n) if n else 1.0
        pairs[baseline+'_to_'+method]=dict(task_wins=wins,task_losses=losses,mcnemar_exact_two_sided=p)
    drift=[]
    for qid in sorted(cohort,key=int):
        old=historical[qid]['rating']['rating'];new=rows[(qid,'Current')]['rating']['rating']
        if (old['task_verdict'],old['support_verdict'])!=(new['task_verdict'],new['support_verdict']):
            drift.append(dict(qid=qid,old=old,new=new))
    app.ev.write(run/'predictions.json',predictions)
    with (run/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(predictions[0]));w.writeheader();w.writerows(predictions)
    final=dict(status='PASS_FULL637_SOURCE_SCOPE',groups=groups,pairs=pairs,baseline_drift=drift,
        efficiency_on_fresh_cohort=efficiency,historical_cached_current=app.ev.read(CURRENT/'full637_acc.json')['groups']['all']['TypedJoin'],
        disclosure=DISCLOSURE)
    app.ev.write(run/'final_comparison.json',final);app.ev.write(run/'paired_cases.json',dict(rows=pairrows))
    lines=['# 来源范围约束：全637同期干预对照','', '## Material Passport','', '- '+DISCLOSURE,
        '', '|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for method in METHODS:
        g=groups[method]['all'];c=g['counts'];r=g['rates']
        lines.append(f"|{method}|{c['correct']}/637|{r['correct']:.2f}%|{c['fully_supported']}/637|{r['fully_supported']:.2f}%|{c['joint']}/637|{r['joint']:.2f}%|")
    lines += ['', '|18题干预子集|正确/N|ACC|完整支持|联合|','|---|---:|---:|---:|---:|']
    for method in METHODS:
        g=groups[method]['intervention'];c=g['counts'];r=g['rates']
        lines.append(f"|{method}|{c['correct']}/{g['n']}|{r['correct']:.2f}%|{r['fully_supported']:.2f}%|{r['joint']:.2f}%|")
    lines += ['', '历史缓存基线569/637单独保留。本轮Current在干预题也重新生成和重新评分，不能把其变化算作范围约束收益。',
        f'历史与本轮Current的任务/支持标签变化题号：{[r["qid"] for r in drift]}。','']
    for contrast,data in pairs.items():lines.append(f"- {contrast}：胜题{data['task_wins']}；负题{data['task_losses']}；配对p={data['mcnemar_exact_two_sided']:.6f}。")
    lines += ['', '## 资源与解释范围','',
        '619题全臂共享同输入、同回答、同标签；18题三臂同期重新生成并在新盲化namespace同批双审。分歧仲裁和失败格式恢复保留原回执。',
        'DocScope保留原图描述，仅裁剪原文来源；StrictScope另移除无法逐断言归属目标来源的聚合图前缀。三臂目标文档Chunk覆盖相同。',
        '范围收窄同时改变长度、文档位置，并按原文档顺序组装Chunk；无等长/等位置对照。只能解释为本轮范围控制方案的效果，不能据此归因于图结构的独立优势。',
        '干预题均是来源地址唯一的Single局部问答；Multi跨来源检索保留，结果不支持普遍删除多跳证据。',
        '自动评审仍可能漏判；这不是独立人工金标准。当前数据已用于开发，显著性分析为探索性，不宣称新数据泛化。']
    (run/'FINAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    app.ev.write(run/'completion_verification.json',dict(status='PASS_FULL637_SOURCE_SCOPE',queries_per_method=637,methods=list(METHODS),
        intervention_n=len(cohort),outside_cohort_shared_ratings=True,fresh_review_namespace=ROUND,completed_at=app.now()))
    app.state(run,'complete',status='PASS',final_scores={m:groups[m]['all'] for m in METHODS})
    print('\n'.join(lines[:15]),flush=True)


def configure(use_cache=True):
    shared.PARENTS=PARENTS;shared.METHODS=METHODS;shared.OUT=OUT;shared.configure(use_cache=use_cache)
    app.runner.protocol=app.protocol;app.free.final_table=publish
    app.indexed.iw.payload=schema_payload


def main():
    p=argparse.ArgumentParser();p.add_argument('--send',action='store_true');p.add_argument('--stage',choices=['all','generate','evaluate','finish'],default='all');args=p.parse_args()
    run=OUT;run.mkdir(exist_ok=True);lock=run/'worker_lock.json'
    if lock.exists():
        previous=app.ev.read(lock)
        if app.psutil.pid_exists(previous['pid']):
            try:
                proc=app.psutil.Process(previous['pid'])
                if abs(proc.create_time()-previous['create_time'])<0.01:raise RuntimeError('Source-scope worker already running')
            except app.psutil.NoSuchProcess:pass
    app.ev.write(lock,dict(pid=os.getpid(),create_time=app.psutil.Process().create_time()))
    try:
        configure();app.state(run,'preparing');pre=prepare(run);app.indexed.install_decoder()
        print(pre,flush=True)
        if not args.send and args.stage!='finish':app.state(run,'prepared_not_sent',preflight=pre);return
        if args.stage in ['all','generate']:
            app.dispatch(run,'generation_plan.json')
            if args.stage=='generate':app.state(run,'generation_complete');return
        if args.stage in ['all','evaluate']:
            prepare_reviews(run);app.dispatch(run,'indexed_initial_plan.json')
            for step in range(9):
                result=app.summarize(run)
                if publish(run,result):finish(run);return
                done,jobs=app.indexed.prepare(run)
                if done:finish(run);return
                name='indexed_repair_plan.json'
                if not jobs:jobs=app.recovery.prepare_validation_recovery(run);name='validation_repair_plan.json'
                if not jobs:raise RuntimeError('Bounded review recovery exhausted; no fabricated full score')
                app.dispatch(run,name)
            raise RuntimeError('Bounded review rounds incomplete')
        finish(run)
    except Exception as exc:app.state(run,'stopped',error=str(exc),final_scores=None);raise
    finally:
        if lock.exists() and app.ev.read(lock).get('pid')==os.getpid():lock.unlink()


if __name__=='__main__':main()
