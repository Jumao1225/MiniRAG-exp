"""Conventional baselines; all test decisions sealed before reference scoring.
No semantic name is reconstructed by looking up the test reference.
"""
from audit_hard import *
from review_truth import RELS
import math
DB='http://dbpedia.org/ontology/';WD='http://www.wikidata.org/entity/'
TEMP=[('birthDate',['P569']),('deathDate',['P570']),('releaseDate',['P577','P1191']),
      ('foundingDate',['P571']),('dissolutionDate',['P576'])]
NAMES=['birthName','alias','name','givenName','pseudonym','formerName','longName']

def feature(left,right,attrs,rels,train):
    date_matches=0;date_conflicts=0;date_checks=[]
    for a,bs in TEMP:
        av=attrs[0].get(left,{}).get(DB+a,[])
        bv=[v for b in bs for v in attrs[1].get(right,{}).get(WD+b,[])]
        av=[v for v in av if re.fullmatch(r'-?\d{4}(?:-\d{2}-\d{2})?',v)]
        bv=[v for v in bv if re.fullmatch(r'-?\d{4}(?:-\d{2}-\d{2})?',v)]
        if not av or not bv:continue
        compatible=any(x.startswith(y) or y.startswith(x) for x in av for y in bv)
        date_matches+=compatible;date_conflicts+=not compatible
        date_checks.append(dict(property=a,source=av,target=bv,compatible=compatible))
    an=[v.casefold() for p,vs in attrs[0].get(left,{}).items() if p.rsplit('/',1)[-1] in NAMES or p=='http://xmlns.com/foaf/0.1/nick' for v in vs]
    bn=[v.casefold() for p,vs in attrs[1].get(right,{}).items() if p.rsplit('/',1)[-1] in ['altLabel','prefLabel'] or p in [WD+'P1476',WD+'P1477',WD+'P1448'] for v in vs]
    shared=0;compared=0;aa=[];bb=[];overlap=[];union=[]
    for a,b in RELS:
        source={train[o] for p,o in rels[0].get(left,[]) if p==DB+a and o in train}
        target={o for p,o in rels[1].get(right,[]) if p==WD+b}
        aa.append(sum(p==DB+a for p,o in rels[0].get(left,[])));bb.append(len(target))
        if source and target:
            shared+=len(source&target);compared+=1;overlap.extend((b,o) for o in source&target);union.extend((b,o) for o in source|target)
    cosine=sum(a*b for a,b in zip(aa,bb))/max(1e-12,math.sqrt(sum(a*a for a in aa)*sum(b*b for b in bb)))
    return dict(date_matches=date_matches,date_conflicts=date_conflicts,date_checks=date_checks,
        source_names=an,target_names=bn,name_overlap=bool(set(an)&set(bn)),name_comparable=bool(an and bn),
        shared_neighbors=shared,compared_relations=compared,grounded_jaccard=len(overlap)/len(union) if union else None,
        structure_histogram_cosine=cosine)

def select():
    attrs,rels=load();train=read(OLD/'eval_only/train_reference.json');outputs=[];validation=[]
    for split in ['valid','test']:
        predictions=read(OLD/'paris'/f'{split}_predictions.json');nn={r['left']:r for r in read(OLD/'tfidf'/f'{split}_predictions.json')}
        rows=[]
        for r in predictions:
            if r['right'] is None or exclusion(attrs[0].get(r['left'],{})):continue
            f=feature(r['left'],r['right'],attrs,rels,train)
            alternatives={p['right']:p['score'] for p in r['alternatives']}
            alternatives.update({p['right']:p['score'] for p in nn[r['left']]['top5']})
            alternatives[r['right']]=r['score']
            candidates=[dict(right=b,score=s,features=feature(r['left'],b,attrs,rels,train)) for b,s in alternatives.items()]
            # Standard consistency filter followed by attribute/neighbor rerank,
            # not a learned or claimed new EA model. Unknowns are kept as unknown.
            eligible=[c for c in candidates if c['features']['date_conflicts']==0]
            eligible.sort(key=lambda c:(-c['features']['date_matches'],-c['features']['shared_neighbors'],-c['score'],c['right']))
            fixed=eligible[0]['right'] if eligible else None
            rows.append(dict(left=r['left'],right=r['right'],score=r['score'],features=f,candidates=candidates,
                decisions=dict(PARIS=r['right'],name_exact=r['right'] if f['name_overlap'] else None,
                    attribute_NN=nn[r['left']]['right'] if attrs[0].get(r['left']) else None,
                    date_consistency=r['right'] if f['date_conflicts']==0 else None,
                    post_repair=fixed,early_same_search=fixed),
                post_path_read_budget=1+int(fixed is not None and fixed!=r['right'])))
        dest=RUN/'baselines'/f'{split}_selections.json';write(dest,rows)
        write(RUN/'baselines'/f'{split}_seal.json',dict(sha256=sha(dest),code_sha256=sha(Path(__file__)),test_reference_read=False,
            source='frozen published PARIS outputs + frozen TFIDF candidates + raw source-local attributes and relations; train seeds only'))
    print('Sealed no-ID baseline selections.')

def evaluate():
    threshold_specs=[('confidence',[0,.25,.5,.75,.9,.95,.99]),('structure',[0,.1,.25,.5,.75,.9,.99]),('neighbors',[0,1,2,3])]
    calibrated={};curves=[]
    for split in ['valid','test']:
        rows=read(RUN/'baselines'/f'{split}_selections.json');gold=read(OLD/'eval_only'/f'{split}_reference.json')
        assert sha(RUN/'baselines'/f'{split}_selections.json')==read(RUN/'baselines'/f'{split}_seal.json')['sha256']
        for method,thresholds in threshold_specs:
            tmp=[]
            for t in thresholds:
                accepted=[r for r in rows if (r['score']>=t if method=='confidence' else r['features']['structure_histogram_cosine']>=t if method=='structure' else r['features']['shared_neighbors']>=t)]
                wrong=sum(r['right']!=gold[r['left']] for r in accepted)
                value=dict(split=split,method=method,threshold=t,total=len(rows),accepted=len(accepted),correct=len(accepted)-wrong,wrong=wrong,
                    precision=(len(accepted)-wrong)/len(accepted) if accepted else None)
                tmp.append(value);curves.append(value)
            if split=='valid':
                usable=[x for x in tmp if x['accepted']>=30 and x['precision']>=.95]
                calibrated[method]=max(usable,key=lambda x:(x['accepted'],-x['threshold']))['threshold'] if usable else None
        for r in rows:
            for method,t in calibrated.items():
                passed=t is not None and (r['score']>=t if method=='confidence' else r['features']['structure_histogram_cosine']>=t if method=='structure' else r['features']['shared_neighbors']>=t)
                r['decisions'][method]=r['right'] if passed else None
        if split=='test':
            summary=[];ledger={r['left']:r for r in read(RUN/'truth_ledger.json')};per_case=[]
            for method in rows[0]['decisions']:
                for scope in ['reference_all','reference_disagreement','reference_agreement','audited_wrong','audited_correct']:
                    subset=[r for r in rows if scope=='reference_all' or scope=='reference_disagreement' and r['right']!=gold[r['left']] or scope=='reference_agreement' and r['right']==gold[r['left']] or scope=='audited_wrong' and ledger.get(r['left'],{}).get('decision')=='corroborated_wrong' or scope=='audited_correct' and ledger.get(r['left'],{}).get('decision')=='corroborated_correct']
                    accepted=[r for r in subset if r['decisions'][method]]
                    good=sum(r['decisions'][method]==gold[r['left']] for r in accepted)
                    summary.append(dict(method=method,scope=scope,n=len(subset),accepted=len(accepted),correct=good,wrong=len(accepted)-good,abstain=len(subset)-len(accepted)))
            for r in rows:
                if r['left'] in ledger:per_case.append(dict(r,reference=gold[r['left']],decision=ledger[r['left']]['decision']))
            write(RUN/'baselines/metrics.json',summary);write(RUN/'baselines/audited_cases.json',per_case)
    write(RUN/'baselines/threshold_curves.json',curves);write(RUN/'baselines/calibration.json',calibrated)
    print('Valid-calibrated thresholds',calibrated)
    print([r for r in summary if r['scope']=='audited_wrong'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['select','evaluate']);globals()[p.parse_args().stage]()
