"""Explicit analyst coding plus full-cohort deterministic evidence statistics."""
from collections import Counter
from audit_all66 import ROOT,BASE,g,read,write

# Explicit target replacements identified by reading existing verdict rationales.
# No lexical matching or new model grading. Ambiguous-pair cases kept separate.
EVENT={
 '0':['Original'],'4':['Original','Global','Adaptive'],'8':['Original','Global','MMR'],
 '13':['Adaptive','MMR','Coverage'],'14':['Adaptive'],'16':['Original','Global','Adaptive','MMR'],
 '17':['Coverage'],'18':['MMR','Coverage'],'20':['MMR','Coverage'],'23':['MMR'],
 '34':['MMR','Coverage'],'38':['Adaptive','Coverage'],'39':['Global','Adaptive','Coverage'],
 '40':['MMR','Coverage'],'42':['MMR'],'44':['Coverage'],'45':['Global','MMR'],'46':['Coverage'],
 '48':['Original','Global','Adaptive'],'50':['Original','Global','Adaptive','MMR'],
 '52':['Original','Global','Adaptive'],'53':['Original','Global','Adaptive','MMR'],
 '55':['Original','Global','MMR','Coverage'],'57':['Adaptive','Coverage'],'61':['Original','MMR']}
PAIR_AMBIGUOUS={'8','39','52','53','57','61'}
CAUSAL={'10':['Original','Global','Adaptive','MMR'],'49':['Original','Global','Adaptive','MMR','Coverage']}

def main():
    x=g.read(BASE/'full66_audit.json');s=x['summary'];rows=x['per_question']
    answers=read('experiments/h3_answer_validation/runs/v1/per_query_answers.json');ix={(r['query_id'],r['method']):r for r in answers}
    temporal=set(read('experiments/h3_answer_validation/runs/v1/question_requirement_inventory.json')['temporal_comparison_qids'])
    labels=[]
    for q in sorted({r['query_id'] for r in rows},key=int):
        for label,mapping in [('event_substitution',EVENT),('temporal_after_as_causality',CAUSAL)]:
            for m in mapping.get(q,[]):
                r=ix[q,m];assert not r['task_correct']
                labels.append(dict(query_id=q,method=m,label=label,task_verdict=r['task_verdict'],
                    pair_ambiguity_risk=q in PAIR_AMBIGUOUS,rationale=r['review']['rationale'],
                    case_id=r['case_id'],payload_sha256=r['payload_sha256']))
    clean_events=set(EVENT)-PAIR_AMBIGUOUS
    mismatches={m:[r for r in rows if r[field]] for m,field in [('MMR','mmr_less_redundant_but_lower_gold_than_original'),('Coverage','coverage_more_entities_but_lower_gold_than_original')]}
    qa_degrades={m:sum(r['methods']['Original']['task_verdict']=='correct' and r['methods'][m]['task_verdict']!='correct' for r in rs) for m,rs in mismatches.items()}
    strict=[r for r in answers if r['Gold_complete'] and r['task_verdict']=='incorrect']
    counts=Counter(r['query_id'] for r in strict)
    h2=read('experiments/h2_gold_restore/runs/v1/per_query_results.json')
    new=dict(event_substitution=dict(qids=sorted(EVENT,key=int),n=len(EVENT),units=sum(len(v) for v in EVENT.values()),
        multi_method_qids=sorted([q for q,v in EVENT.items() if len(v)>=2],key=int),
        less_pair_ambiguity_qids=sorted(clean_events,key=int),less_pair_ambiguity_n=len(clean_events),
        caveat='Single post-hoc analyst codes from saved rationales/source records; not independent event identity truth. Conservative subset excludes six event-pair/status ambiguities.'),
        causal_added=dict(qids=sorted(CAUSAL,key=int),units=sum(map(len,CAUSAL.values())),
            caveat='Observed answer interpretation, not evidence of real causal edges or a missing causal selector.'),
        reader=dict(full_gold_strict_units=len(strict),full_gold_strict_qids=sorted(counts,key=int),
            multi_method_qids=sorted([q for q,n in counts.items() if n>=2],key=int),
            conservative_qids=sorted(set(counts)-{'39'},key=int),conservative_units=sum(r['query_id']!='39' for r in strict),
            mixed_case='Q39 installation appointment versus completed installation is a status ambiguity; excluded from conservative reader-only diagnostic.'),
        proxy_task_degraded=qa_degrades,
        temporal_gold_incomplete={m:sum(r['query_id'] in temporal and not r['methods'][m]['gold_complete'] for r in rows) for m in ['Original','Global','Adaptive','MMR','Coverage']},
        original_global_same_gold_different_task_qids=[r['query_id'] for r in rows if set(r['methods']['Original']['gold_hits'])==set(r['methods']['Global']['gold_hits']) and ((r['methods']['Original']['task_verdict']=='correct')!=(r['methods']['Global']['task_verdict']=='correct'))],
        gold_improved_task_improved={m:dict(gold_up=sum(r['methods'][m]['Gold_Recall']>r['methods']['Original']['Gold_Recall']+1e-12 for r in rows),
            task_up_among_gold_up=sum(r['methods'][m]['Gold_Recall']>r['methods']['Original']['Gold_Recall']+1e-12 and r['methods'][m]['task_verdict']=='correct' and r['methods']['Original']['task_verdict']!='correct' for r in rows)) for m in ['Global','Adaptive','MMR','Coverage']},
        correct_not_fully_supported=dict(units=sum(r['task_correct'] and not r['fully_supported_answer'] for r in answers),correct_total=sum(r['task_correct'] for r in answers)),
        h2={m:dict(correct=sum(r[m]['task_correct'] for r in h2),fully_supported=sum(r[m]['fully_supported_answer'] for r in h2),
            correct_and_supported=sum(r[m]['correct_and_supported'] for r in h2),gold_complete=sum(r[m]['evidence_recall']==1 for r in h2)) for m in ['A','B','C']},
        causal_identification='No reranker comparison, no graph-edge semantic gold, no source-credibility/conflict gold, no intervention isolating dependency necessity. Frequencies of these causal mechanisms remain unidentifiable.')
    write('mechanism_statistics.json',dict(definitions='All66, 330 logical units. Frequencies distinguish measured proxies from analyst codes; not independent new answer evaluations.',measured=s,coded_summary=new,semantic_code_units=labels))
    print(new)

if __name__=='__main__':main()
