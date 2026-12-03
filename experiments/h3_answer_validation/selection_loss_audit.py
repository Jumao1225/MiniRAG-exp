"""Diagnose missing mapped documents from frozen ranks and two budget regimes."""
from collections import Counter
import re
import run_generation as g

def main():
    root=g.ROOT; run=g.RUN
    qa=g.read(run/'answer_analysis.json')['common_failure_sets']['all_methods_not_task_correct']
    rows=g.read(root/'experiments/h3_selectors/runs/v1/per_query_results.json')
    idx={(r['query_id'],r['method'],r['regime']):r for r in rows}
    chunks=g.read(root/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    docs=g.read(root/'LiHua-World-bge-m3/kv_store_full_docs.json')
    out=[]
    for qid in qa:
        q=g.read(root/f'experiments/h3_selectors/runs/v1/inputs/{qid}.json')
        ranks={name:{r['chunk_id']:i+1 for i,r in enumerate(q[name])} for name in ['global_rank','original_rank','adaptive_rank']}
        for method in ['Original','Global','Adaptive','MMR','Coverage']:
            capped=idx[qid,method,'token_cap']; fixed=idx[qid,method,'fixed_30']
            for d in capped['gold_misses']:
                candidates=[c for c in ranks['global_rank'] if chunks[c]['full_doc_id']==d]
                hit_without_token_cap=d in fixed['gold_hits']
                rankname={'Original':'original_rank','Global':'global_rank','Adaptive':'adaptive_rank'}.get(method)
                best=min((ranks[rankname].get(c,10**9) for c in candidates),default=10**9) if rankname else None
                if hit_without_token_cap:
                    reason='fixed30保留而token_cap丢失：预算可行域/打包顺序改变，不等同于目标组合本身超预算'
                elif rankname and best==10**9:
                    reason='每锚点Top3排除' if method=='Original' else 'Adaptive中间配额排除'
                elif rankname and best>30:
                    reason='原生排序/30槽位排除（未证明低语义相关性）'
                elif method=='MMR':
                    reason='固定30也未保留：MMR相关性-冗余目标/30槽位；具体逐步utility见冻结trace'
                elif method=='Coverage':
                    reason='固定30也未保留：单位Token实体覆盖目标/30槽位；具体增益见冻结trace'
                else:
                    reason='需单独检查：固定30低排未命中'
                out.append(dict(query_id=qid,method=method,doc_id=d,
                    timestamp=re.search(r'Time: ([^\n]+)',docs[d]['content']).group(1),
                    candidate_chunk_ids=candidates,global_best_rank=min(ranks['global_rank'][c] for c in candidates),
                    policy_best_rank=best if best is not None and best<10**9 else None,
                    retained_without_token_cap=hit_without_token_cap,diagnostic=reason))
    g.write(run/'selection_loss_audit.json',dict(scope='Mapped documents missing in the 19 common task-non-success questions; per-question/method/doc units, not disjoint question causes',
        counts=dict(Counter(r['diagnostic'] for r in out)),rows=out,
        caution='Uses existing frozen fixed30 versus token_cap outcomes. No retuning or new retrieval. This diagnoses mapped-document retention, not full-context logical sufficiency.'))
    print('Audited missing query-method-document units:',len(out))
    print('Q55 Global:',[r for r in out if r['query_id']=='55' and r['method']=='Global'])

if __name__=='__main__':main()
