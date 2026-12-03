"""Read-only request audit, valid for partial and complete runs."""
from collections import Counter
import run_generation as g

def main():
    plan=g.read(g.PLAN); jobs={j['payload_sha256']:j for j in plan['jobs']}
    attempts=[g.read(p) for p in sorted((g.RUN/'attempts').glob('*.json'))]
    responses=[g.read(p) for p in sorted((g.RUN/'responses').glob('*.json'))]
    for r in attempts+responses:
        d=r['payload_sha256']; assert d in jobs
        assert r['payload']==jobs[d]['payload'] and g.vh(r['payload'])==d
    returned={r['payload_sha256'] for r in responses}
    attempted={r['payload_sha256'] for r in attempts}
    assert len(returned)==len(responses)
    failures=[dict(payload_sha256=r['payload_sha256'],attempt_number=r['attempt_number'],
        query_id=jobs[r['payload_sha256']]['query_id'],method=jobs[r['payload_sha256']]['method'],
        error=r.get('error'),status=r['status'],http_status=r.get('http_status'))
        for r in attempts if r['status']!='returned']
    new=[r for r in responses if r['h3_origin']=='new_request']
    status=dict(plan_sha256=g.sha(g.PLAN),logical_jobs=len(plan['jobs']),unique_jobs=len(jobs),
        unique_responses=len(responses),new_successes=len(new),reused=len(responses)-len(new),
        physical_attempts=len(attempts),attempt_status=dict(Counter(r['status'] for r in attempts)),
        never_attempted=sorted(set(jobs)-returned-attempted),historical_failures=failures,
        unresolved_failures=[r for r in failures if r['payload_sha256'] not in returned],
        missing_unique_responses=sorted(set(jobs)-returned),
        new_returned_usage={k:sum((r.get('usage') or {}).get(k,0) or 0 for r in new)
            for k in ['prompt_tokens','completion_tokens','total_tokens']},
        duplicate_attempt_payloads={d:n for d,n in Counter(r['payload_sha256'] for r in attempts).items() if n>1},
        note='Failed/timeout requests may have been processed remotely; returned usage excludes unknown failed-call usage.')
    g.write(g.RUN/'execution_audit.json',status)
    print({k:v for k,v in status.items() if k not in ['never_attempted','missing_unique_responses','unresolved_failures','historical_failures','duplicate_attempt_payloads']})

if __name__=='__main__': main()
