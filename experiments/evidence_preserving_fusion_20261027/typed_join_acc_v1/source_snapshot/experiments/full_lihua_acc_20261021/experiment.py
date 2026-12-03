"""Full LiHua paired generation runner; network requires an explicit --send.

All outputs live in this experiment's runs directory. Never writes baseline stores.
"""
from pathlib import Path
import argparse, hashlib, json, os, random, sys, time, urllib.request, urllib.error

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
PROVIDER='https://apihub.agnes-ai.com/v1'
MODEL='agnes-2.5-flash'

class StageIncompleteError(RuntimeError):
    """All dispatchable jobs processed, but individual failures remain."""

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def vh(x): return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def sha(p):
    digest=hashlib.sha256()
    with Path(p).open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b''):digest.update(block)
    return digest.hexdigest()
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.pending');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
def frozen(p,x):
    if Path(p).exists():
        if read(p)!=x:raise RuntimeError(f'Frozen file differs: {p}. Use a new run directory.')
    else:write(p,x)
def config():
    from dotenv import dotenv_values
    c=dotenv_values(ROOT/'.env',encoding='utf-8-sig')
    if c.get('MODEL_BASE_URL','').rstrip('/')!=PROVIDER or c.get('MODEL_NAME')!=MODEL:
        raise RuntimeError('Provider/model differs from this protocol; explicitly prepare a new protocol instead.')
    return c
def runpath(value):
    p=(BASE/'runs'/value).resolve() if not Path(value).is_absolute() else Path(value).resolve()
    if not p.is_relative_to((BASE/'runs').resolve()):raise ValueError('Run must be inside this experiment runs/.')
    return p
def protocol(run):
    p=read(run/'protocol.json')
    assert p['methods']==['TinyBERT','Hybrid'] and p['model']==MODEL and p['provider']==PROVIDER
    assert all(sha(ROOT/k)==v for k,v in p['protected_inputs'].items()),'Protected input changed; stop and use a new run.'
    assert all(sha(k)==v for k,v in p.get('protected_models',{}).items()),'Local model/tokenizer changed; stop and use a new run.'
    return p
def helper():
    sys.path.insert(0,str(ROOT/'experiments/h2_gold_restore'))
    import experiment as h
    # This module shares the basename experiment.py. Load explicitly to avoid ambiguity.
    if not hasattr(h,'init_tokens'):
        import importlib.util
        spec=importlib.util.spec_from_file_location('full_lihua_token_helper',ROOT/'experiments/h2_gold_restore/experiment.py')
        h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
    return h

def materialize_parsing(run):
    qs=read(run/'queries.json'); byquestion={}
    for folder in [ROOT/'experiments/motivation_audit/query_parsing_authorized',run/'parsing',run/'parsing_requests']:
        if not folder.exists():continue
        for f in folder.glob('*.json'):
            r=read(f)
            if r.get('status')!='returned':continue
            question=r.get('question')
            if r.get('provider','').rstrip('/')!=PROVIDER or r.get('model',r.get('payload',{}).get('model'))!=MODEL:continue
            if r.get('payload') and r['payload'].get('model')!=MODEL:continue
            if r.get('payload_sha256') and vh(r['payload'])!=r['payload_sha256']:raise RuntimeError(f'Parser payload hash mismatch {f}')
            entities=r.get('entities_from_query');types=r.get('answer_type_keywords')
            if question and isinstance(entities,list) and isinstance(types,list) and all(isinstance(x,str) for x in entities+types):byquestion[question]=(r,f)
    for q in qs:
        dest=run/'parsing'/f"{q['id']}.json"
        if dest.exists():
            assert read(dest)['question']==q['question'];continue
        if q['question'] in byquestion:
            r,f=byquestion[q['question']]
            write(dest,{**r,'query_id':q['id'],'question':q['question'],'reused_receipt':str(f),'reused_receipt_sha256':sha(f)})

def prepare(run):
    cfg=config();qa=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    queries=[dict(id=str(i),question=q['question'],type=q['type']) for i,q in qa.items()]
    assert len(queries)==637
    paths=[ROOT/'dataset/LiHua-World/qa/query_set.json',ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/prompt.py',ROOT/'minirag/kg/networkx_impl.py']
    paths+=list((ROOT/'LiHua-World-bge-m3').glob('vdb_*.json'))
    paths += [ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml',ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json',ROOT/'LiHua-World-bge-m3/kv_store_full_docs.json']
    paths += [BASE/'experiment.py',BASE/'retrieval.py',BASE/'evaluation.py',ROOT/'experiments/qa_blind_review_20261018/rubric.json',ROOT/'experiments/motivation_audit/support_mapping.json',ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json',ROOT/'experiments/local_hybrid_audit_20261020/selections.json']
    paths += list((ROOT/'experiments/h3_selectors/runs/v1/inputs').glob('*.json'))
    embedding=Path(cfg['EMBEDDING_MODEL_PATH'])
    cross=Path.home()/'.cache/huggingface/hub/models--cross-encoder--ms-marco-TinyBERT-L-2-v2/snapshots/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc'
    modelpaths=[]
    for folder in [embedding,cross]:
        for name in ['pytorch_model.bin','model.safetensors','config.json','tokenizer_config.json','tokenizer.json','special_tokens_map.json','sentencepiece.bpe.model','vocab.txt']:
            f=folder/name
            if f.exists():modelpaths.append(f)
    p=dict(date='2026-10-21',scope='all637; Multi66 Single506 Null65',provider=PROVIDER,model=MODEL,
        methods=['TinyBERT','Hybrid'],temperature=0,max_tokens=4096,max_chunks=30,
        hybrid=dict(k=10,lam=1,month_rule='stable matching source month first only for in/during [the month of] MONTH'),
        budget='same per-question Original serialized o200k prompt cap; complete chunks; <=30',
        generation='fresh contemporaneous paired answers; no historical answer reuse',
        evaluation='same-model stateless masked double review with source witnesses; disagreements require adjudication; provisional AI labels, not human gold',
        null_evaluation='Prospectively: justified insufficient-information answers can be task correct on Null; faithful_abstention support stays distinct; Single/Multi abstentions are not correct.',
        reuse='66 existing Multi inference candidates/scores may be reused; remaining queries need parsing and local CPU retrieval/CE',
        protected_inputs={str(f.relative_to(ROOT)):sha(f) for f in paths},protected_models={str(f):sha(f) for f in modelpaths})
    frozen(run/'protocol.json',p);frozen(run/'queries.json',queries)
    materialize_parsing(run)
    import networkx as nx
    g=nx.read_graphml(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml')
    types=sorted({d['entity_type'].lower() for _,d in g.nodes(data=True) if 'entity_type' in d})
    env={};exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'),'frozen_prompt.py','exec'),env)
    jobs=[];seen=set()
    for q in queries:
        if (run/'parsing'/f"{q['id']}.json").exists() or q['question'] in seen:continue
        seen.add(q['question'])
        payload=dict(model=MODEL,messages=[dict(role='user',content=env['PROMPTS']['minirag_query2kwd'].format(query=q['question'],TYPE_POOL=types))],temperature=0,max_tokens=4096)
        jobs.append(dict(kind='parsing',query_id=q['id'],question=q['question'],payload=payload,payload_sha256=vh(payload),response_subdir='parsing_requests'))
    plan=dict(model=MODEL,provider=PROVIDER,protocol_sha256=sha(run/'protocol.json'),queries=637,reused_parsed_queries=sum((run/'parsing'/f"{q['id']}.json").exists() for q in queries),jobs=jobs)
    # The prepared parse plan is immutable; after dispatch it is intentionally not regenerated.
    if not (run/'parsing_plan.json').exists():write(run/'parsing_plan.json',plan)
    else:assert read(run/'parsing_plan.json')['protocol_sha256']==plan['protocol_sha256']
    estimate=dict(queries=637,methods=2,new_parser_requests=len(read(run/'parsing_plan.json')['jobs']),
        maximum_generation_logical=1274,maximum_two_reviewer_logical=2548,maximum_disagreement_adjudications=1274,
        exact_generation_and_review_unique_requests='computed after contexts/answers frozen',price='unknown; no monetary estimate asserted',
        remote_calls_made_by_prepare=0,earlier_tuned_multi66='in-sample development; remaining571 reported separately, not an independent dataset')
    write(run/'preflight.json',estimate);print(json.dumps(estimate,ensure_ascii=False,indent=2))

def upgrade_run(run,evaluation_parser_upgrade=False):
    """Explicit runtime-only migration; preserve payloads and prior fingerprints."""
    old=read(run/'protocol.json');old_sha=sha(run/'protocol.json')
    runner_key=str(Path(__file__).resolve().relative_to(ROOT))
    evaluation_key=str((BASE/'evaluation.py').relative_to(ROOT))
    allowed={runner_key}
    if evaluation_parser_upgrade:allowed.add(evaluation_key)
    for k,v in old['protected_inputs'].items():
        if k not in allowed:assert sha(ROOT/k)==v,f'Non-runtime input changed: {k}; migration refused'
    assert all(sha(k)==v for k,v in old.get('protected_models',{}).items())
    if all(old['protected_inputs'].get(k)==sha(ROOT/k) for k in allowed):
        print('Runtime protocol already current');return
    frozen(run/'protocol_history'/f'{old_sha}.json',old)
    updated=json.loads(json.dumps(old));updated['protected_inputs'][runner_key]=sha(__file__)
    if evaluation_parser_upgrade:updated['protected_inputs'][evaluation_key]=sha(BASE/'evaluation.py')
    changed=[]
    for name in ['parsing_plan.json','generation_plan.json','review_plan.json','adjudication_plan.json','repair_plan.json']:
        path=run/name
        if path.exists():
            value=read(path);assert value.get('protocol_sha256')==old_sha
            frozen(run/'protocol_history'/f'{old_sha}_{name}',value)
            changed.append((path,value))
    write(run/'protocol.json',updated);new_sha=sha(run/'protocol.json')
    for path,value in changed:value['protocol_sha256']=new_sha;write(path,value)
    write(run/'protocol_history'/f'migration_{new_sha}.json',dict(old_protocol_sha256=old_sha,new_protocol_sha256=new_sha,
        changed='runtime code fingerprints and plan protocol binding only; all inference payloads, cached contexts and previous receipts unchanged',evaluation_parser_upgrade=evaluation_parser_upgrade))
    print('Runtime-only upgrade complete; successful receipts preserved')

def expand_parser_budget(run,budget=4096,truncated_only=False):
    """Recorded prospective recovery: change only unfinished parser token caps."""
    if budget not in [4096,8192,16384]:raise ValueError('Parser budget must be 4096, 8192 or 16384')
    protocol(run)
    if (run/'generation_plan.json').exists():
        raise RuntimeError('Generation already planned; parser migration refused')
    path=run/'parsing_plan.json';plan=read(path);old_sha=sha(path)
    assert plan['protocol_sha256']==sha(run/'protocol.json')
    updated=json.loads(json.dumps(plan));changes=[]
    for job in updated['jobs']:
        old=job['payload_sha256']
        if (run/job.get('response_subdir','responses')/f'{old}.json').exists():continue
        if truncated_only:
            attempt=run/'attempts/parsing_plan'/f'{old}.json'
            if not attempt.exists() or read(attempt).get('finish_reason')!='length':continue
        if job['payload']['max_tokens']>=budget:continue
        assert vh(job['payload'])==old
        before=job['payload']['max_tokens'];job['payload']['max_tokens']=budget
        job['payload_sha256']=vh(job['payload'])
        changes.append(dict(query_id=job['query_id'],old_payload_sha256=old,new_payload_sha256=job['payload_sha256'],old_max_tokens=before,new_max_tokens=budget))
    if not changes:
        print('Pending parser budgets already current');return
    frozen(run/'protocol_history'/f'parser_budget_before_{old_sha}.json',plan)
    frozen(run/'protocol_history'/f'parser_budget_migration_{old_sha}.json',dict(reason='Parser output cap exhausted by provider reasoning; unfinished requests only; successful results unchanged',truncated_only=truncated_only,changes=changes))
    write(path,updated)
    print(json.dumps(dict(parser_budget=budget,updated_pending_requests=len(changes),remote_calls=0)))

def attempt_count(run,plan_name,digest):
    previous=run/'attempts'/plan_name.removesuffix('.json')/f'{digest}.json'
    history=run/'attempt_history'/plan_name.removesuffix('.json')/digest
    return len(list(history.glob('*.json')))+int(previous.exists())

def is_empty_failure(receipt):
    return receipt.get('status')=='failed' and (receipt.get('error_code')=='empty_response' or receipt.get('error')=='Empty/nontext response')

def is_network_failure(receipt):
    error=receipt.get('error','').lower()
    return (receipt.get('status')=='failed' and receipt.get('http_status') is None
            and any(s in error for s in ['timed out','timeout','unexpected_eof_while_reading','connection reset','connection was forcibly closed','remote end closed connection']))

def dispatch(run,plan_name,send=False,empty_retries=0,network_retries=0,rate_retries=2,request_interval=12):
    if not 0<=empty_retries<=3:raise ValueError('empty_retries must be 0..3')
    if not 0<=network_retries<=3:raise ValueError('network_retries must be 0..3')
    if not 0<=rate_retries<=3:raise ValueError('rate_retries must be 0..3')
    if request_interval<6:raise ValueError('request_interval must be >=6 seconds')
    protocol(run);plan=read(run/plan_name)
    assert plan.get('protocol_sha256')==sha(run/'protocol.json'),'Plan is not bound to this frozen protocol'
    assert plan.get('model',MODEL)==MODEL and plan.get('provider',PROVIDER)==PROVIDER
    cfg=config();key=cfg.get('MODEL_API_KEY') or os.environ.get('MODEL_API_KEY')
    jobs=plan['jobs']; unique={j['payload_sha256']:j for j in jobs}
    pending=[];blocked=[]
    for digest,j in unique.items():
        assert vh(j['payload'])==digest and j['payload']['model']==MODEL
        target=run/j.get('response_subdir','responses')/f'{digest}.json'
        if target.exists():
            rec=read(target)
            assert rec.get('status')=='returned' and rec.get('payload')==j['payload'] and rec.get('payload_sha256')==digest
            assert rec.get('provider')==PROVIDER and (not rec.get('reported_model') or rec['reported_model']==MODEL)
            continue
        previous=run/'attempts'/plan_name.removesuffix('.json')/f'{digest}.json'
        if previous.exists():
            old=read(previous)
            if old.get('status') in ['failed','returned']:pending.append(j)
            else:
                blocked.append(digest)
                print(f"Deferred q={j.get('query_id','masked')}: interrupted request has uncertain status; inspect receipt",flush=True)
        else:pending.append(j)
    print(json.dumps(dict(plan=plan_name,logical_jobs=len(jobs),unique_jobs=len(unique),pending=len(pending),previous_failed_or_uncertain=len(blocked),send=send,empty_retries=empty_retries,network_retries=network_retries),ensure_ascii=False))
    if not send:return
    if not key:raise RuntimeError('MODEL_API_KEY unavailable')
    interval=max(request_interval,float(cfg.get('LLM_REQUEST_INTERVAL') or 6));next_start=0.0
    todo=list(pending);i=0;session_attempts={};completed=0
    def save_failures():
        missing=[]
        for d,job in unique.items():
            if (run/job.get('response_subdir','responses')/f'{d}.json').exists():continue
            a=run/'attempts'/plan_name.removesuffix('.json')/f'{d}.json'
            rec=read(a) if a.exists() else {}
            missing.append(dict(query_id=job.get('query_id'),payload_sha256=d,status=rec.get('status','pending'),error=rec.get('error'),receipt=str(a.relative_to(run))))
        write(run/'failures'/plan_name,dict(plan=plan_name,remaining=len(missing),jobs=missing))
        return missing
    while todo:
        j=todo.pop(0);i+=1
        while time.monotonic()<next_start:time.sleep(min(1,next_start-time.monotonic()))
        digest=j['payload_sha256'];attempt=run/'attempts'/plan_name.removesuffix('.json')/f'{digest}.json'
        session_attempts[digest]=session_attempts.get(digest,0)+1;local_number=session_attempts[digest]
        number=attempt_count(run,plan_name,digest)+1
        if attempt.exists():
            frozen(run/'attempt_history'/plan_name.removesuffix('.json')/digest/f'{sha(attempt)}.json',read(attempt))
        receipt={k:v for k,v in j.items() if k not in ['response_subdir']}
        receipt.update(status='started',provider=PROVIDER,attempt_number=number,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
        write(attempt,receipt);t0=time.monotonic();next_start=t0+interval
        req=urllib.request.Request(PROVIDER+'/chat/completions',data=json.dumps(j['payload']).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        try:
            # Reject redirects; data stays at the exact configured endpoint.
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*args,**kwargs):return None
            opener=urllib.request.build_opener(NoRedirect)
            with opener.open(req,timeout=180) as response:
                raw=response.read().decode('utf-8')
                receipt['http_status']=getattr(response,'status',200)
            receipt['raw_response']=raw.replace(key,'[REDACTED]')
            write(attempt,receipt)
            obj=json.loads(raw);choice=obj['choices'][0];answer=choice['message']['content']
            receipt.update(usage=obj.get('usage'),reported_model=obj.get('model'),finish_reason=choice.get('finish_reason'))
            if choice.get('finish_reason')=='length':
                receipt['error_code']='output_truncated'
                raise RuntimeError('Output token limit exhausted; not an empty-response retry. Inspect token budget.')
            if not isinstance(answer,str) or not answer.strip():
                receipt['error_code']='empty_response';raise ValueError('Empty/nontext response')
            receipt.update(status='returned',answer=answer,raw_response=raw.replace(key,'[REDACTED]'),usage=obj.get('usage'),reported_model=obj.get('model'),finish_reason=choice.get('finish_reason'),elapsed_seconds=time.monotonic()-t0)
            if choice.get('finish_reason')=='length':raise RuntimeError('Output truncated; preserved as failed receipt, no automatic regeneration or evaluation as complete answer')
            if j['kind']=='parsing':
                from json_repair import loads
                parsed=loads(answer)
                if not isinstance(parsed,dict):raise ValueError('Parser response is not an object')
                entities=parsed.get('entities_from_query',[]);types=parsed.get('answer_type_keywords',[])
                if not isinstance(entities,list) or not isinstance(types,list) or not all(isinstance(x,str) for x in entities+types):raise ValueError('Invalid parsing schema')
                receipt.update(entities_from_query=entities[:5],answer_type_keywords=types)
            if receipt.get('reported_model') and receipt['reported_model']!=MODEL:raise RuntimeError('Provider-reported model differs from frozen model')
            receipt['returned_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime());write(attempt,receipt)
            write(run/j.get('response_subdir','responses')/f'{digest}.json',receipt)
            completed+=1
            print(f"{completed}/{len(pending)} {j['kind']} q={j.get('query_id','masked')} returned (attempt {local_number})",flush=True)
        except Exception as exc:
            receipt.update(status='failed',error=str(exc).replace(key,'[REDACTED]'),elapsed_seconds=time.monotonic()-t0)
            if isinstance(exc,urllib.error.HTTPError):receipt.update(http_status=exc.code,response_body=exc.read().decode('utf-8',errors='replace')[:1500].replace(key,'[REDACTED]'),retry_after=exc.headers.get('Retry-After') if exc.headers else None)
            write(attempt,receipt)
            save_failures()
            print(f"Request failed q={j.get('query_id','masked')}: {receipt['error']}",flush=True)
            http=receipt.get('http_status');body=receipt.get('response_body','').lower()
            fatal=(http in [401,403] or 'model differs' in receipt['error'].lower() or
                   any(s in receipt['error'].lower() for s in ['winerror 10013','permission denied','errno 13']) or
                   (http==429 and any(s in body for s in ['insufficient_quota','quota exhausted','insufficient balance','credit balance'])))
            if fatal:
                raise RuntimeError(f"Global failure q={j.get('query_id')}: {receipt['error']}; details in failures/{plan_name}") from None
            if http==429:
                if local_number>=1+rate_retries:
                    raise RuntimeError(f'Persistent HTTP429; batch paused after bounded cooldown. Resume later; see failures/{plan_name}') from None
                delay=60*(2**(local_number-1))
                retry_after=receipt.get('retry_after')
                if retry_after:
                    try:delay=max(delay,float(retry_after))
                    except ValueError:
                        from email.utils import parsedate_to_datetime
                        try:delay=max(delay,parsedate_to_datetime(retry_after).timestamp()-time.time())
                        except (ValueError,TypeError,OverflowError):pass
                interval=min(120,max(interval*2,12))
                print(f'HTTP429 cooldown {delay:.0f}s; request spacing now {interval:.0f}s',flush=True)
                next_start=max(next_start,time.monotonic()+delay);todo.insert(0,j);continue
            if (is_network_failure(receipt) or http in [500,502,503,504]) and local_number<1+network_retries:
                delay=30*local_number
                print(f"Network retry after {delay}s; attempt {number} preserved (maximum {network_retries} extra attempts)",flush=True)
                next_start=max(next_start,time.monotonic()+delay);todo.insert(0,j);continue
            if is_empty_failure(receipt) and local_number<1+empty_retries:
                print(f"Empty response q={j.get('query_id','masked')}; saved attempt {number}; retry after 30s (maximum {empty_retries} extra attempts)",flush=True)
                next_start=max(next_start,time.monotonic()+30);todo.insert(0,j);continue
            print(f"Deferred q={j.get('query_id','masked')}; continuing remaining jobs; see failures/{plan_name}",flush=True)
    if plan_name=='parsing_plan.json':materialize_parsing(run)
    missing=save_failures()
    if missing:raise StageIncompleteError(f"Stage incomplete: {len(missing)} requests remain; other jobs processed. Resume to retry failed jobs; see failures/{plan_name}")

def plan_generation(run):
    p=protocol(run);qs=read(run/'queries.json');h=helper();enc=h.init_tokens();template=h.prompt_template();jobs=[];paths={}
    # Keep each pair near in time, randomize question and within-pair method order.
    order=list(qs);rng=random.Random(20261021);rng.shuffle(order)
    for q in order:
        cp=run/'contexts'/f"{q['id']}.json"
        if not cp.exists():raise RuntimeError(f"Missing frozen context Q{q['id']}; complete retrieval for all637 first")
        row=read(cp);paths[str(cp.relative_to(run))]=sha(cp)
        methods=list(p['methods']);rng.shuffle(methods)
        for method in methods:
            r=row['methods'][method];ctx=r['context']
            payload=dict(model=MODEL,messages=[dict(role='system',content=template.format(context_data=ctx,response_type='Multiple Paragraphs')),dict(role='user',content=q['question'])],temperature=0,max_tokens=4096)
            n=sum(len(enc.encode(m['content'],disallowed_special=())) for m in payload['messages'])
            assert n==r['prompt_tokens'] and n<=row['budget'] and len(r['selected_chunk_ids'])<=30
            jobs.append(dict(kind='generation',query_id=q['id'],method=method,payload_sha256=vh(payload),payload=payload,context_path=str(cp.relative_to(run)),response_subdir='responses'))
    plan=dict(model=MODEL,provider=PROVIDER,protocol_sha256=sha(run/'protocol.json'),jobs=jobs,context_sha256=paths,logical_jobs=len(jobs),unique_requests=len({j['payload_sha256'] for j in jobs}),input_tokens_unique=sum(sum(len(enc.encode(m['content'],disallowed_special=())) for m in j['payload']['messages']) for j in {x['payload_sha256']:x for x in jobs}.values()))
    frozen(run/'generation_plan.json',plan)
    print(json.dumps({k:v for k,v in plan.items() if k not in ['jobs','context_sha256']},ensure_ascii=False,indent=2))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stage',choices=['upgrade-run','expand-parser-budget','prepare','parse','retrieve','plan-generate','generate','plan-review','review','adjudicate','summarize','status'])
    ap.add_argument('--run',default='full637_v2');ap.add_argument('--send',action='store_true',help='Explicitly issue remote requests for this stage; absent means dry-run')
    ap.add_argument('--cache-only',action='store_true',help='Retrieval validation only: reuse available66; does not complete637')
    ap.add_argument('--limit',type=int,default=None,help='Development smoke retrieval only; generation always requires all637 contexts')
    ap.add_argument('--empty-retries',type=int,default=0,help='Explicitly permit 0..3 extra attempts for definite empty provider responses only; never retry HTTP errors/timeouts')
    ap.add_argument('--network-retries',type=int,default=0,help='Opt in to 0..3 extra attempts after transport timeout/connection loss; may cause duplicate billing; HTTP errors are not retried')
    ap.add_argument('--parser-max-tokens',type=int,choices=[4096,8192,16384],default=4096,help='Explicit recovery budget for expand-parser-budget stage only')
    ap.add_argument('--truncated-only',action='store_true',help='Budget migration only for unfinished requests with a recorded length finish')
    ap.add_argument('--rate-retries',type=int,default=2,choices=range(4),help='Bounded HTTP429 cooldown retries per invocation')
    ap.add_argument('--request-interval',type=float,default=12,help='Minimum spacing in seconds (>=6); increases after HTTP429')
    ap.add_argument('--evaluation-parser-upgrade',action='store_true',help='Explicitly rebind evaluation parser runtime fingerprint during upgrade-run; preserves inference payloads')
    args=ap.parse_args();run=runpath(args.run)
    if args.stage=='upgrade-run':upgrade_run(run,args.evaluation_parser_upgrade)
    elif args.stage=='expand-parser-budget':expand_parser_budget(run,args.parser_max_tokens,args.truncated_only)
    elif args.stage=='prepare':prepare(run)
    elif args.stage=='parse':dispatch(run,'parsing_plan.json',args.send,args.empty_retries,args.network_retries,args.rate_retries,args.request_interval)
    elif args.stage=='retrieve':
        protocol(run);materialize_parsing(run)
        import retrieval
        print(json.dumps(retrieval.prepare(run,limit=args.limit,cache_only=args.cache_only),ensure_ascii=False,indent=2))
    elif args.stage=='plan-generate':plan_generation(run)
    elif args.stage=='generate':
        plan=read(run/'generation_plan.json');assert all(sha(run/f)==v for f,v in plan['context_sha256'].items())
        dispatch(run,'generation_plan.json',args.send,args.empty_retries,args.network_retries,args.rate_retries,args.request_interval)
    elif args.stage=='plan-review':
        protocol(run)
        import evaluation
        result=evaluation.prepare_review(run)
        plan=read(run/'review_plan.json');plan.update(model=MODEL,provider=PROVIDER,protocol_sha256=sha(run/'protocol.json'));write(run/'review_plan.json',plan)
        print(json.dumps(dict(plan='review_plan.json',jobs=len(plan['jobs'])),ensure_ascii=False,indent=2))
    elif args.stage=='review':dispatch(run,'review_plan.json',args.send,args.empty_retries,args.network_retries,args.rate_retries,args.request_interval)
    elif args.stage=='adjudicate':dispatch(run,'adjudication_plan.json',args.send,args.empty_retries,args.network_retries,args.rate_retries,args.request_interval)
    elif args.stage=='summarize':
        protocol(run)
        import evaluation
        result=evaluation.summarize(run)
        plan=read(run/'adjudication_plan.json');plan.update(model=MODEL,provider=PROVIDER,protocol_sha256=sha(run/'protocol.json'));write(run/'adjudication_plan.json',plan)
        print(json.dumps(dict(status=result['status'],
            final_full637_scores=result['groups']['all'] if result['status']=='COMPLETE_PROVISIONAL' else None,
            resolved_per_method={m:g['resolved'] for m,g in result['groups']['all'].items()},
            invalid_review_count=len(result['invalid_reviews']),missing_generation_count=len(result['missing_generation']),
            unresolved_logical_answers=len(result['missing_resolved_review']),
            unresolved_disagreements=len(result['unresolved_disagreement_case_ids']),
            details=str(run/'evaluation_summary.json')),ensure_ascii=False,indent=2))
    else:
        report={}
        for name in ['parsing_plan.json','generation_plan.json','review_plan.json','adjudication_plan.json']:
            if (run/name).exists():
                jobs=read(run/name)['jobs'];unique={j['payload_sha256']:j for j in jobs}
                report[name]=dict(logical=len(jobs),unique=len(unique),returned=sum((run/j.get('response_subdir','responses')/f'{d}.json').exists() for d,j in unique.items()))
        report['contexts']=len(list((run/'contexts').glob('*.json'))) if (run/'contexts').exists() else 0
        print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
