"""Audit source-bound event observations and ambiguous temporal joins.

Runs after selection is sealed. No QA Gold, answers, scores or model calls.
Temporal results are conditional on limited event compatibility, never new ACC.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import itertools
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,FROZEN,read,write,sha
from event_binding_selector import SourceGraph,query_slots


def temporal_range(left,right,relation):
    """All possible source timestamp pairs; never force the question to be true."""
    if not left or not right:
        return dict(state='MISSING_COMPATIBLE_OBSERVATION',possible_relation_values=[])
    if any(x is None for x in left+right):
        return dict(state='UNKNOWN_SOURCE_TIME',possible_relation_values=[])
    a0,a1=min(left),max(left); b0,b1=min(right),max(right)
    if relation=='before':
        all_true=a1<b0; all_false=a0>=b1
    elif relation=='after':
        all_true=a0>b1; all_false=a1<=b0
    else:
        return dict(state='INTERVAL_REQUIRES_EVENT_TIME_AND_INSTANCE',possible_relation_values=[])
    values=[True] if all_true else [False] if all_false else [False,True]
    return dict(state='AMBIGUOUS_EVENT_INSTANCES' if len(values)>1 else 'UNIFORM_COMPATIBLE_MESSAGE_ORDER',
        possible_relation_values=values,left_source_time_range=[a0,a1],right_source_time_range=[b0,b1])


def compatible_records(graph,slot,pool):
    ids=set()
    for word in slot['object_terms']:
        ids.update(graph.postings.get(word,()))
    rows=[]
    speech_target=bool(__import__('re').search(r'\b(?:message|send|sent|tell|told|ask|asked|asking|discuss|discussion|recommend|announcement|reminder|thank|confirm)\b',slot['text'],__import__('re').I))
    for index in sorted(ids):
        row=graph.records[index]
        if row['chunk_id'] not in pool or not graph.check(slot,row)['eligible']:
            continue
        # A date explicitly qualifying a message is checked against source day.
        # Literal event dates cannot silently become message dates.
        if slot['dates'] and speech_target and row['message_day'] not in slot['dates']:
            continue
        rows.append(row)
    unique={r['event_observation_id']:r for r in rows}
    return list(unique.values()),speech_target


def main(name,out_name):
    out=BASE/name
    seal=read(out/'selection_seal.json')
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    if not out_name.replace('_','').isalnum():
        raise ValueError('Unsafe audit output name')
    target=out/out_name
    target.mkdir(exist_ok=False)
    chunks=read(CACHE/'kv_store_text_chunks.json'); docs=read(CACHE/'kv_store_full_docs.json')
    graph=SourceGraph(chunks,docs)
    saved_graph=read(out/'source_record_graph.json')
    assert len(graph.records)==len(saved_graph['records'])
    groups=defaultdict(list)
    relative=0
    for row in saved_graph['records']:
        assert chunks[row['chunk_id']]['content'][row['start']:row['end']]==row['quote']
        assert row['start']<=row['action_anchor_start']<row['action_anchor_end']<=row['end']
        if row['parent_doc_span']:
            a,b=row['parent_doc_span']; assert docs[row['doc_id']]['content'][a:b]==row['quote']
        groups[row['event_observation_id']].append(row)
        if row['event_time']:
            assert row['action_family']=='receive' and row['status_hint']=='completed'
            relative+=1
    for event,rows in groups.items():
        assert len({r['doc_id'] for r in rows})==1,'Cross-document event merge detected'
        assert len({r['quote'] for r in rows})==1 and len({r['action_family'] for r in rows})==1
    queries=read(FROZEN/'queries.json'); summaries=[]
    for public in queries:
        qid=str(public['id']); ctx=read(out/'contexts'/f'{qid}.json')
        parsed=graph.enrich_slots(query_slots(public['question']))
        pool=set(ctx['candidate_chunk_ids']); items=[]; speech=[]
        for slot in parsed['slots']:
            rows,is_speech=compatible_records(graph,slot,pool)
            items.append(rows);speech.append(is_speech)
        trace=read(out/'traces'/f'{qid}.json')['G2']; chosen=trace['chosen_group']
        if len(items)==2:
            relation=temporal_range([r['source_timestamp'] for r in items[0]],
                                    [r['source_timestamp'] for r in items[1]],parsed['relation'])
        else:
            relation=dict(state='NOT_A_TWO_EVENT_TEMPORAL_QUERY',possible_relation_values=[])
        context_relations={}
        for method,method_context in ctx['methods'].items():
            selected_ids=set(method_context['selected_chunk_ids'])
            if len(items)==2:
                context_relations[method]=temporal_range(
                    [r['source_timestamp'] for r in items[0] if r['chunk_id'] in selected_ids],
                    [r['source_timestamp'] for r in items[1] if r['chunk_id'] in selected_ids],parsed['relation'])
            else:
                context_relations[method]=dict(state='NOT_A_TWO_EVENT_TEMPORAL_QUERY',possible_relation_values=[])
        unknown=[]
        if not all(speech) and len(items)==2:
            unknown.append('Underlying event time must not be replaced by source timestamp.')
        if any(not s['subject_surface_candidates'] for s in parsed['slots']):
            unknown.append('At least one query actor/role is unknown.')
        if any(s['subject_binding'].startswith('pronoun') for s in parsed['slots']):
            unknown.append('Pronoun binding is a syntactic candidate, not independently verified identity.')
        if any(len(r)>1 for r in items):
            unknown.append('More than one compatible source event instance remains.')
        unknown.append('Predicate/object entailment is only checked by limited rules.')
        selected_order=None
        if chosen and len(chosen['witnesses'])==2:
            ws=chosen['witnesses']
            selected_order=temporal_range([ws[0].get('source_timestamp')],[ws[1].get('source_timestamp')],parsed['relation'])
        summary=dict(qid=qid,type=public['type'],question=public['question'],relation=relation,
            relation_scope='complete_frozen_candidate_pool_not_reader_context',context_relations=context_relations,
            compatible_instance_counts=[len(r) for r in items],requested_relation=parsed['relation'],
            chosen_pair_message_order=selected_order,unknown_conditions=unknown,
            verified_task_answer=None,semantic_fully_supported=None)
        packet={**summary,'slots':parsed['slots'],
            'candidate_observations':[[{k:v for k,v in row.items() if k!='counter'} for row in rows] for rows in items],
            'interpretation':'Conditional source-message chronology only; not an answer or proof-validity gold label.'}
        write(target/'packets'/f'{qid}.json',packet)
        summaries.append(summary)
    # Recheck the exact four old mismatches with the new general rules. The IDs
    # are auditor sampling, never inputs to the selector.
    checks=[]
    for qid,slot_index in [('0',0),('55',0),('38',0),('10',1)]:
        old=read(BASE/'constraints_v1/traces'/f'{qid}.json')['G2']['chosen_group']['witnesses'][slot_index]
        public=next(q for q in queries if str(q['id'])==qid)
        slot=graph.enrich_slots(query_slots(public['question']))['slots'][slot_index]
        matching=[r for r in graph.records if r['chunk_id']==old['chunk_id'] and r['start']>=old['start'] and r['end']<=old['end']]
        decisions=[graph.check(slot,row) for row in matching]
        assert decisions and not any(d['eligible'] for d in decisions),(qid,'old false witness remains eligible')
        checks.append(dict(qid=qid,slot=slot_index,old_witness_chunk=old['chunk_id'],
            old_quote=old['quote'],rejected_by_v2=True,
            reasons=dict(Counter(reason for d in decisions for reason in d['failed_checks']))))
    summary=dict(status='PASS_STRUCTURAL_BINDING_AND_CONDITIONAL_CHAIN_AUDIT',questions=637,
        source_event_observations=len(graph.records),distinct_event_observations=len(groups),
        duplicate_same_source_observations=len(graph.records)-len(groups),
        cross_document_event_merges=0,exact_source_spans_and_action_anchors_verified=True,
        explicit_relative_receipt_dates=relative,
        old_mismatch_witnesses_rejected=len(checks),old_mismatch_checks=checks,
        chain_states=dict(Counter(s['relation']['state'] for s in summaries)),
        chain_scope='complete_frozen_candidate_pool; use context_chain_states for actual retrieved context',
        context_chain_states={m:dict(Counter(s['context_relations'][m]['state'] for s in summaries)) for m in ['G0','G1','G2']},
        instance_ambiguity_qids=[s['qid'] for s in summaries if s['relation']['state']=='AMBIGUOUS_EVENT_INSTANCES'],
        no_gold_answers_or_scores_read=True,new_ACC=None,new_fully_supported_rate=None,
        network_calls=0,model_forward_passes=0,rows=summaries,
        warning='Uniform source-message order is conditional on compatibility rules, not independently confirmed event identity or task correctness.')
    write(target/'summary.json',summary)
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    print(__import__('json').dumps({k:v for k,v in summary.items() if k not in ('rows','old_mismatch_checks')},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--out-name',required=True)
    args=p.parse_args()
    main(args.run,args.out_name)
