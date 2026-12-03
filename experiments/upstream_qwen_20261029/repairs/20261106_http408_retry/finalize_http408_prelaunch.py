from pathlib import Path
import json,hashlib,subprocess,psutil,runpy,time,sys
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_http408_retry'
status=json.loads((P/'status.json').read_text(encoding='utf-8')); post=json.loads((R/'post_recovery_validation.json').read_text(encoding='utf-8')); transport=json.loads((R/'transport_validation_http408.json').read_text(encoding='utf-8')); receipt=json.loads((R/'recovery_receipt.json').read_text(encoding='utf-8')); reg=json.loads((P/'repairs/registered_hashes.json').read_text(encoding='utf-8'))
assert status['stage']=='recovery_ready' and not (P/'pipeline.lock').exists()
assert post['result']=='PASS' and len(post['checks'])==23 and all(v['passed'] for v in post['checks'].values())
assert transport['result']=='PASS' and hashlib.sha256((P/'adapter.py').read_bytes()).hexdigest()==reg['adapter_sha256']
assert not any((p.info.get('name') or '').lower() in ('python.exe','pythonw.exe') and str(P).lower() in ' '.join(p.info.get('cmdline') or []).lower() and any(x in ' '.join(p.info.get('cmdline') or []).lower() for x in ('\\adapter.py','\\run.py','\\launch_task.py')) for p in psutil.process_iter(['name','cmdline']))
assert not any((P/n).exists() for n in ('answers.csv','judgments.jsonl','acc.json'))
checks={'recovery_status_ready':True,'pipeline_lock_absent':True,'no_existing_pipeline_process':True,'checkpoint_and_resume_passed':True,'offline_http408_and_permanent400_tests_passed':True,'adapter_hash_registered':True,'no_existing_qa_outputs':True}
res={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'checks':checks,'result':'PASS','launch_target':'launch_task.py via pythonw.exe','planned_resume_documents':215}
(R/'prelaunch_validation.json').write_text(json.dumps(res,indent=2,ensure_ascii=False),encoding='utf-8')
receipt.update({'result':'RECOVERY_VALIDATED_READY_TO_RESUME','ready_to_resume':True,'prelaunch_validation':'PASS','launch':'launch_task.py via pythonw.exe'}); (R/'recovery_receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(res,indent=2,ensure_ascii=False))