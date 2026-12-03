"""Offline final publication, only after the full paired receipt audit passes."""
from __future__ import annotations
from collections import Counter
import csv
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
RUN=BASE/'event_binding_acc_v1'
PARENT=ROOT/'experiments/full_lihua_acc_20261021/runs/full637_v2'
ORIGINAL=ROOT/'experiments/full_lihua_acc_20261021/runs/original637_20261026'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path,value):
    tmp=path.with_suffix(path.suffix+'.pending')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(path)


def metrics(group):
    n=group['expected'];c=group['counts']
    assert n==group['generated']==group['resolved']
    return dict(n=n,correct=c['correct'],fully_supported=c['fully_supported'],joint=c['joint'],
        ACC=100*c['correct']/n,fully_supported_rate=100*c['fully_supported']/n,
        joint_rate=100*c['joint']/n,error_rate=100*(n-c['correct'])/n)


def main():
    complete=read(RUN/'completion_verification.json')
    assert complete['status']=='PASS_FULL637_MATCHED_INCREMENTAL_AUTOMATIC_EVALUATION'
    audit=read(RUN/'full637_verification.json')
    assert audit['status']=='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS'
    current=read(RUN/'full637_acc.json');assert current['status']=='COMPLETE_PROVISIONAL'
    original=read(ORIGINAL/'three_methods_acc.json')
    assert read(ORIGINAL/'full637_verification.json')['status']=='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS'
    groups={m:original['groups']['all'][m] for m in ['Original','TinyBERT','Hybrid']}
    assert groups['Hybrid']['counts']==current['groups']['all']['Hybrid']['counts']
    assert groups['Hybrid']['resolved']==current['groups']['all']['Hybrid']['resolved']==637
    groups['EventBinding']=current['groups']['all']['EventBinding']
    scores={m:metrics(g) for m,g in groups.items()}
    assert all(m['n']==637 for m in scores.values())
    paired=read(RUN/'paired_cases.json')
    contexts={q['id']:read(RUN/'contexts'/(q['id']+'.json')) for q in read(RUN/'queries.json')}
    trace=[];counts=Counter()
    for row in paired['rows']:
        qid=row['qid'];context=contexts[qid]
        a=set(context['methods']['Hybrid']['selected_chunk_ids'])
        b=set(context['methods']['EventBinding']['selected_chunk_ids'])
        stratum='chunk_set_changed' if a!=b else ('order_changed' if row['changed_context'] else 'identical_context')
        counts[stratum]+=1
        old=row['Hybrid'];new=row['EventBinding']
        if stratum=='identical_context':
            assert (old['task_verdict'],old['support_verdict'])==(new['task_verdict'],new['support_verdict'])
        record=dict(qid=qid,type=row['type'],question=row['question'],context_change=stratum,
            old_task=old['task_verdict'],new_task=new['task_verdict'],
            old_support=old['support_verdict'],new_support=new['support_verdict'],
            task_delta=row['task_delta'],support_delta=row['support_delta'],
            joint_delta=int(new['task_verdict']=='correct' and new['support_verdict']=='fully_supported')-
                int(old['task_verdict']=='correct' and old['support_verdict']=='fully_supported'),
            old_rationale=old.get('rationale'),new_rationale=new.get('rationale'),
            added_chunk_ids=';'.join(sorted(b-a)),removed_chunk_ids=';'.join(sorted(a-b)))
        trace.append(record)
    assert counts['identical_context']==598 and counts['chunk_set_changed']==7 and counts['order_changed']==32
    with (RUN/'paired_comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(trace[0]));w.writeheader();w.writerows(trace)
    by_stratum={}
    for name in sorted(counts):
        items=[r for r in trace if r['context_change']==name]
        by_stratum[name]=dict(n=len(items),task_wins=[r['qid'] for r in items if r['task_delta']>0],
            task_losses=[r['qid'] for r in items if r['task_delta']<0],
            support_wins=[r['qid'] for r in items if r['support_delta']>0],
            support_losses=[r['qid'] for r in items if r['support_delta']<0])
    before=scores['Hybrid'];after=scores['EventBinding']
    delta={field:after[field]-before[field] for field in ['correct','fully_supported','joint','ACC','fully_supported_rate','joint_rate','error_rate']}
    usage=Counter();request_counts=Counter()
    for folder in ['attempts','attempt_history']:
        for p in (RUN/folder).rglob('*.json'):
            rec=read(p)
            if rec.get('started_utc'):
                request_counts[rec.get('kind','unknown')]+=1
                for k,v in (rec.get('usage') or {}).items():
                    if isinstance(v,(float,int)):usage[k]+=v
    result=dict(status='COMPLETE_PROVISIONAL_AUTOMATIC',denominator_per_method=637,scores=scores,
        delta_vs_hybrid=delta,task_wins=paired['task_wins'],task_losses=paired['task_losses'],
        mcnemar_exact_two_sided=paired['mcnemar_exact_two_sided'],strata=by_stratum,
        recorded_request_attempts=dict(request_counts),recorded_usage=dict(usage),price='unknown',
        disclosure=current['disclosure'],sources=dict(new=str(RUN/'full637_acc.json'),
            earlier_three=str(ORIGINAL/'three_methods_acc.json')))
    write(RUN/'final_comparison.json',result)
    lines=['# 全637题最终答案级实验结果','', '## Material Passport','',
        '- 日期：2026-10-27；模式：academic-research-suite / experiment-agent run。',
        '- 全量：Multi66、Single506、Null65，每组637题均有有效答案和已解决评分。',
        '- 新候选使用冻结event_binding_v2检索Context，未叠加v3/v4答案规则。',
        '- 口径：同源模型盲化双请求、分歧仲裁、严格实际源文引文校验与统一格式恢复；属于暂定自动评价。',
        '', '|方法|正确/N|ACC|错误率|完整支持率|正确且完整支持率|',
        '|---|---:|---:|---:|---:|---:|']
    for name,m in scores.items():
        lines.append(f"|{name}|{m['correct']}/637|{m['ACC']:.2f}%|{m['error_rate']:.2f}%|{m['fully_supported_rate']:.2f}% ({m['fully_supported']}/637)|{m['joint_rate']:.2f}% ({m['joint']}/637)|")
    lines += ['',f"相对Hybrid：净增正确{delta['correct']:+d}题，ACC {delta['ACC']:+.2f}个百分点；完整支持{delta['fully_supported']:+d}题；正确且完整支持{delta['joint']:+d}题。",
        f"任务胜题：{paired['task_wins']}；任务负题：{paired['task_losses']}；精确双侧McNemar p={paired['mcnemar_exact_two_sided']:.6f}。重复问题存在相关性，该检验仅作开发数据的描述性配对分析。",'',
        '|Context变化类型|题数|任务胜题|任务负题|支持胜题|支持负题|',
        '|---|---:|---|---|---|---|']
    for name,item in by_stratum.items():
        lines.append(f"|{name}|{item['n']}|{item['task_wins']}|{item['task_losses']}|{item['support_wins']}|{item['support_losses']}|")
    lines += ['', '## 逐题任务胜负', '', '|qid|题型|变化|旧→新任务评分|旧→新支持评分|',
        '|---|---|---|---|---|']
    for r in trace:
        if not r['task_delta']:continue
        lines.append(f"|{r['qid']}|{r['type']}|{r['context_change']}|{r['old_task']} → {r['new_task']}|{r['old_support']} → {r['new_support']}|")
    if (RUN/'native_regression_audit_20.json').exists():
        lines += ['', 'Q20源文核对：新旧Chunk集合相同，10月5日巴萨—拜仁记录及10月26日巴萨—皇马记录都在新Context中。新回答却把前置的8月21日一般欧冠推荐讨论当作巴萨—皇马事件，给出No。该8月21日源文没有Barcelona或Real Madrid；这是目标事件替换，不是Gold证据缺失。见native_regression_audit_20.json。',
            'Q0与Q61的消息先后方向另经本地源文核对；Q0收益伴随天气延期Chunk补入，Q61收益伴随相关证据前置。新增回答属于较晚生成批次，上述机制解释仍是案例分析，不能排除后端/时间漂移。见native_task_direction_audit.json。']
    if (RUN/'native_temporal_audit.json').exists():
        native=read(RUN/'native_temporal_audit.json')
        lines += ['', '## 对自动评分的源文抽查', '',
            '单个原生Codex AI在不修改预测及自动评分的前提下，确认以下两个新增回答仍含时间事实错误。此为非盲开发抽查，不外推为全量错误率。',
            '|qid|回答中的错误时间间隔|源文可算出的间隔|自动任务/支持评分|',
            '|---|---|---|---|']
        for item in native['rows']:
            qid=item['qid'];r=next(x for x in trace if x['qid']==qid)
            lines.append(f"|{qid}|{item['exact_answer_phrase']}|{item['corrected_calendar_day_difference']}个日历日；{item['elapsed_hours']}小时|{r['new_task']} / {r['new_support']}|")
        lines += ['', '正确的Yes/No方向不能自动证明完整支持。若自动评分仍判fully_supported，该判定与此源文抽查存在明确冲突；本报告保留原始自动表，同时披露该冲突，不单方面改写新方法标签。见native_temporal_audit.json。']
    lines += ['', '## 方法学边界', '',
        '1. 相同输入的598份候选答案逐字复用既有Hybrid回执，39份变化Context在较晚批次生成；标识和参数相同，但不能排除服务后端或时间漂移。Original也是较晚补跑批次。',
        '2. 所有相同匿名案例包复用既有有效评分；新包采用相同评分及恢复流程。没有仅给新方法重评、没有拿旧两题局部修复成绩混入本表。',
        '3. 同源模型会出现语义误评；引文合法不等于全部推理正确。表中是完整自动实验成绩，不是独立人工真值。',
        '4. 当前637题已经用于开发分析，remaining571并非独立测试集。G1/G2逐题Context相同，不能从本实验识别提前图融合的独立优势。',
        '5. Faithful abstention可按原协议计Null任务正确，但不计完整支持。完整支持率以637为分母；仅可回答题的支持率另见RESULTS.md。', '',
        '## 输出', '', '- `full637_verification.json`：回执级独立重算与范围核对。',
        '- `paired_comparison.csv`：全部637题的任务、支持胜负及增删Chunk。',
        '- `predictions.csv` / `.json`：两组各637份真实回答。',
        '- `final_comparison.json`：四组精确计数、差值及来源路径。']
    (RUN/'FINAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(result['scores'],ensure_ascii=False))


if __name__=='__main__':main()
