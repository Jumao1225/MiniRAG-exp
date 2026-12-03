"""Membership of manually source-grounded witness sets, not an entailment model."""
import re
from collections import Counter
import run_generation as g

def main():
    source=g.read(g.RUN/'mechanism_source_inputs.json')
    chunks=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    docs=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    timeid={re.search(r'Time: ([^\n]+)',v['content']).group(1):k for k,v in docs.items() if re.search(r'Time: ([^\n]+)',v['content'])}
    records=[]
    for c in source['cases']:
        witnesses=[{timeid[t] for t in ts} for ts in c['reference_minimal_witness_sets']]
        if c['requirement_type']=='unverified_blog_premise': witnesses=[]
        for m in c['methods']:
            retained={chunks[z]['full_doc_id'] for z in m['selected_chunk_ids']}
            complete=any(w<=retained for w in witnesses) if witnesses else None
            best_ranks={s['doc_id']:min(z['global_rank'] for z in s['candidate_chunks']) for s in c['reference_sources'] if s['candidate_chunks']}
            records.append(dict(query_id=c['query_id'],method=m['method'],
                witness_set_present=complete,witness_count=len(witnesses),
                fewest_missing_docs=min(len(w-retained) for w in witnesses) if witnesses else None,
                every_witness_has_source_rank_over_30=all(any(best_ranks.get(d,10**9)>30 for d in w) for w in witnesses) if witnesses else None,
                gold_complete=False,selected_doc_count=len(retained)))
    counts={m:dict(Counter(str(r['witness_set_present']) for r in records if r['method']==m)) for m in ['Original','Global','Adaptive','MMR','Coverage']}
    g.write(g.RUN/'witness_membership_audit.json',dict(scope='19 common Gold-incomplete questions; 17 manually specified witness sets and 2 unverified premises',
        caution='Document membership only; actual graph summaries can provide additional evidence. Witnesses are analyst-specified alternatives, not exhaustive or independently adjudicated sufficiency labels.',counts=counts,rows=records))
    print(counts)

if __name__=='__main__': main()
