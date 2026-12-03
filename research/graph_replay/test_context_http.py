"""No-network HTTP cache, bounded retry, and credential redaction tests."""
import asyncio
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
import urllib.error

from core import read_json, write_json
from context_http import HttpClient


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-context-http-',dir=Path(__file__).parent)
        self.directory=Path(self.temp.name)
        self.env=patch.dict(os.environ,{'MODEL_NAME':'fixture','MODEL_BASE_URL':'https://example.invalid/v1','MODEL_API_KEY':'fixture-private-key'})
        self.env.start()

    def tearDown(self):
        self.env.stop();self.temp.cleanup()

    def client(self,attempts=3):return HttpClient(self.directory,'fixture',interval=0,attempts=attempts)

    def test_reply_is_cached_before_downstream_parse_and_secret_is_absent(self):
        client=self.client()
        with patch.object(client,'post',return_value={'content':'not valid JSON','finish_reason':'stop','usage':{'total_tokens':1}}) as post:
            async def exercise():
                self.assertEqual(await client.complete('public source'),'not valid JSON')
                self.assertEqual(await client.complete('public source'),'not valid JSON')
            asyncio.run(exercise());self.assertEqual(post.call_count,1)
        content=''.join(p.read_text(encoding='utf-8') for p in self.directory.glob('*.json'))
        self.assertNotIn('fixture-private-key',content)
        self.assertNotIn('Authorization',content)

    def test_retry_is_finite_and_successful_reply_is_not_resent(self):
        client=self.client(2)
        with patch.object(client,'post',side_effect=TimeoutError('private exception')) as post,patch('context_http.asyncio.sleep',new_callable=AsyncMock):
            with self.assertRaisesRegex(ValueError,'attempts exhausted'):asyncio.run(client.complete('source'))
            self.assertEqual(post.call_count,2)
        path=next(self.directory.glob('*.json'))
        self.assertEqual(len(read_json(path)['requests']),2)
        self.assertNotIn('private exception',path.read_text(encoding='utf-8'))
        with patch.object(client,'post',return_value={'content':'ok','finish_reason':'stop'}) as post:
            self.assertEqual(asyncio.run(client.complete('source')),'ok')
            self.assertEqual(post.call_count,1)
        self.assertEqual(len(read_json(path)['requests']),3)

    def test_truncated_cached_response_is_never_accepted_on_resume(self):
        client=self.client()
        with patch.object(client,'post',return_value={'content':'partial','finish_reason':'length'}):
            with self.assertRaisesRegex(ValueError,'finish_reason'):asyncio.run(client.complete('source'))
        with patch.object(client,'post') as post:
            with self.assertRaisesRegex(ValueError,'finish_reason'):asyncio.run(client.complete('source'))
            post.assert_not_called()

    def test_auth_failure_is_not_retried_or_dumped(self):
        client=self.client()
        error=urllib.error.HTTPError('https://example.invalid',401,'private response',{},None)
        with patch.object(client,'post',side_effect=error) as post:
            with self.assertRaisesRegex(ValueError,'status=401'):asyncio.run(client.complete('source'))
            self.assertEqual(post.call_count,1)
        self.assertNotIn('private response',next(self.directory.glob('*.json')).read_text())

    def test_wrong_configured_model_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'match frozen run'):HttpClient(self.directory,'other')


if __name__=='__main__':unittest.main()
