# 多跳 RAG 事件与时间证据一致性：最小验证实验

实验启动：2026-10-19；报告完成：2026-10-20；固定 TinyBERT 最终Context；全66题；未修改MiniRAG核心。

## 结论

**本轮选择 C。**

当前支持 **C：模型/验证器能力、问题与参考标注范围及评价可靠性问题，尚不足以支撑新的事件一致性算法方向**。这里的C是研究推进判断，不是已量化证明66题中某一种瓶颈占多数。

可确证的局部RAG瓶颈是：原文已经包含可用证据，Reader和Verifier仍会替换目标事件、把after解释成同线程/因果、把计划写为完成，或新增没有核验的断言。Q3的Verification能修复核心事件顺序，但又增加过强断言；Q10、Q49在验证后仍有可核实的关系错误；Q29保留了未被原文确认的已完成见面。简单Prompt和单轮检查没有提供可靠保证。这些真实反例不能推出“已有完整验证方法都难以解决”。

本轮最重要的测量结果是**同源答案评审失效**：它把上述数个反例标为correct且fully_supported。独立原生答案审计只完成56/105个匿名案例，其中19例与同源终审至少一个字段不同，17例支持字段不同；这不是可推广的误判率，但结合原文反证已足以否定该评分器的效度。因而57/66、58/66等数字只能作为自动标签记录，不能宣称是真实任务正确率，更不能据此宣布A。可信的全66题干预效果仍未验证。替代评审首次校准请求返回403 insufficient_user_quota，0个有效响应；未继续调用或重试额度拒绝。

无答案的原生上下文审计完成全66题：58充分、7不足、1有歧义；排除Q22隐藏目标范围后的严格敏感子集为57题。这表明“所有失败都因没检索到证据”并不成立，但Context还含跨主题Entities噪声，不能把它等同于干净oracle。完整性审计确认推理没有Gold/旧标签/人工修正事实，MiniRAG核心哈希未变。四组260/264个可用回答和全部回执可复用。

成本与延迟可以真实复核：Verification平均总Token约为Original的2.09倍，成功调用链服务延迟约为2.67倍；目前没有可信的总体收益测量与之配对。失效标签下九项Holm p均为1，也不能用来证明方法等效、没有收益或基本解决。

不支持B的原因很具体：历史错误并非都稳定复现，Q8/Q21本轮原Reader已正确；Q22存在事件范围歧义；只有一个生成服务标识，未完成独立模型重复试验；CoVe的独立核验、SR-RAG符号验证以及事件RAG完整方案没有实证对照。EventRAG、DyG-RAG、E²RAG等还直接覆盖事件与时间一致性，不能把事件表和Verifier本身当作新贡献。

**现阶段没有足够依据立项新的独立算法论文。** 最值得继续的是：先建立可信、无歧义的源证据评价，验证“问题的事件/时间运算符/状态范围是否在核验和最终改写中漂移”能否在公开MultiHop-RAG及真正实现的既有验证基线下复现。优先复用本轮答案，不训练模型，不新建架构，不改MiniRAG核心；只有在独立评价和强基线后仍有稳定剩余问题，才讨论技术创新。

## 关键验证结果：同源评分器未通过原文检查

四组推理已经执行，评价却未通过效度检查。下面不是普通的评审意见分歧：同源终审直接忽略了可以逐字核对的反例，不能承担可信的效果终点。

| 匿名样本对应组 | 同源终审标签 | 原文反证/未获支持的断言 |
| --- | --- | --- |
| Q3 Structured/Combined | correct / fully_supported | 将2月4日一般训练计划调整替代后来的具体Thursday改期；此项依赖明确的目标事件解释。 |
| Q10 Verification | correct / fully_supported | 否认推荐前的Sunday选歌讨论，但6月24日Source10早于6月25日Source0；不能额外要求同线程或因果。 |
| Q49 Combined | correct / fully_supported | Source4是午餐前提醒，不证明午餐发生；Sources7/25/0存在更早晚餐接受，反驳“下一次是9月30日”。 |
| Q29 Verification | correct / fully_supported | Source3是询问稍后见面分享照片，不能支持答案中的“12月28日已经见面”。 |
| Q22 Structured | correct / fully_supported | 新增“首次Jaime讨论为9月15日”，漏掉Source4在9月2日的Jaime讨论；目标范围歧义不能支持该first断言。 |

这些反例及完整实际来源保存于judge_validity_audit.json，未篡改原答案或原评分。替代模型目录查询后，尝试对另一个标识`agnes-3.0-pro`做8例盲化校准；仅发出的第1个请求就返回`HTTP403 insufficient_user_quota`，0个有效响应，其余未发送。未重试403，也未更换目的地或绕过额度。不同自定义标识本身也不保证不同底层权重。

**因此：已完成全66题四组调用与同源盲评，但没有完成可信的全量独立答案评价。总体任务正确率、完整支持率、错误拒答率及干预收益仍为UNVERIFIED。下面保留失效评分器的实际输出，供复核，不作为已解决问题的证据。**

## 四组执行结果与失效的自动评分

已保存260/264个可用最终回答，去重为251个匿名包；全部251包有封存自动标签。结构与源引文字面检查通过不等于语义评分正确。

以下以66为分母，仅复刻自动标签。缺失4项不是已知语义错误；更重要的是，已评分项目也存在系统性误判，所以这些比例和缺失上下界都不是真实正确率的可信界限。完整支持本应要求全部实质断言有原文依据，而同源评审没有可靠执行这一要求。

| 方法 | 已标注 | 自动correct/66 | 自动完整支持/66 | 自动联合/66 | 自动拒答/66 | 自动错拒/66 | 充分子集自动拒答 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 57/66 (86.4%) | 55/66 (83.3%) | 55/66 (83.3%) | 0/66 (0.0%) | 0/66 (0.0%) | 0/58 (0.0%) |
| Structured | 65 | 56/66 (84.8%) | 56/66 (84.8%) | 56/66 (84.8%) | 0/66 (0.0%) | 0/66 (0.0%) | 0/58 (0.0%) |
| Verification | 66 | 58/66 (87.9%) | 57/66 (86.4%) | 57/66 (86.4%) | 0/66 (0.0%) | 0/66 (0.0%) | 0/58 (0.0%) |
| Combined | 63 | 57/66 (86.4%) | 58/66 (87.9%) | 57/66 (86.4%) | 0/66 (0.0%) | 0/66 (0.0%) | 0/58 (0.0%) |

“充分子集”分母由无答案审计定义，但拒答分子仍来自失效的同源答案评分。自动标注0不能证明真实错误拒答率为0。4项缺失为Structured Q39及其Combined依赖、Combined Q35/Q38，均是输出格式或依赖缺失。

## 固定证据与四组干预

Original是同期重跑原Reader模板，使用同一份TinyBERT最终Context；不是历史“未rerank Original”检索条件。历史TinyBERT回答和旧评审仍保留，用于定义6/21诊断分组；不能把历史49/66直接当成本轮配对基线。

| 组别 | 实际处理 |
| --- | --- |
| Original | 原Reader Prompt + 冻结Context，一次调用 |
| Structured Reasoning | 同一Context，显式提取事件、参与者、时间/界限、计划/进行中/完成状态及来源，然后推理 |
| Evidence Verification | 在Original草稿后，用同一Context逐项核查并最小修订 |
| Combined | 在Structured草稿后，执行同一个核查与修订步骤 |

生成服务报告的模型标识为`agnes-2.5-flash`，temperature=0，生成/验证max_tokens=4096；底层权重与版本未经独立确认。推理请求没有Gold答案、旧标签、人工改正事件表或评价参考材料。验证器只能看到问题、相同Context及模型草稿。事件表和检查轨迹不进入答案盲评；仅最终答案被评价。

泛化的最终章节抽取在主评分之前单独修订：能逐字定位到显式Final Answer等标题的，保存原文后缀、偏移和哈希；不能定位的仍缺失。没有补写事实或依据答案对错筛选格式。严格JSON条件的敏感性结果见下文。

## 证据充分性与失败频次

| 独立无答案上下文审计 | 题数/66 |
| --- | --- |
| sufficient | 58/66 |
| insufficient | 7/66 |
| ambiguous | 1/66 |

这是独立原生AI无答案审计，不冒充人工真值。7题不足为Q0、Q7、Q36、Q38、Q56、Q60、Q80；Q52有前提歧义。典型区别包括群内分享成就不等于发布blog、客户已获得不等于项目已完成、已有两项May供应不等于完整列表。参考资料只帮助识别问题所指与缺项，不能冒充实际检索证据。历史6题均在该审计中判充分；Q22仍存在目标范围条件，严格排除后为57题充分。

**下列全队列失败计数也只是失效评分器标签，不是真实失败频次。可由原文直接支持的机制及保守发生题数下界见案例分析；完整真实频率尚未确定。**

| 方法 | 充分子集已评价 | 充分但非correct（含拒答/不确定） | 其中incorrect/partial | correct但部分支持 |
| --- | --- | --- | --- | --- |
| Original | 58 | 5 | 5 | 2 |
| Structured | 57 | 6 | 6 | 0 |
| Verification | 58 | 3 | 2 | 1 |
| Combined | 56 | 5 | 5 | 0 |

| 方法 | 正确答案中完整支持 | correct但非完整支持（含unsupported/uncertain） |
| --- | --- | --- |
| Original | 55/57 | 2 |
| Structured | 56/56 | 0 |
| Verification | 57/58 | 1 |
| Combined | 57/57 | 0 |

Q22的“集中讨论”由参考所指明确，但Reader原问题没有限定该范围。下面是探索性严格范围敏感性：排除Q22，保留原58题审计不改；充分子集变为57题，历史清晰目标为5题。

| 排除Q22敏感性 | 充分子集已审 | 充分但未correct | 充分子集拒答 | 历史清晰5题correct | 历史清晰5题联合 |
| --- | --- | --- | --- | --- | --- |
| Original | 57 | 5 | 0 | 4 | 4 |
| Structured | 56 | 6 | 0 | 4 | 4 |
| Verification | 57 | 2 | 0 | 5 | 5 |
| Combined | 55 | 5 | 0 | 5 | 5 |

下表是充分子集内自动标为非correct的标签计数，不能当作真实错误率；多标签不可相加。

| 标签 | Original | Structured | Verification | Combined |
| --- | --- | --- | --- | --- |
| 事件身份/跨事件误配 | 0 | 2 | 0 | 0 |
| 时间先后 | 1 | 3 | 1 | 3 |
| 时间计算 | 3 | 3 | 3 | 1 |
| 事件状态 | 0 | 0 | 0 | 0 |
| 证据归属 | 1 | 3 | 1 | 2 |
| 无依据附加断言 | 0 | 0 | 0 | 1 |
| 证据不足 | 0 | 0 | 0 | 0 |
| 问题/参考歧义 | 0 | 0 | 0 | 2 |

下面同样只是自动correct但非完整支持的标签；同源评审已经漏掉Q29等状态越界，不能依据0计数宣称不存在。

| correct但非完整支持：标签 | Original | Structured | Verification | Combined |
| --- | --- | --- | --- | --- |
| 事件身份/跨事件误配 | 0 | 0 | 0 | 0 |
| 时间先后 | 1 | 0 | 0 | 0 |
| 时间计算 | 0 | 0 | 0 | 0 |
| 事件状态 | 0 | 0 | 0 | 0 |
| 证据归属 | 0 | 0 | 0 | 0 |
| 无依据附加断言 | 1 | 0 | 1 | 0 |
| 证据不足 | 0 | 0 | 0 | 0 |
| 问题/参考歧义 | 0 | 0 | 1 | 0 |

## 独立盲化与评价可靠性

主答案评分使用两个彼此隔离、隐藏方法/qid/旧标签的服务评审A/B；每批至多四种不同问题，不把同一道题的不同方法答案放在一起比较。判定不一致或缺少可验证评分时，用新的匿名源证据仲裁。匿名完全相同的回答只评一次，再映射回逻辑条目。批次与单条补评使用相同rubric，触发补评只依格式或引文可回查性；调用形态并非完全一致，评分误差仍可能与答案长度相关。

这两个评审与生成使用相同服务标识，属于独立上下文盲评，**不是跨模型或人工验证**。原生评审协调器曾因额度中断，已保存的少量A/B记录作为审计保留；额度恢复后完成了全66题、无生成答案条件下的原生充分性审计；重点样本的原生答案源审计再次受额度限制，只保留已完成部分并列出缺失。原生运行时未提供可独立核实的精确模型/Token/延迟，不编造相关数值。

| 主评A/B一致性 | 一致数/共同有效评价数 |
| --- | --- |
| task_verdict | 185/213 (86.9%) |
| support_verdict | 182/213 (85.4%) |
| context_sufficiency | 208/213 (97.7%) |
| abstained | 213/213 (100.0%) |
| unwarranted_abstention | 213/213 (100.0%) |
| issues_set | 159/213 (74.6%) |

另一次原生重点审计完成56/105个不同匿名回答；与主评在任务、支持或充分性任一字段不同的有19个。它按用户指定历史分组及Q38/Q39选择，不是全队列随机样本，也不替换或偷偷并入主评分。分歧保存在独立文件，必须同时看实际来源；AI多数票不构成事实真值。目标审计各组已审条目不齐，不能从这些不匹配分母直接计算方法增益。

| 独立原生目标审计 | 方法 | 已审/组题数 | 任务correct | 完整支持 | 联合 |
| --- | --- | --- | --- | --- | --- |
| legacy6 | Original | 2/6 | 1 | 1 | 1 |
| legacy6 | Structured | 5/6 | 1 | 1 | 1 |
| legacy6 | Verification | 5/6 | 3 | 2 | 2 |
| legacy6 | Combined | 2/6 | 0 | 0 | 0 |
| legacy21 | Original | 11/21 | 10 | 6 | 6 |
| legacy21 | Structured | 16/21 | 15 | 13 | 12 |
| legacy21 | Verification | 9/21 | 8 | 8 | 8 |
| legacy21 | Combined | 9/21 | 9 | 9 | 9 |
| boundary | Original | 0/2 | 0 | 0 | 0 |
| boundary | Structured | 1/2 | 0 | 0 | 0 |
| boundary | Verification | 1/2 | 0 | 0 | 0 |
| boundary | Combined | 0/2 | 0 | 0 | 0 |

56个独立源审计案例中，任务字段有10例、支持字段有17例与同源终审不同（任一字段19例）；这是分歧率，不是同源误判率。另有上文可核实反例确证了部分假阳性。因此本轮主评分被降级为无效效果测量，没有用AI多数票覆盖原文。所有修订均未反馈推理；本实验是多次先导修订后的探索性验证。

## 可复核的成本、延迟与序列化覆盖率

| 方法 | 有效输出数 | 平均输入Token | 平均输出Token | 平均总Token | 平均服务秒 | 中位服务秒 | 平均最终答案英文词数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 11976.9 | 446.5 | 12423.4 | 9.7 | 8.4 | 115.8 |
| Structured | 65 | 12149.3 | 684.6 | 12833.9 | 12.2 | 10.3 | 64.9 |
| Verification | 66 | 24531.0 | 1446.2 | 25977.1 | 26.0 | 22.4 | 64.2 |
| Combined | 63 | 24265.8 | 1543.7 | 25809.5 | 26.3 | 24.0 | 60.0 |

Verification/Combined的逻辑成本和延迟包含父草稿；父草稿在实际执行中复用，因此不能把四组逻辑成本相加当成账单。API Token为服务回执值，可能含服务报告的内部推理Token；英文词数不是Token。服务延迟不含排队，不是端到端实验墙钟时间。无法确认的失败计费不写成零，不推测货币价格。

全实验模型请求尝试共886次；已知总Token 15,454,883，164次usage未知。包含真实失败、授权重试、生成、验证及评分；不含只读目录/TLS诊断、连接前权限拒绝和无法计量的原生审计。阶段明细见附录。

| 严格自然语言/JSON序列化（不恢复非JSON最终章节） | 有标签 | 自动correct数 | 自动完整支持数 | 自动联合数 | 缺失 |
| --- | --- | --- | --- | --- | --- |
| Original | 66 | 57 | 55 | 55 | 0 |
| Structured | 55 | 47 | 47 | 47 | 11 |
| Verification | 66 | 58 | 57 | 57 | 0 |
| Combined | 63 | 57 | 58 | 57 | 3 |

若后续可信评价发现收益，仍需排除答案长度变化的作用。当前失效标签下九项Holm p均为1，不能证明方法等效或没有效果；更不能证明基本解决。附录保留机械配对统计和CI，但这些区间不涵盖系统性评分偏差，不能用于真实性能推断。

## 实验解释：哪些错误确实发生了

历史6题是Q3、Q8、Q10、Q21、Q22、Q49；历史21题正确但支持不完整的名单见逐题表。这两组用于定位问题，不能替代全66题评价。Q28/Q75是重复问题，21行只有20种问题文本。历史6题中，Q8、Q21在本轮原始Reader已经得到有原文支持的正确回答，不能把历史错误永久记在当期基线上。

“历史确认6题”不应继续写成六个无争议的失败机制。Q22在参考指定的集中讨论解释下证据充分，但未限定的Reader问题存在重复事件的范围歧义。本报告保留原生无答案审计58题充分的原始结果，同时单列排除Q22的57题充分子集及5题历史清晰样本敏感性，不靠事后选择其中一种解释制造稳定错误。

以下是已核对原文的机制案例。全量真实频次未能可信估计，失效的封存盲评不能作真值；案例只承担可核实的发生题数下界。

| 样本 | 原文与可接受的替代见证 | 实际失败及边界 |
|---|---|---|
| Q3：感谢新训练表是否早于Thursday改期请求 | 2月4日15:00是一般训练计划调整，16:00是感谢；2月11日的tomorrow-to-Friday和3月9日明确Thursday-to-Friday都在感谢之后 | Original/Structured把一般计划调整替代目标改期事件。Verification修复核心Yes，但新增“此前没有任何Thursday相关改变请求”的全称断言，超出所需结论。属于事件身份和附加断言，不是日期减法错误。 |
| Q10：推荐Viva la Vida是否在Sunday选歌讨论之后 | 6月25日推荐之前，3月18日已有两人讨论；6月24日还有紧邻目标Sunday的群内选歌讨论，包含双方发言 | 核验器把after收窄为同线程、仅两人或因果承接，错误标记contradicted，再在最终答案保留否定。它查了证据，却改写了问题的运算符和范围。不能只检查推荐所在单条聊天内部顺序。 |
| Q22：Jaime人物讨论是否晚于Cersei人物讨论 | 参考指向10月10日Cersei与10月26日Jaime的集中讨论，原文都有；另有9月2日、9月15日等更早Jaime讨论 | Original开头No与其选定的10月两事件顺序自相矛盾，并错引来源；Structured称首次Jaime讨论在9月15日，漏掉9月2日。若问题不限定参考所指集中讨论，则有事件范围歧义；不能把局部顺序正确当作完整解决指代。 |
| Q49：午餐约定与晚餐约定的先后 | 1月午餐相关消息之后，1月22日、3月7日、4月28日有可用晚餐同意见证 | Structured/Combined加入immediately、同一对话或共同话题的要求，遗漏替代证据，并声称下一次晚餐要到9月30日。部分文本还把午餐提醒写为午餐已发生。after不蕴含immediately或caused by。 |
| Q29：拜访及见面 | 原文可支持旅程/拜访线索，但12月28日见面仍是计划 | Verification修复了纪念品归属，却保留“已经见面/游览”的状态越界。任务核心正确和所有解释断言有支持是两个终点。 |
| Q30：谁知道Wolfgang去香港 | 三个人名有支持；照片分享存在计划语态 | 名单正确不支持照片已分享、亲密程度排序等额外叙述。这里不需要新多跳算法，先删去未证实的扩写即可。 |

逐字原文对照还可以给出保守的**发生题数下界**，不依赖主评是否漏标：事件身份替换至少1题（Q3）；将先后关系收窄为同线程/因果至少2题（Q10、Q49）；计划升级完成至少3题（Q29、Q30、Q49）；错误来源归属至少1题（Q22）；未被证据覆盖的附加断言至少5题（Q3、Q22、Q29、Q30、Q49）。Q22按答案自己选择的October事件对，另有No与解释先后自相矛盾的步骤问题。类别重叠，不能相加。上述案例未确认独立于错误前提的纯日期减法失败；这不表示其在全66题中不存在。全队列自动标签频次与这些已核实下界分开看，不能将局部审计扩张为全队列真值。

验证轨迹审计保存在`runs/v1/native_audit/trace_audit/findings.json`。其中Q3、Q10、Q29、Q49的四条轨迹证明了修复、误判、遗漏和最终扩写等不同路径；这是事后案例审计，**不能**把4/4推广为全验证器的失败率。

Q49的1月5日原文还同时写了“day after tomorrow”和“the 8th”，两者的日期并不一致。后续1月8日提醒可确定计划约在8日，却不证明已经吃过午餐。该局部原文冲突不能冒充Reader的减法错误，也不影响1月5日安排消息早于4月28日晚餐接受的见证。

### 对上一份分析的重要修正：Q39与Q38不同

Q39问“是否超过三周”，不要求精确竣工日。7月16日10:00初次询问，到8月9日12:00仍在安排未来安装，已超过24天；8月24日的运行状态提供后续完成见证。在同一安装事件连续性的普通解释下，阈值结论可由下界证明，不必假定计划的8月12日真的执行。此前把缺少精确竣工时间直接当作Q39证据不足，过于保守，本报告明确修正。

Q38问总共花了多久，精确完成时间仍缺失。相同证据可给区间，不能给唯一精确时长。**证明阈值需要的证据少于证明精确值；计划日期不是实际完成日期。** Q39作为探索性修正单列，不事后扩充预先指定的6题来提高失败数。

### 共同机制能支持到哪一步

本轮也核查了实际Entities前缀，不能把它叫作干净oracle上下文：Q3的THURSDAY同时汇集购物、晚餐、网站和训练；Q21的GROUP混有电视剧、健身和足球；Q39的INSTALLATION APPOINTMENT描述的是窗帘安装，不是空调。它们是被保留的无关/跨事件信息，并非目标事件的完成证据。Q29前缀反而明确说照片是“计划分享”，因此把分享会面写成已完成仍无依据。四组控制了相同噪声输入，但没有排除已有句级证据压缩或更好的Reader在这些条件下消除错误的可能。

原文核查支持几个可描述的错误：重复话题中的事件替换；把计划/提醒升级为已完成；把before/after改为同线程、因果或紧邻；最终答案出现没有被草稿核验覆盖的新断言。它们不等于一个已经证明的新技术机制。

一次同模型、固定上下文的四组干预，最多证明这些错误在本地可出现及某些Prompt不能总修复。它不能证明跨模型、跨语料或多次采样的稳定性，也没有排除更简洁答案、独立验证问题、符号计算或现有完整框架的作用。相同错误出现在草稿及其派生修订中，也不是两个独立重复实验。

## 与2024—2026年研究的具体关系

下表根据论文原文区分目标、实际干预和未验证部分。“论文报告改善”不等于“已保证解决所有事件/时间问题”；“本轮简单实现仍失败”也不能反推完整论文方法无效。

| 研究 | 已有能力与本实验的关系 | 本轮不能声称的结论 |
|---|---|---|
| [CoVe，Findings ACL 2024](https://aclanthology.org/2024.findings-acl.212/) | 先规划核验问题、独立回答，再修订；独立性用于减弱草稿锚定。本轮Evidence Verification是一轮联合claim-check与修订，缺少完整的分离核验问题流程。 | 不能把本轮称为严格复现CoVe，更不能用其失败证明CoVe失效。 |
| [CoV-RAG，Findings EMNLP 2024](https://aclanthology.org/2024.findings-emnlp.607/) | 检索增强验证及多维判断已是已有方向。 | “加入一个Verifier”本身没有独立创新性。 |
| [Sufficient Context，ICLR 2025／2024预印本](https://arxiv.org/abs/2411.06037) | 明确区分证据可回答性和模型是否答对；与本实验的独立充分性审计直接相关。 | 原始参考文档覆盖率不能代替语义充分性；同模型Judge也不是充分性的真值来源。 |
| [RAG-Star，NAACL 2025](https://aclanthology.org/2025.naacl-long.361/) | 多跳分解、检索与验证反馈已有系统实现。 | 单轮表格Prompt没有覆盖其搜索和反馈机制。 |
| [DyG-RAG，2025预印本](https://arxiv.org/html/2507.13396v1) | 事件单元已包含句子、时间戳、事件ID和来源ID；Time-CoT处理顺序、状态连续性及瞬时动作/持续过程的区别。 | “事件+时间+状态+来源结构”已存在，不能包装成新表示或新算法。 |
| [EventRAG，ACL 2025](https://aclanthology.org/2025.acl-long.830/) | 已将事件知识结构及迭代推理用于RAG，并在MultiHopRAG等数据上实验。 | 事件化检索与跨事件推理不是新方向；本轮没有复现其完整系统。 |
| [E²RAG／Respecting Temporal-Causal Consistency，EACL 2026](https://aclanthology.org/2026.eacl-long.90/) | 已针对叙事RAG中的时间、因果、人物一致性构建ChronoQA，并保持不同上下文中的人物提及与各自事件绑定。 | “相同人物不同事件/时间不能混同”已有非常直接的研究；本轮固定Context的答案后核验与其检索组织侧重点不同，但这种区别尚不是已证明的独立创新。 |
| [S2G-RAG，ACL 2026](https://aclanthology.org/2026.acl-long.1185/) | 用结构化充分性与缺口判断控制迭代检索，并压缩句子级证据。 | 本轮固定上下文不测试其追加检索能力；充分性控制也不是最终每个附加断言的证明器。 |
| [SR-RAG，Findings ACL 2026](https://aclanthology.org/2026.findings-acl.1922/) | 此处指Symbolic Reasoning版本：即时符号图、逻辑/Prolog验证与反馈。对显式关系和可执行推理尤其相关。 | 表格Prompt不等价于符号执行。尚未复现它，不能宣布现有形式化验证解决不了本案例；抽取前提是否正确仍需单独核查。 |
| [Reason and Verify，2026预印本](https://arxiv.org/html/2603.10143v1) | 将推理和答案检查分开，算法返回候选答案与验证标签；CORRECT-MISSING、CORRECT-ADDITIONAL也归入correct，其标准不同于本报告的严格Context完整支持。 | 打标签不自动等于闭环修正或所有断言由固定原文支持。本实验的修订步骤与论文算法不同。 |
| [Verification Without Sufficiency，2026预印本](https://arxiv.org/html/2608.00585v1) | 指出逐chunk验证会漏掉需要联合证据的多跳支持，分解可改善判断。 | 不能把“不被单条证据蕴含”当作“不被证据集合支持”；论文指标不是本实验任务正确率。 |

本实验有价值的具体检查对象是：**问题所要求的事件、关系运算符和状态，是否在核验及最终改写中保持一致**。目前它更像已有事实验证、事件推理与充分性判断交叉处的诊断问题，尚无证据表明需要新模型或新算法。

## 一个独立公开Benchmark与最小后续验证

最高优先级是复用已保存的66题四组响应，先补可信的逐断言独立盲评：核对目标事件是否唯一、允许的替代证据、计划/完成状态和最终附加断言。需要独立人审，或先通过源证据校准且可实际调用的替代评审；不能继续用已失效同源评分器扩大样本。原生56例答案审计与66题无答案审计可复用，已有四组生成不应重跑。本次替代校准被服务403额度不足阻断，未获得可用于完整评价的新标签。评价可信之后，再执行下面的公开集转移验证。

只推荐一个主Benchmark：[MultiHop-RAG（2024）](https://arxiv.org/abs/2401.15391)，[作者数据与代码](https://github.com/yixuantt/MultiHop-RAG)。本地原始文件有609篇文档、2,556道问题，分为816 inference、856 comparison、583 temporal、301 null。它提供独立新闻语料和关联证据，能脱离LiHua-World的单一人物世界；新闻重复事件与计划状态是否足够丰富，仍要在预先规则下筛查，不能直接假定。

最小下一步是冻结本轮四组Prompt，固定随机种子，从temporal、comparison、inference各60题及null 20题组成200题审计集；按文章/事件簇记录相关性，禁止看效果后挑题。先核查每题是否真的需要组合证据、是否有可确定的答案及替代支持。分别用完整支持文档和冻结检索上下文运行四组，以分开检索与Reader瓶颈。支持文档正文可作为oracle条件的检索输入，Gold答案、证据标签和事件人工修正不得进入推理Prompt；评分材料只进入隔离评价。

主终点保持任务正确、完整支持及二者联合，兼报充分子集拒答、费用和延迟。先在一个固定模型重复运行；如果仍有稳定剩余错误，再用第二个独立模型和人工源证据仲裁核查。除四组外，最值得补的廉价对照是“只给简洁答案、不增加推理结构”的长度控制；当前Structured/Verification答案更短，不能把支持率提升全部归因于结构化推理。

本报告没有运行该公开Benchmark，不提供跨数据集性能数字。推荐的200题是后续设计，不是已完成实验。

## 研究价值与停止条件

66题适合做错误诊断，不足以证明一个领域性新瓶颈。它们只有64种问题文本，多个问题共享事件；文本簇bootstrap不能消除事件簇相关。6题子组每题影响16.7个百分点，21题子组每题影响4.8个百分点；历史分组又由观察结果选定。全66题的一题影响1.52个百分点。统计显著性不能替代跨数据集与跨模型复现。

全66题也并非都必须多跳：例如Q29的“是否去过香港”，一条“刚抵达香港”的消息已足够。不能把全队列的简洁回答收益自动解释成多跳推理收益。后续公开集必须先核查每题最小支持集合和确实需要的组合步骤，再报告多跳子集。

如果简洁答案或完整的已有验证基线即可消除大多数剩余问题，应选择工程改进并停止设计新算法。只有在来源、目标事件和可回答性都经独立核实后，错误仍跨公开语料、多个Reader、重复试验稳定出现，且与真正实现的CoVe、符号/事件推理方法相比仍有一致差距，才有理由讨论新技术机制。

目前最多保留一个后续科学问题：**在证据集合已经充分的条件下，草稿核验及最终改写是否发生可重复的事件/运算符/状态范围漂移，并且不能由独立核验、现有符号执行和简洁答案控制消除？** 这是待验证命题，不是本轮已证实的创新点。优先做公开集复现和强基线，不训练模型，不提前设计新架构。


## 可复现材料与核查

主运行目录：D:\Assey\MiniRAG\experiments\event_temporal_grounding\runs\v1。原始失败与成功回执均保留；成功payload未因传输原因重发。初次指定3项和后续一般失败各最多一次重试的用户授权单独保存。推理、评分和重试阶段的尝试成本分别可查。

离线复算（不发送任何模型请求）：

```powershell
python experiments/event_temporal_grounding/analyze.py
python experiments/event_temporal_grounding/diagnostics.py
python experiments/event_temporal_grounding/native_target_sensitivity.py
python experiments/event_temporal_grounding/report_tables.py
python experiments/event_temporal_grounding/audit_final.py
```

关键材料：

- [前次研究分析（Q39在本报告修正）](D:/Assey/MiniRAG/RAG_REASONING_RELIABILITY_ANALYSIS.md)
- [初始协议](D:/Assey/MiniRAG/experiments/event_temporal_grounding/PROTOCOL.md)
- [冻结输入/核心哈希及生成计划](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/plan.json)
- [推理输出与回执路径](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/outputs.json)
- [序列化修订](D:/Assey/MiniRAG/experiments/event_temporal_grounding/SERIALIZATION_ADDENDUM.md)
- [评价修订与运行时额度处理](D:/Assey/MiniRAG/experiments/event_temporal_grounding/SERVICE_EVALUATION_ADDENDUM.md)
- [全66题逐项结果](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/per_query_results.csv)
- [同源自动终审（效度失败）](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/final_reviews.json)
- [评价效度结论](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/evaluation_validity.json)
- [原文反证及完整来源](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/judge_validity_audit.json)
- [替代评审校准与403状态](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/distinct_calibration_decision.json)
- [独立无答案充分性](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/context_sufficiency_native.json)
- [重点样本独立源审计及分歧](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/native_target_sensitivity.json)
- [离线统计](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/analysis.json)
- [最终完整性审计](D:/Assey/MiniRAG/experiments/event_temporal_grounding/runs/v1/final_artifact_audit.json)

完整性审计验证了冻结输入与MiniRAG核心哈希、验证器输入与父草稿对应、字面最终章节抽取、匿名评分包、所有最终源引文及API状态。它不等于人工确认语义评分；同源评价效度失败已另行标记。

本地公开Benchmark文件SHA256：`corpus.json = 20b61b5ab84de84a927420c5d265b7ec8d859ae49980699958a787ade9e4d28f`；`MultiHopRAG.json = 03cfb4926461f868684903aadc8024447bdda5bb3f6804741424cce338515bff`。

本文的事件身份匹配指检索上下文内的事件指代与绑定，研究范围是RAG证据使用，不是多源知识图谱融合或实体对齐。

## 结果附录：失效评分器的原始统计

# 冻结上下文实验：离线结果表

分析状态：`complete_automatic_labels_but_invalid_primary_evaluation`。

**同源自动评审已被原文反例证实存在误判。下面correct/support/拒答及CI/p值仅是失效评分器的输出统计，不是真实任务正确率，也不是其可信下界。Token、延迟和执行覆盖率仍可复核。**

逻辑问题数：66；独立问题文本簇：64。

## 全队列质量

错误拒答使用封存最终评价的 unwarranted_abstention；独立充分子集的分母仅来自独立上下文充分性审计。

| 方法 | 已终审 | 正确/66 | 完整支持/66 | 联合/66 | 拒答/66 | 错误拒答/66 | 独立充分子集错误拒答 | 充分性未审 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 57/66 (86.36%) | 55/66 (83.33%) | 55/66 (83.33%) | 0/66 (0.00%) | 0/66 (0.00%) | 0/58 (0.00%) | 0 |
| Structured | 65 | 56/66 (84.85%)；1 待定 | 56/66 (84.85%)；1 待定 | 56/66 (84.85%)；1 待定 | 0/66 (0.00%)；1 待定 | 0/66 (0.00%)；1 待定 | 0/58 (0.00%)；1 待定 | 0 |
| Verification | 66 | 58/66 (87.88%) | 57/66 (86.36%) | 57/66 (86.36%) | 0/66 (0.00%) | 0/66 (0.00%) | 0/58 (0.00%) | 0 |
| Combined | 63 | 57/66 (86.36%)；3 待定 | 58/66 (87.88%)；3 待定 | 57/66 (86.36%)；3 待定 | 0/66 (0.00%)；3 待定 | 0/66 (0.00%)；3 待定 | 0/58 (0.00%)；2 待定 | 0 |

问题标签可多选，频次不能相加为错误题数。分母为本组已终审输出。

| 问题标签 | Original | Structured | Verification | Combined |
| --- | --- | --- | --- | --- |
| event_identity | 0/66 | 2/65 | 1/66 | 0/63 |
| event_state | 1/66 | 0/65 | 0/66 | 0/63 |
| evidence_attribution | 2/66 | 6/65 | 1/66 | 2/63 |
| reference_ambiguity | 6/66 | 3/65 | 2/66 | 4/63 |
| retrieval_gap | 1/66 | 0/65 | 2/66 | 1/63 |
| temporal_arithmetic | 6/66 | 4/65 | 4/66 | 1/63 |
| temporal_order | 2/66 | 3/65 | 2/66 | 3/63 |
| unsupported_extra | 2/66 | 2/65 | 2/66 | 1/63 |

## Token 与服务延迟

各组为逻辑成本：Verification 包含 Original 父调用，Combined 包含 Structured 父调用。服务延迟是链上调用时间累计，排除排队/限速，不能视为全实验墙钟耗时。

| 方法 | Token已知样本 | 输入Token累计 | 输出Token累计 | 总Token累计 | 平均总Token | 延迟已知样本 | 服务秒累计 | 平均服务秒 | 中位服务秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 790,477 | 29,466 | 819,943 | 12,423.4 | 66 | 641.047 | 9.713 | 8.367 |
| Structured | 65 | 789,704 | 44,500 | 834,204 | 12,833.9 | 65 | 794.500 | 12.223 | 10.281 |
| Verification | 66 | 1,619,044 | 95,446 | 1,714,490 | 25,977.1 | 66 | 1,713.292 | 25.959 | 22.429 |
| Combined | 63 | 1,528,744 | 97,252 | 1,625,996 | 25,809.5 | 63 | 1,659.096 | 26.335 | 23.969 |

零个观测时的累计 0 仅表示没有已知用量，不能解释为零成本。物理成本与全实验成本互有重叠，禁止相加。无价格记录，不推算货币费用。

| 输出引用的物理调用数 | 已知输入Token | 已知输出Token | 已知总Token | usage缺失调用 | 服务秒累计 | 延迟缺失调用 |
| --- | --- | --- | --- | --- | --- | --- |
| 256 | 3,133,600 | 192,942 | 3,326,542 | 0 | 3,364.122 | 0 |

| 阶段/目录 | 尝试数 | 状态 | 已知输入Token | 已知输出Token | 已知总Token | usage未知 | 已知服务秒 | 延迟未知 | length截断 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 全实验（含失败及评审） | 886 | {"returned": 722, "failed": 164} | 14,672,771 | 782,112 | 15,454,883 | 164 | 14,109.666 | 0 | 6 |
| blind_batch_reviews | 126 | {"returned": 126} | 6,715,592 | 285,465 | 7,001,057 | 0 | 3,713.390 | 0 | 1 |
| distinct_reviews | 1 | {"failed": 1} | 0 | 0 | 0 | 1 | 4.547 | 0 | 0 |
| generation | 139 | {"returned": 130, "failed": 9} | 1,569,483 | 74,113 | 1,643,596 | 9 | 1,740.032 | 0 | 0 |
| review_completion | 321 | {"returned": 168, "failed": 153} | 2,330,104 | 153,836 | 2,483,940 | 153 | 3,727.966 | 0 | 1 |
| service_adjudication | 98 | {"returned": 97, "failed": 1} | 1,530,717 | 100,413 | 1,631,130 | 1 | 1,960.146 | 0 | 0 |
| source_resolution | 7 | {"returned": 7} | 118,071 | 6,250 | 124,321 | 0 | 127.015 | 0 | 0 |
| sufficiency | 65 | {"returned": 65} | 795,715 | 37,233 | 832,948 | 0 | 847.230 | 0 | 3 |
| verification | 129 | {"returned": 129} | 1,613,089 | 124,802 | 1,737,891 | 0 | 1,989.340 | 0 | 1 |

连接前权限拒绝排除项：{"records": 1, "status_counts": {"failed": 1}, "note": "Archived permission-denied pre-connect attempts: no service call and no provider fee attributed."}

## 九项配对比较与文本重复敏感性

所有比较均相对同期 Original；Δ 为百分点。McNemar 双侧精确检验；Holm 在九项比较内校正。结果仅对选定题集作探索性解释。

| 方法 | 终点 | 配对n | 改善 | 退化 | Δ | 逐题bootstrap CI | 文本簇bootstrap CI | 精确p | Holm p | 唯一文本n | 唯一文本改善/退化 | 唯一文本p | 唯一文本Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Structured | 正确 | 65 | 5 | 6 | -1.54% | [-10.77%, 7.69%] | [-11.76%, 7.94%] | 1.000000 | 1.000000 | 63 | 5/6 | 1.000000 | 1.000000 |
| Structured | 完整支持 | 65 | 6 | 5 | 1.54% | [-7.69%, 12.31%] | [-9.09%, 11.11%] | 1.000000 | 1.000000 | 63 | 6/5 | 1.000000 | 1.000000 |
| Structured | 正确且完整支持 | 65 | 6 | 5 | 1.54% | [-7.69%, 12.31%] | [-9.09%, 11.11%] | 1.000000 | 1.000000 | 63 | 6/5 | 1.000000 | 1.000000 |
| Verification | 正确 | 66 | 4 | 3 | 1.52% | [-6.06%, 9.09%] | [-6.15%, 9.23%] | 1.000000 | 1.000000 | 64 | 4/3 | 1.000000 | 1.000000 |
| Verification | 完整支持 | 66 | 5 | 3 | 3.03% | [-4.55%, 12.12%] | [-4.69%, 11.60%] | 0.726562 | 1.000000 | 64 | 5/3 | 0.726562 | 1.000000 |
| Verification | 正确且完整支持 | 66 | 5 | 3 | 3.03% | [-4.55%, 12.12%] | [-4.69%, 11.60%] | 0.726562 | 1.000000 | 64 | 5/3 | 0.726562 | 1.000000 |
| Combined | 正确 | 63 | 5 | 4 | 1.59% | [-7.94%, 11.11%] | [-7.81%, 10.94%] | 1.000000 | 1.000000 | 61 | 5/4 | 1.000000 | 1.000000 |
| Combined | 完整支持 | 63 | 6 | 2 | 6.35% | [-1.59%, 15.87%] | [-1.61%, 14.76%] | 0.289062 | 1.000000 | 61 | 6/2 | 0.289062 | 1.000000 |
| Combined | 正确且完整支持 | 63 | 6 | 3 | 4.76% | [-4.76%, 14.29%] | [-4.69%, 14.29%] | 0.507812 | 1.000000 | 61 | 6/3 | 0.507812 | 1.000000 |

唯一文本检验预先选择同文本最低数值 query_id；缺失时不替换。下表等权文本簇敏感性为簇内率的均值。

| 方法 | 终点 | 已审文本簇 | 等权文本簇率 |
| --- | --- | --- | --- |
| Original | 正确 | 64 | 85.94% |
| Original | 完整支持 | 64 | 82.81% |
| Original | 正确且完整支持 | 64 | 82.81% |
| Structured | 正确 | 63 | 85.71% |
| Structured | 完整支持 | 63 | 85.71% |
| Structured | 正确且完整支持 | 63 | 85.71% |
| Verification | 正确 | 64 | 87.50% |
| Verification | 完整支持 | 64 | 85.94% |
| Verification | 正确且完整支持 | 64 | 85.94% |
| Combined | 正确 | 61 | 90.16% |
| Combined | 完整支持 | 61 | 91.80% |
| Combined | 正确且完整支持 | 61 | 90.16% |

## 历史 6/21 题逐题标签

历史分组仅用于诊断；因果比较使用同期 Original。标签格式：任务 / 支持；问题标签。

### legacy_sufficient_failures

| QID | Original | Structured | Verification | Combined |
| --- | --- | --- | --- | --- |
| 3 | incorrect / unsupported；temporal_order | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 8 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 10 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 21 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 22 | correct / fully_supported； | correct / fully_supported； | incorrect / partially_supported；temporal_arithmetic | correct / fully_supported； |
| 49 | correct / fully_supported； | incorrect / unsupported；temporal_arithmetic, evidence_attribution | correct / fully_supported； | correct / fully_supported； |

### legacy_correct_partial_support

| QID | Original | Structured | Verification | Combined |
| --- | --- | --- | --- | --- |
| 5 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 12 | correct / fully_supported； | correct / fully_supported； | incorrect / unsupported；temporal_arithmetic, temporal_order | correct / fully_supported； |
| 16 | correct / fully_supported；temporal_arithmetic | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 18 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 23 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 24 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 26 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 28 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 29 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 31 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 33 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 34 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 35 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported；temporal_arithmetic | 未测 |
| 40 | correct / fully_supported； | incorrect / unsupported；evidence_attribution, temporal_arithmetic | correct / fully_supported； | correct / fully_supported； |
| 43 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 48 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 52 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 55 | incorrect / unsupported；evidence_attribution | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 57 | correct / fully_supported； | correct / fully_supported；reference_ambiguity | correct / fully_supported； | correct / fully_supported； |
| 59 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |
| 75 | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； | correct / fully_supported； |

## 评审一致性、分歧与缺失

| 评审字段 | A/B一致率 |
| --- | --- |
| task_verdict | 185/213 (86.85%) |
| support_verdict | 182/213 (85.45%) |
| context_sufficiency | 208/213 (97.65%) |
| abstained | 213/213 (100.00%) |
| unwarranted_abstention | 213/213 (100.00%) |
| issues_set | 159/213 (74.65%) |

| 评审员 | 方法 | 已审n | 正确/66 | 完整支持/66 | 联合/66 |
| --- | --- | --- | --- | --- | --- |
| A | Original | 61 | 52/66 (78.79%)；5 待定 | 53/66 (80.30%)；5 待定 | 51/66 (77.27%)；5 待定 |
| A | Structured | 60 | 51/66 (77.27%)；6 待定 | 51/66 (77.27%)；6 待定 | 51/66 (77.27%)；6 待定 |
| A | Verification | 64 | 50/66 (75.76%)；2 待定 | 51/66 (77.27%)；2 待定 | 50/66 (75.76%)；2 待定 |
| A | Combined | 55 | 47/66 (71.21%)；11 待定 | 47/66 (71.21%)；11 待定 | 47/66 (71.21%)；11 待定 |
| B | Original | 56 | 46/66 (69.70%)；10 待定 | 48/66 (72.73%)；10 待定 | 46/66 (69.70%)；10 待定 |
| B | Structured | 59 | 49/66 (74.24%)；7 待定 | 49/66 (74.24%)；7 待定 | 49/66 (74.24%)；7 待定 |
| B | Verification | 60 | 53/66 (80.30%)；6 待定 | 53/66 (80.30%)；6 待定 | 53/66 (80.30%)；6 待定 |
| B | Combined | 59 | 51/66 (77.27%)；7 待定 | 52/66 (78.79%)；7 待定 | 50/66 (75.76%)；7 待定 |

**盲评分歧case**：["81b9f4c7841c33028945", "a5f1e23e4fbeccfb2312", "275f931abcf0d6c2afba", "2d99d77c4b45313328f3", "73b25a0195aa03fe6304", "ccb0019bdc8a0113ba1d", "5343181743af5adf5bbb", "bd8ad5d0e79dd857fde2", "53cf7d203778a87d30d3", "e838c9cdfe176873f911", "ab0e92913fc860b80ea7", "8d29880d5da120b87998", "d6d0d66ff60f3945d480", "71946b00551ec99b1e39", "f4c91f25fac80ddabb74", "8db1c096efde2753d0eb", "94211025101a0c32dca7", "58941a2f3d1deb76b2f8", "c8b85421826d7787083d", "e5f3ea5bedc146f2ff40", "7a1b7f708e17a5a6c305", "18c96de2f962c56bc898", "29370c57e4bd068c3ed4", "4a63f9ea1411a439490b", "fd24be82f8af355c5749", "da5ce6166b33c5c34bee", "38f6c891654a32df4a30", "6bbb7928aaf225b3bb4c", "196bd8fa3af015c74c3a", "7d8755b3ca83d3bdf1d0", "15ad2925ff4a3cb0444d", "331d8d1f1396b86606bc", "0a2620642fdda643a5f2", "ee78c84c25bfe04ba6fe", "afdeb5c3c5ea990269a8", "0f54387f5de6315b3635", "c44f150beb0b132fe523", "3a72f0562beb346d9037", "ace56a0922e8260a0128", "6d1bec6e85f8aac4a366", "d8b31f149850751883bb", "85d63dbf6753495f6723", "9d3fe27f45e188cc5229", "f46434f1dd086e4e6b7f", "67a7c60ed9b1e684572e", "c2919afc718b5d1f13df", "e0a6c64e7023e826881a", "a8dd587b90e859093f34", "45eb85c584ebd136615d", "dd6b854605f5cefa1111", "893c82b806fb364fb972", "78ad67022a2a353d0b44", "7dfaec187c902da3ce7a", "5a3e2115b2240b7bef72", "0a09678f84fe6423e9c4", "24ac06543d92f7e4b8be", "cfe61683e382f7dfef66", "051498dab52c1ac6fa26", "d65940f5eab07d02df28", "e56384725147e46d581b", "2f438a5f5e4570c02994", "6070ac9a3476d5c8bff9", "3dac5c4db5af983c1511", "f1b8d9695503949e6b59", "837f3f3e13c68818542c", "08b1c49cff17a049eedb", "dd32382efbb61cfefa31", "18cd0d93185a272d8d21", "24aaed8a86534d929ef9", "7471702c5f098427c33a", "cbebd369604f8945edf8", "630ac97c5e0d7d12c4b9", "d8c16eccdfe62f505c4a", "7c843aab93e7e26d6470", "f873f559793aa5f5530d", "583a6dd6c6dedea61fce", "aebe8fc8347ceae3632d", "c310e40e24ec609235e4", "c9932506bcd3d0dd0af1", "6dd30474d1ed3715b04c", "10a1ac618eade835699a", "b3d4a96296cf3d3db98c", "74f77303acf80a211132", "b313d68270aaa89e81e6", "414a2e6554c9068dfc5a", "7e5e6e1cd01e2502373c", "543e9b5ef29a80c7f3c1", "1a24d3a307888167808a", "1c203719813164279712", "cc38d096b5d8dc848a85"]

**同题跨答案充分性分歧**：[{"query_id": "0", "verdicts": ["insufficient", "sufficient"]}, {"query_id": "36", "verdicts": ["insufficient", "sufficient"]}, {"query_id": "39", "verdicts": ["ambiguous", "sufficient"]}]

**缺失产物**：无已记录项

**缺失输出**：["35/Combined", "38/Combined", "39/Structured", "39/Combined"]

**缺失终审case**：无已记录项

**解析异常**：无已记录项

**截断输出**：无已记录项

**冲突**：无已记录项

**审计问题**：无已记录项

## 答案长度

字符数为 Unicode 码点（包含空白/格式）；英文词数并非模型 Token。长度与提示结构共变，不能将效果单独归因于推理结构。

| 方法 | 字符已观测n | 平均字符 | 中位字符 | 英文词已观测n | 平均英文词 | 中位英文词 |
| --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 794.3 | 786.5 | 66 | 115.8 | 114.0 |
| Structured | 65 | 444.8 | 361.0 | 65 | 64.9 | 55.0 |
| Verification | 66 | 429.6 | 389.5 | 66 | 64.2 | 57.0 |
| Combined | 63 | 408.0 | 351.0 | 63 | 60.0 | 55.0 |

