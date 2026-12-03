import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import original_baseline as baseline
import evaluation as ev
import verify_full637_acc as validator


class OriginalBaselineTests(unittest.TestCase):
    def packet(self,case='case'):
        return dict(case_id=case,question='Question?',answer='Frozen answer',reference_answer='Gold answer',evaluation_type='Single',
            actual_sources=[dict(id='0',content='2026-01-01\nSpeaker: actual evidence.')],
            reference_documents=[dict(id='R1',content='2026-02-01\nSpeaker: reference evidence.')],actual_graph_context='')

    def test_validation_schema_separates_evidence_and_preserves_frozen_case(self):
        packet=self.packet();before=copy.deepcopy(packet)
        payload=baseline.validation_payload(packet,dict(instructions='Judge correctness.',evidence='Require actual evidence.'),'A',1,'Unknown witness ID')
        data=json.loads(payload['messages'][1]['content']);rules=data['strict_format_recovery'];schema=rules['required_output_schema']
        self.assertEqual(packet,before)
        self.assertEqual(data['case'],packet)
        self.assertEqual(payload['model'],baseline.runner.MODEL)
        self.assertEqual(payload['temperature'],0)
        self.assertIn('rationale',schema['required'])
        self.assertEqual(schema['properties']['case_id']['const'],packet['case_id'])
        self.assertTrue(all(key.startswith('A:') for key in rules['allowed_actual_evidence_ids']))
        self.assertTrue(all(key.startswith('R:') for key in rules['allowed_reference_ids']))
        self.assertNotIn('R:R1:8',schema['properties']['reference_span_ids']['items']['enum'])
        bad=dict(case_id='case',task_verdict='correct',support_verdict='fully_supported',rationale='Reason',reference_issue='',confidence='high',
            evidence_span_ids=['R:R1:0'],reference_span_ids=['R:R1:0'])
        with self.assertRaisesRegex(ValueError,'cross-namespace'):
            baseline.indexed_recovery.iw.decode(dict(answer=json.dumps(bad)),dict(case_id='case'),packet)

    def test_validation_recovery_never_resamples_valid_ratings_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);jobs=[dict(case_id='valid',reviewer='A',payload_sha256='valid'),dict(case_id='invalid',reviewer='B',payload_sha256='invalid')]
            ev.write(run/'review_plan.json',dict(jobs=jobs));ev.write(run/'adjudication_plan.json',dict(jobs=[]))
            ev.write(run/'review_repair_index.json',{});ev.write(run/'protocol.json',{})
            for job in jobs:ev.write(run/'masked_review/cases'/(job['case_id']+'.json'),self.packet(job['case_id']))
            def rating(_run,job,_packet):
                if job['case_id']=='valid':return {'task_verdict':'incorrect','support_verdict':'unsupported'}
                raise ValueError('Missing indexed review field')
            with patch.object(ev,'load_rating',side_effect=rating),patch('builtins.print'):
                for round_no in [1,2]:
                    pending=baseline.prepare_validation_recovery(run)
                    self.assertEqual(len(pending),1)
                    self.assertEqual(pending[0]['validation_recovery_round'],round_no)
                    self.assertEqual(pending[0]['case_id'],'invalid')
                    ev.write(run/pending[0]['response_subdir']/(pending[0]['payload_sha256']+'.json'),{})
                self.assertEqual(baseline.prepare_validation_recovery(run),[])
            index=ev.read(run/'review_repair_index.json')
            self.assertNotIn('valid',index)
            self.assertEqual(len(index['invalid']),2)
            self.assertEqual(ev.read(run/'validation_repair_plan.json')['exhausted_original_payloads'],['invalid'])

    def test_validation_controller_does_not_swallow_authentication_failures(self):
        with patch.object(baseline.indexed_recovery,'prepare',return_value=(False,[{'job':1}])),patch.object(baseline.runner,'dispatch',side_effect=RuntimeError('HTTP403')) as dispatch:
            with self.assertRaisesRegex(RuntimeError,'HTTP403'):baseline.finish_validation_recovery(Path('mock'))
            self.assertEqual(dispatch.call_count,1)

    def test_context_only_replacement_and_no_new_algorithm(self):
        job=dict(method='Hybrid',payload=dict(model='mock',temperature=0,max_tokens=4096,messages=[dict(role='system',content='instruction\nHYBRID_CONTEXT\nend'),dict(role='user',content='Question?')]))
        record=dict(methods={'Hybrid':dict(context='HYBRID_CONTEXT'),'Original':dict(context='ORIGINAL_CONTEXT')})
        before=copy.deepcopy(job);payload=baseline.original_payload(job,record)
        self.assertEqual(payload['messages'][0]['content'],'instruction\nORIGINAL_CONTEXT\nend')
        self.assertEqual(payload['messages'][1],job['payload']['messages'][1])
        self.assertEqual({k:v for k,v in payload.items() if k!='messages'},{k:v for k,v in job['payload'].items() if k!='messages'})
        self.assertEqual(job,before)
        job['payload']['messages'][0]['content']='HYBRID_CONTEXT HYBRID_CONTEXT'
        with self.assertRaises(ValueError):baseline.original_payload(job,record)

    def test_single_method_requires_exact_full_scope(self):
        queries=[dict(id=str(i)) for i in range(637)];jobs=[dict(query_id=q['id'],method='Original') for q in queries]
        self.assertEqual(len(validator.check_scope(queries,jobs,('Original',))),637)
        for invalid in [jobs[:-1],jobs[:-1]+[jobs[0]],jobs+[jobs[0]]]:
            with self.assertRaises(ValueError):validator.check_scope(queries,invalid,('Original',))

    def test_report_does_not_publish_subset_accuracy(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);ev.write(run/'queries.json',[dict(id=str(i)) for i in range(637)])
            result=dict(rows=[dict(query_id=str(i),method='Original',generation_returned=True,rating={'valid':True}) for i in range(636)],status='INCOMPLETE',groups={'all':{'Original':dict(resolved=636)}})
            self.assertFalse(baseline.report(run,result))
            self.assertIsNone(ev.read(run/'full637_acc.json')['final_scores'])

    def test_comparison_preserves_existing_two_arm_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);parent=root/'parent';run=root/'original'
            stats=dict(expected=637,resolved=637,counts=dict(correct=500,fully_supported=490,joint=480))
            prior=dict(status='COMPLETE_PROVISIONAL',groups={'all':{'TinyBERT':stats,'Hybrid':stats}})
            ev.write(parent/'full637_acc.json',prior);ev.write(run/'full637_acc.json',dict(status='COMPLETE_PROVISIONAL',groups={'all':{'Original':stats}}))
            original_bytes=(parent/'full637_acc.json').read_bytes()
            with patch.object(baseline,'PARENT',parent),patch.object(baseline,'protocol',return_value=dict(temporal_disclosure='Supplementary later batch')),patch('builtins.print'):
                baseline.comparison(run)
            self.assertEqual((parent/'full637_acc.json').read_bytes(),original_bytes)
            self.assertEqual(set(ev.read(run/'three_methods_acc.json')['groups']['all']),{'Original','TinyBERT','Hybrid'})

    def test_transport_recovery_does_not_swallow_global_errors(self):
        with patch.object(baseline.runner,'dispatch',side_effect=[baseline.runner.StageIncompleteError('one missing'),None]) as dispatch,patch('builtins.print'):
            baseline.dispatch_complete(Path('mock'),'generation_plan.json')
            self.assertEqual(dispatch.call_count,2)
        with patch.object(baseline.runner,'dispatch',side_effect=RuntimeError('Persistent HTTP429')) as dispatch:
            with self.assertRaisesRegex(RuntimeError,'Persistent HTTP429'):baseline.dispatch_complete(Path('mock'),'generation_plan.json')
            self.assertEqual(dispatch.call_count,1)

    def test_existing_baseline_worker_is_detected(self):
        p=Mock();p.pid=os.getpid()+1;p.info=dict(name='python.exe',cmdline=['python.exe',r'D:\Assey\MiniRAG\experiments\full_lihua_acc_20261021\original_baseline.py','--run',baseline.DEFAULT_RUN,'--send'])
        with patch.object(baseline.psutil,'process_iter',return_value=[p]):
            self.assertEqual(baseline.active_workers(baseline.DEFAULT_RUN),[p.pid])
            self.assertEqual(baseline.active_workers('another_run'),[])

if __name__=='__main__':unittest.main()
