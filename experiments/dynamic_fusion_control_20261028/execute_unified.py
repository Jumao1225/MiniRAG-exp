"""Bounded transport/length recovery adapter; no frozen payload edits."""
import copy,json,os,sys
from pathlib import Path
sys.dont_write_bytecode=True
import unified_acc as study
app=study.app
sys.path.insert(0,str(study.LI))
from recover_source_scope_reviews import dispatch_bounded


def initial_length_recovery(run):
    path=run/'review_repair_index.json'
    if not path.exists():return
    index=app.ev.read(path);changes=[]
    for original,history in index.items():
        if not history or not history[-1].get('prospective_initial'):continue
        previous=history[-1]
        if (run/previous['response_subdir']/(previous['payload_sha256']+'.json')).exists():continue
        receipt=run/'attempts/indexed_initial_plan'/(previous['payload_sha256']+'.json')
        if not receipt.exists():continue
        record=app.ev.read(receipt)
        if record.get('status')!='failed' or record.get('finish_reason')!='length':continue
        payload=copy.deepcopy(previous['payload']);assert payload['max_tokens']==8192;payload['max_tokens']=16384
        next_job=dict(case_id=previous['case_id'],reviewer=previous['reviewer'],kind='indexed_review_'+previous['reviewer'],
            response_subdir='indexed_reviews',rating_format='indexed-source-lines-v1',original_payload_sha256=original,
            indexed_recovery_round=2,payload=payload,payload_sha256=app.ev.digest(payload))
        history.append(next_job);changes.append(dict(original=original,old=previous['payload_sha256'],new=next_job['payload_sha256'],only_output_cap_changed=True))
    if changes:
        app.ev.write(path,index)
        app.ev.freeze(run/'protocol_history'/('initial_length_'+app.ev.digest(changes)+'.json'),dict(changes=changes))


def configure(use_cache=True):
    study.configure(use_cache)
    original=app.indexed.prepare
    def prepare(run):initial_length_recovery(run);return original(run)
    app.indexed.prepare=prepare
    def dispatch(run,name):
        if name=='generation_plan.json':
            # Same output cap on every arm. Persistent failures remain unresolved.
            return original_dispatch(run,name)
        return dispatch_bounded(run,name,total_cap=2 if name=='validation_repair_plan.json' else 9)
    original_dispatch=app.dispatch;app.dispatch=dispatch


def main():
    run=study.OUT;run.mkdir(parents=True,exist_ok=True)
    marker=run/'execution_guard.json'
    if marker.exists():
        old=app.ev.read(marker)
        try:
            proc=app.psutil.Process(old['pid'])
            if abs(proc.create_time()-old['create_time'])<.01:raise RuntimeError('Unified worker already active; duplicate launch refused')
        except app.psutil.NoSuchProcess:pass
        marker.unlink()
    fd=os.open(marker,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(dict(pid=os.getpid(),create_time=app.psutil.Process().create_time()),f)
    try:
        configure()
        protected={str(Path(__file__).relative_to(study.ROOT)):app.runner.sha(Path(__file__)),
            str((study.LI/'recover_source_scope_reviews.py').relative_to(study.ROOT)):app.runner.sha(study.LI/'recover_source_scope_reviews.py')}
        for name in ['kv_store_full_docs.json','kv_store_text_chunks.json']:
            p=study.ROOT/'LiHua-World-bge-m3'/name;protected[str(p.relative_to(study.ROOT))]=app.runner.sha(p)
        p=study.ROOT/'experiments/motivation_audit/support_mapping.json';protected[str(p.relative_to(study.ROOT))]=app.runner.sha(p)
        app.ev.freeze(run/'execution_protocol.json',dict(protected_inputs=protected,
            initial_truncated_review='same messages, output cap8192 to16384 only after definite length; counts as indexed attempt2',
            transport='bounded legacy dispatch, total cap9 per review payload and2 per validation payload',
            generation='unchanged cap4096 every arm; no fabricated truncated answers'))
        old_protocol=app.runner.protocol
        def check(run):
            result=old_protocol(run)
            for name,h in app.ev.read(run/'execution_protocol.json')['protected_inputs'].items():
                if app.runner.sha(study.ROOT/name)!=h:raise RuntimeError('Frozen runtime input changed: '+name)
            return result
        # trial.main reassigns runner.protocol through configure; keep app.protocol
        # wrapped so every subsequent configure installs this same check.
        app.protocol=check;app.runner.protocol=check
        study.trial.main()
    finally:
        if marker.exists() and app.ev.read(marker).get('pid')==os.getpid():marker.unlink()


if __name__=='__main__':main()
