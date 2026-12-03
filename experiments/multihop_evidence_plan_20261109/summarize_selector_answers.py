"""Aggregate masked pilot ratings with source-quote validation."""
from collections import defaultdict
import re

from evaluate import BASE, read, write
from selector_answers import TARGET, plan


PUNCTUATION = str.maketrans({'“': '"', '”': '"', '’': "'", '‘': "'" })


def normalize(text):
    text = text.translate(PUNCTUATION).replace('"', '')
    text = re.sub(r"(?<!\w)'|'(?!\w)", '', text)
    text = re.sub(r'\s+([,.;:!?])', r'\1', text)
    return ' '.join(text.split()).casefold()


def quote_present(quote, passage):
    parts = [part.strip() for part in re.split(r'\.{3}|…', quote) if part.strip()]
    if not parts:
        return False
    offset = 0
    for part in parts:
        start = passage.find(part, offset)
        if start < 0:
            return False
        offset = start + len(part)
    return True


def main():
    _, cases = plan()
    totals = defaultdict(lambda: dict(planned=0, generated=0, rated=0, correct=0,
                                     correct_supported=0, conditions=0,
                                     supported_conditions=0, all_conditions=0))
    rows = []
    expected = read(BASE / 'selector_conditions.json')
    condition_row_repairs = {
        '2338-0': dict(indices=[0, 2], reason=(
            'Judge emitted two Guardian evidence rows for the first condition. '
            'Retain its primary Guardian row and its BBC row.'))
    }
    for case in cases:
        qid, arm, case_id = case['qid'], case['arm'], case['id']
        count = totals[arm]
        count['planned'] += 1
        generation = TARGET / 'generation' / f'{case_id}.json'
        judge = TARGET / 'judge' / f'{case_id}.json'
        if not generation.exists() or read(generation)['status'] != 'returned':
            continue
        count['generated'] += 1
        if not judge.exists() or read(judge)['status'] != 'returned':
            continue
        rating = read(judge)['rating']
        source = dict(re.findall(r'^\[Source ([^\]]+)\]\n(.*?)(?=^\[Source |\Z)',
                                 case['context'], re.M | re.S))
        condition_rows = rating.get('conditions', [])
        if case_id in condition_row_repairs and len(condition_rows) == 3:
            condition_rows = [condition_rows[i] for i in condition_row_repairs[case_id]['indices']]
        if len(condition_rows) != len(expected[qid]):
            continue
        checks = []
        for item in condition_rows:
            quote = normalize(str(item.get('quote') or item.get('verbatim_quote') or ''))
            cid = str(item.get('source_id') or '').strip('[]').removeprefix('Source ')
            checks.append(item['supported'] is True and bool(quote)
                          and quote_present(quote, normalize(source.get(cid, ''))))
        correct = rating['correct'] is True
        supported = bool(checks) and all(checks) and rating['fully_supported'] is True
        count['rated'] += 1
        count['correct'] += correct
        count['correct_supported'] += correct and supported
        count['all_conditions'] += bool(checks) and all(checks)
        count['conditions'] += len(checks)
        count['supported_conditions'] += sum(checks)
        rows.append(dict(qid=qid, arm=arm, case_id=case_id, correct=correct,
                         fully_supported=supported, quote_verified_conditions=checks,
                         answer=read(generation)['output'], rating=rating))
    write(TARGET / 'summary.json', dict(counts=totals, rows=rows, condition_row_repairs=condition_row_repairs))
    print(dict(totals))


if __name__ == '__main__':
    main()
