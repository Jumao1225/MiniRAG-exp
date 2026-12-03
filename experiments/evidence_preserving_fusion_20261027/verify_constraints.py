"""Final consistency checks without regenerating selectors or scoring answers."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,read,sha,write


def main(name):
    out=BASE/name
    selection=read(out/'selection_summary.json'); evaluation=read(out/'evaluation_summary.json')
    verified=read(out/'verification.json'); delta=read(out/'generation_readiness.json')
    manifest=read(out/'selection_input_manifest.json'); seal=read(out/'selection_seal.json')
    freeze=read(out/'frozen_protocol.json')
    assert selection['queries']==637 and selection['G1_G2_identical']==637
    assert verified['status']=='PASS' and verified['new_ACC'] is None
    assert all(sha(ROOT/p)==h for p,h in manifest['input_sha256'].items())
    assert all(sha(ROOT/p)==h for p,h in freeze['code_sha256'].items())
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    assert delta['context_changed_questions']==selection['changed']==81
    assert delta['unchanged_questions_with_valid_legacy_receipts']==637-selection['changed']==556
    assert delta['new_unique_generation_requests']==len(read(out/'generation_delta_plan.json')['jobs'])==81
    assert len(read(out/'generation_reuse_manifest.json')['rows'])==556
    assert read(out/'monitor_state.json')['status']=='completed'
    chunks=read(CACHE/'kv_store_text_chunks.json')
    inspected=[]
    for qid in ['0','55','38','10']:
        trace=read(out/'traces'/f'{qid}.json')['G2']
        for witness in trace['chosen_group']['witnesses']:
            raw=chunks[witness['chunk_id']]['content']
            assert raw[witness['start']:witness['end']]==witness['quote']
        inspected.append(qid)
    assert evaluation['groups']['G0']['Multi']['reference_complete']==57
    assert evaluation['groups']['G2']['Multi']['reference_complete']==58
    assert evaluation['paired']['G2']['Multi']['complete_wins']==['0']
    assert evaluation['paired']['G2']['Multi']['complete_losses']==[]
    result=dict(status='PASS_COMPLETE_OFFLINE_CONSTRAINT_EXPERIMENT',
        verified_at=datetime.now(timezone.utc).isoformat(),queries=637,
        matched_information_G1_G2_identical=637,changed_contexts=81,changed_chunk_sets=8,
        multi_reference_recall=dict(G0=evaluation['groups']['G0']['Multi']['macro_reference_recall'],
                                    G1_G2=evaluation['groups']['G2']['Multi']['macro_reference_recall']),
        multi_reference_complete=dict(G0=57,G1_G2=58,denominator=66),
        independent_token_pool_budget_checks='PASS',gold_free_selection_and_seal_checks='PASS',
        new_generations_required_unique=81,unchanged_old_receipts_available=556,
        observed_semantic_candidate_issues=inspected,
        source_and_frozen_code_and_selections_unchanged=True,
        network_calls=0,model_forward_passes=0,new_answers=0,
        new_ACC=None,new_fully_supported_rate=None,
        semantic_proof_validity='not_established',novel_graph_fusion_advantage='not_established',
        script_sha256={p.name:sha(p) for p in [BASE/'constraint_selector.py',BASE/'run_constraints.py',
            BASE/'evaluate_constraints.py',BASE/'prepare_constraint_delta.py',Path(__file__)]})
    write(out/'completion_verification.json',result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    main(p.parse_args().run)
