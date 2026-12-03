"""Recompute all637 metrics from valid receipts, not subset summary rates."""
import argparse
from collections import Counter
from pathlib import Path
import evaluation as ev
import experiment as runner

METHODS=('TinyBERT','Hybrid')


def check_scope(queries,jobs,methods=METHODS):
    expected={(str(q['id']),method) for q in queries for method in methods}
    keys=[(str(j['query_id']),j['method']) for j in jobs]
    if len(queries)!=637 or len(expected)!=637*len(methods) or len(keys)!=len(expected) or set(keys)!=expected:
        raise ValueError('Not exactly 637 unique questions per method')
    return expected


def metrics(ratings):
    n=len(ratings)
    correct=sum(r['task_verdict']=='correct' for r in ratings)
    supported=sum(r['support_verdict']=='fully_supported' for r in ratings)
    joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in ratings)
    return dict(n=n,correct=correct,fully_supported=supported,joint=joint,
        acc=correct/n if n else None,fully_supported_rate=supported/n if n else None,joint_rate=joint/n if n else None)


def verify(run,methods=METHODS):
    runner.protocol(run)
    if ev.read(run/'full637_acc.json').get('status')!='COMPLETE_PROVISIONAL':
        raise ValueError('Full637 final report is still incomplete')
    if (run/'indexed_review_protocol.json').exists():
        import finish_indexed_acc
        finish_indexed_acc.install_decoder()
    queries=ev.read(run/'queries.json');qa=ev.read(runner.ROOT/'dataset/LiHua-World/qa/query_set.json')
    qmap={str(q['id']):q for q in queries};gplan=ev.read(run/'generation_plan.json')
    expected=check_scope(queries,gplan['jobs'],methods)
    if Counter(q['type'] for q in queries)!=Counter(dict(Multi=66,Single=506,Null=65)):
        raise ValueError('Unexpected LiHua question type counts')
    for path,digest in gplan['context_sha256'].items():
        if runner.sha(run/path)!=digest:raise ValueError('Frozen context fingerprint changed')
    generated={};settings={}
    for job in gplan['jobs']:
        key=(str(job['query_id']),job['method']);qid=key[0]
        if qmap[qid]['question']!=qa[qid]['question'] or qmap[qid]['type']!=qa[qid]['type']:
            raise ValueError('Dataset question identity mismatch')
        rec=ev.valid_receipt(run/'responses'/(job['payload_sha256']+'.json'),job)
        if rec is None or rec.get('provider')!=runner.PROVIDER:raise ValueError('Invalid full-data generation receipt')
        if job['payload']['model']!=runner.MODEL:raise ValueError('Generation model mismatch')
        settings[key]={k:v for k,v in job['payload'].items() if k!='messages'}
        if job['payload']['messages'][-1]['content']!=qmap[qid]['question']:raise ValueError('Generation question mismatch')
        generated[key]=(job,rec)
    for qid in qmap:
        if any(settings[(qid,m)]!=settings[(qid,methods[0])] for m in methods):raise ValueError('Paired generation parameter mismatch')
    reviews=ev.read(run/'review_plan.json')['jobs'];by_case={}
    for job in reviews:
        key=(job['case_id'],job['reviewer'])
        if key in by_case:raise ValueError('Duplicate reviewer for one case')
        by_case[key]=job
    adjobs={j['case_id']:j for j in ev.read(run/'adjudication_plan.json')['jobs']}
    private=ev.read(run/'private_review_key.json');resolved={};resolution_counts=Counter();templates={}
    rubric=ev.read(runner.ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    overrides=ev.read(run/'adjudication_token_overrides.json') if (run/'adjudication_token_overrides.json').exists() else {}
    for case,info in private.items():
        packet=ev.read(run/'masked_review/cases'/(case+'.json'))
        body={k:v for k,v in packet.items() if k!='case_id'}
        if ev.digest(['full-lihua-source-review-v2-null-protocol',body])[:24]!=case:raise ValueError('Anonymous case fingerprint mismatch')
        a,b=[ev.load_rating(run,by_case[(case,role)],packet) for role in ['A','B']]
        if a is None or b is None:raise ValueError('Missing valid A/B rating')
        if (a['task_verdict'],a['support_verdict'])==(b['task_verdict'],b['support_verdict']):
            rating=a;resolution_counts['double_review_agreement']+=1
        else:
            payload=ev.review_payload(packet,rubric,runner.MODEL,'adjudication',[a,b])
            cap=overrides.get(ev.digest(payload))
            if cap is not None:payload['max_tokens']=cap
            job=adjobs[case]
            if job['payload']!=payload or job['payload_sha256']!=ev.digest(payload):raise ValueError('Adjudication is not bound to the actual A/B disagreement')
            rating=ev.load_rating(run,job,packet)
            if rating is None:raise ValueError('Missing valid adjudication')
            resolution_counts['third_request_adjudication']+=1
        for logical in info['logical_jobs']:
            key=(str(logical['query_id']),logical['method']);qid=key[0];job,rec=generated[key]
            if key in resolved:raise ValueError('Logical answer counted more than once')
            if logical['generation_payload_sha256']!=job['payload_sha256'] or info['answer_sha256']!=ev.digest(rec['answer']) or packet['answer']!=rec['answer']:
                raise ValueError('Review does not refer to the actual generated answer')
            if packet['question']!=qa[qid]['question'] or packet['reference_answer']!=qa[qid]['answer'] or packet['evaluation_type']!=qa[qid]['type']:
                raise ValueError('Review question/reference mismatch')
            context_path=Path(job.get('context_path',run/'contexts'/(qid+'.json')))
            if not context_path.is_absolute():context_path=context_path if context_path.exists() else run/context_path
            context=ev.read(context_path)['methods'][key[1]]['context']
            graph,sources=ev.sources_from_context(context)
            if packet['actual_sources']!=sources or packet['actual_graph_context']!=graph:raise ValueError('Review evidence differs from the actual generation context')
            if not any(context in m['content'] for m in job['payload']['messages']):raise ValueError('Frozen context is absent from generation input')
            templates[key]=[{**m,'content':m['content'].replace(context,'<FROZEN_CONTEXT>',1)} for m in job['payload']['messages']]
            resolved[key]=rating
    if set(resolved)!=expected:raise ValueError('Full1274 rating scope missing or duplicated')
    for qid in qmap:
        if any(templates[(qid,m)]!=templates[(qid,methods[0])] for m in methods):raise ValueError('Paired prompt templates differ beyond the frozen context')
    summary=ev.read(run/'evaluation_summary.json');final=ev.read(run/'full637_acc.json')
    if summary['status']!='COMPLETE_PROVISIONAL':raise ValueError('Summary incomplete')
    stored={(str(r['query_id']),r['method']):r for r in summary['rows']}
    if len(summary['rows'])!=len(expected) or set(stored)!=expected:raise ValueError('Summary rows have missing or duplicate logical answers')
    for key,rating in resolved.items():
        saved=stored[key]['rating']['rating']
        if (saved['task_verdict'],saved['support_verdict'])!=(rating['task_verdict'],rating['support_verdict']):raise ValueError('Stored summary verdict differs from validated receipts')
    results={}
    for subset in ['all','Multi','Single','Null']:
        results[subset]={}
        for method in methods:
            m=metrics([rating for (qid,kind),rating in resolved.items() if kind==method and (subset=='all' or qa[qid]['type']==subset)])
            for artifact in [summary,final]:
                reported=artifact['groups'][subset][method]
                if reported['expected']!=m['n'] or reported['resolved']!=m['n']:raise ValueError('Reported denominator mismatch')
                for key in ['correct','fully_supported','joint']:
                    if reported['counts'][key]!=m[key]:raise ValueError('Reported numerator mismatch')
                for key,metric in [('task_accuracy','acc'),('fully_supported_rate','fully_supported_rate'),('joint','joint_rate')]:
                    if abs(reported['resolved_only'][key]-m[metric])>1e-12:raise ValueError('Reported rate mismatch')
            results[subset][method]=m
    report=dict(status='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS',scope=f'637 per method, {len(expected)} generated answers and resolved ratings',disclosure=ev.DISCLOSURE,metrics=results,resolution_counts=dict(resolution_counts))
    ev.write(run/'full637_verification.json',report)
    print(report['status']);print(results['all'])
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',default='full637_v2')
    verify(runner.runpath(parser.parse_args().run))
