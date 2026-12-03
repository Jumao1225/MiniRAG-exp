"""Offline delivery state and artifact hash seal; makes no service calls."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs' / 'v1'

def main():
    now = datetime.now(timezone.utc).isoformat()
    old_path = RUN / 'live_state.json'
    old = json.loads(old_path.read_text(encoding='utf-8-sig'))
    archive = RUN / 'live_state_before_delivery.json'
    if not archive.exists():
        archive.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding='utf-8')
    state = dict(
        updated_utc=now,
        status='report_delivered_with_unverified_full_independent_effects',
        verdict='C', active_exec_session=None, active_command=None,
        authorized_external_export=True, general_retry_authorized=True,
        logical_outputs=260, planned_logical_outputs=264,
        unique_blind_cases=251, same_model_final_labels=251,
        primary_evaluation_status='invalid_primary_same_model_evaluation',
        native_sufficiency_complete=66,
        native_target_completed=56, native_target_planned=105,
        alternate_judge_attempted=1, alternate_judge_valid_responses=0,
        alternate_judge_block='HTTP403 insufficient_user_quota; no retry',
        remaining_required_measurement='Credible full independent answer evaluation and intervention effects remain UNVERIFIED.',
        report='RAG_EVENT_TEMPORAL_GROUNDING_VALIDATION.md',
        api_calls_after_delivery_seal=0,
    )
    old_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    paths = [ROOT / state['report']]
    paths += sorted(BASE.glob('*.py')) + sorted(BASE.glob('*.md'))
    paths += sorted(RUN.glob('*.json')) + sorted(RUN.glob('*.md')) + sorted(RUN.glob('*.csv'))
    seal_path = RUN / 'delivery_hash_seal.json'
    paths = sorted(set(p for p in paths if p != seal_path))
    hashes = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    seal_path.write_text(json.dumps(dict(created_utc=now, algorithm='sha256', files=hashes,
        note='Top-level delivery artifacts and helpers. Frozen inference/core/input checks are separately recorded by final_artifact_audit.json; hashes do not validate semantic grades.'),
        ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(sealed_files=len(hashes), report_exists=paths[0].exists(), verdict='C', independent_effects='UNVERIFIED')))

if __name__ == '__main__':
    main()
