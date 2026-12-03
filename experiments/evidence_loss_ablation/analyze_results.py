"""Read-only validation and analysis of finished factorial retrieval traces."""
import argparse
from collections import Counter
import copy
import csv
import json
from pathlib import Path
import sys
import time

import experiment as e


def rank_chunks(candidate, trace):
    env={'Counter':Counter}
    source=(e.ROOT/'minirag/operate.py').read_text(encoding='utf-8')
    e.functions(source,['scorednode2chunk','kwd2chunk'],env,'actual/operate.py')
    anchors={key:[row['entity_name'] for row in value] for key,value in candidate['entity_results'].items()}
    env['scorednode2chunk'](anchors,trace['anchor_chunks'])
    saved=[]
    fn=env['kwd2chunk']
    def profile(frame,event,arg):
        if event=='return' and frame.f_code is fn.__code__:
            saved.append(Counter(frame.f_locals['final_chunk']))
    previous=sys.getprofile()
    try:
        sys.setprofile(profile)
        result=fn(anchors,[r['id'] for r in candidate['chunk_results']],30)
    finally:
        sys.setprofile(previous)
    if result!=trace['selected_chunk_ids']:
        raise AssertionError('Reconstructed original final ranking differs from stored selection.')
    return [{'rank':i,'chunk_id':cid,'score':value} for i,(cid,value) in enumerate(saved[0].most_common(),1)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',default='fix-v1');args=parser.parse_args()
    run=e.run_dir(args.run);out=run/'analysis_20261016';out.mkdir(exist_ok=True)
    manifest=e.read(run/'manifest.json');mh=e.value_hash(manifest)
    mismatches=[path for path,sha in manifest['input_hashes'].items() if e.digest(e.ROOT/path)!=sha]
    if mismatches:raise ValueError(f'Input hashes changed: {mismatches}')
    rows=e.read(run/'retrieval_results.json');index={(r['query_id'],r['arm']):r for r in rows}
    if len(rows)!=264 or len(index)!=264:raise ValueError('Expected exactly 66 x 4 complete records.')
    gold=e.read(e.ROOT/'dataset/LiHua-World/qa/query_set.json')
    chunks=e.read(e.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    support=e.read(e.AUDIT/'support_mapping.json');queries=[q['id'] for q in manifest['queries']]
    case_ids=['19','16','7','46']
    cases={};checked=0
    for qid in queries:
        candidate=e.read(e.AUDIT/'candidates'/f'{qid}.json')
        for arm in e.ARMS:
            t=e.read_trace(run/'traces'/arm/f'{qid}.json.gz');r=index[qid,arm]
            assert t['manifest_hash']==mh and t['arm']==arm and t['id']==qid
            assert t['question']==gold[qid]['question']==candidate['question']
            assert t['entities_from_query']==candidate['entities_from_query']
            assert t['answer_type_keywords']==candidate['answer_type_keywords']
            metric=e.native.score(gold[qid],t,chunks)
            for key in ['recall','precision','f1']:
                assert abs(metric[key]-r[key])<1e-12,(qid,arm,key)
            anchor_ids=list(dict.fromkeys(cid for v in t['anchor_chunks'].values() for cid in v['Path']))
            am=e.native.score(gold[qid],{'selected_chunk_ids':anchor_ids},chunks)
            assert abs(am['recall']-r['anchor_recall'])<1e-12
            assert t['selected_chunk_ids']==r['selected_chunk_ids']
            assert set(t['selected_chunk_ids'])<=set(anchor_ids)
            if t['final_context'] is not None:
                section=t['final_context'].split('-----Sources-----\n```csv\n',1)[1].rsplit('\n```',1)[0]
                contents=list(csv.reader(e.io.StringIO(section)))[1:]
                assert [v[1] for v in contents]==[chunks[c]['content'] for c in t['selected_chunk_ids']]
            if arm=='A':
                original=e.read_trace(e.AUDIT/'traces/clean'/f'{qid}.json.gz')
                assert t['final_context']==original['final_context']
                assert t['selected_chunk_ids']==original['selected_chunk_ids']
            if qid in case_ids:
                ranking=rank_chunks(candidate,t)
                by_chunk={v['chunk_id']:v for v in ranking}
                witnesses=[]
                for unit in support[qid]['evidence_units']:
                    ranked=[by_chunk[c] for c in unit['chunk_ids'] if c in by_chunk]
                    witnesses.append({'timestamp':unit['timestamp'],'candidate_chunk_ranks':ranked,
                        'selected_chunk_ids':[c for c in unit['chunk_ids'] if c in t['selected_chunk_ids']],
                        'raw_paths':unit['raw_paths']})
                cases.setdefault(qid,{'question':gold[qid]['question'],'gold_answer':gold[qid]['answer'],
                    'evidence':gold[qid]['evidence'],'arms':{},'original_texts':{p:(e.ROOT/p).read_text(encoding='utf-8-sig') for unit in support[qid]['evidence_units'] for p in unit['raw_paths']}})
                cases[qid]['arms'][arm]={'recall':r['recall'],'anchor_recall':r['anchor_recall'],
                    'gold_chunk_ranks':witnesses,'ranking':ranking,'selected_chunk_ids':t['selected_chunk_ids'],
                    'context_tokens_o200k_proxy':r['context_tokens_o200k_proxy']}
            checked+=1
        if int(qid)%8==0:print('validated paired query',qid,flush=True)
    e.write(out/'cases.json',cases)
    aggregates=[];effects={}
    for arm in e.ARMS:
        rr=[index[qid,arm] for qid in queries]
        aggregates.append({'arm':arm,'n':len(rr),**{k:sum(r[k] for r in rr)/len(rr) for k in ['recall','precision','f1','anchor_recall','context_tokens_o200k_proxy']},
            'all_gold_queries':sum(r['all_gold'] for r in rr),'gold_doc_reference_hits':sum(len(r['hit_evidence']) for r in rr),
            'gold_doc_reference_hits_in_anchors':sum(len(r['hit_evidence'])+len(r['gold_lost_at_final_selection']) for r in rr),
            'gold_doc_reference_losses_at_final_selection':sum(len(r['gold_lost_at_final_selection']) for r in rr),
            'queries_with_final_selection_loss':sum(bool(r['gold_lost_at_final_selection']) for r in rr),
            'zero_type_match_queries':sum(r['type_match_count']==0 for r in rr)})
        if arm=='A':continue
        detail=[]
        for qid in queries:
            a,b=index[qid,'A'],index[qid,arm]
            detail.append({'query_id':qid,'recall_delta':b['recall']-a['recall'],
                'anchor_delta':b['anchor_recall']-a['anchor_recall'],
                'gained_gold':sorted(set(b['hit_evidence'])-set(a['hit_evidence'])),
                'lost_gold':sorted(set(a['hit_evidence'])-set(b['hit_evidence'])),
                'chunk_set_changed':set(a['selected_chunk_ids'])!=set(b['selected_chunk_ids']),
                'chunk_order_changed':a['selected_chunk_ids']!=b['selected_chunk_ids'],
                'full_context_changed':a['context_sha256']!=b['context_sha256']})
        effects[arm]={'improved':[v['query_id'] for v in detail if v['recall_delta']>1e-12],
            'degraded':[v['query_id'] for v in detail if v['recall_delta']< -1e-12],
            'unchanged':[v['query_id'] for v in detail if abs(v['recall_delta'])<=1e-12],
            'gold_gains':sum(len(v['gained_gold']) for v in detail),'gold_losses':sum(len(v['lost_gold']) for v in detail),
            'chunk_sets_changed':sum(v['chunk_set_changed'] for v in detail),
            'context_changed':sum(v['full_context_changed'] for v in detail),'per_query':detail}
    reported=e.read(run/'summary.json')
    for arm in aggregates:
        r=next(v for v in reported['arms'] if v['arm']==arm['arm'])
        for key in ['recall','precision','f1','anchor_recall']:
            assert abs(r[key]-arm[key])<1e-12
    e.write(out/'analysis.json',{'aggregates':aggregates,'effects_vs_A':effects,
        'verification':{'trace_count':checked,'paired_queries':66,'input_hashes_match':True,
                        'metric_recomputation_match':True,'A_matches_original':True,'source_text_sequences_match':True,
                        'native_final_ranking_replayed_cases':case_ids,'full_retrieval_rerun':False},
        'answer_generation_present':(run/'answers').exists(),'statistical_scope':'Descriptive complete benchmark; no iid cross-benchmark inference or significance claim.'})
    def pc(v):return f'{100*v:.2f}%'
    table=['|组别|最终文档Recall|锚点候选Recall|文档F1|全Gold题数|最终文档命中引用数|最终筛选丢失引用数|',
           '|---|---:|---:|---:|---:|---:|---:|']
    for r in aggregates:table.append(f'|{r["arm"]}|{pc(r["recall"])}|{pc(r["anchor_recall"])}|{pc(r["f1"])}|{r["all_gold_queries"]}/66|{r["gold_doc_reference_hits"]}/162|{r["gold_doc_reference_losses_at_final_selection"]}|')
    d=effects['D'];a=aggregates[0];joint=aggregates[3]
    lines=['# 四组实验结果分析（2026-10-16）','', '## Material Passport','',
        '状态：ANALYZED。264份已落盘轨迹/指标已核验，未重新运行完整检索、未调用LLM。不是一次新的性能实验或完整检索重跑复现声明。',
        '', '**结论：两项修复没有带来总体有效提升。类型匹配已修正，但原先“实现问题导致主要证据损失，修复后会明显恢复”的预期未得到总体结果支持。**',
        '',*table,'',
        f'D−A最终Recall为{100*(joint["recall"]-a["recall"]):+.4f}个百分点；F1为{100*(joint["f1"]-a["f1"]):+.4f}个百分点。36/66全Gold题数未变化。不可称为显著提升；未进行显著性检验。',
        '', '## 完整性与比较边界','',
        '66题×4组全部完成，无题目因失败排除。输入/脚本哈希与run manifest一致；A逐题与上一轮原生基线的完整context和Chunk选择一致。重新从264份trace计算Recall/Precision/F1和锚点覆盖，并检查Sources文字与选中Chunk序列完全一致。',
        'Gold是支持会话文档时间戳，不是句子级事实标签或Gold图路径。未执行答案生成，所有“修复前答错、修复后答对”判断仍为N/A。',
        '', '## 因素作用','',
        f'- B只修累计计数：最终Recall下降{100*(aggregates[0]["recall"]-aggregates[1]["recall"]):.2f}个百分点，但锚点覆盖增加。说明更充分累积路径来源并不自动带来更好的最终证据选择。',
        f'- C只修类型：空类型匹配从63题降为0题；最终Gold命中集合全部不变，但{effects["C"]["chunk_sets_changed"]}题Chunk集合变化。修复接口成立，不等于检索指标会提高。原版使用最后路径Counter，路径分数通常只是该Counter的统一正乘数，不能自然转换为跨路径排序。',
        f'- D联合修复：{len(d["improved"])}题提高、{len(d["degraded"])}题下降、{len(d["unchanged"])}题Recall不变；提高ID={d["improved"]}，下降ID={d["degraded"]}。找回{d["gold_gains"]}次Gold引用，同时丢失{d["gold_losses"]}次，净增1次。',
        '- 存在交互：类型修复在未修累计时无Recall收益，在累计修复后帮助抵消B的部分损失。不能把C的单独零收益等同于类型始终无作用。',
        '', '## 更明确的瓶颈：锚点候选之后的筛选','',
        f'A锚点覆盖{pc(a["anchor_recall"])}→最终{pc(a["recall"])}；D锚点覆盖{pc(joint["anchor_recall"])}→最终{pc(joint["recall"])}。D锚点中有{joint["gold_doc_reference_hits_in_anchors"]}/162次Gold引用，最终保留{joint["gold_doc_reference_hits"]}/162次，筛选阶段丢失{joint["gold_doc_reference_losses_at_final_selection"]}次，涉及{joint["queries_with_final_selection_loss"]}题。',
        '这支持“候选来源覆盖与最终证据充分性之间有差距”，不支持“只修两处就解决问题”。原生kwd2chunk仍按名称向量Score、首候选加权及Chunk向量重合启发式聚合；该阶段本轮未改。',
        '', '## 真实案例：通过原始kwd2chunk重放排名核验','']
    for qid in case_ids:
        case=cases[qid]
        lines += [f'### Q{qid}', '',case['question'],'',f'Gold：{case["gold_answer"]}；标注支持：{case["evidence"]}。',
            f'A：候选Recall={case["arms"]["A"]["anchor_recall"]:.4f}，最终={case["arms"]["A"]["recall"]:.4f}；D：候选={case["arms"]["D"]["anchor_recall"]:.4f}，最终={case["arms"]["D"]["recall"]:.4f}。',
            '', '|Gold文档时间戳|A中候选Chunk排名|D中候选Chunk排名|', '|---|---|---|']
        for left,right in zip(case['arms']['A']['gold_chunk_ranks'],case['arms']['D']['gold_chunk_ranks']):
            ranks=lambda item:', '.join(str(v['rank']) for v in item['candidate_chunk_ranks']) or '未进入锚点候选'
            lines.append(f'|{left["timestamp"]}|{ranks(left)}|{ranks(right)}|')
        lines += ['', '排名≤30才入选；来源全文、全部排名分数与Chunk ID见cases.json。文档标签/问题本身也需语义核验；本案例仅证明标注文档选择变化，不证明答案变化。','']
    lines += ['## 对论文动机的更新','',
        '1. 不应继续承诺“修复实现问题会显著提高检索”。这轮总体对照没有支持该承诺。',
        '2. 也不能回到“图错误或事实冲突导致退化”：本轮没有图噪声或冲突处理臂，上一轮小规模扰动未观察到Gold召回下降。',
        '3. 最值得进一步检验的是“已召回的相关文档能否组成回答所需的充分证据组合”，尤其是候选池与最终选择之间的损失。需要区分真正必要的证据和标注冗余。',
        '4. 下一步优先做小规模配对生成与证据必要性复核，包含提升、退化、稳定案例；不要只挑提升题宣称总体有效。Q19、Q16、Q7适合覆盖三类。',
        '5. 若要定位kwd2chunk的责任，应在相同锚点候选池中控制选择策略与相同Chunk/token预算；尚未进行该实验，不能先宣称新方法有效。',
        '', '## 统计与解释检查（11/11覆盖）','',
        '|检查|本轮处理|','|---|---|',
        '|Simpson聚合掩盖|报告5升5降及Q7等量换Gold，不能只看总体+0.08pp|',
        '|生态谬误|不从总均值推每题改善|',
        '|选择偏差|主表完整66题；案例为事后诊断，不算新总体样本|',
        '|Collider偏差|主表不按修复结果筛题；后续分层生成只作诊断|',
        '|忽略基率|报告全Gold36/66；答案正确率未知|',
        '|均值回归|同一冻结输入配对；不是只挑低分题重测|',
        '|幸存者偏差|264份trace齐全，零排除|',
        '|多重尝试|四组预先确定，未只报告赢家；未做显著性检验|',
        '|分析自由度|保留B下降、C零收益及D正负案例，属于探索性机制分析|',
        '|相关当因果|可描述声明的代码干预对检索指标的作用；不能推答案正确性或自然图错误因果链|',
        '|反向因果|代码干预先于输出；未用Gold指导检索|',
        '', '固定一个语料库的66题不是跨数据集独立抽样，结果不外推为普遍性；上下文长度也有变化，配对生成必须记录实际usage与截断。',
        '', '## 未执行部分','', '没有答案文件/生成计划；未进行付费调用、完整检索重跑、其他Benchmark或新选择算法实验。']
    (out/'analysis.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    add_annotation_note(run,out)
    print(json.dumps({'status':'ANALYZED','traces_verified':checked,'report':str(out/'analysis.md'),
                      'D_improved':d['improved'],'D_degraded':d['degraded']},ensure_ascii=False,indent=2))


def add_annotation_note(run,out):
    gold=e.read(e.ROOT/'dataset/LiHua-World/qa/query_set.json')
    support=e.read(e.AUDIT/'support_mapping.json')
    texts={p:(e.ROOT/p).read_text(encoding='utf-8-sig') for unit in support['11']['evidence_units'] for p in unit['raw_paths']}
    note={'query_id':'11','question':gold['11']['question'],'gold_answer':gold['11']['answer'],
        'evidence':gold['11']['evidence'],'source_texts':texts,
        'observation':'Question refers to April 30 dinner. April 28 source contains promotion and invitation to dinner the day after tomorrow. September 30 source is LiHua inviting Wolfgang to hot pot that night.',
        'status':'support relevance/necessity needs human adjudication; no original labels changed and no revised metric claimed',
        'boundary':'D retrieves April 28 source while A misses it; a questionable extra Gold source does not mean the recovery is useless.'}
    e.write(out/'annotation_note_Q11.json',note)
    report=out/'analysis.md'
    heading='## Gold支持文档的语义复核提醒'
    text=report.read_text(encoding='utf-8')
    if heading not in text:
        text+='\n'+heading+'\n\nQ11提到2026-04-30的晚餐，但Gold另包含2026-09-30对话。原文4/28已同时包含升职与后天晚餐邀约；9/30则是LiHua邀请Wolfgang当晚吃火锅，事件/邀请方向与问题目标不一致，支持相关性与必要性需要人工裁定。全文和原标注保存于annotation_note_Q11.json。原金标和本轮指标均未修改。D找回4/28文档仍可能有实际价值，不能因另一份标注可疑就反向认定这次改善无用。\n\n因此，完整Gold覆盖不等于回答所需的最小充分证据；非Gold文档也不自动等于错误证据。下一阶段应核对事件与答题句，避免只优化文档标签命中率。\n'
        report.write_text(text,encoding='utf-8')
    data=e.read(out/'analysis.json');data['annotation_note']=note;e.write(out/'analysis.json',data)


if __name__=='__main__':main()
