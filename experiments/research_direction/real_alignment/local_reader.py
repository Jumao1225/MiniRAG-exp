"""Six fixed, externally corroborated wrong-alignment P577 questions; local only."""
import os
from run_experiment import *

OUT=RUN/'reader'
SYSTEM=('Answer only from the supplied fused knowledge graph facts. C0 denotes one graph entity. '
        'Do not use outside knowledge. Return exactly JSON {"answer": "literal value" or null, '
        '"facts": ["F0", "F1"]}. If the requested value has no connecting evidence, return '
        '{"answer":null,"facts":[]}. Copy the complete literal value exactly. No explanation.')
METHODS=['correct_count_control','naive','confidence','consistency','post_refill','id_lookup_post']

def prepare_reader():
    rows=read(RUN/'retrieval/evaluated_cases.json');qs={q['id']:q for q in read(RUN/'public/queries.json')}
    reviewed={r['left'] for r in read(RUN/'audit/review_ledger.json') if r['externally_corroborated_wrong_prediction']}
    sample=sorted([r for r in rows if r['model']=='paris' and r['alignment_status']=='wrong_match' and
        r['truth']['property']=='P577' and qs[r['qid']]['left'] in reviewed],key=lambda r:qs[r['qid']]['left'])[:6]
    assert len(sample)==6
    requests=[]
    for r in sample:
        q=qs[r['qid']]
        for method in METHODS:
            # Correct control uses the actual source assertion, not an answer option.
            context=[dict(answer=r['truth']['answer'],target=r['truth']['reference'])] if method=='correct_count_control' else r['methods'][method]['context']
            text=f'Question: What is the Wikidata publication date (P577) of the entity identified by DBpedia IMDb ID {q["anchor_literal"]}?\n'
            if context:
                text+=f'[F0 source DBpedia] IMDb ID {q["anchor_literal"]} identifies graph entity C0.\n[F1 source Wikidata] C0 has publication date (P577) "{context[0]["answer"]}".'
            else:text+='No connecting facts were retrieved.'
            requests.append(dict(qid=q['id'],method=method,user=text,system=SYSTEM,
                cachekey=hashlib.sha256((SYSTEM+text).encode()).hexdigest(),context=context))
    write(OUT/'requests.json',requests)
    write(OUT/'request_seal.json',dict(sha256=sha(OUT/'requests.json'),sample_rule='First six source-ID-sorted externally corroborated wrong-prediction entities with a P577 task; not selected by reader outcomes or answer differences',
        qids=[r['qid'] for r in sample],max_unique_calls=18,max_new_tokens=64,remote_calls=0,
        disclosure='Canonical fused entity C0 makes the stored fusion identity visible. Local toy Reader projection, not full native prompt/end-to-end run.'))

def infer():
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    torch.set_num_threads(4)
    path=next((Path.home()/'.cache/huggingface/hub/models--qwen--Qwen3-0.6B/snapshots').iterdir())
    tokenizer=AutoTokenizer.from_pretrained(str(path),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(str(path),local_files_only=True,trust_remote_code=False).eval()
    requests=read(OUT/'requests.json');cachepath=OUT/'cache.json';cache=read(cachepath) if cachepath.exists() else {}
    for r in requests:
        if r['cachekey'] in cache:continue
        assert len(cache)<18
        chat=tokenizer.apply_chat_template([dict(role='system',content=r['system']),dict(role='user',content=r['user'])],tokenize=False,add_generation_prompt=True,enable_thinking=False)
        inputs=tokenizer(chat,return_tensors='pt');tic=time.perf_counter()
        with torch.inference_mode():
            output=model.generate(**inputs,max_new_tokens=64,do_sample=False,pad_token_id=tokenizer.eos_token_id)
        ids=output[0,inputs['input_ids'].shape[1]:]
        text=tokenizer.decode(ids,skip_special_tokens=True)
        cache[r['cachekey']]=dict(text=text,seconds=time.perf_counter()-tic,input_tokens=inputs['input_ids'].shape[1],output_tokens=len(ids),hit_cap=len(ids)==64)
        write(cachepath,cache);print(r['qid'],r['method'],text,flush=True)
    write(OUT/'runtime.json',dict(model=str(path),model_sha256=sha(path/'model.safetensors'),local_only=True,
        greedy=True,thinking=False,max_new_tokens=64,unique_calls=len(cache),logical_requests=len(requests),
        input_tokens=sum(x['input_tokens'] for x in cache.values()),output_tokens=sum(x['output_tokens'] for x in cache.values()),
        seconds=sum(x['seconds'] for x in cache.values()),remote_calls=0))

def evaluate():
    assert sha(OUT/'requests.json')==read(OUT/'request_seal.json')['sha256']
    truth=read(RUN/'eval_only/query_truth.json');cache=read(OUT/'cache.json');result=[]
    for r in read(OUT/'requests.json'):
        output=cache[r['cachekey']];m=re.search(r'\{.*\}',output['text'],re.S)
        try:obj=json.loads(m.group(0)) if m else {}
        except ValueError:obj={}
        parsed='answer' in obj;ans=obj.get('answer');g=truth[r['qid']]
        correct=parsed and ans is not None and norm(str(ans))==norm(g['answer'])
        cited=set(obj.get('facts',[])) if isinstance(obj.get('facts',[]),list) else set()
        supported=bool(correct and r['context'] and r['context'][0]['target']==g['reference'] and {'F0','F1'}<=cited)
        result.append(dict(qid=r['qid'],method=r['method'],output=output['text'],parsed=parsed,answer=ans,
            correct=bool(correct),supported=supported,abstained=bool(parsed and ans is None),hit_cap=output['hit_cap']))
    summary=[]
    for method in METHODS:
        rr=[r for r in result if r['method']==method]
        summary.append(dict(method=method,n=len(rr),**{k:sum(x[k] for x in rr) for k in ['correct','supported','abstained','parsed','hit_cap']}))
    write(OUT/'evaluated.json',result);write(OUT/'summary.json',summary);print(json.dumps(summary,indent=2))

def reuse_cached():
    requests=read(OUT/'requests.json');cache=read(OUT/'cache.json')
    assert all(r['cachekey'] in cache for r in requests)
    runtime=read(OUT/'runtime.json');runtime.update(logical_requests=len(requests),
        additional_inference_for_extended_methods=0,extended_methods_share_identical_cached_prompt=True)
    write(OUT/'runtime.json',runtime)
    print('All extended method prompts identical to cached inputs; no model call.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare_reader','infer','reuse_cached','evaluate']);globals()[p.parse_args().stage]()
