"""Windows CSV recovery without changing the frozen experiment implementation."""
import csv
import io
import json
import os
import shutil


def write_csv(path, rows):
    if not rows:
        return
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                         for k, v in row.items()})
    temporary = path.with_suffix(path.suffix + '.pending')
    # Bytes avoid Windows text-mode translation of embedded answer newlines.
    temporary.write_bytes(buffer.getvalue().encode('utf-8-sig'))
    os.replace(temporary, path)


def recover_review(e, run, plan_name):
    path = run / f'answer_review_{plan_name}.csv'
    if not path.exists():
        return
    plan = e.read(run / 'plans' / f'{plan_name}.json')
    gold = e.read(e.ROOT / 'dataset/LiHua-World/qa/query_set.json')
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    ids = [r['query_id'] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(plan['query_ids']):
        raise ValueError('Review rows must match planned query IDs exactly once.')
    normalize = lambda s: s.replace('\r\n', '\n').replace('\r', '\n')
    changed = False
    for row in rows:
        qid = row['query_id']
        expected = {'question': gold[qid]['question'], 'gold_answer': gold[qid]['answer']}
        for arm in ['A', 'D']:
            answer_path = run / 'answers' / plan_name / f'{qid}_{arm}.json'
            if not answer_path.exists():
                raise ValueError(f'Cannot recover review: missing answer {qid}/{arm}')
            expected[f'{arm}_answer'] = e.read(answer_path)['answer']
        for field, value in expected.items():
            value = str(value) if value is not None else ''
            actual = row.get(field)
            if actual is None or normalize(actual) != normalize(value):
                raise ValueError(f'Review text is stale or edited: query={qid}, field={field}')
            changed |= actual != value
            row[field] = value
    if changed:
        backup = path.with_suffix('.before_newline_fix.csv')
        if backup.exists():
            raise ValueError(f'Recovery backup already exists: {backup}; inspect before overwriting')
        shutil.copy2(path, backup)
        write_csv(path, rows)


def install(e):
    original_score = e.score_answers
    e.write_csv = write_csv

    def score(run, plan_name):
        recover_review(e, run, plan_name)
        return original_score(run, plan_name)

    e.score_answers = score
