"""Offline diagnostic candidates only. Never changes ratings used in evaluation."""
import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
import evaluation as ev

FIELDS={'case_id','task_verdict','support_verdict','rationale','source_ids',
        'reference_issue','confidence','evidence_quotes','reference_quotes'}
TRANSLATE=str.maketrans({'\u2018':"'",'\u2019':"'",'\u201c':'"','\u201d':'"'})

def normalized_with_positions(text):
    chars=[];positions=[]
    for i,c in enumerate(text):
        c=c.translate(TRANSLATE)
        if c.isspace():c=' '
        if c==' ' and chars and chars[-1]==' ':continue
        chars.append(c);positions.append(i)
    return ''.join(chars),positions

def exact_source_span(quote,source):
    """Recover typography/whitespace only within the originally cited source."""
    if quote in source:return quote
    q,_=normalized_with_positions(quote);s,positions=normalized_with_positions(source)
    if not q.strip():return None
    start=s.find(q)
    if start<0:return None
    span=source[positions[start]:positions[start+len(q)-1]+1]
    return span if normalized_with_positions(span)[0]==q else None

def candidate(receipt,packet):
    text=receipt['answer'].strip()
    if text.startswith('```'):text=re.sub(r'^```(?:json)?\s*|\s*```$','',text)
    rating=json.loads(text);actions=[]
    if isinstance(rating,list) and len(rating)==1 and isinstance(rating[0],dict):rating=rating[0]
    if isinstance(rating,dict) and set(rating)=={'case'} and isinstance(rating['case'],dict):
        rating=rating['case'];actions.append('single_case_wrapper')
    if not isinstance(rating,dict):raise ValueError('Rating is not an unambiguous object')
    rating=copy.deepcopy(rating)
    for key in list(rating):
        canonical=key.strip().lower()
        if canonical in FIELDS and key!=canonical:
            if canonical in rating:raise ValueError('Conflicting field aliases')
            rating[canonical]=rating.pop(key);actions.append('field_spelling:'+key)
    for field,docs in [('evidence_quotes',packet['actual_sources']),('reference_quotes',packet['reference_documents'])]:
        lookup={str(d['id']):d['content'] for d in docs}
        if field=='evidence_quotes' and packet.get('actual_graph_context','').strip():lookup['GRAPH']=packet['actual_graph_context']
        for item in rating.get(field,[]):
            if not isinstance(item,dict):continue
            sid=str(item.get('source_id'));quote=item.get('quote')
            if sid in lookup and isinstance(quote,str) and quote not in lookup[sid]:
                span=exact_source_span(quote,lookup[sid])
                if span is not None:
                    item['quote']=span;actions.append('typography_or_whitespace:'+field)
    # All original strict checks must still pass. No missing fields/IDs/verdicts invented.
    ev.parse_rating({'answer':json.dumps(rating,ensure_ascii=False)},packet)
    return rating,actions

def audit(run):
    rows=[];counts=Counter();errors=Counter()
    for name in ['review_plan.json','adjudication_plan.json']:
        if not (run/name).exists():continue
        for job in ev.read(run/name)['jobs']:
            path=run/job.get('response_subdir','reviews')/(job['payload_sha256']+'.json')
            row=dict(plan=name,payload_sha256=job['payload_sha256'],case_id=job['case_id'],reviewer=job['reviewer'])
            if not path.exists():row['classification']='missing_receipt'
            else:
                try:
                    rec=ev.valid_receipt(path,job)
                    if rec is None:raise ValueError('Receipt not returned or truncated')
                    packet=ev.read(run/'masked_review/cases'/(job['case_id']+'.json'))
                    row['original_receipt_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
                    try:
                        ev.parse_rating(rec,packet);row['classification']='original_valid'
                    except (ValueError,KeyError,TypeError) as exc:
                        row['original_error']=str(exc)
                        try:
                            proposed,actions=candidate(rec,packet)
                            row.update(classification='format_recoverable_candidate',actions=actions,proposed_rating=proposed)
                        except (ValueError,KeyError,TypeError) as remaining:
                            row.update(classification='requires_review',remaining_error=str(remaining));errors[str(remaining)]+=1
                except (ValueError,KeyError,TypeError) as exc:
                    row.update(classification='requires_review',remaining_error=str(exc));errors[str(exc)]+=1
            counts[row['classification']]+=1;rows.append(row)
    result=dict(diagnostic_only=True,applied_to_metrics=False,remote_calls=0,counts=dict(counts),remaining_error_counts=dict(errors),rows=rows)
    ev.write(run/'review_receipt_audit.json',result)
    lines=['# Review receipt audit','', 'Diagnostic candidates only; original receipts and evaluation labels are unchanged.','', '|Classification|Count|','|---|---:|']
    lines += [f'|{key}|{value}|' for key,value in counts.items()]
    lines += ['', 'Only field spelling, singleton wrappers, and quote typography/whitespace within the same declared source are proposed. No source ID, task verdict, support verdict, or missing evidence is inferred. All candidate ratings pass the original strict validator.','', 'Inspect review_receipt_audit.json before adopting a revised evaluation protocol.']
    (run/'review_receipt_audit.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',required=True,type=Path)
    audit(parser.parse_args().run.resolve())
