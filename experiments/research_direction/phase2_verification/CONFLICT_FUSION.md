# 多源KG融合与ConflictBank原文核查

日期：2026-10-17；角色：ARS source_verification；仅验证记录，未运行本地LLM/实验、未发送数据、未派子代理。不作C/D优先级判断。下列HTML行号为本次官方页面浏览定位，章节/表号为复核入口；不以摘要推断方法。

## 1. 首选论文：未能全文验证

[Multi-source knowledge graph construction through LLM-assisted incremental fusion](https://www.sciencedirect.com/science/article/pii/S2667305326000499)：直接打开返回403。本次连摘要亦未取得，方法、数据、预算、基线和消融均**未核实**；不能据标题编写细节。转用明确允许的Wiley替代文献。

## 2. SCIMKG：确属多源科学KG融合，但效果证据有可复核风险

[Zhu & Hu, A multi-source fusion and dynamic verification framework for scientific knowledge graph construction: Methods, evaluation, and applications](https://onlinelibrary.wiley.com/doi/full/10.1002/aaai.70062)，AI Magazine 47(2), e70062，首次发表2026-05-22；出版社全文可读。核查状态：**方法重合已验证，数值效果/数据可用性待澄清**；不从期刊身份推断可信度。

- **方法**：SCIMKG Architecture / Fusion verification layer（L332–387，式13–15）：跨源实体对齐、语义/路径统计/规则三元组验证；冲突按源可信度、加权投票或人工处理。Incremental knowledge update（L429–436）：时间戳及被替代三元组归档。确与多源可信KG融合重合，并非只做QA证据检索。
- **实验**：Experimental Design and Results（L437起），SciBench自建；表5对齐及固定/学习权重，表6 ORKG/ALKG/SCICERO/MultiModal-KG，表19–20组件/模态消融；报告实体识别、关系抽取、链接和验证指标。不同资源/模块联合变化，不是同候选预算检索重排试验。
- **风险**：表4分域总量相加5.2M而总行8.2M；表6相对最强基线的增量算术不符。Data Availability（L1025–1033）链接见下，未证实对应融合数据。不可把性能数字当已独立确认结果。
- **定义边界**：式15把同实体对不同关系视为冲突；多关系可以共存，不能直接充当一般事实矛盾真值。

独立链接核验：[文中声明的数据入口](https://scibench-ucla.github.io/)实际显示“Evaluating Math Reasoning in Visual Contexts”，不是所述大规模多源KG数据。此为官方原文链接的内容错配，不据此推断作者动机。网页未提供已验证的替代下载地址。

## 3. ConflictBank：冲突行为基准，不等于KG可信融合基准

[ConflictBank: A Benchmark for Evaluating Knowledge Conflicts in Large Language Models](https://arxiv.org/html/2408.12076)，当前读到v1，2024-08-22。证据级别：作者预印本、方法与实验原文已读，未独立复现；同行评审/COI未另核。

- **构造/标注**：§2.2–2.5（L99–119），Wikidata事实模板，经对象替换、未来时间、主体释义构造错误/时间/语义冲突；LLM生成证据，以NLI和SBERT分类器过滤，抽查200例确认分类器。冲突类别由构造过程产生，非真实独立来源的可信度裁决。
- **实验**：§3.1–3.5（L120–167），12模型；比较单条反证、原证+反证及顺序；内部冲突混合比例继续预训练，每配置1.06B tokens。指标OAR/CAR/Memorization Ratio，测回答偏好与记忆/外证依赖。
- **边界**：没有融合后实体/关系真值、源可信度估计、版本更新或谱系正确率评测。可提供可控冲突压力测试，不直接证明多源可信KG融合能力；三类冲突也不能一律按“择一删除”处理。

## 4. 任务与数据目标要求（核查推论，非方向综合）

若C的目标是多源可信KG融合，则需要独立源身份、可对齐实体、带有效时间的关系、可共存/真矛盾区分、来源谱系，以及融合决策真值；评价至少覆盖对齐、正确保留/拒绝/暂缓、更新与谱系。以上是由任务定义推得的数据要求，不是声称现有数据已经具备。

若目标只是检索后回答受冲突影响，则ConflictBank更接近；其回答偏好指标不能替代KG质量。SCIMKG显示相关设计已有真实文字重合，但其数据与结果风险阻止把它当作已验证强效果证据。C/D方向尚未锁定，本记录不选择主方向。
