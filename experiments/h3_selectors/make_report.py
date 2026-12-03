"""Report only stored H3 measurements; no inference or requests."""
import ast
from common import *


def main():
    a=read(RUN/'analysis.json');v=read(RUN/'validation.json');plan=read(RUN/'generation_plan.json')
    diagnostics=read(RUN/'diagnostics.json');cases=read(RUN/'cases.json')
    pct=lambda x:f'{100*x:.2f}%'
    summaries={(r['regime'],r['subset'],r['method']):r for r in a['summaries']}
    primary={r['method']:r for r in a['effects'] if r['regime']=='token_cap' and r['subset']=='all_66'}
    baseline=summaries['token_cap','all_66','Original'];global_=summaries['token_cap','all_66','Global']
    lines=['# H3：无Gold证据选择方法对照','',
        '**结论：本轮固定实现与参数下，没有一种方法可靠解决证据丢失。** Global小幅改善平均Recall及完整题数，但全66题配对提升不显著，且引入新丢失；Adaptive、MMR、Coverage均退化。本结论只针对本次明确实现，不能据此断言这些方法的所有变体都无效。', '',
        f'已完成66题×5方法×2预算口径，共{v["selection_rows"]}组真实离线选择与评价。Gold只在选择结果冻结后用于评分；没有新检索、embedding或LLM生成。本轮按用户确认先完成证据保留与预算对照，新的回答实验只准备请求计划。', '',
        '## 数据与Gold隔离','',
        '沿用H1全部66道多跳题（162次题内去重Gold文档引用），并事后单列H2的30道不完整题。候选为原生有效last-path Counter，不另检索，不增加候选全文。全部问题、解析实体、图、索引、路径及Counter来自已有轨迹；Original的Top-30及Context在两个预算口径逐字复现。H1/H2原输入与算法文件哈希未变化。', '',
        'prepare.py只向inputs传递问题、检索实体、候选Counter、图覆盖特征、原排序、原Context前缀和预算；丢弃trace内的生成答案。select.py读取这些公开推理输入，不接触Gold映射、答案或H2队列标签。selection_manifest.json先保存选择及推理代码哈希，evaluate.py校验后才读取Gold。验证递归检查输入无评价标签；这证明本次实现的数据接口隔离，不等同于从未见过该数据集的盲研究。', '',
        '## 方法的可复现定义','',
        '|方法|本轮具体实现|', '|---|---|',
        '|Original|原每锚点Top-3，再原生kwd2chunk全局Top-30。|',
        '|Global|每锚点保留完整有效Counter排序，取消Top-3；其余kwd2chunk全局计分及同分顺序不变。|',
        '|Adaptive|保持原中间总配额sum(min(3,n))，每锚点至少1；按anchor.Score×exp(候选Counter分布熵)/(当前配额+1)逐次分配剩余额度，再原生全局排序。|',
        '|MMR|lambda=0.5，相关性为Global原生分数除最大值，冗余为已有BGE-M3 Chunk向量最大余弦；负余弦截0。不是以新生成的query embedding重检索。|',
        '|Coverage|问题实体检索出的有效锚点及其图一跳邻居为覆盖目标；邻居权重有0.5系数和种子度数折扣，再乘候选df的IDF。最大化新增加权实体覆盖/序列化行Token；覆盖饱和按Global相关性补足。|', '',
        'MMR沿用[Carbonell & Goldstein, SIGIR 1998](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)的相关性与冗余线性权衡形式；这里明确替换为现有原生相关分数和缓存BGE余弦。Adaptive和Coverage是预先固定的规则实例，没有以Gold选参，也没有宣称复现某篇论文的完整系统。', '',
        '为保持“只取消每锚点Top-3”的消融含义，Global保留原kwd2chunk首个实体双倍权重和首块直接检索命中引发的score*=10行为，没有顺手修复其他计分机制。原Counter分数用于排序及Adaptive熵；原生全局计分仍按既有anchor Score计算。', '',
        '## 预算口径','',
        'fixed_30最多30个完整Chunk，不限Token；token_cap最多30个完整Chunk，完整Prompt按o200k不得超过该题Original。Entities、问题及Prompt模板不变，不截断Chunk、不填充额外文本。边界附近对拟加入块精确计数，最终所有受控Context再次精确核验。这里控制相同上限，允许不同利用率，不声称精确等长；尚无服务端tokenizer计量。', '',
        'Global/Adaptive按其排序跳过放不下的块；MMR/Coverage在可行候选中逐次选择。首次未评分打包预检使用64Token保守余量，随后在读取Gold前改为边界精确检查；未评分版本归档于runs/preflight_packing_margin。正式结果来自当前代码和selection_manifest锁定版本。', '',
        '## 主结果：全66题、同Token上限','',
        '|方法|macro Recall|micro Recall|Gold命中/162|证据完整题|平均块数|平均逐题预算利用率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for method in METHODS:
        r=summaries['token_cap','all_66',method]
        lines.append(f'|{method}|{pct(r["macro_recall"])}|{pct(r["micro_recall"])}|{r["gold_hits"]}/162|{r["complete_queries"]}/66|{r["mean_chunks"]:.2f}|{pct(r["mean_token_ratio"])}|')
    lines+=['',f'Global使完整题从{baseline["complete_queries"]}增至{global_["complete_queries"]}，仍有{66-global_["complete_queries"]}题不完整。新增完整9题，同时把原来完整的3题变成不完整；不是无副作用的补回。全部受控组超预算次数为0。', '',
        '|相对Original|macro变化pp|95% CI pp|改善/退化/不变|找回/新丢Gold引用|Holm p|',
        '|---|---:|---|---|---|---:|']
    for method in METHODS[1:]:
        r=primary[method]
        lines.append(f'|{method}|{100*r["delta"]:+.2f}|[{100*r["ci95"][0]:.2f}, {100*r["ci95"][1]:.2f}]|{r["improved"]}/{r["degraded"]}/{r["unchanged"]}|{r["restored_gold_references"]}/{r["newly_lost_gold_references"]}|{r["p_holm"]:.6f}|')
    lines+=['','95% CI：按问题配对bootstrap20,000次，seed20261017；双侧配对符号置换100,000次。主检验族仅为本表四项macro差值，Holm校正。CI为未校正percentile区间，不能代替校正p值；无同题重复生成方差。非原始方法中没有显著正向改善；三个负向结果在本固定实现下显著。', '',
        '## 固定30块：排除Token打包的影响','',
        '|方法|macro Recall|micro Recall|完整题|平均Prompt Token|超原题预算题数|',
        '|---|---:|---:|---:|---:|---:|']
    for method in METHODS:
        r=summaries['fixed_30','all_66',method]
        lines.append(f'|{method}|{pct(r["macro_recall"])}|{pct(r["micro_recall"])}|{r["complete_queries"]}/66|{r["mean_prompt_tokens"]:.1f}|{r["token_cap_violations"]}/66|')
    lines+=['','此口径每组都实际选30块。Global完整题略高于受控预算，但部分题使用更多Token；MMR和Coverage即使不受Token上限约束也没有恢复原始Recall。因此它们的退化不能全部归因于预算裁剪。', '',
        '## H2的30题子组（探索性）','',
        '|方法|macro Recall|micro Recall|完整题|', '|---|---:|---:|---:|']
    for method in METHODS:
        r=summaries['token_cap','h2_30',method]
        lines.append(f'|{method}|{pct(r["macro_recall"])}|{pct(r["micro_recall"])}|{r["complete_queries"]}/30|')
    lines+=['','Global可修复其中9题的文档完整性，但全66题新增3道原本完整题的失败。只看H2不完整队列会高估方案作为全量替代的收益。该子组未参与参数选择，统计不作为四项主检验之外的确认性结论。', '',
        '## 非Gold代理目标与证据目标','',
        '|方法|加权实体覆盖|平均两两余弦|平均唯一文档数|选择耗时ms|',
        '|---|---:|---:|---:|---:|']
    for method in METHODS:
        r=summaries['token_cap','all_66',method]
        lines.append(f'|{method}|{pct(r["mean_weighted_entity_coverage"])}|{r["mean_pairwise_cosine"]:.4f}|{r["mean_unique_documents"]:.2f}|{1000*r["mean_selection_seconds"]:.2f}|')
    lines+=['','耗时仅为已备好候选和相似度后的选择与上下文序列化，不是完整检索/索引/生成延迟。MMR确实降低了相似度，却没有提高Gold保留；Coverage提高了本定义的实体覆盖，但实体覆盖不等于问题所需事件、时间和关系覆盖。Coverage平均只用44.23%的原预算，因为30条短文本的块数上限先触发；不能把该实现的失败说成Token已经耗尽。', '',
        '## 可核对的机制案例','']
    for d in diagnostics:
        qid=d['query_id'];method=d['method']
        c=next(c for c in cases if c['query_id']==qid and c['method']==method)
        lines += [f'### {method} / Q{qid}', '',c['question'],'',
            f'原Recall={pct(c["original_recall"])}，本方法={pct(c["method_recall"])}；Prompt={d["prompt_tokens"]}/{d["token_limit"]}Token，已选{d["chunk_count"]}块。']
        if method=='Global':
            w=d['lost_gold_objective_witnesses'][0]
            lines += ['',f'20260318_15:30讨论周日歌曲的Gold原文进入Global第31名，30块截断再次排除它。将该块追加后完整Prompt为{w["append_prompt_tokens"]}Token，仍在{d["token_limit"]}上限内，但将变成31块。这是块数截断与排序问题，不是该原文必须超Token预算。']
        elif method=='Adaptive':
            lines += ['',f'配额最高的锚点为{d["high_quotas"][:3]}。20260225_15:00的预约在STUDIO与CENTRAL PERK锚点均排第3，而配额均为1，因而出局。20260303_09:30的确认对话仍在部分锚点保留，但Adaptive全局排名降至104，未进前30。大而分散的通用人物候选得到高配额，稀有事件锚点被压缩。']
        elif method=='MMR':
            other=d['selected_previews'][1];ws=d['lost_gold_objective_witnesses']
            lines += ['',f'第一块是另一场烘焙尝新邀请；第二步选了Global第{other["global_rank"]}名的游戏讨论片段（序列化后{other["row_tokens"]}个Token），该步MMR={other["mmr_step2_objective"]:.5f}。两份六月烘焙Gold全局排第23/26，其第二步MMR分别为{ws[0]["mmr_step2_objective"]:.5f}、{ws[1]["mmr_step2_objective"]:.5f}，被相关性与冗余的尺度权衡压低。后续还选入试管、足球、空调话题；完整轨迹保留在selections.json。固定30块也退化，Token耗尽并非唯一解释。']
        else:
            chosen=d['selected_previews'][0];ws=d['lost_gold_objective_witnesses']
            lines += ['',f'首选是送面包短通知，Global排第{chosen["global_rank"]}，序列化后仅{chosen["row_tokens"]}个Token，初始加权覆盖/Token={chosen["initial_coverage_per_token"]:.5f}；两份歌曲Gold对应比值为{ws[0]["initial_coverage_per_token"]:.5f}和{ws[1]["initial_coverage_per_token"]:.5f}。问题实体的一跳邻域包含大量通用人物及其关联话题，短通知能覆盖这些代理目标，却不能支持两个歌曲事件的先后比较。']
        for detail in c['details']:
            lines += ['',f'丢失原文 {detail["timestamps"]} / {detail["doc_id"]}：', '', '> '+detail['excerpt'][:400].replace('\n',' ')+' …']
        lines+=['']
    lines+=['### 方法确实能找回的案例','']
    for c in cases:
        if c['delta']<=0:continue
        dates=[t for d in c['details'] if d['direction']=='restored' for t in d['timestamps']]
        lines.append(f'- {c["method"]} Q{c["query_id"]}：{pct(c["original_recall"])}→{pct(c["method_recall"])}，找回{dates}。')
    lines+=['','这些是Gold覆盖案例，不是新回答正确性结论。尤其Q2在H2已标注邀请接受/角色歧义；补齐该文档不能自动称为充分答案证据。', '',
        '## 对H1/H2/H3的联合判断','',
        'H1定位了证据在每锚点Top-3及最终Top-30丢失，H2表明使用Gold补回可提高单助手复核的任务正确率，但完整证据支持性的显著改善未确认。H3现在表明：移除Top-3只解决部分丢失，仍受全局排名与30块限制；熵配额、语义多样性、图实体覆盖等通用代理目标会产生新的取舍，未稳定保住问题所需的全部事件证据。', '',
        '因此，本轮证据不支持“换成这四种现成选择实例即可可靠解决MiniRAG证据丢失”。Global是小幅、未显著且有回退的改善；其余实例明显退化。下一步若要主张方法改进，需在无Gold推理条件下对事件/关系充分性建模并重新受控验证；本轮不根据Gold改参数或提出一个已经被验证的新算法。', '',
        'Gold文档Recall并不等于充分证据或答案支持性。H2已知的Q2/Q7/Q11/Q35/Q56疑点在本次原Gold评分中仍保留。66题是单一环境队列；没有模型生成结果的H3方法不报告虚构的EM/F1或支持性率。', '',
        '## 后续回答实验计划（未发送）','',
        f'已保存token_cap全66题×5方法的{plan["logical_comparisons"]}个实际payload；其中{plan["unique_payloads"]}种唯一输入，{plan["reusable_logical_jobs"]}个逻辑项能按完整payload哈希复用H2响应，余下需{plan["required_new_unique_requests"]}个新唯一请求。计划模型agnes-2.5-flash、原rag_response、temperature=0、max_tokens=4096；新请求本地Prompt总量{plan["new_prompt_tokens_o200k"]:,}Token，最大输出{plan["new_completion_tokens_upper_bound"]:,}Token，费用未知。本轮没有发送这些请求；H2的92次尝试授权不扩展到H3。', '',
        '相同payload的重复方法项可共享同一个响应，计划保留各逻辑方法映射；复用历史响应会带来时间会话差异，正式生成执行前应锁定顺序及统计方案。计划中无Gold答案或评判。', '',
        '## 复现与产物','',
        '仓库根目录离线运行，无需网络或新增模型调用：', '', '```powershell',
        "$env:PYTHONDONTWRITEBYTECODE='1'",
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/prepare.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/select.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/evaluate.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/generation_plan.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/diagnostics.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/validate.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/make_report.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h3_selectors/validate.py', '```','',
        f'validation.json={v["status"]}：原始对照逐字匹配{v["exact_original_trace_matches"]}组；受控超预算0；独立核查MMR/Coverage固定30块贪心步骤{v["independent_fixed30_greedy_steps"]}次；原索引、算法与轨迹哈希不变。manifest.json记录正式输入/输出哈希。', '',
        '主要文件：runs/v1/inputs为无Gold推理接口；selections.json为先于评价冻结的660组选择和决策轨迹；per_query_results.csv/json为事后逐题评价；analysis.json为两种预算、全66题/H2子组统计与CI；cases.json和diagnostics.json含真实原文、候选排名、配额和目标函数见证；generation_plan.json为完整未发送请求。']
    (BASE/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Saved H3 REPORT.md')

if __name__=='__main__':main()
