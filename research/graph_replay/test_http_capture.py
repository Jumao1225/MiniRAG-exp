"""No-network checks of finite retries, payload identity, and full-run resume."""
import asyncio
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import core
import http_capture as batch
from runtime import load_runtime

REPLY = '("entity"<|>"ALICE"<|>"PERSON"<|>"Alice.")##("entity"<|>"BAKERY"<|>"ORGANIZATION"<|>"Bakery.")##("relationship"<|>"ALICE"<|>"BAKERY"<|>"Alice works at bakery."<|>"employment"<|>1)<|COMPLETE|>'


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='test-http-', dir=Path(__file__).parent)
        self.stack = ExitStack()
        self.stack.enter_context(patch.object(core, 'RUNS', Path(self.temp.name)))
        self.chunks = {f'chunk-test-{i}': {'content': f'Time: 20260408_08:0{i}\nAlice: bakery {i}.',
                       'full_doc_id': f'doc-{i}', 'chunk_order_index': 0} for i in range(3)}
        self.run = core.prepare('case', self.chunks, 'fixture', batch.APPROVED_MODEL)
        self.manifest = core.read_json(self.run/'manifest.json')
        async def provider(*args):
            return REPLY if args[1] == 0 else '<|COMPLETE|>'
        pack = asyncio.run(core.extract_chunk(load_runtime(self.run/'source'), 'chunk-test-0',
                                             self.chunks['chunk-test-0'], self.manifest, provider))
        core.write_json(self.run/'extractions/chunk-test-0.json', pack)
        for key, value in [('APPROVED_RUN', 'case'), ('APPROVED_MANIFEST', self.manifest['manifest_sha256']),
                           ('APPROVED_CHUNK_COUNT', 3), ('APPROVED_REMAINING', 2)]:
            self.stack.enter_context(patch.object(batch, key, value))
        self.stack.enter_context(patch.object(batch, 'settings', return_value={'MODEL_API_KEY': 'fixture-secret'}))
        self.stack.enter_context(patch.object(batch.Transport, 'throttle', new_callable=AsyncMock))

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def test_skips_pilot_and_full_resume_needs_no_http(self):
        calls = []
        def post(transport, payload):
            calls.append(payload)
            return {'content': REPLY if len(payload['messages']) == 1 else '<|COMPLETE|>',
                    'finish_reason': 'stop', 'usage': {'total_tokens': 10}}
        with patch.object(batch.Transport, 'post', post):
            result = asyncio.run(batch.capture_all('case', build_replays=True))
            self.assertEqual(result['state'], 'complete')
            self.assertEqual(len(calls), 4)
            self.assertEqual(result['batch_usage']['total_tokens'], 40)
            reports = core.read_json(self.run/'http_capture/replay_summary.json')
            self.assertEqual(len({v['tape_sha256'] for v in reports.values()}), 1)
            self.assertTrue(all(v['complete'] for v in reports.values()))
            again = asyncio.run(batch.capture_all('case', build_replays=False))
            self.assertEqual(again['new_http_attempts'], 0)
            self.assertEqual(len(calls), 4)
        self.assertFalse((self.run/'capture.lock').exists())
        self.assertNotIn('fixture-secret', (self.run/'http_capture/settings.json').read_text())
        for cid in ['chunk-test-1', 'chunk-test-2']:
            pack = core.read_json(self.run/'extractions'/f'{cid}.json')
            core.validate_pack(pack, cid, self.chunks[cid], self.manifest)
            ledger = core.read_json(self.run/'http_capture/requests'/f'{cid}.json')
            self.assertEqual([r['turn'] for r in ledger['requests']], [0, 1])
            lineage = core.read_json(self.run/'imports'/f'{cid}.json')
            self.assertEqual(lineage['request_ledger_sha256'], core.digest(core.canonical(ledger)))

    def test_failed_supplement_reuses_initial_reply_and_retry_is_bounded(self):
        target = self.run/'transport-test'
        calls = []
        def post(transport, payload):
            calls.append(payload)
            if len(payload['messages']) > 1:
                raise batch.RequestFailure('TimeoutError', retryable=True)
            return {'content': REPLY, 'finish_reason': 'stop', 'usage': None}
        async def exercise():
            transport = batch.Transport(target, 'fixture-secret', 180, 6, 1)
            prompts = load_runtime(self.run/'source')['PROMPTS']
            initial = batch.messages_for(prompts, 'example', [])
            supplement = batch.messages_for(prompts, 'example', [REPLY])
            self.assertEqual(await transport.complete('chunk-test-1', 0, initial), REPLY)
            with self.assertRaises(batch.RequestFailure):
                await transport.complete('chunk-test-1', 1, supplement)
            resumed = batch.Transport(target, 'fixture-secret', 180, 6, 1)
            self.assertEqual(await resumed.complete('chunk-test-1', 0, initial), REPLY)
            with self.assertRaises(batch.RequestFailure):
                await resumed.complete('chunk-test-1', 1, supplement)
            with self.assertRaisesRegex(ValueError, 'differs'):
                await resumed.complete('chunk-test-1', 0, [{'role': 'user', 'content': 'changed'}])
            self.assertEqual(len(calls), 2)
            self.assertNotIn('fixture-secret', (target/'requests/chunk-test-1.json').read_text())
        with patch.object(batch.Transport, 'post', post):
            asyncio.run(exercise())

    def test_corpus_scope_change_is_rejected_before_network(self):
        with patch.object(batch, 'APPROVED_MANIFEST', 'changed'), patch.object(batch.Transport, 'post') as post:
            with self.assertRaisesRegex(ValueError, 'approved frozen'):
                asyncio.run(batch.capture_all('case', build_replays=False))
            post.assert_not_called()

    def test_transient_failure_is_counted_and_identical_payload_retried(self):
        target = self.run/'retry-test'
        calls = []
        def post(transport, payload):
            calls.append(payload)
            if len(calls) == 1:
                raise batch.RequestFailure('TimeoutError', retryable=True)
            return {'content': REPLY, 'finish_reason': 'stop', 'usage': None}
        async def exercise():
            transport = batch.Transport(target, 'fixture-secret', 180, 6, 2)
            messages = [{'role': 'user', 'content': 'fixture prompt'}]
            self.assertEqual(await transport.complete('chunk-test-1', 0, messages), REPLY)
            self.assertEqual(await transport.complete('chunk-test-1', 0, messages), REPLY)
            self.assertEqual(calls[0], calls[1])
            self.assertEqual(transport.attempts, 2)
            self.assertEqual(transport.failed, 1)
            self.assertEqual(transport.cached, 1)
        with patch.object(batch.Transport, 'post', post), patch.object(batch.asyncio, 'sleep', new_callable=AsyncMock):
            asyncio.run(exercise())

    def test_partial_success_is_saved_before_parser_failure(self):
        def post(transport, payload):
            return {'content': REPLY if len(payload['messages']) == 1 else '<|COMPLETE|>',
                    'finish_reason': 'stop', 'usage': None}
        with patch.object(batch.Transport, 'post', post), patch.object(batch, 'extract_chunk',
                side_effect=ValueError('local parse failure')):
            result = asyncio.run(batch.capture_all('case', build_replays=False))
            self.assertEqual(result['state'], 'incomplete')
        with patch.object(batch.Transport, 'post') as post:
            result = asyncio.run(batch.capture_all('case', build_replays=False))
            self.assertEqual(result['state'], 'complete')
            post.assert_not_called()

    def test_explicit_continuation_recovers_exhausted_turns_without_repeating_success(self):
        calls = []
        def failed_supplement(transport, payload):
            calls.append(payload)
            if len(payload['messages']) > 1:
                raise batch.RequestFailure('URLError', retryable=True)
            return {'content': REPLY, 'finish_reason': 'stop', 'usage': None}
        with patch.object(batch.Transport, 'post', failed_supplement):
            result = asyncio.run(batch.capture_all('case', max_attempts=1, build_replays=False))
            self.assertEqual(result['captured_chunks'], 1)
        prior_settings = (self.run/'http_capture/settings.json').read_bytes()
        prior_ledgers = {p.name: core.read_json(p)['requests'][:] for p in (self.run/'http_capture/requests').glob('*.json')}
        resumed_calls = []
        def recovered(transport, payload):
            resumed_calls.append(payload)
            return {'content': '<|COMPLETE|>', 'finish_reason': 'stop', 'usage': None}
        with patch.object(batch.Transport, 'post', recovered):
            result = asyncio.run(batch.capture_all('case', workers=1, interval=10, max_attempts=1,
                                                  build_replays=False, resume_failed=True))
            self.assertEqual(result['state'], 'complete')
        self.assertEqual(len(resumed_calls), 2)
        self.assertTrue(all(len(p['messages']) == 3 for p in resumed_calls))
        self.assertEqual((self.run/'http_capture/settings.json').read_bytes(), prior_settings)
        self.assertEqual(len(list((self.run/'http_capture/resumptions').glob('*.json'))), 1)
        for name, previous in prior_ledgers.items():
            ledger = core.read_json(self.run/'http_capture/requests'/name)
            self.assertEqual(ledger['requests'][:len(previous)], previous)
            self.assertEqual(ledger['requests'][-1]['attempt_for_turn'], 2)
            self.assertIn('resumption_id', ledger['requests'][-1])


if __name__ == '__main__':
    unittest.main()
