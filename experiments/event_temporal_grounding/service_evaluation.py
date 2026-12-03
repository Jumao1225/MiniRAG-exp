"""Stateless masked service review fallback; preserves partial native audits."""
import argparse
from collections import defaultdict
import csv
import io
import json
import re
import experiment as e
import native_evaluation as n
from paced_runner import paced

F='blind_batch_reviews'
RULE='''Return ONLY a JSON array, one object for every case_id in the input array.
Read every source for alternatives. Each case is independent. Use the required
review schema; never compare answers across cases. Provide 1-4 SHORT exact
literal witnesses per case (prefer under 250 characters each), with actual source
IDs. Copy Unicode punctuation exactly. No outside knowledge or hidden method
inference. Do not repeat whole documents. All material extra assertions matter.
'''

def prepare():
    plan=e.read(e.RUN/'plan.json');key=e.read(e.RUN/'private_case_key.json')
    packets=[e.read(e.RUN/'blind/cases'/f'{c}.json') for c in key];jobs=[]
    for ri,reviewer in enumerate(['A','B']):
        for i,group in enumerate(n.batches(packets,e.SEED+ri),1):
            payload=dict(model=plan['model'],temperature=0,max_tokens=8192,messages=[dict(role='system',content=plan['judge_variants'][reviewer]+e.JUDGE_COMMON+n.CLARIFY+RULE),dict(role='user',content=json.dumps(group,ensure_ascii=False))])
            jobs.append(dict(batch_id=f'{reviewer}_{i:03}',reviewer=reviewer,case_ids=[p['case_id'] for p in group],payload=payload,payload_sha256=e.vh(payload)))
    target=e.RUN/'service_review_plan.json'
    if target.exists():assert e.read(target)==jobs,'Never overwrite a dispatched plan'
    else:e.write(target,jobs)
    # No answer, reference answer, method, historical grade or query id supplied.
    contexts=e.read(e.OLD/'contexts.json');seen={}
    byq={p['question']:p for p in packets}
    for q,c in contexts.items():
        old=byq[c['question']]
        section=c['context'].split('-----Sources-----\n```csv\n',1)[1].split('\n```',1)[0]
        sources=list(csv.reader(io.StringIO(section)))[1:]
        p=dict(question=c['question'],actual_sources=[dict(id=x[0],content=x[1]) for x in sources],actual_graph_context=c['prefix'],reference_documents=old['reference_documents'])
        case=e.vh(['service-answer-free',p])[:20];p['case_id']=case
        seen.setdefault(case,dict(packet=p,query_ids=[]))['query_ids'].append(q)
    sj=[]
    for i,group in enumerate(n.batches([v['packet'] for v in seen.values()],e.SEED+2),1):
        rule=e.read(n.N/'sufficiency_rubric.json')['instruction']+' Return ONLY a JSON array. Use short literal actual-source quotes, preserving Unicode punctuation. '+n.CLARIFY
        payload=dict(model=plan['model'],temperature=0,max_tokens=6144,messages=[dict(role='system',content=rule),dict(role='user',content=json.dumps(group,ensure_ascii=False))])
        sj.append(dict(batch_id=f'S_{i:03}',case_ids=[p['case_id'] for p in group],payload=payload,payload_sha256=e.vh(payload)))
    target=e.RUN/'service_sufficiency_plan.json'
    if target.exists() and e.read(target)!=sj:
        assert not list((e.RUN/'attempts'/'blind_context_sufficiency').glob('*.json')),'Cannot change dispatched sufficiency plan'
        e.write(e.RUN/'preflight_history'/'service_sufficiency_plan_before_context_key_fix.json',e.read(target))
        e.write(target,sj)
    elif target.exists():assert e.read(target)==sj
    else:e.write(target,sj)
    e.write(e.RUN/'service_sufficiency_key.json',{k:v['query_ids'] for k,v in seen.items()})
    print('Prepared',len(jobs),'review batches',len(sj),'answer-free batches',flush=True)

def rows(job,folder):
    p=e.RUN/folder/f"{job['payload_sha256']}.json";r=e.read(p)
    assert r['status']=='returned' and r['finish_reason']=='stop'
    try:rr=e.parse_json(r['text'])
    except json.JSONDecodeError:
        raw=r['text'];start=raw.find('[');assert start>=0
        rr,end=json.JSONDecoder().raw_decode(raw,start)
    assert isinstance(rr,list) and len({x['case_id'] for x in rr})==len(rr) and {x['case_id'] for x in rr}<=set(job['case_ids'])
    return rr,str(p.relative_to(e.ROOT))

def validate_sources(row,packet):
    sources={str(x['id']):x['content'] for x in packet['actual_sources']}
    if 'issues' in row:assert set(row['issues'])<={'event_identity','temporal_order','temporal_arithmetic','event_state','evidence_attribution','unsupported_extra','retrieval_gap','reference_ambiguity'},'Unknown issue label'
    if 'source_ids' in row:assert all(str(x) in sources for x in row['source_ids']),'Nonactual source_ids entry'
    verified=[];omissions=[]
    def canonical(text):
        table={'‘':"'",'’':"'",'“':'"','”':'"','\u00a0':' '}
        return ''.join(table.get(c,c) for c in text)
    for w in row['witnesses']:
        sid=str(w['source_id']);assert sid in sources,'Nonactual witness source'
        text=sources[sid];quote=w['quote']
        if quote in text:verified.append(w);continue
        # A printed omission marker is not itself a source span. Accept only
        # when EVERY nonempty piece is copied literally, in source order.
        # Smart-quote substitution is typographic, never a word/date correction;
        # the replacement witness is always the actual original source span.
        folded=canonical(text);needle=canonical(quote);at=folded.find(needle)
        if at>=0:
            span=dict(source_id=sid,quote=text[at:at+len(quote)])
            assert span['quote'] in text and canonical(span['quote'])==needle
            verified.append(span);omissions.append(dict(source_id=sid,reported_quote=quote,verified_literal_spans=[span],rule='smart_quotes_or_nbsp_only'));continue
        parts=[p.strip() for p in re.split(r'\s+[—–]\s+|\.{3}|…|(?<=\d{8}_\d{2}:\d{2})\s*(?:\n| / )',quote) if p.strip()]
        assert len(parts)>=2 and all(len(p)>=8 for p in parts),'Nonliteral witness without checkable omission spans'
        position=0;spans=[]
        for part in parts:
            start=folded.find(canonical(part),position);assert start>=0,'Nonliteral or reordered omission fragment'
            span=text[start:start+len(part)];assert canonical(span)==canonical(part)
            spans.append(dict(source_id=sid,quote=span));position=start+len(part)
        verified.extend(spans);omissions.append(dict(source_id=sid,reported_quote=quote,verified_literal_spans=spans))
    row['witnesses']=verified
    if omissions:row['omission_quote_audit']=omissions

def collect():
    parsed=[];errors=[]
    for j in e.read(e.RUN/'service_review_plan.json'):
        try:
            rr,receipt=rows(j,F);packets={p['case_id']:p for p in json.loads(j['payload']['messages'][1]['content'])}
            for r in rr:
                try:
                    if not r.get('rationale') and isinstance(r.get('reference_issue'),str) and r['reference_issue'].strip():
                        r['rationale']=r['reference_issue'];r['serialization_note']='Missing rationale field: copied existing nonempty reference_issue verbatim; no verdict/evidence changes.'
                    e.validate_review(r,r['case_id']);validate_sources(r,packets[r['case_id']]);parsed.append(dict(r,reviewer=j['reviewer'],receipt=receipt,evaluation_engine='stateless_service_masked_batch'))
                except Exception as exc:errors.append(dict(batch_id=j['batch_id'],case_id=r['case_id'],error=type(exc).__name__+':'+str(exc)))
            for case in set(j['case_ids'])-{r['case_id'] for r in rr}:errors.append(dict(batch_id=j['batch_id'],case_id=case,error='missing_case_in_returned_batch'))
        except Exception as exc:errors.append(dict(batch_id=j['batch_id'],error=type(exc).__name__+':'+str(exc)))
    e.write(e.RUN/'parsed_reviews.json',parsed)
    suff=[];skey=e.read(e.RUN/'service_sufficiency_key.json')
    for j in e.read(e.RUN/'service_sufficiency_plan.json'):
        try:
            rr,receipt=rows(j,'blind_context_sufficiency');packets={p['case_id']:p for p in json.loads(j['payload']['messages'][1]['content'])};valid=[]
            for r in rr:
                assert r['context_sufficiency'] in ['sufficient','insufficient','ambiguous'];validate_sources(r,packets[r['case_id']])
                for q in skey[r['case_id']]:valid.append(dict(r,query_id=q,receipt=receipt))
            suff.extend(valid)
        except Exception as exc:errors.append(dict(batch_id=j['batch_id'],error=type(exc).__name__+':'+str(exc)))
    if not (e.RUN/'context_sufficiency_raw_api.json').exists():e.write(e.RUN/'context_sufficiency_raw_api.json',e.read(e.RUN/'context_sufficiency.json'))
    e.write(e.RUN/'context_sufficiency_service_refaware.json',suff)
    native_path=e.RUN/'context_sufficiency_native.json'
    native=e.read(native_path) if native_path.exists() else []
    if len(native)==66 and len({str(r['query_id']) for r in native})==66:
        e.write(e.RUN/'context_sufficiency.json',native)
        e.write(e.RUN/'primary_sufficiency_origin.json',dict(origin='complete_native_answer_free_source_audit',rows=66,service_refaware_dispatched=False))
    elif len(suff)==66:
        e.write(e.RUN/'context_sufficiency.json',suff)
    e.write(e.RUN/'service_evaluation_status.json',dict(parsed_reviews=len(parsed),sufficiency_rows=len(suff),errors=errors))
    print('Parsed',len(parsed),'reviews;',len(suff),'service sufficiency rows; saved errors',len(errors),flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','reviews','sufficiency','collect']);args=ap.parse_args()
    plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    if args.stage=='prepare':prepare()
    elif args.stage=='collect':collect()
    else:
        jobs=e.read(e.RUN/('service_review_plan.json' if args.stage=='reviews' else 'service_sufficiency_plan.json'))
        try:paced(jobs,F if args.stage=='reviews' else 'blind_context_sufficiency',plan)
        finally:collect()

if __name__=='__main__':main()
