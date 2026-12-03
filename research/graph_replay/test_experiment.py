"""Synthetic causal-comparison contract tests. No inference/provider imports."""
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import core
import events
import experiment
from cli import demo_inputs


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='test-experiment-', dir=Path(__file__).parent)
        self.patcher = patch.object(core, 'RUNS', Path(self.temp.name))
        self.patcher.start()
        chunks, self.responses = demo_inputs()
        self.chunks = chunks
        self.run = core.prepare('case', chunks, 'synthetic', 'fixture')
        asyncio.run(core.capture('case', self.responses))
        self.query_path = self.run / 'fixture_queries.json'
        core.write_json(self.query_path, [
            {'id':'0', 'question':'Did ALICE invite BOB for lunch?', 'answer':'Yes', 'type':'Multi', 'evidence':'20260101_10:00<and>20260201_10:00'},
            {'id':'1', 'question':'Was ALICE involved in a payment?', 'answer':'Yes', 'type':'Single', 'evidence':'20260301_10:00'},
            {'id':'2', 'question':'What is the missing fact?', 'answer':'Insufficient information', 'type':'Null', 'evidence':'N/A'}])
        experiment.freeze_queries('case', self.query_path)

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def event_responses(self):
        _, manifest, chunks = core.load_run('case')
        packs, _ = core.records(self.run, manifest, chunks)
        return {cid: {'events':[{'label':p['relations'][0]['keywords'],
                    'relation_record_ids':[p['relations'][0]['record_id']],
                    'identity_anchor':None,'event_time':None,
                    'evidence_span':chunks[cid]['content'].split('\n',1)[1]}]} for cid,p in packs.items()}

    def test_full_offline_comparison_and_no_gold_leakage(self):
        asyncio.run(events.capture_events('case', responses=self.event_responses()))
        asyncio.run(experiment.capture_candidates('case', lexical=True, top_k=2))
        metrics = asyncio.run(experiment.compare('case', final_chunks=2, context_budget=200))
        self.assertEqual(set(metrics), {'A','B','C'})
        settings = core.read_json(self.run/'comparison/settings.json')
        self.assertEqual(settings['candidate_settings']['mode'], 'offline_lexical_diagnostic')
        for q in core.read_json(self.run/'queries.json'):
            self.assertEqual(set(q), {'id','question'})
        for group in metrics:
            self.assertEqual(metrics[group]['retrieval_errors'], 0)
            self.assertEqual(metrics[group]['null_excluded_count'], 1)
            traces = [experiment.checked_json(p) for p in (self.run/f'comparison/{group}').glob('*.json') if p.name!='metrics.json']
            for trace in traces:
                self.assertLessEqual(trace['context_units'], 200)
                self.assertNotIn('gold', trace)
                self.assertTrue(set(trace['selected_chunk_ids']) <= set(self.chunks))
        # Resume produces identical metrics without model calls.
        again = asyncio.run(experiment.compare('case', final_chunks=2, context_budget=200))
        self.assertEqual(metrics, again)

    def test_event_requires_actual_span_and_known_relation(self):
        responses = self.event_responses()
        responses['chunk-demo-0']['events'][0]['evidence_span'] = 'invented unsupported event'
        with self.assertRaisesRegex(ValueError, 'verbatim evidence'):
            asyncio.run(events.capture_events('case', responses=responses))
        self.assertFalse((self.run/'events.lock').exists())

    def test_message_timestamp_is_not_automatically_event_time(self):
        asyncio.run(events.capture_events('case', responses=self.event_responses()))
        merged = events.load_events('case')
        self.assertEqual(len(merged),3)
        self.assertTrue(all(e['local_events'][0]['event_time'] is None for e in merged))
        self.assertTrue(all(len(e['source_ids'])==1 for e in merged))

    def test_strong_anchors_fuse_but_missing_time_keeps_local(self):
        base = {'identity_anchor':'Project Sun kickoff', 'event_time':'January 1, 2026',
                'participants':['ALICE','BOB'], 'local_event_id':'one', 'source_id':'c1',
                'relation_record_ids':['r1'], 'label':'kickoff'}
        other = dict(base,local_event_id='two',source_id='c2',relation_record_ids=['r2'])
        merged=events.fuse_events([base,other])
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]['source_ids'],['c1','c2'])
        self.assertEqual(len(events.fuse_events([base,other],cross_document=False)),2)
        other['event_time']=None
        self.assertEqual(len(events.fuse_events([base,other])),2)

    def test_c_refuses_missing_events(self):
        asyncio.run(experiment.capture_candidates('case', lexical=True, top_k=2))
        with self.assertRaisesRegex(ValueError,'Missing event'):
            asyncio.run(experiment.compare('case'))

    def test_budget_and_candidate_configuration_are_frozen(self):
        asyncio.run(events.capture_events('case', responses=self.event_responses()))
        asyncio.run(experiment.capture_candidates('case', lexical=True, top_k=2))
        with self.assertRaisesRegex(ValueError,'configuration changed'):
            asyncio.run(experiment.capture_candidates('case', lexical=True, top_k=3))
        asyncio.run(experiment.compare('case', context_budget=200))
        with self.assertRaisesRegex(ValueError,'settings changed'):
            asyncio.run(experiment.compare('case', context_budget=201))

    def test_local_event_ablation_uses_same_candidates_and_budgets(self):
        asyncio.run(events.capture_events('case',responses=self.event_responses()))
        asyncio.run(experiment.capture_candidates('case',lexical=True,top_k=2))
        reports=asyncio.run(experiment.compare('case',groups=['A','B','C','C_local']))
        self.assertEqual(reports['C']['settings'],reports['C_local']['settings'])
        self.assertEqual(reports['C_local']['retrieval_errors'],0)

    def test_candidate_resume_rejects_changed_implementation(self):
        asyncio.run(experiment.capture_candidates('case',lexical=True,top_k=2))
        with patch.object(experiment,'implementation_hashes',return_value={'changed':'yes'}):
            with self.assertRaisesRegex(ValueError,'configuration changed'):
                asyncio.run(experiment.capture_candidates('case',lexical=True,top_k=2))

    def test_vector_candidates_are_shared_and_cache_is_resumable(self):
        seen={'query':0,'embed':0}
        async def query(prompt):
            seen['query']+=1
            self.assertNotIn('Gold Answer',prompt)
            return '{"entities_from_query":["ALICE"],"answer_type_keywords":[]}'
        async def embed(texts):
            seen['embed']+=1
            return [[float(len(text)%7+1),1.0] for text in texts]
        def provider(path):
            return query if path=='fixture:query' else embed
        with patch.object(experiment,'callback',side_effect=provider):
            asyncio.run(experiment.capture_candidates('case','fixture:query','fixture:embed',embedding_label='fixture',top_k=2,threshold=-1))
            first=dict(seen)
            asyncio.run(experiment.capture_candidates('case','fixture:query','fixture:embed',embedding_label='fixture',top_k=2,threshold=-1))
            self.assertEqual(seen,first)
            self.assertEqual(seen['query'],3)
            with patch.dict(experiment.os.environ,{'MODEL_NAME':'changed-model'}):
                with self.assertRaisesRegex(ValueError,'configuration changed'):
                    asyncio.run(experiment.capture_candidates('case','fixture:query','fixture:embed',embedding_label='fixture',top_k=2,threshold=-1))

    def test_answers_receive_no_gold_and_preserve_newlines(self):
        asyncio.run(events.capture_events('case', responses=self.event_responses()))
        asyncio.run(experiment.capture_candidates('case', lexical=True, top_k=2))
        asyncio.run(experiment.compare('case'))
        seen=[]
        async def model(prompt,**kwargs):
            seen.append(prompt)
            return 'Answer\nwith citation'
        with patch.object(experiment,'callback',return_value=model):
            asyncio.run(experiment.answer('case','fixture:model','fixture'))
        self.assertEqual(len(seen),9)
        self.assertTrue(all('gold' not in p.lower() for p in seen))
        answer=next((self.run/'comparison/answers/A').glob('*.json'))
        self.assertEqual(experiment.checked_json(answer)['answer'],'Answer\nwith citation')
        exports=experiment.export_answers('case')
        self.assertEqual({v['rows'] for v in exports.values()},{3})
        async def judge(prompt,**kwargs):
            self.assertIn('correct refusal is 1',kwargs['system_prompt'])
            return '{"score":1,"reason":"fixture match","possible_label_issue":false}'
        with patch.object(experiment,'callback',return_value=judge):
            asyncio.run(experiment.judge_answers('case','fixture:judge','fixture-judge'))
        result=experiment.summarize_answers('case',{g:self.run/f'comparison/answers/{g}.semantic.jsonl' for g in ['A','B','C']})
        self.assertEqual(result['B_vs_C']['correct_rate_delta'],0)
        self.assertEqual(result['groups']['C']['by_type']['Null']['correct_rate'],1)
        path=self.run/'comparison/answers/C.semantic.jsonl'
        rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        rows[0]['judge_settings_sha256']='different-rubric'
        path.write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'rubric/settings identity'):
            experiment.summarize_answers('case',{g:self.run/f'comparison/answers/{g}.semantic.jsonl' for g in ['A','B','C']})

    def test_event_time_cannot_come_only_from_header(self):
        responses=self.event_responses()
        row=responses['chunk-demo-0']['events'][0]
        row['evidence_span']=self.chunks['chunk-demo-0']['content']
        row['event_time']='20260101_10:00'
        with self.assertRaisesRegex(ValueError,'header alone'):
            asyncio.run(events.capture_events('case',responses=responses))


if __name__=='__main__':
    unittest.main()
