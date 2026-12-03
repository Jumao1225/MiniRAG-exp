"""Read references only after all Gold-free selectors are sealed. Never edits selections."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import socket
import sys
sys.dont_write_bytecode=True
from local_stage1 import (ROOT,BASE,CACHE,FROZEN,read,write,sha,digest,canonical,
                         tokenizer_and_prompt,audit_reference,render)


def run(name):
    out=BASE/name
    seal=read(out/'selection_seal.json')
    assert seal['status']=='SEALED_BEFORE_REFERENCE_EVALUATION'
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    summary=read(out/'selection_summary.json')
    assert summary['status']=='PASS' and summary['queries']==637
    if (out/'evaluation_summary.json').exists():
        raise ValueError('Evaluation already exists; preserve completed evaluation')
    def no_network(*a,**kw):
        raise RuntimeError('Network disabled for evaluation')
    socket.socket.connect=no_network; socket.create_connection=no_network
    chunks=read(CACHE/'kv_store_text_chunks.json'); docs=read(CACHE/'kv_store_full_docs.json')
    queries=read(FROZEN/'queries.json')
    # This is the first reference access in the pipeline. Sealed selectors never
    # read these files or reviewer annotations.
    qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    mapping=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    encoder,prompt=tokenizer_and_prompt()
    token=lambda s:len(encoder.encode(s,disallowed_special=()))
    checked_tokens={}; rows=[]
    for q in queries:
        qid=str(q['id']); record=read(out/'contexts'/f'{qid}.json')
        old=read(FROZEN/'contexts'/f'{qid}.json')
        assert record['question']==q['question']
        assert record['methods']['G0']['context']==old['methods']['Hybrid']['context']
        prefix=old['methods']['Hybrid']['context'].split('-----Sources-----')[0]
        reference=audit_reference(qid,q,qa,mapping,docs,chunks)
        gold=set(reference['doc_ids']); methods={}
        for method,info in record['methods'].items():
            ids=info['selected_chunk_ids']; context=info['context']; key=digest(context+'\n'+q['question'])
            assert len(ids)==len(set(ids))<=30 and set(ids)<=set(record['candidate_chunk_ids'])
            assert render(prefix,ids,chunks)==context and digest(context)==info['context_sha256']
            if key not in checked_tokens:
                checked_tokens[key]=token(prompt.format(context_data=context,response_type='Multiple Paragraphs'))+token(q['question'])
            assert checked_tokens[key]==info['prompt_tokens']<=record['budget']
            found={chunks[c]['full_doc_id'] for c in ids} & gold
            methods[method]=dict(reference_recall=len(found)/len(gold) if gold else None,
                reference_complete=found==gold if gold else None,hit_doc_ids=sorted(found),missing_doc_ids=sorted(gold-found))
        rows.append(dict(qid=qid,type=q['type'],reference_status=reference['status'],methods=methods))
    groups={}
    for method in ['G0','G1','G2']:
        groups[method]={}
        for group in ['answerable_mapped','Multi','Single']:
            items=[r for r in rows if (group=='answerable_mapped' or r['type']==group)
                   and r['methods'][method]['reference_recall'] is not None]
            groups[method][group]=dict(n=len(items),macro_reference_recall=sum(r['methods'][method]['reference_recall'] for r in items)/len(items),
                reference_complete=sum(r['methods'][method]['reference_complete'] for r in items))
    paired={}
    for method in ['G1','G2']:
        paired[method]={}
        for group in ['answerable_mapped','Multi','Single']:
            items=[r for r in rows if (group=='answerable_mapped' or r['type']==group)
                   and r['methods'][method]['reference_recall'] is not None]
            complete_wins=[r['qid'] for r in items if r['methods'][method]['reference_complete'] and not r['methods']['G0']['reference_complete']]
            complete_losses=[r['qid'] for r in items if r['methods']['G0']['reference_complete'] and not r['methods'][method]['reference_complete']]
            paired[method][group]=dict(complete_wins=complete_wins,complete_losses=complete_losses,
                recall_up=[r['qid'] for r in items if r['methods'][method]['reference_recall']>r['methods']['G0']['reference_recall']],
                recall_down=[r['qid'] for r in items if r['methods'][method]['reference_recall']<r['methods']['G0']['reference_recall']])
    # Audit witness retention separately; these development annotations never
    # enter a selector or become global proof/support gold.
    audit=read(BASE/'stage1_v1/source_audit_20.json')
    witness_rows=[]; development=[]
    for case in audit['rows']:
        selected=read(out/'contexts'/f"{case['qid']}.json")
        for fact in case['facts']:
            witnesses={w['source_chunk_id'] for w in fact['witnesses']}
            witness_rows.append(dict(qid=case['qid'],assertion_id=fact['assertion_id'],event_label=fact['event_label'],
                reference_issue_candidate=case['reference_issue_candidate'],
                retained={m:bool(witnesses & set(v['selected_chunk_ids'])) for m,v in selected['methods'].items()}))
        trace=read(out/'traces'/f"{case['qid']}.json")
        chosen=trace['G2']['chosen_group']
        development.append(dict(qid=case['qid'],question=case['question'],diagnosis=case['source_review_note'],
            chosen_group=chosen,G0_tokens=selected['methods']['G0']['prompt_tokens'],G2_tokens=selected['methods']['G2']['prompt_tokens'],
            reference_metrics=next(r['methods'] for r in rows if r['qid']==case['qid'])))
    verification=dict(status='PASS',queries=637,logical_contexts=1911,unique_token_checks=len(checked_tokens),
        pool_membership=True,unique_chunks=True,max_chunks=30,exact_prompt_budgets=True,unchanged_prefix_and_template=True,
        G0_matches_frozen_Hybrid=True,G1_G2_identical=summary['G1_G2_identical'],
        selections_unchanged_after_reference_evaluation=all(sha(out/p)==h for p,h in seal['files_sha256'].items()),
        forbidden_selection_input_reads=read(out/'selection_input_manifest.json')['forbidden_input_reads'],
        network_calls=0,model_forward_passes=0,new_answers=0,
        new_ACC=None,new_fully_supported_rate=None,new_correct_and_fully_supported_rate=None)
    assert verification['selections_unchanged_after_reference_evaluation']
    evaluation=dict(status='COMPLETE_LOCAL_RETRIEVAL_ONLY',groups=groups,paired=paired,
        reference_unresolved_qids=[r['qid'] for r in rows if r['reference_status']=='unresolved_reference'],
        witness_retention={m:sum(r['retained'][m] for r in witness_rows) for m in ['G0','G1','G2']},
        witness_total=len(witness_rows),witness_rows=witness_rows,development_cases=development,rows=rows,
        metric_note='Auxiliary reference-document and development-witness retention. Neither is semantic support, proof validity or ACC. Full637 includes old development data and duplicate/related questions.')
    write(out/'evaluation_summary.json',evaluation)
    write(out/'verification.json',verification)
    md=['# 来源记录图与自动约束组装：全637题本地实验','',
        '## Material Passport','',
        '- 日期：2026-10-27；academic-research-suite / experiment-agent。',
        '- 状态：自动选择、与选择分离的参考评价和预算核验已完成；没有新答案或新ACC。',
        '- 选择器未读取Gold、旧评分、回答或20题人工/AI注释。全部选择封存后才运行此评价程序。',
        '- 来源记录图保留原文、Chunk、文档、说话者表面名称、消息日期；不自动确认实体同一性或事件同一性。','',
        '## 1. 实际执行范围','',
        f"- 全637题，解析规则触发{summary['activated']}题，实际装入候选组{summary['applied']}题；{summary['changed']}题Context变化，其中{summary['chunk_set_changed']}题Chunk集合变化。",
        f"- G1完整共同池扫描，G2倒排索引访问；{summary['G1_G2_identical']}/637题最终Context完全一致。两者共享原文与规则，不能宣称提前融合质量更好。",
        f"- 自动来源记录{summary['source_records']}条；全部1911份新/对照Context满足共同池、唯一性、30块上限与精确逐题Bq。",
        '- 日期与状态仅是候选提示；query slot匹配不是已验证的完整证明。未添加新Reader提示词。','',
        '## 2. 辅助检索结果','',
        'Single只有505题可映射参考；Q297参考损坏。Null65无参考文档，均保留在全637问答分母中。下表不是ACC。','',
        '|方法|Multi宏召回|Multi完整|Single宏召回|Single完整|可映射571题宏召回|',
        '|---|---:|---:|---:|---:|---:|']
    for method,label in [('G0','G0 冻结Hybrid'),('G1','G1 同信息强后修复'),('G2','G2 来源图预索引组装')]:
        m=groups[method]['Multi']; s=groups[method]['Single']; a=groups[method]['answerable_mapped']
        md.append(f"|{label}|{m['macro_reference_recall']:.2%}|{m['reference_complete']}/66|{s['macro_reference_recall']:.2%}|{s['reference_complete']}/505|{a['macro_reference_recall']:.2%}|")
    md += ['', '## 3. 配对变化','']
    for group in ['Multi','Single','answerable_mapped']:
        p=paired['G2'][group]
        md.append(f"- {group}：完整题恢复{len(p['complete_wins'])}题（{p['complete_wins']}）；退化{len(p['complete_losses'])}题（{p['complete_losses']}）。")
    md += ['', '## 4. 已有45条开发见证的保留检查','',
        f"G0 {evaluation['witness_retention']['G0']}/45；G1 {evaluation['witness_retention']['G1']}/45；G2 {evaluation['witness_retention']['G2']}/45。这是开发见证是否在Sources内，不能当作完整支持率。",'']
    for case in development:
        if case['qid'] not in ['0','3','10','29','38','49','55','61','625']:
            continue
        ids=case['chosen_group']['chunk_ids'] if case['chosen_group'] else []
        md += [f"### Q{case['qid']}",'',case['question'],'',
            f"- 组装Chunk：`{ids}`；Prompt tokens：{case['G0_tokens']} → {case['G2_tokens']}。",
            f"- 既有源文审计：{case['diagnosis']}"]
        if case['chosen_group']:
            for w in case['chosen_group']['witnesses']:
                md.append(f"- 候选原文（语义未独立核验）：`{w['chunk_id']}`：{w['quote']}")
    md += ['', '## 5. 结论口径','',
        '当前实验检验的是固定候选、预算和生成模板下的自动候选组装。参考召回升降都不足以推出答案质量改变；新的日期/状态提示也可能选错事件实例。'
        'G1/G2同信息同规则的相等结果是执行方式等效，不能作为新融合算法独立优越性的证据。',
        '',
        '这批结果属于已看过数据上的一次冻结探索。没有根据新分数搜索参数；不对重复问题或共享文档作独立样本显著性主张。'
        '如发生退化，应先解释逐题选择机制，不能把负结果隐藏或自动调到超过旧分数。',
        '', '## 6. 端到端状态','',
        '- 新ACC：未计算。新完整支持率：未计算。新正确且完整支持率：未计算。',
        '- 历史Hybrid 89.01%仍是历史同源自动评分结果，不当作本版新分数。',
        '- 需要在相同Reader、Prompt、参数及评价规则下为变更Context生成新答案；本轮未发出任何远程请求。',
        '', '## 7. 复跑','', '```powershell',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_constraint_selector.py -v',
        'python experiments/evidence_preserving_fusion_20261027/run_constraints.py --run constraints_v2',
        'python experiments/evidence_preserving_fusion_20261027/evaluate_constraints.py --run constraints_v2',
        '```','',
        '现有目录不覆盖。冻结规则见CONSTRAINT_PROTOCOL_V1.md；逐题Context、原文trace、输入哈希、封存与预算校验均保留。']
    (out/'REPORT.md').write_text('\n'.join(md),encoding='utf-8')
    print(canonical(dict(status=evaluation['status'],groups=groups,paired=paired,
        witness_retention=evaluation['witness_retention'],verification=verification)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--run',required=True)
    run(parser.parse_args().run)
