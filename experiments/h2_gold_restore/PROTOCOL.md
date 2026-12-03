# H2：受控补回与Placebo协议

## Material Passport

2026-10-16。原环境MiniRAG + LiHua-World；H1中最终Gold不完整的全部30题，不按生成结果筛选。原算法、原索引只读。正式计划为runs/v1/plan.json；准备期首个版本归档在runs/preflight-v0，没有执行该版本的生成。

本次由用户明确授权向https://apihub.agnes-ai.com/v1的agnes-2.5-flash发送最多90次问题与A/B/C Context。首次自动审批拒绝发生在进程启动前；用户对目的地、对话原文、模型和次数明确授权后才启动。Gold答案、组别和评判均不进入生成请求。

## 操作定义

- A：原版clean trace的Context逐字不变，新调用生成，避免把历史A答案与当前B/C拼接。
- B：保留所有原Gold Chunk，替换非Gold背景行，补入全部Gold文档尚未出现的全部索引Chunk，而不只补最短或最容易命中的片段。较短新材料使用非Gold原文前缀填充；必要时调整一个共同的非Gold平衡行。
- C：使用与B相同行号的非Gold原文前缀替换，逐行匹配B的序列化token数；共同平衡行与B相同。选取使用固定随机种子，不按回答结果搜索Placebo。非Gold不等同语义无关，可能的替代证据必须在支持性复核中披露。
- 三组均为30行Sources，Entities/问题/模板保持不变。原Gold行保持不变。Q9的20260319介绍对话、Q12的20260522施工反馈对话被源文审查认定可能提供替代支持，三组共同保护。
- 三组完整Prompt按o200k精确等token；B/C的替换行号和起始token偏移精确相同。A原文优先保持，部分题目A与B/C局部token位置可能变化，逐题记录。服务端tokenizer不可用，provider实际prompt_tokens的差异单独报告，不能声称远端token数精确相同。
- 所有补充和填充文本都是现存索引Chunk或其逐字字符前缀，不生成新事实。Sources某行可包含多个原文片段，其组成记录在contexts.json，不冒充单一原始Chunk。

## 生成

模型agnes-2.5-flash；原rag_response模板、Multiple Paragraphs；temperature=0；max_tokens=4096；每题每组一次；30×3=90次。查询顺序固定种子打乱，六种A/B/C排列各5次；最多并发2，启动间隔至少6秒。每次请求先保存started回执，返回后保存原响应、usage、finish_reason、payload哈希。失败后停止新派发，不自动重试不确定请求。temperature=0不等于完全确定；单次生成不估计同一题内的生成方差。

## 评价与推断

1. 指定主指标：复用reproduce/evaluate_results.py的原始完整答案EM和token F1，不修改规范化。主检验族为EM B-A、EM B-C、F1 B-A、F1 B-C，Holm校正。C-A作机制对照描述。
2. 对每题配对，报告改善/退化/不变及差值。按问题整体重采样，三组共享bootstrap抽样，20000次、seed=20261016，95% percentile CI；配对符号置换100000次并加1修正，双侧。CI仅描述这一选定30题队列的题目异质性，不作为跨数据集、全部66题或多次生成不确定性的保证。
3. EM/F1对长答案和短Gold存在格式敏感性。单独进行source-based任务判定和证据支持性复核，不将其包装成人工真值或独立评审。正误、弃答、部分支持、无支持和不确定分开记录；不以引用了一个Source就判充分。
4. Gold文件与真正充分证据分开：预先审查具体目标事件、日期、人物与必要事实。Q2角色/承诺措辞、Q7/Q56未出现明确blog、Q11邀请日期/冗余Gold、Q35计划会面与实际会面分别标注；主词面统计仍保留全部30题。明确充分性子集另作敏感性分析，不选择性隐藏有疑点题。
5. 所有未返回/截断/不确定状态保留；缺失不当作成功零分。完整三组统计须等90份回执齐全。置信区间、p值和案例都只由落盘结果生成。

## 复现入口

## 已授权的串行续跑审计

首次并发阶段15次成功、Q73/B一次HTTP429，用户明确授权该失败补发，将上限增至91。随后单并发、20秒最短启动间隔；累计31次成功时Q19/A发生WinError10061连接拒绝，无模型返回。2026-10-17用户明确授权“允许补发Q19/A，总尝试上限92”。两次失败均保存原始回执，不计作答案；成功请求从不重发。新授权保存在connection_retry_authorization.json。当前正式续跑入口如下，原计划和算法均不改动。

```powershell
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/resume_generate.py --send --retry-connection-failure --max-total-attempts 92 --interval 20
```

支持性复核采用完整事件匹配：只给出相同Yes/No但以错误月份或另一次事件作理由，不算任务正确。核心任务正确但有额外日期/算术错误可记task=correct、support=partially_supported；明确缺证弃答单列。所有判断附理由和原始payload哈希，非独立人工评审。

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/experiment.py prepare
# 下行会产生付费外部调用；已有成功回执跳过，故障回执不自动重试。
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/experiment.py generate --send --max-calls 90 --workers 2
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/analyze.py
```
