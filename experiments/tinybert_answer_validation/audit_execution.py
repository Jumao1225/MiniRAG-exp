"""Reconcile raw generation receipts, exact payloads and both token definitions."""
from collections import Counter
import json
import qa_experiment as q

def main():
    run=q.RUN;root=q.ROOT;plan=q.read(run/'plan.json');enc=q.helper.init_tokens()
    assert all(q.sha(root/p)==v for p,v in plan['input_sha256'].items())
    assert q.read(run/'authorization.json')['explicit_destination_consent']['plan_sha256']==q.sha(run/'plan.json')
    attempts=[q.read(p) for p in (run/'attempts').glob('*.json')]
    returned=Counter(r['payload_sha256'] for r in attempts if r['status']=='returned')
    assert all(n==1 for n in returned.values()),'A successful payload must not be regenerated'
    jobs=plan['jobs'];missing=[];token_rows=[]
    for j in jobs:
        path=run/'responses'/f"{j['payload_sha256']}.json"
        if not path.exists():missing.append(j['query_id']);continue
        r=q.read(path);old=q.read(root/j['original_response_path'])
        assert r['status']=='returned' and r['payload']==j['payload'] and q.vh(r['payload'])==j['payload_sha256']
        assert r['reported_model']==plan['model']
        nt=sum(len(enc.encode(m['content'],disallowed_special=())) for m in r['payload']['messages'])
        ot=sum(len(enc.encode(m['content'],disallowed_special=())) for m in old['payload']['messages'])
        assert nt==j['prompt_tokens_o200k'] and nt<=j['original_cap']==ot
        assert {k:v for k,v in r['payload'].items() if k!='messages'}=={k:v for k,v in old['payload'].items() if k!='messages'}
        assert r['payload']['messages'][1]==old['payload']['messages'][1]
        p_new=(r.get('usage') or {}).get('prompt_tokens');p_old=(old.get('usage') or {}).get('prompt_tokens')
        token_rows.append(dict(query_id=j['query_id'],original_o200k=ot,tinybert_o200k=nt,
            original_provider=p_old,tinybert_provider=p_new,provider_over_original=p_new>p_old if p_new is not None and p_old is not None else None,
            provider_delta=p_new-p_old if p_new is not None and p_old is not None else None,
            provider_relative_delta=(p_new-p_old)/p_old if p_new is not None and p_old else None))
    preconnect=[r for r in attempts if r['status']=='failed' and any(c in r.get('error','') for c in ['WinError 10013','WinError 10061']) and 'http_status' not in r]
    other_failed=[r for r in attempts if r['status']!='returned' and r not in preconnect]
    assert not other_failed,'Uncertain or provider failure requires separate handling'
    results=dict(status='PASS_COMPLETE_GENERATION' if not missing else 'PARTIAL_GENERATION',logical_expected=66,unique_expected=65,
        returned_unique=len(returned),returned_logical=len(token_rows),missing_logical_qids=missing,
        total_socket_attempt_records=len(attempts),confirmed_preconnect_failures=len(preconnect),successful_provider_requests=sum(returned.values()),
        successful_payload_reissued=False,models_and_parameters_match=True,original_payloads_reused_unchanged=True,
        protected_files_unchanged=True,o200k_per_query_caps_satisfied=True,provider_equal_budget_all=not any(r['provider_over_original'] for r in token_rows),
        provider_cap_exceeded=[r for r in token_rows if r['provider_over_original']],token_rows=token_rows,
        caveat='o200k cap controlled at selection. Provider usage differs; do not call all66 strictly provider-token-equivalent. Historical model/backend weights not observable.')
    q.write(run/'generation_audit.json',results)
    q.write(run/'budget_sensitivity_definition.json',dict(status='METADATA_DEFINED_BEFORE_FINAL_REVIEW_UNMASKING',
        rule='Exclude a question if TinyBERT provider prompt_tokens > corresponding historical Original provider prompt_tokens; missing usage also excluded.',
        excluded_qids=[r['query_id'] for r in token_rows if r['provider_over_original'] is not False],
        primary_unmodified='All66, fixed o200k cap; secondary sensitivity on provider-budget-respecting subset',
        outcome_information_used=False))
    print(json.dumps({k:v for k,v in results.items() if k not in ['token_rows','provider_cap_exceeded']},ensure_ascii=False))
    print('Provider budget exceptions:',[(r['query_id'],r['provider_delta']) for r in results['provider_cap_exceeded']])

if __name__=='__main__':main()
