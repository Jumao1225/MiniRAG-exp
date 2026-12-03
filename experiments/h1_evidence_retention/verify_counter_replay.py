"""Validate lineage reconstruction against original path2chunk on saved paths.

No query parsing, embedding, neighbor search, candidate retrieval, or API call.
Only Q0/Q19's already recorded path dictionaries enter the original function.
"""
import asyncio
from collections import Counter
import copy
from pathlib import Path
import sys

import diagnose as d


async def main():
    graph=d.native.gload();env=d.native.runtime()
    splitter=env['split_string_by_multi_markers']
    info={node:(splitter(attrs.get('source_id',''),['<SEP>']),
                splitter(attrs.get('description',''),['<SEP>'])) for node,attrs in graph.nodes(data=True)}
    original=env['path2chunk'];observed={};split_cache={}
    class ObserveCounter(Counter):
        def most_common(self,n=None):
            caller=sys._getframe(1)
            if caller.f_code is original.__code__:
                observed[caller.f_locals['k']]=dict(self)
            return super().most_common(n)
    env['Counter']=ObserveCounter
    def cached_split(content,markers):
        key=(content,tuple(markers))
        if key not in split_cache:split_cache[key]=splitter(content,markers)
        return list(split_cache[key])
    env['split_string_by_multi_markers']=cached_split
    receipts=[]
    for qid in ['0','19']:
        saved=d.trace(d.AUDIT/'traces/clean'/f'{qid}.json.gz')
        expected=d.inspect_mapping(saved,graph,info,env)
        paths={anchor:dict(Score=item['Score'],Path={tuple(p):copy.deepcopy(score)
            for p,score in item['Path']}) for anchor,item in saved['scored_paths'].items()}
        pairs={tuple(path):edges for path,edges in saved['pairs_append']}
        observed.clear()
        result=await original(paths,d.native.Graph(graph),pairs,saved['question'],max_chunks=3)
        assert result==saved['anchor_chunks']
        assert set(observed)==set(expected['counters'])
        for anchor,entries in expected['counters'].items():
            assert observed[anchor]=={r['chunk_id']:r['score'] for r in entries}, (qid,anchor)
            assert list(Counter(observed[anchor]).most_common())==[(r['chunk_id'],r['score']) for r in entries]
        receipts.append(dict(query_id=qid,anchors_checked=len(observed),
            full_counter_values_and_ordered_rank_match=True,original_top3_match=True,
            original_path2chunk_source_sha256=d.digest(d.ROOT/'minirag/operate.py'),
            saved_path_trace_sha256=d.digest(d.AUDIT/'traces/clean'/f'{qid}.json.gz')))
        print(f'Q{qid}: {len(observed)} original full Counters and Top-3 results match',flush=True)
    d.write('native_counter_validation.json',dict(status='PASS',receipts=receipts,
        native_component_replays=2,candidate_retrieval_runs=0,neighbor_searches=0,api_calls=0,
        instrumentation='Observe Counter.most_common in original path2chunk; exact-input source splitting cache only',
        validation_script_sha256=d.digest(Path(__file__))))


if __name__=='__main__':asyncio.run(main())
