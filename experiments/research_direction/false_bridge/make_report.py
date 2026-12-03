"""Compile only executed v2 results; no model calls."""
from run_validation import RUN, BASE, ROOT, read, write, sha


def percent(x):return f'{100*x:.2f}%'


def table(headers, rows):
    return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+'\n'.join('| '+' | '.join(str(x) for x in row)+' |' for row in rows)+'\n'


def main():
    reports={t:read(RUN/t/'metrics.json') for t in ['synthetic','real']}
    supplements={t:read(RUN/t/'supplement_metrics.json') for t in reports}
    reader=read(RUN/'bounded_reader_v2/evaluation.json')
    runt=read(RUN/'bounded_reader_v2/runtime.json')
    audit=read(RUN/'real/data_audit.json')
    get=lambda t,m:next(x for x in reports[t] if x['condition']=='Noisy' and x['rate']==1 and x['method']==m)
    s=get('synthetic','A_original');r=get('real','A_original')
    report='''# 错误实体合并与虚假跨源桥接：第一次因果动机验证

## Material Passport

日期：2026-10-18；状态：EXECUTED_SMALL_CONTROLLED_DIAGNOSTIC。主结果版本为 `false_bridge/runs/v2/`。执行了源码函数级MiniRAG检索、两个数据轨、错误干预、强重排、重新检索、有效合并数对照、逐路径反事实核验，以及6题有限配对回答实验。原始MiniRAG、LiHua原始数据与原索引未修改；受保护文件运行前后hash一致。

**结论：H1在两条受控轨上成立；H2的候选—上下文传播成立，回答级危害在6题合成pilot中被观察到；H3的“已有过滤仍有残余”成立于已测方法，但“因此融合前具有独立优势”没有得到支持。当前不支持立即设计新可靠融合模型，仍选择D，继续补齐真实身份判别信息和自然错误审计。**

这里的“真实执行案例”指由代码实际运行得到的记录，不意味着合成案例是真实世界事件。真实数据轨来自DBpedia/Wikidata原始发行片段，但错配与问答仍为人工干预/构造。全文不将受控效应解释为自然错误发生率。

## 1. 数据取得、构造和真值边界

### 1.1 真实来源轨：确实取得的数据，而非假称下载成功

核查[OpenEA作者仓库](https://github.com/nju-websoft/OpenEA)及Figshare API，确认官方发行是OpenEA dataset v2.0，压缩包248,800,649字节，下载地址为[官方文件34234391](https://ndownloader.figshare.com/files/34234391)。采用HTTP Range只获取需要的成员。服务器经历500、SSL EOF和超时；没有把不完整下载当完整benchmark。

最终成功取得D_W_15K_V1中的：DBpedia `attr_triples_1`、Wikidata `rel_triples_2`、721_5fold/1的train/valid/test_links。三份链接合并有15,000个互不重复的一对一对应；DBpedia属性52,134条，Wikidata关系42,746条。DBpedia关系文件及Wikidata属性文件没有完整取得，因此本实验明确使用**DBpedia属性子图＋Wikidata关系子图的部分来源轨**，不声称用完整双关系KG。

从DBpedia IMDb ID属性和Wikidata P57关系，找到507个可形成“属性定位实体→该实体的导演”查询的候选。固定seed=61018，选24个查询及24个不同导演的干扰电影。选择条件是每个选定实体仅有一个IMDb ID、一个P57导演；所选24个锚点互异，48个导演互异。没有按检索或问答成败挑选。

第一跳是原属性的逆向视图：`IMDb literal <-imdbId- DBpedia实体`，第二跳是`Wikidata实体 -P57-> 导演`；中间由官方实体对应连接。逆向视图保留 `original_triple` 和 `inverse_view`，没有篡改原属性。共72条原始来源事实，另有48条**合成的断开自环控制事实**；192个来源局部节点、24条基础正确链接、24道构造查询。控制事实不参加目标P57路径。每条真实事实均逐字核查属于下载快照；身份有效性以官方benchmark链接为准，未对历史事实作实时外部真值审计。

这是**真实多源片段上的人工错误压力测试**。DBpedia与Wikidata可能共享上游内容，不满足统计独立来源假设；也没有抽样自然对齐器的错误。不能将结果称为现成自然多源GraphRAG benchmark上的SOTA。

原始文件hash、候选数和限制见 `false_bridge/runs/v2/real/data_audit.json`；输入及每条原始断言见同目录 `input.json`。下载程序仅访问公开数据，不上传本地文件。

### 1.2 合成真值轨

24个互相断开的组织诊断单元，每个包含：来源A的人物→组织，来源B正确组织→城市，来源B另一个同名组织→另一个城市。基础身份链接正确；错误只在**额外把来源A组织并入来源B的同名不同实体**时引入，三条原始事实始终不改且均真。正确路径仍然存在，因此可以检查新增假路径是否挤占证据，而不是把效果归因于删掉真事实。

16个单元有公开、正确、单值且全局有效的registration_id，可由不一致值排除误并；8个没有此键，除隐藏评估身份外没有足以判别同名实体的公开键。缺键不能当作矛盾。这种配比是人为构造，不能用于估计现实中键缺失率。每个单元另含断开干扰组件。总计192节点、120事实、24基础链接、24查询，全部真值按构造可复核。

第一版v1使用了带角色含义的局部ID和不平衡城市名称。复核发现后保留v1记录但排除其结论，重新运行v2：局部实体/事实ID为随机无角色编码，正确与干扰城市名称长度匹配、North/South分配平衡。最终报告只使用v2。此修订发生在看到v1结果之后，因此整项工作是探索性诊断，而非独立预注册证实。

### 1.3 Gold隔离

`input.json`保存公开源局部节点、事实和候选链接；干预构造器知道注入位置，但A–E仅接收图、候选链接及公开属性，不接收“此链接错误”的标签。BGE仅接收问题及两条源事实。判别函数 `visible_reject` 只读类型、别名和公开键，不读答案、gold对应或注入标记。

Gold位于 `runs/v2/eval_only/`。`select`路径不读取它；选块及输入hash先写入 `selection_seal.json`，之后独立 `evaluate` 才加载Gold。F显式读取构造真值修复，完全不参与A–E决策。基础正确图由真值构造是Clean干预控制，并不是声称非Oracle方法自行找到了这些正确对应；本实验测试的是已给定正确骨架受到额外误并后的风险，不是从零端到端EA竞赛。

## 2. 条件、预算与“Original GraphRAG”的准确含义

### 2.1 四个条件

每轨24个潜在目标错误，注入分数r∈{0,25%,50%,100%}，对应k∈{0,6,12,24}条额外误并；种子17/29/43决定注入子集及图插入顺序。**r不是全体候选链接中的错误率**：总提议24+k条，真正错误比例依次为0%、20%、33.33%、50%。这是高暴露、小规模机制压力，不是低噪声自然部署估计。

- Clean：24条正确基础链接，所有原始事实保留。
- Noisy：在Clean上增加k条错误链接，不删除正确链接/事实；每条错误链接使一个不同身份类被并入目标组织/电影类。
- Correct-Merge：主网格按数量重新应用正确链接，验证幂等性。为避免把幂等操作数冒充有效合并数，另做**有效合并数匹配补充**：所有条件共同加入24个带相同属性、已知同身份的孤立重复记录；正确合并k对，实际减少k个身份类，和错误合并/NonBridge的有效减少量一致。288次题运行/轨结果逐项等于Clean。该补充只匹配有效数量，孤立重复记录与错误桥接端点不度匹配，不能隔离所有图结构差异。
- Non-bridge Noise：增加k条位于断开控制组件的错误链接，实际减少k个身份类，但不制造目标关系模板的跨源路径。它验证位置有关，不证明所有非桥接噪声无害。

每轨为24独特查询×3种子×4比例×4条件=1,152次离线运行；两轨2,304次。三种子不是独立新数据，不能把72个题×种子记录当作72个自然问题。

### 2.2 原生检索及有意固定的适配

通过AST提取、执行当前MiniRAG原生函数：`get_neighbors_within_k_hops`、`cal_path_score_list`、`edge_vote_path`、`path2chunk`、`scorednode2chunk`、`kwd2chunk`和完整`_build_mini_query_context`。原源码未修改；保留其2跳、路径投票、来源选块和既有顺序行为。每条源事实作为一个chunk，节点描述只保留名称；关系和来源随图融合聚合。

为隔离合并影响，**锚点已固定为问题明确指向的源局部实体/属性值**，模拟完美锚点连接；向量接口用同一确定性BM25适配器，未运行原BGE-M3 embedding或LLM关键词抽取。它是“原生MiniRAG检索/上下文函数＋固定接口”的组件实验，**不是完整原配置MiniRAG端到端复现**。不能推广至所有GraphRAG算法或自然实体链接噪声。

原生top_k=4，最终Sources最多2个chunk；节点上下文上限512 token，审计所有实际原生context均小于共同2048-token上限。A–F最终源事实最多2条，同一token上限，不填充凑长。C可对两个原生可达、关系模板相容的完整路径排序，比只过滤已选2块有更充分候选权限；D允许用源局部记录解开可见错误链接并重新运行原生检索，因此没有故意弱化后置修复。

假路径统计仅覆盖指定的**有向两关系模板**，不是所有无向游走；另核对每条假路径确实出现在原生无向2跳候选。没有3/4跳、hub大图或社区摘要实验，不能声称多跳放大定律已被证明。

### 2.3 A–F方法与信息权限

|方法|实际执行的处理|权限和边界|
|---|---|---|
|A Naive＋Original|硬合并全部提议，执行上述原生函数|固定锚点和BM25适配，非完整原embedding系统|
|B 来源局部一致性下限|保留局部记录，按类型/归一化别名检查已选路径，删除不一致第二跳，不补取|仅是简单来源一致性baseline，不代表所有provenance-aware方法；编码ID没有可比名称时会过度删证据|
|C 强重排|本地BAAI/bge-reranker-v2-m3对问题—完整源路径评分，再同预算打包|官方公开交叉编码器；没有训练、答案提示或Gold特征；相关性评分不保证身份同一性|
|D 验证＋重新检索|按公开单值键矛盾排除风险链接；保留源局部记录，在查询时解开链接、重新检索补齐|与E使用同一判别器，缺键不拒配；允许查询时恢复身份，避免只删除不补证据的弱对照|
|E 可靠融合基线|构图前用同一类型/功能键一致性规则拒绝错误对应，再执行原生检索|传统可实现的约束一致性基线，不是新方法，也不是PARIS/OKELE复现；未运行它们不能声称已比较全部可靠融合算法|
|F Oracle|使用真实错误标注去掉注入链接后重检索|只作固定检索配置下的上界，等于Clean；不将它的诊断信息交给A–E|

E使用的是在有效、单值身份键假设下的经典一致性排错，参见[W3C OWL 2的功能属性、相等与键语义](https://www.w3.org/TR/owl2-primer/)。本实验只是小型确定规则实现，没有运行OWL推理器；多值、错误键或时变键下不能直接套用。强重排模型与用途由[作者模型卡](https://huggingface.co/BAAI/bge-reranker-v2-m3)核查，模型权重hash保存在结果中。

主结果后追加了不调用新模型的更强组合对照，明确标为adaptive supplement：D0只用同一键检查删除context；D2用键检查＋完整候选补取＋BGE；E2先作相同键融合处理再用相同BGE。这样既分离补取收益，也避免把C与D分别失败说成二者组合也失败。

## 3. 错误合并→假路径的逐条因果追踪

对每条目标误并，保留：源局部端点、原始断言、规范化后路径、benchmark/构造身份类、原生枚举路径、A–F选择结果。固定其他所有链接，只撤销该误并，重新枚举路径。两轨各24条，共48条核查均满足：

1. 原来存在的正确两事实证明保持不变；
2. 恰好新增一条目标两跳跨源路径；
3. 两条边自身均为原始真/快照成员事实，但其连接点属于不同真值身份类，因此**该组合不构成合法证明**；
4. 新路径确实被MiniRAG原生2跳函数枚举；
5. 只撤销该误并时，新路径消失，正确证明仍在。

该检验不通过“KG中缺少某结论”来判假；错误发生在实体同一性这个可核查的连接前提。真实轨导演也特意互异以避免错误桥接偶然落到同一答案，但这属于压力构造，不能推成现实分布。

完整逐条账本：`synthetic/causal_counterfactuals.json`和`real/causal_counterfactuals.json`；每条件每种子的链接清单在`interventions.json`。原生假路径数量在两轨、所有暴露的错误上均为1/错误，完整真证明在候选池的Recall均为100%。

## 4. 比例与预算挤占结果

评价定义：事实Recall为被选正确证明事实数/2；完整支持率为两条合法事实都进入context；错误context率为两条假组合事实均进入context。仅出现一条真实边不算采用假路径。每轨每比例为24题×3种子=72条运行记录。所有Noisy图中正确证明一直可检索，因此下表下降发生在排序/选块预算阶段。

'''
    rows=[]
    for t,label in [('synthetic','合成真值'),('real','真实片段＋注入')]:
        for x in reports[t]:
            if x['condition']=='Noisy' and x['method']=='A_original':
                k=round(24*x['rate'])
                rows.append([label,percent(x['rate']),k,percent(k/(24+k)),
                             f'{k}/{24+k}',percent(x['recall']),percent(x['complete']),percent(x['false_context'])])
    report+=table(['轨道','eligible注入分数','错误链接k','实际错误链接率','假路径/总目标路径','Context事实Recall','完整支持率','错误Context率'],rows)
    report+='''
在A原生选择下，Clean、主网格CorrectMerge、有效数量匹配CorrectMerge补充、NonBridge均保持100%完整支持、0%目标假路径context。数量控制通过，但它们不是degree/语义位置完全匹配控制，因此只能支持“这些桥接位置的误并有因果作用”，不能支持一般化的错误位置风险模型。

合成最大噪声下三个种子的正确完整context为11/24、13/24、11/24；表中48.61%是三者平均。顺序敏感性仍存在，不能把所有下降都解释为普遍稳定的排序机制。

## 5. 修复策略结果与公平性

### 5.1 主对照：最大注入条件

'''
    rows=[]
    for t,label in [('synthetic','合成'),('real','真实片段')]:
        for m in ['A_original','B_source_labels','C_bge_rerank','D_validate_refill','E_key_fusion','F_oracle']:
            x=get(t,m)
            rows.append([label,m,percent(x['recall']),percent(x['complete']),percent(x['false_context']),f"{x['context_tokens']:.1f}"])
    report+=table(['轨道','方法','Context事实Recall','完整支持率','错误Context率','平均Sources token'],rows)
    report+='''
B在真实轨中将正确第二跳也过滤掉：DBpedia发行ID与Wikidata QID没有可比名称，完整率0%，虽然污染率也为0%。这是过度过滤，不能算可靠性提升。D/E在真实轨没有可比较的Wikidata IMDb键，因此不能拒绝任何目标错误；失败反映输入信息不足，不能证明早融合或键检查原理无效。

E在合成轨拒绝16/24个错误链接、不拒绝24个正确基础链接；接受的链接Precision=24/(24+8)=75%，正确链接Recall=100%。真实轨E拒绝0/24个目标错误，Precision=24/48=50%，Recall=100%。这里是既有提议集合的接受质量，不是从零EA的Hits@1；不存在排名任务，不编造Hits@1。可见键覆盖率合成16/24、真实0/24。Oracle接受Precision/Recall为100%。

### 5.2 修复成功率与更强组合

修复成功定义为：原A缺少完整正确证明，方法恢复完整证明；同时记录原本成功后来退化的题×种子，避免只报修复数。

'''
    rows=[]
    for t,label in [('synthetic','合成'),('real','真实片段')]:
        ver=read(RUN/t/'verification.json')
        for x in ver['contrasts'][:2]:
            rows.append([label,x['right'],f"{x['repaired']}/{x['originally_incomplete']}",percent(x['repair_rate']),x['newly_broken']])
        for x in supplements[t]:
            if x['method']!='E2_early_plus_bge':
                rows.append([label,x['method'],f"{x['repaired']}/{x['originally_incomplete']}",percent(x['repair_rate']),x['newly_broken']])
    report+=table(['轨道','相对A的方法','恢复/原不完整','恢复率','新增退化'],rows)
    rows=[]
    for t,label in [('synthetic','合成'),('real','真实片段')]:
        for x in supplements[t]:
            rows.append([label,x['method'],percent(x['complete']),percent(x['false_context'])])
    report+='\n'+table(['轨道','补充方法','完整支持率','错误Context率'],rows)
    report+='''
**关键负结果：D与E的最终选块在每轨全部1,152次运行中完全相同；D2与E2也在每轨72次最大噪声运行中逐项相同。** 当源局部记录可保留、查询时允许恢复身份、使用相同判别器和重排器时，本实验没有找到早处理的独立准确性优势。残余无法区分的实体同样难倒早处理；“后处理仍有错”不推出“前处理能解决”。

合成D2虽恢复32/37个原失败，也破坏4个原成功；完整率87.50%仍非完美。真实D2/强重排有23个恢复、14个退化，净增12.50个百分点；不能用恢复率58.97%掩盖退化。

## 6. 有限多跳回答实验：仅合成轨

### 6.1 执行和进入条件

先完成离线诊断、重复观察到context污染，之后按v2协议预先固定的S00–S05、seed17、最大噪声，选择Clean-A、Noisy-A、Noisy-D三种上下文。不给Reader Gold，源事实来源和registration_id对所有组同样可见；同一系统提示、温度0、输出格式、输出上限。编号0/1只是可见事实引用编号，不是正确性标记。相同上下文字节缓存复用。

先运行本地Qwen3-0.6B；6题干净控制格式和推理表现不足，不能用于融合因果结论。其原始11次唯一生成保存在 `reader/`，没有把不适用的零分包装成算法危害。之后采用项目配置的模型别名`agnes-2.5-flash`作有限pilot；这是实际API模型标识，未认证其底层供应商或模型族。

第一次160-token上限被模型内部推理耗尽，出现空/截断输出，且一次网络中断；旧记录保存在 `bounded_reader/` 并排除效应判断。对同样6题统一改为1024上限，保留所有已成功输出，网络中断只补缺失请求。最终11次唯一API调用覆盖18个逻辑配对请求，全部finish_reason=stop。此上限修正和新增Reader是探索性适配，不是预注册独立测试；没有按答对/答错换题。

### 6.2 实际结果

答案按冻结名称标准化EM评价；证据支持要求答案正确且context含两条合法证明；引用支持还要求引用覆盖这两条。null是拒答，原任务有已知答案，计答案不正确，但与错误实体答案分别报告。

'''
    report+=table(['组','n','Answer EM','证据支持率','引用支持率'],[[x['condition']+' / '+x['method'],x['n'],percent(x['correct']),percent(x['supported']),percent(x['citation_supported'])] for x in reader['summary']])
    report+='''
Clean在固定Reader上可解6/6。Noisy-A只有S05正确；S00/S01/S03/S04拒答，S02输出Cedar South并引用两条假组合事实。故不能说“5/6都被错误知识误导成错误事实”：实际是**4/6拒答、1/6错误实体答案、1/6正确**。在5个已污染context中，只有1个出现可见错误答案采纳（20%）；另外4个体现Reader对冲突的部分抵抗。

D修复可见键冲突后达到5/6，缺键S02仍错。D与E上下文字节的源事实相同，因此不为E重复调用Reader；在确定性缓存接口下其结果相同，不将复用当独立实验。没有对真实片段运行Reader，真实轨QA正确率记NA。没有推断隐藏思维链，也没有以语言流畅度替代证据支持。

6题不能支撑总体效应大小或显著性，不能推断其他Reader、低噪声自然数据或所有GraphRAG上的回答可靠性。

## 7. 实际执行案例

以下固定列出前6个合成问题，并加3个真实来源片段，不根据成功与否筛选。完整事实ID、合并端点及反事实在账本中可逐条重放；表中A/C/D为seed17最大噪声选择。

'''
    ci=read(RUN/'synthetic/input.json');cg=read(RUN/'eval_only/synthetic_gold.json')
    cases=read(RUN/'synthetic/causal_cases.json')
    fm={f['id']:f for f in ci['facts']}
    rows=[]
    for case in cases[:6]:
        qid=case['qid'];g=cg[qid]
        ans=ci['nodes'][g['answer']]['label']
        p=next(p for p in case['candidates'] if not p['valid_join'])
        bad=ci['nodes'][p['endpoint']]['label']
        status=[]
        for m in ['A_original','C_bge_rerank','D_validate_refill']:
            good=any(set(proof)<=set(case['methods'][m]['selected']) for proof in g['proofs'])
            status.append('正确链' if good else '假链')
        rows.append([qid,ans,bad,*status,'、'.join(p['facts'])])
    report+=table(['案例','正确城市','误并接入的城市','A','C','D','假路径事实ID'],rows)
    report+='''
- S00：Aster两组织名称相同，但公开注册号R000/Z000不同；错误合并把Aster Chen的directs接到了另一组织的based_in。A和BGE都选假链；D/E排除键冲突后恢复。API Reader在假链上拒答，修复后答Aster North。
- S01：Birch South为真、Birch North来自另一个同名组织；A选假链，BGE此次成功，D/E也成功。说明强重排能修复一部分案例，不能被描述成一概无效。
- S02：Cedar同名实体缺少可比注册号；A、D/E选假链，BGE本次选对。API Reader在A/D假链上下文回答Cedar South。**这不是早融合的胜例**，早融合也缺判别信息。
- S03：Dahlia注册号冲突可见；A/C失败而D/E成功，Reader从拒答变为正确。支持明确约束有用，不能区分约束该放前还是后。
- S04：Elm再次出现A错误但C、D/E成功，避免只展示强重排失败。
- S05：Fern虽然图中有假桥接，A/C/D/E最终都保留正确链，Reader仍正确；这是“错误存在不必然进入context或污染答案”的实际负例。

真实来源片段的前三例（只表示benchmark身份下的非法组合，不是外部实时事实认证）：

'''
    ri=read(RUN/'real/input.json');rg=read(RUN/'eval_only/real_gold.json')
    rc=read(RUN/'real/causal_counterfactuals.json')
    rows=[]
    for case in rc[:3]:
        a,b=case['source_facts'];dbp=case['removed_merge'][0]
        rows.append([case['qid'],a['original_triple'][2],dbp.rsplit('/',1)[-1],dict(ri['base_links'])[dbp].rsplit('/',1)[-1],case['removed_merge'][1].rsplit('/',1)[-1],b['o'].rsplit('/',1)[-1],rg[case['qid']]['answer'].rsplit('/',1)[-1]])
    report+=table(['案例','DBpedia IMDb ID','DBpedia ID','正确对应WD','错误并入WD','假链导演','正确导演'],rows)
    report+='''
例如R00：DBpedia `E746599 imdbId 0045897` 和Wikidata `Q511332 P57 Q52997` 均是下载快照中的原始行；E746599的官方对应却是Q512247，导演为Q7374。错误合并E746599/Q511332才使上述两行组成可达两跳链。仅撤销这一链接，该假链消失；原正确链仍在。R01/R02同样通过单链接撤销检验。

## 8. 计算、token及核验

'''
    bges=[read(RUN/t/'bge_scores.json') for t in ['synthetic','real']]
    usages=runt['remote_usage']
    report+=f'''- 最终v2 BGE：两轨各48个唯一问题—路径对，合计96；CPU前向计时分别{bges[0]['seconds']:.2f}s、{bges[1]['seconds']:.2f}s（不含模型加载），max_length=512。后续所有种子/噪声组复用这些分数，D2/E2没有新增模型调用。
- 主网格每查询原生A检索均值：合成{get('synthetic','A_original')['seconds']*1000:.2f}ms，真实片段{get('real','A_original')['seconds']*1000:.2f}ms；D分别{get('synthetic','D_validate_refill')['seconds']*1000:.2f}/{get('real','D_validate_refill')['seconds']*1000:.2f}ms。其计时起点范围不同：A包含图/候选构建，D/E包含各自验证和重检索，不能据此宣称D比A更快或精确估计全系统增量延迟。
- BGE摊分到两个候选的前向成本约{get('synthetic','C_bge_rerank')['seconds']:.3f}s / {get('real','C_bge_rerank')['seconds']:.3f}s；仅是本机CPU、短文本、缓存前向成本，不是在线SLA。
- 有效API pilot：11次唯一调用，18个逻辑请求，供应端报告输入{sum(u['prompt_tokens'] for u in usages):,}、输出{sum(u['completion_tokens'] for u in usages):,} token（输出含内部推理），合计{sum(u['total_tokens'] for u in usages):,}。前次失效pilot另有10次成功输出、输入4,246、输出1,169；两次已知成功调用合计21次、11,245 token。网络失败是否产生供应端计费未知，货币费用记NA，不猜测价格。
- 本地Qwen pilot：11次唯一生成，输入2,643、输出641 token，约156.79s，无远端费用。v1泄露角色ID的开发运行另存，不算最终有效实验。上述成本均如实披露，未把探索失败调用当成零成本。
- 独立校验：48个单链接反事实均通过；24个原生重放样本的候选及选块顺序精确一致；2,304份主运行D/E选块一致；144份最大噪声补充D2/E2一致；576份有效CorrectMerge控制与Clean选块精确相同；所有原生context小于2048-token cap；源码/原索引hash未改变。

结果文件：每轨`metrics.json`、`selections.json`、`selection_seal.json`、`interventions.json`、`causal_counterfactuals.json`、`effective_correct_merge_control.json`、`verification.json`；更强补充在`supplement_*.json`；有效Reader在`bounded_reader_v2/`。

### 8.1 统计解释

按问题聚类、先对三个种子取均值后作3,000次配对bootstrap，合成D相对A完整支持率差为+31.94个百分点，描述性95%区间[+18.06,+47.22]；C相对A仅+1.39个百分点，区间[-20.83,+25.00]。真实轨C相对A+12.50个百分点，区间[-11.11,+34.72]。D对E差为0且全部配对上下文相同；零区间反映这些记录相同，不是对所有未来数据的等价性证明。

这些区间只描述24个设计/筛选单元的变异，没有自然随机样本总体可供推断；不作p值显著性和低噪声部署效应宣称。所有比例/方法结果保留，不挑最佳seed。

统计谬误检查（11项）：分轨/键可见性分层检查，未将总体推广到个体或真实总体；显式披露实体/电影筛选、构造和Reader可解性边界；未按下游结果控制或删样本；不把相关重排分数当真值或因果；不把题×种子当独立样本；不以不显著接受无效假设；不挑方法/seed报告；不把前后模型或输出上限变化当受控效果；不以小样本极端比例估计自然发生率；区分网络/格式失效与知识污染。所有检查均为同一执行者的程序和分析核对，不冒称独立人工审稿或校准认证。

## 9. 限制与研究判断：逐项回答Q1–Q6

**Q1：是否真的形成可检索的虚假桥接？** 是，在两条受控轨中各24/24条目标误并都产生可由原生2跳检索枚举的新假路径，单链接撤销可逐条归因。真实轨身份依据是OpenEA金标，事实依据是快照成员，不是当前世界全真认证。

**Q2：是否系统影响正确证据？** 在本实验的2事实预算下，是：正确候选Recall始终100%，而A完整context由100%降至合成48.61%、真实片段45.83%，随注入量下降；非桥接和正确合并数量控制不降。说明新增假桥接能造成选择竞争。它未证明真实大图中平均同幅下降，亦未证明高跳数放大。回答pilot中4次拒答也说明Reader能消除部分错误采纳，不能只报答案准确率下降。

**Q3：强检索后过滤能否基本修复？** 单独BGE没有基本消除：最大噪声下假context约50%/41.67%；加入键验证、重新取候选和BGE后，合成降至12.50%，但仍有新退化。真实轨缺少源B可比键，组合仍为41.67%。这不是对所有NLI/LLM验证器、INSES、PAGE或真实provenance算法的上界判断，尚未测试这些方法；不能把缺信息的失败当作强验证器必然失败。

**Q4：融合前有独立优势吗？** 本轮没有。D=E、D2=E2逐项相同，缺键时也同样无能为力。允许查询时访问源局部记录、重解身份并补取候选后，本实验没有出现“只有融合前可恢复”的残差。融合前可能跨查询摊销成本，或在不可逆丢失来源的系统中有工程价值，但本轮未做工作负载/摊销实验，不能据此宣称科研独立优势。

**Q5：问题是否只存在人工样本？** 不只在完全合成结构出现：真实DBpedia属性＋Wikidata关系片段也重现了人工错配后的假路径和预算挤占。但**没有观察自然对齐错误**，也未在完整真实多源系统、自然QA上验证；所以只能回答“真实结构上的受控机制可复现”，不能回答“现实中系统性频发”。

**Q6：是否支持新可靠融合方法？** 支持继续研究具体的错误身份→证据污染现象，支持保留来源局部身份、经典约束和强重检索作为必要基线；**不支持立即开发新融合模型或声称融合阶段优势**。残余主要来自公开身份信息缺失，早/晚方法共享这一瓶颈；目前无法判断新算法能获得可辨识信号。

明确下一步：先补齐同一OpenEA子集的Wikidata属性/名称，或另一套具有可比身份属性的完整跨KG数据；运行已有EA方法产生真实预测错误，盲核错误与合法实体/时间/版本关系，再以相同强late/early判别器比较。优先验证“自然误配可检测信息＋误配频率/位置”而非增加模型复杂度。若强late继续与early等效，融合时机不作为主创新；若对真实错误仍缺身份信号，继续D而不硬转A。

## 10. 复现命令与交付范围

在仓库根目录，使用本次环境（PowerShell）：

```powershell
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/run_validation.py prepare
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/prepare_real_partial.py
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/run_validation.py select
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/run_validation.py evaluate
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/run_validation.py select --track real
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/run_validation.py evaluate --track real
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/supplement_repairs.py select
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/supplement_repairs.py evaluate
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/verify_results.py
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/bounded_reader.py evaluate
& 'D:\\Anaconda3\\envs\\minirag\\python.exe' experiments/research_direction/false_bridge/make_report.py
```

上述select复用已有BGE缓存；要从头重算，先另建run目录并保留当前run。首次取得数据可运行`fetch_openea.py`，网络失败时`fetch_relations_only.py`只尝试关系成员；本次真实轨实际只依赖已列明的五份文件。下载脚本不是完整获取成功的证明，成功文件及hash以data_audit为准。

有效回答已经缓存。`bounded_reader.py infer`会对缺失缓存产生真实API调用，不属于上述纯重评命令；恢复同run只补缺失。`local_reader.py infer`为本地小模型pilot。模型路径/权重hash、实际token usage与所有原始输出均保留，没有持久化密钥。运行日志中的计时可能有少量平台波动，验证对象是路径、选择、标签和配对结果，不要求wall time逐位相同。

本次已执行的是可复现的小型动机验证，不是新算法、完整真实benchmark评测或泛化结论。最终判断维持D：值得继续查证自然误配与信息条件，暂不支持立刻设计新的可靠融合模型。
'''
    target=ROOT/'experiments/research_direction/FALSE_BRIDGE_CAUSAL_VALIDATION.md'
    target.write_text(report,encoding='utf-8')
    write(RUN/'report_manifest.json',dict(report_sha256=sha(target),
        main_results_version='v2',tracks=['synthetic','real_partial'],
        files={str(p.relative_to(RUN)):sha(p) for p in RUN.rglob('*.json') if p.name!='report_manifest.json'}))
    print('Wrote',target,len(report),'characters')


if __name__=='__main__':main()
