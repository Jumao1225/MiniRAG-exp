"""Verbatim final-section extraction; no model calls except frozen verification jobs."""
import argparse
import json
import re
import experiment as e
from paced_runner import paced

MARKER=re.compile(r'(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:final answer|revised answer|answer|conclusion|calculation|total duration)\b(?:\*\*)?\s*:?(?:\*\*)?[^\S\r\n]*')

def extract(receipt):
    raw=receipt['text']
    if receipt.get('status')!='returned' or receipt.get('finish_reason')!='stop':return None
    try:
        answer=e.parse_json(raw)['final_answer']
        if isinstance(answer,str) and answer.strip():return dict(answer=answer,serialization='json')
    except Exception:pass
    markers=list(MARKER.finditer(raw))
    if not markers:return None
    start=markers[-1].start();answer=raw[start:]
    if not raw[markers[-1].end():].strip() or re.search(r'(?im)^\s*#{1,6}\s*(?:event table|claim checks)',answer):return None
    assert raw[start:]==answer
    return dict(answer=answer,serialization='verbatim_final_section',start_character=start,end_character=len(raw),original_text_sha256=e.vh(raw))

def collect():
    plan=e.read(e.RUN/'plan.json');contexts=e.read(e.OLD/'contexts.json');outputs=[];jobs=[];invalid=[]
    for j in plan['jobs']:
        p=e.RUN/'generation'/f"{j['payload_sha256']}.json"
        if not p.exists():continue
        r=e.read(p)
        if r.get('status')!='returned' or r.get('finish_reason')!='stop':continue
        extracted=dict(answer=r['text'],serialization='natural_language') if j['method']=='Original' else extract(r)
        if not extracted:invalid.append(dict(query_id=j['query_id'],method=j['method'],reason='no valid final answer section'));continue
        row=dict(query_id=j['query_id'],method=j['method'],receipt=str(p.relative_to(e.ROOT)),parse_error=None,**extracted);outputs.append(row)
        q=j['query_id'];data=dict(QUESTION=contexts[q]['question'],CONTEXT=contexts[q]['context'],DRAFT=row['answer'])
        payload=dict(model=plan['model'],temperature=0,max_tokens=4096,messages=[dict(role='system',content=plan['verify_system']),dict(role='user',content=json.dumps(data,ensure_ascii=False))])
        method='Verification' if j['method']=='Original' else 'Combined'
        job=dict(query_id=q,method=method,parent_method=j['method'],parent_payload_sha256=j['payload_sha256'],parent_serialization=row['serialization'],payload=payload,payload_sha256=e.vh(payload));jobs.append(job)
        p=e.RUN/'verification'/f"{job['payload_sha256']}.json"
        if not p.exists():continue
        extracted=extract(e.read(p))
        if not extracted:invalid.append(dict(query_id=q,method=method,reason='no valid final answer section'));continue
        outputs.append(dict(query_id=q,method=method,receipt=str(p.relative_to(e.ROOT)),parent_payload_sha256=j['payload_sha256'],parent_serialization=row['serialization'],parse_error=None,**extracted))
    e.write(e.RUN/'outputs.json',outputs);e.write(e.RUN/'semantic_verification_plan.json',jobs)
    e.write(e.RUN/'serialization_audit.json',dict(addendum_sha256=e.sha(e.BASE/'SERIALIZATION_ADDENDUM.md'),extractor_sha256=e.sha(__file__),outputs=[{k:r[k] for k in ['query_id','method','serialization','start_character','end_character','original_text_sha256'] if k in r} for r in outputs],invalid_outputs=invalid))
    print('Semantic outputs',len(outputs),'verification logical jobs',len(jobs),'invalid outputs',len(invalid),flush=True)
    return jobs

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['collect','verify']);args=ap.parse_args()
    plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    if args.mode=='verify':
        try:paced(collect(),'verification',plan)
        finally:collect()
    else:collect()
