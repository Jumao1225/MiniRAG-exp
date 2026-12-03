# MiniRAG 原生 Sources 审计

## 来源与范围

- 修改前的 `minirag/operate.py` 与本地上游 checkout、远程 HKUDS/MiniRAG HEAD `e204d239421f45004852953679927fdf6733f236` 的对应 blob 一致。Git blob 为 `eacc33b70222665b352541da5675a90098329b8e`，SHA-256 为 `5eafd15a3a0819ee74d5e73a4d97f8fb916dabe9434b429b7f46839739cff53d`。
- 正常入口为 `MiniRAG.query → aquery(mode="mini") → minirag_query → _build_mini_query_context → edge_vote_path → path2chunk → kwd2chunk → Sources CSV`。原生回答把整个上下文交给 `rag_response`。本次改动限于 `QueryParam` 与该分支中的来源排序。使用真实原生函数和受控存储测试了 Sources 序列化。
- ACL 2026 版 MiniRAG 论文 §3 描述跨推理路径搜集文本块，§4 和表 1 使用新闻版 MultiHop-RAG。Phi-3.5、GLM-Edge-1.5B、Qwen2.5-3B、MiniCPM3-4B、GPT-4o-mini 的 MiniRAG acc/err 均值依次是 52.74/30.79、52.39/21.24、50.94/35.49、50.23/29.62、68.54/16.94（%）。论文采用 GPT-4o 语义判分，区分正确、错误与弃答，并随机化顺序重复三次。表 1 无 Agnes，也无证据覆盖指标。论文未给出可与本地开发集逐题对齐的清单。表中数值可作发表背景。 [ACL 论文](https://aclanthology.org/2026.acl-long.1721.pdf)
- 本地开发集封存清单包含 405 题（358 道有证据题、47 道空题）和 934 条标注证据，语料为 609 篇新闻。开发查询和评测文件哈希均与现有 seal 一致。本次使用开发文件和已有汇总，独立测试集继续封存。215 题 locator/v5 用 BM25、向量、RRF 和交叉编码器候选，其上下文与原生 MiniRAG prompt 不同，归为历史辅助分析。

## 独立开关与复现

| QueryParam 字段 | 默认行为的最小复现 | 单开关后的结果 |
|---|---|---|
| `mini_accumulate_path_sources` | 同一锚点的早期高分路径 A–B 和末条 A–C 均计分，末条来源进入结果，A–B 的独有来源消失 | 读已有的累计 Counter，A–B 的来源进入结果，仍保留原有预算 |
| `mini_include_all_edge_sources` | `edge_vote_path` 给 A–B–C 上两条关系投票，`[0]` 只取 A–B 的来源列表，即使第一条边本身可能已有多个来源 | 展开所有投票关系的 source_id 列表，A–B、B–C 都成为候选，已有计分仍适用 |
| `mini_isolate_chunk_bonus` | 首块命中向量候选，分数 2→20，同一路径后续无命中块也获 20，压过分数 4 的竞争块 | 只有首块得 20，后续块得原分数 2，竞争块恢复进入前二 |

开关默认均为 False。两个路径映射测试使用独立输入，避免被函数对 Path 字段的原地更新干扰。新增测试还覆盖无路径锚点的回退和原生 `minirag_query` 中关系来源进入最终 Sources 的行为。将第一条关系设为三个来源后，开启全部开关仍可因每锚点 3 块上限遗漏第二条关系的来源。共 5 项测试通过。

```powershell
& D:/Anaconda3/envs/minirag/python.exe -m unittest discover -s tests -p test_native_mini_sources.py -v
```

## 已有真实配对的适用范围

历史 LiHua-World 同索引的 66/66 题 A/B 配对仅切换累计 Counter。重新汇总现有 `evidence_loss_ablation/runs/fix-v1/paired_effects.csv` 得到：66 题的最终 Chunk 集合均变化，7 题新增 8 次标准文档命中，9 题丢失 9 次。按题计算 Recall，6 题提高、8 题降低、52 题持平。候选文档宏平均 Recall 从 0.8706 升至 0.8879，最终文档宏平均 Recall 从 0.7717 降至 0.7544，全证据文档覆盖从 36/66 降至 35/66。这里的标准单位是 LiHua 源文档，文档出现只代表来源覆盖。历史 A/D 答案试验同时改变类型匹配，无法识别累计开关的答案效果。

工作区没有找到可用的 MultiHop-RAG 原生图与向量索引或原生检索回放。现有完整顶层索引的 full-doc 文件均为 442 篇 LiHua-World 文档，上游 Qwen 工作目录的索引也是 LiHua-World。MultiHop 现有向量和轨迹属于 215 题前序工作使用的通用检索流程。当前任务要求沿用图索引，因此本次没有创建新的图索引。MultiHop 原生检索配对 0/405，三个触发率、Sources 证据增减和受影响题数均不可估计。答案配对 0/405，生成尝试 0，失败、改善和退化无可用分母。没有调用 Agnes，也没有命中可验证的原生回答缓存。

## 有证据支持的后续验证

先定位投票关系来源在哪一级落出预算。对同一条原生路径记录“投票边及其来源块 → 每锚点候选 → 最终 Sources”，并按开发集证据句及其来源文档逐题核验。这个方向来自两份证据：受控端到端复现中第二条已投票关系的来源在 3 块上限下仍能丢失，LiHua 原版轨迹中 15/66 题、17 次标准文档引用出现在锚点候选却从最终 top30 消失。LiHua 结果只定位排序阶段的文档损失，对 MultiHop 上“必要关系已找到”的语义结论仍须逐条核验。

拿到现有 MultiHop 原生索引后，可固定现有的全部 405 道开发题，先生成原版与三个单开关的 Sources，逐题记录准确证据句新增、丢失、同时发生和排序变化。答案继续使用相同题集、Agnes 和原生 prompt，缓存键覆盖 endpoint、模型、完整消息和请求参数。配对汇总保留无变化和生成失败的题。当前证据支持增加来源追踪实验，尚不足以引入新的来源配额或修改默认排序。

