"""Render the completed offline diagnostic and verify all saved inputs."""
import ast
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import statistics

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name,value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def pct(value):
    return f'{value:.2%}'


def line(path,text):
    return next(i for i,s in enumerate(path.read_text(encoding='utf-8').splitlines(),1) if text in s)


def main():
    manifest=read(OUT/'manifest.json')
    assert manifest['status']=='VERIFIED_OFFLINE_DIAGNOSTIC'
    assert all(digest(ROOT/path)==sha for path,sha in manifest['input_sha256'].items())
    s=read(OUT/'summary.json');rows=read(OUT/'per_query.json');ll=read(OUT/'evidence_lineage.json')
    cases=read(OUT/'cases.json');sent=read(OUT/'actual_sent.json')
    assert len(rows)==66 and len(ll)==162 and len(sent)==6
    counter_validation=read(OUT/'native_counter_validation.json')
    assert counter_validation['status']=='PASS'
    assert {r['query_id'] for r in counter_validation['receipts']}=={'0','19'}
    assert counter_validation['validation_script_sha256']==digest(OUT/'verify_counter_replay.py')
    for receipt in counter_validation['receipts']:
        assert receipt['original_path2chunk_source_sha256']==digest(ROOT/'minirag/operate.py')
        assert receipt['saved_path_trace_sha256']==digest(ROOT/'experiments/motivation_audit/traces/clean'/f"{receipt['query_id']}.json.gz")
    assert len({(r['query_id'],r['doc_id']) for r in ll})==162
    missing=[r for r in ll if r['final_missing']]
    assert len(missing)==40 and Counter(r['loss_mechanism'] for r in missing)=={
        'path2chunk_per_anchor_top3':23,'kwd2chunk_top30':17}
    assert all(r['witnesses'] for r in missing)
    for item in missing:
        if item['loss_mechanism']=='path2chunk_per_anchor_top3':
            assert all(r['rank']>3 for w in item['witnesses'] for r in w['gold_candidates'])
        if item['loss_mechanism']=='kwd2chunk_top30':
            assert all(w['gold_candidate']['rank']>30 for w in item['witnesses'])
    direct_final=dict(direct_hit_final_miss=sum(r['present']['raw_direct_chunks'] and r['final_missing'] for r in ll),
        direct_miss_final_hit=sum(not r['present']['raw_direct_chunks'] and not r['final_missing'] for r in ll),
        direct_miss_final_miss=sum(not r['present']['raw_direct_chunks'] and r['final_missing'] for r in ll))
    mechanism_queries={m:sorted({r['query_id'] for r in missing if r['loss_mechanism']==m},key=int)
        for m in s['loss_mechanisms']}
    write('additional_statistics.json',dict(direct_vs_final=direct_final,mechanism_query_ids=mechanism_queries,
        stage_macro_loss_pp=dict(per_anchor_top3=100*(1-s['stages']['anchor_top3']['macro_recall']),
            final_top30=100*(s['stages']['anchor_top3']['macro_recall']-s['stages']['rendered_context']['macro_recall']))))
    with (OUT/'evidence_lineage.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        fields=['query_id','timestamp','doc_id','final_missing','loss_mechanism']+list(ll[0]['present'])
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader()
        for r in ll:
            writer.writerow({**{k:r[k] for k in fields if k in r},**r['present']})
    source_references={}
    for relative,names in [('minirag/operate.py',['path2chunk','kwd2chunk','_build_mini_query_context','minirag_query']),
        ('minirag/utils.py',['cal_path_score_list','edge_vote_path','truncate_list_by_token_size']),
        ('minirag/llm/openai.py',['openai_complete_if_cache'])]:
        path=ROOT/relative;text=path.read_text(encoding='utf-8');tree=ast.parse(text)
        for node in tree.body:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names:
                source_references[node.name]=dict(path=relative,line=node.lineno,end_line=node.end_lineno,
                    sha256=digest(path),source='\n'.join(text.splitlines()[node.lineno-1:node.end_lineno]))
    write('source_references.json',source_references)
    operate=ROOT/'minirag/operate.py'
    path_function=source_references['path2chunk']
    path3=max(i for i,text in enumerate(operate.read_text(encoding='utf-8').splitlines(),1)
        if path_function['line']<=i<=path_function['end_line']
        and 'for id in count_dict.most_common(max_chunks):' in text)
    explicit3=line(operate,'max_chunks=3,')
    final30=line(operate,'for i in final_chunk.most_common(chunk_nums):')
    finalcall=line(operate,'ent_from_query_dict, chunks_ids, chunk_nums=int(query_param.top_k / 2)')
    c2c=line(operate,'use_text_units = await asyncio.gather(')
    # The function-specific source range is kept in source_references.json;
    # locate serialization within the mini function rather than earlier modes.
    mini=source_references['_build_mini_query_context']
    src_lines=operate.read_text(encoding='utf-8').splitlines()
    serialization=next(i+1 for i in range(mini['line']-1,mini['end_line']) if 'text_units_context = list_of_list_to_csv' in src_lines[i])
    query_function=source_references['minirag_query']
    prompt_line=next(i+1 for i in range(query_function['line']-1,query_function['end_line'])
        if 'context_data=context, response_type=query_param.response_type' in src_lines[i])
    base=ROOT/'minirag/base.py';text4000=line(base,'max_token_for_text_unit: int = 4000')
    node500=line(base,'max_token_for_node_context: int = 500')
    source_link=lambda ln:f'[operate.py:{ln}](../../minirag/operate.py#L{ln})'
    total_documents=len(read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json'))
    stages=s['stages'];trans=s['candidate_complete_to_context_incomplete'];b=s['budget_all'];bf=s['budget_incomplete']
    lines=['# H1：Gold Supporting Evidence 逐阶段保留诊断','', '## Material Passport','',
        '日期：2026-10-16。对象：原版 MiniRAG + LiHua-World 的全部66道Multi问题，162次Gold文档引用。'
        '状态：VERIFIED_OFFLINE_DIAGNOSTIC。复用已保存候选、路径、锚点选块、完整Context和Gold映射；'
        '重建Counter/排名仅用于解释既有选择，66题均与原轨迹精确一致；另用Q0/Q19的已存路径重放原生path2chunk，'
        '365个锚点的完整Counter值和排名与诊断重建一致，未重新搜索邻居或候选。新增检索0次、LLM调用0次、删边0次、原算法修改0处。','',
        '**判断：B．主要瓶颈在上下文构建阶段。** 原生有效来源Counter仍覆盖全部Gold，'
        '每锚点Top-3筛选先丢失23次Gold文档引用，最终Top-30再丢失17次；'
        '40次最终遗漏全部定位于这两个选择环节。当前77.17%是逐题文档Recall的宏平均。','',
        '## 阶段定义与统计','',
        'Gold按已存在的Supporting Evidence时间戳映射到原始会话文档。每题每个Gold文档为一次引用，'
        '同一文档跨题会重复计数；命中该文档任一Chunk即计覆盖。该定义复现现有77.17%，'
        '不是句子级或事实级充分性评估，不修改原Gold。','',
        '| 阶段 | Supporting Evidence Recall（宏平均） | 命中Gold引用 | 全部Gold完整题数 |',
        '|---|---:|---:|---:|']
    table=[('原始Chunk向量候选 Top-30（独立分支）','raw_direct_chunks'),
        ('原始实体候选的来源包络','raw_entity_source_envelope'),
        ('原始关系候选的来源包络','raw_relationship_source_envelope'),
        ('原始候选三分支来源并集','raw_combined_source_envelope'),
        ('全部候选图路径节点来源包络','graph_all_path_source_envelope'),
        ('末路径节点来源包络','graph_last_path_source_envelope'),
        ('末路径实际有效Counter，取3块之前','effective_last_path_counter'),
        ('path2chunk：每锚点Top-3之后','anchor_top3'),
        ('kwd2chunk：完整排名池，取30块之前','final_ranking_pool'),
        ('kwd2chunk：最终Top-30之后','selected_top30'),
        ('序列化后的最终Context（66题均已保存）','rendered_context')]
    for label,name in table:
        r=stages[name];lines.append(f"| {label} | {pct(r['macro_recall'])} | {r['gold_hits']}/162 | {r['complete_queries']}/66 |")
    lines += ['', f"原始组合来源包络平均含{stages['raw_combined_source_envelope']['average_document_count']:.2f}份文档，语料共{total_documents}份；"
        '其100%召回是宽泛的来源可用性，不代表精确检索或事实验证。关键的进一步证据是：'
        '**考虑原生首条关系来源、描述过滤、already_node缓存和末路径行为后的实际Counter，仍覆盖162/162次Gold引用。**'
        '所以本轮23+17次丢失不是仅凭宽泛图可达性推断，而是有与日志选块完全一致的Counter/排名见证。','',
        '原始Chunk向量结果在mini分支主要用于重合加权，不会自动与图选出的Chunk并集后送入LLM。'
        f"该分支本来命中的Gold中有{direct_final['direct_hit_final_miss']}次在最终Context缺失，"
        f"图分支另补回{direct_final['direct_miss_final_hit']}次该向量分支未命中的Gold；"
        f"还有{direct_final['direct_miss_final_miss']}次直接候选和最终Context都未命中，但它们在图分支有效Counter中已经存在。"
        '因此不能把直接Chunk检索的12.21个百分点缺口直接解释为整个系统不可恢复的初始检索缺口。','',
        '## 候选完整但最终Context不完整','',
        '| “候选完整”的操作定义 | 完整候选题数 | 后续变为不完整 | 占该候选完整组 | 占全部66题 |',
        '|---|---:|---:|---:|---:|']
    for label,name in [('直接Chunk向量Top-30','raw_direct_chunks'),('原始三分支来源包络','raw_combined_source_envelope'),
                       ('实际末路径有效Counter','effective_last_path_counter'),('每锚点Top-3后候选池','anchor_top3')]:
        r=trans[name];lines.append(f"| {label} | {r['candidate_complete_queries']} | {r['complete_to_incomplete']} | "
            f"{pct(r['fraction_candidate_complete'])} | {pct(r['fraction_all_queries'])} |")
    lines += ['', f"直接向量候选已完整但最后不完整的16题：{', '.join(trans['raw_direct_chunks']['query_ids'])}。",
        f"锚点候选完整但最终不完整的9题：{', '.join(trans['anchor_top3']['query_ids'])}。",
        f"最终不完整共30/66题（45.45%）；Top-30造成额外丢失涉及{len(mechanism_queries['kwd2chunk_top30'])}题，"
        '其中6题在Top-30之前已经不完整，所以“最终筛选发生丢失的15题”不等于“由完整变不完整的9题”。','',
        '## 40次遗漏的代码定位','',
        '| 机制 | Gold引用丢失 | 涉及题数 | 宏平均Recall下降 |', '|---|---:|---:|---:|',
        f"| 每锚点Top-3 | 23 | {len(mechanism_queries['path2chunk_per_anchor_top3'])} | {(1-stages['anchor_top3']['macro_recall'])*100:.2f}个百分点 |",
        f"| 最终Top-30 | 17 | {len(mechanism_queries['kwd2chunk_top30'])} | {(stages['anchor_top3']['macro_recall']-stages['selected_top30']['macro_recall'])*100:.2f}个百分点 |",'',
        f'1. **每锚点限3块。** {source_link(explicit3)}固定`max_chunks=3`，'
        f'{source_link(path3)}及非fallback分支的`count_dict.most_common(max_chunks)`只保留3个来源。'
        '本轮全部23次相关遗漏都有Gold来源在有效Counter内但排名>3的见证。计数相同的来源按Counter插入顺序取舍，'
        '没有检查所选3块是否构成问题所需的完整证据。', '',
        f'2. **最终限30块并按启发式分数聚合。** {source_link(finalcall)}将预算设为`top_k/2=30`，'
        f'{source_link(final30)}取`final_chunk.most_common(chunk_nums)`。分数来自实体名称向量Score、'
        '首候选加倍和首Chunk与向量Chunk重合时的十倍乘数；没有多跳证据完整性约束。'
        '全部17次相关遗漏都有原始排名>30的见证，完整排名前30与落盘选块完全相等。', '',
        '3. **没有显式图路径分数排序。** 原生`cal_path_score_list`、`edge_vote_path`计算类型/关系票数，'
        '但并不按路径分数排序；`path2chunk`的非fallback分支最终使用循环末次的`count_dict`，'
        '而不是已累计的`node_chunk_id`。这是现存实现行为；本轮没有修改它。'
        '本轮末路径的有效来源仍完整，所以不能把当前40次Gold遗漏都归因于这个已知实现问题或类型接口失配。', '',
        f'4. **Context序列化没有额外丢失。** {source_link(serialization)}写入完整已选Chunk，'
        f'{source_link(prompt_line)}直接格式化进system prompt。66题的CSV文本与所选Chunk序列逐项相等，'
        '没有发生选中Chunk存在、序列化Context反而缺失的样本。','',
        '每道问题每份Gold文档的阶段存在性、丢失机制、Counter排名或最终排名见证，均见 '
        '[evidence_lineage.json](evidence_lineage.json)；便于筛选的扁平版为[evidence_lineage.csv](evidence_lineage.csv)。','',
        '## Token Budget是否足够','',
        '**本轮证据损失是Chunk预算分配/选择造成，未发现token不足强制截断的证据。** '
        '对每题构造仅用于容量核查的Gold oracle：保留原Entities与问题，将Sources替换为该题全部Gold文档的全部索引Chunk。'
        '这是已知Gold后的离线容量上界示例，不是新的检索算法，也没有把它发送给LLM。','',
        '| 容量核查 | 全部66题 | 最终证据不完整的30题 |','|---|---:|---:|',
        f"| 全部Gold索引Chunk≤30块 | {b['gold_all_chunks_within_30']}/66 | {bf['gold_all_chunks_within_30']}/30 |",
        f"| Gold完整prompt代理长度不大于现有prompt | {b['gold_all_prompt_no_larger_than_current']}/66 | {bf['gold_all_prompt_no_larger_than_current']}/30 |",
        f"| Gold完整prompt+预留4096≤本地声明32768（代理token） | {b['gold_all_prompt_plus_4096_within_declared_32768']}/66 | {bf['gold_all_prompt_plus_4096_within_declared_32768']}/30 |",
        f"| 直接追加遗漏Gold后，prompt+4096≤32768（代理token） | {b['append_missing_prompt_plus_4096_within_declared_32768']}/66 | {bf['append_missing_prompt_plus_4096_within_declared_32768']}/30 |",
        f"| 假设Sources真的限4000，完整Gold Sources可放入 | {b['gold_all_sources_within_hypothetical_4000']}/66 | {bf['gold_all_sources_within_hypothetical_4000']}/30 |",'',
        f"全部Gold最多{b['full_gold_chunk_max']}块；完整Gold prompt为{b['full_gold_prompt_token_min']}–{b['full_gold_prompt_token_max']}个o200k代理token。"
        f"30个失败样本的完整Gold prompt仅{bf['full_gold_prompt_token_min']}–{bf['full_gold_prompt_token_max']}，"
        f"各自原prompt却为{bf['final_prompt_token_min']}–{bf['final_prompt_token_max']}。"
        '可见现有容量能容纳完整Gold，但原选择策略把容量分配给了其他内容。全局30块足够并不意味着每锚点3块限制自动允许完整Gold通过。','',
        f'`QueryParam.max_token_for_text_unit=4000`声明在[base.py:{text4000}](../../minirag/base.py#L{text4000})，'
        f'但当前mini Context构建函数未读取该字段，全部66题实际Sources均超过4000代理token。'
        f'真正执行的是[base.py:{node500}](../../minirag/base.py#L{node500})的500-token实体描述限制，'
        '它针对Entities表，不是Sources正文截断。若将来另行施加4000-token Sources硬限制，Q7、Q22、Q56的全部Gold索引Chunk不能原样全放入；'
        '这不是当前77.17%的成因。','',
        '`llm_model_max_token_size=32768`是本地字段声明，本mini链路没有将其作为输入截断规则或已确认的provider窗口；'
        '`max_tokens=4096`来自现有pilot的输出上限。上表32768/4096只作显式容量情景核查。'
        '所有本地长度均使用已校验缓存的o200k_base，不是Agnes精确计费token；6份真实回执的prompt_tokens与代理值不同。'
        '没有据此声称已验证全部66题的远端真实窗口或服务端内部截断行为。','',
        '## 实际发送给LLM的Context：严格区分观测范围','',
        '66题均有已构建的最终Context，但仅6题找到原版A组已返回的真实生成请求：Q0、Q4、Q5、Q16、Q19、Q46。'
        '逐份核对请求payload、原计划、payload哈希、A组trace哈希、完整system prompt和问题。'
        '**6/6份请求中的Context与原版clean trace完全相同，发送前没有额外证据丢失。**', '',
        f"这6题已发送Context的宏平均Recall={pct(s['actual_sent']['macro_recall'])}，全部Gold完整为2/6；"
        '它们是既有诊断抽样，不能替代全66题77.17%的总体数。其余60题实际发送阶段记N/A，'
        '没有为了补齐这一列重新调用LLM。客户端记录可证明发送的文本，不能证明模型内部有效注意或provider未做未披露的处理。','',
        '## 真实失败案例','']
    for qid in ['0','19','12','7']:
        case=cases[qid];r=case['query'];bb=r['budget']
        lines += [f'### Q{qid}', '',r['question'],'',
            f"原始直接Chunk候选Recall={pct(r['stages']['raw_direct_chunks']['recall'])}；"
            f"有效Counter={pct(r['stages']['effective_last_path_counter']['recall'])}；"
            f"锚点Top-3={pct(r['stages']['anchor_top3']['recall'])}；最终Context={pct(r['stages']['rendered_context']['recall'])}。",'']
        for item in case['gold_lineage']:
            if not item['final_missing']:continue
            witness=item['witnesses'][0]
            if item['loss_mechanism']=='kwd2chunk_top30':
                w=witness['gold_candidate'];cutoff=witness['cutoff']
                explanation=f"在最终完整排名中为第{w['rank']}，分数{w['score']:.6f}，第30名分数{cutoff['score']:.6f}；因此被Top-30排除。"
            else:
                best=min((w for w in item['witnesses']),key=lambda w:min(c['rank'] for c in w['gold_candidates']))
                rr=min(best['gold_candidates'],key=lambda v:v['rank'])
                explanation=f"在见证锚点`{best['anchor']}`的有效Counter中为第{rr['rank']}、分数{rr['score']}；所有见证锚点均未进入各自Top-3。"
                if len({v['score'] for v in best['selected']})==1 and best['selected'][0]['score']==rr['score']:
                    explanation+='其分数与被保留的3块相同，按原Counter插入顺序落选。'
            document=next(d for d in case['documents'] if d['doc_id']==item['doc_id'])
            excerpt=' '.join(document['content'].split())[:600]
            lines += [f"- **Gold `{item['timestamp']}`**：{explanation}",
                f"  原文：{', '.join(item['raw_paths'])}",f'  摘录：{excerpt}', '']
        lines += [f"容量核查：全部Gold共{bb['gold_all_chunk_count']}个索引Chunk，完整Gold prompt={bb['gold_all_prompt_tokens']}个代理token；"
            f"原最终prompt={bb['final_prompt_tokens']}。没有必须因总token容量丢弃这些Gold的迹象。",'']
        if qid=='0':
            lines += ['该题的真实A组回执确认发送的Context缺少7月1日天气延期文档；模型回答明确表示找不到天气导致工期变化的证据。'
                '这是原始输入缺失与回答表述对应的真实样本；本报告不把答案中出现Yes等同于完整回答正确。完整回执摘要保存在actual_sent.json。','']
        if qid=='7':
            lines += ['Q7原标注有8份支持文档；本报告按原标签计算，不声称8份都对回答逻辑不可替代。'
                '该题在两个筛选环节都发生遗漏，适合作为阶段混合损失案例。','']
    lines += ['## 复现','', '在仓库根目录运行：','', '```powershell',
        "$env:PYTHONHASHSEED='0'", "$env:PYTHONDONTWRITEBYTECODE='1'",
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/diagnose.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/verify_counter_replay.py',
        '& D:/Anaconda3/envs/minirag/python.exe experiments/h1_evidence_retention/make_report.py','```','',
        '输入均已有，分词器使用已校验的本地缓存；缺失/哈希变化/Counter或排名与原日志不符即中止。'
        '诊断器没有调用检索入口、embedding、LLM或索引写回。它从已记录的有序路径重建原生缓存状态及末次Counter，'
        '对所有锚点Top-3断言相等；最终排序执行的是从原源码AST加载的scorednode2chunk/kwd2chunk，'
        '仅回放已存在的锚点候选，并对原Top-30逐项断言相等。','',
        '产物：`per_query.csv/json`逐题阶段召回与容量；`evidence_lineage.csv/json`全部162次Gold引用及40次丢失见证；'
        '`rankings.json`原生最终完整排名；`cases.json`真实案例完整来源；`actual_sent.json`6份原版请求；'
        '`source_references.json`带行号的原源码片段；`native_counter_validation.json`为2题365个锚点的原生完整Counter重放验证；'
        '`manifest.json`输入SHA256与检查覆盖。','',
        '早期适配请求回执时，payload哈希的JSON空白约定和请求文件缺少response_truncated字段曾触发检查中止；'
        '已按原项目哈希函数和实际finish_reason处理，未用失败轮次生成统计。'
        '原生Counter验证首次已通过内容比对，但写回执时遇到路径str/Path类型差异，修正后重跑验证并成功保存。'
        '正式统计来自一次完成全部66题的诊断运行。','',
        '## 判断边界','',
        '**选B，而不是A或C：** 直接Chunk分支本身仍有漏召，但完整系统里这些Gold已进入原生有效Counter；'
        '当前最终遗漏可以逐条定位到之后的Top-3/Top-30，而非无法取得这些原文。'
        '这不表示初始候选精度已经理想：候选包络很宽、与问题无关的来源较多，可能加重后续选择压力。'
        '本结论定位的是当前77.17%文档覆盖的直接损失环节，不是跨数据集的通用优劣判断。','',
        '**没有选D的原因：** 66题的构建端观测完整，40次遗漏都有可复核排名见证，足以定位该瓶颈；'
        '实际LLM发送只有6题并不妨碍判断损失已发生在发送前。其余60题的发送和模型内部行为仍未观测。','',
        'Supporting Evidence为原Gold文档标签，存在标注冗余或事件日期不匹配的已知疑点（例如Q11）；'
        '本轮不重新定义Gold、不给出事实或句子级召回，也不以文档覆盖代替答案准确率。','']
    (OUT/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    output_paths=[p for p in OUT.iterdir() if p.is_file() and p.name!='checks.json']
    write('checks.json',dict(status='PASS',queries=66,gold_references=162,missing_references_with_rank_witness=40,
        input_hashes_verified=True,native_anchor_top3_matches=66,native_final_top30_matches=66,
        context_serialization_matches=66,actual_sent_context_matches=6,
        native_full_counter_validation_queries=2,native_full_counter_validation_anchors=sum(r['anchors_checked'] for r in counter_validation['receipts']),
        decision=s['decision'],
        output_sha256={p.name:digest(p) for p in output_paths}))
    print(json.dumps(dict(decision=s['decision'],mechanisms=s['loss_mechanisms'],
        complete_to_incomplete=trans['raw_direct_chunks'],budget_failures=bf),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
