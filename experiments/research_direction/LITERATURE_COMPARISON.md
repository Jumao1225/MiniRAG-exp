# 定向原文核查与覆盖程度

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
