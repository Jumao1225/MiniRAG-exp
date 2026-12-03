"""Publish a paired local display ablation without claiming new answer scores."""
import csv,json,sys
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,read,write,sha

OLD=BASE/'turn_binding_v1_2';RUN=BASE/'turn_binding_v2'


def fact_visible(record,probe):
    own=record['quote'].casefold();context=own+' '+(record.get('adjacent_question_quote') or '').casefold()
    return all(x.casefold() in own for x in probe['source_fact_terms']) and all(x.casefold() in context for x in probe['context_anchor_terms'])


def main():
    verify=read(RUN/'independent_verification.json');assert verify['queries']==637
    before=read(OLD/'local_summary.json');after=read(RUN/'local_summary.json')
    old_probe=read(OLD/'development_probe17.json');new_probe=read(RUN/'development_probe17.json')
    old_map={r['qid']:r for r in old_probe['rows']};new_map={r['qid']:r for r in new_probe['rows']}
    assert set(old_map)==set(new_map)
    for qid in old_map:
        assert old_map[qid]['source_fact_terms']==new_map[qid]['source_fact_terms']
        assert old_map[qid]['context_anchor_terms']==new_map[qid]['context_anchor_terms']
    wins=[q for q in old_map if not old_map[q]['source_fact_highlighted'] and new_map[q]['source_fact_highlighted']]
    losses=[q for q in old_map if old_map[q]['source_fact_highlighted'] and not new_map[q]['source_fact_highlighted']]
    old_changed={r['qid'] for r in before['rows'] if r['changed']};new_changed={r['qid'] for r in after['rows'] if r['changed']}
    closures=Counter();rank_checks=0;totals=Counter();probe_rows=[]
    for row in after['rows']:
        qid=row['qid'];a=read(OLD/'traces'/(qid+'.json'));b=read(RUN/'traces'/(qid+'.json'))
        assert [(x['clause_id'],x['score']) for x in a['ranked_records']]==[(x['clause_id'],x['score']) for x in b['ranked_records']]
        rank_checks+=1;closures.update(x['display_closure'] for x in b['chosen_records'])
        ctx=read(RUN/'contexts'/(qid+'.json'))
        for method,value in ctx['methods'].items():totals[method]+=value['prompt_tokens']
    for qid in old_map:
        a=read(OLD/'traces'/(qid+'.json'));b=read(RUN/'traces'/(qid+'.json'));probe=old_map[qid]
        probe_rows.append(dict(qid=qid,before=old_map[qid]['source_fact_highlighted'],after=new_map[qid]['source_fact_highlighted'],
            before_budget_before=any(fact_visible(r,probe) for r in a['ranked_records']),
            before_budget_after=any(fact_visible(r,probe) for r in b['ranked_records']),
            new_reason=b['reason']))
    result=dict(status='COMPLETED_LOCAL_TURN_CLOSURE_ABLATION_NOT_NEW_ACC',queries=637,
        ranking_agreement_queries=rank_checks,all_original_sources_unchanged=True,
        graph_flat_same_contexts=True,
        fragment_view=dict(changed=before['changed_questions'],bindings=before['bindings_shown'],budget_fallback=before['reasons']['binding_view_exceeds_budget_keep_original'],fact_highlighted=old_probe['source_facts_highlighted']),
        full_turn_view=dict(changed=after['changed_questions'],bindings=after['bindings_shown'],budget_fallback=after['reasons']['binding_view_exceeds_budget_keep_original'],fact_highlighted=new_probe['source_facts_highlighted']),
        development_probe_n=17,probe_wins=wins,probe_losses=losses,probe_rows=probe_rows,
        views_lost_to_budget=sorted(old_changed-new_changed,key=int),new_view_qids=sorted(new_changed-old_changed,key=int),
        chosen_closure_modes=dict(closures),prompt_token_totals=dict(totals),
        development_scope='All data used for development. Probes are source-fact visibility, not Recall/ACC or an independent semantic benchmark.',
        current_existing_ACC='572/637 (89.80%), unchanged',new_ACC=None,new_fully_supported_rate=None,
        new_reader_answers=0,remote_calls=0,model_forward_passes=0,
        cross_turn_coreference_implemented=False,cross_document_event_identity_implemented=False)
    assert result['ranking_agreement_queries']==637 and old_probe['source_facts_highlighted']==4 and new_probe['source_facts_highlighted']==7
    write(RUN/'closure_ablation_results.json',result)
    with (RUN/'closure_probe17.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(probe_rows[0]));w.writeheader();w.writerows(probe_rows)
    snapshot=RUN/'source_snapshot';snapshot.mkdir(exist_ok=True)
    for rel,h in read(RUN/'frozen_protocol.json')['code_sha256'].items():
        p=ROOT/rel;assert sha(p)==h;dest=snapshot/p.name
        if dest.exists():assert sha(dest)==h
        else:dest.write_bytes(p.read_bytes())
    lines=['# 来源绑定图与完整话轮闭包：全637题本地成果','', '## Material Passport','',
        '- 日期：2026-10-28；academic-research-suite / experiment-agent。',
        '- 已完成实现、全637题输入封存、独立进程核验及受控的完整话轮显示消融。',
        '- 本地实验新增网络调用0、模型前向0、Reader答案0；业务代码、旧缓存和旧评分不变。',
        '- 属于反复查看同一开发语料后的机制探索；不是独立测试或人工金标准。',
        '', '## 1. 实际构建的模块','',
        '来源图含25,865个节点、69,309条有向边，覆盖442份文档、516个Chunk、5,896个话轮和18,951个启发式句段。62种原始说话者写法对应60个规范表面键，不宣称完成真实实体对齐。',
        '14个冲突说话者话轮保留unknown；12个重复相同前缀有记录；3个含替换字符的Chunk仅建立精确内部区间映射，保留损坏边界，不改缓存。',
        '图记录原文坐标、说话者头、句段—话轮—文档—Chunk关联及相邻话轮。相邻关系不是已确认指代，事件同一性和事件发生时间仍unknown。图JSON约26.13 MiB。',
        '', '## 2. 同排名、同来源、同预算的闭包消融','',
        '片段版v1.2对源文句段排序，v2只将已选句段扩为完整同说话者父话轮，条件是<=900字符、完整话轮均由本题允许的原Chunk支撑。没有改变候选ID、得分和排序。新增内容仍计入Bq，放不下便减少绑定记录，全部不满足则保留原输入。',
        '', '|指标|片段视图v1.2|完整话轮视图v2|','|---|---:|---:|',
        '|处理问题|637|637|','|成功加入绑定视图的问题|266|261|','|显示绑定记录|731|697|','|因预算不足保留原输入|38|43|','|17题开发探针：指定核心事实在视图中出现|4/17|7/17|',
        '', f"两版的候选ID/得分/排序在637/637题完全一致。新增事实呈现题号为{wins}，没有丢失先前4个正例。因显示变长而保留原B的5题为{result['views_lost_to_budget']}。",
        '**4/17→7/17只描述指定原文事实的显式呈现，不是答案正确率、Recall或预计救回3题。所有原始Sources原本就保留。**',
        '', '## 3. 得到的机制证据','',
        '|qid|片段视图的问题|完整话轮恢复的内容|','|---|---|---|',
        '|264|命中Arthur成长评价，却未给出其指向的具体场景|Gavriel所说Arthur让John照顾家人的前文|',
        '|307|只显示Piqué deserves a mention，遗漏被问的评价属性|同一LiHua话轮中的skill/intelligence后续句|',
        '|351|游戏标题/叙事句与偏好句分开|同一Thane话轮中的Primrose评价|',
        '', '这支持“片段截取可能丢失回答所需的前后文，保留归属单元可恢复部分信息”的开发性机制结论。实际生成是否答对及是否误伤，尚未测量。',
        '', '## 4. 图与强文本：仍没有独立优势证据','',
        '强文本字段索引和图邻接拥有相同信息、约束与评分，两者在637/637题给出完全相同记录及Context；因此后续不应为这两个相同输入重复生成。',
        f"本次单遍总检索用时：flat_index={after['retrieval_seconds_by_access']['flat_index']:.4f}s，graph={after['retrieval_seconds_by_access']['graph']:.4f}s，scan={after['retrieval_seconds_by_access']['scan']:.4f}s。这是描述性计时，图未显示对强文本索引的速度优势。",
        '', '## 5. 已完成的可靠性检查','',
        '- 四组（B、SourceOnly、FlatBinding、GraphBinding）共2548条逻辑输入。全637题原始Chunk ID、顺序、Sources文本完全不变；所有输入满足原Bq和<=30 Chunk。',
        '- 独立进程重新核查源码/输入/选择哈希、原文坐标、图边端点、来源区间覆盖、说话者头、相邻提问归属及token预算。',
        '- 14项基础/回归测试及额外闭包对照测试通过；测试覆盖错误跨说话者扩展、选中Chunk外信息泄漏、冲突角色、Unicode边界、所有格及严格时间阈值。',
        '- 部分Multi和Null问句也通过词法门控。该门控不是可靠单跳分类器；原始证据未删除，不代表新答案无误伤。',
        '- message_time字段仅可追溯到文档Time头，不认证每条话轮的独立发送时刻；事件时间/状态不由其推出。',
        '', '## 6. 当前结论与剩余工作','',
        '**这是已经运行的来源绑定与话轮闭包原型，有局部机制改善；没有新ACC。已有572/637（89.80%）仍是旧方案成绩。**',
        '剩余10个开发探针没有在新视图显式呈现指定事实；其中涉及谓词含义、跨话轮主题/先行词及预算限制。下一阶段需要建立这些连接的可核实见证组，当前没有实现跨话轮语义指代或跨文档事件融合。',
        '当前结果不支持“图本身更准”或将266/261个输入变化写成提升题数。也不宜把7/17直接当作应当启动大批付费生成的效果证明。完整Reader实验需在语义检查、共同对照与统一评分口径明确后单独封存。',
        '', '## 文件','',
        '- source_graph.json、contexts/、traces/：来源图、全637四组输入、绑定与预算依据。',
        '- closure_ablation_results.json、closure_probe17.csv：同排名闭包消融及逐题对照。',
        '- DEVELOPMENT_PROBES.md、development_probe17.json：封存后的开发事实可见性检查。',
        '- independent_verification.json：独立进程的机械核验，不是语义金标准。',
        '- source_snapshot/、frozen_protocol.json、selection_input_manifest.json、selection_seal.json：源码和输入隔离。',
        '- delivery_verification.json：交付哈希和状态。']
    (RUN/'LOCAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    write(RUN/'delivery_verification.json',dict(status='PASS_LOCAL_CLOSURE_ABLATION_NOT_NEW_ACC',queries=637,
        source_integrity=verify['status'],ranking_identical_queries=637,new_ACC=None,
        graph_semantic_quality_advantage=False,network_calls=0,model_forward_passes=0,
        artifacts_sha256={n:sha(RUN/n) for n in ['LOCAL_RESULTS.md','closure_ablation_results.json','closure_probe17.csv','source_graph.json','independent_verification.json','selection_seal.json']},
        scripts_sha256={p.name:sha(p) for p in [Path(__file__),BASE/'verify_turn_binding_v2.py',BASE/'evaluate_turn_binding_v2_local.py',BASE/'test_turn_closure_contract.py']}))
    print(json.dumps(dict(status='PASS_LOCAL_CLOSURE_ABLATION_NOT_NEW_ACC',facts_before=4,facts_after=7,wins=wins,losses=losses,view_budget_losses=result['views_lost_to_budget']),ensure_ascii=False))


if __name__=='__main__':main()
