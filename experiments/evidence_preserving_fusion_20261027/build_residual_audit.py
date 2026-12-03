"""Offline diagnostic materialization. Reads Gold/grades; NEVER an inference module."""
from __future__ import annotations
import collections,csv,hashlib,json,random,re,sys
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
SOURCE=BASE/'source_scope_acc_v1'
OUT=BASE/'residual_audit_v1'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def terms(s):return set(re.findall(r'[a-z0-9]+',s.lower()))-set('what when where which who does did do the a an of to in on at for with and is it his her their li hua lihua'.split())


def excerpt(content,query,answer):
    """Display aid only. Full sources remain in each packet; not an evidence verdict."""
    qt=terms(query);at=terms(answer);lines=content.splitlines()
    ranked=sorted(range(len(lines)),key=lambda i:(-3*len(terms(lines[i])&at)-len(terms(lines[i])&qt),i))
    keep=sorted(set([0]+ranked[:4]))
    return [dict(line=i+1,quote=lines[i]) for i in keep]


def main():
    if OUT.exists():raise RuntimeError('Audit directory already exists; do not overwrite frozen inputs')
    OUT.mkdir()
    predictions=read(SOURCE/'predictions.json');rows=[x for x in predictions if x['method']=='StrictScope']
    assert len(rows)==637
    qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    mapping=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    docs=read(ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    ratings={(x['query_id'],x['method']):x['rating']['rating'] for x in read(SOURCE/'evaluation_summary.json')['rows']}
    rankings=read(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
    wrong=[x['qid'] for x in rows if x['task_verdict']!='correct']
    rng=random.Random(20261028);controls=[]
    for typ,n in [('Multi',5),('Single',12),('Null',3)]:
        eligible=sorted([x['qid'] for x in rows if x['type']==typ and x['task_verdict']=='correct' and x['qid'] not in ['55','61']],key=int)
        controls+=rng.sample(eligible,n)
    sentinels=['55','61']
    cohort=wrong+controls+sentinels
    assert len(wrong)==65 and len(set(cohort))==87
    inputs=[SOURCE/'predictions.json',SOURCE/'evaluation_summary.json',SOURCE/'final_comparison.json',
        ROOT/'dataset/LiHua-World/qa/query_set.json',ROOT/'experiments/motivation_audit/support_mapping.json',
        ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json',ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json',
        ROOT/'experiments/qa_blind_review_20261018/rubric.json',ROOT/'experiments/full_lihua_acc_20261021/EVALUATION_PROTOCOL.md']
    protocol=dict(status='FROZEN_OFFLINE_DIAGNOSTIC_SCOPE',method='StrictScope',questions=637,
        residual_qids=wrong,random_correct_controls=controls,random_seed=20261028,
        known_correct_sentinels=sentinels,additional_known_grading_sentinel=dict(qid='254',method='Current'),
        audit='One native AI, nonblind post-hoc core-evidence triage; not human gold, not exhaustive all-claim support adjudication.',
        reference_coverage='Exact mapped chunk/document coverage is a proxy, not semantic sufficiency; alternate evidence may be valid.',
        inference_boundary='Gold, grades and these packets are diagnostic inputs only. They must never be read by a deployed selector or query parser.',
        original_results_unchanged=True,remote_calls=0,model_forward_passes=0,
        source_hashes={str(p.relative_to(ROOT)):sha(p) for p in inputs})
    write(OUT/'protocol.json',protocol)
    byid={x['qid']:x for x in rows};coverage=[];flags=[]
    for row in rows:
        qid=row['qid'];m=mapping[qid];ctx=read(SOURCE/'contexts'/(qid+'.json'));value=ctx['methods']['StrictScope']
        selected=set(value['selected_chunk_ids']);selected_docs={chunks[c]['full_doc_id'] for c in selected}
        gold=set(m['chunk_ids']);gold_docs=set(m['doc_ids']);missing=sorted(gold-selected)
        cp=ROOT/'experiments/full_lihua_acc_20261021/runs/full637_v2/ce_scores'/(qid+'.json')
        if cp.exists():pool=set(read(cp)['scores']);pool_origin=str(cp.relative_to(ROOT))
        elif qid in rankings:pool=set(rankings[qid]['tinybert']);pool_origin='mechanism_validation/rankings.json:tinybert'
        else:pool=None;pool_origin=None
        cov=dict(qid=qid,type=row['type'],task_verdict=row['task_verdict'],support_verdict=row['support_verdict'],
            mapping_resolved=m['all_evidence_resolved'],gold_chunks=len(gold),selected_gold_chunks=len(gold&selected),
            complete_mapped_chunks=bool(gold) and gold<=selected,
            complete_mapped_documents=bool(gold_docs) and gold_docs<=selected_docs,
            missing_gold_chunks=missing,missing_gold_in_cached_pool=[c for c in missing if pool is not None and c in pool],
            missing_gold_outside_cached_pool=[c for c in missing if pool is not None and c not in pool],pool_known=pool is not None,
            pool_origin=pool_origin,selected_chunks=len(selected))
        coverage.append(cov)
        rating=ratings[(qid,'StrictScope')];potential=[]
        rationale=rating['rationale'].lower()
        if row['type']=='Null' and row['task_verdict']!='correct' and row['support_verdict']=='faithful_abstention':potential.append('NULL_ABSTENTION_REQUIRES_PROTOCOL_CHECK')
        if row['support_verdict']=='fully_supported' and any(s in rationale for s in ['fabricates an absence','contradicts the actual source','not supported by any actual','unsupported causal','not supported by the actual']):potential.append('FULL_SUPPORT_VS_RATIONALE_POTENTIAL_CONFLICT')
        if potential:flags.append(dict(qid=qid,flags=potential,rationale=rating['rationale']))
        if qid not in cohort:continue
        references=[dict(doc_id=d,content=docs[d]['content'],display_excerpt=excerpt(docs[d]['content'],row['question'],qa[qid]['answer'])) for d in sorted(gold_docs)]
        packet=dict(qid=qid,selection_reason='residual' if qid in wrong else ('known_sentinel' if qid in sentinels else 'random_correct_control'),
            **{k:row[k] for k in ['type','question','answer','task_verdict','support_verdict']},
            gold_answer=qa[qid]['answer'],raw_evidence=qa[qid]['evidence'],coverage=cov,rating=rating,
            selected_chunk_ids=value['selected_chunk_ids'],actual_context=value['context'],
            reference_documents=references,
            actual_chunks=[dict(chunk_id=c,doc_id=chunks[c]['full_doc_id'],content=chunks[c]['content']) for c in value['selected_chunk_ids']])
        write(OUT/'packets'/(qid+'.json'),packet)
    write(OUT/'coverage_all637.json',coverage);write(OUT/'grading_flags_all637.json',flags)
    write(OUT/'known_current254.json',read(SOURCE/'judge_label_consistency_audit.json'))
    with (OUT/'coverage_all637.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(coverage[0]));w.writeheader()
        w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in r.items()} for r in coverage)
    summary={}
    for label,ids in [('residual',set(wrong)),('auto_correct',{x['qid'] for x in rows if x['task_verdict']=='correct'})]:
        group=[x for x in coverage if x['qid'] in ids]
        summary[label]=dict(n=len(group),types=dict(collections.Counter(x['type'] for x in group)),
            mapped_answerable=sum(x['type']!='Null' and x['mapping_resolved'] for x in group),
            mapped_chunk_complete=sum(x['complete_mapped_chunks'] for x in group),
            mapped_doc_complete=sum(x['complete_mapped_documents'] for x in group),
            incomplete_mapped_qids=[x['qid'] for x in group if x['type']!='Null' and x['mapping_resolved'] and not x['complete_mapped_chunks']])
    write(OUT/'preaudit_summary.json',dict(status='MECHANICAL_COVERAGE_ONLY',groups=summary,
        correct_control_qids=controls,sentinels=sentinels,grading_flags=len(flags),remote_calls=0))
    write(OUT/'preparation_seal.json',{'files_sha256':{str(p.relative_to(OUT)):sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()},'builder_sha256':sha(__file__)})
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
