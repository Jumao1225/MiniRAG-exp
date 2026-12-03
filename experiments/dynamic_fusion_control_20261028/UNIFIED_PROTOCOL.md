# 两类证据单元的预算选择 v1

## Material Passport

2026-10-28；academic-research-suite / experiment-agent；探索性开发。同一637题此前反复分析，不作为独立测试。

只复用已封存的turn_binding_v2直接话轮候选和replyv2相邻问答/显式对象锚点候选，不读取Gold、残差、probe、答案或评分。候选重用不是新检索召回；原Sources完全不变。

三组统一紧凑渲染：DirectOnly按旧直接候选排名；ReplyOnly按冻结问答候选排名；Unified先尝试各通道第一名（直接、问答），再按rank交替填充，最多三个组。同一回复话轮不重复抢占组配额；同一原文坐标和说话者的原文片段只显示一次。组内锚点、提问、回复不可拆开装入；全部新增信息计入原Bq。无法装入的组跳过，最终无可行组则保留原B。另保留SourceOnly和B对照。

配额和优先次序在本次输出前冻结，不按qid/Gold指定保留或排除。该预留两类单元的策略是开发性设计，不宣称最优或独立新图算法。FlatUnified与GraphUnified共用相同候选/约束；不能给后处理人为截断候选，若同输入不重复Reader。

所有637题和新视图均需原文坐标、身份头、可见Chunk和token预算核验。选择封存后用既定17个事实探针描述得失；这不是ACC、Recall或问题已修复。规则调整须另存版本，不能覆盖封存结果。没有新Reader时new_ACC=null。
