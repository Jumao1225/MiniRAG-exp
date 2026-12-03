"""Collect only answer-free native sufficiency; never touch answer reviews."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(__file__).resolve().parent / 'runs' / 'v1'
N = RUN / 'native_evaluation'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

def main():
    key = read(N / 'sufficiency_key.json')
    manifest = read(N / 'sufficiency_manifest.json')
    result, missing, errors = [], [], []
    for item in manifest:
        path = ROOT / item['output']
        if not path.exists():
            missing.append(item['batch_id'])
            continue
        try:
            rows = read(path)
            assert isinstance(rows, list), 'output must be list'
            assert len(rows) == len(item['case_ids']), 'case count'
            assert {r['case_id'] for r in rows} == set(item['case_ids']), 'case set'
            packets = {p['case_id']: p for p in read(ROOT / item['input'])}
            validated = []
            for row in rows:
                assert row['context_sufficiency'] in ('sufficient', 'insufficient', 'ambiguous'), 'verdict'
                assert isinstance(row['rationale'], str), 'rationale'
                assert isinstance(row['witnesses'], list), 'witness list'
                for witness in row['witnesses']:
                    assert witness['quote'] and witness['quote'] in packets[row['case_id']]['actual_context'], 'nonliteral actual quote'
                for qid in key[row['case_id']]:
                    validated.append(dict(query_id=qid, **row))
            result.extend(validated)
        except Exception as exc:
            errors.append({'batch_id': item['batch_id'], 'error': str(exc) or type(exc).__name__})
    assert len({r['query_id'] for r in result}) == len(result), 'duplicate query'
    write(RUN / 'context_sufficiency_native.json', result)
    status = dict(completed_batches=len(manifest)-len(missing)-len(errors), total_batches=len(manifest), native_rows=len(result), missing=missing, errors=errors)
    write(N / 'sufficiency_collection_status.json', status)
    print(json.dumps(status, ensure_ascii=False))

if __name__ == '__main__':
    main()
