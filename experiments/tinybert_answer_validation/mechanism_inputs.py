"""Deterministic evidence-identity/truncation ledger, not semantic Gold chains."""
from collections import Counter
from pathlib import Path
import re
import os
import qa_experiment as q

def main():
    run=q.RUN;root=q.ROOT
    cohorts=q.read(run/'cohorts.json');cards={r['query_id']:r for r in q.read(root/'experiments/research_direction/question_evidence_cards.json')}
    evalrows=q.read(root/'experiments/research_direction/mechanism_validation/runs/v1/evaluated.json')
    tiny={r['query_id']:r for r in evalrows if r['family']=='ranking' and r['method']=='TinyBERT' and r['budget']=='original'}
    ranks=q.read(root/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
    chunks=q.read(root/'LiHua-World-bge-m3/kv_store_text_chunks.json');docs=q.read(root/'LiHua-World-bge-m3/kv_store_full_docs.json')
    contexts=q.read(run/'contexts.json');out=[]
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from transformers import AutoTokenizer
    modelpath=Path.home()/'.cache/huggingface/hub/models--cross-encoder--ms-marco-TinyBERT-L-2-v2/snapshots/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc'
    tok=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False)
    for qid in sorted(tiny,key=int):
        inp=q.read(root/f'experiments/h3_selectors/runs/v1/inputs/{qid}.json');r=tiny[qid];card=cards[qid]
        pool=[v['chunk_id'] for v in inp['global_rank']];tie={c:i for i,c in enumerate(pool)}
        order=sorted(pool,key=lambda c:(-ranks[qid]['tinybert'][c],tie[c]));ordinal={c:i+1 for i,c in enumerate(order)}
        old_ctx=inp['prefix']+'\n'+'\n'.join(chunks[c]['content'] for c in inp['original_ids'])
        # Compare decoded text in both arms. CSV escaping doubles literal quotes;
        # searching encoded CSV against raw source sentences gives false misses.
        new_ctx=inp['prefix']+'\n'+'\n'.join(chunks[c]['content'] for c in r['selected_chunk_ids'])
        refs=[]
        for e in card['reference_sources']:
            d=e['doc_id'];assert docs[d]['content']==e['full_source']
            cc=[c for c in pool if chunks[c]['full_doc_id']==d];sentence=e['first_utterance'];target_ids=tok(sentence,add_special_tokens=False)['input_ids'];witnesses=[]
            for c in cc:
                ids=tok(inp['question'],chunks[c]['content'],max_length=512,truncation='longest_first')['input_ids']
                full_len=len(tok(inp['question'],chunks[c]['content'],truncation=False,verbose=False)['input_ids'])
                visible=any(ids[i:i+len(target_ids)]==target_ids for i in range(max(0,len(ids)-len(target_ids)+1)))
                witnesses.append(dict(chunk_id=c,ce_rank=ordinal[c],ce_logit=ranks[qid]['tinybert'][c],
                    full_pair_wordpieces=full_len,truncated=full_len>512,source_first_utterance_survives_window=visible,
                    selected_tinybert=c in r['selected_chunk_ids'],selected_original=c in inp['original_ids'],budget_skipped=c in r['skipped_ids']))
            refs.append(dict(doc_id=d,timestamp=e['timestamp'],source_text=e['full_source'],source_first_utterance=sentence,
                source_first_utterance_in_original=sentence in old_ctx,source_first_utterance_in_tinybert=sentence in new_ctx,
                timestamp_in_original=e['timestamp'] in old_ctx,timestamp_in_tinybert=e['timestamp'] in new_ctx,
                original_document_retained=e['retained_by']['Original'],tinybert_document_retained=d not in r['gold_misses'],
                candidate_chunks=witnesses,necessity='Unverified; mapped reference document is not automatically necessary'))
        out.append(dict(query_id=qid,question=inp['question'],cohort=next(k for k,v in cohorts.items() if qid in v),
            entities_from_existing_parser=inp['entities_from_query'],reference_sources=refs,
            original_gold_complete=card['methods']['Original']['gold_complete'],tinybert_gold_complete=r['complete'],
            original_selected_chunks=inp['original_ids'],tinybert_selected_chunks=r['selected_chunk_ids']))
    q.write(run/'mechanism_source_inputs.json',dict(scope='all66 frozen selection/reference ledger; no generated answers or reviewer judgments used',
        caveat='First utterance/window survival is a lexical witness proxy, not necessary-fact truth or context sufficiency. Full source provided for audit.',cases=out))
    for x in out:
        if x['query_id'] in cohorts['degraded7']:
            print('Q'+x['query_id'],[(e['timestamp'],e['tinybert_document_retained'],min(c['ce_rank'] for c in e['candidate_chunks']),
                any(c['source_first_utterance_survives_window'] for c in e['candidate_chunks'])) for e in x['reference_sources']])

if __name__=='__main__':main()
