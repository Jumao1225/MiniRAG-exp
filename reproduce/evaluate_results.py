"""Local lexical metrics; these differ from the notebook's LLM judging."""

import argparse
import csv
import json
import re
import string
from collections import Counter
from pathlib import Path


def tokens(text):
    text = text.lower().translate(str.maketrans('', '', string.punctuation))
    text = re.sub(r'\b(a|an|the)\b', ' ', text)
    return text.split()


def score(prediction, reference):
    pred, gold = tokens(prediction), tokens(reference)
    em = float(pred == gold)
    if not pred or not gold:
        return em, em, em
    overlap = sum((Counter(pred) & Counter(gold)).values())
    f1 = 2 * overlap / (len(pred) + len(gold))
    previous = [0] * (len(gold) + 1)
    for token in pred:
        current = [0]
        for i, other in enumerate(gold):
            current.append(previous[i] + 1 if token == other
                           else max(previous[i + 1], current[-1]))
        previous = current
    rouge_l = 2 * previous[-1] / (len(pred) + len(gold))
    return em, f1, rouge_l


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', default='logs/Default_output.csv')
    parser.add_argument('--output', default=None)
    args = parser.parse_args()
    source = Path(args.input)
    if not source.is_file():
        parser.error(f'Results file does not exist: {source.resolve()}')
    with source.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'Question', 'Gold Answer', 'minirag'}
        if not required.issubset(reader.fieldnames or []):
            parser.error('CSV must contain Question, Gold Answer, minirag columns')
        rows = list(reader)
    if not rows:
        parser.error('Results file contains no answers')
    totals = [0.0, 0.0, 0.0]
    errors = empty = 0
    for row in rows:
        answer = (row.get('minirag') or '').strip()
        if answer == 'Error':
            errors += 1
            continue
        if not answer:
            empty += 1
            continue
        reference = row.get('Gold Answer')
        if reference is None:
            parser.error('Malformed CSV row: missing Gold Answer')
        totals = [a + b for a, b in zip(totals, score(answer, reference))]
    result = {
        'input': str(source.resolve()), 'rows': len(rows),
        'error_rows': errors, 'empty_rows': empty,
        'unique_questions': len({row['Question'] for row in rows}),
        'EM': totals[0] / len(rows), 'token_F1': totals[1] / len(rows),
        'ROUGE_L_F1': totals[2] / len(rows),
        'method': 'Lowercase, remove ASCII punctuation and English articles; '
                  'whitespace tokens; macro average; failed answers score zero. '
                  'Lexical metrics, not the original notebook LLM judge.',
    }
    target = Path(args.output) if args.output else source.with_suffix('.metrics.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f'Saved metrics: {target.resolve()}')


if __name__ == '__main__':
    main()
