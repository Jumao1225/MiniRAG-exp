"""Offline source-scope delivery: baseline drift, paired contrasts and efficiency."""
from __future__ import annotations
from collections import Counter
import csv,hashlib,json,sys
from pathlib import Path
sys.dont_write_bytecode=True
import source_scope_acc as trial

app=trial.app;RUN=trial.OUT;BASE=trial.BASE


def main():
    assert app.ev.read(RUN/'completion_verification.json')['status']=='PASS_FULL637_SOURCE_SCOPE'
    assert app.ev.read(RUN/'prospective_design_verification.json')['status']=='PASS_PROSPECTIVE_SOURCE_SCOPE_DESIGN'
    final=app.ev.read(RUN/'final_comparison.json');cohort=set(app.ev.read(RUN/'protocol.json')['cohort_qids'])
    pairs=app.ev.read(RUN/'paired_cases.json')['rows'];pairmap={r['qid']:r for r in pairs}
    gplan=app.ev.read(RUN/'generation_plan.json')['jobs'];jobs={(j['query_id'],j['method']):j for j in gplan}
    historical_jobs={j['query_id']:j for j in app.ev.read(trial.CURRENT/'generation_plan.json')['jobs'] if j['method']=='TypedJoin'}
    historical_rows={r['query_id']:r for r in app.ev.read(trial.CURRENT/'evaluation_summary.json')['rows'] if r['method']=='TypedJoin'}
    predictions=app.ev.read(RUN/'predictions.json');pred={(r['qid'],r['method']):r for r in predictions}
    positions=app.ev.read(trial.SELECTED/'scope_position_audit.json')['rows'];positionmap={r['qid']:r for r in positions}
    raw=[];detailed=[];efficiency={m:[] for m in trial.METHODS};drift=[]
    for qid in sorted(cohort,key=int):
        ctx=app.ev.read(RUN/'contexts'/(qid+'.json'));trace=app.ev.read(trial.SELECTED/'traces'/(qid+'.json'))
        target=set(trace['target_chunk_ids'])
        assert target<=set(ctx['methods']['Current']['selected_chunk_ids'])
        assert target==set(ctx['methods']['DocScope']['selected_chunk_ids'])==set(ctx['methods']['StrictScope']['selected_chunk_ids'])
        prefix=ctx['methods']['Current']['context'].split('-----Sources-----')[0]
        assert ctx['methods']['DocScope']['context'].split('-----Sources-----')[0]==prefix
        assert ctx['methods']['StrictScope']['context'].startswith('-----Sources-----')
        doc_sources=app.ev.sources_from_context(ctx['methods']['DocScope']['context'])[1]
        strict_sources=app.ev.sources_from_context(ctx['methods']['StrictScope']['context'])[1]
        assert doc_sources==strict_sources
        row=dict(qid=qid,question=ctx['question'],target_doc_id=trace['allowed_doc_ids'][0],
            target_already_first=positionmap[qid]['target_positions_in_current']==list(range(len(target))))
        for method in trial.METHODS:
            j=jobs[(qid,method)];rec=app.ev.valid_receipt(RUN/'responses'/(j['payload_sha256']+'.json'),j);assert rec is not None
            rating=pairmap[qid][method];r=pred[(qid,method)]
            assert rec['answer']==r['answer']
            row[method+'_task']=rating['task_verdict'];row[method+'_support']=rating['support_verdict']
            row[method+'_prompt_tokens_o200k']=ctx['methods'][method]['prompt_tokens']
            raw.append({**r,'context_sha256':ctx['methods'][method]['context_sha256'],
                'request_started_utc':rec['started_utc'],'actual_sources':app.ev.sources_from_context(ctx['methods'][method]['context'])[1]})
            usage=rec.get('usage') or {}
            efficiency[method].append(dict(prompt_tokens=usage.get('prompt_tokens'),completion_tokens=usage.get('completion_tokens'),
                response_seconds=rec.get('elapsed_seconds'),o200k_prompt_tokens=ctx['methods'][method]['prompt_tokens']))
        detailed.append(row)
        h=historical_jobs[qid];j=jobs[(qid,'Current')]
        assert h['payload']==j['payload'] and h['payload_sha256']==j['payload_sha256']
        old=app.ev.valid_receipt(trial.CURRENT/'responses'/(h['payload_sha256']+'.json'),h)
        new=pred[(qid,'Current')];oldrating=historical_rows[qid]['rating']['rating'];rating=pairmap[qid]['Current']
        drift.append(dict(qid=qid,answer_byte_identical=old['answer']==new['answer'],
            historical_task=oldrating['task_verdict'],current_task=rating['task_verdict'],
            historical_support=oldrating['support_verdict'],current_support=rating['support_verdict']))
    app.ev.write(RUN/'intervention_answers.json',raw)
    with (RUN/'paired_intervention.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(detailed[0]));w.writeheader();w.writerows(detailed)
    app.ev.write(RUN/'historical_control_drift.json',dict(rows=drift,n=len(drift),
        changed_answer_count=sum(not r['answer_byte_identical'] for r in drift)))
    primary=['Current_to_DocScope','Current_to_StrictScope'];holm={};previous=0.0
    for i,key in enumerate(sorted(primary,key=lambda k:final['pairs'][k]['mcnemar_exact_two_sided'])):
        adjusted=max(previous,min(1.0,(len(primary)-i)*final['pairs'][key]['mcnemar_exact_two_sided']))
        holm[key]=adjusted;previous=adjusted
    resources={}
    for method,items in efficiency.items():
        resources[method]={}
        for metric in ['prompt_tokens','completion_tokens','response_seconds','o200k_prompt_tokens']:
            known=[r[metric] for r in items if isinstance(r[metric],(int,float))]
            resources[method][metric]=dict(available_n=len(known),n=len(items),mean=sum(known)/len(known) if known else None,
                total=sum(known) if known else None)
    subgroups={}
    for target_first in [True,False]:
        ids=[r['qid'] for r in detailed if r['target_already_first']==target_first]
        name='target_already_first' if target_first else 'target_not_first'
        subgroups[name]=dict(n=len(ids),qid=ids,methods={})
        for method in trial.METHODS:
            items=[pairmap[qid][method] for qid in ids]
            subgroups[name]['methods'][method]=dict(correct=sum(r['task_verdict']=='correct' for r in items),
                fully_supported=sum(r['support_verdict']=='fully_supported' for r in items))
    attempts=Counter();usage=Counter()
    for folder in ['attempts','attempt_history']:
        for path in (RUN/folder).rglob('*.json'):
            receipt=app.ev.read(path)
            if not receipt.get('started_utc'):continue
            attempts[receipt.get('kind','unknown')]+=1
            for key,value in (receipt.get('usage') or {}).items():
                if isinstance(value,(int,float)):usage[key]+=value
    supplement=dict(status='PASS_SOURCE_SCOPE_SUPPLEMENT',primary_holm_adjusted_p=holm,resources=resources,
        structural_subgroups=subgroups,recorded_request_attempts=dict(attempts),recorded_usage=dict(usage),price='unknown',
        historical_control_changed_answers=sum(not r['answer_byte_identical'] for r in drift),new_API_calls_by_analysis=0)
    full_prompt_totals=Counter()
    for path in (RUN/'contexts').glob('*.json'):
        context=app.ev.read(path)
        for method in trial.METHODS:
            full_prompt_totals[method]+=context['methods'][method]['prompt_tokens']
    supplement['full637_local_o200k_prompt_totals']=dict(full_prompt_totals)
    supplement['full637_local_prompt_reduction_vs_current']={m:1-full_prompt_totals[m]/full_prompt_totals['Current'] for m in trial.METHODS}
    support_audit=app.ev.read(RUN/'judge_label_consistency_audit.json')
    supplement['known_support_label_contradiction']=support_audit
    app.ev.write(RUN/'supplementary_analysis.json',supplement)
    lines=['# 来源范围约束：完整结果、同期对照与资源统计','', '## Material Passport','',
        '- 全637题、三组均已完成；18题三组同期重新请求生成并在新namespace同批评审，其余619题共享有效回执。',
        '- 历史缓存Current为569/637（89.32%）；下表Current是本轮重跑控制，算法效果以本轮组间差异为准。',
        '- 同源自动评分及严格源文span解码，不是独立人工金标准。','',
        '|本轮方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for method in trial.METHODS:
        g=final['groups'][method]['all'];c=g['counts'];r=g['rates']
        lines.append(f"|{method}|{c['correct']}/637|{r['correct']:.2f}%|{c['fully_supported']}/637|{r['fully_supported']:.2f}%|{c['joint']}/637|{r['joint']:.2f}%|")
    lines += ['', '**主要结论：两种来源约束均仅救回Q254，净增1/637，即0.16个百分点；无退化题。原始及Holm校正后的配对p均为1.000000，不构成显著ACC提升。**',
        'DocScope与StrictScope在正确性、支持标签和联合指标上完全打平，本轮没有证明额外删除聚合图前缀能够提高答案质量。']
    lines += ['', '|18题干预子集|正确/N|ACC|完整支持/N|完整支持率|联合/N|',
        '|---|---:|---:|---:|---:|---:|']
    for method in trial.METHODS:
        g=final['groups'][method]['intervention'];c=g['counts'];r=g['rates']
        lines.append(f"|{method}|{c['correct']}/{g['n']}|{r['correct']:.2f}%|{c['fully_supported']}/{g['n']}|{r['fully_supported']:.2f}%|{c['joint']}/{g['n']}|")
    lines += ['', '## 预定义配对对照','', '|对照|胜题|负题|原始p|Holm校正p（两项主要对照）|',
        '|---|---|---|---:|---:|']
    for contrast,pair in final['pairs'].items():
        adj='次要对照' if contrast not in holm else f'{holm[contrast]:.6f}'
        lines.append(f"|{contrast}|{pair['task_wins']}|{pair['task_losses']}|{pair['mcnemar_exact_two_sided']:.6f}|{adj}|")
    lines += ['', '## 全量题型明细','', '|题型|Current正确/N|DocScope正确/N|StrictScope正确/N|', '|---|---:|---:|---:|']
    for subset in ['Multi','Single','Null']:
        cells=[f"{final['groups'][m][subset]['counts']['correct']}/{final['groups'][m][subset]['n']}" for m in trial.METHODS]
        lines.append('|'+subset+'|'+'|'.join(cells)+'|')
    history=app.ev.read(trial.CURRENT/'final_comparison.json')['groups']['all']
    lines += ['', '## 历史结果定位（不同批次缓存）','', '|历史方法|正确/N|ACC|完整支持/N|正确且完整支持/N|', '|---|---:|---:|---:|---:|']
    for method in ['Original','TinyBERT','Hybrid','EventBinding','TypedJoin']:
        c=history[method]['counts']
        lines.append(f"|{method}|{c['correct']}/637|{100*c['correct']/637:.2f}%|{c['fully_supported']}/637|{c['joint']}/637|")
    lines += ['', '来源：typed_join_acc_v1/final_comparison.json；Original/TinyBERT/Hybrid可回溯至experiments/full_lihua_acc_20261021/runs/original637_20261026/three_methods_acc.json。Original为后补生成批次。',
        '历史表用于定位当前水平，不能把它与本轮范围约束的差值当成该模块的因果收益。同期对照仍以前面的Current三组比较为准。']
    lines += ['', '## 历史控制漂移','',
        f"同样的Current输入，18题中有{sum(not r['answer_byte_identical'] for r in drift)}份新回答与历史回答不逐字相同。历史及本轮Current的任务/支持标签变化题号：{[r['qid'] for r in final['baseline_drift']]}。",
        '这是重新生成与重新评分带来的变化，不计作范围约束收益。所有未干预题的回答及标签在三组中一致。', '',
        '## 干预题资源统计','', '|组别|平均输入tokens（服务报告）|平均输出tokens（服务报告）|平均请求响应秒|平均本地o200k输入tokens|',
        '|---|---:|---:|---:|---:|']
    for method in trial.METHODS:
        r=resources[method]
        fmt=lambda key:'N/A' if r[key]['mean'] is None else f"{r[key]['mean']:.2f}"
        lines.append(f"|{method}|{fmt('prompt_tokens')}|{fmt('completion_tokens')}|{fmt('response_seconds')}|{fmt('o200k_prompt_tokens')}|")
    lines += ['', '本地o200k输入token总量（包含原Prompt，非货币成本）：', '',
        '|组别|18题总输入tokens|18题降幅|全637题总输入tokens|全637题降幅|',
        '|---|---:|---:|---:|---:|']
    for method in trial.METHODS:
        local=resources[method]['o200k_prompt_tokens']['total'];base=resources['Current']['o200k_prompt_tokens']['total']
        lines.append(f"|{method}|{local}|{100*(1-local/base):.2f}%|{full_prompt_totals[method]}|{100*(1-full_prompt_totals[method]/full_prompt_totals['Current']):.2f}%|")
    lines += ['', '响应时间只包含请求执行，不包含固定限流等待；不同服务器时段仍可影响它。服务价格未知，不换算货币。',
        '', '## 解释边界','',
        '1. 结果只涉及来源地址明确的18道Single局部问答。Multi跨来源证据保持，不能据此主张跨来源检索普遍有害。',
        '2. 三组的目标文档Chunk覆盖完全相同；DocScope只留目标原文但保留原图前缀，StrictScope再去掉无法逐断言追溯的聚合图描述。',
        '3. 实际18题目标Chunk相对顺序未改变；12题原本目标就在Sources开头，6题在裁剪后位置前移。文本长度明显改变，无等长对照，无法把所有差异唯一归因于来源语义而非长度/位置。',
        '4. 当前数据和诊断案例已用于开发；主要对照p值作Holm校正仍不构成独立数据泛化或人工金标准证据。',
        '5. 自动评审可能遗漏语义错误。合法引用只证明其对应原文存在，不能自动证明每项归属、日期或因果断言正确。',
        '', '## 已确认的支持标签矛盾','',
        'Q254 Current被自动评为incorrect + fully_supported，但同一评分的rationale明确指出其“没有该日期记录”的回答与实际source0矛盾。source0以Time: 20260901_13:00开头，并包含Dutch讨论。',
        '这是已确认的自动支持标签错误。保留所有原始评分和上表数值，不静默改标签。仅纠正这一项的敏感性统计会使Current完整支持数从541降为540；这不是全637题人工审计结果。ACC及联合指标不受该项支持标签错误影响。详见judge_label_consistency_audit.json。',
        '', '## 执行与恢复记录','',
        f"模型请求回执共{sum(attempts.values())}次，按kind分布：{dict(attempts)}。这些是实际尝试数量，包含失败；不是1911条逻辑结果各自都新发了一次。",
        '修复Windows回执历史的长路径I/O；有界处理推理token耗尽和TLS断连；最后一份评分由已有validation-format恢复成功。原始失败和正式授权记录保存在protocol_history，未改动业务代码、冻结Context、rubric或严格解码器。',
        '服务只对部分失败尝试报告usage，记录中的token总和不能替代完整账单；价格未知。HEAD连通性检查没有发送实验数据或模型请求。',
        '', '## 交付','',
        '- predictions.csv/.json：三组各637份回答和标签。',
        '- paired_intervention.csv、intervention_answers.json：18题的三组对照与实际来源。',
        '- full637_verification.json、prospective_design_verification.json：独立进程回执及同期设计核验。',
        '- supplementary_analysis.json：资源、结构子集、校正p和请求记录。']
    (RUN/'FINAL_ANALYSIS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=supplement['status'],holm=holm,resources=resources,request_attempts=dict(attempts)),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
