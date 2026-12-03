"""Offline source-lineage audit. Writes only a new isolated run; no model/provider imports."""
from __future__ import annotations

import argparse
import ast
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
CACHE = ROOT / 'LiHua-World-bge-m3'
FROZEN = ROOT / 'experiments/full_lihua_acc_20261021/runs/full637_v2'
TAPES = ROOT / 'research/graph_replay/runs/lihua-comparison-v1'
DEV = [0, 3, 10, 22, 29, 34, 38, 41, 43, 49, 55, 61,
       63, 100, 172, 218, 474, 555, 615, 625]
MONTHS = 'January February March April May June July August September October November December'.split()
MONTH_RE = re.compile(r'\b(?:in|during)\s+(?:the\s+month\s+of\s+)?(' + '|'.join(MONTHS) + r')\b', re.I)
STAMP = re.compile(r'\d{8}_\d{2}:\d{2}')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.pending')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as f:
        for row in rows:
            f.write(canonical(row) + '\n')


def csv_string(rows):
    f = io.StringIO()
    csv.writer(f).writerows(rows)
    return f.getvalue()


def render(prefix, ids, chunks):
    return prefix + '-----Sources-----\n```csv\n' + csv_string(
        [['id', 'content']] + [[i, chunks[c]['content']] for i, c in enumerate(ids)]) + '\n```\n'


def load_graph():
    ns = {'g': 'http://graphml.graphdrawing.org/xmlns'}
    root = ET.parse(CACHE / 'graph_chunk_entity_relation.graphml').getroot()
    keys = {x.attrib['id']: x.attrib.get('attr.name') for x in root.findall('g:key', ns)}
    data = lambda e: {keys[d.attrib['key']]: d.text or '' for d in e.findall('g:data', ns)}
    nodes = {e.attrib['id']: data(e) for e in root.findall('.//g:node', ns)}
    edges = {tuple(sorted((e.attrib['source'], e.attrib['target']))): data(e)
             for e in root.findall('.//g:edge', ns)}
    return nodes, edges


def source_records(chunks):
    """Exact line spans, not inferred semantic triples or inferred event times."""
    rows = []
    for cid, chunk in sorted(chunks.items()):
        text = chunk['content']; offset = 0; utterance_time = None
        for line_no, line in enumerate(text.splitlines(keepends=True), 1):
            raw = line.rstrip('\r\n')
            found = re.match(r'^Time:\s*(\d{8}_\d{2}:\d{2})', raw)
            if found:
                utterance_time = found.group(1)
            elif raw.strip():
                speaker = re.match(r'^([^:]{1,80}):\s*(.*)', raw)
                rows.append(dict(record_id='span-' + digest(canonical([cid, offset, offset + len(raw)]))[:24],
                    source_chunk_id=cid, source_doc_id=chunk['full_doc_id'], start=offset,
                    end=offset + len(raw), line=line_no, raw_quote=raw,
                    speaker=speaker.group(1) if speaker else None, utterance_time=utterance_time,
                    event_time=None, event_instance_id=None, modality='unknown',
                    binding_status='exact_source_span_semantics_unreviewed'))
                assert text[offset:offset + len(raw)] == raw
            offset += len(line)
    return rows


def ledger_valid(run, pack):
    lineage_path = run / 'imports' / (pack['chunk_id'] + '.json')
    if not lineage_path.exists():
        return False, 'missing_import_lineage'
    lineage = read(lineage_path)
    if lineage['pack_sha256'] != pack['pack_sha256']:
        return False, 'import_pack_hash_mismatch'
    source = lineage['source']
    if source == 'approved_probe/extraction_pack.json':
        if read(run / source) != pack:
            return False, 'probe_pack_mismatch'
        path = run / 'approved_probe/requests.json'
        ledger = read(path); expected = sha(path)
    elif source == f'http_capture/requests/{pack["chunk_id"]}.json':
        ledger = read(run / source); expected = digest(canonical(ledger))
    else:
        return False, 'unrecognized_lineage'
    if lineage['request_ledger_sha256'] != expected or ledger['model'] != pack['model_label']:
        return False, 'ledger_hash_or_model_mismatch'
    if ledger['chunk_id'] != pack['chunk_id']:
        return False, 'ledger_chunk_mismatch'
    for turn, call in enumerate(pack['calls']):
        ok = [a for a in ledger['requests'] if a['turn'] == turn and a['status'] == 'returned']
        payload = dict(model=pack['model_label'], messages=call['history_messages'] +
                       [dict(role='user', content=call['prompt'])])
        if len(ok) != 1 or ok[0]['payload_sha256'] != digest(canonical(payload)) or ok[0]['content'] != call['response']:
            return False, 'response_lineage_mismatch'
    return True, 'hash_and_raw_response_lineage_valid_not_semantic_truth'


def inventory(chunks, nodes, edges, out):
    """Inventory known source caches/logs, plus all recorded replay extraction directories."""
    inventories = []
    for directory in ROOT.iterdir():
        if directory.is_dir() and directory.name.startswith('LiHua-World'):
            for path in sorted(directory.glob('kv_store_llm_response_cache.json')):
                value = read(path)
                inventories.append(dict(path=str(path.relative_to(ROOT)), bytes=path.stat().st_size,
                                        records=len(value), kind='llm_cache'))
            for path in sorted(directory.glob('*.log')):
                text = path.read_text(encoding='utf-8-sig', errors='replace')
                inventories.append(dict(path=str(path.relative_to(ROOT)), bytes=path.stat().st_size,
                    kind='log', extraction_record_markers=len(re.findall(r'\("(?:entity|relationship)"\s*<\|>', text))))
    for path in sorted((ROOT / 'logs').glob('*index*.log')):
        text = path.read_text(encoding='utf-8-sig', errors='replace')
        inventories.append(dict(path=str(path.relative_to(ROOT)), bytes=path.stat().st_size, kind='index_log',
            extraction_record_markers=len(re.findall(r'\("(?:entity|relationship)"\s*<\|>', text))))
    packs = []; checked = []; counts = Counter(); strict = []; records = []
    for run in sorted((ROOT / 'research/graph_replay/runs').iterdir()):
        files = sorted((run / 'extractions').glob('*.json'))
        inventories.append(dict(path=str(run.relative_to(ROOT)), kind='replay_run', extraction_files=len(files)))
        if run != TAPES:
            continue  # Fixtures and one-chunk copies are not pooled as independent actual extractions.
        manifest = read(run / 'manifest.json')
        for path in files:
            pack = read(path); cid = pack['chunk_id']
            content_ok = cid in chunks and digest(chunks[cid]['content']) == pack['content_sha256']
            body_ok = digest(canonical({k: v for k, v in pack.items() if k != 'pack_sha256'})) == pack['pack_sha256']
            source_ok = pack['source_sha256'] == manifest['source_sha256'] and all(
                sha(run / 'source' / (name + '.txt')) == h for name, h in pack['source_sha256'].items())
            valid, reason = ledger_valid(run, pack)
            checked.append(dict(path=str(path.relative_to(ROOT)), sha256=sha(path), chunk_id=cid,
                source_text_matches_current=content_ok, pack_hash_valid=body_ok,
                frozen_source_hashes_valid=source_ok, request_lineage_valid=valid, reason=reason))
            assert content_ok and body_ok and source_ok and valid, checked[-1]
            packs.append(pack)
            for kind in ('entities', 'relations'):
                for record in pack[kind]:
                    assert record['source_id'] == cid
                    graph_key = record['entity_name'] if kind == 'entities' else tuple(sorted((record['src_id'], record['tgt_id'])))
                    graph_data = (nodes if kind == 'entities' else edges).get(graph_key)
                    desc_ok = bool(graph_data and record['description'] in graph_data.get('description', '').split('<SEP>'))
                    source_in = bool(graph_data and cid in graph_data.get('source_id', '').split('<SEP>'))
                    strict_match = desc_ok and source_in
                    counts.update({kind: 1, kind + '_graph_key_present': int(graph_data is not None),
                                   kind + '_exact_description_and_source': int(strict_match)})
                    row = dict(record_kind=kind, **record, pack_sha256=pack['pack_sha256'],
                        tape_path=str(path.relative_to(ROOT)), current_graph_key_present=graph_data is not None,
                        current_graph_description_and_source_match=strict_match,
                        extraction_source_binding='verified_recorded_extraction_from_same_raw_chunk',
                        semantic_support='unreviewed_LLM_paraphrase',
                        current_graph_original_lineage='not_established_independent_extraction_batch')
                    records.append(row)
                    if strict_match:
                        strict.append(row)
    jsonl(out / 'recovered_extraction_records.jsonl', records)
    jsonl(out / 'current_graph_correspondence_candidates.jsonl', strict)
    write(out / 'extraction_inventory.json', dict(search_scope='top-level LiHua caches and index logs; all research/graph_replay/runs extraction directories',
        not_claimed='No exhaustive search of arbitrary response files or .git history; no original-current-graph receipt established.',
        locations=inventories, verified_packs=checked, counts=dict(counts),
        matching_current_chunks=len(packs), total_chunks=len(chunks), uncovered_chunks=sorted(set(chunks)-{x['chunk_id'] for x in packs})))
    return packs, counts


def tokenizer_and_prompt():
    folder = ROOT / 'experiments/evidence_loss_ablation/cache/tiktoken'
    token_path = folder / hashlib.sha1(b'https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken').hexdigest()
    assert sha(token_path) == '446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    os.environ['TIKTOKEN_CACHE_DIR'] = str(folder)
    import tiktoken
    encoder = tiktoken.get_encoding('o200k_base')
    # Only the trusted prompt constants are evaluated, no application/provider imports.
    path = ROOT / 'minirag/prompt.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree))
    env = {}; exec(compile(tree, str(path), 'exec'), env)
    return encoder, env['PROMPTS']['rag_response']


def replay(chunks, docs, out):
    encoder, prompt = tokenizer_and_prompt()
    token = lambda text: len(encoder.encode(text, disallowed_special=()))
    old_ranks = read(ROOT / 'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
    months = {}
    for cid, row in chunks.items():
        match = re.search(r'Time:\s*\d{4}(\d{2})\d{2}', docs[row['full_doc_id']]['content'])
        months[cid] = int(match.group(1)) if match else None
    queries = read(FROZEN / 'queries.json'); metadata = []; raw_inputs = {}
    for index, public in enumerate(queries):
        qid = str(public['id']); saved = read(FROZEN / 'contexts' / f'{qid}.json')
        oldpath = ROOT / 'experiments/h3_selectors/runs/v1/inputs' / f'{qid}.json'
        if oldpath.exists():
            q = read(oldpath); scores = old_ranks[qid]['tinybert']; origin = 'frozen_development66'
        else:
            q = read(FROZEN / 'retrieval_inputs' / f'{qid}.json')
            scores = read(FROZEN / 'ce_scores' / f'{qid}.json')['scores']; origin = 'full637_v2_571'
        assert q['question'] == public['question'] == saved['question']
        pool = [r['chunk_id'] for r in q['global_rank']]
        assert len(pool) == len(set(pool)) and set(pool) == set(scores)
        tie = {c: i for i, c in enumerate(pool)}
        ce = sorted(pool, key=lambda c: (-scores[c], tie[c]))
        cr = {c: i+1 for i, c in enumerate(ce)}
        gr = {c: i+1 for i, c in enumerate(pool)}
        hybrid = sorted(pool, key=lambda c: (-(1/(10+cr[c]) + 1/(10+gr[c])), tie[c]))
        wanted = {MONTHS.index(x.capitalize())+1 for x in MONTH_RE.findall(public['question'])}
        if wanted:
            hybrid.sort(key=lambda c: -int(months.get(c) in wanted))
        count = lambda ids: token(prompt.format(context_data=render(q['prefix'], ids, chunks), response_type='Multiple Paragraphs')) + token(public['question'])
        budget = q['original_prompt_tokens']; assert count(q['original_ids']) == budget == saved['budget']
        base = count([])
        rowcost = {c: [token(csv_string([[i, chunks[c]['content']]])) for i in (0, 10)] for c in pool}
        selections = {}
        for name, order in [('Original', q['original_ids']), ('TinyBERT', ce), ('Hybrid', hybrid)]:
            chosen = []; used = base
            if name == 'Original':
                chosen = list(order)
            else:
                for cid in order:
                    if len(chosen) >= 30:
                        break
                    estimate = used + rowcost[cid][int(len(chosen) >= 10)]
                    if estimate > budget + 64:
                        continue
                    if estimate > budget - 64:
                        exact = count(chosen + [cid])
                        if exact > budget:
                            continue
                        used = exact
                    else:
                        used = estimate
                    chosen.append(cid)
            ctx = render(q['prefix'], chosen, chunks); nt = count(chosen)
            actual = saved['methods'][name]
            assert chosen == actual['selected_chunk_ids'], (qid, name, 'selection_mismatch')
            assert ctx == actual['context'] and digest(ctx) == actual['context_sha256'], (qid, name, 'context_mismatch')
            assert nt == actual['prompt_tokens'] and nt <= budget and len(chosen) <= 30
            selections[name] = dict(selected_chunk_ids=chosen, context_sha256=digest(ctx), prompt_tokens=nt)
        metadata.append(dict(qid=qid, type=public['type'], budget=budget, candidate_count=len(pool),
            input_origin=origin, fallback=saved.get('fallback'), all_three_exact_match=True, methods=selections))
        raw_inputs[qid] = dict(pool=pool, graph_rank=gr, ce_rank=cr, hybrid_order=hybrid,
                               anchors=q.get('anchors', {}), prefix=q['prefix'])
        if (index+1) % 100 == 0:
            print(f'Frozen selector replay {index+1}/637 exact', flush=True)
    write(out / 'frozen_replay.json', dict(query_count=len(metadata), context_count=len(metadata)*3,
        exact_replay_count=len(metadata)*3, network_calls=0, rows=metadata))
    return queries, metadata, raw_inputs


def audit_reference(qid, public, qa, mapping, docs, chunks):
    assert qa[qid]['question'] == public['question']
    if public['type'] == 'Null':
        return dict(status='not_applicable_null', doc_ids=[], chunk_ids=[], evidence=qa[qid].get('evidence'))
    support = mapping.get(qid, {})
    doc_ids = set(support.get('doc_ids', []))
    provenance = 'existing_support_mapping'
    if not doc_ids:
        stamps = set(STAMP.findall(str(qa[qid].get('evidence', ''))))
        for did, doc in docs.items():
            found = re.search(r'^Time:\s*(\d{8}_\d{2}:\d{2})', doc['content'])
            if found and found.group(1) in stamps:
                doc_ids.add(did)
        provenance = 'exact_reference_timestamp'
    status = 'mapped_reference_not_semantic_gold_verified' if doc_ids else 'unresolved_reference'
    return dict(status=status, mapping_provenance=provenance, doc_ids=sorted(doc_ids),
                chunk_ids=sorted(c for c, row in chunks.items() if row['full_doc_id'] in doc_ids),
                evidence=qa[qid].get('evidence'))


def exposure_and_packets(queries, replay_rows, inputs, packs, source_rows, nodes, edges, chunks, docs, out):
    # This stage alone reads QA Gold, after the query-blind source-sidecar and frozen selector replay.
    qa = read(ROOT / 'dataset/LiHua-World/qa/query_set.json')
    mapping = read(ROOT / 'experiments/motivation_audit/support_mapping.json')
    by_qid = {str(q['id']): q for q in queries}
    replay_index = {r['qid']: r for r in replay_rows}
    tape_chunks = {x['chunk_id'] for x in packs}
    chunk_spans = defaultdict(list)
    for row in source_rows:
        chunk_spans[row['source_chunk_id']].append(row)
    all_rows = []; samples = []
    for q in queries:
        qid = str(q['id']); inp = inputs[qid]; ref = audit_reference(qid, q, qa, mapping, docs, chunks)
        selected = replay_index[qid]['methods']['Hybrid']['selected_chunk_ids']
        anchors = set(inp['anchors'])
        multi_nodes = [n for n in anchors if len(nodes.get(n, {}).get('source_id', '').split('<SEP>')) > 1]
        row = dict(qid=qid, type=q['type'], candidate_count=len(inp['pool']),
            candidate_tape_coverage=len(set(inp['pool']) & tape_chunks),
            selected_tape_coverage=len(set(selected) & tape_chunks), selected_count=len(selected),
            anchor_count=len(anchors), multi_source_anchor_count=len(multi_nodes),
            exposed_anchors=sorted(multi_nodes), reference=ref, methods={})
        for method, info in replay_index[qid]['methods'].items():
            docset = {chunks[c]['full_doc_id'] for c in info['selected_chunk_ids']}
            gold = set(ref['doc_ids']); hits = gold & docset
            row['methods'][method] = dict(reference_recall=len(hits)/len(gold) if gold else None,
                reference_complete=hits == gold if gold else None, missing_doc_ids=sorted(gold-docset))
        gold = set(ref['doc_ids']); pool_docs = {chunks[c]['full_doc_id'] for c in inp['pool']}
        row['reference_complete_in_pool'] = gold <= pool_docs if gold else None
        all_rows.append(row)
        if int(qid) not in DEV:
            continue
        candidates = list(dict.fromkeys(ref['chunk_ids'] + selected))
        packet = dict(qid=qid, question=q['question'], type=q['type'], reference_answer=qa[qid]['answer'],
            reference=ref, pool=inp['pool'], selected_chunk_ids=selected,
            gold_ranks=[dict(chunk_id=c, in_pool=c in inp['graph_rank'],
                graph_rank=inp['graph_rank'].get(c), tinybert_rank=inp['ce_rank'].get(c),
                hybrid_rank=inp['hybrid_order'].index(c)+1 if c in inp['hybrid_order'] else None,
                selected=c in selected, tape_available=c in tape_chunks) for c in ref['chunk_ids']],
            source_documents=[dict(doc_id=d, content=docs[d]['content']) for d in ref['doc_ids']],
            chunks=[dict(chunk_id=c, full_doc_id=chunks[c]['full_doc_id'], content=chunks[c]['content'],
                in_reference=c in ref['chunk_ids'], selected=c in selected, in_pool=c in inp['pool'],
                spans=chunk_spans[c]) for c in candidates],
            anchor_aggregation=[dict(node_id=n, **nodes[n]) for n in sorted(anchors) if n in nodes],
            interpretation='Development audit packet; not a blinded independent evaluation and not used by any selector.')
        write(out / 'development_packets' / f'{qid}.json', packet)
        samples.append(dict(qid=qid, question=q['question'], type=q['type'],
            reason='predeclared_source/event diagnostic development selection; includes known counterexamples; no prevalence inference',
            reference=ref, gold_ranks=packet['gold_ranks'], methods=row['methods']))
    summary = {}
    for method in ('Original', 'TinyBERT', 'Hybrid'):
        summary[method] = {}
        for kind in ('all_answerable', 'Multi', 'Single'):
            group = [r['methods'][method] for r in all_rows if (kind=='all_answerable' or r['type']==kind)
                     and r['methods'][method]['reference_recall'] is not None]
            summary[method][kind] = dict(mapped_n=len(group),
                macro_reference_recall=sum(r['reference_recall'] for r in group)/len(group),
                reference_complete_count=sum(r['reference_complete'] for r in group))
    write(out / 'reference_retrieval_metrics.json', dict(auxiliary_only=True,
        note='Reference document recall is neither ACC nor semantic proof validity. Invalid/unmapped reference Q297 remains in full QA denominator.',
        groups=summary, unresolved_reference_ids=[r['qid'] for r in all_rows if r['reference']['status']=='unresolved_reference']))
    write(out / 'all637_exposure.json', dict(rows=all_rows, note='Structural exposure and tape availability are not semantic error labels.'))
    write(out / 'development_selection.json', dict(selection_unit='20 questions, not 20 independent event clusters',
        declared_implementation_deviation='Plan used the word clusters. This pilot uses 20 questions and explicitly records overlapping sources; no independent-sample inference.',
        counts=dict(Counter(s['type'] for s in samples)), samples=samples))
    # A source-only view avoids displaying historical answer scores while inspecting the corpus.
    chosen_chunks = sorted({c for sample in samples for c in sample['reference']['chunk_ids']})
    jsonl(out / 'development_source_spans.jsonl', [s for c in chosen_chunks for s in chunk_spans[c]])
    return all_rows, samples, summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', default='stage1_v1')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', args.run):
        raise ValueError('Invalid run name')
    out = BASE / args.run
    out.mkdir(exist_ok=False)
    started = time.perf_counter()
    state = dict(pid=os.getpid(), status='running', started_at=datetime.now(timezone.utc).isoformat(),
                 network_calls=0, phase='initializing')
    write(out / 'monitor_state.json', state)
    protected = [p for p in CACHE.iterdir() if p.is_file()]
    protected += [ROOT / 'minirag/operate.py', ROOT / 'minirag/utils.py', ROOT / 'minirag/prompt.py',
        FROZEN / 'evaluation_summary.json', FROZEN / 'queries.json',
        ROOT / 'experiments/full_lihua_acc_20261021/runs/original637_20261026/three_methods_acc.json']
    protected += sorted((FROZEN / 'contexts').glob('*.json'))
    before = {str(p.relative_to(ROOT)): sha(p) for p in protected}
    def no_network(*args, **kwargs):
        raise RuntimeError('Network is disabled by this offline audit')
    socket.socket.connect = no_network
    socket.socket.connect_ex = no_network
    socket.create_connection = no_network
    try:
        chunks = read(CACHE / 'kv_store_text_chunks.json'); docs = read(CACHE / 'kv_store_full_docs.json')
        nodes, edges = load_graph()
        state['phase']='source_inventory'; write(out / 'monitor_state.json', state)
        packs, counts = inventory(chunks, nodes, edges, out)
        spans = source_records(chunks); jsonl(out / 'source_spans.jsonl', spans)
        for s in spans:
            assert chunks[s['source_chunk_id']]['content'][s['start']:s['end']] == s['raw_quote']
        state['phase']='frozen_replay'; write(out / 'monitor_state.json', state)
        queries, replay_rows, inputs = replay(chunks, docs, out)
        state['phase']='development_packets'; write(out / 'monitor_state.json', state)
        rows, samples, metrics = exposure_and_packets(queries, replay_rows, inputs, packs, spans,
                                                     nodes, edges, chunks, docs, out)
        assert all(sha(ROOT / p) == h for p,h in before.items()), 'Protected input changed during audit'
        write(out / 'inputs_manifest.json', dict(created_at=datetime.now(timezone.utc).isoformat(),
            input_sha256=before, script_sha256=sha(Path(__file__)),
            script_path=str(Path(__file__).relative_to(ROOT)), inputs_unchanged=True))
        write(out / 'verification.json', dict(status='PASS', protected_files=len(before),
            protected_inputs_unchanged=True, source_spans=len(spans), source_span_offsets_verified=True,
            pack_lineage_valid=len(packs), selector_queries_replayed=len(queries), contexts_exact_match=len(queries)*3,
            dev_cases=len(samples), dev_type_counts=dict(Counter(s['type'] for s in samples)),
            network_calls=0, model_forward_passes=0, new_answers=0,
            G1_G2_semantic_experiment_status='NOT_RUN_REQUIRES_SOURCE_AUDIT', new_acc=None))
        state.update(status='completed', phase='artifacts_ready_for_source_audit', elapsed_seconds=time.perf_counter()-started)
        print(json.dumps(dict(status='PASS', packs=len(packs), records=dict(counts), source_spans=len(spans),
            contexts_exact_match=len(queries)*3, dev_cases=len(samples), elapsed_seconds=state['elapsed_seconds']), ensure_ascii=False), flush=True)
    except Exception as exc:
        state.update(status='failed', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        state['finished_at']=datetime.now(timezone.utc).isoformat()
        write(out / 'monitor_state.json', state)


if __name__ == '__main__':
    main()
