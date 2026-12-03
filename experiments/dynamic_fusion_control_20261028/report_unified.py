"""Post-seal fixed development probes, reader input inventory and report."""
import hashlib,json
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    out=BASE/'runs/unifiedv1';seal=read(out/'selection_seal.json');assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    assert read(out/'independent_verification.json')['queries']==637
    old=read(LI/'turn_binding_v2/development_probe17.json');methods=['DirectOnly','ReplyOnly','Unified'];probe_rows=[];positives={m:[] for m in methods}
    for probe in old['rows']:
        qid=probe['qid'];trace=read(out/'traces'/f'{qid}.json');row=dict(qid=qid,old=probe['source_fact_highlighted'])
        for method in methods:
            hits=[]
            for u in trace[method]['selected']:
                own=' '.join(a['quote'] for a in u['members'] if a['turn_id']==u['answer_turn_id']).casefold()
                context=' '.join(a['quote'] for a in u['members']).casefold()
                if all(t.casefold() in own for t in probe['source_fact_terms']) and all(t.casefold() in context for t in probe['context_anchor_terms']):hits.append(u['id'])
            row[method]=dict(present=bool(hits),units=hits)
            if hits:positives[method].append(qid)
        probe_rows.append(row)
    result=read(out/'results.json');oldset=set(old['positive_qids']);newset=set(positives['Unified'])
    summary=dict(n=637,probe_n=17,positive_qids=positives,gains=sorted(newset-oldset,key=int),losses=sorted(oldset-newset,key=int),
        changed={m:sum(r['changed'][m] for r in result['rows']) for m in methods},selected_units={m:sum(r['selected'][m] for r in result['rows']) for m in methods},
        probe_rows=probe_rows,scope='development source-fact visibility, not ACC/Recall',new_ACC=None)
    (out/'postseal_development.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n','utf-8')
    arms=['B','SourceOnly']+methods;unique={};different=[]
    for f in (out/'contexts').glob('*.json'):
        r=read(f)
        if r['methods']['B']['context']!=r['methods']['Unified']['context']:different.append(r['qid'])
        for m in arms:
            value=dict(question=r['question'],context=r['methods'][m]['context'])
            h=hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            unique.setdefault(h,[]).append(dict(qid=r['qid'],method=m))
    preview=dict(status='UNSENT_INPUT_INVENTORY_NOT_API_PLAN',queries=637,arms=arms,logical_inputs=637*len(arms),unique_question_context_pairs=len(unique),changed_vs_B=len(different),
        exact_provider_payloads_frozen=False,remote_requests_made=0,price='unknown',new_ACC=None,aliases=unique)
    (out/'reader_input_inventory.json').write_text(json.dumps(preview,ensure_ascii=False,indent=2)+'\n','utf-8')
    table=['# 完整话轮与问答组统一选择：全637题结果','', '## Material Passport','',
        '2026-10-28；探索性机制实验；零网络、零新答案、无新ACC。规则在本轮选择前冻结，数据此前已用于开发。','',
        '## 统一渲染下的三组控制','', '|方法|变更题数/637|选中证据组|17题指定事实显式呈现|', '|---|---:|---:|---:|']
    for m in methods:table.append(f"|{m}|{summary['changed'][m]}|{summary['selected_units'][m]}|{len(positives[m])}/17|")
    table+=['',f"旧完整话轮视图7/17；统一版{len(newset)}/17。相对旧版新增{summary['gains']}；丢失{summary['losses']}。",
        '固定探针来自既有残差，比较的是额外视图对指定原文的显式呈现；Sources中的原始证据原本就存在。不是答案正确率、召回率或已修复题数。','',
        '## 方法与受控边界','',
        '- DirectOnly、ReplyOnly、Unified使用完全相同的紧凑原文渲染；控制渲染差异后再比较证据单元取舍。',
        '- 统一选择先尝试直接候选第一名、问答候选第一名，再按通道交替填充；最多三个完整组，不按题号指定结果。',
        '- 同一回复话轮不重复占位；同一坐标/说话者的共享原文去重；所有成员必须共同装入原Bq。',
        '- FlatUnified直接使用同一冻结候选和选择器，输入与Unified相同。这是同信息强文本对照的实现等价，不是两次独立图搜索胜负检验。',
        '- 全637题通过原文坐标、来源覆盖、原Sources逐字一致、token预算、冻结哈希的独立进程机械核验；不代表语义金标准审核。','',
        '## 尚未解决','',
        '当前只处理原文证据呈现和预算选择；没有实现跨来源事件同一性、完整语义蕴涵或新的时间推理。因此不能把结果写成动态融合优于强后处理。',
        '尚未完成新Context的Reader与评分；历史ACC不能套用。独立测试、对象歧义、未告警控制的源文审核及同批全量ACC/支持度比较仍需完成。','',
        f"已保存五组637题输入清单，共{preview['logical_inputs']}条逻辑输入、{len(unique)}种问题—Context组合；只是去重清点，不是实际API请求数/费用，未外发。",
        '详细文件：contexts/、traces/、postseal_development.json、independent_verification.json、reader_input_inventory.json。']
    (out/'REPORT.md').write_text('\n'.join(table)+'\n','utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k not in ['probe_rows']},ensure_ascii=False))

if __name__=='__main__':main()
