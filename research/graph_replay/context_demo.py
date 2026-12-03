"""Synthetic offline end-to-end context pipeline; never benchmark evidence."""
from core import prepare, capture, load_run, records, write_json
from context_events import capture_context, capture_alignments, build_context_graph, export_pairs
from experiment import freeze_queries, capture_candidates, compare


async def run_demo(name):
    chunks={};responses={}
    for i,(stamp,relative) in enumerate([('20260121_10:00','tomorrow'),('20260122_10:00','tonight'),('20260201_10:00','tonight')]):
        cid=f'chunk-context-demo-{i}'
        chunks[cid]={'content':f'Time: {stamp}\nALICE: Project Sun kickoff {relative} with BOB.',
                     'full_doc_id':f'doc-{i}','chunk_order_index':0}
        responses[cid]=['("entity"<|>"ALICE"<|>"PERSON"<|>"Alice organizes the kickoff.")##'
                        '("entity"<|>"BOB"<|>"PERSON"<|>"Bob attends the kickoff.")##'
                        '("relationship"<|>"ALICE"<|>"BOB"<|>"Alice organizes the kickoff with Bob."<|>"kickoff"<|>1)<|COMPLETE|>',
                        '<|COMPLETE|>']
    run=prepare(name,chunks,'synthetic-context-pipeline','offline-fixture')
    await capture(name,responses)
    _,manifest,frozen=load_run(name);packs,_=records(run,manifest,frozen)
    frames={}
    for cid,pack in packs.items():
        span=chunks[cid]['content'].split('\n',1)[1];rid=pack['relations'][0]['record_id']
        frames[cid]={'events':[{'label':'Project Sun kickoff','kind':'other','relation_record_ids':[rid],
            'participants':[{'entity_name':'"ALICE"','role':'organizer','evidence_span':span},
                            {'entity_name':'"BOB"','role':'participant','evidence_span':span}],
            'identity_anchor':'Project Sun kickoff','time_expression':'tomorrow' if cid.endswith('-0') else 'tonight',
            'time_anchor':'message','coreference_span':None,'evidence_span':span,
            'fact_context':[{'relation_record_id':rid,'subject_role':'organizer','object_role':'participant',
                             'polarity':'planned','evidence_span':span}]}]}
    write_json(run/'synthetic_context_responses.json',frames)
    await capture_context(name,responses=frames)
    await capture_alignments(name)
    graph=await build_context_graph(name)
    path=run/'synthetic_queries.json'
    write_json(path,[{'id':'0','question':'Did ALICE organize Project Sun kickoff with BOB?',
                     'answer':'Yes','type':'Multi','evidence':'20260121_10:00<and>20260122_10:00'},
                    {'id':'1','question':'What unknown information is unavailable?',
                     'answer':'Insufficient information','type':'Null','evidence':'N/A'}])
    freeze_queries(name,path)
    await capture_candidates(name,lexical=True,top_k=2)
    reports=await compare(name,groups=['A','B','C_local','C'],event_backend='context',context_budget=200)
    export_pairs(name,100)
    return {'run_directory':str(run),'scope':'Synthetic offline contract demonstration; no real alignment labels or benchmark effectiveness.',
        'event_clusters':graph['event_clusters'],'multi_source_clusters':graph['multi_source_clusters'],
        'fact_records_preserved':graph['facts'],'groups':{g:{'retrieval_errors':r['retrieval_errors']} for g,r in reports.items()}}
