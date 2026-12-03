"""Mechanical graph/provenance audit, explicitly not an entailment annotation."""
import gzip
import json
import xml.etree.ElementTree as E
from audit_all66 import ROOT,BASE,g,write

def main():
    root=E.parse(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml').getroot()
    ns={'g':'http://graphml.graphdrawing.org/xmlns'}; graph=root.find('g:graph',ns)
    with gzip.open(ROOT/'experiments/motivation_audit/traces/clean/16.json.gz','rt',encoding='utf-8') as f:t=json.load(f)
    anchor='"JENNIFER"'
    out=dict(keys=[dict(v.attrib) for v in root.findall('g:key',ns)],
        nodes=len(graph.findall('g:node',ns)),edges=len(graph.findall('g:edge',ns)),
        example_query_id='16',example_anchor=anchor,example_enumerated_paths=t['scored_paths'][anchor]['Path'][:3],
        example_last_path=t['last_paths'][anchor],
        note='Enumerated paths show search connectivity, not final selected evidence or validated answer support. No per-edge/path semantic-entailment or independent source-credibility truth is present in current experiment annotations.')
    write('graph_schema_audit.json',out);print(out)

if __name__=='__main__':main()
