"""Render the final research report only from sealed complete measurements."""
from pathlib import Path
import run_generation as g

NAMES={'Original':'Original MiniRAG','Global':'Global Top-30','Adaptive':'Adaptive Quota','MMR':'MMR','Coverage':'Coverage Greedy'}
def pct(x):return f'{100*x:.2f}%'
def pp(x):return f'{100*x:+.2f}'
def interval(r):return '['+', '.join(f'{100*v:+.2f}' for v in r['ci95'])+']'
def table(headers,rows):return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])

def main():
    a=g.read(g.RUN/'answer_analysis.json'); assert a['status']=='COMPLETE'
    valid=g.read(g.RUN/'final_validation.json'); assert valid['status']=='PASS'
    rows=g.read(g.RUN/'per_query_answers.json');mech=g.read(g.RUN/'failure_mechanism_analysis.json')
    methods=list(NAMES); effects=a['effects'];summaries=a['summaries']
    get=lambda subset,m:next(r for r in summaries if r['subset']==subset and r['method']==m)
    eff=lambda subset,m,metric:next(r for r in effects if r['subset']==subset and r['method']==m and r['metric']==metric)
    source=g.read(g.RUN/'mechanism_source_inputs.json');witness=g.read(g.RUN/'witness_membership_audit.json')
    budget=g.read(g.RUN/'budget_witness_audit.json'); sensitivity=g.read(g.RUN/'parameter_sensitivity.json')
    clustered=g.read(g.RUN/'cluster_sensitivity.json')
    reviewer=g.read(g.RUN/'reviewer_sensitivity.json')['summaries']
    losses=g.read(g.RUN/'selection_loss_audit.json')
    literature=(g.BASE/'LITERATURE_AUDIT.md').read_text(encoding='utf-8')
    out=['# H3 最终问答验证与科研问题分析','',
      '2026-10-17。范围：MiniRAG + LiHua-World 的既有66道Multi问题。本文所有答案指标来自实际返回结果与封存后的盲评，不将离线Recall当作问答正确率。',
      '', '## 1. 结论', '',
      mech['headline'],
      '', '建议：**调整研究问题，继续做受控诊断；目前不足以提出新算法。** 本轮能够验证选择实例的效果、重复丢失和答案错误，但不能据此证明跨事件依赖模型必需。参数敏感性、标注歧义、已有图打分实现、证据使用失败和直接相关先行研究均是需要排除的竞争解释。',
      '', '## 2. 执行、预算与盲评', '',
      f"330个题×方法逻辑结果对应325个唯一payload；精确复用30份H2响应，新生成295份。实际新请求尝试{a['calls']['new_attempts']}次，保留失败日志{a['calls']['failed']}份；首次13次超时/SSL失败按用户专项授权各补发一次。成功payload不重发。原模型agnes-2.5-flash、原Prompt、temperature=0、max_tokens=4096保持一致；没有重跑检索、embedding或修改MiniRAG算法。",
      '',
      '所有正式生成使用冻结的token_cap上下文：同题的Entities、问题及模板不变，最多30个完整Chunk，完整Prompt的本地o200k Token不超过Original。它是同上限控制，**不是精确等长控制**；选择器也会改变长度、顺序和证据位置，特别是Coverage使用较短片段。因此效果归因是整个选择策略实例，不能归因于单一“覆盖/多样性”因素。保留provider usage与本地Token数供审计。',
      '',
      table(['方法','冻结操作定义'],[
        ['Original','原生每锚点Top-3，再原生全局Top-30；Context逐字复现'],
        ['Global','取消每锚点Top-3，展开同一有效Counter，再按原生全局分数选取'],
        ['Adaptive','保持原中间总配额，每锚点至少1；权重为锚点分数×exp(候选归一化熵)，按权重/(已分配+1)动态分配'],
        ['MMR','Global池，0.5×归一化原生相关性−0.5×与已选块最大BGE-M3余弦；向量来自旧索引'],
        ['Coverage','覆盖问题锚点及一跳邻居，邻居权重0.5×锚点分数/sqrt(度数)，乘候选内IDF；按新增覆盖/序列化行Token贪心']]),
      '',
      'Global/Adaptive按排序跳过放不下的完整块；MMR/Coverage从预算可行候选中逐步选择。参数在正式选择前冻结；Gold映射只在选择结果冻结后用于评价。具体公式、tie break与±64 Token边界精确校验见H3协议和select.py。',
      '',
      '逐题校验：66/66题的全部映射Gold文档均在固定的有效图Counter候选池，包括19道共同未判正确题。因此这些固定池实验中的Gold文档丢失不是“从未进入候选”。该候选口径包含图扩展，不能等同于单独的直接向量Top-30，也不能外推为一般初始检索已无问题。',
      '',
      '每个唯一答案均由两个互不读取对方结果的模型上下文盲评；输入仅含随机case_id、问题、答案、实际Context（包括Entities摘要）与参考原文，不含方法名、Recall、原qid或旧H2判分。所有类别分歧由第三个隔离上下文盲化仲裁。判定封存后才连接方法映射。同payload共享一次生成和判定，分析仍按问题配对。评审为同模型家族的独立上下文，未进行人类专家或不同模型复核；内容可能暗示策略，不能称完全双盲或独立人类真值。',
      '',
      f"双评覆盖325/325，仲裁{a['review_seal']['adjudicated']}项。判分理由、原文见证、参考疑点、置信度和答案哈希均保存。",
      '',
      table(['判定一致性（仲裁前）','一致率','Cohen κ'],[[k,pct(v['agreement']),f"{v['kappa']:.3f}" if v['kappa'] is not None else 'NA'] for k,v in a['agreement'].items()]),
      '',
      table(['方法','第一评正确率','独立第二评正确率','第一评完整支持率','独立第二评完整支持率'],[
        [NAMES[m]]+[pct(next(r for r in reviewer if r['subset']=='all_66' and r['method']==m and r['reviewer']==rv)[metric]) for metric in ['task_correct','fully_supported'] for rv in ['primary','secondary']] for m in methods]),
      '',
      'task_correct仅计correct；partial、incorrect、abstain、uncertain均未计为正确，且分别列出，避免把所有未答对说成“确定答错”。fully_supported要求实际Context支持答案所有实质性事实，包括日期、事件状态等；忠实弃答另计，不作为完整支持答案。correct_and_supported要求两者同时成立。这些支持率衡量实际答案的支持性，不是经专家穷尽证明的“上下文充分率”。原始Answer EM/F1直接评价完整原回答，不抽取Yes/No或改写日期，保持现有评价器。',
      '', '## 3. 全部66题的最终指标', '',
      table(['方法','任务正确率（题数）','Answer F1','Answer EM','Gold宏Recall','Gold微Recall','Gold完整题','答案完整支持率','正确且完整支持'],[
        [NAMES[m],f"{pct((s:=get('all_66',m))['task_correct'])} ({round(66*s['task_correct'])}/66)",pct(s['F1']),pct(s['EM']),pct(s['Gold_Recall']),pct(s['gold_micro_recall']),f"{round(66*s['Gold_complete'])}/66",pct(s['fully_supported_answer']),pct(s['correct_and_supported'])] for m in methods]),
      '',
      'Gold口径：66题共163个原始证据单元，按题内支持文档去重后162个Gold引用；Q73重复时间戳只计一次。Original命中122/162，遗漏40个去重引用，micro Recall=75.31%；77.17%是先逐题算Recall再平均的macro Recall。30道上下文证据丢失题共88个去重引用，命中48、遗漏40；不能用162×(1−77.17%)反推遗漏数。',
      '',
      '原Prompt要求Multiple Paragraphs，而许多参考答案只有Yes/No、姓名或紧凑日期；完整回答的词级F1会受长度与日期书写格式强烈影响，EM则要求整个归一化Token序列相同。因此同时报告预先定义的盲评任务正确率，但不事后抽取短答案来提高EM/F1，也不将这两类指标混用。',
      '',
      table(['方法','correct / incorrect / partial / abstain / uncertain','仅将uncertain视为可能正确的上界'],[[NAMES[m], ' / '.join(str((s:=get('all_66',m))['task_verdict_counts'].get(k,0)) for k in ['correct','incorrect','partial','abstain','uncertain']),pct(s['uncertain_correctness_upper_bound'])] for m in methods]),
      '', '### 配对比较与统计显著性', '',
      '预先固定的主检验族为四方法对Original的任务正确率与Answer F1共8项，Holm校正。二值用双侧精确McNemar（条件符号检验），F1用100,000次配对符号置换；95%差值区间按问题配对bootstrap20,000次，seed=20261017。区间未做多重校正；显著性以校正p<0.05判断。只有一轮模型生成，区间不涵盖生成重采样或评审误差，样本来自单一66题数据集。',
      '',
      table(['对Original','指标','差值(pp)','95% CI(pp)','改善/退化/不变','原始p','Holm p'],[
        [NAMES[m],metric,pp((r:=eff('all_66',m,metric))['delta']),interval(r),f"{r['improved']}/{r['degraded']}/{r['unchanged']}",f"{r['p_raw']:.6g}",f"{r['p_holm']:.6g}"] for m in methods[1:] for metric in ['task_correct','F1']]),
      '',
      '完整支持率为单独的4项次级Holm检验族；不得用Gold Recall差值替代答案支持性的显著性。',
      '',
      table(['对Original','完整支持率差(pp)','95% CI(pp)','改善/退化/不变','次级Holm p'],[
        [NAMES[m],pp((r:=eff('all_66',m,'fully_supported_answer'))['delta']),interval(r),f"{r['improved']}/{r['degraded']}/{r['unchanged']}",f"{r['p_holm']:.6g}"] for m in methods[1:]]),
      '',
      '重复题敏感性：Q27/Q74的问题文本相同，Q28/Q75的问题文本及各方法payload均相同。主结果保留66题口径；另将相同问题归为64个簇，整簇bootstrap和符号置换，保持66题加权差值。该分析在查看汇总效果前因数据审计补充，属于协议后的敏感性检查。',
      '',
      table(['对Original','簇敏感性正确率95% CI(pp)','簇敏感性主族Holm p'],[
        [NAMES[m],interval((r:=next(x for x in clustered['rows'] if x['method']==m and x['metric']=='task_correct'))),f"{r['p_holm']:.6g}"] for m in methods[1:]]),
      '', '## 4. 预定义H1证据丢失30题子组', '',
      '此子组用于解释H1/H2，不作为选择器输入，也不替代全部66题。下面的差值与p为探索性、未多重校正；不能只报这个子组的优势。',
      '',
      table(['方法','任务正确率','F1','Gold宏Recall','Gold完整题','完整支持率','正确且支持'],[
        [NAMES[m],pct((s:=get('h1_loss_30',m))['task_correct']),pct(s['F1']),pct(s['Gold_Recall']),f"{round(30*s['Gold_complete'])}/30",pct(s['fully_supported_answer']),pct(s['correct_and_supported'])] for m in methods]),
      '',
      table(['对Original','正确率差(pp)','95% CI(pp)','改善/退化/不变','探索性原始p'],[
        [NAMES[m],pp((r:=eff('h1_loss_30',m,'task_correct'))['delta']),interval(r),f"{r['improved']}/{r['degraded']}/{r['unchanged']}",f"{r['p_raw']:.6g}"] for m in methods[1:]]),
      '',
      'H2原先的70.00%与Placebo26.67%来自另一批上下文干预及先前单次源文判定。本轮重新盲评复用的Original答案，没有把旧H2语义标签当新真值；不能把不同评审流程的差值直接当跨实验可比效果。H2仍支持“补证据可能有用”的干预方向，但未证明Gold全齐就是充分证据，也未证明本轮任一无Gold方法能复现该增益。',
      '', '## 5. 共同失败：分类、原文和竞争解释', '',
      mech['scope_explanation'], '',
      table(['集合（分母66题）','题数','qid'],[[k,len(v),', '.join('Q'+q for q in v)] for k,v in a['common_failure_sets'].items()]),
      '', mech['classification_markdown'],
      '',
      '在五方法共同Gold不完整的19题中，25个去重Gold引用被全部五种方法共同遗漏，Gold均已进入有效候选池。按问题信息需求互斥分类：12题为两个日期事件的先后/间隔比较，2题为独立信息汇总，2题可由单条介绍/邀请对话回答，1题为单事件日期查找，2题的博客前提未由映射原文证实。这里描述的是需求结构，**不是自动认定的因果失败类别**。时间先后不等于事件间因果关系。',
      '',
      '按问题形式人工清点，全部66题中已有49题（74.24%）要求先后或时长比较；共同Gold不完整集合中为12/19（63.16%）。因此“很多失败题涉及时序”本身不能证明这类问题更容易失败，更不能证明跨事件依赖是特异性瓶颈。该清点不是必要跳数验证，数据集Multi标签也不保证每题确实需要多条证据。',
      '',
      f"对其中可核对的17题，人工列举的完整原文见证组合均能装入Original的同题完整Prompt Token上限（{budget['feasible']}/{budget['n']}），并保留固定模板与Entities。该oracle测试不参与推理、不发送新生成，不是可部署选参结果；见证集合未声称穷尽，实体摘要也可能含额外证据。说明总Token数并非这些题不可解决的容量障碍，但识别正确事件、摆脱30个槽位限制或替换冗余证据仍有难度。",
      '',
      'Gold完整与答案正确性的交叉计数（每方法66题）进一步分离选择失败和利用/标注问题：', '',
      table(['方法','Gold齐且答对','Gold齐但未答对','Gold不齐但答对','Gold不齐且未答对','答对但非完整支持'],[[NAMES[r['method']],r['gold_complete_task_correct'],r['gold_complete_task_not_correct'],r['gold_incomplete_task_correct'],r['gold_incomplete_task_not_correct'],r['correct_but_not_fully_supported']] for r in a['gold_answer_contingency']]),
      '',
      '“Gold齐但未答对”不能单凭计数全部归因于LLM推理：原文也可能未充分回答、有参考歧义或事件定义不一致。反之“Gold不齐但答对”可能使用合法替代证据或图摘要，也可能猜中结论，需结合支持标签看。',
      '',
      '案例中的rank>30仅说明原生评分低排，不能证明该文档语义相关性天然低，也不能据此证明只有联合依赖模型才能召回。时间比较往往需要两个事件的日期，但两条独立相关段落加普通时间比较同样可以完成；本轮没有进行依赖边必要性的干预。',
      '',
      '另对这19道共同未判正确题逐方法、逐遗漏Gold文档检查冻结的候选排名与fixed_30/token_cap差别，共158个“题×方法×遗漏文档”单元；同一Gold可被不同方法重复计入，不能与H1的40次去重遗漏混用。以下分类诊断的是文档保留机制，不是答案错误的排他因果分类。',
      '',
      table(['冻结轨迹中的丢失机制','题×方法×文档单元数'],[[k,v] for k,v in losses['counts'].items()]),
      '',
      '其中唯一“fixed30保留而同上限token_cap丢失”的单元为Global Q55的20260301_10:00（原生rank24）：前面片段先占预算，打包跳过目标。完整目标见证组合本身能够装入预算，因此这是打包次序/替换问题，而非总容量不足。其余单元在不约束Token、仅30槽位时也未保留。对MMR/Coverage，fixed30本身的失败仍可能来自其代理目标及30槽位，不等同于已证明依赖缺失。',
      '', '### 真实案例', '', mech['cases_markdown'],
      '', '### 选择器代码机制与参数诊断', '',
      '共同方法并非五套彼此独立的检索系统：它们共享候选池、实体锚点和原生全局相关性。Global仅取消每锚点Top-3；Adaptive/MMR/Coverage是协议定义的具体实例，不能代表所有同类算法。原代码`minirag/operate.py:1124`的path2chunk累积node_chunk_id后实际使用最后的count_dict截取；`operate.py:1220`的kwd2chunk含首锚点加权及首个直接检索块触发score*=10后在同一路径内传播的行为。H3按既有实现复现，未修复这些机制。消融未覆盖这些公共因素，故不能从共同失败推导依赖模型必需。',
      '',
      '已定位的具体反例：Global Q10将March18 Sunday歌曲讨论排在31，30块实际17466 Token，加入该Gold后17719仍低于17922上限，却违反30个槽位；Adaptive Q61给LIHUA配额77，CENTRALPERK/STUDIO各1，使其锚点rank3订位证据被挡；MMR Q13在第二步选择Global rank324的大段游戏对话，挤掉rank23/26的高蛋白面包/活动证据；Coverage Q10偏好45 Token的配送通知（单位Token覆盖增益.13195），两条目标歌曲证据为.04690/.02646，选满30短块却只用约30.45%的原Prompt Token。这些都是排序、代理目标、配额和槽位的可复现解释，不是跨事件因果关系缺失的直接证据。',
      '',
      '事后参数敏感性只重排既有候选，没有生成新答案；网格在诊断运行前保存，但在已知H3离线结果之后制定。不能把下表最优值冒充无Gold选参的正式成绩。',
      '',
      table(['家族','参数','宏Gold Recall','Gold完整题/66'],[[r['family'],r['parameter'],pct(r['macro_recall']),r['complete']] for r in sensitivity['summaries']]),
      '',
      'Adaptive熵指数从1改为0，即仅按锚点分数分配，宏Recall由68.56%变为80.54%；MMR λ从.5改为.9为78.07%，λ=1精确退化为Global。Coverage减小邻居权重仍低于Original。参数变化足以解释部分负结果，但没有参数网格的答案生成、独立验证集选参或强依赖方法对照；既不能宣称调参已经解决问题，也不能宣称调参无效。',
      '', '## 6. 文献核查与创新边界', '',
      literature.split('\n\n',2)[2].split('额外已打开')[0].strip(),
      '', '## 7. 对Q1–Q6的回答', '',
      mech['research_answers_markdown'],
      '', '## 8. 最多两个候选科学问题及创新风险', '',
      '1. **重复事件和参考证据不唯一时，如何可靠评估固定预算证据包是否保留了问题指定的事件见证？** 本轮有相似事件替代、Gold冗余/博客前提疑点和单事件查找失败，支持先把事件身份与充分性评价澄清。创新风险：Sufficient Context、EventRAG及既有时序QA已覆盖大量相关概念；若只是增加时间标签、构造一个充分性评分或纠正少量数据，算法创新不足。当前仅是待验证的评估/研究问题。',
      '',
      '2. **在固定候选和实际Token/槽位约束下，能否以无Gold信号区分“补齐目标事件见证”与“提高泛化相关性/实体覆盖”？** Q73单日期、Q36独立列表与时间比较共同低排证据，为问题提供多类型实例。创新风险：Beam Retrieval、G-Retriever、MORSE已研究条件化、连通子图和互补集合优化；必须先用统一预算、验证集选参和相同候选对照它们，才能定位更窄的差距。当前数据没有证明依赖关系建模是必要或图特有的。',
      '',
      '最终建议是**调整研究问题**：保留“证据选择与答案支持性”的经验问题，放下“这些负结果已证明必须建模跨事件依赖”的预设。先解决标注与事件定义、公共评分/配额参数的竞争解释及相关强基线的公平对照，再决定是否设计新算法。本轮未提前设计新模型。',
      '', '## 9. 文件、Token审计与复现', '',
      f"新成功请求usage：{a['calls']['new_usage']}。含复用的325份唯一响应usage：{a['calls']['unique_response_usage_including_reused']}。失败请求的服务端处理/Token/费用未知，不以成功usage代替真实账单。实际返回model字段：{a['calls']['reported_models']}；finish_reason=length的逻辑回答{a['calls']['truncated_logical']}份。",
      '',
      f"完整性校验PASS：{valid['protected_h3_artifacts']}份冻结H3产物与{valid['protected_h1_h2_inputs']}份H1/H2保护输入哈希保持不变，330个结果与325份响应、两个盲评及仲裁结果链接一致，同题预算违例0，66题有效候选均已包含全部映射Gold。仓库原有未提交改动不归因于本轮；本轮未改动MiniRAG原算法。",
      '',
      '- `experiments/h3_selectors/runs/v1/generation_plan.json`：冻结请求与上下文。\n- `experiments/h3_answer_validation/runs/v1/attempts/`、`responses/`：逐次请求、原始响应、usage、失败日志。\n- `authorization.json`、`authorization_extension.json`、`execution_audit.json`：授权范围与次数审计。\n- `blind/`、`reviews/`、`review_seal.json`：盲评输入、双评、仲裁和封存哈希；`blind_key_PRIVATE.json`仅分析阶段连接方法。\n- `per_query_answers.json`、`.csv`、`answer_analysis.json`：330个逐题方法结果、配对统计、所有分组。\n- `failure_mechanism_analysis.json`、`mechanism_source_inputs.json`、`mechanism_case_bundles.json`、`selection_loss_audit.json`、`witness_membership_audit.json`、`budget_witness_audit.json`：真实原文、分类、逐文档丢失机制、见证与预算测试。\n- `parameter_grid.json`、`parameter_selections.json`、`parameter_sensitivity.json`：事后参数诊断。\n- `reviewer_sensitivity.json`、`cluster_sensitivity.json`：评审差异及重复问题分簇敏感性。\n- `final_validation.json`、`artifact_manifest.json`：最终校验及文件哈希。',
      '',
      '复现已有结果（不发送请求、不重跑检索；在仓库根目录使用既有minirag环境）：', '',
      '```powershell\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/audit_execution.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/finalize_reviews.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/analyze_answers.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/reviewer_sensitivity.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/cluster_sensitivity.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/analyze_mechanisms.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/validate_final.py\n& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/make_research_report.py\n```',
      '',
      '参数诊断与见证预算也可分别运行对应同名脚本，均只读既有候选/原文。盲评记录属于人工式模型语义判定，不能通过确定性脚本重现完全相同的判断；原始判定、仲裁和理由已保存可审计。生成脚本含外发请求，仅在明确授权与次数约束下使用，不属于上述本地复现命令。', '']
    target=g.ROOT/'experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md'
    target.write_text('\n'.join(out),encoding='utf-8')
    print('Wrote',target)

if __name__=='__main__':main()
