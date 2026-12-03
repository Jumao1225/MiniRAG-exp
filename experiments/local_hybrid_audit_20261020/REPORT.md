# 本地冻结分数重排与260回答源文复核

日期：2026-10-20。零远程API、零新增神经前向。只新增本目录实验脚本与产物，不修改业务代码、原索引或旧评分。
本轮检索是已知残差后的探索性网格；stage1保留首轮结果，stage2补齐RRF×月份完整组合。没有held-out验证，不以同集最优声称泛化。
答案是当前AI对本地源文的单轮、非盲复核，不是人工真值，也不是完整独立双盲评审。所有260逻辑回答/251唯一包均覆盖；旧105目标案例全部覆盖；708条逐字见证的来源验证通过。

## 1. Retrieval 性能对比（同题原始Prompt上限，最多30完整Chunk）

| 方法 | Macro Recall | Gold完整 | 评价范围 |
| --- | --- | --- | --- |
| Original (MiniRAG) | 77.169913% | 36/66 | historical frozen selections |
| H3 Global | 79.581530% | 42/66 | historical frozen selections |
| H3 Adaptive | 68.555195% | 29/66 | historical frozen selections |
| H3 MMR | 59.725830% | 24/66 | historical frozen selections |
| H3 Coverage | 36.396104% | 7/66 | historical frozen selections |
| BM25 | 80.126263% | 43/66 | historical frozen selections |
| TinyBERT | 90.997475% | 53/66 | historical frozen selections |
| RRF_k10_l1 | 92.714646% | 56/66 | new exploratory grid best by complete then recall |
| Quota_top8_nonhub_m2 | 91.010101% | 54/66 | new exploratory grid best by complete then recall |
| TinyBERT_month_first | 91.755051% | 54/66 | new exploratory grid best by complete then recall |
| RRF_month_k10_l1 | 93.472222% | 57/66 | new exploratory grid best by complete then recall |

历史基线仅复用既有选择结果。新图分支采用Global有效Counter排名，不是全路径累计修复分。没有生成混合选择器答案，不能填入混合方法的端到端效果。

### 完整网格

| 配置 | macro Recall | 完整/66 | 救回退化qid | 救回共同未完整qid | 新丢失TinyBERT完整qid | 保留原恢复24题 |
| --- | --- | --- | --- | --- | --- | --- |
| TinyBERT | 90.997475% | 53 | — | — | — | 24 |
| RRF_k10_l0.1 | 91.502525% | 54 | 38,60 | — | 33 | 23 |
| RRF_k10_l0.25 | 90.820707% | 54 | 38,60 | — | 33 | 23 |
| RRF_k10_l0.5 | 90.631313% | 54 | 38,39,60 | — | 33,57 | 22 |
| RRF_k10_l1 | 92.714646% | 56 | 27,38,39,60,74 | — | 33,57 | 22 |
| RRF_k10_l2 | 91.452020% | 54 | 27,38,39,60,74 | — | 15,33,50,57 | 20 |
| RRF_k30_l0.1 | 91.502525% | 54 | 38,60 | — | 33 | 23 |
| RRF_k30_l0.25 | 90.820707% | 54 | 38,60 | — | 33 | 23 |
| RRF_k30_l0.5 | 90.631313% | 54 | 27,38,60 | — | 33,57 | 22 |
| RRF_k30_l1 | 92.714646% | 56 | 27,38,39,60,74 | — | 33,57 | 22 |
| RRF_k30_l2 | 87.045455% | 48 | 27,38,39,60,74 | — | 3,4,15,18,33,50,52,53,57,73 | 14 |
| RRF_k60_l0.1 | 91.123737% | 54 | 38,60 | — | 33 | 23 |
| RRF_k60_l0.25 | 90.631313% | 54 | 38,60 | — | 33 | 23 |
| RRF_k60_l0.5 | 91.388889% | 55 | 27,38,60,74 | — | 33,57 | 22 |
| RRF_k60_l1 | 88.434343% | 51 | 27,38,39,60,74 | — | 18,33,50,52,53,57,73 | 17 |
| RRF_k60_l2 | 84.015152% | 45 | 27,38,39,60,74 | — | 3,4,15,16,18,33,35,45,50,52,53,57,73 | 11 |
| Quota_query_top1_m1 | 90.744949% | 53 | 60 | — | 33 | 23 |
| Quota_query_top1_m2 | 89.684343% | 52 | 39,60 | — | 32,33,34 | 23 |
| Quota_query_top3_nonhub_m1 | 89.684343% | 52 | 39,60 | — | 32,34,57 | 23 |
| Quota_query_top3_nonhub_m2 | 87.234848% | 49 | 27,28,75 | — | 13,32,33,34,52,57,59 | 20 |
| Quota_top8_nonhub_m1 | 89.116162% | 51 | 60 | — | 33,34,57 | 22 |
| Quota_top8_nonhub_m2 | 91.010101% | 54 | 27,28,60,75 | — | 33,34,57 | 22 |
| TinyBERT_month_first | 91.755051% | 54 | — | 36 | — | 24 |
| Diversity_day_a0.1 | 90.997475% | 53 | — | — | — | 24 |
| Diversity_day_a0.25 | 90.189394% | 51 | — | — | 52,59 | 22 |
| Diversity_day_a0.5 | 85.124459% | 45 | — | — | 3,31,33,35,41,52,55,59 | 18 |
| Diversity_day_a1 | 85.124459% | 45 | — | — | 3,31,33,35,41,52,55,59 | 18 |
| Diversity_month_a0.1 | 89.482323% | 51 | — | — | 32,33 | 23 |
| Diversity_month_a0.25 | 89.482323% | 51 | 39 | — | 32,33,34 | 23 |
| Diversity_month_a0.5 | 88.345960% | 50 | — | — | 32,33,34 | 23 |
| Diversity_month_a1 | 88.345960% | 50 | — | — | 32,33,34 | 23 |
| Diversity_anchor_a0.1 | 90.744949% | 53 | 60 | — | 32 | 24 |
| Diversity_anchor_a0.25 | 89.987374% | 52 | 60 | — | 32,33 | 23 |
| Diversity_anchor_a0.5 | 89.987374% | 52 | 60 | — | 32,33 | 23 |
| Diversity_anchor_a1 | 89.229798% | 51 | 39,60 | — | 32,33,34,57 | 22 |
| RRF_month_k10_l0.1 | 92.260101% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k10_l0.25 | 91.957071% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k10_l0.5 | 91.767677% | 55 | 38,39,60 | 36 | 33,57 | 22 |
| RRF_month_k10_l1 | 93.472222% | 57 | 27,38,39,60,74 | 36 | 33,57 | 22 |
| RRF_month_k10_l2 | 92.209596% | 55 | 27,38,39,60,74 | 36 | 15,33,50,57 | 20 |
| RRF_month_k30_l0.1 | 92.260101% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k30_l0.25 | 91.957071% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k30_l0.5 | 91.767677% | 55 | 27,38,60 | 36 | 33,57 | 22 |
| RRF_month_k30_l1 | 93.472222% | 57 | 27,38,39,60,74 | 36 | 33,57 | 22 |
| RRF_month_k30_l2 | 87.803030% | 49 | 27,38,39,60,74 | 36 | 3,4,15,18,33,50,52,53,57,73 | 14 |
| RRF_month_k60_l0.1 | 92.260101% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k60_l0.25 | 91.767677% | 55 | 38,60 | 36 | 33 | 23 |
| RRF_month_k60_l0.5 | 92.525253% | 56 | 27,38,60,74 | 36 | 33,57 | 22 |
| RRF_month_k60_l1 | 89.191919% | 52 | 27,38,39,60,74 | 36 | 18,33,50,52,53,57,73 | 17 |
| RRF_month_k60_l2 | 84.772727% | 46 | 27,38,39,60,74 | 36 | 3,4,15,16,18,33,35,45,50,52,53,57,73 | 11 |

A: 1/(k+CE_rank)+lambda/(k+Global_rank)。B: query_top1为每个查询实体首匹配锚点；query_top3_nonhub为每组前三个度<100锚点；top8_nonhub为按名称相似度前8个度<100锚点。各锚点按CE选前m块、轮转去重，预算不够可跳过，然后CE填充。
C: u(c)=1/(60+CE_rank)，每步最大化u(c)*(1+alpha*新特征比例)。day/month为来源日期/月；anchor为特定查询实体非hub锚点来源成员。此为词法/拓扑互补代理，不是识别到真实子事件。
月份优先复现旧规则：仅问题匹配 in/during [the month of] MONTH 时，把来源Time所属月份匹配块稳定置前，再按CE排序；无显式月份不改变排序。A+C先RRF再同样月份置前。

## 2. 13道残差题：完整问题与缺失证据排名

Original排名为锚点Top3后、最终Top30前的完整原生排名；Global排名为取消Top3后排名；—表示不在Original中间池。预算skip表示扫描时确实因预算跳过；未被扫描而rank>30是槽位/排序边界，不能归因于token。

### Q27 / degraded7

What time does Li Hua watch the movie "Overwatch 3"?

原Gold标注：`20260122_17:00<and>20260121_13:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260122_17:00 | chunk-c0dfabe7db11e6ecb50c618397b51807 | True | 18 | 16 | 67 | False |

### Q28 / degraded7

Who does Li Hua go to watch the movie "Overwatch 3" with?

原Gold标注：`20260122_17:00<and>20260121_13:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260122_17:00 | chunk-c0dfabe7db11e6ecb50c618397b51807 | True | 22 | 404 | 146 | False |

### Q38 / degraded7

How long does it take in total from LiHua planning on getting the air-conditioner to the air-conditioner been installed?

原Gold标注：`20260716_10:00<and>20260812_11:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260812_11:00 | chunk-4bf97bc8b1dafde91a75bff864228302 | True | 7 | 15 | 35 | False |

### Q39 / degraded7

Did it take more than 3 weeks from LiHua planning on getting the air-conditioner to the air-conditioner been actually installed?

原Gold标注：`20260716_10:00<and>20260812_11:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260812_11:00 | chunk-4bf97bc8b1dafde91a75bff864228302 | True | 7 | 16 | 79 | True |

### Q60 / degraded7

Did Li Hua tell Wolfgang about making a new friend before Yuriko reminded the group members to meet for the music festival?

原Gold标注：`20260302_18:00<and>20260318_14:27<and>20261212_12:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20261212_12:00 | chunk-8f190cae08f918e9a0d738bfd72f355c | True | 7 | 8 | 31 | False |

### Q74 / degraded7

What time does Li Hua watch the movie "Overwatch 3"?

原Gold标注：`20260122_17:00<and>20260121_13:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260122_17:00 | chunk-c0dfabe7db11e6ecb50c618397b51807 | True | 19 | 19 | 67 | False |

### Q75 / degraded7

Who does Li Hua go to watch the movie "Overwatch 3" with?

原Gold标注：`20260122_17:00<and>20260121_13:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260122_17:00 | chunk-c0dfabe7db11e6ecb50c618397b51807 | True | 22 | 404 | 146 | False |

### Q0 / still_incomplete6

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

原Gold标注：`20260121_10:00<and>20260701_10:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260701_10:00 | chunk-13d736312db563e6f8583ce37dc4aa3b | True | 54 | 45 | 48 | False |
| 20260701_10:00 | chunk-56be5a5dd30a79ff677b8e3824f2590d | True | — | 171 | 441 | False |

### Q7 / still_incomplete6

Did Li Hua discuss his progress with the fitness plan before he shared a blog post about his recent fitness achievements?

原Gold标注：`20260305_17:00<and>20260325_19:00<and>20260610_16:00<and>20260630_18:00<and>20260708_14:00<and>20260817_12:15<and>20261022_22:00<and>20261202_14:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20261202_14:00 | chunk-03609855a7cc09327114ca55cb40fc91 | True | 6 | 12 | 96 | False |
| 20260630_18:00 | chunk-40e3f4f5c49bfceedc285ffdb617e373 | True | 32 | 88 | 46 | False |
| 20260708_14:00 | chunk-6b17d22747f378911dcf07af87381fcb | True | 26 | 84 | 144 | False |
| 20260708_14:00 | chunk-a0b812457b2ee8d2066a7964cea19876 | True | 134 | 238 | 163 | False |

### Q9 / still_incomplete6

Did Li Hua ask Yuriko to play music together before Wolfgang proposed to pause playing musical instruments?

原Gold标注：`20260318_15:10<and>20260416_21:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260416_21:00 | chunk-ad2f8ac24a96bd4a9fc0f23d7caf1e2a | True | 126 | 49 | 38 | True |

### Q12 / still_incomplete6

Did Turalyon announce the construction updates and feedback from residents after Illidan Stormrage complained about the construction noise?

原Gold标注：`20260526_15:40<and>20260527_10:00<and>20260528_15:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260528_15:00 | chunk-28842742b9cb2cd38b1cb7a8f8e427da | True | 69 | 109 | 86 | True |

### Q36 / still_incomplete6

What special offerings did Hailey have for her backery shop in the month of May?

原Gold标注：`20260508_08:00<and>20260514_14:00<and>20260527_16:00<and>20260531_20:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20260527_16:00 | chunk-0cfee6601884d303b182786fa0ddffd4 | True | 7 | 11 | 41 | False |
| 20260531_20:00 | chunk-e5b480d6e52ac4e6914f13429db68350 | True | — | 140 | 39 | False |

### Q56 / still_incomplete6

Did Li Hua share a blog post about his recent fitness achievements after Jennifer sent him a motivational message?

原Gold标注：`20260520_18:00<and>20260606_09:00<and>20260817_12:15<and>20261022_22:00<and>20261202_14:00`

| 缺失Gold ID | Chunk ID | 在P | Original rank | Global rank | CE rank | 预算跳过 |
| --- | --- | --- | --- | --- | --- | --- |
| 20261202_14:00 | chunk-03609855a7cc09327114ca55cb40fc91 | True | 64 | 154 | 109 | False |
| 20260606_09:00 | chunk-fbdb0cf947a1ebf5e6515744e9e5673d | True | 38 | 94 | 179 | False |
| 20260606_09:00 | chunk-31918b917c5d791dd0e697c34206bfca | True | 67 | 134 | 128 | False |

残差解释：电影提醒省略Overwatch名称，关键词相关性弱但可补足前日邀请；空调安装提醒与多条计划/讨论竞争；Q60目标提醒仅差一个槽位(rank31)。Q9/Q12/Q39存在确实扫描后预算跳过。Q36五月候选rank39/41，月份限定可修复。Q7/Q56的blog前提及部分冗余Gold需要语义复核，不能把映射文档漏召全部等同于必要事实缺失。已缓存窗口诊断还表明某些文档后段首句未进入512窗口，但多数被漏候选的首句仍可见，不能将全部漏召归因截断。

## 3. 确定性文本代理指标

Explicit sentence/line initial yes/no, first and last separately. No marker counts unmatched. Gold Answer: Yes normalized. Date proxy: compact/ISO/slash/full or abbreviated English month-day, time-of-day not required. No entailment claim.

| 有效组 | 有效n | 二元题n | 严格首词匹配 | 首处显式极性 | 末处显式极性 | Gold日期micro | Gold日期macro |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 66 | 49 | 17/49 | 35/49 | 34/49 | 111/162 (68.518519%) | 73.553391% |
| Structured | 65 | 48 | 31/48 | 34/48 | 35/48 | 104/160 (65.000000%) | 69.646520% |
| Verification | 66 | 49 | 39/49 | 39/49 | 39/49 | 106/162 (65.432099%) | 71.695527% |
| Combined | 63 | 48 | 35/48 | 35/48 | 36/48 | 108/156 (69.230769%) | 74.555933% |
日期是日期显式提及代理，不要求时分；first/last显式yes/no不等于语义结论。无标记计未匹配；非二元参考不计极性分母。

## 4. End-to-End 推理核验消融：本轮源审

四条缺失是Combined Q35/Q38/Q39和Structured Q39，涉及3道题，因此全齐配对是63题，不是62。

### 四组共同63题

| 方法 | Task Accuracy | Fully Supported | Correct & Fully Supported |
| --- | --- | --- | --- |
| Original | 44/63 (69.841270%) | 35/63 (55.555556%) | 33/63 (52.380952%) |
| Structured | 46/63 (73.015873%) | 40/63 (63.492063%) | 37/63 (58.730159%) |
| Verification | 47/63 (74.603175%) | 45/63 (71.428571%) | 42/63 (66.666667%) |
| Combined | 46/63 (73.015873%) | 42/63 (66.666667%) | 39/63 (61.904762%) |

### 全66题保守口径（缺失记未成功，但不捏造语义标签）

| 方法 | 有效回答 | Task Accuracy | Fully Supported | Correct & Fully Supported |
| --- | --- | --- | --- | --- |
| Original | 66 | 45/66 (68.181818%) | 35/66 (53.030303%) | 33/66 (50.000000%) |
| Structured | 65 | 47/66 (71.212121%) | 40/66 (60.606061%) | 37/66 (56.060606%) |
| Verification | 66 | 48/66 (72.727273%) | 45/66 (68.181818%) | 42/66 (63.636364%) |
| Combined | 63 | 46/66 (69.696970%) | 42/66 (63.636364%) | 39/66 (59.090909%) |

### 各组有效回答分母

| 方法 | Task Accuracy | Fully Supported | Correct & Fully Supported |
| --- | --- | --- | --- |
| Original | 45/66 (68.181818%) | 35/66 (53.030303%) | 33/66 (50.000000%) |
| Structured | 47/65 (72.307692%) | 40/65 (61.538462%) | 37/65 (56.923077%) |
| Verification | 48/66 (72.727273%) | 45/66 (68.181818%) | 42/66 (63.636364%) |
| Combined | 46/63 (73.015873%) | 42/63 (66.666667%) | 39/63 (61.904762%) |

每组Q1/Q7/Q14/Q54/Q56/Q80为uncertain，不计correct；Gold角色、blog前提、文章指称、抱怨配对、项目完成语义存在问题。支持性独立审查。Q3 Verification仍替换事件；Q10/Q49附加因果/同线程；Q29四组计划当完成；Q42四组把2天5小时误判不超过2天。

### 历史问答结果（不同评审批次，禁止和本轮混算配对差值）

| 批次 | 方法 | Task correct | Fully supported | Joint |
| --- | --- | --- | --- | --- |
| H3 historical masked review | Original | 34/66 | 30/66 | 24/66 |
| H3 historical masked review | Global | 39/66 | 32/66 | 28/66 |
| H3 historical masked review | Adaptive | 32/66 | 31/66 | 26/66 |
| H3 historical masked review | MMR | 27/66 | 25/66 | 21/66 |
| H3 historical masked review | Coverage | 12/66 | 14/66 | 10/66 |
| TinyBERT historical masked review | Original | 31/66 | 20/66 | 14/66 |
| TinyBERT historical masked review | TinyBERT | 49/66 | 32/66 | 28/66 |

BM25与本轮混合选择器没有对应已保存答案，端到端记N/A；原MiniRAG历史CSV自动评审与本轮受控四组也不混合。

## 5. 产物与来源

- retrieval_grid.csv/json：完整50配置×66题网格汇总；evaluated_selections.json：逐题选块、精确预算、Gold命中。
- residual13.json：问题、Gold、缺失Chunk原文及三种排名。
- source_audit_260.json：260条源审，旧native差异、分母、缺失。audit_first/second.json保留具体见证。
- source_validation.json：251唯一包、105目标覆盖、708见证验证。
- deterministic_metrics.json、deterministic_per_answer.json：极性、日期逐项记录。
- table_retrieval.csv/.tex、table_end_to_end.csv/.tex：论文表；CSV含历史各批次，TeX主推理表为本轮共同63题。
- 原来源：experiments/research_direction/mechanism_validation/runs/v1/{rankings,selections,evaluated,summary}.json；experiments/h3_selectors/runs/v1/inputs；experiments/event_temporal_grounding/runs/v1/{outputs,private_case_key}.json及blind/cases；qa_blind_review_20261018/rubric.json。

没有重新验证泛化效果，也未测量混合方法新答案质量。实验结果支持进一步验证候选选择取舍，不将同集网格最优或当前AI标签当作已成立的论文贡献。