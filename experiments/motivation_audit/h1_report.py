"""Summarize completed H1 traces only; fail closed on incomplete coverage."""
import csv
import json
from pathlib import Path
import h1_counterfactual as h
import run_audit as a


def main():
    expected = {(q['id'], arm) for q in a.qpublic()
                for arm in ['edge-002', 'edge-040', 'edge-050', 'all_three']}
    unique_records = {}
    for path in sorted(h.OUT.glob('part_*.json')):
        for row in a.read(path):
            key = (row['query_id'], row['arm'])
            if key in unique_records:
                assert unique_records[key] == row, f'Conflicting rerun for {key}'
            unique_records[key] = row
    records = list(unique_records.values())
    assert len(records) == len(expected) == 264
    assert {(r['query_id'], r['arm']) for r in records} == expected
    verification = [a.read(p) for p in sorted(h.OUT.glob('verification_*.json'))]
    assert sum(v['records'] for v in verification) >= 264
    assert all(v['inputs_unchanged'] and v['baseline_exact_match'] for v in verification)
    assert all(v['input_hashes'] == a.fingerprint() for v in verification)
    accelerators = a.read(h.OUT/'accelerator_validation.json')
    assert accelerators['native_pilot_arms_verified'] == 5
    assert accelerators['full_pipeline_native_pilot_parity'] == 5
    chunks = a.read(a.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    questions = a.read(a.ROOT/'dataset/LiHua-World/qa/query_set.json')
    trace_files = set()
    baseline_verified = set()
    for row in records:
        qid, arm = row['query_id'], row['arm']
        baseline_path = h.OUT/'traces/baseline'/f'{qid}.json.gz'
        intervention_path = h.OUT/'traces'/arm/f'{qid}.json.gz'
        baseline, intervention = h.load_trace(baseline_path), h.load_trace(intervention_path)
        if qid not in baseline_verified:
            historical = h.load_trace(a.OUT/'traces/clean'/f'{qid}.json.gz')
            assert all(baseline[k] == historical[k] for k in ['scored_paths','pairs_append','last_paths',
                'anchor_chunks','selected_chunk_ids','final_context']), qid
            baseline_verified.add(qid)
        trace_files.update([baseline_path, intervention_path])
        assert row['baseline'] == a.score(questions[qid], baseline, chunks)
        assert row['intervention'] == a.score(questions[qid], intervention, chunks)
        assert row['recall_delta'] == row['intervention']['recall']-row['baseline']['recall']
        for flag, field in [('paths_changed','scored_paths'),('last_paths_changed','last_paths'),
                            ('context_changed','final_context'),('selected_order_changed','selected_chunk_ids')]:
            assert row[flag] == (baseline[field] != intervention[field])
        before_ids, after_ids = set(baseline['selected_chunk_ids']), set(intervention['selected_chunk_ids'])
        assert row['selected_set_changed'] == (before_ids != after_ids)
        assert row['added_chunks'] == sorted(after_ids-before_ids)
        assert row['removed_chunks'] == sorted(before_ids-after_ids)
    assert len(trace_files) == 330
    assert len(baseline_verified) == 66
    summaries = []
    for arm in ['edge-002', 'edge-040', 'edge-050', 'all_three']:
        rows = [r for r in records if r['arm'] == arm]
        summaries.append(dict(arm=arm, n=len(rows),
            baseline_recall=sum(r['baseline']['recall'] for r in rows)/len(rows),
            intervention_recall=sum(r['intervention']['recall'] for r in rows)/len(rows),
            improved=sum(r['recall_delta']>0 for r in rows),
            degraded=sum(r['recall_delta']<0 for r in rows),
            **{key:sum(r[key] for r in rows) for key in ['paths_changed', 'last_paths_changed',
                'context_changed', 'selected_order_changed', 'selected_set_changed']}))
    a.dump(h.OUT/'results.json', records)
    a.dump(h.OUT/'summary.json', summaries)
    with (a.OUT/'03_natural_graph_errors.csv').open(encoding='utf-8-sig') as handle:
        reviewed_edges = [r for r in csv.DictReader(handle) if r['category']=='C']
    graph = a.gload()
    docs = a.read(a.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    source_checks=[]
    for edge in reviewed_edges:
        assert dict(graph.edges[edge['source_entity'],edge['target_entity']]) == json.loads(edge['edge_attributes_json'])
        raw_files=[]
        for source in json.loads(edge['source_original_text_json']):
            assert chunks[source['source_id']] == source['chunk']
            assert docs[source['full_doc_id']]['content'] == source['full_doc_content']
            raw=a.ROOT/source['raw_file']
            assert raw.read_text(encoding='utf-8-sig').strip() == source['full_doc_content'].strip()
            raw_files.append(dict(path=str(raw.relative_to(a.ROOT)),sha256=a.file_sha(raw)))
        source_checks.append(dict(edge_id=edge['audit_id'],attributes_match_current_graph=True,
            chunk_and_full_doc_match=True,raw_files=raw_files,human_label='N/A'))
    a.dump(h.OUT/'source_verification.json',source_checks)
    a.dump(h.OUT/'source_review.json', reviewed_edges)
    cases = []
    for edge in reviewed_edges:
        eligible = [r for r in records if r['arm']==edge['audit_id']]
        eligible.sort(key=lambda r:(not r['last_paths_changed'],not r['paths_changed'],int(r['query_id'])))
        row=eligible[0];qid=row['query_id']
        baseline=h.load_trace(h.OUT/'traces/baseline'/f'{qid}.json.gz')
        intervention=h.load_trace(h.OUT/'traces'/edge['audit_id']/f'{qid}.json.gz')
        changed_anchors={k:{'before':baseline['last_paths'].get(k),'after':intervention['last_paths'].get(k)}
                         for k in baseline['last_paths'].keys()|intervention['last_paths'].keys()
                         if baseline['last_paths'].get(k)!=intervention['last_paths'].get(k)}
        sources=set(edge['source_id'].split(a.SEP))
        cases.append(dict(edge_id=edge['audit_id'],query_id=qid,question=questions[qid]['question'],
            paths_changed=row['paths_changed'],last_paths_changed=row['last_paths_changed'],
            changed_last_paths=changed_anchors,
            candidate_path_count_before=sum(len(v['Path']) for v in baseline['scored_paths'].values()),
            candidate_path_count_after=sum(len(v['Path']) for v in intervention['scored_paths'].values()),
            edge_source_selected_before=sorted(sources & set(baseline['selected_chunk_ids'])),
            edge_source_selected_after=sorted(sources & set(intervention['selected_chunk_ids'])),
            context_changed=row['context_changed'],recall_delta=row['recall_delta']))
    a.dump(h.OUT/'cases.json', cases)
    with (h.OUT/'paired_results.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        columns = ['query_id','arm','recall_delta','paths_changed','last_paths_changed',
                   'context_changed','selected_order_changed','selected_set_changed','added_chunks','removed_chunks']
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)
    lines = ['# H1 自然错误关联：删边因果核查', '', '## Material Passport', '',
        '日期：2026-10-16。材料：LiHua-World 原始文本、现有完整索引、66道 Multi 的冻结解析与向量候选。'
        '状态：本地检索配对实验完成；自然错误率与生成端效应未测。标签为单 agent 原文核查，未冒充人工真值。', '',
        '## 设计与验证', '',
        '检验范围是已有75条审计中的3条C候选。每题实跑原图、分别删除每条边、三条同时删除：'
        '66条基线、264条干预，共330条检索轨迹。图以deepcopy隔离，删除后逐节点检查剩余邻接顺序。'
        '节点、节点描述、关系向量候选、原文、查询解析和预算固定。这是图拓扑删除实验，'
        '不是重建整个索引或修正所有实体/描述；不外推未干预通道。', '',
        '66条新基线的候选路径及得分、关系投票、末路径、锚点Chunk、最终Chunk列表和完整上下文，'
        '与历史落盘基线逐项相等。投票加速仅将有向相邻实体对改为索引查找，保留候选顺序及重复票；'
        '100个随机输入和Q0全部5个原生处理臂核对通过。相似度和文本拆分仅对完全相同输入记忆缓存，'
        '并对有序路径/得分/投票/问题/预算完全相同的映射结果复用；各图节点和边属性固定。'
        '全部加速组合另与Q0的5份完整原生轨迹逐项核对通过。'
        '原始索引及核心代码运行前后哈希一致；没有生成服务调用。', '',
        '## 原文核查', '',
        '| 关系 | 原文证据 | 判定 |', '|---|---|---|',
        '| edge-002 OATMEAL—WOLHUA | 20261209_19:00 明确由 WolfgangSchulz 说 avocado toast or oatmeal | 端点命名不受原文支持；早餐内容有依据 |',
        '| edge-040 KIDS—XARREMAR | 20261112_14:00 完整文档为 RexxarRemar，第二Chunk从 xarRemar 开始 | 切块截断形成实体碎片；园艺发言有依据 |',
        '| edge-050 YURIKOYAMAMOTO—GROOVE ALLIANCE | 20260505_19:00 LiHua提议 Groove Alliance；Yuriko随后提议 Harmony Bandits | acknowledged 的特定行为缺乏明确文本支持；不能把同场对话直接视为认可 |', '',
        '完整描述、全部来源Chunk和完整文档在上级目录03_natural_graph_errors.csv。'
        '75条包含定向抽样与短来源偏好，3/75不能作为全图自然错误率。', '',
        '## 配对结果', '',
        '| 删除关系 | 题数 | 原图召回 | 删边召回 | 召回上升/下降 | 候选路径改变 | 末路径改变 | Chunk集合改变 | 完整上下文改变 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in summaries:
        lines.append(f"| {r['arm']} | {r['n']} | {r['baseline_recall']:.2%} | {r['intervention_recall']:.2%} | "
                     f"{r['improved']}/{r['degraded']} | {r['paths_changed']} | {r['last_paths_changed']} | "
                     f"{r['selected_set_changed']} | {r['context_changed']} |")
    lines += ['', '召回为Gold时间戳对应的文档覆盖，命中任一Chunk即算文档命中，不能替代答案句完整性。'
        '每个处理臂都是同一66题；264条干预不是264道独立问题。', '', '## 可复核案例', '',
        '| 删除关系 | Query ID | 候选路径数：原图→删边 | 末路径改变 | 完整上下文改变 |',
        '|---|---:|---:|---|---|']
    for case in cases:
        lines.append(f"| {case['edge_id']} | {case['query_id']} | "
                     f"{case['candidate_path_count_before']}→{case['candidate_path_count_after']} | "
                     f"{case['last_paths_changed']} | {case['context_changed']} |")
    lines += ['', '案例按末路径改变、候选路径改变、Query ID排序选取；不使用答案对错筛选。'
        'cases.json保留完整问题、发生改变的锚点及前后末路径、候选路径数和错误边来源Chunk是否入选。', '', '## 结论与范围', '']
    changed = [r for r in records if r['context_changed']]
    if not changed:
        lines += ['**本轮未支持H1的检索污染命题。** 这3条候选单独或同时删除后，66题的完整生成输入上下文均保持一致。'
            '在冻结候选的原生检索中，没有建立这3条边造成错误证据入选、挤出Gold或改变生成输入的因果链。'
            '观察到的图抽取缺陷仍然成立，但它们不能充当本数据上检索退化的实证案例。']
    else:
        lines += [f'有{len(changed)}条处理臂记录改变完整上下文；具体题目与Gold变化见results.json。'
            '上下文变化不自动证明污染，须结合新增/移除原文和Gold逐题解释。']
    lines += ['', '**完整H1仍有范围限制：** 本实验未穷尽全图、未修正节点描述或关系向量索引、未取得人工真值，'
        '也没有新生成答案。答案正确率及正确→错误转移为N/A；不能将检索结果写成生成质量结论。'
        '若各臂上下文相同，额外随机生成产生的答案差异也不能归因为删边。', '',
        '## 复现与产物', '',
        '从仓库根目录用D:/Anaconda3/envs/minirag/python.exe执行：', '', '```powershell',
        "$env:PYTHONHASHSEED='0'", "$env:PYTHONDONTWRITEBYTECODE='1'",
        '& D:/Anaconda3/envs/minirag/python.exe experiments/motivation_audit/h1_counterfactual.py 0 66',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/motivation_audit/h1_report.py', '```', '',
        '本轮分片范围为0:1、1:18、18:34、34:50、50:66。traces/保存全部处理臂轨迹；'
        'paired_results.csv/results.json为逐题配对结果；summary.json为聚合；verification_*.json为输入哈希与基线校验。', '',
        '初始试跑的两个工程异常已修正：默认分词器缓存缺失导致联网被拒，改用仓库已校验o200k缓存；'
        '内存tuple与JSON list比较触发伪基线差异，统一序列化后精确核对通过。失败轮次未计入主结果。'
        '为加入纯函数缓存曾停止本任务4个worker，完整问题检查点保留后续跑；worker_restart.json记录对应命令。', '']
    (h.OUT/'REPORT.md').write_text('\n'.join(lines), encoding='utf-8')
    provenance = list(trace_files) + list((a.OUT/'candidates').glob('*.json')) + [
        a.OUT/'03_natural_graph_errors.csv', a.ROOT/'dataset/LiHua-World/qa/query_set.json',
        Path(h.__file__), Path(a.__file__), Path(__file__), a.ROOT/'research/graph_replay/runtime.py']
    a.dump(h.OUT/'artifact_hashes.json', {str(p.relative_to(a.ROOT)):a.file_sha(p) for p in sorted(provenance)})
    a.dump(h.OUT/'final_checks.json',dict(unique_queries=66, paired_records=264, traces=330,
        original_inputs_unchanged=True, baseline_exact_match_queries=66,
        all_metrics_and_changes_recomputed_from_traces=True, complete=True))
    print(summaries)


if __name__ == '__main__':
    main()
