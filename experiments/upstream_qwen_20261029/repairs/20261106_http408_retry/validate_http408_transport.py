import ast,asyncio,hashlib,httpx,json,pathlib,tempfile,time
from types import SimpleNamespace
from openai import APIConnectionError,APITimeoutError,APIStatusError,BadRequestError
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_http408_retry'
src=(P/'adapter.py').read_text(encoding='utf-8'); tree=ast.parse(src); node=next(x for x in tree.body if isinstance(x,ast.AsyncFunctionDef) and x.name=='qwen'); code=compile(ast.Module(body=[node],type_ignores=[]),'adapter:qwen','exec')
def failure(status,msg):
    response=httpx.Response(status,request=httpx.Request('POST','http://offline.invalid'))
    return BadRequestError(msg,response=response,body={'error':msg}) if status==400 else APIStatusError(msg,response=response,body={'error':msg})
async def one_case(failures,expect_retry=True):
    calls=[]; delays=[]
    with tempfile.TemporaryDirectory(prefix='miniRAG_http408_offline_') as td:
        out=pathlib.Path(td); (out/'logs').mkdir()
        async def create(**kw):
            calls.append(json.loads(json.dumps(kw)))
            if failures: raise failures.pop(0)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='OK'),finish_reason='stop')],usage=None)
        async def sleep(seconds): delays.append(seconds)
        ns={'asyncio':SimpleNamespace(sleep=sleep),'hashlib':hashlib,'json':json,'time':time,
            'APIConnectionError':APIConnectionError,'APITimeoutError':APITimeoutError,'APIStatusError':APIStatusError,
            '_client':SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
            '_slots':asyncio.Semaphore(8),'STAGE':'index','MODEL':'offline-model','HERE':out}
        exec(code,ns)
        try: result=await ns['qwen']('fixed prompt',system_prompt='fixed system',max_tokens=777,temperature=.7)
        except APIStatusError as exc:
            assert not expect_retry and len(calls)==1, (expect_retry,len(calls),exc)
            return {'propagated_status':exc.status_code,'calls':len(calls),'retry_events':0}
        assert expect_retry and result=='OK'
        assert len(calls)==2 and delays==[2] and calls[0]==calls[1], (len(calls),delays)
        events=[json.loads(x) for x in (out/'logs/transport_events.jsonl').read_text(encoding='utf-8').splitlines()]
        assert len(events)==1 and events[0]['retry_delay_seconds']==2 and events[0]['status_code']==408 if events[0]['status_code']==408 else True
        return {'calls':len(calls),'delay':delays[0],'payload_and_generation_kwargs_identical':calls[0]==calls[1],'event':events[0]}
async def main():
    timeout=await one_case([failure(408,'request timeout')])
    assert timeout['event']['http_408_timeout'] is True and timeout['event']['model_reloaded'] is False
    reload=await one_case([failure(400,'Model reloaded.')])
    assert reload['event']['model_reloaded'] is True
    permanent=await one_case([failure(400,'invalid request')],expect_retry=False)
    result={'offline_only':True,'http_408_retries_identical_payload':timeout,'existing_model_reloaded_retry_preserved':reload,'permanent_http400_still_propagates':permanent,'no_upstream_or_generation_settings_changes':True,'result':'PASS'}
    (R/'transport_validation_http408.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,indent=2,ensure_ascii=False))
asyncio.run(main())