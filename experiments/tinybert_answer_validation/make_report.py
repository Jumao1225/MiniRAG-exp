"""Final report requires complete sealed reviews and analyst interpretation."""
from collections import Counter
import json
from pathlib import Path
import qa_experiment as q

def pct(v):return f'{100*v:.2f}%'
def pp(v):return f'{100*v:+.2f}'
def ps(v):return f'{v:.6g}'
def ids(v):return ', '.join('Q'+x for x in sorted(v,key=int)) or '无'
def clean(v):return str(v).replace('|','\\|').replace('\n',' ')

def main():
    run=q.RUN;root=q.ROOT
    analysis=q.read(run/'answer_analysis.json');assert analysis['status']=='COMPLETE'
    interp=q.read(run/'scientific_interpretation.json');assert interp['decision'] in ['A','B','C']
    rows=q.read(run/'per_query_answers.json');ix={(r['query_id'],r['method']):r for r in rows}
    cohorts=q.read(run/'cohorts.json');ledger={r['query_id']:r for r in q.read(run/'mechanism_source_inputs.json')['cases']}
    audit=q.read(run/'generation_audit.json');assert audit['status']=='PASS_COMPLETE_GENERATION'
    seal=analysis['review_seal'];plan=q.read(run/'plan.json')
    annotations=q.read(run/'mechanism_annotations.json')
    ann={r['query_id']:r for r in annotations['cases']}
    out=['# TinyBERT 重排序最终问答验证\n\n']
    out.append('## Material Passport\n\n2026-10-18。66个问题ID、64种不同问题文本；Original历史回答完整复用，冻结的基础TinyBERT Context新生成覆盖66题（65个唯一请求），不使用事后月份优先变体。两组共132逻辑答案、130个唯一输入，均完成隔离AI上下文的盲化双评与分歧裁定。原MiniRAG算法、索引及已封存排序不修改。\n\n')
    out.append(f"## 1. 最终判断：{interp['decision']}\n\n**{interp['headline']}**\n\n{interp['rationale']}\n\n")
    for note in interp.get('limits',[]):out.append('- '+note+'\n')
    out.append('\n## 2. 实验控制、实际调用与盲评\n\n')
    out.append(f"生成服务为既有 `https://apihub.agnes-ai.com/v1`，请求及回执模型均为`agnes-2.5-flash`。Prompt模板与H3逐字相同，temperature=0、max_tokens=4096；仅替换Sources内容，保留同题Entities前缀。使用完整Chunk、最多30块，逐题o200k完整Prompt上限等于对应Original；全部66题通过精确payload与Token校验。新生成没有Gold/参考答案/评分元数据。Original复用文件的哈希逐份核对，不以旧评分代替本轮盲评。\n\n")
    calls=analysis['calls']
    out.append(f"实际成功新请求{calls['successful_unique_new']}次，覆盖66逻辑题；复用Original66题。调用用量（仅65个成功新请求）：输入{calls['new_usage']['prompt_tokens']:,}、输出{calls['new_usage']['completion_tokens']:,}、合计{calls['new_usage']['total_tokens']:,}个服务端Token；未获可核查单价，货币费用记未确定。先前有{calls['local_preconnect_blocks']}次本地权限阻止及{calls['preconnect_refusals']}次连接前拒绝，保留日志；用户明确目的地授权和继续后，仅人工恢复确认未连接的请求。已成功payload从不重发。length截断逻辑结果{calls['truncated_logical']}个。\n\n")
    out.append('**Token控制的精度限制：** 固定的是既有o200k代理上限与相同输出上限，不是强行凑成等长输入。服务端实际计数存在以下超出历史Original的题，不能称全部66题严格满足服务端等预算；排除规则只依赖元数据，先于最终评审解盲确定，另给相应子集敏感性。\n\n|题目|TinyBERT服务端输入|Original服务端输入|差值|\n|---|---:|---:|---:|\n')
    for r in audit['provider_cap_exceeded']:out.append(f"|Q{r['query_id']}|{r['tinybert_provider']}|{r['original_provider']}|{r['provider_delta']:+d}|\n")
    out.append('\n两位评审均看原始问题、完整答案、实际Sources/Entities及参考原文，方法名、qid、召回指标、旧评分、预定义组与总体结果隐藏。可用自身精确源缓存与逐声明全文检索核对证据；并非把每份重复文本逐字重新打印。第三个独立上下文只裁定名义标签分歧。保留有效替代证据，不强迫遵循歧义Gold。实际为同运行时模型的独立上下文AI评审，不是人类金标准，也不能保证内容完全不暴露方法特征。评审因运行额度中断后从保存记录续接，未用缺失标签凑齐。\n\n')
    out.append(f"双评覆盖130/130唯一case，名义任务或支持标签有分歧{seal['disagreements']}例，全部裁定。按唯一case的一致性：\n\n|判定|一致率|Cohen κ|\n|---|---:|---:|\n")
    for k,v in analysis['review_agreement'].items():out.append(f"|{k}|{pct(v['agreement'])}|{v['kappa']:.4f}|\n")
    out.append('\n## 3. 全66题主结果与配对检验\n\n')
    agg={r['method']:r for r in analysis['summaries'] if r['group']=='all66'}
    out.append('|指标|Original|TinyBERT|差值|95%配对CI|原始p|Holm p|\n|---|---:|---:|---:|---|---:|---:|\n')
    for metric,label in [('task_correct','任务正确率'),('F1','完整答案Token F1'),('fully_supported_answer','完整受支持率'),('EM','完整答案EM'),('correct_and_supported','正确且完整支持')]:
        e=next(r for r in analysis['effects'] if r['group']=='all66' and r['metric']==metric)
        out.append(f"|{label}|{pct(agg['Original'][metric])}|{pct(agg['TinyBERT'][metric])}|{pp(e['delta'])} pp|[{pp(e['ci95'][0])}, {pp(e['ci95'][1])}] pp|{ps(e['p_raw'])}|{ps(e['p_holm']) if 'p_holm' in e else '探索性'}|\n")
    out.append('\n主检验族固定为任务正确率、F1、完整受支持率三项，Holm校正。二值用精确双侧McNemar，F1用100000次配对符号置换；20000次配对bootstrap区间未作多重校正。差值均为TinyBERT减Original。F1沿用原评分函数，对完整多段落回答与原参考计算，未提取首词/Yes-No，故与极短参考相比可能很低；不能把F1当语义正确率。faithful_abstention不计correct或fully_supported。\n\n')
    out.append('|方法|任务标签计数|支持标签计数|\n|---|---|---|\n')
    for method,r in agg.items():out.append(f"|{method}|{clean(r['task_counts'])}|{clean(r['support_counts'])}|\n")
    old=analysis['historical_original_regrade']
    out.append(f"\n本轮Original重新盲评任务正确{old['new_correct']}/66，历史H3为{old['old_correct']}/66；完整支持{old['new_fully_supported']}/66，历史为{old['old_fully_supported']}/66。主比较使用本轮两组相同流程评分，不能把新TinyBERT与旧Original标签混算配对检验。标签改变题完整保存在answer_analysis.json。\n\n")
    out.append('## 4. 三个目标分组与稳定组\n\n冻结的文档覆盖指标：macro Gold Recall 77.17%→91.00%，完整题36/66→53/66。Gold定义为任一Chunk命中映射文档，以下分组在生成前固定；“恢复24”不意味着原24题全部答错或每份Gold不可替代。“退化7”不意味着7道QA必然退化。\n\n|分组|n|Original正确|TinyBERT正确|净变化|Original完整支持|TinyBERT完整支持|\n|---|---:|---:|---:|---:|---:|---:|\n')
    for group in ['recovered24','degraded7','still_incomplete6','stable_complete29']:
        a=next(r for r in analysis['summaries'] if r['group']==group and r['method']=='Original');b=next(r for r in analysis['summaries'] if r['group']==group and r['method']=='TinyBERT')
        out.append(f"|{group}|{a['n']}|{a['task_correct_n']}|{b['task_correct_n']}|{b['task_correct_n']-a['task_correct_n']:+d}|{a['fully_supported_n']}|{b['fully_supported_n']}|\n")
    out.append('\n|分组|正确率差95%CI|正确率改善/退化/不变|支持率差95%CI|\n|---|---|---|---|\n')
    for group in ['recovered24','degraded7','still_incomplete6','stable_complete29']:
        a=next(r for r in analysis['effects'] if r['group']==group and r['metric']=='task_correct');b=next(r for r in analysis['effects'] if r['group']==group and r['metric']=='fully_supported_answer')
        out.append(f"|{group}|{pp(a['delta'])} pp [{pp(a['ci95'][0])}, {pp(a['ci95'][1])}]|{a['improved']}/{a['degraded']}/{a['unchanged']}|{pp(b['delta'])} pp [{pp(b['ci95'][0])}, {pp(b['ci95'][1])}]|\n")
    out.append('\n分组是预定义但样本小，区间/检验是探索性；不以某组不显著宣称无效。净提升可以按组分解，不能因而把提升因果归于Gold补齐本身：其他Sources、长度、顺序和噪声也变化。\n\n')
    for group in ['recovered24','degraded7','still_incomplete6','stable_complete29']:
        out.append(f'### {group}逐题对照\n\n|题目|Original任务/支持|TinyBERT任务/支持|F1前→后|TinyBERT Gold Recall|\n|---|---|---|---|---:|\n')
        for x in cohorts[group]:
            a=ix[x,'Original'];b=ix[x,'TinyBERT'];out.append(f"|Q{x}|{a['task_verdict']}/{a['support_verdict']}|{b['task_verdict']}/{b['support_verdict']}|{pct(a['F1'])}→{pct(b['F1'])}|{pct(b['Gold_Recall'])}|\n")
        out.append('\n')
    out.append('## 5. 失败机制与真实案例\n\n')
    out.append(annotations['definitions']+'\n\n')
    counts=Counter(r['mechanism_class'] for r in ann.values())
    out.append('以下为主分析者在解盲后、按原文与双评理由审核的定向案例，不是独立验证的最小Gold链，也不是对所有66题的自动归因。审核'+str(len(ann))+'题，类别分布：'+str(dict(counts))+'；未审核或未确定的依赖不得计为0失败。\n\n')
    remaining=[r for r in rows if r['method']=='TinyBERT' and not r['task_correct']]
    assert len(remaining)==17 and all(r['query_id'] in ann for r in remaining)
    out.append('### 全部17个未达correct案例的主归因\n\n同一题可以同时有检索与Reader问题；为避免重复计数，下面按最直接可验证的主类互斥汇总，不能解读为因果贡献率。\n\n|主类|题数/17|题目|\n|---|---:|---|\n')
    for category in sorted({ann[r['query_id']]['mechanism_class'] for r in remaining}):
        qq=[r['query_id'] for r in remaining if ann[r['query_id']]['mechanism_class']==category]
        out.append(f"|{category}|{len(qq)}/17|{ids(qq)}|\n")
    out.append('\n|题目|判定|Gold文档齐全|源审核归因|\n|---|---|---|---|\n')
    for r in remaining:out.append(f"|Q{r['query_id']}|{r['task_verdict']}/{r['support_verdict']}|{bool(r['Gold_complete'])}|{clean(ann[r['query_id']]['analysis'])}|\n")
    out.append('\n这些事件匹配/月份约束错误支持具体诊断，但实体同名歧义、跨实体或跨关系依赖尚无经对照排除普通排序的证据。被遗漏的7题Gold首句均能进入CE评分窗口，首句截断不是这7题的充分解释；也不代表整份长文所有相关事实都处于512窗口内。\n\n')
    out.append('### 7道证据退化题的原文与排名\n\n')
    for x in cohorts['degraded7']:
        a=ix[x,'Original'];b=ix[x,'TinyBERT'];l=ledger[x]
        out.append(f"#### Q{x}\n\n{b['question']}\n\nOriginal={a['task_verdict']}/{a['support_verdict']}；TinyBERT={b['task_verdict']}/{b['support_verdict']}。\n\n")
        for e in l['reference_sources']:
            if e['tinybert_document_retained']:continue
            best=min(e['candidate_chunks'],key=lambda v:v['ce_rank'])
            out.append(f"- 遗漏文档 `{e['doc_id']}`，{e['timestamp']}；最佳CE rank{best['ce_rank']}，logit={best['ce_logit']:.6f}；首句在评分窗口内={best['source_first_utterance_survives_window']}，是否装箱跳过={best['budget_skipped']}。源文：{clean(e['source_first_utterance'])}\n")
        if x in ann:out.append('\n**机制裁定：** '+ann[x]['analysis']+'\n\n')
        out.append('TinyBERT原回答摘录：\n\n> '+b['answer'].strip()[:1400].replace('\n','\n> ')+'\n\n')
        out.append('盲评裁定理由：'+b['review']['rationale']+'\n\n')
    out.append('### 6道仍未补齐Gold的问题\n\n')
    for x in cohorts['still_incomplete6']:
        b=ix[x,'TinyBERT'];out.append(f"- **Q{x}**：{b['task_verdict']}/{b['support_verdict']}。"+ (ann[x]['analysis'] if x in ann else '必要事实/替代支持未独立确认，不仅由文档遗漏归因。')+'\n')
    out.append('\n### 证据已齐仍答错：只对核实了输入的案例称Reader失败\n\n')
    for method in ['Original','TinyBERT']:
        strict=[r['query_id'] for r in rows if r['method']==method and r['Gold_complete'] and r['task_verdict']=='incorrect']
        allbad=[r['query_id'] for r in rows if r['method']==method and r['Gold_complete'] and not r['task_correct']]
        out.append(f"{method}：Gold齐但未判correct共{len(allbad)}题（{ids(allbad)}）；其中严格incorrect为{len(strict)}题（{ids(strict)}）。这只是交叉表，不能全部改名为Reader失败。\n\n")
    for x in interp.get('detailed_qids',[]):
        a=ix[x,'Original'];b=ix[x,'TinyBERT'];out.append(f"#### 详细案例Q{x}\n\n{b['question']}\n\n")
        if x in ann:out.append(ann[x]['analysis']+'\n\n')
        out.append(f"Original：{a['task_verdict']}/{a['support_verdict']}；TinyBERT：{b['task_verdict']}/{b['support_verdict']}。\n\nTinyBERT回答摘录：\n\n> "+b['answer'].strip()[:1700].replace('\n','\n> ')+'\n\n')
        out.append('原文核对后的盲评理由：'+b['review']['rationale']+'\n\n')
    out.append('## 6. 稳健性与识别限制\n\n### 完全重复问题的64簇敏感性\n\n|指标|差值|95%簇bootstrap CI|Holm p|\n|---|---:|---|---:|\n')
    for r in analysis['cluster_sensitivity']:out.append(f"|{r['metric']}|{pp(r['delta'])} pp|[{pp(r['ci95'][0])}, {pp(r['ci95'][1])}] pp|{ps(r['p_holm'])}|\n")
    out.append('\n按相同问题文本整簇重采样/翻号，保留66题加权估计。Q27/Q74、Q28/Q75不视为独立机制实例；Q38/Q39也共享事件，但不是完全相同问题，64簇校正未消除所有事件相关性。\n\n### 评审者敏感性\n\n|评审|指标|差值|95%CI|原始p|\n|---|---|---:|---|---:|\n')
    for r in analysis['reviewer_sensitivity']:out.append(f"|{r['reviewer']}|{r['metric']}|{pp(r['delta'])} pp|[{pp(r['ci95'][0])}, {pp(r['ci95'][1])}] pp|{ps(r['p_raw'])}|\n")
    s=analysis['provider_budget_sensitivity'];out.append(f"\n### 服务端预算未超过Original的{s['n']}题\n\n排除{ids(s['excluded_qids'])}，不改变原all66主检验；这是元数据条件敏感性，不是事后按答题结果筛选。\n\n|指标|差值|95%CI|Holm p|\n|---|---:|---|---:|\n")
    for r in s['effects']:out.append(f"|{r['metric']}|{pp(r['delta'])} pp|[{pp(r['ci95'][0])}, {pp(r['ci95'][1])}] pp|{ps(r['p_holm'])}|\n")
    u=analysis['uncertainty_bounds'];out.append(f"\nuncertain按未correct计入主结果。若把不确定案例视为可能正确，Original正确率范围[{pct(u['Original_correct_lower'])}, {pct(u['Original_correct_upper'])}]，TinyBERT范围[{pct(u['TinyBERT_correct_lower'])}, {pct(u['TinyBERT_correct_upper'])}]；允许两臂不确定结果最不利/有利赋值的差值界为[{pp(u['delta_conservative_lower'])}, {pp(u['delta_conservative_upper'])}] pp。这是识别界，不是置信区间或新真值。\n\n")
    out.append('其他限制：历史Original与新TinyBERT的服务会话时间不同，命名模型相同不能确认服务端权重/路由不变；相同上限不等于相同长度/顺序。AI共识与高一致率不替代独立人类Gold链。单一人物世界、66题、部分单文档可答或标签歧义，不能外推整个多跳RAG领域。没有测试更强全文重排器，本轮不能由有限错误证明独立排序类方法不可能。\n\n')
    out.append('## 7. 科研方向建议\n\n'+interp['next_steps']+'\n\n')
    out.append('## 8. 产物、校验与复现\n\n全部请求与响应、隐去方法的评审及裁定、每题答案/指标/判定理由均保存，不只保留有利案例。\n\n')
    out.append('运行目录：`experiments/tinybert_answer_validation/runs/v1/`。`plan.json`及`contexts.json`绑定生成输入；`attempts/`、`responses/`为真实回执；`generation_audit.json`、`budget_sensitivity_definition.json`记录预算核查；`review_seal.json`、`final_reviews_MASKED.json`为盲评封存；`per_query_answers.json/.csv`、`answer_analysis.json`为完整结果；`mechanism_source_inputs.json`、`mechanism_annotations.json`分别是确定性源追踪与主分析者语义归因。中性评审目录为`experiments/qa_blind_review_20261018/`，两个原始评审及第三裁定分开保留。\n\n')
    out.append('离线复现已有结果（不重新发送生成请求）：\n\n```powershell\nD:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/audit_execution.py\nD:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/analyze_qa.py seal\nD:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/analyze_qa.py analyze\nD:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/make_report.py\n```\n\n')
    out.append('盲评语义判断不是确定性脚本可重生成的真值；复现命令核对并汇总已保存判定，不假装再次独立审查。统计与源文件哈希检查通过也不意味着证明了必要推理链。\n')
    path=q.BASE/'REPORT.md';path.write_text(''.join(out),encoding='utf-8');print('Wrote',path)

if __name__=='__main__':main()
