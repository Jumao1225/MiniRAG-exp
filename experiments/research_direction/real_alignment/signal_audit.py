"""Evaluate existing consistency rules; source truth remains evaluation-only."""
from run_experiment import *
from retrieval_validation import signal,values

def main():
    attrs,rels=load();train=read(RUN/'eval_only/train_reference.json');rows=read(RUN/'paris/test_audit.json')
    ct=Counter();examples=[];idonly_false_alarms=[]
    for r in rows:
        if not r['right']:continue
        s=signal(r['left'],r['right'],attrs,rels,train)
        key='wrong' if r['status']=='heldout_reference_disagreement' else 'correct'
        idonly=any(x['dbpedia']=='imdbId' for x in s['conflicts'])
        ct[key]+=1;ct[key+'_strict_key_reject']+=s['reject'];ct[key+'_identifier_only_reject']+=idonly
        ct[key+'_relation_support']+=bool(s['relation_support']);ct[key+'_relation_tension']+=bool(s['relation_tension'])
        if key=='wrong' and s['relation_support'] and s['reject']:
            examples.append(dict(left=r['left'],predicted=r['right'],reference=r['reference'],score=r['score'],signal=s))
        if key=='correct' and idonly:
            idonly_false_alarms.append(dict(left=r['left'],reference=r['right'],signal=s,
                verdict='Reference agreement plus attribute conflict; does not establish source sameAs error or reference error.'))
    ledger=read(RUN/'audit/review_ledger.json');preds={r['left']:r for r in read(RUN/'tfidf/test_predictions.json')}
    enriched=[]
    for r in ledger:
        s=signal(r['left'],r['predicted'],attrs,rels,train)
        shared={p:sorted(set(values(attrs[1],rels[1],r['predicted'],p))&set(values(attrs[1],rels[1],r['reference'],p))) for p in ['P57','P58','P86','P344']}
        enriched.append(dict(r,signal=s,reference_predicted_shared_creator_neighbors=shared,
            lexical_baseline_same_wrong_top1=preds[r['left']]['right']==r['predicted'],
            error_type='distinct_media_with_shared_creator' if any(shared.values()) else 'distinct_media_identifier_conflict'))
    sweeps=[]
    for threshold in [0,.25,.5,.75,.9,.95,.99,.999]:
        rr=[r for r in rows if r['right'] and r['score']>=threshold]
        sweeps.append(dict(threshold=threshold,n=len(rr),wrong=sum(r['status']=='heldout_reference_disagreement' for r in rr),
            precision=sum(r['status']=='reference_agreement' for r in rr)/len(rr) if rr else None))
    write(RUN/'audit/signal_diagnostics.json',dict(counts=dict(ct),structure_support_but_identity_conflict=examples,
        conservative_identifier_rule_false_alarms=idonly_false_alarms,confidence_sweep_descriptive_not_tuned_on_test=sweeps))
    write(RUN/'audit/enriched_cases.json',enriched)
    write(RUN/'audit/uncertain_matches.json',[
        dict(left=r['left'],right=r['right'],score=r['score'],reference_status=r['status'],
             reason='Below validation-calibrated threshold; uncertainty is not an error label')
        for r in rows if r['right'] and not r['confidence_accepted']])
    print('Full test signals',ct)
    print('Reviewed',len(enriched),'shared creators',sum(any(x['reference_predicted_shared_creator_neighbors'].values()) for x in enriched),
        'same lexical wrong top1',sum(x['lexical_baseline_same_wrong_top1'] for x in enriched))

if __name__=='__main__':main()
