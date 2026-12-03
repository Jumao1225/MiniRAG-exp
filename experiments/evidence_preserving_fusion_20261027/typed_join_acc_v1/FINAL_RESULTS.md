# Typed join全637答案级结果

## Material Passport

- 本版为已知开发失败后的冻结探索，不是独立测试。
- Full637 matched incremental automatic comparison. Exact-input answers and masked review receipts are reused, frozen full637_v2 first then completed event_binding_acc_v1; never select by grade. Five changed inputs require later-generation answers at the same provider/model/prompt/temperature/token cap. Server/time drift cannot be excluded. Post-hoc development; not independent test data or human gold. Typed source addressing can expand the original candidate pool. Earlier source-audit counterexamples remain relevant.

|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|
|---|---:|---:|---:|---:|---:|---:|
|Original|496/637|77.86%|472/637|74.10%|439/637|68.92%|
|TinyBERT|561/637|88.07%|534/637|83.83%|510/637|80.06%|
|Hybrid|567/637|89.01%|536/637|84.14%|519/637|81.48%|
|EventBinding|568/637|89.17%|537/637|84.30%|521/637|81.79%|
|TypedJoin|569/637|89.32%|538/637|84.46%|522/637|81.95%|

相对上一版EventBinding：胜题['20', '146', '219']；负题['150', '254']；精确配对p=1.000000。

|题型|TypedJoin正确数|ACC|
|---|---:|---:|
|Multi|60/66|90.91%|
|Single|452/506|89.33%|
|Null|57/65|87.69%|

## 解释边界

ArgumentOnly的缓存回放与SourceOnly/Combined的本地消融见../typed_join_v1/LOCAL_RESULTS.md。来源时间定位允许扩池，不能把它解释为同池图重排的独立优势。
只有真实输入完全相同才复用答案和评分。新输入的实际生成和严格评分全部完成后才发布此表。新增批次存在后端/时间漂移风险。
同源自动评分仍可能漏判语义错误，上一版Q55/Q61的时间间隔错误随相同回答保留，不因本次引文校验通过而消失。未放宽评分标准。
原始缓存、业务代码、旧实验不变；本版不含按qid的选择分支，不证明新数据上的泛化。
