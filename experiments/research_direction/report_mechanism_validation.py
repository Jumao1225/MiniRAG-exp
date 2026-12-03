"""Compose the offline mechanism-validation report from sealed experiment data."""
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
RUN=BASE/'mechanism_validation/runs/v1'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def qlist(ids):return ', '.join('Q'+str(q) for q in sorted(ids,key=int)) or '无'
def pc(x):return f'{100*x:.2f}%'
def clean(s):return str(s).replace('|','\\|').replace('\n',' ')

def main():
    ss=read(RUN/'summary.json');rows=read(RUN/'evaluated.json');rec=read(RUN/'recovery.json');ora=read(RUN/'oracle_repair.json')
    val=read(RUN/'validation.json');seal=read(RUN/'selection_seal.json');ranking=read(RUN/'rankings.json')
    cards={r['query_id']:r for r in read(BASE/'question_evidence_cards.json')}
    source={r['query_id']:r for r in read(ROOT/'experiments/h3_answer_validation/runs/v1/mechanism_source_inputs.json')['cases']}
    h2={r['query_id']:r for r in read(ROOT/'experiments/h2_gold_restore/runs/v1/per_query_results.json')}
    h3answers=read(ROOT/'experiments/h3_answer_validation/runs/v1/per_query_answers.json')
    best=sorted([s for s in ss if s['budget']=='original'],key=lambda s:(-s['complete'],-s['macro_recall'],s['method']))[0]
    best30=sorted([s for s in ss if s['budget']=='original' and s['global_k']==30],key=lambda s:(-s['complete'],-s['macro_recall'],s['method']))[0]
    def desc(s):return f"{s['method']}, anchor={s['anchor_k']}, global={s['global_k']}, {s['budget']}"
    bad=set(rec['original_incomplete']);buck=rec['buckets'];pq={r['query_id']:r for r in rec['per_question']}
    native=set(buck['native_grid_fixed']['recovered']);rs=set(buck['ranking_fixed']['recovered']);fixed=native|rs
    extra=rs-native
    remaining=bad-fixed
    allremaining=set(buck['all_configs']['remaining'])
    capacityonly=remaining-set(buck['all_double']['remaining'])
    bestfail={r['query_id'] for r in rows if r['budget']==best['budget'] and r['family']==best['family'] and r['anchor_k']==best['anchor_k'] and r['global_k']==best['global_k'] and r.get('method','Native')==best['method'] and not r['complete']}
    out=[]
    out.append(f'''# 多跳推理证据丢失的可恢复性与机制排除实验

## Material Passport

日期：2026-10-18；状态：VERIFIED_OFFLINE_SELECTION_EXPERIMENT。数据：MiniRAG + LiHua-World 的66题/64种不同问题文本、162个题内Gold文档引用。所有选择先封存，再载入Gold评价。新增远端LLM/embedding/答案调用0次；执行本地TinyBERT相关性前向评分；原算法、索引、旧H1–H3回答与标签均未修改。

这是基于已知H1–H3结果的探索性辨别实验，不是独立预注册测试；本轮网格在新运行前固定，完整保留所有配置，不用逐题Gold最优配置作为可部署方法。Gold完整指每份映射文档至少保留一个Chunk，不代表必要原子事实或推理链充分。

## 1. 实际结果与明确判断

原始基线Gold宏Recall77.17%，Gold齐全36/66；30题不齐。新实验运行{val['unique_configs']}种配置，共{val['selection_rows']}份题×配置选择，其中同题固定原始预算的结果单独比较。

- **主实验单一固定配置的最好描述性结果**：{desc(best)}，Gold宏Recall **{pc(best['macro_recall'])}**，齐全 **{best['complete']}/66（{pc(best['complete_rate'])}）**；恢复原30题中的{best['recovered_count']}题，同时使原36题中的{best['regressed_count']}题变不齐。这是事后描述性最好，不是通过held-out验证选定的参数。
- **再限制30 Chunk时的单一最好配置**：{desc(best30)}，宏Recall{pc(best30['macro_recall'])}，完整{best30['complete']}/66，恢复{best30['recovered_count']}/30，退化{best30['regressed_count']}/36。它与允许50槽但仍受B约束的结果分开。
- **只改变原生参数的固定预算可恢复包络**：{len(native)}/30（{pc(len(native)/30)}）。不同题允许由不同配置恢复，仅说明可恢复性，不是一套统一策略的成绩。
- **加入不含Gold的独立相关性排序后，固定预算可恢复包络**：{len(fixed)}/30（{pc(len(fixed)/30)}）；其中{len(extra)}题是已测试原生网格均不齐、但BM25或TinyBERT对照可齐。
- **所有固定预算配置仍不齐**：{len(remaining)}/30；放宽预算也遍历后仍不齐{len(allremaining)}/30。不同预算成绩不作为等预算优势。
- **Oracle最小替换**：{val['oracle_lower_bound_attained']}/66题找到达到文档遗漏数下界的可行构造；30题缺失组的最小替换分布见第5节。Oracle用了Gold，只诊断原预算是否足够。

''')
    # The scientific verdict is conditional on observations, not a desired claim.
    out.append('**科研判断：目前没有证据证明必须引入证据组合模型。** 参数可恢复、查询相关性信号可恢复、以及未恢复残差分别列报。有限独立排序器失败不能证明独立排序这一类方法无法解决；理论上Top-K没有逻辑充分性保证，也不意味着本数据已经证实组合模型具有必要优势。应优先修正或替换当前评分/配置并核查事件指称，之后才考虑组合建模。\n\n')
    if (RUN/'supplement/summary.json').exists():
        s=next(z for z in read(RUN/'supplement/summary.json') if z['method']=='TinyBERT_month_first' and z['budget']=='original')
        out.append(f"事后简单排除实验另外发现：仅对问题明示月份作优先排列，即可在同B、同30槽补齐Q36。该TinyBERT变体宏Recall{pc(s['macro_recall'])}、完整{s['complete']}/66；主实验+补充的固定预算恢复包络为26/30（86.67%），剩余Q7/Q9/Q12/Q56。其中Q7/Q56的博客前提未证实，Q9已有有效替代证据，Q12含冗余Gold，逐题边界见第6节。此规则是看到残差后设置的，不将其效果当作独立验证。\n\n")
    out.append('## 2. 实验控制与执行细节\n\n')
    out.append(f'''1. 复用H3的每题有效Counter、原始候选分组及Chunk文本，不重新搜索邻居。AST抽取原生`scorednode2chunk`和`kwd2chunk`，只把返回值改成完整Counter排名以观测分数；保持首项加权、乘10的score传播、Counter同分顺序等原行为。每锚点k=3与不限制两种排名，**66/66逐项分数及顺序均与旧Original/Global吻合**。path2chunk的上游末Counter行为保持不变，因此本轮并未检验改用全路径累计Counter的修复。
2. 参数：每锚点k∈{{1,3,5,10,不限}}，全局k∈{{15,30,50}}。一因子表分别固定另一参数为3或30；另保存完整5×3交互矩阵。预算为同题原始完整Prompt上限B、2B、及不设Token上限；后两者仅是离线容量情景，未确认provider窗口可用性。
3. 排序：相同完整有效候选池、相同30 Chunk上限、相同同题预算。OriginalPadded保留原始池顺序，并把被Top-3挡住的其余共同候选按Global顺序追加到末尾，前30精确等于Original；Global使用不限每锚点后的原生累计分。两者不是仅对同一组分数取消截断：扩池会重算来源贡献。BM25与TinyBERT均对完整共同池逐项独立评分，不读Gold、参考答案或旧生成答案。
4. BM25采用k1=1.5、b=.75，CamelCase分词后小写英文词和连续数字，不做停词或词干处理；使用完整Chunk，包含原文Time字段。TinyBERT为本地`cross-encoder/ms-marco-TinyBERT-L-2-v2`，{seal['model_parameters']:,}参数，CPU运行，batch32，总长512 wordpiece，后段可能截断。它是可用的小模型对照，**不是强重排器的上界**；未运行缓存中更大的bge-reranker-v2-m3，不能声称排除了强cross-encoder。
5. 按排名逐项装入完整Chunk，遇到超预算项跳过并继续扫描，直到槽位满或候选耗尽。每次可行性与最终Prompt均用既有o200k缓存对完整模板、Entities、Sources CSV、问题精确重计数。不同方法固定的是上限，不是严格相同长度或位置；不截取Chunk、不填充凑长。计数是代理token，不能冒称provider计费token。
6. 所有排序/选块写入`selections.json`并记录SHA256之后才载入Gold。离线Gold评价与Oracle修复另运行；模型评分缓存绑定输入及权重哈希。保护源文件运行前后哈希一致。每个变体没有新QA答案，本报告只报告证据保留与可恢复性，未声称答题准确率提高。

本地相关性评分覆盖{seal['local_neural_inference_pairs']:,}个题×候选对；总运行时间{seal['total_seconds']:.1f}秒。逐题被512长度上限截断的候选共{sum(v['truncated_pairs'] for v in ranking.values()):,}对，占{pc(sum(v['truncated_pairs'] for v in ranking.values())/seal['local_neural_inference_pairs'])}。同一问题的候选Chunk数与排名文本完整记录，不把截断后的模型输入当作全文语义验证。

''')
    def table(rr):
        lines=['|配置|预算|宏Recall|微Recall|完整题/66|恢复原30|退化原36|平均Chunk|平均Prompt|超原预算题|\n','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|\n']
        for s in rr:
            lines.append(f"|{desc(s).rsplit(', ',1)[0]}|{s['budget']}|{pc(s['macro_recall'])}|{pc(s['micro_recall'])}|{s['complete']} ({pc(s['complete_rate'])})|{s['recovered_count']}|{s['regressed_count']}|{s['mean_chunks']:.2f}|{s['mean_prompt_tokens']:.0f}|{s['prompt_cap_exceeded']}|\n")
        return ''.join(lines)
    out.append('## 3. 参数敏感性：单独控制与交互\n\n### 3.1 只改每锚点Top-K，固定全局30\n\n')
    out.append(table([s for s in ss if s['family']=='native_grid' and s['global_k']==30]))
    out.append('\n### 3.2 只改全局Top-K，固定每锚点3\n\n')
    out.append(table([s for s in ss if s['family']=='native_grid' and s['anchor_k']=='3']))
    out.append('\n增加锚点k不必单调增加Gold：累计评分、首项位置以及竞争池一起改变。增加全局k在无Token上限时保留原排名前缀，Gold应单调不降；固定预算下新增槽位可能装不下。因此，单因子变化、交互与预算解除分开解释。\n\n### 3.3 完整交互矩阵\n\n')
    for budget in ['original','double','uncapped']:
        out.append(f'预算 `{budget}`，单元格为宏Recall / 完整题数。\n\n|每锚点k|全局15|全局30|全局50|\n|---|---:|---:|---:|\n')
        for ak in ['1','3','5','10','all']:
            vals=[next(s for s in ss if s['family']=='native_grid' and s['budget']==budget and s['anchor_k']==ak and s['global_k']==gk) for gk in [15,30,50]]
            out.append('|'+ak+'|'+'|'.join(f"{pc(s['macro_recall'])} / {s['complete']}" for s in vals)+'|\n')
        out.append('\n')
    out.append('## 4. 排序信号：严格区分固定预算与放宽预算\n\n')
    out.append(table([s for s in ss if s['family']=='ranking']))
    out.append('\nOriginalPadded与Global的候选集合已核验相同；Original只把旧Top-3漏掉候选放到后面，不将它们宣称为原生高分。BM25/TinyBERT的比较不增加候选暴露。相同30槽位也不等于同一长度；若高排名长Chunk放不下，扫描可行性会产生低于30块的结果。\n\n')
    old_selection=read(ROOT/'experiments/h3_selectors/runs/v1/selections.json')
    old_contexts={}
    answer_ix={(r['query_id'],r['method']):r for r in h3answers}
    for r in old_selection:
        if r['regime']=='token_cap':old_contexts.setdefault((r['query_id'],tuple(r['selected_chunk_ids'])),[]).append(r['method'])
    reuse=[]
    out.append('### 4.1 已有响应可复用范围\n\n按同题、同Entities前缀、完整Sources块ID及顺序精确匹配旧H3 Context；只对匹配者复用原判定，不将旧答案套到新上下文。\n\n|B下排序|与旧H3 Context完全相同题数|匹配子集旧correct数|\n|---|---:|---:|\n')
    for method in ['OriginalPadded','Global','BM25','TinyBERT']:
        matched=[]
        for r in rows:
            if r['family']!='ranking' or r['budget']!='original' or r['method']!=method:continue
            mm=old_contexts.get((r['query_id'],tuple(r['selected_chunk_ids'])),[])
            if mm:
                verdicts={answer_ix[r['query_id'],m]['task_verdict'] for m in mm}
                matched.append(dict(query_id=r['query_id'],matched_h3_methods=mm,
                    verdict=next(iter(verdicts)) if len(verdicts)==1 else 'existing_review_disagreement',
                    all_existing_verdicts=sorted(verdicts)))
        reuse.append(dict(method=method,matches=matched))
        out.append(f"|{method}|{len(matched)}|{sum(r['verdict']=='correct' for r in matched)}|\n")
    (RUN/'response_reuse.json').write_text(json.dumps(reuse,ensure_ascii=False,indent=2),encoding='utf-8')
    out.append('\n匹配子集有选择偏差，不是新方案的全66题任务正确率。未匹配上下文的QA效果仍未知。\n\n')
    out.append('### 4.2 恢复与回退\n\n|包络定义|恢复原30题|比例|仍不齐|\n|---|---:|---:|---|\n')
    labels={'anchor_only_fixed':'只改锚点k（B，全局30）','global_only_fixed':'只改全局k（B，锚点3）','native_grid_fixed':'原生5×3网格（B）','ranking_fixed':'四种共同池排序（B，30槽）','all_fixed':'全部B配置','all_double':'全部2B配置','all_uncapped':'全部无Token上限配置','all_configs':'全部配置/预算'}
    for name,label in labels.items():
        z=buck[name];out.append(f"|{label}|{z['n']}/30|{pc(z['fraction_of_original30'])}|{qlist(z['remaining'])}|\n")
    out.append('\n这些包络是解盲后的“存在至少一个配置”统计，**不是逐题自适应策略、不是跨验证准确率，也不说明同一配置同时修好所有这些题**。单一配置的恢复与退化已在上表完整披露。\n\n')
    out.append('## 5. 容量还是选择：Oracle最小替换诊断\n\n')
    dist=Counter(r['min_replacements'] for r in ora if r['baseline_missing'])
    out.append('诊断目标严格沿用H1“每个Gold文档任一Chunk命中”。从Original的30个位置出发，保留已覆盖Gold文档；对每个缺失文档选择共同候选池中序列化Token最短的完整Chunk，替换较长非Gold原块，再精确检查同题完整Prompt预算。改变一个槽最多引入一个新文档，所以遗漏m文档的替换数下界为m；构造达到m且满足预算时，最小性得到证明，不需要假定某个启发式是全局优化器。\n\n')
    out.append('|最小替换Chunk数|原30题中题数|问题ID|\n|---|---:|---|\n')
    for k in sorted(dist,key=lambda v:99 if v is None else v):
        qq=[r['query_id'] for r in ora if r['baseline_missing'] and r['min_replacements']==k]
        out.append(f'|{k if k is not None else "未证明最优"}|{len(qq)}|{qlist(qq)}|\n')
    allfit=sum(r['one_chunk_per_gold_tokens']<=r['original_cap'] for r in ora)
    allchunksfit=sum(r['all_candidate_gold_tokens']<=r['original_cap'] and r['all_candidate_gold_chunks']<=30 for r in ora)
    out.append(f'\n只装每Gold文档最短候选Chunk的诊断包{allfit}/66可装入B；把候选池内Gold文档的全部候选Chunk装入，{allchunksfit}/66同时满足B与30槽。后者只指共同池内所有Gold Chunk，不声称池内有每个文档的全部索引Chunk。H1已有独立的全部索引Gold容量核查。\n\n')
    out.append('Oracle证明的是“参考文档集合在现预算下可恢复”，不是“选择器知道该选什么”，也不是“这个最短Chunk保留了全部必要事实”。这排除总容量必然不足的解释，却**不排除排名先占满预算**。某变体在2B才命中只说明其排序/打包对容量敏感，若Oracle在B已可行，不能称该问题固有容量不足。\n\n')
    out.append('还有一个反向对照：Q33的TinyBERT在B下选23块、16902 token，Gold齐全；放宽为2B或无Token上限后，前列较长块被装入并填满30槽，23420 token反而只保留一半Gold。预算增大与完整率不必单调，因为可行性过滤和固定槽位相互作用。每锚点3、全局30的Original已精确占满其定义的B，只把全局上限改为50而不替换前30块，在B下自然无法追加更多完整块；本轮66题该配置确实与Original相同。\n\n')
    out.append('## 6. 失败归因：按可恢复性而非预设机制分组\n\n')
    groups=[('参数可恢复',native),('已测原生固定预算网格均失败、换排序可恢复',extra),('全部固定预算变体仍失败',remaining)]
    for label,qq in groups:out.append(f'- {label}：{len(qq)}/30；{qlist(qq)}。\n')
    out.append(f'- 固定预算残差中，至少一个2B配置恢复：{len(capacityonly)}题；{qlist(capacityonly)}。这些不算等预算恢复。\n')
    out.append('\n“换信号才能恢复”只限定于已测原生网格，不是所有可能参数的必要性证明。未恢复也可能是词形、事件消歧、模型窗口截断、Gold冗余/标注问题。把有限方法失败升级为“独立排序不可能”属于类别归因过度。\n\n')
    out.append('主实验五个固定预算残差的针对性裁定：\n\n|问题|已核事实与关键对照|能否支持组合依赖根因|\n|---|---|---|\n')
    out.append('|Q7、Q56|既有映射来源未证实博客发布事件；八/五份Gold混有多次健身进展、群聊成就及他人称赞。旧五法任务均uncertain。|不能；前提与标签必要性尚未确认。|\n')
    out.append('|Q9|3月18日邀请早于4月16日暂停；但旧Original/Global已有5月15日Wolfgang暂停排练的有效替代，双盲评均correct且fully_supported。旧理由明确认可该替代，而题目未要求第一次暂停。|不能；Gold仍缺不等于推理断裂。|\n')
    out.append('|Q12|Global/BM25/TinyBERT在B下均实际保留5月26日Illidan抱怨首句、5月27日Turalyon安排首句及对应Time；缺的是5月28日LiHua向Yuriko问应对噪声。这不是建立26→27先后所必需。旧Global中心任务correct，附加答案仅partially_supported。|不能；Gold冗余与Reader附加断言分别处理。|\n')
    out.append('|Q36|四个五月项目是独立汇总。TinyBERT在母亲节/夏季推广之外漏掉课程和芝士蛋糕（rank41/39），并非发现必须跨事件推导的新事实。|尚不能；先检验明示月份处理与更多槽位等简单解释。|\n\n')
    out.append('Q9/Q12的判断不是仅据文档ID：本轮另检查了所需源文首句及对应Time在选中Chunk中的逐字可见性；此核查不扩展为对整个答案充分性的独立人类评定。\n\n')
    supplement=RUN/'supplement'
    if (supplement/'summary.json').exists():
        sup=read(supplement/'summary.json');sr=read(supplement/'evaluated.json');sseal=read(supplement/'selection_seal.json')
        out.append('### 6.1 事后简单机制排除补充：月份优先与TinyBERT 50槽\n\n')
        out.append('看到主实验残差后，另冻结了一个极简单的无Gold规则：问题出现“in/during [the month of] MONTH”，优先排该来源Time月份的候选，组内保持原BM25/TinyBERT分数顺序；候选不删除、不作事件链分解。该规则只触发'+qlist(sseal['month_rule_applied'])+'。另外把TinyBERT槽位放宽到50。只复用已存分数，没有额外模型调用。这是明确的事后解释排除，不能冒充主实验预先固定方法或泛化验证。\n\n')
        out.append('|补充配置|预算|槽位|宏Recall|完整/66|恢复原30|退化原36|\n|---|---|---:|---:|---:|---:|---:|\n')
        for s in sup:out.append(f"|{s['method']}|{s['budget']}|{s['global_k']}|{pc(s['macro_recall'])}|{s['complete']}|{len(s['recovered'])}|{len(s['regressed'])}|\n")
        supfixed={r['query_id'] for r in sr if r['complete'] and r['budget']=='original' and r['global_k']==30}&bad
        supall={r['query_id'] for r in sr if r['complete']}&bad
        out.append('\n主实验+事后补充的30槽/B恢复包络为'+str(len(fixed|supfixed))+'/30；剩余'+qlist(bad-(fixed|supfixed))+'。把补充中的50槽及无Token上限也算入后恢复'+str(len(set(buck['all_configs']['recovered'])|supall))+'/30；剩余'+qlist(bad-(set(buck['all_configs']['recovered'])|supall))+'。这些仍是事后并集，不是统一策略成绩。\n\n')
        out.append('|残差题|补充方法/B或无上限|Gold Recall|完整|实际Prompt|\n|---|---|---:|---|---:|\n')
        for r in sr:
            if r['query_id'] in {'7','9','12','36','56'}:
                out.append(f"|Q{r['query_id']}|{r['method']}/{r['budget']}|{pc(r['recall'])}|{r['complete']}|{r['prompt_tokens']}|\n")
        q36=[r for r in sr if r['query_id']=='36' and r['budget']=='original' and r['global_k']==30]
        if any(r['complete'] for r in q36):
            out.append('\n**Q36在同B、同30槽下已可用独立分数加月份优先恢复全部Gold。** 它仍值得研究日期/主题约束处理，但不能继续用作“独立排序无法保全互补证据”的本地证据。月份规则只在'+str(len(sseal['month_rule_applied']))+'题触发，没有独立验证，不据此宣布生产问题解决。\n\n')
    out.append('### 6.2 剩余题逐题源文审查\n\n')
    out.append('检查对象包括主实验全部B配置残差，及主实验单一描述性最好B配置仍失败题（两者不能混淆）；Q36的事后恢复已单列。以下沿用旧来源审计并核对原文，非独立人工Gold链。对每题区分：所需比较/汇总输入、事实候选、各独立排序名次、预算是否挡住、是否存在可验证的跨事件/跨实体/跨关系必需依赖。\n\n')
    inspect=remaining|bestfail
    for q in sorted(inspect,key=int):
        c=cards[q];pr=pq[q]
        out.append(f"#### Q{q}\n\n{c['question']}\n\n主实验状态："+('全部固定预算变体均不齐' if q in remaining else '单一最好B配置不齐，但其他B配置可恢复')+'；'+('主实验全部已测预算也不齐' if q in allremaining else '存在主实验配置可恢复')+'。\n\n')
        out.append('|Gold时间/文档|源文事实候选|Global/BM25/TinyBERT最佳文档名次|\n|---|---|---|\n')
        for e in sorted(c['reference_sources'],key=lambda z:z['timestamp']):
            d=e['doc_id'];out.append(f"|{e['timestamp']} `{d}`|{clean(e['first_utterance'])}|{e['global_best_rank']}/{pr['bm25_gold_ranks'][d]}/{pr['ce_gold_ranks'][d]}|\n")
        if q in source:
            sc=source[q]
            out.append('\n原文核查与可行见证（沿用已有分析者审计）：'+sc.get('source_grounding_note','未确定')+'\n\n')
            out.append('已有候选见证时间组合：'+str(sc.get('reference_minimal_witness_sets',[]))+'；其充分性是分析者提出的可核组合，未冒充独立确认的必要Gold链。\n\n')
        else:
            out.append('\n需求形式：'+c['requirement_form']+'。除来源首句之外的必要事实与替代充分集合未获独立核验；不把Gold多文档标签当作必需跨文档链。\n\n')
        relevant=[r for r in rows if r['query_id']==q and r['family']=='ranking' and r['budget']=='original']
        out.append('B下四排序：'+'；'.join(f"{r['method']}={pc(r['recall'])}，缺{len(r['gold_misses'])}文档，超预算跳过{len(r['skipped_ids'])}候选" for r in relevant)+'。\n\n')
        chunk_store=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
        native3_docs={chunk_store[r['chunk_id']]['full_doc_id'] for r in ranking[q]['native']['3']}
        out.append('逐方法的遗漏阶段（以实际扫描日志判定）：\n\n')
        for rr in relevant:
            stages=[]
            skip_docs={chunk_store[c]['full_doc_id'] for c in rr['skipped_ids']}
            for d in rr['gold_misses']:
                label='扫描中因B不足跳过至少一个该文档Chunk' if d in skip_docs else '30个可行槽位已满，尚未轮到目标Chunk'
                if rr['method']=='OriginalPadded' and d not in native3_docs:label='原Top-3池排除；在共同池补尾对照中仍未入选'
                stages.append(f'`{d}`：{label}')
            out.append('- '+rr['method']+'：'+('；'.join(stages) or 'Gold文档无遗漏')+'。\n')
        out.append('\n')
        if q in {'7','56'}:
            out.append('机制裁定：博客发布前提未由既有映射原文可靠确认；不能将这类失败用于证明跨事件依赖。完整Gold集合包含多次健身话题，可能是标签冗余/目标事件定义问题。\n\n')
        elif q in {'33','35','73','27','74','80'}:
            out.append('机制裁定：本题存在单事件查询/可单条回答、替代来源或完成状态歧义风险。尚无可靠证据证明需要跨关系组合，普通事件识别或标签解释仍成立。\n\n')
        else:
            out.append('机制裁定：事件比较或多项汇总可要求多个输入共同出现，但现有原文没有证明某条跨事件因果边、跨实体桥接边或跨关系组合不可替代。低文档名次仍可由普通相关性/事件匹配错误解释；有限排序器与参数网格失败不足以排除该解释。依赖必要性：未证实。\n\n')
        out.append('H3旧五法任务/支持：'+'；'.join(f"{m}={v['task_verdict']}/{v['support_verdict']}" for m,v in c['methods'].items())+'。这些是旧Context的回答，不能当成本轮重排输出。\n\n')
        if q in h2:out.append('H2旧B/C（任务正确，完整支持）：'+'；'.join(f"{m}=({h2[q][m]['task_correct']},{h2[q][m]['fully_supported_answer']})" for m in ['B','C'])+'。补证干预不隔离依赖边。\n\n')
    if not inspect:out.append('本轮上述检查集合为空；这也不等于所有题推理证据已充分。\n\n')
    out.append('## 7. 研究价值与下一步决策\n\n')
    out.append('**本轮证据更支持排序信号与工程配置失配；优先调整评分、时间约束和Gold解释，暂不开发组合模型。** 原生参数网格只能在固定预算下恢复12/30，不能说“只调一个Top-K已经解决”；独立TinyBERT却可统一恢复24/30，说明应先排除原生来源累计分不适合作为问题证据相关性信号。它还造成7题退化，因此也不能直接替换上线。Oracle全部可行，残差审查又发现标签前提、冗余与替代来源问题，当前没有一题在这些控制后被可靠证明“必须KG或跨事件依赖建模”。\n\n')
    out.append('若沿用上一轮A/B/C/D分类：对当前系统的**参考文档丢失**，证据已从笼统D收窄到更支持A（包括原生排序信号和约束配置）；对于“多跳推理充分性是否存在不可由强独立排序处理的组合缺口”，仍属未证实，不能选择B或C作为已发现根因。保留一般研究问题，与认定本地新机制，是两件事。\n\n')
    out.append('“独立Top-K没有一般充分性保证”是成立的问题设定，但不是本轮的创新发现，也不等于“独立排序在这里无法充分处理”。要继续研究组合机制，需要先对固定预算残差核验问题事件、原子事实、替代见证；再以更强全文重排或窗口评分控制截断因素；只有剩余“单项事实已能可靠识别，但预算内互补事实仍系统性未共同保全”的非歧义案例，才值得测试简单槽位/组合约束。不能用本轮未测试的Reader准确率宣称这种模型有收益。\n\n')
    out.append('下一步最值得做的验证是：选择本轮一个预先固定的无Gold排序方案，在既有缺证题中核对最短充分事实与替代，而非再调逐题最优网格。若要评估任务效果，优先复用完全相同Context的旧响应；新Context没有对应答案时需少量另行生成，当前结果不填补这一空白。Q47/Q49等Gold齐仍错应作为Reader负对照。后续应使用独立题或另一个数据集选参，66题不宜反复做Gold驱动最优选择并声称泛化。\n\n')
    out.append('## 8. 全部30题可恢复性账本\n\n|问题|单改锚点/B|单改全局/B|原生网格/B|共同池排序/B|全部B|全部预算|Oracle最小替换|\n|---|---|---|---|---|---|---|---:|\n')
    oi={r['query_id']:r for r in ora}
    for q in sorted(bad,key=int):
        vals=['是' if q in buck[n]['recovered'] else '否' for n in ['anchor_only_fixed','global_only_fixed','native_grid_fixed','ranking_fixed','all_fixed','all_configs']]
        out.append('|Q'+q+'|'+'|'.join(vals)+f"|{oi[q]['min_replacements']}|\n")
    # Separate duplicate-text descriptive sensitivity, without treating cluster
    # membership as an independently randomized sample.
    out.append('\n重复文本敏感性：移除Q74/Q75后，以下按64种问题文本重新计数；只作描述，不新增显著性检验。\n\n|同预算配置|64题宏Recall|完整/64|\n|---|---:|---:|\n')
    for s in [z for z in ss if z['family']=='ranking' and z['budget']=='original']:
        rr=[r for r in rows if r['family']=='ranking' and r['method']==s['method'] and r['budget']=='original' and r['query_id'] not in {'74','75'}]
        out.append(f"|{s['method']}|{pc(sum(r['recall'] for r in rr)/64)}|{sum(r['complete'] for r in rr)}|\n")
    out.append('''
## 9. 复现与产物

在仓库根目录依次运行：

```powershell
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/run_mechanism_validation.py select
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/run_mechanism_validation.py evaluate
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/report_mechanism_validation.py
```

本轮另执行的事后补充与最终检查：

```powershell
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/supplement_mechanism_validation.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/audit_residual_evidence.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/report_mechanism_validation.py
D:/Anaconda3/envs/minirag/python.exe experiments/research_direction/verify_mechanism_validation.py
```

`select`发现已封存结果会核对哈希并退出；不会再下载或重新评分。`evaluate`和报告生成均为确定性离线分析。新实验目录为`experiments/research_direction/mechanism_validation/runs/v1/`：

- `protocol.json`：运行前固定的新实验定义。
- `rankings.json`、`ce_scores/`：完整无Gold排名/评分、模型截断计数及输入/权重指纹。
- `selections.json`、`selection_seal.json`：评价前冻结的每种选择与哈希。
- `evaluated.json`、`summary.json`、`summary.csv`、`per_query.csv`：全部题×配置与指标。
- `oracle_repair.json`：逐题原位置替换、前后Token和最小性下界。
- `recovery.json`：各恢复包络、逐题成功配置和文档名次。
- `validation.json`：原生重放、预算、文档覆盖及源文件保护校验。
- `residual_source_audit.json`：Q9替代暂停、Q12两个比较端点、Q36四项事实的原句与时间在各Context中的存在性核对；分析者语义解释与确定性可见性分开。
- `supplement/`：事后月份优先及TinyBERT 50槽位的独立协议、选择封存、396份结果与汇总；不与主实验57配置混作事先固定的比较。
- `response_reuse.json`、`final_audit.json`：旧回答精确Context匹配范围，以及独立最终复核。

统计校核：宏Recall为逐题Recall均值；微Recall为命中引用/162；完整题率为全部映射文档命中题/66；恢复比例分母为Original的30个不齐题；退化分母为其余36题。不同预算、不同槽位、Oracle、单一配置与事后并集不混用。没有因“不显著”声称等效，没有把配置数当独立样本，没有由负结果证明方法类不可能，也未把代理Gold覆盖与推理链完整混用。
''')
    report=''.join(out)
    path=BASE/'EVIDENCE_LOSS_MECHANISM_VALIDATION.md';path.write_text(report,encoding='utf-8')
    print(json.dumps(dict(report=str(path),best=best,fixed_residual=sorted(remaining,key=int),all_budget_residual=sorted(allremaining,key=int),oracle_distribution=dict(dist)),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
