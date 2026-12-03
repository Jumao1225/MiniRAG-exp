"""Matched full637 typed-join ACC; prepare offline, explicit --send to execute.

Reuses frozen runner/decoder implementations without modifying their files.
New contexts require new answers; cached labels are never selected by quality.
"""
from __future__ import annotations
import copy,csv,hashlib,json,math,os,sys
from pathlib import Path
sys.dont_write_bytecode=True
import run_event_binding_acc as app

BASE=Path(__file__).resolve().parent
SELECTED=BASE/'typed_join_v1'
OUT=BASE/'typed_join_acc_v1'
PARENTS=[app.PARENT,BASE/'event_binding_acc_v1']
METHODS=('Hybrid','TypedJoin')
DISCLOSURE=('Full637 matched incremental automatic comparison. Exact-input answers and masked review '
    'receipts are reused, frozen full637_v2 first then completed event_binding_acc_v1; never select by grade. '
    'Five changed inputs require later-generation answers at the same provider/model/prompt/temperature/token cap. '
    'Server/time drift cannot be excluded. Post-hoc development; not independent test data or human gold. '
    'Typed source addressing can expand the original candidate pool. Earlier source-audit counterexamples remain relevant.')


def prepare(run):
    if (run/'protocol.json').exists():app.protocol(run);return app.ev.read(run/'preflight.json')
    seal=app.ev.read(SELECTED/'selection_seal.json')
    assert app.ev.read(SELECTED/'verification.json')['status']=='PASS'
    assert all(app.runner.sha(SELECTED/p)==h for p,h in seal['files_sha256'].items())
    parent_protocol=app.ev.read(app.PARENT/'protocol.json')
    assert all(app.runner.sha(app.ROOT/p)==h for p,h in parent_protocol['protected_inputs'].items())
    cache={};baseline={}
    for parent in PARENTS:
        assert app.ev.read(parent/'full637_verification.json')['status']=='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS'
        for j in app.ev.read(parent/'generation_plan.json')['jobs']:
            cache.setdefault((j['query_id'],j['payload_sha256']),(parent,j))
            if parent==app.PARENT and j['method']=='Hybrid':baseline[j['query_id']]=j
    app.copy_exact(app.PARENT/'queries.json',run/'queries.json')
    jobs=[];contexts={};reuse=[];pending=[]
    for q in app.ev.read(run/'queries.json'):
        qid=q['id'];selected=app.ev.read(SELECTED/'contexts'/(qid+'.json'))
        methods={'Hybrid':selected['methods']['Hybrid'],'TypedJoin':selected['methods']['Combined']}
        value=dict(qid=qid,question=q['question'],type=q['type'],budget=selected['budget'],methods=methods)
        cp=run/'contexts'/(qid+'.json');app.ev.freeze(cp,value);contexts[str(cp.relative_to(run))]=app.runner.sha(cp)
        old=baseline[qid]
        for method,info in methods.items():
            payload=copy.deepcopy(old['payload']);old_text=methods['Hybrid']['context']
            assert payload['messages'][0]['content'].count(old_text)==1
            payload['messages'][0]['content']=payload['messages'][0]['content'].replace(old_text,info['context'],1)
            h=app.ev.digest(payload)
            job=dict(kind='generation',query_id=qid,method=method,payload=payload,payload_sha256=h,
                context_path=str(cp.relative_to(run)),response_subdir='responses')
            assert payload['model']==app.runner.MODEL and payload['temperature']==0 and payload['max_tokens']==4096
            assert info['prompt_tokens']<=selected['budget'] and len(info['selected_chunk_ids'])<=30
            jobs.append(job);cached=cache.get((qid,h))
            if cached:
                parent,source_job=cached;src=parent/'responses'/(h+'.json')
                assert app.ev.valid_receipt(src,source_job) is not None
                app.copy_exact(src,run/'responses'/src.name)
                reuse.append(dict(qid=qid,method=method,source=str(src.relative_to(app.ROOT)),sha256=app.runner.sha(src)))
            else:pending.append(dict(qid=qid,method=method,payload_sha256=h))
    protected=dict(parent_protocol['protected_inputs'])
    extra=[Path(__file__),BASE/'run_event_binding_acc.py',BASE/'typed_join_selector.py',BASE/'run_typed_join.py',
        BASE/'TYPED_JOIN_PROTOCOL_V1.md',SELECTED/'selection_seal.json',SELECTED/'frozen_protocol.json',
        app.LEGACY/'finish_full_acc.py',app.LEGACY/'finish_indexed_acc.py',app.LEGACY/'indexed_witnesses.py',
        app.LEGACY/'original_baseline.py',app.LEGACY/'audit_review_receipts.py',app.LEGACY/'verify_full637_acc.py']
    for parent in PARENTS:
        extra += [parent/name for name in ['protocol.json','generation_plan.json','full637_acc.json','full637_verification.json','evaluation_summary.json','review_repair_index.json']]
    for path in extra:protected[str(path.relative_to(app.ROOT))]=app.runner.sha(path)
    protocol=dict(methods=list(METHODS),model=app.runner.MODEL,provider=app.runner.PROVIDER,temperature=0,max_tokens=4096,
        protected_inputs=protected,created_at=app.now(),disclosure=DISCLOSURE,
        score_rule='Every637 answer/rating resolved before final score. Null faithful abstention remains separate from fully_supported.',
        cache_policy='First matching valid payload in the frozen parent order, never by answer or grade.',
        recovery='Unchanged legacy: 3 free-text, 3 indexed and at most2 validation-format requests for invalid original reviews; first valid rating retained.',
        new_generation_requests=len({x['payload_sha256'] for x in pending}),price='unknown')
    app.ev.freeze(run/'protocol.json',protocol)
    app.ev.freeze(run/'generation_plan.json',dict(model=app.runner.MODEL,provider=app.runner.PROVIDER,
        protocol_sha256=app.runner.sha(run/'protocol.json'),context_sha256=contexts,jobs=jobs))
    app.ev.freeze(run/'generation_reuse_manifest.json',dict(rows=reuse))
    overrides={}
    for parent in PARENTS:
        p=parent/'adjudication_token_overrides.json'
        if p.exists():
            for key,cap in app.ev.read(p).items():
                if key in overrides:assert overrides[key]==cap
                overrides[key]=cap
    app.ev.freeze(run/'adjudication_token_overrides.json',overrides)
    app.free.install_policy(run);app.indexed.install_protocol(run)
    pre=dict(queries=637,methods=list(METHODS),new_answer_requests=protocol['new_generation_requests'],
        pending_answers=pending,initial_new_review_requests=2*protocol['new_generation_requests'],
        source_cache_order=[str(p.relative_to(app.ROOT)) for p in PARENTS],price='unknown',
        network_calls_by_prepare=0,disclosure=DISCLOSURE)
    app.ev.freeze(run/'preflight.json',pre)
    return pre


def reuse_reviews(run,names):
    path=run/'review_repair_index.json';index=app.ev.read(path) if path.exists() else {}
    prov_path=run/'review_reuse_manifest.json';prov=app.ev.read(prov_path) if prov_path.exists() else {}
    copied=0
    for parent in PARENTS:
        old_index=app.ev.read(parent/'review_repair_index.json')
        for name in names:
            if not (run/name).exists():continue
            for job in app.ev.read(run/name)['jobs']:
                source=parent/job.get('response_subdir','reviews')/(job['payload_sha256']+'.json')
                target=run/job.get('response_subdir','reviews')/source.name
                if source.exists() and app.ev.valid_receipt(source,job) is not None:
                    if not target.exists():app.copy_exact(source,target);copied+=1
                    prov.setdefault(str(target.relative_to(run)),dict(source=str(source.relative_to(app.ROOT)),sha256=app.runner.sha(source)))
                for entry in old_index.get(job['payload_sha256'],[]):
                    if entry not in index.setdefault(job['payload_sha256'],[]):index[job['payload_sha256']].append(entry)
                    src=parent/entry['response_subdir']/(entry['payload_sha256']+'.json');dst=run/entry['response_subdir']/src.name
                    if src.exists() and not dst.exists():app.copy_exact(src,dst);copied+=1
                    if src.exists():prov.setdefault(str(dst.relative_to(run)),dict(source=str(src.relative_to(app.ROOT)),sha256=app.runner.sha(src)))
    app.ev.write(path,index);app.ev.write(prov_path,prov)
    print({'reused_review_receipts':copied},flush=True)


def finish(run):
    result=app.ev.read(run/'evaluation_summary.json')
    if not app.publish(run,result):raise RuntimeError('Full637 incomplete')
    app.validator.verify(run,methods=METHODS)
    previous=app.ev.read(PARENTS[1]/'evaluation_summary.json')
    prior={(r['query_id'],r['method']):r['rating']['rating'] for r in previous['rows']}
    rows={(r['query_id'],r['method']):r for r in result['rows']}
    old={r['query_id']:r['rating']['rating'] for r in app.ev.read(app.PARENT/'evaluation_summary.json')['rows'] if r['method']=='Hybrid'}
    assert all(rows[(qid,'Hybrid')]['rating']['rating']==rating for qid,rating in old.items())
    jobs={(j['query_id'],j['method']):j for j in app.ev.read(run/'generation_plan.json')['jobs']}
    predictions=[];paired=[]
    for q in app.ev.read(run/'queries.json'):
        qid=q['id'];new=rows[(qid,'TypedJoin')]['rating']['rating'];p=prior[(qid,'EventBinding')]
        paired.append(dict(qid=qid,type=q['type'],question=q['question'],old=p,new=new,
            task_delta=int(new['task_verdict']=='correct')-int(p['task_verdict']=='correct'),
            support_delta=int(new['support_verdict']=='fully_supported')-int(p['support_verdict']=='fully_supported')))
        for method in METHODS:
            j=jobs[(qid,method)];rec=app.ev.valid_receipt(run/'responses'/(j['payload_sha256']+'.json'),j)
            rating=rows[(qid,method)]['rating']['rating']
            predictions.append(dict(qid=qid,type=q['type'],question=q['question'],method=method,answer=rec['answer'],
                task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict']))
    wins=[r['qid'] for r in paired if r['task_delta']>0];losses=[r['qid'] for r in paired if r['task_delta']<0]
    n=len(wins)+len(losses);pvalue=min(1.0,2*sum(math.comb(n,i) for i in range(min(len(wins),len(losses))+1))/2**n) if n else 1.0
    app.ev.write(run/'predictions.json',predictions)
    with (run/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(predictions[0]));w.writeheader();w.writerows(predictions)
    app.ev.write(run/'paired_vs_event_binding.json',dict(rows=paired,task_wins=wins,task_losses=losses,mcnemar_exact_two_sided=pvalue))
    groups=copy.deepcopy(app.ev.read(app.ROOT/'experiments/full_lihua_acc_20261021/runs/original637_20261026/three_methods_acc.json')['groups'])
    for subset,value in result['groups'].items():
        groups[subset]['TypedJoin']=value['TypedJoin']
        groups[subset]['EventBinding']=previous['groups'][subset]['EventBinding']
    final=dict(status='COMPLETE_PROVISIONAL_AUTOMATIC',groups=groups,disclosure=DISCLOSURE,
        task_wins_vs_event_binding=wins,task_losses_vs_event_binding=losses,mcnemar_exact_two_sided=pvalue,
        cache_replay_not_independent_generation=True,source_qa_denominator=637)
    app.ev.write(run/'final_comparison.json',final)
    lines=['# Typed join全637答案级结果','', '## Material Passport','',
        '- 本版为已知开发失败后的冻结探索，不是独立测试。', '- '+DISCLOSURE,'',
        '|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|','|---|---:|---:|---:|---:|---:|---:|']
    for m in ['Original','TinyBERT','Hybrid','EventBinding','TypedJoin']:
        c=groups['all'][m]['counts'];lines.append(f"|{m}|{c['correct']}/637|{100*c['correct']/637:.2f}%|{c['fully_supported']}/637|{100*c['fully_supported']/637:.2f}%|{c['joint']}/637|{100*c['joint']/637:.2f}%|")
    lines += ['',f'相对上一版EventBinding：胜题{wins}；负题{losses}；精确配对p={pvalue:.6f}。','',
        '|题型|TypedJoin正确数|ACC|','|---|---:|---:|']
    for subset in ['Multi','Single','Null']:
        g=groups[subset]['TypedJoin'];lines.append(f"|{subset}|{g['counts']['correct']}/{g['expected']}|{100*g['counts']['correct']/g['expected']:.2f}%|")
    lines += ['', '## 解释边界','',
        'ArgumentOnly的缓存回放与SourceOnly/Combined的本地消融见../typed_join_v1/LOCAL_RESULTS.md。来源时间定位允许扩池，不能把它解释为同池图重排的独立优势。',
        '只有真实输入完全相同才复用答案和评分。新输入的实际生成和严格评分全部完成后才发布此表。新增批次存在后端/时间漂移风险。',
        '同源自动评分仍可能漏判语义错误，上一版Q55/Q61的时间间隔错误随相同回答保留，不因本次引文校验通过而消失。未放宽评分标准。',
        '原始缓存、业务代码、旧实验不变；本版不含按qid的选择分支，不证明新数据上的泛化。']
    (run/'FINAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    app.ev.write(run/'completion_verification.json',dict(status='PASS_FULL637_TYPED_JOIN_AUTOMATIC',
        methods=list(METHODS),queries_per_method=637,baseline_labels_unchanged=True,
        task_wins_vs_event_binding=wins,task_losses_vs_event_binding=losses,
        new_generation_requests=app.ev.read(run/'preflight.json')['new_answer_requests'],completed_at=app.now()))
    app.state(run,'complete',status='PASS',final_scores={m:result['groups']['all'][m]['counts'] for m in METHODS})
    print('\n'.join(lines[:17]),flush=True)


def configure(use_cache=True):
    app.METHODS=METHODS;app.DEFAULT_RUN=OUT;app.prepare=prepare;app.reuse_reviews=reuse_reviews;app.finish=finish
    if use_cache:
        original_install=app.indexed.install_decoder
        def install():
            original_install();loader=app.ev.load_rating;valid={}
            def cached(run,job,packet):
                key=(str(run),job['payload_sha256'],app.ev.digest(packet))
                if key in valid:return copy.deepcopy(valid[key])
                result=loader(run,job,packet)
                if result is not None:valid[key]=copy.deepcopy(result)
                return result
            app.ev.load_rating=cached
        app.indexed.install_decoder=install
        known={}
        for parent in PARENTS:
            for name in ['review_plan.json','adjudication_plan.json']:
                for j in app.ev.read(parent/name)['jobs']:
                    if j.get('prompt_tokens_o200k') is not None:known[j['payload_sha256']]=j['prompt_tokens_o200k']
        estimate=app.ev.token_estimate
        def cached_estimate(payload):
            h=app.ev.digest(payload)
            if h not in known:known[h]=estimate(payload)
            return known[h]
        app.ev.token_estimate=cached_estimate


if __name__=='__main__':configure();app.main()
