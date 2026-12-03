# 多跳推理证据丢失的可恢复性与机制排除实验

## Material Passport

日期：2026-10-18；状态：VERIFIED_OFFLINE_SELECTION_EXPERIMENT。数据：MiniRAG + LiHua-World 的66题/64种不同问题文本、162个题内Gold文档引用。所有选择先封存，再载入Gold评价。新增远端LLM/embedding/答案调用0次；执行本地TinyBERT相关性前向评分；原算法、索引、旧H1–H3回答与标签均未修改。

这是基于已知H1–H3结果的探索性辨别实验，不是独立预注册测试；本轮网格在新运行前固定，完整保留所有配置，不用逐题Gold最优配置作为可部署方法。Gold完整指每份映射文档至少保留一个Chunk，不代表必要原子事实或推理链充分。

## 1. 实际结果与明确判断

原始基线Gold宏Recall77.17%，Gold齐全36/66；30题不齐。新实验运行57种配置，共3762份题×配置选择，其中同题固定原始预算的结果单独比较。

- **主实验单一固定配置的最好描述性结果**：TinyBERT, anchor=all_common_pool, global=30, original，Gold宏Recall **91.00%**，齐全 **53/66（80.30%）**；恢复原30题中的24题，同时使原36题中的7题变不齐。这是事后描述性最好，不是通过held-out验证选定的参数。
- **再限制30 Chunk时的单一最好配置**：TinyBERT, anchor=all_common_pool, global=30, original，宏Recall91.00%，完整53/66，恢复24/30，退化7/36。它与允许50槽但仍受B约束的结果分开。
- **只改变原生参数的固定预算可恢复包络**：12/30（40.00%）。不同题允许由不同配置恢复，仅说明可恢复性，不是一套统一策略的成绩。
- **加入不含Gold的独立相关性排序后，固定预算可恢复包络**：25/30（83.33%）；其中13题是已测试原生网格均不齐、但BM25或TinyBERT对照可齐。
- **所有固定预算配置仍不齐**：5/30；放宽预算也遍历后仍不齐3/30。不同预算成绩不作为等预算优势。
- **Oracle最小替换**：66/66题找到达到文档遗漏数下界的可行构造；30题缺失组的最小替换分布见第5节。Oracle用了Gold，只诊断原预算是否足够。

**科研判断：目前没有证据证明必须引入证据组合模型。** 参数可恢复、查询相关性信号可恢复、以及未恢复残差分别列报。有限独立排序器失败不能证明独立排序这一类方法无法解决；理论上Top-K没有逻辑充分性保证，也不意味着本数据已经证实组合模型具有必要优势。应优先修正或替换当前评分/配置并核查事件指称，之后才考虑组合建模。

事后简单排除实验另外发现：仅对问题明示月份作优先排列，即可在同B、同30槽补齐Q36。该TinyBERT变体宏Recall91.76%、完整54/66；主实验+补充的固定预算恢复包络为26/30（86.67%），剩余Q7/Q9/Q12/Q56。其中Q7/Q56的博客前提未证实，Q9已有有效替代证据，Q12含冗余Gold，逐题边界见第6节。此规则是看到残差后设置的，不将其效果当作独立验证。

## 2. 实验控制与执行细节

1. 复用H3的每题有效Counter、原始候选分组及Chunk文本，不重新搜索邻居。AST抽取原生`scorednode2chunk`和`kwd2chunk`，只把返回值改成完整Counter排名以观测分数；保持首项加权、乘10的score传播、Counter同分顺序等原行为。每锚点k=3与不限制两种排名，**66/66逐项分数及顺序均与旧Original/Global吻合**。path2chunk的上游末Counter行为保持不变，因此本轮并未检验改用全路径累计Counter的修复。
2. 参数：每锚点k∈{1,3,5,10,不限}，全局k∈{15,30,50}。一因子表分别固定另一参数为3或30；另保存完整5×3交互矩阵。预算为同题原始完整Prompt上限B、2B、及不设Token上限；后两者仅是离线容量情景，未确认provider窗口可用性。
3. 排序：相同完整有效候选池、相同30 Chunk上限、相同同题预算。OriginalPadded保留原始池顺序，并把被Top-3挡住的其余共同候选按Global顺序追加到末尾，前30精确等于Original；Global使用不限每锚点后的原生累计分。两者不是仅对同一组分数取消截断：扩池会重算来源贡献。BM25与TinyBERT均对完整共同池逐项独立评分，不读Gold、参考答案或旧生成答案。
4. BM25采用k1=1.5、b=.75，CamelCase分词后小写英文词和连续数字，不做停词或词干处理；使用完整Chunk，包含原文Time字段。TinyBERT为本地`cross-encoder/ms-marco-TinyBERT-L-2-v2`，4,386,049参数，CPU运行，batch32，总长512 wordpiece，后段可能截断。它是可用的小模型对照，**不是强重排器的上界**；未运行缓存中更大的bge-reranker-v2-m3，不能声称排除了强cross-encoder。
5. 按排名逐项装入完整Chunk，遇到超预算项跳过并继续扫描，直到槽位满或候选耗尽。每次可行性与最终Prompt均用既有o200k缓存对完整模板、Entities、Sources CSV、问题精确重计数。不同方法固定的是上限，不是严格相同长度或位置；不截取Chunk、不填充凑长。计数是代理token，不能冒称provider计费token。
6. 所有排序/选块写入`selections.json`并记录SHA256之后才载入Gold。离线Gold评价与Oracle修复另运行；模型评分缓存绑定输入及权重哈希。保护源文件运行前后哈希一致。每个变体没有新QA答案，本报告只报告证据保留与可恢复性，未声称答题准确率提高。

本地相关性评分覆盖30,454个题×候选对；总运行时间702.7秒。逐题被512长度上限截断的候选共10,692对，占35.11%。同一问题的候选Chunk数与排名文本完整记录，不把截断后的模型输入当作全文语义验证。

## 3. 参数敏感性：单独控制与交互

### 3.1 只改每锚点Top-K，固定全局30

|配置|预算|宏Recall|微Recall|完整题/66|恢复原30|退化原36|平均Chunk|平均Prompt|超原预算题|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Native, anchor=1, global=30|original|70.89%|68.52%|30 (45.45%)|2|8|28.32|13812|0|
|Native, anchor=1, global=30|double|70.89%|68.52%|30 (45.45%)|2|8|30.00|15294|39|
|Native, anchor=1, global=30|uncapped|70.89%|68.52%|30 (45.45%)|2|8|30.00|15294|39|
|Native, anchor=3, global=30|original|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=30|double|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=30|uncapped|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=5, global=30|original|78.81%|76.54%|39 (59.09%)|5|2|29.53|13532|0|
|Native, anchor=5, global=30|double|79.41%|78.40%|40 (60.61%)|6|2|30.00|14017|27|
|Native, anchor=5, global=30|uncapped|79.41%|78.40%|40 (60.61%)|6|2|30.00|14017|27|
|Native, anchor=10, global=30|original|77.55%|75.31%|40 (60.61%)|6|2|29.29|13500|0|
|Native, anchor=10, global=30|double|77.77%|75.93%|41 (62.12%)|7|2|30.00|13948|25|
|Native, anchor=10, global=30|uncapped|77.77%|75.93%|41 (62.12%)|7|2|30.00|13948|25|
|Native, anchor=all, global=30|original|79.58%|76.54%|42 (63.64%)|9|3|29.14|13259|0|
|Native, anchor=all, global=30|double|79.80%|77.16%|43 (65.15%)|10|3|30.00|14122|26|
|Native, anchor=all, global=30|uncapped|79.80%|77.16%|43 (65.15%)|10|3|30.00|14122|26|

### 3.2 只改全局Top-K，固定每锚点3

|配置|预算|宏Recall|微Recall|完整题/66|恢复原30|退化原36|平均Chunk|平均Prompt|超原预算题|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Native, anchor=3, global=15|original|66.89%|65.43%|27 (40.91%)|0|9|15.00|6771|0|
|Native, anchor=3, global=15|double|66.89%|65.43%|27 (40.91%)|0|9|15.00|6771|0|
|Native, anchor=3, global=15|uncapped|66.89%|65.43%|27 (40.91%)|0|9|15.00|6771|0|
|Native, anchor=3, global=30|original|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=30|double|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=30|uncapped|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=50|original|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Native, anchor=3, global=50|double|81.32%|80.25%|40 (60.61%)|4|0|49.20|25516|66|
|Native, anchor=3, global=50|uncapped|82.08%|80.86%|40 (60.61%)|4|0|50.00|26280|66|

增加锚点k不必单调增加Gold：累计评分、首项位置以及竞争池一起改变。增加全局k在无Token上限时保留原排名前缀，Gold应单调不降；固定预算下新增槽位可能装不下。因此，单因子变化、交互与预算解除分开解释。

### 3.3 完整交互矩阵

预算 `original`，单元格为宏Recall / 完整题数。

|每锚点k|全局15|全局30|全局50|
|---|---:|---:|---:|
|1|67.04% / 28|70.89% / 30|71.40% / 30|
|3|66.89% / 27|77.17% / 36|77.17% / 36|
|5|65.34% / 28|78.81% / 39|79.95% / 40|
|10|62.44% / 26|77.55% / 40|79.95% / 42|
|all|59.15% / 23|79.58% / 42|80.34% / 43|

预算 `double`，单元格为宏Recall / 完整题数。

|每锚点k|全局15|全局30|全局50|
|---|---:|---:|---:|
|1|67.04% / 28|70.89% / 30|72.00% / 30|
|3|66.89% / 27|77.17% / 36|81.32% / 40|
|5|65.34% / 28|79.41% / 40|84.44% / 45|
|10|62.44% / 26|77.77% / 41|85.71% / 46|
|all|59.15% / 23|79.80% / 43|82.58% / 45|

预算 `uncapped`，单元格为宏Recall / 完整题数。

|每锚点k|全局15|全局30|全局50|
|---|---:|---:|---:|
|1|67.04% / 28|70.89% / 30|73.14% / 31|
|3|66.89% / 27|77.17% / 36|82.08% / 40|
|5|65.34% / 28|79.41% / 40|84.44% / 45|
|10|62.44% / 26|77.77% / 41|85.71% / 46|
|all|59.15% / 23|79.80% / 43|83.33% / 46|

## 4. 排序信号：严格区分固定预算与放宽预算

|配置|预算|宏Recall|微Recall|完整题/66|恢复原30|退化原36|平均Chunk|平均Prompt|超原预算题|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|OriginalPadded, anchor=all_common_pool, global=30|original|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|OriginalPadded, anchor=all_common_pool, global=30|double|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|OriginalPadded, anchor=all_common_pool, global=30|uncapped|77.17%|75.31%|36 (54.55%)|0|0|30.00|14368|0|
|Global, anchor=all_common_pool, global=30|original|79.58%|76.54%|42 (63.64%)|9|3|29.14|13259|0|
|Global, anchor=all_common_pool, global=30|double|79.80%|77.16%|43 (65.15%)|10|3|30.00|14122|26|
|Global, anchor=all_common_pool, global=30|uncapped|79.80%|77.16%|43 (65.15%)|10|3|30.00|14122|26|
|BM25, anchor=all_common_pool, global=30|original|80.13%|75.93%|43 (65.15%)|15|8|22.91|13735|0|
|BM25, anchor=all_common_pool, global=30|double|85.93%|80.86%|49 (74.24%)|18|5|29.47|19031|56|
|BM25, anchor=all_common_pool, global=30|uncapped|85.56%|80.86%|48 (72.73%)|18|6|30.00|19422|56|
|TinyBERT, anchor=all_common_pool, global=30|original|91.00%|89.51%|53 (80.30%)|24|7|29.12|10864|0|
|TinyBERT, anchor=all_common_pool, global=30|double|90.24%|88.89%|52 (78.79%)|23|7|30.00|11532|17|
|TinyBERT, anchor=all_common_pool, global=30|uncapped|90.24%|88.89%|52 (78.79%)|23|7|30.00|11532|17|

OriginalPadded与Global的候选集合已核验相同；Original只把旧Top-3漏掉候选放到后面，不将它们宣称为原生高分。BM25/TinyBERT的比较不增加候选暴露。相同30槽位也不等于同一长度；若高排名长Chunk放不下，扫描可行性会产生低于30块的结果。

### 4.1 已有响应可复用范围

按同题、同Entities前缀、完整Sources块ID及顺序精确匹配旧H3 Context；只对匹配者复用原判定，不将旧答案套到新上下文。

|B下排序|与旧H3 Context完全相同题数|匹配子集旧correct数|
|---|---:|---:|
|OriginalPadded|66|34|
|Global|66|39|
|BM25|0|0|
|TinyBERT|0|0|

匹配子集有选择偏差，不是新方案的全66题任务正确率。未匹配上下文的QA效果仍未知。

### 4.2 恢复与回退

|包络定义|恢复原30题|比例|仍不齐|
|---|---:|---:|---|
|只改锚点k（B，全局30）|12/30|40.00%|Q3, Q4, Q7, Q9, Q12, Q16, Q18, Q33, Q35, Q36, Q45, Q48, Q52, Q53, Q55, Q56, Q57, Q73|
|只改全局k（B，锚点3）|0/30|0.00%|Q0, Q2, Q3, Q4, Q7, Q8, Q9, Q11, Q12, Q15, Q16, Q18, Q19, Q29, Q30, Q33, Q35, Q36, Q37, Q45, Q48, Q50, Q52, Q53, Q55, Q56, Q57, Q58, Q59, Q73|
|原生5×3网格（B）|12/30|40.00%|Q3, Q4, Q7, Q9, Q12, Q16, Q18, Q33, Q35, Q36, Q45, Q48, Q52, Q53, Q55, Q56, Q57, Q73|
|四种共同池排序（B，30槽）|25/30|83.33%|Q7, Q9, Q12, Q36, Q56|
|全部B配置|25/30|83.33%|Q7, Q9, Q12, Q36, Q56|
|全部2B配置|26/30|86.67%|Q7, Q33, Q36, Q56|
|全部无Token上限配置|26/30|86.67%|Q7, Q33, Q36, Q56|
|全部配置/预算|27/30|90.00%|Q7, Q36, Q56|

这些包络是解盲后的“存在至少一个配置”统计，**不是逐题自适应策略、不是跨验证准确率，也不说明同一配置同时修好所有这些题**。单一配置的恢复与退化已在上表完整披露。

## 5. 容量还是选择：Oracle最小替换诊断

诊断目标严格沿用H1“每个Gold文档任一Chunk命中”。从Original的30个位置出发，保留已覆盖Gold文档；对每个缺失文档选择共同候选池中序列化Token最短的完整Chunk，替换较长非Gold原块，再精确检查同题完整Prompt预算。改变一个槽最多引入一个新文档，所以遗漏m文档的替换数下界为m；构造达到m且满足预算时，最小性得到证明，不需要假定某个启发式是全局优化器。

|最小替换Chunk数|原30题中题数|问题ID|
|---|---:|---|
|1|23|Q0, Q2, Q8, Q9, Q11, Q15, Q16, Q19, Q29, Q30, Q33, Q35, Q37, Q45, Q48, Q50, Q52, Q53, Q55, Q57, Q58, Q59, Q73|
|2|4|Q3, Q12, Q18, Q36|
|3|3|Q4, Q7, Q56|

只装每Gold文档最短候选Chunk的诊断包66/66可装入B；把候选池内Gold文档的全部候选Chunk装入，66/66同时满足B与30槽。后者只指共同池内所有Gold Chunk，不声称池内有每个文档的全部索引Chunk。H1已有独立的全部索引Gold容量核查。

Oracle证明的是“参考文档集合在现预算下可恢复”，不是“选择器知道该选什么”，也不是“这个最短Chunk保留了全部必要事实”。这排除总容量必然不足的解释，却**不排除排名先占满预算**。某变体在2B才命中只说明其排序/打包对容量敏感，若Oracle在B已可行，不能称该问题固有容量不足。

还有一个反向对照：Q33的TinyBERT在B下选23块、16902 token，Gold齐全；放宽为2B或无Token上限后，前列较长块被装入并填满30槽，23420 token反而只保留一半Gold。预算增大与完整率不必单调，因为可行性过滤和固定槽位相互作用。每锚点3、全局30的Original已精确占满其定义的B，只把全局上限改为50而不替换前30块，在B下自然无法追加更多完整块；本轮66题该配置确实与Original相同。

## 6. 失败归因：按可恢复性而非预设机制分组

- 参数可恢复：12/30；Q0, Q2, Q8, Q11, Q15, Q19, Q29, Q30, Q37, Q50, Q58, Q59。
- 已测原生固定预算网格均失败、换排序可恢复：13/30；Q3, Q4, Q16, Q18, Q33, Q35, Q45, Q48, Q52, Q53, Q55, Q57, Q73。
- 全部固定预算变体仍失败：5/30；Q7, Q9, Q12, Q36, Q56。
- 固定预算残差中，至少一个2B配置恢复：2题；Q9, Q12。这些不算等预算恢复。

“换信号才能恢复”只限定于已测原生网格，不是所有可能参数的必要性证明。未恢复也可能是词形、事件消歧、模型窗口截断、Gold冗余/标注问题。把有限方法失败升级为“独立排序不可能”属于类别归因过度。

主实验五个固定预算残差的针对性裁定：

|问题|已核事实与关键对照|能否支持组合依赖根因|
|---|---|---|
|Q7、Q56|既有映射来源未证实博客发布事件；八/五份Gold混有多次健身进展、群聊成就及他人称赞。旧五法任务均uncertain。|不能；前提与标签必要性尚未确认。|
|Q9|3月18日邀请早于4月16日暂停；但旧Original/Global已有5月15日Wolfgang暂停排练的有效替代，双盲评均correct且fully_supported。旧理由明确认可该替代，而题目未要求第一次暂停。|不能；Gold仍缺不等于推理断裂。|
|Q12|Global/BM25/TinyBERT在B下均实际保留5月26日Illidan抱怨首句、5月27日Turalyon安排首句及对应Time；缺的是5月28日LiHua向Yuriko问应对噪声。这不是建立26→27先后所必需。旧Global中心任务correct，附加答案仅partially_supported。|不能；Gold冗余与Reader附加断言分别处理。|
|Q36|四个五月项目是独立汇总。TinyBERT在母亲节/夏季推广之外漏掉课程和芝士蛋糕（rank41/39），并非发现必须跨事件推导的新事实。|尚不能；先检验明示月份处理与更多槽位等简单解释。|

Q9/Q12的判断不是仅据文档ID：本轮另检查了所需源文首句及对应Time在选中Chunk中的逐字可见性；此核查不扩展为对整个答案充分性的独立人类评定。

### 6.1 事后简单机制排除补充：月份优先与TinyBERT 50槽

看到主实验残差后，另冻结了一个极简单的无Gold规则：问题出现“in/during [the month of] MONTH”，优先排该来源Time月份的候选，组内保持原BM25/TinyBERT分数顺序；候选不删除、不作事件链分解。该规则只触发Q36, Q37, Q41, Q48。另外把TinyBERT槽位放宽到50。只复用已存分数，没有额外模型调用。这是明确的事后解释排除，不能冒充主实验预先固定方法或泛化验证。

|补充配置|预算|槽位|宏Recall|完整/66|恢复原30|退化原36|
|---|---|---:|---:|---:|---:|---:|
|BM25_month_first|original|30|84.29%|47|18|7|
|BM25_month_first|uncapped|30|88.59%|51|20|5|
|TinyBERT_month_first|original|30|91.76%|54|25|7|
|TinyBERT_month_first|uncapped|30|91.00%|53|24|7|
|TinyBERT_slots50|original|50|91.00%|53|24|7|
|TinyBERT_slots50|uncapped|50|94.72%|58|27|5|

主实验+事后补充的30槽/B恢复包络为26/30；剩余Q7, Q9, Q12, Q56。把补充中的50槽及无Token上限也算入后恢复28/30；剩余Q7, Q56。这些仍是事后并集，不是统一策略成绩。

|残差题|补充方法/B或无上限|Gold Recall|完整|实际Prompt|
|---|---|---:|---|---:|
|Q7|BM25_month_first/original|0.00%|False|13612|
|Q7|BM25_month_first/uncapped|0.00%|False|21927|
|Q7|TinyBERT_month_first/original|62.50%|False|11305|
|Q7|TinyBERT_month_first/uncapped|62.50%|False|11305|
|Q7|TinyBERT_slots50/original|62.50%|False|13641|
|Q7|TinyBERT_slots50/uncapped|75.00%|False|18317|
|Q9|BM25_month_first/original|50.00%|False|15868|
|Q9|BM25_month_first/uncapped|50.00%|False|23575|
|Q9|TinyBERT_month_first/original|50.00%|False|15864|
|Q9|TinyBERT_month_first/uncapped|50.00%|False|22304|
|Q9|TinyBERT_slots50/original|50.00%|False|15864|
|Q9|TinyBERT_slots50/uncapped|100.00%|True|35703|
|Q12|BM25_month_first/original|66.67%|False|24773|
|Q12|BM25_month_first/uncapped|100.00%|True|29169|
|Q12|TinyBERT_month_first/original|66.67%|False|24775|
|Q12|TinyBERT_month_first/uncapped|66.67%|False|30177|
|Q12|TinyBERT_slots50/original|66.67%|False|24775|
|Q12|TinyBERT_slots50/uncapped|66.67%|False|37769|
|Q36|BM25_month_first/original|100.00%|True|5769|
|Q36|BM25_month_first/uncapped|100.00%|True|17182|
|Q36|TinyBERT_month_first/original|100.00%|True|5799|
|Q36|TinyBERT_month_first/uncapped|100.00%|True|16843|
|Q36|TinyBERT_slots50/original|50.00%|False|5802|
|Q36|TinyBERT_slots50/uncapped|100.00%|True|10097|
|Q56|BM25_month_first/original|0.00%|False|12486|
|Q56|BM25_month_first/uncapped|0.00%|False|21401|
|Q56|TinyBERT_month_first/original|60.00%|False|11325|
|Q56|TinyBERT_month_first/uncapped|60.00%|False|11325|
|Q56|TinyBERT_slots50/original|60.00%|False|12517|
|Q56|TinyBERT_slots50/uncapped|60.00%|False|16048|

**Q36在同B、同30槽下已可用独立分数加月份优先恢复全部Gold。** 它仍值得研究日期/主题约束处理，但不能继续用作“独立排序无法保全互补证据”的本地证据。月份规则只在4题触发，没有独立验证，不据此宣布生产问题解决。

### 6.2 剩余题逐题源文审查

检查对象包括主实验全部B配置残差，及主实验单一描述性最好B配置仍失败题（两者不能混淆）；Q36的事后恢复已单列。以下沿用旧来源审计并核对原文，非独立人工Gold链。对每题区分：所需比较/汇总输入、事实候选、各独立排序名次、预算是否挡住、是否存在可验证的跨事件/跨实体/跨关系必需依赖。

#### Q0

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260121_10:00 `doc-d368374bf62c54122423d6c289c189f3`|AdamSmith: Hi Li Hua! Just wanted to let you know that there will be some maintenance work in the building soon. Can you let me know if there are any times you'd prefer to avoid? Thanks!|2/2/1|
|20260701_10:00 `doc-15427388ee5c762fabf064448f1bb719`|Tirion Fordring: As everyone can see, the storm and the rain have been going on for days! As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better!|45/5/48|

需求形式：event_temporal_order。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=50.00%，缺1文档，超预算跳过0候选；Global=50.00%，缺1文档，超预算跳过458候选；BM25=100.00%，缺0文档，超预算跳过459候选；TinyBERT=50.00%，缺1文档，超预算跳过11候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-15427388ee5c762fabf064448f1bb719`：30个可行槽位已满，尚未轮到目标Chunk。
- Global：`doc-15427388ee5c762fabf064448f1bb719`：扫描中因B不足跳过至少一个该文档Chunk。
- BM25：Gold文档无遗漏。
- TinyBERT：`doc-15427388ee5c762fabf064448f1bb719`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=partial/partially_supported；Global=abstain/faithful_abstention；Adaptive=correct/fully_supported；MMR=abstain/faithful_abstention；Coverage=abstain/faithful_abstention。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(1,1)；C=(0,0)。补证干预不隔离依赖边。

#### Q7

Did Li Hua discuss his progress with the fitness plan before he shared a blog post about his recent fitness achievements?

主实验状态：全部固定预算变体均不齐；主实验全部已测预算也不齐。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260305_17:00 `doc-ceab5f615b34a5321444e70c365c294a`|JenniferMoore: Hey Li Hua! Just checking in to see if you've noticed any improvements in your fitness level lately. Are you feeling good about the current workout plan? 💪😊|74/75/5|
|20260325_19:00 `doc-cf944ad3212ae840246d071571e81134`|JenniferMoore: Hey Li Hua! 😊 I just wanted to check in on how you've been feeling about your progress this month. I’m really impressed with your commitment! |467/54/21|
|20260610_16:00 `doc-2b5e47a5fba2cd22642bf873309f5472`|LiHua: Hey Jennifer! Just checking in on my fitness journey. I've been feeling good about the workouts, but I really want to focus on improving my endurance. Any tips you can share? Thanks!|428/64/4|
|20260630_18:00 `doc-40e3f4f5c49bfceedc285ffdb617e373`|LiHua: Hey Jennifer! I've been wanting to add some flexibility and balance work to my routine. I think it would be very helpful for my overall fitness goal. What do you have in mind?|88/137/46|
|20260708_14:00 `doc-e2441ad07d0e1bb75cdf7776933f5ecb`|JenniferMoore: Hey everyone! Just a quick reminder to check in with me about your fitness progress. I’d love to hear how you're all doing and offer some personalized advice! Let’s keep pushing forward together! 💪😊|84/32/144|
|20260817_12:15 `doc-a1f58e16cb00fb159516b72ece5e4d9d`|LiHua: I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!|83/83/6|
|20261022_22:00 `doc-a89ea36ebe3b3e069442db64021037e6`|JenniferMoore: Hey Li Hua! 🎉 Just wanted to say congrats on pushing your limits with the planks this week! 💪 You're making amazing progress! Keep it up! 💥|2/152/27|
|20261202_14:00 `doc-03609855a7cc09327114ca55cb40fc91`|WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!|12/390/96|

原文核查与可行见证（沿用已有分析者审计）：No explicit blog occurrence in any mapped Gold source. Progress/achievement chats do not by themselves prove the requested blog-sharing event.

已有候选见证时间组合：[]；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。

B下四排序：OriginalPadded=62.50%，缺3文档，超预算跳过0候选；Global=25.00%，缺6文档，超预算跳过0候选；BM25=0.00%，缺8文档，超预算跳过461候选；TinyBERT=62.50%，缺3文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-2b5e47a5fba2cd22642bf873309f5472`：原Top-3池排除；在共同池补尾对照中仍未入选；`doc-40e3f4f5c49bfceedc285ffdb617e373`：30个可行槽位已满，尚未轮到目标Chunk；`doc-cf944ad3212ae840246d071571e81134`：原Top-3池排除；在共同池补尾对照中仍未入选。
- Global：`doc-2b5e47a5fba2cd22642bf873309f5472`：30个可行槽位已满，尚未轮到目标Chunk；`doc-40e3f4f5c49bfceedc285ffdb617e373`：30个可行槽位已满，尚未轮到目标Chunk；`doc-a1f58e16cb00fb159516b72ece5e4d9d`：30个可行槽位已满，尚未轮到目标Chunk；`doc-ceab5f615b34a5321444e70c365c294a`：30个可行槽位已满，尚未轮到目标Chunk；`doc-cf944ad3212ae840246d071571e81134`：30个可行槽位已满，尚未轮到目标Chunk；`doc-e2441ad07d0e1bb75cdf7776933f5ecb`：30个可行槽位已满，尚未轮到目标Chunk。
- BM25：`doc-03609855a7cc09327114ca55cb40fc91`：扫描中因B不足跳过至少一个该文档Chunk；`doc-2b5e47a5fba2cd22642bf873309f5472`：扫描中因B不足跳过至少一个该文档Chunk；`doc-40e3f4f5c49bfceedc285ffdb617e373`：扫描中因B不足跳过至少一个该文档Chunk；`doc-a1f58e16cb00fb159516b72ece5e4d9d`：扫描中因B不足跳过至少一个该文档Chunk；`doc-a89ea36ebe3b3e069442db64021037e6`：扫描中因B不足跳过至少一个该文档Chunk；`doc-ceab5f615b34a5321444e70c365c294a`：扫描中因B不足跳过至少一个该文档Chunk；`doc-cf944ad3212ae840246d071571e81134`：扫描中因B不足跳过至少一个该文档Chunk；`doc-e2441ad07d0e1bb75cdf7776933f5ecb`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-03609855a7cc09327114ca55cb40fc91`：30个可行槽位已满，尚未轮到目标Chunk；`doc-40e3f4f5c49bfceedc285ffdb617e373`：30个可行槽位已满，尚未轮到目标Chunk；`doc-e2441ad07d0e1bb75cdf7776933f5ecb`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：博客发布前提未由既有映射原文可靠确认；不能将这类失败用于证明跨事件依赖。完整Gold集合包含多次健身话题，可能是标签冗余/目标事件定义问题。

H3旧五法任务/支持：Original=uncertain/partially_supported；Global=uncertain/partially_supported；Adaptive=uncertain/partially_supported；MMR=uncertain/partially_supported；Coverage=uncertain/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(0,0)；C=(0,0)。补证干预不隔离依赖边。

#### Q9

Did Li Hua ask Yuriko to play music together before Wolfgang proposed to pause playing musical instruments?

主实验状态：全部固定预算变体均不齐；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260318_15:10 `doc-ea255d16ab80f05102d8be94e8583962`|LiHua: Hey Yuriko! 😊 I was wondering if you'd like to join Wolfgang and me for some music jam sessions every Sunday night? We have a lot of fun playing together, and I think you'd fit right in with your bass skills! Let me know what you think! 🎶|9/15/7|
|20260416_21:00 `doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`|WolfgangSchulz: Hey guys, how about we take a break from jamming this week? Could use some time to recharge! |49/40/38|

原文核查与可行见证（沿用已有分析者审计）：Mar18 Sunday-jam invitation precedes Apr16 pause; Mar19 non-Gold introduction/jam plan is a possible alternative and is protected. May15 pause is a legitimate alternative because question does not require earliest pause.

已有候选见证时间组合：[['20260318_15:10', '20260416_21:00'], ['20260319_16:00', '20260416_21:00'], ['20260318_15:10', '20260515_10:00'], ['20260319_16:00', '20260515_10:00']]；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。

B下四排序：OriginalPadded=50.00%，缺1文档，超预算跳过0候选；Global=50.00%，缺1文档，超预算跳过1候选；BM25=50.00%，缺1文档，超预算跳过465候选；TinyBERT=50.00%，缺1文档，超预算跳过463候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`：30个可行槽位已满，尚未轮到目标Chunk。
- Global：`doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`：30个可行槽位已满，尚未轮到目标Chunk。
- BM25：`doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-ad2f8ac24a96bd4a9fc0f23d7caf1e2a`：扫描中因B不足跳过至少一个该文档Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/fully_supported；Global=correct/fully_supported；Adaptive=correct/fully_supported；MMR=incorrect/partially_supported；Coverage=abstain/faithful_abstention。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(1,0)；C=(1,1)。补证干预不隔离依赖边。

#### Q12

Did Turalyon announce the construction updates and feedback from residents after Illidan Stormrage complained about the construction noise?

主实验状态：全部固定预算变体均不齐；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260526_15:40 `doc-711eaf7450247d3c79851e82ee2e9c64`|IllidanStormrage: Hey everyone, I totally get the frustration with the noise. It really makes it hard to relax or focus on anything else. Hopefully, the admin can do something to help out!|19/3/7|
|20260527_10:00 `doc-ab39590d11605e18bfeedc7879abc9d4`|Turalyon: Hey everyone! So, I know noise is a concern for many. I'm planning to stick to our schedule and limit noisy activities from 2-3 pm. Do you guys think we should put up some temporary barriers or maybe use quieter tools during that timeframe? Would love to hear your thoughts!|4/1/3|
|20260528_15:00 `doc-28842742b9cb2cd38b1cb7a8f8e427da`|LiHua: Hey Yuriko! Do you have any tips for dealing with all the noise from the garden project? It’s been really hard to focus on work lately.|109/30/86|

原文核查与可行见证（沿用已有分析者审计）：May26 noise complaint precedes May27 construction/noise arrangements. May28 LiHua/Yuriko coping chat is not needed to establish this order.

已有候选见证时间组合：[['20260526_15:40', '20260527_10:00']]；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。

B下四排序：OriginalPadded=33.33%，缺2文档，超预算跳过0候选；Global=66.67%，缺1文档，超预算跳过331候选；BM25=66.67%，缺1文档，超预算跳过331候选；TinyBERT=66.67%，缺1文档，超预算跳过331候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-28842742b9cb2cd38b1cb7a8f8e427da`：30个可行槽位已满，尚未轮到目标Chunk；`doc-711eaf7450247d3c79851e82ee2e9c64`：原Top-3池排除；在共同池补尾对照中仍未入选。
- Global：`doc-28842742b9cb2cd38b1cb7a8f8e427da`：扫描中因B不足跳过至少一个该文档Chunk。
- BM25：`doc-28842742b9cb2cd38b1cb7a8f8e427da`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-28842742b9cb2cd38b1cb7a8f8e427da`：扫描中因B不足跳过至少一个该文档Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=incorrect/partially_supported；Global=correct/partially_supported；Adaptive=incorrect/partially_supported；MMR=incorrect/partially_supported；Coverage=incorrect/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(0,0)；C=(0,0)。补证干预不隔离依赖边。

#### Q27

What time does Li Hua watch the movie "Overwatch 3"?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260121_13:00 `doc-e9d094615a7b785496e62a948ae4549c`|WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬|3/1/2|
|20260122_17:00 `doc-c0dfabe7db11e6ecb50c618397b51807`|WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬|16/11/67|

需求形式：event_date_lookup。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=100.00%，缺0文档，超预算跳过10候选；BM25=100.00%，缺0文档，超预算跳过0候选；TinyBERT=50.00%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：Gold文档无遗漏。
- BM25：Gold文档无遗漏。
- TinyBERT：`doc-c0dfabe7db11e6ecb50c618397b51807`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：本题存在单事件查询/可单条回答、替代来源或完成状态歧义风险。尚无可靠证据证明需要跨关系组合，普通事件识别或标签解释仍成立。

H3旧五法任务/支持：Original=correct/fully_supported；Global=correct/partially_supported；Adaptive=correct/fully_supported；MMR=correct/fully_supported；Coverage=correct/fully_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q28

Who does Li Hua go to watch the movie "Overwatch 3" with?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260121_13:00 `doc-e9d094615a7b785496e62a948ae4549c`|WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬|3/2/1|
|20260122_17:00 `doc-c0dfabe7db11e6ecb50c618397b51807`|WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬|404/26/146|

需求形式：entity_or_participant_set。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=50.00%，缺1文档，超预算跳过455候选；BM25=100.00%，缺0文档，超预算跳过453候选；TinyBERT=50.00%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：`doc-c0dfabe7db11e6ecb50c618397b51807`：扫描中因B不足跳过至少一个该文档Chunk。
- BM25：Gold文档无遗漏。
- TinyBERT：`doc-c0dfabe7db11e6ecb50c618397b51807`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/partially_supported；Global=correct/fully_supported；Adaptive=correct/fully_supported；MMR=correct/fully_supported；Coverage=correct/fully_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q36

What special offerings did Hailey have for her backery shop in the month of May?

主实验状态：全部固定预算变体均不齐；主实验全部已测预算也不齐。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260508_08:00 `doc-cd0fe4a47931a3b81bab256e32263f7b`|HaileyJohnson: Hey Li Hua! Just a quick reminder that it's Mother’s Day this weekend! I’ve got a special promotion happening. 🌸 Any plans for celebrations? 🎉|27/17/3|
|20260514_14:00 `doc-e8dfb8500a58b07d29d22215887c12e6`|HaileyJohnson: Hey Li Hua! Hope you're doing well! 🍦 Just wanted to let you know we're having a special summer promotion on ice cream and pastries! What are your favorite summer dessert flavors? |137/9/27|
|20260527_16:00 `doc-0cfee6601884d303b182786fa0ddffd4`|HaileyJohnson: Hey Li Hua! 🌟 Just wanted to let you know that this weekend, we’re hosting a free baking class at the bakery! 🎉 You can just walk in and join. Hope to see you there! 🍞🥐|11/55/41|
|20260531_20:00 `doc-e5b480d6e52ac4e6914f13429db68350`|LiHua: Hey Hailey! I saw the new banana durian cheesecake you showcased today. Can I get a try when you deliver on Monday? Sounds delicious! 😋|140/68/39|

原文核查与可行见证（沿用已有分析者审计）：Four May offerings must be covered: Mothers Day promotion, summer ice cream/pastries, free baking class, banana durian cheesecake.

已有候选见证时间组合：[['20260508_08:00', '20260514_14:00', '20260527_16:00', '20260531_20:00']]；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。

B下四排序：OriginalPadded=50.00%，缺2文档，超预算跳过0候选；Global=50.00%，缺2文档，超预算跳过0候选；BM25=25.00%，缺3文档，超预算跳过476候选；TinyBERT=50.00%，缺2文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-e5b480d6e52ac4e6914f13429db68350`：原Top-3池排除；在共同池补尾对照中仍未入选；`doc-e8dfb8500a58b07d29d22215887c12e6`：原Top-3池排除；在共同池补尾对照中仍未入选。
- Global：`doc-e5b480d6e52ac4e6914f13429db68350`：30个可行槽位已满，尚未轮到目标Chunk；`doc-e8dfb8500a58b07d29d22215887c12e6`：30个可行槽位已满，尚未轮到目标Chunk。
- BM25：`doc-0cfee6601884d303b182786fa0ddffd4`：扫描中因B不足跳过至少一个该文档Chunk；`doc-cd0fe4a47931a3b81bab256e32263f7b`：扫描中因B不足跳过至少一个该文档Chunk；`doc-e5b480d6e52ac4e6914f13429db68350`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-0cfee6601884d303b182786fa0ddffd4`：30个可行槽位已满，尚未轮到目标Chunk；`doc-e5b480d6e52ac4e6914f13429db68350`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=partial/partially_supported；Global=partial/partially_supported；Adaptive=partial/partially_supported；MMR=partial/partially_supported；Coverage=partial/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(0,0)；C=(0,0)。补证干预不隔离依赖边。

#### Q38

How long does it take in total from LiHua planning on getting the air-conditioner to the air-conditioner been installed?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260716_10:00 `doc-9621e81dd33152d8a9d918fa3a1e7d61`|LiHua: Hey Adam! I was just wondering if it is possible to add an air-conditioner in the basement? It's getting pretty warm now that summer's here!|5/1/3|
|20260812_11:00 `doc-4bf97bc8b1dafde91a75bff864228302`|AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?|15/438/35|

需求形式：elapsed_time_or_threshold。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=100.00%，缺0文档，超预算跳过0候选；BM25=50.00%，缺1文档，超预算跳过450候选；TinyBERT=50.00%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：Gold文档无遗漏。
- BM25：`doc-4bf97bc8b1dafde91a75bff864228302`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-4bf97bc8b1dafde91a75bff864228302`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/partially_supported；Global=correct/partially_supported；Adaptive=incorrect/partially_supported；MMR=correct/fully_supported；Coverage=incorrect/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q39

Did it take more than 3 weeks from LiHua planning on getting the air-conditioner to the air-conditioner been actually installed?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260716_10:00 `doc-9621e81dd33152d8a9d918fa3a1e7d61`|LiHua: Hey Adam! I was just wondering if it is possible to add an air-conditioner in the basement? It's getting pretty warm now that summer's here!|5/1/3|
|20260812_11:00 `doc-4bf97bc8b1dafde91a75bff864228302`|AdamSmith: Hey Li Hua, just wanted to remind you that the contractor team is coming to install the AC in the basement at 6 PM today. Will you be there around that time?|16/443/79|

需求形式：elapsed_time_or_threshold。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=100.00%，缺0文档，超预算跳过0候选；BM25=50.00%，缺1文档，超预算跳过452候选；TinyBERT=50.00%，缺1文档，超预算跳过448候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：Gold文档无遗漏。
- BM25：`doc-4bf97bc8b1dafde91a75bff864228302`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-4bf97bc8b1dafde91a75bff864228302`：扫描中因B不足跳过至少一个该文档Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/partially_supported；Global=incorrect/partially_supported；Adaptive=incorrect/partially_supported；MMR=correct/partially_supported；Coverage=incorrect/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q56

Did Li Hua share a blog post about his recent fitness achievements after Jennifer sent him a motivational message?

主实验状态：全部固定预算变体均不齐；主实验全部已测预算也不齐。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260520_18:00 `doc-dc34ff168c09b41e9f9bbaa3a7a6511a`|JenniferMoore: Hey Li Hua! 💪 Just wanted to remind you to get hyped for our session tomorrow! Let's crush those goals together! You've been doing amazing, and I know you're ready to push even harder! Let’s make it count! 🏋️‍♀️✨|236/137/25|
|20260606_09:00 `doc-3add96a7ccc4bf1f16ffb559f77387bc`|JenniferMoore: Hey everyone! 🌟 Let's crush this weekend with an awesome workout! Finish strong! 💪 |94/104/128|
|20260817_12:15 `doc-a1f58e16cb00fb159516b72ece5e4d9d`|LiHua: I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!|77/71/4|
|20261022_22:00 `doc-a89ea36ebe3b3e069442db64021037e6`|JenniferMoore: Hey Li Hua! 🎉 Just wanted to say congrats on pushing your limits with the planks this week! 💪 You're making amazing progress! Keep it up! 💥|5/126/26|
|20261202_14:00 `doc-03609855a7cc09327114ca55cb40fc91`|WolfgangSchulz: Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!|154/176/109|

原文核查与可行见证（沿用已有分析者审计）：No explicit blog occurrence in mapped Gold sources; motivational messages and achievement announcements are not an explicit blog post.

已有候选见证时间组合：[]；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。

B下四排序：OriginalPadded=40.00%，缺3文档，超预算跳过0候选；Global=20.00%，缺4文档，超预算跳过0候选；BM25=0.00%，缺5文档，超预算跳过475候选；TinyBERT=60.00%，缺2文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：`doc-03609855a7cc09327114ca55cb40fc91`：30个可行槽位已满，尚未轮到目标Chunk；`doc-3add96a7ccc4bf1f16ffb559f77387bc`：30个可行槽位已满，尚未轮到目标Chunk；`doc-dc34ff168c09b41e9f9bbaa3a7a6511a`：原Top-3池排除；在共同池补尾对照中仍未入选。
- Global：`doc-03609855a7cc09327114ca55cb40fc91`：30个可行槽位已满，尚未轮到目标Chunk；`doc-3add96a7ccc4bf1f16ffb559f77387bc`：30个可行槽位已满，尚未轮到目标Chunk；`doc-a1f58e16cb00fb159516b72ece5e4d9d`：30个可行槽位已满，尚未轮到目标Chunk；`doc-dc34ff168c09b41e9f9bbaa3a7a6511a`：30个可行槽位已满，尚未轮到目标Chunk。
- BM25：`doc-03609855a7cc09327114ca55cb40fc91`：扫描中因B不足跳过至少一个该文档Chunk；`doc-3add96a7ccc4bf1f16ffb559f77387bc`：扫描中因B不足跳过至少一个该文档Chunk；`doc-a1f58e16cb00fb159516b72ece5e4d9d`：扫描中因B不足跳过至少一个该文档Chunk；`doc-a89ea36ebe3b3e069442db64021037e6`：扫描中因B不足跳过至少一个该文档Chunk；`doc-dc34ff168c09b41e9f9bbaa3a7a6511a`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-03609855a7cc09327114ca55cb40fc91`：30个可行槽位已满，尚未轮到目标Chunk；`doc-3add96a7ccc4bf1f16ffb559f77387bc`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：博客发布前提未由既有映射原文可靠确认；不能将这类失败用于证明跨事件依赖。完整Gold集合包含多次健身话题，可能是标签冗余/目标事件定义问题。

H3旧五法任务/支持：Original=uncertain/partially_supported；Global=uncertain/partially_supported；Adaptive=uncertain/partially_supported；MMR=uncertain/faithful_abstention；Coverage=uncertain/faithful_abstention。这些是旧Context的回答，不能当成本轮重排输出。

H2旧B/C（任务正确，完整支持）：B=(0,0)；C=(0,0)。补证干预不隔离依赖边。

#### Q60

Did Li Hua tell Wolfgang about making a new friend before Yuriko reminded the group members to meet for the music festival?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260302_18:00 `doc-35f1918cb3ff0c1faf2149b9d9f67acc`|WolfgangSchulz: Hey! Got an extra ticket for a concert on March 7th at 6 PM. Wanna join me? Would be awesome to catch up and enjoy some live music!|14/43/20|
|20260318_14:27 `doc-392ba4a5e9684bf5ecfb26dd88303d08`|LiHua: Hey! So, I recently made a new friend, Yuriko. She's really cool! 🎸 |4/17/3|
|20261212_12:00 `doc-8f190cae08f918e9a0d738bfd72f355c`|YurikoYamamoto: Hey everyone! Just a reminder that we’re meeting at the basement tonight at 6pm to head to the music festival together! Can’t wait! 😊🎶|8/4/31|

需求形式：event_temporal_order。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=100.00%，缺0文档，超预算跳过459候选；BM25=66.67%，缺1文档，超预算跳过459候选；TinyBERT=66.67%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：Gold文档无遗漏。
- BM25：`doc-35f1918cb3ff0c1faf2149b9d9f67acc`：扫描中因B不足跳过至少一个该文档Chunk。
- TinyBERT：`doc-8f190cae08f918e9a0d738bfd72f355c`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/partially_supported；Global=correct/fully_supported；Adaptive=correct/fully_supported；MMR=correct/fully_supported；Coverage=abstain/partially_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q74

What time does Li Hua watch the movie "Overwatch 3"?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260121_13:00 `doc-e9d094615a7b785496e62a948ae4549c`|WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬|1/1/2|
|20260122_17:00 `doc-c0dfabe7db11e6ecb50c618397b51807`|WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬|19/11/67|

需求形式：event_date_lookup。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=100.00%，缺0文档，超预算跳过455候选；BM25=100.00%，缺0文档，超预算跳过0候选；TinyBERT=50.00%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：Gold文档无遗漏。
- BM25：Gold文档无遗漏。
- TinyBERT：`doc-c0dfabe7db11e6ecb50c618397b51807`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：本题存在单事件查询/可单条回答、替代来源或完成状态歧义风险。尚无可靠证据证明需要跨关系组合，普通事件识别或标签解释仍成立。

H3旧五法任务/支持：Original=correct/partially_supported；Global=correct/partially_supported；Adaptive=correct/fully_supported；MMR=correct/fully_supported；Coverage=correct/fully_supported。这些是旧Context的回答，不能当成本轮重排输出。

#### Q75

Who does Li Hua go to watch the movie "Overwatch 3" with?

主实验状态：单一最好B配置不齐，但其他B配置可恢复；存在主实验配置可恢复。

|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|
|---|---|---|
|20260121_13:00 `doc-e9d094615a7b785496e62a948ae4549c`|WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬|3/2/1|
|20260122_17:00 `doc-c0dfabe7db11e6ecb50c618397b51807`|WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬|404/26/146|

需求形式：entity_or_participant_set。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。

B下四排序：OriginalPadded=100.00%，缺0文档，超预算跳过0候选；Global=50.00%，缺1文档，超预算跳过455候选；BM25=100.00%，缺0文档，超预算跳过453候选；TinyBERT=50.00%，缺1文档，超预算跳过0候选。

逐方法的遗漏阶段（以实际扫描日志判定）：

- OriginalPadded：Gold文档无遗漏。
- Global：`doc-c0dfabe7db11e6ecb50c618397b51807`：扫描中因B不足跳过至少一个该文档Chunk。
- BM25：Gold文档无遗漏。
- TinyBERT：`doc-c0dfabe7db11e6ecb50c618397b51807`：30个可行槽位已满，尚未轮到目标Chunk。

机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。

H3旧五法任务/支持：Original=correct/partially_supported；Global=correct/fully_supported；Adaptive=correct/fully_supported；MMR=correct/fully_supported；Coverage=correct/fully_supported。这些是旧Context的回答，不能当成本轮重排输出。

## 7. 研究价值与下一步决策

**本轮证据更支持排序信号与工程配置失配；优先调整评分、时间约束和Gold解释，暂不开发组合模型。** 原生参数网格只能在固定预算下恢复12/30，不能说“只调一个Top-K已经解决”；独立TinyBERT却可统一恢复24/30，说明应先排除原生来源累计分不适合作为问题证据相关性信号。它还造成7题退化，因此也不能直接替换上线。Oracle全部可行，残差审查又发现标签前提、冗余与替代来源问题，当前没有一题在这些控制后被可靠证明“必须KG或跨事件依赖建模”。

若沿用上一轮A/B/C/D分类：对当前系统的**参考文档丢失**，证据已从笼统D收窄到更支持A（包括原生排序信号和约束配置）；对于“多跳推理充分性是否存在不可由强独立排序处理的组合缺口”，仍属未证实，不能选择B或C作为已发现根因。保留一般研究问题，与认定本地新机制，是两件事。

“独立Top-K没有一般充分性保证”是成立的问题设定，但不是本轮的创新发现，也不等于“独立排序在这里无法充分处理”。要继续研究组合机制，需要先对固定预算残差核验问题事件、原子事实、替代见证；再以更强全文重排或窗口评分控制截断因素；只有剩余“单项事实已能可靠识别，但预算内互补事实仍系统性未共同保全”的非歧义案例，才值得测试简单槽位/组合约束。不能用本轮未测试的Reader准确率宣称这种模型有收益。

下一步最值得做的验证是：选择本轮一个预先固定的无Gold排序方案，在既有缺证题中核对最短充分事实与替代，而非再调逐题最优网格。若要评估任务效果，优先复用完全相同Context的旧响应；新Context没有对应答案时需少量另行生成，当前结果不填补这一空白。Q47/Q49等Gold齐仍错应作为Reader负对照。后续应使用独立题或另一个数据集选参，66题不宜反复做Gold驱动最优选择并声称泛化。

## 8. 全部30题可恢复性账本

|问题|单改锚点/B|单改全局/B|原生网格/B|共同池排序/B|全部B|全部预算|Oracle最小替换|
|---|---|---|---|---|---|---|---:|
|Q0|是|否|是|是|是|是|1|
|Q2|是|否|是|是|是|是|1|
|Q3|否|否|否|是|是|是|2|
|Q4|否|否|否|是|是|是|3|
|Q7|否|否|否|否|否|否|3|
|Q8|是|否|是|是|是|是|1|
|Q9|否|否|否|否|否|是|1|
|Q11|是|否|是|是|是|是|1|
|Q12|否|否|否|否|否|是|2|
|Q15|是|否|是|是|是|是|1|
|Q16|否|否|否|是|是|是|1|
|Q18|否|否|否|是|是|是|2|
|Q19|是|否|是|是|是|是|1|
|Q29|是|否|是|是|是|是|1|
|Q30|是|否|是|是|是|是|1|
|Q33|否|否|否|是|是|是|1|
|Q35|否|否|否|是|是|是|1|
|Q36|否|否|否|否|否|否|2|
|Q37|是|否|是|是|是|是|1|
|Q45|否|否|否|是|是|是|1|
|Q48|否|否|否|是|是|是|1|
|Q50|是|否|是|是|是|是|1|
|Q52|否|否|否|是|是|是|1|
|Q53|否|否|否|是|是|是|1|
|Q55|否|否|否|是|是|是|1|
|Q56|否|否|否|否|否|否|3|
|Q57|否|否|否|是|是|是|1|
|Q58|是|否|是|是|是|是|1|
|Q59|是|否|是|是|是|是|1|
|Q73|否|否|否|是|是|是|1|

重复文本敏感性：移除Q74/Q75后，以下按64种问题文本重新计数；只作描述，不新增显著性检验。

|同预算配置|64题宏Recall|完整/64|
|---|---:|---:|
|OriginalPadded|76.46%|34|
|Global|79.72%|41|
|BM25|79.51%|41|
|TinyBERT|92.28%|53|

## 9. 复现与产物

在仓库根目录依次运行：

```powershell
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/run_mechanism_validation.py select
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/run_mechanism_validation.py evaluate
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/report_mechanism_validation.py
```

本轮另执行的事后补充与最终检查：

```powershell
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/supplement_mechanism_validation.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/audit_residual_evidence.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/report_mechanism_validation.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/verify_mechanism_validation.py
```

`select`发现已封存结果会核对哈希并退出；不会再下载或重新评分。`evaluate`和报告生成均为确定性离线分析。新实验目录为`experiments/research_direction/mechanism_validation/runs/v1/`：

- `protocol.json`：运行前固定的新实验定义。
- `rankings.json`、`ce_scores/`：完整无Gold排名/评分、模型截断计数及输入/权重指纹。
- `selections.json`、`selection_seal.json`：评价前冻结的每种选择与哈希。
- `evaluated.json`、`summary.json`、`summary.csv`、`per_query.csv`：全部题×配置与指标。
- `oracle_repair.json`：逐题原位置替换、前后Token和最小性下界。
- `recovery.json`：各恢复包络、逐题成功配置和文档名次。
- `validation.json`：原生重放、预算、文档覆盖及源文件保护校验。
- `residual_source_audit.json`：Q9替代暂停、Q12两个比较端点、Q36四项事实的原句与时间在各Context中的存在性核对；分析者语义解释与确定性可见性分开。
- `supplement/`：事后月份优先及TinyBERT 50槽位的独立协议、选择封存、396份结果与汇总；不与主实验57配置混作事先固定的比较。
- `response_reuse.json`、`final_audit.json`：旧回答精确Context匹配范围，以及独立最终复核。

统计校核：宏Recall为逐题Recall均值；微Recall为命中引用/162；完整题率为全部映射文档命中题/66；恢复比例分母为Original的30个不齐题；退化分母为其余36题。不同预算、不同槽位、Oracle、单一配置与事后并集不混用。没有因“不显著”声称等效，没有把配置数当独立样本，没有由负结果证明方法类不可能，也未把代理Gold覆盖与推理链完整混用。
