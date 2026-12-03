"""Independent, append-safe extraction tapes and offline graph replay."""
import asyncio
from collections import defaultdict
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timezone
import hashlib
import importlib
import inspect
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET

from runtime import MemoryGraph, load_runtime

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path(__file__).resolve().parent / 'runs'
SCHEMA = 'minirag-extraction-tape/1'
SOURCES = ['operate.py', 'utils.py', 'prompt.py']


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (canonical(value) + '\n').encode('utf-8')
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def run_path(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', name):
        raise ValueError('Run name must contain only letters, digits, underscore or hyphen.')
    root = RUNS.resolve()
    if root.parent != Path(__file__).resolve().parent:
        raise ValueError('Experiment runs root points outside the tool directory.')
    target = (root / name).resolve()
    if target.parent != root:
        raise ValueError('Run directory escapes the isolated experiment root.')
    return target


@contextmanager
def lock(run, name):
    path = run / f'{name}.lock'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError(f'{name} already locked; inspect the process before removing {path}')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def observations(text):
    # Message/document timestamps are not asserted event times.
    headers = dict(re.findall(r'^(title|source|published_at|url|author):\s*(.*)$', text, re.M))
    return {'chat_timestamps': re.findall(r'Time:\s*(\d{8}_\d{2}:\d{2})', text),
            'document_metadata': headers, 'event_time': None,
            'note': 'Document/message time only; no inferred event identity or event time.'}


def prepare(name, chunks, dataset_label, model_label, gleaning=1, input_label='offline fixture'):
    if not isinstance(chunks, dict) or not chunks:
        raise ValueError('Expected nonempty MiniRAG chunk-store JSON object.')
    if gleaning < 0:
        raise ValueError('Gleaning must be >= 0.')
    normalized = {}
    batches = defaultdict(list)
    for cid, row in chunks.items():
        if not re.fullmatch(r'chunk-[A-Za-z0-9_-]+', cid):
            raise ValueError(f'Unsafe chunk ID: {cid}')
        if not isinstance(row, dict) or not isinstance(row.get('content'), str) or not row['content'].strip():
            raise ValueError(f'Missing chunk content: {cid}')
        if not isinstance(row.get('full_doc_id'), str) or not row['full_doc_id']:
            raise ValueError(f'Missing full_doc_id: {cid}')
        normalized[cid] = dict(row)
        batches[row['full_doc_id']].append(cid)
    for ids in batches.values():
        ids.sort(key=lambda cid: (normalized[cid].get('chunk_order_index', 0), cid))
    run = run_path(name)
    run.parent.mkdir(parents=True, exist_ok=True)
    run.mkdir(exist_ok=False)
    source_hashes = {}
    for filename in SOURCES:
        data = (ROOT / 'minirag' / filename).read_bytes()
        dst = run / 'source' / (filename + '.txt')
        dst.parent.mkdir(exist_ok=True)
        dst.write_bytes(data)
        source_hashes[filename] = digest(data)
    write_json(run / 'chunks.json', normalized)
    manifest = {'schema': SCHEMA, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
                'dataset_label': dataset_label, 'model_label': model_label,
                'input_label': input_label, 'chunks_sha256': digest(canonical(normalized)),
                'source_sha256': source_hashes, 'gleaning': gleaning,
                'document_batches': [{'full_doc_id': doc, 'chunk_ids': ids} for doc, ids in batches.items()],
                'batch_policy': 'one document per insertion; chunk order then ID; first-seen document order',
                'baseline_order_note': 'This recorded schedule is reproducible; original interrupted/retried baseline schedule may differ.'}
    manifest['manifest_sha256'] = digest(canonical(manifest))
    write_json(run / 'manifest.json', manifest)
    return run


def load_run(name):
    run = run_path(name)
    manifest = read_json(run / 'manifest.json')
    if manifest.get('schema') != SCHEMA:
        raise ValueError('Unsupported tape schema.')
    if manifest.get('manifest_sha256') != digest(canonical({k: v for k, v in manifest.items() if k != 'manifest_sha256'})):
        raise ValueError('Frozen manifest changed.')
    for filename in SOURCES:
        if digest((run / 'source' / (filename + '.txt')).read_bytes()) != manifest['source_sha256'][filename]:
            raise ValueError(f'Frozen source changed: {filename}')
    chunks = read_json(run / 'chunks.json')
    if digest(canonical(chunks)) != manifest['chunks_sha256']:
        raise ValueError('Frozen chunks changed.')
    expected = [cid for batch in manifest['document_batches'] for cid in batch['chunk_ids']]
    if len(expected) != len(set(expected)) or set(expected) != set(chunks):
        raise ValueError('Invalid chunk schedule.')
    for batch in manifest['document_batches']:
        if any(chunks[cid]['full_doc_id'] != batch['full_doc_id'] for cid in batch['chunk_ids']):
            raise ValueError('Chunk/document schedule mismatch.')
    return run, manifest, chunks


def validate_pack(pack, cid, chunk, manifest):
    if pack.get('schema') != SCHEMA or pack.get('chunk_id') != cid:
        raise ValueError(f'Invalid extraction pack: {cid}')
    if pack.get('content_sha256') != digest(chunk['content']) or pack.get('source_sha256') != manifest['source_sha256']:
        raise ValueError(f'Stale extraction pack: {cid}')
    if pack.get('model_label') != manifest['model_label'] or pack.get('gleaning') != manifest['gleaning']:
        raise ValueError(f'Extraction settings changed: {cid}')
    body = {k: v for k, v in pack.items() if k != 'pack_sha256'}
    if pack.get('pack_sha256') != digest(canonical(body)):
        raise ValueError(f'Extraction pack checksum mismatch: {cid}')
    ids = set()
    for kind in ['entities', 'relations']:
        for record in pack[kind]:
            if record['source_id'] != cid or record['record_id'] in ids:
                raise ValueError(f'Invalid record provenance: {cid}')
            ids.add(record['record_id'])
            if kind == 'relations' and not math.isfinite(record['weight']):
                raise ValueError('Non-finite relation weight.')
    return pack


async def extract_chunk(env, cid, chunk, manifest, provider):
    captured = {'entities': [], 'relations': [], 'calls': []}
    # Extracted functions resolve globals in env, so load a fresh namespace per chunk.
    original_entity = env['_handle_single_entity_extraction']
    original_relation = env['_handle_single_relationship_extraction']

    async def entity(attrs, key):
        record = await original_entity(attrs, key)
        if record is not None:
            captured['entities'].append(dict(record))
        return record

    async def relation(attrs, key):
        record = await original_relation(attrs, key)
        if record is not None:
            captured['relations'].append(dict(record))
        return record

    async def complete(prompt, **kwargs):
        messages = json.loads(json.dumps(kwargs.get('history_messages', [])))
        value = provider(cid, len(captured['calls']), prompt, messages)
        if inspect.isawaitable(value):
            value = await value
        if not isinstance(value, str):
            raise ValueError('Provider must return a string.')
        captured['calls'].append({'prompt': prompt, 'history_messages': messages, 'response': value})
        return value

    env['_handle_single_entity_extraction'] = entity
    env['_handle_single_relationship_extraction'] = relation
    with redirect_stdout(io.StringIO()):
        await env['extract_entities']({cid: chunk}, MemoryGraph(), None, None, None,
                                     {'llm_model_func': complete, 'entity_extract_max_gleaning': manifest['gleaning']})
    for kind in ['entities', 'relations']:
        for i, record in enumerate(captured[kind]):
            record['record_id'] = 'record-' + digest(canonical([cid, kind, i, record]))
            record['observations'] = observations(chunk['content'])
    pack = {'schema': SCHEMA, 'chunk_id': cid, 'full_doc_id': chunk['full_doc_id'],
            'content_sha256': digest(chunk['content']), 'source_sha256': manifest['source_sha256'],
            'model_label': manifest['model_label'], 'gleaning': manifest['gleaning'], **captured}
    pack['pack_sha256'] = digest(canonical(pack))
    return pack


async def capture(name, responses=None, provider_path=None, limit=None, call_timeout=90, progress=False):
    run, manifest, chunks = load_run(name)
    if (responses is None) == (provider_path is None):
        raise ValueError('Choose either offline responses or an explicit model provider.')
    if limit is not None and limit < 1:
        raise ValueError('Limit must be positive.')
    if call_timeout <= 0:
        raise ValueError('Call timeout must be positive.')
    if responses is not None:
        if not isinstance(responses, dict):
            raise ValueError('Responses must map chunk IDs to ordered response strings.')
        def provider(cid, turn, prompt, history):
            values = responses.get(cid)
            if not isinstance(values, list) or turn >= len(values):
                raise ValueError(f'Missing offline response for {cid}, turn {turn}')
            return values[turn]
    else:
        # Only an explicit capture command imports a provider. No replay imports it.
        module, func = provider_path.split(':', 1)
        sys_path = str(ROOT)
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        callback = getattr(importlib.import_module(module), func)
        async def provider(cid, turn, prompt, history):
            value = callback(prompt, history_messages=history, timeout=call_timeout)
            return await asyncio.wait_for(value, timeout=call_timeout) if inspect.isawaitable(value) else value
    count = 0
    with lock(run, 'capture'):
        settings = {'provider': provider_path or 'offline-responses',
                    'model_label': manifest['model_label'], 'gleaning': manifest['gleaning']}
        settings_path = run / 'capture_settings.json'
        if settings_path.exists() and read_json(settings_path) != settings:
            raise ValueError('Capture provider/settings changed; prepare a separate run.')
        if not settings_path.exists():
            write_json(settings_path, settings)
        for batch in manifest['document_batches']:
            for cid in batch['chunk_ids']:
                path = run / 'extractions' / f'{cid}.json'
                if path.exists():
                    validate_pack(read_json(path), cid, chunks[cid], manifest)
                    continue
                if limit is not None and count >= limit:
                    return {'new_chunks': count, 'complete': False}
                if progress:
                    print(f'Capturing {cid} (new chunk {count+1}, timeout {call_timeout}s/call)',flush=True)
                pack = await extract_chunk(load_runtime(run / 'source'), cid, chunks[cid], manifest, provider)
                validate_pack(pack, cid, chunks[cid], manifest)
                write_json(path, pack)
                count += 1
    return {'new_chunks': count, 'complete': True}


def records(run, manifest, chunks, allow_partial=False):
    result = {}
    missing = []
    for batch in manifest['document_batches']:
        for cid in batch['chunk_ids']:
            path = run / 'extractions' / f'{cid}.json'
            if not path.exists():
                missing.append(cid)
            else:
                result[cid] = validate_pack(read_json(path), cid, chunks[cid], manifest)
    if missing and not allow_partial:
        raise ValueError(f'{len(missing)} chunks have no extraction. Capture first or explicitly use --allow-partial.')
    if not result:
        raise ValueError('No extraction records to replay.')
    return result, missing


def vector_payload(graph, env, extracted_nodes=None):
    md = env['compute_mdhash_id']
    names = extracted_nodes if extracted_nodes is not None else graph.nodes
    return {
        'entities': {md(k, prefix='ent-'): {'entity_name': k, 'content': k + ' ' + graph.nodes[k]['description']} for k in sorted(names)},
        'entities_name': {md(k, prefix='Ename-'): {'entity_name': k, 'content': k} for k in sorted(names)},
        'relationships': {md(a + b, prefix='rel-'): {'src_id': a, 'tgt_id': b,
                          'content': row['keywords'] + ' ' + a + ' ' + b + ' ' + row['description']}
                          for (a, b), row in sorted(graph.edges.items())}}


async def baseline_graph(packs, manifest, env):
    graph = MemoryGraph()
    extracted = set()
    for batch in manifest['document_batches']:
        entities, relations = defaultdict(list), defaultdict(list)
        for cid in batch['chunk_ids']:
            if cid not in packs:
                continue
            for record in packs[cid]['entities']:
                entities[record['entity_name']].append(record)
                extracted.add(record['entity_name'])
            for record in packs[cid]['relations']:
                relations[tuple(sorted((record['src_id'], record['tgt_id'])))].append(record)
        # Mirrors frozen extract_entities: nodes first, then undirected endpoint groups.
        for key, values in entities.items():
            await env['_merge_nodes_then_upsert'](key, values, graph, {})
        for (a, b), values in relations.items():
            await env['_merge_edges_then_upsert'](a, b, values, graph, {})
    return graph, extracted


def paired_graph(packs, env, baseline):
    graph = MemoryGraph()
    entities, relations, support = defaultdict(list), defaultdict(list), defaultdict(list)
    for pack in packs.values():
        for record in pack['entities']:
            entities[record['entity_name']].append(record)
        for record in pack['relations']:
            relations[tuple(sorted((record['src_id'], record['tgt_id'])))].append(record)
            for endpoint in set((record['src_id'], record['tgt_id'])):
                support[endpoint].append(record)
    sep = env['GRAPH_FIELD_SEP']
    for key, values in entities.items():
        types = baseline.nodes[key]['entity_type']
        graph.nodes[key] = {'entity_type': types, 'description': sep.join(v['description'] for v in values),
                            'source_id': sep.join(v['source_id'] for v in values), 'records': values}
    for key, values in relations.items():
        graph.edges[key] = {'weight': sum(v['weight'] for v in values),
                            'description': sep.join(v['description'] for v in values),
                            'keywords': baseline.edges[key]['keywords'],
                            'source_id': sep.join(v['source_id'] for v in values), 'records': values}
        for endpoint in key:
            if endpoint not in graph.nodes:
                supporting = support[endpoint]
                graph.nodes[endpoint] = {'entity_type': '"UNKNOWN"',
                    'description': sep.join(v['description'] for v in supporting),
                    'source_id': sep.join(v['source_id'] for v in supporting),
                    'records': [], 'relation_support_record_ids': [v['record_id'] for v in supporting]}
    return graph


def graphml(nodes, edges, directed=False):
    ns = 'http://graphml.graphdrawing.org/xmlns'
    ET.register_namespace('', ns)
    root = ET.Element(f'{{{ns}}}graphml')
    keys = [('entity_type', 'node'), ('description', 'all'), ('source_id', 'all'), ('weight', 'edge'), ('keywords', 'edge'), ('record_id', 'edge')]
    for i, (name, scope) in enumerate(keys):
        ET.SubElement(root, f'{{{ns}}}key', {'id': f'd{i}', 'for': scope, 'attr.name': name, 'attr.type': 'double' if name == 'weight' else 'string'})
    graph = ET.SubElement(root, f'{{{ns}}}graph', {'edgedefault': 'directed' if directed else 'undirected'})
    def data(elem, attrs, scope):
        for i, (name, applies) in enumerate(keys):
            if applies in ['all', scope] and name in attrs:
                ET.SubElement(elem, f'{{{ns}}}data', {'key': f'd{i}'}).text = str(attrs[name])
    for key, row in sorted(nodes.items()):
        elem = ET.SubElement(graph, f'{{{ns}}}node', {'id': key})
        data(elem, row, 'node')
    for i, row in enumerate(edges):
        elem = ET.SubElement(graph, f'{{{ns}}}edge', {'id': row.get('record_id', f'e{i}'), 'source': row['src_id'], 'target': row['tgt_id']})
        data(elem, row, 'edge')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


async def replay(name, variant, allow_partial=False):
    if variant not in ['baseline', 'paired', 'assertion']:
        raise ValueError('Unknown variant.')
    run, manifest, chunks = load_run(name)
    packs, missing = records(run, manifest, chunks, allow_partial)
    target = run / 'replays' / variant
    if target.exists():
        raise ValueError(f'Replay output already exists: {target}; choose a new run or preserve/remove the old output yourself.')
    env = load_runtime(run / 'source')
    if variant == 'baseline':
        graph, extracted = await baseline_graph(packs, manifest, env)
        edges = [{'src_id': a, 'tgt_id': b, **row} for (a, b), row in sorted(graph.edges.items())]
        vectors = vector_payload(graph, env, extracted)
    else:
        baseline, extracted = await baseline_graph(packs, manifest, env)
        graph = paired_graph(packs, env, baseline)
        if variant == 'paired':
            edges = [{'src_id': a, 'tgt_id': b, **row} for (a, b), row in sorted(graph.edges.items())]
            vectors = vector_payload(graph, env, extracted)
        else:
            # Preserve extracted direction and individual assertions. Keywords are
            # relation-label hints, not a newly inferred ontology or event type.
            edges = sorted([record for pack in packs.values() for record in pack['relations']], key=lambda x: x['record_id'])
            vectors = {'assertions': {row['record_id']: {'src_id': row['src_id'], 'tgt_id': row['tgt_id'],
                       'source_id': row['source_id'], 'content': row['keywords'] + ' ' + row['src_id'] + ' ' + row['tgt_id'] + ' ' + row['description']} for row in edges}}
    ordered_packs = [packs[cid] for batch in manifest['document_batches'] for cid in batch['chunk_ids'] if cid in packs]
    tape_hash = digest(canonical([[p['chunk_id'], p['pack_sha256']] for p in ordered_packs]))
    with lock(run, 'replay'):
        if target.exists():
            raise ValueError('Replay output appeared concurrently.')
        target.mkdir(parents=True)
        write_json(target / 'graph.json', {'schema': 'minirag-replay-graph/1', 'variant': variant,
                                          'directed': variant == 'assertion', 'multigraph': variant == 'assertion',
                                          'nodes': graph.nodes, 'edges': edges})
        (target / 'graph_chunk_entity_relation.graphml').write_bytes(graphml(graph.nodes, edges, variant == 'assertion'))
        write_json(target / 'vector_payloads.json', vectors)
        write_json(target / 'kv_store_text_chunks.json', {cid: chunks[cid] for cid in packs})
        artifacts = {p.name: digest(p.read_bytes()) for p in sorted(target.iterdir()) if p.is_file()}
        report = {'variant': variant, 'tape_sha256': tape_hash, 'complete': not missing,
                  'missing_chunks': missing, 'chunks': len(packs), 'nodes': len(graph.nodes), 'edges': len(edges),
                  'entity_records': sum(len(p['entities']) for p in packs.values()),
                  'relation_records': sum(len(p['relations']) for p in packs.values()),
                  'python_hash_seed': os.environ.get('PYTHONHASHSEED'), 'source_sha256': manifest['source_sha256'],
                  'artifacts_sha256': artifacts,
                  'retrieval_ready': False,
                  'note': 'Graph exports and embedding input payloads only; no vectors generated, no RAG evaluated. Assertion mode needs a retrieval adapter.'}
        write_json(target / 'replay_manifest.json', report)
    return report


def status(name):
    run, manifest, chunks = load_run(name)
    done = 0
    empty = 0
    for cid, chunk in chunks.items():
        path = run / 'extractions' / f'{cid}.json'
        if path.exists():
            pack = validate_pack(read_json(path), cid, chunk, manifest)
            done += 1
            empty += not (pack['entities'] or pack['relations'])
    return {'run': name, 'chunks': len(chunks), 'captured': done, 'empty_extractions': empty,
            'complete': done == len(chunks), 'source_sha256': manifest['source_sha256']}
