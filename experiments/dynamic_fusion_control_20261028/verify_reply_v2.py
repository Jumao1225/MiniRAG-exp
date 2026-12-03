"""Revalidate all source witnesses and exact budgets in a fresh process."""
import hashlib
import json
from pathlib import Path
import sys
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.dont_write_bytecode=True;sys.path.insert(0,str(LI))
from local_stage1 import tokenizer_and_prompt
from grounded_turn_graph import align_chunk,cover
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    out=BASE/'runs/replyv2';seal=read(out/'selection_seal.json');inputs=read(out/'input_seal.json')
    for p,h in seal['files_sha256'].items():assert sha(out/p)==h,p
    for p,h in inputs['input_sha256'].items():assert sha(ROOT/p)==h,p
    protocol=read(out/'protocol_seal.json')
    for p,h in protocol['code_sha256'].items():assert sha(ROOT/p)==h,p
    cache=ROOT/'LiHua-World-bge-m3';docs=read(cache/'kv_store_full_docs.json');chunks=read(cache/'kv_store_text_chunks.json')
    encoder,prompt=tokenizer_and_prompt();groups=0;unique=set()
    files=list((out/'contexts').glob('*.json'));assert len(files)==637
    for f in files:
        r=read(f);t=read(out/'traces'/f.name);base=read(LI/'source_scope_v1/contexts'/f.name)['methods']['StrictScope']
        qid=r['qid'];unique.add(qid);assert r['methods']['FlatPost']==r['methods']['QueryGraph']
        for name,m in r['methods'].items():
            actual=len(encoder.encode(prompt.format(context_data=m['context'],response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(r['question'],disallowed_special=()))
            assert actual==m['prompt_tokens']<=r['budget']
            assert m['context'].split('-----Sources-----',1)[1]==base['context'].split('-----Sources-----',1)[1]
        for g in t['selected']:
            groups+=1;doc=docs[g['doc_id']]['content'];allowed=base['selected_chunk_ids']
            assert set(g['required_chunks'])<=set(allowed)
            a,z=g['question_span'];c,d=g['reply_span']
            assert doc[a:z]==g['question_quote'] and doc[c:d]==g['reply_quote']
            for anchor in g['topic_witness']['anchors']:
                assert doc[slice(*anchor['span'])]==anchor['quote'] and anchor['literal'].casefold() in anchor['quote'].casefold()
            assert '?' in g['question_quote'] and g['question_speaker']!=g['reply_speaker']
            segments=[]
            for cid in g['required_chunks']:
                for s in align_chunk(cid,chunks[cid],doc)['segments']:segments.append(dict(start=s['doc_start'],end=s['doc_end'],chunk_id=cid))
            assert cover(segments,a,d) is not None
    assert len(unique)==637
    result=dict(status='PASS_ALL637_SOURCE_SPANS_BUDGETS_AND_HASHES',queries=637,groups=groups,semantic_human_audit=False,new_ACC=None)
    (out/'independent_verification.json').write_text(json.dumps(result,indent=2)+'\n','utf-8');print(result)

if __name__=='__main__':main()
