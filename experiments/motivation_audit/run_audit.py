"""Frozen-candidate original MiniRAG retrieval, graph-only perturbations, no generation.

Loads exact local function ASTs to avoid package initialization/index writes.
No repaired implementation is used. Gold is opened by scoring AFTER retrieval.
"""
import argparse, ast, asyncio, copy, csv, gzip, hashlib, io, json, os, random, re, sys, time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import networkx as nx
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'research/graph_replay'))
from runtime import functions
SEP='<SEP>'
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p,v):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(v): return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def file_sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def gz(p,v):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    with gzip.open(p,'wt',encoding='utf-8') as f: json.dump(v,f,ensure_ascii=False)
def qpublic():
    return [{'id':qid,'question':q['question']} for qid,q in read(ROOT/'dataset/LiHua-World/qa/query_set.json').items() if q['type']=='Multi']
def gload(): return nx.read_graphml(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml')
def fingerprint():
    paths=list((ROOT/'LiHua-World-bge-m3').glob('*.json'))+list((ROOT/'LiHua-World-bge-m3').glob('*.graphml'))
    paths+=list((ROOT/'minirag').glob('*.py'))+[ROOT/'minirag/kg/networkx_impl.py',ROOT/'minirag/kg/nano_vector_db_impl.py',ROOT/'logs/Default_output.csv']
    return {str(p.relative_to(ROOT)):file_sha(p) for p in paths}

def candidates(limit=None):
    from dotenv import dotenv_values
    from transformers import AutoTokenizer,AutoModel
    from nano_vectordb import NanoVectorDB
    import torch
    folder=OUT/'candidates'; folder.mkdir(exist_ok=True)
    cfg=dotenv_values(ROOT/'.env',encoding='utf-8-sig')
    qs=qpublic()[:limit]; parsed=[]
    for q in qs:
        p=OUT/'query_parsing_authorized'/f'{q["id"]}.json'
        if not p.exists(): continue
        receipt=read(p)
        if receipt['status']!='returned': continue
        assert receipt['question']==q['question']
        if not (folder/f'{q["id"]}.json').exists(): parsed.append((q,receipt))
    if not parsed: print('no pending parsed queries',flush=True); return
    tokenizer=AutoTokenizer.from_pretrained(cfg['EMBEDDING_MODEL_PATH'],local_files_only=True)
    model=AutoModel.from_pretrained(cfg['EMBEDDING_MODEL_PATH'],local_files_only=True).to(cfg.get('EMBEDDING_DEVICE','cpu')).eval()
    torch.set_num_threads(4)
    dbs={name:NanoVectorDB(1024,storage_file=str(ROOT/f'LiHua-World-bge-m3/vdb_{name}.json')) for name in ['entities_name','relationships','chunks']}
    cache={}
    def encode(text):
        if text not in cache:
            inp=tokenizer([text],padding=True,truncation=True,max_length=int(cfg.get('EMBEDDING_MAX_TOKENS','8192')),return_tensors='pt').to(model.device)
            with torch.inference_mode(): v=torch.nn.functional.normalize(model(**inp).last_hidden_state[:,0],p=2,dim=1)
            cache[text]=v.cpu().float().numpy()[0]
        return cache[text]
    def query(name,text,k):
        vals=dbs[name].query(query=encode(text),top_k=k,better_than_threshold=0.2)
        return [{**x,'__metrics__':float(x['__metrics__']),'id':x['__id__'],'distance':float(x['__metrics__'])} for x in vals]
    for q,p in parsed:
        entities=p['entities_from_query']; assert len(entities)<=5
        c={'id':q['id'],'question':q['question'],'entities_from_query':entities,
           'answer_type_keywords':p['answer_type_keywords'], 'query_parser_receipt_sha256':file_sha(OUT/'query_parsing_authorized'/f'{q["id"]}.json'),
           'entity_results':{e:query('entities_name',e,60) for e in entities},
           'relationship_results':query('relationships',q['question'],len(entities)*60),
           'chunk_results':query('chunks',q['question'],30),'embedding':'local BGE-M3 normalized CLS 1024, float32, CPU',
           'top_k':60,'threshold':0.2}
        dump(folder/f'{q["id"]}.json',c); print('candidates',q['id'],flush=True)

class Graph:
    def __init__(self,graph): self._graph=graph
    async def get_node(self,key): return self._graph.nodes.get(key)
    async def get_edge(self,a,b): return self._graph.edges.get((a,b))
    async def has_node(self,key): return self._graph.has_node(key)
    async def get_node_from_types(self,types):
        return [{**d,'entity_name':n} for n,d in self._graph.nodes(data=True) if d['entity_type'].strip('"') in types]

def runtime():
    import tiktoken
    from nltk.metrics import edit_distance
    env={'asyncio':asyncio,'Counter':Counter,'copy':copy,'re':re,'io':io,'csv':csv,'tiktoken':tiktoken,'ENCODER':None,'edit_distance':edit_distance,'GRAPH_FIELD_SEP':SEP}
    functions((ROOT/'minirag/utils.py').read_text(encoding='utf-8'),
       ['is_continuous_subsequence','merge_tuples','count_elements_in_tuple','cal_path_score_list','edge_vote_path',
        'calculate_similarity','split_string_by_multi_markers','encode_string_by_tiktoken','truncate_list_by_token_size','list_of_list_to_csv'],env,'minirag/utils.py')
    functions((ROOT/'minirag/operate.py').read_text(encoding='utf-8'),
       ['path2chunk','scorednode2chunk','kwd2chunk','_build_mini_query_context'],env,'minirag/operate.py')
    # Load the actual storage neighbor method, retaining GraphML edge enumeration.
    tree=ast.parse((ROOT/'minirag/kg/networkx_impl.py').read_text(encoding='utf-8'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NetworkXStorage')
    method=next(n for n in cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='get_neighbors_within_k_hops')
    method.returns=None
    for a in method.args.args: a.annotation=None
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'networkx_impl.py','exec'),env)
    Graph.get_neighbors_within_k_hops=env['get_neighbors_within_k_hops']
    return env

class VDB:
    def __init__(self,rows): self.rows=rows
    async def query(self,text,top_k):
        vals=self.rows[text] if isinstance(self.rows,dict) else self.rows
        return copy.deepcopy(vals[:top_k])
class KV:
    def __init__(self,rows): self.rows=rows
    async def get_by_id(self,key): return self.rows.get(key)

async def retrieve(c,graph,env,chunks,save_path=None):
    observed={}; original_path2chunk=env['path2chunk']; original_kwd=env['kwd2chunk']
    async def observe(paths,g,pairs,query,max_chunks=5):
        observed['scored_paths']={k:{'Score':v['Score'],'Path':[[list(p),s] for p,s in v['Path'].items()]} for k,v in paths.items()}
        observed['pairs_append']=[[list(p),v] for p,v in pairs.items()]
        observed['last_paths']={k:list(next(reversed(v['Path']))) if v['Path'] else [] for k,v in paths.items()}
        result=await original_path2chunk(paths,g,pairs,query,max_chunks=max_chunks)
        observed['anchor_chunks']=copy.deepcopy(result)
        return result
    def observe_kwd(data,ids,chunk_nums):
        result=original_kwd(data,ids,chunk_nums); observed['selected_chunk_ids']=result; return result
    env['path2chunk']=observe; env['kwd2chunk']=observe_kwd
    started=time.monotonic()
    try:
        context=await env['_build_mini_query_context'](c['entities_from_query'],c['answer_type_keywords'],c['question'],Graph(graph),None,
           VDB(c['entity_results']),VDB(c['relationship_results']),VDB(c['chunk_results']),KV(chunks),None,
           SimpleNamespace(top_k=60,max_token_for_node_context=500))
    finally: env['path2chunk']=original_path2chunk; env['kwd2chunk']=original_kwd
    observed.update(id=c['id'],question=c['question'],entities_from_query=c['entities_from_query'],answer_type_keywords=c['answer_type_keywords'],
                   final_context=context,elapsed_seconds=time.monotonic()-started,generated_answer=None)
    if save_path: gz(save_path,observed)
    return observed

def score(q,trace,chunks):
    wanted=set(str(q['evidence']).split('<and>')); selected=trace.get('selected_chunk_ids',[])
    docs={chunks[c]['full_doc_id'] for c in selected}
    doc_times={d:set() for d in docs}
    for c in chunks.values():
        if c['full_doc_id'] in docs: doc_times[c['full_doc_id']].update(re.findall(r'^Time:\s*(\S+)',c['content'],re.M))
    times=set().union(*doc_times.values()) if doc_times else set()
    hits=len(wanted&times); recall=hits/len(wanted)
    precision=len([d for d,ts in doc_times.items() if ts&wanted])/len(docs) if docs else 0
    return {'recall':recall,'precision':precision,'f1':2*recall*precision/(recall+precision) if recall+precision else 0,
       'gold_evidence':sorted(wanted),'selected_doc_ids':sorted(docs),'hit_evidence':sorted(wanted&times),'selected_count':len(selected)}

def inject(original,kind,ratio,seed,anchor_names,chunks):
    graph=copy.deepcopy(original); rng=random.Random(seed); n=round(original.number_of_edges()*ratio)
    assert all(list(original[node])==list(graph[node]) for node in original)
    assert not any('AUDIT_SYNTHETIC_EVENT_' in row['content'] for row in chunks.values())
    names=list(original.nodes); sources={e:set(d['source_id'].split(SEP)) for e,d in original.nodes(data=True)}
    docs={e:{chunks[s]['full_doc_id'] for s in ss if s in chunks} for e,ss in sources.items()}
    # Require zero shared source documents: conservative unsupported-association fixture.
    # No gold answer/evidence is consulted in edge construction.
    starts=[a for a in anchor_names if a in graph] if kind=='targeted' else names
    added=[]; tries=0
    while len(added)<n and tries<max(10000,n*1000):
        tries+=1; a=rng.choice(starts); b=rng.choice(names)
        if a==b or graph.has_edge(a,b) or docs[a]&docs[b]: continue
        attrs={'weight':1.0,'description':f'[CONTROLLED UNSUPPORTED ASSOCIATION] {a} and {b} co-organized AUDIT_SYNTHETIC_EVENT_{seed}.',
               'keywords':'controlled unsupported association','source_id':''}
        graph.add_edge(a,b,**attrs); added.append({'src_id':a,'tgt_id':b,**attrs,'shared_source_documents':0})
    return graph,added

async def run(limit=8,all_clean=False,config_index=None,start_index=0):
    OUT.mkdir(exist_ok=True); before=fingerprint(); dump(OUT/'input_hashes_before.json',before)
    original=gload(); chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json'); env=runtime()
    available=[q for q in qpublic() if (OUT/'candidates'/f'{q["id"]}.json').exists()]
    qs=available[start_index:start_index+limit]; assert qs
    clean={}; used=Counter()
    for q in qs:
        c=read(OUT/'candidates'/f'{q["id"]}.json'); p=OUT/'traces/clean'/f'{q["id"]}.json.gz'
        if p.exists():
            with gzip.open(p,'rt',encoding='utf-8') as f: t=json.load(f)
        else: t=await retrieve(c,original,env,chunks,p)
        clean[q['id']]=t
        for v in t['scored_paths'].values():
            for path,_ in v['Path']:
                for a,b in zip(path,path[1:]): used[tuple(sorted([a,b]))]+=1
        print('clean',q['id'],round(t['elapsed_seconds'],2),flush=True)
    if config_index is None and start_index==0:
        dump(OUT/'clean_used_edges.json',[{'src_id':a,'tgt_id':b,'path_occurrences':n} for (a,b),n in used.items()])
        with (OUT/'traces/clean.jsonl').open('w',encoding='utf-8') as f:
            for qid,t in clean.items(): f.write(json.dumps({k:v for k,v in t.items() if k not in ['scored_paths','pairs_append']},ensure_ascii=False)+'\n')
    # Gold fields are consumed here only for post-retrieval scoring. qpublic()
    # earlier opens the source JSON but returns only ID/question/type selection.
    gold=read(ROOT/'dataset/LiHua-World/qa/query_set.json'); rows=[]
    def record(arm,qid,t,edges,seed,ratio):
        base=clean[qid]; m=score(gold[qid],t,chunks); bm=score(gold[qid],base,chunks)
        eset={tuple(sorted((e['src_id'],e['tgt_id']))) for e in edges}
        used_paths=0; used_last=0
        for v in t['scored_paths'].values():
            for path,_ in v['Path']: used_paths+=any(tuple(sorted(pair)) in eset for pair in zip(path,path[1:]))
        for path in t['last_paths'].values(): used_last+=any(tuple(sorted(pair)) in eset for pair in zip(path,path[1:]))
        row={'config':arm,'query_id':qid,'ratio':ratio,'seed':seed,'injected_edges':len(edges),
             **m,'clean_recall':bm['recall'],'recall_delta':m['recall']-bm['recall'],
             'selected_changed':base.get('selected_chunk_ids')!=t.get('selected_chunk_ids'),
             'selected_set_changed':set(base.get('selected_chunk_ids',[]))!=set(t.get('selected_chunk_ids',[])),
             'last_paths_changed':base['last_paths']!=t['last_paths'],'candidate_paths_changed':sha(base['scored_paths'])!=sha(t['scored_paths']),
             'injected_path_count':used_paths,'injected_last_path_count':used_last,
             'clean_chunk_ids':base.get('selected_chunk_ids',[]),'noisy_chunk_ids':t.get('selected_chunk_ids',[]),
             'gold_answer':gold[qid]['answer'],'generated_answer':'N/A: not run','answer_f1':'N/A','llm_calls_this_retrieval':0,
             'path_sort_change':'N/A: original mini has no explicit path sort','cause':'last-path/source-selection change' if base.get('selected_chunk_ids')!=t.get('selected_chunk_ids') else 'no selected chunk change'}
        rows.append(row)
    for qid,t in clean.items(): record('clean',qid,t,[],0,0)
    if not all_clean:
        anchors=list(dict.fromkeys(r['entity_name'] for q in qs for vals in read(OUT/'candidates'/f'{q["id"]}.json')['entity_results'].values() for r in vals))
        setting_number=-1
        for kind in ['random','targeted']:
            for ratio in [0.005,0.01,0.02,0.05]:
                for seed in [0,1,2]:
                    setting_number+=1
                    if config_index is not None and setting_number!=config_index: continue
                    graph,edges=inject(original,kind,ratio,seed,anchors,chunks); name=f'{kind}_{ratio}_{seed}'
                    folder=OUT/'graphs'/name; folder.mkdir(parents=True,exist_ok=True)
                    nx.write_graphml(graph,folder/'topology.graphml'); dump(folder/'injected_edges.json',edges)
                    # Separate wrong-source arm, keeping ALL vectors unchanged.
                    # NetworkX Graph.copy() may reorder adjacency after edge injection.
                    # Deepcopy preserves enumeration, isolating the source attribute.
                    source_graph=copy.deepcopy(graph); arbitrary=next(iter(chunks))
                    for e in edges: source_graph[e['src_id']][e['tgt_id']]['source_id']=arbitrary
                    nx.write_graphml(source_graph,folder/'wrong_source.graphml')
                    for q in qs:
                        c=read(OUT/'candidates'/f'{q["id"]}.json'); p=OUT/'traces'/name/f'{q["id"]}.json.gz'
                        if p.exists():
                            with gzip.open(p,'rt',encoding='utf-8') as f: t=json.load(f)
                        else: t=await retrieve(c,graph,env,chunks,p)
                        record(kind+'_topology',q['id'],t,edges,seed,ratio)
                        # Verify using native path2chunk read logs: new edges are absent
                        # from frozen relationship VDB, hence source metadata cannot be read.
                        new_keys={tuple(sorted([e['src_id'],e['tgt_id']])) for e in edges}
                        voted={tuple(sorted(pair)) for _,pairs in t['pairs_append'] for pair in pairs}
                        assert not (new_keys&voted)
                        # Execute separate source arm at first query of every setting;
                        # exact context, paths and chunks must match topology arm.
                        if q==qs[0]:
                            previous=OUT/'traces'/(name+'_wrong_source')/f'{q["id"]}.json.gz'
                            if previous.exists():
                                archived=previous.with_name(previous.name+'.prior-copy-order-diagnostic')
                                if not archived.exists(): previous.rename(archived)
                            t2=await retrieve(c,source_graph,env,chunks,OUT/'traces'/(name+'_wrong_source')/f'{q["id"]}.json.gz')
                            assert t2['final_context']==t['final_context'] and t2['scored_paths']==t['scored_paths']
                            record(kind+'_wrong_source',q['id'],t2,edges,seed,ratio)
                    print('finished',name,flush=True)
    dest=OUT/(f'workers/results_{config_index}.json' if config_index is not None else f'clean_part_{start_index}.json' if all_clean else 'results.json'); dump(dest,rows)
    if not all_clean and config_index is None:
        with (OUT/'04_clean_vs_noisy.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
            for row in rows: w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()})
    after=fingerprint(); dump(OUT/(f'workers/hashes_{config_index}.json' if config_index is not None else 'input_hashes_after.json'),after); assert before==after,'Original input changed!'
    print('DONE',len(rows),'paired records; originals unchanged',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['candidates','run','batch']);p.add_argument('--limit',type=int,default=8);p.add_argument('--all-clean',action='store_true');p.add_argument('--config-index',type=int);p.add_argument('--start-index',type=int,default=0)
    a=p.parse_args()
    if a.phase=='candidates': candidates(a.limit if not a.all_clean else None)
    elif a.phase=='run': asyncio.run(run(a.limit,a.all_clean,a.config_index,a.start_index))
    else:
        import subprocess
        folder=OUT/'workers';folder.mkdir(exist_ok=True)
        pending=list(range(24)); running=[]
        while pending or running:
            while pending and len(running)<4:
                i=pending.pop(0)
                if (folder/f'results_{i}.json').exists(): continue
                log=(folder/f'{i}.log').open('w',encoding='utf-8')
                child=subprocess.Popen([sys.executable,__file__,'run','--limit',str(a.limit),'--config-index',str(i)],stdout=log,stderr=subprocess.STDOUT)
                running.append((i,child,log)); print('start worker',i,child.pid,flush=True)
            for item in list(running):
                i,child,log=item
                if child.poll() is not None:
                    log.close();running.remove(item);print('end worker',i,child.returncode,flush=True)
                    if child.returncode: raise RuntimeError(f'worker {i} failed; no automatic retry')
            time.sleep(2)
        rows=[]
        for i in range(24):
            r=read(folder/f'results_{i}.json'); rows.extend(x for x in r if x['config']!='clean' or i==0)
        for row in rows:
            row['selected_set_changed']=set(row['clean_chunk_ids'])!=set(row['noisy_chunk_ids'])
            row['selected_order_only_changed']=row['selected_changed'] and not row['selected_set_changed']
        dump(OUT/'results.json',rows)
        with (OUT/'04_clean_vs_noisy.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
            for row in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()})
        print('BATCH DONE',len(rows),flush=True)
