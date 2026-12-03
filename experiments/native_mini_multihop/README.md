# MultiHop-RAG 原生 MiniRAG 五组配对

索引进程由 `reproduce/Step_0_index.py` 启动，输入限于 `dataset/MultiHop-RAG/data` 下的 609 篇新闻。使用现有 Agnes、BGE-M3、原生切块、抽取和向量持久化。工作目录为本目录的 `index`，完整文档的写入进度见 `index.stdout.log`，错误见 `index.stderr.log`。

`continue_after_index.ps1` 等待索引进程退出，再执行 `paired.py all`。进入检索前核对 609 个文档 ID、块向量、图与关系向量引用，并冻结索引哈希和 405 道开发题清单。Sources 原版、三个单项及全开共五组。查询解析和完整回答按相同 endpoint、模型、提示和参数复用。对每题保留出错组，判分结果按固定的全部 405 题以及成功判分的配对子集报告。

证据指标按来源文档及完整的去空白证据句匹配单块。跨块拼合证据不计入该指标。路径读取统计包括原生 get_edge 读到的所有投票边来源，候选到最终 Sources 的差异给出实际淘汰位置。边来源命中是文档片段追踪，关系是否表达答题事实需要进一步语义核验。上下文中的每锚点三块上限维持原样。答案阶段用 Agnes 在五组应用同一语义正确性和 Sources 支持度判定。空题的合理弃答可计正确，支持度记为否。

输出为逐题 `retrieval/`、`sources.json`、逐题 `answers/` 与 `answer_summary.json`。索引工作完成之前，配对不会运行。异常退出后先检查阶段日志与落盘完整性，再续跑对应步骤。
