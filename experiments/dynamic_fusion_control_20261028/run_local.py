"""Offline timing-of-composition gate; reference evaluation follows sealing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time
from collections import defaultdict, Counter

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
EA = ROOT/'experiments/research_direction/real_alignment'
LI = ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.path[:0] = [str(EA), str(LI)]
from run_experiment import load, norm
from retrieval_validation import values, signal, DB, WD
from event_binding_selector import SourceGraph, query_slots
from local_stage1 import tokenizer_and_prompt, render

METHODS = ['Static', 'Confidence', 'PostRank', 'QueryView', 'StrongPost']


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(v): return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def read(p): return json.loads(Path(p).read_text('utf-8-sig'))
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf-8')


def select(pool, threshold, budget, method):
    raw=sorted(pool,key=lambda x:(-x['confidence'],x['id']))
    rank=lambda x:(-x['query_support'],-x['confidence'],x['id'])
    metadata_checks=0
    if method=='Static': candidates=raw
    elif method=='Confidence': candidates=[x for x in raw if x['confidence']>=threshold]
    elif method=='PostRank': candidates=sorted(raw,key=rank)
    elif method=='QueryView':
        # Admit compatible assertion bridges while constructing the view.
        candidates=[]
        for item in raw:
            metadata_checks+=1
            if not item['reject']: candidates.append(item)
        candidates.sort(key=rank)
    elif method=='StrongPost':
        # Full information, same checker and scoring, refill from all candidates.
        ranked=sorted(raw,key=rank)
        metadata_checks=len(ranked)
        candidates=[x for x in ranked if not x['reject']]
    else: raise ValueError(method)
    seen=candidates[:budget]
    context=seen[:1]
    return dict(context=context,path_reads=len(seen),candidate_metadata_available=len(raw),
                guard_metadata_checks=metadata_checks,ranking_metadata_checks=len(raw) if method in METHODS[2:] else 0)


def openea(out):
    run=EA/'runs/v1'
    paths=[run/'public/queries.json',run/'paris/test_predictions.json',run/'paris/calibration.json',
           run/'eval_only/train_reference.json']+[EA/'data/openea'/f'{kind}_triples_{side}' for kind in ['attr','rel'] for side in [1,2]]
    inputs={str(p.relative_to(ROOT)):sha(p) for p in paths}
    attrs,rels=load(); queries=read(paths[0]);pred={r['left']:r for r in read(paths[1])}
    threshold=read(paths[2])['chosen']['threshold']; train=read(paths[3])
    rows=[]; pairs={}
    for q in queries:
        r=pred[q['left']]; target=r['right']; pool=[]
        if target:
            s=signal(q['left'],target,attrs,rels,train)
            support=sum(x['overlap']>0 for x in s['relation_checks'] if x['property']==q['property'])
            for answer in values(attrs[1],rels[1],target,q['property']):
                pool.append(dict(id=target+'::'+q['property']+'::'+answer,target=target,answer=answer,
                    confidence=r['score'],query_support=support,reject=s['reject'],conflicts=s['conflicts'],
                    source_facts=[[q['left'],DB+'imdbId',q['anchor_literal']],[target,WD+q['property'],answer]],
                    identity_bridge=[q['left'],target]))
        pairs[q['left']]=target
        methods={str(b):{m:select(pool,threshold,b,m) for m in METHODS} for b in [1,2,5]}
        rows.append(dict(qid=q['id'],left=q['left'],pool=pool,methods=methods))
    assert len(rows)==2299
    write(out/'openea_selections.json',rows)
    seal=dict(selection_sha256=sha(out/'openea_selections.json'),input_sha256=inputs,
        accepted_identity_mapping_sha256=digest(pairs),threshold=threshold,reference_read_by_selector=False,
        source_fact_scope='one frozen PARIS primary match; no alternate target or ID lookup')
    write(out/'openea_selection_seal.json',seal)
    # Reference is opened only after the selection artifact has been sealed.
    truth=read(run/'eval_only/query_truth.json');groups=defaultdict(list); equal=Counter()
    for row in rows:
        g=truth[row['qid']]
        for b,methods in row['methods'].items():
            equal[b]+=methods['QueryView']['context']==methods['StrongPost']['context']
            for m,v in methods.items():
                c=v['context'];correct=bool(c and c[0]['answer']==g['answer'])
                proof=bool(correct and c[0]['target']==g['reference'])
                groups[b,m].append(dict(symbolic_em=int(correct),reference_consistent_proof=int(proof),
                    nonreference_bridge=int(bool(c and c[0]['target']!=g['reference'])),empty=int(not c),
                    path_reads=v['path_reads'],guard_metadata_checks=v['guard_metadata_checks']))
    metrics=[]
    for (b,m),rs in groups.items():
        counts={k:sum(r[k] for r in rs) for k in rs[0]}
        metrics.append(dict(budget=int(b),method=m,n=len(rs),counts=counts,
            percentages={k:100*counts[k]/len(rs) for k in ['symbolic_em','reference_consistent_proof','nonreference_bridge','empty']}))
    assert all(sha(ROOT/p)==h for p,h in inputs.items())
    write(out/'openea_metrics.json',dict(rows=metrics,queryview_strongpost_identical=dict(equal),
        new_reader_ACC=None,reference_sha256=sha(run/'eval_only/query_truth.json')))
    return metrics


def lihua(out):
    cache=ROOT/'LiHua-World-bge-m3'; old=LI/'event_binding_v2'; frozen=ROOT/'experiments/full_lihua_acc_20261021/runs/full637_v2'
    inputs={}
    def public(p):
        assert not any(x in str(p).replace('\\','/') for x in ['/qa/','/responses/','/reviews/','query_truth'])
        inputs[str(p.relative_to(ROOT))]=sha(p);return read(p)
    docs=public(cache/'kv_store_full_docs.json');chunks=public(cache/'kv_store_text_chunks.json')
    queries=public(frozen/'queries.json');graph=SourceGraph(chunks,docs);encoder,prompt=tokenizer_and_prompt()
    records=[]
    for index,q in enumerate(queries,1):
        qid=str(q['id']);saved=public(old/'contexts'/f'{qid}.json'); trace=public(old/'traces'/f'{qid}.json')
        h3=ROOT/'experiments/h3_selectors/runs/v1/inputs'/f'{qid}.json'
        source=public(h3 if h3.exists() else frozen/'retrieval_inputs'/f'{qid}.json')
        pool=[x['chunk_id'] for x in source['global_rank']]
        # Every Hybrid fallback was filled in exactly this frozen ordering.
        # Reconstruct scoring order from the stored witness ranks by using the
        # pre-existing full hybrid ordering reconstruction below.
        if h3.exists():
            ranking=public(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
            scores=ranking[qid]['tinybert']
        else:scores=public(frozen/'ce_scores'/f'{qid}.json')['scores']
        assert set(pool)==set(scores)
        tie={c:i for i,c in enumerate(pool)};tiny=sorted(pool,key=lambda c:(-scores[c],tie[c]));tr={c:i+1 for i,c in enumerate(tiny)}
        order=sorted(pool,key=lambda c:-(1/(10+tr[c])+1/(10+tie[c]+1)))
        from local_stage1 import MONTH_RE,MONTHS
        wanted={MONTHS.index(m.capitalize())+1 for m in MONTH_RE.findall(q['question'])}
        if wanted:order.sort(key=lambda c:-int(int(graph.doc_day[chunks[c]['full_doc_id']][4:6]) in wanted) if graph.doc_day[chunks[c]['full_doc_id']] else 0)
        parsed=query_slots(q['question'])
        if parsed['enabled']:
            a,ca=graph.bundles(parsed,pool,order,'scan');b,cb=graph.bundles(parsed,pool,order,'index')
            assert a==b and ca==cb,(qid,'replayed assembly disagreement')
            assert ca==trace['G2']['slot_candidates'],(qid,'stored candidate disagreement')
        else:a=[]
        g1,g2=saved['methods']['G1'],saved['methods']['G2'];assert g1['context']==g2['context']
        ids=g2['selected_chunk_ids'];assert set(ids)<=set(pool) and len(ids)<=30
        assert render(source['prefix'],ids,chunks)==g2['context']
        tok=len(encoder.encode(prompt.format(context_data=g2['context'],response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q['question'],disallowed_special=()))
        assert tok==g2['prompt_tokens']<=saved['budget']
        records.append(dict(qid=qid,type=q['type'],enabled=parsed['enabled'],bundles=len(a),
            equal=True,context_sha256=hashlib.sha256(g2['context'].encode()).hexdigest(),tokens=tok,budget=saved['budget']))
        if index%100==0:
            write(out/'monitor_state.json',dict(pid=os.getpid(),stage='lihua_replay',completed=index));print(f'LiHua {index}/637',flush=True)
    assert len(records)==637 and all(sha(ROOT/p)==h for p,h in inputs.items())
    result=dict(n=637,replayed_equal=sum(r['equal'] for r in records),activated=sum(r['enabled'] for r in records),
        input_sha256=inputs,rows=records,new_ACC=None,new_reader_answers=0,
        semantic_event_identity_implemented=False,calibrated_identity_confidence_available=False,
        scope='existing limited-rule assembler replay, NOT completed five-arm semantic-fusion ACC comparison')
    write(out/'lihua637_replay.json',result)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',default='v1');args=p.parse_args()
    assert args.run.isalnum();out=BASE/'runs'/args.run;out.mkdir(parents=True,exist_ok=False)
    def offline(*a,**kw):raise RuntimeError('Network forbidden')
    socket.socket.connect=offline;socket.create_connection=offline
    protected=[ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/minirag.py']
    inputs={str(x.relative_to(ROOT)):sha(x) for x in protected}
    code=[Path(__file__),BASE/'PROTOCOL.md',EA/'retrieval_validation.py',EA/'run_experiment.py',LI/'event_binding_selector.py',LI/'constraint_selector.py',LI/'local_stage1.py']
    for f in code:
        dest=out/'source_snapshot'/f.name;dest.parent.mkdir(exist_ok=True);dest.write_bytes(f.read_bytes())
    write(out/'frozen_protocol.json',dict(code_sha256={str(f.relative_to(ROOT)):sha(f) for f in code},
        protected_sha256=inputs,network_calls=0,post_hoc_development=True))
    write(out/'monitor_state.json',dict(pid=os.getpid(),stage='openea',completed=0))
    start=time.perf_counter();metrics=openea(out);li=lihua(out)
    assert all(sha(ROOT/p)==h for p,h in inputs.items())
    lines=['# 固定对齐的融合时机：本地实测报告','', '## Material Passport','',
        '- 2026-10-28；探索性机制复验；零网络、零模型前向、零新答案。',
        '- OpenEA模板题指标与LiHua全量ACC严格分开。', '',
        '## OpenEA：固定主匹配，路径读取预算2，全部2299题','',
        '|方法|符号答案EM|参考一致完整证明|非参考身份桥|空Context|', '|---|---:|---:|---:|---:|']
    for r in metrics:
        if r['budget']!=2:continue
        c=r['counts'];s=r['percentages'];lines.append('|'+r['method']+'|'+ '|'.join(f'{c[k]}/2299 ({s[k]:.2f}%)' for k in ['symbolic_em','reference_consistent_proof','nonreference_bridge','empty'])+'|')
    lines+=['','预算1/2/5均已运行；QueryView与StrongPost的Context均逐题2299/2299相同。',
        '这是有限 functional-key 约束在检索前后执行的等价性检查；不证明所有动态图算法无效。PostRank是训练映射结构重排，不是强神经重排。',
        '拒绝桥接能改善证据安全性，但固定错误身份且禁止另找目标时，不能恢复正确桥。元数据检查和路径读取分开记录；没有效率优越性结论。','',
        '## LiHua全部637题重新组装与预算核验','',
        f"- 重新运行 scan/index 两条候选与见证组组装路径：{li['replayed_equal']}/637一致；显式槽解析激活{li['activated']}/637。",
        '- 所有最终Context逐题相等，候选归属、原始渲染、token和Bq验证通过；同输入不重复生成。',
        '- 这不是新的五组ACC实验：跨文档语义事件同一性与校准的身份链接置信度仍缺失；不得改名已有规则冒充完整动态融合。','',
        '## 当前决策','',
        '现有可执行约束下，没有动态时机优于强后处理的输出证据。先建立具有源文见证的事件/论元组合约束和独立标签；只有完整对照产生有依据的不同Context后，才运行统一Reader与评分。',
        'new_ACC=null；历史ACC不因本轮改变。原始637题均保留，未用子集或召回代替ACC。','',
        '## 复现','',f'`D:/Anaconda3/python.exe -B experiments/dynamic_fusion_control_20261028/run_local.py --run v2`',
        '每次指定未存在的新run名；不得覆盖封存输出。核心数据为openea_metrics.json、openea_selections.json及lihua637_replay.json。']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n','utf-8')
    write(out/'monitor_state.json',dict(stage='completed',completed=637,seconds=time.perf_counter()-start))
    write(out/'delivery_verification.json',dict(status='PASS_LOCAL_GATE_NOT_NEW_ACC',files_sha256={f.name:sha(f) for f in out.iterdir() if f.is_file() and f.name!='delivery_verification.json'},protected_unchanged=True))
    print('COMPLETED',out,flush=True)


if __name__=='__main__': main()
