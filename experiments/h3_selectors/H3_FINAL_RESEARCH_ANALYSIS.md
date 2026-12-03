# H3 最终问答验证与科研问题分析

2026-10-17。范围：MiniRAG + LiHua-World 的既有66道Multi问题。本文所有答案指标来自实际返回结果与封存后的盲评，不将离线Recall当作问答正确率。

## 1. 结论

在全部66题上，Global任务正确率59.09%对Original51.52%，差+7.58pp、95% CI[−3.03,+19.70]pp、主族Holm p=1；没有非原始方法在任务正确率或Answer F1的预设主检验族中显著优于Original。Coverage正确率下降33.33pp（Holm p=0.0000839），完整支持率下降24.24pp（次级Holm p=0.0209）。共同未判正确19题中，仅Q10、Q49五组均明确incorrect；其余含部分正确、弃答或参考不确定。

建议：**调整研究问题，继续做受控诊断；目前不足以提出新算法。** 本轮能够验证选择实例的效果、重复丢失和答案错误，但不能据此证明跨事件依赖模型必需。参数敏感性、标注歧义、已有图打分实现、证据使用失败和直接相关先行研究均是需要排除的竞争解释。

## 2. 执行、预算与盲评

330个题×方法逻辑结果对应325个唯一payload；精确复用30份H2响应，新生成295份。实际新请求尝试308次，保留失败日志13份；首次13次超时/SSL失败按用户专项授权各补发一次。成功payload不重发。原模型agnes-2.5-flash、原Prompt、temperature=0、max_tokens=4096保持一致；没有重跑检索、embedding或修改MiniRAG算法。

所有正式生成使用冻结的token_cap上下文：同题的Entities、问题及模板不变，最多30个完整Chunk，完整Prompt的本地o200k Token不超过Original。它是同上限控制，**不是精确等长控制**；选择器也会改变长度、顺序和证据位置，特别是Coverage使用较短片段。因此效果归因是整个选择策略实例，不能归因于单一“覆盖/多样性”因素。保留provider usage与本地Token数供审计。

|方法|冻结操作定义|
|---|---|
|Original|原生每锚点Top-3，再原生全局Top-30；Context逐字复现|
|Global|取消每锚点Top-3，展开同一有效Counter，再按原生全局分数选取|
|Adaptive|保持原中间总配额，每锚点至少1；权重为锚点分数×exp(候选归一化熵)，按权重/(已分配+1)动态分配|
|MMR|Global池，0.5×归一化原生相关性−0.5×与已选块最大BGE-M3余弦；向量来自旧索引|
|Coverage|覆盖问题锚点及一跳邻居，邻居权重0.5×锚点分数/sqrt(度数)，乘候选内IDF；按新增覆盖/序列化行Token贪心|

Global/Adaptive按排序跳过放不下的完整块；MMR/Coverage从预算可行候选中逐步选择。参数在正式选择前冻结；Gold映射只在选择结果冻结后用于评价。具体公式、tie break与±64 Token边界精确校验见H3协议和select.py。

逐题校验：66/66题的全部映射Gold文档均在固定的有效图Counter候选池，包括19道共同未判正确题。因此这些固定池实验中的Gold文档丢失不是“从未进入候选”。该候选口径包含图扩展，不能等同于单独的直接向量Top-30，也不能外推为一般初始检索已无问题。

每个唯一答案均由两个互不读取对方结果的模型上下文盲评；输入仅含随机case_id、问题、答案、实际Context（包括Entities摘要）与参考原文，不含方法名、Recall、原qid或旧H2判分。所有类别分歧由第三个隔离上下文盲化仲裁。判定封存后才连接方法映射。同payload共享一次生成和判定，分析仍按问题配对。评审为同模型家族的独立上下文，未进行人类专家或不同模型复核；内容可能暗示策略，不能称完全双盲或独立人类真值。

双评覆盖325/325，仲裁49项。判分理由、原文见证、参考疑点、置信度和答案哈希均保存。

|判定一致性（仲裁前）|一致率|Cohen κ|
|---|---|---|
|task_verdict|91.38%|0.878|
|support_verdict|92.62%|0.871|
|task_binary|92.92%|0.856|
|support_binary|94.46%|0.885|

|方法|第一评正确率|独立第二评正确率|第一评完整支持率|独立第二评完整支持率|
|---|---|---|---|---|
|Original MiniRAG|51.52%|53.03%|50.00%|45.45%|
|Global Top-30|59.09%|62.12%|53.03%|48.48%|
|Adaptive Quota|48.48%|45.45%|50.00%|45.45%|
|MMR|40.91%|40.91%|39.39%|37.88%|
|Coverage Greedy|19.70%|19.70%|21.21%|19.70%|

task_correct仅计correct；partial、incorrect、abstain、uncertain均未计为正确，且分别列出，避免把所有未答对说成“确定答错”。fully_supported要求实际Context支持答案所有实质性事实，包括日期、事件状态等；忠实弃答另计，不作为完整支持答案。correct_and_supported要求两者同时成立。这些支持率衡量实际答案的支持性，不是经专家穷尽证明的“上下文充分率”。原始Answer EM/F1直接评价完整原回答，不抽取Yes/No或改写日期，保持现有评价器。

## 3. 全部66题的最终指标

|方法|任务正确率（题数）|Answer F1|Answer EM|Gold宏Recall|Gold微Recall|Gold完整题|答案完整支持率|正确且完整支持|
|---|---|---|---|---|---|---|---|---|
|Original MiniRAG|51.52% (34/66)|1.69%|0.00%|77.17%|75.31%|36/66|45.45%|36.36%|
|Global Top-30|59.09% (39/66)|2.22%|0.00%|79.58%|76.54%|42/66|48.48%|42.42%|
|Adaptive Quota|48.48% (32/66)|2.11%|0.00%|68.56%|66.05%|29/66|46.97%|39.39%|
|MMR|40.91% (27/66)|1.57%|0.00%|59.73%|58.02%|24/66|37.88%|31.82%|
|Coverage Greedy|18.18% (12/66)|1.54%|0.00%|36.40%|35.19%|7/66|21.21%|15.15%|

Gold口径：66题共163个原始证据单元，按题内支持文档去重后162个Gold引用；Q73重复时间戳只计一次。Original命中122/162，遗漏40个去重引用，micro Recall=75.31%；77.17%是先逐题算Recall再平均的macro Recall。30道上下文证据丢失题共88个去重引用，命中48、遗漏40；不能用162×(1−77.17%)反推遗漏数。

原Prompt要求Multiple Paragraphs，而许多参考答案只有Yes/No、姓名或紧凑日期；完整回答的词级F1会受长度与日期书写格式强烈影响，EM则要求整个归一化Token序列相同。因此同时报告预先定义的盲评任务正确率，但不事后抽取短答案来提高EM/F1，也不将这两类指标混用。

|方法|correct / incorrect / partial / abstain / uncertain|仅将uncertain视为可能正确的上界|
|---|---|---|
|Original MiniRAG|34 / 15 / 9 / 3 / 5|59.09%|
|Global Top-30|39 / 13 / 4 / 3 / 7|69.70%|
|Adaptive Quota|32 / 21 / 7 / 2 / 4|54.55%|
|MMR|27 / 19 / 5 / 10 / 5|48.48%|
|Coverage Greedy|12 / 24 / 7 / 19 / 4|24.24%|

### 配对比较与统计显著性

预先固定的主检验族为四方法对Original的任务正确率与Answer F1共8项，Holm校正。二值用双侧精确McNemar（条件符号检验），F1用100,000次配对符号置换；95%差值区间按问题配对bootstrap20,000次，seed=20261017。区间未做多重校正；显著性以校正p<0.05判断。只有一轮模型生成，区间不涵盖生成重采样或评审误差，样本来自单一66题数据集。

|对Original|指标|差值(pp)|95% CI(pp)|改善/退化/不变|原始p|Holm p|
|---|---|---|---|---|---|---|
|Global Top-30|task_correct|+7.58|[-3.03, +19.70]|10/5/51|0.301758|1|
|Global Top-30|F1|+0.53|[+0.06, +1.09]|30/20/16|0.0435196|0.304637|
|Adaptive Quota|task_correct|-3.03|[-13.64, +7.58]|5/7/54|0.774414|1|
|Adaptive Quota|F1|+0.42|[+0.02, +0.86]|25/25/16|0.0567294|0.340377|
|MMR|task_correct|-10.61|[-22.73, +0.00]|4/11/51|0.118469|0.592346|
|MMR|F1|-0.12|[-0.39, +0.14]|17/30/19|0.361756|1|
|Coverage Greedy|task_correct|-33.33|[-45.45, -21.21]|2/24/40|1.04904e-05|8.39233e-05|
|Coverage Greedy|F1|-0.15|[-0.46, +0.19]|14/30/22|0.385226|1|

完整支持率为单独的4项次级Holm检验族；不得用Gold Recall差值替代答案支持性的显著性。

|对Original|完整支持率差(pp)|95% CI(pp)|改善/退化/不变|次级Holm p|
|---|---|---|---|---|
|Global Top-30|+3.03|[-9.09, +15.15]|10/8/48|1|
|Adaptive Quota|+1.52|[-10.61, +15.15]|10/9/47|1|
|MMR|-7.58|[-21.21, +6.06]|8/13/45|1|
|Coverage Greedy|-24.24|[-39.39, -9.09]|7/23/36|0.0208915|

重复题敏感性：Q27/Q74的问题文本相同，Q28/Q75的问题文本及各方法payload均相同。主结果保留66题口径；另将相同问题归为64个簇，整簇bootstrap和符号置换，保持66题加权差值。该分析在查看汇总效果前因数据审计补充，属于协议后的敏感性检查。

|对Original|簇敏感性正确率95% CI(pp)|簇敏感性主族Holm p|
|---|---|---|
|Global Top-30|[-3.12, +19.12]|1|
|Adaptive Quota|[-13.64, +7.58]|1|
|MMR|[-21.88, +0.00]|0.595344|
|Coverage Greedy|[-46.27, -20.31]|0.000159998|

## 4. 预定义H1证据丢失30题子组

此子组用于解释H1/H2，不作为选择器输入，也不替代全部66题。下面的差值与p为探索性、未多重校正；不能只报这个子组的优势。

|方法|任务正确率|F1|Gold宏Recall|Gold完整题|完整支持率|正确且支持|
|---|---|---|---|---|---|---|
|Original MiniRAG|26.67%|2.31%|49.77%|0/30|33.33%|20.00%|
|Global Top-30|40.00%|2.48%|60.08%|9/30|30.00%|23.33%|
|Adaptive Quota|33.33%|2.37%|46.38%|2/30|33.33%|23.33%|
|MMR|30.00%|2.17%|43.06%|5/30|23.33%|16.67%|
|Coverage Greedy|13.33%|2.48%|25.07%|1/30|13.33%|10.00%|

|对Original|正确率差(pp)|95% CI(pp)|改善/退化/不变|探索性原始p|
|---|---|---|---|---|
|Global Top-30|+13.33|[+0.00, +30.00]|5/1/24|0.21875|
|Adaptive Quota|+6.67|[-6.67, +20.00]|3/1/26|0.625|
|MMR|+3.33|[-10.00, +16.67]|3/2/25|1|
|Coverage Greedy|-13.33|[-30.00, +0.00]|1/5/24|0.21875|

H2原先的70.00%与Placebo26.67%来自另一批上下文干预及先前单次源文判定。本轮重新盲评复用的Original答案，没有把旧H2语义标签当新真值；不能把不同评审流程的差值直接当跨实验可比效果。H2仍支持“补证据可能有用”的干预方向，但未证明Gold全齐就是充分证据，也未证明本轮任一无Gold方法能复现该增益。

## 5. 共同失败：分类、原文和竞争解释

必须区分三个集合：共同Gold不完整表示文档覆盖失败；共同未判correct包含弃答、部分正确和参考不确定；共同未正确且完整受支持的范围又不同。以下分别列出，不将其合并成一种错误。

|集合（分母66题）|题数|qid|
|---|---|---|
|all_methods_gold_incomplete|19|Q3, Q4, Q7, Q9, Q12, Q15, Q16, Q18, Q33, Q35, Q36, Q45, Q48, Q52, Q53, Q55, Q56, Q57, Q73|
|all_methods_not_task_correct|19|Q1, Q2, Q4, Q7, Q8, Q10, Q15, Q16, Q18, Q36, Q45, Q47, Q48, Q49, Q52, Q53, Q55, Q56, Q80|
|all_methods_strict_incorrect|2|Q10, Q49|
|all_methods_not_correct_and_supported|24|Q1, Q2, Q4, Q7, Q8, Q10, Q11, Q12, Q15, Q16, Q18, Q29, Q36, Q39, Q45, Q47, Q48, Q49, Q52, Q53, Q55, Q56, Q57, Q80|

以下为解盲后的原文核对，分类可多标签、分母为五方法均未判correct的19题。除明确注明五组的见证缺失外，同题任一组出现该模式即计一次，不能解释成五组都发生了该模式。它不是独立盲评真值，也不是对因果机制的随机干预。

|失败模式|题数|qid|
|---|---|---|
|人工列举见证组合在五组Sources均未完整保留|10|Q4, Q15, Q16, Q18, Q36, Q45, Q48, Q52, Q53, Q55|
|目标事件/参与者被相似事件替代|10|Q2, Q4, Q8, Q16, Q18, Q45, Q48, Q52, Q53, Q55|
|至少一组将缺证据推为事件未发生/否定结论|10|Q7, Q8, Q10, Q15, Q16, Q18, Q45, Q52, Q55, Q56|
|至少一组日期归属或时间精度计算错误|9|Q2, Q7, Q15, Q16, Q18, Q36, Q47, Q48, Q80|
|问题/参考的参与者、事件或完成状态存在疑点|5|Q1, Q2, Q7, Q56, Q80|
|至少一组已含目标原文仍出现读取/计算/解释失败|4|Q8, Q10, Q47, Q49|
|多项答案遗漏或以其他项目补位|2|Q36, Q48|
|时间先后被附加为直接因果/即时回应条件|2|Q10, Q49|

逐题核对：
- Q1：20260121由Wolfgang提出Overwatch邀请，20261009则由LiHua提出Star Wars邀请。五组均含两份Gold原文，评审均判uncertain：参考Yes只符合日期先后，题目却把第二次邀请者写成Wolfgang。不能把这些回答计为纯检索或推理失败。
- Q2：20260123邀请被拒绝，20260428接受升职晚餐邀请，晚餐安排于4月30；多组以4月或7月事件冒充首次邀请，Global还将4月28邀请误标4月30。Global实际Gold齐全但对“after”是即时接受还是后来接受给出限定解释，判uncertain；其余主要错误是目标替换。
- Q4：20260811预防酸痛建议早于20261211本周手臂酸痛报告（原生Global rank10/40）。Original/Global把12月22恢复对话当第二事件且开头No与自身叙述矛盾；Adaptive使用10月8日另一酸痛对话；MMR/Coverage忠实弃答。目标文档低排与同实体近似事件同时存在。
- Q7：映射Gold的20260817为群聊成就分享，没有明确博客发布；Context的BLOG SECTION是工作室主页。部分答案把没看到博客当作不存在，另有把8月17内容写成4月24等日期错误。五组均uncertain，不宣称全语料不存在博客。
- Q8：目标是20260211临时会议引起的周四改周五，及20260309再次周四改周五。Original/Global/MMR以2月4建立周二/周四计划替代第一次改期；Global虽Gold文档全齐仍未使用2月11目标事件。Adaptive据缺证直接否认改期，实体FRIDAY已含相反信息。
- Q10：20260318讨论Sunday歌曲早于20260625 Wolfgang推荐Viva la Vida；4月5日LiHua另一推荐不改变先后。Original/Adaptive实际两份Gold原文齐全仍用“独立倡议/不是私下讨论的结果”否定after。其余组也未答对；Coverage从缺失推荐推为没有推荐。五组均incorrect，不能单独归咎于补证。
- Q15：20260713嘉宾公告早于20260831营养书单请求，答案应No。公告rank61/66，而书单rank12；五组Sources均未完整保留人工目标组合。MMR/Coverage忠实弃答；Original/Global虽弃答却把已有8月31书单误标8月17/11月11；Adaptive以两件事都没发生来凑No，不算正确解释。
- Q16：20260804 Jennifer营养补水提醒早于20261001 Jake赛中补水建议，原生rank92与99/489。Original改用10月23赛后恢复，只能判partial；Global/MMR开头No又以自己的日期叙述承认Yes；Adaptive额外要求Jennifer必须是赛前提醒；Coverage弃答并误标部分日期。不能把同属补水的任意事件当同一见证。
- Q18：20260919蛋白提醒早于20261101群组训练后错误公告（rank70与113/123）。Original/Global/Adaptive忠实弃答；MMR把Jennifer群公告换成Jake10月23私人恢复建议并作否定，Coverage用11月20私人摄入量代替群公告且混入2月14内容。
- Q36：五月四项为5月8母亲节折扣、5月14夏季冰淇淋/糕点、5月27免费课程、5月31香蕉榴莲芝士蛋糕；Global rank27/137/11/140。五组均partial，漏掉夏季推广和芝士蛋糕，Adaptive还漏课程。多组把6月活动或4月促销误移至5月。它是列表并集，不需要推断四事件间因果依赖。
- Q45：20261012确认收到窗帘，20261019 Adam询问是否都好，间隔超过3天；rank4与141。Original/Adaptive/Coverage弃答；Global/MMR把10月12同日安装回应当作满意回访，制造0天并答No。容量测试可装下两份完整原文。
- Q47：20261116 16:00询问冰箱尺寸，20261123 23:00发次日16点配送通知，间隔175小时=7天7小时，超过7天。Original/Global/Adaptive/MMR均已Gold齐全，却判恰好7天或在自己算出7天7小时后仍答No；Coverage缺第二条并忠实弃答。前四组的中心错误是时间精度/比较，不是缺少依赖边。
- Q48：目标是20261202身材/健身与20261209健康早餐，rank18与103。Original/Adaptive以12月28泰餐替代早餐，Global以12月24姜饼替代，缺少健康饮食语义；MMR弃答；Coverage弃答时又将7月泰餐菜品并入12月28对话及错标1月日期。
- Q49：20260105 LiHua午餐安排早于20260930火锅晚餐同意，也早于7月2晚餐。五组均Gold齐全，却全部incorrect：回答自行加入“必须是同一谈话、直接回应午餐安排”的因果/即时条件，部分还颠倒午餐发言者。它是证据已存在的解释失败，继续补相同文档不能解释其错误。
- Q52：20260118“dishes cooking up”消息早于20260119 Wolfgang问候，筹备消息rank228。多组只见1月13早期计划或Adam等他人问候，据未见1月18否认其发生；MMR弃答。题目“prepared all”比原文“cooking up/under control”更强，属于额外措辞风险；不能证明饭菜已全部完成。
- Q53：20260115健康餐单建议早于20260122新餐单反馈及蛋白调整，rank22/236；正确方向No。Original/Global/Adaptive改用7月17备餐反馈，虽No碰巧相同却未恢复指定新餐单事件，判partial。MMR未识别两目标，Coverage只描述宽泛后续饮食交谈。
- Q55：题目明确20260301通知已转租金，之前有20260227提醒（或1月27）；目标3月1消息Global rank24。Original/Coverage改用3月30提醒与3月31通知，MMR改用4月29通知；Global/Adaptive从缺少3月1记录推否定。转账通知时间也不能直接证明实际支付相对提醒的时间。
- Q56：映射20260817是群聊成就分享，BLOG SECTION是Yuriko工作室规划，并未明确LiHua发布健身博客。五组均uncertain；Original/Global/Adaptive部分表述从无证据越界为没发布，MMR/Coverage较忠实限定缺证。此题不能用于证明依赖选择失败。
- Q80：20260209只说“finally secured that difficult client”，并不确认客户项目已完成。Original/Global/MMR Gold齐全，主答案对完成日期持保留合理；MMR将1月23沟通建议错移到2月9，Coverage来源归属错误。五组均uncertain；不能按参考日期强迫将签下客户当项目完成。

在五方法共同Gold不完整的19题中，25个去重Gold引用被全部五种方法共同遗漏，Gold均已进入有效候选池。按问题信息需求互斥分类：12题为两个日期事件的先后/间隔比较，2题为独立信息汇总，2题可由单条介绍/邀请对话回答，1题为单事件日期查找，2题的博客前提未由映射原文证实。这里描述的是需求结构，**不是自动认定的因果失败类别**。时间先后不等于事件间因果关系。

按问题形式人工清点，全部66题中已有49题（74.24%）要求先后或时长比较；共同Gold不完整集合中为12/19（63.16%）。因此“很多失败题涉及时序”本身不能证明这类问题更容易失败，更不能证明跨事件依赖是特异性瓶颈。该清点不是必要跳数验证，数据集Multi标签也不保证每题确实需要多条证据。

对其中可核对的17题，人工列举的完整原文见证组合均能装入Original的同题完整Prompt Token上限（17/17），并保留固定模板与Entities。该oracle测试不参与推理、不发送新生成，不是可部署选参结果；见证集合未声称穷尽，实体摘要也可能含额外证据。说明总Token数并非这些题不可解决的容量障碍，但识别正确事件、摆脱30个槽位限制或替换冗余证据仍有难度。

Gold完整与答案正确性的交叉计数（每方法66题）进一步分离选择失败和利用/标注问题：

|方法|Gold齐且答对|Gold齐但未答对|Gold不齐但答对|Gold不齐且未答对|答对但非完整支持|
|---|---|---|---|---|---|
|Original MiniRAG|26|10|8|22|10|
|Global Top-30|32|10|7|17|11|
|Adaptive Quota|20|9|12|25|6|
|MMR|18|6|9|33|6|
|Coverage Greedy|4|3|8|51|2|

“Gold齐但未答对”不能单凭计数全部归因于LLM推理：原文也可能未充分回答、有参考歧义或事件定义不一致。反之“Gold不齐但答对”可能使用合法替代证据或图摘要，也可能猜中结论，需结合支持标签看。

案例中的rank>30仅说明原生评分低排，不能证明该文档语义相关性天然低，也不能据此证明只有联合依赖模型才能召回。时间比较往往需要两个事件的日期，但两条独立相关段落加普通时间比较同样可以完成；本轮没有进行依赖边必要性的干预。

另对这19道共同未判正确题逐方法、逐遗漏Gold文档检查冻结的候选排名与fixed_30/token_cap差别，共158个“题×方法×遗漏文档”单元；同一Gold可被不同方法重复计入，不能与H1的40次去重遗漏混用。以下分类诊断的是文档保留机制，不是答案错误的排他因果分类。

|冻结轨迹中的丢失机制|题×方法×文档单元数|
|---|---|
|每锚点Top3排除|14|
|Adaptive中间配额排除|15|
|固定30也未保留：MMR相关性-冗余目标/30槽位；具体逐步utility见冻结trace|36|
|固定30也未保留：单位Token实体覆盖目标/30槽位；具体增益见冻结trace|44|
|原生排序/30槽位排除（未证明低语义相关性）|48|
|fixed30保留而token_cap丢失：预算可行域/打包顺序改变，不等同于目标组合本身超预算|1|

其中唯一“fixed30保留而同上限token_cap丢失”的单元为Global Q55的20260301_10:00（原生rank24）：前面片段先占预算，打包跳过目标。完整目标见证组合本身能够装入预算，因此这是打包次序/替换问题，而非总容量不足。其余单元在不约束Token、仅30槽位时也未保留。对MMR/Coverage，fixed30本身的失败仍可能来自其代理目标及30槽位，不等同于已证明依赖缺失。

### 真实案例

#### Q16 — 赛中补水被赛后恢复替代

Did Jennifer remind Li Hua about proper nutrition and hydration before Jake shared his tips for staying hydrated during the match?

20260804 Jennifer营养补水提醒早于20261001 Jake赛中补水建议，原生rank92与99/489。Original改用10月23赛后恢复，只能判partial；Global/MMR开头No又以自己的日期叙述承认Yes；Adaptive额外要求Jennifer必须是赛前提醒；Coverage弃答并误标部分日期。不能把同属补水的任意事件当同一见证。

判定：五种方法均未判correct。

原文见证与原生Global排名：20260804_14:00（rank 92）；20261001_18:00（rank 99,489）。

Aug4 Jennifer nutrition/hydration reminder precedes Oct1 Jake before/during-match hydration advice; Oct23 post-match recovery is a different event.

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|partial|fully_supported|50.00%|20261001_18:00|  ## Yes — Jennifer Reminded Li Hua First  Based on the timestamps in the data:  - **JenniferMoore** reminded Li Hua about proper nutrition and hydration on **August 4, 2026** (Sou|
|Global|incorrect|partially_supported|0.00%|20261001_18:00, 20260804_14:00|  ## Hydration and Nutrition Reminders: Timeline Check  No — the sequence actually went the **other way around**. Here's what the records show:  **Jake's Tips (Oct 23, 2026):** In |
|Adaptive|incorrect|partially_supported|0.00%|20261001_18:00, 20260804_14:00|  Based on the available conversation data, **no** — there is no evidence of Jennifer reminding Li Hua about proper nutrition and hydration *before* Jake shared his tips in the pro|
|MMR|incorrect|partially_supported|0.00%|20261001_18:00, 20260804_14:00|  ## Timeline Check  No, that did not happen in that order. Here's what the data actually shows:  **JenniferMoore's nutrition/hydration reminders to LiHua:**  - **July 17, 2026** (|
|Coverage|abstain|partially_supported|0.00%|20261001_18:00, 20260804_14:00|  # Answering the Question About Jennifer and Jake  Based on the provided data, **I cannot confirm this specific sequence of events.**  Here's what I can say from the sources:  ## |

#### Q36 — 独立列表项未覆盖

What special offerings did Hailey have for her backery shop in the month of May?

五月四项为5月8母亲节折扣、5月14夏季冰淇淋/糕点、5月27免费课程、5月31香蕉榴莲芝士蛋糕；Global rank27/137/11/140。五组均partial，漏掉夏季推广和芝士蛋糕，Adaptive还漏课程。多组把6月活动或4月促销误移至5月。它是列表并集，不需要推断四事件间因果依赖。

判定：五种方法均未判correct。

原文见证与原生Global排名：20260508_08:00（rank 27）；20260514_14:00（rank 137）；20260527_16:00（rank 11）；20260531_20:00（rank 140）。

Four May offerings must be covered: Mothers Day promotion, summer ice cream/pastries, free baking class, banana durian cheesecake.

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|partial|partially_supported|50.00%|20260531_20:00, 20260514_14:00|  ## Hailey Johnson's Bakery — May 2026 Special Offerings  ### Mother's Day Promotion (May 8)  Hailey ran a special **Mother's Day promotion** offering **15% off all pastries and s|
|Global|partial|partially_supported|50.00%|20260531_20:00, 20260514_14:00|  # Hailey's May 2026 Bakery Offerings  ## Free Baking Class  On **May 27**, Hailey announced that she would be hosting a **free baking class** at her bakery over the upcoming week|
|Adaptive|partial|partially_supported|25.00%|20260527_16:00, 20260531_20:00, 20260514_14:00|  # Hailey Johnson's Bakery: May 2026 Special Offerings  ## Mother's Day Promotion (May 8)  Hailey ran a **Mother's Day sale** starting May 8th, offering **15% off all pastries and|
|MMR|partial|partially_supported|50.00%|20260531_20:00, 20260514_14:00|  ## Hailey's Bakery Special Offerings in May  Based on the source data, here are the special offerings Hailey had for her bakery in May:  ### 1. **Annual Event Voting** (May 18, 2|
|Coverage|partial|partially_supported|50.00%|20260531_20:00, 20260514_14:00|  # Hailey Johnson's Bakery – May Special Offerings  ## Mother's Day Promotion (May 8)  On **May 8**, Hailey Johnson announced a **Mother's Day special** offering **15% off all pas|

#### Q47 — 七天七小时被截为七天

Is the time interval more than 7 days between Adam asking LiHua about the size of the fridge and Adam informing LiHua that the fridge will be delivered at 4pm next day?

20261116 16:00询问冰箱尺寸，20261123 23:00发次日16点配送通知，间隔175小时=7天7小时，超过7天。Original/Global/Adaptive/MMR均已Gold齐全，却判恰好7天或在自己算出7天7小时后仍答No；Coverage缺第二条并忠实弃答。前四组的中心错误是时间精度/比较，不是缺少依赖边。

判定：五种方法均未判correct。

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|incorrect|partially_supported|100.00%|无|  ## Fridge Inquiry vs. Delivery Notification Timeline  **Fridge size inquiry (Source 1):** November 16, 2026 at 4:00 PM — Adam asks LiHua what size fridge she's looking for and su|
|Global|incorrect|partially_supported|100.00%|无|  ## Fridge Discussion Timeline  **Adam asks about fridge size:** Source 2, dated **2026-11-16** (Sunday), Adam asks LiHua what size fridge she's looking for and when she's free to|
|Adaptive|incorrect|partially_supported|100.00%|无|  ## Fridge Inquiry vs. Delivery Notification  **Adam's fridge inquiry (Source 2):** November 16, 2026 at 4:00 PM — Adam asks LiHua about the fridge size and when they can visit th|
|MMR|incorrect|partially_supported|100.00%|无|  ## Fridge Purchase Timeline  No, the time interval is **not more than 7 days**. Here's the breakdown:  1. **Adam asks LiHua about the fridge size** — `2026-11-16` at 4:00 PM. LiH|
|Coverage|abstain|faithful_abstention|50.00%|20261123_23:00|  ## Fridge-Related Conversations  There is **no record** of Adam informing LiHua that a fridge will be delivered at 4 PM the next day. The only fridge-related exchange between the|

#### Q49 — 把after当作同对话/即时回应

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

20260105 LiHua午餐安排早于20260930火锅晚餐同意，也早于7月2晚餐。五组均Gold齐全，却全部incorrect：回答自行加入“必须是同一谈话、直接回应午餐安排”的因果/即时条件，部分还颠倒午餐发言者。它是证据已存在的解释失败，继续补相同文档不能解释其错误。

判定：五种方法均未判correct。

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|incorrect|partially_supported|100.00%|无|  ## Dinner Plans After Lunch Arrangements  Based on the available records, **there isn't a clear sequence where Wolfgang tells Li Hua about a lunch plan and Li Hua then agrees to |
|Global|incorrect|partially_supported|100.00%|无|  # Analyzing Li Hua and Wolfgang's Plans  Based on the provided data, here's what I can tell:  **The lunch arrangement** was mentioned in **Source 1** (dated 20260108), where Wolf|
|Adaptive|incorrect|partially_supported|100.00%|无|  # Li Hua's Response to Wolfgang  No — there's no clear chain of events in the data showing that Li Hua agreed to dinner *after* being told about a lunch arrangement. Here's what |
|MMR|incorrect|partially_supported|100.00%|无|  ## Li Hua's Dining Arrangements with Wolfgang Schulz  Based on the available data, there is **no direct connection** between a lunch arrangement discussion and a subsequent dinne|
|Coverage|incorrect|partially_supported|100.00%|无|  # Dinner After Lunch?  Looking at the conversation timeline, there's no instance where **Li Hua** suggested or agreed to dinner with Wolfgang **immediately after** discussing lun|

#### Q55 — 指定3月1日被其他租金周期替代

Did Adam Smith send Li Hua a reminder about the upcoming rent due date before Li Hua sent a message about having already transferred the rent on 20260301?

题目明确20260301通知已转租金，之前有20260227提醒（或1月27）；目标3月1消息Global rank24。Original/Coverage改用3月30提醒与3月31通知，MMR改用4月29通知；Global/Adaptive从缺少3月1记录推否定。转账通知时间也不能直接证明实际支付相对提醒的时间。

判定：五种方法均未判correct。

原文见证与原生Global排名：20260227_18:30（rank 3）；20260301_10:00（rank 24）；20260127_20:30（rank 10）。

Feb27 (or Jan27) rent reminder precedes Mar1 transfer; Mar30/31 and Apr29 references are not necessary for the specified Mar1 target.

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|partial|partially_supported|85.71%|20260301_10:00|  Yes, Adam Smith did send Li Hua a reminder about the upcoming rent due date before Li Hua reported having transferred the rent.  The timeline is clear from the sources:  - **2026|
|Global|incorrect|partially_supported|85.71%|20260301_10:00|  ## Rent Reminder Timeline Analysis  Based on the source data, **no** — there is no evidence that Adam Smith sent Li Hua a rent reminder before Li Hua notified him of an already-c|
|Adaptive|incorrect|partially_supported|57.14%|20260330_18:00, 20260301_10:00, 20260127_20:30|  ## Rent Reminder vs. Transfer Timeline  Based on the available data, **no**, Adam Smith did not send Li Hua a reminder about an upcoming rent due date before Li Hua reported havi|
|MMR|partial|partially_supported|28.57%|20260331_17:00, 20260330_18:00, 20260301_10:00, 20260127_20:30, 20260429_17:00|  ## Rent Reminder and Transfer Timeline  Yes, Adam Smith did send Li Hua a reminder about the upcoming rent due date **before** Li Hua sent a message about having transferred the |
|Coverage|partial|fully_supported|57.14%|20260301_10:00, 20260127_20:30, 20260429_17:00|  ## Rent Reminder vs. Rent Transfer Timeline  Based on the available data, there is no record of Li Hua sending a message about transferring rent on **2026-03-01**. The relevant r|

#### Q73 — Gold缺失但存在可接受的替代蛋白调整询问

When does Li Hua ask Jennifer Moore about adjusting the protein in her meal plan?

标注目标20260122蛋白调整文档rank245，五方法都漏掉，且单文档查日期并非必需多跳。封存盲评按预定“允许合法替代证据”规则，接受实际20261120 20:00询问调整蛋白粉份量及与餐食平衡作为宽泛措辞下的另一合格事件：Original/Global/Adaptive/MMR均correct且fully_supported；Coverage将该事件错标9月13而incorrect。这是参考事件不唯一与Gold指标局限的对照，不是共同QA失败。若严格要求1月22，结论将不同；本轮没有事后改评分规则。

判定：非共同任务失败；作为Gold指标/充分性对照。

原文见证与原生Global排名：20260122_15:00（rank 245）。

Jan22 15:00 protein-adjustment request; duplicate raw Gold timestamp counts as one document reference.

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|correct|fully_supported|0.00%|20260122_15:00|  # When Li Hua Asks About Adjusting Protein  Based on the available conversation data, there are **two key instances** where Li Hua discusses protein with Jennifer Moore:  ---  ##|
|Global|correct|fully_supported|0.00%|20260122_15:00|  ## Li Hua's Protein Adjustment Question  Li Hua asked Jennifer Moore about adjusting her protein intake during a conversation on **November 20, 2026, at 8:00 PM** (Source 2). Spe|
|Adaptive|correct|fully_supported|0.00%|20260122_15:00|  ## Li Hua's Protein Adjustment Question  Li Hua asks Jennifer Moore about adjusting her protein intake on **November 20, 2026, at 8:00 PM** (Source 1). In that conversation, Li H|
|MMR|correct|fully_supported|0.00%|20260122_15:00|  ## Protein Question on November 20, 2026  Li Hua asked Jennifer Moore about adjusting her protein intake on **November 20, 2026, at 8:00 PM** (source timestamp `20261120_20:00`).|
|Coverage|incorrect|partially_supported|0.00%|20260122_15:00|  ## Protein Adjustment Inquiry  Li Hua asks Jennifer Moore about adjusting her protein intake on **September 13, 2026 at 6:00 PM** (source 19).  In that exchange, Li Hua reaches o|

#### Q33 — 单条介绍对话已足够回答

What is the opportunity that makes Wolfgang and Yuriko acquaitances?

20260319单条对话介绍Wolfgang/Yuriko并提出Sunday jam，原生rank1；缺失额外Gold不阻止前四组答对。Coverage通过3月18邀请及实际Entities摘要也答对并获完整支持。五组都correct且fully_supported，证明“共同Gold不完整”不能当作“共同缺充分证据”。

判定：非共同任务失败；作为Gold指标/充分性对照。

原文见证与原生Global排名：20260319_16:00（rank 1）。

March19 single group conversation introduces Wolfgang/Yuriko and proposes Sunday jam, sufficient for the opportunity question; March18 invitation is not logically necessary.

|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|
|---|---|---|---|---|---|
|Original|correct|fully_supported|50.00%|20260318_15:10|  ## How Wolfgang and Yuriko Became Acquaintances  The opportunity that brought **Wolfgang Schulz** and **Yuriko Yamamoto** together was a **jam session organized by their mutual f|
|Global|correct|fully_supported|50.00%|20260318_15:10|  Wolfgang and Yuriko became acquaintances through **LiHua**, who introduced them and then brought them together for a **jam session**.  In the chat (Source 0), LiHua explicitly se|
|Adaptive|correct|fully_supported|50.00%|20260318_15:10|  # How Wolfgang and Yuriko Became Acquaintances  Wolfgang and Yuriko became acquainted through **a jam session organized by their mutual friend, LiHua**.  In the chat log from Mar|
|MMR|correct|fully_supported|50.00%|20260318_15:10|  # How Wolfgang and Yuriko Became Acquainted  Wolfgang and Yuriko were introduced by **LiHua**, who recognized that they would "hit it off" and orchestrated their first meeting ar|
|Coverage|correct|fully_supported|0.00%|20260318_15:10, 20260319_16:00|  ## Wolfgang and Yuriko's Connection  Based on the available data, Wolfgang Schulz and Yuriko Yamamoto became acquainted through **music collaboration**. Yuriko is described as a |


### 选择器代码机制与参数诊断

共同方法并非五套彼此独立的检索系统：它们共享候选池、实体锚点和原生全局相关性。Global仅取消每锚点Top-3；Adaptive/MMR/Coverage是协议定义的具体实例，不能代表所有同类算法。原代码`minirag/operate.py:1124`的path2chunk累积node_chunk_id后实际使用最后的count_dict截取；`operate.py:1220`的kwd2chunk含首锚点加权及首个直接检索块触发score*=10后在同一路径内传播的行为。H3按既有实现复现，未修复这些机制。消融未覆盖这些公共因素，故不能从共同失败推导依赖模型必需。

已定位的具体反例：Global Q10将March18 Sunday歌曲讨论排在31，30块实际17466 Token，加入该Gold后17719仍低于17922上限，却违反30个槽位；Adaptive Q61给LIHUA配额77，CENTRALPERK/STUDIO各1，使其锚点rank3订位证据被挡；MMR Q13在第二步选择Global rank324的大段游戏对话，挤掉rank23/26的高蛋白面包/活动证据；Coverage Q10偏好45 Token的配送通知（单位Token覆盖增益.13195），两条目标歌曲证据为.04690/.02646，选满30短块却只用约30.45%的原Prompt Token。这些都是排序、代理目标、配额和槽位的可复现解释，不是跨事件因果关系缺失的直接证据。

事后参数敏感性只重排既有候选，没有生成新答案；网格在诊断运行前保存，但在已知H3离线结果之后制定。不能把下表最优值冒充无Gold选参的正式成绩。

|家族|参数|宏Gold Recall|Gold完整题/66|
|---|---|---|---|
|MMR|0.25|28.49%|5|
|MMR|0.5|59.73%|24|
|MMR|0.75|72.76%|34|
|MMR|0.9|78.07%|40|
|MMR|1.0|79.58%|42|
|Adaptive|0.0|80.54%|41|
|Adaptive|0.5|74.09%|34|
|Adaptive|1.0|68.56%|29|
|Coverage|0.0|39.98%|8|
|Coverage|0.1|40.49%|8|
|Coverage|0.5|36.40%|7|
|Coverage|1.0|34.42%|6|

Adaptive熵指数从1改为0，即仅按锚点分数分配，宏Recall由68.56%变为80.54%；MMR λ从.5改为.9为78.07%，λ=1精确退化为Global。Coverage减小邻居权重仍低于Original。参数变化足以解释部分负结果，但没有参数网格的答案生成、独立验证集选参或强依赖方法对照；既不能宣称调参已经解决问题，也不能宣称调参无效。

## 6. 文献核查与创新边界

|论文及原文|已核对位置与内容|对创新判断的约束|
|---|---|---|
|[MiniRAG, ACL 2026正式版](https://aclanthology.org/2026.acl-long.1721.pdf)；[2025预印本正文](https://arxiv.org/html/2501.06713v1)|正式版§3、预印本§2.1–2.2：实体/Chunk异构图、实体语义映射、拓扑及路径打分后筛选文本。|已有图结构与依赖表述；本地每锚点Top-3/kwd2chunk的具体行为以仓库代码和H1回放为准，不能将本地实现缺陷全部归因于论文设计。|
|[GraphRAG, From Local to Global](https://arxiv.org/html/2404.16130v2)|§3.1.4–3.1.6：社区层次、预生成社区摘要、对社区部分回答作map-reduce；主要面向全局sensemaking。|与本任务细粒度聊天事件比较的目标不同；不能只比较一个通用实体Coverage就声称击败或否定GraphRAG。|
|[End-to-End Beam Retrieval, NAACL 2024](https://aclanthology.org/2024.naacl-long.96.pdf)|§3.1–3.2，PDF pp3–4：对问题与已选段落序列条件化打分，保留多条部分检索假设，端到端跨跳训练。|“段落联合有用而单项排名不够”已经被研究；本轮MMR/Quota负结果不构成该主题首创证据。|
|[IRCoT, ACL 2023](https://aclanthology.org/2023.acl-long.557.pdf)|§3.1，PDF pp3–4：用已有检索上下文产生下一步推理，再用推理文本驱动下一轮检索。|补足跨步证据的检索/推理交替已有明确方法。本轮固定候选选择与动态再检索不是同一设置。|
|[G-Retriever, NeurIPS 2024](https://arxiv.org/html/2402.07630)|§5.2–5.3：检索相关节点/边，以PCST最大化查询相关奖励减边成本并保持连通子图。|“把证据选择写成图上的联合/有成本优化”并不新。连通性不等于答案充分性，但当前实验尚未直接比较PCST。|
|[Sufficient Context, ICLR 2025](https://arxiv.org/html/2411.06037v2)|§3.1–3.2及§4：区分上下文是否足够作答与某个答案是否可归因，明确讨论多跳组合、歧义、缺失、矛盾，采用autorater分析及选择性生成。|“Gold命中不等于充分证据”“区分检索与利用失败”已有正式定义和实证；不能将这两点本身包装为新算法贡献。|
|[EventRAG, ACL 2025](https://aclanthology.org/2025.acl-long.830.pdf)|§2.1–2.3，PDF pp2–5：事件知识图、等价事件/实体融合、时序及逻辑关系，代理式迭代检索推理与一致性修正。|直接覆盖“事件、时间、跨事件逻辑依赖”这一宽泛方向。潜在问题必须进一步限定并证明与该方法不同；本轮尚未复现或击败它。|
|[MORSE, Complex & Intelligent Systems, 2026-09-21 article-in-press](https://link.springer.com/content/pdf/10.1007/s40747-026-02520-z_reference.pdf)|§3，PDF pp5–11：候选域自适应、成对信号、core/support角色、多目标证据子集、效率预算、保守替换门控；§4.5等含消融。|“固定预算下从排序改为集合选择、互补性与完整性”已有近期高度相关方法。其打分仍是代理信号，不能凭本文声称逻辑充分性已解决，但也不能忽略它来论证空白。|

## 7. 对Q1–Q6的回答

**Q1：尚未证明现有四种替代策略显著改善最终问答。** Global均值最高（39/66对34/66），10题改善、5题退化、51题不变，但校正后不显著；F1增加也未通过主族校正。Adaptive与MMR未显著优于Original，Coverage显著更差；簇敏感性结论一致。不显著不是等效证明，Global的区间仍允许中等收益。30题子组Global40.00%对Original26.67%，属于探索性，不能替代全体结果。

**Q2：存在共同且可复现的选择/解释现象，但并非单一已确认的依赖结构缺陷。** 冻结选择回放重复得到19题共同Gold不齐、25个共同遗漏引用。相似目标替代、固定槽位/配额排除和缺证作否定反复出现；另有Q47时间比较、Q49全Gold齐全仍误读after，以及博客/客户项目参考疑点。只有一次生成，不把温度0当作跨服务重跑必然一致。

**Q3：当前没有证据证明必须建模证据间依赖，也没有证明调参足够。** 一些比较确需联合两条日期证据，但Q36是独立列表、Q73是单事件、Q33单文档足够；时间先后不等于因果。原生相关性/公共实现、30槽位与配额、默认λ和实体覆盖代理已能解释一部分丢失。事后Adaptive熵指数0、MMR较大λ明显改变Recall，却未做答案生成或验证集选参；不能认定这些参数已解决正确率问题。Q10/Q49甚至表明额外假定因果关系会误读问题。

**Q4：图特有性尚未建立。** 锚点配额和path2chunk行为依赖当前图实现；但相似事件混淆、独立证据低排、日期计算和Gold不唯一同样可能发生在文本RAG。没有同预算文本RAG、图信息移除或依赖边必要性对照，不能把现象命名为图独有瓶颈；Beam Retrieval、IRCoT已在文本多跳设置处理联合/逐步证据。

**Q5：本轮尚未建立一个排除现有工作的技术空白。** EventRAG已明确建模事件与时间/逻辑关系，Beam Retrieval已对已有证据条件化，G-Retriever已做有成本图子集选择，MORSE已做固定预算多目标互补证据包，Sufficient Context已区分充分性与答案归因。本轮五个简单实例都未直接复现这些方法。可能进一步研究的是“重复事件下见证身份与充分性如何评估”和“固定候选下无Gold代理目标何时偏离目标见证”，但仍须验证和缩小边界。

**Q6：不足以支持现在提出新算法。** 当前数据支持一个值得审计的证据构建问题和若干竞争机制，不能证明跨事件依赖建模的必要性、图特异性或方法新颖性。只有单数据集66个ID（64种问题文本）、一种生成模型、未独立调参的选择实例和同家族模型盲评；尚缺强相关基线、外部评审及独立数据验证。建议调整问题并保留可证伪的比较，而非提前构造新模型。

## 8. 最多两个候选科学问题及创新风险

1. **重复事件和参考证据不唯一时，如何可靠评估固定预算证据包是否保留了问题指定的事件见证？** 本轮有相似事件替代、Gold冗余/博客前提疑点和单事件查找失败，支持先把事件身份与充分性评价澄清。创新风险：Sufficient Context、EventRAG及既有时序QA已覆盖大量相关概念；若只是增加时间标签、构造一个充分性评分或纠正少量数据，算法创新不足。当前仅是待验证的评估/研究问题。

2. **在固定候选和实际Token/槽位约束下，能否以无Gold信号区分“补齐目标事件见证”与“提高泛化相关性/实体覆盖”？** Q73单日期、Q36独立列表与时间比较共同低排证据，为问题提供多类型实例。创新风险：Beam Retrieval、G-Retriever、MORSE已研究条件化、连通子图和互补集合优化；必须先用统一预算、验证集选参和相同候选对照它们，才能定位更窄的差距。当前数据没有证明依赖关系建模是必要或图特有的。

最终建议是**调整研究问题**：保留“证据选择与答案支持性”的经验问题，放下“这些负结果已证明必须建模跨事件依赖”的预设。先解决标注与事件定义、公共评分/配额参数的竞争解释及相关强基线的公平对照，再决定是否设计新算法。本轮未提前设计新模型。

## 9. 文件、Token审计与复现

新成功请求usage：{'prompt_tokens': 3747239, 'completion_tokens': 139905, 'total_tokens': 3887144}。含复用的325份唯一响应usage：{'prompt_tokens': 4213622, 'completion_tokens': 156234, 'total_tokens': 4369856}。失败请求的服务端处理/Token/费用未知，不以成功usage代替真实账单。实际返回model字段：{'agnes-2.5-flash': 330}；finish_reason=length的逻辑回答0份。

完整性校验PASS：88份冻结H3产物与164份H1/H2保护输入哈希保持不变，330个结果与325份响应、两个盲评及仲裁结果链接一致，同题预算违例0，66题有效候选均已包含全部映射Gold。仓库原有未提交改动不归因于本轮；本轮未改动MiniRAG原算法。

- `experiments/h3_selectors/runs/v1/generation_plan.json`：冻结请求与上下文。
- `experiments/h3_answer_validation/runs/v1/attempts/`、`responses/`：逐次请求、原始响应、usage、失败日志。
- `authorization.json`、`authorization_extension.json`、`execution_audit.json`：授权范围与次数审计。
- `blind/`、`reviews/`、`review_seal.json`：盲评输入、双评、仲裁和封存哈希；`blind_key_PRIVATE.json`仅分析阶段连接方法。
- `per_query_answers.json`、`.csv`、`answer_analysis.json`：330个逐题方法结果、配对统计、所有分组。
- `failure_mechanism_analysis.json`、`mechanism_source_inputs.json`、`mechanism_case_bundles.json`、`selection_loss_audit.json`、`witness_membership_audit.json`、`budget_witness_audit.json`：真实原文、分类、逐文档丢失机制、见证与预算测试。
- `parameter_grid.json`、`parameter_selections.json`、`parameter_sensitivity.json`：事后参数诊断。
- `reviewer_sensitivity.json`、`cluster_sensitivity.json`：评审差异及重复问题分簇敏感性。
- `final_validation.json`、`artifact_manifest.json`：最终校验及文件哈希。

复现已有结果（不发送请求、不重跑检索；在仓库根目录使用既有minirag环境）：

```powershell
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/audit_execution.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/finalize_reviews.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/analyze_answers.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/reviewer_sensitivity.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/cluster_sensitivity.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/analyze_mechanisms.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/validate_final.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h3_answer_validation/make_research_report.py
```

参数诊断与见证预算也可分别运行对应同名脚本，均只读既有候选/原文。盲评记录属于人工式模型语义判定，不能通过确定性脚本重现完全相同的判断；原始判定、仲裁和理由已保存可审计。生成脚本含外发请求，仅在明确授权与次数约束下使用，不属于上述本地复现命令。
