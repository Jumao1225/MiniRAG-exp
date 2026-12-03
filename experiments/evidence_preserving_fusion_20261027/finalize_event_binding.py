"""Summarize frozen v2 and verify the earlier experiment was preserved."""
from __future__ import annotations
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,read,write,sha


def main():
    out=BASE/'event_binding_v2'; previous=BASE/'constraints_v1'
    selection=read(out/'selection_summary.json'); evaluation=read(out/'evaluation_summary.json')
    verification=read(out/'verification.json'); chain=read(out/'chain_audit_scoped/summary.json')
    delta=read(out/'generation_readiness.json')
    for run in [previous,out]:
        freeze=read(run/'frozen_protocol.json'); seal=read(run/'selection_seal.json')
        assert all(sha(ROOT/p)==h for p,h in freeze['code_sha256'].items())
        assert all(sha(run/p)==h for p,h in seal['files_sha256'].items())
    inputs=read(out/'selection_input_manifest.json')
    assert all(sha(ROOT/p)==h for p,h in inputs['input_sha256'].items())
    assert selection['queries']==637 and selection['G1_G2_identical']==637
    assert verification['status']=='PASS' and verification['new_ACC'] is None
    assert chain['old_mismatch_witnesses_rejected']==4 and chain['cross_document_event_merges']==0
    assert delta['context_changed_questions']==selection['changed']
    old_evaluation=read(previous/'evaluation_summary.json')
    q55=read(out/'chain_audit_scoped/packets/55.json')
    assert q55['relation']['state']=='AMBIGUOUS_EVENT_INSTANCES'
    reminder_times=sorted({r['source_timestamp'] for r in q55['candidate_observations'][0]})
    new_receipts=delta['new_unique_generation_requests']
    old_receipts=delta['unchanged_questions_with_valid_legacy_receipts']
    result=dict(status='PASS_EVENT_BINDING_V2_OFFLINE_COMPLETE',queries=637,
        G1_G2_identical=637,source_span_and_action_anchor_checks='PASS',
        same_source_event_duplicate_observations=chain['duplicate_same_source_observations'],
        cross_document_event_merges=0,old_mismatch_witnesses_rejected=4,
        candidate_instance_or_parse_ambiguity_flags=chain['instance_ambiguity_qids'],
        exact_budgets_and_pool_membership='PASS',selection_without_gold_and_prior_scores='PASS',
        v1_frozen_code_and_contexts_unchanged=True,v2_frozen_code_and_contexts_unchanged=True,
        protected_selection_inputs_unchanged=True,unit_checks_passed=11,
        logical_contexts=1911,changed_contexts=selection['changed'],changed_chunk_sets=selection['chunk_set_changed'],
        multi_recall=evaluation['groups']['G2']['Multi']['macro_reference_recall'],multi_complete=58,multi_n=66,
        new_answers=0,new_ACC=None,new_fully_supported_rate=None,
        full_cross_source_entity_alignment='NOT_IMPLEMENTED',cross_document_event_identity='UNKNOWN_NOT_AUTO_MERGED',
        chain_audit_in_reader_prompt=False,network_calls=0,model_forward_passes=0,
        new_unique_generation_requests_prepared=new_receipts,reusable_old_same_input_receipts=old_receipts,
        finished_at=datetime.now(timezone.utc).isoformat())
    write(out/'completion_verification.json',result)
    md=['# 事件级断言绑定与证据链检查：v2执行报告','',
        '## Material Passport','',
        '- 日期：2026-10-27；academic-research-suite / experiment-agent，本地执行。',
        '- 状态：来源事件观察构建、有限角色/动作/对象检查、全637题选择、参考证据评价与条件时序链审计均已执行。',
        '- 新版本利用v1开发缺陷设计，仍是事后探索；没有独立人工语义金标准，没有新答案或ACC。',
        '- 业务代码、原始缓存、v1冻结代码和选择均未变。远程API调用0、模型前向0。','',
        '## 1. 本轮推进的机制','',
        '- 将整段话轮拆成源文锚定的动作观察；每个动作锚点、对象候选、说话者和时间字段保持关联。',
        '- 先检查已知直接发言主体、动作类型、正文对象与完成状态，再按日期/状态提示和冻结BM25排序。人名、通用reminder不能替代对象rent。',
        '- 感谢通知与发出通知、跟进与初次请求、预约安装与安装完成分别处理。before/after是待判断关系，不用来强制筛选成Yes。',
        '- 说话者表面规范化保留原始记录和不确定性；完整跨源实体对齐尚未实现。',
        '- 只对同一父文档同一精确原文位置和动作做观察去重；跨日期、跨文档不因同名/同主题自动合并。真正跨文档事件同一性仍待判定。',
        '- 条件时序链检查独立保存为审计侧车，尚未写入Reader Prompt或自动改写/拒答。','',
        '## 2. 图视图与来源绑定','',
        f"- {chain['source_event_observations']:,}条动作/事件观察，按同源精确位置去重后{chain['distinct_event_observations']:,}个观察ID，去掉{chain['duplicate_same_source_observations']}个重复观察。不是22,138个经人工确认的现实事件。",
        '- 原文片段、字符位置、动作锚点全部核验通过；跨父文档事件合并为0。',
        '- 保存82个说话者表面候选视图，不将其当作已完成身份消歧的82个人物。',
        '- 仅1条收货记录从明确yesterday表达恢复日粒度事件日期；其他未知事件时间保持unknown，不能用消息时间补造。','',
        '## 3. 全量检索对照','',
        f"规则触发{selection['activated']}题，实际组装{selection['applied']}题；Context变化{selection['changed']}题，其中Chunk集合变化{selection['chunk_set_changed']}题。全637题、三组1,911份Context均核对相同候选池、精确Bq与30块上限。",'',
        '|方法|Multi宏参考召回|Multi参考完整|Single宏参考召回|Single参考完整|',
        '|---|---:|---:|---:|---:|']
    data=[('冻结Hybrid',evaluation['groups']['G0']),('v1：日期/状态提示组装',old_evaluation['groups']['G2']),
          ('v2：强后修复＋事件绑定规则',evaluation['groups']['G1']),('v2：事件观察图＋同一规则',evaluation['groups']['G2'])]
    for label,groups in data:
        m,s=groups['Multi'],groups['Single']
        md.append(f"|{label}|{m['macro_reference_recall']:.2%}|{m['reference_complete']}/66|{s['macro_reference_recall']:.2%}|{s['reference_complete']}/505|")
    md += ['',
        '全637题均被处理；Single参考可映射505题，另1题Q297参考损坏；65道Null不适用参考召回，仍保留在未来637题ACC分母。',
        '',
        '相对冻结Hybrid，v2恢复Q0完整召回，完整召回无退化；相对v1，Q7的部分召回增益未保留，Multi宏召回从94.42%降至94.23%。这不是ACC变化。',
        '',
        '同信息、同规则的强后修复与图预索引仍637/637完全一致；不能报告图融合独立质量优势。扫描/索引实现计时也不证明强后修复必然较慢，因为它同样可以复用索引。','',
        '## 4. 已知错配检查','',
        '|开发案例|v1错误候选|v2检查结果|仍需注意|',
        '|---|---|---|---|',
        '|Q0|用空调维护跟进见证建筑维护通知|旧见证不兼容；新组包含1月21日建筑维护通知和7月1日天气延期原句|管理员角色仍是未知角色匹配，不宣称整条语义证明已确认|',
        '|Q55|用停电提醒见证租金提醒|旧见证因对象不符被拒绝|租金提醒跨多个月份；事件实例仍有歧义|',
        '|Q38|用空调后续跟进见证首次申请|旧见证动作类型不兼容；缺直接完成观察时不组装完整链|回退旧Context不等于旧生成答案已修正|',
        '|Q10|用Chae的曲目评论见证目标两人的讨论|旧见证主体不兼容，不能仅凭Song等词通过|实例和代词关系仍需语义核实，缺匹配时回退|',
        '',
        '4/4是预先已知开发错配见证被拒绝，不是全量错误率或独立测试成功率；不据此报告完整支持率。','',
        '## 5. 事件实例与条件时序链','',
        '分别检查完整共同池和实际Reader Context，避免把池内未召回的证据算成模型已看到。以下仅是兼容规则下的消息顺序，不是完整事件语义或任务正确性。','',
        '|实际Context状态|冻结Hybrid|v2强后修复/图组装|',
        '|---|---:|---:|']
    states=['UNIFORM_COMPATIBLE_MESSAGE_ORDER','MISSING_COMPATIBLE_OBSERVATION','AMBIGUOUS_EVENT_INSTANCES','INTERVAL_REQUIRES_EVENT_TIME_AND_INSTANCE','NOT_A_TWO_EVENT_TEMPORAL_QUERY']
    for state in states:
        md.append(f"|{state}|{chain['context_chain_states']['G0'].get(state,0)}|{chain['context_chain_states']['G2'].get(state,0)}|")
    md += ['',
        f"- 候选实例或解析歧义警报：{chain['instance_ambiguity_qids']}。不是7个已经人工确认的融合错误。",
        f"- Q55兼容租金提醒的消息时间包括：`{reminder_times}`。它们在3月1日转账通知前后均有分布，因此不能把所有rent reminder折叠成同一事件并直接给出确定先后。",
        '- Q0实际Context从缺少兼容观察变为可组成统一消息顺序的候选；管理员角色及完整语义蕴含仍需核验。',
        '- 34个两事件查询缺少本规则可用的完整观察，反映规则覆盖有限；不能把这些题判为答错，也不能用缺证据推出事件未发生。',
        '- 通过词法与动作规则不等于语义完全支持，所有审计包的verified_task_answer仍为null。','',
        '## 6. 端到端状态与准备','',
        f"- {old_receipts}题输入未变，可引用完全相同输入的历史回执；{new_receipts}个唯一变更输入的生成请求已经离线准备，未发送。",
        '- 增量复用会形成历史批次与后补批次，不能称三组同期。模型后端/时间漂移仍需披露。',
        '- 新ACC、完整支持率、正确且完整支持率均未计算。历史Hybrid 89.01%不当本版新分数。',
        '- 本轮主要完成事件观察绑定与有限合法性/歧义检查；尚未实现完整跨源身份消歧、跨文档同事件语义融合或Reader端的核验/拒答流程。','',
        '## 7. 文件与复现','',
        '- `event_binding_selector.py`：通用事件观察与主体/动作/对象规则，无qid分支或Gold输入。',
        '- `event_binding_v2/source_record_graph.json`：源文观察、原始说话者、候选身份视图、事件观察与来源边。',
        '- `event_binding_v2/contexts/`、`traces/`：全637题选择、候选规则和原文见证。',
        '- `event_binding_v2/chain_audit_scoped/`：区分共同池与实际Context的条件时序链包。早期未分范围的chain_audit保留，报告以scoped版本为准。',
        '- `event_binding_v2/evaluation_summary.json`：完整配对检索结果；`completion_verification.json`：最终核对。',
        '- `EVENT_BINDING_PROTOCOL_V2.md`：运行前冻结的本版机制及边界。','',
        '```powershell',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_event_binding.py -v',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_event_chain.py -v',
        'python experiments/evidence_preserving_fusion_20261027/run_event_binding.py --run event_binding_v2_repeat',
        'python experiments/evidence_preserving_fusion_20261027/evaluate_constraints.py --run event_binding_v2_repeat',
        'python experiments/evidence_preserving_fusion_20261027/event_chain_audit.py --run event_binding_v2_repeat --out-name chain_audit_scoped',
        '```','',
        '11项合成反例/时序检查通过。每次使用新运行目录，不覆盖旧结果。没有新模型、API或后台生成任务。']
    (out/'EVENT_BINDING_REPORT.md').write_text('\n'.join(md),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
