"""Offline, source-bound report. No retrieval, model calls, or algorithm changes."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
def read(p):
    return json.loads((ROOT / p).read_text(encoding='utf-8'))
cards = read('experiments/research_direction/question_evidence_cards.json')
lineage = read('experiments/h1_evidence_retention/evidence_lineage.json')
chunks = read('LiHua-World-bge-m3/kv_store_text_chunks.json')
docs = read('LiHua-World-bge-m3/kv_store_full_docs.json')
h2 = {r['query_id']: r for r in read('experiments/h2_gold_restore/runs/v1/per_query_results.json')}
li = {(r['query_id'], r['doc_id']): r for r in lineage}
ci = {r['query_id']: r for r in cards}
assert len(cards) == 66 and len(lineage) == 162
assert Counter(r['loss_mechanism'] for r in lineage if r['final_missing']) == {
    'path2chunk_per_anchor_top3': 23, 'kwd2chunk_top30': 17}
METHODS = ['Original', 'Global', 'Adaptive', 'MMR', 'Coverage']
def esc(s):
    return str(s).replace('|', '\\|').replace('\n', ' ')
def ctx(r, method):
    inp = read(f"experiments/h3_selectors/runs/v1/inputs/{r['query_id']}.json")
    return inp['prefix'] + '\n' + '\n'.join(chunks[c]['content'] for c in r['methods'][method]['selected_chunk_ids'])

intro = r'''# 多跳问答上下文构建中的推理证据丢失：源文、选择轨迹与研究问题审计

日期：2026-10-18。对象：当前 MiniRAG + LiHua-World 的 H1/H2/H3；本轮没有新增检索、embedding 或答案调用，没有修改算法。本文复核已有逐题审计，新增源文绑定的报告与可复现生成脚本；既有模型评审不是独立人类真值。

## 1. 判断与证据等级

**最终选择 D：当前数据尚不足以区分 A、B、C。** 更准确地说：A 的机械事实已经成立——当前 MiniRAG 确实在排序和截断中丢失参考来源；B 是合理的一般研究问题，但本地没有证明它超出强单文档排序；C 有概念与案例动机，尚无路径语义真值和受控干预支持其因果地位。D 不否认证据丢失，而是拒绝把已定位的实现现象升级为尚未识别的科学机制。

当前最可靠发现是：**来源可用性、参考文档完整性、问题所需事实的可辨识性、推理充分性、Reader 正确利用是五个不同层面。** 这可以形成研究诊断框架，但这些概念本身已有先行研究，不能单独声称创新。

|结论|支持程度|不能推出什么|
|---|---|---|
|最终参考文档遗漏发生在上下文选择中|强：162 次题内参考引用，实际有效 Counter 全覆盖，最终122次；逐阶段重放吻合|不等于40个必要事实丢失、40条推理链断裂|
|补回参考来源对任务有帮助|H2：30题，Oracle 21/30 correct，Placebo 8/30；+43.33pp，既有校正p约0.00488|不能证明全部参考必要、联合依赖必要、支持率显著提高|
|当前四种启发式没有显著优于Original|H3既有配对分析支持；Global数值提高但区间跨0|不显著不等于等效，也不代表所有MMR/Coverage/强重排失败|
|时间端点/列表成员不齐是具体可见现象|本文细查Q0/16/36/45/48/53|不是已证明跨事件因果关系丢失|
|图连通不等于支持|代码与源文可说明两者定义不同，文献明确研究|本地缺逐边真值，无法统计其导致多少错误|

分析主单位是66个问题ID，而非330个方法输出。Q27/Q74、Q28/Q75为重复文本，实际64种问题；H3为330逻辑结果、325唯一payload。频率是描述统计，不新增显著性结论。H2与H3生成、评审过程不同，只检查方向一致性，不混成新的配对试验。

## 2. 什么是推理证据

把证据定义为带来源、时间、主体、谓词和对象的可核对断言，必要时还带事件身份、否定、计划/完成状态。对于问题q，充分证据组合不是一串“看起来相关”的文本，而是存在一个可核查的推导，使组合中事实覆盖q的全部必要信息需求，并允许给出确定答案。可以有多个替代组合；“必要”应区分**信息槽位必要**与**某份文档不可替代**。

例如Q45需要“确认收窗帘的消息时间”和“使用一段时间后Adam回访问满意度的消息时间”，再计算是否超过3天。两个日期槽位必要，但未证明只有Gold两文档可填槽。实体Adam/LiHua/curtains只是索引；同日安装协商与一周后满意回访都相关，却不可以互换。检索路径解释为何找到文本，只有源文事实与问题算子对齐才能解释答案。

**普通相关文档**可能仅讨论同一主题；**相关实体**通常不给出所问事件发生时间；**检索路径**通常表示共现、实体关系、来源关联；**推理证据**必须承担可指认的信息需求。路径可为证据的发现提供线索，却不能替代事实验证。

一条桥接事实可能与原问词汇重合很少，例如先识别人物再查其出生地；第二段在第一段确定人物后才表现出价值。比较题则是另一种互补：只知道t1不能比较t1与t2，两个独立可检索时间事实共同满足比较算子。前者是条件化检索依赖，后者是答案函数的输入互补，不能合并为因果依赖。本地Q0/16/45主要支持后者的实例，**没有证明这些事实在人类语义相关性上低分**；原生排名低不是语义相关性低。

Top-K独立排序优化的是项目得分及槽位，通常没有“所有必要信息槽必须至少被一个正确事件填充”的约束。30篇相同主题的高分片段可以只覆盖同一个比较端点。反过来，query-aware强重排若能识别两端，也可能独立排名就解决；因此不能从Top-K无保证推出联合模型必需。

### 2.1 四种损失必须分开

|层次|可操作定义|本地例子与限制|
|---|---|---|
|文档缺失|映射Gold文档任一Chunk均未入Sources|H1的40/162引用；命中文档任意Chunk即算保留，粒度很粗|
|原子事实缺失|问题所需断言、主体/事件及时间在整个Context无充分表述|Q45回访源文缺失；仍需检查替代Chunk与Entities摘要，不能仅由doc miss断言|
|推理关系缺失/不可构造|事实无法通过题目要求的桥接、同事件绑定、时间/状态约束组合|Q53需确认反馈对应新餐单；无必要关系标签。比较算子本身来自问题，非一定应在文档显式出现|
|证据完整但Reader错|正确事件及所有运算输入都已在Context，输出仍不成立|Q47两日期齐全而把175小时判为不超过7天；Q49擅加同一谈话条件|

Gold齐全不等于充分：标签可能冗余、漏掉关键事实、指向错误事件，命中的Chunk也可能没含目标句；Q7/Q56的博客前提不由映射原文确认，Q80“拿下客户”不等于“项目完成”。Gold不齐也不等于不足：Q33单条介绍会话已能回答；Q73存在另一条被既有评审接受的蛋白调整会话。既有统计中Gold Recall为0仍correct且fully_supported有6个方法结果（Q33/Q35/Q73）。fully_supported只表示已生成答案的断言受支持，不意味着答案覆盖了题目所有需求；Q16/Q53的partial但fully_supported正说明这一点。

## 3. 已有实验重新定位

H1：有效Counter 162/162 → 每锚点Top-3后139/162 → 最终Top-30后122/162；宏Recall100%→87.06%→77.17%，最终齐全36/66。最终缺失30题，Top-3涉及21题，Top-30涉及15题，两者重叠6题；最后阶段使9题由齐全变不齐。微Recall122/162=75.31%，不要与宏Recall混用。

候选池文档中位数427/442（96.61%），Gold占比中位数0.4695%，锚点中位数189.5。图全覆盖发生在很宽的候选池，不能当作精确语义检索已解决。直接向量Top-30独立分支宏Recall87.79%、48题齐全；mini并不自动把该分支所有Chunk并入最终Context，因此图检索的净作用需分开评价。

|H3方法|正确率|Gold宏Recall|Gold齐全题|答案完整支持率|
|---|---:|---:|---:|---:|
|Original|51.52%|77.17%|36|45.45%|
|Global|59.09%|79.58%|42|48.48%|
|Adaptive|48.48%|68.56%|29|46.97%|
|MMR|40.91%|59.73%|24|37.88%|
|Coverage|18.18%|36.40%|7|21.21%|

Global正确率差+7.58pp，95%配对CI[-3.03,+19.70]pp，主族Holm p=1。Coverage退化显著，但它实际Prompt平均5726 token，Original14368；控制同题上限并非等长度、等位置或等噪声。不能把它解释成完整的“覆盖优于/劣于推理”理论试验。

H2补Gold使中心任务改善，完整支持仅11/30对4/30、尚未显著。Gold齐全仍有9/30未correct；补证也改变噪声和位置，不是对某条依赖边的单因素干预。

## 4. 机制A–E：支持、频率和替代解释

### A. 局部得分与问题整体需求不一致

**机械表现成立，语义根因未识别。** Original 30/66参考不齐；Global 24/66不齐，其中23题存在Gold原生rank>30，21题留部分Gold、3题零Gold。Q0的天气延期在原生排名54、Q48早餐103、Q53反馈在Global236：另一端已在Context，目标端点没入选。下面逐案给出原文、名次与回答。反例Q47排序成功仍错；替代解释是强单项重排尚未测、原生分数不是人工相关性、Gold不唯一。联合充分性失败的全量频率仍为NA。

### B. 证据互补或依赖

**比较输入/集合成员互补可核对，检索依赖必要性未证明。** Q0/16/45/53需要两日期，Q36需要五月多项，Q48需要身材与健康饮食两会话。Q45回访在Adam与LiHua锚点均被Top-3排除；Q53新餐单反馈在Jennifer锚点同样排除，说明相关实体锚点不自动保护问题槽位。并非“不同锚点分散”已经证明：这些证据有共享锚点，分配与同分顺序足以造成遗漏。

全66题49道问先后或时长；五法共同Gold不齐19题中12道时间比较，比例63.16%，低于总体74.24%。不能用失败案例多为时间题证明时间依赖特别困难。19题另有2独立汇总、2可单条回答的介绍/邀请、1日期查询、2博客前提未证实。真实必要依赖边的题数/失败频率NA，不以49替代。

### C. 图连接与事实支持不一致

代码中的路径节点、source_id和Counter是来源投票，不是带问题语义的证明。Q16存在Jennifer→LiHua→Alice/Hailey等枚举路径，但不能把任一枚举路径当最终选块的因果路径：实际path2chunk还有末路径行为。图可以把同人物不同事件连起来，Q45同日安装与一周后回访均涉及窗帘，仍不是同事实。**尚无逐边支持标注或删除伪桥接的控制实验，因该机制失败的频率NA。** Q47也证明不必缺图边就能失败。

### D. 两阶段截断

**已确证。** 23次引用在Top-3、17次在Top-30遗漏；6题两阶段均有遗漏，不是40次损失相互独立。Q12中5月26日抱怨在GARDEN RENOVATION锚点rank7（score3，与入选同分）被Top-3删，5月28日噪声咨询在最终rank69（1.119272，cutoff5.500581）再删。后者是否是回答必需的参考尚未证实，所以此例证明叠加文档损失，而不宣称三文档必要链断裂。Q0仅第二阶段、Q45仅第一阶段，是阶段反例。每题Gold最多10块、66题Gold组合均≤原Prompt代理上限；已有17个可核见证组合也均可装入。因此总容量不是这些实例的必然障碍，但放宽30槽位、改变排序与分配仍需分离。

### E. 分数、锚点、去重、代理目标及Reader

1. `minirag/operate.py`的path2chunk（1124起）累加node_chunk_id，却在1206以末次count_dict取most_common；1339固定max_chunks=3。不能把现有方法称为“全路径证据聚合”。这是需控制的实现因素，本轮不修代码。
2. kwd2chunk（1220起）对首候选加权，某首块命中向量候选时将score乘10，score变量继续用于同一path后续项；再跨锚点累计，1377起取全局30。名次反映复合来源、顺序与重复贡献，并非独立Chunk语义相关性。Counter同分依插入顺序；Q45/53的见证均有同分落选。重复来源贡献与最终重复Chunk不同，H3最终Chunk去重，尚无证据说重复块实际占满30槽。
3. Adaptive最大Counter锚点58/66为LiHua变体，66/66获比3更大配额；配额排除Gold涉及23题，其中19题最大锚点LiHua。这是fan-out偏好证据，不证明LiHua一定无用或其独立因果效应。α=0事后诊断Recall从68.56%到80.54%（18题升、1题降），没有对应新QA成绩。
4. MMR以原生分数/max归一化后与cos冗余等权；它没有学习事实互补。λ=.9事后诊断Recall59.73%→78.07%（23题升、0题降），尺度/参数足以解释部分差距。Q13第二步选Global rank324游戏块，而面包证据rank23/26未保全。不能据此否定MMR全族。
5. Coverage优化实体新增权重/Token，非问题事实槽位；35/66题实体覆盖提高却Gold Recall下降。Q10的45-token配送通知单位增益0.13195，高于歌曲证据0.04690/0.02646；选择短而实体多的片段与回答歌曲问题错位。MMR少冗余但Gold下降为27/66题。
6. 全五方法306个题×方法×遗漏参考单元中，仅2个fixed30命中但token_cap未命中（MMR Q23、Global Q55）；其余主要为槽位/配额/目标函数。五法共同不齐19题不是19条验证链。
7. Gold齐但未correct有38方法结果/19题，其中严格incorrect22结果/11题；排除Q39计划/完成疑点为21结果/10题。Q47明确为计算/极性错误，Q49为题意误读。实体摘要可能承载事实，答案顺序与噪声也可影响读取，尚未隔离纯Reader内在能力。

上述数值来自既有full66_audit、mechanism_statistics、H3参数与逐步选择记录，本轮检查源文和台账一致性；事件替代的既有单分析者编码（25/66，保守19/66）不当作独立人类事实标签。下面细查病例不外推频率。

## 5. 完整案例：信息需求→事实→选择→断裂→回答

O/G/A/M/C分别为Original/Global/Adaptive/MMR/Coverage。表中O与G排名分别来自原始Top-3后池和扩池重算的Global池，**不是同一分数下简单取消Top-3**；空表示前级已排除。Top-3见证只展示一个锚点，完整见证在evidence_lineage.json。所有候选原文直接核对本地full_docs；保留率与任务标签沿用既有封存结果。事实“必要”限定于表述的信息槽位，不宣称文档唯一必要。
'''

specs = {
'0': ('两事件消息时间→t维护<t天气延期', 'f1：1月21日Adam告知将有楼宇维护；f2：7月1日Tirion因连续风雨宣布施工延期。把两条消息绑定各自事件，比较日期，答案Yes；不需要证明维护造成延期，也不必证明两件事是同一工程。', 'Original保留f1，遗漏f2，比较缺一个输入。H1真实发送回执明确缺7月1日源文，回答也称找不到天气工期变更；这是强于仅doc miss的对应证据。Adaptive保留两文档且答对，其他方法缺目标而弃答/partial，方向一致。仍须区分任务Yes的猜中与完整支持；没有穷尽Entities/替代文本的逻辑蕴含。'),
'16': ('营养提醒时间+Jake赛中补水提醒时间→先后比较', 'f1：8月4日Jennifer强调proper nutrition与staying hydrated；f2：10月1日Jake提醒before and during the match饮水及电解质。8月4日早于10月1日，Yes。Jake赛后恢复或其他人提醒不能代替指定角色和阶段。', 'Original留f1、f2在Top-3丢；Global重聚合使f1由Original rank21到92，f2 rank99，两个都未选。Original用10月23赛后恢复代替赛中建议而partial；这是事件身份错配与端点缺失共同出现，非证明两事件有因果边。H2补齐中心答对但完整支持仍否。强事件相关性重排尚可解释。'),
'45': ('确认收到窗帘消息时间+后续使用满意回访时间→差值>3天', 'f1：10月12日LiHua确认昨天收到窗帘；问题问confirming消息，因此取10月12日10:00，非实际收货10月11日。f2：10月19日20:00 Adam询问使用一段时间后是否all good。相差7天10小时，Yes。', 'f2在LiHua锚点rank11、Adam锚点rank14均score1落选；Global即便扩池仍rank141。O/A弃答，G/M把10月12日安装/喜欢图案当后续回访答No，C弃答。缺失正确回访与替代事件吻合，但不能断言只补该文档一定修复所有生成；H2 B任务正确、完整支持否。'),
'48': ('十二月身材话题+十二月健康饮食话题→两项汇总', 'f1：12月2日Wolfgang羡慕LiHua身材，讨论多锻炼/一起健身；f2：12月9日讨论健康早餐，牛油果吐司、燕麦、酸奶/奶昔。问两会话，应覆盖身材与饮食两个槽位；不存在已证实的事件因果依赖。', 'Original/Global/Adaptive留身材不留早餐；早餐Original rank103，Top-30删除。O/A用12月28日泰餐、G用12月24日姜饼代替健康早餐，均partial；M/C弃答。H2 B正确且完整支持。案例支持问题约束下的多项覆盖失效，不能证明图必要；题中suddenly是概括，不应从两文档推断心理变化因果。'),
'53': ('新餐单建议时间+新餐单反馈时间→feedback是否早于advice', 'f1：1月15日LiHua开始新锻炼，向Jennifer求健康餐单建议；f2：1月22日感谢new meal plan、喜欢多样性并请求增加蛋白。反馈晚于建议，故No。new meal plan指称与角色绑定是比较前提，不额外宣称两会话有显式因果边。', 'f2在Jennifer锚点rank63、LiHua349，同分未入Top-3；Global236。O/G/A用7月17日备餐反馈替代指定新餐单反馈，No可能碰巧一致但只partial且fully_supported。说明答案支持不等于目标事件覆盖。H2 B中心正确但附加断言支持仍不足；不能用一个No判选择成功。'),
'36': ('五月范围约束→四个独立项目并集', 'f1：5月8日母亲节糕点/蛋糕15%折扣；f2：5月14日夏季冰淇淋和糕点推广；f3：5月27日免费烘焙课；f4：5月31日香蕉榴莲芝士蛋糕展示及试吃。第二条谈计划口味，不能改写成已正式上市的全部口味。', 'O留f1/f3，f2/f4均在Top-3丢；Global rank137/140。五法均partial，Adaptive还漏课程。H2补齐四文档仍partial并遗漏夏季推广，是事实可见而Reader仍漏项的反例。四成员是源文可核组合，不声称五月所有offerings已穷尽；它属于汇总而非桥接多跳。'),
'47': ('两个消息时间→175小时→与168小时比较', 'f1：11月16日16:00 Adam问冰箱尺寸；f2：11月23日23:00发“明天16点配送”通知。问题问通知时间而非实际送达；间隔175小时=7天7小时，Yes。', 'O/G/A/M均保留两源文，仍No或截去小时；C缺通知而忠实弃答。前四组没有目标事实缺失，属于运算/极性失败，不能用修复证据组合解释。即使日期来自不同文档也不需要存储额外KG时间边。'),
'49': ('午餐安排消息时间+晚餐同意会话时间→先后', 'f1：1月5日LiHua提出午餐安排；f2：9月30日LiHua与Wolfgang同意19点火锅晚餐。消息时间先后为Yes；源文午餐“day after tomorrow, the 8th”内部日期不一致，但本题比较发出安排消息的时间，不需强行修正午餐实际日期。', '五法Gold均齐仍incorrect；自行要求晚餐必须直接回应同一谈话的午餐安排，把after强化成即时/因果。关系算子解释错不等于关系证据被选择器删除。晚餐事件不唯一也需保留歧义；现有结论只据明确的跨消息时间读法。'),
}

out = [intro]
for q, (need, facts, interpretation) in specs.items():
    r = ci[q]
    out += [f"\n### Q{q}：{need}\n\n{r['question']}\n\n**事实与推导。** {facts}\n\n",
            '|时间、Gold文档|源文事实见证（原句）|O/G名次|O/G/A/M/C保留|原始丢失阶段及排名见证|\n|---|---|---|---|---|\n']
    for e in sorted(r['reference_sources'], key=lambda e:e['timestamp']):
        assert e['full_source'] == docs[e['doc_id']]['content']
        z = li[q, e['doc_id']]
        inp = read(f'experiments/h3_selectors/runs/v1/inputs/{q}.json')
        cr = [c for c in inp['global_rank'] if chunks[c['chunk_id']]['full_doc_id'] == e['doc_id']]
        orig = {v['chunk_id']:i+1 for i,v in enumerate(inp['original_rank'])}
        ranko = min((orig[v['chunk_id']] for v in cr if v['chunk_id'] in orig),default='—')
        stage = z['loss_mechanism'] or '保留'
        if z['witnesses']:
            w=z['witnesses'][0]
            if 'anchor' in w:
                v=w['gold_candidates'][0]
                stage+=f"；{w['anchor']} rank{v['rank']}/score{v['score']}；前三="+','.join(str(v['score']) for v in w['selected'])
            else:
                stage+=f"；rank{w['gold_candidate']['rank']} score{w['gold_candidate']['score']:.6f}；cutoff{w['cutoff']['score']:.6f}"
        out.append(f"|{e['timestamp']} `{e['doc_id']}`|{esc(e['first_utterance'])}|{ranko}/{e['global_best_rank']}|" + '/'.join('留' if e['retained_by'][m] else '缺' for m in METHODS)+f"|{esc(stage)}|\n")
    out.append('\n**断裂与替代解释。** '+interpretation+'\n\n')
    out.append('|方法|任务判定|答案支持|Gold Recall|\n|---|---|---|---:|\n')
    for m,v in r['methods'].items():
        out.append(f"|{m}|{v['task_verdict']}|{v['support_verdict']}|{v['Gold_Recall']:.2%}|\n")
    if q in h2:
        out.append('\nH2既有A/B/C（任务正确，完整支持）：'+ '；'.join(f"{m}=({h2[q][m]['task_correct']},{h2[q][m]['fully_supported_answer']})" for m in ['A','B','C'])+'。不是与H3重新配对的重复试验。\n')
    else:
        out.append('\n本题不在H2的30题缺Gold队列，未虚构补证结果。\n')

out.append(r'''
### 两个必须保留的反例与一个标签风险

Q33“What is the opportunity that makes Wolfgang and Yuriko acquaintances?”：3月19日会话本身包括LiHua介绍二人、共同Sunday jam约定，单文档可答；五法均correct/fully_supported。Gold的多文档形式不证明存在必需跨文档链。Q73蛋白调整：1月22日new meal plan与11月20日protein powder/meal balance均相关，后者被原评审接受为替代。不能靠Gold Recall独断哪条必需。Q55明确问3月1日转租金消息，但Gold还含其他月租周期，Original Recall6/7仍partial；Global目标3月1日rank24却在Token打包丢失。正确事实组合为2月27日提醒+3月1日通知，而“转账通知”不证明实际转账时间。该题展示Gold冗余、事件周期错配和打包风险同时存在。

## 6. 现有方法覆盖到哪里：真实文献核查

本轮于2026-10-18重新打开下列官方记录/原文；方法细节同时与仓库既有原文核查记录交叉核对。这是定向技术比较，不是穷尽系统综述，也没有在本地复现论文。每篇方法的本地可修复比例均未知。

|工作与原文|已覆盖的研究机制|与当前实验的技术差别及创新边界|
|---|---|---|
|[Beam Retrieval，NAACL 2024](https://aclanthology.org/2024.naacl-long.96.pdf)，§3|以已选passage条件化后续检索、保留多条部分假设，联合训练跨跳选择|互补/序列检索已被直接研究；本地H3只是静态启发式，尚未比较这种条件化选择|
|[IRCoT，ACL 2023](https://aclanthology.org/2023.acl-long.557/)|交错推理与检索|研究下一跳暴露与问题分解；不同于本地冻结宽池的最终选择，但不能声称领域只做独立Top-K|
|[G-Retriever，2024](https://arxiv.org/html/2402.07630)，§5|query奖励和PCST联合选连通子图|已是集合/结构选择；连通优化不保证精确事件或比较运算。它面向文本图QA，本地候选与预算不同|
|[KG²RAG，NAACL 2025](https://aclanthology.org/2025.naacl-long.449.pdf)，§2|KG引导扩展、关系重排与Chunk组织|不能用本地实体Coverage代替该方法；扩展与组织效果不等于同池等预算的选择效果|
|[EventRAG，ACL 2025](https://aclanthology.org/2025.acl-long.830/)|事件KG及迭代多事件推理|“引入事件/时间关系”已非新意；是否改善本地目标事件配对仍需实测|
|[Sufficient Context，官方预印本v2](https://arxiv.org/html/2411.06037v2)，§3–5|区分可回答上下文、答案归因和Reader利用，研究选择性回答|本地Gold/事实/充分性分层与其重合；它主要诊断及控制生成，并不等于已优化本地选择器|
|[PAGE-RAG：Provenance-Aware Graph Evidence Promotion，2026-08预印本](https://arxiv.org/html/2608.29753)，Method及附录A|直接研究扩展候选中的connectivity-support gap，以来源、特异性、hub/noise与路径连贯信号做固定预算证据提升|与B/C及“候选已有但最终没选对”高度重合；不能将换名Reasoning Evidence Loss当新发现。其固定单元预算不自动等于严格等Token、同候选强重排控制|

另有同名[PAGE-RAG：Evidence-Grounded Adaptive Graph Retrieval，2607.19301](https://arxiv.org/html/2607.19301)，仓库已有原文核查：它保留原文底座并做查询路由，含BM25+dense+reranking基线。与上表PAGE不能合并。该项本轮未重读全文，细节依赖既有phase2_verification记录，不把它列为本轮重新验证的方法结论。

MMR控制相似重复而非推理角色，Coverage的保证只针对定义好的覆盖特征；若特征是实体，保证不延伸到问题事实。图子图优化通常增加连接/来源组织，但边是否恰好表达问题所需关系仍取决于构图和评分。问题驱动选择及充分性研究已经明确提出这些局限；**现有研究没有给所有问题充分性保证，不等于尚无人研究。** 本地四个启发式失败不能证明这些论文失败，更不能证明尚有未占据的宽泛创新空间。

## 7. 候选科学问题与技术突破口

当前最值得验证的候选问题是：**在候选已包含目标事实、读取预算足以容纳见证的条件下，选择失败主要来自单条事实未被正确识别，还是来自已能识别的事实未按问题角色和事件身份共同保留？在控制排序尺度、配额、长度和顺序后，后者还剩多少？**

这是关于误差结构与可识别性的可证伪问题，而不是“我们要用图建模依赖”的预设。论文需要给出经核验的事件/原子事实槽位和替代充分集合，证明存在强单项重排不能解释的剩余组合缺口，再显示一个简单针对性干预能稳定修复。若独立强重排已经关闭缺口，应接受工程解释A。

潜在突破口及风险：

- 问题信息槽位与事件身份约束：区分同角色同主题不同阶段/月份的近似证据。风险是退化为时间过滤或query-aware reranking；Q16/45/53仅提供动机。
- 可审计的充分性诊断：同时记录事实覆盖、事件绑定、算子输入和最终答案支持。风险是与Sufficient Context、PAGE-RAG高度重合；贡献应是可靠标注、辨别实验或新测量发现，不能只是术语。
- 预算内保护互补见证：只有在控制强排序后仍有系统性缺口才值得研究。风险是简单调参/去冗余/增大每锚点配额即可解释。
- 来源绑定的关系选择：图可维护桥接、事件实例、来源及替代证明，利于共享推导和审计；但正确文本集合也能提供同样事实。**本地尚无不可替代的KG作用。** 若图收益仅来自扩池或更多计算，不能称图的语义推理优势。

从审稿角度，当前可写的是具体系统的证据保留诊断与补证因果价值，不足以支持“首次发现多跳联合依赖瓶颈”或“图路径语义错配是根因”。外推到一般多跳RAG至少需要另一个系统/数据集，且本地大量比较、汇总、单文档题不能代替典型桥接多跳覆盖。

## 8. 下一步只做一个最小验证实验

**优先：冻结66题候选的“槽位保留与事件身份”辨别审计，全离线，不生成新答案。**

1. 先盲于方法和答案标注问题的信息槽位与算子；再在原始会话中定位最短事实见证、时间/状态、事件身份及允许的替代。两位人工独立核对最有信息量的Q0/16/45/48/53及负对照Q33/47/49，分歧保留unknown；之后扩至其余可分析题。Q7/56/80等前提未证实题单列，不能强制成链。本报告附录提供逐题源文入口，不充当该独立标注。
2. 不重跑上游：沿用同一有效Counter池和同题预算，对照Original、Global、既有Adaptive α=0/MMR λ=.9轨迹；增加简单词项/事件日期过滤排序、去同源冗余、固定Counter同分顺序/随机同分置换。可选本地已安装的cross-encoder作为强单项重排；若没有可用权重，明确“强重排替代解释未排除”，不能把词项排序当强基线。新增对照只做本地选择，不能借Gold调参。
3. 阶段因子分离：每锚点k=3/6/不限 × 全局槽位30/放宽至同Token上限；全程独立脚本，不改原算法。一次只改变一个因子，记录与原生聚合分数是否一起变化。固定同一候选池，报告真实Token数、证据位置和选块数；追加容量与重排收益不可混写。
4. 主要指标：每题必要槽位覆盖、正确事件绑定率、完整见证组合保留率、同分扰动敏感性；Gold Recall只作副指标。区分“单项识别失败”（目标事实在强单项排序下仍低）与“组合保留失败”（目标事实可识别，但预算/配额同时保留失败）。对于可替代证据用至少一个充分组合命中，而非所有Gold齐全。
5. 用已有H2/H3回答检验方向一致性：见证完整与任务正确的交叉表；H2 B新增的是哪一槽、是否只改答题极性、是否仍有无支持附加断言。原答案不能当作新选择策略的输出；因此零调用阶段只能验证选择机制与关联，**不能估计新策略QA收益或证明补某事实的Reader因果效果**。
6. 证伪规则：若简单参数/同分顺序/强单项重排已恢复绝大多数见证，优先支持A；若控制后稳定剩余“单项可识别但正确组合未保全”，才获得B的直接证据；若只有带语义真值的路径/事件绑定能修复、且文本同池等预算对照不能，则再检验C。两端普通相加可满足的比较不算已证明的桥接依赖。若各类都少或标注分歧大，维持D。

开发复杂新模型前的继续条件：剩余组合缺口需跨多个非重复问题稳定出现，且不集中于歧义标签或单一参数。66题只适合机制筛查，不宜再多轮用其Gold选参并宣称泛化。若以后验证答案因果性，优先复用已有完全相同payload；仅对尚无法区分的少量题做匹配长度/位置的目标事实补回与主题相近placebo，属于另一步实验，未在本轮执行。

## 9. 全66题逐题账本及其判读边界

以下覆盖全部66题。每题列问题、信息需求形式、全部映射Gold的源文首条事实候选、每阶段丢失与排名见证、五法结果，并检查这些原句是否逐字存在于包括Entities前缀的最终Context。源文首句是可定位的**候选事实**，并非自动认定的必要事实；多句事实与省略指称须读完整来源卡。只有第5节八例完成针对性语义推导；其余逐题依赖标为未确定，避免用模板输出冒充Gold链。

“原句见证存在”强于文档命中，但仍不保证上下文保留了日期、状态和全部限定；“未逐字见到”不排除释义或别处替代。未核语义的题不计入原子事实损失或推理链断裂频率。不存在可靠全量标签，因此本文没有伪造一个“推理链断裂率”。
''')

form = {
 'event_temporal_order':'识别问题指定的两个事件/角色→分别定位消息时间→按before/after比较；具体事件绑定与替代见证未确定。',
 'elapsed_time_or_threshold':'识别两个端点是消息/实际事件/计划→确定带小时的时间→计算差值并比较阈值；必要性未确定。',
 'event_date_lookup':'定位唯一目标事件→提取日期；是否真正需要跨文档跳转未确定。',
 'entity_or_participant_set':'定位指定事件→收集参与者/实体集合→按角色约束排除非成员；成员完整性未确定。',
 'event_existence':'核对所问事件与状态→判断存在性；未见不等于未发生，充分性未确定。',
 'acquaintance_opportunity':'定位介绍/共同活动→绑定两位参与者→说明相识机会；是否需多文档未确定。',
 'multi_item_summary':'按人物/月份/主题定位不同信息项→去重并汇总；穷尽性与跨项依赖未确定。',
 'first_event_attributes_and_feedback':'识别首次事件→读取属性与反馈→绑定同一次事件；首次性与绑定未确定。'}
fact_checks=[]
for r in cards:
    q=r['query_id']
    out.append(f"\n### 附录 Q{q}\n\n{r['question']}\n\n需求分解：{form[r['requirement_form']]}" + (' 具体语义分析见第5节。' if q in specs else ' 依赖关系/最小充分组合：未确定。')+'\n\n')
    contexts={m:ctx(r,m) for m in METHODS}
    for i,e in enumerate(sorted(r['reference_sources'],key=lambda v:v['timestamp']),1):
        assert e['full_source']==docs[e['doc_id']]['content']
        z=li[q,e['doc_id']]
        assert z['present']['rendered_context']==e['retained_by']['Original']
        witness=e['first_utterance']
        hits={m:witness in contexts[m] for m in METHODS}
        fact_checks.append(dict(query_id=q,doc_id=e['doc_id'],candidate_source_utterance=witness,exact_utterance_in_context=hits,necessity='not_established'))
        stage=z['loss_mechanism'] or '原始保留'
        w=z['witnesses'][:1]
        rank=''
        if w:
            if 'anchor' in w[0]:
                rank=f"；见证锚点{w[0]['anchor']}，候选rank="+','.join(str(v['rank']) for v in w[0]['gold_candidates'])
            else:rank=f"；Original最终池rank{w[0]['gold_candidate']['rank']}"
        out.append(f"- 候选事实F{i}，{e['timestamp']}，`{e['doc_id']}`：{esc(witness)}\n  Global最佳rank{e['global_best_rank']}；{stage}{rank}。文档O/G/A/M/C="+'/'.join('留' if e['retained_by'][m] else '缺' for m in METHODS)+'；原句逐字见证='+ '/'.join('有' if hits[m] else '未见' for m in METHODS)+'。\n')
    out.append('\n五法任务/支持/Gold Recall：'+ '；'.join(f"{m}={v['task_verdict']}/{v['support_verdict']}/{v['Gold_Recall']:.0%}" for m,v in r['methods'].items())+'。\n')
    if q in h2:
        out.append('H2 B/C任务正确、完整支持：'+ '；'.join(f"{m}=({h2[q][m]['task_correct']},{h2[q][m]['fully_supported_answer']})" for m in ['B','C'])+'。\n')
    else:out.append('H2：未入30题补证队列。\n')
    out.append('断裂判定：'+ ('见第5节；不据文档命中直接判定。' if q in specs else '未确定。上述文档/原句台账只定位风险；未验证全部替代证据、原子事实及依赖，不计为已证实断链。')+'\n')

out.append(r'''
## 10. 来源、复现与报告限度

- H1：`experiments/h1_evidence_retention/REPORT.md`、`evidence_lineage.json`、`per_query.json`、`rankings.json`、`actual_sent.json`；原始发送阶段H1仅6题有回执验证，其余不能冒称provider内部可见性已确认。
- H2：`experiments/h2_gold_restore/REPORT.md`、`runs/v1/per_query_results.json`、`contexts.json`及已保存响应。
- H3：`experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md`、`runs/v1/inputs/*.json`、`selections.json`、`per_query_results.json`；答案及判定在`experiments/h3_answer_validation/runs/v1/per_query_answers.json`。
- 原始证据：`LiHua-World-bge-m3/kv_store_full_docs.json`、`kv_store_text_chunks.json`；路径源追踪在`experiments/motivation_audit/traces/clean/*.json.gz`，本轮结论不将枚举路径计作支持真值。
- 既有审计：`full66_audit.json`、`question_evidence_cards.json`、`seven_case_audit.json`、`mechanism_statistics.json`、`LITERATURE_COMPARISON.md`及`phase2_verification/`。它们是分析产物，本文新增对完整原文、H1台账、选块与原句可见性的核对，不把旧解释自动升级为独立验证。
- 代码核对：`minirag/operate.py`的path2chunk/kwd2chunk/mini context；`experiments/h3_selectors/select.py`的MMR与Coverage目标及预算；原算法保持原样。

复现本报告新增确定性核对：在仓库根目录运行 `D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/build_reasoning_loss_analysis.py`。输出本报告与`reasoning_evidence_loss_checks.json`，不导入生成器、不读取密钥、不发网络请求。校验涵盖66题、162引用、所有映射源文与原文库一致、Original文档保留与H1一致，以及候选首句在五法Context中的逐字可见性；它**不验证自然语言必要性或充分性**。

最终裁定仍为 **D**。A已有实现层证据，B值得用上述离线实验检验，C尚需路径语义真值。最有价值的下一步是把“少了一份参考文档”收敛为“哪个可核验信息槽缺失、是否有替代、简单排序是否已能修复”，再决定是否需要新的组合选择方法。
''')
report=''.join(out)
(BASE/'REASONING_EVIDENCE_LOSS_ANALYSIS.md').write_text(report,encoding='utf-8')
protected=['minirag/operate.py','experiments/h1_evidence_retention/evidence_lineage.json','experiments/h2_gold_restore/runs/v1/per_query_results.json','experiments/h3_answer_validation/runs/v1/per_query_answers.json','experiments/research_direction/question_evidence_cards.json']
checks=dict(status='PASS_DETERMINISTIC_SOURCE_CHECKS_NOT_SEMANTIC_GOLD',questions=len(cards),reference_units=len(lineage),detailed_cases=list(specs),
            loss_counts=dict(Counter(r['loss_mechanism'] for r in lineage if r['final_missing'])),
            source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in protected},fact_visibility_checks=fact_checks,
            report_sha256=hashlib.sha256(report.encode()).hexdigest(),new_model_calls=0,algorithm_changes=0)
(BASE/'reasoning_evidence_loss_checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in checks.items() if k not in ['fact_visibility_checks','source_hashes']},ensure_ascii=False))
