"""Seven-case evidence identity/ranking ledger from immutable experiment artifacts."""
import re
from audit_all66 import ROOT,BASE,g,read,write

SPEC={
 '16':dict(entities=['LiHua','Jennifer','Jake'],required='Jennifer营养/补水提醒与Jake赛中补水建议的时间先后；赛后恢复不是赛中建议。',times=['20260804_14:00','20261001_18:00']),
 '36':dict(entities=['Hailey','LiHua'],required='五月的四项促销/产品/课程并集；四事件没有已证实的因果链。',times=['20260508_08:00','20260514_14:00','20260527_16:00','20260531_20:00']),
 '47':dict(entities=['Adam','LiHua','fridge'],required='尺寸询问到配送通知的精确时长，与7天比较；不是配送实际到达时间。',times=['20261116_16:00','20261123_23:00']),
 '49':dict(entities=['LiHua','Wolfgang'],required='午餐安排与随后晚餐同意的时间先后；问题未要求直接因果或同一谈话。',times=['20260105_11:00','20260930_16:00']),
 '55':dict(entities=['Adam','LiHua','rent'],required='提醒是否早于明确20260301的转账通知；其他月租周期不可替代。',times=['20260227_18:30','20260301_10:00']),
 '73':dict(entities=['LiHua','Jennifer','protein/meal plan'],required='参考指向1月22日新餐单蛋白调整，但题目未唯一限定该事件；11月20日蛋白粉与餐食调整被盲评接受。',times=['20260122_15:00','20261120_20:00']),
 '33':dict(entities=['LiHua','Wolfgang','Yuriko'],required='相识机会是LiHua介绍共同Sunday jam；3月19日单条原文已可回答。',times=['20260319_16:00'])}

def main():
    docs=read('LiHua-World-bge-m3/kv_store_full_docs.json');chunks=read('LiHua-World-bge-m3/kv_store_text_chunks.json')
    timemap={re.search(r'Time: ([^\n]+)',v['content']).group(1):d for d,v in docs.items()}
    answers=read('experiments/h3_answer_validation/runs/v1/per_query_answers.json')
    offline=read('experiments/h3_selectors/runs/v1/per_query_results.json')
    oi={(r['query_id'],r['method'],r['regime']):r for r in offline}
    h2={r['query_id']:r for r in read('experiments/h2_gold_restore/runs/v1/per_query_results.json')}
    out=[]
    for qid,spec in SPEC.items():
        inp=read(f'experiments/h3_selectors/runs/v1/inputs/{qid}.json')
        ranks={k:{r['chunk_id']:i+1 for i,r in enumerate(inp[k])} for k in ['original_rank','global_rank','adaptive_rank']}
        records=[]
        for t in spec['times']:
            d=timemap[t]; cc=[c for c in ranks['global_rank'] if chunks[c]['full_doc_id']==d]
            records.append(dict(timestamp=t,doc_id=d,in_mapped_gold=d in oi[qid,'Original','token_cap']['gold_doc_ids'],
                candidate_chunk_ids=cc,source_text=docs[d]['content'],
                best_ranks={k:min((ranks[k][c] for c in cc if c in ranks[k]),default=None) for k in ranks},
                retained={m:any(c in oi[qid,m,'token_cap']['selected_chunk_ids'] for c in cc) for m in ['Original','Global','Adaptive','MMR','Coverage']}))
        out.append(dict(query_id=qid,question=inp['question'],required=spec['required'],entities=spec['entities'],
            evidence=records,answer_rows=[r for r in answers if r['query_id']==qid],
            h2_B={k:h2[qid]['B'][k] for k in ['task_correct','fully_supported_answer','evidence_recall','source_review']} if qid in h2 else None))
    write('seven_case_audit.json',out)
    for r in out:print(r['query_id'],[(s['timestamp'],s['doc_id'],s['best_ranks']) for s in r['evidence']])

if __name__=='__main__':main()
