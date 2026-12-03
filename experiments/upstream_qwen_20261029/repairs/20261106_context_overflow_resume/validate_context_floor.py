import ast,asyncio,hashlib,json,pathlib,tempfile,time,httpx
from types import SimpleNamespace
from openai import APIConnectionError,APITimeoutError,APIStatusError,BadRequestError
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); src=(P/'adapter.py').read_text(encoding='utf-8'); tree=ast.parse(src); node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='qwen'); code=compile(ast.Module(body=[node],type_ignores=[]),'adapter:qwen','exec')
def bad(status,msg):
 r=httpx.Response(status,request=httpx.Request('POST','http://offline.invalid')); return BadRequestError(msg,response=r,body={'error':msg}) if status==400 else APIStatusError(msg,response=r,body={'error':msg})
async def exercise(fails,stage,expected_success):
 calls=[]; delays=[]; out=pathlib.Path(tempfile.mkdtemp(prefix='context_floor_')); (out/'logs').mkdir()
 async def create(**kw):
  calls.append(json.loads(json.dumps(kw)))
  if fails: raise fails.pop(0)
  return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='OK'),finish_reason='stop')],usage=None)
 async def sleep(s): delays.append(s)
 ns={'asyncio':SimpleNamespace(sleep=sleep),'hashlib':hashlib,'json':json,'time':time,'APIConnectionError':APIConnectionError,'APITimeoutError':APITimeoutError,'APIStatusError':APIStatusError,'_client':SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),'_slots':asyncio.Semaphore(8),'STAGE':stage,'MODEL':'offline-model','HERE':out}; exec(code,ns)
 try: result=await ns['qwen']('fixed prompt',system_prompt='fixed system',temperature=.7)
 except APIStatusError:
  assert not expected_success and len(calls)==1
  return {'calls':len(calls),'permanent_error_propagated':True}
 assert expected_success and result=='OK'
 rows=[json.loads(x) for x in (out/'logs/context_recovery.jsonl').read_text(encoding='utf-8').splitlines()] if (out/'logs/context_recovery.jsonl').exists() else []
 ev=[json.loads(x) for x in (out/'logs/transport_events.jsonl').read_text(encoding='utf-8').splitlines()] if (out/'logs/transport_events.jsonl').exists() else []
 assert all(x['messages']==calls[0]['messages'] and x['messages_unchanged'] for x in rows)
 assert all(c['messages']==calls[0]['messages'] for c in calls)
 return {'calls':len(calls),'budgets':[c.get('max_tokens') for c in calls],'context_retry_caps':[x['max_tokens'] for x in rows],'messages_unchanged':True,'model_reload_events':[x.get('model_reloaded') for x in ev]}
async def main():
 overflow=[bad(400,'Context size has been exceeded.') for _ in range(9)]; a=await exercise(overflow,'index',True); assert a['budgets']==[None,4096,2048,1024,512,256,128,64,32,16]
 reload=await exercise([bad(400,'Model reloaded.')],'index',True); assert reload['calls']==2
 permanent=await exercise([bad(400,'invalid messages')],'index',False); assert permanent['permanent_error_propagated']
 receipt={'passed':True,'offline_only':True,'context_floor_ladder':a,'model_reloaded_retry':reload,'ordinary_bad_request':permanent,'prompts_sampling_retrieval_and_upstream_changed':False}; (P/'repairs/20261106_context_overflow_resume/context_floor_validation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8'); print(json.dumps(receipt,indent=2))
asyncio.run(main())