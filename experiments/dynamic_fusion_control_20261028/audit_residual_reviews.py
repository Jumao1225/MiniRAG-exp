"""Read-only recovery eligibility audit; never sends requests."""
import json
from pathlib import Path

run = Path(__file__).parent / 'runs/unified_acc_v1'
failures = json.loads((run / 'failures/indexed_initial_plan.json').read_text(encoding='utf-8'))
rows = []
for job in failures['jobs']:
    receipt = json.loads((run / job['receipt']).read_text(encoding='utf-8'))
    digest = job['payload_sha256']
    count = 1 + len(list((run / 'attempt_history/indexed_initial_plan' / digest).glob('*.json')))
    if receipt['status'] == 'started':
        action = 'blocked_uncertain_do_not_resend'
    elif receipt.get('finish_reason') == 'length':
        action = 'registered_length_recovery_only'
    elif 'UNEXPECTED_EOF_WHILE_READING' in receipt.get('error', '') and count < 9:
        action = 'eligible_bounded_transport_recovery'
    else:
        action = 'blocked_requires_audit'
    rows.append(dict(payload_sha256=digest, attempts=count, remaining_transport_cap=max(0, 9-count), action=action))
print(json.dumps(dict(raw_initial_receipts=len(list((run/'indexed_reviews').glob('*.json'))), rows=rows), indent=2))
