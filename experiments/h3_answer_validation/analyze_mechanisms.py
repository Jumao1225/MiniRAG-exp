"""Summarize explicitly inspected, post-unmask source annotations."""
from collections import Counter
import re
import run_generation as g

def main():
    a=g.read(g.RUN/'answer_analysis.json');rows=g.read(g.RUN/'per_query_answers.json')
    manual=g.read(g.RUN/'manual_failure_annotations.json')
    common=a['common_failure_sets']['all_methods_not_task_correct']
    ann={r['query_id']:r for r in manual['annotations']}
    assert set(common)<=set(ann),'Every common task non-success needs an inspected annotation'
    count=Counter(p for q in common for p in ann[q]['patterns'])
    text=['以下为解盲后的原文核对，分类可多标签、分母为五方法均未判correct的'+str(len(common))+'题。除明确注明五组的见证缺失外，同题任一组出现该模式即计一次，不能解释成五组都发生了该模式。它不是独立盲评真值，也不是对因果机制的随机干预。',
        '', '|失败模式|题数|qid|','|---|---|---|']
    for k,n in sorted(count.items(),key=lambda x:(-x[1],x[0])):
        text.append('|'+k+'|'+str(n)+'|'+', '.join('Q'+q for q in common if k in ann[q]['patterns'])+'|')
    text+=['','逐题核对：']
    for q in common:text.append('- Q'+q+'：'+ann[q]['note'])
    source={c['query_id']:c for c in g.read(g.RUN/'mechanism_source_inputs.json')['cases']}
    offline={(r['query_id'],r['method']):r for r in g.read(g.ROOT/'experiments/h3_selectors/runs/v1/per_query_results.json') if r['regime']=='token_cap'}
    docs=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json')
    chunks=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    bundles=[]
    for q in sorted(set(common)|set(manual['representative_cases']),key=int):
        rr=[r for r in rows if r['query_id']==q]
        gold=offline[q,'Original']['gold_doc_ids']
        bundles.append(dict(query_id=q,question=rr[0]['question'],reference_answer=rr[0]['reference_answer'],
            annotation=ann[q],gold_source_documents=[dict(doc_id=d,**docs[d]) for d in gold],
            actual_methods=[dict(method=r['method'],answer=r['answer'],final_review=r['review'],
                actual_graph_context=g.read(g.ROOT/f'experiments/h3_selectors/runs/v1/inputs/{q}.json')['prefix'],
                selected_sources=[dict(source_id=i,chunk_id=c,**chunks[c]) for i,c in enumerate(offline[q,r['method']]['selected_chunk_ids'])]) for r in rr]))
    g.write(g.RUN/'mechanism_case_bundles.json',bundles)
    cases=[]
    for q in manual['representative_cases']:
        c=source.get(q); rr=[r for r in rows if r['query_id']==q]
        cases+=['#### Q'+q+' — '+ann[q]['title'],'',rr[0]['question'],'',ann[q]['note'],'',
            '判定：'+('五种方法均未判correct' if q in common else '非共同任务失败；作为Gold指标/充分性对照')+'。']
        if c:
            cases+=['','原文见证与原生Global排名：'+ '；'.join(s['timestamp']+'（rank '+','.join(str(z['global_rank']) for z in s['candidate_chunks'])+'）' for s in c['reference_sources'])+'。',
                '',c['source_grounding_note']]
        cases+=['','|方法|任务判定|支持判定|Gold Recall|未入Sources的映射Gold时间|答案片段（完整答案见逐题文件）|','|---|---|---|---|---|---|']
        for r in rr:
            excerpt=r['answer'].replace('\n',' ').replace('|','/')[:180]
            missed=', '.join(re.search(r'Time: ([^\n]+)',docs[d]['content']).group(1) for d in offline[q,r['method']]['gold_misses']) or '无'
            cases.append('|'+r['method']+'|'+r['task_verdict']+'|'+r['support_verdict']+'|'+f"{100*r['Gold_Recall']:.2f}%"+'|'+missed+'|'+excerpt+'|')
        cases+=['']
    out=dict(scope_explanation='必须区分三个集合：共同Gold不完整表示文档覆盖失败；共同未判correct包含弃答、部分正确和参考不确定；共同未正确且完整受支持的范围又不同。以下分别列出，不将其合并成一种错误。',
        headline=manual['headline'],classification_markdown='\n'.join(text),cases_markdown='\n'.join(cases),
        research_answers_markdown=manual['research_answers_markdown'],
        classification_scope=common,multi_label_counts=dict(count),manual_annotations=manual,
        provenance='Root analyst inspected actual sources and final blinded rationales after seal. Not a second independent mechanism annotation.')
    g.write(g.RUN/'failure_mechanism_analysis.json',out); print(count)

if __name__=='__main__':main()
