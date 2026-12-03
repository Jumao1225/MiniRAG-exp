"""Read-only observer of the worker; writes only a separate supervision snapshot."""
import json,os
from pathlib import Path
from datetime import datetime,timezone
import psutil

BASE=Path(__file__).resolve().parent
RUN=BASE/'runs/unified_acc_v1'
def read(p):return json.loads(p.read_text('utf-8-sig'))

def main():
    state=read(RUN/'monitor_state.json');process=None
    for name in ['execution_guard.json','worker_lock.json']:
        path=RUN/name
        if not path.exists():continue
        identity=read(path)
        try:
            proc=psutil.Process(identity['pid'])
            process=dict(pid=proc.pid,alive=proc.is_running(),identity_matches=abs(proc.create_time()-identity['create_time'])<.01)
        except psutil.NoSuchProcess:process=dict(pid=identity['pid'],alive=False,identity_matches=False)
        break
    plan=read(RUN/'generation_plan.json');expected={j['payload_sha256'] for j in plan['jobs']};valid=set();malformed=[]
    for h in expected:
        path=RUN/'responses'/(h+'.json')
        if not path.exists():continue
        try:
            r=read(path)
            if r.get('status')=='returned' and r.get('payload_sha256')==h and r.get('finish_reason')!='length' and isinstance(r.get('answer'),str) and r['answer'].strip():valid.add(h)
            else:malformed.append(h)
        except (ValueError,OSError):malformed.append(h)
    failures=[];uncertain=[]
    folder=RUN/'attempts/generation_plan'
    for path in folder.glob('*.json'):
        if path.stem in valid:continue
        r=read(path);item={k:r.get(k) for k in ['query_id','method','payload_sha256','status','error','finish_reason','attempt_number','started_utc']}
        if r.get('status')=='failed':failures.append(item)
        elif r.get('status')=='started':uncertain.append(item)
    methods=read(RUN/'protocol.json')['methods']
    logical={m:sum(j['method']==m and j['payload_sha256'] in valid for j in plan['jobs']) for m in methods}
    completed=read(RUN/'completion_verification.json') if (RUN/'completion_verification.json').exists() else None
    independent=read(RUN/'independent_full637_verification.json') if (RUN/'independent_full637_verification.json').exists() else None
    result=dict(observed_utc=datetime.now(timezone.utc).isoformat(),worker=process,stage=state.get('stage'),plan=state.get('plan'),
        generation_unique_completed=len(valid),generation_unique_expected=len(expected),logical_answers_available=logical,
        outstanding_generation_failures=failures,inflight_or_interrupted=uncertain,malformed_response_files=malformed,
        review_receipts={d:len(list((RUN/d).glob('*.json'))) for d in ['indexed_reviews','reviews','validation_reviews']},
        completed=completed,independently_verified=independent,new_ACC_available=bool(independent),
        observer_does_not_send_modify_worker_or_restart=True)
    target=RUN/'supervision_status.json';temp=target.with_suffix('.pending');temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8');os.replace(temp,target)
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
