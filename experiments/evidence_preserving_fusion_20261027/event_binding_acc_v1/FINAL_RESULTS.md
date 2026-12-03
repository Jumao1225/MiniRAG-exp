# 全637题最终答案级实验结果

## Material Passport

- 日期：2026-10-27；模式：academic-research-suite / experiment-agent run。
- 全量：Multi66、Single506、Null65，每组637题均有有效答案和已解决评分。
- 新候选使用冻结event_binding_v2检索Context，未叠加v3/v4答案规则。
- 口径：同源模型盲化双请求、分歧仲裁、严格实际源文引文校验与统一格式恢复；属于暂定自动评价。

|方法|正确/N|ACC|错误率|完整支持率|正确且完整支持率|
|---|---:|---:|---:|---:|---:|
|Original|496/637|77.86%|22.14%|74.10% (472/637)|68.92% (439/637)|
|TinyBERT|561/637|88.07%|11.93%|83.83% (534/637)|80.06% (510/637)|
|Hybrid|567/637|89.01%|10.99%|84.14% (536/637)|81.48% (519/637)|
|EventBinding|568/637|89.17%|10.83%|84.30% (537/637)|81.79% (521/637)|

相对Hybrid：净增正确+1题，ACC +0.16个百分点；完整支持+1题；正确且完整支持+2题。
任务胜题：['0', '61']；任务负题：['20']；精确双侧McNemar p=1.000000。重复问题存在相关性，该检验仅作开发数据的描述性配对分析。

|Context变化类型|题数|任务胜题|任务负题|支持胜题|支持负题|
|---|---:|---|---|---|---|
|chunk_set_changed|7|['0']|[]|['0']|[]|
|identical_context|598|[]|[]|[]|[]|
|order_changed|32|['61']|['20']|['55', '61']|['20', '219']|

## 逐题任务胜负

|qid|题型|变化|旧→新任务评分|旧→新支持评分|
|---|---|---|---|---|
|0|Multi|chunk_set_changed|incorrect → correct|partially_supported → fully_supported|
|20|Multi|order_changed|correct → incorrect|fully_supported → unsupported|
|61|Multi|order_changed|incorrect → correct|unsupported → fully_supported|

Q20源文核对：新旧Chunk集合相同，10月5日巴萨—拜仁记录及10月26日巴萨—皇马记录都在新Context中。新回答却把前置的8月21日一般欧冠推荐讨论当作巴萨—皇马事件，给出No。该8月21日源文没有Barcelona或Real Madrid；这是目标事件替换，不是Gold证据缺失。见native_regression_audit_20.json。
Q0与Q61的消息先后方向另经本地源文核对；Q0收益伴随天气延期Chunk补入，Q61收益伴随相关证据前置。新增回答属于较晚生成批次，上述机制解释仍是案例分析，不能排除后端/时间漂移。见native_task_direction_audit.json。

## 对自动评分的源文抽查

单个原生Codex AI在不修改预测及自动评分的前提下，确认以下两个新增回答仍含时间事实错误。此为非盲开发抽查，不外推为全量错误率。
|qid|回答中的错误时间间隔|源文可算出的间隔|自动任务/支持评分|
|---|---|---|---|
|55|Four days later|2个日历日；39.5小时|correct / fully_supported|
|61|nearly two weeks|6个日历日；138.5小时|correct / fully_supported|

正确的Yes/No方向不能自动证明完整支持。若自动评分仍判fully_supported，该判定与此源文抽查存在明确冲突；本报告保留原始自动表，同时披露该冲突，不单方面改写新方法标签。见native_temporal_audit.json。

## 方法学边界

1. 相同输入的598份候选答案逐字复用既有Hybrid回执，39份变化Context在较晚批次生成；标识和参数相同，但不能排除服务后端或时间漂移。Original也是较晚补跑批次。
2. 所有相同匿名案例包复用既有有效评分；新包采用相同评分及恢复流程。没有仅给新方法重评、没有拿旧两题局部修复成绩混入本表。
3. 同源模型会出现语义误评；引文合法不等于全部推理正确。表中是完整自动实验成绩，不是独立人工真值。
4. 当前637题已经用于开发分析，remaining571并非独立测试集。G1/G2逐题Context相同，不能从本实验识别提前图融合的独立优势。
5. Faithful abstention可按原协议计Null任务正确，但不计完整支持。完整支持率以637为分母；仅可回答题的支持率另见RESULTS.md。

## 输出

- `full637_verification.json`：回执级独立重算与范围核对。
- `paired_comparison.csv`：全部637题的任务、支持胜负及增删Chunk。
- `predictions.csv` / `.json`：两组各637份真实回答。
- `final_comparison.json`：四组精确计数、差值及来源路径。
