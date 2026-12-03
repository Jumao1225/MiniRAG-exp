# 来源记录图与自动约束组装：全637题本地实验

## Material Passport

- 日期：2026-10-27；academic-research-suite / experiment-agent。
- 状态：自动选择、与选择分离的参考评价和预算核验已完成；没有新答案或新ACC。
- 选择器未读取Gold、旧评分、回答或20题人工/AI注释。全部选择封存后才运行此评价程序。
- 来源记录图保留原文、Chunk、文档、说话者表面名称、消息日期；不自动确认实体同一性或事件同一性。

## 1. 实际执行范围

- 全637题，解析规则触发110题，实际装入候选组47题；39题Context变化，其中7题Chunk集合变化。
- G1完整共同池扫描，G2倒排索引访问；637/637题最终Context完全一致。两者共享原文与规则，不能宣称提前融合质量更好。
- 自动来源记录22637条；全部1911份新/对照Context满足共同池、唯一性、30块上限与精确逐题Bq。
- 日期与状态仅是候选提示；query slot匹配不是已验证的完整证明。未添加新Reader提示词。

## 2. 辅助检索结果

Single只有505题可映射参考；Q297参考损坏。Null65无参考文档，均保留在全637问答分母中。下表不是ACC。

|方法|Multi宏召回|Multi完整|Single宏召回|Single完整|可映射571题宏召回|
|---|---:|---:|---:|---:|---:|
|G0 冻结Hybrid|93.47%|57/66|96.63%|488/505|96.27%|
|G1 同信息强后修复|94.23%|58/66|96.63%|488/505|96.36%|
|G2 来源图预索引组装|94.23%|58/66|96.63%|488/505|96.36%|

## 3. 配对变化

- Multi：完整题恢复1题（['0']）；退化0题（[]）。
- Single：完整题恢复0题（[]）；退化0题（[]）。
- answerable_mapped：完整题恢复1题（['0']）；退化0题（[]）。

## 4. 已有45条开发见证的保留检查

G0 43/45；G1 44/45；G2 44/45。这是开发见证是否在Sources内，不能当作完整支持率。

### Q0

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

- 组装Chunk：`['chunk-d368374bf62c54122423d6c289c189f3', 'chunk-13d736312db563e6f8583ce37dc4aa3b']`；Prompt tokens：6703 → 7719。
- 既有源文审计：天气延期的核心 Chunk 在共同池内但未入选；仅凭当前 Context 无法回答完整时间比较。尚未证明损失由来源错配造成。
- 候选原文（语义未独立核验）：`chunk-d368374bf62c54122423d6c289c189f3`：Just wanted to let you know that there will be some maintenance work in the building soon.
- 候选原文（语义未独立核验）：`chunk-13d736312db563e6f8583ce37dc4aa3b`：As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better!
### Q3

Did Li Hua send a message to Jennifer thanking her for the new training schedule before he requested a change in his training schedule for Thursday?

- 组装Chunk：`[]`；Prompt tokens：8504 → 8504。
- 既有源文审计：谢谢新计划是 2月4日16:00；2月11日改期请求是另一事件。旧回答改用 3月9日的同类请求，并把 2月4日15:00 称为 morning。替代改期是否可接受取决于事件指向，但 morning 与源时间不符；不能把所有问题归为缺召回。
### Q10

Did Wolfgang Schulz recommend the band learns "Viva la Vida" by Coldplay after he and Li Hua discussed what song to play this Sunday?

- 组装Chunk：`[]`；Prompt tokens：17341 → 17341。
- 既有源文审计：3月18日讨论周日曲目，6月25日推荐 Viva la Vida。旧回答把 after 变成同一轮对话内部的先后条件而答 No；两份参考文档均已召回。
### Q29

Has Wolfgang ever been to Hong Kong?

- 组装Chunk：`['chunk-76cb8e85a78ff9062a4bb2db54fa84df']`；Prompt tokens：16869 → 16869。
- 既有源文审计：12月19日只有出行计划；12月23日明确已抵达，12月28日有旅行照片回顾。当前 Hybrid 还召回了参考集合外的实际抵达 Chunk，因此不是只有计划却答已去的样本。
- 候选原文（语义未独立核验）：`chunk-76cb8e85a78ff9062a4bb2db54fa84df`：Just touched down in Hong Kong!
### Q38

How long does it take in total from LiHua planning on getting the air-conditioner to the air-conditioner been installed?

- 组装Chunk：`[]`；Prompt tokens：10154 → 10154。
- 既有源文审计：7月16日提出申请，8月12日11:00原文只说18:00将安装；8月24日确认运行良好。27天是申请至预约安装日的间隔，不能据预约证明精确完成时间。旧回答把约定升级为已完成。
### Q49

Did Li Hua agree to have dinner with Wolfgang after he told Wolfgang about the lunch arrangement?

- 组装Chunk：`[]`；Prompt tokens：8952 → 8952。
- 既有源文审计：1月5日午餐安排早于9月30日晚餐安排。旧回答将跨日期顺序限制成同一轮/同一安排的后续响应，且声称不存在随后晚餐；源文足以反驳这一总体否定。
### Q55

Did Adam Smith send Li Hua a reminder about the upcoming rent due date before Li Hua sent a message about having already transferred the rent on 20260301?

- 组装Chunk：`['chunk-f2e9e4e568be2f0520570cb81fa38306', 'chunk-5194b916174034e608f68234ed7b5625']`；Prompt tokens：5632 → 5632。
- 既有源文审计：题目明确指定 20260301 的转账通知，旧回答使用1月30日通知。正确的3月1日记录已在 Context；应以2月27日提醒与3月1日通知核对。通知说已转账，也不证明实际转账早于提醒。
- 候选原文（语义未独立核验）：`chunk-f2e9e4e568be2f0520570cb81fa38306`：Hey Li Hua, just a quick reminder that the rent is due soon!
- 候选原文（语义未独立核验）：`chunk-5194b916174034e608f68234ed7b5625`：Hey Adam, just wanted to let you know that I've already transferred the rent through bank transfer.
### Q61

Did Yuriko tell Li Hua about booking a seat at the "Central Perk" cafe before Li Hua sent her a message to confirm the details of their next meeting?

- 组装Chunk：`['chunk-38cf925beddfe6480a0d498c5503ba58', 'chunk-65774e8846a7a9ff2e40f24fd1085ade']`；Prompt tokens：9265 → 9265。
- 既有源文审计：2月25日订座通知早于3月3日确认消息。旧回答给出两日期却称先3月3日再2月25日；两核心文档均已召回。这首先是推理问题，不是来源绑定丢失的证据。
- 候选原文（语义未独立核验）：`chunk-38cf925beddfe6480a0d498c5503ba58`：😊 Just wanted to let you know I booked a seat at "Central Perk" café for tomorrow at 3pm.
- 候选原文（语义未独立核验）：`chunk-65774e8846a7a9ff2e40f24fd1085ade`：Just wanted to confirm if we’re still good for our meeting on March 6th at 2:00 PM to discuss the homepage updates.
### Q625

What specific measurements did Li Hua take for the window size before the installation of the curtain?

- 组装Chunk：`[]`；Prompt tokens：8590 → 8590。
- 既有源文审计：9月28日源文明示150 cm宽、120 cm高，当前回答也引用该内容。Null/Insufficient information 标签与这条直接证据冲突；保持旧结果不变，另列标注问题。

## 5. 结论口径

当前实验检验的是固定候选、预算和生成模板下的自动候选组装。参考召回升降都不足以推出答案质量改变；新的日期/状态提示也可能选错事件实例。G1/G2同信息同规则的相等结果是执行方式等效，不能作为新融合算法独立优越性的证据。

这批结果属于已看过数据上的一次冻结探索。没有根据新分数搜索参数；不对重复问题或共享文档作独立样本显著性主张。如发生退化，应先解释逐题选择机制，不能把负结果隐藏或自动调到超过旧分数。

## 6. 端到端状态

- 新ACC：未计算。新完整支持率：未计算。新正确且完整支持率：未计算。
- 历史Hybrid 89.01%仍是历史同源自动评分结果，不当作本版新分数。
- 需要在相同Reader、Prompt、参数及评价规则下为变更Context生成新答案；本轮未发出任何远程请求。

## 7. 复跑

```powershell
python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_constraint_selector.py -v
python experiments/evidence_preserving_fusion_20261027/run_constraints.py --run constraints_v2
python experiments/evidence_preserving_fusion_20261027/evaluate_constraints.py --run constraints_v2
```

现有目录不覆盖。冻结规则见CONSTRAINT_PROTOCOL_V1.md；逐题Context、原文trace、输入哈希、封存与预算校验均保留。