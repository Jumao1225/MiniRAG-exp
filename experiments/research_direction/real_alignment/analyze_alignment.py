"""Seal official PARIS predictions; calibrate only on validation; audit test later."""
from collections import Counter,defaultdict
from run_experiment import *

def expand(s):return s.replace('dbp:','http://dbpedia.org/',1) if s.startswith('dbp:') else s

def seal():
    folder=RUN/'paris/tsv'
    candidates=[p for p in folder.glob('*_eqv.tsv') if p.stat().st_size]
    final=max(candidates,key=lambda p:int(p.name.split('_')[0]))
    full=folder/(final.stem.replace('_eqv','_eqv_full')+'.tsv')
    def parse(p):
        return {expand(a):dict(left=expand(a),right=expand(b),score=float(c)) for a,b,c in (l.split('\t') for l in p.read_text().splitlines() if l)}
    primary=parse(final);others=defaultdict(dict)
    # Alternatives are all actual PARIS iteration outputs, not sampled wrong IDs.
    for p in folder.glob('*_eqv*.tsv'):
        for a,r in parse(p).items():others[a][r['right']]=max(r['score'],others[a].get(r['right'],0))
    for split in ['valid','test']:
        rows=[]
        for a in read(RUN/'public'/f'{split}_left.json'):
            row=primary.get(a,dict(left=a,right=None,score=0))
            rows.append(dict(row,alternatives=[dict(right=b,score=s) for b,s in sorted(others[a].items(),key=lambda x:(-x[1],x[0]))]))
        dest=RUN/'paris'/f'{split}_predictions.json';write(dest,rows)
        write(RUN/'paris'/f'{split}_seal.json',dict(sha256=sha(dest),source=final.name,source_sha256=sha(final),
            output_selection_rule='last nonempty eqv.tsv after pre-fixed 10 iterations; not chosen by test accuracy',test_reference_read=False))
    print('Sealed PARIS:',final.name,len(primary),'matches')

def calibrate():
    summary=[]
    for model in ['paris','tfidf']:
        rows=read(RUN/model/'valid_predictions.json');gold=read(RUN/'eval_only/valid_reference.json')
        grid=[]
        for threshold in [0,.25,.5,.6,.7,.75,.8,.85,.9,.95,.97,.98,.99,.995,.999,.9999,1.000001]:
            accepted=[r for r in rows if r['right'] and r['score']>=threshold]
            correct=sum(r['right']==gold[r['left']] for r in accepted)
            grid.append(dict(threshold=threshold,n=len(accepted),correct=correct,precision=correct/len(accepted) if accepted else None))
        usable=[x for x in grid if x['n']>=30 and x['precision']>=.95]
        chosen=max(usable,key=lambda x:(x['n'],-x['threshold'])) if usable else grid[-1]
        write(RUN/model/'calibration.json',dict(target_precision=.95,min_validation_accepts=30,chosen=chosen,grid=grid,test_reference_read=False))
        print(model,'validation threshold',chosen)

def audit():
    attrs,rels=load()
    for model in ['paris','tfidf']:
        predictions=read(RUN/model/'test_predictions.json');gold=read(RUN/'eval_only/test_reference.json')
        threshold=read(RUN/model/'calibration.json')['chosen']['threshold'];rows=[]
        for r in predictions:
            if not r['right']:status='unmatched_not_error'
            elif r['left'] not in gold:status='unknown_not_error'
            elif r['right']==gold[r['left']]:status='reference_agreement'
            else:status='heldout_reference_disagreement'
            rows.append(dict(r,status=status,reference=gold.get(r['left']),confidence_accepted=bool(r['right'] and r['score']>=threshold),
                provenance='algorithm_prediction_on_real_sources_no_injection',
                source_attributes=attrs[0].get(r['left'],{}),target_attributes=attrs[1].get(r['right'],{}),
                reference_attributes=attrs[1].get(gold.get(r['left']),{}),
                source_neighborhood=rels[0].get(r['left'],[]),target_neighborhood=rels[1].get(r['right'],[]),
                independent_identity_status='not_yet_adjudicated'))
        write(RUN/model/'test_audit.json',rows)
        accepted=[r for r in rows if r['right']];correct=sum(r['status']=='reference_agreement' for r in accepted)
        confident=[r for r in accepted if r['confidence_accepted']]
        result=dict(total=len(rows),matched=len(accepted),correct=correct,reference_disagreements=len(accepted)-correct,
            unmatched=len(rows)-len(accepted),coverage=len(accepted)/len(rows),hits1=correct/len(rows),precision=correct/len(accepted),
            confident_n=len(confident),confident_precision=sum(r['status']=='reference_agreement' for r in confident)/len(confident) if confident else None,
            confident_wrong=sum(r['status']=='heldout_reference_disagreement' for r in confident),
            classification_counts=dict(Counter(r['status'] for r in rows)))
        write(RUN/model/'alignment_metrics.json',result);print(model,result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['seal','calibrate','audit']);globals()[p.parse_args().stage]()
