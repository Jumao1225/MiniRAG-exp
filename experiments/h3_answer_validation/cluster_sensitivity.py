"""Sensitivity for two exact repeated questions, preserving 66-row estimands."""
import numpy as np
import run_generation as g

def main():
    assert g.read(g.RUN/'review_seal.json')['status']=='COMPLETE_MASKED_REVIEW'
    rows=g.read(g.RUN/'per_query_answers.json'); index={(r['query_id'],r['method']):r for r in rows}
    clusters=g.read(g.RUN/'question_cluster_definition.json')['clusters'];sizes=np.array([len(c) for c in clusters])
    rng=np.random.default_rng(20261017);boots=rng.integers(0,len(clusters),size=(20000,len(clusters)))
    out=[]
    for method in ['Global','Adaptive','MMR','Coverage']:
        for metric in ['task_correct','F1','fully_supported_answer']:
            sums=np.array([sum(index[q,method][metric]-index[q,'Original'][metric] for q in c) for c in clusters])
            observed=float(sums.sum()/sizes.sum()); samples=sums[boots].sum(axis=1)/sizes[boots].sum(axis=1)
            extreme=0
            for _ in range(10):
                signs=rng.integers(0,2,size=(10000,len(clusters)))*2-1
                extreme+=int(sum(np.abs((signs*sums).sum(axis=1)/sizes.sum())>=abs(observed)-1e-15))
            out.append(dict(method=method,metric=metric,delta=observed,ci95=np.percentile(samples,[2.5,97.5]).tolist(),p_raw=(extreme+1)/100001))
    for family in [[r for r in out if r['metric'] in ['task_correct','F1']],[r for r in out if r['metric']=='fully_supported_answer']]:
        previous=0
        for i,r in enumerate(sorted(family,key=lambda x:x['p_raw'])):
            previous=min(1,max(previous,(len(family)-i)*r['p_raw']));r['p_holm']=previous
    g.write(g.RUN/'cluster_sensitivity.json',dict(n_questions=66,n_clusters=64,rows=out,
        rationale='Post-protocol sensitivity after noticing exact repeated questions, before unmasking aggregate outcomes. Resample/flip whole exact-question clusters; retain per-ID weighted 66-question effect. Main preregistered analysis unchanged.'))
    print(out)

if __name__=='__main__': main()
