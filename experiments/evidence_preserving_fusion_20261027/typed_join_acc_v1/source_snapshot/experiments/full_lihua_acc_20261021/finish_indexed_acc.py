"""Targeted indexed-source review recovery after the existing worker terminates.

Default: offline preparation only. --send retains the original model and rubric.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import psutil
import evaluation as ev
import experiment as runner
import finish_full_acc as finish
import indexed_witnesses as iw

BASE=Path(__file__).resolve().parent
BASE_LOAD_RATING=ev.load_rating


def load_indexed_rating(run,job,packet):
    """In-process adapter; leaves the existing on-disk evaluator untouched."""
    run=Path(run);errors=[]
    try:
        result=BASE_LOAD_RATING(run,job,packet)
        if result is not None:return result
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
    path=run/'review_repair_index.json'
    if path.exists():
        stat=path.stat();choices=ev._recovery_index(str(path),stat.st_mtime_ns,stat.st_size).get(job['payload_sha256'],[])
        for choice in choices:
            if choice.get('rating_format')!='indexed-source-lines-v1':continue
            try:
                protocol=ev.read(run/'indexed_review_protocol.json')
                if protocol.get('decoder_sha256')!=hashlib.sha256((BASE/'indexed_witnesses.py').read_bytes()).hexdigest():
                    raise ValueError('Recorded indexed witness decoder changed')
                rec=ev.valid_receipt(run/choice['response_subdir']/(choice['payload_sha256']+'.json'),choice)
                if rec is None:continue
                decoded=iw.decode(rec,choice,packet)
                return ev.parse_rating(decoded,packet)
            except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
    if errors:raise ValueError(errors[-1])
    return None


def install_decoder():
    # ev.summarize resolves this module global at call time. No shared code edit.
    ev.load_rating=load_indexed_rating
    ev.INDEXED_WITNESSES_SUPPORTED=True


def active_workers(run_name):
    found=[]
    for process in psutil.process_iter(['pid','name','cmdline']):
        try:
            if process.pid==os.getpid() or not (process.info['name'] or '').lower().startswith('python'):continue
            args=process.info['cmdline'] or []
            if not any(Path(arg.replace('\\','/')).name in ['finish_full_acc.py','finish_indexed_acc.py'] for arg in args):continue
            name=args[args.index('--run')+1] if '--run' in args else 'full637_v2'
            if name==run_name:found.append(process.pid)
        except (psutil.NoSuchProcess,psutil.AccessDenied,IndexError):continue
    return found


def install_protocol(run):
    module_sha=hashlib.sha256((BASE/'indexed_witnesses.py').read_bytes()).hexdigest()
    value=dict(version='indexed-source-lines-v1',decoder_sha256=module_sha,
        model=runner.MODEL,rubric='unchanged from qa_blind_review_20261018/rubric.json',
        conversion='Model selects IDs of contiguous original source spans; program restores exact quotes and source IDs; no task/support verdict is inferred.',
        disclosure='Targeted same-model review format recovery after invalid free-text witnesses. Original contexts, answers and receipts unchanged; not independent human gold.')
    ev.freeze(run/'indexed_review_protocol.json',value)


def publish_result(run,result):
    protocol=ev.read(run/'indexed_review_protocol.json')
    result['indexed_review_protocol']=protocol
    ev.write(run/'evaluation_summary.json',result)
    complete=finish.final_table(run,result)
    if complete:
        path=run/'full637_acc.json';final=ev.read(path)
        final['indexed_review_protocol']=protocol;ev.write(path,final)
    note=('\nIndexed witness recovery was used for residual invalid reviews: the same model and rubric, '
          'with model-selected exact source spans restored by the program. See indexed_review_protocol.json '
          'and review_repair_index.json. This is a disclosed formatting recovery, not independent human evaluation.\n')
    for name in ['evaluation_summary.md','full637_acc.md']:
        path=run/name
        if path.exists():path.write_text(path.read_text(encoding='utf-8')+note,encoding='utf-8')
    return complete


def prepare(run):
    if not getattr(ev,'INDEXED_WITNESSES_SUPPORTED',False):
        raise RuntimeError('Indexed review decoder integration must be installed after the existing worker terminates')
    install_protocol(run)
    result=ev.summarize(run)
    adj=ev.read(run/'adjudication_plan.json')
    adj.update(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'))
    ev.write(run/'adjudication_plan.json',adj)
    if publish_result(run,result):return True,[]
    reviews=ev.read(run/'review_plan.json')['jobs'];by_case={}
    for job in reviews:by_case.setdefault(job['case_id'],[]).append(job)
    index=ev.read(run/'review_repair_index.json') if (run/'review_repair_index.json').exists() else {}
    rubric=ev.read(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    pending=[];exhausted=[]
    for job in reviews+adj['jobs']:
        packet=ev.read(run/'masked_review/cases'/(job['case_id']+'.json'))
        try:
            if ev.load_rating(run,job,packet) is not None:continue
        except (ValueError,KeyError,TypeError):pass
        original=job['payload_sha256']
        history=[h for h in index.get(original,[]) if h.get('rating_format')=='indexed-source-lines-v1']
        if history:
            last=history[-1];response=run/last['response_subdir']/(last['payload_sha256']+'.json')
            attempt=run/'attempts/indexed_repair_plan'/(last['payload_sha256']+'.json')
            truncated=attempt.exists() and ev.read(attempt).get('finish_reason')=='length'
            if not response.exists() and not truncated:
                pending.append(last);continue
        else:truncated=False
        if len(history)>=3:
            exhausted.append(original);continue
        role=job['reviewer'];previous=None
        if role=='adjudication':previous=[ev.load_rating(run,j,packet) for j in by_case.get(job['case_id'],[])]
        payload=iw.payload(packet,rubric,runner.MODEL,role,len(history)+1,previous)
        if truncated or any(h['payload']['max_tokens']==16384 for h in history):payload['max_tokens']=16384
        replacement=dict(case_id=job['case_id'],reviewer=role,kind='indexed_review_'+role,
            rating_format='indexed-source-lines-v1',response_subdir='indexed_reviews',
            original_payload_sha256=original,indexed_recovery_round=len(history)+1,
            payload=payload,payload_sha256=ev.digest(payload))
        index.setdefault(original,[]).append(replacement);pending.append(replacement)
    ev.write(run/'review_repair_index.json',index)
    plan=dict(model=runner.MODEL,provider=runner.PROVIDER,protocol_sha256=runner.sha(run/'protocol.json'),
        jobs=pending,exhausted_original_payloads=exhausted,disclosure='Indexed witness formatting; same model and rubric; contiguous original source spans only.')
    path=run/'indexed_repair_plan.json'
    if path.exists():
        old=ev.read(path);ev.freeze(run/'protocol_history'/('indexed_plan_'+ev.digest(old)+'.json'),old)
    ev.write(path,plan)
    print(json.dumps(dict(status='INCOMPLETE',denominator_per_method=637,
        resolved={m:g['resolved'] for m,g in result['groups']['all'].items()},
        pending_indexed_reviews=len(pending),exhausted=len(exhausted),final_scores=None),ensure_ascii=False),flush=True)
    return False,pending


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',default='full637_v2');parser.add_argument('--send',action='store_true')
    parser.add_argument('--passes',type=int,choices=range(1,9),default=6)
    args=parser.parse_args()
    workers=active_workers(args.run)
    if workers:raise RuntimeError(f'Existing worker still running: {workers}; no plans changed or requests sent')
    run=runner.runpath(args.run)
    runner.upgrade_run(run,evaluation_parser_upgrade=True);runner.protocol(run)
    install_decoder()
    finish.install_policy(run)
    for step in range(args.passes+1):
        done,jobs=prepare(run)
        if done:return
        if not args.send:
            print('OFFLINE PREPARATION; no API requests.');return
        if not jobs or step==args.passes:raise RuntimeError('Indexed recovery still incomplete; inspect exhausted items and receipts; no fabricated full ACC')
        try:runner.dispatch(run,'indexed_repair_plan.json',True,2,2,2,12)
        except runner.StageIncompleteError as exc:
            print(str(exc)+'; continuing bounded recovery',flush=True)
        except RuntimeError:
            prepare(run)
            raise

if __name__=='__main__':main()
