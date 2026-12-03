import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import evaluation as ev
import finish_full_acc as finish

class FullAccTests(unittest.TestCase):
    def test_individual_failures_continue_but_global_failures_pause(self):
        with patch('sys.argv',['finish_full_acc.py','--send']),patch.object(finish.runner,'runpath',return_value=Path('mock')),patch.object(finish.runner,'upgrade_run'),patch.object(finish.runner,'protocol'),patch.object(finish,'prepare',side_effect=[(False,[{}]),(False,[{}]),(True,[])]),patch.object(finish.runner,'dispatch',side_effect=[finish.runner.StageIncompleteError('one failed'),None]) as dispatch,patch('builtins.print'):
            finish.main()
            self.assertEqual(dispatch.call_count,2)
        with patch('sys.argv',['finish_full_acc.py','--send']),patch.object(finish.runner,'runpath',return_value=Path('mock')),patch.object(finish.runner,'upgrade_run'),patch.object(finish.runner,'protocol'),patch.object(finish,'prepare',return_value=(False,[{}])),patch.object(finish.runner,'dispatch',side_effect=RuntimeError('Persistent HTTP429')) as dispatch:
            with self.assertRaisesRegex(RuntimeError,'Persistent HTTP429'):finish.main()
            self.assertEqual(dispatch.call_count,1)

    def test_only_truncation_escalates_recovery_budget_with_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);job=dict(payload_sha256='x',payload=dict(max_tokens=8192))
            self.assertEqual(finish.recovery_budget(run,[job]),8192)
            path=run/'attempts/repair_plan/x.json'
            ev.write(path,dict(status='failed',error='connection reset'))
            self.assertFalse(finish.truncated_attempt(run,job))
            self.assertEqual(finish.recovery_budget(run,[job]),8192)
            ev.write(path,dict(status='failed',finish_reason='length'))
            self.assertTrue(finish.truncated_attempt(run,job))
            self.assertEqual(finish.recovery_budget(run,[job]),16384)
            job['payload']['max_tokens']=16384
            self.assertEqual(finish.recovery_budget(run,[job]),16384)

    def test_opt_in_normalization_and_targeted_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);packet=dict(case_id='x',evaluation_type='Single',actual_sources=[dict(id='0',content='It’s ready')],reference_documents=[])
            payload=dict(model='mock',messages=[]);job=dict(payload=payload,payload_sha256=ev.digest(payload),response_subdir='reviews')
            rating=dict(case_id='x',task_verdict='correct',support_verdict='fully_supported',rationale='check',source_ids=['0'],reference_issue=None,confidence='high',reference_quotes=[],evidence_quotes=[dict(source_id='0',quote="It's ready")])
            rec=dict(status='returned',payload=payload,answer=json.dumps(rating),reported_model='mock')
            ev.write(run/'reviews'/(job['payload_sha256']+'.json'),rec)
            with self.assertRaises(ValueError):ev.load_rating(run,job,packet)
            finish.install_policy(run)
            recovered=ev.load_rating(run,job,packet)
            self.assertEqual(recovered['evidence_quotes'][0]['quote'],'It’s ready')
            self.assertEqual(ev.read(run/'reviews'/(job['payload_sha256']+'.json')),rec)
            # An actual paraphrase cannot be normalized: use a separate fresh review.
            rating['evidence_quotes'][0]['quote']='It is ready'
            rec['answer']=json.dumps(rating);ev.write(run/'reviews'/(job['payload_sha256']+'.json'),rec)
            with self.assertRaises(ValueError):ev.load_rating(run,job,packet)
            repair_payload=dict(model='mock',messages=['new review'])
            repair=dict(payload=repair_payload,payload_sha256=ev.digest(repair_payload),response_subdir='review_repairs')
            ev.write(run/'review_repair_index.json',{job['payload_sha256']:[repair]})
            with self.assertRaises(ValueError):ev.load_rating(run,job,packet)
            rating['evidence_quotes'][0]['quote']='It’s ready'
            ev.write(run/'review_repairs'/(repair['payload_sha256']+'.json'),dict(status='returned',payload=repair_payload,answer=json.dumps(rating),reported_model='mock'))
            self.assertEqual(ev.load_rating(run,job,packet)['task_verdict'],'correct')

    def test_full637_report_requires_every_logical_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);ev.write(run/'queries.json',[dict(id=str(i)) for i in range(637)])
            rows=[dict(query_id=str(i),method=m,generation_returned=True,rating={'verified':True}) for i in range(637) for m in ['TinyBERT','Hybrid']]
            groups={}
            for subset,n in [('all',637),('Multi',66),('Single',506),('Null',65),('remaining571',571)]:
                groups[subset]={m:dict(expected=n,resolved=n,counts=dict(correct=n,fully_supported=n,joint=n)) for m in ['TinyBERT','Hybrid']}
            result=dict(status='INCOMPLETE',rows=rows,groups=groups)
            self.assertFalse(finish.final_table(run,result))
            self.assertIsNone(ev.read(run/'full637_acc.json')['final_scores'])
            result['status']='COMPLETE_PROVISIONAL';result['rows']=rows[:-1]
            self.assertFalse(finish.final_table(run,result))
            result['rows']=rows
            with patch('builtins.print'):
                self.assertTrue(finish.final_table(run,result))
            self.assertEqual(ev.read(run/'full637_acc.json')['denominator_per_method'],637)
            # A subsequent incomplete pass must revoke the stale final report.
            result['rows']=rows[:-1]
            self.assertFalse(finish.final_table(run,result))
            self.assertIsNone(ev.read(run/'full637_acc.json')['final_scores'])

if __name__=='__main__':unittest.main()
