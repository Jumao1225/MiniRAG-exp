"""Explicit analyst source notes and bounded interpretation of sealed results."""
import qa_experiment as q

def main():
    assert q.read(q.RUN/'answer_analysis.json')['status']=='COMPLETE'
    notes=q.read(q.BASE/'source_interpretations.json')['notes']
    extra={
      '2':'actual source5的1月23日首次晚餐邀约被当晚拒绝，source18的3月7日及source0的4月28日另有接受。first asked之后是否指立即接受或之后某次接受未限定，参考配对也有歧义。TinyBERT区分拒绝与后续接受，但称四月最早及把4月30日提醒当已聚餐有误，裁为uncertain/partially_supported。',
      '3':'TinyBERT保留2月4日16点感谢消息、2月11日特定周四改期（actual source4）和3月9日另一次改期，却把2月4日15点一般计划调整当成问题目标，回答No。必要目标见证已在实际Context，属Reader事件选择错误，不是缺Gold。',
      '8':'实际source1为2月11日周四改期，source0为3月9日周四转周五；回答却使用2月4日一般计划调整替代前者。事实摘要受支持但未回答完整目标比较，因此partial/fully_supported并不矛盾。',
      '10':'实际source2保留3月18日讨论本周日曲目，source0为6月25日Wolfgang推荐Viva la Vida。回答改用4月5日LiHua建议并回避所需先后，属于Reader目标事件指称问题。',
      '21':'actual source1为10月6日Guardiola讨论，source0为11月10日英超历史最佳教练讨论。回答列对日期却因它们不在同一线程而否认所问先后，擅加因果/同线程限制；支持不足与推理解释错误并存。',
      '22':'10月10日Cersei（actual source3）与10月26日Jaime（source1）目标讨论均在Context，回答将9月投票、最爱角色讨论与其日期混合。Yes偶合不能代替正确指认两个目标事件，故partial。',
      '30':'实际source1/2证明LiHua知悉，source4的12月21日通知及回复证明Yuriko与Chae知悉。回答包含这三人却扩成未具名其他成员，且颠倒买纪念品方向，把计划会面说成已会面。具备必要人物见证，属于Reader集合扩张及附加断言失败。',
      '54':'实际source0含1月23日需求修改抱怨及随后安慰，同一对话解读支持Yes；另有source2的1月31日抱怨，对照1月23日安慰则No。未指定是哪次抱怨，不能把uncertain全算排序失败。',
      '80':'2月9日secured that difficult client不等于交付/完成项目；1月31日需求修改也不提供完成日期。TinyBERT对完成日期弃答有合理依据，另把1月31日说成2月9日后续导致部分支持。Gold齐全仍不能确认问题所要完成时刻。',
      '4':'恢复后实际source0为8月11日伤害预防请求、source1为12月11日手臂酸痛缓解请求，两端点及四个月先后均受支持；由partial到correct/fully_supported，与目标事实恢复一致。不能独自证明是依赖模型贡献。',
      '11':'4月28日晋升通知/邀约（actual source1）与4月30日提醒（source0）恢复齐全，TinyBERT正确区分初次邀请与提醒；Original将提醒当首发，incorrect转correct/fully_supported。',
      '19':'实际source0的10月1日Sekiro购买询问与source8的12月28日Last of Us询问，TinyBERT正确判反向顺序；Original用缺少后者推断从未发生。由incorrect到correct/fully_supported，是明确的目标事件召回改善。',
      '45':'10月12日10点收到物品的确认消息、10月19日20点满意度询问均在实际Context；比较的是确认消息而非前一天物理收货，超过3天。由Original忠实弃答到correct/fully_supported，说明恢复第二目标见证可解除无法作答。',
      '53':'实际source0的1月15日健康餐建议及source3的1月22日新计划反馈均明确，TinyBERT正确回答反馈未先于建议；Original以7月饮食更新替代目标。由partial到correct/fully_supported。',
      '58':'2月19日装修/隔音许可（actual source2）和12月14日盆栽请求（source0）均恢复，TinyBERT完成正确事件比较；Original虽给出真实先后，却将许可替代成9月隐私窗帘，partial转correct/fully_supported。',
      '73':'实际source1明确1月22日15点对新餐计划增加蛋白质及零食的请求；TinyBERT正确给出日期，Original以11月蛋白粉剂量咨询替代目标。目标事实恢复与incorrect转correct/fully_supported一致。'
    }
    notes.update(extra)
    updates={
      '27':'本轮两组任务均correct；TinyBERT完整支持提高，遗漏提醒并未破坏回答。',
      '28':'本轮两组均correct，同行者事实未丢失；TinyBERT仍有额外会面时间错误，未达到完整支持。',
      '74':'本轮两组均correct；TinyBERT仅陈述计划且完整支持，Original把晚餐提醒错误称作电影场次确认而部分支持。',
      '75':'本轮两组均correct/partially_supported：把7PM放映时间写成会面时间；不是由缺少同行者见证造成。',
      '38':'本轮由correct/partially_supported退化为incorrect/partially_supported。TinyBERT另把8月10日保修讨论当作已安装完成，把8月9日排期错置七月；这是遗漏与Reader无根据端点推断的混合，不能归因纯组合选择失败。Original同样无实际完成日证明，只是约一月中心值可接受。',
      '39':'本轮TinyBERT自己写出27天/近4周却回答没有超过3周，存在直接可复核的Reader比较矛盾；即便补回8月12日通知，也不能保证消除该错误。8月9日排期与8月24日运行确认已在实际Context，完成精确日期仍与计划不同。',
      '60':'本轮任务correct→partial，但支持partially_supported→fully_supported：回答按12月8日Chae发起规划与Yuriko回应作比较，没有找到12月12日Yuriko集合提醒。此为具体事件遗漏，rank31边界解释足够，尚未排除更好独立排序。盲评理由括号中的actual source5为误编号：实际source5是12月31日聚会，12月12日见证来自reference R3而不在TinyBERT Sources；本文按源追踪纠正编号，未改变封存标签。',
      '47':'Original两输入齐全仍错误算成恰好7天；TinyBERT正确算7天7小时。说明重排变化也可能改善已有输入的Reader使用，不能将全部收益因果归为补Gold。',
      '36':'本轮两组均partial/partially_supported；TinyBERT漏两项且混入6月新品、7月夸赞及不受支持五月配送日期，检索与Reader月份约束均有问题。',
      '0':'TinyBERT为忠实弃答；原始partial变为abstain不构成correct二值退化，但目标缺失确实阻碍回答。',
      '9':'本轮两组均correct/fully_supported，实际5月15日暂停是未限定日期问题的有效替代证据，直接反驳Gold不齐必然不可答。',
      '12':'本轮incorrect→correct，但仍partially_supported：主体比较正确，额外长椅信息错日/错署名。Gold不齐也可正确，完整支持受附加声明约束。',
      '7':'本轮两组任务均uncertain；TinyBERT限定记录范围，支持提升到fully_supported，不能作为检索导致博客推理失败。',
      '56':'本轮均uncertain/partially_supported，末尾never把未发现记录扩大为事实否定；不作为已证博客链损失。',
      '49':'本轮TinyBERT为incorrect，实际另有4月28日明确接受晚餐可支持after，裁定已排除仅凭9月30日发起邀约不能称接受的替代解释。'
    }
    for k,v in updates.items():notes[k]+=' '+v
    classes={k:'源证据审核案例' for k in notes}
    for ids,label in [(['3','8','10','21','22','30','49'],'Reader目标事件/关系或集合错误'),(['0','60'],'目标见证排序遗漏'),(['36','38'],'检索遗漏与Reader错误混合'),(['39'],'Reader算术矛盾并存文档遗漏'),(['2','7','54','56'],'问题或参考前提未确定'),(['80'],'完成日期无证据的弃答'),(['27','28','74','75'],'文档退化但目标作答事实仍在'),(['47'],'Gold齐全的Reader错误被纠正'),(['9','12'],'Gold不齐但可正确作答')]:
        for k in ids:classes[k]=label
    q.write(q.RUN/'mechanism_annotations.json',dict(definitions='文档缺失按映射ID；事实缺失必须核对实际Sources/Entities与替代见证；Reader错误只在目标事实可见或回答内部矛盾时认定。以下互斥主类是主分析者定向审核，不宣称最小必要Gold链或独立标注。所有17个TinyBERT未correct案例均列出；其他案例用于正反对照。',cases=[dict(query_id=k,mechanism_class=classes[k],analysis=v) for k,v in sorted(notes.items(),key=lambda x:int(x[0]))]))
    q.write(q.RUN/'scientific_interpretation.json',dict(decision='A',headline='当前研究路线更支持A：先采用现有重排序；尚无证据为此开发新的证据组合选择算法。',
      rationale='固定既有o200k预算上限与30块约束下，TinyBERT把任务正确率从31/66提高到49/66（+27.27个百分点，Holm p=0.00318），完整支持从20/66到32/66（+18.18个百分点，p=0.02896），F1也显著提高。24道文档恢复题正确4→20，净+16，占全体净增18题的88.9%；但这只是按组分解，不能当作Gold恢复的中介因果比例。H1原缺失30题正确5→22，与H2的可恢复性和先前离线排序实验一致。因而C所说未转化为回答质量不符合本轮主结果。剩余错误没有排除普通排序、事件匹配、Reader及标注歧义，尚不满足B所要求现有重排序难以解决的明确机制。A在这里是算法研发决策：当前主要可测障碍可被现有重排序显著缓解，不表示系统质量已经足够或证明永远无需新算法。',
      limits=['正确仍有17/66未达correct，完整受支持只有32/66；不能把A写成系统全面解决或重排序与理想系统等效。',
        '两个独立AI评审各自都给出正确率显著提升；完整支持对评审口径敏感，A评审单独为+12.12pp且p=0.1686，B为+18.18pp且p=0.0227。因此正确率收益比完整支持显著性更稳健。',
        '排除服务端输入预算超过Original的5题后，61题三项Holm仍显著；64种文本整簇敏感性亦保持。历史模型与新调用存在时间差，仍不足以单独识别模型后端漂移。',
        '任务正确提升24题、下降6题；其中证据退化7题仅3题失去correct（Q38/39/60），四道重复电影题仍correct。退化并非不存在，但未证明独立排序类方法的能力下界。'],
      detailed_qids=['4','11','19','45','53','58','73','3','8','21','30','47','49','80'],
      next_steps='建议采用基础TinyBERT作为当前强基线，暂停以“组合建模必要”为前提的新算法开发。下一项最值得做的是对17个未correct案例开展小规模事实可见性×Reader错误审计：复用本轮全部答案，先人工核对目标原子事实和事件指称；对Q0/Q60/Q36等确有缺失者，仅离线比较BM25、显式月份/事件规则和同预算1–3块替换能否恢复见证；对Q3/8/10/21/22/30/39/49等事实已可见者，先检验简短事件表/时间算术Reader控制。必要时再冻结极少量回答请求，分别单独改变检索或Reader，避免把两者共同改变的收益叫组合选择收益。应先修订Q2/7/54/56/80等前提/事件标注，再谈跨事件依赖；不把自动推断标成已验证Gold链。如果简单独立排序在严格同预算、多种信号与目标事实标注下仍反复丢失不可替代的互补端点，并且等量补回能稳定修复回答，才有依据重启B型组合研究。'))
    print('Wrote bounded analyst interpretation and source annotations')

if __name__=='__main__':main()
