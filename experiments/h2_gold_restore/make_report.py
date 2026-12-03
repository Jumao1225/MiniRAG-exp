"""Render the diagnostic report from completed, stored experiment results."""
import json
import experiment as e

a=e.read(e.RUN/'analysis.json');rows=e.read(e.RUN/'per_query_results.json')
v=e.read(e.RUN/'validation.json');h=e.read(e.RUN/'h1_reconciliation.json')
specs=e.read(e.RUN/'contexts.json')
assert a['status']=='COMPLETE' and v['status']=='PASS' and a['semantic'] is not None
pct=lambda x:f'{100*x:.2f}%'
pp=lambda x:f'{100*x:+.2f}'
task_bc=next(x for x in a['semantic']['effects'] if x['comparison']=='B-C' and x['metric']=='task_correct')
f1_bc=next(x for x in a['effects'] if x['comparison']=='B-C' and x['metric']=='F1')
exact_bc=next(x for x in a['exact_primary_p_sensitivity'] if x['comparison']=='B-C' and x['metric']=='F1')
task_rates='/'.join(pct(a['semantic']['aggregate'][arm]['task_correct']) for arm in 'ABC')
lines=['# H2：Gold证据补回因果验证','',
'本报告来自30题×3组的90份真实生成回执；两次失败请求保留，合计92次尝试。本轮复用H1轨迹和Gold映射，没有重跑检索或修改MiniRAG原算法。', '',
f'**判断：H1仍选B（上下文构建瓶颈）。H2支持补回提高任务正确性，但尚未证实“正确性与完整证据支持性同时显著改善”。** 单助手源文复核正确率A/B/C={task_rates}；B-C改善{task_bc["improved"]}题、退化{task_bc["degraded"]}题、不变{task_bc["unchanged"]}题。完整受支持率由{pct(a["semantic"]["aggregate"]["C"]["fully_supported_answer"])}升至{pct(a["semantic"]["aggregate"]["B"]["fully_supported_answer"])}，但精确配对检验未显著。原始F1的B-C效应{pp(f1_bc["delta"])}pp，显著性处于边界，精确Holm p={exact_bc["p_holm"]:.5f}。', '',
'## 口径核对','',
f'H1的163条原始支持单元在题内文档去重后为{h["gold_references"]}次Gold引用（Q73重复时间戳只计一次）。命中{h["hits"]}、遗漏{h["missing"]}；micro Recall={pct(h["micro_recall"])}。77.17%是66题逐题Recall的macro均值={pct(h["macro_recall"])}，不能用其乘162反推遗漏数。30道不完整题共有88次Gold引用，原Context命中48、遗漏40，micro=54.55%，macro={pct(h["cohort_macro_recall"])}。', '',
'H1原生有效last-path Counter中66题Gold文档覆盖均为100%；23次引用在每锚点Top-3落选，另外17次在全局Top-30落选。H1据此判断B：当前文档覆盖的主要直接瓶颈在上下文构建阶段。直接向量Chunk分支虽有漏召，完整图候选已包含这些Gold文档。', '',
'## 受控干预与预算','',
'A为clean trace逐字相同的Original Context；B保留原Gold行、补入全部可映射Gold文档的所有索引Chunk，替换非Gold行；C在相同行号用非Gold原文前缀替换。填充、平衡材料均为已有原文，逐行组成记录在contexts.json。非Gold材料只是候选背景，不能保证语义不关键；因此B-C估计的是当前这套替换策略的效果，不能解释为单一Gold句子的纯效应。', '',
'问题、Entities、rag_response Prompt、Multiple Paragraphs、agnes-2.5-flash、temperature=0、max_tokens=4096均一致。六种ABC排列各5题，题序固定种子随机；每组每题新生成一次，A未混用历史答案。Gold答案和评判不发送给模型。', '',
f'30/30题三组完整Prompt按o200k等长，B/C替换行号及起始token偏移30/30精确相等；A/B位置精确相等{v["counts"]["exact_AB_positions"]}/30。三组均保留30条Sources。B全部Gold索引Chunk逐字完整，A/C Gold覆盖相同。Gold补齐可在现有本地预算内完成，故当前容量不是必须丢弃Gold的理由。', '',
f'服务端tokenizer不可用，不能声称远端严格等token：B/C实际prompt_tokens相对差均值{pct(a["provider_BC_relative_difference_mean"])}, 最大{pct(a["provider_BC_relative_difference_max"])}；{a["BC_provider_length_within_one_percent"]}/30题差异≤1%。详见analysis.json.length_audit。这是长度控制的残余混杂。', '',
'## 总体结果','',
'所有统计限定于H1预选的30题，不外推为全部66题或整个数据集效果。EM/F1直接复用reproduce/evaluate_results.py，对完整原始生成答案计算；不抽取Yes/No，不改变归一化。', '',
'|组|Answer EM|Answer F1|Gold文档macro Recall|任务正确|答案完全受支持|正确且完全受支持|',
'|---|---:|---:|---:|---:|---:|---:|']
for arm in 'ABC':
    x=a['aggregate'][arm];s=a['semantic']['aggregate'][arm]
    lines.append('|'+arm+'|'+'|'.join(pct(z) for z in [x['EM'],x['F1'],x['Gold_Evidence_Recall'],s['task_correct'],s['fully_supported_answer'],s['correct_and_supported']])+'|')
lines+=['','任务及支持性由单一助手对实际Context和原文作source-based复核，组别标签在阅读包中隐藏，但可从内容推断；不是独立盲评或人工Gold。task=correct要求目标事件、人物及比较正确，不能只碰巧答对极性；额外实质性日期错误可使support降为部分支持。缺证弃答、部分正确、不确定单列。全部90条理由、请求与答案哈希可复核。', '',
'三组EM均为0，并不代表全部回答事实错误：完整长段落与短Gold标签无法精确相等，词面F1也受回答长度影响。原指标原样保留，任务正确率作为单独的次级source-based评价，不冒充原EM/F1。', '',
'|组|任务判定计数|','|---|---|']
for arm in 'ABC':lines.append(f'|{arm}|{json.dumps(a["semantic"]["verdict_counts"][arm],ensure_ascii=False)}|')
lines+=['','|组|支持性判定计数|','|---|---|']
for arm in 'ABC':lines.append(f'|{arm}|{json.dumps(a["semantic"]["support_verdict_counts"][arm],ensure_ascii=False)}|')
lines+=['','## 配对效果与区间','',
'B-A为B减A，B-C为B减C，差值单位百分点。95% CI为按问题配对bootstrap 20,000次percentile区间；双侧配对符号置换100,000次（离散二值率使用精确检验）。EM/F1四项主检验Holm校正；三项source-based指标的两种主对比另作六项Holm校正。C-A为描述性对照，未校正。CI未作多重校正、并非精确检验的反演，排零不能代替校正p值判断；CI没有覆盖同题重复生成方差。', '',
'|对比|指标|差值pp|95% CI pp|改善/退化/不变|p|Holm p|',
'|---|---|---:|---|---|---:|---:|']
for x in a['effects']+a['semantic']['effects']:
    lines.append(f'|{x["comparison"]}|{x["metric"]}|{pp(x["delta"])}|[{100*x["ci95"][0]:.2f}, {100*x["ci95"][1]:.2f}]|{x["improved"]}/{x["degraded"]}/{x["unchanged"]}|{x["p_raw"]:.6f}|'+(f'{x["p_holm"]:.6f}' if 'p_holm' in x else '—')+'|')
lines+=['','F1的B-C Monte Carlo主检验接近阈值，因此在查看结果后补做全部符号组合的精确置换数值敏感性核查（不替换预设主检验，不新增生成）。精确p不含Monte Carlo抽样误差；结果如下：','',
'|对比|指标|精确p|精确Holm p|','|---|---|---:|---:|']
for x in a['exact_primary_p_sensitivity']:
    lines.append(f'|{x["comparison"]}|{x["metric"]}|{x["p_raw"]:.8f}|{x["p_holm"]:.8f}|')
lines+=['','## 补齐Gold与充分证据','',
'B的Gold Recall=100%仅说明原标注文档完整可见。预先源文审查已标记Q2、Q7、Q11、Q35、Q56：邀请角色/接受措辞、未出现明确blog、邀请与实际用餐日期、计划jam与已发生会面等问题。Q7/Q56全部映射Gold仍没有明确blog原文。Q29的已在香港拍照可独立证明去过香港；不需要每份旅行计划都到位。Q9中非Gold五月暂停也可证明三月邀请早于暂停，不能把C或A中的有效替代证据当成幻觉。', '',
'这些题保留在全30题统计；预先标记之外的25题敏感性分析如下，未另做多重校正，应视为探索性：','',
'|对比|指标|n|差值pp|95% CI pp|改善/退化/不变|p|',
'|---|---|---:|---:|---|---|---:|']
for x in a['semantic']['clear_source_subset_effects']:
    lines.append(f'|{x["comparison"]}|{x["metric"]}|{x["n"]}|{pp(x["delta"])}|[{100*x["ci95"][0]:.2f}, {100*x["ci95"][1]:.2f}]|{x["improved"]}/{x["degraded"]}/{x["unchanged"]}|{x["p_raw"]:.6f}|')
lines+=['','## 真实逐题案例','',
'以下摘录来自保存的响应，完整答案、上下文及逐条判定见per_query_results.json和review_packets.json。']
for qid in ['19','59','48','52','3','9','7','56']:
    r=next(r for r in rows if r['query_id']==qid)
    lines += ['',f'### Q{qid}：{r["question"]}','',f'原Gold答案：{r["gold_answer"]}']
    for arm in 'ABC':
        x=r[arm];review=x['source_review']
        lines += ['',f'**{arm}** Gold Recall={pct(x["evidence_recall"])}；EM={x["EM"]:.4f}、F1={x["F1"]:.4f}；{review["task_verdict"]}/{review["support_verdict"]}。',
            '',x['answer'][:650].replace('\n',' ')+'（完整回答见逐题文件）','',review['rationale']]
lines+=['','## 对核心问题的判断','']
primary=[x for x in a['effects'] if x['comparison'] in ['B-A','B-C'] and x.get('p_holm',1)<.05 and x['delta']>0]
sem=[x for x in a['semantic']['effects'] if x['comparison']=='B-C' and x.get('p_holm',1)<.05 and x['delta']>0]
lines += [f'原始EM/F1四项主检验中，正向且Holm p<0.05的项目数为{len(primary)}/4。B-C的source-based三项指标中，正向且校正显著的项目数为{len(sem)}/3。不能把Gold Recall必然上升直接当作答案因果改善。', '']
if any(x['comparison']=='B-C' for x in primary):
    robust=any(x['comparison']=='B-C' and x['p_holm']<.05 for x in a['exact_primary_p_sensitivity'])
    lines += [('指定词面F1在B-C的预设Monte Carlo检验下达到0.05阈值，但精确置换Holm p略高于0.05，因此相对Placebo的词面显著性不稳健。' if not robust else '指定词面主指标在B-C对照下存在校正后显著改善。')+'任务正确性的单助手复核显著改善，而整段回答完全受支持及正确且完全受支持的精确检验未显著。因此只支持“补回有助于任务正确性”，尚不能确认正确性与完整证据支持性同时显著改善。','']
elif sem:
    lines += ['按指定原始EM/F1，尚不能确认补回显著改善答案评分；单助手source-based复核则观察到相对Placebo的显著改善。结论应表述为“语义/支持性层面有条件支持，原始主指标未证实”，不能把二者合并成无条件成功。','']
else:
    lines += ['相对Placebo未获得校正后显著的正向主指标或source-based效果。当前实验不足以确认“补回Gold会显著改善正确性与支持性”，即使Gold文档召回已补齐。','']
for comparison in ['B-A','B-C']:
    for metric in ['F1','task_correct','correct_and_supported']:
        x=next(x for x in a['effects']+a['semantic']['effects'] if x['comparison']==comparison and x['metric']==metric)
        lines.append(f'{comparison} {metric}：{pp(x["delta"])}pp，95% CI [{100*x["ci95"][0]:.2f}, {100*x["ci95"][1]:.2f}]，改善/退化/不变={x["improved"]}/{x["degraded"]}/{x["unchanged"]}；Holm p={x.get("p_holm",x["p_raw"]):.6f}。')
lines+=['','H1的瓶颈定位仍为B（上下文构建）：Gold在有效候选阶段已可得、之后筛选丢失，且预算容得下。H2进一步测试该丢失的答案后果；其显著性和幅度以上表为准。单次生成、30题条件队列、远端长度残差、非Gold潜在替代支持及单助手语义评判，限制了更广泛的因果推广。', '',
'## 调用与完整性审计','',
f'共{a["calls"]["physical_attempts"]}次尝试，{a["calls"]["successful"]}份唯一成功响应，{a["calls"]["failed"]}次失败：Q73/B HTTP429、Q19/A连接拒绝。两次均获用户逐次明确授权补发；成功响应从不重发。最初并发阶段后降至单并发20秒启动间隔。实际usage={json.dumps(a["calls"]["usage"])}；金额未提供，不估算。三组截断数='+str({x:a['aggregate'][x]['truncated'] for x in 'ABC'})+'。', '',
f'响应reported model计数={json.dumps(a["reported_models"])}。所有请求使用同一模型标识；服务商内部版本不可核实。生成跨2026-10-16/17两次会话，同题跨UTC日期的题目={a["cross_UTC_date_question_ids"]}，其余题三组在同日完成；此调度限制保留在原始时间戳审计中。', '',
'validate.py校验全部成功payload与计划一致、A逐字等于原轨迹、全部Gold索引Chunk在B逐字完整、C材料非Gold、B/C位置及本地长度匹配、90个成功请求唯一、源文输入哈希未变化、90条复核绑定到请求及答案。manifest.json保存输入与产物SHA256。', '',
'## 离线复现','',
'已有回执可直接重算，无需再次调用模型或检索：', '',
'```powershell',
'& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/bind_review.py',
'& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/analyze.py',
'& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/validate.py',
'& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/make_report.py',
'& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/validate.py',
'```','',
'plan.json及contexts.json为实际发送计划和替换明细；responses为90份最终回执；initial_receipts及attempts保留全部请求轨迹；per_query_results.csv/json为逐题三组评分；analysis.json为区间、检验、usage及长度；source_audit.json为回答生成前的充分性审查；source_based_review.json为回答后逐条复核。']
(e.BASE/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Saved REPORT.md')
