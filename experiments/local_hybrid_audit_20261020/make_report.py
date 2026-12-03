"""Build reviewable Markdown/CSV/LaTeX tables from saved offline results."""
from pathlib import Path
import json,csv,hashlib
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def pct(x):return f'{100*x:.6f}%'
def mdtable(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(str(x).replace('|','/').replace('\n',' ') for x in r)+' |' for r in rows])
def csvout(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
def texout(name,headers,rows):
    esc=lambda s:str(s).replace('\\',r'\textbackslash{}').replace('_',r'\_').replace('%',r'\%').replace('&',r'\&')
    content=['\\begin{tabular}{'+'l'*len(headers)+'}','\\hline',' & '.join(map(esc,headers))+r' \\','\\hline']+[' & '.join(map(esc,r))+r' \\' for r in rows]+['\\hline','\\end{tabular}']
    (OUT/name).write_text('\n'.join(content),encoding='utf-8')
def main():
    grid=read(OUT/'retrieval_grid.json');audit=read(OUT/'source_audit_260.json');det=read(OUT/'deterministic_metrics.json');res=read(OUT/'residual13.json')
    mech=read(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/summary.json')
    orig=next(r for r in mech if r['family']=='native_grid' and r['anchor_k']=='3' and r['global_k']==30 and r['budget']=='original')
    h3=read(ROOT/'experiments/h3_selectors/runs/v1/per_query_results.json')
    baseline=[('Original (MiniRAG)',orig['macro_recall'],36,'experiments/research_direction/mechanism_validation/runs/v1/summary.json')]
    for method in ['Global','Adaptive','MMR','Coverage']:
        rr=[r for r in h3 if r['method']==method and r['regime']=='token_cap']
        baseline.append(('H3 '+method,sum(r['recall'] for r in rr)/len(rr),sum(r['complete'] for r in rr),'experiments/h3_selectors/runs/v1/per_query_results.json'))
    for method in ['BM25','TinyBERT']:
        r=next(r for r in mech if r['family']=='ranking' and r['method']==method and r['budget']=='original');baseline.append((method,r['macro_recall'],r['complete'],'mechanism_validation/runs/v1/summary.json'))
    selected=[]
    for fam in ['A','B','C','A+C']:
        group=[r for r in grid if r['family']==fam];best=max(group,key=lambda r:(r['complete'],r['macro_recall']));selected.append(best)
    retrieval=[dict(method=n,macro_recall=x,complete=k,n=66,source=s,scope='historical frozen selections') for n,x,k,s in baseline]
    retrieval += [dict(method=r['name'],macro_recall=r['macro_recall'],complete=r['complete'],n=66,source='retrieval_grid.json',scope='new exploratory grid best by complete then recall',lost_tinybert_complete=','.join(r['lost_tinybert_complete']),recovered24_preserved=r['recovered24_preserved']) for r in selected]
    csvout('table_retrieval.csv',retrieval)
    rrows=[[r['method'],pct(r['macro_recall']),f"{r['complete']}/66",r['scope']] for r in retrieval]
    texout('table_retrieval.tex',['Method','Macro Recall','Complete','Scope'],rrows)
    # History and current AI audits are separate panels, not pooled evaluation.
    e2e=[]
    for family,path,methods in [('H3 historical masked review','experiments/h3_answer_validation/runs/v1/per_query_answers.json',['Original','Global','Adaptive','MMR','Coverage']),('TinyBERT historical masked review','experiments/tinybert_answer_validation/runs/v1/per_query_answers.json',['Original','TinyBERT'])]:
        rr=read(ROOT/path)
        for m in methods:
            rows=[r for r in rr if r['method']==m]
            e2e.append(dict(panel=family,method=m,n_valid=len(rows),denominator=len(rows),task_n=sum(r['task_correct'] for r in rows),support_n=sum(r['fully_supported_answer'] for r in rows),joint_n=sum(r['correct_and_supported'] for r in rows),source=path))
    for r in audit['summary']:
        e2e.append(dict(panel='Current AI source review '+r['scope'],method=r['method'],n_valid=r['n_valid'],denominator=r['denominator'],task_n=r['task_n'],support_n=r['support_n'],joint_n=r['joint_n'],source='source_audit_260.json'))
    for r in e2e:
        for src,dest in [('task_n','task_accuracy'),('support_n','fully_supported_rate'),('joint_n','correct_supported_rate')]:r[dest]=r[src]/r['denominator']
    csvout('table_end_to_end.csv',e2e)
    current=[r for r in e2e if r['panel']=='Current AI source review paired63']
    erows=[[r['method'],f"{r['task_n']}/63 ({pct(r['task_accuracy'])})",f"{r['support_n']}/63 ({pct(r['fully_supported_rate'])})",f"{r['joint_n']}/63 ({pct(r['correct_supported_rate'])})"] for r in current]
    texout('table_end_to_end.tex',['Method','Task Accuracy','Fully Supported','Correct and Supported'],erows)
    lines=['# 本地冻结分数重排与260回答源文复核','',
        '日期：2026-10-20。零远程API、零新增神经前向。只新增本目录实验脚本与产物，不修改业务代码、原索引或旧评分。',
        '本轮检索是已知残差后的探索性网格；stage1保留首轮结果，stage2补齐RRF×月份完整组合。没有held-out验证，不以同集最优声称泛化。',
        '答案是当前AI对本地源文的单轮、非盲复核，不是人工真值，也不是完整独立双盲评审。所有260逻辑回答/251唯一包均覆盖；旧105目标案例全部覆盖；708条逐字见证的来源验证通过。','',
        '## 1. Retrieval 性能对比（同题原始Prompt上限，最多30完整Chunk）','',mdtable(['方法','Macro Recall','Gold完整','评价范围'],rrows),'',
        '历史基线仅复用既有选择结果。新图分支采用Global有效Counter排名，不是全路径累计修复分。没有生成混合选择器答案，不能填入混合方法的端到端效果。','',
        '### 完整网格','',mdtable(['配置','macro Recall','完整/66','救回退化qid','救回共同未完整qid','新丢失TinyBERT完整qid','保留原恢复24题'],[[r['name'],pct(r['macro_recall']),r['complete'],','.join(r['rescued_degraded']) or '—',','.join(r['rescued_still_incomplete']) or '—',','.join(r['lost_tinybert_complete']) or '—',r['recovered24_preserved']] for r in grid]),'',
        'A: 1/(k+CE_rank)+lambda/(k+Global_rank)。B: query_top1为每个查询实体首匹配锚点；query_top3_nonhub为每组前三个度<100锚点；top8_nonhub为按名称相似度前8个度<100锚点。各锚点按CE选前m块、轮转去重，预算不够可跳过，然后CE填充。',
        'C: u(c)=1/(60+CE_rank)，每步最大化u(c)*(1+alpha*新特征比例)。day/month为来源日期/月；anchor为特定查询实体非hub锚点来源成员。此为词法/拓扑互补代理，不是识别到真实子事件。',
        '月份优先复现旧规则：仅问题匹配 in/during [the month of] MONTH 时，把来源Time所属月份匹配块稳定置前，再按CE排序；无显式月份不改变排序。A+C先RRF再同样月份置前。','',
        '## 2. 13道残差题：完整问题与缺失证据排名','',
        'Original排名为锚点Top3后、最终Top30前的完整原生排名；Global排名为取消Top3后排名；—表示不在Original中间池。预算skip表示扫描时确实因预算跳过；未被扫描而rank>30是槽位/排序边界，不能归因于token。','']
    for r in res:
        lines += [f"### Q{r['qid']} / {r['cohort']}",'',r['question'],'',f"原Gold标注：`{r['gold_evidence']}`",'',mdtable(['缺失Gold ID','Chunk ID','在P','Original rank','Global rank','CE rank','预算跳过'],[[v['evidence_id'],v['chunk_id'],v['in_pool'],v['original_rank'] or '—',v['global_rank'],v['tinybert_rank'],v['budget_skipped']] for v in r['missing']]),'']
    lines += ['残差解释：电影提醒省略Overwatch名称，关键词相关性弱但可补足前日邀请；空调安装提醒与多条计划/讨论竞争；Q60目标提醒仅差一个槽位(rank31)。Q9/Q12/Q39存在确实扫描后预算跳过。Q36五月候选rank39/41，月份限定可修复。Q7/Q56的blog前提及部分冗余Gold需要语义复核，不能把映射文档漏召全部等同于必要事实缺失。已缓存窗口诊断还表明某些文档后段首句未进入512窗口，但多数被漏候选的首句仍可见，不能将全部漏召归因截断。','',
        '## 3. 确定性文本代理指标','',det['definition'],'',
        mdtable(['有效组','有效n','二元题n','严格首词匹配','首处显式极性','末处显式极性','Gold日期micro','Gold日期macro'],[[r['method'],r['n'],r['binary_n'],f"{r['literal_first_match_n']}/{r['binary_n']}",f"{r['first_polarity_match_n']}/{r['binary_n']}",f"{r['last_polarity_match_n']}/{r['binary_n']}",f"{r['mentioned_date_count']}/{r['gold_date_count']} ({pct(r['date_mention_micro'])})",pct(r['date_mention_macro'])] for r in det['summary'] if r['scope']=='valid_answers']),
        '日期是日期显式提及代理，不要求时分；first/last显式yes/no不等于语义结论。无标记计未匹配；非二元参考不计极性分母。','',
        '## 4. End-to-End 推理核验消融：本轮源审','',
        '四条缺失是Combined Q35/Q38/Q39和Structured Q39，涉及3道题，因此全齐配对是63题，不是62。','',
        '### 四组共同63题','',mdtable(['方法','Task Accuracy','Fully Supported','Correct & Fully Supported'],erows),'',
        '### 全66题保守口径（缺失记未成功，但不捏造语义标签）','',
        mdtable(['方法','有效回答','Task Accuracy','Fully Supported','Correct & Fully Supported'],[[r['method'],r['n_valid'],f"{r['task_n']}/66 ({pct(r['task_accuracy'])})",f"{r['support_n']}/66 ({pct(r['fully_supported_rate'])})",f"{r['joint_n']}/66 ({pct(r['correct_supported_rate'])})"] for r in audit['summary'] if r['scope']=='all66']),'',
        '### 各组有效回答分母','',mdtable(['方法','Task Accuracy','Fully Supported','Correct & Fully Supported'],[[r['method'],f"{r['task_n']}/{r['denominator']} ({pct(r['task_accuracy'])})",f"{r['support_n']}/{r['denominator']} ({pct(r['fully_supported_rate'])})",f"{r['joint_n']}/{r['denominator']} ({pct(r['correct_supported_rate'])})"] for r in audit['summary'] if r['scope']=='valid_answers']),'',
        '每组Q1/Q7/Q14/Q54/Q56/Q80为uncertain，不计correct；Gold角色、blog前提、文章指称、抱怨配对、项目完成语义存在问题。支持性独立审查。Q3 Verification仍替换事件；Q10/Q49附加因果/同线程；Q29四组计划当完成；Q42四组把2天5小时误判不超过2天。','',
        '### 历史问答结果（不同评审批次，禁止和本轮混算配对差值）','',mdtable(['批次','方法','Task correct','Fully supported','Joint'],[[r['panel'],r['method'],f"{r['task_n']}/{r['denominator']}",f"{r['support_n']}/{r['denominator']}",f"{r['joint_n']}/{r['denominator']}"] for r in e2e if not r['panel'].startswith('Current')]),'',
        'BM25与本轮混合选择器没有对应已保存答案，端到端记N/A；原MiniRAG历史CSV自动评审与本轮受控四组也不混合。','',
        '## 5. 产物与来源','',
        f'- retrieval_grid.csv/json：完整{len(grid)}配置×66题网格汇总；evaluated_selections.json：逐题选块、精确预算、Gold命中。',
        '- residual13.json：问题、Gold、缺失Chunk原文及三种排名。',
        '- source_audit_260.json：260条源审，旧native差异、分母、缺失。audit_first/second.json保留具体见证。',
        '- source_validation.json：251唯一包、105目标覆盖、708见证验证。',
        '- deterministic_metrics.json、deterministic_per_answer.json：极性、日期逐项记录。',
        '- table_retrieval.csv/.tex、table_end_to_end.csv/.tex：论文表；CSV含历史各批次，TeX主推理表为本轮共同63题。',
        '- 原来源：experiments/research_direction/mechanism_validation/runs/v1/{rankings,selections,evaluated,summary}.json；experiments/h3_selectors/runs/v1/inputs；experiments/event_temporal_grounding/runs/v1/{outputs,private_case_key}.json及blind/cases；qa_blind_review_20261018/rubric.json。','',
        '没有重新验证泛化效果，也未测量混合方法新答案质量。实验结果支持进一步验证候选选择取舍，不将同集网格最优或当前AI标签当作已成立的论文贡献。']
    (OUT/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    files=[p for p in OUT.iterdir() if p.is_file() and p.name!='delivery_manifest.json']
    (OUT/'delivery_manifest.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2),encoding='utf-8')
    print('Wrote REPORT.md and both tables; grid configs',len(grid))
if __name__=='__main__':main()
