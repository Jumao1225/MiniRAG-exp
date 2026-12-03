"""Supplement frozen Original MiniRAG on all637; preserve prior two-arm results.

Default is offline preparation. --send authorizes the configured same-provider
generation, blinded A/B review and bounded source-grounded recovery requests.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import psutil
import evaluation as ev
import experiment as runner
import finish_full_acc as free_recovery
import finish_indexed_acc as indexed_recovery

BASE=Path(__file__).resolve().parent
PARENT=BASE/'runs/full637_v2'
DEFAULT_RUN='original637_20261026'
PARENT_PROTOCOL=runner.protocol
RUNTIME_KEY=str(Path(__file__).resolve().relative_to(runner.ROOT))


def original_payload(job,record):
    """Use exactly the parent request except for the frozen retrieval context."""
    payload=copy.deepcopy(job['payload']);old=record['methods'][job['method']]['context']
    context=record['methods']['Original']['context'];matches=0
    for message in payload['messages']:
        if old in message['content']:
            if message['content'].count(old)!=1:raise ValueError('Ambiguous context replacement')
            matches+=1;message['content']=message['content'].replace(old,context,1)
    if matches!=1:raise ValueError('Parent request does not contain exactly one frozen context')
    return payload


def protocol(run,upgrade_runtime=False):
    p=ev.read(run/'protocol.json')
    if p['methods']!=['Original'] or p['model']!=runner.MODEL or p['provider']!=runner.PROVIDER:
        raise ValueError('Original baseline protocol mismatch')
    for key,digest in p['protected_inputs'].items():
        if upgrade_runtime and key==RUNTIME_KEY:continue
        if runner.sha(runner.ROOT/key)!=digest:raise ValueError('Frozen baseline input changed: '+key)
    if any(runner.sha(path)!=digest for path,digest in p.get('protected_models',{}).items()):raise ValueError('Frozen model changed')
    if runner.sha(PARENT/'protocol.json')!=p['source_protocol_sha256']:raise ValueError('Parent protocol changed')
    for name,digest in p['contexts_sha256'].items():
        if runner.sha(run/name)!=digest:raise ValueError('Frozen Original context changed: '+name)
    if upgrade_runtime and p['protected_inputs'][RUNTIME_KEY]!=runner.sha(__file__):
        old_hash=runner.sha(run/'protocol.json');ev.freeze(run/'protocol_history'/f'{old_hash}_protocol.json',p)
        p['protected_inputs'][RUNTIME_KEY]=runner.sha(__file__);ev.write(run/'protocol.json',p)
        for name in ['generation_plan.json','review_plan.json','adjudication_plan.json','repair_plan.json','indexed_repair_plan.json','validation_repair_plan.json']:
            path=run/name
            if path.exists():
                value=ev.read(path)
                if value.get('protocol_sha256')!=old_hash:raise ValueError('Unbound plan during runtime recovery')
                ev.freeze(run/'protocol_history'/f'{old_hash}_{name}',value)
                value['protocol_sha256']=runner.sha(run/'protocol.json');ev.write(path,value)
    return p


def freeze_inputs(run):
    if (run/'protocol.json').exists():return protocol(run,upgrade_runtime=True)
    parent=PARENT_PROTOCOL(PARENT)
    if ev.read(PARENT/'full637_verification.json')['status']!='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS':raise ValueError('Parent comparison is not verified')
    queries=ev.read(PARENT/'queries.json');ev.freeze(run/'queries.json',queries)
    if len(queries)!=637:raise ValueError('Expected full637')
    contexts={}
    for q in queries:
        name='contexts/'+str(q['id'])+'.json';source=PARENT/name;value=ev.read(source)
        original=value['methods']['Original']
        if len(original['selected_chunk_ids'])>30 or original['prompt_tokens']!=value['budget']:raise ValueError('Original trace/budget invariant failed')
        target=run/name;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            if target.read_bytes()!=source.read_bytes():raise ValueError('Existing Original copy differs')
        else:shutil.copyfile(source,target)
        contexts[name]=runner.sha(target)
    protected=dict(parent['protected_inputs'])
    for file in [Path(__file__),BASE/'finish_full_acc.py',BASE/'finish_indexed_acc.py',BASE/'indexed_witnesses.py',BASE/'audit_review_receipts.py']:
        protected[str(file.relative_to(runner.ROOT))]=runner.sha(file)
    for name in ['generation_plan.json','full637_acc.json','full637_verification.json']:
        protected[str((PARENT/name).relative_to(runner.ROOT))]=runner.sha(PARENT/name)
    p=dict(date='2026-10-26',methods=['Original'],scope='LiHua-World all637; Multi66 Single506 Null65',
        model=runner.MODEL,provider=runner.PROVIDER,temperature=0,max_tokens=4096,max_chunks=30,
        source_run=str(PARENT),source_protocol_sha256=runner.sha(PARENT/'protocol.json'),
        contexts_sha256=contexts,protected_inputs=protected,protected_models=parent['protected_models'],
        retrieval='Exact frozen Original native MiniRAG contexts, no TinyBERT/RRF/month-prior selection; no graph/parser/model rerun.',
        generation='Fresh Original requests constructed from the corresponding parent request by replacing only context. Exact equal parent payload receipts may be reused with provenance.',
        evaluation='Same masked A/B review, same model/rubric, same source checks, same normalization, up to3 free-form recovery rounds then indexed-witness recovery and disagreement adjudication.',
        temporal_disclosure='Original is a later supplementary generation/evaluation batch; identifiers and parameters are matched, but server backend/time drift cannot be excluded. Prior arms are not regenerated.',
        costs='Unknown provider prices; no asserted monetary estimate.')
    ev.freeze(run/'protocol.json',p)
    return p


def generation_plan(run):
    path=run/'generation_plan.json'
    if path.exists():return ev.read(path)
    p=protocol(run);parent=ev.read(PARENT/'generation_plan.json');byqid={}
    for j in parent['jobs']:byqid.setdefault(str(j['query_id']),j)
    jobs=[];reuse=0;helper=runner.helper();encoder=helper.init_tokens()
    for q in ev.read(run/'queries.json'):
        qid=str(q['id']);record=ev.read(run/'contexts'/(qid+'.json'));payload=original_payload(byqid[qid],record)
        if payload['model']!=runner.MODEL or payload['temperature']!=0 or payload['max_tokens']!=4096:raise ValueError('Generation settings differ')
        tokens=sum(len(encoder.encode(m['content'],disallowed_special=())) for m in payload['messages'])
        if tokens!=record['methods']['Original']['prompt_tokens'] or tokens!=record['budget']:raise ValueError('Original prompt token mismatch')
        job=dict(kind='generation',query_id=qid,method='Original',payload=payload,payload_sha256=ev.digest(payload),context_path='contexts/'+qid+'.json',response_subdir='responses')
        jobs.append(job)
        source=PARENT/'responses'/(job['payload_sha256']+'.json')
        if source.exists():
            receipt=ev.valid_receipt(source,job)
            if receipt is not None:
                ev.write(run/'responses'/source.name,{**receipt,'reused_from':str(source),'reused_file_sha256':runner.sha(source)});reuse+=1
    random.Random(20261026).shuffle(jobs)
    plan=dict(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'),jobs=jobs,context_sha256=p['contexts_sha256'],logical_jobs=637,unique_requests=len({j['payload_sha256'] for j in jobs}),reused_logical_requests=reuse)
    ev.freeze(path,plan);return plan


def report(run,result):
    rows=result['rows'];expected={(str(q['id']),'Original') for q in ev.read(run/'queries.json')}
    actual=[(str(r['query_id']),r['method']) for r in rows]
    complete=(len(expected)==637 and len(actual)==637 and set(actual)==expected and result['status']=='COMPLETE_PROVISIONAL' and all(r['generation_returned'] and r['rating'] for r in rows))
    if not complete:
        ev.write(run/'full637_acc.json',dict(status='INCOMPLETE',denominator_per_method=637,final_scores=None,resolved={'Original':result['groups']['all']['Original']['resolved']}))
        (run/'full637_acc.md').write_text('# Original all637 ACC\n\nINCOMPLETE: final full-data score unavailable.\n',encoding='utf-8')
        return False
    value=dict(status='COMPLETE_PROVISIONAL',denominator_per_method=637,groups=result['groups'],disclosure=ev.DISCLOSURE,review_recovery_policy=result.get('review_recovery_policy'),indexed_review_protocol=result.get('indexed_review_protocol'),temporal_disclosure=protocol(run)['temporal_disclosure'])
    if (run/'validation_recovery_protocol.json').exists():value['validation_recovery_protocol']=ev.read(run/'validation_recovery_protocol.json')
    ev.write(run/'full637_acc.json',value)
    lines=['# Original MiniRAG all637 ACC','',ev.DISCLOSURE,'',value['temporal_disclosure'],'', '|Subset|Correct / N|ACC|Fully supported|Correct & supported|','|---|---:|---:|---:|---:|']
    if 'validation_recovery_protocol' in value:lines[5:5]=[value['validation_recovery_protocol']['disclosure'],'']
    for subset in ['all','Multi','Single','Null','remaining571']:
        g=result['groups'][subset]['Original'];n=g['expected'];c=g['counts']
        lines.append(f"|{subset}|{c['correct']}/{n}|{100*c['correct']/n:.2f}%|{100*c['fully_supported']/n:.2f}%|{100*c['joint']/n:.2f}%|")
    (run/'full637_acc.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines),flush=True)
    return True


def comparison(run):
    original=ev.read(run/'full637_acc.json');parent=ev.read(PARENT/'full637_acc.json')
    if original['status']!='COMPLETE_PROVISIONAL' or parent['status']!='COMPLETE_PROVISIONAL':raise ValueError('Incomplete three-arm comparison')
    groups=copy.deepcopy(parent['groups'])
    for subset,methods in original['groups'].items():groups[subset]['Original']=methods['Original']
    for method in ['Original','TinyBERT','Hybrid']:
        if groups['all'][method]['resolved']!=637:raise ValueError('Full637 denominator missing')
    value=dict(status='COMPLETE_PROVISIONAL',groups=groups,disclosure=ev.DISCLOSURE,temporal_disclosure=protocol(run)['temporal_disclosure'],source_reports={'Original':str(run/'full637_acc.json'),'TinyBERT_Hybrid':str(PARENT/'full637_acc.json')})
    if 'validation_recovery_protocol' in original:value['validation_recovery_protocol']=original['validation_recovery_protocol']
    ev.write(run/'three_methods_acc.json',value)
    lines=['# LiHua-World all637 comparison','',ev.DISCLOSURE,'',value['temporal_disclosure'],'','|Method|Correct / N|ACC|Fully supported|Correct & supported|','|---|---:|---:|---:|---:|']
    if 'validation_recovery_protocol' in value:lines[5:5]=[value['validation_recovery_protocol']['disclosure'],'']
    for method in ['Original','TinyBERT','Hybrid']:
        g=groups['all'][method];c=g['counts'];n=g['expected']
        lines.append(f"|{method}|{c['correct']}/{n}|{100*c['correct']/n:.2f}%|{100*c['fully_supported']/n:.2f}%|{100*c['joint']/n:.2f}%|")
    (run/'three_methods_acc.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');print('\n'.join(lines),flush=True)


def verify(run):
    import verify_full637_acc as validator
    validator.verify(run,methods=('Original',))
    parent_jobs={str(j['query_id']):j for j in ev.read(PARENT/'generation_plan.json')['jobs']}
    for job in ev.read(run/'generation_plan.json')['jobs']:
        qid=str(job['query_id']);record=ev.read(PARENT/'contexts'/(qid+'.json'))
        if original_payload(parent_jobs[qid],record)!=job['payload']:raise ValueError('Original generation differs from matched parent controls')
    protocol(run)
    comparison(run)


def reuse_reviews(run):
    index=ev.read(run/'review_repair_index.json') if (run/'review_repair_index.json').exists() else {}
    old_index=ev.read(PARENT/'review_repair_index.json') if (PARENT/'review_repair_index.json').exists() else {}
    for job in ev.read(run/'review_plan.json')['jobs']:
        source=PARENT/'reviews'/(job['payload_sha256']+'.json')
        if source.exists() and ev.valid_receipt(source,job) is not None:
            destination=run/'reviews'/source.name
            if not destination.exists():ev.write(destination,{**ev.read(source),'reused_from':str(source),'reused_file_sha256':runner.sha(source)})
            for repair in old_index.get(job['payload_sha256'],[]):
                if repair not in index.setdefault(job['payload_sha256'],[]):index[job['payload_sha256']].append(repair)
                src=PARENT/repair['response_subdir']/(repair['payload_sha256']+'.json')
                dst=run/repair['response_subdir']/src.name
                if src.exists() and not dst.exists():
                    dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    ev.write(run/'review_repair_index.json',index)


def bind(run,name):
    p=ev.read(run/name);p.update(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'));ev.write(run/name,p)


def dispatch_complete(run,name,passes=4):
    for step in range(passes):
        try:runner.dispatch(run,name,True,2,2,2,12);return
        except runner.StageIncompleteError:
            if step==passes-1:raise
            print(f'Resuming incomplete {name}; pass {step+2}/{passes}',flush=True)


def validation_payload(packet,rubric,role,round_no,error,previous=None):
    """Clarify output structure; retain the judge, rubric and strict decoder."""
    payload=indexed_recovery.iw.payload(packet,rubric,runner.MODEL,role,round_no,previous)
    entries=indexed_recovery.iw.catalog(packet)
    allowed={kind:[key for key,value in entries.items() if value['namespace']==kind] for kind in ['actual','reference']}
    fields=dict(case_id={'const':packet['case_id']},task_verdict={'enum':sorted(ev.TASK)},support_verdict={'enum':sorted(ev.SUPPORT)},
        rationale={'type':'string','minLength':1},reference_issue={'type':['string','null']},confidence={'type':['string','number','null']})
    for field,kind in [('evidence_span_ids','actual'),('reference_span_ids','reference')]:
        fields[field]=dict(type='array',uniqueItems=True,items={'enum':allowed[kind]} if allowed[kind] else {'type':'string'})
        if not allowed[kind]:fields[field]['maxItems']=0
    schema=dict(type='object',additionalProperties=False,required=list(fields),properties=fields)
    data=json.loads(payload['messages'][1]['content'])
    data['strict_format_recovery']=dict(previous_validation_error=error,required_output_schema=schema,
        allowed_actual_evidence_ids=allowed['actual'],allowed_reference_ids=allowed['reference'])
    payload['messages'][1]['content']=json.dumps(data,ensure_ascii=False)
    payload['messages'][0]['content']+='\nOUTPUT VALIDATION RECOVERY: Return every required field, including a concise rationale. Use only the enumerated IDs in each array. Reference IDs are NEVER actual evidence. If actual evidence does not support the answer, use an empty evidence array and apply the unchanged support rubric honestly. Do not infer support from the reference answer. This request does not prescribe any task or support verdict.'
    return payload


def prepare_validation_recovery(run):
    """At most two extra format requests per invalid job; never resample a valid grade."""
    reviews=ev.read(run/'review_plan.json')['jobs'];adjudications=ev.read(run/'adjudication_plan.json')['jobs'];jobs=reviews+adjudications
    index=ev.read(run/'review_repair_index.json');by_case={};invalid=[]
    for job in reviews:by_case.setdefault(job['case_id'],[]).append(job)
    for job in jobs:
        packet=ev.read(run/'masked_review/cases'/(job['case_id']+'.json'))
        try:
            if ev.load_rating(run,job,packet) is not None:continue
            error='No valid rating receipt'
        except (ValueError,KeyError,TypeError) as exc:error=str(exc)
        invalid.append((job,packet,error))
    path=run/'validation_recovery_protocol.json'
    if path.exists():policy=ev.read(path)
    else:
        policy=dict(version='bounded-output-validation-v1',model=runner.MODEL,rubric_sha256=runner.sha(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json'),
            runtime_sha256=runner.sha(__file__),decoder_sha256=runner.sha(BASE/'indexed_witnesses.py'),max_extra_requests_per_original_job=2,
            eligible_case_ids=sorted({job['case_id'] for job,_,_ in invalid}),
            rule='All residual strictly invalid ratings are eligible regardless of verdict/method; reuse the first strictly valid rating. Never resample valid labels or infer missing labels/quotes. The completed prior arms have no eligible unresolved cases.',
            disclosure='A bounded output-validation extension was registered after the ordinary indexed-format limit: at most two extra requests per still-invalid review, with the same judge/rubric, explicit required fields and enumerated witness IDs. Original receipts remain saved; no verdict or evidence is fabricated, and the existing strict decoder is unchanged.')
        ev.freeze(path,policy)
    if policy['runtime_sha256']!=runner.sha(__file__) or policy['decoder_sha256']!=runner.sha(BASE/'indexed_witnesses.py') or policy['rubric_sha256']!=runner.sha(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json'):
        raise RuntimeError('Validation recovery implementation or rubric changed')
    pending=[];exhausted=[]
    rubric=ev.read(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    for job,packet,error in invalid:
        if job['case_id'] not in policy['eligible_case_ids']:raise RuntimeError('Unexpected case outside frozen validation recovery scope')
        original=job['payload_sha256'];history=[h for h in index.get(original,[]) if h.get('validation_recovery_round')]
        if history:
            last=history[-1];response=run/last['response_subdir']/(last['payload_sha256']+'.json')
            if not response.exists():pending.append(last);continue
        if len(history)>=policy['max_extra_requests_per_original_job']:
            exhausted.append(original);continue
        previous=[ev.load_rating(run,j,packet) for j in by_case.get(job['case_id'],[])] if job['reviewer']=='adjudication' else None
        round_no=len(history)+1;payload=validation_payload(packet,rubric,job['reviewer'],round_no,error,previous)
        replacement=dict(case_id=job['case_id'],reviewer=job['reviewer'],kind='indexed_validation_'+job['reviewer'],rating_format='indexed-source-lines-v1',
            response_subdir='indexed_reviews',original_payload_sha256=original,validation_recovery_round=round_no,validation_error=error,
            validation_protocol_sha256=runner.sha(path),payload=payload,payload_sha256=ev.digest(payload))
        index.setdefault(original,[]).append(replacement);pending.append(replacement)
    ev.write(run/'review_repair_index.json',index)
    plan=dict(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'),validation_protocol_sha256=runner.sha(path),jobs=pending,exhausted_original_payloads=exhausted)
    target=run/'validation_repair_plan.json'
    if target.exists():
        old=ev.read(target);ev.freeze(run/'protocol_history'/('validation_plan_'+ev.digest(old)+'.json'),old)
    ev.write(target,plan)
    print(json.dumps(dict(validation_format_requests=len(pending),exhausted=len(exhausted),final_scores=None)),flush=True)
    return pending


def finish_validation_recovery(run):
    for step in range(8):
        done,jobs=indexed_recovery.prepare(run)
        if done:verify(run);return
        name='indexed_repair_plan.json'
        if not jobs:
            jobs=prepare_validation_recovery(run);name='validation_repair_plan.json'
        if not jobs:raise RuntimeError('Bounded validation recovery exhausted; final full637 ACC unavailable')
        try:runner.dispatch(run,name,True,2,2,2,12)
        except runner.StageIncompleteError:continue
    raise RuntimeError('Bounded validation recovery did not finish; no fabricated full ACC')


def active_workers(run_name):
    found=[]
    for p in psutil.process_iter(['pid','name','cmdline']):
        try:
            args=p.info['cmdline'] or []
            if p.pid==os.getpid() or not (p.info['name'] or '').lower().startswith('python'):continue
            if not any(Path(a.replace('\\','/')).name=='original_baseline.py' for a in args):continue
            target=args[args.index('--run')+1] if '--run' in args else DEFAULT_RUN
            if target==run_name:found.append(p.pid)
        except (psutil.AccessDenied,psutil.NoSuchProcess,IndexError):pass
    return found


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',default=DEFAULT_RUN);parser.add_argument('--send',action='store_true');args=parser.parse_args()
    if active_workers(args.run):raise RuntimeError('An Original worker is already active; no duplicate dispatch')
    run=runner.runpath(args.run);freeze_inputs(run);runner.protocol=protocol
    free_recovery.final_table=report;indexed_recovery.install_decoder()
    free_recovery.install_policy(run);indexed_recovery.install_protocol(run)
    plan=generation_plan(run)
    ev.write(run/'preflight.json',dict(queries=637,methods=['Original'],generation_unique=plan['unique_requests'],generation_logical_reused=plan['reused_logical_requests'],maximum_initial_reviews=1274,adjudication_and_recovery='computed after answers frozen; bounded recovery; prices unknown',source_contexts_reused=637,graph_parser_rerank_calls=0,send=args.send))
    print(ev.read(run/'preflight.json'),flush=True)
    if not args.send:return
    dispatch_complete(run,'generation_plan.json')
    ev.prepare_review(run);bind(run,'review_plan.json');reuse_reviews(run)
    dispatch_complete(run,'review_plan.json')
    for step in range(6):
        done,jobs=free_recovery.prepare(run)
        if done:verify(run);return
        if not jobs:break
        try:runner.dispatch(run,'repair_plan.json',True,2,2,2,12)
        except runner.StageIncompleteError:continue
    for step in range(7):
        done,jobs=indexed_recovery.prepare(run)
        if done:verify(run);return
        if not jobs or step==6:finish_validation_recovery(run);return
        try:runner.dispatch(run,'indexed_repair_plan.json',True,2,2,2,12)
        except runner.StageIncompleteError:continue

if __name__=='__main__':main()
