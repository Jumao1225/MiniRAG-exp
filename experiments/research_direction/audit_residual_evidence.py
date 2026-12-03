"""Source-bound analyst fact checks for the five primary residual cases."""
from pathlib import Path
import sys
import re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_mechanism_validation as m

SPEC={
 '9':[('20260318_15:10','join Wolfgang and me'),('20260416_21:00','break from jamming'),('20260515_10:00','WolfgangSchulz: How about we just pause')],
 '12':[('20260526_15:40','IllidanStormrage:'),('20260527_10:00','Turalyon:'),('20260528_15:00','LiHua: Hey Yuriko! Do you have any tips')],
 '36':[('20260508_08:00','15%'),('20260514_14:00','special summer promotion'),('20260527_16:00','free baking class'),('20260531_20:00','banana durian cheesecake')]}

def main():
    docs=m.read(m.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json');chunks=m.read(m.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    timeix={re.search(r'^Time: ([^\n]+)',v['content']).group(1):d for d,v in docs.items()}
    rr=[r for r in m.read(m.RUN/'evaluated.json') if r['family']=='ranking' and r['budget']=='original']
    sr=m.read(m.RUN/'supplement/evaluated.json') if (m.RUN/'supplement/evaluated.json').exists() else []
    rr += [dict(r,family='post_hoc_supplement') for r in sr if r['budget']=='original' and r['global_k']==30]
    cards={r['query_id']:r for r in m.read(m.BASE/'question_evidence_cards.json')}
    checks=[]
    for q,spec in SPEC.items():
        for timestamp,needle in spec:
            d=timeix[timestamp];text=docs[d]['content']
            sentence=next(line for line in text.splitlines() if needle in line)
            for r in rr:
                if r['query_id']!=q:continue
                inp=m.read(m.H3/f'inputs/{q}.json')
                context=inp['prefix']+'\n'+'\n'.join(chunks[c]['content'] for c in r['selected_chunk_ids'])
                checks.append(dict(query_id=q,timestamp=timestamp,doc_id=d,source_sentence=sentence,
                    method=r['method'],family=r['family'],sentence_in_context=sentence in context,
                    source_timestamp_in_context=timestamp in context,Gold_document=d in {e['doc_id'] for e in cards[q]['reference_sources']}))
    # Deterministic observations supporting the analyst's explicit interpretation.
    for method in ['Global','BM25','TinyBERT']:
        required=[r for r in checks if r['query_id']=='12' and r['method']==method and r['timestamp'] in ['20260526_15:40','20260527_10:00']]
        assert len(required)==2 and all(r['sentence_in_context'] and r['source_timestamp_in_context'] for r in required)
    for method in ['OriginalPadded','Global']:
        alternative=[r for r in checks if r['query_id']=='9' and r['method']==method and r['timestamp']=='20260515_10:00']
        assert len(alternative)==1 and alternative[0]['sentence_in_context'] and alternative[0]['source_timestamp_in_context']
    if sr:
        for method in ['TinyBERT_month_first','BM25_month_first']:
            evidence=[r for r in checks if r['query_id']=='36' and r['method']==method]
            assert len(evidence)==4 and all(r['sentence_in_context'] and r['source_timestamp_in_context'] for r in evidence)
    notes={
      '7':'Mapped source audit does not establish a blog-sharing event. Gold completeness not a verified necessary chain; no causal dependency conclusion.',
      '56':'Same unverified blog premise; other fitness progress/congratulation sources cannot establish blog publication.',
      '9':'Mar18 invitation and May15 Wolfgang pause are an accepted alternative temporal witness. This is an existing fully-supported/correct H3 result, not newly generated output.',
      '12':'May26 complaint and May27 arrangements are present after independent reranking. Missing May28 coping chat is not necessary to this temporal comparison, although benchmark Gold demands it.',
      '36':'Four separate May items require coverage, without a verified causal or bridge dependency. Explicit month sorting is tested separately and post hoc.'}
    m.write(m.RUN/'residual_source_audit.json',dict(status='SOURCE_BOUND_ANALYST_AUDIT_NOT_INDEPENDENT_HUMAN_GOLD',
        notes=notes,checks=checks,necessary_dependency_labels='not_established',
        input_sha256={p:m.sha(m.ROOT/p) for p in ['LiHua-World-bge-m3/kv_store_full_docs.json','LiHua-World-bge-m3/kv_store_text_chunks.json','experiments/h3_answer_validation/runs/v1/per_query_answers.json']}))
    print('Source-bound residual checks:',len(checks))

if __name__=='__main__':main()
