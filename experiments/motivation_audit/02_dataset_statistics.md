# LiHua-World 数据与支持证据审计

## Material Passport

2026-10-15；本地实测，状态 **VERIFIED（离线数据统计）**。执行 `python experiments/motivation_audit/dataset_audit.py`。没有调用模型、修改语料、加载 MiniRAG 运行时或覆盖原始索引。机器可读结果为 `dataset_statistics.json`、逐题映射为 `support_mapping.json`，原文 SHA256 为 `raw_file_sha256.json`。

## 当前完成复现的识别

当前完整语料索引是仓库根目录 `LiHua-World-bge-m3/`：442 个原始 TXT 与 442 个 `kv_store_full_docs.json` 文档按 `doc- + md5(clean_text(content))` **全部一一匹配**，内容差异、遗漏原文件及遗漏索引均为 0。`kv_store_doc_status.json` 的 442 项全部为 `processed`。这是完成语料索引的直接文件依据。

`logs/Default_output.csv` 包含 637 个非空、无 `Error` 的旧答案；其每行 Question、Gold Answer 和 QA JSON 原始顺序完全一致。`reproduce/Step_1_QA.py` 默认工作目录和输出路径正是上述目录。`dataset/dataset_config.json` 中另有准备阶段的 `rag_storage/LiHua-World` 预设路径，不能据此认定它是完成复现的索引。`research/graph_replay/runs/*` 和 `research/fusion_audit/snapshot/` 是其他验证/快照版本，不能拼接成这 637 条基线的运行轨迹。

旧答案 CSV 没有 Query ID、实际路径、选中 Chunk 或完整上下文。这里通过整表原始顺序校验，才将其对应到 ID；重复问题禁止仅用 question 文本作主键。旧答案可以评估答案指标，但不能直接计算旧基线的 Evidence Recall 或复原原检索路径。

## 实际 QA 字段和数量

原 `query_set.json` 是 ID 键控对象，每项实际字段为 `question`、`answer`、`evidence`、`type`；ID 来自对象键。CSV 实际字段是 `Question`、`Gold Answer`、`Evidence`、`Type`，没有 ID 列。`prepared_queries.json` 是增加 `id` 的列表。三者的 637 条内容和顺序全部一致。

| 实际标签 | 数量 |
|---|---:|
| Single | 506 |
| Multi | 66 |
| Null | 65 |
| Summary | 0 |
| 总数 | 637 |

数据 README 描述 Single-hop / Multi-hop / Summary 三类，但实际 QA 包含 Null，没有 Summary。不能把 Null 重命名为 Summary。

637 条均有非空 Gold Answer。其中 65 条 Null 答案为 `Insufficient information`，对应 evidence=`N/A`，不是可用支持文档。572 条非 Null 有 evidence 字段，但仅 571 条可以完整解析映射；Q297 的 evidence=`What` 无法解析。全部非 Null 的原始证据引用共有 669 次，去除题内重复和无效时间戳后为 667 次，覆盖 264 个不同原始文档。数据没有 Gold Entity Path、Gold Relation Path 或句子级答题跨度标注。

## 原文、文档与 Chunk 粒度

| 对象 | 实测数量 |
|---|---:|
| 原始 TXT | 442 |
| full_docs | 442 |
| text_chunks | 516 |
| 每文档 1 Chunk | 376 |
| 每文档 2 Chunks | 58 |
| 每文档 3 Chunks | 8 |

442 个原文各有一个 `Time: YYYYMMDD_HH:MM` 头，442 个时间戳均唯一。一个时间戳通常标记**整段多轮对话/群聊文档**，不能称为一条独立说话人消息。Gold evidence 是由 `<and>` 分隔的文档时间戳。

映射链为：Gold 原始 evidence → 严格校验时间戳 → Chunk 的 Time 头（若继续块没有头，仅在同一全文档恰好一个时间戳时传播）→ `full_doc_id` → 原文内容 MD5 → TXT 路径。该映射复用 `research/graph_replay/evidence.py` 中的离线 `_chunk_index`、`normalize_timestamp`，没有参与正常检索决策。

文档级命中定义为选中该时间戳文档任意一个 Chunk。对于拆为 2–3 块的长群聊，此命中不能保证答案句出现。全部映射 Chunk 的覆盖率可作保守附加指标，但也不是句子级真值；不得混报两种粒度。

## Multi 的真实支持文档规模

| 去重后的支持原文档数 | Multi 数量 |
|---|---:|
| 1 | 1 |
| 2 | 51 |
| 3 | 6 |
| 4 | 4 |
| 5 | 2 |
| 7 | 1 |
| 8 | 1 |

66 条 Multi 全部可映射；去重后的支持文档引用共 162，平均 2.4545 文档/题。原始标注引用计数分布为 2 文档引用 52 题、3 引用 6 题、4 引用 4 题、5 引用 2 题、7 引用 1 题、8 引用 1 题。差异来自 Q73 重复标注同一时间戳。映射 Chunk 数分布为 1 块 1 题、2 块 43 题、3 块 9 题、4 块 7 题、5 块 2 题、6 块 1 题、7 块 2 题、10 块 1 题。

这是**标注提供的支持文档数**，不等于推理的最小必要支持集，也不等于必须遍历的图边数。

## 实体图与向量索引

| 指标 | 实测 |
|---|---:|
| GraphML 节点 | 2241 |
| 无向边（含自环） | 3436 |
| 连通分量 | 701 |
| 孤立节点 | 681 |
| 最大分量 | 1484 |
| 其余非单点分量 | 26、8、6 各 1 个；3 节点 4 个；2 节点 12 个 |
| 自环 | 1（`"SILICON VALLEY"`） |
| 图密度 | 0.0013689679352329954 |
| entity / entity_name 向量 | 各 2155 |
| relationship 向量 | 3436 |
| chunk 向量 | 516 |
| 向量维度 | 全部 1024 |
| 图中有实体、entity_name 向量中没有 | 86 |
| node / edge source_id 指向不存在 Chunk | 0 / 0 |
| 没有实体 source_id 引用的 Chunk | 0 |

节点实际属性：`entity_type, description, source_id`。边实际属性：`weight, description, keywords, source_id`。`source_id` 用 `<SEP>` 合并 Chunk ID；索引可回溯原文，但来源存在不代表该原文支持每条断言。

将名称仅去首尾空白与双引号可发现 18 组不同节点名；18 组全部分属不同连通分量，含 `LIHUA`/`"LIHUA"`、`JENNIFERMOORE`/`"JENNIFERMOORE"`。这只是观察性命名一致性检查，没有合并节点或改变图。其余同义名、人物同名等语义归一化不在该统计内。

## 支持文档能否通过实体关系连接

对每个 Gold 支持文档，收集 `source_id` 指向其任意 Chunk 的实体节点集合；对每对支持文档计算两实体集合间最短无向图距离。距离 0 表示共享实体；距离 1 表示两集合间存在边；不可达记为 null。该检查没有使用抽取关系的人工语义真值，**不是 Gold 图路径**，也不能替代真实查询路径使用证据。

- 66 条 Multi 中，64 条的所有支持文档对都图连通；62 条的所有支持对甚至共享至少一个实体。
- 163 个原始标注支持对中，152 个共享实体，4 个最短距离为 1，7 个不可达。去除 Q73 的自重复证据对后，独立时间戳对为 162 个。
- 存在不可达支持对的是 Q5 与 Q55，详见 `multi_support_connectivity.csv`。

Q5 的 20260214 支持文档只关联无引号 `JENNIFERMOORE, LIHUA, TRAINING SESSION, TUESDAY, WORKOUTS`；20261120 支持文档关联带引号的 `"JENNIFERMOORE", "LIHUA"` 等节点，两个来源实体集合不可达。原文确实均是 LiHua 与 JenniferMoore 关于蛋白质的对话，属于可直接人工复核的名称规范化问题。

但旧基线 Q5 已正确回答 **Yes**，并准确列出两个日期。因此，图断连并不自动导致答案失败，其他锚点和向量通道可以缓解问题；没有原检索日志，不能进一步断言是哪条通道补救。

## 可复核的真实例题与原文

完整实例（Q0、Q5、Q32、Q55、Q73、Q297）存于 `dataset_examples.json`：包括问题、Gold Answer、原始 evidence、支持文档全文、Gold 映射 Chunk 及旧生成答案。`actual_retrieved_chunks` 和 `actual_query_paths` 为 null，因为旧结果没有保存这些日志；其中 `gold_mapped_chunks` 明确不是实际检索结果。

Q0：`Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?`，Gold=`Yes`。支持时间戳 `20260121_10:00` 与 `20260701_10:00`。前者原文 AdamSmith 说 `there will be some maintenance work in the building soon`；后者 Tirion Fordring 说暴风雨令 `our construction has to be postponed`。对应原文：`week3/20260121_1000.txt`、`week26/20260701_1000.txt`。旧答案声称没有管理员的天气延期公告，答案层面与 Gold 不符；没有原检索轨迹，不能将其直接归因于图错误或证据未召回。

Q73：问题 `When does Li Hua ask Jennifer Moore about adjusting the protein in her meal plan?`，Gold=`20260122`。原 evidence 为 `20260122_15:00<and>20260122_15:00`，实际映射同一 `week3/20260122_1500.txt` 和同一 Chunk。保留 Multi 原标签统计，但真实多文档实验应单独标记它。

## 标注异常和评测约束

1. **Q297 字段污染**：Gold Answer=`To find deeper meaning and fulfillment in Westworld\t20260916_16:00`，evidence=`What`。原文件保持不动；证据指标排除整题，不将无效证据默认为零召回，也不擅自修正后混报。
2. **Q73 证据重复**：去重后只有一份文档。不能作为必须跨文档推理的案例。
3. **重复问题**：Q27/Q74、Q28/Q75 文本相同，答案也相同；总 637 条仅 635 个不同问题。按 Query ID 配对，保留原样并在统计推断中注意非独立样本。
4. Gold 中正常回答日期/时间的问题不因含时间戳被自动标为错误。完整语义标注质量尚未逐题人工评审。

旧答案的离线词汇指标重新按既有 `reproduce/evaluate_results.py::score` 计算：Multi 66 条的 EM=0，token F1=0.01952361015867117；Single 506 条 F1=0.08153543191437944；Null 65 条 F1=0.00827812498935079。生成答案很长而 Gold 常很短，词汇 F1 的量纲与既有 LLM correctness judge 差异很大；这些指标不能证明检索退化。既有语义判分可作为旧评测记录报告，但不等同人工真值。

本次统计没有访问外网。所有定位、连通性和映射数值均来自执行；后续实时干净/噪声检索的实际选中 Chunk 与路径应由独立检索实验产物补充。
