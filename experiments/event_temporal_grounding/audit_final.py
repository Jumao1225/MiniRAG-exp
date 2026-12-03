"""Offline artifact integrity audit. Does not decide factual labels."""
import csv
import io
import json
import copy
from collections import Counter
from dotenv import dotenv_values
import experiment as e

def main():
    errors=[];csv_span_notes=[];plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    contexts=e.read(e.OLD/'contexts.json');outputs=e.read(e.RUN/'outputs.json')
    omap={(str(r['query_id']),r['method']):r for r in outputs}
    assert len(omap)==len(outputs)
    oldjobs={str(j['query_id']):j for j in e.read(e.OLD/'plan.json')['jobs']}
    assert plan['verify_system']==e.VERIFY
    for j in plan['jobs']:
        assert contexts[j['query_id']]['context'] in j['payload']['messages'][0]['content']
        expected=copy.deepcopy(oldjobs[j['query_id']]['payload'])
        if j['method']=='Structured':expected['messages'][0]['content']+='\n'+e.STRUCT
        assert j['payload']==expected and e.vh(j['payload'])==j['payload_sha256']
        rec=e.read(e.RUN/'generation'/f"{j['payload_sha256']}.json")
        assert rec['status']=='returned' and rec['reported_model']==plan['model'] and rec['payload']==expected
    for j in e.read(e.RUN/'semantic_verification_plan.json'):
        data=json.loads(j['payload']['messages'][1]['content'])
        assert set(data)=={'QUESTION','CONTEXT','DRAFT'}
        assert data['CONTEXT']==contexts[j['query_id']]['context'] and data['QUESTION']==contexts[j['query_id']]['question']
        assert data['DRAFT']==omap[j['query_id'],j['parent_method']]['answer']
        assert j['payload']['messages'][0]['content']==e.VERIFY and e.vh(j['payload'])==j['payload_sha256']
        rec=e.read(e.RUN/'verification'/f"{j['payload_sha256']}.json")
        assert rec['status']=='returned' and rec['reported_model']==plan['model'] and rec['payload']==j['payload']
    for o in outputs:
        if o['serialization']=='verbatim_final_section':
            r=e.read(e.ROOT/o['receipt']);assert r['text'][o['start_character']:o['end_character']]==o['answer'] and e.vh(r['text'])==o['original_text_sha256']
    key=e.read(e.RUN/'private_case_key.json');final=e.read(e.RUN/'final_reviews.json')
    ids=[r['case_id'] for r in final];assert len(ids)==len(set(ids)) and set(ids)<=set(key)
    for case in key:
        p=e.read(e.RUN/'blind/cases'/f'{case}.json')
        assert not ({'method','query_id','old_label','review'} & set(p))
    for r in final:
        e.validate_review(r,r['case_id']);p=e.read(e.RUN/'blind/cases'/f"{r['case_id']}.json")
        sources={str(s['id']):s['content'] for s in p['actual_sources']}
        assert all(w['quote'] in sources[str(w['source_id'])] for w in r['witnesses'])
    suff=e.read(e.RUN/'context_sufficiency_native.json');assert len(suff)==66 and len({str(r['query_id']) for r in suff})==66
    for r in suff:
        q=str(r['query_id']);context=contexts[q]['context'];section=context.split('-----Sources-----\n```csv\n',1)[1].split('\n```',1)[0]
        sources={x[0]:x[1] for x in list(csv.reader(io.StringIO(section)))[1:]}
        for w in r['witnesses']:
            assert w['quote'] in context
            quote=w['quote'];source=sources.get(str(w['source_id']),'')
            decoded=quote.replace('""','"')
            if quote not in source and decoded not in source:
                if decoded.endswith('"') and decoded[:-1] in source:
                    csv_span_notes.append(dict(query_id=q,source_id=w['source_id'],note='Native raw-Context span included closing CSV field delimiter; all preceding characters match parsed actual source. No quote, fact or label rewritten.'))
                else:errors.append(dict(stage='native_sufficiency_source_id_check',query_id=q,source_id=w['source_id']))
    active=[];states=Counter()
    for path in (e.RUN/'attempts').rglob('*.json'):
        r=e.read(path);states[r['status']]+=1
        if r['status']=='started':active.append(str(path.relative_to(e.ROOT)))
    histories=[set(p.name for p in (e.RUN/folder).rglob('*.json')) for folder in ['retry_history','explicit_retry_history']]
    assert not histories[0]&histories[1],'More than one retry-history class for a payload'
    cfg=dotenv_values(e.ROOT/'.env',encoding='utf-8-sig');secret=cfg.get('MODEL_API_KEY');assert secret
    leak=[]
    for path in e.RUN.rglob('*'):
        if path.is_file() and path.suffix in ['.json','.jsonl','.md','.csv','.txt'] and secret in path.read_text(encoding='utf-8-sig',errors='replace'):leak.append(str(path.relative_to(e.ROOT)))
    assert not leak,'Credential found in saved artifact'
    result=dict(frozen_inputs_core_and_generation_code_match=True,inference_contains_only_frozen_evidence_question_and_model_draft=True,logical_outputs=len(outputs),output_counts=dict(Counter(o['method'] for o in outputs)),unique_blind_cases=len(key),final_cases=len(final),missing_final_cases=sorted(set(key)-set(ids)),sufficiency_rows=len(suff),native_csv_span_notes=csv_span_notes,current_attempt_states=dict(states),unsettled_api_attempts=active,original_retry_histories_disjoint=True,credential_literal_scan_passed=True,source_check_errors=errors,note='Artifact integrity and exact source-span checks only, not human validation of semantic verdicts.')
    e.write(e.RUN/'final_artifact_audit.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
