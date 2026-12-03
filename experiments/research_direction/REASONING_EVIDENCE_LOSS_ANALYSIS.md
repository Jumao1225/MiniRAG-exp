# 多跳问答上下文构建中的推理证据丢失：源文、选择轨迹与研究问题审计

日期：2026-10-18。对象：当前 MiniRAG + LiHua-World 的 H1/H2/H3；本轮没有新增检索、embedding 或答案调用，没有修改算法。本文复核已有逐题审计，新增源文绑定的报告与可复现生成脚本；既有模型评审不是独立人类真值。

## 1. 判断与证据等级

**最终选择 D：当前数据尚不足以区分 A、B、C。** 更准确地说：A 的机械事实已经成立——当前 MiniRAG 确实在排序和截断中丢失参考来源；B 是合理的一般研究问题，但本地没有证明它超出强单文档排序；C 有概念与案例动机，尚无路径语义真值和受控干预支持其因果地位。D 不否认证据丢失，而是拒绝把已定位的实现现象升级为尚未识别的科学机制。

当前最可靠发现是：**来源可用性、参考文档完整性、问题所需事实的可辨识性、推理充分性、Reader 正确利用是五个不同层面。** 这可以形成研究诊断框架，但这些概念本身已有先行研究，不能单独声称创新。

|结论|支持程度|不能推出什么|
|---|---|---|
|最终参考文档遗漏发生在上下文选择中|强：162 次题内参考引用，实际有效 Counter 全覆盖，最终122次；逐阶段重放吻合|不等于40个必要事实丢失、40条推理链断裂|
|补回参考来源对任务有帮助|H2：30题，Oracle 21/30 correct，Placebo 8/30；+43.33pp，既有校正p约0.00488|不能证明全部参考必要、联合依赖必要、支持率显著提高|
|当前四种启发式没有显著优于Original|H3既有配对分析支持；Global数值提高但区间跨0|不显著不等于等效，也不代表所有MMR/Coverage/强重排失败|
|时间端点/列表成员不齐是具体可见现象|本文细查Q0/16/36/45/48/53|不是已证明跨事件因果关系丢失|
|图连通不等于支持|代码与源文可说明两者定义不同，文献明确研究|本地缺逐边真值，无法统计其导致多少错误|

分析主单位是66个问题ID，而非330个方法输出。Q27/Q74、Q28/Q75为重复文本，实际64种问题；H3为330逻辑结果、325唯一payload。频率是描述统计，不新增显著性结论。H2与H3生成、评审过程不同，只检查方向一致性，不混成新的配对试验。

## 2. 什么是推理证据

把证据定义为带来源、时间、主体、谓词和对象的可核对断言，必要时还带事件身份、否定、计划/完成状态。对于问题q，充分证据组合不是一串“看起来相关”的文本，而是存在一个可核查的推导，使组合中事实覆盖q的全部必要信息需求，并允许给出确定答案。可以有多个替代组合；“必要”应区分**信息槽位必要**与**某份文档不可替代**。

例如Q45需要“确认收窗帘的消息时间”和“使用一段时间后Adam回访问满意度的消息时间”，再计算是否超过3天。两个日期槽位必要，但未证明只有Gold两文档可填槽。实体Adam/LiHua/curtains只是索引；同日安装协商与一周后满意回访都相关，却不可以互换。检索路径解释为何找到文本，只有源文事实与问题算子对齐才能解释答案。

**普通相关文档**可能仅讨论同一主题；**相关实体**通常不给出所问事件发生时间；**检索路径**通常表示共现、实体关系、来源关联；**推理证据**必须承担可指认的信息需求。路径可为证据的发现提供线索，却不能替代事实验证。

一条桥接事实可能与原问词汇重合很少，例如先识别人物再查其出生地；第二段在第一段确定人物后才表现出价值。比较题则是另一种互补：只知道t1不能比较t1与t2，两个独立可检索时间事实共同满足比较算子。前者是条件化检索依赖，后者是答案函数的输入互补，不能合并为因果依赖。本地Q0/16/45主要支持后者的实例，**没有证明这些事实在人类语义相关性上低分**；原生排名低不是语义相关性低。

Top-K独立排序优化的是项目得分及槽位，通常没有“所有必要信息槽必须至少被一个正确事件填充”的约束。30篇相同主题的高分片段可以只覆盖同一个比较端点。反过来，query-aware强重排若能识别两端，也可能独立排名就解决；因此不能从Top-K无保证推出联合模型必需。

### 2.1 四种损失必须分开

|层次|可操作定义|本地例子与限制|
|---|---|---|
|文档缺失|映射Gold文档任一Chunk均未入Sources|H1的40/162引用；命中文档任意Chunk即算保留，粒度很粗|
|原子事实缺失|问题所需断言、主体/事件及时间在整个Context无充分表述|Q45回访源文缺失；仍需检查替代Chunk与Entities摘要，不能仅由doc miss断言|
|推理关系缺失/不可构造|事实无法通过题目要求的桥接、同事件绑定、时间/状态约束组合|Q53需确认反馈对应新餐单；无必要关系标签。比较算子本身来自问题，非一定应在文档显式出现|
|证据完整但Reader错|正确事件及所有运算输入都已在Context，输出仍不成立|Q47两日期齐全而把175小时判为不超过7天；Q49擅加同一谈话条件|

Gold齐全不等于充分：标签可能冗余、漏掉关键事实、指向错误事件，命中的Chunk也可能没含目标句；Q7/Q56的博客前提不由映射原文确认，Q80“拿下客户”不等于“项目完成”。Gold不齐也不等于不足：Q33单条介绍会话已能回答；Q73存在另一条被既有评审接受的蛋白调整会话。既有统计中Gold Recall为0仍correct且fully_supported有6个方法结果（Q33/Q35/Q73）。fully_supported只表示已生成答案的断言受支持，不意味着答案覆盖了题目所有需求；Q16/Q53的partial但fully_supported正说明这一点。

## 3. 已有实验重新定位

H1：有效Counter 162/162 → 每锚点Top-3后139/162 → 最终Top-30后122/162；宏Recall100%→87.06%→77.17%，最终齐全36/66。最终缺失30题，Top-3涉及21题，Top-30涉及15题，两者重叠6题；最后阶段使9题由齐全变不齐。微Recall122/162=75.31%，不要与宏Recall混用。

候选池文档中位数427/442（96.61%），Gold占比中位数0.4695%，锚点中位数189.5。图全覆盖发生在很宽的候选池，不能当作精确语义检索已解决。直接向量Top-30独立分支宏Recall87.79%、48题齐全；mini并不自动把该分支所有Chunk并入最终Context，因此图检索的净作用需分开评价。

|H3方法|正确率|Gold宏Recall|Gold齐全题|答案完整支持率|
|---|---:|---:|---:|---:|
|Original|51.52%|77.17%|36|45.45%|
|Global|59.09%|79.58%|42|48.48%|
|Adaptive|48.48%|68.56%|29|46.97%|
|MMR|40.91%|59.73%|24|37.88%|
|Coverage|18.18%|36.40%|7|21.21%|

Global正确率差+7.58pp，95%配对CI[-3.03,+19.70]pp，主族Holm p=1。Coverage退化显著，但它实际Prompt平均5726 token，Original14368；控制同题上限并非等长度、等位置或等噪声。不能把它解释成完整的“覆盖优于/劣于推理”理论试验。

H2补Gold使中心任务改善，完整支持仅11/30对4/30、尚未显著。Gold齐全仍有9/30未correct；补证也改变噪声和位置，不是对某条依赖边的单因素干预。

## 4. 机制A–E：支持、频率和替代解释

### A. 局部得分与问题整体需求不一致

**机械表现成立，语义根因未识别。** Original 30/66参考不齐；Global 24/66不齐，其中23题存在Gold原生rank>30，21题留部分Gold、3题零Gold。Q0的天气延期在原生排名54、Q48早餐103、Q53反馈在Global236：另一端已在Context，目标端点没入选。下面逐案给出原文、名次与回答。反例Q47排序成功仍错；替代解释是强单项重排尚未测、原生分数不是人工相关性、Gold不唯一。联合充分性失败的全量频率仍为NA。

### B. 证据互补或依赖

**比较输入/集合成员互补可核对，检索依赖必要性未证明。** Q0/16/45/53需要两日期，Q36需要五月多项，Q48需要身材与健康饮食两会话。Q45回访在Adam与LiHua锚点均被Top-3排除；Q53新餐单反馈在Jennifer锚点同样排除，说明相关实体锚点不自动保护问题槽位。并非“不同锚点分散”已经证明：这些证据有共享锚点，分配与同分顺序足以造成遗漏。

全66题49道问先后或时长；五法共同Gold不齐19题中12道时间比较，比例63.16%，低于总体74.24%。不能用失败案例多为时间题证明时间依赖特别困难。19题另有2独立汇总、2可单条回答的介绍/邀请、1日期查询、2博客前提未证实。真实必要依赖边的题数/失败频率NA，不以49替代。

### C. 图连接与事实支持不一致

代码中的路径节点、source_id和Counter是来源投票，不是带问题语义的证明。Q16存在Jennifer→LiHua→Alice/Hailey等枚举路径，但不能把任一枚举路径当最终选块的因果路径：实际path2chunk还有末路径行为。图可以把同人物不同事件连起来，Q45同日安装与一周后回访均涉及窗帘，仍不是同事实。**尚无逐边支持标注或删除伪桥接的控制实验，因该机制失败的频率NA。** Q47也证明不必缺图边就能失败。

### D. 两阶段截断

**已确证。** 23次引用在Top-3、17次在Top-30遗漏；6题两阶段均有遗漏，不是40次损失相互独立。Q12中5月26日抱怨在GARDEN RENOVATION锚点rank7（score3，与入选同分）被Top-3删，5月28日噪声咨询在最终rank69（1.119272，cutoff5.500581）再删。后者是否是回答必需的参考尚未证实，所以此例证明叠加文档损失，而不宣称三文档必要链断裂。Q0仅第二阶段、Q45仅第一阶段，是阶段反例。每题Gold最多10块、66题Gold组合均≤原Prompt代理上限；已有17个可核见证组合也均可装入。因此总容量不是这些实例的必然障碍，但放宽30槽位、改变排序与分配仍需分离。

### E. 分数、锚点、去重、代理目标及Reader

1. `minirag/operate.py`的path2chunk（1124起）累加node_chunk_id，却在1206以末次count_dict取most_common；1339固定max_chunks=3。不能把现有方法称为“全路径证据聚合”。这是需控制的实现因素，本轮不修代码。
2. kwd2chunk（1220起）对首候选加权，某首块命中向量候选时将score乘10，score变量继续用于同一path后续项；再跨锚点累计，1377起取全局30。名次反映复合来源、顺序与重复贡献，并非独立Chunk语义相关性。Counter同分依插入顺序；Q45/53的见证均有同分落选。重复来源贡献与最终重复Chunk不同，H3最终Chunk去重，尚无证据说重复块实际占满30槽。
3. Adaptive最大Counter锚点58/66为LiHua变体，66/66获比3更大配额；配额排除Gold涉及23题，其中19题最大锚点LiHua。这是fan-out偏好证据，不证明LiHua一定无用或其独立因果效应。α=0事后诊断Recall从68.56%到80.54%（18题升、1题降），没有对应新QA成绩。
4. MMR以原生分数/max归一化后与cos冗余等权；它没有学习事实互补。λ=.9事后诊断Recall59.73%→78.07%（23题升、0题降），尺度/参数足以解释部分差距。Q13第二步选Global rank324游戏块，而面包证据rank23/26未保全。不能据此否定MMR全族。
5. Coverage优化实体新增权重/Token，非问题事实槽位；35/66题实体覆盖提高却Gold Recall下降。Q10的45-token配送通知单位增益0.13195，高于歌曲证据0.04690/0.02646；选择短而实体多的片段与回答歌曲问题错位。MMR少冗余但Gold下降为27/66题。
6. 全五方法306个题×方法×遗漏参考单元中，仅2个fixed30命中但token_cap未命中（MMR Q23、Global Q55）；其余主要为槽位/配额/目标函数。五法共同不齐19题不是19条验证链。
7. Gold齐但未correct有38方法结果/19题，其中严格incorrect22结果/11题；排除Q39计划/完成疑点为21结果/10题。Q47明确为计算/极性错误，Q49为题意误读。实体摘要可能承载事实，答案顺序与噪声也可影响读取，尚未隔离纯Reader内在能力。

上述数值来自既有full66_audit、mechanism_statistics、H3参数与逐步选择记录，本轮检查源文和台账一致性；事件替代的既有单分析者编码（25/66，保守19/66）不当作独立人类事实标签。下面细查病例不外推频率。

## 5. 完整案例：信息需求→事实→选择→断裂→回答

O/G/A/M/C分别为Original/Global/Adaptive/MMR/Coverage。表中O与G排名分别来自原始Top-3后池和扩池重算的Global池，**不是同一分数下简单取消Top-3**；空表示前级已排除。Top-3见证只展示一个锚点，完整见证在evidence_lineage.json。所有候选原文直接核对本地full_docs；保留率与任务标签沿用既有封存结果。事实“必要”限定于表述的信息槽位，不宣称文档唯一必要。

### Q0：两事件消息时间→t维护<t天气延期

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

**事实与推导。** f1：1月21日Adam告知将有楼宇维护；f2：7月1日Tirion因连续风雨宣布施工延期。把两条消息绑定各自事件，比较日期，答案Yes；不需要证明维护造成延期，也不必证明两件事是同一工程。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20260121_10:00 `doc-d368374bf62c54122423d6c289c189f3`|AdamSmith: Hi Li Hua! Just wanted to let you know that there will be some maintenance work in the building soon. Can you let me know if there are any times you'd prefer to avoid? Thanks!|2/2|留/留/留/留/留|保留|
|20260701_10:00 `doc-15427388ee5c762fabf064448f1bb719`|Tirion Fordring: As everyone can see, the storm and the rain have been going on for days! As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better!|54/45|缺/缺/留/缺/缺|kwd2chunk_top30；rank54 score1.468687；cutoff2.998796|

**断裂与替代解释。** Original保留f1，遗漏f2，比较缺一个输入。H1真实发送回执明确缺7月1日源文，回答也称找不到天气工期变更；这是强于仅doc miss的对应证据。Adaptive保留两文档且答对，其他方法缺目标而弃答/partial，方向一致。仍须区分任务Yes的猜中与完整支持；没有穷尽Entities/替代文本的逻辑蕴含。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|partial|partially_supported|50.00%|
|Global|abstain|faithful_abstention|50.00%|
|Adaptive|correct|fully_supported|100.00%|
|MMR|abstain|faithful_abstention|50.00%|
|Coverage|abstain|faithful_abstention|50.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,0)；B=(1,1)；C=(0,0)。不是与H3重新配对的重复试验。

### Q16：营养提醒时间+Jake赛中补水提醒时间→先后比较

Did Jennifer remind Li Hua about proper nutrition and hydration before Jake shared his tips for staying hydrated during the match?

**事实与推导。** f1：8月4日Jennifer强调proper nutrition与staying hydrated；f2：10月1日Jake提醒before and during the match饮水及电解质。8月4日早于10月1日，Yes。Jake赛后恢复或其他人提醒不能代替指定角色和阶段。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20260804_14:00 `doc-70015e8f1df5fb9c9f96f4fd9cb69128`|JenniferMoore: Hey Li Hua! Just wanted to remind you how crucial proper nutrition and staying hydrated are for your fitness journey. 💪💧 Here are a couple of healthy recipes to try out:|21/92|留/缺/缺/缺/缺|保留|
|20261001_18:00 `doc-574e57e545423e6edec3e4ef8ac731a2`|JakeWatson: Hey everyone! Just a reminder to always drink water before and during the match. And try to have some electrolytes too, they really help! Staying hydrated keeps your energy up on the field! ⚽️💦|—/99|缺/缺/缺/缺/缺|path2chunk_per_anchor_top3；"JASPER" rank14/score1；前三=2,2,2|

**断裂与替代解释。** Original留f1、f2在Top-3丢；Global重聚合使f1由Original rank21到92，f2 rank99，两个都未选。Original用10月23赛后恢复代替赛中建议而partial；这是事件身份错配与端点缺失共同出现，非证明两事件有因果边。H2补齐中心答对但完整支持仍否。强事件相关性重排尚可解释。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|partial|fully_supported|50.00%|
|Global|incorrect|partially_supported|0.00%|
|Adaptive|incorrect|partially_supported|0.00%|
|MMR|incorrect|partially_supported|0.00%|
|Coverage|abstain|partially_supported|0.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,0)；B=(1,0)；C=(0,0)。不是与H3重新配对的重复试验。

### Q45：确认收到窗帘消息时间+后续使用满意回访时间→差值>3天

Is the time interval more than 3 days between LiHua confirming that he has received the curtain and Adam asking LiHua if the curtain is all good?

**事实与推导。** f1：10月12日LiHua确认昨天收到窗帘；问题问confirming消息，因此取10月12日10:00，非实际收货10月11日。f2：10月19日20:00 Adam询问使用一段时间后是否all good。相差7天10小时，Yes。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20261012_10:00 `doc-6b0a34458ce4776292ce6f0c18fda15c`|AdamSmith: Hey Li Hua! Just wanna ask you if you have received the curtains!|4/4|留/留/留/留/缺|保留|
|20261019_20:00 `doc-d388d130f0e2de1135e2022977f2b46e`|AdamSmith: Hey, Li Hua! Just wondering if the curtains are still all good now that you have been using them for a while.|—/141|缺/缺/缺/缺/缺|path2chunk_per_anchor_top3；"LIHUA" rank11/score1；前三=1,1,1|

**断裂与替代解释。** f2在LiHua锚点rank11、Adam锚点rank14均score1落选；Global即便扩池仍rank141。O/A弃答，G/M把10月12日安装/喜欢图案当后续回访答No，C弃答。缺失正确回访与替代事件吻合，但不能断言只补该文档一定修复所有生成；H2 B任务正确、完整支持否。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|abstain|faithful_abstention|50.00%|
|Global|incorrect|partially_supported|50.00%|
|Adaptive|abstain|faithful_abstention|50.00%|
|MMR|incorrect|partially_supported|50.00%|
|Coverage|abstain|faithful_abstention|0.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,0)；B=(1,0)；C=(0,0)。不是与H3重新配对的重复试验。

### Q48：十二月身材话题+十二月健康饮食话题→两项汇总

Wolfgang suddenly becomes very concerned about good body shape and healthy food choices in December. What are the two conversations he had with LiHua in December that reflect this?

**事实与推导。** f1：12月2日Wolfgang羡慕LiHua身材，讨论多锻炼/一起健身；f2：12月9日讨论健康早餐，牛油果吐司、燕麦、酸奶/奶昔。问两会话，应覆盖身材与饮食两个槽位；不存在已证实的事件因果依赖。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20261202_14:00 `doc-03609855a7cc09327114ca55cb40fc91`|WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!|14/18|留/留/留/缺/缺|保留|
|20261209_19:00 `doc-a9bbbd5e7380eaf0203bad93df8a2092`|LiHua: Hey man! Having a good breakfast is really good for our health! What are some healthy breakfast options in your opinion?|103/103|缺/缺/缺/缺/缺|kwd2chunk_top30；rank103 score0.619847；cutoff1.636334|

**断裂与替代解释。** Original/Global/Adaptive留身材不留早餐；早餐Original rank103，Top-30删除。O/A用12月28日泰餐、G用12月24日姜饼代替健康早餐，均partial；M/C弃答。H2 B正确且完整支持。案例支持问题约束下的多项覆盖失效，不能证明图必要；题中suddenly是概括，不应从两文档推断心理变化因果。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|partial|partially_supported|50.00%|
|Global|partial|partially_supported|50.00%|
|Adaptive|partial|partially_supported|50.00%|
|MMR|abstain|faithful_abstention|0.00%|
|Coverage|abstain|partially_supported|0.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,0)；B=(1,1)；C=(0,0)。不是与H3重新配对的重复试验。

### Q53：新餐单建议时间+新餐单反馈时间→feedback是否早于advice

Did Li Hua provide feedback to Jennifer Moore on his new meal plan before he asked her for advice on a healthy meal plan?

**事实与推导。** f1：1月15日LiHua开始新锻炼，向Jennifer求健康餐单建议；f2：1月22日感谢new meal plan、喜欢多样性并请求增加蛋白。反馈晚于建议，故No。new meal plan指称与角色绑定是比较前提，不额外宣称两会话有显式因果边。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20260115_16:45 `doc-fdeb039ab8639d3713f318adc3a65a65`|LiHua: Hey! I'm starting a new workout routine and could use some advice on a healthy meal plan. Any tips? 😊|7/22|留/留/留/缺/缺|保留|
|20260122_15:00 `doc-46cc1ca5a18e70debd96bd63d22e3c95`|LiHua: Hey Jennifer! Just wanted to say thank you for the new meal plan! I'm loving the variety so far, but I feel like I need a bit more protein for my workouts. Could we adjust that? Also, maybe a few more snack options? Thanks!|—/236|缺/缺/缺/缺/缺|path2chunk_per_anchor_top3；"LIHUA" rank349/score1；前三=1,1,1|

**断裂与替代解释。** f2在Jennifer锚点rank63、LiHua349，同分未入Top-3；Global236。O/G/A用7月17日备餐反馈替代指定新餐单反馈，No可能碰巧一致但只partial且fully_supported。说明答案支持不等于目标事件覆盖。H2 B中心正确但附加断言支持仍不足；不能用一个No判选择成功。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|partial|fully_supported|50.00%|
|Global|partial|fully_supported|50.00%|
|Adaptive|partial|fully_supported|50.00%|
|MMR|incorrect|partially_supported|0.00%|
|Coverage|partial|partially_supported|0.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,1)；B=(1,0)；C=(0,1)。不是与H3重新配对的重复试验。

### Q36：五月范围约束→四个独立项目并集

What special offerings did Hailey have for her backery shop in the month of May?

**事实与推导。** f1：5月8日母亲节糕点/蛋糕15%折扣；f2：5月14日夏季冰淇淋和糕点推广；f3：5月27日免费烘焙课；f4：5月31日香蕉榴莲芝士蛋糕展示及试吃。第二条谈计划口味，不能改写成已正式上市的全部口味。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20260508_08:00 `doc-cd0fe4a47931a3b81bab256e32263f7b`|HaileyJohnson: Hey Li Hua! Just a quick reminder that it's Mother’s Day this weekend! I’ve got a special promotion happening. 🌸 Any plans for celebrations? 🎉|8/27|留/留/留/留/留|保留|
|20260514_14:00 `doc-e8dfb8500a58b07d29d22215887c12e6`|HaileyJohnson: Hey Li Hua! Hope you're doing well! 🍦 Just wanted to let you know we're having a special summer promotion on ice cream and pastries! What are your favorite summer dessert flavors? |—/137|缺/缺/缺/缺/缺|path2chunk_per_anchor_top3；"HAILEYJOHNSON" rank5/score2；前三=6,2,2|
|20260527_16:00 `doc-0cfee6601884d303b182786fa0ddffd4`|HaileyJohnson: Hey Li Hua! 🌟 Just wanted to let you know that this weekend, we’re hosting a free baking class at the bakery! 🎉 You can just walk in and join. Hope to see you there! 🍞🥐|7/11|留/留/缺/留/留|保留|
|20260531_20:00 `doc-e5b480d6e52ac4e6914f13429db68350`|LiHua: Hey Hailey! I saw the new banana durian cheesecake you showcased today. Can I get a try when you deliver on Monday? Sounds delicious! 😋|—/140|缺/缺/缺/缺/缺|path2chunk_per_anchor_top3；"HAILEYJOHNSON" rank14/score2；前三=6,2,2|

**断裂与替代解释。** O留f1/f3，f2/f4均在Top-3丢；Global rank137/140。五法均partial，Adaptive还漏课程。H2补齐四文档仍partial并遗漏夏季推广，是事实可见而Reader仍漏项的反例。四成员是源文可核组合，不声称五月所有offerings已穷尽；它属于汇总而非桥接多跳。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|partial|partially_supported|50.00%|
|Global|partial|partially_supported|50.00%|
|Adaptive|partial|partially_supported|25.00%|
|MMR|partial|partially_supported|50.00%|
|Coverage|partial|partially_supported|50.00%|

H2既有A/B/C（任务正确，完整支持）：A=(0,0)；B=(0,0)；C=(0,0)。不是与H3重新配对的重复试验。

### Q47：两个消息时间→175小时→与168小时比较

Is the time interval more than 7 days between Adam asking LiHua about the size of the fridge and Adam informing LiHua that the fridge will be delivered at 4pm next day?

**事实与推导。** f1：11月16日16:00 Adam问冰箱尺寸；f2：11月23日23:00发“明天16点配送”通知。问题问通知时间而非实际送达；间隔175小时=7天7小时，Yes。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20261116_16:00 `doc-a0587b1e0d46647958c4655c8295f319`|AdamSmith: Hey Li Hua! Just checking in, what size fridge are you thinking of getting? Also, when are you free to hit the electronics store together?|2/3|留/留/留/留/留|保留|
|20261123_23:00 `doc-fe00fd159c3a23eaea26416c63078842`|AdamSmith: Hey Li Hua, just a heads up that the fridge will be delivered tomorrow at 4pm. Let me know if you need anything else!|9/2|留/留/留/留/缺|保留|

**断裂与替代解释。** O/G/A/M均保留两源文，仍No或截去小时；C缺通知而忠实弃答。前四组没有目标事实缺失，属于运算/极性失败，不能用修复证据组合解释。即使日期来自不同文档也不需要存储额外KG时间边。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|incorrect|partially_supported|100.00%|
|Global|incorrect|partially_supported|100.00%|
|Adaptive|incorrect|partially_supported|100.00%|
|MMR|incorrect|partially_supported|100.00%|
|Coverage|abstain|faithful_abstention|50.00%|

本题不在H2的30题缺Gold队列，未虚构补证结果。

### Q49：午餐安排消息时间+晚餐同意会话时间→先后

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

**事实与推导。** f1：1月5日LiHua提出午餐安排；f2：9月30日LiHua与Wolfgang同意19点火锅晚餐。消息时间先后为Yes；源文午餐“day after tomorrow, the 8th”内部日期不一致，但本题比较发出安排消息的时间，不需强行修正午餐实际日期。

|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|
|---|---|---|---|---|
|20260105_11:00 `doc-5cf114eda1be7708431f8d24097bf07b`|LiHua: Hey! Just wanted to let you know that I’ve arrived in the city! 🎉 How about we grab lunch together on the day after tomorrow, the 8th? Let me know what works for you! 😊|8/8|留/留/留/留/留|保留|
|20260930_16:00 `doc-7d122b277cef3c621ef95a6652c1fe1b`|LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know!|6/6|留/留/留/留/留|保留|

**断裂与替代解释。** 五法Gold均齐仍incorrect；自行要求晚餐必须直接回应同一谈话的午餐安排，把after强化成即时/因果。关系算子解释错不等于关系证据被选择器删除。晚餐事件不唯一也需保留歧义；现有结论只据明确的跨消息时间读法。

|方法|任务判定|答案支持|Gold Recall|
|---|---|---|---:|
|Original|incorrect|partially_supported|100.00%|
|Global|incorrect|partially_supported|100.00%|
|Adaptive|incorrect|partially_supported|100.00%|
|MMR|incorrect|partially_supported|100.00%|
|Coverage|incorrect|partially_supported|100.00%|

本题不在H2的30题缺Gold队列，未虚构补证结果。

### 两个必须保留的反例与一个标签风险

Q33“What is the opportunity that makes Wolfgang and Yuriko acquaintances?”：3月19日会话本身包括LiHua介绍二人、共同Sunday jam约定，单文档可答；五法均correct/fully_supported。Gold的多文档形式不证明存在必需跨文档链。Q73蛋白调整：1月22日new meal plan与11月20日protein powder/meal balance均相关，后者被原评审接受为替代。不能靠Gold Recall独断哪条必需。Q55明确问3月1日转租金消息，但Gold还含其他月租周期，Original Recall6/7仍partial；Global目标3月1日rank24却在Token打包丢失。正确事实组合为2月27日提醒+3月1日通知，而“转账通知”不证明实际转账时间。该题展示Gold冗余、事件周期错配和打包风险同时存在。

## 6. 现有方法覆盖到哪里：真实文献核查

本轮于2026-10-18重新打开下列官方记录/原文；方法细节同时与仓库既有原文核查记录交叉核对。这是定向技术比较，不是穷尽系统综述，也没有在本地复现论文。每篇方法的本地可修复比例均未知。

|工作与原文|已覆盖的研究机制|与当前实验的技术差别及创新边界|
|---|---|---|
|[Beam Retrieval，NAACL 2024](https://aclanthology.org/2024.naacl-long.96.pdf)，§3|以已选passage条件化后续检索、保留多条部分假设，联合训练跨跳选择|互补/序列检索已被直接研究；本地H3只是静态启发式，尚未比较这种条件化选择|
|[IRCoT，ACL 2023](https://aclanthology.org/2023.acl-long.557/)|交错推理与检索|研究下一跳暴露与问题分解；不同于本地冻结宽池的最终选择，但不能声称领域只做独立Top-K|
|[G-Retriever，2024](https://arxiv.org/html/2402.07630)，§5|query奖励和PCST联合选连通子图|已是集合/结构选择；连通优化不保证精确事件或比较运算。它面向文本图QA，本地候选与预算不同|
|[KG²RAG，NAACL 2025](https://aclanthology.org/2025.naacl-long.449.pdf)，§2|KG引导扩展、关系重排与Chunk组织|不能用本地实体Coverage代替该方法；扩展与组织效果不等于同池等预算的选择效果|
|[EventRAG，ACL 2025](https://aclanthology.org/2025.acl-long.830/)|事件KG及迭代多事件推理|“引入事件/时间关系”已非新意；是否改善本地目标事件配对仍需实测|
|[Sufficient Context，官方预印本v2](https://arxiv.org/html/2411.06037v2)，§3–5|区分可回答上下文、答案归因和Reader利用，研究选择性回答|本地Gold/事实/充分性分层与其重合；它主要诊断及控制生成，并不等于已优化本地选择器|
|[PAGE-RAG：Provenance-Aware Graph Evidence Promotion，2026-08预印本](https://arxiv.org/html/2608.29753)，Method及附录A|直接研究扩展候选中的connectivity-support gap，以来源、特异性、hub/noise与路径连贯信号做固定预算证据提升|与B/C及“候选已有但最终没选对”高度重合；不能将换名Reasoning Evidence Loss当新发现。其固定单元预算不自动等于严格等Token、同候选强重排控制|

另有同名[PAGE-RAG：Evidence-Grounded Adaptive Graph Retrieval，2607.19301](https://arxiv.org/html/2607.19301)，仓库已有原文核查：它保留原文底座并做查询路由，含BM25+dense+reranking基线。与上表PAGE不能合并。该项本轮未重读全文，细节依赖既有phase2_verification记录，不把它列为本轮重新验证的方法结论。

MMR控制相似重复而非推理角色，Coverage的保证只针对定义好的覆盖特征；若特征是实体，保证不延伸到问题事实。图子图优化通常增加连接/来源组织，但边是否恰好表达问题所需关系仍取决于构图和评分。问题驱动选择及充分性研究已经明确提出这些局限；**现有研究没有给所有问题充分性保证，不等于尚无人研究。** 本地四个启发式失败不能证明这些论文失败，更不能证明尚有未占据的宽泛创新空间。

## 7. 候选科学问题与技术突破口

当前最值得验证的候选问题是：**在候选已包含目标事实、读取预算足以容纳见证的条件下，选择失败主要来自单条事实未被正确识别，还是来自已能识别的事实未按问题角色和事件身份共同保留？在控制排序尺度、配额、长度和顺序后，后者还剩多少？**

这是关于误差结构与可识别性的可证伪问题，而不是“我们要用图建模依赖”的预设。论文需要给出经核验的事件/原子事实槽位和替代充分集合，证明存在强单项重排不能解释的剩余组合缺口，再显示一个简单针对性干预能稳定修复。若独立强重排已经关闭缺口，应接受工程解释A。

潜在突破口及风险：

- 问题信息槽位与事件身份约束：区分同角色同主题不同阶段/月份的近似证据。风险是退化为时间过滤或query-aware reranking；Q16/45/53仅提供动机。
- 可审计的充分性诊断：同时记录事实覆盖、事件绑定、算子输入和最终答案支持。风险是与Sufficient Context、PAGE-RAG高度重合；贡献应是可靠标注、辨别实验或新测量发现，不能只是术语。
- 预算内保护互补见证：只有在控制强排序后仍有系统性缺口才值得研究。风险是简单调参/去冗余/增大每锚点配额即可解释。
- 来源绑定的关系选择：图可维护桥接、事件实例、来源及替代证明，利于共享推导和审计；但正确文本集合也能提供同样事实。**本地尚无不可替代的KG作用。** 若图收益仅来自扩池或更多计算，不能称图的语义推理优势。

从审稿角度，当前可写的是具体系统的证据保留诊断与补证因果价值，不足以支持“首次发现多跳联合依赖瓶颈”或“图路径语义错配是根因”。外推到一般多跳RAG至少需要另一个系统/数据集，且本地大量比较、汇总、单文档题不能代替典型桥接多跳覆盖。

## 8. 下一步只做一个最小验证实验

**优先：冻结66题候选的“槽位保留与事件身份”辨别审计，全离线，不生成新答案。**

1. 先盲于方法和答案标注问题的信息槽位与算子；再在原始会话中定位最短事实见证、时间/状态、事件身份及允许的替代。两位人工独立核对最有信息量的Q0/16/45/48/53及负对照Q33/47/49，分歧保留unknown；之后扩至其余可分析题。Q7/56/80等前提未证实题单列，不能强制成链。本报告附录提供逐题源文入口，不充当该独立标注。
2. 不重跑上游：沿用同一有效Counter池和同题预算，对照Original、Global、既有Adaptive α=0/MMR λ=.9轨迹；增加简单词项/事件日期过滤排序、去同源冗余、固定Counter同分顺序/随机同分置换。可选本地已安装的cross-encoder作为强单项重排；若没有可用权重，明确“强重排替代解释未排除”，不能把词项排序当强基线。新增对照只做本地选择，不能借Gold调参。
3. 阶段因子分离：每锚点k=3/6/不限 × 全局槽位30/放宽至同Token上限；全程独立脚本，不改原算法。一次只改变一个因子，记录与原生聚合分数是否一起变化。固定同一候选池，报告真实Token数、证据位置和选块数；追加容量与重排收益不可混写。
4. 主要指标：每题必要槽位覆盖、正确事件绑定率、完整见证组合保留率、同分扰动敏感性；Gold Recall只作副指标。区分“单项识别失败”（目标事实在强单项排序下仍低）与“组合保留失败”（目标事实可识别，但预算/配额同时保留失败）。对于可替代证据用至少一个充分组合命中，而非所有Gold齐全。
5. 用已有H2/H3回答检验方向一致性：见证完整与任务正确的交叉表；H2 B新增的是哪一槽、是否只改答题极性、是否仍有无支持附加断言。原答案不能当作新选择策略的输出；因此零调用阶段只能验证选择机制与关联，**不能估计新策略QA收益或证明补某事实的Reader因果效果**。
6. 证伪规则：若简单参数/同分顺序/强单项重排已恢复绝大多数见证，优先支持A；若控制后稳定剩余“单项可识别但正确组合未保全”，才获得B的直接证据；若只有带语义真值的路径/事件绑定能修复、且文本同池等预算对照不能，则再检验C。两端普通相加可满足的比较不算已证明的桥接依赖。若各类都少或标注分歧大，维持D。

开发复杂新模型前的继续条件：剩余组合缺口需跨多个非重复问题稳定出现，且不集中于歧义标签或单一参数。66题只适合机制筛查，不宜再多轮用其Gold选参并宣称泛化。若以后验证答案因果性，优先复用已有完全相同payload；仅对尚无法区分的少量题做匹配长度/位置的目标事实补回与主题相近placebo，属于另一步实验，未在本轮执行。

## 9. 全66题逐题账本及其判读边界

以下覆盖全部66题。每题列问题、信息需求形式、全部映射Gold的源文首条事实候选、每阶段丢失与排名见证、五法结果，并检查这些原句是否逐字存在于包括Entities前缀的最终Context。源文首句是可定位的**候选事实**，并非自动认定的必要事实；多句事实与省略指称须读完整来源卡。只有第5节八例完成针对性语义推导；其余逐题依赖标为未确定，避免用模板输出冒充Gold链。

“原句见证存在”强于文档命中，但仍不保证上下文保留了日期、状态和全部限定；“未逐字见到”不排除释义或别处替代。未核语义的题不计入原子事实损失或推理链断裂频率。不存在可靠全量标签，因此本文没有伪造一个“推理链断裂率”。

### 附录 Q0

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 具体语义分析见第5节。

- 候选事实F1，20260121_10:00，`doc-d368374bf62c54122423d6c289c189f3`：AdamSmith: Hi Li Hua! Just wanted to let you know that there will be some maintenance work in the building soon. Can you let me know if there are any times you'd prefer to avoid? Thanks!
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260701_10:00，`doc-15427388ee5c762fabf064448f1bb719`：Tirion Fordring: As everyone can see, the storm and the rain have been going on for days! As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better!
  Global最佳rank45；kwd2chunk_top30；Original最终池rank54。文档O/G/A/M/C=缺/缺/留/缺/缺；原句逐字见证=未见/未见/有/未见/未见。

五法任务/支持/Gold Recall：Original=partial/partially_supported/50%；Global=abstain/faithful_abstention/50%；Adaptive=correct/fully_supported/100%；MMR=abstain/faithful_abstention/50%；Coverage=abstain/faithful_abstention/50%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q1

Did Wolfgang ask Li Hua about watching "Star Wars: A New Hope" after he asked Li Hua about going to see "Overwatch 3"?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260121_13:00，`doc-e9d094615a7b785496e62a948ae4549c`：WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261009_17:00，`doc-0a52b00f8795104991606227d4eb1e3f`：LiHua: Hey man! Just wondering if you want to watch the classic movie Star Wars: A New Hope at my place after work today?
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=uncertain/partially_supported/100%；Global=uncertain/fully_supported/100%；Adaptive=uncertain/fully_supported/100%；MMR=uncertain/fully_supported/100%；Coverage=uncertain/fully_supported/100%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q2

Did Li Hua agree to go out for dinner after Wolfgang first asked him if he wanted to go out for dinner?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260123_17:00，`doc-435458ceb8a0830d73a6d17bfcb70143`：WolfgangSchulz: Hey! How about grabbing some dinner tonight? I know a nice place we could check out!
  Global最佳rank27；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=236。文档O/G/A/M/C=缺/留/缺/缺/缺；原句逐字见证=未见/有/未见/未见/未见。
- 候选事实F2，20260930_16:00，`doc-7d122b277cef3c621ef95a6652c1fe1b`：LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know!
  Global最佳rank15；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/50%；Global=uncertain/partially_supported/100%；Adaptive=incorrect/partially_supported/50%；MMR=incorrect/partially_supported/50%；Coverage=incorrect/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q3

Did Li Hua send a message to Jennifer thanking her for the new training schedule before he requested a change in his training schedule for Thursday?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260204_15:00，`doc-319c8d38fc67426298587e4aec0642d7`：LiHua: Hey Jennifer! Thanks for understanding my situation. So do you think we can change a training plan? That would really help me balance work and fitness better. Let me know what you think!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20260204_16:00，`doc-c5cdccd42f2c0430259d8c84e73d4f59`：LiHua: Thanks so much for the new training schedule! I’m really excited to start this routine. I feel like it’s going to be a great boost for my fitness journey! 💪🏼
  Global最佳rank117；kwd2chunk_top30；Original最终池rank49。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F3，20260211_19:00，`doc-8e12d18c662f8f655a9dad0a38c3bdc4`：LiHua: Hey Jennifer! Sorry for the last-minute change, but I have an unexpected work meeting tomorrow. Can we reschedule our training session to Friday instead? Let me know if that works for you. Thanks!
  Global最佳rank43；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=26。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/33%；Global=incorrect/partially_supported/33%；Adaptive=correct/fully_supported/33%；MMR=incorrect/partially_supported/33%；Coverage=incorrect/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(1,1)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q4

Did Li Hua ask Jennifer for advice on how to prevent muscle soreness after an intense workout session before he told her that he feels soreness in his arm muscles after the workout this week?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260206_16:00，`doc-175cbb2ef54dfcadb4da0cc26505a772`：LiHua: Hey Jennifer! I've been feeling pretty sore after our workout sessions. Do you have any tips or tricks for dealing with the muscle soreness? Thanks a bunch!
  Global最佳rank35；kwd2chunk_top30；Original最终池rank53。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F2，20260811_11:00，`doc-5036a0c9495486a5f60d6154702ea89b`：LiHua: Hey Jennifer! Got a quick question for you. What can I do to prevent muscle soreness after a tough workout? Any tips?
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F3，20261008_14:00，`doc-36af645cafcd765ef21ac5dc224fd6f8`：JenniferMoore: Hey Li Hua! Just checking in, how are those arm muscles feeling after our bench press session? Hope you're pushing through the soreness! 💪😊
  Global最佳rank86；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=251。文档O/G/A/M/C=缺/缺/留/缺/缺；原句逐字见证=未见/未见/有/未见/未见。
- 候选事实F4，20261211_11:00，`doc-88240d4209ab40a749551ba0f2322dc4`：LiHua: Hey Jennifer! I'm feeling some soreness in my arm muscles after the workout this week. Can you give me some tips to relieve the soreness?
  Global最佳rank40；kwd2chunk_top30；Original最终池rank34。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/25%；Global=incorrect/partially_supported/25%；Adaptive=partial/fully_supported/50%；MMR=abstain/faithful_abstention/25%；Coverage=abstain/faithful_abstention/25%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q5

Did Li Hua send a message to Jennifer asking for her opinion on protein supplements before he consulted her about his daily protein powder consumption?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260214_16:00，`doc-99779d9c370d6d05fcb66ac95fd6e6ee`：LiHua: Hey Jennifer! Quick question for you. What's your opinion on the best type of protein supplement that could help me with my fitness goals? Thanks!
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261120_20:00，`doc-fc83a671f82565e889d3aee41938b8e5`：LiHua: Hey Jennifer! Quick question about my protein powder intake. How much should I be consuming daily to really support my fitness goals?
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=incorrect/partially_supported/100%；Adaptive=correct/fully_supported/100%；MMR=incorrect/partially_supported/100%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q6

Did Yuriko ask Li Hua for help with her studio's homepage before she booked a seat at the "Central Perk" cafe?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260223_15:00，`doc-e92f03813e03e2fa384824e155beb6af`：YurikoYamamoto: Hey Li Hua! 😊 It was great meeting you at the freelancer gathering today! I was wondering if you could help me with improving the homepage of my speech therapy studio. I’d really appreciate your expertise!
  Global最佳rank17；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260225_15:00，`doc-38cf925beddfe6480a0d498c5503ba58`：YurikoYamamoto: Hey Li Hua! 😊 Just wanted to let you know I booked a seat at "Central Perk" café for tomorrow at 3pm. Looking forward to our chat about my studio's homepage! See you then! 
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=abstain/partially_supported/50%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q7

Did Li Hua discuss his progress with the fitness plan before he shared a blog post about his recent fitness achievements?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260305_17:00，`doc-ceab5f615b34a5321444e70c365c294a`：JenniferMoore: Hey Li Hua! Just checking in to see if you've noticed any improvements in your fitness level lately. Are you feeling good about the current workout plan? 💪😊
  Global最佳rank74；原始保留。文档O/G/A/M/C=留/缺/留/缺/缺；原句逐字见证=有/未见/有/未见/未见。
- 候选事实F2，20260325_19:00，`doc-cf944ad3212ae840246d071571e81134`：JenniferMoore: Hey Li Hua! 😊 I just wanted to check in on how you've been feeling about your progress this month. I’m really impressed with your commitment! 
  Global最佳rank467；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=396。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F3，20260610_16:00，`doc-2b5e47a5fba2cd22642bf873309f5472`：LiHua: Hey Jennifer! Just checking in on my fitness journey. I've been feeling good about the workouts, but I really want to focus on improving my endurance. Any tips you can share? Thanks!
  Global最佳rank428；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=331。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F4，20260630_18:00，`doc-40e3f4f5c49bfceedc285ffdb617e373`：LiHua: Hey Jennifer! I've been wanting to add some flexibility and balance work to my routine. I think it would be very helpful for my overall fitness goal. What do you have in mind?
  Global最佳rank88；kwd2chunk_top30；Original最终池rank32。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F5，20260708_14:00，`doc-e2441ad07d0e1bb75cdf7776933f5ecb`：JenniferMoore: Hey everyone! Just a quick reminder to check in with me about your fitness progress. I’d love to hear how you're all doing and offer some personalized advice! Let’s keep pushing forward together! 💪😊
  Global最佳rank84；原始保留。文档O/G/A/M/C=留/缺/留/缺/缺；原句逐字见证=有/未见/有/未见/未见。
- 候选事实F6，20260817_12:15，`doc-a1f58e16cb00fb159516b72ece5e4d9d`：LiHua: I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!
  Global最佳rank83；原始保留。文档O/G/A/M/C=留/缺/留/缺/缺；原句逐字见证=有/未见/有/未见/未见。
- 候选事实F7，20261022_22:00，`doc-a89ea36ebe3b3e069442db64021037e6`：JenniferMoore: Hey Li Hua! 🎉 Just wanted to say congrats on pushing your limits with the planks this week! 💪 You're making amazing progress! Keep it up! 💥
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F8，20261202_14:00，`doc-03609855a7cc09327114ca55cb40fc91`：WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!
  Global最佳rank12；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=uncertain/partially_supported/62%；Global=uncertain/partially_supported/25%；Adaptive=uncertain/partially_supported/62%；MMR=uncertain/partially_supported/25%；Coverage=uncertain/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q8

Did Li Hua send a message to Jennifer asking if he can turn the Thursday class to Friday after he requested a change in his training schedule for Thursday?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260211_19:00，`doc-8e12d18c662f8f655a9dad0a38c3bdc4`：LiHua: Hey Jennifer! Sorry for the last-minute change, but I have an unexpected work meeting tomorrow. Can we reschedule our training session to Friday instead? Let me know if that works for you. Thanks!
  Global最佳rank23；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=26。文档O/G/A/M/C=缺/留/缺/缺/缺；原句逐字见证=未见/有/未见/未见/未见。
- 候选事实F2，20260309_12:00，`doc-eff9f65e9b457052b40f3ec2eea27d3e`：LiHua: Hey Jennifer! Hope you’re doing well! Quick question, is it possible to switch my class from Thursday to Friday this week? Let me know! Thanks!
  Global最佳rank9；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。

五法任务/支持/Gold Recall：Original=partial/fully_supported/50%；Global=partial/fully_supported/100%；Adaptive=incorrect/partially_supported/0%；MMR=partial/fully_supported/50%；Coverage=partial/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(1,1)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q9

Did Li Hua ask Yuriko to play music together before Wolfgang proposed to pause playing musical instruments?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260318_15:10，`doc-ea255d16ab80f05102d8be94e8583962`：LiHua: Hey Yuriko! 😊 I was wondering if you'd like to join Wolfgang and me for some music jam sessions every Sunday night? We have a lot of fun playing together, and I think you'd fit right in with your bass skills! Let me know what you think! 🎶
  Global最佳rank9；原始保留。文档O/G/A/M/C=留/留/留/缺/留；原句逐字见证=有/有/有/未见/有。
- 候选事实F2，20260416_21:00，`doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`：WolfgangSchulz: Hey guys, how about we take a break from jamming this week? Could use some time to recharge! 
  Global最佳rank49；kwd2chunk_top30；Original最终池rank126。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/50%；Global=correct/fully_supported/50%；Adaptive=correct/fully_supported/50%；MMR=incorrect/partially_supported/0%；Coverage=abstain/faithful_abstention/50%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(1,1)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q10

Did Wolfgang Schulz recommend the band learns "Viva la Vida" by Coldplay after he and Li Hua discussed what song to play this Sunday?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260318_15:30，`doc-05c707482f5605d443905fc92175f094`：LiHua: Hey! What do you think about playing "Wonderwall" this Sunday? I feel like it would be a fun jam! 🎸
  Global最佳rank31；原始保留。文档O/G/A/M/C=留/缺/留/缺/缺；原句逐字见证=有/未见/有/未见/未见。
- 候选事实F2，20260625_19:00，`doc-ff4ec3e9c95b2b62feba5f227f0716cf`：WolfgangSchulz: Hey guys! I just heard a song, "Viva la Vida" by Coldplay. It's super popular and the crowd usually loves it! Would be awesome to add to our set! 🎶
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=incorrect/partially_supported/50%；Adaptive=incorrect/partially_supported/100%；MMR=incorrect/partially_supported/50%；Coverage=incorrect/partially_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q11

Did Wolfgang's promotion announcement occur before he invited Li Hua for dinner on 20260430?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260428_18:30，`doc-f3b43a150212bd9271962e77e34c1b80`：WolfgangSchulz: Hey! 🎉 I just got promoted! Want to celebrate with dinner the day after tomorrow? How about 6 PM?
  Global最佳rank22；kwd2chunk_top30；Original最终池rank31。文档O/G/A/M/C=缺/留/缺/缺/缺；原句逐字见证=未见/有/未见/未见/未见。
- 候选事实F2，20260930_16:00，`doc-7d122b277cef3c621ef95a6652c1fe1b`：LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/50%；Global=correct/partially_supported/100%；Adaptive=correct/partially_supported/50%；MMR=correct/partially_supported/50%；Coverage=abstain/faithful_abstention/50%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q12

Did Turalyon announce the construction updates and feedback from residents after Illidan Stormrage complained about the construction noise?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260526_15:40，`doc-711eaf7450247d3c79851e82ee2e9c64`：IllidanStormrage: Hey everyone, I totally get the frustration with the noise. It really makes it hard to relax or focus on anything else. Hopefully, the admin can do something to help out!
  Global最佳rank19；path2chunk_per_anchor_top3；见证锚点"TURALYON"，候选rank=21。文档O/G/A/M/C=缺/留/缺/留/缺；原句逐字见证=未见/有/未见/有/未见。
- 候选事实F2，20260527_10:00，`doc-ab39590d11605e18bfeedc7879abc9d4`：Turalyon: Hey everyone! So, I know noise is a concern for many. I'm planning to stick to our schedule and limit noisy activities from 2-3 pm. Do you guys think we should put up some temporary barriers or maybe use quieter tools during that timeframe? Would love to hear your thoughts!
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F3，20260528_15:00，`doc-28842742b9cb2cd38b1cb7a8f8e427da`：LiHua: Hey Yuriko! Do you have any tips for dealing with all the noise from the garden project? It’s been really hard to focus on work lately.
  Global最佳rank109；kwd2chunk_top30；Original最终池rank69。文档O/G/A/M/C=缺/缺/缺/缺/留；原句逐字见证=未见/未见/未见/未见/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/33%；Global=correct/partially_supported/67%；Adaptive=incorrect/partially_supported/33%；MMR=incorrect/partially_supported/67%；Coverage=incorrect/partially_supported/33%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q13

Did Hailey announce the new line of high-protein breads before inviting Li Hua to the special bakery event?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260611_12:45，`doc-607443eed6532890ed1a51a3187b4b0b`：HaileyJohnson: Hey Li Hua! Just wanted to let you know we're launching a new line of high-protein breads! Perfect for fitness lovers like you. Can't wait for you to try them! 🥖💪
  Global最佳rank23；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260622_13:30，`doc-6de8fdcc8cd327841b7fec4fb8fb3a3b`：HaileyJohnson: Hey Li Hua! 😊 Just wanted to invite you to a special event at the bakery this Saturday! We're launching a new line of healthy bread options, and I’d love for you to check it out. It'll be a fun tasting session! Let me know if you can make it! 🍞❤️
  Global最佳rank26；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=incorrect/partially_supported/0%；Coverage=partial/fully_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q14

Did Chae tell Li Hua that taking a warm shower before sleeping can improve the sleep quality before sharing the neuroscience article with her?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260711_11:00，`doc-f8638bb9efc7f3106efbdd65b9563a04`：ChaeSong-hwa: Hey LiHua, check out this new research article by a group of American scientists on how to fall asleep faster at night!
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260926_10:30，`doc-d882cab8df6109d8939b102eb89c6350`：ChaeSong-hwa: Hey Li Hua! Do you know that taking a warm shower before sleeping can improve the sleep quality? It’s amazing how much it helps! A nice warm shower really can really make a difference. 🌙🛁
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=uncertain/fully_supported/100%；Global=correct/partially_supported/100%；Adaptive=partial/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=correct/fully_supported/100%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q15

Did Li Hua ask Jennifer Moore for book recommendations on fitness nutrition before she announced the special guest speaker at the gym?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260713_19:30，`doc-aba566e5c403bf0661e795772db28c24`：JenniferMoore: Hey everyone! Just a heads up about the special guest speaker we have coming in soon! Can't wait for the nutritionist to share some great insights on how diet can really impact our fitness goals. 💪🥗 Who's excited?
  Global最佳rank61；kwd2chunk_top30；Original最终池rank43。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F2，20260817_12:15，`doc-a1f58e16cb00fb159516b72ece5e4d9d`：LiHua: I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!
  Global最佳rank21；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F3，20260831_19:00，`doc-87e2bcab29e2da2461f5f2dee31dc028`：LiHua: Hey Jennifer! I'm looking to deepen my understanding of fitness nutrition. Do you have any book or resource recommendations? Thanks!
  Global最佳rank12；原始保留。文档O/G/A/M/C=留/留/缺/留/留；原句逐字见证=有/有/未见/有/有。

五法任务/支持/Gold Recall：Original=abstain/partially_supported/67%；Global=abstain/partially_supported/67%；Adaptive=incorrect/partially_supported/33%；MMR=abstain/faithful_abstention/33%；Coverage=abstain/faithful_abstention/33%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q16

Did Jennifer remind Li Hua about proper nutrition and hydration before Jake shared his tips for staying hydrated during the match?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 具体语义分析见第5节。

- 候选事实F1，20260804_14:00，`doc-70015e8f1df5fb9c9f96f4fd9cb69128`：JenniferMoore: Hey Li Hua! Just wanted to remind you how crucial proper nutrition and staying hydrated are for your fitness journey. 💪💧 Here are a couple of healthy recipes to try out:
  Global最佳rank92；原始保留。文档O/G/A/M/C=留/缺/缺/缺/缺；原句逐字见证=有/未见/未见/未见/未见。
- 候选事实F2，20261001_18:00，`doc-574e57e545423e6edec3e4ef8ac731a2`：JakeWatson: Hey everyone! Just a reminder to always drink water before and during the match. And try to have some electrolytes too, they really help! Staying hydrated keeps your energy up on the field! ⚽️💦
  Global最佳rank99；path2chunk_per_anchor_top3；见证锚点"JASPER"，候选rank=14。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=partial/fully_supported/50%；Global=incorrect/partially_supported/0%；Adaptive=incorrect/partially_supported/0%；MMR=incorrect/partially_supported/0%；Coverage=abstain/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(0,0)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q17

Did the group members talk about their favorite characters in the TV series Game of Thrones after Emily started a vote on the most hateable character?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260902_16:00，`doc-1239ed7d61ddc14a4256e1b32eab212c`：EmilyBurnett: Hey everyone! 🎉 Got a fun question: Who do you think is the most hateable character in Game of Thrones? Vote away! 🗳️
  Global最佳rank17；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20260915_12:00，`doc-d5bb97e89eb2f964e0d1ececa62c78a8`：EmilyBurnett: Hey guys! I'm thinking to myself today that Tyrion Lannister is such a standout character! His wit and intelligence really make him shine in every scene. Plus, his journey is just so engaging. What do you all think?
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q18

Question: Did Jennifer remind Li Hua to consume enough protein after the workout before she shared tips with the group members on common mistakes to avoid after an intense workout?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260919_10:00，`doc-747a5907fe2aebe3764cacaa5fc7f673`：JenniferMoore: Hey Li Hua! Just a quick reminder to make sure you're getting enough protein after our workouts. It's super important for keeping that body in shape! 💪🏽🥗
  Global最佳rank70；kwd2chunk_top30；Original最终池rank50。文档O/G/A/M/C=缺/缺/缺/缺/留；原句逐字见证=未见/未见/未见/未见/有。
- 候选事实F2，20261101_11:00，`doc-0af1e37905ca304c193ec01b594ccf0f`：JenniferMoore: Hey everyone! I just wanna offer some tips on the common mistakes to avoid after an intense workout. After a tough workout, it's super important to cool down properly. Stretching helps prevent soreness and keeps your muscles flexible. Also, don’t skip your post-workout nutrition! Refueling with a mix of protein and carbs is key. Keep hydrating too! Let’s crush those fitness goals together! 💪✨
  Global最佳rank113；path2chunk_per_anchor_top3；见证锚点"JENNIFERMOORE"，候选rank=49,54。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=abstain/faithful_abstention/0%；Global=abstain/faithful_abstention/0%；Adaptive=abstain/faithful_abstention/0%；MMR=incorrect/partially_supported/0%；Coverage=incorrect/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q19

Did Li Hua ask Thane about his opinion on The Last of Us before he asked about Sekiro: Shadows Die Twice?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261001_20:00，`doc-5f03d28c56281f372c9de3557782b56f`：LiHua: Hey Thane! What do you think about Sekiro: Shadows Die Twice? I've been thinking about getting it. Is it worth it?
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261228_14:00，`doc-86ac2e5fccbaeed4fe898cff3097e651`：LiHua: Hey Thane! What do you think about The Last of Us? I'm thinking of picking it up. Would love to hear your thoughts!
  Global最佳rank15；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=9。文档O/G/A/M/C=缺/留/缺/留/缺；原句逐字见证=未见/有/未见/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/50%；Global=correct/partially_supported/100%；Adaptive=incorrect/partially_supported/50%；MMR=correct/fully_supported/100%；Coverage=abstain/faithful_abstention/0%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q20

Did Jake Watson and Li Hua discuss the classic matches between FC Barcelona and FC Bayern Munich before the group members discussed the classic matches between FC Barcelona and Real Madrid?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261005_10:05，`doc-9bd2bb56ec9afeda556777544e64e854`：LiHua: Hey Jake! I just watched several classic matches between Barca and Bayern! I just want to say that there are so many classic matches between them in the UCL history! They are really good opponents of each other!
  Global最佳rank17；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20261026_16:00，`doc-84616543940bf6641fe820e3ffef0be7`：LiHua: Hey guys! I'm recently watching some classic games between Barcelona and Real Madrid! I must say, they are the best football opponents of all time!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=incorrect/partially_supported/50%；Coverage=incorrect/partially_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q21

Did the group members debate about the best football manager in the Premier League history after they debated if Pep Guardiola is the greatest soccer manager in football history?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261006_10:00，`doc-46682f329e566cd9b62a73da6b6d1400`：LiHua: Hey guys! I'm super curious about your pick of the best football manager of all time! My pick is Pep Guardiola!
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261110_10:00，`doc-cf01e1d0bac9ba5f8c7afbd3170b1057`：LiHua: Hey all! I wanna ask you guys a really hard question: Who do you think is the best football manager in the Premier League history?
  Global最佳rank8；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/partially_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q22

Did the discussion about Jaime Lannister's character occur after the discussion about Cersei Lannister's character?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261010_10:10，`doc-64ababfae9b62c3ff29c0fbe39f64f39`：EmilyBurnett: Hey guys! I was reviewing Cersei's journey in Game of Thrones this afternoon. I just can't help saying that it is so fascinating! From a love-struck girl to this power-hungry queen, it's wild how her character just keeps evolving. She definitely has some deep layers, don't you think?
  Global最佳rank7；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261026_20:00，`doc-3b7c4bc6825332ade3088582548eb78b`：EmilyBurnett: Hey guys! I just wanna say, don't you guys think Jaime's journey is really something? From the arrogant knight to someone who actually shows vulnerability and depth. I loved how they managed to humanize him over time. What do you all think pushed him to change so much?
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=uncertain/partially_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=abstain/faithful_abstention/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q23

Did Wolfgang ask Li Hua if she wants to have pizza for dinner after work today before he wondered if she wanted to have Sichuan hot pot for dinner tonight?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260930_16:00，`doc-7d122b277cef3c621ef95a6652c1fe1b`：LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261015_15:00，`doc-bd6705ccbc3eda00248b53fa9c6d98ba`：WolfgangSchulz: Hey man! Wanna grab some pizza for dinner after work? 🍕
  Global最佳rank21；原始保留。文档O/G/A/M/C=留/留/留/缺/留；原句逐字见证=有/有/有/未见/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=incorrect/partially_supported/50%；Coverage=correct/fully_supported/100%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q24

Did Jennifer challenge Li Hua to do 60 pull-ups in a training session after she challenged him to do 100 pushups?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261104_18:00，`doc-4deabeffb13ff808bb5e8614c4e33f48`：JenniferMoore: Hey Li Hua! Hope you’re having a great day! Just wanted to get you pumped up for next week – let's aim for 100 pushups in our session! 💪 Are you ready for the challenge?
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261129_19:00，`doc-b42a3036db31479963d16d056932c936`：JenniferMoore: Hey Li Hua! Are you ready for this week's challenge? How about 60 pull-ups in a row? I know you can crush it! 💥💪 Let's aim high!
  Global最佳rank9；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=correct/fully_supported/100%；Coverage=abstain/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q25

Did Jake share common knowledge about offside in soccer with Li Hua before he passed practical techniques to Li Hua on how to avoid offside for a forward?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261105_15:00，`doc-8671b816b38a894ba9c10310f3dc72c3`：JakeWatson: Hey Li Hua! I remember you are kind of confused about the rules of offsides last time. So let me explain it to you.
  Global最佳rank12；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20261130_11:30，`doc-d9cc2f08b2373e53675da6a0a33e7d2d`：JakeWatson: Hey Li Hua! I wanna pass you some advice to avoid offside as a forward on the field. So, to avoid being offside, always try to time your runs. Look at the defenders and make sure to start your sprint just as the ball is played. Staying level with the second-to-last defender is key. Also, keep an eye on your teammates' positioning. Practice makes perfect! Keep it up! ⚽💪
  Global最佳rank7；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/50%；MMR=correct/fully_supported/100%；Coverage=abstain/faithful_abstention/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q26

Did Wolfgang arrive in Hong Kong after he informed Li Hua about his upcoming trip?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261219_19:00，`doc-989a9cd82960c30cb67bbd002f723d3c`：WolfgangSchulz: Hey! Just a heads up, I'm off to Hong Kong for a couple of days next week. Anything you want me to grab while I'm there?
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261223_23:00，`doc-76cb8e85a78ff9062a4bb2db54fa84df`：WolfgangSchulz: Just touched down in Hong Kong! 😍 The city is incredible, so vibrant and full of life. Can’t wait to explore!
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=abstain/partially_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q27

What time does Li Hua watch the movie "Overwatch 3"?

需求分解：定位唯一目标事件→提取日期；是否真正需要跨文档跳转未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260121_13:00，`doc-e9d094615a7b785496e62a948ae4549c`：WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260122_17:00，`doc-c0dfabe7db11e6ecb50c618397b51807`：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬
  Global最佳rank16；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/partially_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q28

Who does Li Hua go to watch the movie "Overwatch 3" with?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260121_13:00，`doc-e9d094615a7b785496e62a948ae4549c`：WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260122_17:00，`doc-c0dfabe7db11e6ecb50c618397b51807`：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬
  Global最佳rank404；原始保留。文档O/G/A/M/C=留/缺/缺/缺/缺；原句逐字见证=有/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/fully_supported/50%；Adaptive=correct/fully_supported/50%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q29

Has Wolfgang ever been to Hong Kong?

需求分解：核对所问事件与状态→判断存在性；未见不等于未发生，充分性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261219_19:00，`doc-989a9cd82960c30cb67bbd002f723d3c`：WolfgangSchulz: Hey! Just a heads up, I'm off to Hong Kong for a couple of days next week. Anything you want me to grab while I'm there?
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261220_20:00，`doc-582304a45287737ab706258c4ef60f93`：WolfgangSchulz: Hey! I’ve been looking into some techniques for taking stunning photos. Got any tips? I’m heading to Hong Kong soon and want to capture some beautiful shots! 😊📸
  Global最佳rank5；path2chunk_per_anchor_top3；见证锚点"WOLFGANGSCHULZ"，候选rank=77。文档O/G/A/M/C=缺/留/缺/留/缺；原句逐字见证=未见/有/未见/有/未见。
- 候选事实F3，20261221_12:00，`doc-a49466a5eb6486cb7fdf68382c442f81`：WolfgangSchulz: Hey everyone! Just a heads-up, I won't be able to make it to practice this week. I have a business trip to Hong Kong. Catch you all next time!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F4，20261228_10:00，`doc-b5c5c3a19f410f40de17032cabc6524f`：WolfgangSchulz: Hey! Do you have some time after work today? I want to share some awesome pics I took in Hong Kong! 😊
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/partially_supported/75%；Global=correct/partially_supported/100%；Adaptive=correct/partially_supported/75%；MMR=correct/partially_supported/100%；Coverage=correct/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(1,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q30

Who knows about Wolfgang going to Hong Kong?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261219_19:00，`doc-989a9cd82960c30cb67bbd002f723d3c`：WolfgangSchulz: Hey! Just a heads up, I'm off to Hong Kong for a couple of days next week. Anything you want me to grab while I'm there?
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261220_20:00，`doc-582304a45287737ab706258c4ef60f93`：WolfgangSchulz: Hey! I’ve been looking into some techniques for taking stunning photos. Got any tips? I’m heading to Hong Kong soon and want to capture some beautiful shots! 😊📸
  Global最佳rank5；path2chunk_per_anchor_top3；见证锚点"WOLFGANGSCHULZ"，候选rank=77。文档O/G/A/M/C=缺/留/缺/留/缺；原句逐字见证=未见/有/未见/有/未见。
- 候选事实F3，20261221_12:00，`doc-a49466a5eb6486cb7fdf68382c442f81`：WolfgangSchulz: Hey everyone! Just a heads-up, I won't be able to make it to practice this week. I have a business trip to Hong Kong. Catch you all next time!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F4，20261228_10:00，`doc-b5c5c3a19f410f40de17032cabc6524f`：WolfgangSchulz: Hey! Do you have some time after work today? I want to share some awesome pics I took in Hong Kong! 😊
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/75%；Global=correct/partially_supported/100%；Adaptive=correct/partially_supported/75%；MMR=correct/partially_supported/100%；Coverage=partial/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(1,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q31

Who wished Li Hua a happy Lunar New Year?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260119_09:30，`doc-560d03ab221f01f91b2abe00a9cbead5`：WolfgangSchulz: Happy Lunar New Year! 🎉 Hope you have a fantastic celebration and lots of yummy food! Let’s catch up soon!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20260119_11:30，`doc-51ddada5e9fc999997a8e64a2ca18f35`：AdamSmith: Wishing you a very happy Lunar New Year! Hope you have a great time celebrating! 🎉🥳
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F3，20260119_14:30，`doc-7ab54d5307cafaad3081b5bea08943c8`：JenniferMoore: Hey Li Hua! 🎉 Happy Lunar New Year! May this year bring you lots of joy and success. Keep up the fantastic work with your fitness goals—you're doing great! Let's stay committed and crush those resolutions together! 💪✨
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=partial/partially_supported/67%；MMR=correct/partially_supported/100%；Coverage=partial/fully_supported/33%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q32

Who introduced the bread delivery service and recommend Alice for the delivery?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260318_15:00，`doc-d5c8e2166283b15416bd49784ccb8427`：LiHua: Hey Hailey! Your bread and milk are seriously amazing! 😋 Do you think you could send me some bread twice a week, like Mondays at 8am and Fridays at 8am? That would be awesome!
  Global最佳rank29；原始保留。文档O/G/A/M/C=留/留/留/缺/留；原句逐字见证=有/有/有/未见/有。
- 候选事实F2，20260329_13:00，`doc-7caeaad985c94ff88810184741a0a0d5`：HaileyJohnson: Hey! Just wanted to share some exciting news! 🎉 I've hired a new clerk, Alice, to help with our doorstep delivery service for milk and bread. She's super friendly and will be taking care of your orders every Monday and Friday at 8am. Hope you're as excited as I am! 😊🥖🥛
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/partially_supported/100%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/100%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q33

What is the opportunity that makes Wolfgang and Yuriko acquaitances?

需求分解：定位介绍/共同活动→绑定两位参与者→说明相识机会；是否需多文档未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260318_15:10，`doc-ea255d16ab80f05102d8be94e8583962`：LiHua: Hey Yuriko! 😊 I was wondering if you'd like to join Wolfgang and me for some music jam sessions every Sunday night? We have a lot of fun playing together, and I think you'd fit right in with your bass skills! Let me know what you think! 🎶
  Global最佳rank150；kwd2chunk_top30；Original最终池rank169。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F2，20260319_16:00，`doc-f3281427475f6d47792b7a67f82bebb6`：LiHua: Hey guys! Just wanted to introduce you both since I think you'll hit it off! Yuriko, this is Wolfgang, my best buddy. Wolfgang, meet Yuriko, an amazing speech therapist with her own studio. I'm sure you both will have a pleasant time! 🎉😊
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/50%；Global=correct/fully_supported/50%；Adaptive=correct/fully_supported/50%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/0%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(1,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q34

What was the content of the first-ever delivery from Hailey to LiHua and what was LiHua's opinion about it?

需求分解：识别首次事件→读取属性与反馈→绑定同一次事件；首次性与绑定未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260317_08:00，`doc-805ca6f481801215c5633883aa173572`：HaileyJohnson: Just wanted to let you know that I left a fresh sourdough loaf at your doorstep! 🥖 Also, as a little thank you for being a new customer, I've included a bottle of milk too! Enjoy! 🥛✨
  Global最佳rank27；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260318_15:00，`doc-d5c8e2166283b15416bd49784ccb8427`：LiHua: Hey Hailey! Your bread and milk are seriously amazing! 😋 Do you think you could send me some bread twice a week, like Mondays at 8am and Fridays at 8am? That would be awesome!
  Global最佳rank20；原始保留。文档O/G/A/M/C=留/留/留/缺/留；原句逐字见证=有/有/有/未见/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/partially_supported/100%；MMR=incorrect/partially_supported/0%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q35

What opportunity did LiHua create for Chae to meet Wolfgang and Yuriko?

需求分解：定位介绍/共同活动→绑定两位参与者→说明相识机会；是否需多文档未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260425_21:00，`doc-17565139d2283c6bc2f601f39787f782`：LiHua: Hey guys! Quick question, can I bring a friend to our jam session tomorrow night? 🎸
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20260425_23:30，`doc-32f7a8908a42bb38c411b72bdc0204b3`：LiHua: Hey everyone! 😊 I'm really glad we could all connect here. Chae, Wolfgang and Yuriko are amazing! I hope we can all enjoy some good conversations and maybe plan some fun get-togethers. What do you all think?
  Global最佳rank86；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=87。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/50%；Global=correct/fully_supported/50%；Adaptive=correct/fully_supported/50%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/0%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(1,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q36

What special offerings did Hailey have for her backery shop in the month of May?

需求分解：按人物/月份/主题定位不同信息项→去重并汇总；穷尽性与跨项依赖未确定。 具体语义分析见第5节。

- 候选事实F1，20260508_08:00，`doc-cd0fe4a47931a3b81bab256e32263f7b`：HaileyJohnson: Hey Li Hua! Just a quick reminder that it's Mother’s Day this weekend! I’ve got a special promotion happening. 🌸 Any plans for celebrations? 🎉
  Global最佳rank27；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260514_14:00，`doc-e8dfb8500a58b07d29d22215887c12e6`：HaileyJohnson: Hey Li Hua! Hope you're doing well! 🍦 Just wanted to let you know we're having a special summer promotion on ice cream and pastries! What are your favorite summer dessert flavors? 
  Global最佳rank137；path2chunk_per_anchor_top3；见证锚点"HAILEYJOHNSON"，候选rank=5。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F3，20260527_16:00，`doc-0cfee6601884d303b182786fa0ddffd4`：HaileyJohnson: Hey Li Hua! 🌟 Just wanted to let you know that this weekend, we’re hosting a free baking class at the bakery! 🎉 You can just walk in and join. Hope to see you there! 🍞🥐
  Global最佳rank11；原始保留。文档O/G/A/M/C=留/留/缺/留/留；原句逐字见证=有/有/未见/有/有。
- 候选事实F4，20260531_20:00，`doc-e5b480d6e52ac4e6914f13429db68350`：LiHua: Hey Hailey! I saw the new banana durian cheesecake you showcased today. Can I get a try when you deliver on Monday? Sounds delicious! 😋
  Global最佳rank140；path2chunk_per_anchor_top3；见证锚点"HAILEYJOHNSON"，候选rank=14。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=partial/partially_supported/50%；Global=partial/partially_supported/50%；Adaptive=partial/partially_supported/25%；MMR=partial/partially_supported/50%；Coverage=partial/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q37

What feedbacks does Hailey ask from LiHua in July?

需求分解：按人物/月份/主题定位不同信息项→去重并汇总；穷尽性与跨项依赖未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260710_08:30，`doc-35957db49cce504b4fa013c5cbc401a7`：HaileyJohnson: Hey Li Hua! Just checking in to see how you liked the bread delivery this week. Any feedback? And if you have any special requests for next time, let me know! 😊🍞
  Global最佳rank18；path2chunk_per_anchor_top3；见证锚点"HAILEY JOHNSON"，候选rank=9。文档O/G/A/M/C=缺/留/缺/缺/缺；原句逐字见证=未见/有/未见/未见/未见。
- 候选事实F2，20260712_16:00，`doc-c3b8eea5dc13042d47dd58f6cf64c979`：HaileyJohnson: Hey Li Hua! Just wanted to hear your thoughts on the new artisanal donuts I’ve been working on. Have you had a chance to try them? 😊
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=partial/fully_supported/50%；Global=correct/fully_supported/100%；Adaptive=partial/fully_supported/50%；MMR=partial/fully_supported/50%；Coverage=incorrect/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q38

How long does it take in total from LiHua planning on getting the air-conditioner to the air-conditioner been installed?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260716_10:00，`doc-9621e81dd33152d8a9d918fa3a1e7d61`：LiHua: Hey Adam! I was just wondering if it is possible to add an air-conditioner in the basement? It's getting pretty warm now that summer's here!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20260812_11:00，`doc-4bf97bc8b1dafde91a75bff864228302`：AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?
  Global最佳rank15；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/partially_supported/100%；Adaptive=incorrect/partially_supported/50%；MMR=correct/fully_supported/100%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q39

Did it take more than 3 weeks from LiHua planning on getting the air-conditioner to the air-conditioner been actually installed?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260716_10:00，`doc-9621e81dd33152d8a9d918fa3a1e7d61`：LiHua: Hey Adam! I was just wondering if it is possible to add an air-conditioner in the basement? It's getting pretty warm now that summer's here!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20260812_11:00，`doc-4bf97bc8b1dafde91a75bff864228302`：AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?
  Global最佳rank16；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=incorrect/partially_supported/100%；Adaptive=incorrect/partially_supported/50%；MMR=correct/partially_supported/100%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q40

Did it take more than a week from Adam asking LiHua about the ideal installation date to Adam reminding LiHua about the contractor team installing air-conditioner at 18:00?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260803_13:00，`doc-f5bce4921115337bfe354c432a7f400b`：AdamSmith: Hey Li Hua, I'm so happy to tell you that I have nailed with the contractor about the details of the air-conditioner! The only thing to go now is the installation!
  Global最佳rank20；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260812_11:00，`doc-4bf97bc8b1dafde91a75bff864228302`：AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?
  Global最佳rank12；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=incorrect/partially_supported/50%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q41

Who does LiHua want to invite to the photo exhibition and who goes with him (during August)?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260801_19:00，`doc-753746ca5775a2ac691250801153b6f1`：LiHua: Hey! There's a cool photography exhibition in town next week. Wanna check it out together? I think it'll be a great time! 📸✨
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260805_16:00，`doc-f47d4d9064343ec0d19c83b327f3a94f`：LiHua: Hey man! Just a quick reminder that we are going to the photography exhibition at 19:00 tonight!
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/partially_supported/100%；Adaptive=correct/partially_supported/100%；MMR=correct/fully_supported/100%；Coverage=correct/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q42

Is the time interval between LiHua asking JakeWatson to help him with dribbling skills and Li Hua asking the group about classic must-watch UCL matches more than 2 days (restrict your search within August)?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260819_10:00，`doc-90e33af7c4f8c0f904298abd6b0d7e4f`：LiHua: Hey Jake! It's really nice to meet you! I just love the enthusiathm you have for soccer!
  Global最佳rank21；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260821_15:00，`doc-2882421f6dff8198900173c891b4e698`：LiHua: Hey everyone! Quick question, which UCL match do you think is a classic must-watch? Would love to get some recommendations! 
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=incorrect/partially_supported/50%；Coverage=abstain/partially_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q43

Is the time interval more than 3 days between LiHua asking Adam to help him install a curtain on the basement window and Adam asking LiHua to measure the size of the window?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260921_16:00，`doc-cac66d48bd38add0b88b9b8ec10aa122`：LiHua: Hey Adam, hope you're doing well! Can you help me out with installing a curtain on the basement window? I think it would really boost the privacy down there. Thanks!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260928_10:00，`doc-64b8cd393d05bcd850ab5207b3a08d52`：AdamSmith: Hey Li Hua, could you please measure the size of the window in the basement for me? I want to get some curtains made. Thanks!
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=correct/fully_supported/100%；Coverage=incorrect/partially_supported/100%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q44

Is the time interval more than 7 days between Adam asking LiHua to measure the size of the window and Adam informing Li Hua that he has booked the curtain of the right size?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260928_10:00，`doc-64b8cd393d05bcd850ab5207b3a08d52`：AdamSmith: Hey Li Hua, could you please measure the size of the window in the basement for me? I want to get some curtains made. Thanks!
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261007_12:00，`doc-3d1ee1e32db670189a9c3934b94c8538`：AdamSmith: Hey Li Hua! Just wanted to let you know that I’ve booked the curtain in the right size. It should arrive by the end of the weekend! 😊
  Global最佳rank13；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=abstain/partially_supported/50%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q45

Is the time interval more than 3 days between LiHua confirming that he has received the curtain and Adam asking LiHua if the curtain is all good?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 具体语义分析见第5节。

- 候选事实F1，20261012_10:00，`doc-6b0a34458ce4776292ce6f0c18fda15c`：AdamSmith: Hey Li Hua! Just wanna ask you if you have received the curtains!
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20261019_20:00，`doc-d388d130f0e2de1135e2022977f2b46e`：AdamSmith: Hey, Li Hua! Just wondering if the curtains are still all good now that you have been using them for a while.
  Global最佳rank141；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=11。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=abstain/faithful_abstention/50%；Global=incorrect/partially_supported/50%；Adaptive=abstain/faithful_abstention/50%；MMR=incorrect/partially_supported/50%；Coverage=abstain/faithful_abstention/0%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(0,0)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q46

Is the time interval more than 3 days between LiHua first asking Adam if he can buy a small fridge for the basement and Adam asking LiHua about the size of the fridge?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20261110_11:00，`doc-8a41e4be792d6d648bb1773f231e87a7`：LiHua: Hey Adam! Just wanted to ask if it would be okay for me to get a small fridge for the basement. There's still a lot of space down there and it would be super handy for us when we jam. What do you think?
  Global最佳rank19；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20261116_16:00，`doc-a0587b1e0d46647958c4655c8295f319`：AdamSmith: Hey Li Hua! Just checking in, what size fridge are you thinking of getting? Also, when are you free to hit the electronics store together?
  Global最佳rank8；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=abstain/faithful_abstention/50%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q47

Is the time interval more than 7 days between Adam asking LiHua about the size of the fridge and Adam informing LiHua that the fridge will be delivered at 4pm next day?

需求分解：识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。 具体语义分析见第5节。

- 候选事实F1，20261116_16:00，`doc-a0587b1e0d46647958c4655c8295f319`：AdamSmith: Hey Li Hua! Just checking in, what size fridge are you thinking of getting? Also, when are you free to hit the electronics store together?
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20261123_23:00，`doc-fe00fd159c3a23eaea26416c63078842`：AdamSmith: Hey Li Hua, just a heads up that the fridge will be delivered tomorrow at 4pm. Let me know if you need anything else!
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=incorrect/partially_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=incorrect/partially_supported/100%；Coverage=abstain/faithful_abstention/50%。
H2：未入30题补证队列。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q48

Wolfgang suddenly becomes very concerned about good body shape and healthy food choices in December. What are the two conversations he had with LiHua in December that reflect this?

需求分解：按人物/月份/主题定位不同信息项→去重并汇总；穷尽性与跨项依赖未确定。 具体语义分析见第5节。

- 候选事实F1，20261202_14:00，`doc-03609855a7cc09327114ca55cb40fc91`：WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!
  Global最佳rank18；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20261209_19:00，`doc-a9bbbd5e7380eaf0203bad93df8a2092`：LiHua: Hey man! Having a good breakfast is really good for our health! What are some healthy breakfast options in your opinion?
  Global最佳rank103；kwd2chunk_top30；Original最终池rank103。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=partial/partially_supported/50%；Global=partial/partially_supported/50%；Adaptive=partial/partially_supported/50%；MMR=abstain/faithful_abstention/0%；Coverage=abstain/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q49

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 具体语义分析见第5节。

- 候选事实F1，20260105_11:00，`doc-5cf114eda1be7708431f8d24097bf07b`：LiHua: Hey! Just wanted to let you know that I’ve arrived in the city! 🎉 How about we grab lunch together on the day after tomorrow, the 8th? Let me know what works for you! 😊
  Global最佳rank8；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260930_16:00，`doc-7d122b277cef3c621ef95a6652c1fe1b`：LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know!
  Global最佳rank6；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/100%；Global=incorrect/partially_supported/100%；Adaptive=incorrect/partially_supported/100%；MMR=incorrect/partially_supported/100%；Coverage=incorrect/partially_supported/100%。
H2：未入30题补证队列。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q50

Did Li Hua ask Wolfgang Schulz for a recommendation on a gym or fitness center before asking Jennifer Moore for book recommendations on fitness nutrition?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260111_08:00，`doc-eb1b2128606f39607cb4d1e6ede509f7`：LiHua: Hey! Do you know any good gyms or fitness centers around here? I'm looking to stay active! 🏋️‍♂️
  Global最佳rank141；kwd2chunk_top30；Original最终池rank40。文档O/G/A/M/C=缺/缺/缺/缺/留；原句逐字见证=未见/未见/未见/未见/有。
- 候选事实F2，20260831_19:00，`doc-87e2bcab29e2da2461f5f2dee31dc028`：LiHua: Hey Jennifer! I'm looking to deepen my understanding of fitness nutrition. Do you have any book or resource recommendations? Thanks!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/50%；Global=incorrect/partially_supported/50%；Adaptive=incorrect/partially_supported/50%；MMR=incorrect/partially_supported/50%；Coverage=correct/fully_supported/100%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q51

Did Li Hua ask Wolfgang Schulz if he wants to go to the gym together before Jennifer reminded Li Hua to participate in the gym's membership feedback activity?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260112_10:00，`doc-5a74e23a5f3ca6ce1392e99ba6bfeadf`：LiHua: Hey! Wanna hit the gym together at 2pm today? I'm thinking of signing up for a membership. Let me know!
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260605_11:00，`doc-103d6df5519f8613f50c024bf33e8f79`：JenniferMoore: Hey Li Hua! Just a quick reminder about the gym's membership feedback activity. Make sure to participate next time you're in! Oh, and you can grab your water cup at the front desk. 😊
  Global最佳rank28；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=abstain/partially_supported/50%；Coverage=abstain/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q52

Did Li Hua send a message to Wolfgang Schulz saying that he has prepared all the delicious food for tonight's Chinese Lunar New Year before Wolfgang sent a message to Li Hua wishing him a happy Lunar New Year?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260113_11:00，`doc-df99ac99b82585348fb223532ab7617c`：LiHua: Hey! 😊 So, I'm thinking of celebrating Chinese Lunar New Year at my place on Jan 18th. Wanna come over and join the fun? It'll be great to catch up and enjoy some good food together! 🥳🎉
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20260118_12:00，`doc-44f883a281a9cf0c007532cb144ef331`：LiHua: Hey! Can’t wait for tonight! I’ve got some awesome dishes cooking up. You’re gonna love it! 🎉🥢 What time do you think you’ll be able to come over?
  Global最佳rank228；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=266。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F3，20260119_09:30，`doc-560d03ab221f01f91b2abe00a9cbead5`：WolfgangSchulz: Happy Lunar New Year! 🎉 Hope you have a fantastic celebration and lots of yummy food! Let’s catch up soon!
  Global最佳rank19；原始保留。文档O/G/A/M/C=留/留/缺/缺/缺；原句逐字见证=有/有/未见/未见/未见。
- 候选事实F4，20260119_11:30，`doc-51ddada5e9fc999997a8e64a2ca18f35`：AdamSmith: Wishing you a very happy Lunar New Year! Hope you have a great time celebrating! 🎉🥳
  Global最佳rank11；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F5，20260119_14:30，`doc-7ab54d5307cafaad3081b5bea08943c8`：JenniferMoore: Hey Li Hua! 🎉 Happy Lunar New Year! May this year bring you lots of joy and success. Keep up the fantastic work with your fitness goals—you're doing great! Let's stay committed and crush those resolutions together! 💪✨
  Global最佳rank21；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/80%；Global=incorrect/partially_supported/80%；Adaptive=incorrect/partially_supported/40%；MMR=abstain/partially_supported/60%；Coverage=incorrect/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q53

Did Li Hua provide feedback to Jennifer Moore on his new meal plan before he asked her for advice on a healthy meal plan?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 具体语义分析见第5节。

- 候选事实F1，20260115_16:45，`doc-fdeb039ab8639d3713f318adc3a65a65`：LiHua: Hey! I'm starting a new workout routine and could use some advice on a healthy meal plan. Any tips? 😊
  Global最佳rank22；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F2，20260122_15:00，`doc-46cc1ca5a18e70debd96bd63d22e3c95`：LiHua: Hey Jennifer! Just wanted to say thank you for the new meal plan! I'm loving the variety so far, but I feel like I need a bit more protein for my workouts. Could we adjust that? Also, maybe a few more snack options? Thanks!
  Global最佳rank236；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=349。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=partial/fully_supported/50%；Global=partial/fully_supported/50%；Adaptive=partial/fully_supported/50%；MMR=incorrect/partially_supported/0%；Coverage=partial/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(0,1)。
断裂判定：见第5节；不据文档命中直接判定。

### 附录 Q54

Did Li Hua's complaint about the customer who modifies their requirements occur before Wolfgang comforted him?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260123_17:30，`doc-7bb221c674c137a0629c901788b7da4e`：LiHua: Ugh, it's so frustrating! Just when I think I've nailed down a client's requirements, they change everything! It's like a never-ending cycle. 😩
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。
- 候选事实F2，20260131_14:00，`doc-9775e4a123380b468ae4d84177ec0d0f`：LiHua: Ugh, that client from last week is driving me crazy! 🙄 They keep changing their requirements like every couple of days. It’s so frustrating trying to keep up with their whims! Can’t they just stick to something for once?
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/100%；Global=uncertain/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=uncertain/fully_supported/100%；Coverage=abstain/faithful_abstention/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q55

Did Adam Smith send Li Hua a reminder about the upcoming rent due date before Li Hua sent a message about having already transferred the rent on 20260301?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260127_20:30，`doc-a972c2b4c8d981104c9e538ee98c912e`：AdamSmith: Hey Li Hua, just a friendly reminder that the rent is due soon. If you need to discuss any payment options or have any questions, feel free to reach out!
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/缺/缺/缺；原句逐字见证=有/有/未见/未见/未见。
- 候选事实F2，20260227_18:30，`doc-dc2c200ebe90d0ee39e0e09a787265d8`：AdamSmith: Hi Li Hua, just a quick reminder that the rent is due soon. Let me know if you need anything!
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F3，20260301_10:00，`doc-5194b916174034e608f68234ed7b5625`：LiHua: Hey Adam, just wanted to let you know that I've already transferred the rent through bank transfer. Thanks!
  Global最佳rank24；path2chunk_per_anchor_top3；见证锚点"ADAMSMITH"，候选rank=59。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F4，20260330_18:00，`doc-11f7713d2f099c989452a38b997d7e23`：AdamSmith: Hey Li Hua, just a quick reminder that rent is due soon. Let me know if you need any details!
  Global最佳rank9；原始保留。文档O/G/A/M/C=留/留/缺/缺/留；原句逐字见证=有/有/未见/未见/有。
- 候选事实F5，20260331_17:00，`doc-021a00ff6d2f2c4004d2088af1afa08d`：LiHua: Hey Adam, just wanted to let you know that I've already transferred this month's rent through the bank. Thanks!
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/缺/留；原句逐字见证=有/有/有/未见/有。
- 候选事实F6，20260429_17:00，`doc-f2e9e4e568be2f0520570cb81fa38306`：AdamSmith: Hey Li Hua, just a quick reminder that the rent is due soon! Let me know if you need anything.
  Global最佳rank6；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。
- 候选事实F7，20260429_18:00，`doc-aa2155e742f578d5f2cdcdf281ed1bc4`：LiHua: Hey Adam! Just wanted to let you know that I've transferred the rent via bank transfer. Let me know if you need anything else!
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=partial/partially_supported/86%；Global=incorrect/partially_supported/86%；Adaptive=incorrect/partially_supported/57%；MMR=partial/partially_supported/29%；Coverage=partial/fully_supported/57%。
H2 B/C任务正确、完整支持：B=(1,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q56

Did Li Hua share a blog post about his recent fitness achievements after Jennifer sent him a motivational message?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260520_18:00，`doc-dc34ff168c09b41e9f9bbaa3a7a6511a`：JenniferMoore: Hey Li Hua! 💪 Just wanted to remind you to get hyped for our session tomorrow! Let's crush those goals together! You've been doing amazing, and I know you're ready to push even harder! Let’s make it count! 🏋️‍♀️✨
  Global最佳rank236；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=326。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F2，20260606_09:00，`doc-3add96a7ccc4bf1f16ffb559f77387bc`：JenniferMoore: Hey everyone! 🌟 Let's crush this weekend with an awesome workout! Finish strong! 💪 
  Global最佳rank94；kwd2chunk_top30；Original最终池rank67。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F3，20260817_12:15，`doc-a1f58e16cb00fb159516b72ece5e4d9d`：LiHua: I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!
  Global最佳rank77；原始保留。文档O/G/A/M/C=留/缺/留/缺/缺；原句逐字见证=有/未见/有/未见/未见。
- 候选事实F4，20261022_22:00，`doc-a89ea36ebe3b3e069442db64021037e6`：JenniferMoore: Hey Li Hua! 🎉 Just wanted to say congrats on pushing your limits with the planks this week! 💪 You're making amazing progress! Keep it up! 💥
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F5，20261202_14:00，`doc-03609855a7cc09327114ca55cb40fc91`：WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!
  Global最佳rank154；kwd2chunk_top30；Original最终池rank64。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=uncertain/partially_supported/40%；Global=uncertain/partially_supported/20%；Adaptive=uncertain/partially_supported/40%；MMR=uncertain/faithful_abstention/20%；Coverage=uncertain/faithful_abstention/20%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q57

Did Li Hua send a follow-up message to Jennifer before she asked him about his latest sleeping schedule?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260205_13:00，`doc-d6b5dbe03e72daad0767ed7be0301123`：LiHua: Hey Jennifer! Just checking in to see if you have any extra exercises I can do at home to complement my training schedule. Would love to maximize my progress! Thanks! 😊
  Global最佳rank102；kwd2chunk_top30；Original最终池rank36。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。
- 候选事实F2，20260725_10:00，`doc-ce41d98adf3c54f0f00e22f66f634505`：JenniferMoore: Hey Li Hua! How's your sleep been lately? We might need to tweak our training intensity a bit depending on how you're feeling. Let me know!
  Global最佳rank24；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/50%；Global=incorrect/partially_supported/50%；Adaptive=incorrect/partially_supported/50%；MMR=abstain/faithful_abstention/0%；Coverage=incorrect/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(0,0)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q58

Did Li Hua ask Adam Smith about placing potted plants in the basement before he asked about decorating the basement?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260219_20:00，`doc-0f99edc5392dcdd9b42b22a3d0b67e52`：LiHua: Hey Adam! Hope you’re doing well. I was wondering if I could add some decorations to the basement, like some sound-insulating pads. What do you think?
  Global最佳rank11；kwd2chunk_top30；Original最终池rank124。文档O/G/A/M/C=缺/留/留/留/缺；原句逐字见证=未见/有/有/有/未见。
- 候选事实F2，20261214_14:00，`doc-c27c89d15b15ea4baa1d9290e8af0ebb`：LiHua: Hey Adam! Quick question, can I buy and put some potted plants in the basement? Just wanna add a little flair to the space. 🪴
  Global最佳rank2；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。

五法任务/支持/Gold Recall：Original=correct/fully_supported/50%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/100%；Coverage=abstain/partially_supported/50%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(1,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q59

Did Li Hua ask Wolfgang for advice on renovating the basement before he invited Adam Smith to check the progress of the basement renovation?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260219_20:10，`doc-18d68d3f4a131f331c59909224ac0a2a`：LiHua: Hey man! Check out this basement I found. What do you think about turning it into a guitar practice spot? Any ideas for how to make it cool? 🎸
  Global最佳rank18；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=33。文档O/G/A/M/C=缺/留/缺/留/缺；原句逐字见证=未见/有/未见/有/未见。
- 候选事实F2，20260223_17:00，`doc-00e3c7e70a1beba5036b975051db79c5`：LiHua: Hey Adam! Hope you’re doing well. I was wondering if you could join me around 7 PM to check out the progress of the basement renovation. Would love to hear your thoughts on it! Let me know if that works for you!
  Global最佳rank6；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F3，20260707_16:00，`doc-7f00847a71b28c094811ab5ddc34281e`：LiHua: Hey Adam, hope you're doing well! I just wanted to check if there were any issues in the basement after those rainstorms. I want to make sure everything's okay down there. Thanks!
  Global最佳rank27；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=incorrect/partially_supported/67%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/67%；MMR=correct/partially_supported/100%；Coverage=incorrect/partially_supported/33%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q60

Did Li Hua tell Wolfgang about making a new friend before Yuriko reminded the group members to meet for the music festival?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260302_18:00，`doc-35f1918cb3ff0c1faf2149b9d9f67acc`：WolfgangSchulz: Hey! Got an extra ticket for a concert on March 7th at 6 PM. Wanna join me? Would be awesome to catch up and enjoy some live music!
  Global最佳rank14；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260318_14:27，`doc-392ba4a5e9684bf5ecfb26dd88303d08`：LiHua: Hey! So, I recently made a new friend, Yuriko. She's really cool! 🎸 
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/缺/留/留；原句逐字见证=有/有/未见/有/有。
- 候选事实F3，20261212_12:00，`doc-8f190cae08f918e9a0d738bfd72f355c`：YurikoYamamoto: Hey everyone! Just a reminder that we’re meeting at the basement tonight at 6pm to head to the music festival together! Can’t wait! 😊🎶
  Global最佳rank8；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=correct/fully_supported/67%；MMR=correct/fully_supported/100%；Coverage=abstain/partially_supported/67%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q61

Did Yuriko tell Li Hua about booking a seat at the "Central Perk" cafe before Li Hua sent her a message to confirm the details of their next meeting?

需求分解：识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260225_15:00，`doc-38cf925beddfe6480a0d498c5503ba58`：YurikoYamamoto: Hey Li Hua! 😊 Just wanted to let you know I booked a seat at "Central Perk" café for tomorrow at 3pm. Looking forward to our chat about my studio's homepage! See you then! 
  Global最佳rank4；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20260303_09:30，`doc-65774e8846a7a9ff2e40f24fd1085ade`：LiHua: Hey! Just wanted to confirm if we’re still good for our meeting on March 6th at 2:00 PM to discuss the homepage updates. Let me know!
  Global最佳rank10；原始保留。文档O/G/A/M/C=留/留/缺/缺/留；原句逐字见证=有/有/未见/未见/有。

五法任务/支持/Gold Recall：Original=partial/partially_supported/100%；Global=correct/fully_supported/100%；Adaptive=incorrect/partially_supported/0%；MMR=partial/partially_supported/50%；Coverage=incorrect/partially_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q73

When does Li Hua ask Jennifer Moore about adjusting the protein in her meal plan?

需求分解：定位唯一目标事件→提取日期；是否真正需要跨文档跳转未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260122_15:00，`doc-46cc1ca5a18e70debd96bd63d22e3c95`：LiHua: Hey Jennifer! Just wanted to say thank you for the new meal plan! I'm loving the variety so far, but I feel like I need a bit more protein for my workouts. Could we adjust that? Also, maybe a few more snack options? Thanks!
  Global最佳rank245；path2chunk_per_anchor_top3；见证锚点"LIHUA"，候选rank=349。文档O/G/A/M/C=缺/缺/缺/缺/缺；原句逐字见证=未见/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=correct/fully_supported/0%；Global=correct/fully_supported/0%；Adaptive=correct/fully_supported/0%；MMR=correct/fully_supported/0%；Coverage=incorrect/partially_supported/0%。
H2 B/C任务正确、完整支持：B=(1,1)；C=(0,0)。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q74

What time does Li Hua watch the movie "Overwatch 3"?

需求分解：定位唯一目标事件→提取日期；是否真正需要跨文档跳转未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260121_13:00，`doc-e9d094615a7b785496e62a948ae4549c`：WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260122_17:00，`doc-c0dfabe7db11e6ecb50c618397b51807`：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬
  Global最佳rank19；原始保留。文档O/G/A/M/C=留/留/留/缺/缺；原句逐字见证=有/有/有/未见/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/partially_supported/100%；Adaptive=correct/fully_supported/100%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q75

Who does Li Hua go to watch the movie "Overwatch 3" with?

需求分解：定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260121_13:00，`doc-e9d094615a7b785496e62a948ae4549c`：WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
  Global最佳rank3；原始保留。文档O/G/A/M/C=留/留/留/留/留；原句逐字见证=有/有/有/有/有。
- 候选事实F2，20260122_17:00，`doc-c0dfabe7db11e6ecb50c618397b51807`：WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬
  Global最佳rank404；原始保留。文档O/G/A/M/C=留/缺/缺/缺/缺；原句逐字见证=有/未见/未见/未见/未见。

五法任务/支持/Gold Recall：Original=correct/partially_supported/100%；Global=correct/fully_supported/50%；Adaptive=correct/fully_supported/50%；MMR=correct/fully_supported/50%；Coverage=correct/fully_supported/50%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

### 附录 Q80

Li Hua has a difficult client. When did he solve that client's project?

需求分解：定位唯一目标事件→提取日期；是否真正需要跨文档跳转未确定。 依赖关系/最小充分组合：未确定。

- 候选事实F1，20260123_17:30，`doc-7bb221c674c137a0629c901788b7da4e`：LiHua: Ugh, it's so frustrating! Just when I think I've nailed down a client's requirements, they change everything! It's like a never-ending cycle. 😩
  Global最佳rank5；原始保留。文档O/G/A/M/C=留/留/缺/留/缺；原句逐字见证=有/有/未见/有/未见。
- 候选事实F2，20260209_21:00，`doc-9cd0cc26b127d22c977e6922293ba80c`：LiHua: Hey! 🎉 I finally secured that difficult client! Feels like a big win! By the way, do you have some time to hit the slopes? 🏂☃️
  Global最佳rank1；原始保留。文档O/G/A/M/C=留/留/留/留/缺；原句逐字见证=有/有/有/有/未见。

五法任务/支持/Gold Recall：Original=uncertain/fully_supported/100%；Global=uncertain/faithful_abstention/100%；Adaptive=uncertain/faithful_abstention/50%；MMR=uncertain/partially_supported/100%；Coverage=uncertain/partially_supported/0%。
H2：未入30题补证队列。
断裂判定：未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。

## 10. 来源、复现与报告限度

- H1：`experiments/h1_evidence_retention/REPORT.md`、`evidence_lineage.json`、`per_query.json`、`rankings.json`、`actual_sent.json`；原始发送阶段H1仅6题有回执验证，其余不能冒称provider内部可见性已确认。
- H2：`experiments/h2_gold_restore/REPORT.md`、`runs/v1/per_query_results.json`、`contexts.json`及已保存响应。
- H3：`experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md`、`runs/v1/inputs/*.json`、`selections.json`、`per_query_results.json`；答案及判定在`experiments/h3_answer_validation/runs/v1/per_query_answers.json`。
- 原始证据：`LiHua-World-bge-m3/kv_store_full_docs.json`、`kv_store_text_chunks.json`；路径源追踪在`experiments/motivation_audit/traces/clean/*.json.gz`，本轮结论不将枚举路径计作支持真值。
- 既有审计：`full66_audit.json`、`question_evidence_cards.json`、`seven_case_audit.json`、`mechanism_statistics.json`、`LITERATURE_COMPARISON.md`及`phase2_verification/`。它们是分析产物，本文新增对完整原文、H1台账、选块与原句可见性的核对，不把旧解释自动升级为独立验证。
- 代码核对：`minirag/operate.py`的path2chunk/kwd2chunk/mini context；`experiments/h3_selectors/select.py`的MMR与Coverage目标及预算；原算法保持原样。

复现本报告新增确定性核对：在仓库根目录运行 `D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/build_reasoning_loss_analysis.py`。输出本报告与`reasoning_evidence_loss_checks.json`，不导入生成器、不读取密钥、不发网络请求。校验涵盖66题、162引用、所有映射源文与原文库一致、Original文档保留与H1一致，以及候选首句在五法Context中的逐字可见性；它**不验证自然语言必要性或充分性**。

最终裁定仍为 **D**。A已有实现层证据，B值得用上述离线实验检验，C尚需路径语义真值。最有价值的下一步是把“少了一份参考文档”收敛为“哪个可核验信息槽缺失、是否有替代、简单排序是否已能修复”，再决定是否需要新的组合选择方法。
