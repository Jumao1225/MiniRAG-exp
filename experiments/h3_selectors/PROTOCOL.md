# H3：无Gold证据选择对照（离线阶段）

2026-10-17。用户确认第5项采用默认定义：覆盖问题实体及候选图中直接相关实体，以单位Token覆盖增益贪心。先复用现有轨迹比较证据保留与预算；新的LLM回答实验单独准备请求计划。本阶段不发送生成、embedding或检索请求。

范围为H1全部66道多跳题；H2的30题仅作为事后报告子组，绝不作为选择器输入或调参依据。所有选择完成并落盘后，独立评价程序才读取Gold映射。索引、MiniRAG及H1/H2产物只读。

## 候选与方法

复用H1已验证的原生有效last-path Counter回放；不扩大到Counter之外的全文库。原始对照须逐项复现已存Top-30。取消Top-3时仅将每锚点Path从原3块替换为全部有效Counter按原序排列，其余kwd2chunk原式不变，包括第一个锚点加权、首块直接检索命中导致的原生score*=10行为。这是对既有实现的消融，不修复其他算法机制。

1. Original：每锚点Top-3，再原生全局Top-30。
2. Global：全部有效Counter块，原生全局排序取最多30。
3. Adaptive：总中间配额等于原sum(min(3,候选数))；每非空锚点至少1。权重w=max(anchor.Score,0)*exp(H(p))，p为该锚点正Counter权重归一化；剩余配额按w/(已分配+1)逐次分配，容量满则跳过。然后保持原生全局排序。该配额规则为本实验明确指定的实例，不冒充某篇论文的完整实现。
4. MMR：从Global候选池迭代最大化0.5*归一化全局相关性−0.5*与已选块的最大余弦相似度。余弦由已有BGE-M3索引向量计算，不重新编码；相似度负值截为0。lambda=0.5固定，不用Gold选参。
5. Coverage Greedy：种子为问题实体检索得到的现有图节点（实际有效锚点），其权重为该实体检索相似度；直接相邻节点权重为max(0.5*种子权重/sqrt(种子度数))，与种子权重取max。按候选中节点source_id出现的Chunk计算覆盖，节点权重乘log((N+1)/(df+1))+1。每次选新增加权覆盖/序列化行Token成本最大块；同分以Global相关性、原序打破。覆盖饱和后按Global相关性补足。图实体标签是既有索引信息，不是Gold支持标注。

## 两种预算口径

- fixed_30：最多30完整Chunk，不约束Token；展示单纯选择差异，同时报告实际完整Prompt长度，不能将Token增加误作同预算收益。
- token_cap：最多30完整Chunk，完整Prompt不得超过该题Original完整Prompt的o200k Token数。Entities/Prompt/问题不变，不截断块、不填充伪文本。打包以可加序列化成本预筛，在上限附近±64Token范围对拟加入块执行完整Prompt精确计数，最后再次精确校验；Original逐字保留。允许少于30块和未用预算，报告利用率，不声称组间精确等长。

MMR/Coverage在预算可行候选中迭代；Global/Adaptive按各自排序跳过放不下的块。fixed_30与token_cap结果分别报告，不能混用。

## 评价及推断

Gold仅用于事后文档级macro/micro Recall、完整题数、与Original配对的改善/退化/不变、找回/新丢Gold引用。另报告非Gold图实体覆盖、冗余余弦、文档数量、Token利用率和选择耗时。Gold完整不代表充分答案证据（沿用H2已发现标注疑点）。

主比较族为token_cap四种非原始方法vsOriginal的macro Recall差；问题级配对bootstrap20,000次seed20261017，95% percentile CI，100,000次双侧配对符号置换及Holm四项校正。固定30块及H2子组仅作描述/探索，不按结果选最优参数。任何“解决”判断须同时看平均Recall、完整题数及新丢证据，不能只看均值。

本阶段无新模型回答，不填入虚构的EM/F1或支持性分数；准备实际完整payload及可复用响应哈希，供后续生成实验审阅。

MMR公式来源：[Carbonell & Goldstein, SIGIR 1998](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)。Global/Adaptive/Coverage的具体操作定义以上文和代码为准。
