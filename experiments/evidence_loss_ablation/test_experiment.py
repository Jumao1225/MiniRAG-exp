"""Synthetic checks only: no real retrieval batch, embeddings or API calls."""
import asyncio
import csv
import io
from contextlib import redirect_stdout
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
import unittest
import tempfile
import sys
from unittest.mock import patch

import networkx as nx
import experiment as e


class EvidenceFixTests(unittest.TestCase):
    def test_earlier_weighted_evidence_is_recovered(self):
        graph=nx.Graph()
        graph.add_node('ROOT',source_id='root_chunk',description='root',entity_type='PERSON')
        graph.add_node('GOLD',source_id='gold_chunk',description='gold',entity_type='OBJECT')
        graph.add_node('NOISE',source_id='noise_chunk',description='noise',entity_type='OBJECT')
        paths={'ROOT':{'Score':.9,'Path':OrderedDict([
            (('ROOT','GOLD'),[1,0]),(('ROOT','NOISE'),[0,0])])}}
        original=e.environment('A')['path2chunk']
        fixed=e.environment('B')['path2chunk']
        a=asyncio.run(original(e.copy.deepcopy(paths),e.native.Graph(graph),{},'query',max_chunks=2))
        b=asyncio.run(fixed(e.copy.deepcopy(paths),e.native.Graph(graph),{},'query',max_chunks=2))
        self.assertEqual(a['ROOT']['Path'],['root_chunk','noise_chunk'])
        self.assertEqual(b['ROOT']['Path'],['root_chunk','gold_chunk'])

    def test_no_path_fallback_is_unchanged(self):
        graph=nx.Graph()
        graph.add_node('ROOT',source_id='first<SEP>second',description='root',entity_type='PERSON')
        paths={'ROOT':{'Score':.9,'Path':{}}}
        values=[]
        for arm in ['A','B']:
            values.append(asyncio.run(e.environment(arm)['path2chunk'](
                e.copy.deepcopy(paths),e.native.Graph(graph),{},'query',max_chunks=2)))
        self.assertEqual(values[0],values[1])

    def test_type_fix_changes_formatting_not_semantic_type(self):
        graph=nx.Graph()
        graph.add_node('ALICE',entity_type='"PERSON"',source_id='c',description='alice')
        graph.add_node('BROKEN',entity_type='"EVENT"<|.broken',source_id='d',description='broken')
        original=asyncio.run(e.native.Graph(graph).get_node_from_types(['person']))
        fixed=asyncio.run(e.NormalizedGraph(graph).get_node_from_types([' "person" ']))
        self.assertEqual(original,[])
        self.assertEqual([r['entity_name'] for r in fixed],['ALICE'])
        self.assertEqual(asyncio.run(e.NormalizedGraph(graph).get_node_from_types(['event'])),[])

    def test_network_requires_explicit_send(self):
        with patch('urllib.request.urlopen',side_effect=AssertionError('Network must not run')) as network:
            with self.assertRaisesRegex(ValueError,'No requests sent'):
                e.generate(SimpleNamespace(send=False))
            network.assert_not_called()

    def test_payload_contains_only_question_and_actual_context(self):
        payload=e.answer_payload('QUESTION_MARKER','CONTEXT_MARKER','MODEL_MARKER',0,4096)
        self.assertEqual(payload['messages'][1]['content'],'QUESTION_MARKER')
        self.assertIn('CONTEXT_MARKER',payload['messages'][0]['content'])
        self.assertNotIn('gold_answer',payload)
        self.assertNotIn('evidence',payload)

    def test_offline_summary_plan_and_manual_answer_transitions(self):
        # Synthetic files only; this does not execute the real LiHua experiment.
        sys.path.insert(0,str(e.ROOT/'reproduce'))
        import evaluate_results
        with tempfile.TemporaryDirectory(prefix='evidence_ablation_test_') as folder, redirect_stdout(io.StringIO()):
            root=Path(folder);run=root/'run';run.mkdir()
            query={'1':{'question':'SYNTHETIC_QUESTION','answer':'ORACLE_SECRET',
                         'evidence':'20260101_10:00<and>20260102_10:00','type':'Multi'}}
            chunks={'c1':{'full_doc_id':'d1','content':'Time: 20260101_10:00\nfirst'},
                    'c2':{'full_doc_id':'d2','content':'Time: 20260102_10:00\nsecond'}}
            e.write(root/'dataset/LiHua-World/qa/query_set.json',query)
            e.write(root/'LiHua-World-bge-m3/kv_store_text_chunks.json',chunks)
            manifest={'queries':[{'id':'1','question':'SYNTHETIC_QUESTION'}],'input_hashes':{}}
            e.write(run/'manifest.json',manifest)
            for arm in e.ARMS:
                e.write_trace(run/'traces'/arm/'1.json.gz',{
                    'manifest_hash':e.value_hash(manifest),'id':'1','question':'SYNTHETIC_QUESTION',
                    'selected_chunk_ids':['c1','c2'] if arm in ['B','D'] else ['c1'],
                    'anchor_chunks':{'E':{'Path':['c1','c2']}},'final_context':arm+'_ACTUAL_CONTEXT',
                    'type_match_count':int(arm in ['C','D']),'trace_origin':'synthetic test'})
            with patch.object(e,'ROOT',root),patch.object(e,'tokens',side_effect=lambda text:len(text or '')):
                e.summarize(run)
                summary=e.read(run/'summary.json')
                scores={r['arm']:r['recall'] for r in summary['arms']}
                self.assertEqual(scores,{'A':.5,'B':1,'C':.5,'D':1})
                with patch.object(e,'run_dir',return_value=run),patch.object(e,'input_hashes',return_value={}),\
                     patch.object(e,'provider_config',return_value=({'MODEL_API_KEY':'SECRET_KEY'},'https://example.invalid/v1','synthetic-model')),\
                     patch.object(e,'prompts',return_value={'rag_response':'DATA={context_data}; FORMAT={response_type}','fail_response':'unknown'}):
                    e.plan_answers(SimpleNamespace(run='test',scope='pilot',max_queries=12,temperature=0,max_output_tokens=100))
                plan=e.read(run/'plans/pilot.json')
                self.assertEqual(plan['planned_api_calls'],2)
                self.assertNotIn('ORACLE_SECRET',str(plan))
                self.assertNotIn('SECRET_KEY',str(plan))
                e.write(run/'answers/pilot/1_A.json',{'answer':'first answer','response_truncated':False})
                e.score_answers(run,'pilot')
                self.assertFalse((run/'answer_review_pilot.csv').exists())
                e.write(run/'answers/pilot/1_D.json',{'answer':'second answer','response_truncated':False})
                e.score_answers(run,'pilot')
                self.assertIsNone(e.read(run/'answer_summary_pilot.json')['human_transitions'])
                with (run/'answer_review_pilot.csv').open(encoding='utf-8-sig',newline='') as stream:
                    review=list(csv.DictReader(stream))
                review[0]['A_correct']='incorrect';review[0]['D_correct']='correct'
                e.write_csv(run/'answer_review_pilot.csv',review)
                e.score_answers(run,'pilot')
                self.assertEqual(e.read(run/'answer_summary_pilot.json')['human_transitions'],{'incorrect -> correct':1})


if __name__=='__main__':
    unittest.main()
