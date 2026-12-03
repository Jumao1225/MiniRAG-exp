# 修复回执：resume 列表前缀重放（2026-11-01）

## 现象

`status.stage=index` 自 2026-10-31 23:18 重启后持续一个多小时一篇新文档也没进账：
`index/kv_store_full_docs.json` 停在 162 条、`kv_store_text_chunks.json` 停在 179 条，
`kv_store_doc_status.json` 的 SHA256 自 23:09 起未变
（`90868081f63e274103374c4f507f3ce69610c73464a652f91b9eb88cfe1fefcf`，与 `repairs/registered_hashes.json` 登记值一致）。
同期 `index/minirag.log` 每 65–80 分钟出现一次 `No new unique documents were found.` 紧跟
`Performing entity extraction on newly processed chunks`，`logs/llm_requests.jsonl` 持续以约 5.7 次/分钟增长。
累计 `No new unique documents` 9 次（23:18、00:42、02:06、03:30、04:52、06:14、07:28、08:44、09:52）。

## 根因（链条，均可在原版代码内定位）

1. `run.py` 在启动时读 `resume.json` 的 `data_path`，指向 `resume_data_stalled_request/`（323 个 .txt）。
   该目录是 2026-10-30 16:03 的“剩余快照”，当时剩 323 篇；此后又跑完了一段，
   其中前 43 个文件已经被处理并写入 `doc_status`。
2. `repo/main.py` 只有 `for WEEK in WEEK_LIST: rag.insert(f.read())`，没有跳过已处理的逻辑，
   所以每次重启都从列表第 0 个文件重新开始。
3. `repo/minirag/minirag.py::apipeline_enqueue_documents` 把已处理文档按内容哈希过滤掉，
   于是打印 `No new unique documents were found.` 并 return —— 这一步不产生任何新文档。
4. 但同一函数 `ainsert()` 的尾部（`minirag.py:361-387`）**无条件**把
   `doc_status` 中所有 `PROCESSED` 文档的全部内容重新切块并 `extract_entities`，
   不判断本次是否真的插入了东西。162 篇 = 179 个 chunk，约 2.4 次 LLM 调用/chunk，
   即每遍约 430 次请求、65–80 分钟，且抽出来全是 `entities(duplicated)`。

结论：每重启一次就以约 70 分钟/篇 的速度空转掉一个已完成的文档；43 篇里已空转 9 篇，
剩 34 篇 ≈ 40 小时纯浪费，之后才会走到第 44 个文件 `week24/20260617_1700.txt`。

## 本次动作（只动实验目录，不动 `repo/`、不动 `run.py`/`adapter.py`）

1. 从 `index/kv_store_doc_status.json`（162 条，全部 `processed`）读出已处理 doc id 集合。
2. 按 `os.walk` 原顺序遍历 `resume_data_stalled_request/`（323 个 .txt，顺序等于字典序，已核对），
   找到重叠 43 个，且恰为连续前缀（下标 0–42），与既定判断一致。
3. 新建 `resume_data_pruned_prefix43/`：仅复制剩下 280 个文件，保留 `week*/` 子目录结构与相对顺序。
   逐文件 SHA256 与原文件比对一致；清单见 `pruned_manifest.json`。
4. 备份原 `resume.json` 为 `resume.json.orig`，改写 `resume.json` 的
   `data_path`、`time`、`cause`、`remaining_documents`(280)，并新增 `pruned` 记录块；
   diff 见 `resume.patch`。
5. 登记 `repairs/registered_hashes.json`。

未改：`repo/` 全树（`source_sha256.json` 基线未动）、`adapter.py`、`run.py`、
`index/` 下任何文件、其他 `resume_data_*` 目录、其他实验目录。

## 离线校验（`validation.json`，15 项全 PASS）

`python -I repairs/20261101_resume_prefix_replay/validate_prune.py` 的结果：
源 323 个文件、walk 顺序为字典序；新目录 280 个 .txt、无杂项、walk 顺序等于“过滤后的原顺序”；
被删的 43 个是连续前缀；所有副本逐字节一致；新目录与已处理 doc id 交集为 0；
首个待处理文件为 `week24/20260617_1700.txt`。

## 续跑方式（沙箱无法启停 Windows 进程，必须由用户执行）

当前 index 子进程还在 162 篇上重抽取，先不要在向量/图写入窗口内强杀。用脚本做全套预检 + 停机 + 重启：

```
powershell -ExecutionPolicy Bypass -File D:\Assey\MiniRAG\experiments\upstream_qwen_20261029\repairs\20261101_resume_prefix_replay\restart_after_prune.ps1
```

脚本会依次：确认 280 个文件与 `resume.json` 指向一致 → 确认 `status.json` 新鲜且 `stage=index` →
确认 `status.json` 中两个 pid 确实是我们自己的 `launch_task.py` 与 `adapter.py` →
等 `index/*.json` 连续 3 分钟没被写（避免撞上写向量/写图的窗口，最多等 15 分钟）→
先杀子进程再杀父进程并确认都已退出 → 仅当 `pipeline.lock` 内容仍等于旧父 pid 时备份并删除它 →
后台重启并确认 `status.json` 出现新 pid。任何一步不符就中止且不杀进程。
回执写到本目录 `restart_receipt.json`。

若想手工执行，等价步骤为：

```
Stop-Process -Id <child_pid> -Force
Stop-Process -Id <parent_pid> -Force
# 确认两个 pid 都没了之后
Remove-Item D:\Assey\MiniRAG\experiments\upstream_qwen_20261029\pipeline.lock
D:/Anaconda3/envs/minirag/python.exe -X utf8 -u experiments/upstream_qwen_20261029/launch_task.py
```

（注意：硬杀会跳过 `run.py` 的 atexit，`pipeline.lock` 会残留，不清掉下次启动会报
`Existing pipeline lock`。）

## 回滚

把本目录的 `resume.json.orig` 覆盖回实验根目录的 `resume.json`，再按上面方式重启即可回到旧行为
（即继续空转）。`resume_data_pruned_prefix43/` 可整体删除，不影响任何已完成数据。

## 不需要 doc status 回滚的原因

停机点落在两份**已处理重复文档之间**的重抽取 pass 中，该 pass 只在结束时写
`vdb_*`/`graphml`，且重复文档不会写入任何 `doc_status` 记录（当前 162 条全为 `processed`，
无 `PENDING`/`PROCESSING`）。因此停机不会留下“提前写入的一条 doc status”，
`index/` 仍停在 09:52 那次完整写入的状态，可原地续跑。若重启后 healthcheck 报
`one_premature_status` 或图/向量不一致，再按 `repairs/20261031_abrupt_exit_162docs/` 的流程处理。

## 明确区分

- **原版结果**：仍只有 162 篇文档（即 2026-11-01 09:52 的索引状态），指标尚未产生，与本修复无关。
- **本修复**：只改变“从哪个文件继续遍历”，不改变任何算法、检索、提示词、评测口径与模型配置；
  对最终指标无影响，只省掉约 40 小时重复工作。
- 后续报告仍需注明：判分为 Qwen 同模型自动判分、存在已知误判、不是独立评测、不是严格论文复现。
