"""Transport-only pacing after observed quota errors. Never retries a payload."""
import argparse
import concurrent.futures as cf
import os
import random
import time
import experiment as e

def paced(jobs,folder,plan):
    workers=int(os.environ.get('EVENT_VALIDATION_WORKERS','2'))
    assert 1<=workers<=4
    unique={j['payload_sha256']:j for j in jobs}
    items=[j for d,j in unique.items() if not (e.RUN/folder/f'{d}.json').exists() and not (e.RUN/'attempts'/folder/f'{d}.json').exists()]
    random.Random(e.SEED).shuffle(items)
    e.write(e.RUN/(folder+'_paced_dispatch.json'),dict(reason='Observed HTTP429 on eleventh start near 60 seconds; same provider/model/payloads; only unattempted jobs, no retries',interval_seconds=8,max_concurrency=workers,jobs=[{k:j[k] for k in ['payload_sha256','query_id','method','case_id','reviewer'] if k in j} for j in items]))
    print('PACED',folder,'unattempted',len(items),'already persisted',len(unique)-len(items),flush=True)
    client=e.Client(plan);active=set();i=0;next_start=0;failure_streak=0
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        while i<len(items) or active:
            done={f for f in active if f.done()}
            for f in done:
                result=f.result()
                failure_streak=failure_streak+1 if result.get('status')=='failed' else 0
                if failure_streak>=3:client.stop.set()
            active-=done
            if client.stop.is_set():
                for f in active:f.result()
                raise RuntimeError('Service limit/auth/model mismatch or3 consecutive failures: paused new sends; no automatic retry')
            if i<len(items) and len(active)<workers and time.monotonic()>=next_start:
                active.add(pool.submit(client.call,items[i],folder));i+=1;next_start=time.monotonic()+8
            else:time.sleep(.2)
    print('PACED DONE',folder,'returned',len(list((e.RUN/folder).glob('*.json'))),'unique requested',len(unique),flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['generate','verify','sufficiency','evaluate','adjudicate']);args=ap.parse_args()
    plan=e.read(e.RUN/'plan.json');e.check_frozen(plan);e.dispatch=paced
    if args.stage=='generate':
        try:paced(plan['jobs'],'generation',plan)
        finally:e.make_outputs()
    elif args.stage=='verify':
        try:paced(e.make_outputs(),'verification',plan)
        finally:e.make_outputs()
    elif args.stage=='sufficiency':e.sufficiency()
    elif args.stage=='evaluate':e.evaluate()
    else:
        import adjudicate as a
        jobs=a.prepare();paced(jobs,'adjudication',plan);a.collect()
if __name__=='__main__':main()
