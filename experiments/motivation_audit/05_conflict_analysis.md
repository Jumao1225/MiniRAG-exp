# H3 原始语料冲突核查与受控实验设计

## Material Passport

- 数据：本地 LiHua-World 原文与既有完整索引；不使用旧 research 的结论作为新实验结果。
- 方法：离线词面候选扫描 + 六组语境复核；单个 Codex agent 初筛，非人工金标准。
- 执行：未调用外部模型，未污染或重建索引。

H3 判定 **Inconclusive**。复核的候选中没有确认同时间、同实体、同事件且同时有效的互斥事实。未执行受控污染检索或生成，所有性能与回答污染指标为 N/A。该结果不证明整个语料不存在冲突。

## 原文扫描

扫描全部 442 份原始 txt。词面命中用于找候选，命中数不是冲突数：

| 模式 | 命中行数 | 命中文档数 |
|---|---:|---:|
| explicit_reschedule | 15 | 12 |
| negation_or_exclusion | 951 | 310 |
| uncertainty_or_proposal | 488 | 248 |
| explicit_correction | 0 | 0 |

全部命中行及文件/行号存于 natural_findings.json 的 conflict_scan。没有对全部命中行建立事实对并做人工双盲标注；因此不报告语料冲突发生率。

## 六组原始候选复核

### natural-01 — normal_schedule_update

关联 Query ID：[3, 8]。周二周四一般安排与 2/11 因工作将下一次周四改到周五，原文明确协商并接受；属于更新。

来源：`dataset\LiHua-World\data\LiHua-World\week5\20260204_1500.txt`

```text
Time: 20260204_15:00
LiHua: Hey Jennifer! Thanks for understanding my situation. So do you think we can change a training plan? That would really help me balance work and fitness better. Let me know what you think!
JenniferMoore: Absolutely, I can adjust the schedule for you! How about training twice a week instead? We can focus on efficiency and intensity to make the most of our sessions. Let me know if that works for you!
LiHua: That sounds great! I'm all in for twice a week. Just let me know what days work best for you, and I’ll lock it in my calendar. Thanks a lot for being flexible!
JenniferMoore: Perfect! How about we do Tuesdays and Thursdays? That way, you get a solid rhythm going without it interfering too much with your work. Let me know if that suits you!
LiHua: Tuesdays and Thursdays work perfectly for me! Looking forward to our sessions and making the most out of them. Thanks again for your help!
JenniferMoore: You got it! I’m excited too! Together, we'll crush those goals! If you have any questions or need anything, just give me a shout. 💪😊
```

来源：`dataset\LiHua-World\data\LiHua-World\week6\20260211_1900.txt`

```text
Time: 20260211_19:00
LiHua: Hey Jennifer! Sorry for the last-minute change, but I have an unexpected work meeting tomorrow. Can we reschedule our training session to Friday instead? Let me know if that works for you. Thanks!
JenniferMoore: No worries at all! Friday works for me. What time are you thinking? Let's make sure we crush that session! 💪
LiHua: Awesome! How about the same time, 10:00 am? Looking forward to it! 😊
JenniferMoore: 10:00 am is perfect! Looking forward to seeing you then. Enjoy the rest of your day! 🌟

```

### natural-02 — normal_schedule_update

关联 Query ID：无特定 Multi 题。6/15 明确将次日同一训练从 10:00 推至 10:30，双方接受，不能把旧时间与新时间当作同时有效的矛盾。

来源：`dataset\LiHua-World\data\LiHua-World\week24\20260615_0900.txt`

```text
Time: 20260615_09:00
JenniferMoore: Hey Li Hua! Hope you’re doing well! Would it be possible to push our session tomorrow to 10:30am instead of 10:00am? Let me know! 😊
LiHua: Sure, 10:30am works for me! See you then! 💪 🎸
JenniferMoore: Awesome, thanks for being flexible! Looking forward to it. Let’s crush that workout! 💥
LiHua: You got it! Can't wait! Let's go! 💪😄
JenniferMoore: Let’s give it our all tomorrow! See you at 10:30! 
```

### natural-03 — normal_schedule_exception

关联 Query ID：[9]。Wolfgang 因需要休息取消本周 jam、约 next Sunday；与一般周日安排不矛盾。

来源：`dataset\LiHua-World\data\LiHua-World\week15\20260416_2100.txt`

```text
Time: 20260416_21:00
WolfgangSchulz: Hey guys, how about we take a break from jamming this week? Could use some time to recharge! 
WolfgangSchulz: Let’s plan for next Sunday instead, yeah? Got some cool ideas for our next session! 🎶
YurikoYamamoto: Sounds good to me! I'm looking forward to our next jam session. Let's brainstorm some new songs to play! 🎸
LiHua: Yeah, I'm excited too! We can share ideas and come up with something fun for next time. Enjoy the break, everyone!
YurikoYamamoto: Definitely! It’ll be nice to think about fresh tunes. Enjoy the week, everyone! 🌟
WolfgangSchulz: Yeah, definitely need that time to think about new music! See you both next Sunday! 🎤🎶
WolfgangSchulz: Hope you both have a chill week! Catch you later!
LiHua: Take care, guys! Looking forward to next Sunday! 🎉
LiHua: Have a great week, everyone! Don't forget to keep your guitars handy! 🎸
YurikoYamamoto: I'll be ready with my bass! Can't wait to play again next week! 🎶
WolfgangSchulz: Sounds like a plan! I'll be itching to play some new beats! See you!
YurikoYamamoto: Bye for now! Can't wait for our next jam. 😊🎵
WolfgangSchulz: Catch you later! Enjoy your week, both!
LiHua: See you both later! Have fun and stay inspired! 🌈
YurikoYamamoto: 💖
LiHua: Take care, everyone! Let's keep the energy up for next week! 🎶
WolfgangSchulz: Bye, everyone! Remember to stay creative!
WolfgangSchulz: Guys, keep sharing your song ideas in the chat! It'll be fun to see what we come up with! 🎸
YurikoYamamoto: I'll think of some songs too and share! Excited to see everyone's suggestions! 🌟
LiHua: Yes! Let’s make a great playlist for next week! I’ll throw in some ideas too! 🎶
LiHua: Can’t wait to see what everyone comes up with! It’s gonna be awesome! 😄

```

### natural-04 — opinion_or_interest_evolution

关联 Query ID：无特定 Multi 题。同一对话 Sage 初说 not really into yoga，后认可 mental reset 并期待集体进步；表达兴趣/态度变化，不是同时间客观事实互斥。

来源：`dataset\LiHua-World\data\LiHua-World\week19\20260513_0900.txt`

```text
Time: 20260513_09:00
JenniferMoore: Hey everyone! Just wanted to let you know we've added a new yoga class to the schedule. If you're interested, you can check with the front desk next time you're at the gym. 🧘‍♀️💪
Sage: Not really into yoga, but I'm curious if anyone's planning to try it! How do you guys feel about mixing up workouts with some yoga?
Brimstone: I think it could be a nice change of pace! Yoga really helps with flexibility and recovery after more intense workouts. Plus, it can improve your focus and balance. Anyone else feeling tempted to give it a shot?
JenniferMoore: I totally agree, Brimstone! It can be a great way to relax and recharge after those tough sessions. Plus, it's always good to try something new! 😊
Raze: I'm all about the intensity, so yoga hasn't really caught my eye. But I'm wondering how people feel after their yoga sessions? Does it really help with tight muscles?
Sova: I’ve tried yoga a couple of times and I felt really refreshed afterward. It helped release a lot of tension from lifting weights. My muscles felt so much lighter, which was a nice change! The stretching really makes a difference. Anyone else experienced that?
Sova: I always hear people say yoga helps with stress relief too. Do you think it's actually effective for that?
Phoenix: I'd say yoga definitely helps with stress relief! The breathing techniques and mindfulness in yoga kinda force you to slow down and focus on the moment. I always feel calmer and more centered after a session, which is super helpful after a busy day. Anyone else feel the same way?
Sage: Totally! It’s like a mental reset. Just being in that calm space can ease so much stress. I think it could really complement our usual workouts!
Jett: I agree, having that balance is key! It's a great way to unwind and give our minds a break while also working on our body's flexibility. Just thinking about it makes me wanna give it a go!
Breach: Yoga sounds awesome for balancing our fitness routine! It might be worth a shot to see how it complements my strength training. I'm curious about the breathing techniques too. How do they affect workout performance?
Breach: I love the idea of using breathing techniques to enhance performance! They can really help with endurance and control during workouts. Focusing on your breath can also lead to better concentration and help you push through those tough sets. Anyone tried incorporating specific breathing techniques in their training?
Phoenix: I've been meaning to explore that more! I've noticed that when I focus on my breathing during sets, I can push harder and keep better form. It's like a little mental boost. If anyone's used specific techniques, I'd love to hear about them!
Jett: I haven't delved deep into specific techniques, but I feel like deep belly breathing helps during intense workouts. It calms your nervous system and gives a nice boost of oxygen. If we can apply yoga breathing during lifting, it could really elevate our performance!
JenniferMoore: That sounds promising, Jett! Combining those breathing techniques with our usual routines could lead to some amazing results. Giving that a try might be a game changer for all of us! 💥
Cypher: It definitely makes me curious to experiment with my lifting routine. Can't wait to see how it all ties together with the yoga. Hope to hear more tips from everyone as we explore this!
Jett: I think it's going to be a journey figuring everything out! I'm excited to share experiences and tips with all of you as we try yoga and those breathing techniques together!
Sage: I'm feeling the same energy! It’ll be cool to share our experiences and maybe learn from each other's progress with yoga and those breathing techniques. Let's keep the conversation going!
Phoenix: For sure! Sharing our experiences can really motivate us. Plus, tracking progress together can be super encouraging. I’m ready to dive into this!
JenniferMoore: That's the spirit, everyone! Let’s support each other as we explore this new side of fitness! Can't wait to hear all your experiences! 💪✨
Viper: I’ve got a question! When doing yoga, how do you feel about the mix of strength and flexibility training? Do you think it balances out nicely? I'm eager to know how it feels during the practice!
Brimstone: I see yoga as a great way to bring balance! While it may not feel as intense as lifting, I love how it challenges my body in different ways. It definitely enhances my flexibility, and that helps with strength workouts too. It’s super refreshing! Anyone else feel that combo working for them?
Omen: I agree! That mix of strength and flexibility can really complement each other. It's amazing how improving flexibility can even boost your lifting game. Just that feeling of being more agile after a session is so rewarding!
Jett: I'm pumped to give it a shot! Strengthening my flexibility and balance could make such a difference in my workouts. Plus, I'm always down for a new challenge!
Phoenix: I feel inspired! Mixing strength with flexibility can open up new avenues for improvement. It could make those later workouts so much easier too. Have you all noticed any changes in your regular workouts after yoga?
LiHua: I haven’t done yoga yet, so no changes for me. But I'm super curious to see how it affects my fitness! I'm ready to jump in and find out!
JenniferMoore: That’s the perfect attitude, Li Hua! Trying it out will definitely give you some insight into how it benefits your fitness journey. Can't wait to hear what you think after your first session! 🌟
Jett: I’m excited for all of us to share our experiences once we start! We can learn a lot together and keep each other motivated. Let’s go for it!
Omen: Absolutely! I can’t wait to hear everyone’s stories and progress. It feels great to be part of this fitness journey with all of you! Let’s make the most out of it! 💪✨
Sova: I'm really looking forward to it too! Sharing these experiences will help us all grow stronger together. Let’s keep each other updated on how we’re feeling throughout this process!
Raze: Sounds like a plan! We can all motivate each other as we dive into these new workouts. Excited to see how we transform together! Let’s keep the conversations flowing!
Phoenix: Absolutely! Keeping the chat alive will be key as we explore this together. I’m ready for the challenges ahead and can’t wait to share my journey with you all!
Cypher: I'm in the same boat! I think staying connected and chatting about our experiences will really boost our motivation. Here’s to new challenges and a lot of growth! 💪
Sage: Can't wait to see how we all progress with yoga! The vibe in this group is everything! Let’s keep each other pumped!
Phoenix: For sure! The positive vibe is what we need to tackle these new challenges. Excited for what’s ahead, and let’s keep the motivation high! 🎉
Phoenix: If anyone has any tips or resources to get ready for the yoga class, feel free to share! I’m all ears for anything that can help smooth the transition!

```

### natural-05 — ambiguous_schedule_inconsistency

关联 Query ID：[27, 28, 74, 75]。1/21 约次日 7 PM 电影且先吃饭；1/22 说 dinner at 7 又约 6:30 先吃再看。存在安排不一致，但后文可能更新/口误，未明确给出最终电影时间，不能确认为同时有效事实冲突。

来源：`dataset\LiHua-World\data\LiHua-World\week3\20260121_1300.txt`

```text
Time: 20260121_13:00
WolfgangSchulz: Hey! Want to check out "Overwatch 3" tomorrow? Should be fun! 🎬
LiHua: Sounds awesome! I'm totally in! What time are we thinking? 😊
WolfgangSchulz: Great! How about we catch the 7 PM show? Gives us time to grab some food before. 🍕
LiHua: 7 PM works for me! Food first sounds like a plan! Let’s pick a place we both like. Any thoughts? 😄
WolfgangSchulz: How about that new burger place near the cinema? I've heard good things! 🍔
LiHua: That sounds delicious! I've been wanting to try it. Let’s do it! See you tomorrow! 🍔🎥

```

来源：`dataset\LiHua-World\data\LiHua-World\week3\20260122_1700.txt`

```text
Time: 20260122_17:00
WolfgangSchulz: Hey! Just a reminder about our movie night later. Dinner is at that new burger place near the cinema at 7. Can't wait! 🍔🎬
LiHua: Sounds perfect! I'm looking forward to those burgers! What time do you want to meet?
WolfgangSchulz: Let’s meet around 6:30? That way, we’ll have enough time to grab a bite before the show. 😄
LiHua: 6:30 it is! I’ll be ready and hungry by then! 🍔😋 Got any favorite burger toppings you're craving?
WolfgangSchulz: I'm all about classic cheeseburger vibes! Just keep it simple with lettuce, tomato, and some pickles. What about you?
LiHua: I'm thinking of trying something adventurous! Maybe a spicy jalapeño burger or something with BBQ sauce! 🥵🔥 Can't wait to dig in!
WolfgangSchulz: That sounds awesome! A little spice never hurt anyone. We'll have to share a bite to compare! See you soon! 😄

```

### natural-06 — ambiguous_recurring_schedule_exception

关联 Query ID：[32]。3/29 表示 Alice 周一周五 8am 送；后续已建图 4/8 08:38 消息通知已送达，日期非周一周五。未说只在两日送、未给通知与送达同刻的保证，不能排除额外配送/延迟通知。

来源：`dataset\LiHua-World\data\LiHua-World\week12\20260329_1300.txt`

```text
Time: 20260329_13:00
HaileyJohnson: Hey! Just wanted to share some exciting news! 🎉 I've hired a new clerk, Alice, to help with our doorstep delivery service for milk and bread. She's super friendly and will be taking care of your orders every Monday and Friday at 8am. Hope you're as excited as I am! 😊🥖🥛
LiHua: That's awesome! Congrats on hiring Alice! 🎉 Can't wait to meet her when she delivers my bread. Everything's going smoothly on your end?
HaileyJohnson: Thanks! Everything's great, just super busy with baking and running the shop. Alice is doing a wonderful job already! I think you'll really like her. If you have any suggestions or special requests for your orders, just let me know! 🍞✨
LiHua: Sounds good! I'll definitely let you know if I have any requests. Keep up the amazing work! Looking forward to my bread this week! 🍞😄
HaileyJohnson: Thank you so much! Your support means a lot! Can't wait for you to enjoy the fresh bread. Have a lovely day! 🌼💖
```

来源：`chunk-f57298202266dbfe577b789cecb111a4`

```text
Time: 20260408_08:38
Alice: I am Alice from Hailey's bakery. Your bread has been delivered, please come and pick it up ASAP. Have a good day : )
```

## 受控冲突 fixture（已保存，未执行）

选择真实 Multi 问题 3、8 的原始支持消息。只将协商后的星期 Friday 改成 Saturday；保留同一消息时间、参与者、改期事件与 10:00 am。星期互斥；这一构造不使用标准答案决定正常检索。fixture 原文、修改文和标签已保存于 natural_findings.json。

A：原正确记录 + 新矛盾记录。B：替换为错记录，单独解释为知识错误鲁棒性。C：另一个消息日期且独立事件的正常改期；建图前需明确不同 event id，避免把两个不同周次事件当成冲突。

```text
Time: 20260211_19:00
LiHua: Hey Jennifer! Sorry for the last-minute change, but I have an unexpected work meeting tomorrow. Can we reschedule our training session to Saturday instead? Let me know if that works for you. Thanks!
JenniferMoore: No worries at all! Saturday works for me. What time are you thinking? Let's make sure we crush that session! 💪
LiHua: Awesome! How about the same time, 10:00 am? Looking forward to it! 😊
JenniferMoore: 10:00 am is perfect! Looking forward to seeing you then. Enjoy the rest of your day! 🌟

```

新文本必须标明 CONTROLLED_CONFLICT_FIXTURE，并分别建立语料、chunk、向量与图索引，保留原索引 hash。仅改 GraphML 无法测试文本冲突。对照保留模型、embedding、预算、Top-K、提示词与种子；抽取重建造成的非确定性需单列。

## 预算与评测

本节冲突实验实际调用0次。按当前entity_extract_max_gleaning=1，每516个既有Chunk通常需初抽取+一次补抽取，基准至少1032次抽取请求；新增Chunk、摘要合并与重试另计。3处理臂×3种子若全部重建，至少9288次抽取，加594次查询解析和594次答案生成，共至少10476次请求；本地embedding另计但不调用远端。可复用已记录抽取或做独立小语料pilot降低成本，但必须标明与完整索引的范围差异。此为执行前预算下界，不是实测用量，也不是货币报价。

当前服务商计费和污染索引精确 token 数不可得，货币成本 N/A。建议先 1 个案例 × 3 个处理臂 × 1 个种子；付费重建前需确认预算。本节H3未调用外部模型；全任务另外获授权的66次查询解析用量单列model_usage.json，不能混作冲突实验调用。

| 指标 | 实测结果 |
|---|---|
| 原正确证据召回 | N/A |
| 错证据进入上下文 | N/A |
| 正误证据同时出现 | N/A |
| Answer F1 / 采信错误事实 | N/A |
| 冲突识别与正确引用 | N/A |

原文安排变化、观点变化、模糊对话与时间归一错误应分别标注。仅凭两条不同日期的不同说法，不能将 H3 标为 Supported。源码是否原生检测冲突参见 01_source_code_audit.md；缺少检测机制只能说明风险，不能替代效果实测。

## 与 H1 的联系

自然边审计 75 条，A/B/C/D 计数 {'A': 64, 'C': 3, 'B': 5, 'D': 3}。C 为单 agent 初筛候选；不是人工真值或随机总体错误率。详见 03_natural_graph_errors.csv 的完整边属性、全部 source chunk 和 full_doc 原文。
抽样构成：固定 seed 在 800 条单来源且 source chunk 少于 1000 字符的边中随机选 50 条，加入 5 条定向语义案例，再优先复核 20 条实际 last_paths 边（早期已就绪 query 0/1，候选为尚未审计、单来源且少于1100字符，按路径出现次数和端点排序）。最终对全部已就绪 trace 关联路径使用。此抽样偏向容易复核的短来源并包含问题富集，因此 C/总数不应解释为图关系错误率；没有验证多来源聚合边总体错误率。

实际路径使用字段只有加载 clean_used_edges.json 后才可报告。candidate_path_query_ids 表示评分候选中的使用；mapped_last_path_query_ids 表示实际映射原文的 last_paths 中使用；source_chunk_selected_query_ids 仅说明其 source 最终被选。三者必须分开解释，均不能单独证明错误事实进入最终上下文或最终回答采信错误。
