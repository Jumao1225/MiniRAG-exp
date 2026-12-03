# 三组对照：先验证证据，再验证回答

2026-10-15 新增数据集诊断与上下文事件方案，分阶段运行命令见 [CONTEXT_PLAN.md](CONTEXT_PLAN.md)。本页保留旧事件后端的说明；新方案须显式选择 `--event-backend context`，不要将两种设置混在同一 run。

本轮真实输入已冻结到 `runs/lihua-comparison-v1/`：516 个 chunk、637 道题。生产索引 `LiHua-World-bge-m3/` 和已有问答结果保持原样。

## 实验组

| 组 | 使用的构图及证据选择 | 回答的问题 |
|---|---|---|
| A | 原始聚合规则＋原始 path2chunk | 原实现行为 |
| B | 描述—来源配对＋修正证据累加、缓存与来源选择 | 实现修复提供多少收益 |
| C | B＋有原文支撑的事件分组、保守跨文档融合和事件证据选择 | 事件方案整体是否有额外价值 |
| C_local（消融） | 与 C 使用同样的事件抽取，但关闭跨文档融合 | C 的收益是否来自融合本身 |

B 每个节点或边内按唯一来源计票，不让 gleaning 的重复记录增加票数；跨节点、边和路径的独立贡献继续累加。一个来源多段描述时，以最佳匹配描述确定该来源的查询相关性。

**A 是共享候选条件下的原始证据选择对照，不是当前 74.88% 的历史完整运行的逐字节复现。**查询解析、实体种子、候选关系和直接 chunk 排名只生成一次，四组复用；所有组采用同样的 source-only 回答模板和上下文预算。这样避免查询解析随机性和不同实体摘要影响 B/C 对照。研究结论首先限定于证据选择阶段。

C 在 B 的实体拓扑上提供事件证据视图，保留原文、断言方向和来源；未归入事件的事实继续保留。不是改变拓扑以后再用另一套检索器。它是待验证的事件方法原型，不能据此宣称事件融合已经有效。

## 事件规则与边界

每个 chunk 的模型输出需要引用已有关系 record ID，以及原文中的证据片段。时间只能采用证据片段中的明确发生时间，不能单独从消息头或文章发布时间产生事件时间。

只有显式事件标识、绝对日期表达和参与者集合都一致，才启用跨文本聚合；缺少条件时保留为局部事件。泛称 dinner、meeting、bread delivery 等不作为强事件标识。不同事实和来源始终保留，不用一个新摘要覆盖它们。

这是保守启发式，不是事件同一性证明。模型仍可能把错误关系归入同一事件，需抽查事件簇，报告跨文档融合实际发生的数量。C_local 不需要额外模型调用；如要把收益归因于融合，必须比较 C 与 C_local。

## 评价指标

先报告：

- 平均标注证据覆盖率 `average_recall`；
- 全部标注证据找齐比例 `all_evidence_success_rate`；
- Single/Multi 或 inference/comparison/temporal 分组结果；
- 检索异常、未知 chunk、无效金标及预算信息。

LiHua 的标注对应消息时间，MultiHop 对应文档 URL，因此上述主指标是**消息／文档覆盖**，不是答案句或事实语义召回。额外提供所有映射 chunk 的保守覆盖诊断，不把它当作事实标注。

LiHua 原始 637 题中，65 道 Null 不计入证据召回，ID297 的 `What` 证据无法解析，因此当前可评 571 题。无效金标不会被缩减成较小的金标集合。Null 仍保留在后续问答评价。

问答阶段使用共同生成提示词、模型与参数，再用共同 1/0/-1 rubric 判分，明确“Null 的正确拒答为 1，答案存在时拒答为 0”。保存原始判分和理由；模型标签和 rubric/settings 哈希必须一致，不能混用旧评判结果。已知数据错标仅作审计标记，不自动修改原金标。

## 运行命令

在仓库根目录运行。使用现有 minirag 环境；模型标签是溯源信息，不会替换 `.env` 中的实际模型配置。模型、embedding、提示词和代码变化会使续跑校验失败。

```powershell
$py = 'D:\Anaconda3\envs\minirag\python.exe'
```

### 1. 共同抽取记录

输入已经冻结，无需再次 prepare。本轮用户已完成单 chunk 验证，并明确批准剩余 515 个 chunk 的共同抽取。正在使用标准库 HTTP 程序，避开现有包装器内的无限连接重试：

```powershell
$env:PYTHONHASHSEED = '0'
python research/graph_replay/http_capture.py --run lihua-comparison-v1 --timeout 180 --interval 6 --workers 2 --max-attempts 3
```

此程序限于本轮冻结的 LiHua 输入、`https://apihub.agnes-ai.com/v1` 和 `agnes-2.5-flash`，禁止重定向。全局相邻请求启动至少相隔 6 秒，最多 2 个请求同时等待，每轮最多尝试 3 次。只有传输超时、连接故障、408/429 和部分 5xx 自动重试；所有尝试先落盘，返回内容立即保存。已成功的首轮和补充轮均直接复用，不因后续解析失败重新调用模型。

进度见 `runs/lihua-comparison-v1/http_capture/progress.json` 和 `progress.log`，逐 chunk 原始回复及尝试记录见 `http_capture/requests/`，结构化记录仍统一放在 `extractions/`。先确认原进程已经退出，不能并发启动第二份任务或直接删除活动锁。

2026-10-15 核查：前次任务停在 142/516，连续连接失败使 4 个 chunk 耗尽原有尝试次数。使用以下显式续跑命令，给尚未完成的每一轮至多 3 次**新增**尝试，同时保留全部历史请求、原设置与已成功的回复：

```powershell
$env:PYTHONHASHSEED = '0'
$env:PYTHONUNBUFFERED = '1'
python research/graph_replay/http_capture.py --run lihua-comparison-v1 --resume-failed --workers 1 --interval 10 --timeout 180 --max-attempts 3
```

续跑仅可调整传输参数；冻结文本、模型、来源代码和两轮提示词不变，旧回复仍逐项核对请求哈希。新增尝试的配置、代码哈希、旧进度及旧请求文件哈希保存在 `http_capture/resumptions/`。429/503 会全局暂停至少 30 秒，并遵循最长 600 秒的 Retry-After。后续重试间隔改为 15/30 秒。命令结束时自动生成离线核验报告；无需另起核验进程。

本次剩余部分预计 1,030 次基础调用，重试另计；先前的单 chunk 试验已有 3 次 HTTP 尝试。完成后自动离线生成 baseline、paired、assertion 三种图导出。assertion 是逐关系断言存储，**不是已经完成事件识别的 C 组**。本次不启动事件抽取、查询解析、问答或判分，也不进行本地 embedding。

本轮另有一次性的本地核验进程等待该任务结束，随后检查全部请求回复、结构化记录、导入来源和三种图文件的哈希，生成 `http_capture/audit.json` 与 `http_capture/REPORT.md` 并更新 `STATUS.md`。它不发起任何网络请求。如果只需重新执行离线核验，可在捕获任务结束后运行：

```powershell
python research/graph_replay/finalize_capture.py --run lihua-comparison-v1
```

其他数据集使用通用录制器，先检查少量记录，再继续完整抽取；续跑跳过已完成的 chunk：

```powershell
& $py research/graph_replay/cli.py capture --run lihua-comparison-v1 --provider reproduce.model_config:api_complete --limit 10
& $py research/graph_replay/cli.py status --run lihua-comparison-v1
& $py research/graph_replay/cli.py capture --run lihua-comparison-v1 --provider reproduce.model_config:api_complete
```

516 个 chunk 首次完整抽取在 gleaning=1 时预计 1032 次生成调用（每个 chunk 首次抽取＋一次补充）；失败重试会增加请求数。完成后不因更换融合策略而重复抽取。

### 2. 共同事件记录

```powershell
& $py research/graph_replay/cli.py capture-events --run lihua-comparison-v1 --provider reproduce.model_config:api_complete
```

至多每个 chunk 一次额外生成调用。所有输入仅包含原文和抽取记录，没有问题答案或标注证据。

### 3. 共同查询与向量候选

```powershell
& $py research/graph_replay/cli.py capture-candidates --run lihua-comparison-v1 --query-provider reproduce.model_config:api_complete --embed-provider reproduce.model_config:local_embed --embedding-label bge-m3 --top-k 60
```

查询解析每题一次，生成候选后所有组共享。embedding 结果按输入内容缓存，使用当前本地配置。候选只看 `queries.json` 中的 ID 和问题；金标独立存放到 `evaluation_queries.json`，仅在评估时读入。

该步骤需要本地 embedding 计算资源，不应与其他正在运行的本地模型作业争用。`--lexical-diagnostic` 仅用于离线联通性测试，不能当作原版 embedding 检索结果。

### 4. 完整证据召回对照

必须先完成所有事件记录，再一起比较：

```powershell
& $py research/graph_replay/cli.py compare --run lihua-comparison-v1 --groups A B C C_local --tokenizer tiktoken:gpt-4o-mini --context-budget 4000 --chunks-per-seed 3 --final-chunks 30
```

四组同样的上下文 token 预算。`whitespace` 计数只适合离线演示，不能当作 tokenizer 的精确 token 数。默认不截断候选路径；若为性能设置 `--max-paths-per-seed`，四组一起采用并在输出中记录。

输出：`comparison/<group>/metrics.json`、逐题检索轨迹、`B_vs_C.json`、`fused_events.json`。不要先在无事件配置下跑 A/B、再向同一比较目录添加事件方案；设置变化会被拒绝。

先分析 B→C 的增加与退步样例，以及 C_local→C 的差异。没有真实收益就不把融合写成论文贡献。

### 5. 然后生成回答并判分

```powershell
& $py research/graph_replay/cli.py answer --run lihua-comparison-v1 --provider reproduce.model_config:api_complete --model-label agnes-2.5-flash --groups A B C C_local
& $py research/graph_replay/cli.py judge-answers --run lihua-comparison-v1 --provider reproduce.model_config:api_complete --judge-label agnes-2.5-flash --groups A B C C_local
& $py research/graph_replay/cli.py summarize-answers --run lihua-comparison-v1 --judgments A=research/graph_replay/runs/lihua-comparison-v1/comparison/answers/A.semantic.jsonl B=research/graph_replay/runs/lihua-comparison-v1/comparison/answers/B.semantic.jsonl C=research/graph_replay/runs/lihua-comparison-v1/comparison/answers/C.semantic.jsonl C_local=research/graph_replay/runs/lihua-comparison-v1/comparison/answers/C_local.semantic.jsonl
```

每组 637 次生成和 637 次判分。可以只对已经审计过的固定题目子集建立单独 run；不要按哪个方法更有利来挑选题目。若使用同一模型生成和评判，要明确报告其相关偏差，补充人工检查。

## 离线验证与当前状态

```powershell
python -m unittest discover -s research/graph_replay -p 'test_*.py'
python research/graph_replay/cli.py comparison-demo --run my-new-abc-demo
```

合成演示仅验证流程、字段、缓存和指标对接，其数值不代表方法效果。真实 benchmark 的结果只有在抽取、候选、事件记录及完整检索完成后才成立。

所有新增记录均在 `research/graph_replay/runs/`，不会写入原始数据、原始基线索引或 `logs/Default_output.*`。
