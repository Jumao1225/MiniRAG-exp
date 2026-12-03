# 封存结果后的语义槽抽查

## Material Passport

- 日期：2026-10-27；单个原生AI查看已封存trace和源文后的开发性核查。
- 没有独立人工双盲；没有修改选择、参数、旧评分或参考答案。
- 以下是候选槽缺陷/未知，不是已经生成的新回答的错误率。

|qid|问题槽|实际优先原文|问题|
|---|---|---|---|
|0|Adam发出即将进行的建筑维护通知|AdamSmith: ... An air-conditioner would be great for the basement. Let me check with the maintenance guy ...|说话者和maintenance命中，但空调讨论不直接见证目标建筑维护通知。原通知仍在后续填充Context中；新候选组本身不能称完整证明。|
|55|租金到期提醒|AdamSmith: Just a quick reminder that there will be a power outage today from 2pm to 3pm. Plan accordingly!|reminder、Adam/Smith及planned提示超过了对象约束，租金提醒槽被停电提醒替代。3月1日转账槽日期正确，也不能使整个组合法。|
|38|最初申请安装空调|AdamSmith: ... follow up on the air-conditioner stuffs we talked about last time ...|明确是后续跟进，不是初次申请的直接见证。后槽的working great只能证明运行状态，不能推出确切安装完成时间。|
|10|Wolfgang与LiHua讨论周日演奏曲目|ChaeSong-hwa: I'm really excited to play "Stairway to Heaven"! ... Sunday!|关键词命中包括说话者名字中的Song。单条候选不是两位目标参与者讨论特定事件的直接证明；需核实完整事件实例，不能只看词重合。|

这些问题说明本版的日期/状态优先和词法BM25仍缺少主体—动作—对象绑定与事件身份判断。它们不证明新Context一定导致错误回答，因为Context中还保留其他原文，也不证明图谱融合普遍无效。

当前可报告结果：同预算下恢复了Q0核心天气延期Chunk，Multi参考文档宏召回94.42%、完整58/66；强后修复与预索引方案637/637一致。不能报告新的完整支持率、ACC或图融合独立优势。
