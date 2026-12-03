"""Explicit, bounded HTTP provider with per-payload durable reply caching."""
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request

from core import ROOT, canonical, digest, read_json, write_json
from approved_probe import NoRedirect

_client = None


class HttpClient:
    def __init__(self, directory, expected_model, timeout=180, interval=10, attempts=3):
        if timeout <= 0 or interval < 0 or attempts not in [1, 2, 3]:
            raise ValueError('Invalid HTTP timeout, interval, or attempt budget.')
        values = {}
        wanted = {'MODEL_NAME', 'MODEL_BASE_URL', 'MODEL_API_KEY'}
        env_file = ROOT/'.env'
        for line in env_file.read_text(encoding='utf-8-sig').splitlines() if env_file.exists() else []:
            key, sep, value = line.partition('=')
            if sep and key.strip() in wanted:
                values[key.strip()] = value.strip().strip('"').strip("'")
        values.update({key: os.environ[key] for key in wanted if key in os.environ})
        self.model = values.get('MODEL_NAME')
        self.base = values.get('MODEL_BASE_URL', '').rstrip('/')
        self.key = values.get('MODEL_API_KEY')
        if self.model != expected_model or not self.key or not self.base.startswith('https://'):
            raise ValueError('Set MODEL_NAME, HTTPS MODEL_BASE_URL, and MODEL_API_KEY; model must match frozen run.')
        self.directory, self.timeout, self.interval, self.attempts = directory, float(timeout), float(interval), int(attempts)
        self.next_start = 0
        self.gate = asyncio.Lock()
        self.fingerprint = {'model': self.model, 'destination': self.base, 'temperature': 0,
                            'timeout': self.timeout, 'interval': self.interval, 'attempts_per_invocation': self.attempts,
                            'implementation_sha256':digest(Path(__file__).read_bytes())}

    def post(self, payload):
        request = urllib.request.Request(self.base+'/chat/completions', data=canonical(payload).encode(),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+self.key}, method='POST')
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=self.timeout) as response:
            value = json.loads(response.read().decode('utf-8'))
        choice = value['choices'][0]
        if not isinstance(choice['message']['content'], str):
            raise ValueError('Expected text response.')
        return {'content': choice['message']['content'], 'finish_reason': choice.get('finish_reason'),
                'response_model': value.get('model'), 'usage': value.get('usage')}

    async def complete(self, prompt, history_messages=None, system_prompt=None, **kwargs):
        messages = ([{'role': 'system', 'content': system_prompt}] if system_prompt else [])
        messages += (history_messages or [])+[{'role': 'user', 'content': prompt}]
        payload = {'model': self.model, 'messages': messages, 'temperature': 0}
        key = digest(canonical([self.base, payload]))
        path = self.directory/(key+'.json')
        async with self.gate:
            ledger = read_json(path) if path.exists() else {'payload_sha256': key, 'settings': self.fingerprint,
                'destination':self.base,'request':payload,'requests': []}
            if ledger['payload_sha256'] != key or ledger['settings'] != self.fingerprint or ledger.get('request')!=payload or ledger.get('destination')!=self.base:
                raise ValueError('HTTP capture configuration changed.')
            successes = [row for row in ledger['requests'] if row['status'] == 'returned']
            if successes:
                row = successes[-1]
                if row['content_sha256'] != digest(row['content']):
                    raise ValueError('Cached HTTP reply changed.')
                if row.get('finish_reason') not in [None, 'stop']:
                    raise ValueError('Cached response has a nonstandard finish_reason; inspect it before continuing.')
                return row['content']
            for attempt in range(self.attempts):
                delay = max(self.next_start-time.monotonic(), 15*2**(attempt-1) if attempt else 0)
                while delay > 0:
                    step = min(delay, 30)
                    await asyncio.sleep(step)
                    delay -= step
                row = {'status': 'started', 'started_at_utc': datetime.now(timezone.utc).isoformat()}
                ledger['requests'].append(row)
                write_json(path, ledger)
                self.next_start = time.monotonic()+self.interval
                try:
                    result = await asyncio.to_thread(self.post, payload)
                except Exception as exc:
                    code = getattr(exc, 'code', None)
                    retryable = code in [408, 429, 500, 502, 503, 504] or isinstance(exc, (ConnectionError, TimeoutError, urllib.error.URLError)) and not isinstance(exc, urllib.error.HTTPError)
                    row.update(status='failed', error_type=type(exc).__name__, http_status=code,
                               cause_type=type(exc.reason).__name__ if hasattr(exc, 'reason') else None)
                    write_json(path, ledger)
                    if code in [429, 503]:
                        self.next_start = time.monotonic()+60
                    if not retryable:
                        raise ValueError(f'HTTP request failed: {type(exc).__name__}, status={code}. See isolated request ledger.') from None
                else:
                    row.update(result, status='returned', content_sha256=digest(result['content']))
                    write_json(path, ledger)
                    if result['finish_reason'] not in [None, 'stop']:
                        raise ValueError('Nonstandard finish_reason saved; inspect before continuing.')
                    return result['content']
            raise ValueError('HTTP attempts exhausted; replies already returned remain cached. Rerun explicitly after checking connectivity.')


def configure(directory, model, timeout=180, interval=10, attempts=3):
    global _client
    _client = HttpClient(directory, model, timeout, interval, attempts)
    config = directory/'settings.json'
    if config.exists() and read_json(config)!=_client.fingerprint:
        raise ValueError('HTTP provider settings changed; preserve the recorded run configuration.')
    if not config.exists():write_json(config,_client.fingerprint)
    complete.public_settings=_client.fingerprint
    return _client


async def complete(prompt, **kwargs):
    if _client is None:
        raise ValueError('Use the explicit context pipeline CLI to configure the isolated HTTP provider.')
    return await _client.complete(prompt, **kwargs)
