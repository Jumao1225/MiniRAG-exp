# 来源与事件绑定：全637答案级对照

## Material Passport

- 运行日期：2026-10-27；模式：academic-research-suite / experiment-agent run。
- 原Hybrid与EventBinding各637题；39份新Context补生成，598份逐字复用原回答。
- Same-model automatic provisional evaluation; identical full637 packets reuse their existing valid A/B/adjudication receipts. New packets use the same rubric, model, strict witness validation and bounded recovery. Not independent human gold. This is post-hoc development on LiHua-World, not an independent test set. 39 candidate answers are generated later than the frozen baseline; server/time drift cannot be excluded. No v3/v4 answer edits are used. G1/G2 contexts are identical, so this study cannot isolate an early-fusion advantage.

|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|
|---|---:|---:|---:|---:|---:|---:|
|Hybrid|567/637|89.01%|536/637|84.14%|519/637|81.48%|
|EventBinding|568/637|89.17%|537/637|84.30%|521/637|81.79%|

任务胜题：['0', '61']；负题：['20']；McNemar精确双侧p=1.000000。

|子集|方法|ACC|完整支持率|联合率|
|---|---|---:|---:|---:|
|Multi|Hybrid|58/66 (87.88%)|89.39%|84.85%|
|Multi|EventBinding|59/66 (89.39%)|92.42%|87.88%|
|Single|Hybrid|452/506 (89.33%)|91.30%|88.54%|
|Single|EventBinding|452/506 (89.33%)|91.11%|88.54%|
|Null|Hybrid|57/65 (87.69%)|23.08%|23.08%|
|Null|EventBinding|57/65 (87.69%)|23.08%|23.08%|
|answerable_only|Hybrid|510/572 (89.16%)|91.08%|88.11%|
|answerable_only|EventBinding|511/572 (89.34%)|91.26%|88.46%|
|remaining571|Hybrid|509/571 (89.14%)|83.54%|81.09%|
|remaining571|EventBinding|509/571 (89.14%)|83.36%|81.09%|

## 口径与可追溯性

全部评分由既有严格解码器从有效原始回执重新解析。相同案例包复用原A/B及仲裁/格式恢复回执；39份新包采用相同流程。不使用v3/v4两题的局部修订标签。
这是同源自动评分的完整实验结果，不是独立人工真值；此前已发现的语义误评仍限制绝对分数。remaining571也不是独立测试集。
39题中可能有事件槽位/参与者歧义，本轮固定版本测量，不根据答案或分数回调规则。
G1与G2逐题相同，因此收益即使存在也不能归因为提前融合的独立优势。
证据：protocol.json、generation_plan.json、review_plan.json、review_reuse_manifest.json、full637_verification.json、paired_cases.json、predictions.csv。
