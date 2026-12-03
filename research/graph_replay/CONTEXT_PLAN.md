# 两个数据集驱动的上下文事实融合实验

当前问题：同一事件的互补事实能否关联，不同事件的事实能否区分，关联后能否取齐带时间／角色／来源约束的证据。

本轮新增诊断案例、上下文事件抽取、规则／模型事件对齐、带簇约束的融合、实体—事件—事实—原文图导出，以及 A/B/C_local/C 对照入口。原始 MiniRAG 算法和基线目录不改；所有运行记录独立保存。没有为你执行真实模型调用。

## 0. 环境

在仓库根目录的 PowerShell 使用现有 minirag 环境。纯离线诊断只需 Python 标准库；语料分块和正式 token 预算需要该环境已有的 tiktoken；向量候选需要原有本地 embedding 依赖。

```powershell
cd D:\Assey\MiniRAG
$env:PYTHONHASHSEED = "0"
$env:PYTHONUNBUFFERED = "1"
```

下文 `python` 应指向已安装依赖的 Python；也可以全部替换为 `& 'D:\Anaconda3\envs\minirag\python.exe'`。HTTP 从仓库 .env 或环境读取 MODEL_NAME、MODEL_BASE_URL、MODEL_API_KEY；只接受 HTTPS，模型必须匹配冻结 run 的标签，禁止重定向，不记录密钥。

## 1. 先生成两个数据集的诊断包：不调用模型

```powershell
python research/graph_replay/cli.py diagnose-datasets --name context-diagnostics-v1 --per-dataset 15 --seed 42
```

输出在 `research/graph_replay/diagnostics/context-diagnostics-v1/`：

- cases_for_review.json：30 道问题、原始答案、证据原文、映射异常，只供人工审计。
- case_review.csv：填 task_kind、annotation_status、label_issue、notes。类别可用 link_same_event、distinguish_events、joint_retrieval、other。
- questions.json：仅公开问题，不含答案／证据。
- manifest.json：抽样种子、分层和已知排除项。LiHua ID2/11 因前期发现角色／日期标注问题而显式排除。

LiHua 抽 Multi，按 before/after 词面与其他 Multi 分层；MultiHop 按 inference/comparison/temporal 分层。这个小包用于发现、核查问题，不是正式总体指标，也不能把其中的金标文档当作完整检索库。

这一阶段先回答：是否确实有需要关联／区分的事实，标注是否正确，修复来源对应后是否仍有问题。

## 2. 准备独立的共同抽取记录

### LiHua：复用已有工作

先检查已有抽取。只读命令：

```powershell
python research/graph_replay/cli.py status --run lihua-comparison-v1
```

如果尚未完成，且旧任务已经退出，继续已有任务：

```powershell
python research/graph_replay/http_capture.py --run lihua-comparison-v1 --resume-failed --workers 1 --interval 10 --timeout 180 --max-attempts 3
```

**不要并发启动第二份旧抽取。** 全部 516 条完成、旧 capture 锁释放后，再复制到新实验目录：

```powershell
python research/graph_replay/cli.py fork-run --from-run lihua-comparison-v1 --run lihua-context-v2
python research/graph_replay/cli.py plan-context --run lihua-context-v2
```

fork 会验证完整性，复制冻结代码、chunk、抽取记录和查询，不复制旧事件／候选／结果。原始 HTTP 溯源留在旧 run，并在 fork_manifest.json 中记录来源。已有 516 条实体／关系抽取不会重做。

### MultiHop：从完整原始语料准备共同输入

```powershell
python research/graph_replay/cli.py prepare-corpus --run multihop-context-v2 --dataset MultiHop-RAG --model-label agnes-2.5-flash --tokenizer-model gpt-4o-mini --chunk-size 1200 --overlap 100
python research/graph_replay/cli.py plan-context --run multihop-context-v2
```

此处对全部 609 篇原始文档分块，构图不读取问题、答案或金标证据；查询和评估金标分开冻结。1200/100 是本对照的共同分块配置，不声称与历史 MiniRAG 索引逐字节一致。

下面开始实体／关系模型抽取，每 chunk 约两次基础调用。先限 2 个 chunk 检查请求与记录，再去掉 limit 继续；成功的首轮／补充轮都缓存，不因中断重新发送。

```powershell
python research/graph_replay/cli.py capture-common-http --run multihop-context-v2 --limit 2
python research/graph_replay/cli.py capture-common-http --run multihop-context-v2
```

## 3. 上下文事件记录：每 chunk 至多一次新增模型调用

以下以 LiHua 为例。MultiHop 将 run 改为 multihop-context-v2，其他流程相同。

```powershell
python research/graph_replay/cli.py capture-context --run lihua-context-v2 --limit 2
python research/graph_replay/cli.py capture-context --run lihua-context-v2
python research/graph_replay/cli.py plan-context --run lihua-context-v2
```

模型输入仅包含原文、实体、关系和文本时间。新增 frame 保存：参与者角色、逐关系 polarity/角色/证据片段、命名锚点、跨文指代表达、消息时间、报道时间和事件时间表达。所有证据必须是原文片段，关系 ID 和实体必须已存在。

代码将 today/tonight/tomorrow/yesterday 等表达与模型选择的消息／报道锚点结合，保留归一依据；没有发生时间表达时，不把消息或报道日期自动当作事件日期。范围日期、不明确的 past month 等保留未解析。模型选择锚点仍需人工审计，原文片段核验不等于语义真值验证。

输出：context_events/、context_event_settings.json；方法与 HTTP 实现快照在 context_source/；不含凭据的请求正文、原始 HTTP 回复及全部尝试在 context_http/。

## 4. 先看候选规模，再做事件对齐

```powershell
python research/graph_replay/cli.py plan-context --run lihua-context-v2
```

候选对要求不同 chunk 之间共享至少两位参与者，或共享参与者且命名锚点相同。它是可审计的候选限制，可能漏掉别名／缺失参与者的真匹配。超过 max-pairs 默认 10000 会报错，不会静默截断。

正式方法可先运行少量，再继续：

```powershell
python research/graph_replay/cli.py align-context --run lihua-context-v2 --mode model --limit 20
python research/graph_replay/cli.py align-context --run lihua-context-v2 --mode model
```

明确不同发生日／事件类别的候选由规则区分；明确同锚点、同发生日且有共享参与者的候选由规则关联；其余候选交给模型判断 same_event / different_event / uncertain，必须引用两侧原文。plan-context 会报告这部分预期调用数。

整个事件簇在合并前再次检查已知日期冲突和已有 different_event 判断，避免未知时间的中间节点把两个明确不同日期的事件串起来。uncertain 保持分开。所有原事实、方向、角色与来源保留，不生成覆盖原文的统一事实摘要。

需要纯离线规则方案时可使用 `--mode rules`；它与 model 模式是不同实验设置，切换需新 fork，不能混入同一个 run。

## 5. 导出构图结果与人工事件对标签

```powershell
python research/graph_replay/cli.py build-context-graph --run lihua-context-v2
python research/graph_replay/cli.py export-context-pairs --run lihua-context-v2 --sample-size 100 --seed 42
```

context_graph/graph.json 保存实体、融合事件、逐条有向事实和原文来源及其连边；context_fused_events.json 保存全部簇成员和被簇约束拒绝的合并。

context_pair_review/pairs_for_review.json 不含模型判断；labels.csv 填 same_event / different_event / uncertain 和 reviewed=yes。人工标签仅用于下面的评价，构图、模型事件对齐和检索均不读取它们。

```powershell
python research/graph_replay/cli.py score-context-pairs --run lihua-context-v2 --labels research/graph_replay/runs/lihua-context-v2/context_pair_review/labels.csv
```

指标是**候选集合内、人工已审查事件对**的最终簇 precision/recall/F1。未审查不冒充真值；人工 uncertain 不进入二分类分母。该结果不衡量候选生成漏掉的真匹配。

## 6. 四组共同候选、同预算的证据检索比较

先生成一次共享向量候选：每题一次解析，本地 embedding 缓存。此时才需要 embedding 运行环境与设备资源。

```powershell
python research/graph_replay/cli.py capture-candidates --run lihua-context-v2 --query-provider context_http:complete --embed-provider reproduce.model_config:local_embed --embedding-label bge-m3 --top-k 60
python research/graph_replay/cli.py compare --run lihua-context-v2 --event-backend context --groups A B C_local C --tokenizer tiktoken:gpt-4o-mini --context-budget 4000 --chunks-per-seed 3 --final-chunks 30
```

| 组别 | 内容 | 解释 |
|---|---|---|
| A | 原始合并＋原始证据选择 | 共享候选条件下的原实现对照 |
| B | 来源配对＋实现修复 | 排除 bug／来源错配 |
| C_local | B＋上下文事件，但不跨文本融合 | 事件抽取／结构化的收益 |
| C | 同一批上下文事件＋事件对齐融合 | C_local→C 才是融合增量 |

检索仍在同一实体／路径候选拓扑上读取构图时生成的事件视图，隔离证据选择差异；不是改变了拓扑以后再宣称完整系统优于原版。上下文图导出用于审计和后续适配。没有事件的关系原样保留，不强迫所有事实属于事件。

comparison/<group>/metrics.json 提供消息／文档级平均标注证据覆盖、全部标注证据找齐比例和分题型结果；A_vs_B.json、B_vs_C_local.json、C_local_vs_C.json 和 B_vs_C.json 提供增量与逐题对照。它们不是自动得到的语义事实召回，也不把所有非金标 chunk 当作错误事件。先审查 C_local→C 的增加与退步案例。

## 7. 证据效果确认之后再评价问答

```powershell
python research/graph_replay/cli.py answer --run lihua-context-v2 --provider context_http:complete --model-label agnes-2.5-flash --groups A B C_local C
python research/graph_replay/cli.py judge-answers --run lihua-context-v2 --provider context_http:complete --judge-label agnes-2.5-flash --groups A B C_local C
python research/graph_replay/cli.py summarize-answers --run lihua-context-v2 --judgments A=research/graph_replay/runs/lihua-context-v2/comparison/answers/A.semantic.jsonl B=research/graph_replay/runs/lihua-context-v2/comparison/answers/B.semantic.jsonl C_local=research/graph_replay/runs/lihua-context-v2/comparison/answers/C_local.semantic.jsonl C=research/graph_replay/runs/lihua-context-v2/comparison/answers/C.semantic.jsonl
```

每组每题还需要一次回答和一次判分。不要把这一步与事件构图打包盲跑。保留原始金标和错标审计，Null 使用明确的正确拒答规则；共同模型判分仍需要人工抽查。

## 运行与研究边界

- HTTP 只在相应命令明确启动时发生，默认单请求、10 秒启动间隔、每次执行至多 3 次新尝试；429/503 冷却 60 秒，所有尝试落盘。成功或截断回复先保存；截断回复会停止并在续跑时继续要求检查，不静默重抽。
- 同一命令可断点继续；不要并发启动同一 run 的相同步骤。改变模型、提示词或方法代码需新 fork，不能混合实验设置。
- 当前原型按单次活动的发生日约束融合；多日活动、同日多次相同活动、复杂相对时间、别名共指尚需通过诊断案例改进。规则／模型判断是待评价方法，不是自动产生的事件真值。
- 正式效果以真实运行产物为准。离线测试和诊断样本不提供方法有效性结论。

验证命令：

```powershell
python -m unittest discover -s research/graph_replay -p "test_*.py"
python research/graph_replay/cli.py context-demo --run my-context-offline-demo
```

context-demo 使用合成文本和离线回复贯通抽取、上下文事件、相对时间、融合、图导出和四组检索；使用词面诊断候选，不调用 API，也不代表真实效果。run 名称需未使用过。
