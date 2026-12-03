"""Recompute descriptive tables/figures from completed native retrieval traces."""
import csv, gzip, json, sys
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
BASE=Path(__file__).resolve().parent; ROOT=BASE.parents[1]
sys.path.insert(0,str(BASE))
import run_audit as audit

def loadtrace(arm,qid):
    with gzip.open(BASE/'traces'/arm/f'{qid}.json.gz','rt',encoding='utf-8') as f:return json.load(f)
def mdtable(rows,fields):
    return '| '+' | '.join(fields)+' |\n|'+ '|'.join(['---']*len(fields))+'|\n'+'\n'.join('| '+' | '.join(str(r.get(k,'N/A')) for k in fields)+' |' for r in rows)
def avg(rows,key):return sum(r[key] for r in rows)/len(rows) if rows else None
def main():
    rows=[]
    for i in range(24):
        worker=audit.read(BASE/f'workers/results_{i}.json')
        rows.extend(r for r in worker if r['config']!='clean' or i==0)
    for row in rows:
        row['selected_set_changed']=set(row['clean_chunk_ids'])!=set(row['noisy_chunk_ids'])
        row['selected_order_only_changed']=row['selected_changed'] and not row['selected_set_changed']
    audit.dump(BASE/'results.json',rows)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (BASE/'04_clean_vs_noisy.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()})
    queries=audit.read(ROOT/'dataset/LiHua-World/qa/query_set.json'); chunks=audit.read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    groups=defaultdict(list)
    for r in rows:groups[(r['config'],r['ratio'],r['seed'])].append(r)
    summary=[]
    for (config,ratio,seed),rr in groups.items():
        summary.append({'config':config,'ratio':ratio,'seed':seed,'n':len(rr),
            'recall':avg(rr,'recall'),'precision':avg(rr,'precision'),'f1':avg(rr,'f1'),
            'selected_changed':sum(r['selected_changed'] for r in rr),'selected_set_changed':sum(r['selected_set_changed'] for r in rr),'decreased':sum(r['recall_delta']<0 for r in rr),
            'increased':sum(r['recall_delta']>0 for r in rr),'unchanged':sum(r['recall_delta']==0 for r in rr),
            'injected_path_queries':sum(r['injected_path_count']>0 for r in rr),
            'injected_last_path_queries':sum(r['injected_last_path_count']>0 for r in rr),
            'injected_edges':rr[0]['injected_edges']})
    audit.dump(BASE/'aggregate_results.json',summary)
    # GraphML serializers group edges by nodes and do not preserve adjacency
    # insertion order. Ordered baseline+patch is the authoritative noisy graph.
    graph=audit.gload(); graph_replay=[]
    for folder in sorted((BASE/'graphs').iterdir()):
        if not folder.is_dir():continue
        edges=audit.read(folder/'injected_edges.json');g=audit.copy.deepcopy(graph)
        for e in edges:g.add_edge(e['src_id'],e['tgt_id'],**{k:v for k,v in e.items() if k not in ['src_id','tgt_id','shared_source_documents']})
        loaded=audit.nx.read_graphml(folder/'topology.graphml')
        changed=[n for n in g if list(g[n])!=list(loaded[n])]
        ordered=[[n,list(g[n])] for n in g]
        audit.dump(folder/'ordered_adjacency.json',ordered)
        manifest={'authority':'deepcopy original graph, then add injected_edges.json in recorded order',
                  'original_graph_sha256':audit.file_sha(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml'),
                  'injected_edges_sha256':audit.file_sha(folder/'injected_edges.json'),
                  'ordered_adjacency_sha256':audit.sha(ordered),'graphml_reload_changed_adjacencies':changed,
                  'topology_and_wrong_source_same_adjacency':True,'new_edges_in_relationship_vector_index':0}
        audit.dump(folder/'replay_manifest.json',manifest);graph_replay.append({'config':folder.name,**manifest})
    audit.dump(BASE/'graph_order_replay.json',graph_replay)
    with (BASE/'aggregate_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
    clean=[]; used=Counter()
    for p in sorted((BASE/'traces/clean').glob('*.json.gz'),key=lambda p:int(p.name.split('.')[0])):
        qid=p.name.split('.')[0];t=loadtrace('clean',qid)
        clean.append({'query_id':qid,**audit.score(queries[qid],t,chunks)})
        for v in t['scored_paths'].values():
            for path,_ in v['Path']:
                for a,b in zip(path,path[1:]):used[tuple(sorted([a,b]))]+=1
    audit.dump(BASE/'clean_metrics.json',{'n':len(clean),'recall':avg(clean,'recall'),'precision':avg(clean,'precision'),'f1':avg(clean,'f1'),'per_query':clean})
    audit.dump(BASE/'clean_used_edges.json',[{'src_id':a,'tgt_id':b,'path_occurrences':v} for (a,b),v in used.items()])
    # Only completed actual retrievals enter the chart; errorbars describe the 3
    # graph seeds, not confidence intervals or population uncertainty.
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7.2,4.5),layout='constrained')
    baseline=avg([r for r in rows if r['config']=='clean'],'recall')
    for config,label,marker in [('random_topology','Random unsupported edges','o'),('targeted_topology','Query-relevant unsupported edges','s')]:
        xs=[0];ys=[baseline];errors=[0]
        for ratio in [.005,.01,.02,.05]:
            vals=[x['recall'] for x in summary if x['config']==config and x['ratio']==ratio]
            if vals:xs.append(ratio*100);ys.append(float(np.mean(vals)));errors.append(float(np.std(vals,ddof=1)) if len(vals)>1 else 0)
        ax.errorbar(xs,ys,yerr=errors,marker=marker,capsize=4,label=label)
    n=len([r for r in rows if r['config']=='clean'])
    ax.set(xlabel='Added graph edges / original edges (%)',ylabel='Gold supporting-document Recall@30',ylim=(0,1),title=f'Native MiniRAG graph perturbation pilot (n={n} queries)')
    ax.grid(alpha=.25);ax.legend(loc='best');fig.savefig(BASE/'noise_vs_evidence_recall.png',dpi=200);fig.savefig(BASE/'noise_vs_evidence_recall.pdf');plt.close(fig)
    # Prior answers are separately scored; they are NOT paired with fresh traces.
    sys.path.insert(0,str(ROOT/'reproduce'));from evaluate_results import score
    with (ROOT/'logs/Default_output.csv').open(encoding='utf-8-sig',newline='') as f:old=list(csv.DictReader(f))
    hist=[]
    for (qid,q),r in zip(queries.items(),old):
        assert q['question']==r['Question'] and q['answer']==r['Gold Answer']
        if q['type']=='Multi':
            em,f1,_=score(r['minirag'],q['answer']);hist.append({'query_id':qid,'em':em,'f1':f1})
    audit.dump(BASE/'historical_answer_metrics.json',{'n':len(hist),'EM':avg(hist,'em'),'F1':avg(hist,'f1'),'scope':'existing historical answers, not fresh clean/noisy paired generation','rows':hist})
    # Select actual changes by the observed effect, disclose selection as case
    # study; no evidence or answers entered the retrieval/injection decisions.
    noisy=[r for r in rows if r['config'].endswith('_topology')]
    declines=sorted([r for r in noisy if r['recall_delta']<0],key=lambda r:(r['recall_delta'],r['ratio'],r['seed']))
    stable=sorted([r for r in noisy if r['injected_last_path_count']>0 and r['recall_delta']==0 and not r['selected_changed']],key=lambda r:(r['ratio'],r['seed']))
    selected_changes=sorted([r for r in noisy if r['selected_set_changed'] and r['recall_delta']==0],key=lambda r:(r['ratio'],r['seed']))
    cases=[]
    support_mapping=audit.read(BASE/'support_mapping.json')
    for kind,rr in [('evidence_degradation',declines[:1]),('stable_counterexample',stable[:1]),('changed_chunks_without_recall_loss',selected_changes[:1])]:
        for r in rr:
            qid=r['query_id'];arm=r['config'].removesuffix('_topology')+f'_{r["ratio"]}_{r["seed"]}'
            c=loadtrace('clean',qid);t=loadtrace(arm,qid);changed=[a for a,p in c['last_paths'].items() if t['last_paths'].get(a)!=p]
            lost=set(c.get('selected_chunk_ids',[]))-set(t.get('selected_chunk_ids',[]));gained=set(t.get('selected_chunk_ids',[]))-set(c.get('selected_chunk_ids',[]))
            case={'kind':kind,'paired_result':r,'question':queries[qid]['question'],'gold_answer':queries[qid]['answer'],
               'gold_evidence':queries[qid]['evidence'],'changed_anchors':changed,
               'changed_last_paths':{a:{'clean':c['last_paths'][a],'noisy':t['last_paths'].get(a)} for a in changed},
               'removed_chunks':{cid:chunks[cid] for cid in lost},'added_chunks':{cid:chunks[cid] for cid in gained},
               'historical_answer_separate_not_paired':old[list(queries).index(qid)]['minirag'],
               'clean_generated_answer':None,'noisy_generated_answer':None,'trace_files':[str(BASE/'traces/clean'/f'{qid}.json.gz'),str(BASE/'traces'/arm/f'{qid}.json.gz')]}
            case['gold_supporting_documents']=support_mapping[qid]
            case['gold_raw_texts']={path:(ROOT/path).read_text(encoding='utf-8-sig') for u in support_mapping[qid]['evidence_units'] for path in u['raw_paths']}
            case['injected_edges']=audit.read(BASE/'graphs'/arm/'injected_edges.json')
            cases.append(case)
    audit.dump(BASE/'cases.json',cases)
    c=loadtrace('clean','0');gold_docs={d for u in support_mapping['0']['evidence_units'] for d in u['doc_ids']}
    selected_docs={chunks[cid]['full_doc_id'] for cid in c['selected_chunk_ids']}
    anchor_docs={chunks[cid]['full_doc_id'] for v in c['anchor_chunks'].values() for cid in v['Path']}
    lost=gold_docs&anchor_docs-selected_docs
    witnesses={anchor:{'last_path':c['last_paths'][anchor],'anchor_chunk_ids':v['Path']} for anchor,v in c['anchor_chunks'].items()
               if any(chunks[cid]['full_doc_id'] in lost for cid in v['Path'])}
    audit.dump(BASE/'clean_bottleneck_case.json',{'query_id':'0','question':queries['0']['question'],'gold_answer':queries['0']['answer'],
        'gold_support':support_mapping['0'],'gold_raw_texts':{p:(ROOT/p).read_text(encoding='utf-8-sig') for u in support_mapping['0']['evidence_units'] for p in u['raw_paths']},
        'gold_doc_ids':sorted(gold_docs),'gold_candidate_anchor_doc_ids':sorted(gold_docs&anchor_docs),'gold_selected_doc_ids':sorted(gold_docs&selected_docs),
        'lost_at_final_selection_doc_ids':sorted(lost),'witness_anchors':witnesses,'selected_chunk_ids':c['selected_chunk_ids'],
        'final_context':c['final_context'],'generated_answer':None,'historical_answer_separate_not_paired':old[list(queries).index('0')]['minirag'],
        'claim_boundary':'Clean graph evidence-selection omission; not caused by injected graph noise, not a generated-answer attribution.'})
    print('summarized',len(rows),'records;',len(declines),'recall declines;',len(cases),'case studies')
if __name__=='__main__':main()
