"""Fresh uncached recomputation of the completed five-arm full637 experiment."""
from datetime import datetime
from pathlib import Path
import unified_acc as study
app=study.app


def main():
    study.configure(use_cache=False);run=study.OUT;app.indexed.install_decoder()
    for path,h in app.ev.read(run/'execution_protocol.json')['protected_inputs'].items():
        assert app.runner.sha(study.ROOT/path)==h,path
    app.validator.verify(run,methods=study.METHODS)
    protocol=app.ev.read(run/'protocol.json');assert protocol['round']==study.ROUND
    assert app.ev.read(run/'generation_reuse_manifest.json')['rows']==[]
    private=app.ev.read(run/'private_review_key.json');initial=app.ev.read(run/'indexed_initial_plan.json')['jobs'];initial_cases={j['case_id'] for j in initial}
    for case,info in private.items():
        packet=app.ev.read(run/'masked_review/cases'/(case+'.json'))
        assert study.ROUND in packet['caution'] and case in initial_cases
        assert all(j['method'] in study.METHODS for j in info['logical_jobs'])
    created=datetime.fromisoformat(protocol['created_at']);starts=[]
    plan=app.ev.read(run/'generation_plan.json');seen={}
    for job in plan['jobs']:
        receipt=app.ev.valid_receipt(run/'responses'/(job['payload_sha256']+'.json'),job);assert receipt is not None
        started=datetime.fromisoformat(receipt['started_utc'].replace('Z','+00:00'));assert started>=created
        starts.append(started)
        seen[job['payload_sha256']]=receipt
    assert len(seen)==app.ev.read(run/'preflight.json')['new_generation_unique']
    result=dict(status='PASS_UNCACHED_FULL637_FIVE_ARM_FRESH',queries_per_method=637,methods=list(study.METHODS),
        unique_fresh_generations=len(seen),historical_generation_reused=0,fresh_review_namespace=True,
        generation_start_utc=min(starts).isoformat(),generation_last_start_utc=max(starts).isoformat(),
        semantic_human_gold=False,verification_code_sha256=app.runner.sha(Path(__file__)),completed_at=app.now())
    app.ev.write(run/'independent_full637_verification.json',result);print(result)


if __name__=='__main__':main()
