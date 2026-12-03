"""Offline, development-only source-coordinate evidence evaluation.

This module never invokes a model. Gold annotations are read only after retrieval
has produced its sealed artifacts. Coverage is a literal diagnostic, not a proof
of semantic entailment or answer correctness.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
STAGES = ('bm25_top100', 'dense_top100', 'union', 'rrf_top100',
          'reranked100', 'selected', 'serialized')
CHAIN = ('union', 'rrf_top100', 'reranked100', 'selected', 'serialized')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)


def merge_intervals(intervals, body):
    """Merge overlaps, adjacency, or *only whitespace* source gaps."""
    result = []
    for start, end in sorted(intervals):
        if not 0 <= start <= end <= len(body):
            raise ValueError(f'Invalid source interval {(start, end)}')
        if start == end:
            continue
        if result and (start <= result[-1][1] or
                       body[result[-1][1]:start].isspace()):
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def span_covered(span, intervals, body):
    start, end = span
    if not 0 <= start < end <= len(body):
        raise ValueError(f'Invalid fact interval {span}')
    return any(a <= start and end <= b for a, b in merge_intervals(intervals, body))


def fact_covered(evidence, intervals_by_doc, bodies):
    """Any complete occurrence suffices; partial different occurrences cannot join."""
    did = evidence.get('doc_id')
    spans = evidence.get('spans') or []
    if not spans or did not in bodies:
        return False
    return any(span_covered(span, intervals_by_doc.get(did, []), bodies[did])
               for span in spans)


def intervals_for(ids, chunks):
    by_doc = defaultdict(list)
    for cid in ids:
        chunk = chunks[cid]
        by_doc[chunk['doc_id']].append([chunk['start'], chunk['end']])
    return by_doc


def normalized_space(text):
    return ''.join(text.split())


def first_loss(mapped, hits):
    if not mapped:
        return 'unmapped_annotation'
    names = {'union': 'initial_candidate_absence', 'rrf_top100': 'rrf_top100_truncation',
             'reranked100': 'reranking_pool_loss', 'selected': 'budget_selection',
             'serialized': 'serialization'}
    for stage in CHAIN:
        if not hits[stage]:
            return names[stage]
    return 'retained'


def analyze_question(evaluation, trace, chunks, bodies):
    evidence = evaluation['evidence']
    is_null = evaluation['question_type'] == 'null_query'
    if is_null and evidence:
        raise ValueError('Null annotation unexpectedly has evidence')
    if not is_null and not evidence:
        raise ValueError('Non-null annotation has no evidence')
    gold_docs = sorted({e['doc_id'] for e in evidence if e.get('doc_id')})
    mapped = [bool(e.get('spans')) and e.get('doc_id') in bodies for e in evidence]
    intervals = {s: intervals_for(trace['stages'][s], chunks) for s in STAGES}
    stages = {}
    facts = []
    for i, e in enumerate(evidence):
        hits = {s: fact_covered(e, intervals[s], bodies) for s in STAGES}
        facts.append(dict(evidence_index=i, doc_id=e.get('doc_id'), fact=e['fact'],
                          spans=e.get('spans', []), match_mode=e.get('match_mode'),
                          mapped=mapped[i], stage_hits=hits,
                          first_loss=first_loss(mapped[i], hits)))
    mapped_n = sum(mapped)
    fully_mapped = bool(evidence) and mapped_n == len(evidence)
    for s in STAGES:
        hit_docs = sorted(set(gold_docs) & set(intervals[s]))
        hit_facts = sum(f['stage_hits'][s] for f in facts)
        stages[s] = dict(
            doc_hits=len(hit_docs), gold_docs=len(gold_docs),
            doc_recall=len(hit_docs) / len(gold_docs) if gold_docs else None,
            doc_complete=len(hit_docs) == len(gold_docs) if gold_docs else None,
            fact_hits=hit_facts, mapped_facts=mapped_n, annotated_facts=len(evidence),
            mapped_fact_recall=hit_facts / mapped_n if mapped_n else None,
            all_annotated_facts_complete=(hit_facts == len(evidence)) if fully_mapped else None,
            all_mapped_facts_complete=(hit_facts == mapped_n) if mapped_n else None,
        )
    # Reranker truncation is model visibility, not removal from retained candidates.
    ce_intervals = defaultdict(list)
    for cid, visible_text_end in trace.get('ce_visible_text_end', {}).items():
        chunk = chunks[cid]
        body_offset = len(chunk['text']) - len(chunk['body'])
        body_length_seen = max(0, min(len(chunk['body']), visible_text_end - body_offset))
        if body_length_seen:
            ce_intervals[chunk['doc_id']].append([chunk['start'], chunk['start'] + body_length_seen])
    ce_lost_fact_indices = [i for i, e in enumerate(evidence)
                           if facts[i]['stage_hits']['rrf_top100']
                           and not fact_covered(e, ce_intervals, bodies)]
    return dict(qid=str(evaluation['qid']), question_type=evaluation['question_type'],
                null=is_null, annotated_facts=len(evidence), mapped_facts=mapped_n,
                fully_mapped=fully_mapped, gold_doc_ids=gold_docs, stages=stages, facts=facts,
                eligible_rrf_to_final=fully_mapped and stages['rrf_top100']['all_annotated_facts_complete']
                and not stages['serialized']['all_annotated_facts_complete'],
                eligible_union_to_final=fully_mapped and stages['union']['all_annotated_facts_complete']
                and not stages['serialized']['all_annotated_facts_complete'],
                context_tokens=trace['context_tokens'], selected_chunks=len(trace['stages']['selected']),
                ce_truncated_chunk_count=len(trace.get('ce_truncated_ids', [])),
                candidate_facts_not_fully_visible_to_ce=ce_lost_fact_indices)


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def aggregate(rows):
    answerable = [r for r in rows if not r['null']]
    fully_mapped = [r for r in answerable if r['fully_mapped']]
    partial_mapping = [r for r in answerable if r['mapped_facts'] and not r['fully_mapped']]
    stages = {}
    for s in STAGES:
        vals = [r['stages'][s] for r in answerable]
        fact_denom = sum(r['mapped_facts'] for r in answerable)
        doc_denom = sum(v['gold_docs'] for v in vals)
        fact_hits = sum(v['fact_hits'] for v in vals)
        doc_hits = sum(v['doc_hits'] for v in vals)
        complete_n = sum(r['stages'][s]['all_annotated_facts_complete'] for r in fully_mapped)
        stages[s] = dict(
            doc_macro_recall=mean(v['doc_recall'] for v in vals), doc_hits=doc_hits,
            gold_doc_references=doc_denom, doc_micro_recall=doc_hits/doc_denom if doc_denom else None,
            doc_complete_questions=sum(bool(v['doc_complete']) for v in vals),
            doc_complete_denominator=sum(v['doc_complete'] is not None for v in vals),
            mapped_fact_macro_recall=mean(v['mapped_fact_recall'] for v in vals),
            mapped_fact_macro_denominator=sum(v['mapped_fact_recall'] is not None for v in vals),
            mapped_fact_hits=fact_hits, mapped_fact_references=fact_denom,
            mapped_fact_micro_recall=fact_hits/fact_denom if fact_denom else None,
            all_annotated_facts_complete_questions=complete_n,
            all_annotated_facts_complete_denominator=len(fully_mapped),
            all_annotated_facts_complete_rate=complete_n/len(fully_mapped) if fully_mapped else None,
            verified_complete_lower_bound_all_nonnull=complete_n/len(answerable) if answerable else None,
        )
    eligible = [r['qid'] for r in rows if r['eligible_rrf_to_final']]
    union_eligible = [r['qid'] for r in rows if r['eligible_union_to_final']]
    eligible_fraction = len(eligible)/len(fully_mapped) if fully_mapped else 0.0
    final_missed = [f for r in answerable for f in r['facts']
                    if f['mapped'] and not f['stage_hits']['serialized']]
    return dict(questions=len(rows), null_questions=sum(r['null'] for r in rows),
                nonnull_questions=len(answerable), fully_mapped_nonnull_questions=len(fully_mapped),
                partially_mapped_nonnull_questions=len(partial_mapping),
                unmapped_nonnull_questions=sum(r['mapped_facts']==0 for r in answerable),
                annotated_fact_references=sum(r['annotated_facts'] for r in answerable),
                mapped_fact_references=sum(r['mapped_facts'] for r in answerable),
                stage_metrics=stages,
                first_loss_all_facts=dict(Counter(f['first_loss'] for r in answerable for f in r['facts'])),
                final_missing_mapped_facts_by_first_loss=dict(Counter(f['first_loss'] for f in final_missed)),
                eligibility=dict(definition='all annotated facts mappable and present in RRF Top100, but final context incomplete',
                                 qids=eligible, count=len(eligible), denominator=len(fully_mapped),
                                 fraction=eligible_fraction, minimum_count=30, minimum_fraction=0.10,
                                 proceed_to_E2=len(eligible)>=30 and eligible_fraction>=0.10,
                                 union_complete_final_incomplete_qids=union_eligible),
                ce_visibility=dict(queries_with_truncated_chunks=sum(r['ce_truncated_chunk_count']>0 for r in rows),
                    truncated_query_chunk_pairs=sum(r['ce_truncated_chunk_count'] for r in rows),
                    candidate_fact_references_not_fully_visible=sum(len(r['candidate_facts_not_fully_visible_to_ce']) for r in rows)),
                context_tokens=dict(mean=mean(r['context_tokens'] for r in rows),
                                    maximum=max((r['context_tokens'] for r in rows),default=0)))


def verify_trace(trace, chunks, question, encoder, budget):
    assert str(trace['qid']) == str(question['qid'])
    assert trace['question'] == question['question']
    assert set(trace['stages']) == set(STAGES)
    for stage, ids in trace['stages'].items():
        assert len(ids) == len(set(ids)), f'Duplicates in {stage}'
        assert set(ids) <= set(chunks), f'Unknown chunks in {stage}'
    s = trace['stages']
    assert set(s['union']) == set(s['bm25_top100']) | set(s['dense_top100'])
    assert set(s['rrf_top100']) <= set(s['union'])
    assert set(s['reranked100']) == set(s['rrf_top100'])
    assert set(s['selected']) <= set(s['reranked100'])
    assert s['serialized'] == s['selected']
    rendered = '\n\n'.join(f"[Source {cid}]\n" + chunks[cid]['text'] for cid in s['selected'])
    assert trace['context'] == rendered, 'Serialization did not preserve selected sources'
    assert hashlib.sha256(rendered.encode()).hexdigest() == trace['context_sha256']
    tokens = len(encoder.encode(rendered, disallowed_special=()))
    assert tokens == trace['context_tokens'] <= trace['budget'] == budget
    assert [r['id'] for r in trace['packing_trials']] == s['reranked100']
    assert [r['id'] for r in trace['packing_trials'] if r['accepted']] == s['selected']
    packed = []
    for trial in trace['packing_trials']:
        candidate = '\n\n'.join(f"[Source {cid}]\n" + chunks[cid]['text'] for cid in packed+[trial['id']])
        count = len(encoder.encode(candidate, disallowed_special=()))
        assert count == trial['tokens_if_added']
        assert trial['accepted'] == (count <= budget)
        if trial['accepted']:
            packed.append(trial['id'])


def load_and_verify(run):
    import tiktoken
    manifest = read(run/'retrieval_manifest.json')
    seal = read(run/'retrieval_seal.json')
    assert sha(run/'retrieval_manifest.json') == seal['manifest_sha256']
    assert sha(run/'chunks.json') == manifest['chunks_sha256']
    assert sha(BASE/'retrieve.py') == manifest['code_sha256']
    for path, digest in manifest['source_hashes'].items():
        assert sha(ROOT/path) == digest
    assert sha(run/'data/dev_queries.json') == seal['queries_sha256']
    assert sha(run/'query_vectors.npy') == seal['query_vectors_sha256']
    query_seal = read(run/'query_input_seal.json')
    assert query_seal['dev_queries_sha256'] == seal['queries_sha256']
    embedding_seal = read(run/'embedding_seal.json')
    assert embedding_seal['chunks_sha256'] == manifest['chunks_sha256']
    assert sha(run/'chunk_vectors.npy') == embedding_seal['vectors_sha256']
    queries = read(run/'data/dev_queries.json')
    assert all(set(q)=={'qid','question'} for q in queries)
    qids = [str(q['qid']) for q in queries]
    assert len(qids)==len(set(qids))
    split = read(run/'data/split_manifest.json')
    assert set(qids) == set(map(str,split['dev_ids']))
    assert not set(qids) & set(map(str,split['test_ids']))
    assert set(seal['trace_hashes']) == set(qids)
    corpus = read(ROOT/'dataset/MultiHop-RAG/raw/corpus.json')
    by_url = {d['url']:d for d in corpus}
    docmap = read(ROOT/'dataset/MultiHop-RAG/document_manifest.json')
    documents = {d['id']:by_url[d['url']] for d in docmap}
    bodies = {did:d['body'] for did,d in documents.items()}
    chunk_list = read(run/'chunks.json')
    chunks = {c['id']:c for c in chunk_list}
    assert len(chunks)==len(chunk_list)
    for c in chunk_list:
        body = bodies[c['doc_id']]; doc = documents[c['doc_id']]
        assert 0 <= c['start'] < c['end'] <= len(body)
        assert c['body'] == body[c['start']:c['end']]
        expected=(f"Title: {doc['title']}\nSource: {doc['source']}\nPublished: {doc['published_at']}\n"
                  f"URL: {doc['url']}\nBody:\n"+c['body'])
        assert c['text']==expected
    evaluations = read(run/'data/dev_evaluation.json')
    assert {str(e['qid']) for e in evaluations} == set(qids)
    assert len(evaluations) == len(qids)
    for ev in evaluations:
        for fact in ev['evidence']:
            for start,end in fact.get('spans',[]):
                body=bodies[fact['doc_id']]
                assert 0<=start<end<=len(body)
                assert normalized_space(body[start:end]) == normalized_space(fact['fact'])
    encoder=tiktoken.get_encoding(manifest['config']['budget_tokenizer'])
    traces={}
    for q in queries:
        qid=str(q['qid']); path=run/'traces'/f'{qid}.json'
        assert sha(path)==seal['trace_hashes'][qid]
        trace=read(path)
        verify_trace(trace,chunks,q,encoder,manifest['config']['evidence_budget'])
        traces[qid]=trace
    return evaluations,traces,chunks,bodies


def report(summary):
    def pct(v): return '—' if v is None else f'{100*v:.2f}%'
    lines=['# MultiHop-RAG 开发集证据流失诊断', '',
           '## Material Passport', '',
           '- 状态：离线回执与原文坐标核验；不含答案生成或ACC。',
           '- 只评价冻结开发集；未评价测试集。', '',
           f"共 {summary['questions']} 题，其中非Null {summary['nonnull_questions']}、Null {summary['null_questions']}；"
           f"全部事实可映射的非Null题 {summary['fully_mapped_nonnull_questions']}。",
           f"标注事实引用 {summary['annotated_fact_references']} 次，可映射 {summary['mapped_fact_references']} 次。", '',
           '| 阶段 | 文档宏召回 | 可映射事实宏召回 | 全部事实完整题/可评价题 |',
           '| --- | ---: | ---: | ---: |']
    for stage in STAGES:
        m=summary['stage_metrics'][stage]
        lines.append(f"| {stage} | {pct(m['doc_macro_recall'])} | {pct(m['mapped_fact_macro_recall'])} | "
                     f"{m['all_annotated_facts_complete_questions']}/{m['all_annotated_facts_complete_denominator']} |")
    gate=summary['eligibility']
    lines += ['', f"RRF候选全部事实完整、最终上下文不完整：{gate['count']}/{gate['denominator']}（{pct(gate['fraction'])}）。",
              f"预先约定的E2进入门槛（至少30题且至少10%）：{'达到' if gate['proceed_to_E2'] else '未达到'}。",
              '这是工程继续条件，不是统计显著性或答案改善证据。', '',
              '最终缺失可映射事实按首次丢失环节：', '',
              '| 环节 | 事实引用数 |', '| --- | ---: |']
    for name,count in summary['final_missing_mapped_facts_by_first_loss'].items():
        lines.append(f'| {name} | {count} |')
    ce=summary['ce_visibility']
    lines += ['', '## 口径与验证', '',
              '- 文档命中不等于事实命中；事实需要原文坐标连续覆盖，只有纯空白间隙可合并。多个不同出现位置的半句不能拼成完整命中。',
              '- 未映射标注不算成功，也不直接当作检索错误。完整题率只在全部事实可映射题上计算；summary.json另给全非Null分母的已验证完整比例下界。',
              '- Null没有Gold事实，其事实召回为null，不记作100%。此轮没有拒答正确率。',
              '- BM25与dense为平行分支；首次丢失归因从两者并集开始。重排保留完整Top100，本身不删候选，后续预算选择才会删块。',
              f"- TinyBERT输入截断涉及 {ce['queries_with_truncated_chunks']} 题、{ce['truncated_query_chunk_pairs']} 个题×块；"
              f"RRF中存在但未完整暴露给重排器的标注事实引用 {ce['candidate_fact_references_not_fully_visible']} 次。它不等于最终上下文删证据。",
              '- 核验了检索seal、源文件哈希、分区、原文区间、逐次预算试装、序列化文本和6000-token上限。',
              '- Literal事实覆盖不认证推理充分性；本轮不能报告ACC，也不能证明图结构优于文本。', '',
              '逐题证据及首次丢失位置见 per_query_evidence.json；计数与分母见 summary.json。', '']
    return '\n'.join(lines)


def main(run):
    evaluations,traces,chunks,bodies=load_and_verify(run)
    rows=[analyze_question(e,traces[str(e['qid'])],chunks,bodies) for e in evaluations]
    summary=aggregate(rows)
    summary['by_type']={kind:aggregate([r for r in rows if r['question_type']==kind])
                        for kind in sorted({r['question_type'] for r in rows})}
    summary['verification']=dict(retrieval_seal_sha256=sha(run/'retrieval_seal.json'),
        split_sha256=sha(run/'data/split_manifest.json'),dev_evaluation_sha256=sha(run/'data/dev_evaluation.json'),
        evaluator_sha256=sha(__file__),test_evaluations=0,generation_requests=0)
    out=run/'analysis'; write(out/'per_query_evidence.json',rows); write(out/'summary.json',summary)
    (out/'REPORT.md').write_text(report(summary),encoding='utf-8')
    print(json.dumps(dict(questions=summary['questions'],eligibility=summary['eligibility'],
                          output=str(out)),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--run',type=Path,default=BASE/'runs/v1')
    main(parser.parse_args().run)
