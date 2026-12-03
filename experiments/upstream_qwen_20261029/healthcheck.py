"""Read-only experiment inspection; writes receipts outside the upstream checkout."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import time
import psutil

HERE = Path(__file__).resolve().parent


def inspect():
    result = {'checked_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'warnings': []}
    status = json.loads((HERE / 'status.json').read_text(encoding='utf-8'))
    result['status'] = status
    result['processes'] = {}
    for role, key, expected in [('parent', 'pid', HERE/'run.py'),
                                ('child', 'child_pid', HERE/'adapter.py')]:
        pid = status.get(key)
        if pid is None:
            continue
        try:
            process = psutil.Process(pid)
            command = process.cmdline()
            allowed = [expected.resolve()]
            if role == 'parent':
                allowed.append((HERE/'launch_task.py').resolve())
                if status.get('monitor_only'):
                    receipt = json.loads((HERE/'repairs/20261101_duplicate_index_process/adoption_receipt.json').read_text(encoding='utf-8-sig'))
                    if pid == receipt['monitor_pid'] and abs(process.create_time()-receipt['monitor_creation_unix']) < 0.01:
                        allowed.append((HERE/'repairs/20261101_duplicate_index_process/adopt_monitor.py').resolve())
            matched = any(Path(arg).resolve() in allowed for arg in command)
            result['processes'][role] = {
                'pid': pid, 'alive': process.is_running(), 'command_matches': matched,
                'created_at_unix': process.create_time(),
                'cpu_seconds': sum(process.cpu_times()[:2]),
                'rss_bytes': process.memory_info().rss,
            }
        except psutil.NoSuchProcess:
            result['processes'][role] = {'pid': pid, 'alive': False}
        except psutil.AccessDenied:
            result['processes'][role] = {'pid': pid, 'alive': None, 'reason': 'access denied'}
    baseline = json.loads((HERE/'source_sha256.json').read_text(encoding='utf-8'))
    result['source_drift'] = [name for name, digest in baseline.items()
                              if not (HERE/'repo'/name).is_file() or
                              hashlib.sha256((HERE/'repo'/name).read_bytes()).hexdigest() != digest]
    launch = json.loads((HERE/'launch_receipt.json').read_text(encoding='utf-8'))
    registered = HERE/'repairs/registered_hashes.json'
    if registered.exists():
        launch.update(json.loads(registered.read_text(encoding='utf-8')))
    result['adapter_drift'] = [name for name, key in [('adapter.py', 'adapter_sha256'),
                                                     ('run.py', 'runner_sha256')]
                               if hashlib.sha256((HERE/name).read_bytes()).hexdigest() != launch[key]]
    expected_docs = {'doc-'+hashlib.md5(p.read_text(encoding='utf-8').strip().replace('\x00','').encode()).hexdigest()
                     for p in (HERE/'data').rglob('*.txt')}
    result['expected_documents'] = len(expected_docs)
    for filename in ['kv_store_full_docs.json', 'kv_store_doc_status.json', 'kv_store_text_chunks.json']:
        path = HERE/'index'/filename
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            result[filename] = {'records': len(data)}
            if filename == 'kv_store_full_docs.json':
                result[filename]['missing_documents'] = len(expected_docs-data.keys())
            if filename == 'kv_store_doc_status.json':
                result[filename]['statuses'] = dict(collections.Counter(x.get('status') for x in data.values()))
        except (OSError, json.JSONDecodeError) as exc:
            result['warnings'].append(f'{filename}: possibly being saved; {type(exc).__name__}')
    request_path = HERE/'logs/llm_requests.jsonl'
    counts = collections.Counter()
    finish = collections.Counter()
    token_usage = collections.Counter()
    last_time = None
    if request_path.exists():
        with request_path.open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    result['warnings'].append('Incomplete request record; recheck before any repair')
                    continue
                counts[item['stage']] += 1
                finish[item['finish_reason']] += 1
                for name in ('prompt_tokens', 'completion_tokens'):
                    token_usage[name] += (item.get('usage') or {}).get(name, 0)
                last_time = item['time']
    result['requests'] = {'by_stage': dict(counts), 'finish_reason': dict(finish),
                          'tokens': dict(token_usage), 'last_completion_unix': last_time}
    if (HERE/'answers.csv').exists():
        with (HERE/'answers.csv').open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        result['answers'] = {'rows': len(rows), 'empty_or_error': sum(
            not r.get('minirag', '').strip() or r['minirag'].strip() == 'Error' for r in rows)}
    result['observation_only'] = 'No source changes, inference requests, restarts, or process termination.'
    return result


if __name__ == '__main__':
    receipt = inspect()
    output = json.dumps(receipt, ensure_ascii=False, indent=2)
    temp = HERE/'healthcheck.tmp'
    temp.write_text(output, encoding='utf-8')
    temp.replace(HERE/'healthcheck.json')
    with (HERE/'logs/healthcheck_history.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(receipt, ensure_ascii=False)+'\n')
    print(output)
