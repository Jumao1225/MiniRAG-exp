# MiniRAG 可重放构图实验

**从两个数据集诊断研究问题、再运行上下文事件对齐与融合，请使用 [CONTEXT_PLAN.md](CONTEXT_PLAN.md)。**该流程新增独立的 context 后端和 A/B/C_local/C 对照，不替换旧事件方案。先运行 diagnose-datasets 生成案例与人工标注表；模型步骤由明确的命令启动。

新增 A/B/C 检索与问答对照流程见 [EXPERIMENT.md](EXPERIMENT.md)，包含修正基线、事件融合及不跨文档融合的消融。本文件说明底层抽取与构图重放。

独立于基线的实验工具。实验输出限制在本目录 `runs/<run-name>/`，诊断案例在 `diagnostics/<name>/`；不会修改 `minirag/`、`reproduce/`、数据集或已有索引。

现在不需要停止、重启或改动正在运行的构图。工具开发与测试只使用合成回复，没有加载 embedding 模型、没有调用生成 API。

## 能做什么

1. 从已有 `kv_store_text_chunks.json` 冻结 chunk 内容、ID、文档归属与顺序。
2. 冻结当前抽取提示词、解析函数和合并函数，保存 SHA256。
3. 独立执行抽取并保存原始回复、gleaning 回复、规范化实体/关系、逐条来源。
4. 抽取按 chunk 原子落盘，可断点续跑；损坏或设置不一致会报错，不会默默重复写入。
5. 离线使用同一批记录重放三种构图方式，导出图、来源记录和 embedding 输入。

**不能从已经合并的图完整恢复合并前的抽取。**当前基线未安装记录器，因此后续实验需要单独抽取一次；不能声称使用了当前基线完全相同的原始抽取结果。实验内的三个版本则共享同一批记录。

## 三个版本的准确含义

| 名称 | 行为 | 用途 |
|---|---|---|
| baseline | 按冻结的原始合并函数、无序端点对及按文档插入计划重放 | 原始聚合规则对照 |
| paired | 保留逐条描述—来源记录，旧字段按配对顺序输出；沿用 baseline 类型与关系关键词、权重 | 绑定保留对照 |
| assertion | 保留每次抽取的有向关系断言，以 record ID 导出多重边；保留消息/文档元数据 | 事实记录表示原型 |

`paired` **不是完整的修正检索基线**：本工具没有改动 `path2chunk` 的三个检索缺陷。后续 RAG 对照仍需独立检索适配器，并对各实验组采用同样修复。

`assertion` **不是完成的事件融合算法**：它保留记录边界，不自动推断事件 ID、标准关系类型或事件时间。消息时间与文章发布时间被明确标为观测元数据，不能当作事实发生时间。它为后续事件/关系融合提供可重放输入。

## 现在可以查看的离线演示

`runs/demo-verified-20261012/` 使用 3 个合成 chunk，保存 6 条实体记录、3 条关系记录。baseline/paired 各有一条聚合边，assertion 保留三条断言及原始方向。

也可以生成新演示，run 名称不得与已有目录重复：

```powershell
python research/graph_replay/cli.py demo --run my-offline-demo
```

只使用 Python 标准库，不需要安装依赖。

## 基线构图结束后的真实数据流程

以下命令**尚未执行**。先等待当前构图结束，再冻结 chunk；不要把实时增长的 chunk 文件当作完整基准。

### 1. 冻结 chunk 与代码

在仓库根目录执行，把 model-label 改成实际抽取模型名称。这里标签用于实验溯源，不控制模型配置。

```powershell
python research/graph_replay/cli.py prepare --run lihua-fusion-v1 --chunks LiHua-World-bge-m3/kv_store_text_chunks.json --dataset-label LiHua-World --model-label ACTUAL_MODEL_NAME --gleaning 1
```

该步骤只读原 chunk 文件。若某个文档有多个 chunk，会按 `chunk_order_index` 排序；文档按 chunk 存储的首次出现顺序排列。baseline 重放按每个文档一次插入模拟，**不保证复现原运行的失败重试、并发顺序或重复插入历史**。

冻结后原索引或生产代码继续变化，都不会改变这个 run 的输入。对冻结文件的意外修改会被校验拒绝。

### 2. 单独记录抽取

模型调用只有显式提供 `--provider` 时才启用。现有配置可用：

```powershell
python research/graph_replay/cli.py capture --run lihua-fusion-v1 --provider reproduce.model_config:api_complete --limit 10
python research/graph_replay/cli.py status --run lihua-fusion-v1
```

`--limit 10` 指本次最多抽取 10 个尚未记录的 chunk。确认记录正确后继续：

```powershell
python research/graph_replay/cli.py capture --run lihua-fusion-v1 --provider reproduce.model_config:api_complete
```

provider 从现有 `.env` 加载模型设置，但本工具不把 API 密钥保存到记录中。调用串行执行，无 embedding 调用。它会产生新的生成调用和费用，适合在当前基线结束后运行，避免争用服务限额。

provider 接口：`async def complete(prompt, history_messages=None) -> str`；同步返回字符串也支持。resume 必须使用同一 provider 标识和冻结模型标签。provider 内部的真实部署设置应保持不变；本工具不能验证远端实际模型或随机性。

如果已有原始回复，使用离线 JSON，无需模型调用：

```powershell
python research/graph_replay/cli.py capture --run my-run --responses path/to/responses.json
```

格式：`{"chunk-id": ["首次抽取回复", "第一次gleaning回复", "后续回复..."]}`。次数与冻结的 gleaning 配置匹配；多次 gleaning 中间的 Yes/No 控制回复也按真实调用顺序记录。

### 3. 离线重放全部构图方式

```powershell
python research/graph_replay/cli.py replay --run lihua-fusion-v1 --variant all
```

replay 不导入 provider，不调用模型、embedding 或 API。不完整记录默认拒绝；只做诊断时可以明确使用 `--allow-partial`，输出会标记不完整。

CLI 在自己的子进程固定 `PYTHONHASHSEED=0`，因为原始合并函数用 set 保存来源；不改父进程环境，不接触基线进程。

已经生成的 replay 目录不会被覆盖。需要新一轮实验时准备新 run，或自行保留并清理旧的实验输出。

## 文件结构

```text
runs/<name>/
  manifest.json                  输入、配置、插入计划和源码哈希
  source/*.py.txt                冻结的源码/提示词
  chunks.json                    冻结的原始 chunk
  capture_settings.json          provider 身份标签
  extractions/chunk-*.json        原始回复与逐条抽取记录
  replays/baseline/
  replays/paired/
  replays/assertion/
    graph.json                   可审计图及记录
    graph_chunk_entity_relation.graphml
    vector_payloads.json         embedding 输入，尚无实际向量
    kv_store_text_chunks.json
    replay_manifest.json         同批抽取哈希、完整性、产物哈希
```

这些是**构图实验产物，尚不是可直接执行完整 MiniRAG 问答的索引**。尤其 assertion 的多重边需要检索适配。后续向量化必须对不同图使用同一 embedding 配置，但不需要再次抽取实体/关系。

## 验证

```powershell
python -m unittest discover -s research/graph_replay -p test_replay.py -v
```

覆盖：原始合并一致性、断点续跑、失败恢复、完整性拒绝、来源配对、关系方向、时间元数据、隐式节点、重复输出保护、越界路径拒绝及两次独立重放的产物一致性。

源码与原始模型回复可能含研究数据。实验目录是本地材料，没有自动上传或发布操作。
