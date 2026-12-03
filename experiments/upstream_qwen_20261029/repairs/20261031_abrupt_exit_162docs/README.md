# 修复回执：2026-10-31 22:59 index 子进程异常退出（162 文档检查点）

## 1. 故障现象
- `status.json`：`stage=failed`，`pid=21916`，`time=2026-10-31T22:59:03+0800`，
  `error="index exited 1; see logs/index.log"`。
- `logs/index.log` 最后一行是正常的进度行
  `⠏ Processed 179 chunks, 956 entities(duplicated), 653 relations(duplicated)`，
  文件 mtime `22:58:54.392`；之后**没有任何** traceback、没有 shutdown 信息。
- 同一秒（`22:58:54.388`）`logs/llm_requests.jsonl` 有最后一次成功完成记录
  （index 阶段，finish_reason=stop，completion_tokens=1208）。
- 父进程 run.py 存活到最后，正常写出 `stage=failed` 并由 atexit 删除 `pipeline.lock`
  （现场已无锁）。`logs/pipeline.stderr.log` 累计 4 条完全相同的
  `RuntimeError: index exited 1`，均来自历史同类故障。
- 结论：**子进程被以退出码 1 结束**，不是整机重启（否则父进程也活不下来）、
  不是 Python 异常（否则 `-u` 下 traceback 会进 index.log）、不是磁盘写满（D: 尚余 79G）。

## 2. 时间线（本轮 run）
- 2026-10-30 16:05:23 第 6 次 index 启动（载入 119 条 doc_status）。
- 2026-10-31 22:11:25 完成第 162 篇文档的图写入；随即开始第 163 篇的实体抽取。
- 2026-10-31 22:58:54.39 最后一次 LLM 成功返回并写日志。
- 2026-10-31 22:59:03.73 父进程记录 failed（子进程已退出，退出码 1）。
- 本 run 实际存活约 30.9 小时，推进 119→162 篇。

## 3. 根因状态：**未确认**
同类"无 traceback + 退出码 1"的突然终止自 10-29 起共出现 5 次
（10-29 10:56 / 10-29 14:22 / 10-30 04:55 / 10-30 11:28 / 10-30 14:42，另有本次 10-31 22:58），
每次存活 16 分钟到 31 小时不等，与文档大小、请求数无稳定对应关系。
可排除：整机重启、父进程崩溃、磁盘满、上游源码改动（见第 5 节校验）。
候选但沙箱内无法取证：Windows 计划任务执行时限/被 End、
内存提交上限耗尽（Resource-Exhaustion-Detector）、安全软件终止 python.exe、
WER 记录的本地崩溃。需要用户在 Windows 上取证，命令见第 7 节。

## 4. 本次修复（仅一项最小改动）
崩溃时第 163 篇文档在实体抽取中被中断：
- `kv_store_doc_status.json` 里已被提前写成 `processed`（chunks_count=1，
  即分块后、抽取前就落盘的状态），但 `kv_store_full_docs.json` 与
  `kv_store_text_chunks.json` **没有**该文档（它们要到 insert 结束才落盘）。
- 若原样续跑，上游会因 status=processed 跳过该文档 → 永久丢 1 篇（最终只能 441/442）。

处理：**只**从 `kv_store_doc_status.json` 删除这一条
`doc-3f0b903f71b43547a59ae0a07c755ff9`（对应
`resume_data_stalled_request/week24/20260617_1700.txt`），
其余 162 条记录与文件格式（CRLF、indent=2、ensure_ascii=False）逐字节保持一致
（先验证不改内容时序列化结果与原文完全相同，再落盘）。
- 修改前 SHA256：`9c7f93fabaa61a9eb3f9e6ffaa3c775f6da36f50a3b7cbc903896a5276c802c5`
- 修改后 SHA256：`90868081f63e274103374c4f507f3ce69610c73464a652f91b9eb88cfe1fefcf`
- 差异见 `doc_status_rollback.diff`，被删记录见 `removed_premature_status.json`。

其余 index 文件（graph、4 个 vdb、full_docs、text_chunks、llm_response_cache）
与快照**逐字节相同**，未做任何改写。`repo/`、`adapter.py`、`run.py`、数据遍历顺序均未改动。

## 5. 续跑前完整性校验（全部通过）
见 `pre_recovery_validation.json`。要点：162 文档 / 162 条 processed 状态 / 179 chunks；
doc id 与 chunk id 均等于内容 MD5；chunk→doc 引用完整；每篇 chunks_count 与状态一致；
graph 3116 节点 / 4226 边，所有 source_id 都能在 chunk 存储中找到；
vdb_chunks 179 条与 chunk 存储键集合相同；vdb_relationships 4226 条与边数一致；
vdb_entities 2790 条（去引号后与 graph 节点名一一包含，且多处重名属上游引号差异，
119 篇快照上同样比例，非本次损坏）；四个向量库 embedding_dim 均为 384。

## 6. 现场保留
`index/`（崩溃时全部索引文件）、`logs/index.log`、`logs/pipeline.stderr.log`、
`logs/transport_events.jsonl`、`logs/context_recovery.jsonl`、`logs/healthcheck_history.jsonl`、
`status.json`、`adapter.py`、`run.py`、`resume.json`、
`logs/llm_requests.tail400k.jsonl`（末 400KB 样本）、`logs/llm_requests.sha256`、`logs/llm_requests.size`。
（`llm_requests.jsonl` 全文 440MB 未复制，只留哈希与样本。）

## 7. 用户在 Windows 上需要做的事
1) 续跑（沙箱无法启动 Windows 进程）：
```
cd /d D:\Assey\MiniRAG
D:/Anaconda3/envs/minirag/python.exe -X utf8 -u experiments/upstream_qwen_20261029/launch_task.py
```
（resume.json 仍指向 `resume_data_stalled_request`，剩余 280 篇，按原始遍历顺序；
被回滚的那 1 篇会按原位置重新处理。）

2) 若想定位反复出现的退出码 1，可执行并把输出留在本目录：
```
schtasks /query /tn MiniRAG-Upstream-Qwen-20261029 /xml > task.xml
powershell -NoProfile -Command "Get-WinEvent -FilterHashtable @{LogName='Application';Id=1000,1001,1002;StartTime=(Get-Date).AddDays(-5)} | Where-Object {$_.Message -match 'python'} | Format-List TimeCreated,Id,ProviderName,Message > wer.txt"
powershell -NoProfile -Command "Get-WinEvent -FilterHashtable @{LogName='System';Id=2004} | Format-List TimeCreated,Message > mem.warn.txt"
dir "%LOCALAPPDATA%\CrashDumps"
```
重点看：计划任务 XML 的 `ExecutionTimeLimit`；WER 中 22:59 前后的 python.exe 事件；
Resource-Exhaustion-Detector（Event 2004）是否与崩溃时刻吻合。
