"""Native zero-noise and observation-parity checks; no model/API calls."""
import asyncio, copy, gzip, json
from pathlib import Path
from types import SimpleNamespace
import run_audit as a

async def main():
    before=a.fingerprint();g=a.gload();chunks=a.read(a.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    c=a.read(a.OUT/'candidates/0.json');env=a.runtime()
    zero,edges=a.inject(g,'random',0,0,[],chunks)
    assert not edges and dict(g.nodes(data=True))==dict(zero.nodes(data=True))
    assert all(list(g[n])==list(zero[n]) for n in g)
    zero_trace=await a.retrieve(c,zero,env,chunks,a.OUT/'verification/zero_noise_query0.json.gz')
    with gzip.open(a.OUT/'traces/clean/0.json.gz','rt',encoding='utf-8') as f:clean=json.load(f)
    for key in ['scored_paths','last_paths','anchor_chunks','selected_chunk_ids','final_context']:
        assert zero_trace[key]==clean[key],key
    # Same AST-extracted original context function, with all observation wrappers
    # removed, must produce exactly the same full context.
    env=a.runtime()
    context=await env['_build_mini_query_context'](c['entities_from_query'],c['answer_type_keywords'],c['question'],a.Graph(g),None,
       a.VDB(c['entity_results']),a.VDB(c['relationship_results']),a.VDB(c['chunk_results']),a.KV(chunks),None,
       SimpleNamespace(top_k=60,max_token_for_node_context=500))
    assert context==clean['final_context']
    # Explain the discarded source-arm copy confound with actual graph order.
    noisy,added=a.inject(g,'random',.005,1,[],chunks)
    copied=noisy.copy()
    changed=[n for n in noisy if list(noisy[n])!=list(copied[n])]
    deep=copy.deepcopy(noisy);assert all(list(noisy[n])==list(deep[n]) for n in noisy)
    after=a.fingerprint();assert before==after
    a.dump(a.OUT/'verification.json',{'zero_noise_same_paths_chunks_context':True,'instrumentation_same_native_context':True,
      'source_copy_confound_changed_adjacencies':changed,'deepcopy_preserves_all_adjacency':True,
      'original_graph_copy_changed_adjacencies':sum(list(g[n])!=list(g.copy()[n]) for n in g),
      'inputs_unchanged':True,'original_hashes':after})
    print('PASS: zero noise and logging preserve full native output; original inputs unchanged',flush=True)
if __name__=='__main__':asyncio.run(main())
