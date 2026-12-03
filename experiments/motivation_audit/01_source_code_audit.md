# MiniRAG 本地源码机制核查

## Material Passport

- 日期：2026-10-15（Asia/Shanghai）。
- 范围：本地工作树、现有 LiHua-World 索引及复现配置的只读机制审计；本文件是新建产物。
- 状态：SOURCE_ANALYZED；本文件中的机制判断不是 H1/H2/H3 的数据集实验结论。
- 权威来源：本地实际源码与存储文件，不以论文描述或官方仓库布局替代当前实现。
- 操作：未调用外部模型，未修改核心代码、原语料、原索引或已有结果。
- 注意：`minirag/minirag.py`、`reproduce/Step_0_index.py`、`reproduce/Step_1_QA.py` 在开始核查时已有本地修改。以下行号针对当前工作树。

## 1. 核心判断

当前 `mini` 分支使用实体名称向量召回、实体类型、两跳图拓扑、关系向量召回命中和 Chunk 向量重合来选择证据。它保留节点和关系的来源 Chunk ID，但没有独立的事实蕴含、时间范围或跨来源冲突验证器。

特别需要纠正“错误边改变路径评分和排序”的预设：**本地实现没有对候选路径进行显式分数排序**。`path2chunk` 虽然计算每条路径的分数并累加 Counter，最终却使用循环最后一条路径的 `count_dict` 选 Chunk，而未使用累计的 `node_chunk_id`。因此后续实验证据必须区分拓扑与枚举次序变化、边来源加入、Chunk 分配和最终生成，不能把任何检索变化直接写成“路径排序被错误边扰乱”。

依据：[operate.py:1124](D:/Assey/MiniRAG/minirag/operate.py:1124)、[operate.py:1185](D:/Assey/MiniRAG/minirag/operate.py:1185)、[operate.py:1205](D:/Assey/MiniRAG/minirag/operate.py:1205)、[utils.py:404](D:/Assey/MiniRAG/minirag/utils.py:404)。

## 2. 实际文件与存储

| 对象 | 实际位置 | 代码依据 / 语义 |
|---|---|---|
| 核心调度 | `D:\Assey\MiniRAG\minirag\minirag.py` | `MiniRAG.aquery`，542–577；本地复现进入 `mini`，553–565 |
| 图与检索 | `D:\Assey\MiniRAG\minirag\operate.py` | `extract_entities`，233–408；`_build_mini_query_context`，1252–1406；`minirag_query`，1409–1479 |
| 类型和查询参数 | `D:\Assey\MiniRAG\minirag\base.py` | `TextChunkSchema`，9–12；`QueryParam`，18–45 |
| 图存储 | `D:\Assey\MiniRAG\minirag\kg\networkx_impl.py` | `NetworkXStorage`，70；读 GraphML，72–75；载入路径，132–141 |
| 向量存储 | `D:\Assey\MiniRAG\minirag\kg\nano_vector_db_impl.py` | `NanoVectorDBStorage`，75；文件路径，85–90；查询，137–156 |
| KV 存储 | `D:\Assey\MiniRAG\minirag\kg\json_kv_impl.py` | `JsonKVStorage`，67–82 |
| 当前图 | `D:\Assey\MiniRAG\LiHua-World-bge-m3\graph_chunk_entity_relation.graphml` | 实际 GraphML 声明 `edgedefault="undirected"` |
| 原文与 Chunk | 同目录 `kv_store_full_docs.json`、`kv_store_text_chunks.json` | Chunk 包含 `tokens/content/full_doc_id/chunk_order_index`，`base.py` 9–12；写入见 `minirag.py` 489–505 |
| 向量索引 | 同目录 `vdb_entities.json`、`vdb_entities_name.json`、`vdb_relationships.json`、`vdb_chunks.json` | 各命名空间初始化见 `minirag.py` 273–298 |
| 复现入口 | `D:\Assey\MiniRAG\reproduce\Step_1_QA.py` | 默认工作目录和 QA 路径，22–26；实际调用，85–89 |
| 模型配置 | `D:\Assey\MiniRAG\reproduce\model_config.py` | 本地 `.env`，20–23；本地 Embedding，37–65；API，68–86；实例化，89–102 |
| 现有结果 | `D:\Assey\MiniRAG\logs\Default_output.csv` | 原始三列 Question/Gold Answer/minirag，QA 脚本 60、94 行；没有保存检索轨迹 |

图文件名虽然包含 `chunk_entity_relation`，当前 GraphML 节点字段为 `entity_type/description/source_id`，关系字段为 `weight/description/keywords/source_id`。当前源码把 Chunk 以 KV 与向量记录保存，通过 `source_id` 建立隐式实体/关系到 Chunk 的映射，**未在此流程显式创建 Chunk 图节点或实体—Chunk 图边**。相关代码是 `extract_entities` 343–406 与 `minirag.py` 489–505，而不是仅凭存储文件名判定为异质图。

## 3. 从文本到图的真实过程

1. `MiniRAG.ainsert` 把输入排队和切分，只对当前插入文档产生的 Chunk 抽取实体关系（`minirag.py` 344–392）。`chunking_by_token_size` 按 token 窗口切分（`operate.py` 36–54）；实例默认 1200 token、重叠 100（`minirag.py` 138–140），不是该工具函数单独声明的 1024/128 默认值。
2. `extract_entities._process_single_content` 把每个 Chunk 文本发送给抽取 LLM，并执行 gleaning（`operate.py` 265–287）。当前 `entity_extract_max_gleaning=1`（`minirag.py` 143），即通常每 Chunk 至少一次初抽取加一次补抽取；这不是查询阶段调用数。
3. 提示要求抽取 *clearly related* 的实体对并解释关系（`prompt.py` 13–35）。它不是“所有共现实体对一律连边”的程序规则；主题关联也可能满足提示，因此语义关联不自动等于错误事实。
4. `_handle_single_entity_extraction`、`_handle_single_relationship_extraction` 解析格式，将实体名大写并把当前 `chunk_key` 存为 `source_id`（`operate.py` 70–114）。解析器检查格式、空名称、权重数值，不检查原文是否蕴含生成描述。
5. 同名大写实体按名称合并，实体类型投多数票，描述去重排序，来源独立去重（`operate.py` 117–163）。没有上下文实体消歧或独立实体身份 ID；是否自然发生同名误合并仍需数据审计。
6. 同一实体对按 `tuple(sorted(k))` 合并（`operate.py` 338–353），关系权重相加，描述和关键词去重、来源合并（166–220）。GraphML 是无向图，`NetworkXStorage.upsert_edge` 直接 `add_edge`（224–227）；它不保存独立的有向、带时间限定的多条事实断言。
7. 关系向量内容是 `keywords + src_id + tgt_id + description`（`operate.py` 393–406），元数据仅保存起终点（`minirag.py` 288–293）。名称向量仅编码实体名称（`operate.py` 383–391）；名称加描述的实体向量虽被构建，但当前 mini 的名称锚点召回使用 `entity_name_vdb`。

**来源配对限制：**合并后的 `description` 是独立的 `sorted(set(...))`，`source_id` 是独立的 `set(...)`（`operate.py` 143–148、190–198）。两者不能可靠地按下标一一对应。`path2chunk` 1170–1178 在数量恰好相同且来源较多时却按描述相似度的索引选择来源，存在映射不可靠的机制风险；不代表已证明某道实际问题的来源选错。

## 4. 真实查询执行流程

```mermaid
flowchart TD
    Q[Question] --> A[MiniRAG.aquery mode=mini]
    A --> K[LLM: entities_from_query + answer_type_keywords]
    K --> N[最多 5 个关键词；名称向量各召回 top_k 实体]
    N --> G[NetworkX: 每个实体枚举两跳拓扑路径]
    G --> T[仅保留 20% 无路径锚点；按目标实体类型计数]
    Q --> R[关系向量召回：关键词数 × top_k]
    R --> F[任一端属于锚点或回答类型实体的关系]
    T --> V[边命中投票；记录 pairs_append]
    F --> V
    V --> P[path2chunk: 节点来源 + 第一条命中边来源]
    P --> L[当前实现最终按最后路径 Counter；每锚点最多 3 Chunk]
    Q --> C[Chunk 向量召回 top_k/2]
    C --> W[kwd2chunk: 名称相似度、第一锚点和向量重合加权]
    L --> W
    W --> S[最多 top_k/2 Chunk；读取原文 Sources CSV]
    N --> E[锚点实体描述：按相似度排序；500 token 描述预算]
    S --> X[Entities + Sources 最终上下文]
    E --> X
    X --> O{only_need_context}
    O -->|true| CT[返回上下文]
    O -->|false| B[LLM 基于问题和上下文生成答案]
```

### 4.1 锚点与两跳扩展

- `minirag_query`：取实际图的类型池，调用 LLM 抽关键词，最多保留 5 个查询实体/细节（`operate.py` 1421–1444；提示 `prompt.py` 159–175）。`only_need_context=True` 仍会先调用该关键词 LLM（1465 行在关键词与检索之后）。
- `_build_mini_query_context`：每个关键词用名称 VDB 查 `top_k`，`distance` 作为锚点 `Score`；重复锚点会由后出现的结果覆盖（1269–1287）。
- 每锚点调用 `get_neighbors_within_k_hops(key, 2)`，两跳为代码常数（1288–1292），不是当前 QueryParam 可调字段。NetworkX 从邻边扩展（`networkx_impl.py` 177–193），`merge_tuples` 防止立即重复同一无向边，无法继续时保留较短路径（`utils.py` 362–386）。这不是按关系权重寻最短路，也不是通用语义推理器。
- 无路径的锚点只保留按相似度排列的前 `max(1,int(n*0.2))` 个，有路径锚点全部保留（`operate.py` 1294–1310）。这是召回约束，可能缓解无关联实体噪声，也可能删除有用孤立实体，须实测。

### 4.2 分数真正包含什么

`cal_path_score_list` 令每路径分数第一项为路径实体与回答类型实体集合的交集数量（`utils.py` 389–413）。关系 VDB 以整个原问题查询，最多返回关键词数 × top_k；过滤后，`edge_vote_path` 对有序相邻实体对命中计数，写入第二项并记录命中的边（`operate.py` 1321–1333；`utils.py` 416–437）。

- 关系向量召回受描述与关键词语义影响，但此后投票只计起终点是否命中；不使用该关系 VDB 返回的相似度大小。
- GraphML 关系 `weight` 不参与 mini 的路径分数。`operate.py` 668 和 782 的 `rank/weight` 排序属于 local/global 路径，不能移植为当前 mini 的保护机制。
- `is_continuous_subsequence` 只认起终点的给定顺序（`utils.py` 341–359）；投票未额外检查反向关系（428 行），而底层图无向。因此反向遍历可存在路径却没有相应边投票。`merge_tuples` 的防重复检测反而检查两个方向（374–376），两者应区分。
- `cal_path_score_list` 与 `edge_vote_path` 都不排序候选路径。

**类型格式也应记录：**实际 GraphML 首节点 ID 为带引号的 `"ALICE"`，`entity_type` 为 `"PERSON"`。`get_types` 返回 `entity_type.lower()`，不去除引号（`networkx_impl.py` 149–157），而 `get_node_from_types` 将节点类型去引号后与关键词列表精确匹配，不做大小写统一（160–174）。若关键词模型原样采用类型池字符串，便可能得不到类型匹配；应报告真实 `type_keywords` 和 `maybe_answer_list`，不可把提示中存在类型池等同于该约束已有效启用。此处未调用关键词模型验证实际发生比例。

### 4.3 路径到 Chunk 的实现细节

`path2chunk`（`operate.py` 1124–1209）对每个锚点按候选路径现有顺序处理：

1. 若路径命中关系召回，用 `pairs_append` 取关系数据；但 `text_units = [...][0]` 只取第一条命中关系的来源（1132–1141）。
2. 加入起点实体来源（1147–1154），再加入后续实体来源（1156–1183）。对部分多来源实体使用词级 Levenshtein 相似度过滤（`utils.py` 466–481），这是相关性启发式，不是事实验证。
3. 每 Chunk 出现次数乘以 `scorelist[0] + scorelist[1] + 1`（1185–1188）。累计 Counter 写入 `node_chunk_id`（1189–1192）。
4. 最终却在有路径分支使用 **`count_dict.most_common(max_chunks)`**（1205–1208），其值为最后一条路径 Counter；注释行才写到累计的 `node_chunk_id`。调用处 `max_chunks=3`（1334–1340）。

这一行为有两个重要后果：

- 最后路径的同一正分数乘所有 Chunk 计数，通常不改变该路径内部 Chunk 排名；该类型/投票分数也不会作为单独的分值传入后续 `kwd2chunk`。不能仅根据有两项“路径分数”，就宣称它们实际排序了路径。
- 图邻居枚举次序和最后路径的节点来源可以影响每锚点的 Chunk 输出。错误边即使没有自己的向量或来源，只要改变可达路径和最后路径，仍可能影响检索；相反，若新增路径未改变最终相关来源，则可以没有影响。它是否影响真实查询必须由轨迹和配对结果确认。

还有两项须如实保留的限制：`already_node` 缓存按第一段描述作为键，在某些分支存为 `None`，后遇该描述的节点可能跳过来源加入（1167–1183）；所有 `source_id` Counter 统计是出现次数，不是来源可靠性或多源独立性分数。

### 4.4 最终证据与回答

`scorednode2chunk` 把关键词命中实体映射为含相似度和 Chunk 列表的条目（`operate.py` 1212–1217、1373）。`kwd2chunk` 以名称向量相似度计分，第一条锚点双倍；若该锚点的首 Chunk 出现在原问题的 Chunk 向量 top_k/2 中，乘以 10；由于变量在该列表内持续使用，后续 Chunk 也沿用增加后的分值（1220–1249）。Chunk 向量结果仅用于奖励，**不会直接并入候选 Chunk 集**（1375–1379），因此不能保证语义向量召回的正确文档一定进入 Sources。

最后最多选 top_k/2 Chunk，取 KV 内容，Sources 表只输出本次序号和内容（1387–1395），没有附带文档 ID、永久 Chunk ID、边关系说明、来源可信度、时间标签或矛盾标签。实体上下文另含名称/相似度/描述（1342–1371）。生成器接收这两张表；`rag_response` 明确要求不知道就承认、不给没有支持证据的信息（`prompt.py` 315–335）。这是有益的提示约束，但未实现机械检查或逐条引用校验。

## 5. 六个问题的回答

| 问题 | 当前实现的回答 | 直接源码证据 |
|---|---|---|
| 1. 是否把实体共现边当作事实关系使用？ | 没有程序化“共现即事实”规则。LLM 抽取“清楚相关”的实体对，可能含主题/语义关联；拓扑扩展不区分关联类型与事实断言。不能把所有这类边判为 C 类错误，也不能说存在路径就已验证事实。 | `D:\Assey\MiniRAG\minirag\prompt.py` 13–35；`operate.py::_handle_single_relationship_extraction` 91–114；`kg\networkx_impl.py::get_neighbors_within_k_hops` 177–193 |
| 2. 边是否保留原文来源？ | 是，边保存来源 Chunk ID 的 `<SEP>` 串，节点也保存；Chunk 再通过 full_doc_id 回到文档。但检索只读取部分命中边来源，最终提示未显示永久来源 ID；描述/来源没有配对结构。 | `operate.py` 103、113、181–198、215–219、1132–1141；`base.py` 9–12；`operate.py` 1387–1395 |
| 3. 路径评分是否考察原文事实支持？ | 无原文蕴含检查。类型计数、向量召回边命中、描述与问题相似度及来源频数都可能带来相关性信号，均不等同原文事实支持验证。 | `utils.py::cal_path_score_list` 404–413；`edge_vote_path` 416–437；`operate.py::path2chunk` 1124–1209 |
| 4. 是否区分实体相关性与关系真实性？ | 代码分别表示名称相似度与类型/边命中计数，但没有独立的关系真实性变量。更关键是没有路径排序，且最终每锚点取最后路径的 Counter。 | `operate.py` 1279–1292、1315–1340、1185–1208、1220–1249 |
| 5. 是否检测事实冲突/来源一致性？ | 当前执行链无专用检测。描述合并为集合串；有通用证据约束提示。虽然存在“resolve contradictions”摘要模板，其调用在节点/边合并中被注释，不能作为已启用冲突处理。 | `operate.py::_merge_nodes_then_upsert` 143–156、150–152；`_merge_edges_then_upsert` 189–220、209–211；`prompt.py` 121–126、315–335 |
| 6. 错误边何时影响最终 Chunk？ | 须触达召回锚点两跳邻域，并改变保留路径/最后路径的来源，或已在固定关系向量召回中命中并通过 pairs_append 加入边来源；再经过每锚点 3 Chunk、跨关键词加权与最终 30 Chunk 竞争。影响检索还不等于改变答案。 | `operate.py` 1288–1340、1124–1209、1220–1249、1375–1395；`networkx_impl.py` 177–193 |

## 6. 现有缓解机制与适用边界

已有机制必须纳入反例分析：名称向量阈值与 top_k 限制、两跳上限、不立即复用同一无向边、回答类型约束/计数、关系向量相关性召回及端点过滤、孤立锚点削减、部分实体描述相关性筛选、Chunk 向量重合奖励、最终 Chunk 数上限、生成时的证据约束提示。

这些机制可使远离锚点、不能形成有效路径、与固定关系向量结果不重合或来源不足以改变最终 Chunk 的错误边无影响。尤其本任务控制向量索引不变时，新加图边**不会自动进入关系 VDB 召回，也不会自动获得边投票或边 source_id 注入机会**；它仍可改变两跳拓扑和节点来源选择。应把纯拓扑扰动与已有可召回关系的错误来源扰动分开。

`entities_vdb` 和 `embedder` 虽被传入 `_build_mini_query_context`，该函数中未调用它们；不能用全实体描述向量召回替代实际名称向量锚点流程。普通 `light` 分支中按 `weight/rank` 排序和文本 token 截断的机制，同样不能当作 mini 已执行的缓解。

## 7. 实际配置与有效预算

| 配置 | 当前值 / 生效情况 | 依据 |
|---|---|---|
| 生成/关键词模型 | `.env` 的 `MODEL_NAME=agnes-2.5-flash` | `model_config.py` 73–77、89–94；只读取允许公开的配置键，未输出凭据 |
| Embedding | `D:/Assey/models/bge-m3`，本地加载，CPU，1024 维 normalized CLS | `.env` 对应键；`model_config.py` 37–65、97–101 |
| Embedding 输入上限 | 8192，由本地 tokenizer 截断 | `model_config.py` 51–54 |
| 查询模式 | mini | `Step_1_QA.py` 85–89 |
| top_k | 代码默认 60；本地 `.env` 未设置 TOP_K；当前进程继承环境仍需实验清单固定 | `base.py` 25；QA 入口未覆盖 |
| 查询关键词数 | 最多 5；可少于 5 | `operate.py` 1431、1444 |
| 名称向量召回 | 每关键词最多 60，受余弦阈值过滤 | `operate.py` 1271；`nano_vector_db_impl.py` 76–83、137–156 |
| 余弦阈值 | 默认 0.2；本地 `.env` 未设置 COSINE_THRESHOLD；应在执行时记录继承环境 | `nano_vector_db_impl.py` 76–83 |
| 关系向量召回 | 关键词数 × 60，上限 300 | `operate.py` 1321–1323 |
| 路径长度 | 写死两跳；终止分支可保留一跳路径 | `operate.py` 1291；`networkx_impl.py` 177–193；`utils.py` 384–385 |
| 每锚点 Chunk | 最多 3 | `operate.py` 1339 |
| 最终 Chunk / 向量奖励集合 | 各最多 30；最终集必须来自图锚点映射 | `operate.py` 1375–1379 |
| 实体描述预算 | 500 token；只计描述字段，非完整 CSV/prompt | `base.py` 35；`operate.py` 1364–1368；`utils.py` 189–198 |
| max_token_for_text_unit | 声明为 4000，**mini 未应用** | `base.py` 29；mini 构造 Sources 1387–1405 未截断 |
| local/global context budget | 各 4000，仅其他分支使用 | `base.py` 31–33；不能当作 mini 生效上下文预算 |
| llm_model_max_token_size | 声明 32768，但当前 API 包装没有据此限制输入或设置输出 max_tokens | `minirag.py` 168、300–305；`model_config.py` 68–78；`llm/openai.py` 93–129 |
| LLM 并发 / 请求间隔 | 本地 `.env` 为 1 / 6 秒 | `model_config.py` 29–34、94 |
| temperature / seed / 输出上限 | 当前 create_rag 与 api_complete 未显式设置；provider 默认不能视为确定性配置 | `model_config.py` 68–102 |
| 一次正常查询 LLM 调用 | 逻辑上关键词一次 + 生成一次；only_need_context 仍含关键词一次；异常可增加重试 | `operate.py` 1425、1465–1477；`model_config.py` 68–86 |
| 查询 Embedding 调用 | 每关键词名称向量一次、原问题关系一次、原问题 Chunk 一次，即关键词数 + 2；不含外部生成 | `operate.py` 1271、1321、1375；`nano_vector_db_impl.py` 137–139 |

**缓存与费用边界：**`enable_llm_cache=True` 会实例化 KV（`minirag.py` 175、237–245），但当前 `openai_complete_if_cache` 109 行直接丢弃 `hashing_kv`，没有读取或写入响应缓存，随后 123–129 行真实请求 API。本地 `kv_store_llm_response_cache.json` 文件为 `{}`。因此不能承诺复用该缓存会避免关键词/生成调用，也不能从逻辑调用次数伪造 provider token usage 或价格。每次公共 `aquery` 还会调用 `_query_done` 写缓存文件（`minirag.py` 576、579–585）；只读审计和保留原始索引的实验应避免在原目录直接实例化并运行公共查询。

## 8. 对实证设计的直接约束

1. 每个试验必须记录真实关键词、名称向量结果、枚举路径**及顺序**、类型计数、命中边、`pairs_append`、最后处理路径、每锚点 Chunk、最终 Chunk 及原文。仅记录最终回答无法鉴别机制。
2. 图扰动应保持原文、Chunk 与所有向量完全不变，并报告新增边有无进入固定关系召回、是否被拓扑访问、是否改变最后路径及 Counter。新增边的 `source_id` 无命中使用路径时，对 source_id 的修改可能根本不生效。
3. 评分比较应写成实现真正提供的计数与 Chunk 竞争，不能杜撰不存在的“前 N 排序路径”。本文件识别的最后路径行为需要独立最小复现与真实图配对才能上升为数据集实证缺陷；本次审计不修复它。
4. 不把完整最终 Sources 缺失证据误报为 4000-token 截断；mini 没有执行该预算。若 provider 上下文限制、生成截断或包装层错误发生，需单独采集，而不是归因到原算法文本截断。
5. H3 的文本冲突实验需独立污染语料索引，同时保留原始语料/图；图数据结构本身不足以断言自然聊天记录中存在同时间、同条件矛盾。
6. 全词典、原文映射与图边真实性审计属于后续数据证据；本文件只支持“有风险的机制和现有约束已识别”，尚不支持“LiHua-World 已自然暴露严重缺陷”。

