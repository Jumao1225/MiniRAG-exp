"""Serial supervised resume, accounting for every failed/returned HTTP attempt."""
import argparse
import json
import os
import time
import urllib.error
import urllib.request

import experiment as e


def main(max_total,interval,retry_failed,defer_failures=False,retry_connection=False):
    plan=e.read(e.RUN/'plan.json');cfg,base,model=e.config()
    assert base==plan['provider'] and model==plan['model']
    assert all(e.sha(e.ROOT/p)==h for p,h in plan['input_sha256'].items())
    state_path=e.RUN/'serial_resume_state.json'
    if state_path.exists():state=e.read(state_path)
    else:
        prior=sorted((e.RUN/'responses').glob('*.json'))
        state=dict(initial_attempts=len(prior),initial_receipts={p.name:e.sha(p) for p in prior},
            plan_sha256=e.sha(e.RUN/'plan.json'),interval_seconds=interval)
        for p in prior:e.write(e.RUN/'initial_receipts'/p.name,e.read(p))
        e.write(state_path,state)
    assert state['plan_sha256']==e.sha(e.RUN/'plan.json')
    pending=[]
    failed_attempts=[e.read(p) for p in (e.RUN/'attempts').glob('*.json') if e.read(p)['status']!='returned']
    for job in plan['jobs']:
        canonical=e.RUN/'responses'/f"{job['query_id']}_{job['arm']}.json"
        if canonical.exists():
            old=e.read(canonical);assert old['payload_sha256']==job['payload_sha256']
            if old['status']=='returned':continue
            assert retry_failed and (job['query_id'],job['arm'])==('73','B'), 'No authorization for another failed-request retry'
        previous_failed=[r for r in failed_attempts if (r['query_id'],r['arm'])==(job['query_id'],job['arm'])]
        if previous_failed:
            if defer_failures:
                print(f"Deferred known failed request Q{job['query_id']}/{job['arm']}",flush=True)
                continue
            assert retry_connection and (job['query_id'],job['arm'])==('19','A')
            assert len(previous_failed)==1 and '10061' in previous_failed[0].get('error','')
            consent=e.read(e.RUN/'connection_retry_authorization.json')
            assert consent['max_total_attempts']>=max_total and consent['allowed_retry']=={'query_id':'19','arm':'A'}
        pending.append(job)
    attempts=state['initial_attempts']+len(list((e.RUN/'attempts').glob('*.json')))
    assert attempts+len(pending)<=max_total, (attempts,len(pending),max_total)
    key=cfg.get('MODEL_API_KEY') or os.environ.get('MODEL_API_KEY');assert key
    print(f'serial resume: prior attempts={attempts}, pending={len(pending)}, cap={max_total}, interval={interval}s',flush=True)
    next_start=time.monotonic()
    for job in pending:
        time.sleep(max(0,next_start-time.monotonic()))
        started=time.monotonic();next_start=started+interval
        attempts+=1;assert attempts<=max_total
        name=f"{attempts:03}_{job['query_id']}_{job['arm']}.json"
        path=e.RUN/'attempts'/name
        receipt={**job,'provider':base,'attempt_number_global':attempts,'status':'started',
            'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'scheduling_interval_seconds':interval}
        e.write(path,receipt)
        request=urllib.request.Request(base+'/chat/completions',data=json.dumps(job['payload']).encode(),
            headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        try:
            with urllib.request.urlopen(request,timeout=180) as response:raw=response.read().decode('utf-8')
            obj=json.loads(raw);choice=obj['choices'][0];answer=choice['message']['content'];assert isinstance(answer,str)
            receipt.update(status='returned',raw_response=raw.replace(key,'[REDACTED]'),answer=answer,
                usage=obj.get('usage'),finish_reason=choice.get('finish_reason'),response_truncated=choice.get('finish_reason')=='length',
                returned_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
            e.write(path,receipt);e.write(e.RUN/'responses'/f"{job['query_id']}_{job['arm']}.json",receipt)
            print(f"returned Q{job['query_id']}/{job['arm']} attempt={attempts} finish={receipt['finish_reason']}",flush=True)
        except Exception as exc:
            extra={}
            if isinstance(exc,urllib.error.HTTPError):
                extra=dict(http_status=exc.code,retry_after=exc.headers.get('Retry-After'),
                    response_body=exc.read().decode('utf-8',errors='replace')[:12000].replace(key,'[REDACTED]'))
            receipt.update(status='failed',error=str(exc).replace(key,'[REDACTED]'),**extra)
            e.write(path,receipt)
            raise RuntimeError(f"Request failed Q{job['query_id']}/{job['arm']}; preserved receipt and stopped without retry") from None
    actual=sum(e.read(p).get('status')=='returned' for p in (e.RUN/'responses').glob('*.json'))
    print(f'Finished dispatch: {actual}/{len(plan["jobs"])} canonical responses; total physical attempts={attempts}',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--send',action='store_true')
    p.add_argument('--max-total-attempts',type=int,required=True);p.add_argument('--interval',type=float,default=20)
    p.add_argument('--retry-failed',action='store_true')
    p.add_argument('--defer-known-failures',action='store_true')
    p.add_argument('--retry-connection-failure',action='store_true');args=p.parse_args()
    # Explicit flags distinguish budget-authorized new requests from a supervised
    # retry. Unknown failed attempts are never treated as unattempted work.
    assert args.send and args.interval>=15
    main(args.max_total_attempts,args.interval,args.retry_failed,args.defer_known_failures,args.retry_connection_failure)
