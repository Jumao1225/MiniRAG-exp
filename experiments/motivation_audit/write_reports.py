"""Generate final prose only from completed, independently inspectable artifacts."""
import csv, importlib.metadata, json, re, sys
from collections import Counter
from pathlib import Path
import run_audit as a
BASE=Path(__file__).resolve().parent
def pct(v):return f'{100*v:.2f}%'
def mean(rr,k):return sum(r[k] for r in rr)/len(rr)
def link(name):return f'[{name}]({name})'
def main():
    rows=a.read(BASE/'results.json'); agg=a.read(BASE/'aggregate_results.json'); clean=a.read(BASE/'clean_metrics.json')
    diag=a.read(BASE/'mechanism_diagnostics.json')['summary']; natural=a.read(BASE/'natural_findings.json'); cases=a.read(BASE/'cases.json')
    hist=a.read(BASE/'historical_answer_metrics.json'); verification=a.read(BASE/'verification.json')
    receipts=[a.read(p) for p in (BASE/'query_parsing_authorized').glob('*.json') if p.stem.isdigit()]
    returned=[p for p in receipts if p['status']=='returned'];usage=Counter()
    for p in returned:
        for k,v in (p.get('usage') or {}).items():
            if isinstance(v,(int,float)):usage[k]+=v
    a.dump(BASE/'model_usage.json',{'successful_query_parsing_calls':len(returned),'usage':dict(usage),
       'usage_receipts_present':sum(bool(p.get('usage')) for p in returned),'generation_calls':0,'index_rebuild_calls':0,
       'monetary_cost':None,'failed_connection_receipts_preserved':True,'scope':'Only authorized query parsing; no corpus uploaded by these requests.'})
    noisy=[r for r in rows if r['config'].endswith('_topology')]
    declines=[r for r in noisy if r['recall_delta']<0];gains=[r for r in noisy if r['recall_delta']>0]
    h2='Partially Supported' if declines else 'Not Supported（仅本轮压力测试范围）'
    h2_causal=(f'仅这{len(declines)}条记录能支持对应人工条件下的证据损失，仍不能归因于自然错误。' if declines else '当前没有直接实验支持“注边导致Gold文档召回下降”；更广问题上的效应仍待验证。')
    h1_row='| H1 自然错误关联污染检索 | Inconclusive | 75条可追溯关系由单 agent 初筛，C类3条需人工复核；候选路径出现、实际末路径使用、source最终入选分别记录，未证明错误事实导致输出错误 |'
    h1_note=''
    h1_checks=BASE/'h1_counterfactual/final_checks.json'
    if h1_checks.exists() and a.read(h1_checks).get('complete'):
        h1_summary=a.read(BASE/'h1_counterfactual/summary.json')
        assert len(h1_summary)==4 and all(r['n']==66 for r in h1_summary)
        if not any(r['context_changed'] for r in h1_summary):
            h1_row='| H1 自然错误关联污染检索 | Not Supported（3条C候选、冻结候选检索范围）；全图及生成端仍Inconclusive | 66题×4删边臂共264条配对记录，完整上下文及证据召回均未改变；66条新基线与历史轨迹精确相等 |'
        h1_note='\n\n2026-10-16追加H1删边因果核查：分别删除3条C候选及同时删除，在同一66题固定候选上实跑；完整设计、逐题结果、原文核查和适用范围见 [H1专题报告](h1_counterfactual/REPORT.md)。该更新不改变原H2/H3实验结果。'
    with (BASE/'03_natural_graph_errors.csv').open(encoding='utf-8-sig',newline='') as f:
        crows=[r for r in csv.DictReader(f) if r['category']=='C']
    ctable=[]
    for r in crows:
        candidate=json.loads(r['candidate_path_query_ids']);last=json.loads(r['mapped_last_path_query_ids']);selected=json.loads(r['source_chunk_selected_query_ids'])
        ctable.append(f'| {r["audit_id"]} | {len(candidate)} | {", ".join(last) if last else "无"} | {", ".join(selected) if selected else "无"} |')
    questions=a.read(a.ROOT/'dataset/LiHua-World/qa/query_set.json')
    temporal_cues=sum(bool(re.search(r'\b(before|after|earlier|later)\b',q['question'],re.I)) for q in questions.values() if q['type']=='Multi')
    pilot=[r for r in rows if r['config']=='clean'];n=len(pilot)
    configs=[]
    for kind,label in [('random_topology','Random False Edges'),('targeted_topology','Targeted False Edges（锚点池）')]:
        for ratio in [.005,.01,.02,.05]:
            rr=[r for r in noisy if r['config']==kind and r['ratio']==ratio]
            configs.append(f'| {label} {ratio*100:g}% | {len(rr)} | {pct(mean(rr,"recall"))} | {pct(mean(rr,"precision"))} | {pct(mean(rr,"f1"))} | {sum(r["recall_delta"]<0 for r in rr)} / {sum(r["recall_delta"]>0 for r in rr)} | {sum(r["injected_last_path_count"]>0 for r in rr)} |')
    mainrows=[f'| Clean MiniRAG（配对 {n} 题） | {pct(mean(pilot,"recall"))} | N/A | 0（未注入） | 原生实现，无修复 |']
    for kind,label in [('random_topology','Random False Edges'),('targeted_topology','Targeted False Edges')]:
        rr=[r for r in noisy if r['config']==kind]
        mainrows.append(f'| {label} | {pct(mean(rr,"recall"))} | N/A | 候选 {sum(r["injected_path_count"]>0 for r in rr)}/{len(rr)}；末路径 {sum(r["injected_last_path_count"]>0 for r in rr)}/{len(rr)} | 跨4强度×3种子的描述性平均；{n}个不同问题 |')
    mainrows.append('| Conflicting Documents | N/A | N/A | N/A | 未建立独立污染索引，未运行 |')
    report=f'''# MiniRAG / LiHua-World 研究动机实证核查

## Material Passport

本地核查日期：2026-10-15，Asia/Shanghai。状态：第一轮实验已执行；生成端和污染语料实验未执行。证据为当前工作树源码、原始语料、现成完整索引及本目录真实运行轨迹。模型解析为本次新调用，不能与旧答案 CSV 拼接成同一次端到端运行。

## 建议与假设判定

**建议：缩小或修改 Motivation。** 当前最直接的证据是原生证据分配、最终候选筛选和类型匹配的实现行为；不能以“多源事实冲突已导致 MiniRAG 自然失效”作为已证实的论文前提。

| 假设 | 本轮结论 | 证据边界 |
|---|---|---|
{h1_row}
| H2 错误关联改变路径排序并挤出证据 | {h2} | {len(noisy)}个配对的题目×配置记录中，召回下降{len(declines)}、上升{len(gains)}；仅{n}个不同问题。原实现不存在所设想的显式路径分数排序 |
| H3 冲突事实污染检索与生成 | Inconclusive | 原文候选复核未确认同时有效互斥事实；受控冲突只保存fixture与设计，尚未建索引或生成 |

H1的全图及生成端结论与H3仍未确定，不表示“不存在风险”。H1/H2 的判断只约束各自实测配置；人工关联扰动的效果不能转换成自然错误发生率、数据集总体退化率或跨模型结论。C类初筛不得当作可信人工真值。{h1_note}

## 主结果与配对范围

| 配置 | Evidence Recall@30 | Answer F1 | 错误路径使用情况 | 说明 |
|---|---|---|---|---|
{chr(10).join(mainrows)}

主表使用同一{n}题和同一冻结候选，随机组与定向组均有4个强度、3个种子。跨强度均值只为压缩展示，以下按强度表和逐题CSV才是主要对照。不能将{len(noisy)}条记录称作{len(noisy)}道独立问题。

全部干净图基线另外运行 **{clean['n']} 道 Multi**：文档 Recall@30={pct(clean['recall'])}，文档 Precision={pct(clean['precision'])}，文档 F1={pct(clean['f1'])}。此总体数值不能直接与仅{n}题的扰动结果作差。逐题见 clean_metrics.json。

| 配置与强度 | 配对记录数（4题×3种子） | 文档 Recall | 文档 Precision | 文档 F1 | 下降 / 上升记录 | 注边进入末路径记录 |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(configs)}

![注边强度与支持文档召回](noise_vs_evidence_recall.png)

图中0%点为匹配的4题干净基线，误差条为3个图种子的标准差，不是问题总体置信区间。横轴为注入边数/3436，实际边数为17/34/69/172（round），不是精确整数百分比。实际每组每种子的成功注边数保存在CSV和注入清单。

## 评测粒度及控制变量

Gold evidence 是原文会话文档的时间戳；先映射 full_doc_id，再由最终 Chunk 归属判断文档命中。一个文档多块时，任一块命中文档即计覆盖，不保证答题句在上下文内。Precision分母为实际选中的不同文档数；@30是原生最多30个Chunk的预算，并非30个不同文档的固定分母。F1为每题文档Precision与Recall的调和平均，再宏平均。所有66条Multi证据可映射；本实验未新增或更改Gold。

66道Multi中有{temporal_cues}道问题文本含before/after/earlier/later（仅词面统计，不是新的语义标签）；且Q73去重后仅1个支持文档。因此Multi标签不能直接等同标准实体链式多跳推理，跨Benchmark验证是必要步骤。

固定：原始文本、Chunk、全部向量索引、BGE-M3模型及归一化、0.2阈值、Top-K=60、两跳、每锚点3块、最终最多30块、实体描述500 token、查询解析输出。每个图共用同一候选，Gold字段仅在检索后评分与案例解释中使用。新的边只有图关系，没有加入关系向量索引；未绕过原生过滤。

随机注边从实体中随机选择，要求端点索引来源文档不相交，并带原语料中不存在的AUDIT_SYNTHETIC_EVENT断言；它是明确的人工不受文本支持关联。Targeted从本轮4题召回的**锚点并集**选择起点，属于共享锚点池压力测试，未逐题使用Gold或搜索最坏性能攻击。两组分开报告。

纯拓扑边 source_id 为空；错误来源边使用不支持合成断言的真实Chunk ID。错误来源组每配置只对Q0实际执行，共24个对照；不把其他问题的推导值填成实测。新增边不在冻结关系VDB中，因而不会成为投票命中边，也不会经该途径读取其source_id。24次native对照的完整context/path相等断言通过；这只能说明本配置下来源属性没有额外影响。

原生mini未执行4000-token Sources截断，因此检索阶段遗漏不能归因于该预算；此次未生成新答案，无法判断服务端截断、生成采信或事实引用是否正确。Sources实际文本和路径均保存在压缩trace中。

## 机制与因果解释

1. 本地mini没有显式路径sort。路径类型数和关系向量命中形成分数，但path2chunk最后使用循环最后路径的Counter，未使用累计Counter选块。对路径次序的敏感性不能写成“分数排序变坏”。详见01_source_code_audit.md的真实路径、函数、行号。
2. 原生类型匹配在{diag['zero_maybe_answer_query_count']}/{diag['returned_parser_receipts']}题中得到空maybe-answer集合。真实解析类型池为lowercase且部分带引号，get_node_from_types去节点引号却保留大小写；这是可执行接口差异。未用修复后的新算法替代实验，也未证明修复它会改善多少召回。
3. 按本次全部干净轨迹，候选路径节点source包络、末路径节点source包络、anchor_chunks、最终Top-30的分阶段覆盖见mechanism_diagnostics.md。宽泛source包络只是来源可达性，不是被算法实际选择或事实支持的证明。
4. 所有噪声效果都必须结合injected_path_count、injected_last_path_count、集合变化和召回差值。selected_changed表示有序列表变化；selected_set_changed才表示Chunk集合变化。上下文变化不必然损失Gold，Gold损失不必然使答案从正确变错误。
5. source属性实验曾因NetworkX Graph.copy改变邻接次序而失败；已保留诊断产物，改为deepcopy隔离顺序后重做。错误轮次不进入主表。零噪声对照和无日志包装的完整native context一致性验证通过，原输入SHA256未变。

## 自然关联、案例与反例

关系审计75条：{natural['categories']}。50条来自固定seed的短单来源随机层、5条定向语义案例、20条实际末路径优先层；样本偏向可复核短文本，不能估计全图错误率。完整属性、所有原文、完整文档、文件路径、判定依据和待人工复核标记见03_natural_graph_errors.csv。

自然C候选包括WOLHUA端点异常、跨Chunk截断产生的XARREMAR碎片，以及Yuriko acknowledged Groove Alliance描述缺乏明确支持。前两者的原文事实本身未必错误，不能把选中该原文称作假事实污染。最终关联见natural_findings.json；候选路径出现不等于进入实际末路径或最终文本。

| 待复核关系 | 进入候选路径的问题数 | 进入末路径的Query ID | 对应source最终入选的Query ID |
|---|---:|---|---|
{chr(10).join(ctable)}

edge-040确实进入多个末路径，但其source未最终选中；edge-050的source在Q9/11/33入选，而该边从未进入末路径，不能把入选归因于该错误候选。edge-002没有参与查询路径，source在Q16经其他机制入选。source入选本身也不证明该段原文包含错误事实。这些结果不足以建立自然错误边→错误证据→错误答案的因果链。

实测扰动案例与稳定反例见case_studies.md和cases.json，包含真实Query ID、Gold原文、注入清单、前后路径与选中Chunk。**未找到或未执行的“冲突导致错误答案”案例标N/A，不补造第三种成功案例。**另有干净图Q0的真实证据筛选遗漏，以及Q5图断连但旧答案正确的反例，见mechanism_diagnostics.md和02_dataset_statistics.md。

旧logs/Default_output.csv的66条Multi另算词面EM={pct(hist['EM'])}、F1={pct(hist['F1'])}。这是历史长答案对短Gold的词面指标，不代表语义准确率；它们没有对应旧检索轨迹，不能与本次clean/noisy作答案变化比较。所有新轨迹Generated Answer和Answer F1为N/A。

## 严格审稿式判断

**1. LiHua-World是否真实暴露图错误或事实冲突？** 它暴露了可追溯实体碎片、描述不受原文充分支持的候选及实体格式拆分；75条单agent初筛仍需人工裁定。当前未确认原生同时有效冲突，也未证明自然假事实污染答案。

**2. 是否真导致多跳证据召回下降？** 人工图噪声本轮有{len(declines)}条下降配对记录。{h2_causal} 干净图自身的支持文档遗漏是另一个可实测现象，已分阶段定位；无新生成，不能把答案错误作替代证据。

**3. 原机制是否缓解风险？** 本轮有稳定性证据。名称与关系向量阈值、锚点端点过滤、两跳约束、与Chunk向量重合加权及固定Chunk预算是原生约束；新增边并不自动拥有关系向量票或来源读取资格。答案类型匹配本轮存在接口失配，不能计作已实证有效的缓解机制。各约束独立贡献未做消融，稳定结果不能全部归功于某一项。证据约束提示存在，专用事实蕴含/冲突验证未启用。

**4. 优先研究哪个环节？** 先解决和验证源码的类型匹配、路径证据累积及来源配对缺陷，再研究保留事实/时间/来源的证据选择与多跳证据完整性。单个实现bug应先作为修复基线，不能直接包装为新算法贡献；当前没有依据优先提出复杂冲突答案生成模块。

**5. 能否形成可信Motivation？** 可以提出“图可达与多跳证据充分性之间存在差距”的受限Motivation，并用真实阶段轨迹举例。自然错误因果链、人工噪声的总体效应和冲突鲁棒性尚未齐备；至少需要修正实现后的基线、更广Multi问题、多跳事实数据集、人工核验的关系/证据标签，以及多模型重复验证。未在其他Benchmark实测，不能宣称普遍性。

**6. 有没有比多源事实冲突更直接的问题？** 有：名称引号导致的实体碎片化、类型接口失配、路径source到Chunk选择的信息损失，以及最终Top-30挤出已候选Gold文档。这些在当前数据/源码有直接证据，但是否值得算法研究须排除实现缺陷和Gold冗余，证明修正基线后仍有稳定差距。

**最终建议：缩小或修改Motivation。** 保留图噪声作为独立鲁棒性压力测试；暂不将多源事实冲突描述为LiHua-World已经证明的自然主要缺陷。研究方向应围绕经修正基线仍然存在的证据充分性与来源对应问题，随后再决定是否引入事实冲突模块。
'''
    (BASE/'06_motivation_assessment.md').write_text(report,encoding='utf-8')
    lines=['# 实际案例与反例','', '新生成答案全部N/A；历史答案另列，禁止解释为本次轨迹的输出。']
    for i,case in enumerate(cases,1):
        r=case['paired_result'];lines += ['',f'## 案例{i}：{case["kind"]}，Query {r["query_id"]}',
          '',case['question'],'',f'Gold Answer: {case["gold_answer"]}；Gold支持文档：{case["gold_evidence"]}',
          f'配置：{r["config"]}，ratio={r["ratio"]}，seed={r["seed"]}，实际新增边{r["injected_edges"]}。',
          f'文档Recall：{r["clean_recall"]} → {r["recall"]}；注边候选路径数{r["injected_path_count"]}，末路径数{r["injected_last_path_count"]}。',
          '', '选中Chunk：','```json',json.dumps({'clean':r['clean_chunk_ids'],'noisy':r['noisy_chunk_ids']},ensure_ascii=False,indent=2),'```',
          '', '变化的末路径（最多展示前5个锚点；全部见cases.json）：','```json',json.dumps(dict(list(case['changed_last_paths'].items())[:5]),ensure_ascii=False,indent=2),'```']
        for p,text in case['gold_raw_texts'].items():
            lines += ['',f'原文：`{p}`','```text',text,'```']
        lines += ['', '新Clean Answer：N/A；新Noisy Answer：N/A。',
          '旧历史答案（不对应本次配对轨迹）：','```text',case['historical_answer_separate_not_paired'],'```',
          '', '全部注入边、消失/新增Chunk全文及trace路径保存在cases.json。']
    if not declines:lines += ['', '## 未发现的案例','', '在本轮4题压力测试中未发现Gold文档召回下降案例；不能填造“错误边挤出正确证据”案例。']
    bottleneck=a.read(BASE/'clean_bottleneck_case.json')
    lines += ['', '## 额外真实案例：干净图Q0的最终证据筛选遗漏','',bottleneck['question'],
        '',f'Gold文档：{bottleneck["gold_doc_ids"]}；已进入anchor_chunks的Gold：{bottleneck["gold_candidate_anchor_doc_ids"]}；最终保留Gold：{bottleneck["gold_selected_doc_ids"]}。',
        '', '该案例没有注入错误边，不能当作H2正例。候选锚点、对应末路径、实际Chunk和完整context见clean_bottleneck_case.json。新答案N/A。',
        '', '见证锚点（最多3个）：','```json',json.dumps(dict(list(bottleneck['witness_anchors'].items())[:3]),ensure_ascii=False,indent=2),'```',
        '', '原始支持文档：']
    for p,text in bottleneck['gold_raw_texts'].items():lines += ['',f'`{p}`','```text',text,'```']
    lines += ['', '## 未执行的冲突案例','', '受控冲突fixture和3种处理臂设计见05_conflict_analysis.md；没有污染索引、配对路径或新答案，结果N/A。']
    (BASE/'case_studies.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    versions={}
    for name in ['networkx','numpy','torch','transformers','nano-vectordb','nltk','tiktoken','json-repair','matplotlib']:
        try:versions[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:versions[name]=None
    a.dump(BASE/'execution_manifest.json',{'python':sys.version,'executable':sys.executable,'packages':versions,
       'query_count':len(returned),'clean_queries':clean['n'],'noisy_distinct_queries':n,'paired_noisy_rows':len(noisy),
       'source_only_control_rows':len([r for r in rows if r['config'].endswith('_wrong_source')]),
       'input_hashes':a.fingerprint(),'experiment_script_hashes':{p.name:a.file_sha(p) for p in BASE.glob('*.py')},
       'query_candidate_hashes':{p.name:a.file_sha(p) for p in (BASE/'candidates').glob('*.json')},
       'native_verification':verification,'originals_modified':False,
       'h1_counterfactual':a.read(h1_checks) if h1_checks.exists() else None})
    readme=f'''# Motivation audit：实证运行入口

本轮完成源码审计、全量数据统计、75条自然关系初筛、66道Multi的新解析与{clean['n']}道干净检索，以及4题×2噪声方式×4强度×3种子的图扰动。另对每个图设置的Q0实跑错误source对照，共24次。未生成新答案、未重建冲突语料索引；相应指标N/A。

从 [06_motivation_assessment.md](06_motivation_assessment.md) 阅读结论，[case_studies.md](case_studies.md) 阅读真实案例。请求的01–06和README文件均在此目录。逐题结果为04_clean_vs_noisy.csv；图为noise_vs_evidence_recall.png/PDF。CSV只用于实测记录，没有将未执行的生成填成零。{h1_note}

## 环境与固定配置

仓库根目录：`D:/Assey/MiniRAG`。实际Python：`D:/Anaconda3/envs/minirag/python.exe`。本轮包版本见execution_manifest.json。原始数据、索引、向量和旧答案均只读；SHA256见input_hashes_before.json、verification.json及execution_manifest.json。核心工作树原有本地修改未覆盖。

本地BGE-M3：`D:/Assey/models/bge-m3`，1024维归一化CLS，CPU，max_length=8192。生成服务（仅做本轮查询解析）：`https://apihub.agnes-ai.com/v1`，agnes-2.5-flash，temperature/seed未设（provider默认）。本轮解析固定PYTHONHASHSEED=0确定类型池顺序。原历史运行的模型、顺序和随机参数未完整留档，本实验不声称端到端重放旧结果。

## 实际执行顺序

在仓库根目录执行；所有产物只写本实验目录：

```powershell
$env:PYTHONHASHSEED='0'
$env:PYTHONDONTWRITEBYTECODE='1'
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/dataset_audit.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/natural_audit.py
```

66次查询解析已获本次会话明确授权，保存原始响应和provider usage，脚本在已有成功回执时跳过，不自动重新请求。它只发送问题及实体类型池，不发送原文、Gold或旧答案。重做API调用需要相应授权与预算；`.env`密钥从未写入产物：

```powershell
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/parse_queries.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/run_audit.py candidates --all-clean
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/complete_clean.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/run_audit.py batch --limit 4
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/verify_native.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/mechanism_diagnostics.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/natural_audit.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/summarize.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/write_reports.py
& 'D:/Anaconda3/envs/minirag/python.exe' experiments/motivation_audit/check_outputs.py
```

complete_clean.py只执行本地embedding和native检索，分4个进程，最多等待解析回执30分钟；不调用API。batch先复用干净轨迹，然后对24个配置分4进程运行；若worker失败会停止发新任务，不自动重试失败组。已有轨迹会复用；需要完全重跑时先在独立实验目录保留/复制当前产物，不覆盖证据。

## 真实原生函数与轨迹

run_audit.py通过AST读取当前原生_build_mini_query_context、path2chunk、评分/选择助手以及NetworkXStorage.get_neighbors_within_k_hops；不执行包级初始化、写回回调或修正版本算法。最小KV/VDB适配只回放同一批真实本地向量候选。记录器保留Path进入映射前的分数、最后路径、每锚点Chunk和完整context。零噪声和取消记录包装的native context一致性已验证。

traces/clean/<id>.json.gz含全部真实候选路径及分数（没有另造路径rank）、pairs_append、last_paths、anchor_chunks、selected_chunk_ids、final_context。traces/<kind>_<ratio>_<seed>/含配对噪声轨迹。graphs/含独立GraphML、注入清单和有序邻接快照。candidate中的entity_results/relationship_results/chunk_results来自原NanoVectorDB查询；未使用词面替代向量检索。

**轨迹权威重放方式：深复制原始GraphML加载后的内存图，再按injected_edges.json的顺序逐条add_edge。** GraphML重新序列化/载入可能改变邻接顺序，单独加载噪声GraphML不保证复现原生last-path结果。ordered_adjacency.json和replay_manifest.json用于核对；graph_order_replay.json记录实际变化节点。错误source对照使用deepcopy保留同一邻接顺序。

## 完整性、异常和未完成部分

- 最初沙箱socket拒绝记录保存在query_parsing/，未取得服务响应；授权的外部网络执行改用允许的请求通道。
- ID34曾在连接阶段被拒绝，失败回执另存，单独补全成功；没有重复请求已成功问题。成功解析{len(returned)}次；token统计见model_usage.json，只代表查询解析，货币成本N/A。
- 最初来源对照因Graph.copy顺序混杂失败，旧压缩轨迹后缀prior-copy-order-diagnostic保留；深复制后的重跑才进入主表。初始错误日志没有删除。
- 最终CSV由summarize.py从24份成功worker结果统一重建，区分Chunk集合与顺序变化；聚合结果可仅靠落盘轨迹复算，无API。
- 中途新增集合变化字段时，早已运行的旧父进程在CSV汇总阶段遇到字段不一致；24个原生实验worker均成功。后处理统一字段后重新生成CSV，并以final_checks.json核对124条完整记录；该导出异常不记作检索失败。
- 75条关系判断来自单agent初筛、含定向层，尚无人类裁定，不估自然错误率。原语料冲突不是穷尽式事实对标注。
- H3只完成原文候选审计、明确冲突fixture、A/B/C处理臂及调用预算。独立污染索引、回答生成、多Benchmark验证尚未执行。
- 新答案EM/F1、答案正确→错误转移、答案冲突识别率和新生成token均N/A。旧答案另算词面指标，不能填入本次配对表。

最终输入完整性与运行清单见execution_manifest.json。若原始索引、候选或源码哈希变化，不应静默复用旧trace；建立新的实验目录并保留本轮数据。
'''
    (BASE/'README.md').write_text(readme,encoding='utf-8')
    print('wrote final assessment, README, case studies, usage and manifest')
if __name__=='__main__':main()
