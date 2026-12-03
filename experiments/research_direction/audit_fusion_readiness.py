"""Read-only local readiness audit; no imports of MiniRAG or model providers."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name('fusion_readiness_audit.json')
NS = {'g': 'http://graphml.graphdrawing.org/xmlns'}


def main():
    index = ROOT / 'LiHua-World-bge-m3'
    paths = [index / n for n in ('kv_store_full_docs.json', 'kv_store_text_chunks.json',
                                'graph_chunk_entity_relation.graphml')]
    docs, chunks = [json.loads(p.read_text(encoding='utf-8')) for p in paths[:2]]
    tree = ET.parse(paths[2]).getroot()
    graph = tree.find('g:graph', NS)
    keys = {k.attrib['id']: k.attrib.get('attr.name') for k in tree.findall('g:key', NS)}
    nodes, edges = graph.findall('g:node', NS), graph.findall('g:edge', NS)
    def fields(item):
        return {keys[d.attrib['key']]: d.text or '' for d in item.findall('g:data', NS)}
    def sources(item):
        return [s for s in fields(item).get('source_id', '').split('<SEP>') if s]
    refs = [s for item in nodes + edges for s in sources(item)]
    qa = ROOT / 'dataset/LiHua-World/qa/query_set.csv'
    with qa.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    protected = paths + [qa, ROOT/'minirag/operate.py', ROOT/'minirag/minirag.py',
                         ROOT/'minirag/kg/networkx_impl.py', ROOT/'reproduce/Step_0_index.py']
    result = {
        'date': '2026-10-18', 'mode': 'read_only_no_model_calls',
        'documents': len(docs), 'chunks': len(chunks), 'nodes': len(nodes), 'edges': len(edges),
        'graph_attributes': graph.attrib, 'graph_keys': sorted(set(keys.values())),
        'chunk_fields': sorted(set().union(*(x.keys() for x in chunks.values()))),
        'document_fields': sorted(set().union(*(x.keys() for x in docs.values()))),
        'source_reference_occurrences': len(refs),
        'source_references_missing_from_chunks': len([s for s in refs if s not in chunks]),
        'chunks_with_missing_full_document': sum(x.get('full_doc_id') not in docs for x in chunks.values()),
        'edges_with_multiple_chunk_sources': sum(len(sources(e)) > 1 for e in edges),
        'qa_rows': len(rows), 'qa_types': dict(collections.Counter(r['Type'] for r in rows)),
        'qa_distinct_multi_questions': len({r['Question'] for r in rows if r['Type']=='Multi'}),
        'raw_text_files': len(list((ROOT/'dataset/LiHua-World/data/LiHua-World').rglob('*.txt'))),
        'sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected},
        'limits': ['Chunk references are not independent publisher identifiers.',
                   'No entity alignment or fact correctness ground truth is inferred.',
                   'Schema and reference integrity do not establish semantic provenance.']}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('sha256','limits')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
