# 失败机制与科研创新方向审计报告

2026-10-17。数据：MiniRAG + LiHua-World，H1/H2/H3全部既有产物。结论对象是目前的创新依据，不是对整个GraphRAG领域的否定。

## 1. 明确判断

**D：目前尚无足够证据支持任何一个方向作为已成立的新算法创新方向。**

证据支持一个真实的上下文构建问题，也支持若干可重复的错误现象；尚不能把它们收敛成“必须联合依赖建模”“必须可靠路径建模”或“应该可信融合”的单一科学机制。按复用现有材料的资源判断，A最适合做下一轮辨别实验，但这不等于本轮选择A、批准新模型或确认技术新颖性。B缺路径语义真值和受控归因，C缺多源同事实冲突/可信度目标；转向它们目前比A更缺直接证据。

决定性依据有三条：①默认参数和代理目标即可解释/改变大量Gold丢失；②证据已在Context时仍存在读取、时间计算、关系解释错误，Gold与语义充分性也不一致；③两篇PAGE-RAG、G-Retriever、Beam、EventRAG等已覆盖拟议方向的核心概念，尚无同池强重排或这些直接方法的本地对照，无法定位剩余技术差距。

## 2. 分析范围、单位与可信边界

本轮读取了H3最终报告、H1全部66题分阶段追踪、H2全部30题A/B/C结果、H3的660份选择记录（两预算口径）、330份题×方法回答及判定、66份压缩检索轨迹与候选、参数诊断。仅执行独立只读分析脚本，没有请求答案或embedding、重跑检索、修改MiniRAG或旧评审。

统计主单位为66个问题ID；其中只有64种不同问题文本（Q27/Q74、Q28/Q75重复）。330个题×方法结果来自325个唯一payload，不能把方法单位或重复问题当独立样本。以下描述性频率不是新显著性检验，机制分类可重叠。原H3配对检验与重复题簇敏感性沿用，不重新挑选有利p值。

三层证据分开：**机械可复核**的候选/排名/预算/判定计数；**解盲后单分析者编码**的事件替代等现象；**未识别**的因果必要性、边/路径语义真值、来源可信度。后者记NA而不是0。实体关键词来自既有parser，参考源文来自Gold映射，均不冒充独立验证的最小充分证据集。

逐题完整需求类型、实体、参考事件原文/时间/文档ID、各组保留与结果见 [question_evidence_cards.json](D:/Assey/MiniRAG/experiments/research_direction/question_evidence_cards.json)；66题总表见 [per_question_audit.csv](D:/Assey/MiniRAG/experiments/research_direction/per_question_audit.csv)。七例另有逐Chunk和三种原生排名的账本。

## 3. 为什么H3不能可靠改善：全66题证据链

|方法|任务正确率|Gold宏Recall|Gold齐全题|完整支持率|平均Prompt Token|
|---|---|---|---|---|---|
|Original|51.52%|77.17%|36/66|45.45%|14368|
|Global|59.09%|79.58%|42/66|48.48%|13259|
|Adaptive|48.48%|68.56%|29/66|46.97%|13305|
|MMR|40.91%|59.73%|24/66|37.88%|12762|
|Coverage|18.18%|36.40%|7/66|21.21%|5726|

Global相对Original正确率+7.58pp，95%配对CI[−3.03,+19.70]pp，主族Holm p=1；不显著不表示等效或没有任何潜在收益。Coverage下降33.33pp（Holm p=0.0000839），完整支持率下降24.24pp（次级Holm p=0.0209）。Adaptive/MMR也没有显著优于Original。H3控制的是同题Token上限和最多30完整块，**不是等长或证据位置相同**，尤其Coverage的长度明显更小。

有效候选池的文档数中位数为427；全库442份文档，池中位数已达全库96.61%（范围166–442，2题覆盖全库）。每池映射Gold文档占比中位数0.4695%，锚点中位数189.5，枚举路径记录中位数76,789.5。后者不是独立有效推理链数；非Gold不等于无用。因而66/66可达更接近宽池上的目标稀疏现象，不能据此证明初始检索具有高选择性。五种方法是本地固定实现，未代表全部调参版本或现有强排序器。

H1直接向量Top30命中139/162参考引用、48题齐全，宏Recall87.79%；图有效Counter池则162/162、66题齐全。Top3后139/162、45题齐全，最终122/162、36题齐全。后续所有选择都从已包含Gold的有效图候选池出发；这不等于“初始向量检索已完美”。77.17%是最终逐题宏均值，微Recall为75.31%，40次遗漏是162个题内去重引用的差，不能混算。

全五组共有306个“题×方法×遗漏参考文档”单元（40+38+55+68+105），不是306个不同事实或问题。其中原锚点Top3排除23个引用、涉及21题；Adaptive配额排除28个引用、涉及23题；原生排序/30槽位81个；MMR固定30目标67个；Coverage固定30目标105个；仅2个在fixed30保留而token_cap丢失（MMR Q23、Global Q55）。因此大部分参考丢失不是总Token容量压不下，而是筛选/槽位/目标函数。对MMR/Coverage这只是冻结轨迹诊断，未分解全部语义原因。

Global提高Gold Recall的10题中，只有5题同时从未判正确变为correct；另外5题未产生这种任务改善。Original与Global有10题Gold命中文档集合完全相同，却答对状态不同：Q5, Q14, Q22, Q39, Q40, Q42, Q44, Q54, Q57, Q61。Context其他片段和顺序仍变化，因此既不能把这些差异算成Gold修复收益，也不能仅归为Reader能力或随机性。

H2的B在30题全部Gold齐全，21题correct、11题完整支持；C为8题correct、4题完整支持。B−C任务改善14题、退化1题、不变15题，校正p约0.00488；支持率提升尚未显著。H2使用先前单次源文判断，与H3新的双评不同，不能直接混并标签或把其70%当作任何选择器的预期上限。它支持补证干预有价值，**不证明依赖模型必要，也不证明补Gold就足够**。

## 4. 候选失败机制逐项裁定

|候选机制|全量频率/可观测证据|是否多方法重复|代码/实验依据|参数或更强排序能否解释|图特有性与裁定|
|---|---|---|---|---|---|
|局部相关但不组成完整支持|Global不齐24/66：其中23题有Gold在原生rank>30；21题只保留部分Gold、3题零Gold。|Original/Adaptive/MMR/Coverage不齐分别30/37/42/59题；共同Gold不齐19题。|native_rank/kwd2chunk累计分数与30槽位；有明确排名台账。|强reranker未测；单项分数并非经过人工验证的相关性。Gold有冗余/替代，故只能叫参考完整性错位。|普遍RAG可有；联合充分性缺陷的真实频率NA，不能把24直接改名依赖失败。|
|事件依赖没有识别|49题问时间先后/时长，不等于49题需事实依赖链；真实依赖必要性无标签，频率NA。|Q16等多组替代事件；但Q36是并集、Q73日期查找、Q33单文档可答。|问题/原文明确；不存在Gold因果边或必要路径标注。|独立query-aware排序是否足够未检验；已有Beam/EventRAG/PAGE直接相关。|没有证明必须图建模；候选假设，未成立。|
|通用实体/高频节点挤占|最大Counter锚点58/66为LiHua名称变体；66/66获得比原Top3更大配额；Adaptive配额造成Gold排除23题，其中19题最大Counter是LiHua。|Original Top3损失21题；Adaptive配额损失23题。|exp(H)偏向高fan-out Counter；Q61中77是中间配额、不是77个最终Context块。|α从1到0：18题Recall升、1题降，整体68.56%→80.54%；这是事后诊断，未测答案。|图锚点实现特有，竞争/熵偏好并非新问题；“高频即无用”及其独立因果效应未验证。|
|图路径连通≠语义支持|66份轨迹都有scored_paths/last_paths，但没有逐边或逐路径支持真值，频率NA。|可观察跨主题枚举路径；没有多方法受控语义路径错误计数。|Q16有Jennifer→LiHua→Alice/Hailey路径；最后有效路径又不同，不能将枚举路径当最终因果依据。|公共last-Counter实现及检索噪声都未隔离；P1/P2/P4已处理相关问题。|表述涉及图，但本地尚未建立它是主要失败原因，B未获直接验证。|
|时间/因果关系在筛选丢失|49道时间题中Gold不齐O/G/A/M/C为22/17/25/30/43题，只是文档代理。Q10/Q49共9个回答额外附加因果/即时条件。|关系误读在多组重复；后者是Reader输出，不是源关系被删。|Q47已提取正确日期仍错；选择器没有显式计算时间比较算子。|结构化日期读取、强排序/Reader诊断均未测；不能把事实文档缺失等同typed relation丢失。|一般文本RAG同样存在；显式关系丢失的因果频率NA。|
|表面多样性/覆盖代理偏离事实|MMR少冗余但低Gold为27/66；Coverage高实体覆盖但低Gold为35/66。其中QA较Original退化9/12题。|两个不同代理实例均有；不是对所有MMR/Coverage参数或已发表方法的否定。|固定trace目标是相关性−最大cos、或新增实体覆盖/Token；Q13/Q10有逐步反例。|MMR λ .5→.9：23题Recall升、0题降，59.73%→78.07%；CE重排尚未测。|不图特有；当前最强的可重复代理错位证据，尚非新颖算法空白。|
|证据已有仍推理错误|Gold齐但未判correct：38个方法结果、19题；严格incorrect为22结果、11题。排除Q39完成状态疑点后保守21结果、10题。|严格错误在6题出现于≥2方法；五种方法均有此类结果。|Q5/24/40/42/43/44等极性或计算问题，Q47时长，Q10/49关系误读；均有原文。|更换selector不保证修复；上下文顺序/噪声与Reader自身能力未因果分离。|不图特有；成立的输出失败现象，不能把38结果一概叫Reader错。|

“相关性高”“必要”“充分”“支持路径”在这里不是同义词。原生分数高只能说明算法评分高，不能证明人工语义相关；rank>30也不能证明单证据低相关、仅联合后有用。实体相连可以是真关系，但完全不支持当前问题，反之两个独立时间事实可回答比较题而无须事实间因果边。

### 4.1 额外的事件身份、标注及评审证据

本轮解盲后按保存的判定理由/源文编码，在非correct答案中发现显式目标替代25/66题、57个方法结果，其中18题在至少两方法出现。排除6道事件配对/状态仍有歧义的题后，保守子集为19题（不是19道共同失败）：Q0, Q4, Q13, Q14, Q16, Q17, Q18, Q20, Q23, Q34, Q38, Q40, Q42, Q44, Q45, Q46, Q48, Q50, Q55。这些是单分析者的可审计诊断，不是新的独立真值或因果归因。完整qid、method、case_id和理由均在mechanism_statistics.json。

严格Gold齐而incorrect的11题为Q5, Q10, Q13, Q24, Q39, Q40, Q42, Q43, Q44, Q47, Q49；其中Q39的安装“预约/已完成”混合问题另列，保守10题。不能仅把Gold齐当作语义充分。既有任务uncertain共25个方法结果、涉及8题：Q1, Q2, Q7, Q14, Q22, Q54, Q56, Q80。例如Q1邀请者颠倒、Q7/Q56博客前提、Q14/Q22/Q54多个可选事件、Q80拿下客户不等于完成项目。Q38/39的计划/完成区分是额外风险，不将它们合并成“10题Gold错”。

Q54原回答选择跨日期配对而获correct，Global/MMR选择同对话内配对而获uncertain；Q14不同文章产生相反合法日期序列。这显示指标依赖事件指称规则，不能将所有方法差值当独立客观真值。本轮保留H3封存标签，未事后改判。已有双评一致性不替代人类确认。

Gold Recall为0却correct且完整支持共有6个方法结果，涉及Q33/Q35/Q73；它们不能作为“Gold不齐就答不出”案例。另一方面，144个correct结果中35个未完整支持，说明中心结论与附加细节归因也有差别。H2 B即使Gold齐也只有11/30完整支持。这些区分已有Sufficient Context等工作，不能本身包装为创新。

### 4.2 参数、预算与代码解释到什么程度

原代码`minirag/operate.py:1124`的path2chunk累积node_chunk_id却实际以最后count_dict取块；`operate.py:1220`的kwd2chunk首锚点/直接块加权会影响后续分数。H3特意保留原行为。因此Global不是“在相同最终分数下只多放一些证据”，而是在扩大各锚点贡献后重算原生聚合，Q16的21→92即是可观察例子。公共实现因素没有与模型假设分离，工程缺陷本身也不是新算法科学贡献。

MMR在60/66题选过Global rank>100的块，后续1800个选择步中1679个目标值为负；负值本身不证明选择错误，因为MMR要求相对最大。但归一化原生相关性与cos冗余分布不匹配、再加固定λ，确实提供一个可测试的配置解释。Q13第2步选rank324游戏块并挤掉rank23/26面包证据，是具体反例；不能外推所有低排块都无用。

Coverage Q10以45 Token配送通知的单位覆盖增益0.13195压过两条歌曲证据0.04690/0.02646，选满30块只用原题上限约30.45%。因此“预算不足”与“代理目标主动选了不合适的短片段”不同。Q55是打包次序的对照：关键文档rank24，取消Token上限即可保留，但人工目标组合本身也能装入原上限。

旧H3已对共同Gold不完整的17个可核原文组合做oracle容量测试，17/17能装入原上限；另2题博客前提未证实。它们不是穷尽最小证据标签，且不是无Gold方法的可部署成绩。参数网格是事后诊断、无新QA结果，不能拿80.54% Recall当作新选择器正确率或宣称简单调参已经解决任务。

## 5. 重访七个真实案例

下列rank是同一文档在候选Chunk中的最小原生名次；“—”表示在该方法的中间排序池已被排除，不是从未检索到。O/G/A分别为Original/Global/Adaptive。文档ID和Chunk ID均真实，原文及各组保留布尔值保存在seven_case_audit.json。MMR/Coverage为迭代选择，不伪造一个静态排序名次。

### Q16

Did Jennifer remind Li Hua about proper nutrition and hydration before Jake shared his tips for staying hydrated during the match?

**需求**：Jennifer营养/补水提醒与Jake赛中补水建议的时间先后；赛后恢复不是赛中建议。 实体：LiHua, Jennifer, Jake。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260804_14:00（映射Gold）|doc-70015e8f1df5fb9c9f96f4fd9cb69128|chunk-70015e8f1df5fb9c9f96f4fd9cb69128|21/92/40|是/否/否/否/否|
|20261001_18:00（映射Gold）|doc-574e57e545423e6edec3e4ef8ac731a2|chunk-34553b3b8f0e14152c1d4d40fbd03281, chunk-c87ea0668eff05eae496a6c755bddc98|—/99/—|否/否/否/否/否|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|partial|fully_supported|50.00%|
|Global|incorrect|partially_supported|0.00%|
|Adaptive|incorrect|partially_supported|0.00%|
|MMR|incorrect|partially_supported|0.00%|
|Coverage|abstain|partially_supported|0.00%|

Original保留Jennifer提醒（原生排名21），Global扩池后该文档排名92，另一个Jake赛中建议排名99，两者都出Top30；MMR也未保留两目标。Original用10月23赛后恢复替换10月1赛中建议而partial。这里有明确的目标阶段差异，不需要假设两件事之间有因果依赖。Adaptive熵指数0的旧诊断能把本题Recall提高0.50，MMR λ=.9却未改善本题Recall；不能把所有低排名都归为同一机制。

同题旧H2 B：Gold Recall=100.00%，task=correct，support=partially_supported。该旧判定非本轮独立重评，不将其与H3标签混成配对新实验。

### Q36

What special offerings did Hailey have for her backery shop in the month of May?

**需求**：五月的四项促销/产品/课程并集；四事件没有已证实的因果链。 实体：Hailey, LiHua。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260508_08:00（映射Gold）|doc-cd0fe4a47931a3b81bab256e32263f7b|chunk-cd0fe4a47931a3b81bab256e32263f7b|8/27/6|是/是/是/是/是|
|20260514_14:00（映射Gold）|doc-e8dfb8500a58b07d29d22215887c12e6|chunk-e8dfb8500a58b07d29d22215887c12e6|—/137/67|否/否/否/否/否|
|20260527_16:00（映射Gold）|doc-0cfee6601884d303b182786fa0ddffd4|chunk-0cfee6601884d303b182786fa0ddffd4|7/11/31|是/是/否/是/是|
|20260531_20:00（映射Gold）|doc-e5b480d6e52ac4e6914f13429db68350|chunk-e5b480d6e52ac4e6914f13429db68350|—/140/123|否/否/否/否/否|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|partial|partially_supported|50.00%|
|Global|partial|partially_supported|50.00%|
|Adaptive|partial|partially_supported|25.00%|
|MMR|partial|partially_supported|50.00%|
|Coverage|partial|partially_supported|50.00%|

Original保留母亲节与免费课程，夏季冰淇淋/糕点、香蕉榴莲芝士蛋糕在Top3阶段即被排除；Global对应rank137/140。Adaptive连免费课程也排到31。五组均partial；这是五月独立项目覆盖，不是已证明的事件依赖链。H2补齐全部Gold后仍漏掉夏季推广，说明选择丢项和Reader遗漏可以同时存在，不能把全部答案损失归给selector。

同题旧H2 B：Gold Recall=100.00%，task=partial，support=partially_supported。该旧判定非本轮独立重评，不将其与H3标签混成配对新实验。

### Q47

Is the time interval more than 7 days between Adam asking LiHua about the size of the fridge and Adam informing LiHua that the fridge will be delivered at 4pm next day?

**需求**：尺寸询问到配送通知的精确时长，与7天比较；不是配送实际到达时间。 实体：Adam, LiHua, fridge。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20261116_16:00（映射Gold）|doc-a0587b1e0d46647958c4655c8295f319|chunk-a0587b1e0d46647958c4655c8295f319|2/3/3|是/是/是/是/是|
|20261123_23:00（映射Gold）|doc-fe00fd159c3a23eaea26416c63078842|chunk-fe00fd159c3a23eaea26416c63078842|9/2/8|是/是/是/是/否|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|incorrect|partially_supported|100.00%|
|Global|incorrect|partially_supported|100.00%|
|Adaptive|incorrect|partially_supported|100.00%|
|MMR|incorrect|partially_supported|100.00%|
|Coverage|abstain|faithful_abstention|50.00%|

Original/Global/Adaptive/MMR保留两份完整目标原文，实际间隔175小时=7天7小时>7天，四组仍答No或把小时截掉；Coverage缺配送通知而弃答。相关排序已经成功的四组不能再由“未找回桥接证据”解释。问题比较的是通知时间，不是次日实际送达时间。

### Q49

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

**需求**：午餐安排与随后晚餐同意的时间先后；问题未要求直接因果或同一谈话。 实体：LiHua, Wolfgang。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260105_11:00（映射Gold）|doc-5cf114eda1be7708431f8d24097bf07b|chunk-5cf114eda1be7708431f8d24097bf07b|8/8/7|是/是/是/是/是|
|20260930_16:00（映射Gold）|doc-7d122b277cef3c621ef95a6652c1fe1b|chunk-7d122b277cef3c621ef95a6652c1fe1b|6/6/5|是/是/是/是/是|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|incorrect|partially_supported|100.00%|
|Global|incorrect|partially_supported|100.00%|
|Adaptive|incorrect|partially_supported|100.00%|
|MMR|incorrect|partially_supported|100.00%|
|Coverage|incorrect|partially_supported|100.00%|

两目标在Original/Global/Adaptive均处于前8，五组全部Gold齐全却都incorrect。回答把after额外解释成同一谈话、直接回应或因果触发，否认已经明示的日期先后。Q10出现同类解释，说明不只一个例子；但这是Reader的关系解释现象，不是源事实之间真实依赖未入图的证据。

### Q55

Did Adam Smith send Li Hua a reminder about the upcoming rent due date before Li Hua sent a message about having already transferred the rent on 20260301?

**需求**：提醒是否早于明确20260301的转账通知；其他月租周期不可替代。 实体：Adam, LiHua, rent。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260227_18:30（映射Gold）|doc-dc2c200ebe90d0ee39e0e09a787265d8|chunk-dc2c200ebe90d0ee39e0e09a787265d8|2/3/4|是/是/是/是/是|
|20260301_10:00（映射Gold）|doc-5194b916174034e608f68234ed7b5625|chunk-5194b916174034e608f68234ed7b5625|—/24/153|否/否/否/否/否|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|partial|partially_supported|85.71%|
|Global|incorrect|partially_supported|85.71%|
|Adaptive|incorrect|partially_supported|57.14%|
|MMR|partial|partially_supported|28.57%|
|Coverage|partial|fully_supported|57.14%|

明确3月1日通知是事件身份的硬约束。Original在Top3阶段漏此文档；Global把它排24，但前面片段先耗预算，token_cap跳过，fixed30保留；Adaptive排153。多组改答3月30/31或4月租金周期。旧参数诊断中Adaptive α=0提高Recall0.4286、MMR λ=.9提高0.5714，显示简单参数足以改变本题证据保留，但没有对应新答案，不宣称已修复QA。

同题旧H2 B：Gold Recall=100.00%，task=correct，support=partially_supported。该旧判定非本轮独立重评，不将其与H3标签混成配对新实验。

### Q73

When does Li Hua ask Jennifer Moore about adjusting the protein in her meal plan?

**需求**：参考指向1月22日新餐单蛋白调整，但题目未唯一限定该事件；11月20日蛋白粉与餐食调整被盲评接受。 实体：LiHua, Jennifer, protein/meal plan。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260122_15:00（映射Gold）|doc-46cc1ca5a18e70debd96bd63d22e3c95|chunk-46cc1ca5a18e70debd96bd63d22e3c95|—/245/—|否/否/否/否/否|
|20261120_20:00（替代原文）|doc-fc83a671f82565e889d3aee41938b8e5|chunk-fc83a671f82565e889d3aee41938b8e5|1/3/2|是/是/是/是/是|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|correct|fully_supported|0.00%|
|Global|correct|fully_supported|0.00%|
|Adaptive|correct|fully_supported|0.00%|
|MMR|correct|fully_supported|0.00%|
|Coverage|incorrect|partially_supported|0.00%|

这是日期查找，不是必须多跳。参考1月22日蛋白调整文档rank245，五组皆未保留；11月20日另一蛋白粉/餐食调整文档处于前3。按既有允许合法替代证据规则，前四组的11月20回答被判correct且完整支持，Coverage把它错标9月13。若问题严格指1月22，结论会不同；本轮不改评分。它是Gold映射和目标唯一性对照，不能作为共同QA失败宣传。

同题旧H2 B：Gold Recall=100.00%，task=correct，support=fully_supported。该旧判定非本轮独立重评，不将其与H3标签混成配对新实验。

### Q33

What is the opportunity that makes Wolfgang and Yuriko acquaitances?

**需求**：相识机会是LiHua介绍共同Sunday jam；3月19日单条原文已可回答。 实体：LiHua, Wolfgang, Yuriko。全部列出的目标/替代原文均已进入固定候选池。

|时间/参考属性|文档ID|候选Chunk ID|O/G/A排名|O/G/A/M/C是否保留|
|---|---|---|---|---|
|20260319_16:00（映射Gold）|doc-f3281427475f6d47792b7a67f82bebb6|chunk-f3281427475f6d47792b7a67f82bebb6|1/1/5|是/是/是/是/否|

|方法|任务判定|答案支持判定|Gold Recall|
|---|---|---|---|
|Original|correct|fully_supported|50.00%|
|Global|correct|fully_supported|50.00%|
|Adaptive|correct|fully_supported|50.00%|
|MMR|correct|fully_supported|50.00%|
|Coverage|correct|fully_supported|0.00%|

3月19单条介绍及Sunday jam计划足以说明相识机会，Original/Global rank1、Adaptive rank5。前四组保留该原文；Coverage以另一邀请原文和Entities摘要也正确回答。五组全部correct且完整支持，尽管五组Gold均不齐。此例证明文档齐全不是必要充分证据的同义词，也不能由Multi标签推断一定需要多个hop。

同题旧H2 B：Gold Recall=100.00%，task=correct，support=fully_supported。该旧判定非本轮独立重评，不将其与H3标签混成配对新实验。

## 6. 针对性文献核查：这些问题是否真的无人处理

核查日2026-10-17，窗口2023-10-17—2026-10-17。以下9项实际读取了方法和实验，不是依据标题归类；这不是穷尽式新颖性检索。未在本地复现这些论文，故“覆盖”表示已有问题设定、技术或评测直接重合，不等于证明已经修复本地某几题。正式会议论文与预印本分别标记，论文效果不跨数据集横比。

|工作、版本与原文|问题与技术机制（已读位置）|实际实验与控制|对本地失败的覆盖与边界|
|---|---|---|---|
|**P1 PAGE-RAG，Deng等，2026-08预印本v1**，[2608.29753](https://arxiv.org/html/2608.29753)|Method及附录A：在扩展候选上建查询局部来源图，以相关性、来源、特异性、hub/noise、连贯性评分路径，再作最小选择；明确区分连通与支持。|Experiments表1–3：HotpotQA/MuSiQue/2Wiki，最终5句或5个上游原生单元；有评分/选择消融与插件实验。最终单元相同不是严格等Token；本轮未见锁定同扩展池的强非图reranker对照。|直接覆盖“候选已有支持但固定预算选择失败”及hub/伪桥接，A/B宽泛设定均高度重合。来源与支持代理不保证逻辑充分；本地事件身份、Reader边界未验证。该不足是待比较问题，不是我们的创新证明。|
|**P2 PAGE-RAG，Chen等，2026-07预印本v1**，[2607.19301](https://arxiv.org/html/2607.19301)|PAGE-RAG节：保留原文底座、带证据绑定的图投影，按问题路由文本/邻域/路径/社区/重排，以充分性限制回答。|Evaluation表1–3：两本书可答94/88题、各12不可答，UltraDomain-Mix125题；有No Floor/Raw Graph等消融。**包含BM25+dense+reranking的强非图BDR基线**，但不是锁定同候选、严格等Token的比较。|覆盖图投影损失、query-aware路由、回答边界。不能说已有工作只管连通而不管原文或充分性；其系统级结果也不单独证明图选择优于同池强重排。|
|**P3 PACE / PaceMaker，2026-09预印本v1**，[2609.03293](https://arxiv.org/html/2609.03293)|§3–4：PACE是个人隐藏约束评测集；PaceMaker才是方法：反查询规划、混合融合、kNN图BFS、冲突相关证据过滤。|§5–7与附录B/D：3,249题、185个合成profiles；报告检索及判断质量。去遍历/去选择消融改变候选暴露或最终上下文，未隔离同池等预算纯图效应。|已研究“主题相关不等于决策关键”。个人请求与约束冲突，不等于多个来源对同一事实互相矛盾，不能拿它直接支撑C。未核出本地冻结池优势。|
|**P4 G-Retriever，NeurIPS2024**，[方法正文](https://arxiv.org/html/2402.07630)，[正式收录](https://proceedings.neurips.cc/paper_files/paper/2024/hash/efaf1c9726648c8ba363a5c927440529-Abstract-Conference.html)|§5.2–5.4：query相似度给节点/边奖励，以PCST权衡连通子图奖励与边成本，再作图/文本Reader编码。|§6、附录D：ExplaGraphs/SceneGraphs/WebQSP；检索与编码消融及k敏感性。减少平均文本不是严格等Token硬预算；引用图元素存在性不等于逻辑充分性。|已覆盖有成本的query-aware联合子图。可能带回低排桥接，也可能丢非桥接必要事实；不能由目标函数保证事件消歧、时长计算或答案正确。本地可修复题数未知。|
|**P5 End-to-End Beam Retrieval，NAACL2024**，[正式全文](https://aclanthology.org/2024.naacl-long.96.pdf)|§3：按问题和已选证据序列条件化下一跳，保留多条部分假设并学习停止。|§4–5：MuSiQue、Hotpot、2Wiki，候选10/20等；测beam、分类头；另以MDR的100条Fullwiki候选链重排。候选设置和编码长度与本地不同。|“单项不突出但联合有用”的研究已存在，不因MMR失败就成空白；未建立聊天目标事件唯一性及严格Token下充分性保证。|
|**P6 EventRAG，ACL2025**，[正式全文](https://aclanthology.org/2025.acl-long.830.pdf)|§2.1–2.3：事件KG、等价事件/实体融合、时间和逻辑关系，agent迭代检索、多事件推理及修正。|§3、附录A：UltraDomain/bioprotocol，MultiHopRAG前100题含比较、时间、推理、Null；有扩展/多事件推理消融。并非完全锁定同池、等推理预算。|与A的跨事件时间/逻辑建模直接重合。偏好评价/答案指标不构成本地充分集合与Reader归因；本地是否仍失败需实测。|
|**P7 KG²RAG，NAACL2025**，[正式全文](https://aclanthology.org/2025.naacl-long.449.pdf)|§2：语义seed后KG扩展，以相关性加权图的最大生成树/DFS组织chunk，三元组CE重排至k。|§3：Hotpot distractor与66,581文件Full；k/m与删三元组消融。去organization的平均chunk从8.11变16.76，不能当作等预算纯组织收益。|直接覆盖关系引导的chunk过滤/组织，不是一般实体Coverage。未验证虚假关联注入/来源可信融合，且扩展收益不能移植为固定池选择收益。|
|**P8 Sufficient Context，ICLR2025**，[已读正文](https://arxiv.org/html/2411.06037v2)，[正式版](https://openreview.net/pdf?id=Jjr2Odj8DJ)|§3：区分上下文充分性和答案归因，建立autorater；§5结合充分性与置信度作选择性回答。|§4–5：FreshQA452、Hotpot/MuSiQue各500题等，主要6k上下文；分析充分/不充分时错误与弃答，并测试选择性生成。|已经讨论“足够上下文仍答错”和“Gold/答案蕴含不等于充分”，不是本项目首创。论文不以优化检索选择器为主要目标，故不能宣称它已解决本地选择。|
|**P9 What Breaks KG-based RAG? / BRINK，EACL2026**，[正式全文](https://aclanthology.org/2026.eacl-long.114.pdf)|§3–4：用Horn规则保留body、删除直接head证据，建立有替代推理材料的不完整KG评测。|§5及附录：Family/FB15k-237/Wikidata5m，2,165/5,449/34,651题；完整/不完整配对，六系统；区分未检到替代路径与检到仍答错。各方法backbone不统一。|路径缺失/Reader失败分解已被研究。但“图中存在替代路径”不等于本地固定池已有完整支持；不是受控错边、同事实冲突或多源可信融合实验。|

## 两处名称和验证边界

两篇PAGE-RAG不能合并成一篇。P1在临时候选图上做证据提升；P2把原文底座、图治理、查询路由及充分性边界组成完整系统。本文PACE指P3，不指同缩写的药物推荐、服务延迟或工具权限论文。P2有强非图基线，而P1/P3本轮未见同池强reranker；这不等于后两者已被证明只靠弱基线获益。

MORSE：[出版社记录](https://link.springer.com/article/10.1007/s40747-026-02520-z)与摘要可核实，2026-09-21接受稿，尚非最终VoR。本轮PDF不可访问，**不将旧H3审计中的方法/消融段号当成本轮已读正文**，不纳入上述9项已读方法—实验比较，也不以其未知细节论证研究空白。已有P1/P4/P5/P6/P7足以说明宽泛方向的先行覆盖。

P1摘要与表1的平均答案增量口径本轮未能对齐，且缺少明确样本权重说明；本报告不搬用其收益数字。此处记录的是复核限制，不据此否定方法或推导本地胜负。

检索线索与阅读位置保存在phase2_verification/*.md。以上9篇没有在本地重跑，没有任何本地修复比例。不能把“论文未展示此控制”改写成“整个领域没有该方法”，也不能把本数据上尚未验证改写成“论文无法解决”。


## 多源可信融合补充核查

另实际阅读了[SCIMKG（AI Magazine 2026）](https://onlinelibrary.wiley.com/doi/full/10.1002/aaai.70062)的Fusion verification layer、Incremental knowledge update和实验表4–6、19–20。它已研究跨源实体对齐、规则/语义/路径验证、源可信度加权投票及增量谱系，直接覆盖C的宽泛机制。但数据入口错配、表4分域总量和总行不符、表6增量算术不符，故本轮仅用于范围重合，不把效果当可靠SOTA或声称已解决本地问题。不同关系可共存，其冲突定义也不能直接作为一般事实矛盾真值。

[ConflictBank（2024作者预印本v1）](https://arxiv.org/html/2408.12076)已读§2.2–2.5和§3.1–3.5：用对象替换、时间变化与语义变换构造冲突证据，比较12模型对单反证、原/反证及顺序的行为，并有内部冲突预训练实验。OAR/CAR等测回答偏好，不测融合后KG真值、源可信度和更新谱系，因此不能替代C的目标评测。本地尚无对应独立源身份、同事实有效时间与可信标签。

上述两项补充使方法/实验实际阅读总数为11；首表9项仍是选择/GraphRAG主比较集。ScienceDirect的Multi-source knowledge graph construction through LLM-assisted incremental fusion（S2667305326000499）返回403，方法和实验未核实，不用于创新判断。详细原文位置与风险见[CONFLICT_FUSION.md](phase2_verification/CONFLICT_FUSION.md)。


## 7. A/B/C三个方向的研究资格比较

|方向|问题是否明确|当前直接支持|先行重合与创新风险|现有环境是否适合|最小证据缺口|
|---|---|---|---|---|---|
|A 问题驱动联合选择|覆盖/事件身份清楚；“证据依赖必要”仍不清楚。|候选全Gold可达、参考选择损失、25题目标替代；但部分为Reader/标注。|P1/Beam/EventRAG/KG²RAG已直接覆盖联合、query-aware和关系引导。仅加时间/依赖图风险很高。|适合做固定池诊断，不足以训练/发布新方法。|清理事件唯一性；调参和同池强reranker；现有联合方法对照；Reader可解性控制。|
|B 可靠图路径|只有把边/路径的来源、语义支持、对选择的影响分别定义才明确。|有连通跨主题路径和公共实现问题；没有逐边/路径真值与因果效应频率。|P1连通—支持差、P2图治理/原文底座、G-Retriever/BRINK等高度相关。|可补少量路径审计；当前数据不能证明是主瓶颈。|核验边/路径支持及最终影响；同候选改变图信息的诊断，区分实现bug与结构机制。|
|C 多源可信融合|本轮还未定义冲突、同一事实时间范围、可信度真值。|多人物/多文档不等于多源可信融合；Gold歧义和不同租期不是来源互斥断言。|PACE的请求冲突也不是事实来源冲突；不能只换术语。SCIMKG已覆盖多源对齐、可信裁决和谱系，但其效果证据有核查风险；ConflictBank测冲突行为，均不提供本地融合真值。|不适合直接沿用当前任务；需新增数据目标与评测；按当前可复用资源判断，转换成本较高，并非实测成本结论。|先证明同事实/同有效时间的真实矛盾、独立来源及可信标签；若无则停止此方向。|

现有图有2241节点、3436边；文档记录仅content，边字段为weight/description/keywords/source_id。source_id允许回原文，不是独立来源可信度。当前没有实体—事实—有效时间的冲突金标准，也没有来源可靠性标签；这表示C的发生频率未知，不表示所有源文绝无冲突。

## 8. 最值得继续检验的一个科学问题

**在必要证据已经可达、问题事件指称明确、Reader在充分证据下可解的条件下，问题特定的联合证据选择，是否比同候选同预算的强独立重排产生无法由参数和顺序解释的增益？**

它把三个条件置于前提，不再用Gold缺失自动推断依赖缺失。Q16/Q55提供目标身份与组合完整性对照，Q47/Q49提供Reader对照，Q33/Q73提供Gold必要性反例。该问题最接近A，但当前答案尚未知；其宽泛版本已经被P1/P5/P6研究，不能以问题措辞作为首创。

**H0（必须保留）**：修正事件歧义、合理调参并使用强独立reranker之后，联合图选择没有剩余收益；原H3负结果主要由公共打分/代理、Gold和Reader造成。若H0成立，停止“需要新依赖算法”的论证。

**H1（待验证）**：在清洁、Reader可解的互补证据子集上，现有独立重排仍系统丢失某个问题约束对应的见证，而已有联合选择可提高真实充分性与支持性；这种差异在独立问题和控制顺序后保留。H1成立首先支持联合选择值得研究，不自动支持新算法，因为PAGE/Beam等可能已经足够。

**潜在机制只到假设层**：分开验证“可溯源/相连”与“支持了问题的哪个事件、角色、时间约束”，检验支持组合是否满足明确问题算子，而不是奖励一般实体覆盖或惩罚表面重复。本轮不设计网络、训练目标或新架构。P1/P2已经有相近构想；只有定位了它们和强重排都不能解释的、可重复的具体边界后，才可能谈技术创新。当前不存在已经成立的独特新机制。

## 9. 最小下一轮验证：先辨别，未过关即停止

以下是后续实验建议，本轮未执行任何新增生成或新选择算法。所有66题已被反复诊断，不能再当未看过的确认性测试集。

**第一步：先做标注与可解性核对，不加模型。** 对66题记录目标事件/角色/时态/时间区间、合法替代见证、单文档/独立列表/比较/真正链式依赖；至少两人独立核查后仲裁。优先审Q1/2/7/14/22/54/56/73/80及Q38/39的完成状态。参考Gold只作定位，不强制全部必要。保留多种合理配对的题不得充当单一答案算法胜负证据。交付独立的“实际充分证据是否保留”标签；若无法形成可靠标签，停止新算法主张。

**第二步：只做冻结池上的现有方法对照。** 先在清洁的全量诊断题上离线比较：Global、在验证条件下固定参数的MMR/Quota、一个现成query-document强reranker，以及P1已发表为预印本的支持提升实例。需要时以PCST或Beam作机制对照，明确只复用选择组件与完整系统复现的区别。固定候选、≤30完整块及同Token上限，同时报告真实长度；强reranker与图方法应共享检索材料，并控制额外LLM/计算预算。不得在66题上挑Gold最优参数再称无Gold测试。若现有重排或合理参数已经消除目标现象，不能排除H0，应停止新模型的必要性论证。

**第三步：Reader可解性控制与小规模答案验证，先建立控制再作机制判断。** 用预先按错误层分层确定的至多12题，每题先用人工核实充分的上下文、原Prompt及固定Reader做控制，再测试两种新选择上下文，至多36个新payload；Original及H2 Oracle仅在完整payload一致时复用。人类判充分不等于固定Reader可解，未通过控制的题单独报告，不得用其QA零增益否定选择机制。选4个证据已齐的Reader控制题（如Q5/10/47/49）可另作“读取事件/日期再给结论”的格式诊断，最多再4次。上限40是成本封顶，不是检验效能保证；改Prompt的结果不能复用旧响应。问题/模型/生成参数固定，位置和长度尽可能匹配，答案真值及证据支持独立盲评。新增外发需另行授权，不在本轮发出。

**判别与停止规则**：只涨Gold不涨真正充分性，不支持H1；充分性升但Reader不改善，优先Reader/支持性研究而非继续优化依赖选择；强独立重排和图方法无可靠差异，不支持图必要性；P1等既有方法修好而无剩余明确边界，做应用复现而非宣称新算法。只有清洁证据上联合选择的剩余增益、所需图关系的独立贡献和先行差异均获得验证，才考虑从D改判A或B。12题pilot不估计总体显著性，正式主张须新增未用于诊断的独立问题/数据并预先规定统计。

对B，最小增加的是边/路径—源句—问题事实的语义审计及其对实际选取的影响，不是先训练可信路径模型。对C，先做数据目标审计；没有真实冲突及可信度目标就停止，不为了方向另造冲突故事。

## 10. 可支持与不能支持的最终结论

**可支持**：在本固定有效池中，参考证据选择损失真实且重复；默认MMR/Quota/实体Coverage的代理或配置有可观察问题；事件身份替代与证据已在上下文时的输出错误重复出现；Gold文档完整、实际充分与答案支持性必须分开。

**不能支持**：所有失败来自跨事件依赖；某类selector普遍无效；简单调参一定足够；强现有reranker或PAGE等仍无法处理；图边虚假/因果关系丢失是主因；存在可度量的多源可信融合需求；已经找到未被研究的技术空白。

**最终仍为D。** 下一轮最有价值的产物应是能排除错误机制的受控证据，而不是先提出一个新模型，再把已知的预算、Reader和Gold问题统一包装成依赖缺失。

## 11. 复现、来源与限制

全部输入哈希见input_fingerprint.json；全66机械指标、306个遗漏单元见full66_audit.json；25题57个事件替代编码与22个Gold齐仍incorrect结果见mechanism_statistics.json；七例源文/ID/rank见seven_case_audit.json；每题实体与完整参考原文见question_evidence_cards.json。文献逐项方法/实验核查在phase2_verification/，检索范围与入口在search_log.json。

```powershell
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/audit_all66.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/summarize_mechanisms.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/case_audit.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/audit_graph_schema.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/build_question_cards.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/make_report.py
& D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/validate_report.py
```

限制：单一合成聊天环境、64种问题文本、一个生成模型、同家族模型旧盲评而非人类真值、单次生成、事后分析与单人机制编码。所有“至少/保守”计数只在明确规则下成立；没有把全部候选或全部路径逐条作新的语义判定。原评审不确定、Gold冗余、事件配对以及计划/完成状态均会限制算法归因。文献为定向覆盖，不是穷尽搜索；MORSE正文访问缺口已披露。没有新增模型效果或假定的修复率。
