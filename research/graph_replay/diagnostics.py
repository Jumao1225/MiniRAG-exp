"""Reproducible dataset-first case packets. Gold is for human review only."""
from collections import defaultdict
import csv
import io
from pathlib import Path
import random
import re
import shutil

from core import ROOT, canonical, digest, load_run, prepare, read_json, records, run_path, write_json
from evidence import load_queries, normalize_timestamp

DIAGNOSTICS = Path(__file__).parent/'diagnostics'


def corpus(dataset):
    if dataset == 'LiHua-World':
        return [{'id': str(p.relative_to(ROOT)).replace('\\', '/'), 'text': p.read_text(encoding='utf-8-sig')}
                for p in sorted((ROOT/'dataset/LiHua-World/data/LiHua-World').rglob('*.txt'))]
    if dataset == 'MultiHop-RAG':
        output = []
        for row in read_json(ROOT/'dataset/MultiHop-RAG/raw/corpus.json'):
            header = '\n'.join(f'{k}: {row.get(k) or ""}' for k in ['title','author','source','published_at','category','url'])
            output.append({'id': row['url'], 'text': header+'\n\n'+row['body']})
        return output
    raise ValueError('Choose LiHua-World or MultiHop-RAG.')


def write_csv(path, fields, rows):
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(out.getvalue(), encoding='utf-8-sig')


def prepare_diagnostics(name, per_dataset=15, seed=42):
    if per_dataset < 3:
        raise ValueError('Use at least 3 questions per dataset.')
    # Same path validation as experiment runs, separate diagnostic namespace.
    validated = run_path(name)
    target = DIAGNOSTICS/validated.name
    if target.exists():
        raise FileExistsError('Diagnostic packet already exists; choose a new name.')
    rng = random.Random(seed)
    cases, public, rows, stats = [], [], [], {}
    for dataset in ['LiHua-World','MultiHop-RAG']:
        qs = load_queries(ROOT/f'dataset/{dataset}/qa/prepared_queries.json')
        docs = corpus(dataset)
        if dataset == 'LiHua-World':
            pool = [q for q in qs if q['type']=='Multi' and q['id'] not in {'2','11'}]
            strata = {'temporal_lexical': [q for q in pool if re.search(r'\b(before|after)\b', q['question'], re.I)],
                      'other_multi': [q for q in pool if not re.search(r'\b(before|after)\b', q['question'], re.I)]}
            by_time = {normalize_timestamp(stamp): doc for doc in docs for stamp in re.findall(r'Time:\s*(\d{8}_\d{2}:?\d{2})', doc['text'])}
        else:
            strata = {kind: [q for q in qs if q['type']==kind] for kind in ['inference_query','comparison_query','temporal_query']}
            by_url = {doc['id']: doc for doc in docs}
        selected = []
        for index, (kind, pool) in enumerate(strata.items()):
            size = per_dataset//len(strata)+(index < per_dataset%len(strata))
            if size > len(pool):
                raise ValueError('Too many requested cases for a sampling stratum.')
            selected.extend((kind, q) for q in rng.sample(sorted(pool, key=lambda q:q['id']), size))
        for stratum, q in selected:
            if dataset == 'LiHua-World':
                refs = [normalize_timestamp(x.strip()) for x in q['evidence'].split('<and>')]
                sources = [by_time[x] for x in refs if x in by_time]
                unmapped = [x for x in refs if x not in by_time]
            else:
                refs = [e['url'] for e in q['evidence']]
                sources = [by_url[x] for x in refs if x in by_url]
                unmapped = [x for x in refs if x not in by_url]
            cid = dataset+'-'+q['id']
            public.append({'id': cid, 'dataset': dataset, 'question': q['question']})
            cases.append({'case_id': cid, 'dataset': dataset, 'stratum': stratum, 'query': q,
                          'sources': sources, 'unmapped_evidence': unmapped})
            rows.append({'case_id': cid, 'dataset': dataset, 'query_id': q['id'], 'question': q['question'],
                         'task_kind': '', 'annotation_status': 'pending', 'label_issue': '', 'notes': ''})
        stats[dataset] = {'documents': len(docs), 'questions': len(qs), 'sampled': len(selected),
                          'corpus_sha256': digest(canonical(docs)), 'queries_sha256': digest(canonical(qs))}
    target.mkdir(parents=True)
    write_json(target/'cases_for_review.json', cases)
    write_json(target/'questions.json', public)
    write_json(target/'manifest.json', {'seed': seed, 'per_dataset': per_dataset, 'datasets': stats,
        'known_exclusions': {'LiHua-World': {'2': 'Initiator/acceptor mismatch in September evidence.', '11': 'Question date and cited evidence disagree.'}},
        'scope': 'Exploratory stratified diagnostic sample, not an unbiased benchmark or a construction corpus. Gold documents appear only in human review packets.'})
    write_csv(target/'case_review.csv', list(rows[0]), rows)
    (target/'README.md').write_text('''# 诊断案例标注

cases_for_review.json 包含金标、全部证据原文与映射问题，只供人工审计。
case_review.csv 的 task_kind 可填 link_same_event / distinguish_events /
joint_retrieval / other；annotation_status 可填 reviewed；label_issue 记录错标。
这些类别描述问题需求，不是事件对的同一性标签。事件对另用 export-context-pairs 导出。
抽样为探索性诊断；请勿把只含金标文档的案例包作为正式 RAG 检索库。
''', encoding='utf-8')
    return {'directory': str(target), 'cases': len(cases), 'scope': 'human diagnostic review; no model calls'}


def fork_completed(source_name, name):
    source, manifest, chunks = load_run(source_name)
    if (source/'capture.lock').exists():
        raise ValueError('Source capture is still running; fork only after it exits.')
    packs, _ = records(source, manifest, chunks)
    target = run_path(name)
    target.mkdir(parents=True, exist_ok=False)
    for filename in ['manifest.json','chunks.json','queries.json','evaluation_queries.json','query_manifest.json']:
        if (source/filename).exists():
            shutil.copyfile(source/filename, target/filename)
    shutil.copytree(source/'source', target/'source')
    (target/'extractions').mkdir()
    for cid in packs:
        shutil.copyfile(source/'extractions'/f'{cid}.json', target/'extractions'/f'{cid}.json')
    write_json(target/'fork_manifest.json', {'source_run': source_name, 'source_path': str(source),
        'manifest_sha256': manifest['manifest_sha256'],
        'pack_sha256': {cid: p['pack_sha256'] for cid,p in packs.items()},
        'note': 'Independent copy of completed common tape only. Historical HTTP provenance remains in source run. No events/candidates/comparison outputs copied.'})
    return {'run_directory': str(target), 'reused_chunks': len(packs)}


def prepare_corpus(name, dataset, model, tokenizer='gpt-4o-mini', chunk_size=1200, overlap=100):
    if chunk_size < 10 or not 0 <= overlap < chunk_size:
        raise ValueError('Require chunk_size >=10 and 0 <= overlap < chunk_size.')
    import tiktoken
    encoder = tiktoken.encoding_for_model(tokenizer)
    chunks = {}
    docs = corpus(dataset)
    for doc in docs:
        tokens = encoder.encode(doc['text'])
        doc_id = 'doc-'+digest(canonical([dataset,doc['id'],doc['text']]))
        metadata = {'document_id': doc['id'],
                    'message_timestamps': re.findall(r'^Time:\s*(.*)$', doc['text'], re.M),
                    'published_at': next(iter(re.findall(r'^published_at:\s*(.*)$', doc['text'], re.M)), None)}
        for index, start in enumerate(range(0, len(tokens), chunk_size-overlap)):
            content = encoder.decode(tokens[start:start+chunk_size])
            cid = 'chunk-'+digest(canonical([doc_id,index,content]))
            chunks[cid] = {'content': content, 'full_doc_id': doc_id, 'chunk_order_index': index,
                           'tokens': min(chunk_size,len(tokens)-start), 'context_metadata': metadata}
    run = prepare(name, chunks, dataset, model, gleaning=1, input_label='Full raw corpus; no questions, answers, or gold evidence used in chunking.')
    write_json(run/'corpus_settings.json', {'dataset': dataset, 'documents': len(docs),
        'tokenizer': tokenizer, 'chunk_size': chunk_size, 'overlap': overlap,
        'corpus_sha256': digest(canonical(docs)), 'scope': 'Controlled common tokenization, not a byte-for-byte historical index reproduction.'})
    return {'run_directory': str(run), 'documents': len(docs), 'chunks': len(chunks), 'base_extraction_calls': len(chunks)*2}
