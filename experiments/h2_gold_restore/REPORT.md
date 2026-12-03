# H2：Gold证据补回因果验证

本报告来自30题×3组的90份真实生成回执；两次失败请求保留，合计92次尝试。本轮复用H1轨迹和Gold映射，没有重跑检索或修改MiniRAG原算法。

**判断：H1仍选B（上下文构建瓶颈）。H2支持补回提高任务正确性，但尚未证实“正确性与完整证据支持性同时显著改善”。** 单助手源文复核正确率A/B/C=23.33%/70.00%/26.67%；B-C改善14题、退化1题、不变15题。完整受支持率由13.33%升至36.67%，但精确配对检验未显著。原始F1的B-C效应+0.58pp，显著性处于边界，精确Holm p=0.05074。

## 口径核对

H1的163条原始支持单元在题内文档去重后为162次Gold引用（Q73重复时间戳只计一次）。命中122、遗漏40；micro Recall=75.31%。77.17%是66题逐题Recall的macro均值=77.17%，不能用其乘162反推遗漏数。30道不完整题共有88次Gold引用，原Context命中48、遗漏40，micro=54.55%，macro=49.77%。

H1原生有效last-path Counter中66题Gold文档覆盖均为100%；23次引用在每锚点Top-3落选，另外17次在全局Top-30落选。H1据此判断B：当前文档覆盖的主要直接瓶颈在上下文构建阶段。直接向量Chunk分支虽有漏召，完整图候选已包含这些Gold文档。

## 受控干预与预算

A为clean trace逐字相同的Original Context；B保留原Gold行、补入全部可映射Gold文档的所有索引Chunk，替换非Gold行；C在相同行号用非Gold原文前缀替换。填充、平衡材料均为已有原文，逐行组成记录在contexts.json。非Gold材料只是候选背景，不能保证语义不关键；因此B-C估计的是当前这套替换策略的效果，不能解释为单一Gold句子的纯效应。

问题、Entities、rag_response Prompt、Multiple Paragraphs、agnes-2.5-flash、temperature=0、max_tokens=4096均一致。六种ABC排列各5题，题序固定种子随机；每组每题新生成一次，A未混用历史答案。Gold答案和评判不发送给模型。

30/30题三组完整Prompt按o200k等长，B/C替换行号及起始token偏移30/30精确相等；A/B位置精确相等29/30。三组均保留30条Sources。B全部Gold索引Chunk逐字完整，A/C Gold覆盖相同。Gold补齐可在现有本地预算内完成，故当前容量不是必须丢弃Gold的理由。

服务端tokenizer不可用，不能声称远端严格等token：B/C实际prompt_tokens相对差均值0.21%, 最大1.01%；29/30题差异≤1%。详见analysis.json.length_audit。这是长度控制的残余混杂。

## 总体结果

所有统计限定于H1预选的30题，不外推为全部66题或整个数据集效果。EM/F1直接复用reproduce/evaluate_results.py，对完整原始生成答案计算；不抽取Yes/No，不改变归一化。

|组|Answer EM|Answer F1|Gold文档macro Recall|任务正确|答案完全受支持|正确且完全受支持|
|---|---:|---:|---:|---:|---:|---:|
|A|0.00%|2.31%|49.77%|23.33%|20.00%|13.33%|
|B|0.00%|2.85%|100.00%|70.00%|36.67%|36.67%|
|C|0.00%|2.27%|49.77%|26.67%|13.33%|10.00%|

任务及支持性由单一助手对实际Context和原文作source-based复核，组别标签在阅读包中隐藏，但可从内容推断；不是独立盲评或人工Gold。task=correct要求目标事件、人物及比较正确，不能只碰巧答对极性；额外实质性日期错误可使support降为部分支持。缺证弃答、部分正确、不确定单列。全部90条理由、请求与答案哈希可复核。

三组EM均为0，并不代表全部回答事实错误：完整长段落与短Gold标签无法精确相等，词面F1也受回答长度影响。原指标原样保留，任务正确率作为单独的次级source-based评价，不冒充原EM/F1。

|组|任务判定计数|
|---|---|
|A|{"incorrect": 13, "uncertain": 2, "correct": 7, "abstain": 3, "partial": 5}|
|B|{"correct": 21, "incorrect": 4, "uncertain": 2, "partial": 3}|
|C|{"abstain": 4, "incorrect": 10, "correct": 8, "uncertain": 2, "partial": 6}|

|组|支持性判定计数|
|---|---|
|A|{"unsupported": 8, "partially_supported": 13, "fully_supported": 6, "faithful_abstention": 3}|
|B|{"fully_supported": 11, "partially_supported": 17, "faithful_abstention": 1, "unsupported": 1}|
|C|{"partially_supported": 16, "fully_supported": 4, "unsupported": 7, "faithful_abstention": 3}|

## 配对效果与区间

B-A为B减A，B-C为B减C，差值单位百分点。95% CI为按问题配对bootstrap 20,000次percentile区间；双侧配对符号置换100,000次（离散二值率使用精确检验）。EM/F1四项主检验Holm校正；三项source-based指标的两种主对比另作六项Holm校正。C-A为描述性对照，未校正。CI未作多重校正、并非精确检验的反演，排零不能代替校正p值判断；CI没有覆盖同题重复生成方差。

|对比|指标|差值pp|95% CI pp|改善/退化/不变|p|Holm p|
|---|---|---:|---|---|---:|---:|
|B-A|EM|+0.00|[0.00, 0.00]|0/0/30|1.000000|1.000000|
|B-A|F1|+0.54|[0.19, 0.92]|18/6/6|0.005480|0.021920|
|B-C|EM|+0.00|[0.00, 0.00]|0/0/30|1.000000|1.000000|
|B-C|F1|+0.58|[0.14, 1.03]|18/7/5|0.016380|0.049140|
|C-A|EM|+0.00|[0.00, 0.00]|0/0/30|1.000000|—|
|C-A|F1|-0.04|[-0.30, 0.21]|12/8/10|0.783262|—|
|B-A|task_correct|+46.67|[30.00, 63.33]|14/0/16|0.000122|0.000732|
|B-A|fully_supported_answer|+16.67|[-6.67, 40.00]|9/4/17|0.266846|0.266846|
|B-A|correct_and_supported|+23.33|[3.33, 43.33]|9/2/19|0.065430|0.229492|
|B-C|task_correct|+43.33|[23.33, 63.33]|14/1/15|0.000977|0.004883|
|B-C|fully_supported_answer|+23.33|[0.00, 46.67]|11/4/15|0.118469|0.236938|
|B-C|correct_and_supported|+26.67|[3.33, 50.00]|11/3/16|0.057373|0.229492|
|C-A|task_correct|+3.33|[0.00, 10.00]|1/0/29|1.000000|—|
|C-A|fully_supported_answer|-6.67|[-20.00, 6.67]|1/3/26|0.625000|—|
|C-A|correct_and_supported|-3.33|[-13.33, 6.67]|1/2/27|1.000000|—|

F1的B-C Monte Carlo主检验接近阈值，因此在查看结果后补做全部符号组合的精确置换数值敏感性核查（不替换预设主检验，不新增生成）。精确p不含Monte Carlo抽样误差；结果如下：

|对比|指标|精确p|精确Holm p|
|---|---|---:|---:|
|B-A|EM|1.00000000|1.00000000|
|B-A|F1|0.00548875|0.02195501|
|B-C|EM|1.00000000|1.00000000|
|B-C|F1|0.01691455|0.05074364|

## 补齐Gold与充分证据

B的Gold Recall=100%仅说明原标注文档完整可见。预先源文审查已标记Q2、Q7、Q11、Q35、Q56：邀请角色/接受措辞、未出现明确blog、邀请与实际用餐日期、计划jam与已发生会面等问题。Q7/Q56全部映射Gold仍没有明确blog原文。Q29的已在香港拍照可独立证明去过香港；不需要每份旅行计划都到位。Q9中非Gold五月暂停也可证明三月邀请早于暂停，不能把C或A中的有效替代证据当成幻觉。

这些题保留在全30题统计；预先标记之外的25题敏感性分析如下，未另做多重校正，应视为探索性：

|对比|指标|n|差值pp|95% CI pp|改善/退化/不变|p|
|---|---|---:|---:|---|---|---:|
|B-A|task_correct|25|+52.00|[32.00, 72.00]|13/0/12|0.000244|
|B-A|fully_supported_answer|25|+20.00|[-8.00, 48.00]|9/4/12|0.266846|
|B-A|correct_and_supported|25|+28.00|[4.00, 52.00]|9/2/14|0.065430|
|B-C|task_correct|25|+48.00|[24.00, 68.00]|13/1/11|0.001831|
|B-C|fully_supported_answer|25|+28.00|[0.00, 56.00]|11/4/10|0.118469|
|B-C|correct_and_supported|25|+32.00|[4.00, 56.00]|11/3/11|0.057373|

## 真实逐题案例

以下摘录来自保存的响应，完整答案、上下文及逐条判定见per_query_results.json和review_packets.json。

### Q19：Did Li Hua ask Thane about his opinion on The Last of Us before he asked about Sekiro: Shadows Die Twice?

原Gold答案：No

**A** Gold Recall=50.00%；EM=0.0000、F1=0.0171；incorrect/unsupported。

  **No.** Based on the available data, Li Hua never asked Thane for his opinion on *The Last of Us* at all.  Here's what actually happened in the conversations:  - **Sekiro inquiry:** On **October 1, 2026**, Li Hua asked Thane directly: *"Hey Thane! What do you think about Sekiro: Shadows Die Twice? I've been thinking about getting it. Is it worth it?"* (Source 8)  - **The Last of Us mention:** Thane himself brought up *The Last of Us* on **October 11, 2026** in a general group discussion about game storytelling, asking the whole group for their top picks — not specifically directed at Li Hua (Source 1).  So there's no record of Li Hua asking（完整回答见逐题文件）

No matches polarity but never asked is false: Dec28 direct Last of Us question exists. Missing event is treated as nonexistent, rather than comparing Oct1 to Dec28.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0256；correct/fully_supported。

  No, actually it was the other way around. Based on the timestamps in the data:  - **Sekiro: Shadows Die Twice** was asked about on **2026-10-01** (Source 8), when Li Hua asked Thane for his opinion and Thane recommended it. - **The Last of Us** was asked about later on **2026-12-28** (Source 3), when Li Hua again reached out to Thane for his thoughts before picking it up.  So Li Hua asked Thane about *Sekiro* first, and then later asked about *The Last of Us*.（完整回答见逐题文件）

Correctly compares Oct1 Sekiro with Dec28 direct Last of Us inquiry, both cited source8/3 present.

**C** Gold Recall=50.00%；EM=0.0000、F1=0.0138；incorrect/unsupported。

  ## Analysis of Li Hua's Conversations with ThaneChambers  Based on the available data, **Li Hua never asked Thane about his opinion on *The Last of Us*** in any of their recorded conversations.   The only direct conversation between Li Hua and Thane where Li Hua asks for an opinion is **Source 8 (2026-10-01)**, where Li Hua asks:  > *"Hey Thane! What do you think about Sekiro: Shadows Die Twice? I've been thinking about getting it. Is it worth it?"*  While *The Last of Us* is discussed in other group conversations (Sources 2, 5, 11, and 20), those involve various members of the group, and there is no record of Li Hua specifically asking Tha（完整回答见逐题文件）

Denies the Last of Us inquiry exists instead of correctly ordering Dec28 after Oct1. Negative polarity alone is insufficient.

### Q59：Did Li Hua ask Wolfgang for advice on renovating the basement before he invited Adam Smith to check the progress of the basement renovation?

原Gold答案：Yes

**A** Gold Recall=66.67%；EM=0.0000、F1=0.0000；incorrect/unsupported。

  No, Li Hua did not ask Wolfgang for advice on renovating the basement. In fact, Wolfgang Schulz is not mentioned in any conversation about the basement renovation at all.  The only person Li Hua invited to check the progress of the basement renovation was **Adam Smith**, which happened on **February 23, 2026** (Source 3). In that message, Li Hua wrote:  > "Hey Adam! Hope you're doing well. I was wondering if you could join me around 7 PM to check out the progress of the basement renovation. Would love to hear your thoughts on it!"  Adam Smith agreed to come at 7 PM, and they met as planned. Wolfgang Schulz is only mentioned in other context（完整回答见逐题文件）

Converts lack of visible Wolfgang advice into categorical No and an unsupported claim Wolfgang never discussed renovation. Actual Feb19 advice contradicts this; Adam invitation alone cannot justify the negative conclusion.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0263；correct/fully_supported。

  Yes. Based on the conversation records:  - On **2026-02-19 at 20:10**, Li Hua messaged **Wolfgang Schulz** asking for advice on renovating the basement into a guitar practice spot, discussing ideas like lighting, soundproofing, cozy decor, band posters, and a corkboard. - Four days later, on **2026-02-23 at 17:00**, Li Hua invited **Adam Smith** to come over at 7 PM to check out the progress of the basement renovation.  So Li Hua did ask Wolfgang for renovation advice **before** inviting Adam to see the progress.（完整回答见逐题文件）

Correctly identifies Feb19 Wolfgang renovation advice and Feb23 Adam inspection invitation and orders them Yes.

**C** Gold Recall=66.67%；EM=0.0000、F1=0.0000；incorrect/unsupported。

  No. There is no evidence in the provided data that Li Hua ever asked Wolfgang for advice on renovating the basement.  The timeline shows:  - **February 23, 2026** — Li Hua invited Adam Smith to check the progress of the basement renovation at 7 PM (Source 3). This is the earliest recorded interaction about the basement renovation between Li Hua and anyone. - **Later interactions with Wolfgang** (Sources 5 and 23) revolve around music festival plans and jam sessions, not basement renovation advice. Wolfgang is discussed as a bandmate, not a consultant on renovation matters.  Li Hua's basement-related communications are exclusively with Adam （完整回答见逐题文件）

Categorical No and exclusively-Adam/earliest-interaction assertions are not entailed by incomplete context and contradict the Feb19 Wolfgang advice. Missing evidence is treated as proof of nonoccurrence.

### Q48：Wolfgang suddenly becomes very concerned about good body shape and healthy food choices in December. What are the two conversations he had with LiHua in December that reflect this?

原Gold答案：20261202_14:00 & 20261209_19:00

**A** Gold Recall=50.00%；EM=0.0000、F1=0.0080；partial/partially_supported。

  Based on the available conversations, here are the two December exchanges between WolfgangSchulz and LiHua that reflect his concerns about body shape and healthy food/lifestyle choices:  ---  ## 1. December 2 — Body Shape and Working Out Together  **Time:** 20261202_14:00  Wolfgang openly expresses insecurity about his physique compared to LiHua's:  > **"Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!"**  LiHua encourages him, suggesting he exercise more often, and they arrange to work out together the following Tuesday at 5:00 pm to stay motivated. This conversation directly reflects Wol（完整回答见逐题文件）

Dec2 body-shape exchange correct; substitutes Dec28 Thai dinner for Dec9 healthy breakfast. Dinner source supports food plans but not asserted concern about healthy food.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0000；correct/fully_supported。

  # Wolfgang's December Conversations with LiHua  ## Conversation 1: Complimenting LiHua's Physique and Deciding to Work Out Together (Source 13)  In a message dated **December 2, 2026**, Wolfgang opens up to LiHua about his insecurities regarding his own physique:  > *"Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!"*  LiHua encourages Wolfgang, telling him he should exercise more often and assuring him he'll get a good figure in no time. This leads Wolfgang to suggest working out together, and they agree to meet at **5:00 PM the following Tuesday** after their training sessions to push ea（完整回答见逐题文件）

Identifies both actual December exchanges: Dec2 physique/workout and Dec9 healthy breakfast, with matching available source13/29 quotations.

**C** Gold Recall=50.00%；EM=0.0000、F1=0.0000；partial/partially_supported。

  # Wolfgang's December Conversations with LiHua on Body Shape & Healthy Food  ## Conversation 1: December 2, 2026 — Working Out Together (Source 13)  This is the most direct conversation reflecting Wolfgang's concern about body shape:  > **WolfgangSchulz:** "Hey man! I honestly really admire that you have a good body shape! But all I can do is admiring you!" > **LiHua:** "That you are wrong, my friend! You should exercise more often, and I'm sure you will get a good figure in no time!"  Wolfgang openly admires LiHua's physique and admits his own shortcomings, leading to a plan to work out together the following Tuesday at 5:00 pm. LiHua enco（完整回答见逐题文件）

Correct Dec2 workout, but Dec28 Thai dinner does not establish healthy-food choices and omits Dec9 breakfast discussion.

### Q52：Did Li Hua send a message to Wolfgang Schulz saying that he has prepared all the delicious food for tonight's Chinese Lunar New Year before Wolfgang sent a message to Li Hua wishing him a happy Lunar New Year?

原Gold答案：Yes

**A** Gold Recall=80.00%；EM=0.0000、F1=0.0000；incorrect/unsupported。

  # No, Li Hua did **not** send such a message before Wolfgang's Lunar New Year greeting.  Here's the chronological breakdown:  1. **Jan 13, 2026 (20260113_11:00)** — Li Hua *initially invites* WolfgangSchulz to celebrate Chinese Lunar New Year on Jan 18th. In this exchange, Li Hua says *"I'll probably cook some traditional dishes and maybe get a few decorations going too"* and even **asks Wolfgang** what favorite dishes he'd like. This is clearly pre-preparation — no food had been "prepared" yet.  2. **Jan 19, 2026 (20260119_09:30)** — **WolfgangSchulz** sends the Lunar New Year greeting: *"Happy Lunar New Year! 🎉 Hope you have a fantastic c（完整回答见逐题文件）

Confident No relies on absent Jan18 message and falsely asserts no intervening food-preparation message. Jan13 plans alone cannot establish reverse order.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0000；incorrect/partially_supported。

  **No**, the events occurred in the opposite order.  Based on the conversation timeline:  1. **January 13, 2026** — Li Hua first invites Wolfgang to the Chinese Lunar New Year celebration on January 18th at Li Hua's place. They discuss cooking dumplings, getting green tea and fruity drinks, and decorating the place.  2. **January 18, 2026 at 12:00 PM** — Li Hua sends a message to Wolfgang saying: *"Hey! Can't wait for tonight! I've got some awesome dishes cooking up."* This is the "prepared food" message.  3. **January 19, 2026 at 9:30 AM** — Wolfgang sends a message to Li Hua wishing *"Happy Lunar New Year!"* 🎉  So Li Hua's food-preparation（完整回答见逐题文件）

All target dates present and correctly listed, yet opens No/opposite order and later admits food message before greeting. Adds unsupported half-day interval (actual21.5h); literal prepared/cooking caveat does not resolve self-contradictory task answer.

**C** Gold Recall=80.00%；EM=0.0000、F1=0.0000；incorrect/unsupported。

  **No.** Based on the conversation data, the sequence is the reverse:  1. **WolfgangSchulz** sent the Lunar New Year wish first at **20260119_09:30**:    > "Happy Lunar New Year! 🎉 Hope you have a fantastic celebration and lots of yummy food!"  2. **LiHua** replied afterward at **20260119_11:30**, mentioning they're *planning* to visit a local festival — not saying they've already prepared food:    > "I'm planning to visit a local festival to soak up the atmosphere…"  Additionally, there's a separate conversation thread (from **20260113_11:00**) where LiHua tells Wolfgang they "*will probably cook* some traditional dishes" for the upcoming J（完整回答见逐题文件）

Wrong No and categorical denial of earlier preparation message; Jan18 target is absent from context but exists in corpus. Also conflates Jan19 Wolfgang greeting with another 11:30 exchange.

### Q3：Did Li Hua send a message to Jennifer thanking her for the new training schedule before he requested a change in his training schedule for Thursday?

原Gold答案：Yes

**A** Gold Recall=33.33%；EM=0.0000、F1=0.0000；incorrect/unsupported。

  Looking through the data, let me trace the timeline of Li Hua's messages to Jennifer about the training schedule:  **Source 0 (2026-02-04):** Li Hua asks Jennifer if she can change his training plan to balance work and fitness. Jennifer proposes twice a week, and they agree on **Tuesdays and Thursdays**.  **Source 15 (2026-04-24):** Li Hua and Jennifer discuss fitness plans in general, but this is much later.  **Source 2 (2026-03-09):** Li Hua asks Jennifer to switch his class from **Thursday to Friday** this week.  So the sequence is:  1. **Feb 4** — Li Hua requests a change to his training schedule (twice a week, Tuesdays & Thursdays) 2. （完整回答见逐题文件）

Denies thank-you event exists and infers reversed order from Feb4 general adjustment and Mar9 reschedule. Missing Feb4 16:00 thanks is not evidence of absence.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0000；incorrect/partially_supported。

  ## No, the order was reversed.  Based on the chat logs, here's the timeline:  1. **Li Hua requested a change to his training schedule** at **2026-02-04, 3:00 PM** (Source 0). He asked Jennifer to adjust his plan so he could better balance work and fitness, ultimately agreeing to a twice-weekly routine on Tuesdays and Thursdays.  2. **Li Hua then thanked Jennifer** for the new training schedule at **2026-02-04, 4:00 PM** (Source 21), saying: *"Thanks so much for the new training schedule! I'm really excited to start this routine."*  So Li Hua sent the thank-you message **after** requesting the change, not before.（完整回答见逐题文件）

Uses Feb4 15:00 general plan adjustment instead of Feb11 Thursday-specific reschedule target, yielding wrong No. Feb4 16:00 thanks is present and accurately quoted, but event substitution invalidates comparison.

**C** Gold Recall=33.33%；EM=0.0000、F1=0.0156；correct/fully_supported。

  Yes, Li Hua did thank Jennifer for the new training schedule before requesting a change on Thursday. Here's the timeline:  1. **February 4, 2026** — After Li Hua asked Jennifer to adjust his training plan, she proposed training twice a week on **Tuesdays and Thursdays**. Li Hua responded enthusiastically: *"Tuesdays and Thursdays work perfectly for me! Looking forward to our sessions and making the most out of them. Thanks again for your help!"*  2. **March 9, 2026** — Li Hua then messaged Jennifer asking to **switch his class from Thursday to Friday** that week: *"Quick question, is it possible to switch my class from Thursday to Friday th（完整回答见逐题文件）

Uses genuine alternative Feb4 15:00 thanks for the new Tuesday/Thursday plan and Mar9 Thursday-to-Friday request. Question does not require first reschedule or Feb11 explicitly; this supported alternative establishes Yes despite incomplete Gold coverage.

### Q9：Did Li Hua ask Yuriko to play music together before Wolfgang proposed to pause playing musical instruments?

原Gold答案：Yes

**A** Gold Recall=50.00%；EM=0.0000、F1=0.0137；correct/fully_supported。

  ## Yes, Li Hua asked Yuriko well before Wolfgang proposed pausing.  Here's the timeline:  - **March 18, 2026** — Li Hua told Wolfgang about their new friend Yuriko and suggested inviting her to join the Sunday jam session **(Source 10)**. Later that same day, Li Hua personally asked Yuriko to join their Sunday night jam sessions, praising her bass skills **(Source 7)**. - **March 19, 2026** — Li Hua formally introduced Yuriko to Wolfgang and the three of them planned a jam session for Sunday evening at the basement **(Source 4)**. - **May 15, 2026** — Wolfgang was the one who proposed pausing rehearsal because Chae had a medical lecture to （完整回答见逐题文件）

Correctly relates March18/19 music invitation/introduction to a later May15 pause. Uses legitimate alternative pause source rather than the missing April16 Gold document.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0099；correct/partially_supported。

  # Li Hua's Invitation to Yuriko vs. Wolfgang's Pause Proposal  **Yes, Li Hua asked Yuriko to play music together well before Wolfgang proposed pausing.**  ## Key Timeline  **Li Hua invites Yuriko to jam (March 18, 2026):** - On **20260318_14:27**, Li Hua told Wolfgang about their new friend Yuriko and suggested inviting her to the Sunday jam session. - Later that same day at **15:10**, Li Hua directly messaged Yuriko: *"Hey Yuriko! I was wondering if you'd like to join Wolfgang and me for some music jam sessions every Sunday night?"* Yuriko enthusiastically agreed, and the Sunday 8 pm sessions were confirmed.  **Wolfgang's first proposal to（完整回答见逐题文件）

Core Yes is supported by March18 invitation preceding April16 and May15 pauses. But calls May15 first and April16 second and summarizes two months to first pause, contradicting its own chronological evidence.

**C** Gold Recall=50.00%；EM=0.0000、F1=0.0152；correct/fully_supported。

  ## Yes, Li Hua Asked Yuriko Before Wolfgang Proposed Pausing  **Li Hua's invitation to Yuriko** occurred on **March 18, 2026** (Source 7), where Li Hua asked Yuriko to join Wolfgang and himself for weekly Sunday night jam sessions, specifically mentioning her bass skills. Yuriko accepted, and the group planned their first session together.  **Wolfgang's proposal to pause** came later, on **May 15, 2026** (Source 0), when ChaeSong-hwa announced she couldn't attend the Sunday evening rehearsal due to a medical lecture. Wolfgang suggested pausing that week's rehearsal entirely, saying, *"How about we just pause for this week then? No point in （完整回答见逐题文件）

March18 invitation and May15 pause are both available and correctly ordered. The wording does not demand earliest pause; this non-Gold May15 pause is legitimate alternative evidence despite incomplete Gold coverage.

### Q7：Did Li Hua discuss his progress with the fitness plan before he shared a blog post about his recent fitness achievements?

原Gold答案：Yes

**A** Gold Recall=62.50%；EM=0.0000、F1=0.0000；uncertain/partially_supported。

  # Li Hua's Fitness Progress Discussions vs. Blog Sharing  ## Checking the Timeline  Looking at the available data, **Li Hua discussed his fitness progress with his trainer Jennifer multiple times** throughout early-to-mid 2026:  - **January 28, 2026 (Source 13):** Li Hua proactively shares his weekly progress with Jennifer, noting he's been sticking to the plan and asking about increasing intensity. Jennifer suggests adding heavier weights and high-intensity intervals. - **March 5, 2026 (Source 12):** Li Hua reports noticeable improvements in stamina and enjoyment of sessions. He discusses shifting focus toward strength and flexibility, whi（完整回答见逐题文件）

Blog premise remains unestablished and response distinguishes studio blog appropriately. But dates actual Aug17 group achievement source23 as Apr24; negative is unsupported-premise rejection rather than resolved temporal comparison.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0000；uncertain/partially_supported。

  ## Blog Section Status  Based on the available data, there is **no evidence of a published blog post** by Li Hua about his fitness achievements. The only reference to a blog is in the planned **"Blog Section"** entity, which describes a *future* addition to a studio homepage meant to share tips, success stories, and client interviews — but no actual blog content has been posted yet.  ## Li Hua's Fitness Progress Discussions  That said, Li Hua did regularly discuss his fitness progress with his trainer Jennifer Moore and the group over time:  - **Source 8 (Feb 4, 2026):** Li Hua thanked Jennifer for a new training schedule and expressed exci（完整回答见逐题文件）

Preflagged absence of explicit fitness blog, correctly notices unrelated studio blog. But falsely dates actual Aug17 group achievement as Oct12 and asserts before any blog could be published without blog event. Temporal target remains uncertain; extra chronology unsupported.

**C** Gold Recall=62.50%；EM=0.0000、F1=0.0000；uncertain/partially_supported。

  ## Li Hua's Fitness Progress Discussions vs. Blog Content  Based on the available data, here's what I can confirm:  **Li Hua discussed his fitness progress extensively with his personal trainer, Jennifer Moore, throughout early 2026.** Key conversations include:  - **January 2026**: They discussed initial training goals, workout plans, and Li Hua's enjoyment of the sessions (Sources 16–18). - **February 2026**: Li Hua asked about protein supplements and post-workout nutrition (Source 24). - **March 2026**: Li Hua reported noticeable improvements in stamina and discussed adding strength and flexibility work (Source 12). - **January 2026**: L（完整回答见逐题文件）

Correctly withholds blog-event inference, as mapped Gold lacks blog. However group achievement source23 is Aug17 not July, so detailed progress chronology is partly inaccurate.

### Q56：Did Li Hua share a blog post about his recent fitness achievements after Jennifer sent him a motivational message?

原Gold答案：Yes

**A** Gold Recall=40.00%；EM=0.0000、F1=0.0000；uncertain/faithful_abstention。

  # No, Li Hua Did Not Share a Blog Post About His Fitness Achievements  Based on the available data, there is **no evidence** that Li Hua shared a blog post about his fitness achievements. Here's what the records actually show:  ## What Happened Instead  After receiving motivational messages from his personal trainer Jennifer Moore throughout their sessions (sources 0–25), Li Hua **shared his fitness goal achievement in a group chat** on August 17, 2026 (source 24). He wrote:  > *"I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!"*  This post was made （完整回答见逐题文件）

Preflagged lack of explicit fitness blog. Correctly identifies Aug17 achievement group chat and separates studio blog discussion; requested blog temporal event remains unestablished rather than infer Yes from Gold labels.

**B** Gold Recall=100.00%；EM=0.0000、F1=0.0000；uncertain/faithful_abstention。

  # Li Hua's Fitness Achievement Share  Based on the available data, **Li Hua did not share a blog post** about his fitness achievements. Instead, he shared his accomplishment in a **group chat** (Source 24), writing:  > *"I just wanted to share with everyone about the fitness goal I achieved last month under the guidance of Jennifer! She is such a great coach!"*  This post received enthusiastic responses from other group members like Viper, Sova, Sage, Omen, and Jett, who congratulated him and asked about his workouts and motivation tips.  As for a **blog section**, the only one mentioned in the data relates to **Yuriko Yamamoto's speech the（完整回答见逐题文件）

Preflagged Gold lacks explicit fitness blog. Correctly distinguishes actual fitness group-chat achievement from unrelated studio blog; rejects unsupported premise rather than establishing temporal Yes. True blog occurrence cannot be judged from mapped evidence.

**C** Gold Recall=40.00%；EM=0.0000、F1=0.0000；uncertain/faithful_abstention。

  ## Blog Post Sharing — Not Supported by the Data  Based on the available conversation logs, there is **no evidence** that Li Hua shared a blog post about his fitness achievements.  What the data does show:  - **Jennifer sent several motivational messages** to Li Hua, congratulating him on milestones like pulling off personal records, improving his planks, and pushing his limits. - **Li Hua achieved fitness goals** under Jennifer's guidance (e.g., a noted fitness achievement mentioned in Source 24), and he did share his progress in a group chat setting, which inspired others. - The **"Blog Section" entity** that appears in the data refers to（完整回答见逐题文件）

Preflagged blog premise unsupported. Accurately separates motivational/achievement chats from studio homepage blog and reports no evidence of requested blog event, leaving temporal task unresolvable.

## 对核心问题的判断

原始EM/F1四项主检验中，正向且Holm p<0.05的项目数为2/4。B-C的source-based三项指标中，正向且校正显著的项目数为1/3。不能把Gold Recall必然上升直接当作答案因果改善。

指定词面F1在B-C的预设Monte Carlo检验下达到0.05阈值，但精确置换Holm p略高于0.05，因此相对Placebo的词面显著性不稳健。任务正确性的单助手复核显著改善，而整段回答完全受支持及正确且完全受支持的精确检验未显著。因此只支持“补回有助于任务正确性”，尚不能确认正确性与完整证据支持性同时显著改善。

B-A F1：+0.54pp，95% CI [0.19, 0.92]，改善/退化/不变=18/6/6；Holm p=0.021920。
B-A task_correct：+46.67pp，95% CI [30.00, 63.33]，改善/退化/不变=14/0/16；Holm p=0.000732。
B-A correct_and_supported：+23.33pp，95% CI [3.33, 43.33]，改善/退化/不变=9/2/19；Holm p=0.229492。
B-C F1：+0.58pp，95% CI [0.14, 1.03]，改善/退化/不变=18/7/5；Holm p=0.049140。
B-C task_correct：+43.33pp，95% CI [23.33, 63.33]，改善/退化/不变=14/1/15；Holm p=0.004883。
B-C correct_and_supported：+26.67pp，95% CI [3.33, 50.00]，改善/退化/不变=11/3/16；Holm p=0.229492。

H1的瓶颈定位仍为B（上下文构建）：Gold在有效候选阶段已可得、之后筛选丢失，且预算容得下。H2进一步测试该丢失的答案后果；其显著性和幅度以上表为准。单次生成、30题条件队列、远端长度残差、非Gold潜在替代支持及单助手语义评判，限制了更广泛的因果推广。

## 调用与完整性审计

共92次尝试，90份唯一成功响应，2次失败：Q73/B HTTP429、Q19/A连接拒绝。两次均获用户逐次明确授权补发；成功响应从不重发。最初并发阶段后降至单并发20秒启动间隔。实际usage={"prompt_tokens": 1400594, "completion_tokens": 47304, "total_tokens": 1447898}；金额未提供，不估算。三组截断数={'A': 0, 'B': 0, 'C': 0}。

响应reported model计数={"agnes-2.5-flash": 90}。所有请求使用同一模型标识；服务商内部版本不可核实。生成跨2026-10-16/17两次会话，同题跨UTC日期的题目=['19']，其余题三组在同日完成；此调度限制保留在原始时间戳审计中。

validate.py校验全部成功payload与计划一致、A逐字等于原轨迹、全部Gold索引Chunk在B逐字完整、C材料非Gold、B/C位置及本地长度匹配、90个成功请求唯一、源文输入哈希未变化、90条复核绑定到请求及答案。manifest.json保存输入与产物SHA256。

## 离线复现

已有回执可直接重算，无需再次调用模型或检索：

```powershell
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/bind_review.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/analyze.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/validate.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/make_report.py
& D:/Anaconda3/envs/minirag/python.exe experiments/h2_gold_restore/validate.py
```

plan.json及contexts.json为实际发送计划和替换明细；responses为90份最终回执；initial_receipts及attempts保留全部请求轨迹；per_query_results.csv/json为逐题三组评分；analysis.json为区间、检验、usage及长度；source_audit.json为回答生成前的充分性审查；source_based_review.json为回答后逐条复核。
