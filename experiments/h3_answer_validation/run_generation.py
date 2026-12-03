"""Execute the existing frozen H3 payloads, serially, with no automatic retries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import time
import urllib.request
import urllib.error
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
RUN=BASE/'runs/v1'
PLAN=ROOT/'experiments/h3_selectors/runs/v1/generation_plan.json'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def vh(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.pending');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)

def main(send,interval):
    assert send and interval>=20
    plan=read(PLAN);cfg=dotenv_values(ROOT/'.env',encoding='utf-8-sig')
    base=cfg['MODEL_BASE_URL'].rstrip('/');assert base==plan['provider']=='https://apihub.agnes-ai.com/v1'
    assert cfg['MODEL_NAME']==plan['model']=='agnes-2.5-flash'
    key=cfg.get('MODEL_API_KEY') or os.environ.get('MODEL_API_KEY');assert key
    RUN.mkdir(parents=True,exist_ok=True)
    auth=RUN/'authorization.json'
    if not auth.exists():write(auth,dict(date='2026-10-17',plan_sha256=sha(PLAN),provider=base,
        model=plan['model'],max_new_attempts=295,user_instruction='读取 experiments/h3_selectors/runs/v1/generation_plan.json，执行其中尚未完成的295个去重请求。保持LLM、Prompt、生成参数一致，复用已有生成结果，保留请求响应及失败日志。',
        scope='Existing exact plan payloads containing LiHua-World conversations; no Gold labels sent. No automatic failed-request retries.'))
    consent=read(auth);assert consent['plan_sha256']==sha(PLAN) and consent['max_new_attempts']==295
    extension_path=RUN/'authorization_extension.json'
    extension=read(extension_path) if extension_path.exists() else None
    limit=295
    if extension:
        assert extension['plan_sha256']==sha(PLAN) and extension['provider']==base
        assert extension['max_total_attempts']==308 and len(extension['retry_payloads'])==13
        limit=308
    unique={j['payload_sha256']:j for j in plan['jobs']}
    assert len(unique)==325
    pending=[]
    for digest,j in unique.items():
        assert vh(j['payload'])==digest
        p=RUN/'responses'/f'{digest}.json'
        if p.exists():
            r=read(p);assert r['payload_sha256']==digest and r['status']=='returned';continue
        reuse=j['reusable_response']
        if reuse:
            old=ROOT/reuse['path'];assert sha(old)==reuse['file_sha256']
            r=read(old);assert r['status']=='returned' and r['payload']==j['payload']
            write(p,dict(**r,h3_origin='reused_exact_payload',h3_reused_from=reuse))
        else:pending.append(j)
    previous=list((RUN/'attempts').glob('*.json'))
    failed={read(p)['payload_sha256'] for p in previous if read(p)['status']!='returned'}
    counts={d:sum(read(p)['payload_sha256']==d for p in previous) for d in failed}
    permitted=set(extension['retry_payloads']) if extension else set()
    pending=[j for j in pending if j['payload_sha256'] not in failed or (j['payload_sha256'] in permitted and counts[j['payload_sha256']]==1)]
    assert len(previous)+len(pending)<=limit
    rng=random.Random(20261017);rng.shuffle(pending)
    write(RUN/'dispatch.json',dict(plan_sha256=sha(PLAN),seed=20261017,interval_seconds=interval,
        new_payload_order=[j['payload_sha256'] for j in pending],already_attempted=len(previous),
        max_new_attempts=limit,remaining=len(pending),failed_not_retried=sorted(failed-permitted)))
    print(f'H3 serial dispatch: reused/returned={len(list((RUN/"responses").glob("*.json")))}, pending={len(pending)}, prior attempts={len(previous)}, interval={interval}',flush=True)
    next_start=time.monotonic();attempt=len(previous);deadline=next_start+10800
    for j in pending:
        if time.monotonic()>deadline:raise RuntimeError('3-hour hard timeout reached; unfinished requests remain resumable')
        time.sleep(max(0,next_start-time.monotonic()));start=time.monotonic();next_start=start+interval
        attempt+=1;assert attempt<=limit
        digest=j['payload_sha256'];path=RUN/'attempts'/f'{attempt:03}_{digest}.json'
        receipt=dict(payload=j['payload'],payload_sha256=digest,status='started',attempt_number=attempt,
            provider=base,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
        write(path,receipt)
        req=urllib.request.Request(base+'/chat/completions',data=json.dumps(j['payload']).encode(),
            headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        try:
            with urllib.request.urlopen(req,timeout=180) as response:raw=response.read().decode('utf-8')
            obj=json.loads(raw);choice=obj['choices'][0];answer=choice['message']['content'];assert isinstance(answer,str)
            receipt.update(status='returned',raw_response=raw.replace(key,'[REDACTED]'),answer=answer,
                usage=obj.get('usage'),finish_reason=choice.get('finish_reason'),response_truncated=choice.get('finish_reason')=='length',
                returned_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),h3_origin='new_request')
            write(path,receipt);write(RUN/'responses'/f'{digest}.json',receipt)
            print(f'returned {attempt}/{limit} Q{j["query_id"]} {j["method"]} finish={receipt["finish_reason"]}',flush=True)
        except Exception as exc:
            extra={}
            if isinstance(exc,urllib.error.HTTPError):
                extra=dict(http_status=exc.code,retry_after=exc.headers.get('Retry-After'),
                    response_body=exc.read().decode('utf-8',errors='replace')[:12000].replace(key,'[REDACTED]'))
            receipt.update(status='failed',error=str(exc).replace(key,'[REDACTED]'),**extra);write(path,receipt)
            print(f'FAILED {attempt}/{limit} Q{j["query_id"]} {j["method"]}; no retry; receipt retained',flush=True)
            if isinstance(exc,urllib.error.HTTPError) and exc.code in [401,403]:raise RuntimeError('Authentication/authorization failed; stopped') from None
            # Preserve other unstarted jobs; the same failed payload is never retried.
            next_start=max(next_start,time.monotonic()+60)
    print('Finished initial dispatch; canonical responses='+str(len(list((RUN/'responses').glob('*.json')))),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--send',action='store_true');p.add_argument('--interval',type=float,default=20)
    args=p.parse_args();main(args.send,args.interval)
