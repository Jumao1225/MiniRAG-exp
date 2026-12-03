"""Stop globally on an explicit provider daily-quota response; preserve evidence.

This new adapter leaves the frozen worker and all payloads untouched. It catches
the real HTTP429, journals its unchanged body, and unwinds before another job.
"""
import io,json,sys,time,urllib.error,urllib.request
from datetime import datetime,timezone,timedelta
from pathlib import Path
sys.dont_write_bytecode=True
import execute_unified as runtime
study=runtime.study;app=runtime.app
REAL_BUILD=urllib.request.build_opener

class DailyQuotaHold(BaseException):pass

def guarded_build(*args,**kwargs):
    opener=REAL_BUILD(*args,**kwargs)
    class Guard:
        def open(self,request,*a,**kw):
            try:return opener.open(request,*a,**kw)
            except urllib.error.HTTPError as exc:
                raw=exc.read()
                body=raw.decode('utf-8',errors='replace')
                exhausted=exc.code==429 and ("used up today's text quota" in body.lower() or 'insufficient_quota' in body.lower())
                if not exhausted:
                    raise urllib.error.HTTPError(exc.url,exc.code,exc.msg,exc.headers,io.BytesIO(raw)) from None
                run=study.OUT;state=app.ev.read(run/'monitor_state.json');plan=state['plan']
                payload=json.loads(request.data);h=app.ev.digest(payload)
                path=run/'attempts'/plan.removesuffix('.json')/(h+'.json');record=app.ev.read(path)
                assert record['status']=='started' and record['payload_sha256']==h
                cfg=app.runner.config();key=cfg.get('MODEL_API_KEY') or ''
                if key:body=body.replace(key,'[REDACTED]')
                record.update(status='failed',http_status=429,response_body=body,
                    retry_after=exc.headers.get('Retry-After') if exc.headers else None,
                    error='Provider explicitly reports daily text quota exhausted; global sending hold',
                    error_code='provider_daily_quota',elapsed_seconds=(datetime.now(timezone.utc)-datetime.fromisoformat(record['started_utc'].replace('Z','+00:00'))).total_seconds())
                app.ev.write(path,record)
                raise DailyQuotaHold()
    return Guard()

def main():
    # No source or payload upgrade: original frozen checks remain installed.
    study.configure(use_cache=False);run=study.OUT
    old=app.ev.read(run/'execution_protocol.json')
    for p,h in old['protected_inputs'].items():assert app.runner.sha(study.ROOT/p)==h,p
    value=dict(version='daily-quota-global-hold-v1',source_sha256=app.runner.sha(Path(__file__)),
        original_execution_protocol_sha256=app.runner.sha(run/'execution_protocol.json'),
        change='Only stop/cooldown scheduling. Provider, payloads, original HTTP body, original receipts, rubric and valid grades unchanged.',
        maximum_scheduled_quota_resumes=1,cooldown_hours=6)
    app.ev.freeze(run/'quota_runtime_protocol.json',value)
    app.copy_exact(Path(__file__),run/'source_snapshot'/Path(__file__).name)
    urllib.request.build_opener=guarded_build
    try:runtime.main()
    except DailyQuotaHold:
        now=datetime.now(timezone.utc);holdpath=run/'quota_hold/hold.json'
        previous=app.ev.read(holdpath) if holdpath.exists() else {}
        count=previous.get('automated_resume_attempts',0)
        result=dict(stage='quota_wait',reason='Explicit daily text quota exhausted; no additional jobs sent after HTTP429.',
            worker_exited=True,paused_utc=now.isoformat(),inflight_at_stop=0,generation_answers_preserved=1996,
            initial_review_receipts=len(list((run/'indexed_reviews').glob('*.json'))),
            automated_resume_attempts=count,maximum_scheduled_quota_resumes=1,
            auto_resume_allowed=count<1,retry_not_before_utc=(now+timedelta(hours=6)).isoformat(),
            model_prompt_context_and_rubric_unchanged=True)
        app.ev.write(holdpath,result);app.ev.write(run/'monitor_state.json',result)
        print('Daily quota hold: completed answers and reviews preserved; no automatic quota loop.',flush=True)
        raise SystemExit(75)
    finally:urllib.request.build_opener=REAL_BUILD

if __name__=='__main__':main()
