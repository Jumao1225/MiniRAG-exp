import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import finish_indexed_acc as driver


class IndexedDriverTests(unittest.TestCase):
    def test_in_process_decoder_preserves_receipts_and_strict_verdict_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);packet=dict(case_id='x',evaluation_type='Single',actual_sources=[dict(id='0',content='It is scheduled.')],reference_documents=[])
            original=dict(payload=dict(model='mock',messages=[]),response_subdir='reviews')
            original['payload_sha256']=driver.ev.digest(original['payload'])
            payload=dict(model='mock',messages=['indexed']);replacement=dict(payload=payload,payload_sha256=driver.ev.digest(payload),response_subdir='indexed_reviews',rating_format='indexed-source-lines-v1',case_id='x')
            driver.ev.write(run/'review_repair_index.json',{original['payload_sha256']:[replacement]})
            driver.install_protocol(run)
            rating=dict(case_id='x',task_verdict='correct',support_verdict='fully_supported',rationale='A plan',reference_issue=None,confidence='high',evidence_span_ids=['A:0:0'],reference_span_ids=[])
            rec=dict(status='returned',reported_model='mock',payload=payload,answer=json.dumps(rating))
            path=run/'indexed_reviews'/(replacement['payload_sha256']+'.json');driver.ev.write(path,rec)
            before=path.read_bytes()
            parsed=driver.load_indexed_rating(run,original,packet)
            self.assertEqual(parsed['evidence_quotes'],[dict(source_id='0',quote='It is scheduled.')])
            self.assertEqual(path.read_bytes(),before)
            rating['evidence_span_ids']=[];rec['answer']=json.dumps(rating);driver.ev.write(path,rec)
            with self.assertRaises(ValueError):driver.load_indexed_rating(run,original,packet)

    def test_existing_worker_is_detected_for_same_run(self):
        p=Mock();p.pid=os.getpid()+100
        p.info=dict(pid=p.pid,name='python.exe',cmdline=['python.exe',r'D:\Assey\MiniRAG\experiments\full_lihua_acc_20261021\finish_full_acc.py','--run','full637_v2','--send'])
        with patch.object(driver.psutil,'process_iter',return_value=[p]):
            self.assertEqual(driver.active_workers('full637_v2'),[p.pid])
            self.assertEqual(driver.active_workers('other_run'),[])

    def test_guard_precedes_plan_mutations(self):
        with patch('sys.argv',['finish_indexed_acc.py','--send']),patch.object(driver,'active_workers',return_value=[123]),patch.object(driver,'prepare') as prepare,patch.object(driver.runner,'upgrade_run') as upgrade:
            with self.assertRaisesRegex(RuntimeError,'Existing worker'):
                driver.main()
            prepare.assert_not_called();upgrade.assert_not_called()

    def test_missing_integration_does_not_modify_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp)
            with patch.object(driver.ev,'INDEXED_WITNESSES_SUPPORTED',False,create=True):
                with self.assertRaisesRegex(RuntimeError,'decoder integration'):
                    driver.prepare(run)
            self.assertEqual(list(run.iterdir()),[])

if __name__=='__main__':unittest.main()
