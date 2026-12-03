"""Offline all637 binding-view materialization; labels and network are forbidden."""
from __future__ import annotations
import csv,io,json,os,socket,sys,time
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,read,write,sha,tokenizer_and_prompt,digest
from grounded_turn_graph_v2 import TurnGraph,POLICY,STAMP,cover

OUT=BASE/'turn_binding_v2'
METHODS=('B','SourceOnly','FlatBinding','GraphBinding')


def binding_view(records,ids,graph):
    table=[['binding_id','speaker_surface','literal_header_witness','source_ids','raw_quote','adjacent_speaker','adjacent_speaker_status','adjacent_literal_header','adjacent_question_quote','message_time','event_time','event_state']]
    for r in records:
        document=graph.docs[r['doc_id']]['content']
        table.append([r['clause_id'],r['speaker'],document[r['header_start']:r['header_end']].strip(),
            ';'.join(str(ids.index(c)) for c in r['required_chunk_ids']),r['quote'],r['adjacent_speaker'] or 'unknown',r['adjacent_speaker_status'] or 'not_used',r['adjacent_header_witness'] or '',r['adjacent_question_quote'] or '',r['utterance_time'] or 'unknown','unknown','unknown'])
    stream=io.StringIO();csv.writer(stream).writerows(table)
    return ('-----GroundedBindings-----\nRaw source quotations. Adjacent turns are not confirmed event identity; message times are not event occurrence times.\n```csv\n'+stream.getvalue()+'\n```\n')


def main():
    OUT.mkdir(exist_ok=False);started=time.perf_counter();inputs={}
    def offline(*a,**kw):raise RuntimeError('Turn binding is an offline-only experiment')
    socket.socket.connect=offline;socket.create_connection=offline
    forbidden=('/qa/','support_mapping','/responses/','/reviews/','evaluation_summary','private_review','native_','final_comparison','predictions','residual_audit')
    def public(path):
        rel=Path(path).relative_to(ROOT).as_posix()
        assert not any(x in '/'+rel for x in forbidden),rel
        inputs[rel]=sha(path);return read(path)
    code=[Path(__file__),BASE/'grounded_turn_graph.py',BASE/'local_stage1.py',BASE/'TURN_BINDING_PROTOCOL_V2.md',BASE/'test_grounded_turn_graph.py',BASE/'grounded_turn_graph_v1_1.py',BASE/'test_grounded_turn_graph_v1_1.py',BASE/'grounded_turn_graph_v1_2.py',BASE/'test_grounded_turn_graph_v1_2.py',BASE/'grounded_turn_graph_v2.py',BASE/'test_grounded_turn_graph_v2.py',ROOT/'minirag/prompt.py']
    write(OUT/'frozen_protocol.json',dict(policy=POLICY,methods=METHODS,post_hoc_development=True,
        stage='source_bound_view_not_full_semantic_event_graph',code_sha256={str(p.relative_to(ROOT)):sha(p) for p in code}))
    docs=public(CACHE/'kv_store_full_docs.json');chunks=public(CACHE/'kv_store_text_chunks.json')
    queries=public(BASE/'typed_join_acc_v1/queries.json');assert len(queries)==637
    scores66=public(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
    index_start=time.perf_counter();graph=TurnGraph(docs,chunks);index_seconds=time.perf_counter()-index_start
    write(OUT/'source_graph.json',graph.export())
    encoder,prompt=tokenizer_and_prompt();rows=[];timings=Counter();states=Counter()
    write(OUT/'monitor_state.json',dict(pid=os.getpid(),stage='selecting',completed=0))
    for number,q in enumerate(queries,1):
        saved=public(BASE/'source_scope_v1/contexts'/(q['id']+'.json'));baseline=saved['methods']['StrictScope'];ids=baseline['selected_chunk_ids']
        count=lambda context:len(encoder.encode(prompt.format(context_data=context,response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q['question'],disallowed_special=()))
        assert count(baseline['context'])==baseline['prompt_tokens'] and baseline['prompt_tokens']<=saved['budget']
        scorefile=ROOT/'experiments/full_lihua_acc_20261021/runs/full637_v2/ce_scores'/(q['id']+'.json')
        if scorefile.exists():scores=public(scorefile)['scores']
        else:scores=scores66[q['id']]['tinybert']
        retrieved={};constraint=None
        for mode in ['scan','flat_index','graph']:
            t=time.perf_counter();records,constraint=graph.retrieve(q['question'],ids,scores,mode);timings[mode]+=time.perf_counter()-t
            retrieved[mode]=records
        assert retrieved['scan']==retrieved['flat_index']==retrieved['graph'],'Access methods disagree'
        sources='-----Sources-----'+baseline['context'].split('-----Sources-----',1)[1]
        methods={'B':dict(baseline),'SourceOnly':dict(selected_chunk_ids=list(ids),context=sources,context_sha256=digest(sources),prompt_tokens=count(sources))}
        chosen=[];context=baseline['context'];reason=constraint['reason'];attempts=[]
        records=retrieved['graph']
        for n in range(len(records),0,-1):
            proposal=binding_view(records[:n],ids,graph)+sources;tokens=count(proposal)
            attempts.append(dict(binding_records=n,prompt_tokens=tokens,within_budget=tokens<=saved['budget']))
            if tokens<=saved['budget']:
                chosen=records[:n];context=proposal;reason='grounded_view_fits_original_budget';break
        if records and not chosen:reason='binding_view_exceeds_budget_keep_original'
        for method in ['FlatBinding','GraphBinding']:
            methods[method]=dict(selected_chunk_ids=list(ids),context=context,context_sha256=digest(context),prompt_tokens=count(context))
        assert methods['FlatBinding']==methods['GraphBinding']
        for method,value in methods.items():
            assert value['prompt_tokens']<=saved['budget'] and len(ids)<=30
            assert value['context'].split('-----Sources-----',1)[1]==baseline['context'].split('-----Sources-----',1)[1]
        for record in chosen:
            doc=docs[record['doc_id']]['content'];assert doc[record['start']:record['end']]==record['quote']
            assert record['speaker_status']=='confirmed_raw_header' and set(record['required_chunk_ids'])<=set(ids)
            spans=[s for s in graph.doc_segments[record['doc_id']] if s['chunk_id'] in record['required_chunk_ids']]
            assert cover(spans,record['header_start'],record['end']) is not None
            if record['utterance_time']:
                assert cover(spans,0,STAMP.match(doc).end()) is not None
        trace=dict(query_constraint=constraint,ranked_records=records,chosen_records=chosen,budget_attempts=attempts,reason=reason,
            access_modes_equal=True,selected_chunks_unchanged=True,source_text_unchanged=True,
            prefix_changed=bool(chosen),semantic_objects_verified=False,semantic_events_verified=False)
        write(OUT/'contexts'/(q['id']+'.json'),dict(qid=q['id'],question=q['question'],type=q['type'],budget=saved['budget'],methods=methods))
        write(OUT/'traces'/(q['id']+'.json'),trace)
        rows.append(dict(qid=q['id'],type=q['type'],enabled=constraint['enabled'],changed=bool(chosen),records=len(chosen),reason=reason))
        states[reason]+=1
        if number%100==0:
            write(OUT/'monitor_state.json',dict(pid=os.getpid(),stage='selecting',completed=number));print(f'bound views {number}/637',flush=True)
    assert all(sha(ROOT/p)==h for p,h in inputs.items())
    protocol=read(OUT/'frozen_protocol.json');assert all(sha(ROOT/p)==h for p,h in protocol['code_sha256'].items())
    write(OUT/'selection_input_manifest.json',dict(input_sha256=inputs,forbidden_paths=forbidden,forbidden_reads=0))
    files={str(p.relative_to(OUT)):sha(p) for folder in ['contexts','traces'] for p in sorted((OUT/folder).glob('*.json'))}
    files['source_graph.json']=sha(OUT/'source_graph.json')
    write(OUT/'selection_seal.json',dict(status='SEALED_BEFORE_REFERENCE_INSPECTION',files_sha256=files))
    summary=dict(status='PASS_LOCAL_SELECTION',queries=637,methods=METHODS,changed_questions=sum(r['changed'] for r in rows),
        activated_queries=sum(r['enabled'] for r in rows),bindings_shown=sum(r['records'] for r in rows),reasons=dict(states),
        docs=len(docs),chunks=len(chunks),raw_speaker_surfaces=len(graph.known),speaker_keys=len(graph.speaker_turns),
        turns=len(graph.turns),clauses=len(graph.clauses),edges=len(graph.edges),
        speaker_status=dict(Counter(t['speaker_status'] for t in graph.turns.values())),
        repeated_prefix_turns=sum(t['repeated_prefix'] for t in graph.turns.values()),
        chunk_alignment=dict(Counter(a['status'] for a in graph.alignments.values())),
        index_build_seconds=index_seconds,retrieval_seconds_by_access=dict(timings),
        graph_json_bytes=(OUT/'source_graph.json').stat().st_size,
        all637_access_agreement=True,all637_original_chunk_sets_and_source_text_unchanged=True,
        rows=rows,elapsed_seconds=time.perf_counter()-started,network_calls=0,model_forward_passes=0,new_ACC=None)
    write(OUT/'local_summary.json',summary);write(OUT/'monitor_state.json',dict(stage='completed',completed=637,status='PASS'))
    print({k:v for k,v in summary.items() if k!='rows'},flush=True)


if __name__=='__main__':main()
