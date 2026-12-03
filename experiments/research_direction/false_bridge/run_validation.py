"""Small, auditable false-bridge intervention. Original MiniRAG is read-only.

prepare -> select -> evaluate. Gold is loaded only by evaluation/Oracle.
The public source-local graph is shared; generated QA is explicitly diagnostic.
"""
import argparse
import ast
import asyncio
from collections import Counter, defaultdict
import copy
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import time
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
RUN = BASE/'runs/v2'
sys.path.insert(0, str(ROOT/'research/graph_replay'))
from runtime import functions
from retrieval import load_original_path2chunk
sys.path.insert(0, str(ROOT/'experiments/h2_gold_restore'))
from experiment import init_tokens


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def write(p, v):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tok(s):
    return re.findall(r'[a-z]+|\d+', s.lower())


def bm25(query, texts):
    docs = [Counter(tok(x)) for x in texts]
    n = len(docs)
    if not n:
        return []
    lens = [sum(d.values()) for d in docs]
    avg = max(1, sum(lens)/n)
    df = Counter(t for d in docs for t in d)
    return [sum(math.log(1+(n-df[t]+.5)/(df[t]+.5))*d[t]*2.5/
                (d[t]+1.5*(.25+.75*ln/avg)) for t in set(tok(query)) if d[t])
            for d, ln in zip(docs,lens)]


def norm(s):
    return ' '.join(tok(s))


class UF:
    def __init__(self, nodes):
        self.p = {x:x for x in nodes}

    def find(self, x):
        if self.p[x]!=x:
            self.p[x]=self.find(self.p[x])
        return self.p[x]

    def union(self, a, b):
        a,b=self.find(a),self.find(b)
        if a!=b:
            self.p[max(a,b)]=min(a,b)


def visible_reject(pair, nodes, mode='keys'):
    """Conventional exact functional-key conflict/label compatibility baseline.

    No gold identity, answer, or intervention flag is accessible here.
    """
    a,b=(nodes[x] for x in pair)
    if a['kind']!=b['kind']:
        return True
    if mode=='labels':
        return not bool({norm(x) for x in a['aliases']} & {norm(x) for x in b['aliases']})
    for k in a.get('keys',{}).keys() & b.get('keys',{}).keys():
        av,bv=set(a['keys'][k]),set(b['keys'][k])
        if av and bv and not av & bv:
            return True
    return False


def synthetic():
    nodes, facts, links, questions, gold = {}, [], [], [], {}
    names=['Aster','Birch','Cedar','Dahlia','Elm','Fern','Grove','Hazel','Iris','Juniper',
           'Kestrel','Laurel','Maple','Nectar','Orchid','Pine','Quartz','Rowan','Sage','Thyme',
           'Umber','Violet','Willow','Xenia']
    for i,name in enumerate(names):
        qid=f'S{i:02d}'
        anchor=f'A:person{i}'
        left=f'A:org{i}'
        good=f'B:org{i}'
        bad=f'B:homonym{i}'
        offa,offb=f'A:off{i}',f'B:off{i}'
        city,badcity=f'B:city{i}',f'B:othercity{i}'
        # All identity keys are public input attributes, never evaluative labels.
        key_good={'registration_id':[f'R{i:03d}']} if i%3!=2 else {}
        key_bad={'registration_id':[f'Z{i:03d}']} if i%3!=2 else {}
        for eid,label,kind,keys in [(anchor,f'{name} Chen','PERSON',{}),
                (left,f'{name} Institute','ORG',key_good),(good,f'{name} Institute','ORG',key_good),
                (bad,f'{name} Institute','ORG',key_bad),(city,f'{name} City','CITY',{}),
                (badcity,f'New {name} City','CITY',{}),(offa,f'{name} Remote','ORG',key_good),
                (offb,f'{name} Remote','ORG',key_bad)]:
            nodes[eid]=dict(label=label,aliases=[label],kind=kind,keys=keys)
        def add(fid,s,p,o,src):
            facts.append(dict(id=fid,s=s,p=p,o=o,source=src))
        add(qid+'a',anchor,'directs',left,'A')
        add(qid+'b',good,'based_in',city,'B')
        add(qid+'c',bad,'based_in',badcity,'B')
        # Non-bridge control lives in a disconnected component.
        add(qid+'d',offa,'mentions',offa,'A')
        add(qid+'e',offb,'mentions',offb,'B')
        links.append([left,good])
        questions.append(dict(id=qid,anchor=anchor,question=f'Which city is the {name} Institute directed by {name} Chen based in?',
                              relations=['directs','based_in'],proposed_extra=[left,bad],nonbridge=[offa,offb]))
        # Balanced equal-length alternatives remove the systematic "New" cue.
        north,south=f'{name} North',f'{name} South'
        if random.Random(101+i).random()<.5:north,south=south,north
        nodes[city]['label']=north;nodes[city]['aliases']=[north]
        nodes[badcity]['label']=south;nodes[badcity]['aliases']=[south]
        gold[qid]=dict(answer=city,proofs=[[qid+'a',qid+'b']],identity_group={left:f'org{i}',good:f'org{i}',bad:f'other{i}'})
    # Replace role-bearing internal IDs and systematic fact suffixes before any
    # method runs. Public IDs must not reveal "good", "homonym", or answer roles.
    rng=random.Random(7119)
    idmap={x:x.split(':')[0]+':'+f'{rng.getrandbits(64):016x}' for x in nodes}
    fmap={f['id']:'f'+f'{rng.getrandbits(64):016x}' for f in facts}
    nodes={idmap[k]:v for k,v in nodes.items()}
    for f in facts:
        f.update(id=fmap[f['id']],s=idmap[f['s']],o=idmap[f['o']])
    links=[[idmap[x] for x in p] for p in links]
    for q in questions:
        q['anchor']=idmap[q['anchor']]
        q['proposed_extra']=[idmap[x] for x in q['proposed_extra']]
        q['nonbridge']=[idmap[x] for x in q['nonbridge']]
        g=gold[q['id']]
        g['answer']=idmap[g['answer']]
        g['proofs']=[[fmap[f] for f in p] for p in g['proofs']]
        g['identity_group']={idmap[k]:v for k,v in g['identity_group'].items()}
    return dict(track='synthetic_known_world',nodes=nodes,facts=facts,base_links=links,questions=questions),gold


def prepare():
    RUN.mkdir(parents=True,exist_ok=True)
    corpus,gold=synthetic()
    write(RUN/'synthetic/input.json',corpus)
    write(RUN/'eval_only/synthetic_gold.json',gold)
    protected=[ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/kg/networkx_impl.py',
               ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml']
    protocol=dict(date='2026-10-18',version='v2_opaque_ids_balanced_labels',seeds=[17,29,43],rates=[0,.25,.5,1],context_chunks=2,
        total_context_token_cap=2048,top_k=4,conditions=['Clean','Noisy','CorrectMerge','NonBridge'],
        methods=['A_original','B_source_labels','C_bge_rerank','D_validate_refill','E_key_fusion','F_oracle'],
        root=str(ROOT),protected_sha256={str(p.relative_to(ROOT)):sha(p) for p in protected},
        reader_gate='Only after offline repeated contamination; questions S00-S05 fixed by ID, seed17/rate1, all A-F plus Clean A; greedy local Qwen3-0.6B, 64 output tokens; deduplicate identical contexts.',
        supersedes='v1 exploratory sanity output excluded: role-bearing IDs and New prefix were construction artifacts.',
        data_note='Synthetic truth is by construction; real OpenEA validation, if prepared, is separate.',
        original_adapter='Native MiniRAG 2-hop / voting / path2chunk / final context; exact supplied anchor, lexical BM25 vector adapter; no claim of original embedding performance.',
        control_note='CorrectMerge rebuilds source-local graph with correct links; count matches false links but graph equals Clean (sanity, not independent samples).')
    write(RUN/'protocol.json',protocol)
    print('Prepared synthetic',len(corpus['questions']),flush=True)


def serialize_fact(f,nodes):
    def describe(e):
        n=nodes[e]
        keys='; '.join(k+'='+','.join(v) for k,v in sorted(n.get('keys',{}).items()))
        return f"{n['label']} [local={e}"+(f'; {keys}' if keys else '')+']'
    return f"FACT {f['id']} SOURCE {f['source']}: {describe(f['s'])} --{f['p']}--> {describe(f['o'])}."


def native_runtime():
    env=load_original_path2chunk(ROOT/'minirag').runtime
    env.update(io=io,csv=csv)
    enc=init_tokens()
    env['encode_string_by_tiktoken']=lambda s:enc.encode(s,disallowed_special=())
    functions((ROOT/'minirag/utils.py').read_text(encoding='utf-8'),
              ['truncate_list_by_token_size','list_of_list_to_csv'],env,'original/utils.py')
    functions((ROOT/'minirag/operate.py').read_text(encoding='utf-8'),['_build_mini_query_context'],env,'original/operate.py')
    # Extract exactly the original neighborhood method, without importing storage/model stacks.
    tree=ast.parse((ROOT/'minirag/kg/networkx_impl.py').read_text(encoding='utf-8'))
    method=next(n for c in tree.body if isinstance(c,ast.ClassDef) for n in c.body
                if isinstance(n,ast.AsyncFunctionDef) and n.name=='get_neighbors_within_k_hops')
    method=copy.deepcopy(method)
    method.returns=None
    for arg in method.args.args:
        arg.annotation=None
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'original/networkx_impl.py','exec'),env)
    return env,enc


class Graph:
    def __init__(self,corpus,links,env,order_seed):
        import networkx as nx
        self.nodes=corpus['nodes']
        self.uf=UF(self.nodes)
        for a,b in links:
            self.uf.union(a,b)
        self._graph=nx.Graph()
        self.facts={x['id']:x for x in corpus['facts']}
        self.chunks={x['id']:dict(content=serialize_fact(x,self.nodes)) for x in corpus['facts']}
        self.local_by_canonical=defaultdict(list)
        for eid in self.nodes:
            self.local_by_canonical[self.uf.find(eid)].append(eid)
        facts=list(corpus['facts'])
        random.Random(order_seed).shuffle(facts)
        for cid,locals_ in sorted(self.local_by_canonical.items()):
            incident=[f['id'] for f in facts if f['s'] in locals_ or f['o'] in locals_]
            label=' / '.join(dict.fromkeys(self.nodes[x]['label'] for x in locals_))
            self._graph.add_node(cid,entity_type=self.nodes[locals_[0]]['kind'],description=label,
                                 source_id='<SEP>'.join(incident))
        for f in facts:
            a,b=self.uf.find(f['s']),self.uf.find(f['o'])
            prior=self._graph.get_edge_data(a,b,{})
            ids=prior.get('source_id','').split('<SEP>') if prior else []
            self._graph.add_edge(a,b,source_id='<SEP>'.join(ids+[f['id']]),weight=prior.get('weight',0)+1,
                                 description=f['p'],keywords=f['p'])
        self.env=env
        self.trace=[]

    async def has_node(self,x):return self._graph.has_node(x)
    async def get_node(self,x):return self._graph.nodes.get(x)
    async def get_edge(self,a,b):return self._graph.get_edge_data(a,b)
    async def get_node_from_types(self,types):
        return [dict(d,entity_name=k) for k,d in self._graph.nodes(data=True) if d['entity_type'] in types]
    async def get_neighbors_within_k_hops(self,x,k):
        value=await self.env['get_neighbors_within_k_hops'](self,x,k)
        self.trace.extend([list(p) for p in value])
        return value


class Store:
    def __init__(self,g,kind):self.g,self.kind=g,kind
    async def get_by_id(self,k):return self.g.chunks.get(k)
    async def query(self,q,top_k):
        if self.kind=='name':
            # q is an explicit source-local anchor supplied identically in all arms.
            return [dict(entity_name=self.g.uf.find(q),distance=1.)]
        if self.kind=='chunks':
            ids=list(self.g.chunks)
            scores=bm25(q,[self.g.chunks[i]['content'] for i in ids])
            return [dict(id=ids[i],distance=scores[i]) for i in sorted(range(len(ids)),key=lambda i:(-scores[i],ids[i]))[:top_k]]
        edges=list(self.g._graph.edges(data=True))
        scores=bm25(q,[d['description']+' '+self.g._graph.nodes[a]['description']+' '+self.g._graph.nodes[b]['description'] for a,b,d in edges])
        return [dict(src_id=edges[i][0],tgt_id=edges[i][1],distance=scores[i])
                for i in sorted(range(len(edges)),key=lambda i:(-scores[i],i))[:top_k]]


async def retrieve(corpus,links,q,env,seed):
    g=Graph(corpus,links,env,seed)
    store=lambda kind:Store(g,kind)
    context=await env['_build_mini_query_context']([q['anchor']],q.get('target_types',['CITY']),q['question'],g,
            store('name'),store('name'),store('edges'),store('chunks'),store('chunks'),None,
            SimpleNamespace(top_k=4,max_token_for_node_context=512))
    ids=[]
    if context:
        for f in corpus['facts']:
            if f"FACT {f['id']} SOURCE" in context:ids.append(f['id'])
    return g,dict(context=context or '',selected=ids,native_paths=g.trace)


def paths(corpus,g,q):
    """Enumerate directed, query-predicate-compatible two-edge paths with local provenance."""
    first=[f for f in corpus['facts'] if f['s']==q['anchor'] and f['p']==q['relations'][0]]
    result=[]
    for a in first:
        for b in corpus['facts']:
            if b['p']==q['relations'][1] and g.uf.find(a['o'])==g.uf.find(b['s']):
                result.append(dict(id=a['id']+'|'+b['id'],facts=[a['id'],b['id']],join=[a['o'],b['s']],
                                   endpoint=b['o'],cross_source=a['source']!=b['source'],
                                   text=serialize_fact(a,corpus['nodes'])+'\n'+serialize_fact(b,corpus['nodes'])))
    return result


def pack_path_order(ps,g,enc):
    chosen=[]
    for p in ps:
        proposed=list(dict.fromkeys(chosen+p['facts']))
        text='\n'.join(g.chunks[i]['content'] for i in proposed)
        if len(proposed)<=2 and len(enc.encode(text,disallowed_special=()))<=2048:
            chosen=proposed
    return chosen


def bge_score(corpus,seed=17):
    import torch
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    torch.set_num_threads(4)
    modelroot=Path.home()/'.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots'
    modelpath=next(modelroot.iterdir())
    tokenizer=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False).eval()
    env,enc=native_runtime()
    links=corpus['base_links']+[q['proposed_extra'] for q in corpus['questions']]
    g=Graph(corpus,links,env,seed)
    pairs=[]
    for q in corpus['questions']:
        for p in paths(corpus,g,q):pairs.append((q['id'],p['id'],q['question'],p['text']))
    scores={}
    start=time.perf_counter()
    for n in range(0,len(pairs),4):
        batch=pairs[n:n+4]
        inputs=tokenizer([(x[2],x[3]) for x in batch],padding=True,truncation=True,max_length=512,return_tensors='pt')
        with torch.inference_mode():values=model(**inputs).logits.view(-1).tolist()
        for x,v in zip(batch,values):scores[x[0]+'::'+x[1]]=v
        print('BGE',n+len(batch),'/',len(pairs),flush=True)
    return dict(scores=scores,seconds=time.perf_counter()-start,pairs=len(pairs),max_length=512,
                model=str(modelpath),weights_sha256=sha(modelpath/'model.safetensors'))


def select(track):
    corpus=read(RUN/track/'input.json')
    protocol=read(RUN/'protocol.json')
    # No eval_only file is read on this path.
    env,enc=native_runtime()
    scorepath=RUN/track/'bge_scores.json'
    if not scorepath.exists():write(scorepath,bge_score(corpus))
    bge=read(scorepath)
    rows=[]
    interventions=[]
    for seed in protocol['seeds']:
        order=list(range(len(corpus['questions'])))
        random.Random(seed).shuffle(order)
        for rate in protocol['rates']:
            selected=set(order[:round(rate*len(order))])
            for condition in protocol['conditions']:
                extras=[q['proposed_extra'] for i,q in enumerate(corpus['questions']) if i in selected] if condition=='Noisy' else []
                if condition=='NonBridge':extras=[q['nonbridge'] for i,q in enumerate(corpus['questions']) if i in selected]
                if condition=='CorrectMerge':extras=[corpus['base_links'][i] for i in sorted(selected)]
                links=corpus['base_links']+extras
                interventions.append(dict(seed=seed,rate=rate,condition=condition,extra_links=extras))
                for q in corpus['questions']:
                    start=time.perf_counter()
                    g,native=asyncio.run(retrieve(corpus,links,q,env,seed))
                    candidates=paths(corpus,g,q)
                    row=dict(track=track,seed=seed,rate=rate,condition=condition,qid=q['id'],
                             candidates=candidates,native=native,extra_links=extras,methods={})
                    base=native['selected']
                    row['methods']['A_original']=dict(selected=base,seconds=time.perf_counter()-start)
                    start=time.perf_counter()
                    rejected_ids={fid for p in candidates if visible_reject(p['join'],corpus['nodes'],'labels') for fid in p['facts'][1:]}
                    row['methods']['B_source_labels']=dict(selected=[i for i in base if i not in rejected_ids],seconds=time.perf_counter()-start)
                    ranked=sorted(candidates,key=lambda p:(-bge['scores'][q['id']+'::'+p['id']],p['id']))
                    row['methods']['C_bge_rerank']=dict(selected=pack_path_order(ranked,g,enc),seconds=bge['seconds']*len(candidates)/bge['pairs'],
                                                      bge_pairs=len(candidates))
                    # Query-time validation uses only public keys. Re-run the ORIGINAL
                    # retrieval after removing the same bad links as the early baseline.
                    for method,scope in [('D_validate_refill','query_local'),('E_key_fusion','global')]:
                        start=time.perf_counter()
                        relevant=set(x for p in candidates for x in p['join'])
                        rejected=[p for p in links if (scope=='global' or any(e in relevant for e in p))
                                  and visible_reject(p,corpus['nodes'])]
                        fixed=[p for p in links if p not in rejected]
                        _,repaired=asyncio.run(retrieve(corpus,fixed,q,env,seed))
                        row['methods'][method]=dict(selected=repaired['selected'],rejected_links=rejected,
                            native_paths=repaired['native_paths'],seconds=time.perf_counter()-start)
                    for v in row['methods'].values():
                        text='\n'.join(g.chunks[i]['content'] for i in v['selected'])
                        v['context_tokens']=len(enc.encode(text,disallowed_special=()))
                        assert len(v['selected'])<=2 and v['context_tokens']<=2048
                    rows.append(row)
                print(track,seed,rate,condition,flush=True)
    write(RUN/track/'interventions.json',interventions)
    write(RUN/track/'selections.json',rows)
    write(RUN/track/'selection_seal.json',dict(input_sha256=sha(RUN/track/'input.json'),
        selections_sha256=sha(RUN/track/'selections.json'),protocol_sha256=sha(RUN/'protocol.json'),
        code_sha256=sha(Path(__file__)),gold_loaded=False))


def evaluate(track):
    seal=read(RUN/track/'selection_seal.json')
    assert sha(RUN/track/'selections.json')==seal['selections_sha256']
    corpus=read(RUN/track/'input.json')
    gold=read(RUN/'eval_only'/f'{track}_gold.json')
    rows=read(RUN/track/'selections.json')
    env,enc=native_runtime()
    groups=defaultdict(list)
    traces=[]
    for row in rows:
        q=next(q for q in corpus['questions'] if q['id']==row['qid'])
        truth=gold[q['id']]
        g,native=asyncio.run(retrieve(corpus,corpus['base_links'],q,env,row['seed']))
        row['methods']['F_oracle']=dict(selected=native['selected'],seconds=0.,
            context_tokens=len(enc.encode('\n'.join(g.chunks[i]['content'] for i in native['selected']),disallowed_special=())))
        goldpath={tuple(p) for p in truth['proofs']}
        ps=row['candidates']
        for p in ps:
            # Synthetic world: exact identities known by construction. Real world:
            # falsity means contradicts benchmark identity equivalence, not every
            # possible real-world answer is known false.
            p['valid_join']=p['join'][0]==p['join'][1] or truth['identity_group'].get(p['join'][0],p['join'][0])==truth['identity_group'].get(p['join'][1],p['join'][1])
        false=[p for p in ps if not p['valid_join']]
        for method,result in row['methods'].items():
            selected=set(result['selected'])
            complete=any(set(p)<=selected for p in truth['proofs'])
            contamination=[p for p in false if set(p['facts'])<=selected]
            proof=truth['proofs'][0]
            metric=dict(complete=int(complete),recall=len(selected&set(proof))/len(proof),
                false_context=int(bool(contamination)),false_candidates=len(false),candidates=len(ps),
                native_false_paths=sum(any(list(a)==p or list(reversed(a))==p for p in row['native']['native_paths'])
                    for a in []), # explicit original-path incidence computed below
                context_tokens=result['context_tokens'],seconds=result['seconds'])
            # Check a false directed assertion pair also occurs as a native two-hop node path.
            uf=UF(corpus['nodes'])
            for link in corpus['base_links']+row['extra_links']:uf.union(*link)
            factmap={f['id']:f for f in corpus['facts']}
            native_set={tuple(p) for p in row['native']['native_paths']}
            metric['native_false_paths']=sum(tuple(uf.find(x) for x in [factmap[p['facts'][0]]['s'],p['join'][0],p['endpoint']]) in native_set for p in false)
            groups[(row['condition'],row['rate'],method)].append(metric)
        if row['condition']=='Noisy' and row['rate']==1 and row['seed']==17:
            traces.append(dict(qid=q['id'],question=q['question'],gold=truth,candidates=ps,
                methods=row['methods'],native_paths=row['native']['native_paths'],
                direct_cause=q['proposed_extra']))
    summary=[]
    for (condition,rate,method),metrics in sorted(groups.items()):
        summary.append(dict(condition=condition,rate=rate,method=method,n=len(metrics),
            **{k:sum(m[k] for m in metrics)/len(metrics) for k in metrics[0]}))
    write(RUN/track/'metrics.json',summary)
    write(RUN/track/'causal_cases.json',traces)
    write(RUN/track/'evaluated_rows.json',rows)
    # Protect the original algorithm/index from unintended writes.
    assert all(sha(ROOT/p)==h for p,h in read(RUN/'protocol.json')['protected_sha256'].items())
    print(json.dumps([x for x in summary if x['condition']=='Noisy' and x['rate']==1],indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['prepare','select','evaluate'])
    parser.add_argument('--track',default='synthetic')
    args=parser.parse_args()
    if args.stage=='prepare':prepare()
    elif args.stage=='select':select(args.track)
    else:evaluate(args.track)
