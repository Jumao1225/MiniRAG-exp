"""Resumable HTTP capture for the explicitly approved remaining LiHua chunks.

Standard library only. Successful replies are cached before parsing. No SDK
retries, redirects, query/answer calls, embeddings, or production-index writes.
"""
import argparse
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

from approved_probe import APPROVED_BASE, APPROVED_MODEL, NoRedirect, settings
from core import canonical, digest, extract_chunk, load_run, lock, read_json, replay, validate_pack, write_json
from runtime import load_runtime

APPROVED_RUN = 'lihua-comparison-v1'
APPROVED_MANIFEST = 'cd760c7e6bdb9050e1601ea3a5c1157b80723d4dbbafbcf5ce313dc60af96a78'
APPROVED_CHUNK_COUNT = 516
APPROVED_REMAINING = 515


def now():
    return datetime.now(timezone.utc).isoformat()


def messages_for(prompts, text, replies):
    initial = prompts['entity_extraction'].format(
        tuple_delimiter=prompts['DEFAULT_TUPLE_DELIMITER'],
        record_delimiter=prompts['DEFAULT_RECORD_DELIMITER'],
        completion_delimiter=prompts['DEFAULT_COMPLETION_DELIMITER'],
        entity_types=','.join(prompts['DEFAULT_ENTITY_TYPES']), input_text=text)
    if not replies:
        return [{'role': 'user', 'content': initial}]
    if len(replies) != 1:
        raise ValueError('Only initial extraction and one supplement are approved.')
    return [{'role': 'user', 'content': initial},
            {'role': 'assistant', 'content': replies[0]},
            {'role': 'user', 'content': prompts['entiti_continue_extraction']}]


class RequestFailure(RuntimeError):
    def __init__(self, kind, status=None, retryable=False, retry_after=0, cause_type=None, os_error=None):
        super().__init__(f'{kind}; HTTP status={status}')
        self.kind, self.status, self.retryable = kind, status, retryable
        self.retry_after, self.cause_type, self.os_error = retry_after, cause_type, os_error


class Transport:
    def __init__(self, target, api_key, timeout, interval, max_attempts, resume_id=None):
        self.target, self.api_key = target, api_key
        self.timeout, self.interval, self.max_attempts = timeout, interval, max_attempts
        self.resume_id = resume_id
        self.gate = asyncio.Lock()
        self.next_start = 0.0
        self.attempts = self.returned = self.failed = self.cached = 0
        self.usage = {}
        for path in (target/'requests').glob('chunk-*.json'):
            for row in read_json(path)['requests']:
                self.attempts += 1
                self.returned += row['status'] == 'returned'
                self.failed += row['status'] != 'returned'
                for key, value in (row.get('usage') or {}).items():
                    if isinstance(value, (int, float)):
                        self.usage[key] = self.usage.get(key, 0) + value

    async def throttle(self):
        async with self.gate:
            delay = self.next_start - time.monotonic()
            while delay > 0:
                await asyncio.sleep(min(30, delay))
                delay = self.next_start - time.monotonic()
            self.next_start = time.monotonic() + self.interval

    def post(self, payload):
        req = urllib.request.Request(APPROVED_BASE+'/chat/completions',
            data=canonical(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+self.api_key}, method='POST')
        try:
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=self.timeout) as response:
                value = json.loads(response.read().decode('utf-8'))
            choice = value['choices'][0]
            content = choice['message']['content']
            if not isinstance(content, str):
                raise ValueError('Non-text response')
            return {'content': content, 'finish_reason': choice.get('finish_reason'),
                    'usage': value.get('usage'), 'response_model': value.get('model')}
        except Exception as exc:
            status = getattr(exc, 'code', None)
            retryable = (status in [408, 429, 500, 502, 503, 504] or
                         isinstance(exc, (TimeoutError, ConnectionError, urllib.error.URLError))
                         and not isinstance(exc, urllib.error.HTTPError))
            retry_after = 0
            if status in [429, 503]:
                header = exc.headers.get('Retry-After', '') if getattr(exc, 'headers', None) else ''
                try:
                    retry_after = max(0, float(header))
                except ValueError:
                    try:
                        retry_after = max(0, (parsedate_to_datetime(header)-datetime.now(timezone.utc)).total_seconds())
                    except (ValueError, TypeError, OverflowError):
                        pass
                retry_after = min(600, max(30, retry_after))
            cause = getattr(exc, 'reason', None)
            # Record only diagnostic type/errno, never response bodies or private exception text.
            raise RequestFailure(type(exc).__name__, status, retryable, retry_after,
                                 type(cause).__name__ if cause is not None else None,
                                 getattr(cause, 'errno', None)) from None

    async def complete(self, cid, turn, messages):
        path = self.target/'requests'/f'{cid}.json'
        ledger = read_json(path) if path.exists() else {
            'destination': APPROVED_BASE, 'model': APPROVED_MODEL, 'chunk_id': cid, 'requests': []}
        if ledger['destination'] != APPROVED_BASE or ledger['model'] != APPROVED_MODEL or ledger['chunk_id'] != cid:
            raise ValueError('Request ledger scope changed.')
        payload = {'model': APPROVED_MODEL, 'messages': messages}
        payload_hash = digest(canonical(payload))
        previous = [row for row in ledger['requests'] if row['turn'] == turn]
        if any(row['payload_sha256'] != payload_hash for row in previous):
            raise ValueError('Resumed request differs from its recorded payload.')
        successful = [row for row in previous if row['status'] == 'returned']
        if successful:
            self.cached += 1
            return successful[-1]['content']
        # Explicit continuation grants a fresh bounded budget for failed turns.
        # Successful replies above always win, including across continuations.
        start = len(previous)
        end = start+self.max_attempts if self.resume_id else self.max_attempts
        for attempt in range(start, end):
            local_attempt = attempt-start
            if local_attempt:
                await asyncio.sleep(min(60, 15 * 2**(local_attempt-1)))
            await self.throttle()
            row = {'turn': turn, 'attempt_for_turn': attempt+1, 'status': 'started',
                   'started_at_utc': now(), 'payload_sha256': payload_hash,
                   'message_characters': sum(len(m['content']) for m in messages)}
            if self.resume_id:
                row['resumption_id'] = self.resume_id
            ledger['requests'].append(row)
            write_json(path, ledger)
            self.attempts += 1
            try:
                result = await asyncio.to_thread(self.post, payload)
            except RequestFailure as exc:
                row.update(status='failed', finished_at_utc=now(), error_type=exc.kind,
                           http_status=exc.status, retryable=exc.retryable,
                           cause_type=exc.cause_type, os_error=exc.os_error,
                           retry_after_seconds=exc.retry_after)
                if exc.retry_after:
                    self.next_start = max(self.next_start, time.monotonic()+exc.retry_after)
                self.failed += 1
                write_json(path, ledger)
                if not exc.retryable:
                    raise
            else:
                row.update(result, status='returned', finished_at_utc=now())
                write_json(path, ledger)
                self.returned += 1
                for key, value in (result.get('usage') or {}).items():
                    if isinstance(value, (int, float)):
                        self.usage[key] = self.usage.get(key, 0) + value
                return result['content']
        raise RequestFailure('AttemptsExhausted')


async def capture_all(name, timeout=180, interval=6, workers=2, max_attempts=3, build_replays=True, resume_failed=False):
    run, manifest, chunks = load_run(name)
    if name != APPROVED_RUN or manifest['manifest_sha256'] != APPROVED_MANIFEST:
        raise ValueError('This runner is limited to the approved frozen LiHua run.')
    if manifest['model_label'] != APPROVED_MODEL or manifest['gleaning'] != 1 or len(chunks) != APPROVED_CHUNK_COUNT:
        raise ValueError('Model, corpus size, or gleaning differs from approval.')
    if timeout <= 0 or interval < 6 or workers not in [1, 2] or max_attempts not in [1, 2, 3]:
        raise ValueError('Require positive timeout, >=6s interval, 1-2 workers, 1-3 attempts/turn.')
    config = settings()  # Checks the exact approved destination and model.
    target = run/'http_capture'
    target.mkdir(exist_ok=True)
    schedule = [cid for batch in manifest['document_batches'] for cid in batch['chunk_ids']]
    done = []
    for cid in schedule:
        path = run/'extractions'/f'{cid}.json'
        if path.exists():
            validate_pack(read_json(path), cid, chunks[cid], manifest)
            done.append(cid)
    job_settings = {'schema': 'approved-lihua-http-capture/1', 'destination': APPROVED_BASE,
        'model': APPROVED_MODEL, 'manifest_sha256': manifest['manifest_sha256'],
        'implementation_sha256': digest(Path(__file__).read_bytes()),
        'timeout_seconds': timeout, 'minimum_start_interval_seconds': interval,
        'workers': workers, 'max_attempts_per_turn': max_attempts,
        'approval': 'User explicitly selected completion of the remaining 515 public fictional-chat chunks, initial extraction and one supplement each.',
        'scope': 'Common extraction only; no event extraction, query parsing, answering, judging, or embeddings.'}
    settings_path = target/'settings.json'
    with lock(run, 'capture'):
        resume_id = None
        if settings_path.exists():
            previous_settings = read_json(settings_path)
            operational = {'implementation_sha256', 'timeout_seconds', 'minimum_start_interval_seconds',
                           'workers', 'max_attempts_per_turn'} if resume_failed else set()
            if any(previous_settings.get(k) != v for k, v in job_settings.items() if k not in operational):
                raise ValueError('HTTP capture settings changed.')
            approved_ids = previous_settings['approved_chunk_ids']
            if set(approved_ids) | set(previous_settings['preexisting_packs']) != set(chunks):
                raise ValueError('Original approved chunk scope changed.')
            if resume_failed:
                stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                resume_id = 'resume-'+stamp
                prior_ledgers = {p.name: digest(p.read_bytes()) for p in (target/'requests').glob('chunk-*.json')}
                write_json(target/'resumptions'/f'{resume_id}.json', {
                    **job_settings, 'resumption_id': resume_id,
                    'original_settings_sha256': digest(canonical(previous_settings)),
                    'prior_progress': read_json(target/'progress.json') if (target/'progress.json').exists() else None,
                    'prior_request_ledger_sha256': prior_ledgers,
                    'preserved_pack_sha256': {cid: read_json(run/'extractions'/f'{cid}.json')['pack_sha256'] for cid in done},
                    'retry_policy': 'At most max_attempts_per_turn NEW attempts per unfinished turn in this explicit continuation. Successful replies reused.'})
        else:
            if resume_failed:
                raise ValueError('Continuation requires an existing approved capture.')
            approved_ids = [cid for cid in schedule if cid not in done]
            if len(approved_ids) != APPROVED_REMAINING:
                raise ValueError('Expected the approved 515 remaining chunks plus one completed pilot.')
            job_settings['approved_chunk_ids'] = approved_ids
            job_settings['preexisting_packs'] = {cid: read_json(run/'extractions'/f'{cid}.json')['pack_sha256'] for cid in done}
            write_json(settings_path, job_settings)
        frozen_settings = read_json(settings_path)
        for cid, expected in frozen_settings['preexisting_packs'].items():
            if read_json(run/'extractions'/f'{cid}.json')['pack_sha256'] != expected:
                raise ValueError('The completed pilot changed.')
        transport = Transport(target, config['MODEL_API_KEY'], timeout, interval, max_attempts, resume_id)
        before = transport.attempts
        queue = asyncio.Queue()
        for cid in approved_ids:
            if cid not in done:
                queue.put_nowait(cid)
        errors, active = {}, {}
        stop = asyncio.Event()
        parse_lock = asyncio.Lock()
        prompts = load_runtime(run/'source')['PROMPTS']
        started = now()

        def snapshot(state='running'):
            value = {'state': state, 'pid': os.getpid(), 'updated_at_utc': now(), 'started_at_utc': started,
                'total_chunks': len(chunks), 'captured_chunks': len(done), 'remaining_chunks': len(chunks)-len(done),
                'active': dict(active), 'errors': dict(errors), 'batch_http_attempts': transport.attempts,
                'new_http_attempts': transport.attempts-before, 'successful_http_replies': transport.returned,
                'failed_or_uncertain_attempts': transport.failed, 'reused_replies': transport.cached,
                'batch_usage': dict(transport.usage)}
            if resume_id:
                value['resumption_id'] = resume_id
            write_json(target/'progress.json', value)
            return value

        def log(message):
            line = f'{now()} {message}'
            print(line, file=sys.stderr, flush=True)
            with (target/'progress.log').open('a', encoding='utf-8') as handle:
                handle.write(line+'\n')

        async def worker(worker_id):
            while not stop.is_set():
                try:
                    cid = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                active[str(worker_id)] = cid
                snapshot()
                try:
                    replies = []
                    for turn in [0, 1]:
                        replies.append(await transport.complete(cid, turn, messages_for(prompts, chunks[cid]['content'], replies)))
                    def cached_provider(key, turn, text, history):
                        expected = messages_for(prompts, chunks[cid]['content'], replies[:turn])
                        if key != cid or history+[{'role': 'user', 'content': text}] != expected:
                            raise ValueError('Frozen extractor and recorded HTTP messages differ.')
                        return replies[turn]
                    async with parse_lock:
                        pack = await extract_chunk(load_runtime(run/'source'), cid, chunks[cid], manifest, cached_provider)
                        validate_pack(pack, cid, chunks[cid], manifest)
                        write_json(run/'extractions'/f'{cid}.json', pack)
                        write_json(run/'imports'/f'{cid}.json', {
                            'source': f'http_capture/requests/{cid}.json', 'pack_sha256': pack['pack_sha256'],
                            'request_ledger_sha256': digest(canonical(read_json(target/'requests'/f'{cid}.json')))})
                    done.append(cid)
                    log(f'captured {len(done)}/{len(chunks)} {cid}; entities={len(pack["entities"])} relations={len(pack["relations"])}; HTTP attempts={transport.attempts}')
                except (ValueError, RequestFailure) as exc:
                    errors[cid] = {'error_type': type(exc).__name__, 'detail': str(exc)}
                    log(f'chunk failed {cid}: {type(exc).__name__}')
                    # Stop on authentication/configuration failure or repeated outage.
                    if isinstance(exc, ValueError) or getattr(exc, 'status', None) in [401, 403] or len(errors) >= 3:
                        stop.set()
                finally:
                    active.pop(str(worker_id), None)
                    queue.task_done()
                    snapshot()

        async def heartbeat():
            while True:
                await asyncio.sleep(30)
                snapshot()
                log(f'heartbeat: {len(done)}/{len(chunks)} complete; active={len(active)}; HTTP attempts={transport.attempts}; failed/uncertain={transport.failed}')

        log(f'start: {len(done)}/{len(chunks)} already captured; remaining={queue.qsize()}; interval={interval}s; workers={workers}; timeout={timeout}s')
        snapshot()
        if resume_id and (run/'STATUS.md').exists():
            content = (run/'STATUS.md').read_text(encoding='utf-8-sig').split('\n', 3)
            line = f'更新：{now()}。共同抽取已续跑，起点 {len(done)}/{len(chunks)}；精确进度见 [progress.json](http_capture/progress.json)。'
            (run/'STATUS.md').write_text(content[0]+'\n\n'+line+'\n'+(content[3] if len(content)>3 else ''), encoding='utf-8')
        beat = asyncio.create_task(heartbeat())
        try:
            await asyncio.gather(*(worker(i) for i in range(workers)))
        finally:
            beat.cancel()
            await asyncio.gather(beat, return_exceptions=True)
        complete = len(done) == len(chunks)
        result = snapshot('extracted' if complete else 'incomplete')
        if complete and build_replays:
            reports = {}
            for variant in ['baseline', 'paired', 'assertion']:
                path = run/'replays'/variant/'replay_manifest.json'
                if path.exists():
                    report = read_json(path)
                    if not report['complete'] or report['chunks'] != len(chunks):
                        raise ValueError('Existing replay is incomplete.')
                    for filename, expected in report['artifacts_sha256'].items():
                        if digest((path.parent/filename).read_bytes()) != expected:
                            raise ValueError('Existing replay artifact changed.')
                else:
                    report = await replay(name, variant)
                reports[variant] = report
            if len({r['tape_sha256'] for r in reports.values()}) != 1:
                raise ValueError('Graph variants do not share the same extraction tape.')
            write_json(target/'replay_summary.json', reports)
            log('all chunks and three offline graph exports complete')
        result = snapshot('complete' if complete else 'incomplete')
        write_json(target/'summary.json', result)
        return result


if __name__ == '__main__':
    if os.environ.get('PYTHONHASHSEED') != '0':
        raise SystemExit('Set PYTHONHASHSEED=0 before starting graph capture/replay.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default=APPROVED_RUN)
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--interval', type=float, default=6)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--max-attempts', type=int, default=3)
    parser.add_argument('--resume-failed', action='store_true', help='Explicit continuation: preserve old attempts and allow up to --max-attempts NEW attempts for unfinished turns. Reuse all successful replies.')
    args = parser.parse_args()
    try:
        result = asyncio.run(capture_all(args.run, args.timeout, args.interval, args.workers, args.max_attempts,
                                        resume_failed=args.resume_failed))
        from finalize_capture import finalize
        finalize(args.run)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(0 if result['state'] == 'complete' else 2)
    except (ValueError, RequestFailure) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(2)
