"""Complete exact-input ablations after the5 new answers/reviews are verified.

Independently parses cached source A/B/adjudication witnesses for all five
selectors; no new answer or verdict is inferred for an unseen input.
"""
from __future__ import annotations
from collections import Counter
import copy,csv,hashlib,json,math,socket,sys
from pathlib import Path
sys.dont_write_bytecode=True
import run_event_binding_acc as app

BASE=Path(__file__).resolve().parent
SELECTION=BASE/'typed_join_v1'
RUN=BASE/'typed_join_acc_v1'
METHODS=('Hybrid','EventBinding','ArgumentOnly','SourceOnly','Combined')


def percent(group,key):return 100*group['counts'][key]/group['n']


def main():
    def no_network(*args,**kwargs):raise RuntimeError('Final audit is offline')
    socket.socket.connect=no_network;socket.create_connection=no_network
    assert app.ev.read(RUN/'completion_verification.json')['status']=='PASS_FULL637_TYPED_JOIN_AUTOMATIC'
    assert app.ev.read(RUN/'full637_verification.json')['status']=='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS'
    seal=app.ev.read(SELECTION/'selection_seal.json')
    assert all(app.runner.sha(SELECTION/p)==h for p,h in seal['files_sha256'].items())
    cached=app.ev.read(SELECTION/'cached_replay_rows.json')
    final=app.ev.read(RUN/'evaluation_summary.json')
    new_ratings={r['query_id']:r['rating']['rating'] for r in final['rows'] if r['method']=='TypedJoin'}
    new_jobs={j['query_id']:j for j in app.ev.read(RUN/'generation_plan.json')['jobs'] if j['method']=='TypedJoin'}
    app.indexed.install_decoder();load=app.ev.load_rating
    parsed={};parent_plans={};rows=[];metrics={};resolved={}
    def resolve(parent,item,context):
        if parent not in parent_plans:
            parent_plans[parent]=dict(reviews={(j['case_id'],j['reviewer']):j for j in app.ev.read(parent/'review_plan.json')['jobs']},
                adjudications={j['case_id']:j for j in app.ev.read(parent/'adjudication_plan.json')['jobs']})
        case=item['rating']['case_id'];packet=app.ev.read(parent/'masked_review/cases'/(case+'.json'))
        assert packet['question']==item['question'] and packet['answer']==item['answer']
        graph,sources=app.ev.sources_from_context(context)
        assert packet['actual_graph_context']==graph and packet['actual_sources']==sources
        key=(str(parent),case)
        if key not in parsed:
            a,b=[load(parent,parent_plans[parent]['reviews'][(case,role)],packet) for role in ['A','B']]
            if a is None or b is None:raise ValueError('Missing valid source A/B')
            if (a['task_verdict'],a['support_verdict'])==(b['task_verdict'],b['support_verdict']):rating=a
            else:rating=load(parent,parent_plans[parent]['adjudications'][case],packet)
            if rating is None:raise ValueError('Missing valid source adjudication')
            parsed[key]=rating
        rating=parsed[key]
        assert (rating['task_verdict'],rating['support_verdict'])==(item['rating']['task_verdict'],item['rating']['support_verdict'])
        return rating
    for method in METHODS:
        method_rows=[]
        for item in cached[method]:
            item=copy.deepcopy(item);qid=item['qid']
            context=app.ev.read(SELECTION/'contexts'/(qid+'.json'))['methods'][method]['context']
            if item['rating'] is None:
                job=new_jobs[qid]
                assert job['payload_sha256']==item['payload_sha256']
                assert any(context in m['content'] for m in job['payload']['messages'])
                source=RUN/'responses'/(job['payload_sha256']+'.json')
                receipt=app.ev.valid_receipt(source,job);assert receipt is not None
                item.update(rating=new_ratings[qid],answer=receipt['answer'],receipt_path=str(source.relative_to(app.ROOT)),
                    receipt_sha256=app.runner.sha(source),status='newly_completed_exact_input')
            source=app.ROOT/item['receipt_path'];assert app.runner.sha(source)==item['receipt_sha256']
            receipt=app.ev.read(source)
            assert app.ev.digest(receipt['payload'])==item['payload_sha256']
            assert receipt['payload']['messages'][-1]['content']==item['question']
            assert any(context in m['content'] for m in receipt['payload']['messages'])
            assert receipt['answer']==item['answer'] and receipt['status']=='returned' and receipt.get('finish_reason')!='length'
            assert receipt['payload']['temperature']==0 and receipt['payload']['max_tokens']==4096
            assert receipt['payload']['model']==app.runner.MODEL
            rating=resolve(source.parent.parent,item,context)
            record=dict(qid=qid,type=item['type'],question=item['question'],method=method,answer=item['answer'],
                task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict'],
                generation_payload_sha256=item['payload_sha256'],receipt_path=item['receipt_path'],
                provenance=item['status'])
            method_rows.append(record);rows.append(record);resolved[(qid,method)]=rating
        assert len(method_rows)==637 and len({r['qid'] for r in method_rows})==637
        metrics[method]={}
        for subset in ['all','Multi','Single','Null']:
            items=[r for r in method_rows if subset=='all' or r['type']==subset]
            counts=dict(correct=sum(r['task_verdict']=='correct' for r in items),
                fully_supported=sum(r['support_verdict']=='fully_supported' for r in items),
                joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in items))
            metrics[method][subset]=dict(n=len(items),counts=counts,rates={k:100*v/len(items) for k,v in counts.items()})
        print('verified all637 ablation '+method,flush=True)
    assert metrics['ArgumentOnly']['all']['counts']==app.ev.read(SELECTION/'argument_cache_verification.json')['counts']
    for key in ['correct','fully_supported','joint']:
        assert metrics['Combined']['all']['counts'][key]==final['groups']['all']['TypedJoin']['counts'][key]
    pairs={}
    for base in ['Hybrid','EventBinding','ArgumentOnly','SourceOnly']:
        wins=[];losses=[]
        for qid in {r['qid'] for r in rows}:
            old=resolved[(qid,base)]['task_verdict']=='correct';new=resolved[(qid,'Combined')]['task_verdict']=='correct'
            if new and not old:wins.append(qid)
            if old and not new:losses.append(qid)
        wins.sort(key=int);losses.sort(key=int);n=len(wins)+len(losses)
        p=min(1.0,2*sum(math.comb(n,i) for i in range(min(len(wins),len(losses))+1))/2**n) if n else 1.0
        pairs[base]=dict(task_wins=wins,task_losses=losses,mcnemar_exact_two_sided=p)
    assert all(app.runner.sha(SELECTION/p)==h for p,h in seal['files_sha256'].items())
    value=dict(status='PASS_FULL637_TYPED_JOIN_ABLATIONS',metrics=metrics,paired_vs_combined=pairs,
        logical_answers=3185,unique_source_cases_audited=len(parsed),new_API_calls_by_this_audit=0,
        disclosure='Exact-input reused answers and source ratings, with5 new generation inputs completed; not five fresh concurrent trials. Post-hoc development, same-model automatic labels, no independent human gold.',
        selection_seal_unchanged=True,completed_at=app.now())
    app.ev.write(RUN/'full637_ablation.json',value)
    app.ev.write(RUN/'ablation_predictions.json',rows)
    with (RUN/'ablation_predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    requests=Counter();usage=Counter()
    for folder in ['attempts','attempt_history']:
        for path in (RUN/folder).rglob('*.json'):
            r=app.ev.read(path)
            if not r.get('started_utc'):continue
            requests[r.get('kind','unknown')]+=1
            for key,count in (r.get('usage') or {}).items():
                if isinstance(count,(int,float)):usage[key]+=count
    app.ev.write(RUN/'request_ledger_summary.json',dict(recorded_request_attempts=dict(requests),recorded_usage=dict(usage),price='unknown'))
    lines=['# Typed source/argument join：全637最终结果与消融','', '## Material Passport','',
        '- 范围：每组637题；Multi66、Single506、Null65。五个冻结选择器全部有真实回答与已解决评分。',
        '- 仅5个新输入补生成；其余按问题、Context、Prompt及参数完全相同复用，所有评分从实际源文A/B及仲裁回执重新核验。',
        '- 同源自动评分；已知开发失败后的事后版本，不是独立测试或人工金标准。', '',
        '|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for method in METHODS:
        g=metrics[method]['all'];c=g['counts'];r=g['rates']
        lines.append(f"|{method}|{c['correct']}/637|{r['correct']:.2f}%|{c['fully_supported']}/637|{r['fully_supported']:.2f}%|{c['joint']}/637|{r['joint']:.2f}%|")
    lines += ['', '|子集|原Hybrid正确/N|上一版EventBinding正确/N|完整组合正确/N|完整组合ACC|',
        '|---|---:|---:|---:|---:|']
    for subset in ['Multi','Single','Null']:
        a,b,c=[metrics[m][subset] for m in ['Hybrid','EventBinding','Combined']]
        lines.append(f"|{subset}|{a['counts']['correct']}/{a['n']}|{b['counts']['correct']}/{b['n']}|{c['counts']['correct']}/{c['n']}|{c['rates']['correct']:.2f}%|")
    for base,pair in pairs.items():
        delta=metrics['Combined']['all']['counts']['correct']-metrics[base]['all']['counts']['correct']
        lines += ['',f"相对{base}：净增{delta:+d}题；胜题{pair['task_wins']}；负题{pair['task_losses']}；精确配对p={pair['mcnemar_exact_two_sided']:.6f}。"]
    native_path=RUN/'native_new5_source_audit.json'
    if native_path.exists():
        native=app.ev.read(native_path)
        lines += ['', '## 新增5份回答的源文核查','',
            '单个原生Codex AI对5份新增回答进行了非盲源文检查；不把该检查伪装为全637人工金标准，也不改写原始自动标签。',
            '|qid|核查发现|自动任务/支持标签|','|---|---|---|']
        for row in native['rows']:
            rating=resolved[(row['qid'],'Combined')]
            note=row.get('problem',row.get('checked',''))
            lines.append(f"|{row['qid']}|{note}|{rating['task_verdict']} / {rating['support_verdict']}|")
        lines += ['', 'Q150上一版回答也有同一日期错误，不能仅因本次查到问题就把它全部归因于新模块。Q219的安装前附加条件、Q254把12月7日游戏话题混入9月1日讨论，说明找齐目标文档后仍会发生生成阶段的来源错配。',
            '自动完整支持率若仍将这些案例判为fully_supported，应按暂定自动指标解释；源文可追溯、引文合法与整段回答语义忠实是三个不同条件。']
    lines += ['', '## 原始改进边界','',
        '对象门控不写qid分支，但本数据中只影响已知开发案例Q20；它恢复原Hybrid输入，不能证明广泛泛化。来源时间连接实际改变5题，其中2题整份目标对话缺失、3题只命中对话的一部分。',
        '来源时间连接允许扩充原候选池；收益不能归因于图本身优于同信息的强文本/元数据检索。索引与完整扫描等价。',
        '精确输入复用是可追溯的开发消融，不是五组同期独立重跑；新增5题生成及评审存在服务后端/时间漂移风险。',
        '上一版Q55/Q61的时间间隔错误仍在相同回答中，自动评审曾漏判。引文匹配通过不等于完整语义蕴含；不将自动支持率宣称为人工确证支持率。',
        '', '## 文件','', '- `full637_ablation.json`：精确计数、子集与配对胜负。',
        '- `ablation_predictions.csv/.json`：五组共3185份真实预测及回执来源。',
        '- `full637_verification.json`：主比较的独立回执重算。',
        '- `request_ledger_summary.json`：本轮记录的请求次数与token用量；服务价格未知。']
    (RUN/'FINAL_ABLATION_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(metrics=metrics,paired=pairs,request_attempts=dict(requests)),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
