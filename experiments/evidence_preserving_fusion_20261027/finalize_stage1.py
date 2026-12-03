"""Verify local artifacts, export record-preserving views, and summarize measured limits."""
from __future__ import annotations
from collections import defaultdict
import json
import re
import socket
import sys
from pathlib import Path
sys.dont_write_bytecode = True
from local_stage1 import (ROOT, BASE, CACHE, FROZEN, TAPES, read, write, jsonl,
                          canonical, digest, sha, tokenizer_and_prompt, render)
sys.path.insert(0, str(ROOT/'research/graph_replay'))
from runtime import load_runtime


def immediate(coroutine):
    try:
        yielded = coroutine.send(None)
    except StopIteration as result:
        return result.value
    coroutine.close()
    raise RuntimeError(f'Unexpected I/O: {yielded!r}')


def main():
    def no_network(*args, **kwargs):
        raise RuntimeError('Offline audit: networking disabled')
    socket.create_connection=no_network; socket.socket.connect=no_network
    out=BASE/'stage1_v1'
    assert read(out/'verification.json')['status']=='PASS'
    old_manifest=read(out/'inputs_manifest.json')
    assert all(sha(ROOT/path)==value for path,value in old_manifest['input_sha256'].items())
    inventory=read(out/'extraction_inventory.json')
    packs={p.stem:read(p) for p in sorted((TAPES/'extractions').glob('*.json'))}
    env=load_runtime(TAPES/'source')
    parsed_count=0
    for cid,pack in packs.items():
        parsed={'entities':[],'relations':[]}
        text=''.join(call['response'] for call in pack['calls'])
        records=env['split_string_by_multi_markers'](text,[env['PROMPTS']['DEFAULT_RECORD_DELIMITER'],env['PROMPTS']['DEFAULT_COMPLETION_DELIMITER']])
        for text_record in records:
            match=re.search(r'\((.*)\)',text_record)
            if not match:
                continue
            attrs=env['split_string_by_multi_markers'](match.group(1),[env['PROMPTS']['DEFAULT_TUPLE_DELIMITER']])
            row=immediate(env['_handle_single_entity_extraction'](attrs,cid))
            if row is not None:
                parsed['entities'].append(row); continue
            row=immediate(env['_handle_single_relationship_extraction'](attrs,cid))
            if row is not None:
                parsed['relations'].append(row)
        for kind in ('entities','relations'):
            stripped=[{k:v for k,v in r.items() if k not in ('record_id','observations')} for r in pack[kind]]
            assert parsed[kind]==stripped,(cid,kind,'raw_response_parse_mismatch')
            for index,row in enumerate(pack[kind]):
                expected='record-'+digest(canonical([cid,kind,index,stripped[index]]))
                assert expected==row['record_id']
            parsed_count+=len(stripped)
    native=read(BASE/'binding_replay_seed0_v2/native_graph.json')
    entity_records=defaultdict(list); relation_records=[]
    for pack in packs.values():
        for row in pack['entities']:
            entity_records[row['entity_name']].append(row)
        relation_records.extend(pack['relations'])
    # These views use the independent 241-chunk tape, not the current full graph.
    # G1's lookup and G2's view intentionally have exactly the same records.
    views=out/'replay_views'
    write(views/'late_repair_record_index.json',dict(
        scope='241_chunk_independent_extraction_tape_only',
        records_available_to_both_methods=True,
        entity_records=dict(entity_records), relation_records=relation_records))
    write(views/'assertion_multigraph.json',dict(
        directed=True,multigraph=True,scope='241_chunk_independent_extraction_tape_only',
        entity_nodes=[dict(entity_id=k,records=entity_records.get(k,[]),
            unknown_if_relation_only=not bool(entity_records.get(k))) for k in sorted(native['nodes'])],
        edges=relation_records,semantic_support='unreviewed_recorded_LLM_outputs',
        event_identity='not_inferred',direction='extraction_endpoint_order_not_semantically_verified'))
    assert len(native['nodes'])==898 and len(native['edges'])==1613 and len(relation_records)==2432
    # Verify reviewer witnesses again, independently of the reviewer artifact writer.
    chunks=read(CACHE/'kv_store_text_chunks.json'); docs=read(CACHE/'kv_store_full_docs.json')
    review=read(out/'source_audit_20.json')
    for case in review['rows']:
        selected=set(read(FROZEN/'contexts'/f"{case['qid']}.json")['methods']['Hybrid']['selected_chunk_ids'])
        for fact in case['facts']:
            for witness in fact['witnesses']:
                source=chunks[witness['source_chunk_id']]
                assert source['full_doc_id']==witness['source_doc_id']
                assert source['content'][witness['start']:witness['end']]==witness['raw_quote']
                assert fact['fragment'] in witness['raw_quote']
            assert fact['present_in_hybrid_sources']==any(w['source_chunk_id'] in selected for w in fact['witnesses'])
    # A labeled oracle replacement only tests if Q0's missing weather witness fits.
    # It is never a deployed selector or new answer/accuracy result.
    encoder,prompt=tokenizer_and_prompt()
    q0=read(FROZEN/'contexts/0.json')
    prefix=q0['methods']['Hybrid']['context'].split('-----Sources-----')[0]
    count=lambda ids:len(encoder.encode(prompt.format(context_data=render(prefix,ids,chunks),response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q0['question'],disallowed_special=()))
    case0=next(r for r in review['rows'] if r['qid']=='0')
    weather=next(f for f in case0['facts'] if f['event_label']=='weather_postponement')['witnesses'][0]['source_chunk_id']
    notice=next(f for f in case0['facts'] if f['event_label']=='maintenance_notice')['witnesses'][0]['source_chunk_id']
    original=list(q0['methods']['Hybrid']['selected_chunk_ids'])
    selected=list(original); removed=[]
    assert weather not in selected and notice in selected
    selected.append(weather)
    while len(selected)>30 or count(selected)>q0['budget']:
        drop=next(c for c in reversed(selected) if c not in (weather,notice))
        selected.remove(drop); removed.append(drop)
    assert count(selected)<=q0['budget'] and weather in selected and notice in selected
    counter=dict(qid='0',kind='oracle_budget_feasibility_probe_not_a_method',budget=q0['budget'],
        original_prompt_tokens=count(original),original_chunk_count=len(original),
        weather_chunk=weather,maintenance_chunk=notice,removed_chunk_ids=removed,
        counterfactual_prompt_tokens=count(selected),counterfactual_chunk_count=len(selected),
        selected_chunk_ids=selected,network_calls=0,new_answer=None,new_acc=None,
        warning='Reviewer identified the missing evidence; this is not a Gold-free selection algorithm or evidence of fusion causality.')
    write(out/'q0_budget_counterfactual.json',counter)
    replay=read(out/'frozen_replay.json')
    metrics=[read(BASE/f'binding_replay_seed{s}_v2/metrics.json') for s in range(3)]
    assert all(m['probes']==260 and m['G1_G2_identical'] for m in metrics)
    reference=read(out/'reference_retrieval_metrics.json')
    consumed=set(ROOT/p for p in old_manifest['input_sha256'])
    consumed.update([FROZEN/'private_review_key.json', ROOT/'dataset/LiHua-World/qa/query_set.json',
        ROOT/'experiments/motivation_audit/support_mapping.json',
        ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json',
        TAPES/'manifest.json', ROOT/'research/graph_replay/runtime.py'])
    for directory in [FROZEN/'retrieval_inputs', FROZEN/'ce_scores',
                      ROOT/'experiments/h3_selectors/runs/v1/inputs',
                      TAPES/'extractions', TAPES/'imports', TAPES/'http_capture/requests', TAPES/'approved_probe']:
        consumed.update(p for p in directory.glob('*.json') if p.is_file())
    consumed.update(p for p in (TAPES/'source').glob('*.txt'))
    consumed.update(ROOT/r['saved_hybrid_answer']['response_path'] for r in review['rows'])
    write(out/'consumed_inputs_manifest.json',dict(
        timing='Hashes taken at completion; before/after equality separately established for the protected 653 files.',
        sha256={str(p.relative_to(ROOT)):sha(p) for p in sorted(consumed)}))
    # Read-only truth/eligibility audit, no hypothesis significance claims.
    validity_checks=dict(estimand='binding retention probes and source-case diagnosis; no new ACC',
        design='post-hoc exploratory, purposive 20-case source review',
        confounding='independent extraction batch separated from current graph; strong late repair receives same records',
        independence='20 questions overlap events/documents; three seeds are sensitivity checks, not independent samples',
        selection_bias='known counterexamples intentionally included; no natural error prevalence estimated',
        multiple_testing='no inferential tests or significance claims',
        uncertainty='semantic review is single AI; five reference issue candidates await independent review',
        missingness='275 chunks have no verified tape; Q297 reference unresolved for retrieval only',
        denominator='all 637 retained for QA; 571 mapped answerable for auxiliary reference recall',
        causal_scope='record-level controlled replay does not establish natural QA fusion-caused errors',
        metric_scope='no equivalence of recall, quote matching, source binding, semantic support and ACC')
    write(out/'validity_checks.json',validity_checks)
    report=['# 图谱融合本地阶段一：执行与证据核查报告','',
        '## Material Passport','',
        '- 日期：2026-10-27；academic-research-suite / experiment-agent，本地执行与源文核查。',
        '- 状态：下面列出的来源核验、冻结回放、机制探针和20题开发核查已执行。',
        '- 未执行：完整的事件语义G1/G2选择器、新答案生成、独立双评审与新ACC。',
        '- 远程API调用0，本地模型前向0；仅新增隔离实验文件，业务代码、源缓存和旧结果保持不变。','',
        '## 1. 结论','',
        '来源配对丢失确实能排除对应源文；但本轮强后修复与提前保留记录同样恢复全部构造探针。'
        '当前结果支持保存断言绑定的必要性，没有证实新融合机制优于强后修复。20题核查也没有建立自然问答错误由图融合单独造成的因果证据。'
        '这不是证明融合永远无效，而是本轮不具备冻结新方法并宣称其ACC提升的证据。','',
        '## 2. 找到了什么来源记录','',
        '- 主/另一底座的LLM缓存均为空；已检查的索引日志未发现逐实体/关系响应记录。检索范围见 extraction_inventory.json，不宣称穷尽整个Git历史。',
        '- 找到241份同源文历史抽取包，占当前516个Chunk的46.71%；275个Chunk没有这类经过验证的记录。',
        f'- 逐包核验文本SHA-256、源码快照、原始响应回执与重新解析结果；重解析的{parsed_count:,}条记录均与已保存结构一致。',
        '- 这些包含2,192条实体记录、2,432条关系记录，属于独立抽取批次。与当前图同时匹配图键、描述和来源的只有11条实体记录、14条关系记录；不能把整批记录当当前图的原始构图谱系。',
        '- 全516个Chunk建立6,207条可精确定位的源文行记录。字符位置100%通过校验；行记录不等于已经完成了语义关系/事件抽取。',
        '- 导出独立批次的898节点/2,432断言有向多重图，以及同信息的后修复记录索引；原聚合回放为898节点/1,613边。边数增加表示独立断言被保留，不是推理质量提升。','',
        '## 3. 全量冻结回放','',
        '- 全部637题的Original/TinyBERT/Hybrid共1,911份Context、Chunk顺序、哈希及token数均精确一致；逐题预算和30块上限均通过。',
        '- 下面仅为辅助的参考文档召回，既不是ACC，也不是语义完整证明率。Single有一题Q297参考字段损坏，因此可映射Single为505题；问答分母仍保留637。','',
        '|历史方法|Multi宏召回|Multi参考文档完整|Single宏召回|Single参考文档完整|',
        '|---|---:|---:|---:|---:|']
    for method in ('Original','TinyBERT','Hybrid'):
        multi=reference['groups'][method]['Multi']; single=reference['groups'][method]['Single']
        report.append(f"|{method}|{multi['macro_reference_recall']:.2%}|{multi['reference_complete_count']}/66|{single['macro_reference_recall']:.2%}|{single['reference_complete_count']}/505|")
    report += ['', '## 4. 真实抽取记录上的受控绑定探针','',
        '用同一241份历史抽取记录调用冻结的原生合并函数，得到15个满足位置筛选条件的实体组与12个关系组。'
        '用每段已抽取描述构造自身查询，共260个探针；查询不是原始问答，分母不能写成260道自然QA。'
        '原生描述相似度函数与k=max(5,floor(n/2))固定。各组最多取同样k个来源。', '',
        '|Python hash seed|展平位置映射保留来源|强后修复记录回查|提前保留记录|',
        '|---|---:|---:|---:|']
    for m in metrics:
        report.append(f"|{m['seed']}|{m['G0_retained']}/260（{m['G0_retained']/260:.2%}）|260/260|260/260|")
    report += ['',
        '后两者提供相同记录、采用相同顺序，输出一致是设计中的等效对照。100%是描述自查询的来源保留率，不是语义正确率、Gold Recall、ACC或新算法优势。三次seed不是三个独立数据集。',
        '', '## 5. 20题源文核查','',
        '- 12 Multi、6 Single、2 Null；45条事实见证的原文及字符位置全部核验。单个原生AI查看源文和旧回答完成，不冒充独立人工双盲。',
        '- 18道可回答题中，17道已入选全部参考文档；Q0缺天气延期文档。文档覆盖不自动保证所有关键句均在分块中，也不保证模型正确推理。',
        '- Q10：跨3月和6月的时间比较，被回答成6月同轮对话内部先后。Q49：跨日期午晚餐比较被加上局部响应条件。Q55：明确指定3月1日，回答却使用1月30日。Q61：日期齐全却把2月25日与3月3日先后说反。',
        '- Q29提供已到达/事后照片的证据，不应继续拿当前版本当“仅有计划就答完成”的失败案例；Q41同样有展览后回顾。',
        '- 五项参考口径疑点：Q22存在多次Jaime讨论；Q38预约安装不能确定精确完成时刻；Q63 dinner对应lunch参考；Q100邀请消息17:00与约定19:00不同；Q625源文明示尺寸却标Null。全部待独立复核，不重写旧评分。',
        '- Q625的150 cm × 120 cm证据已在当前Hybrid Context内。存在参考标签问题，不等于所有Null题有问题。',
        '', '## 6. Q0定位：30块截断与预算可行性','',
        f"- 原Hybrid为{counter['original_chunk_count']}块、{counter['original_prompt_tokens']} tokens，Bq={counter['budget']}，尚余{counter['budget']-counter['original_prompt_tokens']} tokens。",
        '- 含天气延期原句的Chunk在共同池内，Global排名45、TinyBERT排名48、Hybrid排序45；未入选。另一个同文档片段只有后续闲聊，不能将它当核心延期句的等价证据。',
        f"- 以审计者已知证据作Oracle替换，移除{len(removed)}块、加入延期Chunk后为{len(selected)}块、{count(selected)} tokens，仍在同一Bq内。",
        '- 这说明本题存在同预算下可行的证据替换，上限30与排序均需关注；不说明一个Gold-free融合算法已自动选到它，也不证明源配对错乱是根因。',
        '', '## 7. 执行边界与下一步决定','',
        '本轮完成了阶段一的可恢复性清点、全量冻结复现、受控绑定回放与20题源文审计。'
        '完整事件语义G1/G2的637题选择对照仍未运行：缺的是当前图完整谱系与可自动核实的事件绑定，而不是等待远程API。'
        '本计划预设在没有强对照差异时不扩大付费生成，因此本轮停在证据核查，不报告新ACC。',
        '',
        '建议首先将候选方法限定为“显式日期/事件状态约束的证据组装”，在开发样本上实现自动源文见证与同信息强后修复。'
        '若两组仍相同，研究贡献应转向表示完整性/效率或错误评测，而不能把普通配对修复包装成新的融合算法。'
        'LiHua是多文档个人记忆，未据此验证独立多源KG的实体对齐泛化。',
        '', '## 8. 产物与复跑','',
        '- `stage1_v1/extraction_inventory.json`：逐包核验及搜索范围。',
        '- `stage1_v1/recovered_extraction_records.jsonl`、`source_spans.jsonl`：恢复记录、原文行与未知状态。',
        '- `stage1_v1/frozen_replay.json`：全637、三方法逐题复现。',
        '- `stage1_v1/SOURCE_AUDIT_20.md`、`source_audit_20.json`：问题、来源见证、诊断与已有回答。',
        '- `binding_replay_seed{0,1,2}_v2/metrics.json`、`probes.jsonl`：机制测量。',
        '- `stage1_v1/replay_views/`：后修复记录索引与保真断言图。',
        '- `stage1_v1/q0_budget_counterfactual.json`：明确标为Oracle的预算检查。',
        '- `stage1_v1/completion_verification.json`：最终完整性核对；新ACC为null。',
        '',
        'Windows的asyncio为内存协程创建本地socket对，被离线网络禁止检查拦下。初次失败日志目录保留；修复为直接驱动无I/O的内存协程，并在独立v2目录运行，没有放开网络或改动业务代码。',
        '', '```powershell',
        '# 新运行名；已有目录不会覆盖。全量回放本机实测约9分钟。',
        'python experiments/evidence_preserving_fusion_20261027/local_stage1.py --run stage1_v2',
        '$env:PYTHONHASHSEED = "0"',
        'python experiments/evidence_preserving_fusion_20261027/binding_replay.py --seed 0 --out-name binding_replay_seed0_v3',
        '```',
        '', '所有数量均来自已保存本地产物；没有把机制探针、Gold召回或已有ACC当新方法的ACC。']
    (BASE/'STAGE1_REPORT.md').write_text('\n'.join(report),encoding='utf-8')
    completion=dict(status='PASS_COMPLETED_SCOPED_SOURCE_AND_BINDING_AUDIT',
        protected_input_files=len(old_manifest['input_sha256']),protected_inputs_unchanged=True,
        recorded_packs_verified_and_reparsed=len(packs),parsed_records=parsed_count,
        selector_queries_replayed=637,contexts_exact_match=1911,source_spans=6207,
        development_cases=20,reviewer_witness_facts=45,independent_human_review=False,
        seeds=[m['seed'] for m in metrics],probe_counts=[m['probes'] for m in metrics],
        G1_G2_record_binding_equivalence=True,
        new_semantic_G1_G2_full637_status='NOT_RUN_NO_VERIFIED_AUTOMATIC_EVENT_BINDING',
        new_answers=0,new_acc=None,network_calls=0,model_forward_passes=0,
        q0_oracle_replacement_within_budget=True,
        worker_processes_remaining=False,
        script_sha256={p.name:sha(p) for p in BASE.glob('*.py')})
    write(out/'completion_verification.json',completion)
    print(json.dumps(completion,ensure_ascii=False))


if __name__=='__main__':
    main()
