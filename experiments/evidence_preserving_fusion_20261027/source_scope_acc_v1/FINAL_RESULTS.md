# 来源范围约束：全637同期干预对照

## Material Passport

- Prospective source-scope development trial on all637. Intervention questions receive fresh contemporaneous three-arm generations and fresh masked same-model A/B review; unchanged questions share exact cached answers/ratings. Historical569/637 is a separate comparison, not the primary within-round control. Same-model provisional AI labels, not human gold. Scope changes actual length and can restore original document chunk order; no length/position-matched control.

|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|
|---|---:|---:|---:|---:|---:|---:|
|Current|571/637|89.64%|541/637|84.93%|524/637|82.26%|
|DocScope|572/637|89.80%|541/637|84.93%|525/637|82.42%|
|StrictScope|572/637|89.80%|541/637|84.93%|525/637|82.42%|

|18题干预子集|正确/N|ACC|完整支持|联合|
|---|---:|---:|---:|---:|
|Current|17/18|94.44%|100.00%|94.44%|
|DocScope|18/18|100.00%|100.00%|100.00%|
|StrictScope|18/18|100.00%|100.00%|100.00%|

历史缓存基线569/637单独保留。本轮Current在干预题也重新生成和重新评分，不能把其变化算作范围约束收益。
历史与本轮Current的任务/支持标签变化题号：['150', '181', '254']。

- Current_to_DocScope：胜题['254']；负题[]；配对p=1.000000。
- Current_to_StrictScope：胜题['254']；负题[]；配对p=1.000000。
- DocScope_to_StrictScope：胜题[]；负题[]；配对p=1.000000。

## 资源与解释范围

619题全臂共享同输入、同回答、同标签；18题三臂同期重新生成并在新盲化namespace同批双审。分歧仲裁和失败格式恢复保留原回执。
DocScope保留原图描述，仅裁剪原文来源；StrictScope另移除无法逐断言归属目标来源的聚合图前缀。三臂目标文档Chunk覆盖相同。
范围收窄同时改变长度、文档位置，并按原文档顺序组装Chunk；无等长/等位置对照。只能解释为本轮范围控制方案的效果，不能据此归因于图结构的独立优势。
干预题均是来源地址唯一的Single局部问答；Multi跨来源检索保留，结果不支持普遍删除多跳证据。
自动评审仍可能漏判；这不是独立人工金标准。当前数据已用于开发，显著性分析为探索性，不宣称新数据泛化。
