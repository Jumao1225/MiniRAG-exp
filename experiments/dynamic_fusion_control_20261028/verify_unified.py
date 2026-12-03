"""Independent process checks frozen spans, budgets and selected memberships."""
import hashlib,json,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.dont_write_bytecode=True;sys.path.insert(0,str(LI))
from local_stage1 import tokenizer_and_prompt
from grounded_turn_graph import align_chunk,cover
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    out=BASE/'runs/unifiedv1'
    for key,root in [('input_seal.json',ROOT),('protocol_seal.json',ROOT),('selection_seal.json',out)]:
        seal=read(out/key);hashes=seal.get('input_sha256',seal.get('code_sha256',seal.get('files_sha256')))
        for p,h in hashes.items():assert sha(root/p)==h,p
    docs=read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json');chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    encoder,prompt=tokenizer_and_prompt();files=list((out/'contexts').glob('*.json'));assert len(files)==637
    counts={'DirectOnly':0,'ReplyOnly':0,'Unified':0}
    for file in files:
        row=read(file);trace=read(out/'traces'/file.name);b=row['methods']['B'];ids=b['selected_chunk_ids']
        assert row['methods']['Unified']==row['methods']['FlatUnified']
        for method,value in row['methods'].items():
            text=value['context'];actual=len(encoder.encode(prompt.format(context_data=text,response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(row['question'],disallowed_special=()))
            assert actual==value['prompt_tokens']<=row['budget']
            assert text.split('-----Sources-----',1)[1]==b['context'].split('-----Sources-----',1)[1]
        for method,result in trace.items():
            assert result['context']==row['methods'][method]['context'];used=set()
            for group in result['selected']:
                assert group['answer_turn_id'] not in used;used.add(group['answer_turn_id']);counts[method]+=1
                for member in group['members']:
                    doc=docs[member['doc_id']]['content'];assert doc[member['start']:member['end']]==member['quote']
                    assert set(member['required_chunks'])<=set(ids)
                    spans=[]
                    for cid in member['required_chunks']:
                        for s in align_chunk(cid,chunks[cid],doc)['segments']:spans.append(dict(start=s['doc_start'],end=s['doc_end'],chunk_id=cid))
                    assert cover(spans,member['header_start'],max(member['end'],member['header_end'])) is not None
                assert len(result['selected'])<=3
    result=dict(status='PASS_ALL637_FROZEN_SOURCE_AND_BUDGET_CHECKS',queries=637,selected_units=counts,semantic_gold_audit=False,new_ACC=None)
    (out/'independent_verification.json').write_text(json.dumps(result,indent=2)+'\n','utf-8');print(result)

if __name__=='__main__':main()
