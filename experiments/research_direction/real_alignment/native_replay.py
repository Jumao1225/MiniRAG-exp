"""Native MiniRAG AST replay on fixed local counterfactual graph projections.

Actual prediction is the intervention. Reference is confined to the experimental
constructor/scorer; all source facts, including isolated ones, stay identical.
BM25 adapters and explicit anchor are disclosed; no original core edits.
"""
import asyncio
from run_experiment import *
sys.path.insert(0,str(ROOT/'experiments/research_direction/false_bridge'))
from run_validation import native_runtime,retrieve

def main():
    attrs,rels=load();env,enc=native_runtime()
    qs={q['id']:q for q in read(RUN/'public/queries.json')}
    cases=[r for r in read(RUN/'retrieval/evaluated_cases.json') if r['model']=='paris' and r['alignment_status']=='wrong_match']
    outputs=[]
    for row in cases:
        q=qs[row['qid']];g=row['truth'];left=q['left'];anchor='literal:imdb:'+q['anchor_literal']
        targets={g['reference'],row['prediction']['right']}|{x['right'] for x in row['prediction']['alternatives']}
        nodes={};facts=[]
        def node(e,kind='ENTITY'):
            if e not in nodes:
                title=attrs[1].get(e,{}).get('http://www.wikidata.org/entity/P1476',[])
                label=title[0] if title else e.rsplit('/',1)[-1]
                nodes[e]=dict(label=label,aliases=[label],kind=kind,keys={})
        def fact(s,p,o,source):
            node(s);node(o,'VALUE');fid='f'+hashlib.sha256((s+p+o).encode()).hexdigest()[:16]
            facts.append(dict(id=fid,s=s,p=p,o=o,source=source));return fid
        first=fact(anchor,'inverse_imdbId',left,'DBpedia');second={}
        # The closed local source snapshot is fixed across all interventions.
        from retrieval_validation import values
        for target in sorted(targets):
            node(target)
            for answer in values(attrs[1],rels[1],target,q['property']):
                fid=fact(target,q['property'],answer,'Wikidata');second[fid]=dict(target=target,answer=answer)
        corpus=dict(nodes=nodes,facts=facts,questions=[],base_links=[])
        query=dict(id=q['id'],anchor=anchor,question=q['question'],relations=['inverse_imdbId',q['property']],target_types=['VALUE'])
        source_reject=bool(row['untruncated_paths'] and row['untruncated_paths'][0]['signal']['reject'])
        conditions=dict(correct_count_control=[[left,g['reference']]],naive=[[left,row['prediction']['right']]],no_merge=[],
                        source_filter=[] if source_reject else [[left,row['prediction']['right']]])
        methods={}
        for name,links in conditions.items():
            graph,native=asyncio.run(retrieve(corpus,links,query,env,17))
            selected=native['selected'];complete=False;false=False
            for fid,s in second.items():
                if first in selected and fid in selected and graph.uf.find(left)==graph.uf.find(s['target']):
                    complete |= s['target']==g['reference'] and s['answer']==g['answer']
                    false |= s['target']!=g['reference']
            actual_nodes=(graph.uf.find(anchor),graph.uf.find(left))
            false_native_paths=[p for p in native['native_paths'] if len(p)==3 and tuple(p[:2])==actual_nodes and any(
                graph.uf.find(left)==graph.uf.find(s['target']) and graph.uf.find(s['answer'])==p[-1] and s['target']!=g['reference'] for s in second.values())]
            methods[name]=dict(selected=selected,context=native['context'],native_paths=native['native_paths'],
                correct_complete_context=bool(complete),false_bridge_context=bool(false),false_native_path_count=len(false_native_paths),
                topology=dict(nodes=graph._graph.number_of_nodes(),edges=graph._graph.number_of_edges()),source_reject=source_reject)
        outputs.append(dict(qid=q['id'],question=q['question'],prediction=row['prediction'],truth=g,
            source_facts=facts,methods=methods))
    write(RUN/'native/cases.json',outputs)
    summary={name:dict(n=len(outputs),correct_complete_context=sum(x['methods'][name]['correct_complete_context'] for x in outputs),
        false_bridge_context=sum(x['methods'][name]['false_bridge_context'] for x in outputs),
        queries_with_false_native_paths=sum(x['methods'][name]['false_native_path_count']>0 for x in outputs)) for name in outputs[0]['methods']}
    write(RUN/'native/summary.json',dict(summary=summary,adapter='original AST context+neighbor/path functions; BM25 storage adapter; explicit anchor; local fixed projection',core_modified=False))
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
