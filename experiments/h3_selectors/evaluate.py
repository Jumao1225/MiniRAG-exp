"""Gold labels are opened here only after frozen inference selections exist."""
import csv
import io
import re
import sys
import numpy as np
from common import *
from analyze import paired,holm


def main():
    frozen=read(RUN/'selection_manifest.json')
    assert frozen['selections_sha256']==sha(RUN/'selections.json')
    for name in ['common.py','prepare.py','select.py']:
        assert frozen['code_sha256'][name]==sha(BASE/name)
    assert frozen['protocol_sha256']==sha(BASE/'PROTOCOL.md')
    selections=read(RUN/'selections.json')
    # FIRST access to evaluation labels in this pipeline.
    gold=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    h1={r['query_id']:r for r in read(ROOT/'experiments/h1_evidence_retention/per_query.json')}
    chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    ids=sorted(h1,key=int);assert len(ids)==66
    cohort={q for q in ids if not h1[q]['stages']['rendered_context']['complete']};assert len(cohort)==30
    rows=[];lookup={}
    for r in selections:
        qid=r['query_id'];support=set(gold[qid]['doc_ids'])
        documents={chunks[c]['full_doc_id'] for c in r['selected_chunk_ids']}
        hits=support&documents;misses=support-documents
        r.update(gold_doc_ids=sorted(support),gold_hits=sorted(hits),gold_misses=sorted(misses),
            recall=len(hits)/len(support),complete=not misses,unique_document_count=len(documents),
            h2_cohort=qid in cohort)
        if r['method']=='Original':
            assert r['selected_chunk_ids']==h1[qid]['selected_chunk_ids']
            assert abs(r['recall']-h1[qid]['stages']['rendered_context']['recall'])<1e-12
        rows.append(r);lookup[qid,r['regime'],r['method']]=r
    summaries=[];effects=[];primary=[]
    for regime in ['fixed_30','token_cap']:
        for subset,qids in [('all_66',ids),('h2_30',sorted(cohort,key=int))]:
            for method in METHODS:
                rr=[lookup[q,regime,method] for q in qids]
                summaries.append(dict(regime=regime,subset=subset,method=method,n=len(rr),
                    macro_recall=float(np.mean([r['recall'] for r in rr])),
                    micro_recall=sum(len(r['gold_hits']) for r in rr)/sum(len(r['gold_doc_ids']) for r in rr),
                    gold_hits=sum(len(r['gold_hits']) for r in rr),gold_total=sum(len(r['gold_doc_ids']) for r in rr),
                    complete_queries=sum(r['complete'] for r in rr),
                    mean_chunks=float(np.mean([r['chunk_count'] for r in rr])),
                    mean_prompt_tokens=float(np.mean([r['prompt_tokens'] for r in rr])),
                    mean_token_ratio=float(np.mean([r['token_ratio'] for r in rr])),
                    token_cap_violations=sum(r['token_ratio']>1+1e-12 for r in rr),
                    mean_weighted_entity_coverage=float(np.mean([r['weighted_entity_coverage'] for r in rr])),
                    mean_pairwise_cosine=float(np.mean([r['pairwise_cosine_mean'] for r in rr])),
                    mean_unique_documents=float(np.mean([r['unique_document_count'] for r in rr])),
                    mean_selection_seconds=float(np.mean([r['elapsed_seconds'] for r in rr]))))
                if method=='Original':continue
                before=[lookup[q,regime,'Original'] for q in qids]
                effect=dict(regime=regime,subset=subset,method=method,metric='macro_recall',
                    **paired([r['recall'] for r in before],[r['recall'] for r in rr],seed=SEED),
                    restored_gold_references=sum(len(set(r['gold_hits'])-set(b['gold_hits'])) for b,r in zip(before,rr)),
                    newly_lost_gold_references=sum(len(set(b['gold_hits'])-set(r['gold_hits'])) for b,r in zip(before,rr)),
                    newly_complete=sum(r['complete'] and not b['complete'] for b,r in zip(before,rr)),
                    newly_incomplete=sum(b['complete'] and not r['complete'] for b,r in zip(before,rr)))
                effects.append(effect)
                if regime=='token_cap' and subset=='all_66':primary.append(effect)
    holm(primary)
    cases=[]
    for method in METHODS[1:]:
        changed=[]
        for qid in ids:
            a=lookup[qid,'token_cap','Original'];b=lookup[qid,'token_cap',method]
            if a['gold_hits']!=b['gold_hits']:changed.append((b['recall']-a['recall'],qid,a,b))
        picked=[]
        if changed:
            picked=[min(changed,key=lambda x:(x[0],int(x[1]))),max(changed,key=lambda x:(x[0],-int(x[1])))]
        seen=set()
        for delta,qid,a,b in picked:
            if qid in seen:continue
            seen.add(qid);q=read(RUN/'inputs'/f'{qid}.json')
            restored=set(b['gold_hits'])-set(a['gold_hits']);lost=set(a['gold_hits'])-set(b['gold_hits'])
            details=[]
            for direction,documents in [('restored',restored),('newly_lost',lost)]:
                for doc in sorted(documents):
                    witnesses=[r for r in q['global_rank'] if chunks[r['chunk_id']]['full_doc_id']==doc]
                    first=witnesses[0]['chunk_id'];text=chunks[first]['content']
                    ranks=[dict(chunk_id=r['chunk_id'],global_rank=i+1,score=r['score'],
                        adaptive_rank=next((j+1 for j,x in enumerate(q['adaptive_rank']) if x['chunk_id']==r['chunk_id']),None))
                        for i,r in enumerate(q['global_rank']) if chunks[r['chunk_id']]['full_doc_id']==doc]
                    details.append(dict(direction=direction,doc_id=doc,timestamps=re.findall(r'Time: ([^\n]+)',text),
                        excerpt=text[:650],candidate_ranks=ranks,
                        anchor_witnesses=[dict(anchor=n,rank=x['rank'],score=x['score']) for n,v in q['anchors'].items()
                            for x in v['counter'] if chunks[x['chunk_id']]['full_doc_id']==doc][:12]))
            cases.append(dict(method=method,query_id=qid,question=q['question'],delta=delta,
                original_recall=a['recall'],method_recall=b['recall'],original_prompt_tokens=a['prompt_tokens'],
                method_prompt_tokens=b['prompt_tokens'],details=details,selection_trace=b['trace']))
    assert all(r['token_ratio']<=1+1e-12 for r in rows if r['regime']=='token_cap')
    write(RUN/'per_query_results.json',rows)
    write(RUN/'analysis.json',dict(status='COMPLETE_OFFLINE',n=66,methods=METHODS,
        summaries=summaries,effects=effects,primary_test_family='token_cap all66 macro recall, four comparisons vsOriginal',
        gold_used_only_after_selection=True,new_generation_requests=0,new_retrieval_requests=0,
        selection_manifest_sha256=sha(RUN/'selection_manifest.json')))
    write(RUN/'cases.json',cases)
    fields=['query_id','regime','method','h2_cohort','recall','complete','chunk_count','unique_document_count',
        'prompt_tokens','original_prompt_tokens','token_ratio','weighted_entity_coverage','pairwise_cosine_mean','elapsed_seconds']
    buff=io.StringIO(newline='');w=csv.DictWriter(buff,fieldnames=fields);w.writeheader()
    for r in rows:w.writerow({k:r[k] for k in fields})
    (RUN/'per_query_results.csv').write_text(buff.getvalue(),encoding='utf-8-sig')
    print('Frozen selections evaluated:',len(rows),'primary effects:',primary)

if __name__=='__main__':main()
