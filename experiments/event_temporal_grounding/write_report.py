"""Assemble real saved results with an explicitly reasoned research verdict."""
import argparse
from collections import Counter
from pathlib import Path
import experiment as e

METHODS=['Original','Structured','Verification','Combined']

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--verdict',choices=['A','B','C'],required=True);ap.add_argument('--rationale',type=Path,required=True);args=ap.parse_args()
    a=e.read(e.RUN/'analysis.json');d=e.read(e.RUN/'diagnostics.json');audit=e.read(e.RUN/'final_artifact_audit.json');target=e.read(e.RUN/'native_target_sensitivity.json')
    assert a['status']=='complete_automatic_labels_but_invalid_primary_evaluation' and not a['conflicts'] and not a['problems']
    assert not audit['unsettled_api_attempts'] and not audit['missing_final_cases'] and not audit['source_check_errors']
    lines=['# 多跳 RAG 事件与时间证据一致性：最小验证实验','', '实验启动：2026-10-19；报告完成：2026-10-20；固定 TinyBERT 最终Context；全66题；未修改MiniRAG核心。','', '## 结论', '',f"**本轮选择 {args.verdict}。**",'',args.rationale.read_text(encoding='utf-8').strip(),'']
    def table(headers,rows):
        clean=lambda x:str(x).replace('|','/').replace('\n',' ')
        lines.extend(['| '+' | '.join(map(clean,headers))+' |','| '+' | '.join(['---']*len(headers))+' |'])
        lines.extend('| '+' | '.join(map(clean,row))+' |' for row in rows);lines.append('')
    def fraction(v):
        return f"{v['count']}/{v['denominator']} ({100*v['rate']:.1f}%)" if v.get('denominator') else '未测'
    def mainmetric(m,k):return fraction(a['metrics'][m][k]['full_cohort'])
    lines+=['## 关键验证结果：同源评分器未通过原文检查','', '四组推理已经执行，评价却未通过效度检查。下面不是普通的评审意见分歧：同源终审直接忽略了可以逐字核对的反例，不能承担可信的效果终点。','']
    table(['匿名样本对应组','同源终审标签','原文反证/未获支持的断言'],[
        ['Q3 Structured/Combined','correct / fully_supported','将2月4日一般训练计划调整替代后来的具体Thursday改期；此项依赖明确的目标事件解释。'],
        ['Q10 Verification','correct / fully_supported','否认推荐前的Sunday选歌讨论，但6月24日Source10早于6月25日Source0；不能额外要求同线程或因果。'],
        ['Q49 Combined','correct / fully_supported','Source4是午餐前提醒，不证明午餐发生；Sources7/25/0存在更早晚餐接受，反驳“下一次是9月30日”。'],
        ['Q29 Verification','correct / fully_supported','Source3是询问稍后见面分享照片，不能支持答案中的“12月28日已经见面”。'],
        ['Q22 Structured','correct / fully_supported','新增“首次Jaime讨论为9月15日”，漏掉Source4在9月2日的Jaime讨论；目标范围歧义不能支持该first断言。']])
    lines+=['这些反例及完整实际来源保存于judge_validity_audit.json，未篡改原答案或原评分。替代模型目录查询后，尝试对另一个标识`agnes-3.0-pro`做8例盲化校准；仅发出的第1个请求就返回`HTTP403 insufficient_user_quota`，0个有效响应，其余未发送。未重试403，也未更换目的地或绕过额度。不同自定义标识本身也不保证不同底层权重。','', '**因此：已完成全66题四组调用与同源盲评，但没有完成可信的全量独立答案评价。总体任务正确率、完整支持率、错误拒答率及干预收益仍为UNVERIFIED。下面保留失效评分器的实际输出，供复核，不作为已解决问题的证据。**','', '## 四组执行结果与失效的自动评分','',f"已保存{audit['logical_outputs']}/264个可用最终回答，去重为{audit['unique_blind_cases']}个匿名包；全部{audit['final_cases']}包有封存自动标签。结构与源引文字面检查通过不等于语义评分正确。",'', '以下以66为分母，仅复刻自动标签。缺失4项不是已知语义错误；更重要的是，已评分项目也存在系统性误判，所以这些比例和缺失上下界都不是真实正确率的可信界限。完整支持本应要求全部实质断言有原文依据，而同源评审没有可靠执行这一要求。','']
    table(['方法','已标注','自动correct/66','自动完整支持/66','自动联合/66','自动拒答/66','自动错拒/66','充分子集自动拒答'],[[m,a['metrics'][m]['evaluated'],*[mainmetric(m,k) for k in ['task_correct','fully_supported','joint','abstained','unwarranted_abstention']],fraction(a['metrics'][m]['false_refusal_independently_sufficient'])] for m in METHODS])
    lines+=['“充分子集”分母由无答案审计定义，但拒答分子仍来自失效的同源答案评分。自动标注0不能证明真实错误拒答率为0。4项缺失为Structured Q39及其Combined依赖、Combined Q35/Q38，均是输出格式或依赖缺失。','', '## 固定证据与四组干预','', 'Original是同期重跑原Reader模板，使用同一份TinyBERT最终Context；不是历史“未rerank Original”检索条件。历史TinyBERT回答和旧评审仍保留，用于定义6/21诊断分组；不能把历史49/66直接当成本轮配对基线。','']
    table(['组别','实际处理'],[
        ['Original','原Reader Prompt + 冻结Context，一次调用'],
        ['Structured Reasoning','同一Context，显式提取事件、参与者、时间/界限、计划/进行中/完成状态及来源，然后推理'],
        ['Evidence Verification','在Original草稿后，用同一Context逐项核查并最小修订'],
        ['Combined','在Structured草稿后，执行同一个核查与修订步骤']])
    lines+=['生成服务报告的模型标识为`agnes-2.5-flash`，temperature=0，生成/验证max_tokens=4096；底层权重与版本未经独立确认。推理请求没有Gold答案、旧标签、人工改正事件表或评价参考材料。验证器只能看到问题、相同Context及模型草稿。事件表和检查轨迹不进入答案盲评；仅最终答案被评价。','', '泛化的最终章节抽取在主评分之前单独修订：能逐字定位到显式Final Answer等标题的，保存原文后缀、偏移和哈希；不能定位的仍缺失。没有补写事实或依据答案对错筛选格式。严格JSON条件的敏感性结果见下文。','', '## 证据充分性与失败频次','']
    suff=d['sufficiency_distribution'];table(['独立无答案上下文审计','题数/66'],[[k,f'{suff.get(k,0)}/66'] for k in ['sufficient','insufficient','ambiguous']])
    lines+=['这是独立原生AI无答案审计，不冒充人工真值。7题不足为Q0、Q7、Q36、Q38、Q56、Q60、Q80；Q52有前提歧义。典型区别包括群内分享成就不等于发布blog、客户已获得不等于项目已完成、已有两项May供应不等于完整列表。参考资料只帮助识别问题所指与缺项，不能冒充实际检索证据。历史6题均在该审计中判充分；Q22仍存在目标范围条件，严格排除后为57题充分。','', '**下列全队列失败计数也只是失效评分器标签，不是真实失败频次。可由原文直接支持的机制及保守发生题数下界见案例分析；完整真实频率尚未确定。**','']
    table(['方法','充分子集已评价','充分但非correct（含拒答/不确定）','其中incorrect/partial','correct但部分支持'],[[m,d['by_method'][m]['independent_sufficient_evaluated'],len(d['by_method'][m]['sufficient_not_correct_query_ids']),len(d['by_method'][m]['sufficient_incorrect_or_partial_query_ids']),len(d['by_method'][m]['correct_partial_query_ids'])] for m in METHODS])
    table(['方法','正确答案中完整支持','correct但非完整支持（含unsupported/uncertain）'],[[m,f"{a['metrics'][m]['joint']['full_cohort']['count']}/{a['metrics'][m]['task_correct']['full_cohort']['count']}",len(d['by_method'][m]['correct_not_fully_supported_query_ids'])] for m in METHODS])
    scope=d['query_scope_sensitivity'];lines+=['Q22的“集中讨论”由参考所指明确，但Reader原问题没有限定该范围。下面是探索性严格范围敏感性：排除Q22，保留原58题审计不改；充分子集变为57题，历史清晰目标为5题。','']
    table(['排除Q22敏感性','充分子集已审','充分但未correct','充分子集拒答','历史清晰5题correct','历史清晰5题联合'],[[m,v['sufficient_evaluated'],v['sufficient_not_correct'],v['abstained_on_sufficient'],v['historical_clear5_correct'],v['historical_clear5_joint']] for m,v in scope['by_method'].items()])
    labels={'event_identity':'事件身份/跨事件误配','temporal_order':'时间先后','temporal_arithmetic':'时间计算','event_state':'事件状态','evidence_attribution':'证据归属','unsupported_extra':'无依据附加断言','retrieval_gap':'证据不足','reference_ambiguity':'问题/参考歧义'}
    lines+=['下表是充分子集内自动标为非correct的标签计数，不能当作真实错误率；多标签不可相加。','']
    table(['标签',*METHODS],[[label,*[d['by_method'][m]['sufficient_not_correct_issue_counts'].get(k,0) for m in METHODS]] for k,label in labels.items()])
    lines+=['下面同样只是自动correct但非完整支持的标签；同源评审已经漏掉Q29等状态越界，不能依据0计数宣称不存在。','']
    table(['correct但非完整支持：标签',*METHODS],[[label,*[d['by_method'][m]['correct_not_fully_supported_issue_counts'].get(k,0) for m in METHODS]] for k,label in labels.items()])
    lines+=['## 独立盲化与评价可靠性','', '主答案评分使用两个彼此隔离、隐藏方法/qid/旧标签的服务评审A/B；每批至多四种不同问题，不把同一道题的不同方法答案放在一起比较。判定不一致或缺少可验证评分时，用新的匿名源证据仲裁。匿名完全相同的回答只评一次，再映射回逻辑条目。批次与单条补评使用相同rubric，触发补评只依格式或引文可回查性；调用形态并非完全一致，评分误差仍可能与答案长度相关。','', '这两个评审与生成使用相同服务标识，属于独立上下文盲评，**不是跨模型或人工验证**。原生评审协调器曾因额度中断，已保存的少量A/B记录作为审计保留；额度恢复后完成了全66题、无生成答案条件下的原生充分性审计；重点样本的原生答案源审计再次受额度限制，只保留已完成部分并列出缺失。原生运行时未提供可独立核实的精确模型/Token/延迟，不编造相关数值。','']
    table(['主评A/B一致性','一致数/共同有效评价数'],[[k,fraction(v)] for k,v in a['review_agreement'].items()])
    lines += [f"另一次原生重点审计完成{target['unique_cases']}/{target['expected_cases']}个不同匿名回答；与主评在任务、支持或充分性任一字段不同的有{target['disagreement_count']}个。它按用户指定历史分组及Q38/Q39选择，不是全队列随机样本，也不替换或偷偷并入主评分。分歧保存在独立文件，必须同时看实际来源；AI多数票不构成事实真值。目标审计各组已审条目不齐，不能从这些不匹配分母直接计算方法增益。",'']
    table(['独立原生目标审计','方法','已审/组题数','任务correct','完整支持','联合'],[[c,m,f"{v['evaluated']}/{v['n']}",v['correct'],v['fully_supported'],v['joint']] for c,ms in target['metrics'].items() for m,v in ms.items()])
    lines+=['56个独立源审计案例中，任务字段有10例、支持字段有17例与同源终审不同（任一字段19例）；这是分歧率，不是同源误判率。另有上文可核实反例确证了部分假阳性。因此本轮主评分被降级为无效效果测量，没有用AI多数票覆盖原文。所有修订均未反馈推理；本实验是多次先导修订后的探索性验证。','', '## 可复核的成本、延迟与序列化覆盖率','']
    table(['方法','有效输出数','平均输入Token','平均输出Token','平均总Token','平均服务秒','中位服务秒','平均最终答案英文词数'],[[m,a['metrics'][m]['evaluated'],*[f"{a['cost']['by_method'][m][k]['mean']:.1f}" for k in ['prompt_tokens','completion_tokens','total_tokens','latency_seconds']],f"{a['cost']['by_method'][m]['latency_seconds']['median']:.1f}",f"{a['answer_length']['by_method'][m]['answer_english_words']['mean']:.1f}"] for m in METHODS])
    lines+=['Verification/Combined的逻辑成本和延迟包含父草稿；父草稿在实际执行中复用，因此不能把四组逻辑成本相加当成账单。API Token为服务回执值，可能含服务报告的内部推理Token；英文词数不是Token。服务延迟不含排队，不是端到端实验墙钟时间。无法确认的失败计费不写成零，不推测货币价格。','']
    total=a['entire_experiment_cost']['all_service_attempts'];lines += [f"全实验模型请求尝试共{total['attempts']}次；已知总Token {total['known_usage_tokens']['total_tokens']['sum']:,}，{total['unknown_usage']}次usage未知。包含真实失败、授权重试、生成、验证及评分；不含只读目录/TLS诊断、连接前权限拒绝和无法计量的原生审计。阶段明细见附录。",'']
    table(['严格自然语言/JSON序列化（不恢复非JSON最终章节）','有标签','自动correct数','自动完整支持数','自动联合数','缺失'],[[m,v['strict_serialization']['evaluated'],v['strict_serialization']['task_correct'],v['strict_serialization']['fully_supported'],v['strict_serialization']['joint'],v['strict_serialization']['unresolved']] for m,v in d['by_method'].items()])
    lines+=['若后续可信评价发现收益，仍需排除答案长度变化的作用。当前失效标签下九项Holm p均为1，不能证明方法等效或没有效果；更不能证明基本解决。附录保留机械配对统计和CI，但这些区间不涵盖系统性评分偏差，不能用于真实性能推断。','']
    lines.append((e.BASE/'REPORT_DISCUSSION.md').read_text(encoding='utf-8'))
    lines+=['', '## 可复现材料与核查','', '主运行目录：'+str(e.RUN)+'。原始失败与成功回执均保留；成功payload未因传输原因重发。初次指定3项和后续一般失败各最多一次重试的用户授权单独保存。推理、评分和重试阶段的尝试成本分别可查。','', '离线复算（不发送任何模型请求）：','', '```powershell','python experiments/event_temporal_grounding/analyze.py','python experiments/event_temporal_grounding/diagnostics.py','python experiments/event_temporal_grounding/native_target_sensitivity.py','python experiments/event_temporal_grounding/report_tables.py','python experiments/event_temporal_grounding/audit_final.py','```','', '关键材料：','']
    for label,path in [('前次研究分析（Q39在本报告修正）',e.ROOT/'RAG_REASONING_RELIABILITY_ANALYSIS.md'),('初始协议',e.BASE/'PROTOCOL.md'),('冻结输入/核心哈希及生成计划',e.RUN/'plan.json'),('推理输出与回执路径',e.RUN/'outputs.json'),('序列化修订',e.BASE/'SERIALIZATION_ADDENDUM.md'),('评价修订与运行时额度处理',e.BASE/'SERVICE_EVALUATION_ADDENDUM.md'),('全66题逐项结果',e.RUN/'per_query_results.csv'),('同源自动终审（效度失败）',e.RUN/'final_reviews.json'),('评价效度结论',e.RUN/'evaluation_validity.json'),('原文反证及完整来源',e.RUN/'judge_validity_audit.json'),('替代评审校准与403状态',e.RUN/'distinct_calibration_decision.json'),('独立无答案充分性',e.RUN/'context_sufficiency_native.json'),('重点样本独立源审计及分歧',e.RUN/'native_target_sensitivity.json'),('离线统计',e.RUN/'analysis.json'),('最终完整性审计',e.RUN/'final_artifact_audit.json')]:lines.append(f'- [{label}]({path.as_posix()})')
    lines+=['', '完整性审计验证了冻结输入与MiniRAG核心哈希、验证器输入与父草稿对应、字面最终章节抽取、匿名评分包、所有最终源引文及API状态。它不等于人工确认语义评分；同源评价效度失败已另行标记。','', '本地公开Benchmark文件SHA256：`corpus.json = 20b61b5ab84de84a927420c5d265b7ec8d859ae49980699958a787ade9e4d28f`；`MultiHopRAG.json = 03cfb4926461f868684903aadc8024447bdda5bb3f6804741424cce338515bff`。','', '本文的事件身份匹配指检索上下文内的事件指代与绑定，研究范围是RAG证据使用，不是多源知识图谱融合或实体对齐。','', '## 结果附录：失效评分器的原始统计','', (e.RUN/'tables.md').read_text(encoding='utf-8')]
    path=e.ROOT/'RAG_EVENT_TEMPORAL_GROUNDING_VALIDATION.md';path.write_text('\n'.join(lines)+'\n',encoding='utf-8');print('Wrote',path,'bytes',path.stat().st_size)

if __name__=='__main__':main()
