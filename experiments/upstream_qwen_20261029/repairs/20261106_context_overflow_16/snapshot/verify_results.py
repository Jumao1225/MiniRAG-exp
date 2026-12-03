"""Independent full-coverage audit; never regenerates answers or changes scores."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def verify():
    errors = []
    checks = {}

    def require(condition, message):
        if not condition:
            errors.append(message)

    manifest = read_json(HERE/'manifest.json')
    status = read_json(HERE/'status.json')
    require(status['stage'] == 'complete', 'Pipeline has not completed every stage')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=HERE/'repo', text=True).strip()
    require(commit == manifest['commit'], 'Repository commit differs from manifest')
    for relative, digest in read_json(HERE/'source_sha256.json').items():
        path = HERE/'repo'/relative
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                'Upstream file changed: '+relative)
    for relative, digest in read_json(HERE/'data_sha256.json').items():
        path = HERE/'data'/relative
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                'Source document changed: '+relative)
    launch = read_json(HERE/'launch_receipt.json')
    if (HERE/'repairs/registered_hashes.json').exists():
        launch.update(read_json(HERE/'repairs/registered_hashes.json'))
        checks['repair_receipt'] = read_json(HERE/'resume.json')
    for relative,key in [('adapter.py','adapter_sha256'),('run.py','runner_sha256')]:
        require(hashlib.sha256((HERE/relative).read_bytes()).hexdigest() == launch[key],
                'Adapter/runner changed since launch; inspect repair provenance: '+relative)
    expected = {'doc-'+hashlib.md5(p.read_text(encoding='utf-8').strip().replace('\x00','').encode()).hexdigest()
                for p in (HERE/'data').rglob('*.txt')}
    docs = read_json(HERE/'index/kv_store_full_docs.json')
    require(len(expected) == len(docs) == 442 and set(docs) == expected, 'Document coverage differs')
    chunks = read_json(HERE/'index/kv_store_text_chunks.json')
    chunk_doc_ids = {v.get('full_doc_id') for v in chunks.values()}
    require(expected <= chunk_doc_ids, 'Some documents have no saved chunks')
    checks['documents'] = {'source': len(expected), 'indexed':len(docs), 'chunks':len(chunks)}
    vector_dimensions = {}
    for path in (HERE/'index').glob('vdb_*.json'):
        dimension = read_json(path).get('embedding_dim')
        vector_dimensions[path.name] = dimension
        require(dimension == 384, 'Unexpected vector dimensions: '+path.name)
    require(len(vector_dimensions) == 4, 'Expected all four original vector stores')
    checks['vector_dimensions'] = vector_dimensions
    source = read_csv(HERE/'repo/dataset/LiHua-World/qa/query_set.csv')
    answers = read_csv(HERE/'answers.csv')
    require(len(source) == len(answers) == 637, 'Answer coverage differs')
    require([(r['Question'],r['Gold Answer']) for r in source] ==
            [(r['Question'],r['Gold Answer']) for r in answers], 'Question/gold order differs')
    require(all(r.get('minirag','').strip() and r['minirag'].strip() != 'Error' for r in answers),
            'Empty or failed answers')
    judgments = [json.loads(line) for line in (HERE/'judgments.jsonl').read_text(encoding='utf-8').splitlines()]
    expected_ids = [hashlib.sha256(json.dumps({'row_index':i,'answer':r},sort_keys=True,ensure_ascii=False).encode()).hexdigest() for i,r in enumerate(answers,1)]
    require([j.get('row_index') for j in judgments] == list(range(1,638)), 'Judgment row indices differ')
    require(len(judgments) == len(set(j['id'] for j in judgments)) == 637, 'Judgment coverage/uniqueness differs')
    require(expected_ids == [j['id'] for j in judgments], 'Judgments do not match ordered answers')
    require(all(type(j.get('score')) is int and j['score'] in (-1,0,1) for j in judgments), 'Invalid scores')
    require(all(j.get('judge_model') == manifest['model'] for j in judgments), 'Judge model differs')
    counts = collections.Counter(j['score'] for j in judgments)
    metrics = {'ACC':counts[1]/637, 'ERR':counts[-1]/637, 'unanswerable_rate':counts[0]/637}
    reported = read_json(HERE/'acc.json')
    require(reported.get('rows') == 637, 'Reported denominator differs')
    require(reported.get('counts') == {str(s):counts[s] for s in (-1,0,1)}, 'Reported score counts differ')
    require(abs(reported.get('ACC',-1)-metrics['ACC']) < 1e-12, 'Reported ACC arithmetic differs')
    checks['scores'] = {'rows':len(judgments), 'counts':dict(counts), **metrics}
    return {'verified':not errors, 'checked_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'errors':errors, 'checks':checks,
            'limitation':'Coverage and arithmetic verification only. Qwen same-model judgments may be wrong; no independent answer-quality validation or strict paper equivalence is established.'}


if __name__ == '__main__':
    try:
        receipt = verify()
    except (OSError, KeyError, ValueError) as exc:
        receipt = {'verified':False, 'checked_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                   'errors':[f'{type(exc).__name__}: {exc}'], 'state':'incomplete or invalid artifacts'}
    output = json.dumps(receipt, ensure_ascii=False, indent=2)
    (HERE/'verification.json').write_text(output, encoding='utf-8')
    print(output)
    raise SystemExit(0 if receipt['verified'] else 1)
