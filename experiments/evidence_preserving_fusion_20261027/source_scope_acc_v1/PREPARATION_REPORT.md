# 来源范围实验：离线准备完成

## Material Passport

- 日期：2026-10-27；academic-research-suite / experiment-agent。
- 全637题三组Context已封存，六项测试通过。
- 18道来源唯一的Single题进入干预，其余619题保持同输入、同回答、同评分；Multi跨来源证据不裁剪。
- 新远程调用0。当前没有新ACC、完整支持率或联合率。

## 三组

|组别|原文Sources|聚合图描述|18题本地估算Prompt总tokens|
|---|---|---|---:|
|Current|当前TypedJoin全部来源|保留|241024|
|DocScope|仅目标对话完整Chunk组|原样保留|30091|
|StrictScope|与DocScope相同|移除无法逐断言追溯的聚合图前缀|17680|

三组目标对话覆盖相同。18题的目标Chunk相对顺序均与原Context一致，其中12题原本已经位于Sources开头。实际Context长度不同，没有等长对照；新结果只能评价本轮范围控制方案，不能直接归因为图结构独立优势。

## 公平性与执行计划

- 18题三组全部同期重新请求生成，包括Current基线：54次生成。
- 18题三组全部进入新的盲化namespace同批双审：108次初评，另有冻结协议规定的有界仲裁及格式恢复。
- 旧569/637只作历史参考，不能拿它直接冒充本轮同期Current的成绩。
- 同一原模型与端点、原Prompt模板、temperature=0、max_tokens=4096；相同逐题上限Bq。
- 初评采用预先注册的indexed/schema格式，8192输出上限，解码器与标签判据不变。
- 全637配对输入、参数、预算及哈希检查已通过，证书为preparation_verification.json。

## 阻塞与授权

正式权限升级工具拒绝启动：本轮18题三组的外发范围和请求量不同于此前5题授权，审批器要求在知悉本轮具体范围后明确授权。

需要明确授权向`https://apihub.agnes-ai.com/v1`发送18题三组Context、答案与相应源文/参考证据，使用`agnes-2.5-flash`执行54次生成、108次初评及有界仲裁和无效格式恢复。价格未知。没有绕过拒绝。

具体问句、组别、目标文档、Chunk数、Prompt预算及请求指纹见input_manifest.csv / .json。
