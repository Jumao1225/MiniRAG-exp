"""Record replacement-control residuals and source packets before dispatch."""
import json
from pathlib import Path
from evaluate import read, write, sha

BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/v1'
OUT = RUN / 'e2'

def main():
    chunks = {c['id']:c for c in read(RUN/'chunks.json')}
    evaluations = {q['qid']:q for q in read(RUN/'data/dev_evaluation.json')}
    sample = read(OUT/'sample.json')['sample']
    rows = []
    for qid in sample:
        record = read(OUT/'contexts'/f'{qid}.json')
        if 'contexts' not in record:
            rows.append(dict(qid=qid,status='CONSTRUCTION_UNMATCHED',reason=record['reason']))
            continue
        gold = evaluations[qid]['evidence']
        packets = []
        for replacement in record['replacements']:
            added = chunks[replacement['gold_added']]
            control = chunks[replacement['control_added']]
            packets.append(dict(position=replacement['position'],
                removed=chunks[replacement['removed']],restored=added,control=control,
                control_literal_gold_hits=[i for i,e in enumerate(gold) if e['fact'] in control['body']],
                restored_start_may_be_mid_sentence=added['start']>0,
                review_questions=['Does restored text identify the referent and contain the required claim?',
                    'Does control provide an alternative answer-supporting fact?',
                    'Are omitted adjacent sentences necessary to interpret either replacement?']))
        counts=record['source_counts']
        delta=abs(record['tokens']['B']-record['tokens']['C'])/record['tokens']['B']
        packet=dict(qid=qid,question=record['question'],gold_facts=gold,replacements=packets,
                    full_contexts=record['contexts'],semantic_verdict='UNREVIEWED')
        write(OUT/'review_packets'/f'{qid}.json',packet)
        rows.append(dict(qid=qid,status='SOURCE_REVIEW_PENDING',source_count_matched=counts['B']==counts['C'],
            counts=counts,relative_token_difference=delta,
            alternative_support='UNKNOWN',context_sha256=sha(OUT/'contexts'/f'{qid}.json')))
    pending=[x for x in rows if x['status']=='SOURCE_REVIEW_PENDING']
    summary=dict(sample_size=len(rows),constructed=len(pending),
        source_count_matched=sum(x['source_count_matched'] for x in pending),
        unmatched_construction=[x['qid'] for x in rows if x['status']=='CONSTRUCTION_UNMATCHED'],
        maximum_relative_token_difference=max(x['relative_token_difference'] for x in pending),
        semantic_reviews_completed=0,generation_ready=False,rows=rows)
    write(OUT/'control_audit.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False))

if __name__=='__main__':
    main()
