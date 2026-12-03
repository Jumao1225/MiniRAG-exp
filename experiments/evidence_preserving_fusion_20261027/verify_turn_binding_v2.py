"""Fresh-process structural verification of the frozen source-bound views."""
from __future__ import annotations
import csv,hashlib,io,json,sys
from pathlib import Path
sys.dont_write_bytecode=True
from grounded_turn_graph import key
from local_stage1 import ROOT,BASE,CACHE,read,write,sha,tokenizer_and_prompt

RUN=BASE/'turn_binding_v2'


def interval_covered(alignment,allowed,start,end):
    intervals=sorted((s['doc_start'],s['doc_end']) for cid in allowed for s in alignment[cid]['segments'])
    position=start
    for left,right in intervals:
        if left>position:break
        if right>position:position=right
        if position>=end:return True
    return position>=end


def main():
    frozen=read(RUN/'frozen_protocol.json');seal=read(RUN/'selection_seal.json');manifest=read(RUN/'selection_input_manifest.json')
    assert all(sha(ROOT/p)==h for p,h in frozen['code_sha256'].items())
    assert all(sha(ROOT/p)==h for p,h in manifest['input_sha256'].items())
    assert all(sha(RUN/p)==h for p,h in seal['files_sha256'].items())
    assert manifest['forbidden_reads']==0
    docs=read(CACHE/'kv_store_full_docs.json');chunks=read(CACHE/'kv_store_text_chunks.json');g=read(RUN/'source_graph.json')
    turns=g['turns'];clauses=g['clauses'];align=g['alignments']
    nodes=set(docs)|set(chunks)|set(turns)|set(clauses)|{'surface:'+key(s) for s in g['speaker_inventory']}
    assert all(a in nodes and b in nodes for a,b,_ in g['edges'])
    for t in turns.values():
        source=docs[t['doc_id']]['content']
        assert source[t['start']:t['end']]==t['raw_quote']
        assert source[t['body_start']:t['body_end']]==t['body']
        if t['speaker_status']=='ambiguous':assert t['speaker'] is None and t['speaker_key'] is None
    for c in clauses.values():assert docs[c['doc_id']]['content'][c['start']:c['end']]==c['raw_quote']
    for cid,a in align.items():
        for span in a['segments']:
            assert docs[a['doc_id']]['content'][span['doc_start']:span['doc_end']]==chunks[cid]['content'][span['chunk_start']:span['chunk_end']]
    encoder,prompt=tokenizer_and_prompt();seen=set();binding_count=0
    for path in sorted((RUN/'contexts').glob('*.json')):
        row=read(path);qid=row['qid'];seen.add(qid);trace=read(RUN/'traces'/(qid+'.json'));base=row['methods']['B']
        old_trace=read(BASE/'turn_binding_v1_2/traces'/(qid+'.json'))
        assert [(r['clause_id'],r['score']) for r in trace['ranked_records']]==[(r['clause_id'],r['score']) for r in old_trace['ranked_records']]
        for r in trace['ranked_records']:
            assert r['ranking_score_basis']=='frozen_v1.2_fragment'
            assert docs[r['doc_id']]['content'][r['ranking_fragment_start']:r['ranking_fragment_end']]==r['ranking_fragment_quote']
        assert row['methods']['FlatBinding']==row['methods']['GraphBinding']
        for value in row['methods'].values():
            assert value['selected_chunk_ids']==base['selected_chunk_ids']
            assert value['context'].split('-----Sources-----',1)[1]==base['context'].split('-----Sources-----',1)[1]
            token_count=len(encoder.encode(prompt.format(context_data=value['context'],response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(row['question'],disallowed_special=()))
            assert token_count==value['prompt_tokens'] and token_count<=row['budget']
        record=base['context'].split('-----Sources-----',1)[1].split('```csv',1)[1].split('```',1)[0].strip()
        sources=list(csv.DictReader(io.StringIO(record,newline='')))
        for i,(source,cid) in enumerate(zip(sources,base['selected_chunk_ids'])):
            assert source['id']==str(i) and source['content']==chunks[cid]['content']
        assert len(sources)==len(base['selected_chunk_ids'])<=30
        for r in trace['chosen_records']:
            binding_count+=1;t=turns[r['turn_id']];text=docs[r['doc_id']]['content']
            assert text[r['start']:r['end']]==r['quote']
            assert t['speaker']==r['speaker'] and t['speaker_status']=='confirmed_raw_header'
            assert r['event_time'] is None and r['event_state']=='unknown'
            assert set(r['required_chunk_ids'])<=set(base['selected_chunk_ids'])
            assert all(align[cid]['doc_id']==r['doc_id'] for cid in r['required_chunk_ids'])
            assert interval_covered(align,r['required_chunk_ids'],r['header_start'],r['end'])
            if r['adjacent_question_turn_id']:
                previous=turns[r['adjacent_question_turn_id']]
                assert previous['doc_id']==r['doc_id'] and previous['end']<=t['start']
                assert r['adjacent_speaker']==previous['speaker']
                assert r['adjacent_header_witness']==text[previous['start']:previous['header_end']].strip()
                assert interval_covered(align,r['required_chunk_ids'],previous['start'],r['end'])
    assert len(seen)==637
    result=dict(status='PASS_FROZEN_BINDING_ARTIFACTS_NOT_SEMANTIC_TRUTH',queries=637,
        nodes=len(nodes),edges=len(g['edges']),turns=len(turns),clauses=len(clauses),bindings_checked=binding_count,
        all_original_chunks_and_sources_preserved=True,all_budgets_valid=True,
        literal_spans_and_header_fields_valid=True,graph_flat_inputs_equal=True,
        original_inputs_unchanged=True,forbidden_selection_reads=0,
        semantic_event_identity_verified=False,new_ACC=None,network_calls=0,
        verifier_sha256=sha(Path(__file__)))
    write(RUN/'independent_verification.json',result);print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
