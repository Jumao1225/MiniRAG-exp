"""Offline analysis only. No inference, network, or automatic semantic grading.
final_reviews.json: list of sealed case-level verdict objects using the judge
schema plus decision_origin and rationale. Every case must be explicitly present;
reviewer agreement is NEVER silently substituted for final adjudication.
Optional context_sufficiency.json: list of {query_id, context_sufficiency,
rationale, witnesses}; independently sealed query-level sufficiency adjudication.
"""
import argparse, collections, csv, hashlib, json, math, random, re, statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=Path(__file__).resolve().parent/'runs/v1'
METHODS=['Original','Structured','Verification','Combined']
FIELDS=['task_verdict','support_verdict','context_sufficiency','abstained','unwarranted_abstention']
TASK={'correct','incorrect','partial','abstain','uncertain'}
SUPPORT={'fully_supported','partially_supported','unsupported','faithful_abstention','uncertain'}
SUFF={'sufficient','insufficient','ambiguous'}
SEED=20261019

def read(p,default=None):
    return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else default

def write(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def fraction(k,n): return {'count':k,'denominator':n,'rate':k/n if n else None}

def entire_cost(run):
    """One persisted attempt per folder/payload; response files are mirrors.

    A missing usage receipt leaves the possible charge unknown, never zero.
    Historical pre-connect denials are excluded from service/paid-call counts.
    """
    def summary(records):
        out={'attempts':len(records),'status_counts':dict(collections.Counter(r.get('status','unknown') for r in records)),
             'unknown_usage':sum(not isinstance(r.get('usage'),dict) for r in records),
             'known_usage_tokens':{},'known_latency_seconds_sum':0,'unknown_latency':0,
             'truncated':sum(r.get('finish_reason')=='length' for r in records)}
        for token in ['prompt_tokens','completion_tokens','total_tokens']:
            vals=[(r.get('usage') or {}).get(token) for r in records]
            out['known_usage_tokens'][token]={'sum':sum(v for v in vals if isinstance(v,(int,float))),
                'unknown_calls':sum(not isinstance(v,(int,float)) for v in vals)}
        out['known_latency_seconds_sum']=sum(r['latency_seconds'] for r in records if isinstance(r.get('latency_seconds'),(int,float)))
        out['unknown_latency']=sum(not isinstance(r.get('latency_seconds'),(int,float)) for r in records)
        return out
    calls={};errors=[];mirrors=[];history_stage_counts=collections.Counter()
    for p in sorted((run/'attempts').rglob('*.json')):
        try:
            r=read(p);folder=p.parent.relative_to(run/'attempts').as_posix();digest=r.get('payload_sha256',p.stem)
            key=(folder,digest)
            if key in calls:errors.append('duplicate attempt identity '+str(key));continue
            # Terminal response may exist even if process stopped before updating attempt.
            mirror=run/folder/p.name
            if mirror.exists():
                rr=read(mirror)
                if rr.get('status')=='returned' and r.get('status')!='returned':
                    mirrors.append(str(p.relative_to(run)));r=rr
            calls[key]=r
        except (ValueError,TypeError,AttributeError) as e:errors.append(str(p.relative_to(run))+': '+str(e))
    # Explicitly authorized retries archive real prior service attempts. Even
    # identical payloads represent separate physical attempts, unlike response
    # mirrors. Their failed/unknown usage must remain in the accounting.
    for history_name in ['explicit_retry_history','retry_history']:
        for p in sorted((run/history_name).rglob('*.json')):
            try:
                r=read(p);folder=p.parent.relative_to(run/history_name).as_posix()
                key=(folder,history_name+'/'+p.relative_to(run/history_name).as_posix())
                calls[key]=r;history_stage_counts[history_name]+=1
            except (ValueError,TypeError,AttributeError) as e:errors.append(str(p.relative_to(run))+': '+str(e))
    groups=collections.defaultdict(list)
    for (folder,_),r in calls.items():groups[folder].append(r)
    history=[]
    for p in sorted((run/'preconnect_history').rglob('*.json')):
        try:history.append(read(p))
        except (ValueError,TypeError) as e:errors.append(str(p.relative_to(run))+': '+str(e))
    return {'all_service_attempts':summary(list(calls.values())),
        'by_folder':{f:summary(rs) for f,rs in sorted(groups.items())},
        'preconnect_history_excluded_from_service_cost':{'records':len(history),'status_counts':dict(collections.Counter(r.get('status','unknown') for r in history)),
            'note':'Archived permission-denied pre-connect attempts: no service call and no provider fee attributed.'},
        'attempts_recovered_from_terminal_mirror':mirrors,'format_errors':errors,
        'included_real_retry_history_records':dict(history_stage_counts),
        'note':'All stages including generation, verification, reviews, adjudication and sufficiency; current attempts plus separate real prior attempts in explicit_retry_history and retry_history, including failed, started and invalid_model. Current response mirrors are not additional attempts. Only preconnect_history is excluded as confirmed no-service-call. This inventory overlaps output-referenced physical costs: NEVER add the two. Unknown usage/charge is not zero; no monetary price inferred.'}
def quantile(x,p):
    x=sorted(x);pos=(len(x)-1)*p;a=int(pos);b=min(a+1,len(x)-1)
    return x[a]+(x[b]-x[a])*(pos-a)
def interval(values): return [quantile(values,.025),quantile(values,.975)] if values else None

def bootstrap(d,clusters,reps):
    if not d:return None
    rng=random.Random(SEED); groups=collections.defaultdict(list)
    for q,v in d.items():groups[clusters[q]].append(v)
    keys=sorted(groups); values=[]
    for _ in range(reps):
        sampled=[v for k in rng.choices(keys,k=len(keys)) for v in groups[k]]
        values.append(statistics.mean(sampled))
    return interval(values)

def exact_mcnemar(improved,regressed):
    n=improved+regressed
    return min(1.,2*sum(math.comb(n,k) for k in range(min(improved,regressed)+1))/(2**n)) if n else 1.

def valid(r):
    return (r.get('task_verdict') in TASK and r.get('support_verdict') in SUPPORT and
        r.get('context_sufficiency') in SUFF and all(type(r.get(k)) is bool for k in ['abstained','unwarranted_abstention']))

def metrics(rows,suff,n):
    present=[r for r in rows if r.get('review_available')];out={'evaluated':len(present),'logical_n':n}
    for field in ['task_correct','fully_supported','joint','abstained','unwarranted_abstention']:
        k=sum(r[field] for r in present)
        full=fraction(k,n)
        full['interpretation']='confirmed_successes_lower_bound_not_failure_rate' if field in ['task_correct','fully_supported','joint'] else 'confirmed_events_lower_bound_not_absence_rate'
        full['unresolved']=n-len(present)
        out[field]=dict(full_cohort=full,complete_case=fraction(k,len(present)))
    sq={q for q,s in suff.items() if s=='sufficient'}
    out['false_refusal_independently_sufficient']=dict(fraction(sum(r['abstained'] for r in present if r['query_id'] in sq),len(sq)),unresolved=len(sq)-sum(r['query_id'] in sq for r in present),interpretation='abstention_on_independently_sufficient_context; confirmed_events_lower_bound_not_absence_rate')
    out['independent_sufficiency_missing']=n-len(suff)
    out['issue_counts']=dict(collections.Counter(i for r in present for i in set(r.get('issues',[]))))
    out['task_distribution']=dict(collections.Counter(r['task_verdict'] for r in present))
    out['support_distribution']=dict(collections.Counter(r['support_verdict'] for r in present))
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,default=DEFAULT);ap.add_argument('--bootstrap',type=int,default=10000);args=ap.parse_args();run=args.run
    plan=read(run/'plan.json');assert plan,'Missing frozen plan'
    outputs=read(run/'outputs.json',[]);private=read(run/'private_case_key.json',{});parsed=read(run/'parsed_reviews.json',[])
    finals=read(run/'final_reviews.json'); problems=[]
    qids=sorted({str(j['query_id']) for j in plan['jobs']},key=int);n=len(qids)
    contexts=read(ROOT/'experiments/tinybert_answer_validation/runs/v1/contexts.json',{})
    clusters={q:hashlib.sha256(contexts[q]['question'].encode()).hexdigest() for q in qids}
    audit={'logical_questions':n,'question_text_clusters':len(set(clusters.values())), 'missing_artifacts':[f for f in ['outputs.json','private_case_key.json','parsed_reviews.json','final_reviews.json'] if not (run/f).exists()]}
    conflicts=[];bycase=collections.defaultdict(dict);review_duplicates=set()
    for r in parsed:
        if r.get('reviewer') in bycase[r['case_id']]:
            problems.append('duplicate reviewer '+r['case_id']);review_duplicates.add((r['case_id'],r.get('reviewer')))
        bycase[r['case_id']][r.get('reviewer')]=r
    for case,reviewer in review_duplicates:bycase[case].pop(reviewer,None)
    agreement={};disagreements=[]
    for field in FIELDS:
        pairs=[(rs['A'][field],rs['B'][field]) for rs in bycase.values() if all(k in rs and field in rs[k] for k in ['A','B'])]
        agreement[field]=fraction(sum(a==b for a,b in pairs),len(pairs))
    issuepairs=[(set(rs['A'].get('issues',[])),set(rs['B'].get('issues',[]))) for rs in bycase.values() if all(k in rs and isinstance(rs[k].get('issues'),list) for k in ['A','B'])]
    agreement['issues_set']=fraction(sum(a==b for a,b in issuepairs),len(issuepairs))
    for case,rs in bycase.items():
        if any(k not in rs or not valid(rs[k]) for k in ['A','B']) or any(rs['A'].get(f)!=rs['B'].get(f) for f in FIELDS) or set(rs['A'].get('issues',[]))!=set(rs['B'].get('issues',[])):disagreements.append(case)
    finalmap={}
    if finals is not None:
        assert isinstance(finals,list),'final_reviews must be list'
        finalcounts=collections.Counter(r['case_id'] for r in finals)
        for r in finals:
            case=r['case_id']
            if finalcounts[case]>1:
                conflicts.append('duplicate final '+case);continue
            if not valid(r):problems.append('invalid final '+case);continue
            if not r.get('decision_origin') or not r.get('rationale'):problems.append('missing final provenance '+case);continue
            finalmap[case]=r
    mapping={};mapgroups=collections.defaultdict(list)
    for case,items in private.items():
        for r in items:mapgroups[(str(r['query_id']),r['method'])].append((case,r))
    ogroups=collections.defaultdict(list)
    for r in outputs:ogroups[(str(r['query_id']),r['method'])].append(r)
    omap={};blocked=set()
    for key,items in ogroups.items():
        if len(items)!=1:conflicts.append('duplicate output '+str(key));blocked.add(key);continue
        if key[0] not in qids or key[1] not in METHODS:problems.append('out-of-domain output '+str(key));continue
        omap[key]=items[0]
    for key,items in mapgroups.items():
        if len(items)!=1:conflicts.append('duplicate/conflicting mapping '+str(key));blocked.add(key);continue
        case,mapped=items[0];o=omap.get(key)
        if o and mapped.get('answer')!=o.get('answer'):
            conflicts.append('mapping/output answer conflict '+str(key));blocked.add(key);continue
        mapping[key]=case
    for key in blocked:omap.pop(key,None);mapping.pop(key,None)
    suffrows=read(run/'context_sufficiency.json',[]);suff={};suffcounts=collections.Counter(str(r.get('query_id')) for r in suffrows)
    for r in suffrows:
        q=str(r.get('query_id'))
        if q not in qids:problems.append('out-of-domain sufficiency '+q);continue
        if suffcounts[q]>1:conflicts.append('duplicate sufficiency '+q);continue
        if r.get('context_sufficiency') in SUFF and r.get('rationale'):suff[q]=r['context_sufficiency']
        else:problems.append('invalid sufficiency '+q)
    suffconf=[]
    for q in qids:
        vals={r['context_sufficiency'] for case,r in finalmap.items() if any(str(x['query_id'])==q for x in private.get(case,[]))}
        if len(vals)>1:suffconf.append({'query_id':q,'verdicts':sorted(vals)})
    rows=[];physical={}
    for q in qids:
        for method in METHODS:
            o=omap.get((q,method),{});case=mapping.get((q,method));r=finalmap.get(case) if o else None;row=dict(query_id=q,method=method,case_id=case,output_available=bool(o),review_available=bool(r),parse_error=o.get('parse_error'),invalid_conflict=(q,method) in blocked)
            answer=o.get('answer')
            row['answer_characters']=len(answer) if isinstance(answer,str) else None
            row['answer_english_words']=len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*",answer)) if isinstance(answer,str) else None
            paths=[]
            if o.get('receipt'):paths.append(ROOT/o['receipt'])
            if method in ['Verification','Combined'] and o.get('parent_payload_sha256'):paths.insert(0,run/'generation'/(o['parent_payload_sha256']+'.json'))
            receipts=[]
            for p in paths:
                rec=read(p)
                if rec is None:problems.append('missing receipt '+str(p));continue
                receipts.append(rec);physical[str(p)]=rec
            row['cost_receipts_complete']=len(receipts)==(2 if method in ['Verification','Combined'] else 1)
            latencies=[x.get('latency_seconds') for x in receipts]
            row['latency_seconds']=sum(latencies) if row['cost_receipts_complete'] and all(isinstance(v,(int,float)) for v in latencies) else None
            for token in ['prompt_tokens','completion_tokens','total_tokens']:
                vals=[(x.get('usage') or {}).get(token) for x in receipts]
                row[token]=sum(vals) if row['cost_receipts_complete'] and all(isinstance(v,(int,float)) for v in vals) else None
            row['truncated']=any(x.get('finish_reason')=='length' for x in receipts)
            if r:
                row.update({k:r.get(k) for k in FIELDS+['issues','rationale','witnesses','source_ids']})
                row.update(task_correct=int(r['task_verdict']=='correct'),fully_supported=int(r['support_verdict']=='fully_supported'),joint=int(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported'))
            rows.append(row)
    result=dict(status='final_reviews_available' if finals is not None else 'pending_final_reviews_no_quality_scores',audit=audit,review_agreement=agreement,review_disagreement_case_ids=disagreements,sufficiency_cross_answer_disagreements=suffconf,problems=problems)
    result['conflicts']=sorted(set(conflicts))
    if conflicts:result['status']='invalid_conflicts'
    result['entire_experiment_cost']=entire_cost(run)
    result['cost']={'physical_unique_calls':len(physical),'physical_tokens':{t:sum(v for r in physical.values() if isinstance(v:=(r.get('usage') or {}).get(t),(int,float))) for t in ['prompt_tokens','completion_tokens','total_tokens']},'physical_service_seconds_known_sum':sum(r['latency_seconds'] for r in physical.values() if isinstance(r.get('latency_seconds'),(int,float))),'physical_unknown_latency_calls':sum(not isinstance(r.get('latency_seconds'),(int,float)) for r in physical.values()),'note':'Physical charges deduplicated by receipt path; logical arm costs include parent generation. Service latency excludes queue time, is not wall-clock makespan. Missing token usage is not zero-cost.'}
    result['cost']['physical_missing_usage']=sum(not r.get('usage') for r in physical.values())
    result['cost']['by_method']={m:{t:{'observed':len(v:=[r[t] for r in rows if r['method']==m and r[t] is not None]),'sum':sum(v),'mean':statistics.mean(v) if v else None,'median':statistics.median(v) if v else None} for t in ['prompt_tokens','completion_tokens','total_tokens','latency_seconds']} for m in METHODS}
    result['answer_length']={'by_method':{m:{field:{'observed':len(v:=[r[field] for r in rows if r['method']==m and r[field] is not None]),'mean':statistics.mean(v) if v else None,'median':statistics.median(v) if v else None} for field in ['answer_characters','answer_english_words']} for m in METHODS},
        'note':'Final-answer characters count Unicode code points, including whitespace/formatting; English words are alphabetic sequences with internal apostrophes/hyphens. These are not tokenizer counts. Prompt structure and answer length co-vary; effects cannot be attributed solely to structured reasoning.'}
    result['audit'].update(missing_outputs=[f'{q}/{m}' for q in qids for m in METHODS if (q,m) not in omap],missing_final_cases=sorted(set(private)-set(finalmap)),truncated_rows=[f"{r['query_id']}/{r['method']}" for r in rows if r['truncated']],output_parse_errors=[f"{r['query_id']}/{r['method']}" for r in rows if r['parse_error']])
    if finals is not None:
        result['metrics']={m:metrics([r for r in rows if r['method']==m],suff,n) for m in METHODS}
        old=read(ROOT/'experiments/tinybert_answer_validation/runs/v1/per_query_answers.json',[])
        cohorts={'legacy_sufficient_failures':['3','8','10','21','22','49'],'legacy_correct_partial_support':[str(r['query_id']) for r in old if r['method']=='TinyBERT' and r['task_verdict']=='correct' and r['support_verdict']=='partially_supported']}
        result['cohorts']={c:{'query_ids':qs,'metrics':{m:metrics([r for r in rows if r['method']==m and r['query_id'] in qs],{q:s for q,s in suff.items() if q in qs},len(qs)) for m in METHODS}} for c,qs in cohorts.items()}
        lookup={(r['query_id'],r['method']):r for r in rows};tests=[]
        legacy={str(r['query_id']):r for r in old if r['method']=='TinyBERT'}
        for c,qs in cohorts.items():
            transitions=[]
            for q in qs:
                lr=legacy.get(q,{})
                baseline=lookup[q,'Original']
                item={'query_id':q,'legacy_diagnostic_only':{k:lr.get(k) for k in ['task_verdict','support_verdict','task_correct','fully_supported_answer','correct_and_supported']},'contemporary':{}}
                for m in METHODS:
                    rr=lookup[q,m]
                    record={'review_available':rr['review_available'],'output_available':rr['output_available']}
                    if rr['review_available']:
                        record.update({k:rr.get(k) for k in ['task_verdict','support_verdict','task_correct','fully_supported','joint','abstained','unwarranted_abstention','issues','answer_characters','answer_english_words']})
                        record['legacy_label_to_current_label_diagnostic']={k:{'legacy':lr.get(k),'contemporary':rr[k]} for k in ['task_verdict','support_verdict']}
                        if baseline['review_available']:
                            record['versus_contemporary_original']={e:('improved' if rr[e]>baseline[e] else 'regressed' if rr[e]<baseline[e] else 'unchanged') for e in ['task_correct','fully_supported','joint']}
                    item['contemporary'][m]=record
                transitions.append(item)
            result['cohorts'][c]['per_query_transitions']=transitions
            result['cohorts'][c]['transition_note']='Legacy TinyBERT labels define historical diagnostic membership only; they are not contemporary masked scores or paired causal baselines. Intervention transitions compare only contemporary Original and masked final scores.'
        for m in METHODS[1:]:
            for endpoint in ['task_correct','fully_supported','joint']:
                pairs={q:(lookup[q,'Original'][endpoint],lookup[q,m][endpoint]) for q in qids if lookup[q,'Original']['review_available'] and lookup[q,m]['review_available']}
                improved=sum(a<b for a,b in pairs.values());regressed=sum(a>b for a,b in pairs.values());d={q:b-a for q,(a,b) in pairs.items()}
                representatives={}
                for q in qids:representatives.setdefault(clusters[q],q)
                cpairs={q:pairs[q] for q in representatives.values() if q in pairs}
                ci=sum(a<b for a,b in cpairs.values());cr=sum(a>b for a,b in cpairs.values())
                unique_test=dict(paired_n=len(cpairs),improved=ci,regressed=cr,p_exact=exact_mcnemar(ci,cr),selection='Lowest numeric query_id per identical question-text cluster, chosen before examining outcomes; no replacement if representative missing.')
                tests.append(dict(method=m,endpoint=endpoint,paired_n=len(pairs),improved=improved,regressed=regressed,p_exact=exact_mcnemar(improved,regressed),inference_scope='exploratory_within_selected_66_questions',unique_question_text_mcnemar=unique_test,difference=statistics.mean(d.values()) if d else None,paired_bootstrap_ci=bootstrap(d,{q:q for q in qids},args.bootstrap),question_cluster_bootstrap_ci=bootstrap(d,clusters,args.bootstrap)))
        maximum=0
        for i,t in enumerate(sorted(tests,key=lambda x:x['p_exact'])):maximum=max(maximum,min(1,(9-i)*t['p_exact']));t['p_holm_9']=maximum
        maximum=0
        for i,t in enumerate(sorted(tests,key=lambda x:x['unique_question_text_mcnemar']['p_exact'])):
            u=t['unique_question_text_mcnemar'];maximum=max(maximum,min(1,(9-i)*u['p_exact']));u['p_holm_9']=maximum
        result['paired_comparisons']=tests
        result['factorial_interaction']={}
        for endpoint in ['task_correct','fully_supported','joint']:
            d={q:lookup[q,'Combined'][endpoint]-lookup[q,'Structured'][endpoint]-lookup[q,'Verification'][endpoint]+lookup[q,'Original'][endpoint] for q in qids if all(lookup[q,m]['review_available'] for m in METHODS)}
            result['factorial_interaction'][endpoint]={'complete_quadruples':len(d),'difference_in_differences':statistics.mean(d.values()) if d else None,'note':'Descriptive 2x2 prompt interaction; no mechanistic or generality claim.'}
        result['equal_question_cluster_sensitivity']={}
        for m in METHODS:
            result['equal_question_cluster_sensitivity'][m]={}
            for endpoint in ['task_correct','fully_supported','joint']:
                gs=collections.defaultdict(list)
                for r in rows:
                    if r['method']==m and r['review_available']:gs[clusters[r['query_id']]].append(r[endpoint])
                result['equal_question_cluster_sensitivity'][m][endpoint]={'evaluated_clusters':len(gs),'mean_of_within_cluster_rates':statistics.mean(statistics.mean(v) for v in gs.values()) if gs else None}
        result['reviewer_sensitivity']={reviewer:{m:metrics([dict(row,review_available=True,task_verdict=rr['task_verdict'],support_verdict=rr['support_verdict'],task_correct=int(rr['task_verdict']=='correct'),fully_supported=int(rr['support_verdict']=='fully_supported'),joint=int(rr['task_verdict']=='correct' and rr['support_verdict']=='fully_supported'),abstained=rr['abstained'],unwarranted_abstention=rr['unwarranted_abstention'],issues=rr.get('issues',[])) for row in rows if row['method']==m and row['output_available'] and not row['invalid_conflict'] and valid(rr:=bycase.get(row['case_id'],{}).get(reviewer,{}))],suff,n) for m in METHODS} for reviewer in ['A','B']}
    validity=read(run/'evaluation_validity.json')
    if validity:
        result['evaluation_validity']=validity
        if validity.get('trusted_full_66_effects_verified') is False:
            result['status']='complete_automatic_labels_but_invalid_primary_evaluation'
            result['quality_label_interpretation']='Observed unreliable same-model labels; not verified correctness/support rates or bounds on task truth.'
            def mark(value):
                if isinstance(value,dict):
                    if 'interpretation' in value:value['interpretation']='raw_same_model_labels_only; no trusted truth bounds'
                    if 'inference_scope' in value:value['inference_scope']='conditional_on_invalid_same_model_labels; not evidence of model effect'
                    for child in value.values():mark(child)
                elif isinstance(value,list):
                    for child in value:mark(child)
            mark(result)
            for row in rows:row['scoring_status']='invalid_automatic_grade' if row['review_available'] else 'not_scored'
    write(run/'analysis.json',result);write(run/'per_query_results.json',rows)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (run/'per_query_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fields);writer.writeheader();writer.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in rows)
    print(result['status'], 'questions',n,'clusters',len(set(clusters.values())),'finals',len(finalmap),'disagreements',len(disagreements),'problems',len(problems))
if __name__=='__main__':main()
