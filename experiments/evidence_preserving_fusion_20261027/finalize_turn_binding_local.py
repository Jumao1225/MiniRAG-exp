"""Publish the completed local prototype, with semantic and causal limits."""
from __future__ import annotations
import csv,json,sys
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,read,write,sha

RUN=BASE/'turn_binding_v1_2'


def main():
    verified=read(RUN/'independent_verification.json');assert verified['status']=='PASS_FROZEN_BINDING_ARTIFACTS_NOT_SEMANTIC_TRUTH'
    summary=read(RUN/'local_summary.json');post=read(RUN/'postseal_summary.json');probes=read(RUN/'development_probe17.json')
    assert summary['changed_questions']==266 and post['source_fact_probes_highlighted']==4
    totals=Counter();source_only_changed=0;all_methods_equal=0;unique_inputs=set()
    for p in (RUN/'contexts').glob('*.json'):
        q=read(p);b=q['methods']['B']
        source_only_changed+=q['methods']['SourceOnly']['context']!=b['context']
        for method,value in q['methods'].items():
            totals[method]+=value['prompt_tokens'];unique_inputs.add((q['question'],value['context_sha256']))
        all_methods_equal+=len({m['context_sha256'] for m in q['methods'].values()})==1
    snapshot=RUN/'source_snapshot';snapshot.mkdir(exist_ok=True)
    frozen=read(RUN/'frozen_protocol.json')
    for rel,h in frozen['code_sha256'].items():
        p=ROOT/rel;assert sha(p)==h
        dest=snapshot/p.name
        if dest.exists():assert sha(dest)==h
        else:dest.write_bytes(p.read_bytes())
    with (RUN/'probe17.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['qid','question','source_fact_highlighted','matching_binding_rows','reason'])
        writer.writeheader();writer.writerows({k:r[k] for k in writer.fieldnames} for r in probes['rows'])
    result=dict(status='LOCAL_PROTOTYPE_COMPLETED_READER_EFFECT_UNVERIFIED',
        source_structure=verified,changed_questions=266,changed_by_type=post['changed_by_type'],
        source_only_contexts_changed=source_only_changed,logical_contexts=637*4,
        unique_question_context_inputs=len(unique_inputs),same_all_four_contexts=all_methods_equal,
        prompt_token_totals=dict(totals),development_fact_probes=dict(n=17,highlighted=4,qid=probes['positive_qids']),
        current_historical_ACC='572/637;89.80%; unchanged, not a result for these new inputs',
        new_ACC=None,new_fully_supported_rate=None,network_calls=0,model_forward_passes=0,
        semantic_event_graph_implemented=False,graph_quality_advantage_established=False,
        readiness='Do not advance this version as a proven method. Predicate/object and antecedent closure remain unverified.')
    write(RUN/'final_local_results.json',result)
    mb=summary['graph_json_bytes']/1024**2
    lines=['# 话轮来源绑定图：全637题本地原型结果','', '## Material Passport','',
        '- 日期：2026-10-28；academic-research-suite / experiment-agent。',
        '- 已实现并运行来源图、原文绑定视图、强文本字段索引及图邻接查找；未生成新答案。',
        '- 已知开发残差后的实现和诊断。v1/v1.1原始结果及源码快照保留，v1.2仅修正通用所有格/缩写碎片解析。不是独立测试。',
        '- 原始业务代码、旧缓存、预测和评分未修改。网络调用0，模型前向0。',
        '', '## 1. 构建结果','', '|对象|数量|','|---|---:|',
        f"|原文档/Chunk|{summary['docs']}/{summary['chunks']}|",
        f"|原始SpeakerSurface/规范表面键|{summary['raw_speaker_surfaces']}/{summary['speaker_keys']}|",
        f"|话轮/启发式句段|{summary['turns']}/{summary['clauses']}|",
        f"|来源图节点/有向边|{verified['nodes']}/{summary['edges']}|",
        '|冲突说话者话轮（保留unknown）|14|','|重复相同说话者前缀话轮|12|',
        '|逐字完整对齐Chunk/仅内部对齐的边界损坏Chunk|513/3|',
        f'|图JSON磁盘占用|{mb:.2f} MiB|',
        '', '这些是新来源图的计数，不是旧MiniRAG实体图的拓扑改善。表面键规范化不证明真实实体同一性。相邻话轮边不是语义指代，当前没有跨文档事件同一性边。',
        '', '## 2. 全637题输入封存','',
        '- B：原StrictScope输入。SourceOnly：去掉原聚合图前缀的离线消融。FlatBinding/GraphBinding：相同信息和评分，分别经强文本字段索引/图邻接生成绑定视图。',
        '- 304题通过词法角色问句门控；266题视图可放入原Bq，38题预算不足保留B。333题不激活。',
        '- 共呈现731条绑定记录，最多每题3条。所有方法原有Chunk ID、顺序和Sources文本在637/637题上完全不变，且不超过原Bq和30个Chunk。',
        '- 绑定前缀与原聚合前缀不同；实际输入长度也不同，不能把任何后续收益单独归因于图拓扑。SourceOnly用于区分前缀删除与加入绑定视图的作用。',
        '', '|题型（仅用于报告）|全量|绑定视图改变输入|','|---|---:|---:|']
    for typ,g in post['changed_by_type'].items():lines.append(f"|{typ}|{g['n']}|{g['changed']}|")
    lines += ['', '门控只基于问句形式，不是可靠的单跳分类器。6道Multi和31道Null也改变了视图；其原始证据未删，但答案是否受益/误伤没有测试。',
        '', '|方法|全637本地o200k Prompt tokens|','|---|---:|']
    for method in ['B','SourceOnly','FlatBinding','GraphBinding']:lines.append(f'|{method}|{totals[method]}|')
    lines += ['', f'SourceOnly在{source_only_changed}题改变前缀。所有四组共有2548条逻辑输入、{len(unique_inputs)}个不同问题/Context组合；这不是已发送请求数，也没有将旧答案当成新Context预测。',
        '', '## 3. 图与强文本的实测对照','',
        'scan、强文本字段索引及图邻接在637/637题返回完全一致的记录；FlatBinding与GraphBinding最终Context也完全一致。不能据此声称图独立提高答案质量。',
        '', '|访问方法|全637单次总检索秒|','|---|---:|']
    for name in ['scan','flat_index','graph']:lines.append(f"|{name}|{summary['retrieval_seconds_by_access'][name]:.4f}|")
    lines += ['', '这是单次本地计时，不是稳健速度优越性实验；共享评分计算包含在内。图没有显示对强文本索引的速度优势，scan只是完整性检查。不同版本计时受缓存和其他负载影响，不作版本加速结论。',
        '', '## 4. 核心事实显式呈现：仍未达到语义就绪','',
        '**17道已知开发角色/对象问题中，4道在绑定窗口内显式呈现指定核心事实：Q347、Q350、Q401、Q450。**',
        '该检查是在封存后做的开发性、人工定义原句可见性探针，不是Recall、ACC、完整证据链率或预计救回题数。其余题仍保留原文，可能存在其他合法证据。',
        '', '|案例|原型表现|意义|','|---|---|---|',
        '|Q347|Helios原句Fire Emblem及story/character development进入同一绑定窗口|能够保留明确说话者和局部对象上下文|',
        '|Q350|Dyllan的Octopath与turn-based/art style同窗，邻轮Gavriel单列|能区分相邻人物和同话轮不同对象的一部分情况|',
        '|Q264|窗口强调Arthur成长，却未带足“Arthur让John照顾家人”的具体场景|缺少必要前文的最小证据闭包|',
        '|Q314|优先命中Messi/footwork等话题词，未突出目标评价完整属性|话题相似不等于谓词匹配|',
        '|Q496|character development命中叙事成长，未突出skill tree/upgrade|词义与属性关系未建立|',
        '|Q539/Q541|偏向含完整游戏标题的段落，错过短回复中的人物/经历|需要跨话轮主题与指代连接|',
        '', '角色字段逐字可验证，并不表示选中了回答问题的断言。当前句段截取启发式可能丢失先行词或后续属性，局部说话者过滤不能完成语义事件融合。',
        '', '## 5. 时间与状态边界','',
        '已实现严格时间差/先后及区间unknown逻辑，并通过合成测试；相对日历不会认证事件已发生。尚未自动绑定真实问题的事件端点，也未自动改写任何旧答案。',
        '内部utterance_time及视图message_time来自可追溯的文档Time头，不认证每条话轮的独立发送时刻，更不认证安装/收货/种植的发生时间。事件时间和状态仍为unknown；lexical_cues只是词法提示。',
        '', '## 6. 结论与下一实现门槛','',
        '**本轮成果是可复查的来源图与受预算约束的绑定原型，不是已提升ACC的完整图融合算法。当前仍没有新ACC，历史572/637（89.80%）保持不变。**',
        '当前版本不宜直接作为已证有效的方法投入大批答案生成。下一实现重点应为：谓词—对象匹配、跨话轮先行词/主题的最小见证闭包、以及有直接状态证据的时间端点。仅加图索引或显示原说话者还不够。',
        '强文本对照必须获得同样的原始信息、约束和算子；图若仍等价，按等价结果报告。未来付费请求先按封存输入算真实数量，不为完全相同的Flat/Graph输入重复生成。',
        '', '## 7. 交付与复核','',
        '- source_graph.json：来源图；contexts/与traces/：全637四组输入及逐条依据。',
        '- independent_verification.json：独立进程的哈希、原文、预算及Source一致性核验；不是独立语义金标准。',
        '- DEVELOPMENT_PROBES.md、development_probe17.json、probe17.csv：封存后的开发探针。',
        '- correct_control20_input_changes.json：20道既有正例的输入变化；没有新回答，不声称无误伤。',
        '- frozen_protocol.json、selection_input_manifest.json、selection_seal.json、source_snapshot/：输入隔离和源码。',
        '- final_local_results.json、delivery_verification.json：机器可读结果与交付证书。']
    (RUN/'LOCAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    certificate=dict(status='PASS_LOCAL_BINDING_PROTOTYPE_DELIVERY_NOT_NEW_ACC',queries=637,logical_contexts=2548,
        source_and_budget_verification=verified['status'],semantic_readiness=False,new_ACC=None,
        remote_calls=0,model_forward_passes=0,
        artifacts_sha256={name:sha(RUN/name) for name in ['LOCAL_RESULTS.md','final_local_results.json','source_graph.json','independent_verification.json','selection_seal.json','development_probe17.json','probe17.csv']},
        evaluation_scripts_sha256={p.name:sha(p) for p in [Path(__file__),BASE/'verify_turn_binding.py',BASE/'evaluate_turn_binding_local.py']})
    write(RUN/'delivery_verification.json',certificate)
    print(json.dumps(dict(status=certificate['status'],changed=266,source_facts_highlighted=4,of=17,unique_inputs=len(unique_inputs),new_ACC=None),ensure_ascii=False))


if __name__=='__main__':main()
