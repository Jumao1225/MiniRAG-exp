import ast,asyncio,hashlib,json,pathlib,tempfile,time,httpx
from types import SimpleNamespace
from openai import APIConnectionError,APITimeoutError,APIStatusError,BadRequestError
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); src=(P/'adapter.py').read_text(encoding='utf-8'); tree=ast.parse(src); node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='qwen'); code=compile(ast.Module(body=[node],type_ignores=[]),'adapter:qwen','exec')
def bad(status,msg):
 r=httpx.Response(status,request=httpx.Request('POST','http://offline.invalid')); return BadRequestError(msg,response=r,body={'error':msg}) if status==400 else APIStatusError(msg,response=r,body={'error':msg})
async def test(failures,stage='index',expect_retry=True):
 calls=[]; delays=[]; out=pathlib.Path(tempfile.mkdtemp(prefix='reload_retry_'))
 (out/'logs').mkdir()
 async def create(**kw):
  calls.append(json.loads(json.dumps(kw)))
  if failures: raise failures.pop(0)
  return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='OK'),finish_reason='stop')],usage=None)
 async def sleep(s): delays.append(s)
 ns={'asyncio':SimpleNamespace(sleep=sleep),'hashlib':hashlib,'json':json,'time':time,'APIConnectionError':APIConnectionError,'APITimeoutError':APITimeoutError,'APIStatusError':APIStatusError,'_client':SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),'_slots':asyncio.Semaphore(8),'STAGE':stage,'MODEL':'offline-model','HERE':out}
 exec(code,ns)
 try: got=await ns['qwen']('same prompt',system_prompt='fixed system',max_tokens=None,temperature=.7)
 except APIStatusError:
  assert not expect_retry and len(calls)==1
  return {'calls':len(calls),'expected_permanent_error_propagated':True}
 assert expect_retry and got=='OK' and len(calls)==2 and delays==[2] and calls[0]==calls[1]
 ev=[json.loads(x) for x in (out/'logs/transport_events.jsonl').read_text(encoding='utf-8').splitlines()]
 assert ev[0]['model_reloaded'] is True and ev[0]['request_id']
 return {'calls':len(calls),'retry_delay_seconds':delays,'payload_identical':calls[0]==calls[1],'event_model_reloaded':ev[0]['model_reloaded']}
async def main():
 a=await test([bad(400,'Model reloaded.')]); b=await test([bad(400,'invalid messages')],expect_retry=False)
 result={'offline_only':True,'exact_model_reloaded_retries':a,'ordinary_400_still_propagates':b,'upstream_or_generation_settings_changed':False}; (P/'repairs/20261106_model_reloaded/transport_validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print(json.dumps(result,indent=2))
asyncio.run(main())