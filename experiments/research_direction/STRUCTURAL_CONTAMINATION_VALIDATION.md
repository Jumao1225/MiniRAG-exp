# 错误融合的结构性污染与早处理必要性验证

执行日期：2026-10-19。范围：小规模离线因果诊断；不修改 MiniRAG 核心，不提出新模型，本轮生成式 LLM 调用 **0**。

## 1. 科研结论先行

**停止把“早融合治理必然优于强后修复”作为当前论文的主假设。** 本轮确认人工误并会改变邻域、节点表示和路径排序，Top-1 可以遗漏正确证据；但没有发现完整来源保留条件下不可恢复的正确事实损失。相同公开检测信号、相同候选读取上限下，后修复并重新检索 D 与早处理 E 的最终证据在 **1,152/1,152** 个配置中一致；候选 K=2 时，固定候选强过滤 C 也与 E 完全一致（576/576）。

**自然错误证据不足。** 对 48 条自然发布的 OpenEA DBpedia/Wikidata 对齐进行外部属性核查，全部发现对应属性一致，确认的自然错配 **0**。属性一致不等于完整身份正确，也不能推出真实错配不存在。当前受控污染均为人工注入，不是自然错误基准。

**确有条件性存储问题，但不是早治理的独占优势。** 执行当前原生合并函数得到 6 对“融合图相同、来源绑定不同”的世界；图文件单独不能逆推出描述与来源的配对。原始块保留后，这 12 个合成世界均可确定性恢复配对。当前 LiHua 存储也保留所有边所引用的原始块。此结果支持来源绑定和可逆存储的工程价值，尚不支持必须在融合阶段判断实体真假的新算法。

## 2. 数据、来源与真值分层

| 数据 | 实际来源 | 真值性质 | 能支持什么 |
|---|---|---|---|
| synthetic | 上轮构造的24个互不相连双源组织/城市问题；192节点、120事实 | 构造时已知实体身份和两跳证明 | 人工误并的机制诊断 |
| real（代码沿用名称） | OpenEA D_W_15K_V1 的DBpedia属性和Wikidata关系片段；24问题、72真实源事实，另48条合成断开控制事实 | 已发布对齐用于Clean和评分；未独立证明每个现实事实 | **真实来源事实上的人工误并诊断** |
| natural audit | 48条已发布对齐，24 IMDb、24 birthDate；本轮当前Wikidata实体JSON | 属性一致性佐证；不是独立人工身份金标准 | 有界自然错误查找，不能估计自然错误率 |
| storage collision | 本轮构造6对来源分配世界，执行当前原生合并函数 | 构造的来源归属真值 | 检验实际存储投影是否单射 |

两条主轨均沿用上轮24条正确基础链接，附加0/6/12/24条错误链接；横轴0/25/50/100%指错误附加链接数除以24个目标机会，**不是全部链接中的错误率**。若以全部链接计，分别为0/20/33.33/50%。不声称是某个真实系统的自然错误率。

同一错误使 A实体、其正确B副本和错误B实体落入同一等价类。源内事实本身不改写；48条目标误并与新路径明细见 `runs/v1/causal_paths.json`。每个目标新增一条两跳路径，正确路径仍存在：满注入时每轨24条正确+24条虚假路径，虚假占50%。此处“虚假”按实体身份及指定关系组合核查，不凭语言相似度判定。移除目标附加合并恢复原路径集的逐项反事实执行保留在上一轮脚本与结果中，本轮追加比较同种子Clean/Noisy路径集。

数据源：[OpenEA项目](https://github.com/nju-websoft/OpenEA)、[官方发布元数据](https://api.figshare.com/v2/articles/19258760)。本轮没有把新下载的镜像或实时WD数据混入主实验。源快照、公开数据片段与前轮结果哈希固定在 `protocol.json`。

## 3. 自然错误核查：确认0条，未把线索升级成事实

### 3.1 执行过程与判据

先按固定种子61019从本地已发布对齐选取24条有IMDb属性、24条有出生日期属性的记录，再访问Wikidata API；选择发生在查看远端属性之前。保存48个原始对齐、DBpedia属性行、对齐依据、WD标签/声明、英文维基标题（若有）、revision ID、URL、抓取日志及内容哈希。IMDb仅规范化nm/tt前缀与前导0；日期比较年月日，不把不同精度或时间限定自动判成实体错误。此选择偏向有标识属性的较易核查实体，不是全图随机抽样。

要确认自然错配，应有：①历史/当前可定位的原生对齐边或正式发布链接；②两端各自指向不同现实对象的可复核证据；③排除重定向、版本变化、粒度差、属性错误、编码错误；④核查记录。缺失任一项即标为候选/不确定，不能作为错误标签。本轮没有样本达到该确认门槛。

48/48发现焦点属性交集，归类 `attribute_agreement_not_identity_proof`。它们的链接是自然发布的，不是“自然错误”。当前WD属性与较老OpenEA快照的比较也不能反推历史时点的完整正确性。DBpedia的E编码ID不直接等同可在线解析的原始标题；[OpenEA相关说明](https://github.com/nju-websoft/OpenEA/issues/15)讨论去除标签以避免对齐捷径，因此本轮不假装完成了48对两端完整实体页的独立身份审查。

| 记录 | 原始DBpedia ID | Wikidata实体 | 焦点源属性 | 当前WD属性 | 结论 |
|---|---|---|---|---|---|
| N000 | E491961 | [Zeenat Aman](https://www.wikidata.org/wiki/Q184411) | 0023868 | nm0023868 | 属性一致，非错配确认 |
| N001 | E094125 | [Ace in the Hole](https://www.wikidata.org/wiki/Q1545826) | 0043338 | tt0043338 | 属性一致，非错配确认 |
| N002 | E476200 | [Ayumi Hamasaki](https://www.wikidata.org/wiki/Q188111) | 0357354 | nm0357354 | 属性一致，非错配确认 |
| N003 | E138200 | [Bunty Aur Babli](https://www.wikidata.org/wiki/Q852001) | 0448206 | tt0448206 | 属性一致，非错配确认 |
| N004 | E886047 | [Stage Fright](https://www.wikidata.org/wiki/Q502530) | 0042994 | tt0042994 | 属性一致，非错配确认 |

这些是实际核查记录，**不是五个真实错误案例**。完整48条见 `natural/review_ledger.json`；原始响应在 `natural/raw/`，抓取时间和SHA-256在 `natural/fetch_log.json`。没有可列出的已确认自然错误实体对。

### 3.2 检索到但未采纳的自然错误线索

读取DBpedia extraction-framework的sameAs相关公开issue搜索结果。#634、#639、#405等涉及Unicode/百分号或URL编码；#719是缺失Commons链接；#239涉及旧数据/值，均不能直接作为“两个不同现实对象误对齐”的证据。原始issue搜索JSON已保存；逐条排除登记见 `natural/lead_classification.json`。

[Enriching Wikidata with Linked Open Data（2022）](https://ceur-ws.org/Vol-3262/paper8.pdf)提到sameAs闭包可将Obama与US government混淆，但这是引用的历史LOD例子，不是本轮核实的DBpedia↔Wikidata原生错边。实抓DBpedia Federal_government_of_the_United_States JSON指向WD Q48525，没有获得其误指Obama的证据；Obama JSON请求失败，已记录。论文表中的datatype/schema/事实问题也不能改称实体误对齐。

结论：目前只能说**自然错配尚未在本次有界核查中确认**。错误数0不等于不存在；48条偏易核查样本不能给出全图错误率或自然场景泛化结论。未开展大规模抓取。

## 4. 公平的早处理与后修复协议

### 4.1 相同信息与检测信号

C/D/E均可访问完整源内实体、事实、全部拟合并链接、类型和可见功能性标识键；共享同一个公开可实现检查：类型矛盾或同名功能键非空值集合互斥则拒绝，缺失键不拒绝。合成轨16/24错误有这种可见矛盾，8/24无；真实片段缺乏可比较跨源键，不能从其评分用对齐表反推检测信号。此为约束一致性基线，不是新检测模型，也不是保证真实有效的身份判定器。

所有非Oracle选择先保存并SHA封存，之后独立evaluate才读取答案/正确证明。Clean构造和评估允许用基准对齐；C/D/E不读身份组、答案、正确路径或本轮自然核查的WD数据。预先缓存的BGE分数只依赖问题与候选两事实文本；并不利用答案。本轮未增加Oracle方法，A是正确图的参考上界。

### 4.2 候选生成、表示和预算

为显式测量邻域污染，本轮增加独立诊断检索器：离线冻结all-MiniLM-L6-v2编码每条源事实和问题；节点表示为融合节点关联事实向量的归一化平均；两跳路径为三节点向量的归一化平均，按与问题余弦排序。最长输入99 tokens，小于256截断阈值，无输入截断。**这是简单图表示诊断，不是MiniRAG原始向量检索的端到端跑分，也不是新GNN。** 关系模板、起点锚定与两跳可枚举范围固定，避免实体链接误差。上一轮原生MiniRAG候选与上下文重放结果不在这里冒充新结果。

初始K∈{1,2}，每问题**最多读取2条不同完整路径**；Context最多2条不同源事实、2048 tokens。D必须支付初始K条候选成本，最多再读2−K条未见路径；不能过滤后免费无限补召回。C/D/E使用同一冻结BGE-reranker-v2-m3对可用完整路径打分；共享路径打包函数。预算是上限，不能用不存在的第二条路径填满；各组实际读取数另报。

| 方法 | 操作 | 可访问来源 |
|---|---|---|
| A Clean | 基准正确融合后排序/打包 | 完整；正确融合仅作参考 |
| B Naive | 全部拟合并并集，原始排序取K | 完整，未应用检测信号 |
| C 强后过滤 | 取K后用同信号验证桥接，保留有效候选，BGE重排 | 完整，不禁止查原始端点/来源 |
| D 修复+重新检索 | 初始K收费；用同信号从源记录重建修复视图并重算节点表示，在剩余预算补候选 | 完整；允许重访原始源与修复索引 |
| E 早处理 | 拒绝相同风险链接后建图、重算表示，最多读2路径，BGE重排 | 与D相同 |

额外时间控制D_lazy：在查询时、第一次候选读取前才按相同信号建立修复视图，与E结果比较。它与E逐项一致；因此本实验的图修复操作可以晚执行，不天然要求在离线融合阶段执行。D比普通filter强，属于允许原始源回查和表示重算的修复上限；不能把它称为零成本常规过滤。

每轨24问题×3种子×4比例×2初始K=576配置，共1152；同一问题的重复不是独立自然样本，满噪声三种子甚至同一错误集合。下表每个比例每方法n=72逻辑重复，不能当72独立实体错误进行显著性检验。主预算只限制候选读取，未把全图重建/向量重算计为零算力：本轮微图可全部重建，生产索引规模和延迟尚未验证。

## 5. 实际统计结果

定义：candidate recall=候选池含至少一条完整正确两事实证明的问题占比；context recall=最终两事实Context完整保留正确证明的占比；false context=Context恰好两事实却不是正确证明的占比。本数据每问题只允许一条基准证明、一个错误备选链，false context可对应错误备选链；这不是对开放域所有可能证明的完整判真。无完整证明的空/单事实Context单列为证据不足，**不等于LLM拒答**。

### 5.1 初始K=1，附加错误机会比例100%

| 轨道 | 方法 | 正确候选Recall | 正确Context | 错误Context | 平均实际路径读取 |
|---|---|---|---|---|---|
| synthetic | A_clean | 100.00% | 100.00% | 0.00% | 1.000 |
| synthetic | B_naive | 50.00% | 50.00% | 50.00% | 1.000 |
| synthetic | C_strong_filter | 50.00% | 50.00% | 16.67% | 1.000 |
| synthetic | D_repair_refill | 100.00% | 87.50% | 12.50% | 1.667 |
| synthetic | E_early | 100.00% | 87.50% | 12.50% | 1.333 |
| real | A_clean | 100.00% | 100.00% | 0.00% | 1.000 |
| real | B_naive | 62.50% | 62.50% | 37.50% | 1.000 |
| real | C_strong_filter | 62.50% | 62.50% | 37.50% | 1.000 |
| real | D_repair_refill | 100.00% | 58.33% | 41.67% | 2.000 |
| real | E_early | 100.00% | 58.33% | 41.67% | 2.000 |

B漏掉正确候选：合成36/72、真实事实注入轨27/72。C能删除部分错误链，但不能在固定Top-1集合里制造缺失的正确候选；合成C有33.33%无完整Context。D恢复候选Recall至100%，最终Context与E完全一致。真实片段D/E仍只有58.33%正确Context，且比B的62.50%低：检测信号缺失时，增加候选后BGE会把一部分错误链排到前面。这是实测反例，不能宣称强重排总有收益。

### 5.2 错误比例敏感性（初始K=1）

| 轨道 | 附加错误机会比例 | B正确候选/Context | C正确Context | D=E正确Context |
|---|---|---|---|---|
| synthetic | 0.00% | 100.00% | 100.00% | 100.00% |
| synthetic | 25.00% | 94.44% | 94.44% | 98.61% |
| synthetic | 50.00% | 76.39% | 76.39% | 98.61% |
| synthetic | 100.00% | 50.00% | 50.00% | 87.50% |
| real | 0.00% | 100.00% | 100.00% | 100.00% |
| real | 25.00% | 93.06% | 93.06% | 87.50% |
| real | 50.00% | 86.11% | 86.11% | 76.39% |
| real | 100.00% | 62.50% | 62.50% | 58.33% |

### 5.3 初始K=2，用满相同候选读取上限

| 轨道 | 方法 | 正确候选Recall | 正确Context | 错误Context |
|---|---|---|---|---|
| synthetic | A_clean | 100.00% | 100.00% | 0.00% |
| synthetic | B_naive | 100.00% | 50.00% | 50.00% |
| synthetic | C_strong_filter | 100.00% | 87.50% | 12.50% |
| synthetic | D_repair_refill | 100.00% | 87.50% | 12.50% |
| synthetic | E_early | 100.00% | 87.50% | 12.50% |
| real | A_clean | 100.00% | 100.00% | 0.00% |
| real | B_naive | 100.00% | 62.50% | 37.50% |
| real | C_strong_filter | 100.00% | 58.33% | 41.67% |
| real | D_repair_refill | 100.00% | 58.33% | 41.67% |
| real | E_early | 100.00% | 58.33% | 41.67% |

**K=2时C/D/E全部最终证据相同。** 各问题最多只有两条模板兼容链，因此K=2已穷尽局部候选。固定后过滤之所以在K=1失败，是候选截断约束，不是合并从原始源中消灭了事实。没有证据可把这个局部有限候选结果泛化到高分支长路径图；但它已足以反驳当前数据上“后处理再强也不能恢复”的断言。

### 5.4 邻域和表示是否受影响

| 轨道 | 目标节点度数变化 | 邻域Jaccard均值 | 节点余弦漂移均值 | 仅表示改变造成Top-1翻转 |
|---|---|---|---|---|
| synthetic | +1.0 | 0.6667 | 0.008741 | 4.17% |
| real | +1.0 | 0.6667 | 0.024352 | 8.33% |

表示消融在相同错误拓扑上冻结Clean节点向量，与受污染邻域重新平均后的排序比较；以上Top-1翻转为合成1/24、真实片段2/24的重复。它隔离了表示传播与候选集合扩张，但使用Clean向量属于**机制分析对照**，不是可部署非Oracle方法，也不是一般表示学习污染率。所有1152配置的完整路径枚举仍保留正确证明，0条正确源事实被删除。

## 6. 实际执行的因果案例

下列六例来自本轮seed=17、满注入、K=1，均为人工误并；前三例完全合成，后三例使用真实源事实。`representative_cases.json`保存原始错误实体对、原始事实、全部路径和各方法Context。不能把后者称为“自然错误实体对齐”。

### S00（synthetic）

Which city is the Aster Institute directed by Aster Chen based in?

注入合并：`A:cc2e6e975ea47e2f` ↔ `B:c47783e408ea7d5d`。
正确证明：`fcb959155f4df18ba | f26a75a9609fc3326`；Top-1实际返回：`fcb959155f4df18ba|f148408488921836d`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | fcb959155f4df18ba, f26a75a9609fc3326 | True |
| B_naive | fcb959155f4df18ba, f148408488921836d | False |
| C_strong_filter | 空 | False |
| D_repair_refill | fcb959155f4df18ba, f26a75a9609fc3326 | True |
| E_early | fcb959155f4df18ba, f26a75a9609fc3326 | True |

被误选链的源事实：`[{"id": "fcb959155f4df18ba", "s": "A:91738e8659773200", "p": "directs", "o": "A:cc2e6e975ea47e2f", "source": "A"}, {"id": "f148408488921836d", "s": "B:c47783e408ea7d5d", "p": "based_in", "o": "B:6d0de8f9b9494c1a", "source": "B"}]`。

### S03（synthetic）

Which city is the Dahlia Institute directed by Dahlia Chen based in?

注入合并：`A:79730a0b6fab10b2` ↔ `B:6ac8e8e7c8078d97`。
正确证明：`ff4b10796f166180d | f1459052df2fe36d1`；Top-1实际返回：`ff4b10796f166180d|f08fb641dd3febf0b`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | ff4b10796f166180d, f1459052df2fe36d1 | True |
| B_naive | ff4b10796f166180d, f08fb641dd3febf0b | False |
| C_strong_filter | 空 | False |
| D_repair_refill | ff4b10796f166180d, f1459052df2fe36d1 | True |
| E_early | ff4b10796f166180d, f1459052df2fe36d1 | True |

被误选链的源事实：`[{"id": "ff4b10796f166180d", "s": "A:ddbc7682ee9da7cb", "p": "directs", "o": "A:79730a0b6fab10b2", "source": "A"}, {"id": "f08fb641dd3febf0b", "s": "B:6ac8e8e7c8078d97", "p": "based_in", "o": "B:a62308e56c605e02", "source": "B"}]`。

### S05（synthetic）

Which city is the Fern Institute directed by Fern Chen based in?

注入合并：`A:64322cd92d6fb9c9` ↔ `B:0e5af4b62d9118e6`。
正确证明：`f0b72afdaddb70b54 | f34c53a82c27e4d43`；Top-1实际返回：`f0b72afdaddb70b54|f7bc6ac16ab9e5173`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | f0b72afdaddb70b54, f34c53a82c27e4d43 | True |
| B_naive | f0b72afdaddb70b54, f7bc6ac16ab9e5173 | False |
| C_strong_filter | f0b72afdaddb70b54, f7bc6ac16ab9e5173 | False |
| D_repair_refill | f0b72afdaddb70b54, f34c53a82c27e4d43 | True |
| E_early | f0b72afdaddb70b54, f34c53a82c27e4d43 | True |

被误选链的源事实：`[{"id": "f0b72afdaddb70b54", "s": "A:9097effa96258098", "p": "directs", "o": "A:64322cd92d6fb9c9", "source": "A"}, {"id": "f7bc6ac16ab9e5173", "s": "B:0e5af4b62d9118e6", "p": "based_in", "o": "B:363f1db8175d32dd", "source": "B"}]`。

### R01（real）

For the entity identified by DBpedia IMDb identifier 0047839, what is its Wikidata P57 director?

注入合并：`http://dbpedia.org/resource/E907658` ↔ `http://www.wikidata.org/entity/Q1345912`。
正确证明：`fdbd346b56daaeb94 | fa8c581f58dcd3e4f`；Top-1实际返回：`fdbd346b56daaeb94|fbb22a4538392b35c`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | fdbd346b56daaeb94, fa8c581f58dcd3e4f | True |
| B_naive | fdbd346b56daaeb94, fbb22a4538392b35c | False |
| C_strong_filter | fdbd346b56daaeb94, fbb22a4538392b35c | False |
| D_repair_refill | fdbd346b56daaeb94, fa8c581f58dcd3e4f | True |
| E_early | fdbd346b56daaeb94, fa8c581f58dcd3e4f | True |

被误选链的源事实：`[{"id": "fdbd346b56daaeb94", "s": "literal:23613b9815ab895e", "p": "inverse_imdbId", "o": "http://dbpedia.org/resource/E907658", "source": "DBpedia", "original_triple": ["http://dbpedia.org/resource/E907658", "http://dbpedia.org/ontology/imdbId", "0047839"], "inverse_view": true}, {"id": "fbb22a4538392b35c", "s": "http://www.wikidata.org/entity/Q1345912", "p": "P57_director", "o": "http://www.wikidata.org/entity/Q278657", "source": "Wikidata", "original_triple": ["http://www.wikidata.org/entity/Q1345912", "http://www.wikidata.org/entity/P57", "http://www.wikidata.org/entity/Q278657"]}]`。

### R02（real）

For the entity identified by DBpedia IMDb identifier 0002247, what is its Wikidata P57 director?

注入合并：`http://dbpedia.org/resource/E415589` ↔ `http://www.wikidata.org/entity/Q167092`。
正确证明：`ff77e484aefbea598 | fe78b1eafbccc2e52`；Top-1实际返回：`ff77e484aefbea598|f18e195d778957fbf`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | ff77e484aefbea598, fe78b1eafbccc2e52 | True |
| B_naive | ff77e484aefbea598, f18e195d778957fbf | False |
| C_strong_filter | ff77e484aefbea598, f18e195d778957fbf | False |
| D_repair_refill | ff77e484aefbea598, fe78b1eafbccc2e52 | True |
| E_early | ff77e484aefbea598, fe78b1eafbccc2e52 | True |

被误选链的源事实：`[{"id": "ff77e484aefbea598", "s": "literal:b7c02d76156ca9d9", "p": "inverse_imdbId", "o": "http://dbpedia.org/resource/E415589", "source": "DBpedia", "original_triple": ["http://dbpedia.org/resource/E415589", "http://dbpedia.org/ontology/imdbId", "0002247"], "inverse_view": true}, {"id": "f18e195d778957fbf", "s": "http://www.wikidata.org/entity/Q167092", "p": "P57_director", "o": "http://www.wikidata.org/entity/Q7576059", "source": "Wikidata", "original_triple": ["http://www.wikidata.org/entity/Q167092", "http://www.wikidata.org/entity/P57", "http://www.wikidata.org/entity/Q7576059"]}]`。

### R03（real）

For the entity identified by DBpedia IMDb identifier 0028510, what is its Wikidata P57 director?

注入合并：`http://dbpedia.org/resource/E721859` ↔ `http://www.wikidata.org/entity/Q2265591`。
正确证明：`fac5e086d6d7bc3ed | f8055a43ab8038cd9`；Top-1实际返回：`fac5e086d6d7bc3ed|f2a32070977cce0a0`。完整候选仍有2条路径，正确证明并未删除。

| 方法 | 最终事实ID | 完整正确证明 |
|---|---|---|
| A_clean | fac5e086d6d7bc3ed, f8055a43ab8038cd9 | True |
| B_naive | fac5e086d6d7bc3ed, f2a32070977cce0a0 | False |
| C_strong_filter | fac5e086d6d7bc3ed, f2a32070977cce0a0 | False |
| D_repair_refill | fac5e086d6d7bc3ed, f8055a43ab8038cd9 | True |
| E_early | fac5e086d6d7bc3ed, f8055a43ab8038cd9 | True |

被误选链的源事实：`[{"id": "fac5e086d6d7bc3ed", "s": "literal:0787aa7de03c3161", "p": "inverse_imdbId", "o": "http://dbpedia.org/resource/E721859", "source": "DBpedia", "original_triple": ["http://dbpedia.org/resource/E721859", "http://dbpedia.org/ontology/imdbId", "0028510"], "inverse_view": true}, {"id": "f2a32070977cce0a0", "s": "http://www.wikidata.org/entity/Q2265591", "p": "P57_director", "o": "http://www.wikidata.org/entity/Q44131", "source": "Wikidata", "original_triple": ["http://www.wikidata.org/entity/Q2265591", "http://www.wikidata.org/entity/P57", "http://www.wikidata.org/entity/Q44131"]}]`。

## 7. 当前MiniRAG的实际信息损失与可恢复边界

### 7.1 原生合并函数的非单射实验

AST加载当前 `minirag/operate.py` 的 `_merge_nodes_then_upsert`、`_merge_edges_then_upsert`，只去除类型注解，不改函数体；内存图提供原存储接口。每个i构造两个世界：W0中chunk-A断言Value-i-0、chunk-B断言Value-i-1；W1交换两来源的值。函数分别对description和source_id去重并聚合；两个世界得到逐字段完全相同的节点和边。查询“source A断言哪个值”的答案却不同。

6/6对原生融合图相同、来源真值不同；因此只给这张图，任何算法都无法对两个世界同时还原正确绑定。这是信息论上的不可辨识性，**不是实体误并自然发生率，也不是两个世界运行LLM后的问答准确率**。假设两个世界等概率，图单独在这种二选归属上最多平均50%；该50%是推导的上界，不是实测QA得分。

同时保留原始chunk内容后，用确定性JSON读取器即恢复12/12世界的来源归属，不依赖答案标签。JSON结构是合成夹具，本轮没有证明自然语言chunk能无误重抽取；但这足以说明保留底层记录可消除所演示的不可辨识性。

### 7.2 当前实际存储审计

LiHua图：2241节点、3436条边，无向图；516文本块。470条边关联多个chunk，缺失来源块引用 **0**。边字段为description/keywords/source_id/weight；块字段为chunk_order_index/content/full_doc_id/tokens。470不是冲突或误并数量，source_id是文本块ID，也不能直接当作独立知识源ID。

原生图对描述与source_id分别聚合、以端点保存无向边，缺少逐断言的端点/方向/描述/来源配对。原始KV块仍保留content和full_doc_id，故不能将单图投影的不可逆等同整个MiniRAG持久化流程不可逆。由自然语言文本重抽取可能昂贵且不精确，这个成本本轮尚未测定。当前LiHua没有跨独立KG的自然对齐及身份真值，不能拿多chunk边直接验证多源误并。

| 可访问状态 | 后修复能否识别本轮损失 | 对早治理价值的含义 |
|---|---|---|
| 完整源内事实、源实体、合并日志、可重建表示 | 本轮D与E完全等价 | 没有质量独占优势 |
| 当前MiniRAG图+实际原始chunk KV | 有回源记录；合成夹具12/12恢复，真实文本恢复率未测 | 可以研究来源保真、重建成本；不能称必然不可恢复 |
| 仅导出的融合图，逐断言绑定和原始记录均不提供 | 6/6双世界无法唯一辨识 | 属于输入信息差；晚阶段若同样保留断言绑定即可避免，不是算法胜利 |

若比较“早处理看完整来源”对“晚过滤只看单图”并宣称早处理优越，就混淆了信息可用性与处理时机。本轮没有用这种不公平差异计入C/D/E结果。

## 8. 下游问答、拒答和证据支持性

本轮未观察到完整来源条件下无法修复的结构性证据损失，未触发新LLM问答。**本轮Answer EM/F1、实际拒答率、生成答案证据支持率均为未测，不填0，也不由Context Recall推算。** 表中Context是源事实完整证明保留率。对于错误链，源内每条事实可以正确，但跨源中间身份不成立，链不能支持原问题答案。没有完整证据只说明检索不足，并不自动意味着模型会拒答。

上一轮6个合成问题的缓存Reader实验仅作为历史记录，不合并到本轮统计，不用来证明自然多源场景或不可逆污染。若未来取得自然误并和经强后修复仍丢失正确证据的可重复案例，再做有限配对Reader验证。

## 9. 成本、失败模式与限制

本轮源事实+问题离线编码每轨144项，共288项；模型/输入/向量哈希及实测编码耗时见各轨 `embedding_manifest.json`。BGE直接复用上一轮缓存，本轮新BGE推理0、新生成式API调用0、付费API token成本0。Context的实际分词长度与每题候选读取量在selections/metrics逐项保存；候选上限2、事实上限2和token上限2048均用断言校验。

D/E同样扫描全部拟合并对、使用同一检测谓词；每配置检查次数和实测检测耗时记在选择结果。D允许回源、重建拓扑和重新平均节点表示，这些有实际额外计算；没有将其计成免费检索，也没有测得可泛化的端到端加速比。源向量缓存、CPU线程4、模型eval，记录模型快照；排名由确定性分数和路径ID打破平局。

主要限制：①自然错误确认0，未验证自然污染链；②OpenEA不代表独立采集知识，DBpedia/WD有共享Wikipedia来源；③真实轨只是小片段，缺乏跨源可比键；④每题至多两条两跳链，K=2覆盖全部，不代表高分支多跳图；⑤本轮检索为显式诊断器，未重新跑MiniRAG所有原生向量/社区/摘要环节；⑥均值邻域表示不是训练后的GNN，训练污染和不可访问外部索引尚未验证；⑦Clean是构造/基准意义的正确图，未核查全部现实事实；⑧自然审计只有属性一致性，不是双盲身份审查；⑨未统一实际墙钟时间预算，不能声称早处理有生产吞吐优势。

特别失败模式：信号缺失会使D与E同样保留误并；BGE能偏爱错误链，回填扩大候选甚至降低Context正确性；C的过滤空缺不是LLM拒答；图投影歧义不能升级为全系统永久损失。源码与旧报告/数据的保护哈希全部通过，未修改MiniRAG核心或LiHua图。

## 10. 对五个科研问题的回答与建议

1. **是否存在自然发生且可核验的错误实体对齐？** 文献有跨LOD误用sameAs的例子；本轮没有核实具体自然DBpedia↔WD错边，确认0条。对于本项目要求的现实样本，证据仍不足，不能回答已验证存在。
2. **误并是否造成常规后过滤不能恢复的证据损失？** 在Top-1固定候选中有，合成50%、真实事实注入轨37.5%漏掉正确证明；但它是条件于候选预算的不可见，不是底层事实消失。K=2固定候选强过滤或允许回源重检索均可达到早处理的结果。
3. **强后修复能否消除影响？** 本轮能消除早/晚时机差异；不能清除所有错误，因为共享检测信号和重排器本身不完美。D/E残余错误相同，不能据残余错误推断必须早处理。
4. **是否存在必须在融合阶段处理的独立技术问题？** 未获证据。不可逆删除来源绑定应在删除发生前避免，但保存断言/日志即可；真实风险识别仍可延迟到查询时。可逆索引、断言溯源、修复成本是有条件的工程/研究问题，尚未构成已证实的早融合算法必要性。
5. **是否放弃“早融合优于后过滤”？** 放弃当前无条件、以质量必优为核心的版本。本轮结果与其相反：同信息、同检测、同预算下没有优势。保留一个需新证据的窄问题：真实自然误并、不可重建或严格延迟预算下，来源保真/可撤销融合是否改善质量—成本权衡。不能预先把该问题当创新成立。

**明确建议：终止当前数据上以“早融合质量优于强后修复”为目标的新模型设计；继续只做有界数据证据补齐和来源保真审计。** 下一步优先取得带历史revision、两端身份依据的自然错误对齐及其真实查询影响。若仍找不到，应转向不依赖自然误并必然性的“证据检索预算与路径验证”问题，或直接研究来源绑定存储；不要继续增加合成噪声来替代现实动机。暂不开展新LLM问答或大规模实验。

## 11. 复现与产物索引

在仓库根目录PowerShell运行；本地minirag环境、MiniLM缓存、tiktoken缓存和上一轮BGE/数据需保留。前四步离线，natural fetch是可选公网读取并会受实时数据变化影响。复现主选择时无需重抓自然证据，已有原始JSON和哈希可离线审查。

```powershell
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/run_structural.py prepare
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/run_structural.py embed
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/run_structural.py select
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/run_structural.py evaluate
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/storage_audit.py
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/build_report.py
# 可选：重新生成候选/联网核查；实时WD可能变化，不覆盖历史证据作同快照比较
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/natural_audit.py prepare
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/natural_audit.py fetch
& 'D:\Anaconda3\envs\minirag\python.exe' experiments/research_direction/structural_contamination/natural_audit.py summarize
```

核心产物（相对于 `experiments/research_direction/structural_contamination/`）：

- `runs/v1/protocol.json`：固定配置、旧源码/数据哈希；`integrity_checks.json`：校验与逐组相等性。
- `runs/v1/{synthetic,real}/input.json`：源内实体、事实、基础链接与待测附加链接；`eval_only/*_gold.json`仅评估用。
- `runs/v1/{synthetic,real}/selections.json`、`selection_seal.json`：不读Gold的选择、候选顺序、向量漂移、预算和Context事实。
- `runs/v1/metrics.json`、`evaluation_cases.json`：分比例/K/轨道指标和逐例评分。
- `runs/v1/causal_paths.json`、`representative_cases.json`：48个目标误并的新路径和6个详细案例。
- `runs/v1/natural/{candidates,review_ledger,lead_classification,fetch_log,summary}.json`及`raw/`：自然核查全过程。
- `runs/v1/storage/{collision_worlds,current_storage_audit}.json`：原生存储碰撞夹具、完整原始来源和实际LiHua审计。

报告由 `build_report.py`依据实际保存的运行结果生成；脚本断言完整证明仍存在、候选预算、D/E与K=2的C/E一致性和保护文件哈希。原生存储复现实验由 `storage_audit.py`执行。

### 独立重复执行校验

重新执行select/evaluate/storage/build四步均成功。两轨全部候选、排序、Context、漂移及预算字段逐项相同；只排除每次必然变化的实测signal_seconds。不可要求含计时字段的整个JSON字节哈希不变；每次输出均重新封存并核验。详细命令、退出码、输出和环境在 `runs/v1/reproduction_check.json`。

| 执行步骤 | 本机实测墙钟秒 |
|---|---|
| run_structural.py select | 6.048 |
| run_structural.py evaluate | 0.401 |
| storage_audit.py | 1.290 |
| build_report.py | 0.255 |

这些是整个诊断脚本的本机运行时间，不是D/E单独延迟对比；不据此声称系统级性能优势。
