"""Render only measured artifacts and explicit inferences, with integrity checks."""
from run_experiment import *

def pct(x):return f'{100*x:.2f}%'
def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])
def main():
    protocol=read(RUN/'protocol.json');integrity={p:sha(ROOT/p)==h for p,h in protocol['protected_sha256'].items()};assert all(integrity.values())
    for model in ['paris','tfidf']:
        for split in ['valid','test']:
            seal=read(RUN/model/f'{split}_seal.json')
            assert sha(RUN/model/f'{split}_predictions.json')==seal.get('sha256',seal.get('prediction_sha256'))
    assert sha(RUN/'retrieval/selections.json')==read(RUN/'retrieval/selection_seal.json')['sha256']
    metrics=read(RUN/'retrieval/metrics.json');cases=read(RUN/'retrieval/evaluated_cases.json')
    cases=[r for r in cases if r['model']=='paris'];qs={q['id']:q for q in read(RUN/'public/queries.json')}
    ledger=read(RUN/'audit/enriched_cases.json');verified={r['left'] for r in ledger if r['externally_corroborated_wrong_prediction']}
    assert all(qs[r['qid']]['left'] in verified for r in cases if r['alignment_status']=='wrong_match')
    native=read(RUN/'native/cases.json');ns=read(RUN/'native/summary.json')['summary'];sig=read(RUN/'audit/signal_diagnostics.json')
    alignment={m:read(RUN/m/'alignment_metrics.json') for m in ['paris','tfidf']}
    rr=read(RUN/'reader/summary.json');runtime=read(RUN/'reader/runtime.json')
    def metric(method,scope='all',model='paris'):
        return next(x for x in metrics if (x['model'],x['scope'],x['method'])==(model,scope,method))
    def count(method,key,scope='all'):x=metric(method,scope);return round(x[key]*x['n'])
    late_equal=sum(r['methods']['post_refill']['context']==r['methods']['early_same_search']['context'] for r in cases)
    def evidence(m):return [(p['id'],p['source_facts']) for p in m['context']]
    id_equal=sum(evidence(r['methods']['id_lookup_post'])==evidence(r['methods']['id_lookup_early']) for r in cases)
    assert id_equal==len(cases)
    density_equal=sum(r['methods']['naive']['topology']==r['methods']['correct_count_control']['topology'] for r in native)
    assert density_equal==len(native)
    validation=dict(protected_hashes=integrity,test_prediction_seals_valid=True,retrieval_seal_valid=True,
        independently_corroborated_entities=len(verified),wrong_queries=len(native),native_density_equal=density_equal,
        late_early_same_context=late_equal,id_lookup_late_early_same_context=id_equal,total_queries=len(cases),max_reads=max(m['reads'] for r in cases for m in r['methods'].values()),
        all_wrong_query_entities_externally_corroborated=True)
    assert validation['max_reads']<=2
    write(RUN/'validation_checks.json',validation)
    p=alignment['paris'];f=alignment['tfidf']
    lines=['# 真实实体对齐算法错误对GraphRAG的影响验证', '',
    '执行日期：2026-10-19。结论类型：小规模可行性与因果链路验证；没有修改MiniRAG核心，没有人工指定或注入错误匹配，没有新模型。', '',
    '## Material Passport', '',
    '- 阶段：实验执行与验证（academic-research-suite experiment-agent）；研究问题和执行范围由用户明确授权。',
    '- 输入：上一轮结构污染报告、OpenEA真实双源片段、本轮完整同版本双源数据、PARIS官方程序。',
    '- 状态：已执行并保存预测、封存、外部核查、离线检索、原生函数重放和有限本地Reader结果。',
    '- 真值边界：参考对齐仅用于验证集阈值、训练集邻域映射、实验对照构造及独立评分；测试参考不参与非Oracle预测/修复。', '',
    '## 1. 结论与方向判断', '',
    '**判断：调整方向，已获得真实算法错误的动机证据，但尚不足以支持新的可靠融合算法。** PARIS在真实OpenEA双源数据上实际产生预测；测试集中370条与留出参考不一致。本轮下游任务覆盖其中40个实体，这40个都获得额外Wikidata标识/实体信息佐证，区别于前两轮人工注入。', '',
    '这些40个错误影响87个预定义两跳问题：错误融合使正确完整证明不可从该错误连接召回（0/87）；80个错误桥接链进入模板检索的Context，也在原生MiniRAG邻居/路径/Context函数重放中出现。等数量正确合并控制为87/87正确完整证明；未合并没有虚假桥。原生局部图的节点数和边数在正确/错误合并间87/87一致，不能用单纯图密度变化解释。', '',
    '损害不等于总会答错：80个错误链中48个碰巧给出与基准相同答案，32个给出不同答案。19个导演问题全部“答案正确、桥接证明错误”，暴露答案分数掩盖证据不可靠的问题。6题本地Reader试验中，正确融合答对6/6，错误融合答对1/6且证据支持0/6，现有一致性过滤后6/6拒答。', '',
    '**强现有基线已修复本批错误。** 标识冲突过滤清除87题的错误Context但不能恢复答案；PARIS历史候选回填仅恢复12/87。进一步允许后修复访问全部原始WD记录，以已有的唯一外部ID精确匹配回查，恢复**87/87**题正确证明；全任务2288/2299题正确、错误Context为0。后修复与同搜索策略的早处理最终Context全部一致。不要把人为限制回填候选造成的覆盖不足当成新融合算法动机。', '',
    '因此：真实错误损害已证明，但**终止在当前IMDb可检测样本上设计新融合模型的假设**；若继续，应调整为证据有效性评测，或先核查无标识的困难样本。当前证据不能支持“早融合优于强后修复”。', '',
    '## 2. 数据与基线：实际执行了什么', '',
    '### 2.1 项目现有资源与补齐', '',
    '原项目已有OpenEA D_W_15K_V1的DBpedia属性、Wikidata关系及fold1划分，但缺两份源文件。本轮从[MatchBench公开镜像](https://huggingface.co/datasets/matchbench/openea-d-w-15k-v1)下载4,101,795字节ZIP（SHA-256 `ffba56106ad2da86a38e68f64fd1192947a3176c718adb479d21ff77821fc233`）。补齐后，两份已有源文件逐字节相同，train/valid/test各链接集合也与此前官方ZIP片段一致，排除了换版本或换划分。', '',
    table(['来源','实体数','属性三元组','关系三元组'],[['DBpedia',15000,52134,38265],['Wikidata',15000,138246,42746]]), '',
    '沿用OpenEA 721 fold1：训练3000、验证1500、测试10500对，三集合互斥；缺Gold不判错。两源都取真实发布三元组，DBpedia实体名为E编码，不冒充原始自然语言标签。DBpedia/WD共享部分Wikipedia上游来源，不能说它们完全独立采集。官方依据：[OpenEA](https://github.com/nju-websoft/OpenEA)、[数据发布元数据](https://api.figshare.com/v2/articles/19258760)。', '',
    '### 2.2 真实预测基线', '',
    '主基线：[PARIS官方实现](https://github.com/dig-team/PARIS)，联合利用实例、关系和模式证据进行概率对齐，作为已有非神经方法使用。未改JAR；不声称精确复现2012论文的历史数据与成绩。官方[运行说明](https://github.com/dig-team/PARIS/blob/main/doc/RunPARIS.md)规定N-Triples输入及带置信度的迭代输出。本轮完整双源输入，10次预设迭代、4线程、identity字面量距离、关闭实体随机打乱、4GB堆，**不提供任何训练/验证/测试链接给PARIS**。', '',
    '输入转换将OpenEA属性值转成JSON转义RDF字符串，保留词面值，去掉原datatype/语言后缀；未规范化IMDb的tt/nm前缀以迁就模型，也未加sameAs或随机错误。该词面化是本轮明确的预处理，可能影响匹配；所得错误是该可复现配置下的系统错误，不代表所有PARIS配置或所有强EA模型都如此。官方JAR SHA-256 `7ba62e1298787a22694c702027566180cfa552de2c07d61bc63ea0505f96b16b`。', '',
    '默认Java11启动不兼容（class版本58>55）；保留失败日志，切换本机Java17后成功，实测约7.53秒。预设迭代结束后`10_eqv.tsv`为空，因此按“最后非空eqv文件”规则取`9_eqv.tsv`，不是按测试得分选最佳迭代。原始所有迭代与schema对齐均保存。最终全图9759条主匹配；额外候选仅来自PARIS实际各迭代输出。', '',
    '辅助基线：现有通用字符TF-IDF/cosine最近邻范式的独立小实现，scikit-learn char_wb 3–5gram、10万特征、min_df=2、sublinear TF；只用属性词面、无标签拟合，候选为全部15000个源2实体。它是简单记录匹配基线，不是假称OpenEA训练模型复现；不以它的大量低质量错误证明复杂新模型必要性。主结论以PARIS为准。', '',
    table(['基线','测试匹配数','与参考一致','与参考不一致','未匹配','Hits@1（分母10500）','匹配精度'],[
        ['PARIS',p['matched'],p['correct'],p['reference_disagreements'],p['unmatched'],pct(p['hits1']),pct(p['precision'])],
        ['属性TF-IDF NN',f['matched'],f['correct'],f['reference_disagreements'],f['unmatched'],pct(f['hits1']),pct(f['precision'])]]), '',
    'PARIS覆盖率65.20%，不能将3654个未匹配当错配。370是参考不一致数；只有下文40条做了额外实体核查，其余330仍是待核查预测错误候选，不宣称全部现实身份真值已经确认。TF-IDF的7681个参考不一致也未逐个独立确认。', '',
    'PARIS有179个已匹配但低于验证阈值的“不确定匹配”，其中82条与测试参考不一致、97条参考一致；不确定不是错误标签。明细保存在`audit/uncertain_matches.json`，未匹配与低置信度匹配也分开记录。', '',
    '## 3. 三类错误严格区分与实体核查', '',
    '| 类别 | 本轮证据 | 使用方式 |', '|---|---|---|',
    '| 原数据源自带的错误sameAs/实体链接 | 本轮未确认 | 不将算法预测错配转称自然源错误；上一轮48条核查也不是错误样本 |',
    '| 真实数据上算法产生的错误预测 | PARIS370条参考不一致；下游40条均获外部标识佐证 | 主要研究对象 |',
    '| 人工注入错误 | **0条** | 没有从旧实验拷贝错误配对，也没有随机替换预测 |', '',
    '先封存PARIS和TF-IDF valid/test预测，再用测试参考做独立评分。任务构造后，取**全部40个涉及错误预测的任务实体**做外部核查，不根据Reader回答、损害大小或过滤成败挑样本。读取79个唯一WD实体的当前公开JSON，7批请求全部成功。来源DBpedia IMDb值与参考WD当前P345一致，并与预测WD的非空P345不一致，40/40符合此核查规则；保存两端标签、描述、revision、URL、原始声明JSON、获取时间和哈希。', '',
    '因此可将40条归为“参考不一致且有外部标识佐证的算法错配”。这不是双盲人工身份审查，也不证明外部ID永不出错；WD与DBpedia有上游依赖，且当前WD与旧数据快照有时间差。它比只拿Gold对比严格，但仍须保留人工复核入口。独立信息完全在推理之后读取，未喂给非Oracle过滤器。', '',
    table(['DBpedia原始实体','参考实体（当前标题）','错误预测（当前标题）','PARIS分数','核查依据'],[
        [r['left'].rsplit('/',1)[-1],f"[{r['external']['reference']['label']}]({r['external']['reference']['url']})",f"[{r['external']['predicted']['label']}]({r['external']['predicted']['url']})",f"{r['score']:.6f}",f"源IMDb {r['source_imdb']}；参考 {','.join(r['external']['reference']['imdb'])}；预测 {','.join(r['external']['predicted']['imdb'])}"] for r in ledger[:6]]), '',
    '六例均为实际运行输出，非人工注入。完整40例见`audit/enriched_cases.json`；370候选的类型、置信度、两端属性及邻域见`paris/test_audit.json`。本文“真值核查”指上述可复核证据规则，不声称人工独立审稿完成。', '',
    '## 4. 查询、控制和信息公平性', '',
    '### 4.1 预定义任务集', '',
    '在预测已封存后，机械遍历所有留出DBpedia实体：仅要求源内恰有一个IMDb值、参考WD实体在相应属性上恰有一个值。五个预定目标为P57导演、P58编剧、P86作曲、P344摄影、P577发布日期；全部符合项都纳入，不只选错配或答案发生变化的项。生成1083实体、2299问题：P57 361、P58 229、P86 354、P344 301、P577 1054。', '',
    '两跳任务路径是`IMDb literal --inverse_imdbId--> DBpedia实体 --融合等价--> WD实体 --目标属性--> 值`：两条源事实加一条跨源身份连接。P577为literal属性，其他多为实体关系；并不把等价边另算第三跳。反向IMDb是原属性的可追溯遍历视图，原始三元组仍保存。不是人工编写新知识事实，也不是公开自然语言QA Benchmark；是**真实源事实上的模板化多跳诊断集**。', '',
    '实验构造器允许参考对齐用于生成正确图、正确证明、Oracle和评分；非Oracle检索只看问题（IMDb字面量+目标属性）、原始公开源、已封存预测/置信度/实际候选、训练seed映射，不读测试参考或答案。参考构造的正确图不是可部署方法。', '',
    '### 4.2 条件、预算与原始来源', '',
    '| 方法 | 具体操作 | 信息 |', '|---|---|---|',
    '| No merge | 保留源内事实，不提供跨源连接 | 与其他方法同源事实 |',
    '| Correct-count control | 对每个已经有PARIS预测的源实体，仅将那一条连接改为参考正确连接；无预测则保持未合并 | 因果对照，使用Gold，非实际方法 |',
    '| Naive | 只按真实PARIS主预测合并，**不先放正确连接再叠错连接** | 原始预测 |',
    '| Confidence | 验证集定阈值，仅保留高置信度主匹配 | 不用测试Gold调阈值 |',
    '| Consistency | 原始跨源标识/日期功能键冲突拒绝；邻域结构证据作支持或张力记录 | 两端来源完整可见；只用训练seed映射邻居 |',
    '| Post-filter + refill | 首读最多1条主预测路径，过滤后从PARIS真实历史候选回查再检索 | 同一一致性信号；累计不同候选读取≤2 |',
    '| Early same search | 同信息、同信号、同候选策略，提前筛选后检索 | 分离时机与候选策略；不预设早处理优 |',
    '| Unique-ID post repair / early control | 在全部源2属性中建规范化IMDb倒排索引；唯一匹配时回查并用同一致性规则验证，不唯一或缺失不猜测 | 后修复拥有完整来源，不局限PARIS历史候选；同样≤2次路径读取 |',
    '| Oracle repair / Clean full | 用完整参考正确连接，即使原系统无匹配也恢复 | 仅上界；不参与实际推理 |', '',
    '每题最多读取两条不同完整路径，Context最多一条路径（两条源事实）。主诊断按预测置信度、固定路径ID排序；Post/early再以可见训练seed邻域支持作保守重排。它是透明的模板化图检索器，**不是新的GraphRAG模型或原始MiniRAG端到端跑分**。Top-K截断、路径排名、源断言与最终Context逐条保存。未给后修复剥夺原始源信息。', '',
    '验证集网格选择最多覆盖且精度≥95%、接受数≥30的分数阈值：PARIS阈值0.25，验证接受949/1500、911正确（95.996%）；测试接受6667、仍有288条参考不一致（95.680%精度）。TF-IDF网格没有达标操作点，按预定规则全拒绝，而不在测试集重新调参。分数是模型分数，不是经过校准的真实正确概率。', '',
    '一致性规则比较IMDb、出生/死亡日期的可见值，缺值不拒绝。结构映射只用3000条训练参考；开放世界下邻居不重合不是矛盾，不直接拒绝。日期精度与事实冲突容易触发假警报，因此另做仅IMDb身份键的保守敏感性审计，不把所有日期不一致都当错身份。', '',
    '## 5. 离线检索与符号Reader结果', '',
    '指标：候选Recall=预算内候选含正确连接与目标值；证据支持=Context连接指向参考同一实体且目标值正确；错误桥Context=连接指向不同实体；符号Answer EM=按选中路径直接读出的值等于源快照答案；空Context是检索不可回答，**不等于实测LLM拒答**。源事实中的WD值可正确，错误来自跨源身份桥接。日期只按快照词面匹配，不把年自动扩成完整日期。', '',
    table(['方法','n','正确候选','正确完整证据','符号答案正确','错误桥Context','空Context','非空错误答案'],[
        [name,metric(name)['n'],count(name,'candidate_recall'),count(name,'context_supported'),count(name,'symbolic_answer_em'),count(name,'false_bridge_context'),count(name,'empty_context'),count(name,'wrong_answer')]
        for name in ['clean_full','correct_count_control','no_merge','naive','confidence','consistency','post_refill','early_same_search','id_lookup_post','id_lookup_early','oracle_repair']]), '',
    'PARIS匹配正确涉及1540题、错误涉及87题、未匹配672题。正确合并数量控制保留1627题证明，而真实预测仅1540题：87题的损失可归因于连接对象错误；未匹配导致的672题失败另计，没有混在错配损害中。Oracle full为2299题，不把“只修已有匹配”错当全覆盖上界。', '',
    '### 5.1 只看40个核实错配涉及的87题', '',
    table(['方法','正确候选Recall','正确Context','错误桥Context','符号Answer EM','空Context'],[
        [name,pct(metric(name,'wrong_match')['candidate_recall']),pct(metric(name,'wrong_match')['context_supported']),pct(metric(name,'wrong_match')['false_bridge_context']),pct(metric(name,'wrong_match')['symbolic_answer_em']),pct(metric(name,'wrong_match')['empty_context'])]
        for name in ['correct_count_control','naive','confidence','consistency','post_refill','id_lookup_post','oracle_repair']]), '',
    'Naive的原始、未截断路径集合也没有正确证明：这是**系统选错身份、未建立正确桥**，不是旧实验“正确桥还在，只被Top-K挤走”的条件。原始两个源仍有正确事实；若允许重新对齐则可恢复，不能称永久不可逆污染。80题有错误候选并排名第1进入Context；7题错误目标在所问属性无值，仅造成证据缺失，没有制造可用错误答案。', '',
    table(['目标属性','涉及错配的题数','错误链进入Context','答案碰巧正确'],[
        [prop,len(a),sum(bool(r['methods']['naive']['context']) for r in a),sum(r['naive_answer_correct'] for r in a)]
        for prop in ['P57','P58','P86','P344','P577']
        for a in [[r for r in cases if r['alignment_status']=='wrong_match' and r['truth']['property']==prop]]]), '',
    '19个P57题中19个答案都碰巧正确，因为错配电影往往共享导演。P577更易暴露实体错位：38题中37条错误链，只有6个答案相同。单看答案分数会把大部分导演错桥当成功；证据路径身份校验提供额外可观察量，但“新增指标”本身不构成新算法贡献。', '',
    '### 5.2 现有修复能否解决', '',
    '置信度过滤仅将80个错误Context降为67个，同时丢掉18个正确Context；并未充分识别高分错配。标识一致性在当前IMDb可核查任务上将错误Context降为0，正确的1540题不损失；87个原错误问题全部无答案。后过滤+实际历史候选回填恢复12/87个问题的正确证明，其余75个仍无支持，主要是正确实体未出现于现有可接受候选，而不是必须早治理。', '',
    '全任务回填也会引入新风险：原先未匹配的任务从历史候选中接入另一错误实体，出现19个错误Context、15个非空错误答案。故回填不是单调改进。完整候选Recall为1695/2299，最终正确Context1690/2299，另有5题正确候选存在却排序未保留，属于排序/预算问题。', '',
    '**必须加入的强对照：全来源唯一标识回查。** 用公开P345值建倒排索引，规范化IMDb前缀/前导0；只在唯一目标时接受，仍执行同源一致性检查。该索引只用源属性，不使用参考对齐或核查下载的当前WD数据，也不依赖Gold去选目标。后修复支付原先候选读取，并在两条总预算内读取回查后的新路径；早处理有同样索引。它是常规外部ID精确匹配，不是新模型；已有[Wikidata外部ID集成工作](https://ceur-ws.org/Vol-3262/paper8.pdf)也采用外部标识进行实体连接，本轮不声称复现其完整集成系统。全源索引构建有预处理成本，预算只统一路径候选读取量，没有声称相同墙钟耗时。', '',
    '结果：40个原错配的87题全部恢复正确证据、无错桥；全2299题2288正确Context（99.52%）、错误Context为0、11题为空。9个原本主匹配正确的任务因缺少唯一可接受ID映射而被保守拒绝，另2个原未匹配任务仍无结果。这个规则有明确缺失/多值边界，不能说全图99.52%的实体对齐都已解决。', '',
    f'全来源ID回查的后修复与早处理也逐条一致：**{id_equal}/{len(cases)}**。87题相对受限历史候选回填的差距来自候选覆盖，不是融合时机。当前数据已被现有方法有效解决，因此不能继续以这批样本作为新可靠融合算法的未解决问题。', '',
    f'后修复与同候选搜索的早处理最终Context逐条一致：**{late_equal}/{len(cases)}**。不能因Post相对单纯过滤改善覆盖率就归功于融合时机；也不能把它的残余错误当作早治理独有问题。', '',
    '## 6. 原生MiniRAG函数重放', '',
    '额外对87个实际错配问题重放当前MiniRAG的原生邻居遍历、路径/块投票和 `_build_mini_query_context` 函数（AST加载，仅移除类型注解）。固定局部事实图包含源IMDb事实、实际预测与历史候选的目标断言，以及正确连接反事实对照所需的真实源断言；各条件的节点和源事实输入完全相同。名称锚定使用相同已知IMDb起点，向量存储接口用BM25适配器，无生成式提取；有意隔离对齐错误。', '',
    '这是固定局部投影上的原生算法重放，不是整个15K图、实际embedding、自动实体链接、索引构建、真实用户查询的端到端评测。正确目标被纳入实验背景以保持反事实事实集一致，其角色不标给原生算法；这是Gold辅助实验构造，不能宣称所有非Oracle阶段完全不存在任何实验者对数据范围的Gold选择。', '',
    table(['条件','n','原生路径含虚假桥的问题','Context含虚假桥的问题','正确完整Context'],[
        [name,v['n'],v['queries_with_false_native_paths'],v['false_bridge_context'],v['correct_complete_context']] for name,v in ns.items()]), '',
    '正确与错误合并的节点/边数量87/87完全一致，差别是连向哪个实体。未合并基线确认虚假桥来自身份合并，而非原始源内部就有跨源路径。80个错误链既进入真实原生候选，也保留到最终Context；这比只做抽象可达性检查多一层验证。具体路径和Context原文见`native/cases.json`。', '',
    '## 7. 错误类型、结构支持与语义/身份冲突', '',
    '40个已佐证错误中29个参考与预测实体共享至少一个导演/编剧/作曲/摄影邻居。这是同一创作者系列作品或相关电影的身份混淆，不是完全随机不相干的错误；PARIS依赖关系证据，可能把“关系对象相同”过度转化为“主体相同”。这里只能说观测相容，未对PARIS内部概率更新逐项归因。', '',
    '仅用训练seed映射邻居，在完整370个参考不一致匹配中24个仍有正结构支持，其中6个同时有可见身份键冲突。例：DBpedia E832936（参考Sands of Dee）被预测为The Lady of the Dugout，两边共享被训练seed映射的导演与编剧Q55170，而IMDb值不相同。原始邻居、键、置信度及当前标题快照详见`signal_diagnostics.json`与`enriched_cases.json`。', '',
    '注意：本轮没有单独运行“语义强模型”来证明语义表示必然反对结构。属性TF-IDF对这40例的top1均不等于PARIS错误top1（0/40相同），显示两类现有基线有分歧，但它的总体质量低，不能把它的不同意见直接认作正确语义判断。可严谨确认的是**结构支持与身份标识冲突共存**，不是已证实的新型结构—语义理论缺口。', '',
    table(['完整测试匹配规则','拒绝参考不一致（分母370）','拒绝参考一致（分母6476）'],[
        ['全部功能键严格冲突',sig['counts']['wrong_strict_key_reject'],sig['counts']['correct_strict_key_reject']],
        ['保守IMDb身份键冲突',sig['counts']['wrong_identifier_only_reject'],sig['counts']['correct_identifier_only_reject']]]), '',
    '严格日期规则会误拒100个参考一致匹配；更保守仅IMDb规则降至4个，却只能拦42/370个参考不一致。日期版本、粒度和属性错误不等于实体错误，这些误警告仅按参考关系计，不自动判定参考链接或原始sameAs错。四条ID冲突与参考一致记录单列为待复核。当前问答集按IMDb可核查性选择，正好是规则最容易成功的子集，不能把87/87拦截率推广到370个错配或无标识开放场景。', '',
    '## 8. 小规模本地Reader：检索损害能否传到答案', '',
    '离线损害和外部核查成立后才执行。固定取按源ID排序的前6个已核实错配且有P577任务的实体；不按Reader表现或答案差异筛选。每题正确连接、真实错误连接、一致性过滤三条件。Context最多两事实，将已融合主体规范成同一C0，显式体现融合后的身份假设；不额外提供WD当前核查标识。它是小型规范化Reader投影，**不是MiniRAG完整原始prompt**，不能据此声称生产LLM普遍降低同样幅度。', '',
    'Qwen3-0.6B本地CPU、4线程、greedy、关闭thinking、max_new_tokens=64。先执行三个核心条件18逻辑请求、17次去重推理；随后补充Confidence、历史回填、全源ID回查三条件，输入与既有缓存逐字相同，**额外推理0**，合计36逻辑请求仍为17次实际推理。无远程LLM调用。Clean准确6/6，通过本轮可读性检查；全部输出可解析、无触及输出上限，JSON围栏按统一规则去除，词面答案统一空白/大小写后EM。证据支持需答案正确、两事实均引用且跨源主体为正确实体，不能仅凭模型自称引用判定。', '',
    table(['Reader条件','n','Answer EM','答案有正确证据支持','拒答','解析成功/输出截断'],[
        [r['method'],r['n'],f"{r['correct']}/{r['n']}",f"{r['supported']}/{r['n']}",f"{r['abstained']}/{r['n']}",f"{r['parsed']}/{r['n']}；{r['hit_cap']}"] for r in rr]), '',
    '错误融合有一题因发布日期相同碰巧答对，但跨源身份仍错误；五题给出错误值。过滤成功把错误作答改为拒答，没有恢复正确答案。这是安全性与覆盖率权衡，不应把拒答后的0/6 EM误解为过滤没有价值，也不能宣称过滤实现了问答修复。', '',
    '全来源ID后修复恢复6/6答案和支持证据，其Reader输入恰与正确控制相同，直接复用同一缓存输出；这不是新增6次独立模型试验，不提供额外统计样本量。该补充对照进一步说明当前显式ID错误可被现有方法修复。', '',
    f"本轮新远程生成调用0；本地实际输入{runtime['input_tokens']} tokens、输出{runtime['output_tokens']} tokens、推理约{runtime['seconds']:.2f}秒。有限小模型结果仅说明该诊断上下文能传递错误，未估计真实GraphRAG线上效应。", '',
    '## 9. 至少五个可复核因果案例', '',
    '下面逐例保留原始预测、参考实体、源标识、实际检索结果；均属于真实系统预测错误，非自然源链接错误。所有外部实体链接由本轮响应给出。']
    for r in ledger[:6]:
        entity_cases=[x for x in cases if qs[x['qid']]['left']==r['left']]
        lines += ['',f"### {r['left'].rsplit('/',1)[-1]}：{r['external']['reference']['label']} → 错配 {r['external']['predicted']['label']}", '',
            f"PARIS置信度{r['score']:.6f}；IMDb源值`{r['source_imdb']}`，参考`{','.join(r['external']['reference']['imdb'])}`，预测`{','.join(r['external']['predicted']['imdb'])}`。",
            f"原实体`{r['left']}`；参考[{r['external']['reference']['qid']}]({r['external']['reference']['url']})；预测[{r['external']['predicted']['qid']}]({r['external']['predicted']['url']})。类型：{r['error_type']}。", '',
            table(['问题属性','正确值','Naive返回值','正确证明可达','过滤结果','回填结果'],[
                [x['truth']['property'],x['truth']['answer'],x['methods']['naive']['context'][0]['answer'] if x['methods']['naive']['context'] else '无值',str(x['correct_proof_available_in_naive']),
                 '空Context' if not x['methods']['consistency']['context'] else x['methods']['consistency']['context'][0]['answer'],
                 '空Context' if not x['methods']['post_refill']['context'] else x['methods']['post_refill']['context'][0]['answer']] for x in entity_cases]), '',
            '原始邻域、实际桥接事实与核查revision保存在`audit/enriched_cases.json`；按qid可联查`retrieval/evaluated_cases.json`和`native/cases.json`。']
    lines += ['', '## 10. 可解释范围、失败模式与统计边界', '',
    '1. 错误与无匹配分开统计；370是与参考不一致，不是全经外部核实。40条外部佐证仍不等于人工独立审稿真值。人工注入为0。',
    '2. 2299题来自1083实体，87个错误任务仅40实体；同实体多属性非独立样本。结果为描述性计数，不报把题数当独立样本的显著性或虚假置信区间。',
    '3. 模板任务、IMDb可核查性和单值筛选带来选择偏差；规则在该子集可100%拦截，不意味着完整测试集可100%识别。无标识错误的下游影响本轮未测。',
    '4. 未合并控制减少连通性；等数量正确匹配控制和原生87对相同节点/边数量排除单纯密度解释。没有声称其他全图统计都严格相同。',
    '5. 错误连接替代正确连接时，缺失证明的直接原因是未建正确身份桥；底层源事实还在。回源、重新对齐或扩候选可修复，不声称不可逆。',
    '6. 关系相似导致错配的内部机制仍为假设，观察到共享创作者和高分不足以完成PARIS内部因果分解；TF-IDF分歧也不是强语义证据。',
    '7. Source/Relation规则是公开常规一致性检查的小实现，不是复杂已发表方法的完整复现；PARIS是真实官方程序运行。没有以弱TF-IDF作唯一对手，也未验证强EA或强GraphRAG全家族。',
    '8. 全量原始KG为真实数据，但问答为自动诊断任务；原生重放使用局部固定投影与BM25适配器，不能当作真实自然语言公开Benchmark结果。',
    '9. Reader规范化C0把融合身份暴露给模型；该设计隔离污染传递，未测试LLM能否从完整源属性自行识别IMDb矛盾。仅6题小模型，不能外推强模型鲁棒性。',
    '10. 测试分数阈值只由valid选；保存test阈值扫描仅供描述，不用于选择新方法。测试Gold只在评分、确认错误、对照/Oracle、任务构造中使用，非Oracle选择已封存。',
    '11. 本轮没有生产规模延迟/吞吐对比。候选读取上限相同但不同策略实际调用量不同；PARIS对齐成本预先支付，历史候选全部可访问，不能把候选扩展收益归因于早融合。', '',
    '## 11. 六个科研问题的回答', '',
    '**Q1 实际对齐算法错误是否会系统性污染多跳检索？** 在本轮可核查子集成立：40个实际错配使87题正确桥丢失，80题产生可检索且进入原生Context的错桥，错误连接与正确连接等数量控制成立。全体任务中错误Context为80/2299=3.48%，不是所有真实GraphRAG查询的污染率。', '',
    '**Q2 哪类错误容易产生高相关虚假桥？** 相关作品/共享创作者最突出，40例中29例存在共享创作者；19个导演答案全部碰巧正确。日期属性更敏感，错实体可仍满足关系模板并具有较高对齐分数。暂不能对其他领域类型做频率排名。', '',
    '**Q3 置信度和来源一致性能否识别？** valid校准置信度过滤不充分，87题仍67个错误Context；可见IMDb冲突足以全部拦截，受限历史回填只恢复12题，**全来源唯一ID回查恢复87/87题**。完整测试参考不一致370条中，仅ID冲突规则覆盖42条；严格日期规则增加误警报。不能推广到无ID场景。', '',
    '**Q4 结构与语义证据不一致是否导致误判？** 有结构支持与身份标识矛盾共存的可复核例子；不能扩大为“语义强模型与结构模型矛盾已普遍证实”。下一步若研究，应先在无明显ID冲突样本上检验，而不是再包装现有IMDb规则。', '',
    '**Q5 是否足以支持新的可靠融合算法？** 足以支持“真实算法错误可损害证据有效性”的动机，**不足以支持新算法创新**。当前87题损害已被全来源ID回查修复，无早处理独占优势；受限历史回填的残余不构成缺口。未标识困难样本是否存在持续损害尚未验证。', '',
    '**Q6 现有方法有效解决是否停止？** **是，应终止在这批显式IMDb冲突上设计新可靠融合模型的假设**，并停止“早融合必优”的前提。若继续，应调整为评测/数据质量，或先给未被ID规则检测的实际错配建立独立真值和任务，再比较强现有方法。不能把未验证的无ID场景自动视作新算法缺口。', '',
    '**下一步的单一关键验证：** 从PARIS参考不一致且无可见IMDb矛盾的候选中，固定抽样、独立核实身份，再检验是否存在无法被已有对齐候选与强后检索恢复的真实问题。当前326个未被严格键规则拦截的参考不一致记录不自动算已确认错误，也不自动构成研究缺口。不要现在开展新模型或扩大量LLM调用。', '',
    '## 12. 复现命令与产物', '',
    '目录：`experiments/research_direction/real_alignment/`。完整公开数据、JAR、输入N-Triples、模型本地缓存、源码和所有结果已保存。下载源与内容哈希见`data/download.json`及协议，PARIS官方JAR来源见runtime。复制工程复现需遵守OpenEA/底层KG和PARIS的各自许可证；PARIS说明含非商业使用限制。', '',
    '```powershell',
    "$py = 'D:\\Anaconda3\\envs\\minirag\\python.exe'",
    '& $py experiments/research_direction/real_alignment/fetch_public_inputs.py # 已有文件时仅校验固定哈希',
    '& $py experiments/research_direction/real_alignment/run_experiment.py prepare',
    '& $py experiments/research_direction/real_alignment/run_paris.py',
    '& $py experiments/research_direction/real_alignment/run_experiment.py predict',
    '& $py experiments/research_direction/real_alignment/analyze_alignment.py seal',
    '& $py experiments/research_direction/real_alignment/analyze_alignment.py calibrate',
    '& $py experiments/research_direction/real_alignment/analyze_alignment.py audit',
    '& $py experiments/research_direction/real_alignment/retrieval_validation.py prepare_queries',
    '& $py experiments/research_direction/real_alignment/retrieval_validation.py select',
    '& $py experiments/research_direction/real_alignment/retrieval_validation.py evaluate',
    '& $py experiments/research_direction/real_alignment/verify_entities.py fetch # 可选联网；已有快照可直接adjudicate',
    '& $py experiments/research_direction/real_alignment/verify_entities.py adjudicate',
    '& $py experiments/research_direction/real_alignment/signal_audit.py',
    '& $py experiments/research_direction/real_alignment/native_replay.py',
    '& $py experiments/research_direction/real_alignment/local_reader.py prepare_reader',
    '& $py experiments/research_direction/real_alignment/local_reader.py infer # 本地模型；默认复用缓存',
    '& $py experiments/research_direction/real_alignment/local_reader.py evaluate',
    '& $py experiments/research_direction/real_alignment/run_paris.py --output paris_replay # 独立重复，不覆盖主预测',
    '& $py experiments/research_direction/real_alignment/check_reproduction.py',
    '& $py experiments/research_direction/real_alignment/build_report.py',
    '```', '',
    '原始预测结果若要保留历史快照，应复制runs后再重跑PARIS；源码/数据/预测各自哈希已记录。重抓实时WD不保证历史revision不变；已有raw可离线核查。', '',
    '- `runs/v1/protocol.json`：源哈希、固定查询/预算、保护文件指纹；`validation_checks.json`：自动校验。',
    '- `paris/{console.log,attempt_history.json,runtime.json,tsv/,log/}`：官方程序真实执行与初始Java兼容失败。',
    '- `{paris,tfidf}/{valid_predictions,test_predictions,*_seal,calibration,alignment_metrics,test_audit}.json`：预测、阈值与分开评分。',
    '- `public/queries.json`、`eval_only/query_truth.json`：任务与仅评分用真值分离。',
    '- `retrieval/{selections,selection_seal,metrics,evaluated_cases}.json`：所有候选、实际桥接源事实、排名、Context、方法预算。',
    '- `audit/{review_candidates,review_ledger,enriched_cases,signal_diagnostics,uncertain_matches,fetch_log,revision_fetch_log}.json`、`audit/raw/`与`raw_revision/`：40个核查案例、179个低置信度匹配和外部原始证据；raw_revision含info修订号。',
    '- `native/{cases,summary}.json`：87题原生MiniRAG路径和Context重放。',
    '- `reader/{requests,request_seal,cache,evaluated,summary,runtime}.json`：全部有限本地Reader输入、输出、真值评分与成本。', '',
    'MiniRAG核心与上一轮报告哈希均保持不变。没有调用远程LLM，没有人工注入边，没有把未标注实体当错配。']
    if (RUN/'reproduction_check.json').exists():
        repro=read(RUN/'reproduction_check.json')
        lines += ['', '### 独立重复与可复现性边界', '',
            '同配置独立重跑PARIS，最终全图匹配集合有209条对称差，分数也有变化；关闭shuffle仍不能保证官方多线程程序逐条确定性。没有强行宣布完全复现，也未挑选更好的一次替换主结果。两次原始输出分别保存在paris与paris_replay。', '',
            table(['运行','参考一致','参考不一致','未匹配','涉及错配的任务','Naive错误Context','符号错误答案'],[
                [r['run'],r['counts']['correct_alignment'],r['counts']['reference_disagreement'],r['counts']['unmatched'],r['counts']['wrong_match_queries'],r['counts']['false_context'],r['counts']['wrong_answer']] for r in repro['official_repeat_metrics']]), '',
            '重复运行的新增错误没有另做40例级别的外部核查，上表为参考评分敏感性；主报告40个外部核查和87题仍对应第一次封存预测。两次均观察到损害，不能由此估计跨运行方差或一般错误率。', '',
            '对固定封存预测，重新执行select/evaluate/native后，选择JSON、指标JSON及原生摘要SHA-256逐字节一致；训练/验证/测试源实体互斥性检查通过。详见`runs/v1/reproduction_check.json`。']
    # Use the saved current labels for the structural conflict example; avoid a
    # stale guessed film title in descriptive prose.
    example=next((r for r in ledger if r['left'].endswith('/E832936')),None)
    if example:
        lines=[s.replace('参考Sands of Dee','参考'+example['external']['reference']['label']).replace('为The Lady of the Dugout','为'+example['external']['predicted']['label']) for s in lines]
    target=BASE.parent/'REAL_ALIGNMENT_ERROR_GRAPHRAG_VALIDATION.md'
    target.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Wrote',target);print(json.dumps(validation,indent=2))

if __name__=='__main__':main()
