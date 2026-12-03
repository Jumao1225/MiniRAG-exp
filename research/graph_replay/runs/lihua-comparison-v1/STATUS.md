# 当前实验状态

更新：2026-10-15T01:11:43.520072+00:00。共同抽取已续跑，起点 142/516；精确进度见 [progress.json](http_capture/progress.json)。

- 输入冻结：LiHua-World，516 个 chunk、637 道题。
- 单 chunk 已完整验证并导入共同抽取集，后续跳过该条。该试验累计 3 次 HTTP 尝试，其中 2 次成功、1 次超时；保留原始记录和来源链，见 approved_probe/、imports/。
- 用户已明确选择“完成剩余515个chunk”，接收地址为 https://apihub.agnes-ai.com/v1，模型为 agnes-2.5-flash，发送内容为冻结的公开虚拟聊天和相同实体/关系抽取提示词。
- 本次剩余部分预计 1,030 次基础调用，重试另计。全局请求启动间隔至少 6 秒、最多 2 个请求同时等待、180 秒网络超时，每轮最多 3 次有记录的尝试。成功回复逐轮复用，禁止重定向。
- 本次输出仅在当前隔离目录，不调用本地 embedding，不写原始基线索引或 logs/Default_output.*。启动时核对既有 7 个基线/问答文件的 SHA256，均与此前审计相同。
- 完成共同抽取后自动离线生成 baseline、paired、assertion 三种存储导出，并校验共享抽取哈希。assertion 是逐关系断言，不等同于事件识别或 C 组效果结果。
- A/B/C 及 C_local 流程已接入；离线测试覆盖抽取、来源、证据评价、问答评分及 HTTP 断点。真实 A/B/C 召回和问答对照尚未运行。
- A：原始合并与证据选择；B：修复实现缺陷与来源对应；C：B＋事件方案；C_local：同事件记录但关闭跨文档融合。
- 正式证据召回可评 571 题；65 道 Null 和 ID297 的无效证据标注排除。问答阶段保留全部题并报告标注问题。

当前任务的命令（正在运行时不要重复启动）：

```powershell
$env:PYTHONHASHSEED = '0'
python research/graph_replay/http_capture.py --run lihua-comparison-v1 --timeout 180 --interval 6 --workers 2 --max-attempts 3
```

逐 chunk 原始回复、全部 HTTP 尝试、用量及结束原因见 http_capture/requests/。结构化实体/关系仍统一写入 extractions/；来源链写入 imports/。完整流程见 [EXPERIMENT.md](../../EXPERIMENT.md)。
