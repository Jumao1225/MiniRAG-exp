"""One fresh masked source judgment for structurally invalid adjudications."""
import argparse
import json
import copy
import re
import experiment as e
import native_evaluation as n
import service_evaluation as s
from paced_runner import paced

def literalize_serialized_witnesses(row,packet):
    """Restore source text, never dates/words/verdicts, for quote serialization."""
    sources={str(x['id']):x['content'] for x in packet['actual_sources']};out=[];notes=[]
    def folded(text):
        chars=[];offsets=[];table={'‘':"'",'’':"'",'“':'"','”':'"','\u00a0':' '}
        for i,c in enumerate(text):
            if 0x1F600<=ord(c)<=0x1F64F or c=='\ufe0f':continue
            c=table.get(c,c)
            if c.isspace():
                if chars and chars[-1]==' ':continue
                c=' '
            chars.append(c);offsets.append(i)
        return ''.join(chars),offsets
    for w in copy.deepcopy(row['witnesses']):
        mini={'witnesses':[w]}
        try:s.validate_sources(mini,packet);out.extend(mini['witnesses']);continue
        except AssertionError:pass
        sid=str(w['source_id']);text=sources[sid];needle=folded(w['quote'].strip())[0];hay,index=folded(text);start=hay.find(needle)
        spans=[];rule=None
        if start>=0 and needle:
            actual=text[index[start]:index[start+len(needle)-1]+1]
            assert folded(actual)[0]==needle
            spans=[dict(source_id=sid,quote=actual)];rule='Restored original face emoji/whitespace/typographic quotes; every lexical character unchanged.'
        else:
            m=re.match(r'^([\w -]+:)\s*(.+)$',w['quote'],re.S)
            if m:
                speaker,body=m.groups();body_fold=folded(body)[0]
                for line in text.splitlines():
                    if not line.startswith(speaker):continue
                    line_fold,positions=folded(line);at=line_fold.find(body_fold,len(speaker))
                    if at>=0 and len(body_fold)>=8:
                        actual=line[positions[at]:positions[at+len(body_fold)-1]+1]
                        spans=[dict(source_id=sid,quote=speaker),dict(source_id=sid,quote=actual)]
                        rule='Speaker label plus a later literal clause in the SAME speaker turn; no words, names or dates corrected.';break
        assert spans,'No exact lexical source mapping for serialized witness'
        assert all(x['quote'] in text for x in spans)
        out.extend(spans);notes.append(dict(reported_witness=w,verified_literal_spans=spans,rule=rule))
    row['witnesses']=out;row['source_resolution_quote_serialization']=notes
    s.validate_sources(row,packet)

def prepare():
    plan=e.read(e.RUN/'plan.json');final=e.read(e.RUN/'final_reviews.json');done={r['case_id'] for r in final};jobs=[];transport_unresolved=[]
    cjobs={j['case_id']:j for j in e.read(e.RUN/'service_adjudication_plan.json')}
    for case in e.read(e.RUN/'private_case_key.json'):
        if case in done:continue
        cj=cjobs[case];cp=e.RUN/'service_adjudication'/f"{cj['payload_sha256']}.json"
        if not cp.exists() or e.read(cp).get('status')!='returned':
            transport_unresolved.append(case);continue # no disguised extra transport retry
        packet=e.read(e.RUN/'blind/cases'/f'{case}.json')
        system='Fresh independent masked source judgment. '+e.JUDGE_COMMON+n.CLARIFY+' Return ONE JSON object with all required fields. For witnesses use only 1-3 short CONTIGUOUS clauses copied from actual source content. No timestamps, no omitted words, no concatenated lines in a quote. Put dates in rationale. Do not paraphrase evidence. References are not retrieved evidence.'
        payload=dict(model=plan['model'],temperature=0,max_tokens=4096,messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(packet,ensure_ascii=False))])
        jobs.append(dict(case_id=case,reviewer='D',payload=payload,payload_sha256=e.vh(payload)))
    target=e.RUN/'source_resolution_plan.json'
    if target.exists():assert e.read(target)==jobs
    else:e.write(target,jobs)
    e.write(e.RUN/'source_resolution_eligibility.json',dict(semantic_invalid_cases=[j['case_id'] for j in jobs],transport_unresolved_not_resent=transport_unresolved))
    print('Invalid-adjudication fresh source resolutions',len(jobs),flush=True)

def collect():
    final=e.read(e.RUN/'final_reviews.json');done={r['case_id'] for r in final};errors=[]
    for j in e.read(e.RUN/'source_resolution_plan.json'):
        if j['case_id'] in done:continue
        p=e.RUN/'source_resolution'/f"{j['payload_sha256']}.json"
        try:
            rec=e.read(p);assert rec['status']=='returned' and rec['finish_reason']=='stop'
            r=e.parse_json(rec['text']);e.validate_review(r,j['case_id']);packet=e.read(e.RUN/'blind/cases'/f"{j['case_id']}.json")
            try:s.validate_sources(r,packet)
            except AssertionError:literalize_serialized_witnesses(r,packet)
            final.append(dict(r,decision_origin='fresh_masked_source_resolution_after_invalid_adjudication',receipt=str(p.relative_to(e.ROOT))));done.add(j['case_id'])
        except Exception as exc:errors.append(dict(case_id=j['case_id'],error=type(exc).__name__+':'+str(exc)))
    e.write(e.RUN/'final_reviews.json',final);e.write(e.RUN/'source_resolution_status.json',dict(final_cases=len(final),errors=errors));print('Final cases',len(final),'resolution errors',len(errors),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run','collect']);args=ap.parse_args();plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    if args.stage=='prepare':prepare()
    elif args.stage=='collect':collect()
    else:
        try:paced(e.read(e.RUN/'source_resolution_plan.json'),'source_resolution',plan)
        finally:collect()
