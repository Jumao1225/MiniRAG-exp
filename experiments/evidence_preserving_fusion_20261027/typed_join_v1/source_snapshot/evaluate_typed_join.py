"""Reference evaluation after sealing, plus exact-payload cache replay. No requests."""
from __future__ import annotations
import argparse,copy,csv,hashlib,json,sys,socket
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,FROZEN,read,write,sha,digest,render,tokenizer_and_prompt,audit_reference

METHODS=('Hybrid','EventBinding','ArgumentOnly','SourceOnly','Combined')


def legacy_hash(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def run(name):
    out=BASE/name;seal=read(out/'selection_seal.json')
    assert seal['status']=='SEALED_BEFORE_REFERENCE_EVALUATION'
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    if (out/'evaluation_summary.json').exists():raise ValueError('Preserve existing evaluation')
    def no_network(*a,**kw):raise RuntimeError('Local evaluation forbids requests')
    socket.socket.connect=no_network;socket.create_connection=no_network
    chunks=read(CACHE/'kv_store_text_chunks.json');docs=read(CACHE/'kv_store_full_docs.json');queries=read(FROZEN/'queries.json')
    qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json');mapping=read(ROOT/'experiments/motivation_audit/support_mapping.json')
    encoder,prompt=tokenizer_and_prompt();encode=lambda s:len(encoder.encode(s,disallowed_special=()))
    token_memo={};rows=[]
    parents=[FROZEN,BASE/'event_binding_acc_v1']
    cache={};parent_jobs={}
    for parent in parents:
        assert read(parent/'full637_verification.json')['status']=='VERIFIED_ARTIFACTS_PROVISIONAL_AUTOMATIC_LABELS'
        ratings={(r['query_id'],r['method']):r['rating']['rating'] for r in read(parent/'evaluation_summary.json')['rows']}
        for job in read(parent/'generation_plan.json')['jobs']:
            qid=job['query_id'];key=(qid,job['payload_sha256'])
            cache.setdefault(key,dict(parent=parent,job=job,rating=ratings[(qid,job['method'])]))
            if parent==FROZEN and job['method']=='Hybrid':parent_jobs[qid]=job
    replay={m:[] for m in METHODS};pending={};validated={}
    for q in queries:
        qid=q['id'];record=read(out/'contexts'/(qid+'.json'))
        reference=audit_reference(qid,q,qa,mapping,docs,chunks);gold=set(reference['doc_ids']);measured={}
        old=parent_jobs[qid];old_context=read(FROZEN/'contexts'/(qid+'.json'))['methods']['Hybrid']['context']
        prefix=old_context.split('-----Sources-----')[0]
        for method,value in record['methods'].items():
            ids=value['selected_chunk_ids'];context=value['context']
            assert render(prefix,ids,chunks)==context and digest(context)==value['context_sha256']
            key=digest(context+'\n'+q['question'])
            if key not in token_memo:token_memo[key]=encode(prompt.format(context_data=context,response_type='Multiple Paragraphs'))+encode(q['question'])
            assert token_memo[key]==value['prompt_tokens']<=record['budget']
            assert len(ids)==len(set(ids))<=30 and set(ids)<=set(record['candidate_chunk_ids'])
            found={chunks[c]['full_doc_id'] for c in ids}&gold
            measured[method]=dict(reference_recall=len(found)/len(gold) if gold else None,
                reference_complete=found==gold if gold else None,missing_doc_ids=sorted(gold-found))
            payload=copy.deepcopy(old['payload'])
            assert payload['messages'][0]['content'].count(old_context)==1
            payload['messages'][0]['content']=payload['messages'][0]['content'].replace(old_context,context,1)
            h=legacy_hash(payload);cached=cache.get((qid,h))
            item=dict(qid=qid,type=q['type'],question=q['question'],payload_sha256=h,status='pending_new_generation',rating=None)
            if cached:
                path=cached['parent']/'responses'/(h+'.json')
                if str(path) not in validated:
                    rec=read(path);assert rec['payload']==payload and legacy_hash(rec['payload'])==h
                    assert rec['status']=='returned' and rec.get('finish_reason')!='length' and rec['answer'].strip()
                    assert not rec.get('reported_model') or rec['reported_model']==payload['model']
                    validated[str(path)]=rec
                rec=validated[str(path)]
                item.update(status='exact_input_cached_replay',answer=rec['answer'],rating=cached['rating'],
                    receipt_path=str(path.relative_to(ROOT)),receipt_sha256=sha(path),
                    rating_source=str((cached['parent']/'evaluation_summary.json').relative_to(ROOT)))
            if method=='Combined' and not cached:
                entry=pending.setdefault(h,dict(payload_sha256=h,payload=payload,logical_cases=[]))
                entry['logical_cases'].append(dict(qid=qid,method='TypedJoin'))
            replay[method].append(item)
        rows.append(dict(qid=qid,type=q['type'],reference_status=reference['status'],methods=measured))
    groups={};paired={};cache_groups={}
    for method in METHODS:
        groups[method]={};paired[method]={}
        for subset in ['Multi','Single','answerable_mapped']:
            items=[r for r in rows if (subset=='answerable_mapped' or r['type']==subset) and r['methods'][method]['reference_recall'] is not None]
            groups[method][subset]=dict(n=len(items),macro_reference_recall=sum(r['methods'][method]['reference_recall'] for r in items)/len(items),
                reference_complete=sum(r['methods'][method]['reference_complete'] for r in items))
            paired[method][subset]=dict(complete_wins=[r['qid'] for r in items if r['methods'][method]['reference_complete'] and not r['methods']['Hybrid']['reference_complete']],
                complete_losses=[r['qid'] for r in items if r['methods']['Hybrid']['reference_complete'] and not r['methods'][method]['reference_complete']],
                recall_down=[r['qid'] for r in items if r['methods'][method]['reference_recall']<r['methods']['Hybrid']['reference_recall']])
        known=[r for r in replay[method] if r['rating']]
        counts=dict(correct=sum(r['rating']['task_verdict']=='correct' for r in known),
            fully_supported=sum(r['rating']['support_verdict']=='fully_supported' for r in known),
            joint=sum(r['rating']['task_verdict']=='correct' and r['rating']['support_verdict']=='fully_supported' for r in known))
        cache_groups[method]=dict(resolved=len(known),expected=637,counts_on_known=counts,
            full637_scores={k:100*v/637 for k,v in counts.items()} if len(known)==637 else None,
            pending_qids=[r['qid'] for r in replay[method] if r['rating'] is None])
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    result=dict(status='COMPLETE_LOCAL_RETRIEVAL_AND_CACHE_COVERAGE',groups=groups,paired=paired,rows=rows,
        cached_replay=cache_groups,note='Only methods with637 exact-input cached answers/ratings have a full cached-replay score. Other full ACC is null. This is post-hoc development, not new independent generation or human evaluation.')
    write(out/'evaluation_summary.json',result)
    write(out/'cached_replay_rows.json',replay)
    write(out/'generation_delta_plan.json',dict(model='agnes-2.5-flash',provider='https://apihub.agnes-ai.com/v1',
        temperature=0,max_tokens=4096,new_unique_generation_requests=len(pending),jobs=list(pending.values()),
        send=False,network_calls=0,price='unknown'))
    write(out/'verification.json',dict(status='PASS',queries=637,logical_contexts=637*len(METHODS),unique_exact_token_checks=len(token_memo),
        protected_selections_unchanged=True,all_exact_budgets_and_pool_memberships_valid=True,new_API_calls=0))
    lines=['# Typed join本地全量验证','', '## Material Passport','',
        '- 全637题，五个冻结选择器；10项合成反例测试通过。',
        '- 参数与选择在参考评价前封存；来源时间定位可扩充共同池，区别于同池重排。',
        '- 本轮无远程调用、无模型前向；严格相同输入可复用历史真实回答及评分。','',
        '|方法|Multi宏召回|Multi完整|Single宏召回|Single完整|缓存评分覆盖|全637缓存ACC|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for method in METHODS:
        m=groups[method]['Multi'];s=groups[method]['Single'];c=cache_groups[method]
        score='待生成' if c['full637_scores'] is None else f"{c['counts_on_known']['correct']}/637 ({c['full637_scores']['correct']:.2f}%)"
        lines.append(f"|{method}|{m['macro_reference_recall']:.2%}|{m['reference_complete']}/66|{s['macro_reference_recall']:.2%}|{s['reference_complete']}/505|{c['resolved']}/637|{score}|")
    lines += ['',f'Combined尚需新生成{len(pending)}个唯一输入；待生成题号：{cache_groups["Combined"]["pending_qids"]}。',
        'Single参考映射有效505题，Q297参考损坏；问答全量分母仍为506 Single、66 Multi、65 Null。',
        'ArgumentOnly只触发了已知开发失败模式中的一个案例，因此缓存提升不能证明泛化。新选择不读取qid对应答案或评分；但设计本身已使用开发诊断，必须标注事后探索。',
        '缓存评分沿用同源自动评价，Q55/Q61的时间间隔漏判等局限仍然存在，不能把引文合法当完整语义支持。',
        '图索引与同信息扫描相等，不据此宣称图本身优于强文本/元数据检索。']
    (out/'LOCAL_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(groups=groups,paired=paired,cached_replay=cache_groups,new_generation_requests=len(pending)),ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='typed_join_v1');run(p.parse_args().run)
