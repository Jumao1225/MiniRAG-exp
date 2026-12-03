"""Post-seal development diagnostics. Not an inference module or new QA metric."""
import csv,json,sys
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,read,write,sha

RUN=BASE/'turn_binding_v1_2'
# Each probe describes a source fact in the already inspected development corpus.
# These are not model answers or scoring labels, and are never read by selection.
PROBES={
 '165':(['I Will Survive','Sweet Caroline'],[]),
 '264':(['Arthur tells John','take care of his family'],[]),
 '307':(['skill','intelligence'],[]),
 '314':(['create chances','vision','work ethic','humility'],[]),
 '323':(['came back from a tough spot','snagged the win'],[]),
 '347':(['Fire Emblem','great story','character development'],[]),
 '350':(['Octopath Traveler','turn-based','art style'],[]),
 '351':(['Primrose'],[]),
 '398':(['bring our water bottles'],[]),
 '401':(['Sekiro is amazing'],[]),
 '450':(['Tyrion','different perspective on power'],[]),
 '462':(['storytelling weaves','every corner'],[]),
 '466':(['morality of my actions'],['Red Dead Redemption 2']),
 '496':(['deep skill tree','upgrade system'],[]),
 '501':(['timing and communication'],[]),
 '539':(['I really like Wukong himself'],[]),
 '541':(['tricky puzzle'],[]),
}


def main():
    seal=read(RUN/'selection_seal.json');assert all(sha(RUN/p)==h for p,h in seal['files_sha256'].items())
    verified=read(RUN/'independent_verification.json');assert verified['queries']==637
    audit=BASE/'residual_audit_v1';scope=read(audit/'protocol.json')
    notes=read(audit/'native_triage65.json')
    assert set(PROBES)=={r['qid'] for r in notes if r['primary_followup_target']=='ROLE_OBJECT_BINDING'}
    rows=[]
    for qid,(own_terms,context_terms) in PROBES.items():
        trace=read(RUN/'traces'/(qid+'.json'));matches=[]
        for i,record in enumerate(trace['chosen_records'],1):
            own=record['quote'].casefold();context=own+' '+(record.get('adjacent_question_quote') or '').casefold()
            if all(t.casefold() in own for t in own_terms) and all(t.casefold() in context for t in context_terms):matches.append(i)
        rows.append(dict(qid=qid,question=read(RUN/'contexts'/(qid+'.json'))['question'],
            source_fact_terms=own_terms,context_anchor_terms=context_terms,matching_binding_rows=matches,
            source_fact_highlighted=bool(matches),reason=trace['reason'],
            chosen_records=trace['chosen_records']))
    positives=[r['qid'] for r in rows if r['source_fact_highlighted']]
    controls=[]
    for qid in scope['random_correct_controls']:
        trace=read(RUN/'traces'/(qid+'.json'));controls.append(dict(qid=qid,view_changed=trace['prefix_changed'],records=len(trace['chosen_records']),reason=trace['reason'],answer_effect='not_evaluated'))
    write(RUN/'development_probe17.json',dict(scope='Post-seal native-defined development source-fact visibility probes; NOT Recall/ACC or a semantic benchmark.',
        n=17,source_facts_highlighted=len(positives),positive_qids=positives,rows=rows))
    write(RUN/'correct_control20_input_changes.json',dict(rows=controls,source_chunks_preserved=True,new_answer_accuracy=None))
    summary=read(RUN/'local_summary.json');bytype={}
    for typ in ['Multi','Single','Null']:
        subset=[r for r in summary['rows'] if r['type']==typ]
        bytype[typ]=dict(n=len(subset),changed=sum(r['changed'] for r in subset))
    write(RUN/'postseal_summary.json',dict(status='LOCAL_STRUCTURAL_PASS_SEMANTIC_READINESS_NOT_ESTABLISHED',
        source_fact_probes_highlighted=len(positives),development_probe_n=17,positive_qids=positives,
        changed_by_type=bytype,random_correct_control_inputs_changed=sum(r['view_changed'] for r in controls),
        new_ACC=None,reader_requests_made=0,graph_quality_advantage_established=False))
    table=['# 17题开发性来源事实显式呈现检查','',
        '每个probe要求同一绑定记录呈现指定核心原句；不表示回答正确或新召回。所有原始Sources原本就保留。规则封存后才做此检查；数据已用于开发，不是独立测试。','',
        '|qid|目标事实片段|显式呈现|位置|原因|','|---|---|---|---|---|']
    for r in rows:table.append('|'+ '|'.join(str(x).replace('|','\\|') for x in [r['qid'],r['source_fact_terms'],r['source_fact_highlighted'],r['matching_binding_rows'],r['reason']])+'|')
    (RUN/'DEVELOPMENT_PROBES.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    print(json.dumps(dict(source_facts_highlighted=len(positives),of=17,positive_qids=positives,changed_by_type=bytype),ensure_ascii=False))


if __name__=='__main__':main()
