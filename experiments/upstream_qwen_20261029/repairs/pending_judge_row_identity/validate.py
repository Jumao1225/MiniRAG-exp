from pathlib import Path
import ast,asyncio,contextlib,csv,hashlib,io,json,tempfile
HERE=Path(__file__).resolve().parent

def function(path):
 tree=ast.parse(path.read_text(encoding='utf-8'))
 node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='judge')
 return compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec')

async def exercise(path,interrupt=False,spoof_metadata=False):
 with tempfile.TemporaryDirectory(prefix='offline_fixture_',dir=HERE) as directory:
  base=Path(directory);assert base.resolve().is_relative_to(HERE.resolve());query=base/'repo/dataset/LiHua-World/qa/query_set.csv';query.parent.mkdir(parents=True)
  rows=[{'Question':f'Question {i}','Gold Answer':f'Gold {i}','minirag':'candidate'} for i in range(1,638)]
  rows[74]=dict(rows[27]);rows[75]=dict(rows[28])
  for destination,fields in [(base/'answers.csv',['Question','Gold Answer','minirag']),(query,['Question','Gold Answer'])]:
   with destination.open('w',encoding='utf-8',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
  successful=0;attempts=0;interrupted=False
  async def fake_qwen(*args,**kwargs):
   nonlocal successful,attempts,interrupted
   attempts+=1
   if interrupt and successful==100 and not interrupted:
    interrupted=True;raise RuntimeError('offline simulated interruption')
   successful+=1
   return json.dumps({'score':1,'reason':'offline fixture',**({'id':'untrusted-model-id','row_index':-1,'question':'untrusted question','judge_model':'untrusted model'} if spoof_metadata else {})})
  namespace=dict(HERE=base,REPO=base/'repo',hashlib=hashlib,json=json,MODEL='offline-model',RUBRIC='offline fixture',qwen=fake_qwen)
  exec(function(path),namespace)
  with contextlib.redirect_stdout(io.StringIO()):
   if interrupt:
    try:await namespace['judge']()
    except RuntimeError as exc:assert str(exc)=='offline simulated interruption'
    else:raise AssertionError('Expected interruption')
   await namespace['judge']()
   before_resume=successful
   await namespace['judge']()
  assert successful==before_resume,'Resume should not rejudge completed identities'
  records=[json.loads(s) for s in (base/'judgments.jsonl').read_text(encoding='utf-8').splitlines()]
  if spoof_metadata:assert all(j['question']==rows[k]['Question'] and j['judge_model']=='offline-model' for k,j in enumerate(records))
  result=json.loads((base/'acc.json').read_text())
  assert result['rows']==637 and result['ACC']==1 and result['counts']=={'-1':0,'0':0,'1':637}
  return {'successful_judge_calls':successful,'attempts':attempts,'persisted_judgments':len(records),'unique_ids':len({r['id'] for r in records}),'ordered_row_indices': [r.get('row_index') for r in records]==list(range(1,638)),'resume_reuses_completed_rows':True,'ACC':result['ACC']}

async def main():
 baseline=await exercise(HERE/'adapter.before.py')
 fixed=await exercise(HERE/'adapter.proposed.py')
 current=await exercise(HERE.parents[1]/'adapter.py')
 interrupted=await exercise(HERE/'adapter.proposed.py',True)
 metadata=await exercise(HERE/'adapter.proposed.py',spoof_metadata=True)
 assert baseline['persisted_judgments']==baseline['unique_ids']==635
 for result in (fixed,interrupted,metadata,current):
  assert result['persisted_judgments']==result['unique_ids']==result['successful_judge_calls']==637
  assert result['ordered_row_indices']
 receipt={'passed':True,'offline_only':True,'baseline':baseline,'proposed':fixed,'proposed_after_interruption':interrupted,'proposed_with_untrusted_metadata':metadata,'active_adapter':current,'models_or_dataset_or_rubric_changed':False}
 (HERE/'validation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps(receipt))

asyncio.run(main())
