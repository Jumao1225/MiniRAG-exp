# H1：Gold Supporting Evidence 逐阶段保留诊断

## Material Passport

日期：2026-10-16。对象：原版 MiniRAG + LiHua-World 的全部66道Multi问题，162次Gold文档引用。状态：VERIFIED_OFFLINE_DIAGNOSTIC。复用已保存候选、路径、锚点选块、完整Context和Gold映射；重建Counter/排名仅用于解释既有选择，66题均与原轨迹精确一致；另用Q0/Q19的已存路径重放原生path2chunk，365个锚点的完整Counter值和排名与诊断重建一致，未重新搜索邻居或候选。新增检索0次、LLM调用0次、删边0次、原算法修改0处。

**判断：B．主要瓶颈在上下文构建阶段。** 原生有效来源Counter仍覆盖全部Gold，每锚点Top-3筛选先丢失23次Gold文档引用，最终Top-30再丢失17次；40次最终遗漏全部定位于这两个选择环节。当前77.17%是逐题文档Recall的宏平均。

## 阶段定义与统计

Gold按已存在的Supporting Evidence时间戳映射到原始会话文档。每题每个Gold文档为一次引用，同一文档跨题会重复计数；命中该文档任一Chunk即计覆盖。该定义复现现有77.17%，不是句子级或事实级充分性评估，不修改原Gold。

| 阶段 | Supporting Evidence Recall（宏平均） | 命中Gold引用 | 全部Gold完整题数 |
|---|---:|---:|---:|
| 原始Chunk向量候选 Top-30（独立分支） | 87.79% | 139/162 | 48/66 |
| 原始实体候选的来源包络 | 100.00% | 162/162 | 66/66 |
| 原始关系候选的来源包络 | 95.91% | 156/162 | 60/66 |
| 原始候选三分支来源并集 | 100.00% | 162/162 | 66/66 |
| 全部候选图路径节点来源包络 | 100.00% | 162/162 | 66/66 |
| 末路径节点来源包络 | 100.00% | 162/162 | 66/66 |
| 末路径实际有效Counter，取3块之前 | 100.00% | 162/162 | 66/66 |
| path2chunk：每锚点Top-3之后 | 87.06% | 139/162 | 45/66 |
| kwd2chunk：完整排名池，取30块之前 | 87.06% | 139/162 | 45/66 |
| kwd2chunk：最终Top-30之后 | 77.17% | 122/162 | 36/66 |
| 序列化后的最终Context（66题均已保存） | 77.17% | 122/162 | 36/66 |

原始组合来源包络平均含412.56份文档，语料共442份；其100%召回是宽泛的来源可用性，不代表精确检索或事实验证。关键的进一步证据是：**考虑原生首条关系来源、描述过滤、already_node缓存和末路径行为后的实际Counter，仍覆盖162/162次Gold引用。**所以本轮23+17次丢失不是仅凭宽泛图可达性推断，而是有与日志选块完全一致的Counter/排名见证。

原始Chunk向量结果在mini分支主要用于重合加权，不会自动与图选出的Chunk并集后送入LLM。该分支本来命中的Gold中有26次在最终Context缺失，图分支另补回9次该向量分支未命中的Gold；还有14次直接候选和最终Context都未命中，但它们在图分支有效Counter中已经存在。因此不能把直接Chunk检索的12.21个百分点缺口直接解释为整个系统不可恢复的初始检索缺口。

## 候选完整但最终Context不完整

| “候选完整”的操作定义 | 完整候选题数 | 后续变为不完整 | 占该候选完整组 | 占全部66题 |
|---|---:|---:|---:|---:|
| 直接Chunk向量Top-30 | 48 | 16 | 33.33% | 24.24% |
| 原始三分支来源包络 | 66 | 30 | 45.45% | 45.45% |
| 实际末路径有效Counter | 66 | 30 | 45.45% | 45.45% |
| 每锚点Top-3后候选池 | 45 | 9 | 20.00% | 13.64% |

直接向量候选已完整但最后不完整的16题：2, 3, 4, 8, 9, 11, 19, 29, 33, 35, 37, 45, 53, 55, 58, 73。
锚点候选完整但最终不完整的9题：0, 9, 11, 15, 33, 48, 50, 57, 58。
最终不完整共30/66题（45.45%）；Top-30造成额外丢失涉及15题，其中6题在Top-30之前已经不完整，所以“最终筛选发生丢失的15题”不等于“由完整变不完整的9题”。

## 40次遗漏的代码定位

| 机制 | Gold引用丢失 | 涉及题数 | 宏平均Recall下降 |
|---|---:|---:|---:|
| 每锚点Top-3 | 23 | 21 | 12.94个百分点 |
| 最终Top-30 | 17 | 15 | 9.89个百分点 |

1. **每锚点限3块。** [operate.py:1339](../../minirag/operate.py#L1339)固定`max_chunks=3`，[operate.py:1206](../../minirag/operate.py#L1206)及非fallback分支的`count_dict.most_common(max_chunks)`只保留3个来源。本轮全部23次相关遗漏都有Gold来源在有效Counter内但排名>3的见证。计数相同的来源按Counter插入顺序取舍，没有检查所选3块是否构成问题所需的完整证据。

2. **最终限30块并按启发式分数聚合。** [operate.py:1378](../../minirag/operate.py#L1378)将预算设为`top_k/2=30`，[operate.py:1247](../../minirag/operate.py#L1247)取`final_chunk.most_common(chunk_nums)`。分数来自实体名称向量Score、首候选加倍和首Chunk与向量Chunk重合时的十倍乘数；没有多跳证据完整性约束。全部17次相关遗漏都有原始排名>30的见证，完整排名前30与落盘选块完全相等。

3. **没有显式图路径分数排序。** 原生`cal_path_score_list`、`edge_vote_path`计算类型/关系票数，但并不按路径分数排序；`path2chunk`的非fallback分支最终使用循环末次的`count_dict`，而不是已累计的`node_chunk_id`。这是现存实现行为；本轮没有修改它。本轮末路径的有效来源仍完整，所以不能把当前40次Gold遗漏都归因于这个已知实现问题或类型接口失配。

4. **Context序列化没有额外丢失。** [operate.py:1395](../../minirag/operate.py#L1395)写入完整已选Chunk，[operate.py:1472](../../minirag/operate.py#L1472)直接格式化进system prompt。66题的CSV文本与所选Chunk序列逐项相等，没有发生选中Chunk存在、序列化Context反而缺失的样本。

每道问题每份Gold文档的阶段存在性、丢失机制、Counter排名或最终排名见证，均见 [evidence_lineage.json](evidence_lineage.json)；便于筛选的扁平版为[evidence_lineage.csv](evidence_lineage.csv)。

## Token Budget是否足够

**本轮证据损失是Chunk预算分配/选择造成，未发现token不足强制截断的证据。** 对每题构造仅用于容量核查的Gold oracle：保留原Entities与问题，将Sources替换为该题全部Gold文档的全部索引Chunk。这是已知Gold后的离线容量上界示例，不是新的检索算法，也没有把它发送给LLM。

| 容量核查 | 全部66题 | 最终证据不完整的30题 |
|---|---:|---:|
| 全部Gold索引Chunk≤30块 | 66/66 | 30/30 |
| Gold完整prompt代理长度不大于现有prompt | 66/66 | 30/30 |
| Gold完整prompt+预留4096≤本地声明32768（代理token） | 66/66 | 30/30 |
| 直接追加遗漏Gold后，prompt+4096≤32768（代理token） | 66/66 | 30/30 |
| 假设Sources真的限4000，完整Gold Sources可放入 | 63/66 | 28/30 |

全部Gold最多10块；完整Gold prompt为507–6089个o200k代理token。30个失败样本的完整Gold prompt仅507–5239，各自原prompt却为5650–24973。可见现有容量能容纳完整Gold，但原选择策略把容量分配给了其他内容。全局30块足够并不意味着每锚点3块限制自动允许完整Gold通过。

`QueryParam.max_token_for_text_unit=4000`声明在[base.py:29](../../minirag/base.py#L29)，但当前mini Context构建函数未读取该字段，全部66题实际Sources均超过4000代理token。真正执行的是[base.py:35](../../minirag/base.py#L35)的500-token实体描述限制，它针对Entities表，不是Sources正文截断。若将来另行施加4000-token Sources硬限制，Q7、Q22、Q56的全部Gold索引Chunk不能原样全放入；这不是当前77.17%的成因。

`llm_model_max_token_size=32768`是本地字段声明，本mini链路没有将其作为输入截断规则或已确认的provider窗口；`max_tokens=4096`来自现有pilot的输出上限。上表32768/4096只作显式容量情景核查。所有本地长度均使用已校验缓存的o200k_base，不是Agnes精确计费token；6份真实回执的prompt_tokens与代理值不同。没有据此声称已验证全部66题的远端真实窗口或服务端内部截断行为。

## 实际发送给LLM的Context：严格区分观测范围

66题均有已构建的最终Context，但仅6题找到原版A组已返回的真实生成请求：Q0、Q4、Q5、Q16、Q19、Q46。逐份核对请求payload、原计划、payload哈希、A组trace哈希、完整system prompt和问题。**6/6份请求中的Context与原版clean trace完全相同，发送前没有额外证据丢失。**

这6题已发送Context的宏平均Recall=62.50%，全部Gold完整为2/6；它们是既有诊断抽样，不能替代全66题77.17%的总体数。其余60题实际发送阶段记N/A，没有为了补齐这一列重新调用LLM。客户端记录可证明发送的文本，不能证明模型内部有效注意或provider未做未披露的处理。

## 真实失败案例

### Q0

Did Adam Smith send a message to Li Hua about the upcoming building maintenance schedule before the administrators announced a temporary change in the construction schedule due to weather conditions?

原始直接Chunk候选Recall=50.00%；有效Counter=100.00%；锚点Top-3=100.00%；最终Context=50.00%。

- **Gold `20260701_10:00`**：在最终完整排名中为第54，分数1.468687，第30名分数2.998796；因此被Top-30排除。
  原文：dataset/LiHua-World/data/LiHua-World/week26/20260701_1000.txt
  摘录：Time: 20260701_10:00 Tirion Fordring: As everyone can see, the storm and the rain have been going on for days! As a result, our construction has to be postponed, and hopefully, it will resume soon once the weather gets better! AdamSmith: Thanks for the update on the construction schedule. Guess we just need to be patient with the weather! Hope everyone is doing well despite the delays. MuradinBronzebeard: Hope everyone is staying safe. Let's make the most of this time and plan for planting when things clear up! 🌼 TirionFordring: Absolutely! Once the weather clears, we can focus on getting ever

容量核查：全部Gold共3个索引Chunk，完整Gold prompt=1883个代理token；原最终prompt=8592。没有必须因总token容量丢弃这些Gold的迹象。

该题的真实A组回执确认发送的Context缺少7月1日天气延期文档；模型回答明确表示找不到天气导致工期变化的证据。这是原始输入缺失与回答表述对应的真实样本；本报告不把答案中出现Yes等同于完整回答正确。完整回执摘要保存在actual_sent.json。

### Q19

Did Li Hua ask Thane about his opinion on The Last of Us before he asked about Sekiro: Shadows Die Twice?

原始直接Chunk候选Recall=100.00%；有效Counter=100.00%；锚点Top-3=50.00%；最终Context=50.00%。

- **Gold `20261228_14:00`**：在见证锚点`"THE LAST OF US"`的有效Counter中为第7、分数1；所有见证锚点均未进入各自Top-3。其分数与被保留的3块相同，按原Counter插入顺序落选。
  原文：dataset/LiHua-World/data/LiHua-World/week52/20261228_1400.txt
  摘录：Time: 20261228_14:00 LiHua: Hey Thane! What do you think about The Last of Us? I'm thinking of picking it up. Would love to hear your thoughts! ThaneChambers: Oh man, The Last of Us is a masterpiece! The story is super gripping and emotional. The characters are really well developed too. Plus, the gameplay is intense! If you love a good narrative, I totally recommend it. You won't regret it! 😊 LiHua: Awesome! Sounds like a must-play for sure. How does it compare to other games you've played? ThaneChambers: It's definitely one of the best out there! The storytelling sets it apart from a lot of 

容量核查：全部Gold共2个索引Chunk，完整Gold prompt=1082个代理token；原最终prompt=24973。没有必须因总token容量丢弃这些Gold的迹象。

### Q12

Did Turalyon announce the construction updates and feedback from residents after Illidan Stormrage complained about the construction noise?

原始直接Chunk候选Recall=66.67%；有效Counter=100.00%；锚点Top-3=66.67%；最终Context=33.33%。

- **Gold `20260528_15:00`**：在最终完整排名中为第69，分数1.119272，第30名分数5.500581；因此被Top-30排除。
  原文：dataset/LiHua-World/data/LiHua-World/week21/20260528_1500.txt
  摘录：Time: 20260528_15:00 LiHua: Hey Yuriko! Do you have any tips for dealing with all the noise from the garden project? It’s been really hard to focus on work lately. YurikoYamamoto: Have you tried using noise-canceling headphones? They can really help. Also, consider setting up a quiet space with soft furnishings to absorb the sound. Music at a low volume might help create a nicer atmosphere too! LiHua: Thanks for the advice! I’ll definitely look into the headphones and maybe try some cozy setups at home. Music would definitely help make the noise less annoying! YurikoYamamoto: Glad you found it

- **Gold `20260526_15:40`**：在见证锚点`"GARDEN RENOVATION"`的有效Counter中为第7、分数3；所有见证锚点均未进入各自Top-3。其分数与被保留的3块相同，按原Counter插入顺序落选。
  原文：dataset/LiHua-World/data/LiHua-World/week21/20260526_1540.txt
  摘录：Time: 20260526_15:40 IllidanStormrage: Hey everyone, I totally get the frustration with the noise. It really makes it hard to relax or focus on anything else. Hopefully, the admin can do something to help out! ArthasMenethil: Yeah, I feel you on that. It’s tough with all that construction going on. Maybe we should suggest some quieter hours for future work? Just a thought! RexxarRemar: I completely agree! Maybe if they could adjust the schedule a bit, it would make a big difference for everyone. The noise can really get overwhelming. Let's hope the admin takes our concerns seriously! MuradinBr

容量核查：全部Gold共4个索引Chunk，完整Gold prompt=2567个代理token；原最终prompt=24788。没有必须因总token容量丢弃这些Gold的迹象。

### Q7

Did Li Hua discuss his progress with the fitness plan before he shared a blog post about his recent fitness achievements?

原始直接Chunk候选Recall=62.50%；有效Counter=100.00%；锚点Top-3=75.00%；最终Context=62.50%。

- **Gold `20260610_16:00`**：在见证锚点`"LIHUA"`的有效Counter中为第331、分数4；所有见证锚点均未进入各自Top-3。其分数与被保留的3块相同，按原Counter插入顺序落选。
  原文：dataset/LiHua-World/data/LiHua-World/week23/20260610_1600.txt
  摘录：Time: 20260610_16:00 LiHua: Hey Jennifer! Just checking in on my fitness journey. I've been feeling good about the workouts, but I really want to focus on improving my endurance. Any tips you can share? Thanks! JenniferMoore: Hey Li Hua! So glad to hear you've been feeling good! To boost your endurance, try incorporating longer cardio sessions and interval training into your routine. Mix up your activities, like cycling, running, or even swimming. Also, don’t forget to focus on proper hydration and nutrition! Let's chat more about it in our next session. 💪 LiHua: Thanks for the advice! I'll de

- **Gold `20260630_18:00`**：在最终完整排名中为第32，分数2.390075，第30名分数2.622769；因此被Top-30排除。
  原文：dataset/LiHua-World/data/LiHua-World/week26/20260630_1800.txt
  摘录：Time: 20260630_18:00 LiHua: Hey Jennifer! I've been wanting to add some flexibility and balance work to my routine. I think it would be very helpful for my overall fitness goal. What do you have in mind? JenniferMoore: Hey! I'm thinking of incorporating some yoga and dynamic stretching techniques. These will really help improve flexibility and balance. We can start with a few sessions next week! What do you think? LiHua: Sounds awesome! I'm really looking forward to it. I think it’ll complement my current workouts nicely. What days are you thinking for the new sessions? JenniferMoore: How abou

- **Gold `20260325_19:00`**：在见证锚点`"LIHUA"`的有效Counter中为第396、分数4；所有见证锚点均未进入各自Top-3。其分数与被保留的3块相同，按原Counter插入顺序落选。
  原文：dataset/LiHua-World/data/LiHua-World/week12/20260325_1900.txt
  摘录：Time: 20260325_19:00 JenniferMoore: Hey Li Hua! 😊 I just wanted to check in on how you've been feeling about your progress this month. I’m really impressed with your commitment! For next month, I think focusing on strengthening your lower limbs would be awesome. It’ll really help with overall stability and performance. What do you think? 💪 LiHua: Thanks, Jennifer! I've actually been feeling pretty good about my progress. Lower limb exercises sound great. I’m definitely up for that! Do you have specific workouts in mind? JenniferMoore: Awesome to hear you're feeling good! 🌟 We can incorporate s

容量核查：全部Gold共10个索引Chunk，完整Gold prompt=5239个代理token；原最终prompt=13643。没有必须因总token容量丢弃这些Gold的迹象。

Q7原标注有8份支持文档；本报告按原标签计算，不声称8份都对回答逻辑不可替代。该题在两个筛选环节都发生遗漏，适合作为阶段混合损失案例。

## 复现

在仓库根目录运行：

```powershell
$env:PYTHONHASHSEED='0'
$env:PYTHONDONTWRITEBYTECODE='1'
& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/diagnose.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/verify_counter_replay.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/make_report.py
```

输入均已有，分词器使用已校验的本地缓存；缺失/哈希变化/Counter或排名与原日志不符即中止。诊断器没有调用检索入口、embedding、LLM或索引写回。它从已记录的有序路径重建原生缓存状态及末次Counter，对所有锚点Top-3断言相等；最终排序执行的是从原源码AST加载的scorednode2chunk/kwd2chunk，仅回放已存在的锚点候选，并对原Top-30逐项断言相等。

产物：`per_query.csv/json`逐题阶段召回与容量；`evidence_lineage.csv/json`全部162次Gold引用及40次丢失见证；`rankings.json`原生最终完整排名；`cases.json`真实案例完整来源；`actual_sent.json`6份原版请求；`source_references.json`带行号的原源码片段；`native_counter_validation.json`为2题365个锚点的原生完整Counter重放验证；`manifest.json`输入SHA256与检查覆盖。

早期适配请求回执时，payload哈希的JSON空白约定和请求文件缺少response_truncated字段曾触发检查中止；已按原项目哈希函数和实际finish_reason处理，未用失败轮次生成统计。原生Counter验证首次已通过内容比对，但写回执时遇到路径str/Path类型差异，修正后重跑验证并成功保存。正式统计来自一次完成全部66题的诊断运行。

## 判断边界

**选B，而不是A或C：** 直接Chunk分支本身仍有漏召，但完整系统里这些Gold已进入原生有效Counter；当前最终遗漏可以逐条定位到之后的Top-3/Top-30，而非无法取得这些原文。这不表示初始候选精度已经理想：候选包络很宽、与问题无关的来源较多，可能加重后续选择压力。本结论定位的是当前77.17%文档覆盖的直接损失环节，不是跨数据集的通用优劣判断。

**没有选D的原因：** 66题的构建端观测完整，40次遗漏都有可复核排名见证，足以定位该瓶颈；实际LLM发送只有6题并不妨碍判断损失已发生在发送前。其余60题的发送和模型内部行为仍未观测。

Supporting Evidence为原Gold文档标签，存在标注冗余或事件日期不匹配的已知疑点（例如Q11）；本轮不重新定义Gold、不给出事实或句子级召回，也不以文档覆盖代替答案准确率。
