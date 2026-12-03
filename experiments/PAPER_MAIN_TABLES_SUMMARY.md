# 论文最终版主实验表格汇总（定型方法：`CoverTrace-RAG / Unified v3`）

> 更新日期：2026-12-02  
> 定型方法：**`CoverTrace-RAG`**（对应代码 `Unified v3`，全数据集 100% 统一提示词与超参：去中心化子模边覆盖 + 覆盖感知结构化门控 + 保留根证据的事件见证卡回溯与符号时序核验）。  
> 列名定义（顶会标准缩写）：
> - **`Acc`**：Answer Accuracy（相对金标的语义正确率）
> - **`Faith.`**：Faithfulness（所有断言均由检索证据严格支撑的比例）
> - **`G-Acc`**：Grounded Accuracy（同时满足语义正确且严格有据支撑）
> - **`Off-Acc`**：MiniRAG 原论文官方 `1/0/-1` 语义口径（`score = 1` 比例）
> - **`#Ret.`**：平均每题检索次数（`avg_RN`）

---

## Table 1：跨数据集 × 跨图谱规模 × 跨模型规模 端到端主对比表

| 实验设定（数据集 / 构图 / 推理） | Method | `Acc` | `Single` | `Multi` | `Null` | `Faith.` | `G-Acc` *(严格 / 含 faithful)* | `Off-Acc` | `#Ret.` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LiHua-World (637)**<br>`大图 (Agnes+bge-m3)`<br>`小推理 (Qwen2.5-3B)` | Native MiniRAG | 38.30% | 38.74% | 10.61% | **63.08%** | 14.76% | 12.24% / 16.17% | **58.71%** | 1.00 |
| | PruneRAG-MiniRAG *(直接基线)* | 43.49% | 44.66% | **21.21%** | 56.92% | 68.45% | 37.05% / 42.39% | 42.70% | 1.71 |
| | **CoverTrace-RAG (Ours)** | **51.02%** *($p=.0029$)* | **57.31%** *($p=9\text{e-}6$)* | **21.21%** | 32.31% | **69.54%** | **43.96% / 46.78%** *($p=.0038$)* | 53.53% | 1.72 |
| **LiHua-World (637)**<br>`小图 (Qwen3B+MiniLM)`<br>`小推理 (Qwen2.5-3B)` | Native MiniRAG (MiniLM) | *待补* | — | — | — | — | — | 45.84% | 1.00 |
| | Native MiniRAG (FP16) | *待补* | — | — | — | — | — | 46.78% | 1.00 |
| | **CoverTrace-RAG (Ours)** | **54.79%** | **58.10%** | **25.76%** | **58.46%** | **70.02%** | **47.88% / 51.18%** | **51.49%** | 1.76 |
| **LiHua-World (637)**<br>`大图 (Agnes+bge-m3)`<br>`大推理 (Agnes-2.5-Flash)` | Native MiniRAG | 77.86% | 77.47% | **68.18%** | **90.77%** | 74.10% | 68.92% / — | — | 1.00 |
| | **CoverTrace-RAG (Ours)** | **82.42%** *(85.24%†)* | **87.94%** | 65.15% | 56.92% *(84.62%†)* | **88.54%** | **80.06% / 84.46%** | — | **1.65** |
| **MultiHop-RAG (405)**<br>`大图 (Agnes+bge-m3)`<br>`小推理 (Qwen2.5-3B)` | Native MiniRAG | *待续跑 (241/405)* | — | — | — | — | — | *待补* | 1.00 |
| | PruneRAG-MiniRAG *(直接基线)* | 40.25% | — | — | — | 34.57% | 29.14% | 43.46% | 1.94 |
| | **CoverTrace-RAG (Ours)** | **49.38%** *($p=.0023$)* | — | — | — | **37.28%** | **35.80%** *($p=.0282$)* | **47.90%** | 2.37 |
| **MultiHop-RAG (405)**<br>`大图 (Agnes+bge-m3)`<br>`大推理 (Agnes-2.5-Flash)` | Native MiniRAG | 77.04% | — | — | — | — | 56.05% | — | 1.00 |
| | MiniRAG-Fixed (`accumulate`) | 79.75% | — | — | — | — | 61.48% | — | 1.00 |
| | + Submodular Only *(400)* | **85.50%** | — | — | — | — | 69.00% | — | 1.00 |
| | **CoverTrace-RAG (Ours)** | **83.70%** *($p=.0061$)* | — | — | — | — | **72.84%** *($p<1\text{e-}6$)* | — | — |

> 注：
> - `†` 为计入 Null 正确拒答口径（`task_correct_incl_null_abstain`）；
> - 括号中 $p$ 值为 Exact McNemar 配对检验：`LiHua 大图+3B` 与 `MultiHop-RAG 大图+3B` 均为 **Ours vs. PruneRAG-MiniRAG**；`MultiHop-RAG 大图+大模型` 为 **Ours vs. Native MiniRAG**。

---

## Table 2：MultiHop-RAG (405, `Qwen2.5-3B`) 分题型细粒度对比（Ours vs. PruneRAG-MiniRAG）

| 题型 | 题数 | `PruneRAG-MiniRAG` (`Acc / G-Acc / Off-Acc`) | **`CoverTrace-RAG (Ours)` (`Acc / G-Acc / Off-Acc`)** | `Acc` 增益 |
| :--- | :---: | :---: | :---: | :---: |
| **`inference_query`** | 129 | 61.24% / 44.19% / 62.02% | **77.52% / 56.59% / 78.29%** | **+16.28 pp** |
| **`temporal_query`** | 95 | 33.68% / 25.26% / 38.95% | **48.42% / 37.89% / 44.21%** | **+14.74 pp** |
| **`comparison_query`** | 134 | 32.09% / 23.88% / 35.07% | **36.57% / 24.63% / 32.09%** | **+4.48 pp** |
| **`null_query`** | 47 | **19.15% / 10.64% / 25.53%** | 10.64% / 6.38% / 17.02% | -8.51 pp |
| **Overall** | 405 | 40.25% / 29.14% / 43.46% | **49.38% / 35.80% / 47.90%** | **+9.14 pp ($p=.0023$)** |

---

## Table 3：MultiHop-RAG 底层图检索证据覆盖对比（358 道含金标事实题，共 934 条金标事实）

| 检索机制 | 完整覆盖全部金标事实题数 | 覆盖金标事实总数 | 上下文总 Token 数 |
| :--- | :---: | :---: | :---: |
| Native MiniRAG | 139 / 358 (38.8%) | 586 / 934 (62.7%) | 12.25M |
| **+ De-hubbed Submodular Edge Coverage (Ours)** | **241 / 358 (67.3%)** *(+28.5 pp, +117/-15)* | **801 / 934 (85.8%)** *(+23.1 pp, +244/-29)* | **11.86M (-3.2%)** |

---

## 当前剩余待补项（按优先级）
1. **立刻可收尾**：续跑完 `MultiHop-RAG (405) Qwen2.5-3B` 下 `Native MiniRAG` 剩余的 **164 / 405** 题及评测（打开 LM Studio 后约 2 小时收尾）。
2. **P0（消融表）**：`CoverTrace-RAG (v3)` 的 3 组核心模块消融（`w/o Submodular`、`w/o Structured Witness Cards`、`w/o Coverage Gate & Symbolic Temporal`）。
3. **P1（填表空白格）**：`LiHua 小图+小推理` 中 `Native MiniRAG` 的 `Acc / Faith. / G-Acc` 评测（仅需云端 API）。
