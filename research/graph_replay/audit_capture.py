"""Offline audit of extraction completeness, HTTP lineage, and merge exposure.

Exposure counts describe storage structure and message dates, not verified event
identity, semantic errors, evidence recall, or improvements in RAG accuracy.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from approved_probe import APPROVED_BASE
from core import ROOT, canonical, digest, load_run, read_json, records, write_json


def verify_lineage(run, pack, model):
    cid = pack['chunk_id']
    lineage = read_json(run/'imports'/f'{cid}.json')
    if lineage['pack_sha256'] != pack['pack_sha256']:
        raise ValueError(f'Imported pack checksum changed: {cid}')
    if lineage['source'] == 'approved_probe/extraction_pack.json':
        source = read_json(run/lineage['source'])
        if source != pack:
            raise ValueError(f'Pilot import differs from original pack: {cid}')
        ledger_path = run/'approved_probe/requests.json'
        ledger = read_json(ledger_path)
        # The historical pilot recorded the file bytes, including final newline.
        expected_ledger_hash = digest(ledger_path.read_bytes())
    elif lineage['source'] == f'http_capture/requests/{cid}.json':
        ledger = read_json(run/lineage['source'])
        expected_ledger_hash = digest(canonical(ledger))
    else:
        raise ValueError(f'Unrecognized extraction lineage: {cid}')
    if lineage['request_ledger_sha256'] != expected_ledger_hash:
        raise ValueError(f'Request ledger checksum changed: {cid}')
    if ledger['model'] != model or ledger['chunk_id'] != cid or ledger['destination'] != APPROVED_BASE:
        raise ValueError(f'Request ledger labels changed: {cid}')
    if len(pack['calls']) != 2:
        raise ValueError(f'Expected initial and supplement calls: {cid}')
    for turn, call in enumerate(pack['calls']):
        successful = [row for row in ledger['requests'] if row['turn'] == turn and row['status'] == 'returned']
        if len(successful) != 1:
            raise ValueError(f'Missing or duplicated successful HTTP reply: {cid}, turn {turn}')
        payload = {'model': model, 'messages': call['history_messages']+[{'role': 'user', 'content': call['prompt']}]}
        if successful[0]['payload_sha256'] != digest(canonical(payload)) or successful[0]['content'] != call['response']:
            raise ValueError(f'HTTP reply/prompt differs from parsed tape: {cid}, turn {turn}')
    return ledger


def merge_exposure(packs):
    entities, edges = defaultdict(list), defaultdict(list)
    for pack in packs.values():
        for row in pack['entities']:
            entities[row['entity_name']].append(row)
        for row in pack['relations']:
            edges[tuple(sorted([row['src_id'], row['tgt_id']]))].append(row)

    def summarize(groups):
        counts = Counter(groups=len(groups))
        examples = []
        for key, rows in groups.items():
            sources = {r['source_id'] for r in rows}
            descriptions = {r['description'] for r in rows}
            message_dates = {stamp[:8] for r in rows for stamp in r['observations']['chat_timestamps']}
            multiple = len(sources) > 1
            counts['multiple_source_groups'] += multiple
            counts['multiple_sources_and_descriptions'] += multiple and len(descriptions) > 1
            counts['multiple_sources_and_message_dates'] += multiple and len(message_dates) > 1
            if multiple and len(message_dates) > 1:
                examples.append({'key': key, 'source_count': len(sources), 'description_count': len(descriptions),
                    'message_date_count': len(message_dates), 'source_ids': sorted(sources),
                    'message_dates': sorted(message_dates)})
        examples.sort(key=lambda r: (-r['source_count'], str(r['key'])))
        return {'counts': dict(counts), 'largest_multi_date_groups': examples[:20]}

    result = {'entities': summarize(entities), 'endpoint_pairs': summarize(edges)}
    result['endpoint_pairs']['opposite_directions'] = sum(
        len({(r['src_id'], r['tgt_id']) for r in rows}) > 1 for rows in edges.values())
    result['interpretation'] = ('Structural exposure only. Message dates are not event times; multiple sources, '
        'descriptions, dates, or directions do not by themselves demonstrate incorrect fusion or retrieval harm.')
    return result


def audit(name, allow_partial=False):
    run, manifest, chunks = load_run(name)
    packs, missing = records(run, manifest, chunks, allow_partial)
    attempts, reasons, usage = Counter(), Counter(), Counter()
    empty, truncated = [], []
    for cid, pack in packs.items():
        ledger = verify_lineage(run, pack, manifest['model_label'])
        if not (pack['entities'] or pack['relations']):
            empty.append(cid)
        for row in ledger['requests']:
            attempts[row['status']] += 1
            if row['status'] == 'returned':
                reasons[str(row.get('finish_reason'))] += 1
                if row.get('finish_reason') not in ['stop', None]:
                    truncated.append({'chunk_id': cid, 'turn': row['turn'], 'finish_reason': row.get('finish_reason')})
                for key, value in (row.get('usage') or {}).items():
                    if isinstance(value, (int, float)):
                        usage[key] += value
    schedule = [cid for batch in manifest['document_batches'] for cid in batch['chunk_ids'] if cid in packs]
    tape_hash = digest(canonical([[cid, packs[cid]['pack_sha256']] for cid in schedule]))
    reports = {}
    for variant in ['baseline', 'paired', 'assertion']:
        path = run/'replays'/variant/'replay_manifest.json'
        if not path.exists():
            continue
        report = read_json(path)
        if report['tape_sha256'] != tape_hash or report['complete'] != (not missing):
            raise ValueError(f'Replay does not correspond to audited tape: {variant}')
        for filename, expected in report['artifacts_sha256'].items():
            if digest((path.parent/filename).read_bytes()) != expected:
                raise ValueError(f'Replay artifact changed: {variant}/{filename}')
        reports[variant] = {'nodes': report['nodes'], 'edges': report['edges'], 'artifacts_verified': True}
    review = ROOT/'research/baseline_review_20261014/results.json'
    unchanged = {}
    if review.exists():
        for filename, row in read_json(review)['inputs'].items():
            unchanged[filename] = digest((ROOT/filename).read_bytes()) == row['sha256']
    result = {'updated_at_utc': datetime.now(timezone.utc).isoformat(), 'run': name,
        'complete': not missing, 'captured_chunks': len(packs), 'total_chunks': len(chunks),
        'missing_chunks': missing, 'tape_sha256': tape_hash, 'lineage_verified_chunks': len(packs),
        'entity_records': sum(len(p['entities']) for p in packs.values()),
        'relation_records': sum(len(p['relations']) for p in packs.values()),
        'empty_extractions': empty, 'http_attempts_for_completed_chunks': dict(attempts),
        'finish_reasons': dict(reasons), 'nonstandard_finish_reasons': truncated, 'usage_for_completed_chunks': dict(usage),
        'replay_artifacts': reports, 'baseline_files_unchanged': unchanged,
        'merge_exposure': merge_exposure(packs),
        'scope': 'Offline storage/lineage audit. No retrieval metrics or QA comparison have been computed.'}
    write_json(run/'http_capture'/('audit_partial.json' if missing else 'audit.json'), result)
    return result


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default='lihua-comparison-v1')
    parser.add_argument('--allow-partial', action='store_true')
    args = parser.parse_args()
    result = audit(args.run, args.allow_partial)
    print(json.dumps({k: v for k, v in result.items() if k not in ['merge_exposure', 'missing_chunks']}, ensure_ascii=False, indent=2))
