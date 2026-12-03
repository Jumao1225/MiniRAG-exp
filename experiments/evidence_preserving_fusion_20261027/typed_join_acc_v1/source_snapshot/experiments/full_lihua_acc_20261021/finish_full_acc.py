"""Finish all637 scoring; no answer generation. Default is offline preparation."""
import argparse
import hashlib
import json
from pathlib import Path
import evaluation as ev
import experiment as runner

BASE=Path(__file__).resolve().parent

def truncated_attempt(run,job):
    path=run/'attempts/repair_plan'/(job['payload_sha256']+'.json')
    if not path.exists():return False
    receipt=ev.read(path)
    return receipt.get('finish_reason')=='length' or receipt.get('error_code')=='output_truncated'

def recovery_budget(run,history):
    budget=max([8192]+[j['payload']['max_tokens'] for j in history])
    if history and truncated_attempt(run,history[-1]):budget=min(16384,budget*2)
    return budget

def install_policy(run):
    normalizer=BASE/'audit_review_receipts.py'
    policy=dict(version='full637-review-recovery-v1',format_normalization='same-source-typography-v1',
        normalizer_sha256=hashlib.sha256(normalizer.read_bytes()).hexdigest(),
        scope='All methods, roles and question types use the same recovery rule; original verdicts never changed by normalization.',
        normalization='Only unambiguous wrapper/field spelling and quote typography/whitespace within the cited source; no ID remapping, missing evidence, or verdict inference.',
        repair='Fresh method-masked source-grounded requests for missing/invalid ratings only; same model/rubric with explicit JSON and quote instructions. Reported as repaired same-model automatic evaluation.',
        note='Post-run format/review recovery; historical pre-recovery summaries retained, not an independent human audit.')
    if not (run/'review_recovery_policy.json').exists():
        for name in ['evaluation_summary.json','evaluation_summary.md','adjudication_plan.json']:
            path=run/name
            if path.exists():
                backup=run/'protocol_history'/('pre_recovery_'+runner.sha(path)+'_'+name)
                if not backup.exists():
                    backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(path.read_bytes())
    ev.freeze(run/'review_recovery_policy.json',policy)

def final_table(run,result):
    """No final accuracy output until all planned logical answers are resolved."""
    expected=[(str(q['id']),m) for q in ev.read(run/'queries.json') for m in ['TinyBERT','Hybrid']]
    rows=result['rows'];seen=[(str(r['query_id']),r['method']) for r in rows]
    complete=(len(expected)==1274 and sorted(seen)==sorted(expected) and
              all(r.get('generation_returned') and r.get('rating') for r in rows) and
              result['status']=='COMPLETE_PROVISIONAL')
    if not complete:
        # Do not let a stale complete report survive a subsequent incomplete run.
        ev.write(run/'full637_acc.json',dict(status='INCOMPLETE',final_scores=None,
            resolved={m:result['groups']['all'][m]['resolved'] for m in ['TinyBERT','Hybrid']},denominator_per_method=637))
        (run/'full637_acc.md').write_text('# Full637 ACC\n\nINCOMPLETE: final full-data scores are not available.\n',encoding='utf-8')
        return False
    output=dict(status='COMPLETE_PROVISIONAL',denominator_per_method=637,
        disclosure=ev.DISCLOSURE,review_recovery_policy=result.get('review_recovery_policy'),groups=result['groups'])
    ev.write(run/'full637_acc.json',output)
    lines=['# Full637 ACC (same-model automatic evaluation)','',ev.DISCLOSURE,'',
        '|Subset|Method|Correct / N|ACC|Fully supported|Correct & supported|',
        '|---|---|---:|---:|---:|---:|']
    for subset in ['all','Multi','Single','Null','remaining571']:
        for method in ['TinyBERT','Hybrid']:
            g=result['groups'][subset][method];n=g['expected'];c=g['counts']
            lines.append(f"|{subset}|{method}|{c['correct']}/{n}|{100*c['correct']/n:.2f}%|{100*c['fully_supported']/n:.2f}%|{100*c['joint']/n:.2f}%|")
    lines+=['','All 637 questions per method have valid resolved ratings. Normalization and targeted re-review are recorded in review_recovery_policy.json.']
    (run/'full637_acc.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines))
    return True

def prepare(run,max_rounds=3):
    install_policy(run)
    result=ev.summarize(run)
    adj=ev.read(run/'adjudication_plan.json');adj.update(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'))
    ev.write(run/'adjudication_plan.json',adj)
    if final_table(run,result):return True,[]
    index_path=run/'review_repair_index.json';index=ev.read(index_path) if index_path.exists() else {}
    repairs=[];exhausted=[]
    rubric=ev.read(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    review_jobs=ev.read(run/'review_plan.json')['jobs']
    by_case={}
    for review in review_jobs:by_case.setdefault(review['case_id'],[]).append(review)
    originals=review_jobs+adj['jobs']
    for job in originals:
        packet=ev.read(run/'masked_review/cases'/(job['case_id']+'.json'))
        try:
            if ev.load_rating(run,job,packet) is not None:continue
        except (ValueError,KeyError,TypeError):pass
        old=job['payload_sha256'];history=index.get(old,[])
        if history:
            latest=history[-1]
            received=run/latest['response_subdir']/(latest['payload_sha256']+'.json')
            if not received.exists() and not truncated_attempt(run,latest):
                repairs.append(latest);continue
        if len(history)>=max_rounds:
            exhausted.append(old);continue
        role=job['reviewer'];round_no=len(history)+1
        previous=None
        if role=='adjudication':
            previous=[ev.load_rating(run,j,packet) for j in by_case.get(job['case_id'],[])]
        payload=ev.review_payload(packet,rubric,runner.MODEL,role,previous)
        payload['max_tokens']=recovery_budget(run,history)
        payload['messages'][0]['content']+= (
            '\nFORMAT RECOVERY PASS '+str(round_no)+': Independently evaluate the raw case using the same rubric. '
            'Return a single JSON object, never prose or a list. Include ALL nine fields. '
            'Keep rationale concise. Use evidence_quotes only from actual_sources or actual_graph_context (ID GRAPH), '
            'and reference_quotes only from reference_documents, using the exact provided IDs. '
            'Copy a short contiguous substring exactly, including punctuation and speaker names; never join separate spans. '
            'For fully_supported include actual-source witnesses; do not label unsupported facts fully_supported. '
            'Use [] when there are no quote witnesses, null for no reference_issue. Never invent missing evidence. '
            'The required keys are case_id, task_verdict, support_verdict, rationale, source_ids, reference_issue, confidence, evidence_quotes, reference_quotes.')
        replacement=dict(case_id=job['case_id'],reviewer=role,kind='review_recovery_'+role,
            response_subdir='review_repairs',original_payload_sha256=old,recovery_round=round_no,
            payload=payload,payload_sha256=ev.digest(payload))
        index.setdefault(old,[]).append(replacement);repairs.append(replacement)
    ev.write(index_path,index)
    plan=dict(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'),jobs=repairs,
        exhausted_original_payloads=exhausted,disclosure='Targeted format/source-grounded review recovery; same model, same verdict rubric, expanded output budget.')
    if (run/'repair_plan.json').exists():
        previous=ev.read(run/'repair_plan.json');ev.freeze(run/'protocol_history'/('repair_plan_'+ev.digest(previous)+'.json'),previous)
    ev.write(run/'repair_plan.json',plan)
    print(json.dumps(dict(status='INCOMPLETE',resolved={m:g['resolved'] for m,g in result['groups']['all'].items()},
        denominator_per_method=637,pending_repair_requests=len(repairs),exhausted=len(exhausted),
        max_completion_tokens_pending=max((j['payload']['max_tokens'] for j in repairs),default=0),price='unknown',final_scores=None),ensure_ascii=False,indent=2))
    return False,repairs

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',default='full637_v2');parser.add_argument('--send',action='store_true')
    parser.add_argument('--passes',type=int,default=3,choices=range(1,5))
    args=parser.parse_args();run=runner.runpath(args.run)
    runner.upgrade_run(run,evaluation_parser_upgrade=True);runner.protocol(run)
    for step in range(args.passes+1):
        done,jobs=prepare(run)
        if done:return
        if not args.send:
            print('OFFLINE PREPARATION ONLY; no API requests. Use --send for the saved targeted repair plan.');return
        if not jobs or step==args.passes:
            raise RuntimeError('Full637 evaluation still incomplete; inspect repair_plan.json and review recovery receipts. No subset score is reported as full ACC.')
        try:
            runner.dispatch(run,'repair_plan.json',True,2,2,2,12)
        except runner.StageIncompleteError as exc:
            print(f'{exc}\nContinuing bounded recovery passes; completed receipts remain saved.',flush=True)
            continue
        except RuntimeError:
            # Resolve all completed jobs before reporting transport/quota failures.
            prepare(run)
            raise

if __name__=='__main__':main()
