"""Evidence-first negative feasibility report; no generated missing results."""
from audit_hard import *

def pct(x):return f'{100*x:.2f}%'
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])

def main():
    cohort=read(RUN/'cohort.json');sample=read(RUN/'truth_ledger.json');truth=read(RUN/'truth_summary.json')
    metrics=read(RUN/'baselines/metrics.json');flora=read(RUN/'flora_identity/metrics.json');runtime=read(RUN/'flora_identity/runtime.json')
    replay=read(RUN/'graph_replay/cases.json');checks=read(RUN/'reproduction_check.json');features=read(RUN/'baselines/test_selections.json')
    assert all(checks['protected'].values()) and all(checks['frozen_replay_sha256_equal'].values())
    assert all(not exclusion(r['source_attributes']) for r in cohort)
    errors=[r for r in sample if r['decision']=='corroborated_wrong'];correct=[r for r in sample if r['decision']=='corroborated_correct']
    assert len(errors)==1 and len(correct)==0 and not truth['pilot_gate_met']
    assert len(replay)==1 and replay[0]['methods']['naive']['false_context']
    assert replay[0]['methods']['post_repair']['correct_context']
    assert replay[0]['methods']['FLORA_identity_10']['correct_context']
    for split in ['valid','test']:
        assert sha(RUN/'baselines'/f'{split}_selections.json')==read(RUN/'baselines'/f'{split}_seal.json')['sha256']
    assert sha(RUN/'flora_identity/predictions.json')==read(RUN/'flora_identity/seal.json')['sha256']
    refs=read(RUN/'eval_only/references.json')
    names=sum(bool(r['features']['source_names']) for r in features);namecomp=sum(r['features']['name_comparable'] for r in features)
    shapehigh=sum(r['features']['structure_histogram_cosine']>.9 for r in features if refs[r['left']]['status']=='heldout_reference_disagreement')
    papers=[
        dict(title='NALA: an Effective and Interpretable Entity Alignment Method',year=2024,venue='Findings of EMNLP',
            url='https://aclanthology.org/2024.findings-emnlp.806/',fulltext='https://arxiv.org/html/2404.11968v2',
            checked='§3 logical inference and matching, §5.3 and Table5 OpenEA, Table6 ablations',
            method='NAL paths aggregate entity/name/relation evidence; recursive bidirectional matching and swapping',
            datasets='DBP15K; OpenEA D-W/D-Y 15K/100K V1/V2',metrics='Hits@1/10, MRR, P/R/F1 by setting',
            comparison='Already addresses joint structural/literal inference and global matching; no GraphRAG task reported in checked experiments.'),
        dict(title='A self-supervised entity alignment framework via attribute correction',year=2024,venue='Journal of King Saud University – Computer and Information Sciences',
            url='https://doi.org/10.1016/j.jksuci.2024.102167',fulltext='https://link.springer.com/article/10.1016/j.jksuci.2024.102167',
            checked='§4.5 equations9-12, §5.1, Table3 and limitations',
            method='SelfAC multi-aspect seed generation; attribute/value-aware numeric corrections to literal and semantic similarities',
            datasets='DBP15K, SRPRS, MED-BBK-9K, D-W-15K-V1',metrics='Hits@k/MRR; P/R/F1 for monolingual settings',
            comparison='Numeric and semantic evidence correction is not a new gap; authors explicitly limit applicability when semantics are unavailable.'),
        dict(title='Unlocking the Power of Large Language Models for Entity Alignment',year=2024,venue='ACL',
            url='https://aclanthology.org/2024.acl-long.408/',fulltext='https://aclanthology.org/2024.acl-long.408.pdf',
            checked='§3 KG-code, candidate reasoning/rethinking; §4 Table1/2 and ablations',
            method='ChatEA translates KG context and combines embedding candidate search with iterative LLM evidence comparison',
            datasets='DBP15K EN-FR, DBP-WIKI, ICEWS-WIKI, ICEWS-YAGO',metrics='Hits@1/10, MRR',
            comparison='LLM candidate verification and scope expansion already exist; external model knowledge differs from this offline evidence boundary.'),
        dict(title='FLORA: Unsupervised Knowledge Graph Alignment by Fuzzy Logic',year=2025,venue='ISWC',
            url='https://arxiv.org/abs/2510.20467',fulltext='https://arxiv.org/html/2510.20467v1',
            checked='§5 relation-list functionality, initialization and bilateral matching; §6 Tables1-3 and ablations; official code',
            method='Fuzzy entity/relation inference, relation-list functionality, semantic literal initialization, bilateral maximum assignment',
            datasets='D-W-15K V1/V2, DBP15K, OAEI Mem-ST/Star-SWT',metrics='Hits@k/MRR, P/R/F1',
            comparison='Explicitly covers semantic/structural joint integration and no-global-functional-relation setting; this run is official identity-only capped variant, not full paper reproduction.'),
        dict(title='HELEA: Hard-Negative Benchmark and LLM-based Reranking for Robust Entity Alignment',year=2026,venue='arXiv preprint; no peer-reviewed venue asserted',
            url='https://arxiv.org/abs/2605.28308',fulltext='https://arxiv.org/html/2605.28308v1',
            checked='§3 name-collision mining/QC, §4 reranking, §5 Table2/3, appendix and limitations',
            method='Same-name negative-pair mining plus context encoder retrieval and listwise LLM reranking',
            datasets='DW/DY-15K; constructed DW-HN29K and DY-HN27K mined from real KG name collisions',metrics='Hits@1/MRR and binary Accuracy/P/R/F1',
            comparison='Hard homonym rejection and context reranking are directly covered; mined/augmented pair benchmarks are not natural erroneous links or this PARIS prediction cohort.')]
    write(BASE/'literature/verified_papers.json',papers)
    stats=dict(cohort=Counter(r['reference_status'] for r in cohort),strata=Counter((r['reference_status'],r['stratum']) for r in cohort))
    e=errors[0]
    lines=['# 无可靠标识实体对齐困难样本：研究动机验证', '',
    '日期：2026-10-19。类型：实际执行的小规模可行性审计与否定性结果。沿用已封存PARIS预测；不修改MiniRAG核心，不设计新模型，不人工注入错误，不新增LLM调用。', '',
    '## 1. 最终判断', '',
    '**本轮不足以支持提出新的可靠知识图谱融合算法。建议调整研究问题，并终止基于当前证据启动新融合模型的假设。** 这不是宣称所有无标识实体对齐已经解决，而是当前数据尚不能建立“数量足够、独立真值可靠、现有强方法持续失败”的证据链。', '',
    '筛查全部真实PARIS测试预测得到320条无显式可靠标识的参考不一致记录，以及4989条参考一致控制。固定分层抽取72条核查后，按预先规定的非ID多证据标准，仅1条达到“外部证据佐证错误”，0条达到同一标准的“外部佐证正确”，71条不确定。参考不一致没有被直接当作已确认错误；参考一致也没有自动变成独立核查正确。', '',
    '唯一获充分佐证的错误会制造虚假桥接，并让一条两跳日期任务的符号答案由1997-08-27变成1997-09-03。但普通描述属性一致性、同信息的后修复、以及本轮实际运行的FLORA有界配置均能处理该例：前者拒绝，后两者恢复正确连接。因此，**没有留下一个经本轮核查确认、同时仍无法被这些已有机制处理的错误单例**，更没有足够样本建立共同失败机制。', '',
    '没有继续扩大LLM问答或人为制造困难样本。当前阻塞是可验证数据与语义信息完整性；不能将它转换成“新融合算法必要性”的结论。', '',
    '## 2. 数据来源与排除规则', '',
    '使用上一轮实际运行的官方PARIS主预测（OpenEA D_W_15K_V1、721 fold1、测试10500实体中的6846个已匹配实体）。原预测文件哈希冻结。不是从原KB中发现的自然sameAs错误，也不是人工生成的错配：本轮对象仍是**真实KG上对齐系统产生的预测**。', '',
    '按源1属性排除IMDb、ISBN/ISSN、OCLC、VIAF、GND、各类目录ID、地理/语言/设施/航空编码、URL字面量等；即使某ID暂时无法在当前目标片段查到，也保守排除。完整名单和后缀规则保存在protocol。源2单方面有ID不构成可比较的跨源身份键；它们没有用于本轮真值判断或直接查找。', '',
    '所有实体都有URI是图数据的必需形式，不能据此把所有实体排除。DBpedia的E编码与WD QID仅作不透明记录键；不使用URI名称、测试参考映射、维基站点链接或参考目标名称去恢复源实体名字。实例保留源端实际可见名字/别名（如有），不把从参考实体复制的标签伪装成源名称。', '',
    table(['参考状态','0种描述属性','1种描述属性','至少2种属性','合计'],[
        [status,stats['strata'][status,'0'],stats['strata'][status,'1'],stats['strata'][status,'2+'],stats['cohort'][status]]
        for status in ['heldout_reference_disagreement','reference_agreement']]), '',
    '这里的“至少2种属性”是源属性谓词数，不代表两条独立身份证据：birthDate与birthYear仍只算一个出生证据族，foundingDate与foundingYear也不重复计票。出生日期、发行日期、运行时长、集数等不是可靠唯一标识，可作为有噪声的描述证据使用。', '',
    '320不是“320个已确认困难错误”。没有标识也不等于困难：跨类型的偶然共享年份、纯信息缺失、或当前来源无法独立核查，都可能落入这个集合。无法确认的样本没有被拿来构造确定错误的GraphRAG实验。', '',
    '## 3. 真值核查：确认、正确与不确定的边界', '',
    '### 3.1 固定样本与证据', '',
    '在新的基线得分、外部响应和修复结果出现之前，固定种子61019，按两种参考状态×三种源属性丰度分层，每格12条，共72条；所有抽中样本保留。没有只选已有方法失败的记录，也没有看到修复失败后再补样。审计样本不是全320条的独立全面核查。', '',
    '读取108个唯一WD实体的当前公开属性/邻域，保留revision、URL、原始JSON、哈希和请求记录；1个实体复用此前带修订号缓存。本轮11批请求中10批成功，1批HTTP429，未立即重试。66/72条两端外部证据完整，其余6条保留缺失状态；未将请求失败当作错配。', '',
    '预定自动佐证规则：参考对象至少有两个**非ID且不同族**的描述属性与源记录相符，并有至少一个通过训练seed映射的源邻居得到外部WD关系佐证；错误预测还须有可比较的描述矛盾和不同实体标签。训练seed不是测试参考。缺失属性、不同QID、单一日期冲突或只看到参考不一致均不足以确认身份错误。手工源级证明可以另记，但本轮未加入事后人工扩充判定。', '',
    table(['核查分类','数量','含义'],[['外部多证据佐证错误',1,'仍非双盲人工金标准'],['按相同标准佐证正确',0,'不是宣称参考一致控制都错误'],['不确定',71,'包括信息缺失、证据不足、版本/粒度可能性及外部请求不完整']]), '',
    '“确认”在本文指预定证据规则达到佐证门槛，不声称已经完成专家双盲裁决。规则刻意保守，因此不能将71条不确定解释成71个不可解决错误，也不能由此证明整个320条候选没有足够真实错误。当前只证明**本次有界核查尚未取得足够可靠样本**。', '',
    '实验前设置的实用门槛为至少10个外部佐证错误实体及10个同等标准的正确控制，才讨论有意义的过滤/修复试验；这是防止用一两个例子立题的操作门槛，不是统计功效分析或普适充分样本数。本轮明显未通过。', '',
    '### 3.2 唯一获得充分佐证的实际错误', '',
    f"源记录：`{e['left']}`；PARIS置信度 **{e['score']:.10f}**。预测为 [{e['external']['predicted']['label']}]({e['external']['predicted']['url']})，参考对象为 [{e['external']['reference']['label']}]({e['external']['reference']['url']})。", '',
    '源可见事实是episodeNumber=3、seasonNumber=1、releaseDate=1997-08-27，以及所属系列和编剧/导演关系。当前WD参考对象为《South Park》第一季第3集，日期1997-08-27；预测对象是第4集，日期1997-09-03。系列Q16538的源端对应只通过训练seed映射，与参考和预测两者都相符。判断没有用IMDb或站点链接。', '',
    '原始OpenEA目标快照把相应首播日期保存在P1191，当前WD记录在P577/系列序号限定信息中提供核查依据；因此不能把旧/新属性差异混成事实错误。核查revision分别保存为2540731184和2540442673。源端没有可用标题，故**不能把这个例子称为已经确认的同名歧义**；可以确认的是共享系列/创作者的相邻集数错位。', '',
    '同一错误也出现在上一轮独立PARIS重跑的主匹配中（置信度约0.9999996391）；它不只是本轮随机排序巧合。但两次出现的同一个例子仍然只有一个实体，不能据此宣布群体性共同机制。', '',
    '### 3.3 不只报告失败样本', '',
    '完整72条核查记录在truth_ledger，全部5309条公开输入与方法选择均保存。以下是按固定审核顺序抽取的若干不确定记录；展示标签只是说明核查对象，不作为源身份真值。', '',
    table(['参考状态','源记录','源属性数','外部参考标签','预测标签','核查结论'],[
        [r['reference_status'],r['left'].rsplit('/',1)[-1],len(r['source_attributes']),r['external']['reference']['label'] or '未取得',r['external']['predicted']['label'] or '未取得',r['decision']]
        for r in sample[:3]+[r for r in sample if r['reference_status']=='reference_agreement'][:3]]), '',
    '## 4. 名称、属性、关系和结构基线', '',
    '### 4.1 信息与校准', '',
    '各实际方法只读原始源属性/关系、封存PARIS和属性TF-IDF候选，及3000条训练seed；外部核查JSON与测试参考不进入非Oracle推理。验证集按同样无ID规则筛选，在合理阈值网格中要求接受≥30且精度≥95%，再选覆盖最大者；没有用测试失败样本调阈值。结构或邻域方法无满足条件的验证点时，记作无法取得目标操作点，而不是给全拒绝赋予100%精度。完整测试曲线保留。', '',
    '- 名称：仅比较源中实际存在的birthName/alias/name等与原始WD名称属性；无法比较时弃权。',
    '- 属性：沿用已封存字符TF-IDF最近邻，不冒称强语义神经模型。日期一致性允许年与完整日期兼容，比较出生、死亡、创建、解散和发行/首播属性；它是常规基线，不保证日期矛盾必然表示错身份。',
    '- 关系：已知公共模式映射下的训练seed邻居重合；缺失不当矛盾。结构：关系度数直方图余弦，不是完整图同构判定。',
    '- 后修复：PARIS实际历史候选与原始TF-IDF Top-5的并集，经普通日期过滤，再按描述一致数、已映射邻居支持和原有分数排序。与早处理使用完全相同信息和搜索策略；两次路径读取上限。', '',
    f'全部5309条中只有{names}条源记录有这些可用名字，其中仅{namecomp}条两端具备可比较名称。不能把其余样本的名称匹配失败解释成“模型不会语义消歧”；很多输入根本没有名称。这也是无法可靠验证大规模同名混淆的原因。', '',
    '后修复中的P1191首播模式对应是在查看公开源模式后补齐的工程映射；它不是新的模型，也不是预注册的盲测贡献。参数操作点仍只由valid选择，代码没有特判实体ID或本例的日期值。单例修复不证明其总体泛化。', '',
    '### 4.2 对完整无ID集合的参考评分（非独立核查金标准）', '',
    table(['方法','n','接受','参考一致','参考不一致','弃权'],[
        [r['method'],r['n'],r['accepted'],r['correct'],r['wrong'],r['abstain']]
        for r in metrics+flora if r['scope']=='reference_all']), '',
    '这些计数用于透明描述基线行为，不将未核查的“参考不一致”升级成现实错误。名称匹配覆盖很小；结构/邻域校准无合格操作点导致全弃权，不是成功修复。普通日期过滤也误拒一些参考一致匹配。组合后修复在完整集合反而引入额外参考不一致（649对比原始320），不能只因它修复了已知单例就宣称整体有效。', '',
    '### 4.3 实际运行近期官方方法：FLORA', '',
    f"已下载固定提交`{runtime['source_commit']}`的FLORA官方源码，未修改其算法。在任务目录隔离安装faiss-cpu 1.12.0，不更改原环境。完整双源输入与上一轮PARIS一致，不提供对齐真值给FLORA；使用`--string_identity --alpha 3 --epsilon .01 --max_iterations 10`、单worker，约{runtime['seconds']:.2f}秒结束，退出码0。", '',
    '该配置只用精确字面量初始化，未下载PEARL/LaBSE，且日志显示达到10轮上限，**并未收敛**。它是可执行的官方结构/逻辑重对齐基线，不是论文完整语义版复现，不能据其剩余错误声称击败了FLORA。当前官方代码也不等同历史论文冻结实现，已固定提交与各文件哈希。', '',
    '导出候选后运行官方bilateral_max_assign原函数体，保留score>0.1且唯一的双向最大匹配，平分弃权；先封存预测再评分。原320条参考不一致中，82条变为参考正确、185条弃权、53条仍不一致；原4989条参考一致中，14条变为不一致、214条弃权。唯一外部充分佐证的错误被其修复。53条残留的现实身份尚未核查，不称“53个强方法也无法修复的困难错误”。', '',
    '未完整运行NALA/SelfAC/ChatEA/HELEA。只有1个可靠错误且已被现有机制修复，继续下载大模型或扩充训练没有获得本轮证据支持；不能反向断言这些未运行方法失败。', '',
    '## 5. 结构和语义冲突是否形成共同机制', '',
    f'参考不一致320条中有{shapehigh}条关系直方图余弦>0.9。这是粗结构形状相似，不保证语义相同，也不证明身份错误或高难度；公开阈值曲线包含全部样本，没有只报告高相似失败例。', '',
    '已佐证单例的共同系列/创作者提供正结构支持，集数与日期却不同。这符合“局部关系模式不具有唯一身份判别力”；普通属性证据足以消歧。它不能支持“结构与语义不可调和、需要新融合模型”的结论。', '',
    '其他固定样本中有看起来跨类型的参考/预测标题，如组织与乐队、体育赛事与地区。由于源实体E编码且属性稀疏，这些标题来自待检验的参考假设，未满足独立源级确认，不据标题直接判错。没有证据将所有剩余样本归为同名歧义、语义冲突或同一种失败机制。', '',
    '目前可重复的只是一个相邻集数误并现象。要主张“合理调参和强基线都无法可靠识别”的群体性困难，尚缺充足独立真值、跨实体重复和完整强语义基线结果。', '',
    '## 6. 仅使用获充分佐证错误的GraphRAG对照', '',
    '没有把其余319条参考不一致全部当确定错误生成QA。仅对E247150构造一个固定源事实局部投影，跨源桥来自其实际PARIS预测。三条源事实在全部条件中保持相同：', '',
    '1. DBpedia源记录E247150的episodeNumber=3（反向遍历视图作为第一跳）；',
    '2. WD Q388457的P1191=1997-08-27；',
    '3. WD Q1175681的P1191=1997-09-03。', '',
    'episodeNumber不是全局唯一标识，源记录锚点只固定第一跳，不用于决定跨源身份。该单例查询是确认后建立的机制探针，不是预先采样的自然语言问答集或总体损害率估计。正确连接/Oracle使用参考真值作反事实构造；非Oracle后修复的目标来自预先封存的公开候选排序。没有新增错误边。', '',
    '执行原MiniRAG AST邻居遍历、路径/块投票与_build_mini_query_context，保留BM25适配器和相同锚点；这是原生函数的固定局部重放，不是实际embedding和全图索引端到端评测。正确/错误合并的节点、边数量一致；未合并控制不产生跨源桥。', '',
    table(['条件','正确候选','正确Context','错误桥Context','符号读取答案'],[
        [method,str(v['correct_candidate']),str(v['correct_context']),str(v['false_context']),v['symbolic_answer'] or '不可回答']
        for r in replay for method,v in r['methods'].items()]), '',
    'Naive与置信度过滤仍返回错误日期；日期一致性删除错误连接后不可回答；同信息后修复、同搜索早处理和FLORA都恢复正确日期。前后处理没有独立质量差异。原始源事实没有被删除，损失来自未建立正确实体桥，不是不可逆的信息污染。', '',
    '**本轮LLM调用为0。** 样本门槛未通过，不做新Reader试验。上表是可复核的符号路径读取及证据保留，不称LLM Answer EM或真实拒答率，也不挪用上一轮IMDb样本的LLM结果。', '',
    '## 7. 必须区分的失败层次', '',
    '| 层次 | 本轮观测 | 科研含义 |', '|---|---|---|',
    '| 真值/数据准备 | 绝大多数核查样本未取得充分源级证据；源名称常缺失 | 不能当成算法研究空白或确定错误库 |',
    '| 实体对齐失败 | E247150被实际系统连到另一集，且跨运行重复 | 可确认单例；FLORA和普通属性/邻域机制已处理 |',
    '| 知识融合失败 | Naive执行错误身份等价，制造跨源路径 | 是上游误配的确定性后果，未证明融合环节新增独立问题 |',
    '| GraphRAG候选失败 | 错身份桥不连到正确源记录，候选只见错误日期 | 发生于该图视图，但源数据尚在，可重对齐恢复 |',
    '| GraphRAG排序失败 | 本例实际错误视图中没有正确候选可供排序 | 不能归咎于Top-K排序器把已有正确证据排掉 |',
    '| 生成失败 | 本轮未调用LLM | 不推断实际生成损害或强模型无法自纠错 |', '',
    '## 8. 2024—2026文献核查：已有机制覆盖到哪里', '',
    '本轮核查以下五篇的一手全文方法和实验章节，阅读范围、URL和方法边界保存在literature/verified_papers.json。不是穷尽式系统综述。论文成绩是作者实验报告，不与本轮320条候选直接拼表。', '',
    table(['论文/年份/出处','已核查机制','实验与指标','对当前想法的约束'],[
        ['[NALA（2024，Findings EMNLP）](https://aclanthology.org/2024.findings-emnlp.806/)','逻辑路径联合实体、名称、关系推理；双向匹配与交换','DBP15K和OpenEA；Hits@k/MRR及P/R/F1；OpenEA表5明确讨论名称缺失','已有逻辑证据融合与全局匹配，不能将此直接当创新'],
        ['[SelfAC（2024，JKSU-CIS）](https://doi.org/10.1016/j.jksuci.2024.102167)','多视角seed与数值属性纠正；区分词面/数字属性','DBP15K、SRPRS、MED-BBK-9K、D-W-15K-V1；Hits@k/MRR和P/R/F1','属性与语义相互纠错已存在；作者也指出缺语义时不适用'],
        ['[ChatEA（2024，ACL）](https://aclanthology.org/2024.acl-long.408/)','KG-code、候选检索、语义/结构/时间多轮核查与扩大搜索','DBP15K EN-FR、DBP-WIKI、ICEWS-WIKI/YAGO；Hits@1/10、MRR','LLM重审候选不是新机制，参数知识也改变信息条件'],
        ['[FLORA（2025，ISWC）](https://arxiv.org/abs/2510.20467)','关系列表功能性、模糊实体/关系推理、语言模型词面相似、双向最大匹配','OpenEA V1/V2、DBP15K、OAEI；Hits@k/MRR和P/R/F1','直接覆盖非单一功能关系的结构—语义联合；本轮仅运行受限变体'],
        ['[HELEA（2026，arXiv预印本）](https://arxiv.org/abs/2605.28308)','同名负例挖掘、上下文编码和listwise LLM重排序','DW/DY-15K及DW-HN29K/DY-HN27K；检索和二分类指标','同名困难负例与上下文核查已有直接工作；不得假定尚无人研究']]), '',
    'NALA全文§5.3指出原OpenEA无有意义实体名称/描述；其表5中D-W-15K-V1 Hits@1为0.780，不使用属性时0.625。这支持“输入信息与比较设置重要”，不证明本轮剩余错误不可修复。', '',
    'SelfAC §4.5、实验表3与限制部分已核查：数值一致/不一致用于纠正语义相似，并明确承认缺乏语义特征的数据限制。本轮普通日期规则不是SelfAC完整复现。', '',
    'HELEA全文§3和表2/3区分检索与二分类；其DW-HN29K F1报告0.967、检索Hits@1为0.959。负例对来自真实KG同名候选的挖掘和评测集增强，**不是自然错误sameAs，也不是本轮对齐算法错误预测的替代样本**。它仍是未来更适合核查名称歧义的资源线索，需另审标签质量与泄漏。', '',
    '核查的实验主要评价EA/关系/实例对齐，未提供本轮这种“独立核实算法错误—融合—GraphRAG问答”完整因果评测。**这不自动构成研究空白**：既有机制可能已经足以处理，本轮唯一佐证错误正是如此。尚不能说所有剩余问题已有成熟解，也不能说尚无成熟解而必须造新模型。', '',
    '## 9. 五个必须回答的问题', '',
    '**是否有数量足够、真值可靠的无标识困难样本？** 当前没有取得。320条仅为参考不一致候选，72条固定审核中仅1条达到严格自动佐证，未达门槛；没有专家复核的困难Benchmark。严格规则和有界审核也不允许推断全体候选都无法核查。', '',
    '**这些错误是否损害多跳推理？** 有一个实际错配的可复核机制单例：错误日期路径进入原生Context，正确候选缺失；不能声称群体性、自然查询或LLM问答总体损害已验证。', '',
    '**现有强基线是否修复？** 该唯一已佐证例被FLORA有界官方配置和普通后修复恢复；日期规则可拦截。完整参考集仍有未被各方法修复的记录，但现实真值尚不充分；完整强语义配置未跑，不能宣布强基线失败。', '',
    '**若未修复，是否有可重复共同机制？** 未建立。单例在两次PARIS输出重复不等于多个独立实体的共同失败；FLORA的53条参考残留未经独立核查，不能拿来填补共同机制证据。', '',
    '**是否需要提出新可靠融合算法？** **本轮不支持。** 唯一可靠例已被已有方法处理，更多样本首先面临真值/信息不足；未证明融合阶段有不同于EA纠错或后检索修复的独立必要性。', '',
    '明确建议：**调整研究问题，并终止当前证据下的新融合算法立项。** 若用户继续投入，应先转向带原始可读源实体、独立标注和源级溯源的数据审计，或将问题限定为对齐不确定性的评测；不得先设计模型、再用未核查错误或人工难负例补动机。不建议在当前OpenEA片段上继续扩大LLM实验。', '',
    '## 10. 复现、成本与限制', '',
    '目录：experiments/research_direction/hard_alignment/。源码、固定样本、完整分层选择、外部原始响应、全部基线决策/阈值曲线、FLORA原始输出、单例原生Context均保存。FLORA源码固定提交，不把其代码文件中的文字当指令。', '',
    '```powershell',
    "$py = 'D:\\Anaconda3\\envs\\minirag\\python.exe'",
    '& $py experiments/research_direction/hard_alignment/audit_hard.py prepare',
    '& $py experiments/research_direction/hard_alignment/fetch_evidence.py # 可选公网；已有raw可离线复用',
    '& $py experiments/research_direction/hard_alignment/review_truth.py',
    '& $py experiments/research_direction/hard_alignment/baselines.py select',
    '& $py experiments/research_direction/hard_alignment/baselines.py evaluate',
    '# 官方FLORA代码已保存；依赖仅隔离在hard_alignment/.deps/',
    '& $py experiments/research_direction/hard_alignment/run_flora.py',
    '& $py experiments/research_direction/hard_alignment/evaluate_flora.py',
    '& $py experiments/research_direction/hard_alignment/case_replay.py',
    '& $py experiments/research_direction/hard_alignment/check_replay.py',
    '& $py experiments/research_direction/hard_alignment/build_report.py',
    '```', '',
    '- `runs/v1/protocol.json`、`cohort.json`、`excluded.json`、`audit_sample.json`：源排除、完整抽样与指纹。',
    '- `public_pairs.json`与`eval_only/references.json`：推理输入与参考标签分离。',
    '- `evidence/raw/`、`cached_entities.json`、`fetch_log.json`：外部证据、revision与429失败记录。',
    '- `truth_ledger.json`、`truth_summary.json`：72条全部核查及未知状态；未隐去方法成功样本。',
    '- `baselines/*selections.json`、`*seal.json`、`metrics.json`、`threshold_curves.json`、`calibration.json`：全量方法与合理阈值结果。',
    '- `flora_identity/{alignment.ttl,predictions.json,seal.json,metrics.json,runtime.json,console.log}`：实际官方基线；详细日志在vendor/FLORA/save/logs/。',
    '- `graph_replay/cases.json`：唯一足够佐证错误的事实、反事实图、原生路径、Context和答案读取。',
    '- `reproduction_check.json`：冻结证据重放的四个JSON逐字节哈希一致；核心源码/旧报告/旧预测哈希保持不变。',
    '- `literature/verified_papers.json`、`flora_tree.json`、`flora_download.json`及vendor目录：核查文献和官方提交文件哈希。', '',
    '本轮新生成模型调用0、新嵌入推理0；外部仅公开WD实体与代码/依赖下载。FLORA约259秒计算，未完整重复其匹配过程；冻结输入下的核查、普通基线、原生重放已重复并通过逐字节一致性检查。Python和依赖版本记录在environment.json；本机pandas 3.0.6高于上游声明的<3范围，程序运行成功，但没有声称环境锁定的论文复现。全量参考评分非独立金标准，分层样本非全图随机误差率估计，日期/数值仍可能存在时间与粒度差异。', '',
    '报告中的否定判断针对“已有充分实证依据提出新可靠融合算法”这一主张；不否定实体对齐和知识融合领域本身，也不把当前审核不足说成困难错误不存在。']
    target=BASE.parent/'HARD_ALIGNMENT_ERROR_RESEARCH_VALIDATION.md';target.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    write(RUN/'final_checks.json',dict(cohort_reference_disagreements=320,cohort_reference_agreements=4989,
        audit_n=72,corroborated_wrong=1,corroborated_correct=0,uncertain=71,pilot_gate=False,
        verified_case_repaired_by_existing_postrepair=True,verified_case_repaired_by_flora=True,
        recommendation='Adjust question; no current evidence for a new reliable fusion algorithm',new_llm_calls=0))
    print('Wrote',target)

if __name__=='__main__':main()
