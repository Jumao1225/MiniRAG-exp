"""Offline contract tests; synthetic fixtures, no model imports or requests."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('full_evaluation', Path(__file__).with_name('evaluation.py'))
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


class EvaluationTests(unittest.TestCase):
    def test_singleton_rating_and_invalid_shapes(self):
        packet={'case_id':'x','evaluation_type':'Null','actual_sources':[],'reference_documents':[]}
        rating={'case_id':'x','task_verdict':'correct','support_verdict':'faithful_abstention',
                'rationale':'insufficient evidence','source_ids':[],'reference_issue':None,
                'confidence':'high','evidence_quotes':[],'reference_quotes':[]}
        self.assertEqual(ev.parse_rating({'answer':json.dumps([rating])},packet),rating)
        for invalid in [[],[rating,rating],[1],None,'text',42]:
            with self.assertRaises(ValueError):
                ev.parse_rating({'answer':json.dumps(invalid)},packet)
        bad=copy.deepcopy(rating);bad['reference_quotes']=['not an object']
        with self.assertRaises(ValueError):
            ev.parse_rating({'answer':json.dumps(bad)},packet)

    def test_missing_token_cache_does_not_try_download(self):
        previous_root = ev.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            ev.ROOT = Path(tmp)
            try:
                self.assertIsNone(ev.token_estimate({'messages':[{'content':'hello'}]}))
            finally:
                ev.ROOT = previous_root

    def test_null_correct_abstention_is_distinct_from_supported(self):
        packet = {'case_id':'nullcase', 'evaluation_type':'Null',
                  'actual_sources':[], 'actual_graph_context':'', 'reference_documents':[]}
        rating = {'case_id':'nullcase', 'task_verdict':'correct',
                  'support_verdict':'faithful_abstention', 'rationale':'The required event is not established.',
                  'source_ids':[], 'reference_issue':None, 'confidence':'high',
                  'evidence_quotes':[], 'reference_quotes':[]}
        parsed = ev.parse_rating({'answer':json.dumps(rating)}, packet)
        self.assertEqual(parsed['task_verdict'], 'correct')
        self.assertNotEqual(parsed['support_verdict'], 'fully_supported')
        packet['evaluation_type'] = 'Single'
        with self.assertRaises(ValueError):
            ev.parse_rating({'answer':json.dumps(rating)}, packet)
        payload = ev.review_payload(packet, {'instructions':'strict', 'evidence':'quote'}, 'mock','A')
        self.assertIn('PROSPECTIVELY FIXED NULL OVERRIDE', payload['messages'][0]['content'])

    def test_source_csv_multiline_and_unknown_witness(self):
        ctx = '-----Entities-----\nE\n-----Sources-----\n```csv\nid,content\n0,"first\nsecond"\n```\n'
        graph, sources = ev.sources_from_context(ctx)
        self.assertEqual(sources, [{'id': '0', 'content': 'first\nsecond'}])
        packet = {'case_id': 'x', 'actual_sources': sources, 'reference_documents': []}
        rating = {'case_id':'x', 'task_verdict':'correct', 'support_verdict':'fully_supported',
                  'rationale':'source', 'source_ids':['0'], 'reference_issue':None, 'confidence':'high',
                  'evidence_quotes':[{'source_id':'0','quote':'first\nsecond'}], 'reference_quotes':[]}
        self.assertEqual(ev.parse_rating({'answer':json.dumps(rating)}, packet), rating)
        rating['evidence_quotes'][0]['quote'] = 'invented witness'
        with self.assertRaises(ValueError):
            ev.parse_rating({'answer':json.dumps(rating)}, packet)

    def test_hash_receipt_model_and_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'r.json'
            payload = {'model':'expected', 'messages':[]}
            job = {'payload':payload, 'payload_sha256':ev.digest(payload)}
            rec = {'status':'returned', 'payload':payload, 'reported_model':'wrong', 'answer':'a'}
            ev.write(path, rec)
            with self.assertRaises(ValueError):
                ev.valid_receipt(path, job)
            rec.update(reported_model='expected', finish_reason='length')
            ev.write(path, rec)
            self.assertIsNone(ev.valid_receipt(path, job))

    def test_disagreement_does_not_silently_become_accuracy(self):
        previous_root, previous_tokens = ev.ROOT, ev.token_estimate
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ev.ROOT, ev.token_estimate = root, lambda p: 20
            try:
                ev.write(root/'dataset/LiHua-World/qa/query_set.json', {'0':{'question':'Before?', 'answer':'Yes', 'type':'Multi'}})
                ev.write(root/'experiments/motivation_audit/support_mapping.json', {'0':{'doc_ids':['d']}})
                ev.write(root/'LiHua-World-bge-m3/kv_store_full_docs.json', {'d':{'content':'event occurs'}})
                ev.write(root/'experiments/qa_blind_review_20261018/rubric.json', {'instructions':'strict', 'evidence':'quote'})
                run = root/'run'
                ev.write(run/'queries.json', [{'id':'0','question':'Before?','type':'Multi'}])
                ctx = '-----Entities-----\nE\n-----Sources-----\n```csv\nid,content\n0,event occurs\n```\n'
                ev.write(run/'contexts/0.json', {'methods':{'TinyBERT':{'context':ctx}}})
                payload = {'model':'mock', 'messages':[{'role':'system','content':ctx},{'role':'user','content':'Before?'}]}
                job = {'query_id':'0','method':'TinyBERT','payload':payload,'payload_sha256':ev.digest(payload),'context_path':str(run/'contexts/0.json')}
                ev.write(run/'generation_plan.json', {'model':'mock','jobs':[job]})
                ev.write(run/'responses'/f'{ev.digest(payload)}.json', {'payload':payload,'status':'returned','answer':'Yes','reported_model':'mock'})
                plan = ev.prepare_review(run)
                self.assertEqual(len(plan['jobs']), 2)
                # Re-preparation is stable, including anonymous packets.
                self.assertEqual(plan, ev.prepare_review(run))
                for j in plan['jobs']:
                    text = j['payload']['messages'][1]['content']
                    self.assertNotIn('TinyBERT', text)
                    packet = json.loads(text)['case']
                    rating = {'case_id':packet['case_id'], 'task_verdict':'correct' if j['reviewer']=='A' else 'incorrect',
                              'support_verdict':'fully_supported','source_ids':['0'],'reference_issue':None,
                              'rationale':'check','confidence':'high','evidence_quotes':[{'source_id':'0','quote':'event occurs'}], 'reference_quotes':[]}
                    ev.write(run/'reviews'/f"{j['payload_sha256']}.json", {'status':'returned','payload':j['payload'],'reported_model':'mock','answer':json.dumps(rating)})
                out = ev.summarize(run)
                self.assertEqual(out['groups']['all']['TinyBERT']['resolved'], 0)
                self.assertIsNone(out['groups']['all']['TinyBERT']['resolved_only']['task_accuracy'])
                self.assertEqual(out['disagreement_unique'], 1)
                adj = ev.read(run/'adjudication_plan.json')['jobs'][0]
                original_hash=adj['payload_sha256']
                ev.write(run/'adjudication_token_overrides.json',{original_hash:4096})
                ev.summarize(run)
                adj=ev.read(run/'adjudication_plan.json')['jobs'][0]
                self.assertEqual(adj['payload']['max_tokens'],4096)
                self.assertNotEqual(adj['payload_sha256'],original_hash)
                rating['task_verdict'] = 'correct'
                ev.write(run/'reviews'/f"{adj['payload_sha256']}.json", {'status':'returned','payload':adj['payload'],'reported_model':'mock','answer':json.dumps(rating)})
                out = ev.summarize(run)
                self.assertEqual(out['groups']['all']['TinyBERT']['resolved_only']['task_accuracy'], 1)
                self.assertEqual(out['rows'][0]['rating']['resolution'], 'third_request_adjudication')
            finally:
                ev.ROOT, ev.token_estimate = previous_root, previous_tokens


if __name__ == '__main__':
    unittest.main()
