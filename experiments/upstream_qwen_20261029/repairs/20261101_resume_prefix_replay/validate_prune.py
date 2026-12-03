"""Offline validation of the pruned resume subset (read-only; touches nothing in repo/).

Checks, in order:
  1. the pruned directory has exactly 280 .txt files and 0 non-.txt files
  2. os.walk order of the pruned directory equals the filtered os.walk order of
     the original resume directory (relative order of survivors is preserved)
  3. every kept file is byte-identical (sha256) to its original
  4. the pruned subset shares no doc id with index/kv_store_doc_status.json
  5. the original directory is untouched (323 files) and its walk order is sorted
Run:  python -I repairs/20261101_resume_prefix_replay/validate_prune.py
Writes: validation.json next to this script.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SRC = EXP / 'resume_data_stalled_request'
DST = EXP / 'resume_data_pruned_prefix43'
STATUS = EXP / 'index/kv_store_doc_status.json'


def walk_txt(root):
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith('.txt'):
                out.append(Path(dirpath) / name)
    return out


def doc_id(path):
    text = path.read_text(encoding='utf-8').strip().replace('\x00', '')
    return 'doc-' + hashlib.md5(text.encode()).hexdigest()


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    failures = []
    src_all = walk_txt(SRC)
    src_rel = [p.relative_to(SRC).as_posix() for p in src_all]
    dst_all = walk_txt(DST)
    dst_rel = [p.relative_to(DST).as_posix() for p in dst_all]

    checks = {}
    checks['source_file_count_323'] = len(src_all) == 323
    checks['source_walk_is_sorted'] = src_rel == sorted(src_rel)
    checks['pruned_file_count_280'] = len(dst_all) == 280
    checks['pruned_has_no_non_txt'] = all(
        name.endswith('.txt') for _dp, _dn, fs in os.walk(DST) for name in fs)
    checks['pruned_walk_is_sorted'] = dst_rel == sorted(dst_rel)

    status = json.loads(STATUS.read_text(encoding='utf-8'))
    processed = set(status.keys())
    src_keep = [p for p in src_rel
                if 'doc-' + hashlib.md5(
                    (SRC / p).read_text(encoding='utf-8').strip()
                    .replace('\x00', '').encode()).hexdigest() not in processed]
    src_drop = [p for p in src_rel if p not in set(src_keep)]
    checks['dropped_is_contiguous_prefix'] = src_drop == src_rel[:len(src_drop)]
    checks['dropped_count_43'] = len(src_drop) == 43
    checks['order_preserved_relative'] = dst_rel == src_keep
    checks['first_kept_is_week24_20260617_1700'] = (
        dst_rel and dst_rel[0] == 'week24/20260617_1700.txt')

    mismatched = [p for p in dst_rel if sha256(SRC / p) != sha256(DST / p)]
    checks['all_copies_byte_identical'] = not mismatched

    overlap = [p for p in dst_all if doc_id(p) in processed]
    checks['pruned_overlap_with_processed'] = len(overlap)
    checks['no_pruned_doc_already_processed'] = not overlap

    checks['doc_status_records'] = len(status)
    checks['doc_status_all_processed'] = all(
        (v.get('status') if isinstance(v, dict) else v) == 'processed'
        for v in status.values())

    checks['kept_plus_dropped_covers_323'] = len(src_keep) + len(src_drop) == 323

    for name, value in checks.items():
        if isinstance(value, bool) and not value:
            failures.append(name)
    if isinstance(checks['pruned_overlap_with_processed'], int) and \
            checks['pruned_overlap_with_processed'] != 0:
        failures.append('pruned_overlap_with_processed')

    result = {
        'validated_at': __import__('time').strftime('%Y-%m-%dT%H:%M:%S%z'),
        'pruned_dir': str(DST),
        'checks': checks,
        'sha256_mismatches': mismatched[:10],
        'failures': failures,
        'result': 'PASS' if not failures else 'FAIL',
    }
    (HERE / 'validation.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == '__main__':
    raise SystemExit(main())
