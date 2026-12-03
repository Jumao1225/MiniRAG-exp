"""Offline wiring demo. These synthetic scores are not benchmark results."""
from cli import demo_inputs
from core import prepare, capture, load_run, records, write_json
from events import capture_events
from experiment import freeze_queries, capture_candidates, compare


async def run_demo(name):
    chunks, responses = demo_inputs()
    phrase = 'Project Sun kickoff on January 1, 2026'
    chunks['chunk-demo-0']['content'] = 'Time: 20260101_10:00\nALICE: '+phrase+' involving BOB.'
    responses['chunk-demo-0'] = [s.replace('lunch invitation', phrase) for s in responses['chunk-demo-0']]
    chunks['chunk-demo-3'] = {'content': 'Time: 20260102_10:00\nBOB: '+phrase+' involved ALICE.',
                            'full_doc_id': 'doc-demo-3', 'tokens': 30, 'chunk_order_index': 0}
    responses['chunk-demo-3'] = list(responses['chunk-demo-0'])
    run = prepare(name, chunks, 'synthetic-abc-wiring-demo', 'offline-fixture')
    await capture(name, responses)
    run, manifest, frozen = load_run(name)
    packs, _ = records(run, manifest, frozen)
    event_responses = {}
    for cid, pack in packs.items():
        anchored = cid in ['chunk-demo-0','chunk-demo-3']
        event_responses[cid] = {'events': [{'label': 'Project Sun kickoff' if anchored else pack['relations'][0]['keywords'],
            'relation_record_ids': [pack['relations'][0]['record_id']],
            'identity_anchor': 'Project Sun kickoff' if anchored else None,
            'event_time': 'January 1, 2026' if anchored else None,
            'evidence_span': frozen[cid]['content'].split('\n',1)[1]}]}
    await capture_events(name, responses=event_responses)
    fixture = run / 'synthetic_queries.json'
    write_json(fixture, [
        {'id':'0','question':'Did ALICE and BOB participate in Project Sun kickoff?', 'answer':'Yes',
         'type':'Multi','evidence':'20260101_10:00<and>20260102_10:00'},
        {'id':'1','question':'Was ALICE involved in a payment?', 'answer':'Yes',
         'type':'Single','evidence':'20260301_10:00'},
        {'id':'2','question':'What unknown fact is unavailable?', 'answer':'Insufficient information',
         'type':'Null','evidence':'N/A'}])
    freeze_queries(name, fixture)
    await capture_candidates(name, lexical=True, top_k=2)
    metrics = await compare(name, final_chunks=2, context_budget=200)
    return {'run_directory': str(run), 'scope': 'synthetic offline wiring only; not method effectiveness',
            'metrics': {g: {k:v for k,v in m.items() if k in ['scored_count','average_recall','all_evidence_success_rate','retrieval_errors']} for g,m in metrics.items()}}
