"""Deterministic text proxies and aggregation of separately source-audited labels."""
from pathlib import Path
import json,re,csv,hashlib
from datetime import datetime
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
RUN=ROOT/'experiments/event_temporal_grounding/runs/v1'
METHODS=['Original','Structured','Verification','Combined']
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(n,x):(OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def extract_polarity(a):
    a=re.sub(r'[*_`#]','',a)
    # Explicit yes/no at a sentence/line beginning, optionally after answer heading.
    matches=list(re.finditer(r'(?:^|[\n.!?]\s+)(?:\s*[-\d.)]*\s*)(?:(?:final\s+answer|answer|conclusion)\s*[:\-]?\s*)?(yes|no)\b',a,re.I))
    if not matches:return None,None,[]
    return matches[0].group(1).lower(),matches[-1].group(1).lower(),[m.group(1).lower() for m in matches]
def mention(a,stamp):
    d=datetime.strptime(stamp[:8],'%Y%m%d');y,m,day=d.year,d.month,d.day
    patterns=[rf'(?<!\d){y}\s*[-/]\s*0?{m}\s*[-/]\s*0?{day}(?!\d)',rf'(?<!\d){stamp[:8]}(?!\d)',
        rf'\b(?:{d:%B}|{d:%b})\.?\s+0?{day}(?:st|nd|rd|th)?\b',rf'\b0?{day}(?:st|nd|rd|th)?\s+(?:{d:%B}|{d:%b})\b',
        rf'(?<!\d)0?{m}/0?{day}(?!\d)']
    clean=re.sub(r'[*_`#]','',a)
    return any(re.search(p,clean,re.I) for p in patterns)
def main():
    rows=read(RUN/'outputs.json');qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    qids=sorted({r['query_id'] for r in rows},key=int);index={(r['query_id'],r['method']):r for r in rows}
    paired=[q for q in qids if all((q,m) in index for m in METHODS)]
    missing=[dict(qid=q,method=m) for q in qids for m in METHODS if (q,m) not in index]
    data=[]
    for r in rows:
        q=r['query_id']; gold=qa[q]['answer'].strip().lower();gold=re.sub(r'^answer:\s*','',gold)
        first,last,found=extract_polarity(r['answer']);dates=list(dict.fromkeys(re.findall(r'\d{8}(?:_\d{2}:\d{2})?',qa[q]['evidence'])))
        literal=re.match(r'\s*(yes|no)\b',re.sub(r'[*_`#]','',r['answer']),re.I)
        literal_first=literal.group(1).lower() if literal else None
        matched=[d for d in dates if mention(r['answer'],d)];exact=[d for d in dates if d in r['answer']]
        data.append(dict(qid=q,method=r['method'],binary_gold=gold if gold in ['yes','no'] else None,first_polarity=first,last_polarity=last,
            explicit_polarities=found,literal_first=literal_first,literal_first_match=literal_first==gold,first_match=first==gold,last_match=last==gold,gold_dates=dates,mentioned_dates=matched,exact_timestamp_mentions=exact,
            date_mention_fraction=len(matched)/len(dates) if dates else None,all_dates_mentioned=bool(dates) and len(matched)==len(dates)))
    summary=[]
    for scope,ids in [('valid_answers',qids),('paired63',paired)]:
        for m in METHODS:
            rr=[r for r in data if r['method']==m and r['qid'] in ids];binary=[r for r in rr if r['binary_gold']];nd=sum(len(r['gold_dates']) for r in rr)
            summary.append(dict(scope=scope,method=m,n=len(rr),binary_n=len(binary),literal_first_match_n=sum(r['literal_first_match'] for r in binary),literal_first_match=sum(r['literal_first_match'] for r in binary)/len(binary),first_polarity_match_n=sum(r['first_match'] for r in binary),
                first_polarity_match=sum(r['first_match'] for r in binary)/len(binary),last_polarity_match_n=sum(r['last_match'] for r in binary),
                last_polarity_match=sum(r['last_match'] for r in binary)/len(binary),unclassified_first=sum(r['first_polarity'] is None for r in binary),
                contradictory_explicit=sum(len(set(r['explicit_polarities']))>1 for r in binary),date_mention_macro=sum(r['date_mention_fraction'] for r in rr)/len(rr),
                date_mention_micro=sum(len(r['mentioned_dates']) for r in rr)/nd,gold_date_count=nd,mentioned_date_count=sum(len(r['mentioned_dates']) for r in rr),literal_gold_timestamp_count=sum(len(r['exact_timestamp_mentions']) for r in rr),all_dates_n=sum(r['all_dates_mentioned'] for r in rr)))
    write('deterministic_per_answer.json',data);write('deterministic_metrics.json',dict(definition='Explicit sentence/line initial yes/no, first and last separately. No marker counts unmatched. Gold Answer: Yes normalized. Date proxy: compact/ISO/slash/full or abbreviated English month-day, time-of-day not required. No entailment claim.',missing=missing,paired_qids=paired,summary=summary))
    audits=[]
    for f in ['audit_first.json','audit_second.json']:
        if not (OUT/f).exists():continue
        x=read(OUT/f);audits+=x if isinstance(x,list) else x.get('reviews',x.get('records',x.get('rows',[])))
    if len(audits)!=len(rows):print('AUDIT_PENDING',len(audits),'of',len(rows));return
    ai={(str(r.get('qid',r.get('query_id'))),r['method']):r for r in audits}
    assert len(ai)==len(rows) and set(ai)==set(index)
    labels=[]
    for (q,m),r in ai.items():
        labels.append(dict(qid=q,method=m,task_correct=int(r['task_verdict']=='correct'),fully_supported=int(r['support_verdict']=='fully_supported'),
            joint=int(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported'),task_verdict=r['task_verdict'],support_verdict=r['support_verdict']))
    native=read(RUN/'native_target_sensitivity.json')['logical_rows'];diff=[]
    for old in native:
        new=ai[str(old['query_id']),old['method']]
        if (old['task_verdict'],old['support_verdict'])!=(new['task_verdict'],new['support_verdict']):diff.append(dict(qid=old['query_id'],method=old['method'],old=[old['task_verdict'],old['support_verdict']],new=[new['task_verdict'],new['support_verdict']]))
    summaries=[]
    for scope,ids,denom in [('valid_answers',qids,None),('all66',qids,66),('paired63',paired,63)]:
        for m in METHODS:
            rr=[r for r in labels if r['method']==m and r['qid'] in ids];n=denom or len(rr)
            summaries.append(dict(scope=scope,method=m,n_valid=len(rr),denominator=n,missing=n-len(rr),task_n=sum(r['task_correct'] for r in rr),support_n=sum(r['fully_supported'] for r in rr),joint_n=sum(r['joint'] for r in rr),
                task_accuracy=sum(r['task_correct'] for r in rr)/n,fully_supported_rate=sum(r['fully_supported'] for r in rr)/n,correct_supported_rate=sum(r['joint'] for r in rr)/n,
                task_counts=dict(Counter(r['task_verdict'] for r in rr)),support_counts=dict(Counter(r['support_verdict'] for r in rr))))
    write('source_audit_260.json',dict(status='COMPLETE_SINGLE_PASS_AI_SOURCE_REVIEW_NOT_HUMAN_GOLD',reviews=audits,summary=summaries,missing=missing,paired_qids=paired,native_prior_rows=len(native),native_disagreements=diff,
        caveat='Uncertain not correct. Missing treated unsuccessful only in all66 conservative aggregate; not invented semantic labels. Reviewers saw source/reference and prior context, so not newly blinded or independent human truth.'))
    print(json.dumps(summaries,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
