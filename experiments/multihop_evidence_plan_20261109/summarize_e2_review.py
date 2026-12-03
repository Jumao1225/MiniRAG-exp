"""Validate semantic review provenance and keep unreviewed cases explicit."""
from collections import Counter
from pathlib import Path
from evaluate import read, sha, write

BASE = Path(__file__).resolve().parent
OUT = BASE / 'runs/v1/e2_matched_v2'

def main():
    valid = {p.stem for p in (OUT/'contexts').glob('*.json') if 'contexts' in read(p)}
    reviews = {}
    for name in ['primary_first.json','primary_last.json']:
        path = OUT/'semantic_reviews'/name
        for row in read(path):
            qid = str(row['qid'])
            assert qid in valid and qid not in reviews
            assert row['verdict'] in ('pass','flag','uncertain')
            assert row['context_file_sha256'] == sha(OUT/'contexts'/f'{qid}.json')
            assert row['reason'].strip() and row['source_ids']
            reviews[qid] = row
    counts = dict(Counter(row['verdict'] for row in reviews.values()))
    pending = sorted(valid-set(reviews),key=int)
    summary = dict(constructed=len(valid),reviewed=len(reviews),counts=counts,pending=pending,
        pass_ids=sorted([q for q,r in reviews.items() if r['verdict']=='pass'],key=int),
        review_complete=not pending,generation_started=False,
        interpretation='Single-reviewer per case, non-blind source preflight. Flags require classification; do not discard silently or equate Gold-string absence with task evidence insufficiency.',
        provenance={name:sha(OUT/'semantic_reviews'/name) for name in ['primary_first.json','primary_last.json']})
    write(OUT/'semantic_review_summary.json',summary)
    print(summary)

if __name__=='__main__':
    main()
