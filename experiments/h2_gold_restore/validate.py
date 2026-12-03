"""Offline integrity checks; no retrieval or generation requests."""
import csv
import io
import sys
from collections import Counter
import experiment as e

plan=e.read(e.RUN/'plan.json');specs=e.read(e.RUN/'contexts.json')
chunks=e.read(e.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
h1={r['query_id']:r for r in e.read(e.H1/'per_query.json')}
encoder=e.init_tokens()
tokens=lambda s:len(encoder.encode(s,disallowed_special=()))
assert all(e.sha(e.ROOT/p)==v for p,v in plan['input_sha256'].items())
jobs={(j['query_id'],j['arm']):j for j in plan['jobs']}
counts=Counter()
for s in specs:
    qid=s['query_id'];gold=set(s['gold_doc_ids'])
    assert h1[qid]['stages']['effective_last_path_counter']['complete']
    assert s['contexts']['A']==e.load_trace(e.AUDIT/'traces/clean'/f'{qid}.json.gz')['final_context']
    sources={a:list(csv.reader(io.StringIO(s['contexts'][a].split('-----Sources-----\n```csv\n')[1].rsplit('\n```',1)[0])))[1:] for a in 'ABC'}
    assert all(len(sources[a])==30 for a in 'ABC')
    assert all(s['contexts'][a].split('-----Sources-----')[0]==s['contexts']['A'].split('-----Sources-----')[0] for a in 'BC')
    for c in s['B_all_gold_indexed_chunks']:
        assert chunks[c]['full_doc_id'] in gold
        assert any(chunks[c]['content'] in row[1] for row in sources['B'])
    assert set(s['B_all_gold_indexed_chunks'])=={c for c in chunks if chunks[c]['full_doc_id'] in gold}
    for change in s['changes']:
        assert change['gold_text_verbatim']
        assert chunks[change['removed_chunk_id']]['full_doc_id'] not in gold
        for c in change['C_source_stream_ids']:
            assert chunks[c]['full_doc_id'] not in gold
        assert e.stream_from(change['C_source_stream_ids'],chunks).startswith(change['C_verbatim_prefix_text'])
        assert e.stream_from(change['B_non_gold_filler_ids'],chunks).startswith(change['B_non_gold_filler_text'])
        assert all(chunks[c]['full_doc_id'] not in gold for c in change['B_non_gold_filler_ids'])
    assert s['positions_o200k']['B']==s['positions_o200k']['C']
    if s['positions_o200k']['A']==s['positions_o200k']['B']:counts['exact_AB_positions']+=1
    for a in 'ABC':
        j=jobs[qid,a]
        assert j['payload']==e.payload(s['question'],s['contexts'][a],plan['model'])
        assert e.vh(j['payload'])==j['payload_sha256']
        assert sum(tokens(m['content']) for m in j['payload']['messages'])==s['target_prompt_tokens_o200k']
        if '--inputs-only' not in sys.argv:
            r=e.read(e.RUN/'responses'/f'{qid}_{a}.json')
            assert r['status']=='returned' and r['payload']==j['payload']
            counts['responses']+=1
    assert s['evidence']['B']['recall']==1
    assert s['evidence']['A']==s['evidence']['C']
    counts['queries']+=1
if '--inputs-only' in sys.argv:
    print('All 30 input contexts validated:',dict(counts))
    sys.exit(0)
receipts=[e.read(p) for d in ['initial_receipts','attempts'] for p in (e.RUN/d).glob('*.json')]
success=[(r['query_id'],r['arm']) for r in receipts if r['status']=='returned']
assert len(success)==len(set(success))==90
assert len(receipts)==92
failed=[r for r in receipts if r['status']=='failed']
assert len(failed)==2
assert {(r['query_id'],r['arm']) for r in failed}=={('73','B'),('19','A')}
reviews=e.read(e.RUN/'source_based_review.json');assert len(reviews)==90
for r in reviews:
    packet=next(p for p in e.read(e.RUN/'review_packets.json') if p['case_id']==r['case_id'])
    assert e.vh(packet['answer'])==r['answer_sha256'] and packet['payload_sha256']==r['payload_sha256']
result=dict(status='PASS',counts=dict(counts),physical_attempts=92,successful_requests=90,
    unique_successful_requests=90,failed_requests=2,original_inputs_unchanged=True,
    all_gold_indexed_chunks_verbatim_in_B=True,all_prompt_lengths_equal_o200k=True,
    all_BC_replacement_positions_equal_o200k=True,review_payloads_and_answers_bound=True)
e.write(e.RUN/'validation.json',result)
files=sorted(p for p in e.BASE.rglob('*') if p.is_file() and 'preflight-v0' not in str(p) and p.name!='manifest.json' and '__pycache__' not in str(p))
e.write(e.RUN/'manifest.json',dict(files={str(p.relative_to(e.ROOT)):e.sha(p) for p in files},
    protected_input_sha256=plan['input_sha256']))
print(result)
