"""Freeze a proportional type/missing-fact stratified E2 sample, without answer scores."""
from collections import defaultdict, Counter
import hashlib
import json
from pathlib import Path
import random

BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/v1'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    seal = read(RUN / 'data/seal.json')
    for name, digest in seal['artifacts'].items():
        assert sha(RUN / 'data' / name) == digest
    rows = read(RUN / 'analysis/per_query_evidence.json')
    summary = read(RUN / 'analysis/summary.json')
    assert summary['eligibility']['proceed_to_E2']
    strata = defaultdict(list)
    for row in rows:
        if row['eligible_rrf_to_final']:
            missing = sum(not fact['stage_hits']['serialized'] for fact in row['facts'])
            strata[(row['question_type'], missing)].append(row['qid'])
    assert sum(map(len, strata.values())) == summary['eligibility']['count']
    total = sum(map(len, strata.values()))
    size = min(60, total)
    quotas = {key: size * len(ids) // total for key, ids in strata.items()}
    remainder_order = sorted(strata, key=lambda key: (-(size * len(strata[key]) % total), key))
    for key in remainder_order[:size - sum(quotas.values())]:
        quotas[key] += 1
    rng = random.Random(20261110)
    sample = []
    for key in sorted(strata):
        ids = sorted(strata[key], key=int)
        rng.shuffle(ids)
        sample.extend(ids[:quotas[key]])
    rng.shuffle(sample)
    assert len(sample) == len(set(sample)) == size
    output = dict(status='SAMPLE_FROZEN_CONTEXTS_PENDING', seed=20261110,
        sampling='proportional type x missing-fact count; largest remainder allocation',
        eligible=total, sample=sample,
        strata=[dict(question_type=key[0], missing_facts=key[1], eligible=len(strata[key]),
                     sampled=quotas[key]) for key in sorted(strata)],
        inputs={name:sha(RUN/name) for name in ['analysis/summary.json',
            'analysis/per_query_evidence.json','data/split_manifest.json']},
        code_sha256=sha(Path(__file__)), generation_requests=0,
        next='Construct A original, B gold-restored, C matched non-Gold replacements; audit before dispatch')
    out = RUN / 'e2'
    out.mkdir(exist_ok=True)
    path = out / 'sample.json'
    if path.exists():
        assert read(path) == output
    else:
        path.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(sample_size=size,eligible=total,strata=output['strata']),ensure_ascii=False))

if __name__ == '__main__':
    main()
