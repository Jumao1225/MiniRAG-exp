"""Read-only, full-cohort mechanistic audit; no retrieval or model calls."""
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/h3_answer_validation'))
import run_generation as g

def read(p):return g.read(ROOT/p)
def write(n,v):g.write(BASE/n,v)

def main():
    answers=read('experiments/h3_answer_validation/runs/v1/per_query_answers.json')
    offline=read('experiments/h3_selectors/runs/v1/per_query_results.json')
    selections=read('experiments/h3_selectors/runs/v1/selections.json')
    params=read('experiments/h3_answer_validation/runs/v1/parameter_sensitivity.json')['per_query']
    h1={r['query_id']:r for r in read('experiments/h1_evidence_retention/per_query.json')}
    chunks=read('LiHua-World-bge-m3/kv_store_text_chunks.json')
    methods=['Original','Global','Adaptive','MMR','Coverage']
    ix={(r['query_id'],r['method']):r for r in answers}
    oi={(r['query_id'],r['method'],r['regime']):r for r in offline}
    si={(r['query_id'],r['method'],r['regime']):r for r in selections}
    pi={(r['query_id'],r['family'],float(r['parameter'])):r for r in params}
    qids=sorted({r['query_id'] for r in answers},key=int)
    assert len(qids)==66 and len(answers)==330
    full=[];losses=[];trace_shapes=Counter()
    for q in qids:
        inp=read(f'experiments/h3_selectors/runs/v1/inputs/{q}.json')
        rank={k:{r['chunk_id']:i+1 for i,r in enumerate(inp[k])} for k in ['original_rank','global_rank','adaptive_rank']}
        gold=set(oi[q,'Original','token_cap']['gold_doc_ids'])
        pool={chunks[c]['full_doc_id'] for c in rank['global_rank']}
        assert gold<=pool
        # Exact stored trace inventory, without recomputing retrieval.
        with gzip.open(ROOT/f'experiments/motivation_audit/traces/clean/{q}.json.gz','rt',encoding='utf-8') as f:trace=json.load(f)
        trace_shapes.update(trace.keys())
        raw=read(f'experiments/motivation_audit/candidates/{q}.json')
        fanout=max(inp['anchors'],key=lambda n:(len(inp['anchors'][n]['counter']),n))
        aq=inp['adaptive_quota'][fanout]
        cap={m:oi[q,m,'token_cap'] for m in methods}
        sel={m:si[q,m,'token_cap'] for m in methods}
        a0=pi[q,'Adaptive',0.0];a1=pi[q,'Adaptive',1.0]
        assert a1['selected_chunk_ids']==cap['Adaptive']['selected_chunk_ids']
        p9=pi[q,'MMR',0.9]
        for method in methods:
            rr=cap[method]; fixed=oi[q,method,'fixed_30']
            for d in rr['gold_misses']:
                cc=[c for c in rank['global_rank'] if chunks[c]['full_doc_id']==d]
                key={'Original':'original_rank','Global':'global_rank','Adaptive':'adaptive_rank'}.get(method)
                best=min((rank[key].get(c,10**9) for c in cc)) if key else None
                if d in fixed['gold_hits']:reason='fixed30_hit_token_cap_miss'
                elif method=='Original' and best==10**9:reason='anchor_top3'
                elif method=='Adaptive' and best==10**9:reason='adaptive_quota'
                elif key and best>30:reason='global_order_30_slots'
                else:reason=method+'_objective_30_slots'
                losses.append(dict(query_id=q,method=method,doc_id=d,global_best_rank=min(rank['global_rank'][c] for c in cc),
                    policy_best_rank=best if best is not None and best<10**9 else None,
                    reason=reason,candidate_chunk_ids=cc))
        full.append(dict(query_id=q,question=inp['question'],gold_doc_ids=sorted(gold),candidate_gold_complete=True,
            raw_direct_chunk_count=len(raw['chunk_results']),raw_top_k=raw['top_k'],raw_threshold=raw['threshold'],
            retrieved_entity_entries=sum(len(v) for v in raw['entity_results'].values()),
            candidate_chunk_count=len(rank['global_rank']),candidate_document_count=len(pool),
            mapped_gold_document_fraction=len(gold)/len(pool),anchor_count=len(inp['anchors']),
            enumerated_path_count=sum(len(v['Path']) for v in trace['scored_paths'].values()),
            global_gold_best_ranks={d:min(rank['global_rank'][c] for c in rank['global_rank'] if chunks[c]['full_doc_id']==d) for d in gold},
            any_gold_below_global_rank30=any(min(rank['global_rank'][c] for c in rank['global_rank'] if chunks[c]['full_doc_id']==d)>30 for d in gold),
            largest_counter_anchor=fanout,largest_counter_size=len(inp['anchors'][fanout]['counter']),
            largest_counter_adaptive_quota=aq,largest_counter_original_quota=min(3,len(inp['anchors'][fanout]['counter'])),
            largest_counter_adaptive_share=aq/inp['original_intermediate_quota'],
            quota_trimmed_anchors=sum(inp['adaptive_quota'][n]<min(3,len(v['counter'])) for n,v in inp['anchors'].items()),
            mmr_less_redundant_but_lower_gold_than_original=sel['MMR']['pairwise_cosine_mean']<sel['Original']['pairwise_cosine_mean'] and cap['MMR']['recall']<cap['Original']['recall'],
            coverage_more_entities_but_lower_gold_than_original=sel['Coverage']['weighted_entity_coverage']>sel['Original']['weighted_entity_coverage'] and cap['Coverage']['recall']<cap['Original']['recall'],
            mmr_negative_selected_objective_after_first=sum(s['objective']<0 for s in sel['MMR']['trace'][1:]),
            mmr_steps_after_first=len(sel['MMR']['trace'])-1,
            mmr_selects_global_rank_gt100=any(rank['global_rank'][c]>100 for c in cap['MMR']['selected_chunk_ids']),
            adaptive_alpha0_delta=a0['recall']-a1['recall'],mmr_lambda09_delta=p9['recall']-cap['MMR']['recall'],
            methods={m:dict(Gold_Recall=cap[m]['recall'],gold_complete=cap[m]['complete'],gold_hits=cap[m]['gold_hits'],gold_misses=cap[m]['gold_misses'],
                task_verdict=ix[q,m]['task_verdict'],support_verdict=ix[q,m]['support_verdict'],
                selected_chunk_ids=cap[m]['selected_chunk_ids'],prompt_tokens=sel[m]['prompt_tokens'],token_ratio=sel[m]['token_ratio'],
                weighted_coverage=sel[m]['weighted_entity_coverage'],redundancy=sel[m]['pairwise_cosine_mean']) for m in methods}))
    fullgold_bad=[r for r in answers if r['Gold_complete'] and not r['task_correct']]
    strict=[r for r in answers if r['Gold_complete'] and r['task_verdict']=='incorrect']
    uncertain=[r for r in answers if r['task_verdict']=='uncertain']
    def qs(rr):return sorted({r['query_id'] for r in rr},key=int)
    summary=dict(n=66,logical_results=330,unique_responses=325,complete_candidate_pools=66,
        candidate_document_median=statistics.median(r['candidate_document_count'] for r in full),
        mapped_gold_fraction_median=statistics.median(r['mapped_gold_document_fraction'] for r in full),
        anchor_count_median=statistics.median(r['anchor_count'] for r in full),
        enumerated_path_median=statistics.median(r['enumerated_path_count'] for r in full),
        incomplete_gold_questions={m:sum(not f['methods'][m]['gold_complete'] for f in full) for m in methods},
        gold_loss_reason_units=dict(Counter(r['reason'] for r in losses)),gold_loss_units=len(losses),
        original_anchor_top3_loss_qids=qs([r for r in losses if r['method']=='Original' and r['reason']=='anchor_top3']),
        adaptive_quota_loss_qids=qs([r for r in losses if r['method']=='Adaptive' and r['reason']=='adaptive_quota']),
        low_global_gold_qids=[r['query_id'] for r in full if r['any_gold_below_global_rank30']],
        largest_counter_expanded_quota_qids=[r['query_id'] for r in full if r['largest_counter_adaptive_quota']>r['largest_counter_original_quota']],
        largest_counter_is_lihua_qids=[r['query_id'] for r in full if ''.join(c for c in r['largest_counter_anchor'].upper() if c.isalnum())=='LIHUA'],
        trimmed_anchor_qids=[r['query_id'] for r in full if r['quota_trimmed_anchors']>0],
        mmr_proxy_mismatch_qids=[r['query_id'] for r in full if r['mmr_less_redundant_but_lower_gold_than_original']],
        coverage_proxy_mismatch_qids=[r['query_id'] for r in full if r['coverage_more_entities_but_lower_gold_than_original']],
        mmr_very_low_rank_selection_qids=[r['query_id'] for r in full if r['mmr_selects_global_rank_gt100']],
        mmr_negative_objective_steps=sum(r['mmr_negative_selected_objective_after_first'] for r in full),
        mmr_total_steps_after_first=sum(r['mmr_steps_after_first'] for r in full),
        alpha0_vs1=dict(improved=sum(r['adaptive_alpha0_delta']>1e-12 for r in full),degraded=sum(r['adaptive_alpha0_delta']< -1e-12 for r in full)),
        lambda09_vs05=dict(improved=sum(r['mmr_lambda09_delta']>1e-12 for r in full),degraded=sum(r['mmr_lambda09_delta']< -1e-12 for r in full)),
        full_gold_not_correct=dict(units=len(fullgold_bad),qids=qs(fullgold_bad)),
        full_gold_strict_incorrect=dict(units=len(strict),qids=qs(strict),by_method=dict(Counter(r['method'] for r in strict))),
        uncertain=dict(units=len(uncertain),qids=qs(uncertain)),
        gold_zero_correct_supported=dict(units=sum(r['Gold_Recall']==0 and r['correct_and_supported'] for r in answers),qids=qs([r for r in answers if r['Gold_Recall']==0 and r['correct_and_supported']])),
        full_gold_bad_rationales=[dict(query_id=r['query_id'],method=r['method'],task_verdict=r['task_verdict'],rationale=r['review']['rationale']) for r in fullgold_bad],
        trace_keys_coverage=dict(trace_shapes),full_doc_schema=list(next(iter(read('LiHua-World-bge-m3/kv_store_full_docs.json').values())).keys()))
    write('full66_audit.json',dict(definitions='All66 deterministic measurements. Gold proxies do not establish context sufficiency or causal selection errors. Largest counter is fan-out proxy, not verified irrelevant hub. Existing judgments reused unchanged.',summary=summary,per_question=full,loss_units=losses))
    protected=['experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md','experiments/h1_evidence_retention/per_query.json','experiments/h2_gold_restore/runs/v1/per_query_results.json','experiments/h3_selectors/runs/v1/per_query_results.json','experiments/h3_selectors/runs/v1/selections.json','experiments/h3_answer_validation/runs/v1/per_query_answers.json','experiments/h3_answer_validation/runs/v1/parameter_sensitivity.json','experiments/h3_answer_validation/runs/v1/review_seal.json']
    write('input_fingerprint.json',{p:g.sha(ROOT/p) for p in protected})
    print({k:v for k,v in summary.items() if k not in ['full_gold_bad_rationales','trace_keys_coverage']})

if __name__=='__main__':main()
