"""Execute native merge functions on colliding source assignments; read-only KG audit."""
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
sys.path.insert(0,str(ROOT))
from research.graph_replay.runtime import functions, MemoryGraph

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')

async def main():
    import networkx as nx
    source=ROOT/'minirag/operate.py'
    prompt={}
    exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'),'local_prompt','exec'),prompt)
    sep=prompt['GRAPH_FIELD_SEP']
    env={'Counter':Counter,'GRAPH_FIELD_SEP':sep,
         'split_string_by_multi_markers':lambda s,markers:s.split(markers[0])}
    functions(source.read_text(encoding='utf-8'),['_merge_nodes_then_upsert','_merge_edges_then_upsert'],env,str(source))
    cases=[]
    for i in range(6):
        outputs=[];worlds=[]
        for swap in [False,True]:
            graph=MemoryGraph()
            chunks={f'chunk-{s}':{'content':json.dumps({'source':s,'entity':f'Org-{i}',
                'assertion':f'Value-{i}-{int(swap) if s=="A" else 1-int(swap)}'}),
                'full_doc_id':f'doc-{s}'} for s in ['A','B']}
            records=[dict(entity_type='ORGANIZATION',description=json.loads(c['content'])['assertion'],source_id=k)
                     for k,c in chunks.items()]
            await env['_merge_nodes_then_upsert'](f'Org-{i}',records,graph,{})
            edges=[dict(weight=1,description=r['description'],keywords='has_value',source_id=r['source_id']) for r in records]
            await env['_merge_edges_then_upsert'](f'Org-{i}',f'ValueSlot-{i}',edges,graph,{})
            output={'nodes':graph.nodes,'edges':{'|'.join(k):v for k,v in graph.edges.items()}}
            outputs.append(output)
            # Deterministic raw-record recovery: neither answer labels nor identity gold read.
            recovered={json.loads(c['content'])['source']:json.loads(c['content'])['assertion'] for c in chunks.values()}
            worlds.append(dict(raw_chunks=chunks,native_graph=output,recovered_from_raw=recovered,
                               query='Which value is asserted by source A?',expected=recovered['A']))
        assert outputs[0]==outputs[1]
        assert worlds[0]['expected']!=worlds[1]['expected']
        cases.append(dict(id=f'collision-{i}',worlds=worlds,graph_only_identical=True,
                          graph_plus_chunks_distinguishable=True))
    folder=ROOT/'LiHua-World-bge-m3'
    gp=folder/'graph_chunk_entity_relation.graphml';cp=folder/'kv_store_text_chunks.json'
    g=nx.read_graphml(gp);chunks=json.loads(cp.read_text(encoding='utf-8'))
    edges=list(g.edges(data=True))
    multi=[(a,b,d) for a,b,d in edges if len(set(d.get('source_id','').split(sep)))>1]
    missing=sorted({s for _,_,d in edges for s in d.get('source_id','').split(sep) if s and s not in chunks})
    audit=dict(nodes=g.number_of_nodes(),edges=g.number_of_edges(),directed=g.is_directed(),
        chunks=len(chunks),multi_chunk_edges=len(multi),missing_edge_chunk_references=missing,
        graph_sha256=digest(gp),chunk_store_sha256=digest(cp),native_operate_sha256=digest(source),
        edge_fields=sorted({k for _,_,d in edges for k in d}),
        chunk_fields=sorted({k for d in chunks.values() for k in d}),
        examples=[dict(a=a,b=b,edge=d,referenced_chunk_fields={s:list(chunks[s]) for s in d['source_id'].split(sep) if s in chunks}) for a,b,d in multi[:3]],
        conclusion='Graph-only independent description/source sets lose binding; original chunks are retained. Counts are not semantic error counts.')
    dump(BASE/'runs/v1/storage/collision_worlds.json',cases)
    dump(BASE/'runs/v1/storage/current_storage_audit.json',audit)
    print(json.dumps({k:v for k,v in audit.items() if k!='examples'},indent=2))
    print('Native graph collisions:',len(cases),'raw recovery:',2*len(cases))

if __name__=='__main__': asyncio.run(main())
