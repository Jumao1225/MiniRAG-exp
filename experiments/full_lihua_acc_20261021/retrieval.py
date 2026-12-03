"""Offline full-LiHua retrieval preparation; never calls a provider or reads Gold.

prepare(run, limit=None, cache_only=False) writes frozen contexts for all queries.
cache_only replays only existing H3 cached questions (without loading any model).
New questions require authorized parser receipts in run/parsing/{id}.json.
"""
from __future__ import annotations
import asyncio
import copy
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
H3 = ROOT / 'experiments/h3_selectors/runs/v1'
MECH = ROOT / 'experiments/research_direction/mechanism_validation/runs/v1'
CACHE = ROOT / 'LiHua-World-bge-m3'
MONTHS = 'January February March April May June July August September October November December'.split()
MONTH_RE = re.compile(r'\b(?:in|during)\s+(?:the\s+month\s+of\s+)?(' + '|'.join(MONTHS) + r')\b', re.I)

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def atomic(p, value):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, p)

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def dependencies():
    # These modules have guarded mains. Loading them does not execute experiments.
    sys.path.insert(0, str(ROOT / 'experiments/h2_gold_restore'))
    helper = load_module('full_acc_tokens', ROOT / 'experiments/h2_gold_restore/experiment.py')
    sys.path.insert(0, str(ROOT / 'experiments/motivation_audit'))
    native = load_module('run_audit', ROOT / 'experiments/motivation_audit/run_audit.py')
    h1 = load_module('full_acc_lineage', ROOT / 'experiments/h1_evidence_retention/diagnose.py')
    mechanism = load_module('full_acc_mechanism', ROOT / 'experiments/research_direction/run_mechanism_validation.py')
    return helper, native, h1, mechanism

class LocalModels:
    """Lazy CPU-only models. Every from_pretrained is explicitly local-only."""
    def __init__(self):
        os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
        self.embedding_cache = {}

    def embed(self, text):
        import torch
        from transformers import AutoTokenizer, AutoModel
        if not hasattr(self, 'embedding_model'):
            from dotenv import dotenv_values
            cfg = dotenv_values(ROOT / '.env', encoding='utf-8-sig')
            path = cfg.get('EMBEDDING_MODEL_PATH', 'D:/Assey/models/bge-m3')
            self.embedding_tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
            self.embedding_model = AutoModel.from_pretrained(path, local_files_only=True, trust_remote_code=False).cpu().eval()
            self.embedding_max = int(cfg.get('EMBEDDING_MAX_TOKENS', '8192'))
            torch.set_num_threads(4)
        if text not in self.embedding_cache:
            inputs = self.embedding_tokenizer([text], padding=True, truncation=True, max_length=self.embedding_max, return_tensors='pt')
            with torch.inference_mode():
                vector = torch.nn.functional.normalize(self.embedding_model(**inputs).last_hidden_state[:, 0], p=2, dim=1)
            self.embedding_cache[text] = vector.cpu().float().numpy()[0]
        return self.embedding_cache[text]

    def candidates(self, query, parsed):
        from nano_vectordb import NanoVectorDB
        if not hasattr(self, 'dbs'):
            self.dbs = {name: NanoVectorDB(1024, storage_file=str(CACHE / f'vdb_{name}.json')) for name in ('entities_name', 'relationships', 'chunks')}
        def search(name, text, k):
            if k == 0:
                return []
            rows = self.dbs[name].query(query=self.embed(text), top_k=k, better_than_threshold=0.2)
            return [{**r, '__metrics__': float(r['__metrics__']), 'id': r['__id__'], 'distance': float(r['__metrics__'])} for r in rows]
        entities = parsed.get('entities_from_query', [])[:5]
        if not isinstance(entities, list) or not all(isinstance(x, str) for x in entities):
            raise ValueError('Parser entities must be a list of strings')
        return dict(id=str(query['id']), question=query['question'], entities_from_query=entities,
            answer_type_keywords=parsed.get('answer_type_keywords', []),
            entity_results={e: search('entities_name', e, 60) for e in entities},
            relationship_results=search('relationships', query['question'], len(entities) * 60),
            chunk_results=search('chunks', query['question'], 30), top_k=60, threshold=0.2,
            embedding='local BGE-M3 normalized CLS 1024 float32 CPU')

    def cross_scores(self, question, pool, texts):
        if not pool:
            self.ce_weights_sha256 = 'not_loaded_empty_candidate_pool'
            return {}
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        if not hasattr(self, 'ce_model'):
            path = Path.home() / '.cache/huggingface/hub/models--cross-encoder--ms-marco-TinyBERT-L-2-v2/snapshots/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc'
            self.ce_tok = AutoTokenizer.from_pretrained(str(path), local_files_only=True, trust_remote_code=False)
            self.ce_model = AutoModelForSequenceClassification.from_pretrained(str(path), local_files_only=True, trust_remote_code=False).cpu().eval()
            self.ce_weights_sha256 = sha(path / 'model.safetensors')
            torch.set_num_threads(4)
        scores = {}
        for offset in range(0, len(pool), 32):
            ids = pool[offset:offset + 32]
            batch = self.ce_tok([question] * len(ids), [texts[c] for c in ids], padding=True,
                truncation='longest_first', max_length=512, return_tensors='pt')
            with torch.inference_mode():
                values = self.ce_model(**batch).logits.squeeze(-1).tolist()
            scores.update(zip(ids, map(float, values)))
        return scores

def render(helper, prefix, ids, texts):
    return prefix + '-----Sources-----\n```csv\n' + helper.csv_text([['id', 'content']] + [[i, texts[c]] for i, c in enumerate(ids)]) + '\n```\n'

def freeze_methods(q, ce_scores, texts, dates, helper, encoder):
    """Fixed k=10/lambda=1; exact legacy guarded packing and final exact check."""
    token = lambda s: len(encoder.encode(s, disallowed_special=()))
    def count(ids):
        ctx = render(helper, q['prefix'], ids, texts)
        return token(helper.prompt_template().format(context_data=ctx, response_type='Multiple Paragraphs')) + token(q['question'])
    budget = q['original_prompt_tokens']
    assert count(q['original_ids']) == budget, 'Original serialization/token replay mismatch'
    pool = [r['chunk_id'] for r in q['global_rank']]
    assert len(pool) == len(set(pool)) and set(pool) == set(ce_scores)
    tie = {c: i for i, c in enumerate(pool)}
    ce = sorted(pool, key=lambda c: (-ce_scores[c], tie[c]))
    cr = {c: i + 1 for i, c in enumerate(ce)}
    gr = {c: i + 1 for i, c in enumerate(pool)}
    hybrid = sorted(pool, key=lambda c: (-(1 / (10 + cr[c]) + 1 / (10 + gr[c])), tie[c]))
    wanted = {MONTHS.index(x.capitalize()) + 1 for x in MONTH_RE.findall(q['question'])}
    if wanted:
        hybrid.sort(key=lambda c: -int(dates.get(c) in wanted))
    base = count([])
    rowcost = {c: [token(helper.csv_text([[i, texts[c]]])) for i in (0, 10)] for c in pool}
    methods = {}
    for name, order in [('Original', q['original_ids']), ('TinyBERT', ce), ('Hybrid', hybrid)]:
        selected = []; skipped = []; used = base
        if name == 'Original':
            selected = list(order)
        else:
            for cid in order:
                if len(selected) >= 30:
                    break
                estimate = used + rowcost[cid][int(len(selected) >= 10)]
                if estimate > budget + 64:
                    skipped.append(cid); continue
                if estimate > budget - 64:
                    exact = count(selected + [cid])
                    if exact > budget:
                        skipped.append(cid); continue
                    used = exact
                else:
                    used = estimate
                selected.append(cid)
        nt = count(selected)
        assert nt <= budget and len(selected) <= 30
        ctx = render(helper, q['prefix'], selected, texts)
        methods[name] = dict(context=ctx, selected_chunk_ids=selected, prompt_tokens=nt,
            context_sha256=hashlib.sha256(ctx.encode()).hexdigest(), skipped_chunk_ids=skipped)
    return methods

def prepare(run: Path, limit: int | None = None, cache_only: bool = False) -> dict:
    run = Path(run).resolve()
    queries = read(run / 'queries.json')
    if isinstance(queries, dict):
        queries = list(queries.values())
    if limit is not None:
        queries = queries[:limit]
    if len({str(q['id']) for q in queries}) != len(queries):
        raise ValueError('Duplicate query IDs')
    helper, native, h1, mechanism = dependencies()
    encoder = helper.init_tokens()
    chunks = read(CACHE / 'kv_store_text_chunks.json')
    texts = {c: r['content'] for c, r in chunks.items()}
    # Source timestamp, not inferred event timestamp. Missing Time never matches.
    docs = read(CACHE / 'kv_store_full_docs.json')
    docmonths = {}
    for d, row in docs.items():
        found = re.search(r'Time:\s*\d{4}(\d{2})\d{2}', row['content'])
        docmonths[d] = int(found.group(1)) if found else None
    dates = {c: docmonths.get(row['full_doc_id']) for c, row in chunks.items()}
    oldranks = read(MECH / 'rankings.json')
    tracked = [CACHE / 'graph_chunk_entity_relation.graphml', CACHE / 'kv_store_text_chunks.json', CACHE / 'kv_store_full_docs.json',
        ROOT / 'minirag/operate.py', ROOT / 'minirag/utils.py', ROOT / 'minirag/kg/networkx_impl.py', Path(__file__)]
    tracked += [CACHE / f'vdb_{name}.json' for name in ('entities_name', 'relationships', 'chunks')]
    fingerprints = {str(p.relative_to(ROOT)): sha(p) for p in tracked}
    models = LocalModels(); graph = None; env = None; info = None
    complete = []; pending = []; errors = []
    for public in queries:
        qid = str(public['id']); out = run / 'contexts' / f'{qid}.json'
        if out.exists():
            previous = read(out)
            assert previous['question'] == public['question'] and previous['input_fingerprints'] == fingerprints, 'Stale context checkpoint; use a new run directory'
            complete.append(qid); continue
        oldpath = H3 / 'inputs' / f'{qid}.json'
        if cache_only and not oldpath.exists():
            pending.append(qid); continue
        provenance = {}; fallback = None
        if oldpath.exists():
            q = read(oldpath)
            assert q['question'] == public['question'], 'Cached question mismatch'
            scores = oldranks[qid]['tinybert']
            provenance = dict(source='frozen_66_H3_and_mechanism', h3_input_sha256=sha(oldpath), rankings_sha256=sha(MECH / 'rankings.json'))
        else:
            parsepath = run / 'parsing' / f'{qid}.json'
            if not parsepath.exists():
                pending.append(qid); continue
            parsed = read(parsepath)
            if parsed.get('question', public['question']) != public['question']:
                raise ValueError(f'Parser question mismatch: {qid}')
            if parsed.get('status') not in (None, 'returned', 'ok', 'success'):
                pending.append(qid); continue
            if isinstance(parsed.get('parsed'), dict):
                parsed = parsed['parsed']
            cp = run / 'candidates' / f'{qid}.json'
            if cp.exists():
                candidate = read(cp)
                assert candidate['question'] == public['question']
                assert candidate.get('parser_receipt_sha256') == sha(parsepath), 'Parser changed since candidates were computed'
            else:
                candidate = models.candidates(public, parsed)
                candidate['parser_receipt_sha256'] = sha(parsepath)
                atomic(cp, candidate)
            qp = run / 'retrieval_inputs' / f'{qid}.json'
            if qp.exists():
                q = read(qp); fallback = q.get('fallback')
                assert q['candidate_sha256'] == sha(cp)
            else:
                if graph is None:
                    graph = native.gload(); env = native.runtime()
                    split = env['split_string_by_multi_markers']
                    info = {n: (split(d.get('source_id', ''), ['<SEP>']), split(d.get('description', ''), ['<SEP>'])) for n, d in graph.nodes(data=True)}
                trace = None
                if not candidate['entities_from_query']:
                    fallback = 'no_query_entities'
                elif not candidate['relationship_results']:
                    fallback = 'no_relationship_matches'
                elif not any(candidate['entity_results'].values()):
                    fallback = 'no_entity_matches'
                else:
                    trace = asyncio.run(native.retrieve(candidate, graph, env, chunks))
                    if trace['final_context'] is None:
                        fallback = 'native_mini_context_none'
                if fallback:
                    ids = [r['id'] for r in candidate['chunk_results']]
                    if not ids:
                        fallback = 'no_chunk_candidates_empty_context'
                    q = dict(query_id=qid, question=public['question'], prefix='\n-----Entities-----\n```csv\nentity,score,description\n```\n',
                        original_ids=ids, global_rank=[dict(chunk_id=c, score=float(len(ids)-i)) for i,c in enumerate(ids)], anchors={})
                    ctx = render(helper, q['prefix'], ids, texts)
                    token = lambda s: len(encoder.encode(s, disallowed_special=()))
                    q['original_prompt_tokens'] = token(helper.prompt_template().format(context_data=ctx, response_type='Multiple Paragraphs')) + token(public['question'])
                else:
                    mapping = h1.inspect_mapping(trace, graph, info, env)
                    anchors = {n: dict(score=r['Score'], counter=mapping['counters'][n]) for n, r in trace['anchor_chunks'].items()}
                    rq = dict(anchors=anchors)
                    global_rank = mechanism.native_rank(rq, candidate, None, mechanism.functions())
                    assert set(r['chunk_id'] for r in global_rank) == mapping['effective']
                    prefix = trace['final_context'].split('-----Sources-----')[0]
                    q = dict(query_id=qid, question=public['question'], prefix=prefix, original_ids=trace['selected_chunk_ids'], global_rank=global_rank, anchors=anchors)
                    assert render(helper, prefix, q['original_ids'], texts) == trace['final_context']
                    token = lambda s: len(encoder.encode(s, disallowed_special=()))
                    q['original_prompt_tokens'] = token(helper.prompt_template().format(context_data=trace['final_context'], response_type='Multiple Paragraphs')) + token(public['question'])
                q.update(candidate_sha256=sha(cp), fallback=fallback)
                atomic(qp, q)
            cep = run / 'ce_scores' / f'{qid}.json'
            pool = [r['chunk_id'] for r in q['global_rank']]
            if cep.exists():
                scored = read(cep)
                assert scored['retrieval_input_sha256'] == sha(qp)
                scores = scored['scores']
            else:
                scores = models.cross_scores(public['question'], pool, texts)
                atomic(cep, dict(scores=scores, retrieval_input_sha256=sha(qp), weights_sha256=models.ce_weights_sha256))
            provenance = dict(source='local_BGE_native_AST_CE', parser_receipt_sha256=sha(parsepath), candidate_sha256=sha(cp), retrieval_input_sha256=sha(qp), ce_scores_sha256=sha(cep))
        methods = freeze_methods(q, scores, texts, dates, helper, encoder)
        # Old 66 must reproduce the exact frozen deployment selectors, not merely metrics.
        if oldpath.exists():
            oldsel = ROOT / 'experiments/local_hybrid_audit_20261020/selections.json'
            if oldsel.exists():
                if not hasattr(prepare, '_old_selection_index'):
                    prepare._old_selection_index = {(str(r['qid']), r['method']): r['selected_chunk_ids'] for r in read(oldsel) if r['method'] in ('TinyBERT', 'RRF_month_k10_l1')}
                for arm, oldname in [('TinyBERT', 'TinyBERT'), ('Hybrid', 'RRF_month_k10_l1')]:
                    assert methods[arm]['selected_chunk_ids'] == prepare._old_selection_index[(qid, oldname)], f'Legacy selector replay mismatch {qid} {arm}'
        record = dict(query_id=qid, question=public['question'], type=public.get('type'), budget=q['original_prompt_tokens'],
            methods=methods, provenance=provenance, fallback=fallback, source_dates_missing=sum(dates.get(c) is None for c in scores),
            input_fingerprints=fingerprints, policy=dict(rrf_k=10, rrf_lambda=1, max_chunks=30, explicit_source_month_prior=True))
        atomic(out, record); complete.append(qid)
        print(f'context {qid} pool={len(scores)} fallback={fallback}', flush=True)
    summary = dict(requested=len(queries), completed=len(complete), completed_ids=complete, pending_ids=pending,
        errors=errors, cache_only=cache_only, limit=limit, full_dataset_complete=(limit is None and not cache_only and len(queries)==637 and not pending and len(complete)==637))
    atomic(run / 'retrieval_status.json', summary)
    return summary
