"""Incremental, matched full637 answer experiment; --send is explicit network execution.

Writes only event_binding_acc_v1/. Reuses identical payloads and their unchanged
source-review receipts. No answer postprocessor or gold-informed selector runs.
"""
from __future__ import annotations
import argparse
import copy
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
LEGACY = ROOT / 'experiments/full_lihua_acc_20261021'
PARENT = LEGACY / 'runs/full637_v2'
SELECTED = BASE / 'event_binding_v2'
DEFAULT_RUN = BASE / 'event_binding_acc_v1'
sys.path.insert(0, str(LEGACY))
import experiment as runner
import evaluation as ev
import finish_full_acc as free
import finish_indexed_acc as indexed
import original_baseline as recovery
import verify_full637_acc as validator
import psutil

METHODS = ('Hybrid', 'EventBinding')
DISCLOSURE = ('Same-model automatic provisional evaluation; identical full637 packets reuse '
    'their existing valid A/B/adjudication receipts. New packets use the same rubric, model, '
    'strict witness validation and bounded recovery. Not independent human gold. '
    'This is post-hoc development on LiHua-World, not an independent test set. '
    '39 candidate answers are generated later than the frozen baseline; server/time drift '
    'cannot be excluded. No v3/v4 answer edits are used. G1/G2 contexts are identical, '
    'so this study cannot isolate an early-fusion advantage.')


def now():
    return datetime.now(timezone.utc).isoformat()


def state(run, stage, **extra):
    ev.write(run / 'monitor_state.json', dict(pid=os.getpid(), updated_at=now(), stage=stage, **extra))


def copy_exact(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if runner.sha(source) != runner.sha(target):
            raise ValueError('Existing copy differs: ' + str(target))
    else:
        shutil.copyfile(source, target)


def protocol(run):
    p = ev.read(run / 'protocol.json')
    if p['methods'] != list(METHODS) or p['model'] != runner.MODEL or p['provider'] != runner.PROVIDER:
        raise ValueError('Frozen protocol identity mismatch')
    for name, digest in p['protected_inputs'].items():
        if runner.sha(ROOT / name) != digest:
            raise ValueError('Protected input changed: ' + name)
    for name, digest in ev.read(run / 'generation_plan.json')['context_sha256'].items():
        if runner.sha(run / name) != digest:
            raise ValueError('Frozen context changed: ' + name)
    return p


def prepare(run):
    if (run / 'protocol.json').exists():
        protocol(run)
        return ev.read(run / 'preflight.json')
    seal = ev.read(SELECTED / 'selection_seal.json')
    if ev.read(SELECTED / 'verification.json')['status'] != 'PASS':
        raise ValueError('Candidate retrieval is not verified')
    for name, digest in seal['files_sha256'].items():
        if runner.sha(SELECTED / name) != digest:
            raise ValueError('Candidate selection seal mismatch')
    parent_protocol = ev.read(PARENT / 'protocol.json')
    for name, digest in parent_protocol['protected_inputs'].items():
        if runner.sha(ROOT / name) != digest:
            raise ValueError('Parent protected input changed: ' + name)
    plan = ev.read(PARENT / 'generation_plan.json')
    old = {str(j['query_id']): j for j in plan['jobs'] if j['method'] == 'Hybrid'}
    delta = ev.read(SELECTED / 'generation_delta_plan.json')
    new = {str(c['qid']): j for j in delta['jobs'] for c in j['logical_cases']}
    if len(old) != 637 or len(new) != 39:
        raise ValueError('Unexpected full637 incremental scope')
    copy_exact(PARENT / 'queries.json', run / 'queries.json')
    context_sha = {}; jobs = []; changed = []; generation_reused = []
    for q in ev.read(run / 'queries.json'):
        qid = str(q['id']); parent_context = ev.read(PARENT / 'contexts' / (qid + '.json'))
        selected = ev.read(SELECTED / 'contexts' / (qid + '.json'))
        if selected['methods']['G1']['context'] != selected['methods']['G2']['context']:
            raise ValueError('G1 and G2 unexpectedly differ')
        candidate = selected['methods']['G2']
        baseline = parent_context['methods']['Hybrid']
        if candidate['prompt_tokens'] > selected['budget'] or len(candidate['selected_chunk_ids']) > 30:
            raise ValueError('Candidate exceeds matched question budget')
        value = dict(qid=qid, question=q['question'], type=q['type'], budget=selected['budget'],
                     fallback=parent_context.get('fallback'), methods={'Hybrid': baseline, 'EventBinding': candidate})
        cp = run / 'contexts' / (qid + '.json'); ev.freeze(cp, value)
        context_sha[str(cp.relative_to(run))] = runner.sha(cp)
        identical = candidate['context'] == baseline['context']
        if not identical: changed.append(qid)
        for method in METHODS:
            source = old[qid] if method == 'Hybrid' or identical else new[qid]
            job = dict(kind='generation', query_id=qid, method=method,
                payload=source['payload'], payload_sha256=source['payload_sha256'],
                context_path=str(cp.relative_to(run)), response_subdir='responses')
            if ev.digest(job['payload']) != job['payload_sha256']:
                raise ValueError('Generation payload fingerprint mismatch')
            payload = job['payload']; old_payload = old[qid]['payload']
            if {k:v for k,v in payload.items() if k != 'messages'} != {k:v for k,v in old_payload.items() if k != 'messages'}:
                raise ValueError('Generation parameters differ')
            context = value['methods'][method]['context']
            expected = copy.deepcopy(old_payload)
            text = expected['messages'][0]['content']
            if text.count(baseline['context']) != 1:
                raise ValueError('Baseline context is not uniquely embedded')
            expected['messages'][0]['content'] = text.replace(baseline['context'], context, 1)
            if expected != payload or payload['temperature'] != 0 or payload['max_tokens'] != 4096:
                raise ValueError('Paired prompt or generation settings differ')
            if ev.token_estimate(payload) != value['methods'][method]['prompt_tokens']:
                raise ValueError('Serialized prompt token count differs')
            jobs.append(job)
            cached = PARENT / 'responses' / (job['payload_sha256'] + '.json')
            if cached.exists() and ev.valid_receipt(cached, job) is not None:
                target = run / 'responses' / cached.name
                copy_exact(cached, target)
                generation_reused.append(dict(query_id=qid, method=method, source=str(cached.relative_to(ROOT)),
                    payload_sha256=job['payload_sha256'], source_sha256=runner.sha(cached)))
    protected = dict(parent_protocol['protected_inputs'])
    for path in [Path(__file__), LEGACY / 'finish_full_acc.py', LEGACY / 'finish_indexed_acc.py',
        LEGACY / 'indexed_witnesses.py', LEGACY / 'original_baseline.py', LEGACY / 'audit_review_receipts.py',
        LEGACY / 'verify_full637_acc.py', PARENT / 'protocol.json', PARENT / 'generation_plan.json',
        PARENT / 'full637_acc.json', PARENT / 'evaluation_summary.json', PARENT / 'review_repair_index.json',
        SELECTED / 'selection_seal.json', SELECTED / 'frozen_protocol.json', SELECTED / 'generation_delta_plan.json']:
        protected[str(path.relative_to(ROOT))] = runner.sha(path)
    p = dict(methods=list(METHODS), model=runner.MODEL, provider=runner.PROVIDER,
        temperature=0, max_tokens=4096, created_at=now(), protected_inputs=protected,
        disclosure=DISCLOSURE, score_eligibility='Every637 answer per method resolved; no subset replacement.',
        recovery='Same legacy policy: 3 free-text then 3 indexed then at most2 validation-format requests per invalid original job; first valid label retained.',
        retry='At most3 dispatch passes; each pass at most2 empty/network/429 retries. Authentication/quota faults stop globally.',
        changed_qids=changed, costs='Provider prices unknown. 39 new answer requests, initially78 new review requests, disagreements and invalid-format recovery bounded.')
    ev.freeze(run / 'protocol.json', p)
    gplan = dict(model=runner.MODEL, provider=runner.PROVIDER, protocol_sha256=runner.sha(run / 'protocol.json'),
        context_sha256=context_sha, jobs=jobs, logical_jobs=len(jobs), unique_requests=len({j['payload_sha256'] for j in jobs}))
    ev.freeze(run / 'generation_plan.json', gplan)
    ev.freeze(run / 'generation_reuse_manifest.json', dict(rows=generation_reused))
    for name in ['adjudication_token_overrides.json']:
        if (PARENT / name).exists(): copy_exact(PARENT / name, run / name)
    free.install_policy(run); indexed.install_protocol(run)
    pre = dict(queries=637, methods=list(METHODS), changed_contexts=len(changed),
        unchanged_candidate_contexts=637-len(changed), new_answer_requests=39,
        initial_new_review_requests=78, price='unknown', disclosure=DISCLOSURE,
        remote_calls_by_prepare=0, created_at=now())
    ev.freeze(run / 'preflight.json', pre)
    return pre


def reuse_reviews(run, plan_names):
    index_path = run / 'review_repair_index.json'
    index = ev.read(index_path) if index_path.exists() else {}
    parent_index = ev.read(PARENT / 'review_repair_index.json')
    provenance_path = run / 'review_reuse_manifest.json'
    provenance = ev.read(provenance_path) if provenance_path.exists() else {}
    copied = 0
    for name in plan_names:
        if not (run / name).exists(): continue
        for job in ev.read(run / name)['jobs']:
            source = PARENT / job.get('response_subdir', 'reviews') / (job['payload_sha256'] + '.json')
            if source.exists() and ev.valid_receipt(source, job) is not None:
                target = run / job.get('response_subdir', 'reviews') / source.name
                if not target.exists(): copy_exact(source, target); copied += 1
                provenance[str(target.relative_to(run))] = dict(source=str(source.relative_to(ROOT)), sha256=runner.sha(source))
            for entry in parent_index.get(job['payload_sha256'], []):
                if entry not in index.setdefault(job['payload_sha256'], []): index[job['payload_sha256']].append(entry)
                src = PARENT / entry['response_subdir'] / (entry['payload_sha256'] + '.json')
                if not src.exists(): continue
                dst = run / entry['response_subdir'] / src.name
                if not dst.exists(): copy_exact(src, dst); copied += 1
                provenance[str(dst.relative_to(run))] = dict(source=str(src.relative_to(ROOT)), sha256=runner.sha(src))
    ev.write(index_path, index); ev.write(provenance_path, provenance)
    print(json.dumps(dict(reused_review_receipts=copied)), flush=True)


def bind(run, name):
    plan = ev.read(run / name)
    plan.update(model=runner.MODEL, provider=runner.PROVIDER, protocol_sha256=runner.sha(run / 'protocol.json'))
    ev.write(run / name, plan)


def dispatch(run, name):
    for attempt in range(3):
        state(run, 'dispatch', plan=name, pass_number=attempt+1)
        try:
            runner.dispatch(run, name, True, 2, 2, 2, 12)
            return
        except runner.StageIncompleteError:
            if attempt == 2: raise
            print('Bounded resume pass ' + str(attempt + 2) + ': ' + name, flush=True)


def publish(run, result):
    complete = result['status'] == 'COMPLETE_PROVISIONAL'
    expected = {(str(q['id']),m) for q in ev.read(run / 'queries.json') for m in METHODS}
    actual = [(r['query_id'],r['method']) for r in result['rows']]
    complete = complete and len(actual) == 1274 and set(actual) == expected
    complete = complete and all(r['generation_returned'] and r['rating'] for r in result['rows'])
    value = dict(status='COMPLETE_PROVISIONAL' if complete else 'INCOMPLETE',
        denominator_per_method=637, disclosure=DISCLOSURE,
        final_scores=result['groups']['all'] if complete else None, groups=result['groups'])
    ev.write(run / 'full637_acc.json', value)
    state(run, 'scoring', resolved={m:result['groups']['all'][m]['resolved'] for m in METHODS}, complete=complete)
    return complete


def summarize(run):
    result = ev.summarize(run); bind(run, 'adjudication_plan.json')
    reuse_reviews(run, ['adjudication_plan.json'])
    # Newly restored adjudications are only visible after recomputing from receipts.
    result = ev.summarize(run); bind(run, 'adjudication_plan.json')
    return result


def finish(run):
    result = ev.read(run / 'evaluation_summary.json')
    if not publish(run, result): raise RuntimeError('Full637 incomplete; no final ACC')
    validator.verify(run, methods=METHODS)
    parent = ev.read(PARENT / 'evaluation_summary.json')
    old = {str(r['query_id']):r['rating']['rating'] for r in parent['rows'] if r['method']=='Hybrid'}
    rows = {(r['query_id'],r['method']):r for r in result['rows']}
    if any(rows[(qid,'Hybrid')]['rating']['rating'] != rating for qid,rating in old.items()):
        raise ValueError('The frozen baseline labels were changed')
    jobs = {(j['query_id'],j['method']):j for j in ev.read(run / 'generation_plan.json')['jobs']}
    predictions = []; paired = []
    for q in ev.read(run / 'queries.json'):
        qid = str(q['id']); item = dict(qid=qid, question=q['question'], type=q['type'])
        for method in METHODS:
            j = jobs[(qid,method)]
            answer = ev.valid_receipt(run / 'responses' / (j['payload_sha256']+'.json'),j)['answer']
            rating = rows[(qid,method)]['rating']['rating']
            predictions.append(dict(qid=qid,question=q['question'],type=q['type'],method=method,answer=answer,
                task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict']))
            item[method] = rating
        item['changed_context'] = jobs[(qid,'Hybrid')]['payload_sha256'] != jobs[(qid,'EventBinding')]['payload_sha256']
        item['task_delta'] = int(item['EventBinding']['task_verdict']=='correct') - int(item['Hybrid']['task_verdict']=='correct')
        item['support_delta'] = int(item['EventBinding']['support_verdict']=='fully_supported') - int(item['Hybrid']['support_verdict']=='fully_supported')
        paired.append(item)
    wins = [r['qid'] for r in paired if r['task_delta']>0]
    losses = [r['qid'] for r in paired if r['task_delta']<0]
    n = len(wins)+len(losses)
    p = min(1.0,2*sum(math.comb(n,i) for i in range(min(len(wins),len(losses))+1))/2**n) if n else 1.0
    ev.write(run / 'paired_cases.json', dict(rows=paired,task_wins=wins,task_losses=losses,mcnemar_exact_two_sided=p,disclosure=DISCLOSURE))
    ev.write(run / 'predictions.json', predictions)
    with (run / 'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(predictions[0]));w.writeheader();w.writerows(predictions)
    lines = ['# 来源与事件绑定：全637答案级对照', '', '## Material Passport', '',
        '- 运行日期：2026-10-27；模式：academic-research-suite / experiment-agent run。',
        '- 原Hybrid与EventBinding各637题；39份新Context补生成，598份逐字复用原回答。',
        '- '+DISCLOSURE, '', '|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for m in METHODS:
        g=result['groups']['all'][m];c=g['counts']
        lines.append(f"|{m}|{c['correct']}/637|{100*c['correct']/637:.2f}%|{c['fully_supported']}/637|{100*c['fully_supported']/637:.2f}%|{c['joint']}/637|{100*c['joint']/637:.2f}%|")
    lines += ['', f'任务胜题：{wins}；负题：{losses}；McNemar精确双侧p={p:.6f}。', '',
        '|子集|方法|ACC|完整支持率|联合率|','|---|---|---:|---:|---:|']
    for subset in ['Multi','Single','Null','answerable_only','remaining571']:
        for m in METHODS:
            g=result['groups'][subset][m];c=g['counts'];den=g['expected']
            lines.append(f"|{subset}|{m}|{c['correct']}/{den} ({100*c['correct']/den:.2f}%)|{100*c['fully_supported']/den:.2f}%|{100*c['joint']/den:.2f}%|")
    lines += ['', '## 口径与可追溯性', '',
        '全部评分由既有严格解码器从有效原始回执重新解析。相同案例包复用原A/B及仲裁/格式恢复回执；39份新包采用相同流程。不使用v3/v4两题的局部修订标签。',
        '这是同源自动评分的完整实验结果，不是独立人工真值；此前已发现的语义误评仍限制绝对分数。remaining571也不是独立测试集。',
        '39题中可能有事件槽位/参与者歧义，本轮固定版本测量，不根据答案或分数回调规则。',
        'G1与G2逐题相同，因此收益即使存在也不能归因为提前融合的独立优势。',
        '证据：protocol.json、generation_plan.json、review_plan.json、review_reuse_manifest.json、full637_verification.json、paired_cases.json、predictions.csv。']
    (run / 'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    ev.write(run / 'completion_verification.json', dict(status='PASS_FULL637_MATCHED_INCREMENTAL_AUTOMATIC_EVALUATION',
        queries_per_method=637,methods=list(METHODS),new_contexts=39,reused_candidate_answers=598,
        baseline_labels_unchanged=True,source_witness_decoder_unchanged=True,task_wins=wins,task_losses=losses,
        fresh_independent_human_gold=False,completed_at=now()))
    state(run,'complete',status='PASS',task_wins=wins,task_losses=losses,final_scores=value_scores(result))
    print('\n'.join(lines[:14]),flush=True)


def value_scores(result):
    return {m:result['groups']['all'][m]['counts'] for m in METHODS}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--send',action='store_true')
    parser.add_argument('--stage',choices=['all','generate','evaluate','finish'],default='all')
    args=parser.parse_args();run=DEFAULT_RUN;run.mkdir(parents=True,exist_ok=True)
    lock=run/'worker_lock.json'
    if lock.exists():
        previous=ev.read(lock)
        if psutil.pid_exists(previous['pid']):
            try:
                process=psutil.Process(previous['pid'])
                if abs(process.create_time()-previous['create_time'])<0.01:
                    raise RuntimeError('An experiment worker is already active; no duplicate dispatch')
            except psutil.NoSuchProcess:pass
    ev.write(lock,dict(pid=os.getpid(),create_time=psutil.Process().create_time()))
    try:
        state(run,'preparing'); pre=prepare(run);runner.protocol=protocol
        free.final_table=publish;indexed.install_decoder()
        print(json.dumps(pre,ensure_ascii=False),flush=True)
        if not args.send and args.stage!='finish':
            state(run,'prepared_not_sent',new_answer_requests=39);return
        if args.stage in ['all','generate']:
            dispatch(run,'generation_plan.json')
            if args.stage=='generate':state(run,'generation_complete');return
        if args.stage in ['all','evaluate']:
            state(run,'preparing_reviews');ev.prepare_review(run);bind(run,'review_plan.json')
            reuse_reviews(run,['review_plan.json']);dispatch(run,'review_plan.json')
            for step in range(6):
                result=summarize(run)
                if publish(run,result):finish(run);return
                done,jobs=free.prepare(run)
                if done:finish(run);return
                if not jobs:break
                dispatch(run,'repair_plan.json')
            for step in range(8):
                result=summarize(run)
                if publish(run,result):finish(run);return
                done,jobs=indexed.prepare(run)
                if done:finish(run);return
                name='indexed_repair_plan.json'
                if not jobs:jobs=recovery.prepare_validation_recovery(run);name='validation_repair_plan.json'
                if not jobs:raise RuntimeError('Bounded recovery exhausted; no fabricated final ACC')
                dispatch(run,name)
            raise RuntimeError('Bounded review recovery incomplete')
        finish(run)
    except Exception as exc:
        state(run,'stopped',error=str(exc),final_scores=None)
        raise
    finally:
        if lock.exists() and ev.read(lock).get('pid')==os.getpid():lock.unlink()


if __name__=='__main__':main()
