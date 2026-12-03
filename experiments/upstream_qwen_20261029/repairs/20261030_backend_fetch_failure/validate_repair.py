"""Offline fault injection of the actual adapter qwen function; no model calls."""
import ast
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import time

import httpx
from openai import APIConnectionError, APITimeoutError, APIStatusError, BadRequestError

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parents[1]
tree = ast.parse((EXPERIMENT / 'adapter.py').read_text(encoding='utf-8'))
function = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'qwen')
code = compile(ast.Module(body=[function], type_ignores=[]), 'adapter.py:qwen', 'exec')


def error(status, message):
    response = httpx.Response(status, request=httpx.Request('POST', 'http://offline.invalid'))
    cls = BadRequestError if status == 400 else APIStatusError
    return cls(message, response=response, body={'error': message})


async def exercise(stage, failures, expected_failure=False):
    calls = []
    delays = []
    output = HERE / 'offline_validation'
    (output / 'logs').mkdir(parents=True, exist_ok=True)

    async def create(**kwargs):
        calls.append(json.loads(json.dumps(kwargs)))
        if failures:
            raise failures.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content='OK'), finish_reason='stop')], usage=None)

    async def sleep(delay):
        delays.append(delay)

    namespace = dict(
        asyncio=SimpleNamespace(sleep=sleep), hashlib=hashlib, json=json, time=time,
        APIConnectionError=APIConnectionError, APITimeoutError=APITimeoutError,
        APIStatusError=APIStatusError, _client=SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
        _slots=asyncio.Semaphore(8), STAGE=stage, MODEL='offline-model', HERE=output,
    )
    exec(code, namespace)
    try:
        result = await namespace['qwen']('unchanged user input', system_prompt='system',
                                       history_messages=[{'role': 'assistant', 'content': 'history'}])
        assert result == 'OK' and not expected_failure
    except APIStatusError:
        assert expected_failure
    assert all(c['messages'] == calls[0]['messages'] for c in calls)
    assert all({k: v for k, v in c.items() if k != 'max_tokens'} ==
               {k: v for k, v in calls[0].items() if k != 'max_tokens'} for c in calls)
    return {'calls': len(calls), 'budgets': [c.get('max_tokens') for c in calls],
            'retry_delays': delays, 'messages_preserved': True}


async def main():
    fetch = 'Engine protocol predict request failed: fetch failed'
    results = {}
    results['observed_backend_fetch_failure'] = await exercise('index', [error(400, fetch)])
    assert results['observed_backend_fetch_failure']['budgets'] == [None, None]
    assert results['observed_backend_fetch_failure']['retry_delays'] == [2]
    results['ordinary_bad_request_propagates'] = await exercise(
        'index', [error(400, 'invalid messages')], expected_failure=True)
    assert results['ordinary_bad_request_propagates']['calls'] == 1
    results['unauthorized_propagates'] = await exercise(
        'index', [error(401, 'unauthorized')], expected_failure=True)
    assert results['unauthorized_propagates']['calls'] == 1
    results['context_then_fetch_preserves_capped_budget'] = await exercise('index', [
        error(400, 'Context size has been exceeded'), error(400, fetch)])
    assert results['context_then_fetch_preserves_capped_budget']['budgets'] == [None, 4096, 4096]
    results['qa_budget_unchanged'] = await exercise('qa', [error(400, fetch)])
    assert results['qa_budget_unchanged']['budgets'] == [512, 512]
    results['existing_transient_statuses_still_retry'] = await exercise('index', [
        error(503, 'temporarily unavailable'), error(429, 'rate limited')])
    assert results['existing_transient_statuses_still_retry']['retry_delays'] == [2, 4]
    receipt = {'passed': True, 'offline_only': True, 'checks': results}
    (HERE / 'validation.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    asyncio.run(main())
