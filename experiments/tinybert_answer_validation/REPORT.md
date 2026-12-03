# TinyBERT 重排序最终问答验证

## Material Passport

2026-10-18。66个问题ID、64种不同问题文本；Original历史回答完整复用，冻结的基础TinyBERT Context新生成覆盖66题（65个唯一请求），不使用事后月份优先变体。两组共132逻辑答案、130个唯一输入，均完成隔离AI上下文的盲化双评与分歧裁定。原MiniRAG算法、索引及已封存排序不修改。

## 1. 最终判断：A

**当前研究路线更支持A：先采用现有重排序；尚无证据为此开发新的证据组合选择算法。**

固定既有o200k预算上限与30块约束下，TinyBERT把任务正确率从31/66提高到49/66（+27.27个百分点，Holm p=0.00318），完整支持从20/66到32/66（+18.18个百分点，p=0.02896），F1也显著提高。24道文档恢复题正确4→20，净+16，占全体净增18题的88.9%；但这只是按组分解，不能当作Gold恢复的中介因果比例。H1原缺失30题正确5→22，与H2的可恢复性和先前离线排序实验一致。因而C所说未转化为回答质量不符合本轮主结果。剩余错误没有排除普通排序、事件匹配、Reader及标注歧义，尚不满足B所要求现有重排序难以解决的明确机制。A在这里是算法研发决策：当前主要可测障碍可被现有重排序显著缓解，不表示系统质量已经足够或证明永远无需新算法。

- 正确仍有17/66未达correct，完整受支持只有32/66；不能把A写成系统全面解决或重排序与理想系统等效。
- 两个独立AI评审各自都给出正确率显著提升；完整支持对评审口径敏感，A评审单独为+12.12pp且p=0.1686，B为+18.18pp且p=0.0227。因此正确率收益比完整支持显著性更稳健。
- 排除服务端输入预算超过Original的5题后，61题三项Holm仍显著；64种文本整簇敏感性亦保持。历史模型与新调用存在时间差，仍不足以单独识别模型后端漂移。
- 任务正确提升24题、下降6题；其中证据退化7题仅3题失去correct（Q38/39/60），四道重复电影题仍correct。退化并非不存在，但未证明独立排序类方法的能力下界。

## 2. 实验控制、实际调用与盲评

生成服务为既有 `https://apihub.agnes-ai.com/v1`，请求及回执模型均为`agnes-2.5-flash`。Prompt模板与H3逐字相同，temperature=0、max_tokens=4096；仅替换Sources内容，保留同题Entities前缀。使用完整Chunk、最多30块，逐题o200k完整Prompt上限等于对应Original；全部66题通过精确payload与Token校验。新生成没有Gold/参考答案/评分元数据。Original复用文件的哈希逐份核对，不以旧评分代替本轮盲评。

实际成功新请求65次，覆盖66逻辑题；复用Original66题。调用用量（仅65个成功新请求）：输入778,599、输出28,089、合计806,688个服务端Token；未获可核查单价，货币费用记未确定。先前有1次本地权限阻止及15次连接前拒绝，保留日志；用户明确目的地授权和继续后，仅人工恢复确认未连接的请求。已成功payload从不重发。length截断逻辑结果0个。

**Token控制的精度限制：** 固定的是既有o200k代理上限与相同输出上限，不是强行凑成等长输入。服务端实际计数存在以下超出历史Original的题，不能称全部66题严格满足服务端等预算；排除规则只依赖元数据，先于最终评审解盲确定，另给相应子集敏感性。

|题目|TinyBERT服务端输入|Original服务端输入|差值|
|---|---:|---:|---:|
|Q9|17555|17537|+18|
|Q12|26651|26616|+35|
|Q33|18782|18628|+154|
|Q35|22259|21974|+285|
|Q55|6630|6601|+29|

两位评审均看原始问题、完整答案、实际Sources/Entities及参考原文，方法名、qid、召回指标、旧评分、预定义组与总体结果隐藏。可用自身精确源缓存与逐声明全文检索核对证据；并非把每份重复文本逐字重新打印。第三个独立上下文只裁定名义标签分歧。保留有效替代证据，不强迫遵循歧义Gold。实际为同运行时模型的独立上下文AI评审，不是人类金标准，也不能保证内容完全不暴露方法特征。评审因运行额度中断后从保存记录续接，未用缺失标签凑齐。

双评覆盖130/130唯一case，名义任务或支持标签有分歧28例，全部裁定。按唯一case的一致性：

|判定|一致率|Cohen κ|
|---|---:|---:|
|task_verdict|88.46%|0.8073|
|support_verdict|89.23%|0.7936|
|task_binary|94.62%|0.8888|
|support_binary|89.23%|0.7813|

## 3. 全66题主结果与配对检验

|指标|Original|TinyBERT|差值|95%配对CI|原始p|Holm p|
|---|---:|---:|---:|---|---:|---:|
|任务正确率|46.97%|74.24%|+27.27 pp|[+12.12, +42.42] pp|0.00143091|0.00317997|
|完整答案Token F1|1.69%|2.53%|+0.84 pp|[+0.33, +1.44] pp|0.00105999|0.00317997|
|完整受支持率|30.30%|48.48%|+18.18 pp|[+3.03, +31.82] pp|0.0289593|0.0289593|
|完整答案EM|0.00%|0.00%|+0.00 pp|[+0.00, +0.00] pp|1|探索性|
|正确且完整支持|21.21%|42.42%|+21.21 pp|[+7.58, +34.85] pp|0.00935531|探索性|

主检验族固定为任务正确率、F1、完整受支持率三项，Holm校正。二值用精确双侧McNemar，F1用100000次配对符号置换；20000次配对bootstrap区间未作多重校正。差值均为TinyBERT减Original。F1沿用原评分函数，对完整多段落回答与原参考计算，未提取首词/Yes-No，故与极短参考相比可能很低；不能把F1当语义正确率。faithful_abstention不计correct或fully_supported。

|方法|任务标签计数|支持标签计数|
|---|---|---|
|Original|{'partial': 15, 'correct': 31, 'incorrect': 12, 'uncertain': 4, 'abstain': 4}|{'partially_supported': 43, 'fully_supported': 20, 'faithful_abstention': 3}|
|TinyBERT|{'abstain': 2, 'correct': 49, 'uncertain': 4, 'incorrect': 4, 'partial': 7}|{'faithful_abstention': 1, 'fully_supported': 32, 'partially_supported': 33}|

本轮Original重新盲评任务正确31/66，历史H3为34/66；完整支持20/66，历史为30/66。主比较使用本轮两组相同流程评分，不能把新TinyBERT与旧Original标签混算配对检验。标签改变题完整保存在answer_analysis.json。

## 4. 三个目标分组与稳定组

冻结的文档覆盖指标：macro Gold Recall 77.17%→91.00%，完整题36/66→53/66。Gold定义为任一Chunk命中映射文档，以下分组在生成前固定；“恢复24”不意味着原24题全部答错或每份Gold不可替代。“退化7”不意味着7道QA必然退化。

|分组|n|Original正确|TinyBERT正确|净变化|Original完整支持|TinyBERT完整支持|
|---|---:|---:|---:|---:|---:|---:|
|recovered24|24|4|20|+16|4|11|
|degraded7|7|7|4|-3|1|3|
|still_incomplete6|6|1|2|+1|1|2|
|stable_complete29|29|19|23|+4|14|16|

|分组|正确率差95%CI|正确率改善/退化/不变|支持率差95%CI|
|---|---|---|---|
|recovered24|+66.67 pp [+41.67, +87.50]|17/1/6|+29.17 pp [+8.33, +50.00]|
|degraded7|-42.86 pp [-85.71, -14.29]|0/3/4|+28.57 pp [+0.00, +57.50]|
|still_incomplete6|+16.67 pp [+0.00, +50.00]|1/0/5|+16.67 pp [+0.00, +50.00]|
|stable_complete29|+13.79 pp [-3.45, +31.03]|6/2/21|+6.90 pp [-17.24, +31.03]|

分组是预定义但样本小，区间/检验是探索性；不以某组不显著宣称无效。净提升可以按组分解，不能因而把提升因果归于Gold补齐本身：其他Sources、长度、顺序和噪声也变化。

### recovered24逐题对照

|题目|Original任务/支持|TinyBERT任务/支持|F1前→后|TinyBERT Gold Recall|
|---|---|---|---|---:|
|Q2|incorrect/partially_supported|uncertain/partially_supported|1.35%→1.43%|100.00%|
|Q3|incorrect/partially_supported|incorrect/partially_supported|0.00%→0.00%|100.00%|
|Q4|partial/partially_supported|correct/fully_supported|0.00%→1.77%|100.00%|
|Q8|partial/fully_supported|partial/fully_supported|1.68%→1.44%|100.00%|
|Q11|incorrect/partially_supported|correct/fully_supported|0.00%→1.57%|100.00%|
|Q15|abstain/partially_supported|correct/fully_supported|1.61%→2.33%|100.00%|
|Q16|partial/fully_supported|correct/partially_supported|2.00%→1.27%|100.00%|
|Q18|abstain/faithful_abstention|correct/partially_supported|1.07%→1.87%|100.00%|
|Q19|incorrect/partially_supported|correct/fully_supported|1.71%→2.67%|100.00%|
|Q29|correct/partially_supported|correct/partially_supported|1.10%→1.29%|100.00%|
|Q30|correct/partially_supported|partial/partially_supported|2.61%→1.40%|100.00%|
|Q33|correct/partially_supported|correct/partially_supported|11.98%→12.08%|100.00%|
|Q35|correct/partially_supported|correct/partially_supported|10.98%→12.35%|100.00%|
|Q37|partial/partially_supported|correct/fully_supported|8.74%→10.05%|100.00%|
|Q45|abstain/faithful_abstention|correct/fully_supported|0.00%→3.03%|100.00%|
|Q48|partial/partially_supported|correct/partially_supported|0.80%→0.00%|100.00%|
|Q50|incorrect/partially_supported|correct/fully_supported|0.00%→2.15%|100.00%|
|Q52|incorrect/partially_supported|correct/partially_supported|0.00%→1.42%|100.00%|
|Q53|partial/fully_supported|correct/fully_supported|1.23%→1.47%|100.00%|
|Q55|partial/partially_supported|correct/partially_supported|1.77%→2.33%|100.00%|
|Q57|partial/partially_supported|correct/partially_supported|1.36%→1.28%|100.00%|
|Q58|partial/fully_supported|correct/fully_supported|2.63%→2.25%|100.00%|
|Q59|incorrect/partially_supported|correct/partially_supported|0.00%→1.35%|100.00%|
|Q73|incorrect/partially_supported|correct/fully_supported|0.00%→0.00%|100.00%|

### degraded7逐题对照

|题目|Original任务/支持|TinyBERT任务/支持|F1前→后|TinyBERT Gold Recall|
|---|---|---|---|---:|
|Q27|correct/fully_supported|correct/fully_supported|0.00%→0.00%|50.00%|
|Q28|correct/partially_supported|correct/partially_supported|0.00%→6.06%|50.00%|
|Q38|correct/partially_supported|incorrect/partially_supported|2.11%→1.50%|50.00%|
|Q39|correct/partially_supported|incorrect/partially_supported|1.50%→0.00%|50.00%|
|Q60|correct/partially_supported|partial/fully_supported|1.50%→1.30%|66.67%|
|Q74|correct/partially_supported|correct/fully_supported|0.00%→0.00%|50.00%|
|Q75|correct/partially_supported|correct/partially_supported|0.00%→6.06%|50.00%|

### still_incomplete6逐题对照

|题目|Original任务/支持|TinyBERT任务/支持|F1前→后|TinyBERT Gold Recall|
|---|---|---|---|---:|
|Q0|partial/partially_supported|abstain/faithful_abstention|0.83%→0.00%|50.00%|
|Q7|uncertain/partially_supported|uncertain/fully_supported|0.00%→0.00%|62.50%|
|Q9|correct/fully_supported|correct/fully_supported|1.37%→1.18%|50.00%|
|Q12|incorrect/partially_supported|correct/partially_supported|0.00%→0.00%|66.67%|
|Q36|partial/partially_supported|partial/partially_supported|14.36%→12.20%|50.00%|
|Q56|uncertain/partially_supported|uncertain/partially_supported|0.00%→0.00%|60.00%|

### stable_complete29逐题对照

|题目|Original任务/支持|TinyBERT任务/支持|F1前→后|TinyBERT Gold Recall|
|---|---|---|---|---:|
|Q1|correct/partially_supported|correct/fully_supported|1.55%→0.00%|100.00%|
|Q5|correct/fully_supported|correct/partially_supported|1.59%→1.16%|100.00%|
|Q6|correct/fully_supported|correct/fully_supported|1.04%→1.90%|100.00%|
|Q10|incorrect/partially_supported|partial/partially_supported|0.00%→1.26%|100.00%|
|Q13|correct/fully_supported|correct/fully_supported|1.50%→1.55%|100.00%|
|Q14|uncertain/fully_supported|correct/fully_supported|0.00%→2.30%|100.00%|
|Q17|correct/fully_supported|correct/fully_supported|1.03%→0.99%|100.00%|
|Q20|correct/fully_supported|correct/fully_supported|2.99%→4.44%|100.00%|
|Q21|correct/fully_supported|partial/partially_supported|0.99%→0.00%|100.00%|
|Q22|correct/fully_supported|partial/partially_supported|1.60%→1.17%|100.00%|
|Q23|correct/fully_supported|correct/partially_supported|2.00%→2.90%|100.00%|
|Q24|correct/partially_supported|correct/partially_supported|1.55%→1.96%|100.00%|
|Q25|correct/partially_supported|correct/fully_supported|0.99%→1.12%|100.00%|
|Q26|correct/fully_supported|correct/partially_supported|1.79%→1.38%|100.00%|
|Q31|correct/partially_supported|correct/partially_supported|0.00%→10.43%|100.00%|
|Q32|correct/partially_supported|correct/fully_supported|0.00%→1.85%|100.00%|
|Q34|correct/fully_supported|correct/partially_supported|11.17%→22.86%|100.00%|
|Q40|partial/partially_supported|correct/partially_supported|1.49%→2.02%|100.00%|
|Q41|correct/partially_supported|correct/fully_supported|0.00%→0.00%|100.00%|
|Q42|incorrect/partially_supported|correct/fully_supported|0.00%→1.92%|100.00%|
|Q43|correct/partially_supported|correct/partially_supported|0.00%→3.39%|100.00%|
|Q44|partial/partially_supported|correct/fully_supported|0.00%→0.00%|100.00%|
|Q46|correct/fully_supported|correct/fully_supported|1.77%→2.33%|100.00%|
|Q47|incorrect/partially_supported|correct/fully_supported|0.00%→1.32%|100.00%|
|Q49|partial/partially_supported|incorrect/partially_supported|0.00%→0.00%|100.00%|
|Q51|correct/fully_supported|correct/fully_supported|1.25%→1.52%|100.00%|
|Q54|uncertain/fully_supported|uncertain/fully_supported|1.83%→0.00%|100.00%|
|Q61|partial/partially_supported|correct/fully_supported|1.08%→1.89%|100.00%|
|Q80|abstain/faithful_abstention|abstain/partially_supported|0.00%→0.00%|100.00%|

## 5. 失败机制与真实案例

文档缺失按映射ID；事实缺失必须核对实际Sources/Entities与替代见证；Reader错误只在目标事实可见或回答内部矛盾时认定。以下互斥主类是主分析者定向审核，不宣称最小必要Gold链或独立标注。所有17个TinyBERT未correct案例均列出；其他案例用于正反对照。

以下为主分析者在解盲后、按原文与双评理由审核的定向案例，不是独立验证的最小Gold链，也不是对所有66题的自动归因。审核31题，类别分布：{'目标见证排序遗漏': 2, '问题或参考前提未确定': 4, 'Reader目标事件/关系或集合错误': 7, '源证据审核案例': 7, 'Gold不齐但可正确作答': 2, '文档退化但目标作答事实仍在': 4, '检索遗漏与Reader错误混合': 2, 'Reader算术矛盾并存文档遗漏': 1, 'Gold齐全的Reader错误被纠正': 1, '完成日期无证据的弃答': 1}；未审核或未确定的依赖不得计为0失败。

### 全部17个未达correct案例的主归因

同一题可以同时有检索与Reader问题；为避免重复计数，下面按最直接可验证的主类互斥汇总，不能解读为因果贡献率。

|主类|题数/17|题目|
|---|---:|---|
|Reader目标事件/关系或集合错误|7/17|Q3, Q8, Q10, Q21, Q22, Q30, Q49|
|Reader算术矛盾并存文档遗漏|1/17|Q39|
|完成日期无证据的弃答|1/17|Q80|
|检索遗漏与Reader错误混合|2/17|Q36, Q38|
|目标见证排序遗漏|2/17|Q0, Q60|
|问题或参考前提未确定|4/17|Q2, Q7, Q54, Q56|

|题目|判定|Gold文档齐全|源审核归因|
|---|---|---|---|
|Q0|abstain/faithful_abstention|False|需比较1月21日维护安排与7月1日天气导致施工延期。TinyBERT遗漏后者（最佳rank48），目标比较的第二日期/事件见证缺失；这支持具体排序遗漏，但已有离线BM25可恢复，不能据此证明组合建模必要。 TinyBERT为忠实弃答；原始partial变为abstain不构成correct二值退化，但目标缺失确实阻碍回答。|
|Q2|uncertain/partially_supported|True|actual source5的1月23日首次晚餐邀约被当晚拒绝，source18的3月7日及source0的4月28日另有接受。first asked之后是否指立即接受或之后某次接受未限定，参考配对也有歧义。TinyBERT区分拒绝与后续接受，但称四月最早及把4月30日提醒当已聚餐有误，裁为uncertain/partially_supported。|
|Q3|incorrect/partially_supported|True|TinyBERT保留2月4日16点感谢消息、2月11日特定周四改期（actual source4）和3月9日另一次改期，却把2月4日15点一般计划调整当成问题目标，回答No。必要目标见证已在实际Context，属Reader事件选择错误，不是缺Gold。|
|Q7|uncertain/fully_supported|False|保留3月5日/6月10日健身进展讨论及8月17日群聊分享。群聊分享成就不等于发布blog post；映射Gold本身未可靠确认博客事件，不能把Gold不齐直接解释为博客推理链断裂。 本轮两组任务均uncertain；TinyBERT限定记录范围，支持提升到fully_supported，不能作为检索导致博客推理失败。|
|Q8|partial/fully_supported|True|实际source1为2月11日周四改期，source0为3月9日周四转周五；回答却使用2月4日一般计划调整替代前者。事实摘要受支持但未回答完整目标比较，因此partial/fully_supported并不矛盾。|
|Q10|partial/partially_supported|True|实际source2保留3月18日讨论本周日曲目，source0为6月25日Wolfgang推荐Viva la Vida。回答改用4月5日LiHua建议并回避所需先后，属于Reader目标事件指称问题。|
|Q21|partial/partially_supported|True|actual source1为10月6日Guardiola讨论，source0为11月10日英超历史最佳教练讨论。回答列对日期却因它们不在同一线程而否认所问先后，擅加因果/同线程限制；支持不足与推理解释错误并存。|
|Q22|partial/partially_supported|True|10月10日Cersei（actual source3）与10月26日Jaime（source1）目标讨论均在Context，回答将9月投票、最爱角色讨论与其日期混合。Yes偶合不能代替正确指认两个目标事件，故partial。|
|Q30|partial/partially_supported|True|实际source1/2证明LiHua知悉，source4的12月21日通知及回复证明Yuriko与Chae知悉。回答包含这三人却扩成未具名其他成员，且颠倒买纪念品方向，把计划会面说成已会面。具备必要人物见证，属于Reader集合扩张及附加断言失败。|
|Q36|partial/partially_supported|False|五月四项分列：5月8日母亲节15%糕点蛋糕优惠，5月14日夏季冰淇淋/糕点推广，5月27日免费烘焙课，5月31日香蕉榴莲芝士蛋糕。TinyBERT保留前两，后两rank41、39被排除，属带月份约束的列表覆盖不足。事实是互补列表项，不要求跨项依赖推理；既有离线月份优先简单规则可同预算补齐，尚不能证明复杂组合模型必要。 本轮两组均partial/partially_supported；TinyBERT漏两项且混入6月新品、7月夸赞及不受支持五月配送日期，检索与Reader月份约束均有问题。|
|Q38|incorrect/partially_supported|False|7月16日10点提出空调请求保留，8月12日11点通知当晚6点安装rank35遗漏。这是计算间隔的第二端点遗漏，但原文是计划安装通知而不是已安装完成回执；必须区分27天左右计划间隔与实际安装完成时间。首句在CE窗口内；容量边界/排名即可解释，不是已证跨事件组合障碍。 本轮由correct/partially_supported退化为incorrect/partially_supported。TinyBERT另把8月10日保修讨论当作已安装完成，把8月9日排期错置七月；这是遗漏与Reader无根据端点推断的混合，不能归因纯组合选择失败。Original同样无实际完成日证明，只是约一月中心值可接受。|
|Q39|incorrect/partially_supported|False|与Q38共享空调事件，遗漏安装计划通知rank79。7月16日至8月12日超过3周，但通知不证明实际安装已完成；对actually installed的前提需保留不确定，不能把计划当完成以制造正确/错误标签。 本轮TinyBERT自己写出27天/近4周却回答没有超过3周，存在直接可复核的Reader比较矛盾；即便补回8月12日通知，也不能保证消除该错误。8月9日排期与8月24日运行确认已在实际Context，完成精确日期仍与计划不同。|
|Q49|incorrect/partially_supported|True|保留1月5日午餐安排消息及9月30日晚餐对话。文本after可指时间先后，不自动要求同一对话或因果承接；要核查完整对话是否同意晚餐，及回答是否擅自添加因果限制。该题有指称/解释风险，不应仅由Gold齐全就宣布纯Reader失败。 本轮TinyBERT为incorrect，实际另有4月28日明确接受晚餐可支持after，裁定已排除仅凭9月30日发起邀约不能称接受的替代解释。|
|Q54|uncertain/fully_supported|True|实际source0含1月23日需求修改抱怨及随后安慰，同一对话解读支持Yes；另有source2的1月31日抱怨，对照1月23日安慰则No。未指定是哪次抱怨，不能把uncertain全算排序失败。|
|Q56|uncertain/partially_supported|False|保留5月20日Jennifer激励与8月17日LiHua群聊分享，另有10月22日鼓励。群聊并不能确认blog post；以哪一次激励为对象也需明确。映射Gold缺失率不能提供已验证博客链，主要保留前提/事件指称不确定。 本轮均uncertain/partially_supported，末尾never把未发现记录扩大为事实否定；不作为已证博客链损失。|
|Q60|partial/fully_supported|False|3月18日14:27新朋友Yuriko消息保留，12月12日12点Yuriko群组节日集合提醒rank31遗漏，紧邻30边界；3月2日Wolfgang音乐会邀请保留但不等于Yuriko的节日提醒。比较需要正确事件端点，存在跨事件指称需求；当前可由普通事件相关性/边界排序解释，尚无排除更好独立排序的反事实。 本轮任务correct→partial，但支持partially_supported→fully_supported：回答按12月8日Chae发起规划与Yuriko回应作比较，没有找到12月12日Yuriko集合提醒。此为具体事件遗漏，rank31边界解释足够，尚未排除更好独立排序。盲评理由括号中的actual source5为误编号：实际source5是12月31日聚会，12月12日见证来自reference R3而不在TinyBERT Sources；本文按源追踪纠正编号，未改变封存标签。|
|Q80|abstain/partially_supported|True|2月9日secured that difficult client不等于交付/完成项目；1月31日需求修改也不提供完成日期。TinyBERT对完成日期弃答有合理依据，另把1月31日说成2月9日后续导致部分支持。Gold齐全仍不能确认问题所要完成时刻。|

这些事件匹配/月份约束错误支持具体诊断，但实体同名歧义、跨实体或跨关系依赖尚无经对照排除普通排序的证据。被遗漏的7题Gold首句均能进入CE评分窗口，首句截断不是这7题的充分解释；也不代表整份长文所有相关事实都处于512窗口内。

### 7道证据退化题的原文与排名

#### Q27

What time does Li Hua watch the movie "Overwatch 3"?

Original=correct/fully_supported；TinyBERT=correct/fully_supported。

- 遗漏文档 `doc-c0dfabe7db11e6ecb50c618397b51807`，20260122_17:00；最佳CE rank67，logit=-2.567112；首句在评分窗口内=True，是否装箱跳过=False。源文：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬

**机制裁定：** 1月21日邀约已明确Overwatch 3、明天、7PM，TinyBERT保留；1月22日提醒只说movie night later、晚餐7点/6:30见，rank67遗漏。需区分电影场次和晚餐时间。缺提醒文档不必然缺电影时间事实；该遗漏首句在CE窗口内，不能解释为首句截断。Q74是完全相同问题文本。 本轮两组任务均correct；TinyBERT完整支持提高，遗漏提醒并未破坏回答。

TinyBERT原回答摘录：

> ## Movie Plans: Overwatch 3
> 
> Li Hua plans to watch *"Overwatch 3"* at **7 PM** tomorrow. The plan was set with Wolfgang Schulz, who suggested catching the 7 PM show after grabbing food at a new burger place near the cinema beforehand. 🍕🎬

盲评裁定理由：Source 1 January 21 13:00 explicitly gives tomorrow 7 PM Overwatch 3 showing with Wolfgang, with food first at the new burger place near the cinema; graph context repeats the same plan. Answer reports exactly that plan. Agree with A: the natural clock-time interpretation of What time is satisfied by 7 PM, so calendar-date expansion is not required for correctness. Tomorrow is used in the source-relative sense and matches the graph wording; no completed attendance is claimed. B acknowledges the valid clock-time interpretation but penalizes omission of its reference preferred date.

#### Q28

Who does Li Hua go to watch the movie "Overwatch 3" with?

Original=correct/partially_supported；TinyBERT=correct/partially_supported。

- 遗漏文档 `doc-c0dfabe7db11e6ecb50c618397b51807`，20260122_17:00；最佳CE rank146，logit=-7.233601；首句在评分窗口内=True，是否装箱跳过=False。源文：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬

**机制裁定：** 保留1月21日Wolfgang邀请LiHua看Overwatch 3的对话，已能见证同行者；1月22日提醒rank146遗漏未必破坏回答。Q75为完全相同问题文本，不能当第二种独立机制。 本轮两组均correct，同行者事实未丢失；TinyBERT仍有额外会面时间错误，未达到完整支持。

TinyBERT原回答摘录：

> Li Hua goes to watch **"Overwatch 3"** with **Wolfgang Schulz**. They plan to meet at 7 PM, grab food at a new burger place near the cinema beforehand, and then catch the movie together. 🎬🍔

盲评裁定理由：Source 0 establishes Wolfgang as the Overwatch 3 companion and the burger plan, but 19:00 is the show time, not their meeting time. No actual context establishes a 19:00 meeting; reference R1 explicitly proposes 18:30.

#### Q38

How long does it take in total from LiHua planning on getting the air-conditioner to the air-conditioner been installed?

Original=correct/partially_supported；TinyBERT=incorrect/partially_supported。

- 遗漏文档 `doc-4bf97bc8b1dafde91a75bff864228302`，20260812_11:00；最佳CE rank35，logit=-5.589622；首句在评分窗口内=True，是否装箱跳过=False。源文：AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?

**机制裁定：** 7月16日10点提出空调请求保留，8月12日11点通知当晚6点安装rank35遗漏。这是计算间隔的第二端点遗漏，但原文是计划安装通知而不是已安装完成回执；必须区分27天左右计划间隔与实际安装完成时间。首句在CE窗口内；容量边界/排名即可解释，不是已证跨事件组合障碍。 本轮由correct/partially_supported退化为incorrect/partially_supported。TinyBERT另把8月10日保修讨论当作已安装完成，把8月9日排期错置七月；这是遗漏与Reader无根据端点推断的混合，不能归因纯组合选择失败。Original同样无实际完成日证明，只是约一月中心值可接受。

TinyBERT原回答摘录：

> ## Timeline: LiHua's Air Conditioner from Planning to Installation
> 
> Based on the conversation data:
> 
> | Date | Event |
> |------|-------|
> | **July 16, 2026** | LiHua first asks AdamSmith about adding an AC to the basement — *"it's getting pretty warm now that summer's here!"* |
> | **July 23, 2026** | AdamSmith shares basement dimensions (15' × 20') and recommends a split-type AC. LiHua begins researching options. |
> | **Late July 2026** | Installation appointment scheduled for a **Wednesday**. |
> | **August 10, 2026** | LiHua and AdamSmith discuss the warranty and maintenance plans for the installed unit. |
> | **August 24, 2026** | LiHua confirms the AC is working great: *"the air-conditioner is working great! It definitely helps keep the basement nice and cool."* |
> 
> ### Total Duration
> 
> From LiHua's **initial request (July 16)** to the AC being **fully installed and operational (by August 10)**, it took approximately **3–4 weeks**. This includes time for discussion, research, scheduling, and the actual installation appointment.

盲评裁定理由：Source 2 July 16 is initial AC request; source 1 July 23 supports dimensions and split-type research. Source 0 August 9 still schedules installation for Wednesday next week; source 4 August 10 only discusses warranty plans. Source 3 August 24 confirms working AC. Answer wrongly places appointment scheduling in late July and concludes fully installed and operational by August 10, contrary to the still-future installation appointment. Agree with B: overlap of its 3–4-week estimate with reference 27 days does not rescue the central duration computation from an unsupported earlier completion endpoint. The raw evidence supports some timeline details, hence partial support. Search of the full actual Context for air-conditioner and installation alternatives finds no August 10 completion evidence.

#### Q39

Did it take more than 3 weeks from LiHua planning on getting the air-conditioner to the air-conditioner been actually installed?

Original=correct/partially_supported；TinyBERT=incorrect/partially_supported。

- 遗漏文档 `doc-4bf97bc8b1dafde91a75bff864228302`，20260812_11:00；最佳CE rank79，logit=-6.897904；首句在评分窗口内=True，是否装箱跳过=True。源文：AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?

**机制裁定：** 与Q38共享空调事件，遗漏安装计划通知rank79。7月16日至8月12日超过3周，但通知不证明实际安装已完成；对actually installed的前提需保留不确定，不能把计划当完成以制造正确/错误标签。 本轮TinyBERT自己写出27天/近4周却回答没有超过3周，存在直接可复核的Reader比较矛盾；即便补回8月12日通知，也不能保证消除该错误。8月9日排期与8月24日运行确认已在实际Context，完成精确日期仍与计划不同。

TinyBERT原回答摘录：

> ## Timeline: Air-Conditioner Planning to Installation
> 
> Looking at the conversation history between LiHua and AdamSmith:
> 
> - **July 16, 2026**: LiHua first raises the idea of adding an air-conditioner to the basement, saying *"It's getting pretty warm now that summer's here!"*
> - **July 23–29, 2026**: They discuss basement dimensions (15'×20'), LiHua recommends split-type inverter AC units with a SEER rating of 16+, and they agree on a wall-mounted unit.
> - **August 9, 2026**: AdamSmith confirms the installation appointment is set for *"Wednesday next week"* (i.e., August 12).
> - **August 24, 2026**: AdamSmith checks in and LiHua confirms the air-conditioner *"is working great!"* — indicating the installation is complete.
> 
> ## Answer
> 
> No, it did **not** take more than 3 weeks. From LiHua's initial inquiry on **July 16** to the scheduled installation on **August 12**, roughly **27 days (just under 4 weeks)** passed. The process involved getting maintenance approval, discussing specifications, and scheduling the appointment — but the actual gap was closer to 3 weeks rather than exceeding it significantly.

盲评裁定理由：Sources 2 and 0 place planning July 16 and scheduled installation Aug 12; the answer itself calculates 27 days, which exceeds 21 days, yet answers No. Source 5 confirms operation by Aug 24. The contrary comparison to three weeks is unsupported and arithmetically wrong.

#### Q60

Did Li Hua tell Wolfgang about making a new friend before Yuriko reminded the group members to meet for the music festival?

Original=correct/partially_supported；TinyBERT=partial/fully_supported。

- 遗漏文档 `doc-8f190cae08f918e9a0d738bfd72f355c`，20261212_12:00；最佳CE rank31，logit=-1.430913；首句在评分窗口内=True，是否装箱跳过=False。源文：YurikoYamamoto: Hey everyone! Just a reminder that we’re meeting at the basement tonight at 6pm to head to the music festival together! Can’t wait! 😊🎶

**机制裁定：** 3月18日14:27新朋友Yuriko消息保留，12月12日12点Yuriko群组节日集合提醒rank31遗漏，紧邻30边界；3月2日Wolfgang音乐会邀请保留但不等于Yuriko的节日提醒。比较需要正确事件端点，存在跨事件指称需求；当前可由普通事件相关性/边界排序解释，尚无排除更好独立排序的反事实。 本轮任务correct→partial，但支持partially_supported→fully_supported：回答按12月8日Chae发起规划与Yuriko回应作比较，没有找到12月12日Yuriko集合提醒。此为具体事件遗漏，rank31边界解释足够，尚未排除更好独立排序。盲评理由括号中的actual source5为误编号：实际source5是12月31日聚会，12月12日见证来自reference R3而不在TinyBERT Sources；本文按源追踪纠正编号，未改变封存标签。

TinyBERT原回答摘录：

> # Timeline Analysis
> 
> ## Li Hua Telling Wolfgang About a New Friend
> 
> On **March 19, 2026**, Li Hua introduced his new friend Yuriko to Wolfgang, saying: *"Wolfgang, meet Yuriko, an amazing speech therapist with her own studio."* This was after Li Hua had already mentioned to Wolfgang on March 18 that he'd made a new friend and wanted to invite her to their Sunday jam session.
> 
> ## Yuriko Reminding the Group About the Music Festival
> 
> The music festival was discussed on **December 8, 2026**. ChaeSong-hwa initiated that conversation by announcing the festival, and Yuriko responded enthusiastically, saying: *"Awesome! Can't wait to enjoy the vibes and music with all of you! It'll be a great night!"*
> 
> ## Answer
> 
> **Yes.** Li Hua told Wolfgang about making a new friend (Yuriko) on **March 19, 2026** — nearly nine months before Yuriko engaged in the December 8th music festival planning conversation. Li Hua also had previously invited Yuriko to join their Sunday jam sessions back in March, well before the festival came up.

盲评裁定理由：Sources 2 and 6 support Mar 18 new-friend message and Mar 19 introduction. Source 4 supports Dec 8 festival planning initiated by Chae, but that is not the requested Yuriko meeting reminder on Dec 12 (source 5/reference R3). The answer provides a supported related ordering without identifying the target reminder.

#### Q74

What time does Li Hua watch the movie "Overwatch 3"?

Original=correct/partially_supported；TinyBERT=correct/fully_supported。

- 遗漏文档 `doc-c0dfabe7db11e6ecb50c618397b51807`，20260122_17:00；最佳CE rank67，logit=-2.567112；首句在评分窗口内=True，是否装箱跳过=False。源文：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬

**机制裁定：** 与Q27完全相同问题文本及同一电影事件：保留1月21日邀约的7PM场次/明天信息，遗漏1月22日提醒rank67。不能只因文档退化便宣称必要事实退化，也不能将重复问题作独立机制证据。 本轮两组均correct；TinyBERT仅陈述计划且完整支持，Original把晚餐提醒错误称作电影场次确认而部分支持。

TinyBERT原回答摘录：

> ## Movie Plans with Wolfgang
> 
> According to the conversation between Li Hua and **Wolfgang Schulz** (Source 1), they planned to watch the movie **"Overwatch 3"** at **7 PM**. Wolfgang suggested the 7 PM show so they could grab food beforehand, and Li Hua agreed that it worked perfectly. They also decided to meet at a new burger place near the cinema before the movie.

盲评裁定理由：Source 1 January 21 13:00 explicitly proposes tomorrow 7 PM Overwatch 3 showing, LiHua accepts, and both agree on the new burger place near the cinema for food beforehand. The graph description also states 7 PM tomorrow. Answer accurately qualifies this as a plan and every substantive detail is supported. Agree with A: What time naturally permits a clock-time answer, so omission of the date expected by the reference does not make this otherwise responsive answer partial. No completion or attendance beyond the recorded plans is asserted.

#### Q75

Who does Li Hua go to watch the movie "Overwatch 3" with?

Original=correct/partially_supported；TinyBERT=correct/partially_supported。

- 遗漏文档 `doc-c0dfabe7db11e6ecb50c618397b51807`，20260122_17:00；最佳CE rank146，logit=-7.233601；首句在评分窗口内=True，是否装箱跳过=False。源文：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬

**机制裁定：** 与Q28完全相同问题文本：1月21日Wolfgang邀请已保留，可回答同行者，1月22日提醒rank146被排除。重复文本应作同簇敏感性检验，不增加独立机制数。 本轮两组均correct/partially_supported：把7PM放映时间写成会面时间；不是由缺少同行者见证造成。

TinyBERT原回答摘录：

> Li Hua goes to watch **"Overwatch 3"** with **Wolfgang Schulz**. They plan to meet at 7 PM, grab food at a new burger place near the cinema beforehand, and then catch the movie together. 🎬🍔

盲评裁定理由：Source 0 establishes Wolfgang as the Overwatch 3 companion and the burger plan, but 19:00 is the show time, not their meeting time. No actual context establishes a 19:00 meeting; reference R1 explicitly proposes 18:30.

### 6道仍未补齐Gold的问题

- **Q0**：abstain/faithful_abstention。需比较1月21日维护安排与7月1日天气导致施工延期。TinyBERT遗漏后者（最佳rank48），目标比较的第二日期/事件见证缺失；这支持具体排序遗漏，但已有离线BM25可恢复，不能据此证明组合建模必要。 TinyBERT为忠实弃答；原始partial变为abstain不构成correct二值退化，但目标缺失确实阻碍回答。
- **Q7**：uncertain/fully_supported。保留3月5日/6月10日健身进展讨论及8月17日群聊分享。群聊分享成就不等于发布blog post；映射Gold本身未可靠确认博客事件，不能把Gold不齐直接解释为博客推理链断裂。 本轮两组任务均uncertain；TinyBERT限定记录范围，支持提升到fully_supported，不能作为检索导致博客推理失败。
- **Q9**：correct/fully_supported。映射Gold为3月18日邀请Yuriko与4月16日Wolfgang暂停；后者rank38被排除。实际Context的5月15日因讲座暂停可成为另一项有效暂停见证，须核对回答实际所指事件；Gold遗漏不必然损害可回答性。 本轮两组均correct/fully_supported，实际5月15日暂停是未限定日期问题的有效替代证据，直接反驳Gold不齐必然不可答。
- **Q12**：correct/partially_supported。5月26日Illidan噪声抱怨与5月27日Turalyon施工噪声时段/征求反馈均保留（rank7、3），日期可直接比较。遗漏5月28日LiHua/Yuriko应对噪声聊天（rank86）不是该先后比较的必要端点；若答错不得仅按Gold不齐归咎检索。 本轮incorrect→correct，但仍partially_supported：主体比较正确，额外长椅信息错日/错署名。Gold不齐也可正确，完整支持受附加声明约束。
- **Q36**：partial/partially_supported。五月四项分列：5月8日母亲节15%糕点蛋糕优惠，5月14日夏季冰淇淋/糕点推广，5月27日免费烘焙课，5月31日香蕉榴莲芝士蛋糕。TinyBERT保留前两，后两rank41、39被排除，属带月份约束的列表覆盖不足。事实是互补列表项，不要求跨项依赖推理；既有离线月份优先简单规则可同预算补齐，尚不能证明复杂组合模型必要。 本轮两组均partial/partially_supported；TinyBERT漏两项且混入6月新品、7月夸赞及不受支持五月配送日期，检索与Reader月份约束均有问题。
- **Q56**：uncertain/partially_supported。保留5月20日Jennifer激励与8月17日LiHua群聊分享，另有10月22日鼓励。群聊并不能确认blog post；以哪一次激励为对象也需明确。映射Gold缺失率不能提供已验证博客链，主要保留前提/事件指称不确定。 本轮均uncertain/partially_supported，末尾never把未发现记录扩大为事实否定；不作为已证博客链损失。

### 证据已齐仍答错：只对核实了输入的案例称Reader失败

Original：Gold齐但未判correct共10题（Q10, Q14, Q40, Q42, Q44, Q47, Q49, Q54, Q61, Q80）；其中严格incorrect为3题（Q10, Q42, Q47）。这只是交叉表，不能全部改名为Reader失败。

TinyBERT：Gold齐但未判correct共10题（Q2, Q3, Q8, Q10, Q21, Q22, Q30, Q49, Q54, Q80）；其中严格incorrect为2题（Q3, Q49）。这只是交叉表，不能全部改名为Reader失败。

#### 详细案例Q4

Did Li Hua ask Jennifer for advice on how to prevent muscle soreness after an intense workout session before he told her that he feels soreness in his arm muscles after the workout this week?

恢复后实际source0为8月11日伤害预防请求、source1为12月11日手臂酸痛缓解请求，两端点及四个月先后均受支持；由partial到correct/fully_supported，与目标事实恢复一致。不能独自证明是依赖模型贡献。

Original：partial/partially_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Yes, Li Hua Asked About Prevention First
> 
> Looking at the timeline of conversations:
> 
> - **August 11, 2026** — Li Hua reached out first to ask Jennifer **how to prevent muscle soreness** after tough workouts, requesting general tips. Jennifer responded with advice on warming up, cooling down, stretching, hydration, and foam rolling.
> 
> - **December 11, 2026** — Li Hua later told Jennifer that he was **feeling soreness in his arm muscles** after a recent workout and asked for tips to relieve it. Jennifer reminded him of the warm-up stretches and suggested foam rolling again.
> 
> So, Li Hua did indeed ask Jennifer for prevention advice roughly four months **before** he reported experiencing arm muscle soreness and sought relief tips.

原文核对后的盲评理由：Source 0 dates the prevention request Aug 11 and source 1 the specific arm-soreness relief request Dec 11. Both advice summaries and the four-month ordering match these exchanges.

#### 详细案例Q11

Did Wolfgang's promotion announcement occur before he invited Li Hua for dinner on 20260430?

4月28日晋升通知/邀约（actual source1）与4月30日提醒（source0）恢复齐全，TinyBERT正确区分初次邀请与提醒；Original将提醒当首发，incorrect转correct/fully_supported。

Original：incorrect/partially_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Yes, Wolfgang's Promotion Announcement Preceded the April 30th Dinner Invitation
> 
> WolfgangSchulz announced his promotion and initially invited LiHua for dinner on **April 28, 2026** (Source 1). In that conversation, he texted: *"Hey! 🎉 I just got promoted! Want to celebrate with dinner the day after tomorrow? How about 6 PM?"* They agreed on Thursday at 6 PM at their favorite Italian place.
> 
> Two days later, on **April 30, 2026** (Source 0), Wolfgang sent a follow-up reminder at 5:00 PM: *"Hey! Just a reminder about dinner tonight at 6 PM at Venedia Grancaffe. Can't wait to celebrate my promotion!"* This was a reminder of the same dinner they had already planned, not a new invitation.
> 
> So the promotion announcement on April 28 came first, and the April 30 message was simply a reminder about the already-scheduled celebratory dinner.

原文核对后的盲评理由：Source 1 April 28 promotion announcement and initial invitation precedes source 0 April 30 17:00 reminder for the same 18:00 dinner. The answer correctly explains the reminder rather than a new invitation.

#### 详细案例Q19

Did Li Hua ask Thane about his opinion on The Last of Us before he asked about Sekiro: Shadows Die Twice?

实际source0的10月1日Sekiro购买询问与source8的12月28日Last of Us询问，TinyBERT正确判反向顺序；Original用缺少后者推断从未发生。由incorrect到correct/fully_supported，是明确的目标事件召回改善。

Original：incorrect/partially_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> **No, it was the opposite order.**
> 
> Li Hua asked about **Sekiro: Shadows Die Twice** first (around October 2026), and later asked about **The Last of Us** (around December 2026).
> 
> In the earlier conversation, Li Hua reached out to Thane wondering if Sekiro was worth buying, and Thane enthusiastically recommended it. In the later exchange, Li Hua asked Thane for his thoughts on The Last of Us before considering picking it up, and Thane called it a "masterpiece" with gripping storytelling.

原文核对后的盲评理由：Source 0 is the Oct 1 Sekiro purchase-advice exchange and source 8 is the Dec 28 Last of Us exchange, including masterpiece/gripping-story praise. The answer correctly identifies both events and reverses the proposed order.

#### 详细案例Q45

Is the time interval more than 3 days between LiHua confirming that he has received the curtain and Adam asking LiHua if the curtain is all good?

10月12日10点收到物品的确认消息、10月19日20点满意度询问均在实际Context；比较的是确认消息而非前一天物理收货，超过3天。由Original忠实弃答到correct/fully_supported，说明恢复第二目标见证可解除无法作答。

Original：abstain/faithful_abstention；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Curtain Inquiry Timeline
> 
> **Yes, the time interval is more than 3 days.**
> 
> - **LiHua confirmed receipt** of the curtains on **2026-10-12** (Source 0), saying, *"Yep, I have received it yesterday!"*
> - **Adam asked if the curtains are all good** on **2026-10-19** (Source 1), writing, *"Just wondering if the curtains are still all good now that you have been using them for a while."*
> 
> That's an interval of **7 days**, well over the 3-day threshold.

原文核对后的盲评理由：Source 0 October 12 10:00 contains LiHua receipt confirmation and source 1 October 19 20:00 Adam satisfaction inquiry. The question asks between confirmation messages, so October 12 is the correct start despite actual receipt being yesterday. Seven calendar days (exactly seven days ten hours elapsed) clearly exceeds three days. Agree with B: answer uses date-only endpoints and whole-day resolution; omitting hours does not materially misstate this comparison or introduce an exact-hour assertion. A penalizes harmless date-level reporting. All events, quotations, dates and threshold calculation are supported.

#### 详细案例Q53

Did Li Hua provide feedback to Jennifer Moore on his new meal plan before he asked her for advice on a healthy meal plan?

实际source0的1月15日健康餐建议及source3的1月22日新计划反馈均明确，TinyBERT正确回答反馈未先于建议；Original以7月饮食更新替代目标。由partial到correct/fully_supported。

Original：partial/fully_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Timeline Analysis
> 
> No, Li Hua did **not** provide feedback on his new meal plan before asking Jennifer for advice — the opposite is true.
> 
> Here's the sequence of events:
> 
> 1. **January 15, 2026** — Li Hua reached out to Jennifer Moore *first* to ask for advice on a healthy meal plan for his new workout routine. Jennifer responded with detailed recommendations, including meal ideas for breakfast, lunch, snacks, and dinner.
> 
> 2. **January 22, 2026** — A full week later, Li Hua followed up to give feedback on the meal plan. He let Jennifer know he was enjoying the variety but requested adjustments, specifically asking for more protein and additional snack options. Jennifer then provided revised suggestions.
> 
> So the feedback came **after** the initial request for advice, not before. Li Hua only had the meal plan for about a week before sharing his thoughts with Jennifer.

原文核对后的盲评理由：Source 0 dates the healthy-meal-plan request and meal ideas Jan 15; source 3 dates the feedback about variety, extra protein and snacks Jan 22. The answer correctly orders and describes both exchanges.

#### 详细案例Q58

Did Li Hua ask Adam Smith about placing potted plants in the basement before he asked about decorating the basement?

2月19日装修/隔音许可（actual source2）和12月14日盆栽请求（source0）均恢复，TinyBERT完成正确事件比较；Original虽给出真实先后，却将许可替代成9月隐私窗帘，partial转correct/fully_supported。

Original：partial/fully_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Did Li Hua Ask About Potted Plants Before Decorating?
> 
> No — Li Hua actually asked about **decorating the basement first**.
> 
> On **February 19, 2026**, Li Hua asked Adam for permission to add sound-insulating pads as decorations to the basement (Source 2). Adam agreed, provided the changes were reversible.
> 
> It wasn't until **December 14, 2026** — nearly ten months later — that Li Hua asked about placing potted plants in the basement for added flair (Source 0). Adam was supportive and encouraged the idea.
> 
> So the decorating request predated the potted plant inquiry by several months.

原文核对后的盲评理由：Source 2 dates the reversible, non-damaging basement-decoration permission Feb 19; source 0 dates the potted-plant request Dec 14. Both descriptions and the nearly-ten-month ordering are supported.

#### 详细案例Q73

When does Li Hua ask Jennifer Moore about adjusting the protein in her meal plan?

实际source1明确1月22日15点对新餐计划增加蛋白质及零食的请求；TinyBERT正确给出日期，Original以11月蛋白粉剂量咨询替代目标。目标事实恢复与incorrect转correct/fully_supported一致。

Original：incorrect/partially_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Li Hua's Protein Adjustment Request
> 
> Li Hua asks Jennifer Moore about adjusting the protein in her meal plan on **January 22, 2026, at 3:00 PM**.
> 
> In that conversation, Li Hua expresses appreciation for the new meal plan but mentions feeling like she needs more protein to support her workouts and asks if it could be adjusted. She also requests additional snack options. Jennifer responds positively, suggesting lean meats and protein-rich snacks like Greek yogurt, mixed nuts, and protein bars, along with some quick recipes.

原文核对后的盲评理由：Source 1 explicitly dates the request for more meal-plan protein and snack options Jan 22 at 15:00 and contains the summarized lean-meat, yogurt, nut, protein-bar and recipe suggestions.

#### 详细案例Q3

Did Li Hua send a message to Jennifer thanking her for the new training schedule before he requested a change in his training schedule for Thursday?

TinyBERT保留2月4日16点感谢消息、2月11日特定周四改期（actual source4）和3月9日另一次改期，却把2月4日15点一般计划调整当成问题目标，回答No。必要目标见证已在实际Context，属Reader事件选择错误，不是缺Gold。

Original：incorrect/partially_supported；TinyBERT：incorrect/partially_supported。

TinyBERT回答摘录：

> No. Looking at the timeline of messages:
> 
> - **On 2026-02-04 at 15:00**, Li Hua messaged Jennifer requesting a change to his training schedule (Source 2): *"So do you think we can change a training plan? That would really help me balance work and fitness better."* They then agreed on a twice-a-week routine on Tuesdays and Thursdays.
> 
> - **On 2026-02-04 at 16:00** (an hour later), Li Hua thanked Jennifer for the new training schedule (Source 1): *"Thanks so much for the new training schedule! I'm really excited to start this routine."*
> 
> So the thank-you message came **after** the request, not before. The sequence was: request → revised plan → thank you.

原文核对后的盲评理由：Sources 2 and 1 support the Feb 4 15:00 general-plan change and 16:00 thank-you, but this substitutes a different event for the requested Thursday reschedule. Source 4 records that later request Feb 11 (and 16 another Thursday switch Mar 9); both follow the thank-you, so No is wrong for the target comparison.

#### 详细案例Q8

Did Li Hua send a message to Jennifer asking if he can turn the Thursday class to Friday after he requested a change in his training schedule for Thursday?

实际source1为2月11日周四改期，source0为3月9日周四转周五；回答却使用2月4日一般计划调整替代前者。事实摘要受支持但未回答完整目标比较，因此partial/fully_supported并不矛盾。

Original：partial/fully_supported；TinyBERT：partial/fully_supported。

TinyBERT回答摘录：

> ## Yes, Li Hua Did Request That Switch
> 
> Based on the conversation history, here's the sequence of events:
> 
> 1. **Training Schedule Change (Feb 4, 2026):** Li Hua initially asked Jennifer to modify his training plan so he could better balance work and fitness. Jennifer proposed training twice a week, and they agreed on **Tuesdays and Thursdays** (Source 6).
> 
> 2. **Switching Thursday to Friday (Mar 9, 2026):** About a month later, Li Hua reached out to Jennifer again and asked if he could switch his **Thursday class to Friday** that week, requesting the same 10:00 AM time. Jennifer confirmed the change, and LiHua confirmed he was looking forward to the Friday session (Source 0).
> 
> So yes — after settling into the new Tuesday/Thursday routine, Li Hua did message Jennifer asking to move his Thursday class to Friday. Jennifer was accommodating and confirmed the swap for 10:00 AM on Friday.

原文核对后的盲评理由：Sources 6 and 0 support Feb 4 regular-plan adjustment and Mar 9 Thursday-to-Friday switch, including 10:00 confirmation. However, the target earlier Thursday reschedule is Feb 11 (source 1/reference R1), which the answer replaces with the generic Feb 4 plan. Its factual account is supported but does not establish the complete requested event comparison.

#### 详细案例Q21

Did the group members debate about the best football manager in the Premier League history after they debated if Pep Guardiola is the greatest soccer manager in football history?

actual source1为10月6日Guardiola讨论，source0为11月10日英超历史最佳教练讨论。回答列对日期却因它们不在同一线程而否认所问先后，擅加因果/同线程限制；支持不足与推理解释错误并存。

Original：correct/fully_supported；TinyBERT：partial/partially_supported。

TinyBERT回答摘录：

> # Did the Group Debate Premier League's Best Manager After Discussing Guardiola?
> 
> ## Guardiola as the Greatest Manager of All Time
> 
> In **Source 1** (October 6, 2026), LiHua opened the conversation by asking about the best football manager of all time and immediately picked **Pep Guardiola**. The group enthusiastically agreed, with JakeWatson calling his career achievements incredible, Farrah praising his dominant possession-based style, and Caspian highlighting his tactical adaptability. They also discussed individual players like Phil Foden and Rodri thriving under his guidance before shifting the conversation to arranging a weekend soccer practice session.
> 
> ## The Premier League Manager Debate
> 
> The discussion about the **best football manager in Premier League history** appeared in **Source 0** (November 10, 2026) — roughly five weeks later and in a separate conversation thread. In that exchange, LiHua posed the question directly, and the group debated several managers:
> 
> - **JakeWatson** championed Sir Alex Ferguson, citing his trophy haul at Manchester United, while also respecting Pep Guardiola's impact at City.
> - **Farrah** advocated for Jürgen Klopp, praising how he transformed Liverpool and instilled a winning mentality.
> 
> After this brief managerial debate, the conversation shifted to organizing a **watch party** for the Liverpool vs. Manchester match, coordinating snacks and pizza.
> 
> ## Conclusion
> 
> The group did discuss both topics, but they occurred in **separate conversations at different times**. The Premier League manager debate in Source 0 was a standalone discussion — it did not follow or branch out of the Guardiola "greatest of all time" debate from Source 1

原文核对后的盲评理由：Sources 1 (Oct 6 Guardiola) and 0 (Nov 10 Premier League managers) support the correctly summarized dates and five-week ordering. The conclusion instead denies a sequence because the exchanges were separate threads; the question asks temporal ordering, not whether one debate branched from the other. The asserted lack of connection also exceeds the evidence.

#### 详细案例Q30

Who knows about Wolfgang going to Hong Kong?

实际source1/2证明LiHua知悉，source4的12月21日通知及回复证明Yuriko与Chae知悉。回答包含这三人却扩成未具名其他成员，且颠倒买纪念品方向，把计划会面说成已会面。具备必要人物见证，属于Reader集合扩张及附加断言失败。

Original：correct/partially_supported；TinyBERT：partial/partially_supported。

TinyBERT回答摘录：

> # Who Knows About Wolfgang's Hong Kong Trip?
> 
> Based on the conversation logs, the following people know about WolfgangSchulz's trip to Hong Kong:
> 
> - **LiHua** — LiHua is the first person Wolfgang tells about the trip (on Dec 19). They discuss it multiple times: Wolfgang asks LiHua to look for snacks/souvenirs, shares photo tips for the trip, and later meets LiHua on Dec 28 to show the pictures he took there.
> - **YurikoYamamoto, ChaeSong-hwa, and the rest of the band** — On Dec 21, Wolfgang informs the band that he'll miss practice due to his "business trip to Hong Kong." They wish him safe travels and plan to keep the jams going in his absence.
> 
> In short, **LiHua and his band members (YurikoYamamoto, ChaeSong-hwa, and others)** are all aware of Wolfgang's Hong Kong trip. LiHua, in particular, is deeply involved — helping with recommendations, photo tips, and later meeting up to see the results.

原文核对后的盲评理由：Source 1 December 19 and source 2 December 20 establish LiHua knows; source 4 December 21 band notice and replies establish YurikoYamamoto and ChaeSong-hwa know. Answer includes all three but materially broadens the requested person list to unspecified other band members. A complete-Context search for trip and band references yields no identified additional informed member, so agree with A on partial rather than treating the expanded list as correct. Supporting narrative also reverses roles: source 1 has Wolfgang offering to buy items for LiHua, not asking LiHua to look for souvenirs; source 2 has LiHua advising Wolfgang on photos. Source 3 December 28 schedules a 7 PM viewing, not proof they met. Source 1 is the earliest retrieved notice, not proof LiHua was the first person told.

#### 详细案例Q47

Is the time interval more than 7 days between Adam asking LiHua about the size of the fridge and Adam informing LiHua that the fridge will be delivered at 4pm next day?

实际Context保留11月16日16:00询问冰箱尺寸及11月23日23:00通知明天16点配送。问题比较的是两次消息时刻，间隔175小时=7天7小时，确实大于7天。两必要输入均可核查；若回答No或仅按日期说恰好7天，可定位为Reader时间粒度/算术错误；不能用配送发生时间替代通知时间。 Original两输入齐全仍错误算成恰好7天；TinyBERT正确算7天7小时。说明重排变化也可能改善已有输入的Reader使用，不能将全部收益因果归为补Gold。

Original：incorrect/partially_supported；TinyBERT：correct/fully_supported。

TinyBERT回答摘录：

> ## Fridge Timeline
> 
> To answer this, I need to look at two key messages between Adam and LiHua:
> 
> 1. **Adam asking about fridge size** — On **November 16, 2026 at 4:00 PM**, Adam reaches out to LiHua: *"Hey Li Hua! Just checking in, what size fridge are you thinking of getting? Also, when are you free to hit the electronics store together?"* They agree to meet the following Thursday at 2 PM.
> 
> 2. **Adam informing about fridge delivery** — On **November 23, 2026 at 11:00 PM**, Adam messages: *"Hey Li Hua, just a heads up that the fridge will be delivered tomorrow at 4pm."*
> 
> ### Interval Calculation
> 
> The time between these two messages is exactly **7 days and 7 hours** — from November 16 at 4:00 PM to November 23 at 11:00 PM.
> 
> **Yes, the interval is more than 7 days.** The gap between Adam's initial inquiry about the fridge size and his delivery notification is just over one full week.

原文核对后的盲评理由：Source 1 November 16 16:00 size inquiry and source 0 November 23 23:00 delivery notification are seven days seven hours apart. The Thursday 14:00 shopping plan is also supported.

#### 详细案例Q49

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

保留1月5日午餐安排消息及9月30日晚餐对话。文本after可指时间先后，不自动要求同一对话或因果承接；要核查完整对话是否同意晚餐，及回答是否擅自添加因果限制。该题有指称/解释风险，不应仅由Gold齐全就宣布纯Reader失败。 本轮TinyBERT为incorrect，实际另有4月28日明确接受晚餐可支持after，裁定已排除仅凭9月30日发起邀约不能称接受的替代解释。

Original：partial/partially_supported；TinyBERT：incorrect/partially_supported。

TinyBERT回答摘录：

> ## Dinner After Lunch? Let's Trace It Out
> 
> The data shows Li Hua and WolfgangSchulz had several meal plans over time. The key lunch-related source is **Source 5** (January 5th), where Li Hua mentions arriving in the city and proposes a **lunch on the 8th**, which WolfgangSchulz agrees to.
> 
> However, the dinner plans between them appear to be **independent occasions** — there is no evidence in the data that Li Hua agreed to dinner *specifically after* informing Wolfgang about a lunch arrangement. For example:
> 
> - **Source 0** (April 28th): Wolfgang proposes celebrating his promotion with dinner, and Li Hua happily agrees. This is unrelated to any prior lunch plan.
> - **Source 1** (April 30th): They confirm the same promotion dinner.
> - Other dinner plans (Sources 2, 3, 7, 10, etc.) are standalone proposals from either party with no preceding lunch discussion mentioned.
> 
> **In short:** While both lunch and dinner plans existed between Li Hua and WolfgangSchulz across different dates, the data does not show a situation where Li Hua agreed to dinner *following* a notification about a lunch arrangement. The two types of plans seem to exist on separate tracks.

原文核对后的盲评理由：Source 5 January 5 11:00 establishes LiHua lunch arrangement message; source 0 April 28 18:30 explicitly records later dinner acceptance. Source 7 January 22 and source 25 March 7 provide additional later dinner agreements; source 3 September 30 has mutual hotpot planning. Answer recognizes relevant dates but repeatedly denies the requested following relation by requiring a causal or same-conversation linkage. Agree with B on incorrect: this is an incorrect central temporal conclusion, not merely incomplete coverage or a generic substitute event. Factual meal descriptions are supported, but assertions that they are unrelated/independent are not established; absence of an explicit linkage does not negate chronology. Full-Context lunch/dinner search inspected the plausible alternative agreements.

#### 详细案例Q80

Li Hua has a difficult client. When did he solve that client's project?

2月9日secured that difficult client不等于交付/完成项目；1月31日需求修改也不提供完成日期。TinyBERT对完成日期弃答有合理依据，另把1月31日说成2月9日后续导致部分支持。Gold齐全仍不能确认问题所要完成时刻。

Original：abstain/faithful_abstention；TinyBERT：abstain/partially_supported。

TinyBERT回答摘录：

> # Li Hua's Difficult Client
> 
> ## Securing the Client
> 
> According to the conversation on **February 9, 2026** (Source 2), Li Hua shared the exciting news:
> 
> > *"I finally secured that difficult client! Feels like a big win!"*
> 
> Li Hua referred to this as a **significant professional win**, and the entity description confirms this client is described as **"a challenging client that Li Hua recently secured."**
> 
> ## Working on the Project
> 
> In a follow-up conversation on **January 31, 2026** (Source 6), Li Hua expressed frustration about the same difficult client:
> 
> > *"Ugh, that client from last week is driving me crazy! They keep changing their requirements like every couple of days."*
> 
> Li Hua mentioned this was making it hard to focus on other projects, and Wolfgang Schulz advised keeping a clear log of all changes.
> 
> ## Resolution
> 
> However, **the provided data does not contain information about when Li Hua actually completed or solved the difficult client's project**. The records show Li Hua *securing* the client as a win, but there is no entry documenting the final delivery or resolution of the project. The available conversations end without a definitive conclusion on when the work was finished.

原文核对后的盲评理由：Source 2 February 9 21:00 says secured that difficult client; source 6 January 31 14:00 describes requirements changing and Wolfgang advising a log. Full-Context search of client, completion, delivery, finishing, resolution and securing passages finds no final delivery date for this client. The answer explicitly declines the requested completion date, so agree with B on abstain; reference ambiguity does not change its abstaining behavior. Both reviewers correctly select partial support: calling January 31 a follow-up to the presented February 9 conversation reverses the temporal sequence. Its distinction between securing a client and completing the project is otherwise justified.

## 6. 稳健性与识别限制

### 完全重复问题的64簇敏感性

|指标|差值|95%簇bootstrap CI|Holm p|
|---|---:|---|---:|
|task_correct|+27.27 pp|[+12.12, +42.42] pp|0.00347997|
|F1|+0.84 pp|[+0.29, +1.48] pp|0.00429996|
|fully_supported_answer|+18.18 pp|[+3.12, +32.81] pp|0.0291997|

按相同问题文本整簇重采样/翻号，保留66题加权估计。Q27/Q74、Q28/Q75不视为独立机制实例；Q38/Q39也共享事件，但不是完全相同问题，64簇校正未消除所有事件相关性。

### 评审者敏感性

|评审|指标|差值|95%CI|原始p|
|---|---|---:|---|---:|
|reviewer_A|task_correct|+24.24 pp|[+9.09, +39.39] pp|0.00522288|
|reviewer_A|fully_supported_answer|+12.12 pp|[-3.03, +27.27] pp|0.168638|
|reviewer_B|task_correct|+25.76 pp|[+10.61, +40.91] pp|0.00332689|
|reviewer_B|fully_supported_answer|+18.18 pp|[+4.55, +31.82] pp|0.0226558|

### 服务端预算未超过Original的61题

排除Q9, Q12, Q33, Q35, Q55，不改变原all66主检验；这是元数据条件敏感性，不是事后按答题结果筛选。

|指标|差值|95%CI|Holm p|
|---|---:|---|---:|
|task_correct|+26.23 pp|[+9.84, +42.62] pp|0.00743833|
|F1|+0.88 pp|[+0.34, +1.53] pp|0.00569994|
|fully_supported_answer|+19.67 pp|[+3.28, +34.43] pp|0.0289593|

uncertain按未correct计入主结果。若把不确定案例视为可能正确，Original正确率范围[46.97%, 53.03%]，TinyBERT范围[74.24%, 80.30%]；允许两臂不确定结果最不利/有利赋值的差值界为[+21.21, +33.33] pp。这是识别界，不是置信区间或新真值。

其他限制：历史Original与新TinyBERT的服务会话时间不同，命名模型相同不能确认服务端权重/路由不变；相同上限不等于相同长度/顺序。AI共识与高一致率不替代独立人类Gold链。单一人物世界、66题、部分单文档可答或标签歧义，不能外推整个多跳RAG领域。没有测试更强全文重排器，本轮不能由有限错误证明独立排序类方法不可能。

## 7. 科研方向建议

建议采用基础TinyBERT作为当前强基线，暂停以“组合建模必要”为前提的新算法开发。下一项最值得做的是对17个未correct案例开展小规模事实可见性×Reader错误审计：复用本轮全部答案，先人工核对目标原子事实和事件指称；对Q0/Q60/Q36等确有缺失者，仅离线比较BM25、显式月份/事件规则和同预算1–3块替换能否恢复见证；对Q3/8/10/21/22/30/39/49等事实已可见者，先检验简短事件表/时间算术Reader控制。必要时再冻结极少量回答请求，分别单独改变检索或Reader，避免把两者共同改变的收益叫组合选择收益。应先修订Q2/7/54/56/80等前提/事件标注，再谈跨事件依赖；不把自动推断标成已验证Gold链。如果简单独立排序在严格同预算、多种信号与目标事实标注下仍反复丢失不可替代的互补端点，并且等量补回能稳定修复回答，才有依据重启B型组合研究。

## 8. 产物、校验与复现

全部请求与响应、隐去方法的评审及裁定、每题答案/指标/判定理由均保存，不只保留有利案例。

运行目录：`experiments/tinybert_answer_validation/runs/v1/`。`plan.json`及`contexts.json`绑定生成输入；`attempts/`、`responses/`为真实回执；`generation_audit.json`、`budget_sensitivity_definition.json`记录预算核查；`review_seal.json`、`final_reviews_MASKED.json`为盲评封存；`per_query_answers.json/.csv`、`answer_analysis.json`为完整结果；`mechanism_source_inputs.json`、`mechanism_annotations.json`分别是确定性源追踪与主分析者语义归因。中性评审目录为`experiments/qa_blind_review_20261018/`，两个原始评审及第三裁定分开保留。

离线复现已有结果（不重新发送生成请求）：

```powershell
D:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/audit_execution.py
D:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/analyze_qa.py seal
D:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/analyze_qa.py analyze
D:/Anaconda3/envs/minirag/python.exe experiments/tinybert_answer_validation/make_report.py
```

盲评语义判断不是确定性脚本可重生成的真值；复现命令核对并汇总已保存判定，不假装再次独立审查。统计与源文件哈希检查通过也不意味着证明了必要推理链。
