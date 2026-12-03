# PAGE / PACE 原文核查记录

核查日期：2026-10-17。角色：ARS deep-research source_verification；仅核查，不作方向综合。实际浏览官方 arXiv HTML 方法、实验及相关附录；未运行代码/实验，未修改 MiniRAG，未发送数据。以下每篇为紧凑释义；非独立复现证据。三个来源均属作者预印本，同行评审状态、作者身份及 COI 未另行核实；不能将 arXiv 收录等同效果复现。S2 API 未调用（本次限定官方原文核查）。

## 1. PAGE-RAG：Provenance-Aware Graph Evidence Promotion

[官方原文](https://arxiv.org/html/2608.29753)，页首 v1 / 2026-08-30，Deng 等；不是下面 Chen 等的同名工作。

- **方法位置**：Method（HTML 无数字节号，目录第4项），Expanded Candidate Retrieval 至 Reader Context；HTML L93–150；附录 A.1–A.6，L243–393。NV-Embed-v2 扩候选→查询局部来源图→支持路径评分→最小选择；图边仅是假设。来源、特异性、hub、噪声、连贯性参与评分。
- **实验位置**：Experiments / Experimental Setup / Analysis and Ablation，L151–206，表1–3；附录B表5–6。HotpotQA、MuSiQue、2Wiki；固定最终5句或5个上游原生单元，共用 DeepSeek-V4-Pro。粒度混合表仅可成对比较。移除评分/选择及四类特征有消融。
- **对照判定**：表中有检索器、受控图、IRCoT、RECOMP和插件；未见同扩展候选池强非图 reranker 对照。固定最终单元数不等于相同候选/总计算/令牌预算。
- **边界**：正文未明确扩展池大小及各数据样本数；不能据此证明图结构优于强重排。候选外事实不可恢复。摘要与表1的平均答案增量口径不一致：表1 58→65，不能沿用摘要3.3点。

可引用核查表述：该工作将图作为查询局部支持选择结构；其固定最终阅读预算实验未单独隔离强非图重排的替代解释。

## 2. PAGE-RAG：Evidence-Grounded Adaptive Graph Retrieval

[官方原文](https://arxiv.org/html/2607.19301)，页首 v1 / 2026-07-21，Chen 等。

- **方法位置**：PAGE-RAG（HTML 无数字节号，目录第4项），三个小节，L80–161。保留原文检索底座，图为有损投影；组合路由文本/邻域/路径/社区/重排，B分配证据预算；证据不足拒答。
- **实验位置**：Evaluation，L162–214，表1–3。两书分别94/88可答、各12不可答；UltraDomain-Mix 125题、61文档、619K tokens。共用回答/嵌入模型及可支持的近似分块设置，报告查询token/延迟/构建token；并非严格等token预算。消融：No Floor、Raw Graph、No Evidence Constraint、No Structural Guidance。
- **对照判定**：有明确强非图 BDR-RAG（BM25+dense+reranking），基于相同source spans；没有证实锁定相同最终候选池的重排实验。不能写“没有强非图基线”。
- **边界**：概念书BDR可答准确率更高；MS GraphRAG全局质量更高。24个拒答题不足以证明普遍可靠性/权限安全；预算向量未提供统一数值。

可引用核查表述：该工作确有强混合检索加重排基线，但比较的是完整系统；相同源文本不等于相同候选池或计算预算。

## 3. PACE / PaceMaker

[官方原文](https://arxiv.org/html/2609.03293)，页首 v1 / 2026-09-03，Kim 等。

- **对象与方法位置**：§3.3 L119–146：PACE是合成个人知识库隐性约束评测集，3249题、185 profiles；不是一般多源事实融合。§4.1–4.5 L147–166：PaceMaker才是规划反查询、混合WRRF、kNN图BFS及LLM过滤方法。
- **预算/控制位置**：附录B L374–395：图10邻居；≤3反查询；各视图稀疏/稠密各10，融合20→种子10→5跳×3邻居→最终10。§5.2、§7.4：三模型配置；结构基线统一Qwen与NV-Embed-v2。
- **消融位置**：§7.3表4；附录D.5 L440–454、表21–22。去规划/遍历/选择；无遍历直接把融合候选给生成器，去选择直接传全部扩展候选。因此未锁定候选及最终预算。未见同候选强非图reranker对照。
- **边界**：§5以Recall/Hit/Gold及judge Pass评测；合成个人冲突任务结果不能直接推出通用事实融合优势；消融未隔离所有候选暴露/过滤差异。

可引用核查表述：PACE评测个人上下文中的隐藏请求冲突；PaceMaker组合检索规划、图遍历与证据过滤，现有消融不足以单独证明图结构胜过同候选强重排。

## 阅读审计

精确核查位置以上述稳定arXiv ID、页首版本、章节名称、表号和本次浏览器HTML行定位；原网页未显示数字的PAGE章节不臆造数字。结论中的“未见”仅指已核查正文/相关附录，非证明整个研究领域不存在。官方作者代码链接只作后续入口，本次未读实现：[Deng PAGE-RAG](https://github.com/denghk666/PAGE-RAG)、[Chen PAGE-RAG](https://github.com/CXY0112/PAGE-RAG)、[PaceMaker](https://github.com/p2chp2t/pacemaker)。
