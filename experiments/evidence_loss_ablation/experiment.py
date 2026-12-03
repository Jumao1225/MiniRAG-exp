"""Four-arm evidence-loss ablation. Retrieval is offline; generation is opt-in."""
from __future__ import annotations

import argparse
import ast
import asyncio
import copy
import csv
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
AUDIT = ROOT / 'experiments/motivation_audit'
sys.path.insert(0, str(AUDIT))
import run_audit as native
from runtime import functions

ARMS = {'A': (False, False), 'B': (True, False),
        'C': (False, True), 'D': (True, True)}
STATE = {}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def value_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f'.{os.getpid()}.pending')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, path)


def write_trace(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f'.{os.getpid()}.pending')
    with gzip.open(temporary, 'wt', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False)
    os.replace(temporary, path)


def read_trace(path):
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        return json.load(handle)


def run_dir(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', name):
        raise ValueError('Run name: 1–64 letters, digits, underscore or hyphen.')
    runs = (BASE / 'runs').resolve()
    result = (runs / name).resolve()
    if result.parent != runs or runs.parent != BASE.resolve():
        raise ValueError('Run directory must remain inside this experiment.')
    return result


@contextmanager
def lock(run):
    run.mkdir(parents=True, exist_ok=True)
    path = run / 'run.lock'
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(f'Run is locked: {path}. Inspect its PID before removing a stale lock.')
    try:
        with os.fdopen(descriptor, 'w') as handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def public_queries():
    # Gold is present in the source JSON but is not returned to retrieval.
    source = read(ROOT / 'dataset/LiHua-World/qa/query_set.json')
    return [{'id': qid, 'question': q['question']} for qid, q in source.items()
            if q['type'] == 'Multi']


def input_hashes():
    previous = read(AUDIT / 'execution_manifest.json')
    current = native.fingerprint()
    if current != previous['input_hashes']:
        raise ValueError('Original code/index/results changed since motivation audit; use a newly audited baseline.')
    hashes = {str((ROOT / p).relative_to(ROOT)): sha for p, sha in current.items()}
    for q in public_queries():
        qid = q['id']
        candidate = AUDIT / 'candidates' / f'{qid}.json'
        if digest(candidate) != previous['query_candidate_hashes'][candidate.name]:
            raise ValueError(f'Frozen vector candidates changed: {qid}')
        c = read(candidate)
        receipt = AUDIT / 'query_parsing_authorized' / f'{qid}.json'
        if digest(receipt) != c['query_parser_receipt_sha256']:
            raise ValueError(f'Frozen query parser receipt changed: {qid}')
        tpath = AUDIT / 'traces/clean' / f'{qid}.json.gz'
        t = read_trace(tpath)
        if (t['id'] != qid or t['question'] != q['question'] or
                c['question'] != q['question'] or
                t['entities_from_query'] != c['entities_from_query'] or
                t['answer_type_keywords'] != c['answer_type_keywords']):
            raise ValueError(f'Baseline/candidate identity mismatch: {qid}')
        for p in [candidate, receipt, tpath]:
            hashes[str(p.relative_to(ROOT))] = digest(p)
    for p in [ROOT / 'dataset/LiHua-World/qa/query_set.json',
              AUDIT / 'run_audit.py', ROOT / 'research/graph_replay/runtime.py',
              Path(__file__).resolve()]:
        hashes[str(p.relative_to(ROOT))] = digest(p)
    return hashes


def cumulative_source():
    """Change precisely the final non-fallback Counter, leaving other bugs alone."""
    tree = ast.parse((ROOT / 'minirag/operate.py').read_text(encoding='utf-8'))
    fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'path2chunk')
    choices = [n for n in ast.walk(fn) if isinstance(n, ast.If) and
               ast.unparse(n.test) == 'node_chunk_id is None' and n.orelse and
               any(isinstance(x, ast.For) for x in n.orelse)]
    if len(choices) != 1:
        raise ValueError('Unexpected path2chunk shape; refusing to guess patch location.')
    loop = next(n for n in choices[0].orelse if isinstance(n, ast.For))
    if ast.unparse(loop.iter) != 'count_dict.most_common(max_chunks)':
        raise ValueError('Unexpected final Counter selection; source may already be fixed.')
    loop.iter.func.value.id = 'node_chunk_id'
    return ast.unparse(ast.fix_missing_locations(fn)) + '\n'


def normalize_type(value):
    # Formatting only. Do not infer types or repair malformed extraction strings.
    return str(value).strip().strip('"\'').strip().casefold()


class NormalizedGraph(native.Graph):
    async def get_node_from_types(self, type_list):
        wanted = {normalize_type(t) for t in type_list}
        return [{**row, 'entity_name': name} for name, row in self._graph.nodes(data=True)
                if normalize_type(row['entity_type']) in wanted]


def environment(arm):
    env = native.runtime()
    if ARMS[arm][0]:
        functions(cumulative_source(), ['path2chunk'], env, 'isolated_fix/path2chunk.py')
    return env


async def retrieve(c, graph, chunks, arm):
    env = environment(arm)
    graph_cls = NormalizedGraph if ARMS[arm][1] else native.Graph
    observed = {}
    original_path = env['path2chunk']
    original_kwd = env['kwd2chunk']

    async def observe(paths, store, pairs, question, max_chunks=5):
        observed['scored_paths'] = {k: {'Score': v['Score'],
            'Path': [[list(p), scores[:]] for p, scores in v['Path'].items()]}
            for k, v in paths.items()}
        observed['pairs_append'] = [[list(p), v] for p, v in pairs.items()]
        observed['last_enumerated_paths'] = {k: list(next(reversed(v['Path'])))
            if v['Path'] else [] for k, v in paths.items()}
        result = await original_path(paths, store, pairs, question, max_chunks=max_chunks)
        observed['anchor_chunks'] = copy.deepcopy(result)
        return result

    def observe_kwd(data, ids, chunk_nums):
        result = original_kwd(data, ids, chunk_nums)
        observed['selected_chunk_ids'] = result
        return result

    env['path2chunk'] = observe
    env['kwd2chunk'] = observe_kwd
    start = time.monotonic()
    try:
        context = await env['_build_mini_query_context'](
            c['entities_from_query'], c['answer_type_keywords'], c['question'], graph_cls(graph), None,
            native.VDB(c['entity_results']), native.VDB(c['relationship_results']),
            native.VDB(c['chunk_results']), native.KV(chunks), None,
            SimpleNamespace(top_k=60, max_token_for_node_context=500))
    finally:
        env['path2chunk'] = original_path
        env['kwd2chunk'] = original_kwd
    observed.update(id=c['id'], question=c['question'],
        entities_from_query=c['entities_from_query'], answer_type_keywords=c['answer_type_keywords'],
        final_context=context, elapsed_seconds=time.monotonic() - start, generated_answer=None)
    return observed


def seal_trace(trace, arm, manifest_hash, source):
    trace = copy.deepcopy(trace)
    # In B/D, the final path is an enumeration diagnostic, not the only used path.
    if 'last_paths' in trace:
        trace['last_enumerated_paths'] = trace.pop('last_paths')
    trace.update(arm=arm, cumulative_fix=ARMS[arm][0], type_fix=ARMS[arm][1],
        mapping_policy='all_path_accumulation' if ARMS[arm][0] else 'last_path_counter',
        manifest_hash=manifest_hash, trace_origin=source)
    return trace


def initialize_worker():
    STATE['graph'] = native.gload()
    STATE['chunks'] = read(ROOT / 'LiHua-World-bge-m3/kv_store_text_chunks.json')


def worker(run_path, q, manifest_hash, recompute_a):
    run = Path(run_path)
    c = read(AUDIT / 'candidates' / f'{q["id"]}.json')
    for arm in ARMS:
        target = run / 'traces' / arm / f'{q["id"]}.json.gz'
        if target.exists():
            old = read_trace(target)
            if old['manifest_hash'] != manifest_hash or old['arm'] != arm:
                raise ValueError(f'Stale trace: {target}')
            continue
        started = time.monotonic()
        try:
            if arm == 'A' and not recompute_a:
                t = read_trace(AUDIT / 'traces/clean' / f'{q["id"]}.json.gz')
                origin = 'verified existing original clean trace; no new retrieval'
            else:
                t = asyncio.run(retrieve(c, STATE['graph'], STATE['chunks'], arm))
                origin = 'executed original context pipeline with only declared isolated fixes'
                if arm == 'A':
                    original = read_trace(AUDIT / 'traces/clean' / f'{q["id"]}.json.gz')
                    if (t['selected_chunk_ids'] != original['selected_chunk_ids'] or
                            t['final_context'] != original['final_context']):
                        raise AssertionError('Fresh A differs from audited original baseline.')
            sealed=seal_trace(t, arm, manifest_hash, origin)
            graph_cls=NormalizedGraph if ARMS[arm][1] else native.Graph
            sealed['type_match_count']=len(asyncio.run(graph_cls(STATE['graph']).get_node_from_types(c['answer_type_keywords'])))
            write_trace(target, sealed)
            print(f'query={q["id"]} arm={arm} completed {time.monotonic()-started:.1f}s', flush=True)
        except Exception as exc:
            write(run / 'failures' / f'{q["id"]}_{arm}.json',
                  {'query_id': q['id'], 'arm': arm, 'error': repr(exc), 'automatic_retry': False})
            raise
    return q['id']


def get_manifest(run, hashes=None, recompute_a=False):
    path = run / 'manifest.json'
    if path.exists():
        m = read(path)
        if hashes is not None and m['input_hashes'] != hashes:
            raise ValueError('Run inputs or experiment code changed. Use a new run name.')
        return m
    if hashes is None:
        raise FileNotFoundError('Run has not been initialized by retrieve.')
    m = {'schema': 'evidence-loss-factorial/1', 'queries': public_queries(),
        'input_hashes': hashes, 'arms': ARMS, 'top_k': 60, 'final_chunk_budget': 30,
        'entity_token_budget': 500, 'sources_token_cap': None,
        'population': '66 original Multi query IDs; fixed original order',
        'a_policy': 'recompute and compare' if recompute_a else 'reuse verified audited trace',
        'generation_included': False}
    write(path, m)
    folder = run / 'source'
    folder.mkdir(exist_ok=True)
    (folder / 'path2chunk_cumulative.py.txt').write_text(cumulative_source(), encoding='utf-8')
    for name in ['operate.py', 'utils.py', 'prompt.py']:
        (folder / f'{name}.txt').write_bytes((ROOT / 'minirag' / name).read_bytes())
    (folder / 'fix_scope.md').write_text(
        'B/D: only final non-fallback count_dict.most_common -> node_chunk_id.most_common.\n'
        'C/D: strip exterior quote/whitespace and casefold both node and query types.\n'
        'No changes to source pairing, first-edge use, cache, topology, vectors or budgets.\n', encoding='utf-8')
    return m


def run_retrieval(args):
    if not 1 <= args.workers <= 8 or args.limit < 1:
        raise ValueError('workers must be 1–8; limit must be positive.')
    hashes = input_hashes()
    run = run_dir(args.run)
    with lock(run):
        m = get_manifest(run, hashes, args.recompute_a)
        if (m['a_policy'] == 'recompute and compare') != args.recompute_a:
            raise ValueError('Resume with the original --recompute-a setting.')
        selected = m['queries'][:args.limit]
        mh = value_hash(m)
        pending = [q for q in selected if not all((run / 'traces' / arm / f'{q["id"]}.json.gz').exists() for arm in ARMS)]
        print(f'Offline: requested={len(selected)}/{len(m["queries"])}; pending={len(pending)}; workers={args.workers}; API=0', flush=True)
        pool = ProcessPoolExecutor(max_workers=args.workers, initializer=initialize_worker)
        running = {}
        iterator = iter(pending)
        try:
            while True:
                while len(running) < args.workers:
                    q = next(iterator, None)
                    if q is None:
                        break
                    future = pool.submit(worker, str(run), q, mh, args.recompute_a)
                    running[future] = q['id']
                if not running:
                    break
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    qid = running.pop(future)
                    future.result()
                    print(f'finished paired query {qid}', flush=True)
        finally:
            for future in running:
                future.cancel()
            pool.shutdown(wait=True, cancel_futures=True)
        if input_hashes() != hashes:
            raise AssertionError('Original inputs changed during retrieval.')
        summarize(run)


def tokens(text):
    import tiktoken
    return len(tiktoken.encoding_for_model('gpt-4o').encode(text or ''))


def summarize(run):
    m = get_manifest(run)
    gold = read(ROOT / 'dataset/LiHua-World/qa/query_set.json')
    chunks = read(ROOT / 'LiHua-World-bge-m3/kv_store_text_chunks.json')
    rows = []
    by_id = {}
    missing = []
    for q in m['queries']:
        qid = q['id']
        paths = {arm: run / 'traces' / arm / f'{qid}.json.gz' for arm in ARMS}
        if not all(p.exists() for p in paths.values()):
            missing.append(qid)
            continue
        by_id[qid] = {}
        for arm, path in paths.items():
            t = read_trace(path)
            if t['manifest_hash'] != value_hash(m):
                raise ValueError(f'Stale trace {path}')
            metric = native.score(gold[qid], t, chunks)
            anchor_ids = list(dict.fromkeys(cid for v in t['anchor_chunks'].values() for cid in v['Path']))
            anchor = native.score(gold[qid], {'selected_chunk_ids': anchor_ids}, chunks)
            row = {'query_id': qid, 'arm': arm, 'cumulative_fix': ARMS[arm][0],
                'type_fix': ARMS[arm][1], **metric,
                'anchor_recall': anchor['recall'], 'all_gold': metric['recall'] == 1,
                'type_match_count': t['type_match_count'],
                'gold_lost_at_final_selection': sorted(set(anchor['hit_evidence'])-set(metric['hit_evidence'])),
                'selected_chunk_ids': t['selected_chunk_ids'],
                'context_tokens_o200k_proxy': tokens(t['final_context']),
                'context_sha256': value_hash(t['final_context']),
                'trace_origin': t['trace_origin'], 'generated_answer': 'N/A'}
            rows.append(row)
            by_id[qid][arm] = row
    write(run / 'retrieval_results.json', rows)
    write_csv(run / 'per_query.csv', rows)
    summaries = []
    effects = []
    for arm in ARMS:
        rr = [r for r in rows if r['arm'] == arm]
        summaries.append({'arm': arm, 'paired_queries': len(rr),
            **{k: sum(r[k] for r in rr)/len(rr) if rr else None for k in
               ['recall', 'precision', 'f1', 'anchor_recall', 'context_tokens_o200k_proxy']},
            'all_gold_count': sum(r['all_gold'] for r in rr)})
    for qid, arms in by_id.items():
        for arm in ['B', 'C', 'D']:
            base, changed = arms['A'], arms[arm]
            effects.append({'query_id': qid, 'comparison': arm+'-A',
                'recall_delta': changed['recall']-base['recall'],
                'f1_delta': changed['f1']-base['f1'],
                'context_token_delta': changed['context_tokens_o200k_proxy']-base['context_tokens_o200k_proxy'],
                'recovered_gold': sorted(set(changed['hit_evidence'])-set(base['hit_evidence'])),
                'lost_gold': sorted(set(base['hit_evidence'])-set(changed['hit_evidence'])),
                'chunk_set_changed': set(changed['selected_chunk_ids']) != set(base['selected_chunk_ids'])})
        effects.append({'query_id': qid, 'comparison': 'interaction_D-B-C+A',
            'recall_delta': arms['D']['recall']-arms['B']['recall']-arms['C']['recall']+arms['A']['recall']})
    write(run / 'summary.json', {'planned_queries': len(m['queries']), 'paired_queries': len(by_id),
        'not_yet_complete_query_ids': missing, 'arms': summaries,
        'generation_metrics': None, 'interpretation': 'Document coverage, not sentence entailment or answer correctness.'})
    write(run / 'paired_effects.json', effects)
    write_csv(run / 'paired_effects.csv', effects)
    text = ['# 四组检索对照', '', f'已完整配对 {len(by_id)}/{len(m["queries"])} 题；未完成不按零计入。',
        '', '|组|Recall|Precision|F1|锚点候选Recall|全部Gold题数|上下文token代理均值|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for r in summaries:
        fmt = lambda v: 'N/A' if v is None else f'{v:.4f}'
        text.append('|'+ '|'.join([r['arm'], *[fmt(r[k]) for k in ['recall','precision','f1','anchor_recall']],
                                   str(r['all_gold_count']), fmt(r['context_tokens_o200k_proxy'])])+'|')
    text += ['', 'A原始；B只修累计Counter；C只修类型格式；D两项修复。',
        '固定最多30个Chunk，不人为补齐Sources token预算；token长度差异单独报告。',
        '原生mini没有执行4000-token Sources截断。o200k token数为本地代理，不是远端模型计费token。',
        'Gold只用于事后评测；文档命中不保证答题句出现。类型匹配与路径累计可能交互，见paired_effects.csv。',
        '证据找回不等于答案改正；本阶段Answer EM/F1与正确→错误转移均N/A。',
        '剩余原生缓存/来源配对/第一条边行为刻意保留，避免同时改动多个机制。']
    (run / 'summary.md').write_text('\n'.join(text)+'\n', encoding='utf-8')
    print(f'summary: {len(by_id)}/{len(m["queries"])} paired queries; {run / "summary.md"}', flush=True)


def write_csv(path, rows):
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    temporary = path.with_suffix(path.suffix + '.pending')
    temporary.write_text(buffer.getvalue(), encoding='utf-8-sig')
    os.replace(temporary, path)


def prompts():
    env = {}
    exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'), 'trusted/prompt.py', 'exec'), env)
    return env['PROMPTS']


def answer_payload(question, context, model, temperature, max_output_tokens):
    # Deliberately accepts no Gold, evidence labels or correctness metadata.
    system = prompts()['rag_response'].format(context_data=context, response_type='Multiple Paragraphs')
    return {'model': model, 'messages': [{'role': 'system', 'content': system},
            {'role': 'user', 'content': question}], 'temperature': temperature,
            'max_tokens': max_output_tokens}


def provider_config():
    from dotenv import dotenv_values
    values = dotenv_values(ROOT/'.env', encoding='utf-8-sig')
    base = values.get('MODEL_BASE_URL', '').rstrip('/')
    model = values.get('MODEL_NAME', '')
    if not base.startswith(('https://', 'http://')) or not model:
        raise ValueError('Set MODEL_BASE_URL and MODEL_NAME in repository .env.')
    return values, base, model


def plan_answers(args):
    if not math.isfinite(args.temperature) or args.temperature < 0 or args.max_output_tokens < 1:
        raise ValueError('temperature must be finite/nonnegative; max-output-tokens must be positive.')
    run = run_dir(args.run)
    with lock(run):
        m = get_manifest(run, input_hashes())
        summaries = read(run/'summary.json')
        if args.scope == 'all' and summaries['paired_queries'] != len(m['queries']):
            raise ValueError('Full generation requires all 66 retrieval pairs. Use --scope pilot for a diagnostic subset.')
        records = read(run/'retrieval_results.json')
        available = {r['query_id'] for r in records}
        ids = [q['id'] for q in m['queries'] if q['id'] in available]
        effects = {r['query_id']: r for r in read(run/'paired_effects.json') if r['comparison']=='D-A'}
        strata = {'improved': [], 'stable': [], 'degraded': []}
        for qid in ids:
            delta = effects[qid]['recall_delta']
            strata['improved' if delta>0 else 'degraded' if delta<0 else 'stable'].append(qid)
        if args.scope == 'pilot':
            if args.max_queries < 1:
                raise ValueError('max-queries must be positive.')
            ids = []
            for index in range(max(map(len, strata.values()), default=0)):
                for name in ['improved','stable','degraded']:
                    if index < len(strata[name]):
                        ids.append(strata[name][index])
            ids = ids[:args.max_queries]
        if not ids:
            raise ValueError('No paired retrieval results available.')
        _, base, model = provider_config()
        jobs = []
        for qid in ids:
            for arm in ['A','D']:
                path = run/'traces'/arm/f'{qid}.json.gz'
                t = read_trace(path)
                payload = answer_payload(t['question'], t['final_context'], model,
                                         args.temperature, args.max_output_tokens) if t['final_context'] is not None else None
                jobs.append({'query_id':qid,'arm':arm,'trace_sha256':digest(path),
                    'payload':payload,'payload_sha256':value_hash(payload),
                    'prompt_tokens_o200k_proxy':sum(tokens(msg['content']) for msg in payload['messages']) if payload else 0,
                    'local_fallback':prompts()['fail_response'] if payload is None else None})
        path = run/'plans'/f'{args.scope}.json'
        plan = {'manifest_hash':value_hash(m),'scope':args.scope,'query_ids':ids,
            'provider':base,'model':model,'temperature':args.temperature,'max_output_tokens':args.max_output_tokens,
            'query_pairs':len(ids),'planned_api_calls':sum(j['payload'] is not None for j in jobs),
            'prompt_tokens_o200k_proxy_sum':sum(j['prompt_tokens_o200k_proxy'] for j in jobs),
            'output_token_upper_bound':sum(j['payload'] is not None for j in jobs)*args.max_output_tokens,
            'monetary_cost':None,'jobs':jobs,
            'selection_note':'pilot is post-retrieval stratified diagnostic selection, not overall accuracy; all is complete population'}
        if path.exists() and read(path) != plan:
            raise ValueError('This plan name already has different settings. Preserve it and use a new run.')
        write(path, plan)
        write(run/'plans'/f'{args.scope}_sampling_for_evaluation_only.json', strata)
        print(json.dumps({k:v for k,v in plan.items() if k not in ['jobs','query_ids']}, ensure_ascii=False, indent=2))
        print('Plan only: no API calls. Full contexts to be sent are reviewable in', path)


def generate(args):
    # This check precedes credential loading and any network import/use.
    if not args.send:
        raise ValueError('No requests sent. Review the plan, then explicitly add --send and --max-calls.')
    if args.max_calls is None or args.max_calls < 0:
        raise ValueError('An explicit nonnegative --max-calls budget is required.')
    import urllib.error
    import urllib.request
    run = run_dir(args.run)
    with lock(run):
        m = get_manifest(run, input_hashes())
        plan = read(run/'plans'/f'{args.plan}.json')
        if plan['manifest_hash'] != value_hash(m):
            raise ValueError('Generation plan is stale.')
        cfg, base, model = provider_config()
        if base != plan['provider'] or model != plan['model']:
            raise ValueError('Configured provider/model changed after planning.')
        key = cfg.get('MODEL_API_KEY') or os.environ.get('MODEL_API_KEY')
        if not key:
            raise ValueError('MODEL_API_KEY is missing.')
        pending = []
        for job in plan['jobs']:
            target = run/'answers'/args.plan/f'{job["query_id"]}_{job["arm"]}.json'
            if digest(run/'traces'/job['arm']/f'{job["query_id"]}.json.gz') != job['trace_sha256']:
                raise ValueError('Trace changed after planning.')
            if target.exists():
                if read(target)['payload_sha256'] != job['payload_sha256']:
                    raise ValueError('Existing answer has a different payload.')
                continue
            previous = list((run/'requests'/args.plan).glob(f'{job["query_id"]}_{job["arm"]}_*.json'))
            recovered = [read(p) for p in previous if read(p).get('status')=='returned']
            if recovered:
                saved=recovered[-1]
                if saved['payload_sha256']!=job['payload_sha256']:
                    raise ValueError('Recorded successful request has a different payload.')
                write(target,{**saved,'response_truncated':saved.get('finish_reason')=='length'})
                print(f'Recovered saved response {job["query_id"]}/{job["arm"]}; no request repeated.',flush=True)
                continue
            if previous and not args.retry_failed:
                raise ValueError('A prior request did not complete. Inspect receipts; use --retry-failed only for a supervised retry.')
            pending.append((job,target,len(previous)+1))
        count = sum(job['payload'] is not None for job,_,_ in pending)
        if count > args.max_calls:
            raise ValueError(f'No requests sent: {count} pending calls exceed budget {args.max_calls}.')
        print(f'provider={base}; model={model}; pending requests={count}; no automatic retries', flush=True)
        for job,target,attempt in pending:
            if job['payload'] is None:
                write(target, {**job,'answer':job['local_fallback'],'status':'local_no_context_fallback','usage':None})
                continue
            receipt = {k:v for k,v in job.items() if k!='local_fallback'}
            receipt.update(provider=base, attempt=attempt, started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
            receipt_path = run/'requests'/args.plan/f'{job["query_id"]}_{job["arm"]}_{attempt:03}.json'
            request = urllib.request.Request(base+'/chat/completions',
                data=json.dumps(job['payload']).encode(),
                headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            receipt['status']='started'
            write(receipt_path,receipt)
            try:
                with urllib.request.urlopen(request, timeout=args.timeout) as response:
                    raw = response.read().decode('utf-8')
                result = json.loads(raw)
                choice = result['choices'][0]
                answer = choice['message']['content']
                if not isinstance(answer,str):
                    raise ValueError('Provider returned non-text content.')
                receipt.update(status='returned',raw_response=raw.replace(key,'[REDACTED]'),
                    usage=result.get('usage'),finish_reason=choice.get('finish_reason'),answer=answer)
                write(receipt_path,receipt)
                write(target,{**receipt,'response_truncated':choice.get('finish_reason')=='length'})
            except Exception as exc:
                receipt.update(status='failed',error=str(exc).replace(key,'[REDACTED]'))
                write(receipt_path,receipt)
                raise RuntimeError(f'Request failed for {job["query_id"]}/{job["arm"]}; stopped without automatic retry.') from None
            print(f'answer query={job["query_id"]} arm={job["arm"]} finish={receipt["finish_reason"]}',flush=True)
            time.sleep(max(0,float(cfg.get('LLM_REQUEST_INTERVAL') or 6)))
    score_answers(run,args.plan)


def score_answers(run,plan_name):
    sys.path.insert(0,str(ROOT/'reproduce'))
    from evaluate_results import score
    plan = read(run/'plans'/f'{plan_name}.json')
    usage={}
    receipts=[read(p) for p in (run/'requests'/plan_name).glob('*.json')]
    for receipt in receipts:
        if receipt.get('status')=='returned':
            for key,value in (receipt.get('usage') or {}).items():
                if isinstance(value,(int,float)):
                    usage[key]=usage.get(key,0)+value
    calls={'request_attempts':len(receipts),'returned':sum(r.get('status')=='returned' for r in receipts),
           'failed':sum(r.get('status')=='failed' for r in receipts),
           'started_without_response':sum(r.get('status')=='started' for r in receipts),'provider_reported_usage':usage}
    gold = read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    rows = []
    for qid in plan['query_ids']:
        row = {'query_id':qid,'question':gold[qid]['question'],'gold_answer':gold[qid]['answer']}
        for arm in ['A','D']:
            path = run/'answers'/plan_name/f'{qid}_{arm}.json'
            receipt = read(path) if path.exists() else None
            answer = receipt['answer'] if receipt else None
            em,f1,_ = score(answer,gold[qid]['answer']) if answer is not None else (None,None,None)
            row.update({f'{arm}_answer':answer,f'{arm}_lexical_em':em,f'{arm}_lexical_f1':f1,
                f'{arm}_truncated':receipt.get('response_truncated',False) if receipt else None,
                f'{arm}_correct':'',f'{arm}_supported_by_context':'',f'{arm}_supporting_chunk_ids':''})
        rows.append(row)
    write_csv(run/f'answer_metrics_{plan_name}.csv',rows)
    completed=sum(r['A_answer'] is not None and r['D_answer'] is not None for r in rows)
    lexical={}
    for arm in ['A','D']:
        valid=[r for r in rows if r[f'{arm}_answer'] is not None]
        lexical[arm]={'answers':len(valid),
            'EM':sum(r[f'{arm}_lexical_em'] for r in valid)/len(valid) if valid else None,
            'F1':sum(r[f'{arm}_lexical_f1'] for r in valid)/len(valid) if valid else None,
            'truncated_answers':sum(bool(r[f'{arm}_truncated']) for r in valid)}
    if completed!=len(rows):
        result={'scope':plan['scope'],'planned_query_pairs':len(rows),'completed_answer_pairs':completed,
            'lexical_scores_not_correctness':lexical,'human_transitions':None,'calls':calls,
            'status':'awaiting answers; review template will be created after all planned pairs complete'}
        write(run/f'answer_summary_{plan_name}.json',result)
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    review = run/f'answer_review_{plan_name}.csv'
    if not review.exists():
        write_csv(review,rows)
    with review.open(encoding='utf-8-sig',newline='') as handle:
        decisions = list(csv.DictReader(handle))
    expected = {r['query_id']:r for r in rows}
    if len(decisions)!=len(rows) or len({r['query_id'] for r in decisions})!=len(rows):
        raise ValueError('Review rows must match planned query IDs exactly once.')
    transitions = {}
    reviewed = 0
    for r in decisions:
        current = expected.get(r['query_id'])
        if current is None or any(r.get(k)!=(str(current[k]) if current[k] is not None else '')
                                  for k in ['question','gold_answer','A_answer','D_answer']):
            raise ValueError('Review text is stale or edited; only verdict fields may be filled.')
        labels = [r[f'{arm}_correct'].strip().lower() for arm in ['A','D']]
        if any(label not in ['', 'correct','incorrect','uncertain'] for label in labels):
            raise ValueError('Verdicts must be blank, correct, incorrect or uncertain.')
        if all(label in ['correct','incorrect'] for label in labels):
            reviewed += 1
            key=' -> '.join(labels)
            transitions[key]=transitions.get(key,0)+1
    result = {'scope':plan['scope'],'planned_query_pairs':len(rows),
        'completed_answer_pairs':sum(r['A_answer'] is not None and r['D_answer'] is not None for r in rows),
        'lexical_scores_not_correctness':lexical,'calls':calls,
        'human_reviewed_definite_pairs':reviewed,'human_transitions':transitions if reviewed else None,
        'warning':'Lexical scores on long answers/short gold are not correctness truth. Pilot is diagnostic, not population accuracy. Token/context changes may also affect answers.'}
    write(run/f'answer_summary_{plan_name}.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('preflight')
    p = sub.add_parser('retrieve');p.add_argument('--run',required=True);p.add_argument('--limit',type=int,default=66)
    p.add_argument('--workers',type=int,default=2);p.add_argument('--recompute-a',action='store_true')
    p = sub.add_parser('summarize');p.add_argument('--run',required=True)
    p = sub.add_parser('plan-answers');p.add_argument('--run',required=True);p.add_argument('--scope',choices=['pilot','all'],default='pilot')
    p.add_argument('--max-queries',type=int,default=12);p.add_argument('--temperature',type=float,default=0)
    p.add_argument('--max-output-tokens',type=int,default=4096)
    p = sub.add_parser('generate');p.add_argument('--run',required=True);p.add_argument('--plan',choices=['pilot','all'],default='pilot')
    p.add_argument('--send',action='store_true');p.add_argument('--max-calls',type=int)
    p.add_argument('--timeout',type=float,default=90);p.add_argument('--retry-failed',action='store_true')
    p = sub.add_parser('score-answers');p.add_argument('--run',required=True);p.add_argument('--plan',choices=['pilot','all'],default='pilot')
    args = parser.parse_args()
    if args.command=='preflight':
        hashes=input_hashes();cumulative_source()
        print(json.dumps({'status':'PASS','queries':len(public_queries()),'verified_input_files':len(hashes),
                          'network_calls':0,'experiments_executed':0},indent=2))
    elif args.command=='retrieve':run_retrieval(args)
    elif args.command=='summarize':
        run=run_dir(args.run)
        with lock(run):get_manifest(run,input_hashes());summarize(run)
    elif args.command=='plan-answers':plan_answers(args)
    elif args.command=='generate':generate(args)
    else:
        run=run_dir(args.run)
        with lock(run):get_manifest(run,input_hashes());score_answers(run,args.plan)


if __name__=='__main__':
    main()
