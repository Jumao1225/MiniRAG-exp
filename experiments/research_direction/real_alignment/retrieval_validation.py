"""Bounded, provenance-preserving two-hop retrieval over real predicted mappings.

Reference-guided query/clean construction is separate from non-Oracle selection.
The production-like condition REPLACES alignments; it does not add errors atop gold.
"""
from collections import defaultdict,Counter
from run_experiment import *

DB='http://dbpedia.org/ontology/';WD='http://www.wikidata.org/entity/'
SCHEMA=[('director','P57'),('writer','P58'),('musicComposer','P86'),('cinematography','P344'),(None,'P577')]
KEYS=[('imdbId','P345'),('birthDate','P569'),('deathDate','P570')]

def values(attrs,rels,e,p):
    return sorted(set(attrs.get(e,{}).get(WD+p,[])+[o for pr,o in rels.get(e,[]) if pr==WD+p]))
def imdb(v):return re.sub(r'^(?:tt|nm)','',norm(v)).lstrip('0')

def signal(left,right,attrs,rels,train):
    conflicts=[];agreements=[];relations=[]
    for a,b in KEYS:
        av=attrs[0].get(left,{}).get(DB+a,[]);bv=attrs[1].get(right,{}).get(WD+b,[])
        if av and bv:
            normer=imdb if a=='imdbId' else norm
            aa={normer(x) for x in av};bb={normer(x) for x in bv}
            (agreements if aa&bb else conflicts).append(dict(kind='functional_key',dbpedia=a,wikidata=b,left=sorted(aa),right=sorted(bb)))
    for a,b in SCHEMA:
        if not a:continue
        nn={train[o] for p,o in rels[0].get(left,[]) if p==DB+a and o in train}
        mm=set(values(attrs[1],rels[1],right,b))
        if nn and mm:relations.append(dict(property=b,training_mapped_source_neighbors=sorted(nn),target_neighbors=sorted(mm),overlap=len(nn&mm)))
    # Open-world neighbor nonoverlap is a tension, NOT a functional contradiction.
    return dict(reject=bool(conflicts),conflicts=conflicts,agreements=agreements,relation_checks=relations,
        relation_support=sum(r['overlap']>0 for r in relations),
        relation_tension=sum(r['overlap']==0 for r in relations))

def prepare_queries():
    attrs,rels=load();gold=read(RUN/'eval_only/test_reference.json');public=[];truth={}
    for left,target in sorted(gold.items()):
        ids=attrs[0].get(left,{}).get(DB+'imdbId',[])
        if len(ids)!=1:continue
        for _,prop in SCHEMA:
            ans=values(attrs[1],rels[1],target,prop)
            if len(ans)!=1:continue
            qid='q'+hashlib.sha256((left+'::'+prop).encode()).hexdigest()[:12]
            public.append(dict(id=qid,left=left,anchor_literal=ids[0],property=prop,
                question=f'For the entity identified by DBpedia IMDb identifier {ids[0]}, what is its Wikidata {prop} value?'))
            truth[qid]=dict(reference=target,answer=ans[0],source=left,property=prop)
    write(RUN/'public/queries.json',public);write(RUN/'eval_only/query_truth.json',truth)
    print('Prepared',len(public),'questions; entities',len({q['left'] for q in public}),dict(Counter(q['property'] for q in public)))

def select():
    attrs,rels=load();queries=read(RUN/'public/queries.json');train=read(RUN/'eval_only/train_reference.json')
    id_index=defaultdict(set)
    for entity,aa in attrs[1].items():
        for value in aa.get(WD+'P345',[]):id_index[imdb(value)].add(entity)
    # Only training reference is permitted for neighborhood mapping. No test ref here.
    result=[]
    for model in ['paris','tfidf']:
        pred={r['left']:r for r in read(RUN/model/'test_predictions.json')}
        threshold=read(RUN/model/'calibration.json')['chosen']['threshold']
        for q in queries:
            r=pred[q['left']];primary=r['right']
            def make(target,score):
                if target is None:return []
                s=signal(q['left'],target,attrs,rels,train)
                return [dict(id=target+'::'+q['property']+'::'+o,target=target,answer=o,score=score,signal=s,
                    source_facts=[[q['left'],DB+'imdbId',q['anchor_literal']],[target,WD+q['property'],o]],
                    bridge=[q['left'],target],sources=['DBpedia','Wikidata']) for o in values(attrs[1],rels[1],target,q['property'])]
            raw=make(primary,r['score'])
            # Stable conventional ordering: predicted alignment confidence first,
            # then source assertion lexical ID. No gold path re-ranking.
            raw=sorted(raw,key=lambda p:(-p['score'],p['id']))
            alternatives=r.get('alternatives',r.get('top5',[]))
            all_targets={p['right']:p['score'] for p in alternatives}
            if primary:all_targets[primary]=r['score']
            expanded=[p for e,s in all_targets.items() for p in make(e,s)]
            expanded=sorted(expanded,key=lambda p:(p['signal']['reject'],-p['signal']['relation_support'],-p['score'],p['id']))
            first=raw[:1] # D pays one initial read and one new read at most.
            retained=[p for p in first if not p['signal']['reject']]
            fresh=[p for p in expanded if not p['signal']['reject'] and p['id'] not in {x['id'] for x in first}][:2-len(first)]
            pools=dict(naive=raw[:2],confidence=raw[:2] if r['score']>=threshold else [],
                consistency=[p for p in raw[:2] if not p['signal']['reject']],
                post_refill=retained+fresh,early_same_search=[p for p in expanded if not p['signal']['reject']][:2],
                no_merge=[])
            # Strong conventional repair: direct unique external-ID lookup over
            # ALL public source2 records. Do not artificially restrict late
            # repair to the original matcher's often incomplete candidate list.
            id_targets=id_index.get(imdb(q['anchor_literal']),set())
            id_candidates=make(next(iter(id_targets)),1.0) if len(id_targets)==1 else []
            id_candidates=[p for p in id_candidates if not p['signal']['reject']]
            id_retained=[p for p in first if any(p['id']==z['id'] for z in id_candidates)]
            id_fresh=[p for p in id_candidates if p['id'] not in {x['id'] for x in first}][:2-len(first)]
            pools['id_lookup_post']=id_retained+id_fresh
            pools['id_lookup_early']=id_candidates[:2]
            methods={}
            for name,pool in pools.items():
                ranked=sorted(pool,key=lambda p:(-p['signal']['relation_support'],-p['score'],p['id'])) if name in ['post_refill','early_same_search'] else pool
                methods[name]=dict(candidates=pool,context=ranked[:1],reads=(len(first)+len(fresh) if name=='post_refill' else len(first)+len(id_fresh) if name=='id_lookup_post' else len(raw[:2]) if name in ['confidence','consistency'] else len(pool)))
                assert methods[name]['reads']<=2
            result.append(dict(model=model,qid=q['id'],prediction=r,untruncated_paths=raw,methods=methods))
    write(RUN/'retrieval/selections.json',result)
    write(RUN/'retrieval/selection_seal.json',dict(sha256=sha(RUN/'retrieval/selections.json'),code_sha256=sha(Path(__file__)),
        test_reference_read=False,training_reference_for_neighbor_checks=True,queries_sha256=sha(RUN/'public/queries.json')))
    print('Sealed',len(result),'query/model selections.')

def evaluate():
    assert sha(RUN/'retrieval/selections.json')==read(RUN/'retrieval/selection_seal.json')['sha256']
    rows=read(RUN/'retrieval/selections.json');truth=read(RUN/'eval_only/query_truth.json');groups=defaultdict(list);cases=[]
    attrs,rels=load()
    for row in rows:
        g=truth[row['qid']];r=row['prediction'];matched=r['right'] is not None
        status='unmatched' if not matched else 'correct_match' if r['right']==g['reference'] else 'wrong_match'
        clean=dict(id=g['reference']+'::'+g['property']+'::'+g['answer'],target=g['reference'],answer=g['answer'])
        methods=dict(row['methods'],clean_full=dict(candidates=[clean],context=[clean],reads=1),
            correct_count_control=dict(candidates=[clean] if matched else [],context=[clean] if matched else [],reads=int(matched)),
            oracle_repair=dict(candidates=[clean],context=[clean],reads=1))
        for name,m in methods.items():
            context=m['context'];candidate=m['candidates']
            supported=bool(context and context[0]['target']==g['reference'] and context[0]['answer']==g['answer'])
            answer_correct=bool(context and context[0]['answer']==g['answer'])
            v=dict(candidate_recall=int(any(p['target']==g['reference'] and p['answer']==g['answer'] for p in candidate)),
                context_supported=int(supported),symbolic_answer_em=int(answer_correct),
                false_bridge_context=int(bool(context and context[0]['target']!=g['reference'])),
                empty_context=int(not context),wrong_answer=int(bool(context) and not answer_correct),
                reads=m['reads'],false_path_count=sum(p['target']!=g['reference'] for p in candidate),candidate_count=len(candidate))
            for scope in ['all',status]:groups[row['model'],scope,name].append(v)
        cases.append(dict(row,truth=g,alignment_status=status,
            candidate_count=len(row['untruncated_paths']),
            naive_answer_correct=bool(row['methods']['naive']['context'] and row['methods']['naive']['context'][0]['answer']==g['answer']),
            correct_proof_available_in_naive=any(p['target']==g['reference'] and p['answer']==g['answer'] for p in row['untruncated_paths'])))
    summary=[dict(model=model,scope=scope,method=method,n=len(v),**{k:sum(r[k] for r in v)/len(v) for k in v[0]}) for (model,scope,method),v in groups.items()]
    write(RUN/'retrieval/metrics.json',summary);write(RUN/'retrieval/evaluated_cases.json',cases)
    # Independently review ALL wrong-prediction entities in the pre-defined query
    # cohort, regardless of whether the predicted answer happens to be correct.
    qs={q['id']:q for q in read(RUN/'public/queries.json')};audit=[];seen=set()
    for row in sorted(cases,key=lambda r:qs[r['qid']]['left']):
        if row['model']!='paris' or row['alignment_status']!='wrong_match':continue
        q=qs[row['qid']]
        if q['left'] in seen:continue
        seen.add(q['left']);audit.append(dict(left=q['left'],predicted=row['prediction']['right'],reference=row['truth']['reference'],
            score=row['prediction']['score'],source_imdb=q['anchor_literal'],source_attributes=attrs[0].get(q['left'],{}),
            predicted_attributes=attrs[1].get(row['prediction']['right'],{}),reference_attributes=attrs[1].get(row['truth']['reference'],{}),
            source_neighborhood=rels[0].get(q['left'],[]),predicted_neighborhood=rels[1].get(row['prediction']['right'],[]),
            verification='pending_independent_Wikidata_snapshot',provenance='PARIS_algorithm_error_candidate_not_natural_source_link_error'))
    write(RUN/'audit/review_candidates.json',audit)
    print('PARIS independent film review candidates',len(audit))
    print(json.dumps([r for r in summary if r['model']=='paris' and r['scope'] in ['all','wrong_match'] and r['method'] in ['naive','confidence','consistency','post_refill','oracle_repair']],indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare_queries','select','evaluate']);globals()[p.parse_args().stage]()
