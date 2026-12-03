"""Validate isolated target source audits without reading method keys or main grades."""
import json
from pathlib import Path
import experiment as e

ROOT = Path(__file__).resolve().parents[2]
N = Path(__file__).resolve().parent / 'runs' / 'v1' / 'native_target_audit'

def main():
    manifest = e.read(N / 'manifest.json')
    result, missing, errors = [], [], []
    allowed = {'event_identity','temporal_order','temporal_arithmetic','event_state','evidence_attribution','unsupported_extra','retrieval_gap','reference_ambiguity'}
    for item in manifest:
        path = ROOT / item['output']
        if not path.exists():
            missing.append(item['batch_id'])
            continue
        try:
            rows = e.read(path)
            assert isinstance(rows, list) and len(rows) == len(item['case_ids']), 'case count'
            assert {r['case_id'] for r in rows} == set(item['case_ids']), 'case set'
            packets = {p['case_id']: p for p in e.read(ROOT / item['input'])}
            validated = []
            for row in rows:
                e.validate_review(row, row['case_id'])
                assert set(row['issues']) <= allowed, 'issue vocabulary'
                sources = {str(s['id']): s['content'] for s in packets[row['case_id']]['actual_sources']}
                assert all(str(sid) in sources for sid in row['source_ids']), 'source ids'
                assert 'reference_issue' in row and (row['reference_issue'] is None or isinstance(row['reference_issue'], str)), 'reference issue'
                for witness in row['witnesses']:
                    sid = str(witness['source_id'])
                    assert sid in sources and witness['quote'] in sources[sid], 'nonliteral source quote'
                validated.append(dict(row, receipt=item['output']))
            result.extend(validated)
        except Exception as exc:
            errors.append({'batch_id': item['batch_id'], 'error': str(exc) or type(exc).__name__})
    assert len({r['case_id'] for r in result}) == len(result), 'duplicate cases'
    e.write(N / 'collected_reviews.json', result)
    status = dict(completed_batches=len(manifest)-len(missing)-len(errors), total_batches=len(manifest), valid_cases=len(result), expected_cases=sum(len(i['case_ids']) for i in manifest), missing=missing, errors=errors)
    e.write(N / 'target_collection_status.json', status)
    print(json.dumps(status, ensure_ascii=False))

if __name__ == '__main__':
    main()
