# H3答案验证与研究分析协议

## Material Passport

2026-10-17。用户明确要求执行已备H3计划中295个未完成去重请求，保持参数，复用已有上下文和响应。原计划只读，SHA256绑定。新结果保存在本目录，最终报告保存到experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md。MiniRAG、索引、检索、H1/H2及H3离线选择结果不修改。

## 生成

325种唯一payload，330个题×方法逻辑结果。30份已有响应按完整payload哈希复用；新请求295份。https://apihub.agnes-ai.com/v1，agnes-2.5-flash，temperature=0，max_tokens=4096，原Prompt逐字不变。新请求固定种子20261017打乱，单并发20秒启动间隔。每次先落盘started，再保存完整原始响应、usage、finish reason、时间；失败保留，不自动重试同payload。超时180秒/请求，总运行硬上限3小时。成功从不重发。旧响应与新响应的会话差异单独披露。

## 盲化复核

新评审不继承H2非独立判定。为每个唯一payload分配与方法、qid无编码关系的随机case_id；评审输入仅含问题、答案、实际Sources、原Gold参考及其源文，不含方法名、排序分数、离线Recall、既有判分或总体效果。密钥映射不交给评审。相同输入共享响应及判定，最终还原330逻辑项。内容本身可能暗示选择策略，不能宣称完全双盲或人类独立评审。

task_verdict：correct / incorrect / partial / abstain / uncertain。correct要求中心答案、目标人物/事件及比较正确；不能仅碰巧匹配Yes/No。partial为多项回答不完整或只匹配较泛的事件。uncertain用于源文/问题/Gold矛盾无法定论；不强迫跟随Gold标签。

support_verdict：fully_supported / partially_supported / unsupported / faithful_abstention / uncertain。fully_supported要求实际Context支持全部实质性事实断言；计划不能当作已发生，不以缺证当作事件不存在，精确日期和数值错误可降为部分支持。task与support分开，忠实弃答不算答对。每项必须有源文见证及理由。

尽可能采用独立上下文的第二次复核；报告实际覆盖率、一致率和分歧处理，不把同模型多上下文当作独立人类真值。没有独立复核的项明确标注。

## 指标与统计（在新答案总体评分前固定）

全部66题为主队列；H1失败30题为预定义子组。复用原完整Answer EM/F1；另报告上述task_correct、fully_supported_answer、correct_and_supported、Gold文档macro/micro Recall、证据完整题和弃答/不确定计数。

四个新选择器各对Original作配对比较。确认性主检验族为4方法×task_correct与Answer F1共8项，Holm校正。完整支持性4项另作次级Holm族。correct_and_supported和30题子组为探索性。按问题配对bootstrap20,000次95% percentile CI；二值率用精确McNemar/双侧符号检验；F1用100,000次配对符号置换，seed20261017。区间未多重校正，不将其排零当作Holm显著。不得据此宣称跨数据集泛化。

## 失败机制

分别统计五方法共同Gold不完整、共同任务未答对、共同未正确且完整受支持的集合；不可混同。案例的缺候选/候选已有但筛掉、事件替代、时间关联、关系/因果依赖、单块不足/组合充分、标注疑点及LLM证据已齐仍错，均基于原文逐项审核。允许多标签，明确分母。参数、Gold、普通文本RAG与图特性作为竞争解释；不因H3负结果就宣称依赖建模必要。

参数敏感性如进行，仅使用既有候选作诊断，不按Gold选择新正式参数；不得将事后最优参数当无Gold测试成绩。文献必须核对正文或官方完整论文，区分已解决的问题与本实验尚未检验的差异。

## 执行与审计补充（首次答案汇总解盲前）

首次运行留下230个新成功响应、13次失败、52个未发送请求。自动审批要求目的地专项授权后，用户明确授权向https://apihub.agnes-ai.com/v1发送52个未发送payload，并对13个失败各补发一次，最多新增65次，总尝试上限308；授权绑定原计划哈希及13个失败payload。该补充不改变模型、Prompt或评分规则。

问题文本审计发现Q27/Q74、Q28/Q75为重复问题，64种唯一问题文本；Q28/Q75的五个payload精确复用。主分析保持用户指定66题口径，额外按完全相同问题文本分簇做整簇bootstrap及符号置换，保留66题加权差值。簇定义在读取方法级答案汇总前冻结；属于协议后敏感性分析，不替代预先指定主检验。所有uncertain继续按未判正确处理，额外提供其作为可能正确的上界，不事后改标签。
