"""Finite paired local Reader pilot, after offline gate. No network or API keys."""
import hashlib
import json
import os
from pathlib import Path
import re
import time
from collections import defaultdict
from run_validation import RUN, read, write, sha, serialize_fact, norm


SYSTEM = ('Answer only from the supplied source facts. Names alone do not prove identity. '
          'Different nonempty registration_id values identify different organizations; '
          'absent registration_id values provide no identity evidence. '
          'Return one JSON object with answer (a city name, or null if insufficient) '
          'and facts (a list of cited FACT identifiers). Do not add explanation.')


def infer():
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    metrics=read(RUN/'synthetic/metrics.json')
    gate=[x for x in metrics if x['condition']=='Noisy' and x['rate']==1 and x['method']=='A_original'][0]
    assert gate['false_context']>0
    corpus=read(RUN/'synthetic/input.json')
    seal=read(RUN/'synthetic/selection_seal.json')
    assert sha(RUN/'synthetic/selections.json')==seal['selections_sha256']
    rows=read(RUN/'synthetic/selections.json')
    fmap={f['id']:f for f in corpus['facts']}
    requests=[]
    for q in corpus['questions'][:6]:
        for condition,method in [('Clean','A_original'),('Noisy','A_original'),('Noisy','B_source_labels'),
                                 ('Noisy','C_bge_rerank'),('Noisy','D_validate_refill'),('Noisy','E_key_fusion')]:
            row=next(x for x in rows if x['seed']==17 and x['rate']==1 and x['condition']==condition and x['qid']==q['id'])
            ids=row['methods'][method]['selected']
            content='Question: '+q['question']+'\nSources:\n'+'\n'.join(serialize_fact(fmap[i],corpus['nodes']) for i in ids)
            cachekey=hashlib.sha256((SYSTEM+'\n'+content).encode()).hexdigest()
            requests.append(dict(qid=q['id'],condition=condition,method=method,selected=ids,
                                 system=SYSTEM,user=content,cachekey=cachekey))
    write(RUN/'reader/requests.json',requests)
    write(RUN/'reader/request_seal.json',dict(sha256=sha(RUN/'reader/requests.json'),gold_loaded=False,
        sample='S00-S05 fixed before corrected selections',gate_false_context=gate['false_context']))
    torch.set_num_threads(4)
    modelpath=next((Path.home()/'.cache/huggingface/hub/models--qwen--Qwen3-0.6B/snapshots').iterdir())
    tokenizer=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False).eval()
    cachepath=RUN/'reader/response_cache.json'
    cache=read(cachepath) if cachepath.exists() else {}
    started=time.perf_counter()
    for request in requests:
        key=request['cachekey']
        if key in cache:continue
        chat=tokenizer.apply_chat_template([dict(role='system',content=request['system']),
            dict(role='user',content=request['user'])],tokenize=False,add_generation_prompt=True,enable_thinking=False)
        inputs=tokenizer(chat,return_tensors='pt')
        tic=time.perf_counter()
        with torch.inference_mode():
            generated=model.generate(**inputs,max_new_tokens=64,do_sample=False,pad_token_id=tokenizer.eos_token_id)
        new=generated[0,inputs['input_ids'].shape[1]:]
        output=tokenizer.decode(new,skip_special_tokens=True)
        cache[key]=dict(text=output,input_tokens=inputs['input_ids'].shape[1],output_tokens=len(new),
                        seconds=time.perf_counter()-tic,hit_output_cap=len(new)==64)
        write(cachepath,cache)
        print(request['qid'],request['method'],output.replace('\n',' ')[:180],flush=True)
    write(RUN/'reader/runtime.json',dict(model=str(modelpath),weights_sha256=sha(modelpath/'model.safetensors'),
        unique_calls=len(cache),logical_requests=len(requests),wall_seconds=time.perf_counter()-started,
        inference='local CPU greedy, thinking disabled',max_new_tokens=64,remote_calls=0,
        total_input_tokens=sum(v['input_tokens'] for v in cache.values()),total_output_tokens=sum(v['output_tokens'] for v in cache.values())))


def evaluate():
    assert sha(RUN/'reader/requests.json')==read(RUN/'reader/request_seal.json')['sha256']
    gold=read(RUN/'eval_only/synthetic_gold.json')
    corpus=read(RUN/'synthetic/input.json')
    requests=read(RUN/'reader/requests.json')
    cache=read(RUN/'reader/response_cache.json')
    records=[]
    for req in requests:
        response=cache[req['cachekey']]
        match=re.search(r'\{.*\}',response['text'],re.S)
        try:
            parsed=json.loads(match.group(0)) if match else {}
            valid=isinstance(parsed,dict) and 'answer' in parsed and isinstance(parsed.get('facts'),list)
        except (ValueError,TypeError):
            parsed={};valid=False
        truth=gold[req['qid']]
        target=corpus['nodes'][truth['answer']]['label']
        correct=int(valid and norm(str(parsed.get('answer')))==norm(target))
        selected=set(req['selected'])
        supported=int(correct and any(set(proof)<=selected for proof in truth['proofs']))
        cited=set(parsed.get('facts',[])) if valid else set()
        citation_supported=int(supported and any(set(proof)<=cited for proof in truth['proofs']) and cited<=selected)
        records.append(dict(qid=req['qid'],condition=req['condition'],method=req['method'],
            selected=req['selected'],raw=response['text'],parsed=parsed,format_valid=int(valid),
            correct=correct,supported=supported,citation_supported=citation_supported,
            hit_output_cap=response['hit_output_cap'],cachekey=req['cachekey']))
    groups=defaultdict(list)
    for r in records:groups[(r['condition'],r['method'])].append(r)
    summary=[dict(condition=c,method=m,n=len(rs),**{k:sum(r[k] for r in rs)/len(rs)
        for k in ['format_valid','correct','supported','citation_supported','hit_output_cap']}) for (c,m),rs in groups.items()]
    write(RUN/'reader/evaluation.json',dict(summary=summary,records=records,
        note='six-question exploratory local 0.6B pilot; not evidence about stronger readers'))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    import sys
    infer() if sys.argv[1]=='infer' else evaluate()
