"""Render saved offline analysis into tables.md; never infer, grade, or call a model.

Run analyze.py first. Missing observations remain explicitly unresolved.
"""
import argparse
import json
from pathlib import Path

METHODS = ['Original', 'Structured', 'Verification', 'Combined']
ENDPOINTS = {'task_correct': '正确', 'fully_supported': '完整支持', 'joint': '正确且完整支持'}


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default


def num(value, digits=3):
    return f'{value:,.{digits}f}' if isinstance(value, (int, float)) else '未测'


def percent(value):
    return f'{100 * value:.2f}%' if isinstance(value, (int, float)) else '未测'


def frac(value):
    if not value or not value.get('denominator'):
        return '未测'
    unresolved = value.get('unresolved', 0)
    suffix = f'；{unresolved} 待定' if unresolved else ''
    return f"{value['count']}/{value['denominator']} ({percent(value.get('rate'))}){suffix}"


def cell(value):
    return str(value).replace('|', '\\|').replace('\n', ' ')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, default=Path(__file__).resolve().parent / 'runs/v1')
    args = ap.parse_args()
    data = read(args.run / 'analysis.json')
    if data is None:
        raise SystemExit('Missing analysis.json; run analyze.py first.')
    lines = ['# 冻结上下文实验：离线结果表', '', f"分析状态：`{data.get('status', '未测')}`。", '',
             '仅呈现已保存的 analysis.json。缺失评价不计作失败或成功；未齐的全队列比例仅为已确认事件的下界。', '']
    if data.get('evaluation_validity',{}).get('trusted_full_66_effects_verified') is False:
        lines[4]='**同源自动评审已被原文反例证实存在误判。下面correct/support/拒答及CI/p值仅是失效评分器的输出统计，不是真实任务正确率，也不是其可信下界。Token、延迟和执行覆盖率仍可复核。**'

    def table(headers, rows):
        lines.append('| ' + ' | '.join(map(cell, headers)) + ' |')
        lines.append('| ' + ' | '.join(['---'] * len(headers)) + ' |')
        lines.extend('| ' + ' | '.join(map(cell, row)) + ' |' for row in rows)
        lines.append('')

    audit = data.get('audit', {})
    lines += [f"逻辑问题数：{audit.get('logical_questions', '未测')}；独立问题文本簇：{audit.get('question_text_clusters', '未测')}。", '',
              '## 全队列质量', '', '错误拒答使用封存最终评价的 unwarranted_abstention；独立充分子集的分母仅来自独立上下文充分性审计。', '']
    metrics = data.get('metrics', {})
    rows = []
    for m in METHODS:
        v = metrics.get(m, {})
        vals = [frac(v.get(e, {}).get('full_cohort')) for e in list(ENDPOINTS) + ['abstained', 'unwarranted_abstention']]
        rows.append([m, v.get('evaluated', '未测'), *vals, frac(v.get('false_refusal_independently_sufficient')), v.get('independent_sufficiency_missing', '未测')])
    table(['方法', '已终审', '正确/66', '完整支持/66', '联合/66', '拒答/66', '错误拒答/66', '独立充分子集错误拒答', '充分性未审'], rows)
    lines += ['问题标签可多选，频次不能相加为错误题数。分母为本组已终审输出。', '']
    issue_names = sorted({issue for m in METHODS for issue in metrics.get(m, {}).get('issue_counts', {})})
    table(['问题标签', *METHODS], [[issue, *[str(metrics[m].get('issue_counts', {}).get(issue, 0)) + '/' + str(metrics[m].get('evaluated', 0)) if m in metrics else '未测' for m in METHODS]] for issue in issue_names])

    lines += ['## Token 与服务延迟', '', '各组为逻辑成本：Verification 包含 Original 父调用，Combined 包含 Structured 父调用。服务延迟是链上调用时间累计，排除排队/限速，不能视为全实验墙钟耗时。', '']
    costs = data.get('cost', {})
    rows = []
    for m in METHODS:
        c = costs.get('by_method', {}).get(m, {})
        def stat(k, field): return c.get(k, {}).get(field)
        rows.append([m, stat('total_tokens', 'observed') if stat('total_tokens', 'observed') is not None else '未测',
                     num(stat('prompt_tokens', 'sum'), 0), num(stat('completion_tokens', 'sum'), 0), num(stat('total_tokens', 'sum'), 0),
                     num(stat('total_tokens', 'mean'), 1), stat('latency_seconds', 'observed') if stat('latency_seconds', 'observed') is not None else '未测',
                     num(stat('latency_seconds', 'sum')), num(stat('latency_seconds', 'mean')), num(stat('latency_seconds', 'median'))])
    table(['方法', 'Token已知样本', '输入Token累计', '输出Token累计', '总Token累计', '平均总Token', '延迟已知样本', '服务秒累计', '平均服务秒', '中位服务秒'], rows)
    lines += ['零个观测时的累计 0 仅表示没有已知用量，不能解释为零成本。物理成本与全实验成本互有重叠，禁止相加。无价格记录，不推算货币费用。', '']
    table(['输出引用的物理调用数', '已知输入Token', '已知输出Token', '已知总Token', 'usage缺失调用', '服务秒累计', '延迟缺失调用'], [[
        costs.get('physical_unique_calls', '未测'), *[num(costs.get('physical_tokens', {}).get(t), 0) for t in ['prompt_tokens', 'completion_tokens', 'total_tokens']],
        costs.get('physical_missing_usage', '未测'), num(costs.get('physical_service_seconds_known_sum')), costs.get('physical_unknown_latency_calls', '未测')]])
    entire = data.get('entire_experiment_cost', {})
    def inventory_row(label, s):
        tokens = s.get('known_usage_tokens', {})
        return [label, s.get('attempts', '未测'), json.dumps(s.get('status_counts', {}), ensure_ascii=False),
                *[num(tokens.get(t, {}).get('sum'), 0) for t in ['prompt_tokens', 'completion_tokens', 'total_tokens']],
                s.get('unknown_usage', '未测'), num(s.get('known_latency_seconds_sum')), s.get('unknown_latency', '未测'), s.get('truncated', '未测')]
    table(['阶段/目录', '尝试数', '状态', '已知输入Token', '已知输出Token', '已知总Token', 'usage未知', '已知服务秒', '延迟未知', 'length截断'],
          [inventory_row('全实验（含失败及评审）', entire.get('all_service_attempts', {}))] +
          [inventory_row(k, v) for k, v in entire.get('by_folder', {}).items()])
    lines += ['连接前权限拒绝排除项：' + json.dumps(entire.get('preconnect_history_excluded_from_service_cost', {}), ensure_ascii=False), '']

    lines += ['## 九项配对比较与文本重复敏感性', '',
              '所有比较均相对同期 Original；Δ 为百分点。McNemar 双侧精确检验；Holm 在九项比较内校正。结果仅对选定题集作探索性解释。', '']
    tests = data.get('paired_comparisons', [])
    def ci(v): return '[' + ', '.join(percent(x) for x in v) + ']' if v else '未测'
    table(['方法', '终点', '配对n', '改善', '退化', 'Δ', '逐题bootstrap CI', '文本簇bootstrap CI', '精确p', 'Holm p', '唯一文本n', '唯一文本改善/退化', '唯一文本p', '唯一文本Holm p'], [
        [t['method'], ENDPOINTS.get(t['endpoint'], t['endpoint']), t.get('paired_n'), t.get('improved'), t.get('regressed'), percent(t.get('difference')),
         ci(t.get('paired_bootstrap_ci')), ci(t.get('question_cluster_bootstrap_ci')), num(t.get('p_exact'), 6), num(t.get('p_holm_9'), 6),
         t.get('unique_question_text_mcnemar', {}).get('paired_n', '未测'),
         str(t.get('unique_question_text_mcnemar', {}).get('improved', '未测')) + '/' + str(t.get('unique_question_text_mcnemar', {}).get('regressed', '未测')),
         num(t.get('unique_question_text_mcnemar', {}).get('p_exact'), 6), num(t.get('unique_question_text_mcnemar', {}).get('p_holm_9'), 6)] for t in tests])
    if not tests: lines += ['未测：尚无封存最终评价。', '']
    lines += ['唯一文本检验预先选择同文本最低数值 query_id；缺失时不替换。下表等权文本簇敏感性为簇内率的均值。', '']
    sensitivity = data.get('equal_question_cluster_sensitivity', {})
    table(['方法', '终点', '已审文本簇', '等权文本簇率'], [[m, label, sensitivity.get(m, {}).get(e, {}).get('evaluated_clusters', '未测'),
        percent(sensitivity.get(m, {}).get(e, {}).get('mean_of_within_cluster_rates'))] for m in METHODS for e, label in ENDPOINTS.items()])

    lines += ['## 历史 6/21 题逐题标签', '', '历史分组仅用于诊断；因果比较使用同期 Original。标签格式：任务 / 支持；问题标签。', '']
    cohorts = data.get('cohorts', {})
    for name in ['legacy_sufficient_failures', 'legacy_correct_partial_support']:
        co = cohorts.get(name, {})
        lines += [f'### {name}', '']
        def verdict(r):
            if not r.get('review_available'): return '未测'
            return str(r.get('task_verdict')) + ' / ' + str(r.get('support_verdict')) + '；' + ', '.join(r.get('issues', []))
        table(['QID', *METHODS], [[r['query_id'], *[verdict(r.get('contemporary', {}).get(m, {})) for m in METHODS]] for r in co.get('per_query_transitions', [])])
        if not co: lines += ['未测：尚无封存最终评价，分组结果未生成。', '']

    lines += ['## 评审一致性、分歧与缺失', '']
    table(['评审字段', 'A/B一致率'], [[k, frac(v)] for k, v in data.get('review_agreement', {}).items()])
    reviewer_scores = data.get('reviewer_sensitivity', {})
    table(['评审员', '方法', '已审n', '正确/66', '完整支持/66', '联合/66'], [[reviewer, m,
        reviewer_scores.get(reviewer, {}).get(m, {}).get('evaluated', '未测'),
        *[frac(reviewer_scores.get(reviewer, {}).get(m, {}).get(e, {}).get('full_cohort')) for e in ENDPOINTS]] for reviewer in ['A', 'B'] for m in METHODS])
    for label, value in [('盲评分歧case', data.get('review_disagreement_case_ids', [])), ('同题跨答案充分性分歧', data.get('sufficiency_cross_answer_disagreements', [])),
                         ('缺失产物', audit.get('missing_artifacts', [])), ('缺失输出', audit.get('missing_outputs', [])), ('缺失终审case', audit.get('missing_final_cases', [])),
                         ('解析异常', audit.get('output_parse_errors', [])), ('截断输出', audit.get('truncated_rows', [])), ('冲突', data.get('conflicts', [])), ('审计问题', data.get('problems', []))]:
        lines += [f'**{label}**：' + (json.dumps(value, ensure_ascii=False) if value else '无已记录项'), '']
    lines += ['## 答案长度', '', '字符数为 Unicode 码点（包含空白/格式）；英文词数并非模型 Token。长度与提示结构共变，不能将效果单独归因于推理结构。', '']
    length = data.get('answer_length', {}).get('by_method', {})
    table(['方法', '字符已观测n', '平均字符', '中位字符', '英文词已观测n', '平均英文词', '中位英文词'], [[m,
        length.get(m, {}).get('answer_characters', {}).get('observed', '未测'), num(length.get(m, {}).get('answer_characters', {}).get('mean'), 1), num(length.get(m, {}).get('answer_characters', {}).get('median'), 1),
        length.get(m, {}).get('answer_english_words', {}).get('observed', '未测'), num(length.get(m, {}).get('answer_english_words', {}).get('mean'), 1), num(length.get(m, {}).get('answer_english_words', {}).get('median'), 1)] for m in METHODS])
    target = args.run / 'tables.md'
    target.write_text('\n'.join(lines), encoding='utf-8')
    print(target)


if __name__ == '__main__':
    main()
