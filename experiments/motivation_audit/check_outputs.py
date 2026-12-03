"""Meaningful final checks on actual trace provenance, controls and metrics."""
import csv,gzip,io,json
from collections import Counter
import run_audit as a

def trace(arm,qid):
    with gzip.open(a.OUT/'traces'/arm/f'{qid}.json.gz','rt',encoding='utf-8') as f:return json.load(f)
def main():
    rows=a.read(a.OUT/'results.json'); gold=a.read(a.ROOT/'dataset/LiHua-World/qa/query_set.json')
    chunks=a.read(a.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json');g=a.gload()
    assert len(rows)==124
    assert Counter(r['config'] for r in rows)=={'clean':4,'random_topology':48,'targeted_topology':48,'random_wrong_source':12,'targeted_wrong_source':12}
    before=a.read(a.OUT/'input_hashes_before.json');assert before==a.fingerprint()
    graph_cache={};contexts_checked=0;native_paths_checked=0
    for r in rows:
        if r['config']=='clean':arm='clean';graph=g
        else:
            kind=r['config'].split('_')[0];name=f'{kind}_{r["ratio"]}_{r["seed"]}'
            arm=name+('_wrong_source' if r['config'].endswith('_wrong_source') else '')
            if name not in graph_cache:
                patched=a.copy.deepcopy(g);edges=a.read(a.OUT/'graphs'/name/'injected_edges.json')
                assert len(edges)==round(g.number_of_edges()*r['ratio'])
                for edge in edges:patched.add_edge(edge['src_id'],edge['tgt_id'],**{k:v for k,v in edge.items() if k not in ['src_id','tgt_id','shared_source_documents']})
                graph_cache[name]=patched
            graph=graph_cache[name]
        t=trace(arm,r['query_id']);assert t['selected_chunk_ids']==r['noisy_chunk_ids']
        m=a.score(gold[r['query_id']],t,chunks)
        for field in ['recall','precision','f1']:assert abs(m[field]-r[field])<1e-12
        if r['config'].endswith('_wrong_source'):
            original=trace(arm.removesuffix('_wrong_source'),r['query_id'])
            assert original['scored_paths']==t['scored_paths'] and original['final_context']==t['final_context']
        for v in t['scored_paths'].values():
            for path,_ in v['Path']:
                assert all(graph.has_edge(x,y) for x,y in zip(path,path[1:]));native_paths_checked+=1
        if t['final_context'] is not None:
            section=t['final_context'].split('-----Sources-----\n```csv\n',1)[1].rsplit('\n```',1)[0]
            texts=list(csv.reader(io.StringIO(section)))[1:]
            assert [r[1] for r in texts]==[chunks[cid]['content'] for cid in t['selected_chunk_ids'] if chunks.get(cid)]
            contexts_checked+=1
        assert t['generated_answer'] is None and r['answer_f1']=='N/A'
    clean=a.read(a.OUT/'clean_metrics.json');assert clean['n']==66
    parsed=[a.read(p) for p in (a.OUT/'query_parsing_authorized').glob('*.json') if p.stem.isdigit()]
    assert len(parsed)==66 and all(p['status']=='returned' for p in parsed)
    with (a.OUT/'03_natural_graph_errors.csv').open(encoding='utf-8-sig',newline='') as f:assert len(list(csv.DictReader(f)))==75
    with (a.OUT/'04_clean_vs_noisy.csv').open(encoding='utf-8-sig',newline='') as f:assert len(list(csv.DictReader(f)))==124
    result={'status':'PASS','paired_records':len(rows),'clean_queries':66,'parsed_queries':66,
       'native_graph_paths_checked':native_paths_checked,'context_chunk_sequences_checked':contexts_checked,
       'source_attribute_controls':24,'metrics_recomputed':True,'original_inputs_unchanged':True}
    a.dump(a.OUT/'final_checks.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
