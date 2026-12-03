"""Post-generation blinded review and paired inference for replication_215."""
import argparse
from collections import Counter, defaultdict
from math import comb
import json
import random
import re

from evaluate import fact_covered, intervals_for, read, sha, write
from replication_215 import ARMS, OUT, RUN, SEED, mark
import selector_auto as auto
import selector_v5_unified as review

CITATION=re.compile(r'\bdoc_\d+(?:_\d+){0,2}\b')
VERIFY="""Review this single answer and context. Output an object with supported (boolean), citation
(accurate/inaccurate/missing/not_applicable), witnesses (array of {id,quote}), support_reason,
citation_reason, and error_types. Judge every material claim against the actual full context.
A wrong answer citation can coexist with context support. Cite short uninterrupted excerpts
from their exact blocks. Missing evidence for a material assertion is unsupported. An explained
abstention can be supported when the context cannot resolve the question. For a supported
abstention without additional factual claims use an empty witnesses array. Do not use a
reference answer or any outside knowledge. Return only the JSON object."""
CVERIFY=review.CORRECT+"""
Pay particular attention to the overall conclusion and to the distinction between answer
slots and evidence caveats. Return a keyed JSON object even when there is one item.
"""


def support_valid(obj):
    return isinstance(obj,dict) and type(obj.get('supported')) is bool and obj.get('citation') in (
        'accurate','inaccurate','missing','not_applicable')


def block_coverage(obj,context):
    if not support_valid(obj):
        return None,{}
    if not obj['supported'] or obj['citation']=='not_applicable':
        return obj['supported'],{}
    blocks=dict(review.BLOCK.findall(context))
    witnesses=obj.get('witnesses')
    if not isinstance(witnesses,list) or not witnesses:
        return None,{}
    fixes={}
    for index,w in enumerate(witnesses):
        if not isinstance(w,dict):
            return None,fixes
        cid=str(w.get('id') or '').strip('[]').removeprefix('Source ')
        quote=review.normalize(str(w.get('quote') or ''))
        if review.quote_present(quote,review.normalize(blocks.get(cid,''))):
            continue
        parts=cid.split('_')
        if len(parts)!=4:
            return None,fixes
        prefix='_'.join(parts[:2])+'_'
        matches=[k for k,b in blocks.items() if k.startswith(prefix)
                 and review.quote_present(quote,review.normalize(b))]
        if not matches:
            return None,fixes
        fixes[str(index)]=dict(original_id=cid,verified_ids=matches)
    return True,fixes


def prepare():
    cases=read(OUT/'selection.json')
    plan=read(OUT/'reader_plan.json')['mapping']
    complete=read(OUT/'reader_completion.json')
    seal=read(OUT/'selection_seal.json')
    assert sha(OUT/'selection.json')==seal['selection_sha256']
    assert sha(OUT/'execution_protocol.json')==seal['protocol_sha256']
    assert sha(OUT/'reader_plan.json')==complete['reader_plan_sha256']
    refs={str(r['qid']):r for r in read(RUN/'data/dev_evaluation.json') if str(r['qid']) in cases}
    assert len(cases)==len(refs)==215
    correct={}
    support={}
    for q,arms in plan.items():
        for arm,key in arms.items():
            if key not in complete['returned']:
                continue
            receipt=read(OUT/'receipts/reader'/f'{key}.json')
            item=dict(question=cases[q]['question'],response=receipt['output'])
            correct[key]=dict(item,reference=refs[q]['answer'])
            support[key]=dict(item,context=cases[q]['arms'][arm]['context'])
    return cases,plan,complete,refs,correct,support


def audit(plan,correct,support):
    cr=read(OUT/'correct.json')
    sr=read(OUT/'support_single_recovered.json')
    triggers=defaultdict(set)
    for q,arms in plan.items():
        keys=set(arms.values())&correct.keys()
        cvalues={cr.get(k,{}).get('correct') for k in keys}
        svalues={block_coverage(sr.get(k),support[k]['context'])[0] for k in keys}
        for k in keys:
            if None in cvalues or len(cvalues)>1:
                triggers[k].add('correctness_missing_or_discordant')
            if None in svalues or len(svalues)>1:
                triggers[k].add('support_missing_unverified_or_discordant')
            blocks=dict(review.BLOCK.findall(support[k]['context']))
            if set(CITATION.findall(support[k]['response']))-blocks.keys():
                triggers[k].add('invalid_reader_id')
    frozen=dict(triggers={k:sorted(v) for k,v in triggers.items()},correct_prompt=CVERIFY,
        support_prompt=VERIFY,raw_correct_sha256=sha(OUT/'correct.json'),
        raw_support_sha256=sha(OUT/'support_single_recovered.json'),reviewer_sha256=sha(__file__),
        rule='Second blind review for all variants of a disputed question. Use grounded second decisions; unresolved cases require source adjudication.')
    auto.frozen(OUT/'adjudication_protocol.json',frozen)
    mark('source_adjudication',triggered_unique_answers=len(triggers))
    need_c={k:correct[k] for k,v in triggers.items() if 'correctness_missing_or_discordant' in v}
    need_s={k:support[k] for k,v in triggers.items() if 'support_missing_unverified_or_discordant' in v}
    new_c=review.score_cases('correct_adjudication',CVERIFY,need_c,8,3000,
        lambda x:isinstance(x,dict) and type(x.get('correct')) is bool)
    def reconsider(item):
        key,data=item
        r=auto.call('support_adjudication',key,VERIFY,
                    json.dumps(data,ensure_ascii=False),3300)
        obj=r.get('parsed')
        if isinstance(obj,dict) and '0' in obj:
            obj=obj['0']
        return key,obj if support_valid(obj) else None
    new_s=dict(review.parallel(reconsider,need_s.items()))
    write(OUT/'support_adjudication.json',new_s)
    return cr,sr,new_c,new_s


def decisions(plan,complete,support,cr,sr,new_c,new_s):
    manual_path=OUT/'source_review_overrides.json'
    manual=read(manual_path) if manual_path.exists() else {}
    assert set(manual)<=support.keys() and all(isinstance(v.get('reason'),str) and v['reason'].strip()
                                               for v in manual.values())
    judgments={}
    unresolved={}
    for key in complete['returned']:
        first_c=cr.get(key,{})
        second_c=new_c.get(key,{})
        first_s=sr.get(key,{})
        second_s=new_s.get(key)
        sc,relocations=block_coverage(second_s,support[key]['context'])
        if sc is None:
            sc,relocations=block_coverage(first_s,support[key]['context'])
            used_s=first_s
        else:
            used_s=second_s
        correct=second_c.get('correct',first_c.get('correct'))
        citation=used_s.get('citation')
        blocks=dict(review.BLOCK.findall(support[key]['context']))
        ids=set(CITATION.findall(support[key]['response']))
        bad=sorted(ids-blocks.keys())
        if bad:
            citation='inaccurate'
        elif citation=='accurate' and not ids:
            citation='missing'
        item=dict(correct=correct,supported=sc,citation=citation,incorrect_ids=bad,
                  original_correct=first_c,original_support=first_s,
                  adjudication_correct=second_c,adjudication_support=second_s,
                  verified_witness_relocations=relocations)
        if key in manual:
            for f in ('correct','supported','citation'):
                if f in manual[key]:
                    item[f]=manual[key][f]
            item['source_review']=manual[key]['reason']
        assert item['correct'] in (True,False,None) and item['supported'] in (True,False,None)
        judgments[key]=item
        if None in (item['correct'],item['supported'],item['citation']):
            unresolved[key]=dict(packet=support[key],scores=item)
    for key in complete['failed']:
        judgments[key]=dict(correct=False,supported=False,citation='generation_failed')
    write(OUT/'adjudicated_unique.json',judgments)
    write(OUT/'adjudication_needed.json',unresolved)
    if unresolved:
        mark('source_review_pending',unresolved_unique=len(unresolved))
    return judgments,unresolved


def recover_unresolved(unresolved, correct, support, new_c, new_s):
    """A final independent retry for scoring transport, schema, or grounding failures."""
    prompt=VERIFY+"""
Use only 5–12 consecutive words for each witness, and confirm that you copied
them exactly. If support cannot be grounded in the supplied blocks, mark
supported false with the material unsupported claim and reason.
"""
    auto.frozen(OUT/'review_recovery_protocol.json',dict(
        keys=sorted(unresolved),support_prompt=prompt,support_cap=4800,
        rule='Retry only unresolved dimensions; all recovered positive support still requires grounded quotations.'))
    needs_c={k:correct[k] for k,row in unresolved.items() if row['scores']['correct'] is None}
    needs_s={k:support[k] for k,row in unresolved.items()
             if None in (row['scores']['supported'],row['scores']['citation'])}
    recovered_c=review.score_cases('correct_recovery',CVERIFY,needs_c,1,3800,
        lambda x:isinstance(x,dict) and type(x.get('correct')) is bool)
    def invoke(item):
        key,data=item
        result=auto.call('support_recovery',key,prompt,
                         json.dumps(data,ensure_ascii=False),4800).get('parsed')
        if isinstance(result,dict) and '0' in result:
            result=result['0']
        return key,result if support_valid(result) else None
    recovered_s=dict(review.parallel(invoke,needs_s.items()))
    write(OUT/'review_recovery.json',dict(correct=recovered_c,support=recovered_s))
    new_c.update(recovered_c)
    new_s.update({k:r for k,r in recovered_s.items() if r is not None})


def paired(rows,baseline,variant,metric,group_ids):
    values={q:int(r[variant][metric])-int(r[baseline][metric]) for q,r in rows.items()}
    counts=Counter(values.values())
    n=len(values)
    if not n:
        return dict(n=0)
    rng=random.Random(SEED)
    scores=list(values.values())
    ordered=sorted(sum(rng.choices(scores,k=n))/n for _ in range(10000))
    clusters=defaultdict(list)
    for q,delta in values.items():
        clusters[group_ids[q]].append(delta)
    groups=[(sum(x),len(x)) for x in clusters.values()]
    grouped=[]
    for _ in range(10000):
        sampled=rng.choices(groups,k=len(groups))
        grouped.append(sum(x[0] for x in sampled)/sum(x[1] for x in sampled))
    grouped.sort()
    discord=counts[1]+counts[-1]
    p=min(1,2*sum(comb(discord,k) for k in range(min(counts[1],counts[-1])+1))/2**discord)
    def ci(data):
        return [100*data[249],100*data[9749]]
    return dict(n=n,improved=counts[1],degraded=counts[-1],tied=counts[0],
        delta_pp=100*sum(scores)/n,ci95_pp=ci(ordered),group_ci95_pp=ci(grouped),
        groups=len(groups),exact_mcnemar_p=p)


def finish(cases,plan,refs,judgments):
    chunks={c['id']:c for c in read(RUN/'chunks.json')}
    root=OUT.parents[4]
    by_url={d['url']:d['body'] for d in read(root/'dataset/MultiHop-RAG/raw/corpus.json')}
    bodies={d['id']:by_url[d['url']] for d in read(root/'dataset/MultiHop-RAG/document_manifest.json')}
    rows={}
    for q,arms in plan.items():
        rows[q]={}
        for a,k in arms.items():
            r=judgments[k]
            evidence=refs[q]['evidence']
            spans=intervals_for(cases[q]['arms'][a]['selected'],chunks)
            hits=[fact_covered(f,spans,bodies) for f in evidence]
            rows[q][a]=dict(key=k,correct=r['correct'],supported=r['supported'],
                            primary=r['correct'] and r['supported'],citation=r['citation'],gold=hits)
    groups=read(RUN/'data/split_manifest.json')['group_ids']
    cohorts={'all':rows,'null':{q:r for q,r in rows.items() if refs[q]['question_type']=='null_query'}}
    cohorts['non_null']={q:r for q,r in rows.items() if q not in cohorts['null']}
    counts={}
    comparisons={}
    for cohort,subset in cohorts.items():
        counts[cohort]={a:dict(questions=len(subset),correct=sum(r[a]['correct'] for r in subset.values()),
            supported=sum(r[a]['supported'] for r in subset.values()),primary=sum(r[a]['primary'] for r in subset.values()),
            facts=sum(len(r[a]['gold']) for r in subset.values()),
            gold_hits=sum(sum(r[a]['gold']) for r in subset.values()),
            complete_gold=sum(bool(r[a]['gold']) and all(r[a]['gold']) for r in subset.values()),
            citation=Counter(r[a]['citation'] for r in subset.values())) for a in ARMS}
        comparisons[cohort]={f'{a}_to_{b}':{m:paired(subset,a,b,m,groups)
            for m in ('correct','supported','primary')} for a,b in [('A','v5'),('locator','v5'),('A','locator')]}
    for cohort,subset in cohorts.items():
        for a,b in [('A','v5'),('locator','v5'),('A','locator')]:
            target=comparisons[cohort][f'{a}_to_{b}']
            non_null={q:{arm:dict(complete=bool(r[arm]['gold']) and all(r[arm]['gold']))
                        for arm in (a,b)} for q,r in subset.items() if r[a]['gold']}
            target['complete_gold']=paired(non_null,a,b,'complete',groups)
            target['gold_fact_transitions']=dict(
                gained=sum(y and not x for r in subset.values() for x,y in zip(r[a]['gold'],r[b]['gold'])),
                lost=sum(x and not y for r in subset.values() for x,y in zip(r[a]['gold'],r[b]['gold'])))
            cited={q:{arm:dict(accurate=r[arm]['citation']=='accurate') for arm in (a,b)}
                   for q,r in subset.items()
                   if all(r[arm]['citation'] not in ('not_applicable','generation_failed') for arm in (a,b))}
            target['citation_accuracy_applicable_pairs']=paired(cited,a,b,'accurate',groups)
    cost={}
    for path in OUT.rglob('attempts'):
        for kind in path.iterdir():
            attempts=[read(p) for p in kind.glob('*.json')]
            usage=[r['usage'] for r in attempts if isinstance(r.get('usage'),dict)]
            durations=sorted(r['latency_seconds'] for r in attempts if 'latency_seconds' in r)
            cost[str(kind.relative_to(OUT))]=dict(attempts=len(attempts),usage_receipts=len(usage),
                tokens={k:sum(u.get(k) or 0 for u in usage) for k in ('prompt_tokens','completion_tokens','total_tokens')},
                median_request_seconds=durations[len(durations)//2] if durations else None,
                sum_request_seconds=sum(durations))
    primary=comparisons['all']['A_to_v5']['primary']
    decision=('positive_supported_replication' if primary['ci95_pp'][0]>0 else
              'negative_supported_replication' if primary['ci95_pp'][1]<0 else 'inconclusive')
    write(OUT/'final_summary.json',dict(counts=counts,comparisons=comparisons,cost=cost,
        primary_decision=decision,rows=rows,independent_test_run=False))
    report(counts,comparisons,cost,decision)
    mark('complete',questions=len(rows))


def report(counts,comparisons,cost,decision):
    def fraction(a,b):
        return f'{a}/{b}'
    lines=['# 215 道开发题复验','','## 结果','',
        '| 组别 | 正确 | 上下文支持 | 正确且受支持 | Gold 事实 | Gold 完整题 | 引用准确 / 适用 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for arm in ARMS:
        x=counts['all'][arm]
        n=x['questions']
        citation=x['citation']
        denominator=n-citation['not_applicable']-citation['generation_failed']
        fields=[fraction(x[key],n) for key in ('correct','supported','primary')]
        fields.extend([fraction(x['gold_hits'],x['facts']),
            fraction(x['complete_gold'],counts['non_null'][arm]['questions']),
            fraction(citation['accurate'],denominator)])
        lines.append('| '+' | '.join([arm,*fields])+' |')
    lines+=['','## 配对结果','',
        '| 对照 | 指标 | 改善 / 退化 / 持平 | 差值（百分点） | 题级 95% CI | 分组 95% CI | McNemar p |',
        '|---|---|---:|---:|---:|---:|---:|']
    labels={'correct':'严格正确','supported':'上下文支持','primary':'正确且受支持',
            'complete_gold':'Gold 完整题','citation_accuracy_applicable_pairs':'引用准确（双方适用）'}
    for contrast,metrics in comparisons['all'].items():
        for metric,label in labels.items():
            row=metrics[metric]
            if not row['n']:
                continue
            flag='（主比较）' if contrast=='A_to_v5' and metric=='primary' else '（探索）'
            interval='至'.join(f'{x:.2f}' for x in row['ci95_pp'])
            grouped='至'.join(f'{x:.2f}' for x in row['group_ci95_pp'])
            lines.append(f"| {contrast} | {label}{flag} | {row['improved']} / {row['degraded']} / {row['tied']} | "
                         f"{row['delta_pp']:.2f} | {interval} | {grouped} | {row['exact_mcnemar_p']:.4g} |")
    lines+=['','## Null 题','',
        '| 组别 | 正确 | 正确且受支持 |','|---|---:|---:|']
    for arm,x in counts['null'].items():
        lines.append(f"| {arm} | {x['correct']}/{x['questions']} | {x['primary']}/{x['questions']} |")
    conclusion={'positive_supported_replication':'主指标题级区间全在零以上。',
        'negative_supported_replication':'主指标题级区间全在零以下。',
        'inconclusive':'主指标题级区间包含零，复验结果不确定。'}[decision]
    lines+=['',conclusion,'题级配对与按既有近重复组重采样各使用 10,000 次。'
        '正向正确率结论需要独立检查正确率区间。','',
        '同一配置模型用于生成及模型评分；争议判定和原文回执另存。'
        'Reader 最终失败按该组未正确、未支持计分。引用指标分母排除不适用及生成失败，缺引用仍计入。'
        '本轮范围是 215 道开发题。','',
        '## 调用成本','','| 阶段 | 尝试 | 有用量回执 | 总 tokens | 请求耗时合计（秒） |',
        '|---|---:|---:|---:|---:|']
    for kind,row in cost.items():
        lines.append(f"| {kind} | {row['attempts']} | {row['usage_receipts']} | "
                     f"{row['tokens']['total_tokens']} | {row['sum_request_seconds']:.1f} |")
    lines+=['','[逐题结果和分母](final_summary.json) · [逐份复核](adjudicated_unique.json)']
    (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--local-only',action='store_true')
    args=parser.parse_args()
    auto.OUT=review.OUT=OUT
    cases,plan,complete,refs,correct,support=prepare()
    if args.local_only:
        scores=(read(OUT/'correct.json'),read(OUT/'support_single_recovered.json'),
                read(OUT/'correct_adjudication.json'),read(OUT/'support_adjudication.json'))
    else:
        scores=audit(plan,correct,support)
    recovery_path=OUT/'review_recovery.json'
    if recovery_path.exists():
        recovered=read(recovery_path)
        scores[2].update(recovered['correct'])
        scores[3].update({k:r for k,r in recovered['support'].items() if r is not None})
    judgments,unresolved=decisions(plan,complete,support,*scores)
    if unresolved and not args.local_only and not recovery_path.exists():
        recover_unresolved(unresolved,correct,support,scores[2],scores[3])
        judgments,unresolved=decisions(plan,complete,support,*scores)
    if unresolved:
        print(f'{len(unresolved)} source decisions require adjudication.',flush=True)
        return
    finish(cases,plan,refs,judgments)


if __name__=='__main__':
    main()
