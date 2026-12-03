from pathlib import Path
import json
import pandas as pd
B=Path(__file__).resolve().parent; O=B/'runs'
r=json.loads((O/'results.json').read_text(encoding='utf8')); a=json.loads((O/'audit.json').read_text()); c=json.loads((O/'curves.json').read_text()); f=json.loads((O/'failure_cases.json').read_text(encoding='utf8'))
def pc(v):return 'NA' if v is None else f'{100*v:.2f}%'
def interval(v):return '['+', '.join(pc(x) for x in v)+']'
text='''# 不确定性实体对齐风险—覆盖率最小验证

## Material Passport

- 日期：2026-10-19；任务：现有方法验证；无新模型、无 LLM 调用、无 GraphRAG。
- 执行状态：DBLP–ACM 发布标签条件下的诊断已完成；真实世界真值闸门未通过；WDC/DBP2.0 未运行性能实验。
- 最终选择：**D．真值或实验条件不足，暂时无法判断。** 不支持选择 B，也不能外推 A 或 C。
- 依据：`RESEARCH_DIRECTION_REASSESSMENT.md`。本轮最重要的发现是：低成本基线在标准发布标签测试上可以保留较多真匹配；受控漏召回和时间留出出现阈值迁移问题，但不足以证明现有强方法仍无法解决。

## 1．数据真值审计与进入条件

| 数据 | 匹配与无对应真值 | 候选与未见实体 | 泄漏与审计状态 | 允许结论 |
|---|---|---|---|---|
| DBLP–ACM | 官方称 perfect mapping；下载后 2224 对，一对一；DBLP 2616、ACM 2294；映射外源 392、目标 70 | 可以在固定全集区分映射内漏召回与映射外；按年份留出可测试实体/年份变化 | ID 唯一、引用完整、重复对为零；源表四字段完全相同的冗余记录 40 条；已按描述成组隔离 | 仅发布映射条件下的匹配诊断；尚不能宣称天然 no-match 或 1% 真实风险 |
| WDC Products | 二元 label 可评价给定记录对；cluster 多记录同实体，不是一对一；负对不证明全集 no-match | 官方 seen/50%/100% unseen；pair 列表不等于完整候选全集 | 官方记录级隔离；本轮下载无响应，超过 90 秒预算后终止，未取得有效文件，未声称做完文件审计 | 不进入本轮实体级风险、no-match 或性能结论 |
| DBP2.0 | 官方 ent_links + train/valid/test_unlinked_ent1/2；dangling 来自构造后的固定 KG 范围 | 可受控移除候选；现有划分为图内传导设置，不自动代表独立来源偏移 | 本地无 DBP2.0 数据及对应输出，无法文件级查重、覆盖及训练泄漏审计 | 不进入本轮性能结论；现有 OpenEA D_W_15K 输出不能替代 |

DBLP 官网表格写 2614 条，下载文件实际 2616 条。保留原件与 SHA256，未按官网数字删除记录。完整映射在发布基准意义上可用，**未完成复评文件要求的固定抽样双人外部核验**；不得把这一缺口解释为算法贡献。相同字段也可能是不同期刊期次的真实记录，不能仅凭相同描述强行合并身份；本轮只保守将它们放在同一数据分区。

严格区分：①发布完整映射外：记 `benchmark_no_match`，不升级为已外部证实的真实无对应；②映射内且目标仍在全集、但不在候选列表：记 `candidate_missing`；③目标在候选中但 top-1 错误：记 `ranking`。B 条件始终保留原映射和分母，不把移走的正确候选改标为无对应。

审计不通过的数据不用于相应科学结论。下列数字全部为 DBLP–ACM 的发布标签诊断，不能作为通过上述真实世界真值闸门的结果。

## 2．实际执行与基线

复用项目 `real_alignment/run_experiment.py` 的字符 TF-IDF/cosine 方法配方，在新表上重新拟合并生成输出；不是原 OpenEA 分数跨数据集直接复用，不冒称神经 EA 模型复现。特征只有 title/authors/venue/year，排除 id、映射、URI 身份键。字符 3–5 gram、min_df=2、最多 100000 特征、sublinear_tf；无监督匹配器固定，校准不改变它。

所有方法使用同一全目标搜索及 Top-50 候选；TF-IDF 词表只拟合训练源属性和完整目标属性。完整目标在部署时可检索，是明确的传导式设定；没有把测试源属性用于词表拟合，没有读测试标签调模型。跨表相同身份必须允许被检索，否则不再是对齐任务。身份的一对一结构已审计，源描述完全重复的组不跨数据分区；未证明所有近重复或语义相同记录均已识别。

- `score`：原始 top-1 cosine 阈值。
- `margin`：top-1 − top-2 差距阈值。
- `platt`：独立校准集拟合一维逻辑回归，C=1e6、max_iter=2000；输入原分数，不把 cosine 当 logit 做温度缩放。
- `isotonic`：独立校准集拟合单调回归；越界 clip。
- 全接受、全拒绝作边界。未可靠复现公开专用可拒绝匹配器：本地 FLORA 在其他 KG 上的输出不能套用本表，NN/MR/BR 需要 DBP2.0 表征及监督。本轮不宣称这些方法或 SUDA 已失败。

Platt 对单分数的单调映射通常不改变排序及可实现选择集；不能期待它自动改善风险—覆盖前沿。Isotonic 的平台会将分数并列，阈值必须整体接受并列组，不按测试正确性拆组。

预先指定种子 61019/61020/61021、风险目标 1%/5%、候选删除率 10%/30%。A：随机描述组划分，约 40%训练/20%校准/20%阈值验证/20%测试。B：在 A 同一测试上，对随机选中的可匹配源移除正确候选，用第 51 名补位，统一掩码供所有方法；纯压力测试，不叫分布偏移。C：1994–2002 年源记录分训练/校准/验证约 50/25/25，2003 年全部独立测试；完整目标仍可搜索。这是年份留出下的实体与可匹配率联合变化，不是天然来源偏移，也没有将随机删除当 C。C 的三次运行共享测试实体，仅内部划分不同，不是三次独立测试。

阈值仅在独立验证集选择：取经验错误风险不超过目标时接受量最大的完整分数组；无可行阈值则全拒绝。冻结后用于 A/B 或 C；B 不重校准、不重新选阈值。该规则是常规经验选择，**不提供有限样本高概率风险保证**；不能把经验验证 5% 写成统计控制在 5%。各方法与协议均报告，不按测试表现挑赢家。

## 3．指标与置信区间

N=全部测试源实体，M=发布映射内源实体，T=正确接受数，W=错误接受数，A=接受数。错误合并率 W/A；Precision=T/A；正确覆盖率 T/M；拒绝率=1−A/N。无接受时风险/precision 为 NA。另报告 W/N 可由 wrong/n 计算；本轮不评价多源传递闭包后的簇风险。

风险—覆盖曲线横轴为 A/N；完整曲线只作测试诊断，不能用其回选部署阈值。AURC 以完整并列分数组为台阶积分，横轴包含所有测试实体。ECE 为 10 个等宽概率箱；Brier/NLL 以“最终 top-1 正确”为标签，包含所有 no-match 和漏召回源。原 cosine/margin 不是概率，其 ECE/Brier 仅作将原分数解释为概率的诊断，尤其 margin 不能当已校准置信度。

主种子给出按源描述组 bootstrap 500 次的 95% 点区间；JSON/CSV 另含二项 Clopper–Pearson 区间，仅在独立实体假设下解释。零错误时 bootstrap 会退化，不能作零风险证明，应看 CP 上界。区间未做多重比较调整；同一测试实体被 B 干预和方法重复使用，不能把所有行当独立样本。三种子的极值范围不是置信区间。

## 4．冻结验证阈值的统计结果

主种子 61019；括号为按描述组 bootstrap 的风险 95% 区间。完整 120 行结果含阈值、验证接受/错误数、各错误来源、ECE/Brier/NLL 与区间。

| 条件 | 目标风险 | 方法 | N | 正确/错误接受 | 错误风险 [95% CI] | Precision | 正确覆盖率 | 拒绝率 |
|---|---|---|---:|---:|---|---|---|---|
'''
for x in r:
 if x['seed']==61019 and x['target_risk'] is not None:
  text+=f"| {x['condition']} | {pc(x['target_risk'])} | {x['method']} | {x['n']} | {x['correct']}/{x['wrong']} | {pc(x['risk'])} {interval(x['risk_bootstrap_CI95'])} | {pc(x['precision'])} | {pc(x['correct_coverage'])} | {pc(x['rejection'])} |\n"
text+='''
### 三种子敏感性（5% 目标）

| 条件 | 方法 | 测试风险最小–最大 | 正确覆盖最小–最大 |
|---|---|---|---|
'''
for cond in ['A','B10','B30','C_year2003']:
 for method in ['score','margin','platt','isotonic']:
  rows=[x for x in r if x['condition']==cond and x['method']==method and x['target_risk']==.05]
  text+=f"| {cond} | {method} | {pc(min(x['risk'] for x in rows))}–{pc(max(x['risk'] for x in rows))} | {pc(min(x['correct_coverage'] for x in rows))}–{pc(max(x['correct_coverage'] for x in rows))} |\n"
text+='''
### 风险—覆盖曲线与校准变化

![风险—覆盖曲线](uncertain_ea/runs/risk_coverage.png)

主种子，AURC 越低越好；校准指标覆盖全部测试源，不限接受集合。

| 条件 | 方法 | AURC | ECE | Brier | NLL | 候选 Recall@50 |
|---|---|---:|---:|---:|---:|---:|
'''
for x in r:
 if x['seed']==61019 and x['target_risk']==.05:
  curve=next(z for z in c if z['seed']==61019 and z['condition']==x['condition'] and z['method']==x['method'])
  text+=f"| {x['condition']} | {x['method']} | {curve['AURC']:.4f} | {x['ECE']:.4f} | {x['Brier']:.4f} | {x['NLL']:.4f} | {pc(x['candidate_recall'])} |\n"
text+='''
### 错误归因（主种子，5% 验证目标）

| 条件 | 方法 | 映射外接受错误 | 正确候选缺失错误 | 候选在内的排序错误 |
|---|---|---:|---:|---:|
'''
for x in r:
 if x['seed']==61019 and x['target_risk']==.05:
  assert x['no_match_errors']+x['candidate_missing_errors']+x['ranking_errors']==x['wrong']
  text+=f"| {x['condition']} | {x['method']} | {x['no_match_errors']} | {x['candidate_missing_errors']} | {x['ranking_errors']} |\n"
text+='''
全接受和全拒绝见 results.csv；全拒绝正确覆盖为 0，绝非成功。候选缺失时任何只在该候选集选择的决策都无法恢复对应，故正确覆盖上限不超过候选召回。A 的 Recall@50 接近/达到 100%，不能用它证明所有真实 blocker 充分；B 的损失部分是实验人为移除造成，不是发现天然技术缺口。

## 5．失败案例（按固定输出顺序取前项，并非独立人工 gold）

| 条件/方法 | 源标题 | top-1 标题 | 发布映射归因 |
|---|---|---|---|
'''
for x in f[:5]:text+=f"| {x['condition']}/{x['method']} | {x['title']} | {x['predicted_title']} | {x['cause']}；gold={x['gold'] or '映射外'} |\n"
text+='''
例如期刊稿和会议稿题名相近但 benchmark 仅对应指定版本；“Treasurer’s Message”这类重复栏目缺少期次信息，发布映射外不能直接断言另一条记录不是同一对象。这些是需要外部核验的候选案例，不能作为已经独立证明的困难错误。完整 failure_cases.json 保留源 ID、目标 ID、gold 与分数，未根据这些测试案例改特征或阈值。

## 6．Q1–Q6 与科研价值判断

1. **Q1：标准条件是否足够？** 相对发布标签，5% 目标下原分数和校准分数已保留大量正确匹配；1% 目标更依赖阈值验证抽样。不能仅凭测试点估计判定满足总体风险，更不能因未覆盖强匹配器而断言现有方法足够或不足。单调校准降低概率误差，通常不改变选择前沿。
2. **Q2：候选召回下降是否失真？** B 中出现覆盖下降及部分冻结阈值风险上升；margin 尤其可能因 top-2 被移除而增大。Platt/Isotonic 的 ECE 变化见表。可重复的是本受控机制，不等同天然 blocker 普遍失效。
3. **Q3：未见实体阈值是否失效？** 年份留出 C 出现不同程度风险偏离，且 Isotonic 与原分数并不相同。C 同时改变年份、可匹配比例和描述构成；三次共享测试，不能宣称独立来源变化下普遍失效。WDC 官方 unseen 实验未完成，不用文献 F1 代替本轮风险数字。
4. **Q4：同风险保留多少正确匹配？** 表格给出相同“验证目标”下的正确数/覆盖及实际测试风险；若实际风险不同，就不能把这些行称作测试同风险公平比较。测试曲线可作描述性前沿比较，不得拿测试上最佳阈值当可部署结果。没有预设业务最低覆盖率，“足够”不能事后定标准。
5. **Q5：归因是什么？** B 有明确的候选不可恢复损失，额外错误拆为 candidate_missing、ranking、benchmark_no_match；A/C 的排序错误是当前字符方法判别力限制的候选证据。概率校准和排序能力须分开，C 包含先验与时间变化，未做因果识别；gold 版本和缺字段也可能解释错误。
6. **Q6：有无现有方法无法解决的重复技术缺口？** 尚未建立。仅一套发布映射的传统匹配器诊断，不满足两个可信真实任务、既有强方法和公开风险控制方法均不能处理的进入条件。更不能用删除 gold 或已知通用分布迁移现象证明新算法必要。

**最终 D。** 本轮执行结果支持把“校准是否改善排序”“候选可恢复性”“冻结阈值迁移”分开核查，未支持立新模型项目。A 需要更广的基线成功证据；B 需要可靠真值下强方法仍有稳定缺陷；C 需要真实候选生成的重复瓶颈证据。本轮均不足。若继续，先完成 DBLP 外部核验和独立第二任务的文件审计，而不是增加有利于失败的人工干扰。

## 7．复现、验证与边界

执行：`python experiments/research_direction/uncertain_ea/validate.py`；生成报告：`python experiments/research_direction/uncertain_ea/report.py`。只需 numpy/pandas/scipy/scikit-learn/matplotlib。源数据、原 ZIP、audit.json 中 SHA256、splits.json、预测 NPZ、120 行 results.json/csv、curves.json、失败案例与运行清单均保存在 uncertain_ea/。运行时间和 Python 版本见 run_manifest.json。无模型训练费用、无生成模型 token；Platt/Isotonic 拟合属于既有校准。

检查包括：ID/映射完整性与唯一性、分区隔离断言、错误归因加和、所有方法相同候选；图已实际生成并视觉检查。最终代码独立重跑后 results.json、curves.json、splits.json 的 SHA256 全部一致，见 reproduction_check.json。未完成双人盲核、公开神经匹配器、DBP2.0 NN/MR/BR、FLORA 在适用数据上的公平复现及 WDC unseen 风险测试。没有独立的“全集是否存在对应”概率输出，不能将 top-1 错误概率当作 no-match 概率；本轮也未给出 no-match 检测性能。未报告不存在的性能值，未将未审计数据用于相应结论。Bootstrap 是描述性不确定性，并非阈值选择的风险保证。

## 8．原始依据

- [Leipzig 官方 DBLP–ACM 下载与完整映射说明](https://dbs.uni-leipzig.de/research/projects/benchmark-datasets-for-entity-resolution)：下载页面、许可入口与原 ZIP；本轮实际下载核查，标注计数差异保留。
- [WDC 官方数据说明](https://webdatacommons.org/largescaleproductcorpus/wdc-products/index.html)：多记录身份、记录隔离及 unseen 维度；人工抽样报告约 4% 标签噪声，不能直接认证 1% 真实风险。
- [WDC 数据论文](https://openproceedings.org/2024/conf/edbt/paper-14.pdf)：数据构建及标签评估；本轮没有将其中模型结果冒充复现。
- [DBP2.0 官方代码与 schema](https://github.com/nju-websoft/OpenEA/tree/master/dbp2.0)：显式 unlinked 文件、30/20/50 划分；它是另一套资源，不能用本地 OpenEA 正对齐输出顶替。
- [DBP2.0 原论文](https://sunzequn.github.io/articles/acl2021_dbp2.pdf)：dangling 构建边界；本轮仅核查文档，无本地性能结论。
'''
(B.parent/'UNCERTAIN_EA_RISK_COVERAGE_VALIDATION.md').write_text(text,encoding='utf8')
print('Report written')
