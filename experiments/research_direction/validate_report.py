"""Validate new audit and immutable prior artifacts; no external calls."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import csv

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    checked = {}
    groups = [
        ('audit_inputs', read(BASE/'input_fingerprint.json')),
        ('h3_offline', read(ROOT/'experiments/h3_selectors/runs/v1/manifest.json')['files']),
        ('h3_answers', read(ROOT/'experiments/h3_answer_validation/runs/v1/artifact_manifest.json')['files']),
        ('h2_inputs', read(ROOT/'experiments/h2_gold_restore/runs/v1/plan.json')['input_sha256']),
    ]
    for name, entries in groups:
        for path, expected in entries.items():
            assert digest(ROOT/path) == expected, f'Changed prior artifact: {path}'
        checked[name] = len(entries)
    a = read(BASE/'full66_audit.json')
    s = a['summary']
    c = read(BASE/'mechanism_statistics.json')['coded_summary']
    cards = read(BASE/'question_evidence_cards.json')
    cases = read(BASE/'seven_case_audit.json')
    assert len(a['per_question']) == len(cards) == 66
    assert {r['query_id'] for r in cards} == {r['query_id'] for r in a['per_question']}
    assert len(a['loss_units']) == s['gold_loss_units'] == 306
    assert Counter(r['reason'] for r in a['loss_units']) == s['gold_loss_reason_units']
    assert s['complete_candidate_pools'] == 66
    assert s['full_gold_strict_incorrect']['units'] == 22
    assert len(s['full_gold_strict_incorrect']['qids']) == 11
    assert c['reader']['conservative_units'] == 21
    assert len(c['reader']['conservative_qids']) == 10
    assert c['event_substitution']['n'] == 25 and c['event_substitution']['units'] == 57
    assert c['event_substitution']['less_pair_ambiguity_n'] == 19
    assert [r['query_id'] for r in cases] == ['16','36','47','49','55','73','33']
    assert len(read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')) == 442
    with (BASE/'per_question_audit.csv').open(encoding='utf-8-sig',newline='') as f:
        assert len(list(csv.DictReader(f))) == 66
    report = (BASE/'FAILURE_MECHANISM_AND_NOVELTY_REPORT.md').read_text(encoding='utf-8')
    assert '**D：' in report and 'Reader可解性控制' in report
    assert '上限40' in report and '不能排除H0' in report
    assert '427' in report and 'SCIMKG' in report
    result = {'status':'PASS', 'prior_artifact_hash_counts':checked,
              'questions':66,'loss_units':306,'cases':7,
              'new_external_model_requests':0,
              'note':'Mechanism coding is post-hoc and not independently reannotated; validation checks consistency, not semantic truth.'}
    (BASE/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    files = {str(p.relative_to(ROOT)):digest(p) for p in sorted(BASE.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts and p.name != 'manifest.json'}
    (BASE/'manifest.json').write_text(json.dumps({'files':files},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__ == '__main__':
    main()
