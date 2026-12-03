"""Offline only: materialize and verify cached review receipts, never dispatch."""
import json
import sys
sys.dont_write_bytecode=True
import run_event_binding_acc as app


def main():
    run=app.DEFAULT_RUN
    app.protocol(run)
    app.runner.protocol=app.protocol
    app.indexed.install_decoder()
    app.ev.prepare_review(run)
    app.bind(run,'review_plan.json')
    app.reuse_reviews(run,['review_plan.json'])
    result=app.summarize(run)
    parent=app.ev.read(app.PARENT/'evaluation_summary.json')
    old={r['query_id']:r['rating']['rating'] for r in parent['rows'] if r['method']=='Hybrid'}
    current={r['query_id']:r['rating']['rating'] for r in result['rows'] if r['method']=='Hybrid' and r['rating']}
    if current!=old:raise ValueError('Cached baseline did not reproduce exactly')
    app.publish(run,result)
    value=dict(status='READY_AWAITING_EXPLICIT_EXTERNAL_API_AUTHORIZATION',
        baseline_valid_answers_and_resolved_ratings=637,
        candidate_reused_answers_and_resolved_ratings=result['groups']['all']['EventBinding']['resolved'],
        candidate_pending_generation=39,new_generation_requests_sent=0,new_review_requests_sent=0,
        final_scores=None,reason='Automatic approval review rejected external data transmission; no workaround attempted.',
        approval_needed='Explicit authorization for39 context-bearing generation requests plus78 initial source-bearing reviews and bounded arbitration/format recovery at the existing configured endpoint; prices unknown.',
        created_at=app.now())
    app.ev.write(run/'offline_readiness.json',value)
    app.state(run,'awaiting_external_api_authorization',**value)
    print(json.dumps(value,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
