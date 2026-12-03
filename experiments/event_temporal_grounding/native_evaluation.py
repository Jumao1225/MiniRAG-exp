"""Prepare and collect genuinely masked native reviews; no network or agent calls."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import experiment as e

N=e.RUN/'native_evaluation'
CLARIFY='''
Clarification: temporal before/after alone never requires causality, immediacy or
a common conversation. Safe bounds can resolve a threshold without an exact
completion date; do not substitute a planned date for actual completion.
Calendar-date differences are allowed when only calendar dates are claimed;
explicit exact elapsed time must respect timestamps. Do not invent a substantive
error from harmless calendar rounding. Judge all material extra claims too.
Evaluate each case independently; never compare or rank cases. Method labels,
old scores and peer reviews are absent. Verify every quote against its actual
source programmatically before saving. Return a JSON list, one object per case,
using the required schema and original case_id. No outside knowledge or API.
'''

def batches(packets,seed):
    rng=random.Random(seed);todo=list(packets);rng.shuffle(todo);out=[]
    while todo:
        group=[];used=set();rest=[]
        for p in todo:
            if len(group)<4 and p['question'] not in used:group.append(p);used.add(p['question'])
            else:rest.append(p)
        out.append(group);todo=rest
    return out

def prepare():
    private=e.read(e.RUN/'private_case_key.json');packets=[e.read(e.RUN/'blind/cases'/f'{case}.json') for case in private]
    manifest=[]
    for ri,reviewer in enumerate(['A','B']):
        for i,group in enumerate(batches(packets,e.SEED+ri),1):
            name=f'{reviewer}_{i:03}';path=N/'batches'/f'{name}.json';e.write(path,group)
            manifest.append(dict(batch_id=name,reviewer=reviewer,input=str(path.relative_to(e.ROOT)),output=str((N/f'reviewer_{reviewer}'/f'{name}.json').relative_to(e.ROOT)),case_ids=[p['case_id'] for p in group]))
    e.write(N/'rubric.json',dict(instruction=e.JUDGE_COMMON+CLARIFY,scope='Only read assigned batch and this rubric; only write assigned output. No parent history, other cases, private key, prior grades, network or API.'))
    e.write(N/'manifest.json',manifest)
    # Sufficiency has reference source documents but never a reference answer/model answer.
    contexts=e.read(e.OLD/'contexts.json');seen={};suff=[]
    for q,c in contexts.items():
        candidates=[p for p in packets if p['question']==c['question']]
        if not candidates:raise RuntimeError('Missing reference packet '+q)
        ref=candidates[0];p=dict(question=c['question'],actual_context=c['context'],reference_documents=ref['reference_documents'])
        case=e.vh(['native-sufficiency',p])[:20];p['case_id']=case
        seen.setdefault(case,dict(packet=p,query_ids=[]))['query_ids'].append(q)
    for i,group in enumerate(batches([v['packet'] for v in seen.values()],e.SEED+2),1):
        name=f'S_{i:03}';path=N/'sufficiency_batches'/f'{name}.json';e.write(path,group)
        suff.append(dict(batch_id=name,input=str(path.relative_to(e.ROOT)),output=str((N/'sufficiency_reviews'/f'{name}.json').relative_to(e.ROOT)),case_ids=[p['case_id'] for p in group]))
    e.write(N/'sufficiency_key.json',{case:v['query_ids'] for case,v in seen.items()});e.write(N/'sufficiency_manifest.json',suff)
    e.write(N/'sufficiency_rubric.json',dict(instruction='''Judge only QUESTION and actual_context; raw reference_documents may identify a missing target fact or flawed premise but are not automatically right or retrieved. No generated answer or reference answer is supplied. Accept valid alternative actual evidence. Determine sufficient/insufficient/ambiguous for the actual requested operator and scope. A plan is not completion; a pending state at a dated message can give a lower bound for a threshold without assuming planned execution. Do not require causal/common-thread linkage for before/after. Do not conflate group achievement sharing with blog publication. For lists, compare the raw intended evidence with actual context for demonstrably missing required items; do not invent unseen items. References can be ambiguous. Output JSON list [{case_id,context_sufficiency,rationale,witnesses:[{source_id,quote}],reference_issue:null|text}]. Quote actual sources exactly; indicate reference source IDs distinctly if used in rationale. Only actual sources establish sufficiency. Never use external knowledge.'''))
    print('Prepared',len(manifest),'answer batches,',len(suff),'answer-free sufficiency batches')

def collect():
    parsed=[];missing=[];errors=[];manifest=e.read(N/'manifest.json')
    for item in manifest:
        p=e.ROOT/item['output']
        if not p.exists():missing.append(item['batch_id']);continue
        try:
            rows=e.read(p);assert isinstance(rows,list) and {r['case_id'] for r in rows}==set(item['case_ids']) and len(rows)==len(item['case_ids'])
            packets={x['case_id']:x for x in e.read(e.ROOT/item['input'])};validated=[]
            for r in rows:
                e.validate_review(r,r['case_id'])
                sources={str(x['id']):x['content'] for x in packets[r['case_id']]['actual_sources']}
                assert all(str(w['source_id']) in sources and w['quote'] in sources[str(w['source_id'])] for w in r['witnesses'])
                r=dict(r,reviewer=item['reviewer'],receipt=item['output'],evaluation_engine='native_isolated_batch');validated.append(r)
            parsed.extend(validated)
        except Exception as exc:errors.append(dict(batch_id=item['batch_id'],error=type(exc).__name__))
    e.write(e.RUN/'parsed_reviews.json',parsed)
    e.write(N/'collection_status.json',dict(completed_batches=len(manifest)-len(missing)-len(errors),total_batches=len(manifest),missing=missing,errors=errors,parsed_reviews=len(parsed)))
    skey=e.read(N/'sufficiency_key.json');suff=[]
    for item in e.read(N/'sufficiency_manifest.json'):
        p=e.ROOT/item['output']
        if not p.exists():continue
        try:
            rows=e.read(p);assert isinstance(rows,list) and {r['case_id'] for r in rows}==set(item['case_ids']) and len(rows)==len(item['case_ids'])
            packets={x['case_id']:x for x in e.read(e.ROOT/item['input'])};validated=[]
            for r in rows:
                assert r['context_sufficiency'] in ['sufficient','insufficient','ambiguous']
                assert all(w['quote'] in packets[r['case_id']]['actual_context'] for w in r['witnesses'])
                for q in skey[r['case_id']]:validated.append(dict(query_id=q,**r))
            suff.extend(validated)
        except Exception as exc:errors.append(dict(batch_id=item['batch_id'],error=type(exc).__name__))
    e.write(e.RUN/'context_sufficiency_native.json',suff)
    print('Parsed',len(parsed),'reviews; missing batches',len(missing),'errors',errors,'native sufficiency rows',len(suff))

def adjudication():
    parsed=e.read(e.RUN/'parsed_reviews.json');by=defaultdict(dict)
    for r in parsed:by[r['case_id']][r['reviewer']]=r
    agreed=[];disagreements=[];key=e.read(e.RUN/'private_case_key.json')
    fields=['task_verdict','support_verdict','context_sufficiency','abstained','unwarranted_abstention']
    for case in key:
        if set(by[case])!={'A','B'}:continue
        a,b=by[case]['A'],by[case]['B']
        if all(a[f]==b[f] for f in fields) and set(a['issues'])==set(b['issues']):
            agreed.append(dict(a,decision_origin='two_isolated_native_reviewers_agree',reviewer_B=b))
        else:
            packet=e.read(e.RUN/'blind/cases'/f'{case}.json');disagreements.append(dict(case_id=case,question=packet['question'],packet=packet,review_A=a,review_B=b))
    manifest=[]
    for i,group in enumerate(batches(disagreements,e.SEED+3),1):
        name=f'C_{i:03}';path=N/'adjudication_batches'/f'{name}.json';e.write(path,group)
        manifest.append(dict(batch_id=name,input=str(path.relative_to(e.ROOT)),output=str((N/'adjudications'/f'{name}.json').relative_to(e.ROOT)),case_ids=[p['case_id'] for p in group]))
    e.write(N/'agreed_reviews.json',agreed);e.write(N/'adjudication_manifest.json',manifest)
    e.write(N/'adjudication_rubric.json',dict(instruction='Resolve reviewer disagreements from raw sources, not votes. Their comments can be wrong. '+e.JUDGE_COMMON+CLARIFY))
    print('Agreed',len(agreed),'disagreements',len(disagreements),'adjudication batches',len(manifest))

def finalize():
    final=e.read(N/'agreed_reviews.json');errors=[]
    for item in e.read(N/'adjudication_manifest.json'):
        p=e.ROOT/item['output']
        if not p.exists():continue
        try:
            rows=e.read(p);assert isinstance(rows,list) and {r['case_id'] for r in rows}==set(item['case_ids']) and len(rows)==len(item['case_ids'])
            for r in rows:e.validate_review(r,r['case_id']);final.append(dict(r,decision_origin='masked_native_third_adjudication',receipt=item['output']))
        except Exception as exc:errors.append(dict(batch_id=item['batch_id'],error=type(exc).__name__))
    e.write(e.RUN/'final_reviews.json',final)
    src=e.RUN/'context_sufficiency.json'
    if src.exists() and not (e.RUN/'context_sufficiency_raw_api.json').exists():e.write(e.RUN/'context_sufficiency_raw_api.json',e.read(src))
    e.write(src,e.read(e.RUN/'context_sufficiency_native.json'))
    e.write(N/'final_status.json',dict(final_reviews=len(final),errors=errors,expected_cases=len(e.read(e.RUN/'private_case_key.json'))))
    print('Final native reviews',len(final),'errors',errors)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['prepare','collect','adjudication','finalize']);args=ap.parse_args();globals()[args.mode]()
