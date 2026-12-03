"""Fresh-process structural verification; not a semantic or human audit."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter, defaultdict

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',default='v1');args=parser.parse_args()
    out=BASE/'runs'/args.run
    protocol=read(out/'frozen_protocol.json');seal=read(out/'openea_selection_seal.json')
    for section in [protocol['code_sha256'],protocol['protected_sha256'],seal['input_sha256']]:
        for p,h in section.items():assert sha(ROOT/p)==h,p
    assert sha(out/'openea_selections.json')==seal['selection_sha256']
    old=ROOT/'experiments/research_direction/real_alignment/runs/v1'
    data=ROOT/'experiments/research_direction/real_alignment/data/openea'
    facts=[set(),set()]
    for side in [1,2]:
        for kind in ['attr','rel']:
            for line in (data/f'{kind}_triples_{side}').read_text('utf-8').splitlines():
                if not line:continue
                s,p,o=line.split('\t',2)
                if o.startswith('"'):
                    import re
                    match=re.match(r'^"(.*)"(?:\^\^.*|@[\w-]+)?$',o,re.S)
                    if match:o=match.group(1)
                facts[side-1].add((s,p,o))
    truths=read(old/'eval_only/query_truth.json');queries={q['id']:q for q in read(old/'public/queries.json')}
    predictions={q['left']:q for q in read(old/'paris/test_predictions.json')}
    rows=read(out/'openea_selections.json');assert len(rows)==len(queries)==2299
    totals=defaultdict(Counter);same=Counter()
    for row in rows:
        q=queries[row['qid']];g=truths[row['qid']];target=predictions[q['left']]['right']
        pool={p['id']:p for p in row['pool']}
        for p in pool.values():
            assert p['target']==target
            assert p['identity_bridge']==[q['left'],target]
            assert p['source_facts']==[[q['left'],'http://dbpedia.org/ontology/imdbId',q['anchor_literal']],
                [target,'http://www.wikidata.org/entity/'+q['property'],p['answer']]]
            assert tuple(p['source_facts'][0]) in facts[0]
            assert tuple(p['source_facts'][1]) in facts[1]
        for b,methods in row['methods'].items():
            assert methods['QueryView']['context']==methods['StrongPost']['context']
            same[b]+=1
            for m,v in methods.items():
                assert 0<=len(v['context'])<=1 and len(v['context'])<=v['path_reads']<=int(b)
                for p in v['context']:assert pool[p['id']]==p
                c=v['context'];correct=bool(c and c[0]['answer']==g['answer'])
                totals[b,m].update(symbolic_em=int(correct),reference_consistent_proof=int(correct and c[0]['target']==g['reference']),
                    nonreference_bridge=int(bool(c and c[0]['target']!=g['reference'])),empty=int(not c),
                    path_reads=v['path_reads'],guard_metadata_checks=v['guard_metadata_checks'])
    metrics=read(out/'openea_metrics.json')
    for r in metrics['rows']:assert dict(totals[str(r['budget']),r['method']])==r['counts']
    li=read(out/'lihua637_replay.json');assert li['n']==li['replayed_equal']==637
    assert len({r['qid'] for r in li['rows']})==637
    for p,h in li['input_sha256'].items():assert sha(ROOT/p)==h,p
    for row in li['rows']:assert row['tokens']<=row['budget']
    delivery=read(out/'delivery_verification.json')
    for p,h in delivery['files_sha256'].items():assert sha(out/p)==h,p
    result=dict(status='PASS_STRUCTURAL_AND_ARITHMETIC',openea_queries=2299,lihua_queries=637,
        fixed_primary_mapping=True,all_budget_checks=True,all_saved_metrics_recomputed=True,
        semantic_human_audit=False,new_reader_ACC=None,network_calls=0)
    (out/'independent_verification.json').write_text(json.dumps(result,indent=2)+'\n','utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
