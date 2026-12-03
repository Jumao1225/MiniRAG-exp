"""Offline contract tests; fixtures live only in temporary isolated run roots."""
import asyncio
import copy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import core
from cli import demo_inputs


class ReplayTests(unittest.TestCase):
    def setUp(self):
        # A temporary directory under the tool satisfies the same output boundary.
        self.temp = tempfile.TemporaryDirectory(prefix='test-runs-', dir=Path(__file__).parent)
        self.patcher = patch.object(core, 'RUNS', Path(self.temp.name))
        self.patcher.start()
        self.chunks, self.responses = demo_inputs()
        self.run = core.prepare('case', self.chunks, 'fixture', 'offline-fixture')

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def capture(self, **kwargs):
        return asyncio.run(core.capture('case', self.responses, **kwargs))

    def test_resume_and_replay_preserve_records_and_direction(self):
        self.assertFalse(self.capture(limit=1)['complete'])
        with self.assertRaisesRegex(ValueError, 'no extraction'):
            asyncio.run(core.replay('case', 'baseline'))
        self.assertEqual(self.capture()['new_chunks'], 2)
        before = {p.name: p.read_bytes() for p in (self.run / 'extractions').iterdir()}
        self.assertEqual(self.capture()['new_chunks'], 0)
        self.assertEqual(before, {p.name: p.read_bytes() for p in (self.run / 'extractions').iterdir()})
        outputs = {v: asyncio.run(core.replay('case', v)) for v in ['baseline', 'paired', 'assertion']}
        self.assertEqual(len({v['tape_sha256'] for v in outputs.values()}), 1)
        self.assertEqual(outputs['baseline']['edges'], 1)
        self.assertEqual(outputs['assertion']['edges'], 3)
        paired = core.read_json(self.run / 'replays/paired/graph.json')
        for row in paired['nodes'].values():
            self.assertEqual(row['description'].split('<SEP>'), [r['description'] for r in row['records']])
            self.assertEqual(row['source_id'].split('<SEP>'), [r['source_id'] for r in row['records']])
        assertions = core.read_json(self.run / 'replays/assertion/graph.json')['edges']
        self.assertTrue(any(r['src_id'] == '"BOB"' and r['tgt_id'] == '"ALICE"' for r in assertions))
        self.assertEqual({r['observations']['chat_timestamps'][0] for r in assertions},
                         {'20260101_10:00', '20260201_10:00', '20260301_10:00'})
        for variant in outputs:
            ET.parse(self.run / f'replays/{variant}/graph_chunk_entity_relation.graphml')
            for name, expected in outputs[variant]['artifacts_sha256'].items():
                self.assertEqual(core.digest((self.run / f'replays/{variant}' / name).read_bytes()), expected)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            asyncio.run(core.replay('case', 'baseline'))

    def test_failed_capture_resumes_without_duplicate_records(self):
        broken = copy.deepcopy(self.responses)
        broken['chunk-demo-1'] = []
        with self.assertRaisesRegex(ValueError, 'Missing offline response'):
            asyncio.run(core.capture('case', broken))
        self.assertEqual(core.status('case')['captured'], 1)
        self.assertFalse((self.run / 'capture.lock').exists())
        self.assertEqual(self.capture()['new_chunks'], 2)
        self.assertEqual(core.status('case')['captured'], 3)

    def test_real_provider_timeout_keeps_no_partial_pack_or_lock(self):
        async def slow_provider(prompt,**kwargs):
            await asyncio.sleep(0.1)
            return '<|COMPLETE|>'
        with patch.object(core.importlib,'import_module',return_value=SimpleNamespace(complete=slow_provider)):
            with self.assertRaises(TimeoutError):
                asyncio.run(core.capture('case',provider_path='fixture:complete',call_timeout=0.001))
        self.assertFalse((self.run/'capture.lock').exists())
        self.assertEqual(core.status('case')['captured'],0)

    def test_freeze_tampering_is_rejected(self):
        path = self.run / 'chunks.json'
        chunks = core.read_json(path)
        chunks['chunk-demo-0']['content'] += ' changed'
        core.write_json(path, chunks)
        with self.assertRaisesRegex(ValueError, 'chunks changed'):
            core.status('case')

    def test_extraction_tampering_is_rejected(self):
        self.capture()
        path = self.run / 'extractions/chunk-demo-0.json'
        pack = core.read_json(path)
        pack['relations'][0]['source_id'] = 'chunk-demo-2'
        core.write_json(path, pack)
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            asyncio.run(core.replay('case', 'paired'))

    def test_baseline_replay_matches_frozen_extractor_direct_execution(self):
        self.capture()
        run, manifest, chunks = core.load_run('case')
        packs, _ = core.records(run, manifest, chunks)
        async def direct():
            env = core.load_runtime(run / 'source')
            graph = core.MemoryGraph()
            for batch in manifest['document_batches']:
                cid = batch['chunk_ids'][0]
                calls = iter(self.responses[cid])
                async def model(prompt, **kwargs):
                    return next(calls)
                await env['extract_entities']({cid: chunks[cid]}, graph, None, None, None,
                    {'llm_model_func': model, 'entity_extract_max_gleaning': 1})
            replayed, _ = await core.baseline_graph(packs, manifest, env)
            self.assertEqual(graph.nodes, replayed.nodes)
            self.assertEqual(graph.edges, replayed.edges)
        asyncio.run(direct())

    def test_paths_and_existing_runs_are_protected(self):
        for bad in ['../baseline', 'LiHua-World-bge-m3/child', 'C:\\baseline', '..']:
            with self.assertRaises(ValueError):
                core.run_path(bad)
        with self.assertRaises(FileExistsError):
            core.prepare('case', self.chunks, 'fixture', 'fixture')
        self.assertEqual(core.observations('published_at: 2023-10-01\nsource: Example')['event_time'], None)

    def test_two_independent_runs_have_identical_replay_artifacts(self):
        core.prepare('case2', self.chunks, 'fixture', 'offline-fixture')
        self.capture()
        asyncio.run(core.capture('case2', self.responses))
        for variant in ['baseline', 'paired', 'assertion']:
            first = asyncio.run(core.replay('case', variant))
            second = asyncio.run(core.replay('case2', variant))
            self.assertEqual(first['tape_sha256'], second['tape_sha256'])
            self.assertEqual(first['artifacts_sha256'], second['artifacts_sha256'])

    def test_paired_preserves_baseline_type_and_implicit_nodes(self):
        chunks = copy.deepcopy(self.chunks)
        responses = copy.deepcopy(self.responses)
        responses['chunk-demo-0'][0] = responses['chunk-demo-0'][0].replace('"BOB"<|>"PERSON"', '"BOB"<|>"LOCATION"')
        responses['chunk-demo-1'][0] = responses['chunk-demo-1'][0].replace('"ALICE"<|>"PERSON"', '"ALICE"<|>"ORGANIZATION"')
        responses['chunk-demo-2'][0] += '##("relationship"<|>"BOB"<|>"UNEXTRACTED"<|>"Bob knows an unextracted entity."<|>"knows"<|>1)'
        core.prepare('types', chunks, 'fixture', 'offline-fixture')
        asyncio.run(core.capture('types', responses))
        a = asyncio.run(core.replay('types', 'baseline'))
        b = asyncio.run(core.replay('types', 'paired'))
        out = core.run_path('types')
        ga = core.read_json(out / 'replays/baseline/graph.json')
        gb = core.read_json(out / 'replays/paired/graph.json')
        self.assertEqual(set(ga['nodes']), set(gb['nodes']))
        for key in ga['nodes']:
            self.assertEqual(ga['nodes'][key]['entity_type'], gb['nodes'][key]['entity_type'])
        va = core.read_json(out / 'replays/baseline/vector_payloads.json')
        vb = core.read_json(out / 'replays/paired/vector_payloads.json')
        self.assertEqual(set(va['entities']), set(vb['entities']))
        self.assertEqual(a['relation_records'], b['relation_records'])

    def test_empty_extraction_is_recorded_not_silently_skipped(self):
        responses = {cid: ['<|COMPLETE|>', '<|COMPLETE|>'] for cid in self.chunks}
        asyncio.run(core.capture('case', responses))
        self.assertEqual(core.status('case')['empty_extractions'], 3)
        report = asyncio.run(core.replay('case', 'baseline'))
        self.assertEqual(report['nodes'], 0)
        self.assertEqual(report['edges'], 0)


if __name__ == '__main__':
    unittest.main()
