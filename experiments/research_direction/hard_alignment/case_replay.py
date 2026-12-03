"""Only corroborated actual errors; no extra LLM or invented wrong links."""
import asyncio
from audit_hard import *
sys.path.insert(0,str(BASE.parent/'false_bridge'))
from run_validation import native_runtime,retrieve,paths

def main():
    env,enc=native_runtime();attrs,rels=load()
    methodrows={r['left']:r for r in read(RUN/'baselines/audited_cases.json')};outputs=[]
    flora={r['left']:r['right'] for r in read(RUN/'flora_identity/predictions.json')} if (RUN/'flora_identity/predictions.json').exists() else {}
    for row in read(RUN/'truth_ledger.json'):
        if row['decision']!='corroborated_wrong':continue
        # Pre-fixed release-property probe, if both source records have a value.
        prop='http://www.wikidata.org/entity/P1191'
        good=attrs[1].get(row['reference'],{}).get(prop,[])
        bad=attrs[1].get(row['predicted'],{}).get(prop,[])
        ordinal=row['source_attributes'].get('http://dbpedia.org/ontology/episodeNumber',[])
        if len(good)!=1 or len(bad)!=1 or len(ordinal)!=1:continue
        left=row['left'];anchor='source-local:episodeNumber:'+ordinal[0]
        nodes={};facts=[]
        def add(s,p,o,src):
            for e in [s,o]:nodes.setdefault(e,dict(label=e.rsplit('/',1)[-1],aliases=[e],kind='VALUE' if e in [good[0],bad[0]] else 'ENTITY',keys={}))
            fid='f'+hashlib.sha256((s+p+o).encode()).hexdigest()[:16]
            facts.append(dict(id=fid,s=s,p=p,o=o,source=src));return fid
        f0=add(anchor,'inverse_episodeNumber',left,'DBpedia')
        fg=add(row['reference'],'P1191',good[0],'Wikidata');fb=add(row['predicted'],'P1191',bad[0],'Wikidata')
        q=dict(id=left.rsplit('/',1)[-1],anchor=anchor,relations=['inverse_episodeNumber','P1191'],target_types=['VALUE'],
            question=f'For DBpedia source record {left.rsplit("/",1)[-1]} with episode number {ordinal[0]}, what is its Wikidata first-performance date P1191?')
        corpus=dict(nodes=nodes,facts=facts,questions=[q],base_links=[])
        d=methodrows[left]['decisions'];conditions=dict(clean=row['reference'],naive=row['predicted'],no_merge=None,
            confidence=d['confidence'],date_consistency=d['date_consistency'],post_repair=d['post_repair'],early_same_search=d['early_same_search'],FLORA_identity_10=flora.get(left),oracle=row['reference'])
        results={}
        for name,target in conditions.items():
            assert target in [None,row['reference'],row['predicted']]
            g,native=asyncio.run(retrieve(corpus,[[left,target]] if target else [],q,env,17))
            ps=paths(corpus,g,q)
            ctx=set(native['selected']);answer=None
            if target and f0 in ctx:
                if target==row['reference'] and fg in ctx:answer=good[0]
                elif target==row['predicted'] and fb in ctx:answer=bad[0]
            results[name]=dict(target=target,paths=ps,native=native,
                topology=dict(nodes=g._graph.number_of_nodes(),edges=g._graph.number_of_edges()),
                correct_candidate=any(p['join'][1]==row['reference'] for p in ps),
                correct_context=bool(answer==good[0] and target==row['reference']),
                false_context=bool(target==row['predicted'] and f0 in ctx and fb in ctx),
                symbolic_answer=answer,symbolic_correct=answer==good[0],source_fact_tokens=len(enc.encode(native['context'],disallowed_special=())))
        assert results['clean']['topology']==results['naive']['topology']
        outputs.append(dict(left=left,question=q,actual_prediction_score=row['score'],source_facts=facts,
            source_assertion='episodeNumber is not globally unique; the source record anchor is fixed in all arms, not used to infer cross-KG identity.',
            truth=dict(reference=row['reference'],answer=good[0]),methods=results))
    write(RUN/'graph_replay/cases.json',outputs)
    print('Corroborated-error native replay cases:',len(outputs))
    for row in outputs:print({m:(v['correct_context'],v['false_context'],v['symbolic_answer']) for m,v in row['methods'].items()})

if __name__=='__main__':main()
