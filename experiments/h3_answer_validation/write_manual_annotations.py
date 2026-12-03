"""Analyst's explicit post-unmask annotations, grounded in saved source/review records."""
import run_generation as g

def main():
    assert g.read(g.RUN/'review_seal.json')['status']=='COMPLETE_MASKED_REVIEW'
    annotations=[]
    P='目标事件/参与者被相似事件替代'
    W='人工列举见证组合在五组Sources均未完整保留'
    A='至少一组将缺证据推为事件未发生/否定结论'
    T='至少一组日期归属或时间精度计算错误'
    R='问题/参考的参与者、事件或完成状态存在疑点'
    C='时间先后被附加为直接因果/即时回应条件'
    L='多项答案遗漏或以其他项目补位'
    U='至少一组已含目标原文仍出现读取/计算/解释失败'
    def add(q,title,patterns,note):annotations.append(dict(query_id=q,title=title,patterns=patterns,note=note))
    add('1','邀请者与参考的冲突',[R],
        '20260121由Wolfgang提出Overwatch邀请，20261009则由LiHua提出Star Wars邀请。五组均含两份Gold原文，评审均判uncertain：参考Yes只符合日期先后，题目却把第二次邀请者写成Wolfgang。不能把这些回答计为纯检索或推理失败。')
    add('2','“首次邀请”与即时/最终接受歧义',[P,T,R],
        '20260123邀请被拒绝，20260428接受升职晚餐邀请，晚餐安排于4月30；多组以4月或7月事件冒充首次邀请，Global还将4月28邀请误标4月30。Global实际Gold齐全但对“after”是即时接受还是后来接受给出限定解释，判uncertain；其余主要错误是目标替换。')
    add('4','预防建议与康复/其他酸痛事件混淆',[P,W],
        '20260811预防酸痛建议早于20261211本周手臂酸痛报告（原生Global rank10/40）。Original/Global把12月22恢复对话当第二事件且开头No与自身叙述矛盾；Adaptive使用10月8日另一酸痛对话；MMR/Coverage忠实弃答。目标文档低排与同实体近似事件同时存在。')
    add('7','博客前提未被映射原文证明',[R,A,T],
        '映射Gold的20260817为群聊成就分享，没有明确博客发布；Context的BLOG SECTION是工作室主页。部分答案把没看到博客当作不存在，另有把8月17内容写成4月24等日期错误。五组均uncertain，不宣称全语料不存在博客。')
    add('8','两次周四改期被初始计划替代',[P,A,U],
        '目标是20260211临时会议引起的周四改周五，及20260309再次周四改周五。Original/Global/MMR以2月4建立周二/周四计划替代第一次改期；Global虽Gold文档全齐仍未使用2月11目标事件。Adaptive据缺证直接否认改期，实体FRIDAY已含相反信息。')
    add('10','时间after被误当作独立倡议/因果来源',[C,A,U],
        '20260318讨论Sunday歌曲早于20260625 Wolfgang推荐Viva la Vida；4月5日LiHua另一推荐不改变先后。Original/Adaptive实际两份Gold原文齐全仍用“独立倡议/不是私下讨论的结果”否定after。其余组也未答对；Coverage从缺失推荐推为没有推荐。五组均incorrect，不能单独归咎于补证。')
    add('15','缺失嘉宾公告并误标已有书单日期',[W,A,T],
        '20260713嘉宾公告早于20260831营养书单请求，答案应No。公告rank61/66，而书单rank12；五组Sources均未完整保留人工目标组合。MMR/Coverage忠实弃答；Original/Global虽弃答却把已有8月31书单误标8月17/11月11；Adaptive以两件事都没发生来凑No，不算正确解释。')
    add('16','赛中补水被赛后恢复替代',[P,W,A,T],
        '20260804 Jennifer营养补水提醒早于20261001 Jake赛中补水建议，原生rank92与99/489。Original改用10月23赛后恢复，只能判partial；Global/MMR开头No又以自己的日期叙述承认Yes；Adaptive额外要求Jennifer必须是赛前提醒；Coverage弃答并误标部分日期。不能把同属补水的任意事件当同一见证。')
    add('18','群体常见错误公告被其他私人建议替代',[P,W,A,T],
        '20260919蛋白提醒早于20261101群组训练后错误公告（rank70与113/123）。Original/Global/Adaptive忠实弃答；MMR把Jennifer群公告换成Jake10月23私人恢复建议并作否定，Coverage用11月20私人摄入量代替群公告且混入2月14内容。')
    add('36','独立列表项未覆盖',[W,L,T],
        '五月四项为5月8母亲节折扣、5月14夏季冰淇淋/糕点、5月27免费课程、5月31香蕉榴莲芝士蛋糕；Global rank27/137/11/140。五组均partial，漏掉夏季推广和芝士蛋糕，Adaptive还漏课程。多组把6月活动或4月促销误移至5月。它是列表并集，不需要推断四事件间因果依赖。')
    add('45','满意回访被同日安装回应替代',[P,W,A],
        '20261012确认收到窗帘，20261019 Adam询问是否都好，间隔超过3天；rank4与141。Original/Adaptive/Coverage弃答；Global/MMR把10月12同日安装回应当作满意回访，制造0天并答No。容量测试可装下两份完整原文。')
    add('47','七天七小时被截为七天',[T,U],
        '20261116 16:00询问冰箱尺寸，20261123 23:00发次日16点配送通知，间隔175小时=7天7小时，超过7天。Original/Global/Adaptive/MMR均已Gold齐全，却判恰好7天或在自己算出7天7小时后仍答No；Coverage缺第二条并忠实弃答。前四组的中心错误是时间精度/比较，不是缺少依赖边。')
    add('48','双项健康对话仅恢复一项',[P,W,L,T],
        '目标是20261202身材/健身与20261209健康早餐，rank18与103。Original/Adaptive以12月28泰餐替代早餐，Global以12月24姜饼替代，缺少健康饮食语义；MMR弃答；Coverage弃答时又将7月泰餐菜品并入12月28对话及错标1月日期。')
    add('49','把after当作同对话/即时回应',[C,U],
        '20260105 LiHua午餐安排早于20260930火锅晚餐同意，也早于7月2晚餐。五组均Gold齐全，却全部incorrect：回答自行加入“必须是同一谈话、直接回应午餐安排”的因果/即时条件，部分还颠倒午餐发言者。它是证据已存在的解释失败，继续补相同文档不能解释其错误。')
    add('52','筹备/问候缺失被推为否定',[P,W,A],
        '20260118“dishes cooking up”消息早于20260119 Wolfgang问候，筹备消息rank228。多组只见1月13早期计划或Adam等他人问候，据未见1月18否认其发生；MMR弃答。题目“prepared all”比原文“cooking up/under control”更强，属于额外措辞风险；不能证明饭菜已全部完成。')
    add('53','新餐单反馈被七月备餐闲聊替代',[P,W],
        '20260115健康餐单建议早于20260122新餐单反馈及蛋白调整，rank22/236；正确方向No。Original/Global/Adaptive改用7月17备餐反馈，虽No碰巧相同却未恢复指定新餐单事件，判partial。MMR未识别两目标，Coverage只描述宽泛后续饮食交谈。')
    add('55','指定3月1日被其他租金周期替代',[P,W,A],
        '题目明确20260301通知已转租金，之前有20260227提醒（或1月27）；目标3月1消息Global rank24。Original/Coverage改用3月30提醒与3月31通知，MMR改用4月29通知；Global/Adaptive从缺少3月1记录推否定。转账通知时间也不能直接证明实际支付相对提醒的时间。')
    add('56','群聊成就不等于博客发布',[R,A],
        '映射20260817是群聊成就分享，BLOG SECTION是Yuriko工作室规划，并未明确LiHua发布健身博客。五组均uncertain；Original/Global/Adaptive部分表述从无证据越界为没发布，MMR/Coverage较忠实限定缺证。此题不能用于证明依赖选择失败。')
    add('80','拿下客户不等于完成客户项目',[R,T],
        '20260209只说“finally secured that difficult client”，并不确认客户项目已完成。Original/Global/MMR Gold齐全，主答案对完成日期持保留合理；MMR将1月23沟通建议错移到2月9，Coverage来源归属错误。五组均uncertain；不能按参考日期强迫将签下客户当项目完成。')
    add('73','Gold缺失但存在可接受的替代蛋白调整询问',[],
        '标注目标20260122蛋白调整文档rank245，五方法都漏掉，且单文档查日期并非必需多跳。封存盲评按预定“允许合法替代证据”规则，接受实际20261120 20:00询问调整蛋白粉份量及与餐食平衡作为宽泛措辞下的另一合格事件：Original/Global/Adaptive/MMR均correct且fully_supported；Coverage将该事件错标9月13而incorrect。这是参考事件不唯一与Gold指标局限的对照，不是共同QA失败。若严格要求1月22，结论将不同；本轮没有事后改评分规则。')
    add('33','单条介绍对话已足够回答',[],
        '20260319单条对话介绍Wolfgang/Yuriko并提出Sunday jam，原生rank1；缺失额外Gold不阻止前四组答对。Coverage通过3月18邀请及实际Entities摘要也答对并获完整支持。五组都correct且fully_supported，证明“共同Gold不完整”不能当作“共同缺充分证据”。')
    data=dict(annotations=annotations,representative_cases=['16','36','47','49','55','73','33'],
        headline='在全部66题上，Global任务正确率59.09%对Original51.52%，差+7.58pp、95% CI[−3.03,+19.70]pp、主族Holm p=1；没有非原始方法在任务正确率或Answer F1的预设主检验族中显著优于Original。Coverage正确率下降33.33pp（Holm p=0.0000839），完整支持率下降24.24pp（次级Holm p=0.0209）。共同未判正确19题中，仅Q10、Q49五组均明确incorrect；其余含部分正确、弃答或参考不确定。',
        research_answers_markdown='''**Q1：尚未证明现有四种替代策略显著改善最终问答。** Global均值最高（39/66对34/66），10题改善、5题退化、51题不变，但校正后不显著；F1增加也未通过主族校正。Adaptive与MMR未显著优于Original，Coverage显著更差；簇敏感性结论一致。不显著不是等效证明，Global的区间仍允许中等收益。30题子组Global40.00%对Original26.67%，属于探索性，不能替代全体结果。

**Q2：存在共同且可复现的选择/解释现象，但并非单一已确认的依赖结构缺陷。** 冻结选择回放重复得到19题共同Gold不齐、25个共同遗漏引用。相似目标替代、固定槽位/配额排除和缺证作否定反复出现；另有Q47时间比较、Q49全Gold齐全仍误读after，以及博客/客户项目参考疑点。只有一次生成，不把温度0当作跨服务重跑必然一致。

**Q3：当前没有证据证明必须建模证据间依赖，也没有证明调参足够。** 一些比较确需联合两条日期证据，但Q36是独立列表、Q73是单事件、Q33单文档足够；时间先后不等于因果。原生相关性/公共实现、30槽位与配额、默认λ和实体覆盖代理已能解释一部分丢失。事后Adaptive熵指数0、MMR较大λ明显改变Recall，却未做答案生成或验证集选参；不能认定这些参数已解决正确率问题。Q10/Q49甚至表明额外假定因果关系会误读问题。

**Q4：图特有性尚未建立。** 锚点配额和path2chunk行为依赖当前图实现；但相似事件混淆、独立证据低排、日期计算和Gold不唯一同样可能发生在文本RAG。没有同预算文本RAG、图信息移除或依赖边必要性对照，不能把现象命名为图独有瓶颈；Beam Retrieval、IRCoT已在文本多跳设置处理联合/逐步证据。

**Q5：本轮尚未建立一个排除现有工作的技术空白。** EventRAG已明确建模事件与时间/逻辑关系，Beam Retrieval已对已有证据条件化，G-Retriever已做有成本图子集选择，MORSE已做固定预算多目标互补证据包，Sufficient Context已区分充分性与答案归因。本轮五个简单实例都未直接复现这些方法。可能进一步研究的是“重复事件下见证身份与充分性如何评估”和“固定候选下无Gold代理目标何时偏离目标见证”，但仍须验证和缩小边界。

**Q6：不足以支持现在提出新算法。** 当前数据支持一个值得审计的证据构建问题和若干竞争机制，不能证明跨事件依赖建模的必要性、图特异性或方法新颖性。只有单数据集66个ID（64种问题文本）、一种生成模型、未独立调参的选择实例和同家族模型盲评；尚缺强相关基线、外部评审及独立数据验证。建议调整问题并保留可证伪的比较，而非提前构造新模型。''',
        provenance='Post-seal root analysis; patterns are multi-label at question level if at least one of its five responses exhibits the pattern. W is only membership of enumerated source witnesses, not exhaustive context insufficiency. Review rationales and raw sources preserved.')
    g.write(g.RUN/'manual_failure_annotations.json',data)

if __name__=='__main__':main()
