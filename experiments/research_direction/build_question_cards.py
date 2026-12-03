"""All66 question needs/reference-source ledger; no invented minimal witness gold."""
import csv
import io
import re
from audit_all66 import ROOT,BASE,g,read,write

def main():
    rows=g.read(BASE/'full66_audit.json')['per_question'];docs=read('LiHua-World-bge-m3/kv_store_full_docs.json')
    codes=g.read(BASE/'mechanism_statistics.json')['semantic_code_units']
    temporal=set(read('experiments/h3_answer_validation/runs/v1/question_requirement_inventory.json')['temporal_comparison_qids'])
    intervals={'38','39','40','42','43','44','45','46','47'}
    out=[]
    for r in rows:
        q=r['query_id'];inp=read(f'experiments/h3_selectors/runs/v1/inputs/{q}.json')
        if q in intervals:need='elapsed_time_or_threshold'
        elif q in temporal:need='event_temporal_order'
        elif q in {'27','73','74','80'}:need='event_date_lookup'
        elif q in {'28','30','31','32','41','75'}:need='entity_or_participant_set'
        elif q=='29':need='event_existence'
        elif q in {'33','35'}:need='acquaintance_opportunity'
        elif q in {'36','37','48'}:need='multi_item_summary'
        elif q=='34':need='first_event_attributes_and_feedback'
        else:raise AssertionError(q)
        refs=[]
        for d in r['gold_doc_ids']:
            text=docs[d]['content'];ts=re.search(r'Time: ([^\n]+)',text).group(1)
            refs.append(dict(doc_id=d,timestamp=ts,first_utterance=text.splitlines()[1],full_source=text,
                global_best_rank=r['global_gold_best_ranks'][d],
                retained_by={m:d in v['gold_hits'] for m,v in r['methods'].items()}))
        out.append(dict(query_id=q,question=r['question'],requirement_form=need,
            entities_from_existing_query_parser=inp['entities_from_query'],reference_sources=refs,
            necessity_caution='Reference documents are observable targets, not independently verified necessary/sufficient sets. Alternatives, redundancy and ambiguous event identity remain possible.',
            candidate_gold_complete=r['candidate_gold_complete'],methods=r['methods'],
            semantic_codes=[z for z in codes if z['query_id']==q]))
    write('question_evidence_cards.json',out)
    b=io.StringIO(newline='');fields=['query_id','question','requirement_form','entities','reference_doc_ids','reference_timestamps','global_gold_ranks']+[m+'_verdict_recall' for m in ['Original','Global','Adaptive','MMR','Coverage']]+['coded_methods']
    w=csv.DictWriter(b,fieldnames=fields);w.writeheader()
    for r in out:
        row={k:r[k] for k in ['query_id','question','requirement_form']}
        row.update(entities='; '.join(r['entities_from_existing_query_parser']),reference_doc_ids='; '.join(d['doc_id'] for d in r['reference_sources']),
            reference_timestamps='; '.join(d['timestamp'] for d in r['reference_sources']),global_gold_ranks='; '.join(str(d['global_best_rank']) for d in r['reference_sources']),
            coded_methods='; '.join(z['method']+':'+z['label'] for z in r['semantic_codes']))
        for m,v in r['methods'].items():row[m+'_verdict_recall']=v['task_verdict']+'/'+f"{100*v['Gold_Recall']:.2f}%"
        w.writerow(row)
    (BASE/'per_question_audit.csv').write_text(b.getvalue(),encoding='utf-8-sig')
    print('Exported all66 evidence cards and CSV; reference targets explicitly distinguished from necessary sets.')

if __name__=='__main__':main()
