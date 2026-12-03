# Motivation audit：实证运行入口

本轮完成源码审计、全量数据统计、75条自然关系初筛、66道Multi的新解析与66道干净检索，以及4题×2噪声方式×4强度×3种子的图扰动。另对每个图设置的Q0实跑错误source对照，共24次。未生成新答案、未重建冲突语料索引；相应指标N/A。

从 [06_motivation_assessment.md](06_motivation_assessment.md) 阅读结论，[case_studies.md](case_studies.md) 阅读真实案例。请求的01–06和README文件均在此目录。逐题结果为04_clean_vs_noisy.csv；图为noise_vs_evidence_recall.png/PDF。CSV只用于实测记录，没有将未执行的生成填成零。

2026-10-16追加H1删边因果核查：分别删除3条C候选及同时删除，在同一66题固定候选上实跑；完整设计、逐题结果、原文核查和适用范围见 [H1专题报告](h1_counterfactual/REPORT.md)。该更新不改变原H2/H3实验结果。

## 环境与固定配置

仓库根目录：`D:/Assey/MiniRAG`。实际Python：`D:/Anaconda3/envs/minirag/python.exe`。本轮包版本见execution_manifest.json。原始数据、索引、向量和旧答案均只读；SHA256见input_hashes_before.json、verification.json及execution_manifest.json。核心工作树原有本地修改未覆盖。

本地BGE-M3：`D:/Assey/models/bge-m3`，1024维归一化CLS，CPU，max_length=8192。生成服务（仅做本轮查询解析）：`https://apihub.agnes-ai.com/v1`，agnes-2.5-flash，temperature/seed未设（provider默认）。本轮解析固定PYTHONHASHSEED=0确定类型池顺序。原历史运行的模型、顺序和随机参数未完整留档，本实验不声称端到端重放旧结果。

## 实际执行顺序

在仓库根目录执行；所有产物只写本实验目录：

```powershell
$env:PYTHONHASHSEED='0'
$env:PYTHONDONTWRITEBYTECODE='1'
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/dataset_audit.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/natural_audit.py
```

66次查询解析已获本次会话明确授权，保存原始响应和provider usage，脚本在已有成功回执时跳过，不自动重新请求。它只发送问题及实体类型池，不发送原文、Gold或旧答案。重做API调用需要相应授权与预算；`.env`密钥从未写入产物：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/parse_queries.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/run_audit.py candidates --all-clean
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/complete_clean.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/run_audit.py batch --limit 4
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/verify_native.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/mechanism_diagnostics.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/natural_audit.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/summarize.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/write_reports.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/check_outputs.py
```

complete_clean.py只执行本地embedding和native检索，分4个进程，最多等待解析回执30分钟；不调用API。batch先复用干净轨迹，然后对24个配置分4进程运行；若worker失败会停止发新任务，不自动重试失败组。已有轨迹会复用；需要完全重跑时先在独立实验目录保留/复制当前产物，不覆盖证据。

## 真实原生函数与轨迹

run_audit.py通过AST读取当前原生_build_mini_query_context、path2chunk、评分/选择助手以及NetworkXStorage.get_neighbors_within_k_hops；不执行包级初始化、写回回调或修正版本算法。最小KV/VDB适配只回放同一批真实本地向量候选。记录器保留Path进入映射前的分数、最后路径、每锚点Chunk和完整context。零噪声和取消记录包装的native context一致性已验证。

traces/clean/<id>.json.gz含全部真实候选路径及分数（没有另造路径rank）、pairs_append、last_paths、anchor_chunks、selected_chunk_ids、final_context。traces/<kind>_<ratio>_<seed>/含配对噪声轨迹。graphs/含独立GraphML、注入清单和有序邻接快照。candidate中的entity_results/relationship_results/chunk_results来自原NanoVectorDB查询；未使用词面替代向量检索。

**轨迹权威重放方式：深复制原始GraphML加载后的内存图，再按injected_edges.json的顺序逐条add_edge。** GraphML重新序列化/载入可能改变邻接顺序，单独加载噪声GraphML不保证复现原生last-path结果。ordered_adjacency.json和replay_manifest.json用于核对；graph_order_replay.json记录实际变化节点。错误source对照使用deepcopy保留同一邻接顺序。

## 完整性、异常和未完成部分

- 最初沙箱socket拒绝记录保存在query_parsing/，未取得服务响应；授权的外部网络执行改用允许的请求通道。
- ID34曾在连接阶段被拒绝，失败回执另存，单独补全成功；没有重复请求已成功问题。成功解析66次；token统计见model_usage.json，只代表查询解析，货币成本N/A。
- 最初来源对照因Graph.copy顺序混杂失败，旧压缩轨迹后缀prior-copy-order-diagnostic保留；深复制后的重跑才进入主表。初始错误日志没有删除。
- 最终CSV由summarize.py从24份成功worker结果统一重建，区分Chunk集合与顺序变化；聚合结果可仅靠落盘轨迹复算，无API。
- 中途新增集合变化字段时，早已运行的旧父进程在CSV汇总阶段遇到字段不一致；24个原生实验worker均成功。后处理统一字段后重新生成CSV，并以final_checks.json核对124条完整记录；该导出异常不记作检索失败。
- 75条关系判断来自单agent初筛、含定向层，尚无人类裁定，不估自然错误率。原语料冲突不是穷尽式事实对标注。
- H3只完成原文候选审计、明确冲突fixture、A/B/C处理臂及调用预算。独立污染索引、回答生成、多Benchmark验证尚未执行。
- 新答案EM/F1、答案正确→错误转移、答案冲突识别率和新生成token均N/A。旧答案另算词面指标，不能填入本次配对表。

最终输入完整性与运行清单见execution_manifest.json。若原始索引、候选或源码哈希变化，不应静默复用旧trace；建立新的实验目录并保留本轮数据。
