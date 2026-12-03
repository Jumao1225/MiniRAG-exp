import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch, Mock
import experiment as e


class DispatchTests(unittest.TestCase):
    def exercise(self, replies, retries, fails=False, finish='stop', network=0):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp)
            e.write(run/'protocol.json', {})
            payload = dict(model=e.MODEL, messages=[])
            digest = e.vh(payload)
            job = dict(kind='generation', query_id=71, payload=payload, payload_sha256=digest)
            e.write(run/'generation_plan.json', dict(protocol_sha256=e.sha(run/'protocol.json'), jobs=[job]))
            def response(answer):
                if isinstance(answer, Exception):
                    raise answer
                obj = dict(model=e.MODEL, choices=[dict(message=dict(content=answer), finish_reason=finish)])
                ctx = Mock()
                ctx.__enter__ = Mock(return_value=ctx)
                ctx.__exit__ = Mock(return_value=False)
                ctx.read.return_value = json.dumps(obj).encode()
                ctx.status = 200
                return ctx
            opener = Mock()
            opener.open.side_effect = lambda *a, **kw: response(next(sequence))
            sequence = iter(replies)
            with patch.object(e, 'protocol'), patch.object(e, 'config', return_value={'MODEL_API_KEY':'test-key'}), patch.object(e.urllib.request, 'build_opener', return_value=opener), patch.object(e.time, 'monotonic', side_effect=iter(range(0, 100000, 1000))):
                if fails:
                    with self.assertRaises(RuntimeError):
                        e.dispatch(run, 'generation_plan.json', True, retries, network)
                else:
                    e.dispatch(run, 'generation_plan.json', True, retries, network)
                    e.dispatch(run, 'generation_plan.json', True, retries, network)
                count = opener.open.call_count
                latest = e.read(run/'attempts/generation_plan'/f'{digest}.json')
                history = list((run/'attempt_history/generation_plan'/digest).glob('*.json'))
                self.assertIn('raw_response', latest) if not isinstance(replies[-1], Exception) else None
                return count, latest, len(history)

    def test_empty_retry_then_success_and_resume(self):
        count, latest, history = self.exercise(['', 'valid'], 1)
        self.assertEqual((count, latest['status'], history), (2, 'returned', 1))

    def test_bounded_empty_retries(self):
        count, latest, history = self.exercise(['', '', ''], 2, True)
        self.assertEqual((count, latest['error_code'], history), (3, 'empty_response', 2))

    def test_network_failure_not_retried(self):
        count, latest, history = self.exercise([TimeoutError('timeout')], 2, True)
        self.assertEqual((count, latest['status'], history), (1, 'failed', 0))

    def test_empty_truncation_not_retried(self):
        count, latest, history = self.exercise([''], 2, True, finish='length')
        self.assertEqual((count, latest['error_code'], history), (1, 'output_truncated', 0))

    def test_timeout_retries_only_with_opt_in(self):
        count, latest, history = self.exercise([TimeoutError('timed out'), 'valid'], 0, network=2)
        self.assertEqual((count, latest['status'], history), (2, 'returned', 1))

    def test_network_retry_limit(self):
        count, latest, history = self.exercise([TimeoutError('timed out')]*3, 0, True, network=2)
        self.assertEqual((count, latest['status'], history), (3, 'failed', 2))

    def test_http_error_not_network_retry(self):
        error=urllib.error.HTTPError('https://example.invalid',403,'Forbidden',{},None)
        count, latest, history = self.exercise([error], 0, True, network=2)
        self.assertEqual((count, latest['http_status'], history), (1, 403, 0))

    def test_host_socket_permission_failure_is_global(self):
        error=urllib.error.URLError('[WinError 10013] socket permission denied')
        count, latest, history=self.exercise([error],0,True,network=2)
        self.assertEqual((count,latest['status'],history),(1,'failed',0))

    def test_rate_limit_cooldown_then_success(self):
        error=urllib.error.HTTPError('https://example.invalid',429,'Too Many Requests',{'Retry-After':'90'},None)
        count, latest, history = self.exercise([error,'valid'],0)
        self.assertEqual((count,latest['status'],history),(2,'returned',1))

    def test_rate_limit_pauses_after_limit(self):
        errors=[urllib.error.HTTPError('https://example.invalid',429,'Too Many Requests',{},None) for _ in range(3)]
        count, latest, history = self.exercise(errors,0,True)
        self.assertEqual((count,latest['http_status'],history),(3,429,2))

    def test_single_failure_continues_and_resume_retries(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp);e.write(run/'protocol.json',{})
            jobs=[]
            for q in ['1','2']:
                payload=dict(model=e.MODEL,messages=[q]);jobs.append(dict(kind='generation',query_id=q,payload=payload,payload_sha256=e.vh(payload)))
            e.write(run/'generation_plan.json',dict(protocol_sha256=e.sha(run/'protocol.json'),jobs=jobs))
            def reply(content):
                ctx=Mock();ctx.__enter__=Mock(return_value=ctx);ctx.__exit__=Mock(return_value=False);ctx.status=200
                ctx.read.return_value=json.dumps(dict(model=e.MODEL,choices=[dict(message=dict(content=content),finish_reason='stop')])).encode()
                return ctx
            opener=Mock();opener.open.side_effect=[reply(''),reply('second'),reply('first')]
            with patch.object(e,'protocol'),patch.object(e,'config',return_value={'MODEL_API_KEY':'test-key'}),patch.object(e.urllib.request,'build_opener',return_value=opener),patch.object(e.time,'monotonic',side_effect=iter(range(0,100000,1000))):
                with self.assertRaisesRegex(RuntimeError,'Stage incomplete'):
                    e.dispatch(run,'generation_plan.json',True)
                self.assertTrue((run/'responses'/f"{jobs[1]['payload_sha256']}.json").exists())
                self.assertEqual(e.read(run/'failures/generation_plan.json')['remaining'],1)
                e.dispatch(run,'generation_plan.json',True)
                self.assertEqual(opener.open.call_count,3)
                self.assertEqual(e.read(run/'failures/generation_plan.json')['remaining'],0)

    def test_budget_migration_preserves_success(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp);e.write(run/'protocol.json', {})
            jobs=[]
            for q in ['1','2']:
                payload=dict(model=e.MODEL, messages=[q], max_tokens=512)
                jobs.append(dict(query_id=q, payload=payload, payload_sha256=e.vh(payload)))
            e.write(run/'responses'/f"{jobs[0]['payload_sha256']}.json", {'answer':'saved'})
            e.write(run/'parsing_plan.json', dict(protocol_sha256=e.sha(run/'protocol.json'), jobs=jobs))
            with patch.object(e,'protocol'):
                e.expand_parser_budget(run)
                result=e.read(run/'parsing_plan.json')
                self.assertEqual(result['jobs'][0],jobs[0])
                self.assertEqual(result['jobs'][1]['payload']['max_tokens'],4096)
                self.assertEqual(result['jobs'][1]['payload_sha256'],e.vh(result['jobs'][1]['payload']))
                e.expand_parser_budget(run)
                self.assertEqual(result,e.read(run/'parsing_plan.json'))


if __name__ == '__main__':
    unittest.main()
