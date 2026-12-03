"""Prepare a local incremental answer manifest. No network client or --send option."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,FROZEN,read,write,sha,tokenizer_and_prompt


def legacy_hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def main(name):
    out=BASE/name
    assert read(out/'verification.json')['status']=='PASS'
    seal=read(out/'selection_seal.json')
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    plan=read(FROZEN/'generation_plan.json')
    old={j['query_id']:j for j in plan['jobs'] if j['method']=='Hybrid'}
    assert len(old)==637
    _,template=tokenizer_and_prompt()
    reuse=[]; new={}; all_payloads=set(); changed=[]
    for qid,job in old.items():
        assert legacy_hash(job['payload'])==job['payload_sha256']
        old_context=read(FROZEN/'contexts'/f'{qid}.json')['methods']['Hybrid']['context']
        context=read(out/'contexts'/f'{qid}.json')
        receipt_path=FROZEN/'responses'/(job['payload_sha256']+'.json')
        receipt=read(receipt_path)
        assert receipt['status'] in ('returned','success') and receipt['payload']==job['payload']
        assert receipt.get('answer','').strip() and not receipt.get('truncated') and receipt.get('finish_reason')!='length'
        assert not receipt.get('reported_model') or receipt['reported_model']==job['payload']['model']
        assert job['payload']['temperature']==0 and job['payload']['max_tokens']==4096
        assert job['payload']['messages']==[
            dict(role='system',content=template.format(context_data=old_context,response_type='Multiple Paragraphs')),
            dict(role='user',content=context['question'])]
        all_payloads.add(job['payload_sha256'])
        same=context['methods']['G2']['context']==old_context
        if same:
            reuse.append(dict(qid=qid,methods=['G1','G2'],legacy_method='Hybrid',
                receipt_path=str(receipt_path.relative_to(ROOT)),receipt_sha256=sha(receipt_path),
                payload_sha256=job['payload_sha256'],basis='exact_question_context_prompt_and_parameter_match'))
            continue
        changed.append(qid)
        payload=copy.deepcopy(job['payload'])
        payload['messages'][0]['content']=template.format(context_data=context['methods']['G2']['context'],response_type='Multiple Paragraphs')
        h=legacy_hash(payload)
        all_payloads.add(h)
        entry=new.setdefault(h,dict(payload_sha256=h,payload=payload,logical_cases=[]))
        entry['logical_cases'].append(dict(qid=qid,methods=['G1','G2'],context_path=str((out/'contexts'/f'{qid}.json').relative_to(ROOT))))
    result=dict(status='PREPARED_NOT_SENT',model=plan['model'],temperature=0,max_tokens=4096,
        context_changed_questions=len(changed),unchanged_questions_with_valid_legacy_receipts=len(reuse),
        new_logical_method_answers=2*len(changed),new_unique_generation_requests=len(new),
        all_three_methods_synchronous_unique_generation_requests=len(all_payloads),
        reused_qids=[r['qid'] for r in reuse],changed_qids=changed,
        network_calls=0,new_answers=0,new_ACC=None,fully_supported_rate=None,
        caveat='Incremental reuse preserves old batch answers; later new answers are not a contemporaneous three-arm run. Same backend/time drift cannot be excluded. Fresh scoring still requires strict source witnesses; candidate hints are not proof.',
        readiness='Do not send merely because recall improved: native review found object/event slot mismatches. Resolve or explicitly study those before paid generation.',
        price='unknown; no monetary estimate asserted')
    write(out/'generation_delta_plan.json',dict(summary=result,jobs=list(new.values())))
    write(out/'generation_reuse_manifest.json',dict(rows=reuse))
    write(out/'generation_readiness.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('reused_qids','changed_qids')},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    main(p.parse_args().run)
