"""One user-authorized transport retry, retaining the original failed receipt."""
import argparse
import concurrent.futures as cf
import time
import threading
import experiment as e

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['generation','verification','blind_batch_reviews','review_completion','service_adjudication','source_resolution']);args=ap.parse_args()
    plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    auth=e.RUN/'general_retry_authorization.json'
    assert auth.exists() and e.read(auth)['maximum_retries_each']==1
    names=dict(verification='semantic_verification_plan.json',blind_batch_reviews='service_review_plan.json',review_completion='review_completion_plan.json',service_adjudication='service_adjudication_plan.json',source_resolution='source_resolution_plan.json')
    jobs=plan['jobs'] if args.stage=='generation' else e.read(e.RUN/names[args.stage])
    jobs={j['payload_sha256']:j for j in jobs};client=e.Client(plan);pending=[]
    for digest,j in jobs.items():
        attempt=e.RUN/'attempts'/args.stage/f'{digest}.json'
        result=e.RUN/args.stage/f'{digest}.json'
        history=e.RUN/'retry_history'/args.stage/f'{digest}.json'
        explicit=e.RUN/'explicit_retry_history'/args.stage/f'{digest}.json'
        if result.exists() or not attempt.exists() or history.exists() or explicit.exists():continue
        old=e.read(attempt)
        if old.get('status')!='failed':continue
        code=old.get('http_status');err=old.get('error','').lower()
        eligible=code==429 or (code is None and any(x in err for x in ['ssl','eof','timed out','remote end closed','connection']))
        if not eligible:continue
        pending.append((j,attempt,history,old))
    print('Authorized one-retry eligible',len(pending),'at least10sec between starts, max2 active',flush=True)
    failure_streak=0;streak_lock=threading.Lock()
    def call(item):
        nonlocal failure_streak
        j,attempt,history,old=item
        if client.stop.is_set():return
        e.write(history,old);attempt.unlink()
        response=client.call(j,args.stage)
        # A new outage must not consume the remaining one-shot authorizations.
        with streak_lock:
            failure_streak=failure_streak+1 if response.get('status')!='returned' else 0
            if failure_streak>=3:client.stop.set()
    active=set();index=0;next_start=0
    with cf.ThreadPoolExecutor(max_workers=2) as pool:
        while index<len(pending) or active:
            done={f for f in active if f.done()}
            for f in done:f.result()
            active-=done
            if client.stop.is_set():
                for f in active:f.result()
                print('PAUSED on service/auth/model stop or3 consecutive retry failures; unstarted authorizations preserved',flush=True);break
            if index<len(pending) and len(active)<2 and time.monotonic()>=next_start:
                active.add(pool.submit(call,pending[index]));index+=1;next_start=time.monotonic()+10
            else:time.sleep(.2)

if __name__=='__main__':main()
