"""Post-seal developmental checks; never imported by a selector."""
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    old=read(LI/'turn_binding_v2/development_probe17.json');summary={};rows=[]
    for run in ['replyv1','replyv2']:
        out=BASE/'runs'/run;seal=read(out/'selection_seal.json')
        assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
        assert read(out/'independent_verification.json')['queries']==637
        positive=[];details=[]
        for probe in old['rows']:
            qid=probe['qid'];trace=read(out/'traces'/f'{qid}.json');matches=[]
            for i,g in enumerate(trace['selected'],1):
                own=g['reply_quote'].casefold();context=own+' '+g['question_quote'].casefold()
                context+=' '+' '.join(a['quote'].casefold() for a in g.get('topic_witness',{}).get('anchors',[]))
                if all(t.casefold() in own for t in probe['source_fact_terms']) and all(t.casefold() in context for t in probe['context_anchor_terms']):matches.append(i)
            if matches:positive.append(qid)
            details.append(dict(qid=qid,old=probe['source_fact_highlighted'],new=bool(matches),matches=matches))
        summary[run]=dict(**{k:v for k,v in read(out/'results.json').items() if k not in ['rows','seconds']},positive_probe_qids=positive,development_facts_highlighted=len(positive),probe_details=details)
    oldset=set(old['positive_qids']);newset=set(summary['replyv2']['positive_probe_qids'])
    comparison=dict(old_n=7,new_n=len(newset),n=17,gains=sorted(newset-oldset,key=int),losses=sorted(oldset-newset,key=int),
        scope='fixed post-seal source-fact visibility; NOT ACC or Recall',runs=summary)
    write=BASE/'runs/reply_comparison.json';write.write_text(json.dumps(comparison,ensure_ascii=False,indent=2)+'\n','utf-8')
    lines=['# 相邻问答与对象锚点：全637题本地实验','', '## Material Passport','',
        '2026-10-28；academic-research-suite；探索性开发。v2依据v1已观察到的跨作品混淆修订，非独立测试。零网络、零模型前向、零新Reader答案。','',
        '## 已完成','', '|指标|相邻问答v1|增加显式对象锚点v2|','|---|---:|---:|']
    for label,key in [('全量问题','queries'),('加入新见证视图的问题','changed'),('显示候选问答组','groups'),('图与强后处理输入一致','graph_strongpost_equal'),('17题开发探针事实显式呈现','development_facts_highlighted')]:
        lines.append(f"|{label}|{summary['replyv1'][key]}|{summary['replyv2'][key]}|")
    lines+=['',f"之前完整话轮视图为7/17，新v2为{len(newset)}/17；新增{comparison['gains']}，丢失{comparison['losses']}。有得有失均列出，不能只报新增。",
        '这只衡量指定原文事实是否在额外视图中显式出现；原始Sources始终保留，不能称召回提升、救回题数或新ACC。','',
        '## 机制与边界','',
        '- v1发现问句和简短回复的局部连接，但去掉作品词后可能选中另一作品的角色偏好。Q539出现Brooklyn Nine-Nine、Middle-earth等错误对象候选。',
        '- v2对查询中明确加引号的对象要求同源局部窗口逐字锚点，锚点/提问/回复共同计入Bq；没有引号时不猜测对象名。',
        '- 来源、相邻位置、明确说话者及逐字引用可机械核验；对象承接、谓词含义和事件同一性仍需语义审核。局部锚点不是已确认跨话轮指代。',
        '- 图与强文本后处理637/637输入仍一致。结果支持改进证据单元的研究，未显示动态融合时机或图存储的独立质量优势。',
        '- 两个版本均通过全637题原文坐标、可见Chunk覆盖、Sources逐字不变及精确Prompt预算检查。测试的导入路径问题已修复，六项对象锚点边界测试通过。','',
        '## 后续Reader边界','',
        '当前没有新答案、ACC、完整支持率或正确且完整支持率。不得复用旧评分来评价新Context，也不应为相同图/文本输入重复生成。下一阶段先核查对象/谓词错配及未告警控制，再冻结有实际区别的输入，采用同批Reader与统一源文评分。','',
        '文件：reply_comparison.json；replyv1/和replyv2/分别保留各637份Context、traces、协议/源码快照和独立机械核验。']
    (BASE/'runs/REPLY_REPORT.md').write_text('\n'.join(lines)+'\n','utf-8')
    print(json.dumps({k:v for k,v in comparison.items() if k!='runs'},ensure_ascii=False))

if __name__=='__main__':main()
