# 原生类型匹配与干净检索阶段诊断

## Material Passport

离线只读诊断；快照生成时间 2026-10-15T07:00:36.234447+00:00。执行 `python experiments/motivation_audit/mechanism_diagnostics.py`。未调用 API、重跑检索或修改算法。尚在运行时可反复重跑，以下分母均为本次实际读到的文件数。

## 实际 schema 与类型接口

已读取 `query_parsing_authorized/*.json` 的 `parsed.answer_type_keywords`（仅数字 ID、status=returned）；不是人工类型预测。原生 `get_types` 返回 `entity_type.lower()`，保留引号；原生 `get_node_from_types` 只 `strip('\"')`，随后按 Python 大小写敏感成员测试比较关键词，不调用 lower。两方法从当前 `networkx_impl.py` AST 原样加载运行，仅用只读图适配器提供 get_node。

对应源码：`minirag/kg/networkx_impl.py:148` get_types、`:160` get_node_from_types；`minirag/operate.py:1311` 用其生成 maybe_answer_list；`minirag/utils.py:404` cal_path_score_list 统计路径上的答案类型节点。

本次已返回解析 66/66 题；maybe_answer_count=0 的 63 题（比例 0.9545454545454546）。原始计数分布：`{'0': 63, '1549': 2, '1548': 1}`。

其中原生零匹配、仅大小写对齐后有候选的 59 题；大小写及引号都对齐后有候选的 63 题。这是集合基数诊断，未用这些替代集合重新打分或检索，不能声称修正后的性能收益。

| 原存储类型 | 节点数 | 原生去引号后的比较值 |
|---|---:|---|
| `"EVENT"` | 1219 | `EVENT` |
| `"PERSON"` | 308 | `PERSON` |
| `"LOCATION"` | 255 | `LOCATION` |
| `"ORGANIZATION"` | 243 | `ORGANIZATION` |
| `"CONCEPT"` | 125 | `CONCEPT` |
| `"UNKNOWN"` | 26 | `UNKNOWN` |
| `"PRODUCT"` | 11 | `PRODUCT` |
| `PERSON` | 10 | `PERSON` |
| `EVENT` | 10 | `EVENT` |
| `"TECHNOLOGY"` | 9 | `TECHNOLOGY` |
| `ORGANIZATION` | 9 | `ORGANIZATION` |
| `"OBJECT"` | 6 | `OBJECT` |
| `"TIME"` | 2 | `TIME` |
| `"PLANT"` | 2 | `PLANT` |
| `"FOOD"` | 2 | `FOOD` |
| `LOCATION` | 1 | `LOCATION` |
| `"EVENT"<|/"EVENT"` | 1 | `EVENT"<|/"EVENT` |
| `"EVENT"<|."BANK ROBBERY IN SAINT DENIS"` | 1 | `EVENT"<|."BANK ROBBERY IN SAINT DENIS` |
| `"TIME_REFERENCE"` | 1 | `TIME_REFERENCE` |

## 真实 clean trace 的阶段覆盖

本次仅汇总字段与当前原生 parser receipts 一致的 trace；不兼容项留在 JSON 中逐项披露。trace 的 scored_paths.Path 是 `[节点路径, [类型计数, 边投票计数]]` 列表；last_paths 为每 anchor 最后一个插入顺序路径；anchor_chunks.Path 已是原生 path2chunk 输出 Chunk 列表；selected_chunk_ids 是 kwd2chunk 的最终输出。

可读 trace 66，与当前解析一致 66。候选路径总数 4737765，每题最小/最大/平均 30169/106250/71784.31818181818；类型计分为0/非0的路径数 4496448/241317。

| 阶段 | 平均 Gold 文档 Recall | 全部支持文档覆盖题数 | Gold 文档命中引用总数 |
|---|---:|---:|---:|
| 候选路径全部节点 source 并集（宽泛来源包络） | 1.0 | 66/66 | 162 |
| last_paths 节点及 fallback anchor source 并集 | 1.0 | 66/66 | 162 |
| path2chunk 输出 anchor Chunk 候选 | 0.8705627705627705 | 45/66 | 139 |
| kwd2chunk 最终 top30 | 0.7716991341991342 | 36/66 | 122 |

在 anchor Chunk 候选已存在、最终 top30 遗漏至少一份 Gold 文档的题有 15 条，ID=`['0', '11', '12', '15', '18', '3', '33', '4', '48', '50', '56', '57', '58', '7', '9']`；共丢失 17 次 Gold 文档引用。

节点来源并集只表示可能关联到的原文范围，不能当成真正送入下一阶段的 Chunk；路径来源到 anchor_chunks 的差异还混合原生来源过滤、max_chunks 和路径映射。anchor_chunks→selected 的遗漏发生在最终合并排序阶段，但这是干净图诊断，不能据此归因于错误边。文档命中只需选中任意一块，也不等同答题句命中。

源码依据：`minirag/operate.py:1124` path2chunk；`:1220` kwd2chunk；`:1377` 调用，`chunk_nums=int(top_k/2)`，本实验 top_k=60。

## 真实题目与原文示例

### Q0

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

Gold=`Yes`；原标注=`20260121_10:00<and>20260701_10:00`。

原生 maybe_answer_count=0；候选路径 72190，last_paths 非空 177。anchor 候选/最终文档 Recall=1.0/0.5。最终排名阶段遗漏文档：`['doc-15427388ee5c762fabf064448f1bb719']`。

- `doc-15427388ee5c762fabf064448f1bb719`，原路径 `['dataset/LiHua-World/data/LiHua-World/week26/20260701_1000.txt']`：Time: 20260701_10:00 Tirion Fordring: As everyone can see, the storm and the rain have been going on for days! As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better! AdamSmith: Thanks for the update on the construction schedule. Guess we just need to be patient with the weather! Hope everyone is doing well despite the delays. MuradinBron
- `doc-d368374bf62c54122423d6c289c189f3`，原路径 `['dataset/LiHua-World/data/LiHua-World/week3/20260121_1000.txt']`：Time: 20260121_10:00 AdamSmith: Hi Li Hua! Just wanted to let you know that there will be some maintenance work in the building soon. Can you let me know if there are any times you'd prefer to avoid? Thanks! LiHua: Hey Adam! Thanks for the heads up. Mornings are usually best for me, so it would be great to avoid those if possible. Let me know the schedule when you have it! AdamSmith: Got it! I'll 

完整原文、逐题阶段命中文档及遗漏文档见同名 JSON；这些是来源覆盖审计，未判断每条关系的事实支持，也没有新增答案生成。

### Q11

Did Wolfgang's promotion announcement occur before he invited Li Hua for dinner on 20260430?

Gold=`Yes`；原标注=`20260428_18:30<and>20260930_16:00`。

原生 maybe_answer_count=0；候选路径 89966，last_paths 非空 202。anchor 候选/最终文档 Recall=1.0/0.5。最终排名阶段遗漏文档：`['doc-f3b43a150212bd9271962e77e34c1b80']`。

- `doc-7d122b277cef3c621ef95a6652c1fe1b`，原路径 `['dataset/LiHua-World/data/LiHua-World/week39/20260930_1600.txt']`：Time: 20260930_16:00 LiHua: Hey man! Wanna go have hot pot for dinner tonight? Let me know! WolfgangSchulz: Hot pot sounds perfect! Sichuan is my fave. What time are we thinking? LiHua: How about 7 pm? That should give us enough time to get ready! WolfgangSchulz: 7 pm works for me! Can’t wait for all that spicy goodness! 🍲🔥 LiHua: Yeah, me too! Should we pick up some drinks on the way? WolfgangSch
- `doc-f3b43a150212bd9271962e77e34c1b80`，原路径 `['dataset/LiHua-World/data/LiHua-World/week17/20260428_1830.txt']`：Time: 20260428_18:30 WolfgangSchulz: Hey! 🎉 I just got promoted! Want to celebrate with dinner the day after tomorrow? How about 6 PM? LiHua: Congrats on the promotion! That's awesome! 🎉 I'd love to join for dinner on Thursday at 6 PM. Where do you want to go? WolfgangSchulz: Thanks! How about our favorite Italian place? They have the best pasta! What do you think? LiHua: Sounds perfect! I’ve been

完整原文、逐题阶段命中文档及遗漏文档见同名 JSON；这些是来源覆盖审计，未判断每条关系的事实支持，也没有新增答案生成。

### Q12

Did Turalyon announce the construction updates and feedback from residents after Illidan Stormrage complained about the construction noise?

Gold=`Yes`；原标注=`20260526_15:40<and>20260527_10:00<and>20260528_15:00`。

原生 maybe_answer_count=0；候选路径 81429，last_paths 非空 197。anchor 候选/最终文档 Recall=0.6666666666666666/0.3333333333333333。最终排名阶段遗漏文档：`['doc-28842742b9cb2cd38b1cb7a8f8e427da']`。

- `doc-28842742b9cb2cd38b1cb7a8f8e427da`，原路径 `['dataset/LiHua-World/data/LiHua-World/week21/20260528_1500.txt']`：Time: 20260528_15:00 LiHua: Hey Yuriko! Do you have any tips for dealing with all the noise from the garden project? It’s been really hard to focus on work lately. YurikoYamamoto: Have you tried using noise-canceling headphones? They can really help. Also, consider setting up a quiet space with soft furnishings to absorb the sound. Music at a low volume might help create a nicer atmosphere too! Li
- `doc-711eaf7450247d3c79851e82ee2e9c64`，原路径 `['dataset/LiHua-World/data/LiHua-World/week21/20260526_1540.txt']`：Time: 20260526_15:40 IllidanStormrage: Hey everyone, I totally get the frustration with the noise. It really makes it hard to relax or focus on anything else. Hopefully, the admin can do something to help out! ArthasMenethil: Yeah, I feel you on that. It’s tough with all that construction going on. Maybe we should suggest some quieter hours for future work? Just a thought! RexxarRemar: I completel
- `doc-ab39590d11605e18bfeedc7879abc9d4`，原路径 `['dataset/LiHua-World/data/LiHua-World/week21/20260527_1000.txt']`：Time: 20260527_10:00 Turalyon: Hey everyone! So, I know noise is a concern for many. I'm planning to stick to our schedule and limit noisy activities from 2-3 pm. Do you guys think we should put up some temporary barriers or maybe use quieter tools during that timeframe? Would love to hear your thoughts! MalfurionStormrage: I agree with the idea of limiting the noisier activities during the early 

完整原文、逐题阶段命中文档及遗漏文档见同名 JSON；这些是来源覆盖审计，未判断每条关系的事实支持，也没有新增答案生成。

### Q5

Did Li Hua send a message to Jennifer asking for her opinion on protein supplements before he consulted her about his daily protein powder consumption?

Gold=`Yes`；原标注=`20260214_16:00<and>20261120_20:00`。

原生 maybe_answer_count=1549；候选路径 84772，last_paths 非空 180。anchor 候选/最终文档 Recall=1.0/1.0。最终排名阶段遗漏文档：`[]`。

- `doc-99779d9c370d6d05fcb66ac95fd6e6ee`，原路径 `['dataset/LiHua-World/data/LiHua-World/week6/20260214_1600.txt']`：Time: 20260214_16:00 LiHua: Hey Jennifer! Quick question for you. What's your opinion on the best type of protein supplement that could help me with my fitness goals? Thanks! JenniferMoore: Hey Li Hua! For your goals, I’d recommend looking into whey protein. It’s great for muscle recovery and building lean mass. If you’re looking for something plant-based, pea or rice protein can also be good opti
- `doc-fc83a671f82565e889d3aee41938b8e5`，原路径 `['dataset/LiHua-World/data/LiHua-World/week46/20261120_2000.txt']`：Time: 20261120_20:00 LiHua: Hey Jennifer! Quick question about my protein powder intake. How much should I be consuming daily to really support my fitness goals? JenniferMoore: Hey Li Hua! Generally, a good rule of thumb is to aim for about 1.6 to 2.2 grams of protein per kg of body weight, especially if you’re training hard. Just remember to factor in the protein you get from food too! 💪🥗 LiHua: 

完整原文、逐题阶段命中文档及遗漏文档见同名 JSON；这些是来源覆盖审计，未判断每条关系的事实支持，也没有新增答案生成。

## 完成度与可复现边界

尚无成功 parser 的 ID：`[]`。尚无完整 clean trace 的 ID：`[]`。

成功 receipts 和每个 trace 记录 SHA256。进行中的文件可能尚未写完整，该项列入 trace_read_errors 后跳过，不被当作零分。完成后重跑脚本即可使用完整分母。
