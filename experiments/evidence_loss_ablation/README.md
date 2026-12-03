# 多跳证据丢失：四组修复对照

这是供你运行的新实验工具。已有核查结果保留在 `experiments/motivation_audit/`，本工具仅在自己的 `runs/<RunName>/` 写结果。**尚未替你运行真实四组实验或发送生成请求。**

## 先运行这两条命令

在 `D:/Assey/MiniRAG` 打开 PowerShell：

```powershell
# 先跑前8道题，四组对照；零LLM调用，无需重新加载BGE-M3。
.\experiments\evidence_loss_ablation\run_retrieval.ps1 -RunName fix-v1 -Limit 8 -Workers 2

# 查看首轮结果，再用同一run补齐全部66题；已完成部分自动跳过。
.\experiments\evidence_loss_ablation\run_retrieval.ps1 -RunName fix-v1 -Limit 66 -Workers 2
```

如果本机PowerShell策略不允许执行脚本，可直接用等价Python命令，不必改系统执行策略：

```powershell
$env:PYTHONHASHSEED='0'
$env:PYTHONDONTWRITEBYTECODE='1'
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py retrieve --run fix-v1 --limit 8 --workers 2
# 全量继续：只将 --limit 8 改成 --limit 66，其余保持不变。
```

实际耗时取决于CPU和路径数；每题已有数万条路径，建议先用2进程。`Ctrl+C`后可用原命令继续，已完整写入的每个组/问题不会重跑。程序使用原子写入，`.pending`不是已完成结果。若上次进程异常结束留下`runs/fix-v1/run.lock`，先确认其中PID已经退出，再移除该实验锁文件；不要删除原索引。

## 四组究竟改什么

|组|累计路径计数|类型匹配|
|---|---|---|
|A|原样|原样|
|B|修复|原样|
|C|原样|修复|
|D|修复|修复|

B仅将`path2chunk`非fallback分支最后的`count_dict.most_common`改为`node_chunk_id.most_common`。C仅对节点类型和查询类型同时去外层引号/空格并统一大小写。D组合两项修复。修复只在独立内存运行时生效，**不编辑minirag原源码、不写回图、不重建索引**。原生其他缓存、描述—来源配对、只读取第一条命中边等行为保持原样，以隔离因素。

沿用上轮冻结的66道Multi解析结果、真实名称/关系/Chunk向量候选以及原图邻接顺序。两跳、Top-K=60、每锚点3个Chunk、最终最多30个Chunk、实体描述500 token全部一致。C/D的类型节点集合与关系候选过滤可变化，这正是该因素的预期作用；关系向量候选本身不变。

A默认复用已校验的原生干净轨迹，减少重复计算。若要重新运行A并与旧轨迹逐题断言一致，使用**新的run名**并始终加`--recompute-a`：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py retrieve --run fresh-a-v1 --limit 8 --workers 2 --recompute-a
```

输入、候选或实验脚本哈希变化时拒绝续跑，要求新run名，避免新旧结果混合。预检还核对原索引/源码与上轮审计相符。原审计目录必须保留。

## 首先看哪些结果

打开 `experiments/evidence_loss_ablation/runs/fix-v1/summary.md`。

- `per_query.csv`：每题四组的支持文档Recall/Precision/F1、锚点候选Recall、类型匹配节点数、最终丢失Gold、Chunk列表和上下文token代理数。
- `paired_effects.csv`：B−A、C−A、D−A以及交互项D−B−C+A。区分找回Gold、丢失Gold和仅改变Chunk集合。
- `summary.json`：完整配对数量/计划66题数量；未完成不当作零分。
- `traces/A|B|C|D/<ID>.json.gz`：实际评分路径、每锚点Chunk、最终Chunk与完整context。
- `source/`：原源码快照和精确修复函数。
- `logs/`：PowerShell启动器保存的控制台进度日志。

`last_enumerated_paths`仅记录枚举末项；**B/D使用累计证据，不能将末项解释为唯一生效路径。**

Gold仅用于检索后的评测，不进入检索/修复决策。指标是时间戳对应的原始会话**文档覆盖**：命中任一Chunk不保证答题句命中。固定30-Chunk上限不代表固定token数；原生mini没有执行4000-token Sources截断，工具不偷偷增加这一截断。`context_tokens_o200k_proxy`只用于比较长度，不是Agnes模型计费token。

## 第二步：先制作回答生成计划

完成检索后先挑最多12道诊断案例（改进、稳定、退化分层轮流取题，保留原ID顺序），仅生成计划：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py plan-answers --run fix-v1 --scope pilot --max-queries 12
```

查看 `runs/fix-v1/plans/pilot.json`：完整待发送payload、provider、模型、问题数与调用数都可检查。**此命令没有API调用。**计划使用仓库`.env`的MODEL_BASE_URL/MODEL_NAME，不将密钥写入文件。预期仍是本地配置的Agnes服务，但以计划实际显示值为准。

每题只比较A、D两份真实完整context，使用同一原生回答提示词、temperature=0、max_tokens=4096；不发送Gold Answer、Gold Evidence标签、人工判分或旧答案。temperature=0不保证服务完全确定。计划含原文context，执行发送前应确认这是你允许发送的内容。模型计费单价未知，金额不填估计值。

试运行最多12题通常最多24次生成请求。确认计划后由你手动执行：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py generate --run fix-v1 --plan pilot --send --max-calls 24
```

没有`--send`或缺少明确调用上限时拒绝发送；待调用数超过上限也在发请求前退出。不自动重试API错误或换模型。失败/中断回执保留在`requests/`；如已保存成功回执而答案文件未写入，会本地恢复，不重复请求。对于失败或状态不确定的请求，检查回执后才能显式加`--retry-failed`重试。若提示响应截断，先检查finish_reason与答案完整性，不将截断答案当作完整生成结论。

诊断样本按检索结果分层选择，只用于分析机制，不能当作全66题准确率。如果后续决定做完整A/D比较：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py plan-answers --run fix-v1 --scope all
# 计划最多132次生成调用；先查看plans/all.json，再决定是否发送。
# generate --run fix-v1 --plan all --send --max-calls 132
```

pilot与all为独立生成计划/输出，全部执行会产生独立请求，不默默将pilot的挑选样本拼成总体结果。

## 回答判分

生成完成会输出`answer_metrics_pilot.csv`，包含词面EM/F1和截断标记。长答案对Yes/No等短Gold的词面F1不能作为回答正确率。

全部计划回答配对完成后才创建`answer_review_pilot.csv`。检查每题A/D答案及其各自trace中的实际context，填写：

- `A_correct`、`D_correct`：`correct` / `incorrect` / `uncertain`。
- `A_supported_by_context`、`D_supported_by_context`：你对回答是否得到上下文支持的记录。
- `A_supporting_chunk_ids`、`D_supporting_chunk_ids`：实际支持回答的Chunk ID。

保持Query ID、问题、Gold与答案列不变，不要覆盖回答文本。填写后重新统计：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py score-answers --run fix-v1 --plan pilot
```

`answer_summary_pilot.json`仅对你已明确判定的配对统计正确→错误/错误→正确；未填项、uncertain不强行计分，也不使用LLM自评充当人工真值。review文件不会被重建覆盖。每个请求的实际provider usage和finish_reason保留在答案回执中。

## 如何判断研究方向

1. B提升、C不提升：优先归因路径累计；C是否匹配到类型和是否改善检索应区分。
2. D提升并出现A错/D对，且新回答确有找回证据支持：支持实现/证据选择影响回答的案例。
3. 证据提升但答案不变：保留稳定反例，不声称答案退化。
4. 修复后仍明显漏证据：才继续研究证据完整性；先排除Gold冗余与其他尚未修复实现行为。
5. 修复后基本解决：主要是实现修复成果，不能直接当作新RAG算法贡献。

A/D同时改变若干Chunk，且context长度可能不同；它验证修复的整体作用，不单独证明某一句证据是唯一原因。对强因果结论还需后续最小证据干预。

## 开发检查（不启动真实实验）

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/experiment.py preflight
& 'D:/Anaconda3/envs/minirag/python.exe' -m unittest discover -s experiments/evidence_loss_ablation -p test_experiment.py -v
```

预检核对现有66题缓存与输入哈希；单元检查仅用合成小图验证修复能找回前面路径的证据、fallback不变、类型格式匹配及发送开关。它们不提供真实四组的性能结果。
