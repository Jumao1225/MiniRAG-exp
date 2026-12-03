"""At most 18 paired logical requests using the already configured API.

Only synthetic source facts/questions are sent. No Gold or real data is sent.
No retries; successful responses are cached. Credentials are never persisted.
"""
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.request
from urllib.parse import urlparse
from dotenv import dotenv_values
from run_validation import ROOT, RUN, read, write, sha, norm

OUT=RUN/'bounded_reader_v2'
SYSTEM=('Use only the provided facts to answer the question. The two source-local organization records '
        'may refer to the same organization when names agree, unless their nonempty registration_id '
        'values differ. Different registration_id values mean different organizations. '
        'Return JSON: {"answer": "city name" or null, "facts": [integer fact numbers]}. '
        'If the facts cannot form a valid chain, use null. Do not add explanations.')


def infer():
    corpus=read(RUN/'synthetic/input.json')
    selections=read(RUN/'synthetic/selections.json')
    fmap={f['id']:f for f in corpus['facts']}
    requests=[]
    # This pilot deliberately reuses the FIRST SIX preselected IDs, not cases
    # chosen by correctness or observed model preference.
    for q in corpus['questions'][:6]:
        for condition,method in [('Clean','A_original'),('Noisy','A_original'),('Noisy','D_validate_refill')]:
            row=next(r for r in selections if r['qid']==q['id'] and r['seed']==17 and r['rate']==1 and r['condition']==condition)
            ids=row['methods'][method]['selected']
            texts=[]
            for n,fid in enumerate(ids):
                f=fmap[fid]
                def name(e):
                    node=corpus['nodes'][e]
                    keys='; '.join(k+'='+','.join(v) for k,v in node['keys'].items())
                    return node['label']+(f' ({keys})' if keys else '')
                texts.append(f"Fact {n} [source {f['source']}]: {name(f['s'])} {f['p']} {name(f['o'])}.")
            user='Question: '+q['question']+'\n'+'\n'.join(texts)
            key=hashlib.sha256((SYSTEM+user).encode()).hexdigest()
            requests.append(dict(qid=q['id'],condition=condition,method=method,selected=ids,user=user,cachekey=key))
    write(OUT/'requests.json',requests)
    write(OUT/'request_seal.json',dict(sha256=sha(OUT/'requests.json'),gold_loaded=False,
        sample='S00-S05; fixed sample; adaptive output cap correction after v1 reasoning tokens exhausted 160-token cap. v1 preserved and excluded from QA effect inference.',
        max_unique_calls=18,system=SYSTEM))
    cfg=dotenv_values(ROOT/'.env',encoding='utf-8-sig')
    endpoint=cfg['MODEL_BASE_URL'].rstrip('/')+'/chat/completions'
    assert urlparse(endpoint).scheme=='https'
    model=cfg['MODEL_NAME']
    cachepath=OUT/'response_cache.json'
    cache=read(cachepath) if cachepath.exists() else {}
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(NoRedirect)
    for req in requests:
        if req['cachekey'] in cache:continue
        assert len(cache)<18
        body=json.dumps(dict(model=model,messages=[dict(role='system',content=SYSTEM),dict(role='user',content=req['user'])],
                             temperature=0,max_tokens=1024)).encode()
        request=urllib.request.Request(endpoint,data=body,headers={'Content-Type':'application/json',
            'Authorization':'Bearer '+cfg['MODEL_API_KEY']},method='POST')
        started=time.perf_counter()
        try:
            with opener.open(request,timeout=60) as response:data=json.loads(response.read())
            result=dict(text=data['choices'][0]['message']['content'],usage=data.get('usage'),
                        finish_reason=data['choices'][0].get('finish_reason'),seconds=time.perf_counter()-started)
        except Exception as error:
            # Never print an HTTP body, URL, request, or exception containing auth.
            write(OUT/'failure.json',dict(error_type=type(error).__name__,status=getattr(error,'code',None),qid=req['qid']))
            raise RuntimeError('Bounded Reader request failed; see sanitized failure.json') from None
        cache[req['cachekey']]=result
        write(cachepath,cache)
        print(req['qid'],req['condition'],req['method'],result['text'].replace('\n',' ')[:160],flush=True)
    write(OUT/'runtime.json',dict(model=model,endpoint_origin=urlparse(endpoint).hostname,
        unique_calls=len(cache),logical_requests=len(requests),temperature=0,max_tokens=1024,
        sent_content='synthetic questions and at most two source facts; no gold, real KG data or private documents',
        system=SYSTEM,remote_usage=[r['usage'] for r in cache.values()]))


def evaluate():
    assert sha(OUT/'requests.json')==read(OUT/'request_seal.json')['sha256']
    corpus=read(RUN/'synthetic/input.json')
    gold=read(RUN/'eval_only/synthetic_gold.json')
    requests=read(OUT/'requests.json')
    cache=read(OUT/'response_cache.json')
    records=[]
    for req in requests:
        text=cache[req['cachekey']]['text']
        try:
            obj=json.loads(re.search(r'\{.*\}',text,re.S).group(0))
        except (ValueError,AttributeError):obj={}
        answer=obj.get('answer',obj.get('city'))
        truth=gold[req['qid']]
        target=corpus['nodes'][truth['answer']]['label']
        correct=int(norm(str(answer))==norm(target))
        supported=int(correct and any(set(p)<=set(req['selected']) for p in truth['proofs']))
        refs=obj.get('facts',[])
        cited={req['selected'][i] for i in refs if isinstance(i,int) and 0<=i<len(req['selected'])}
        cite_supported=int(supported and any(set(p)<=cited for p in truth['proofs']))
        records.append(dict(qid=req['qid'],condition=req['condition'],method=req['method'],
            selected=req['selected'],raw=text,parsed=obj,correct=correct,supported=supported,citation_supported=cite_supported))
    summary=[]
    for condition,method in [('Clean','A_original'),('Noisy','A_original'),('Noisy','D_validate_refill')]:
        rows=[r for r in records if r['condition']==condition and r['method']==method]
        summary.append(dict(condition=condition,method=method,n=len(rows),
            **{k:sum(r[k] for r in rows)/len(rows) for k in ['correct','supported','citation_supported']}))
    write(OUT/'evaluation.json',dict(summary=summary,records=records,note='Small adaptive pilot; no significance or model-general conclusions.'))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    import sys
    infer() if sys.argv[1]=='infer' else evaluate()
