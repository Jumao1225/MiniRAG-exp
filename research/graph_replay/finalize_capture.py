"""One-shot local finalization after the already-running capture exits.

No model/network calls and no scheduled recurring task. Reads the persisted job
state; audits completed tapes and graph exports and writes a reviewable report.
"""
import argparse
from datetime import datetime, timezone
import time

from audit_capture import audit
from core import load_run, read_json, write_json


def report_text(result):
    complete = result['complete']
    attempts = result['http_attempts_for_completed_chunks']
    lines = ['# LiHua 共同抽取核验', '', f'核验时间（UTC）：{result["updated_at_utc"]}', '',
        f'- 完成 chunk：{result["captured_chunks"]}/{result["total_chunks"]}。',
        f'- 已逐项核验来源链：{result["lineage_verified_chunks"]} 个 chunk。',
        f'- 实体记录：{result["entity_records"]}；关系记录：{result["relation_records"]}。',
        f'- 已完成 chunk 的 HTTP 尝试：{sum(attempts.values())}，其中成功 {attempts.get("returned", 0)}、失败 {attempts.get("failed", 0)}。包含先前单 chunk 试验；超时请求的服务端用量可能不可知。',
        f'- 空抽取 chunk：{len(result["empty_extractions"])}；非标准结束原因：{len(result["nonstandard_finish_reasons"])}。',
        f'- 共同抽取哈希：`{result["tape_sha256"]}`。', '']
    if result['replay_artifacts']:
        lines += ['| 存储导出 | 节点 | 边/断言 | 文件哈希核验 |', '|---|---:|---:|---|']
        for name, row in result['replay_artifacts'].items():
            lines.append(f'| {name} | {row["nodes"]} | {row["edges"]} | 通过 |')
        lines.append('')
    unchanged = result['baseline_files_unchanged']
    if unchanged:
        lines += [f'原基线及问答文件：{sum(unchanged.values())}/{len(unchanged)} 个与运行前审计哈希一致。', '']
    lines += ['当前完成的是共同抽取与存储重放。assertion 是逐关系断言导出，不代表事件识别已经完成，也不代表 C 组已经取得收益。尚无真实 A/B/C 证据召回或问答效果比较。', '',
        '下一阶段先完成共同事件记录与共同候选记录，再进行 A→B→C 和 C_local→C 的证据召回对照，之后才评估问答。', '',
        '完整核验数据见 [audit.json](audit.json)，实时任务状态见 [progress.json](progress.json)。', '']
    if not complete:
        lines += ['当前结果不完整；缺失 chunk 见核验数据。不要将此结果当作全数据集实验。', '']
    return '\n'.join(lines)


def finalize(name):
    run, _, _ = load_run(name)
    progress = read_json(run/'http_capture/progress.json')
    if (run/'capture.lock').exists() or progress['state'] not in ['complete', 'incomplete']:
        raise ValueError('Capture must finish and release its lock before finalization.')
    result = audit(name, allow_partial=progress['state'] != 'complete')
    if result['complete'] and set(result['replay_artifacts']) != {'baseline', 'paired', 'assertion'}:
        raise ValueError('Extraction is complete but not all three offline graph exports were verified.')
    target = run/'http_capture'
    (target/'REPORT.md').write_text(report_text(result), encoding='utf-8')
    status = run/'STATUS.md'
    content = status.read_text(encoding='utf-8-sig')
    first = content.split('\n', 3)
    outcome = '已完成' if result['complete'] else '未完成'
    line = (f'更新：{datetime.now(timezone.utc).isoformat()}。共同抽取{outcome}：'
            f'{result["captured_chunks"]}/{result["total_chunks"]}；最终核验见 [REPORT.md](http_capture/REPORT.md)。')
    if len(first) == 4:
        content = first[0]+'\n\n'+line+'\n'+first[3]
    else:
        content = '# 当前实验状态\n\n'+line+'\n'
    status.write_text(content, encoding='utf-8')
    write_json(target/'finalization.json', {'state': outcome, 'captured_chunks': result['captured_chunks'],
        'total_chunks': result['total_chunks'], 'report': 'http_capture/REPORT.md',
        'tape_sha256': result['tape_sha256'], 'updated_at_utc': datetime.now(timezone.utc).isoformat()})
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default='lihua-comparison-v1')
    parser.add_argument('--wait', action='store_true', help='Wait for this existing job; never starts/retries model calls.')
    args = parser.parse_args()
    run, _, _ = load_run(args.run)
    target = run/'http_capture'
    if args.wait:
        initial = read_json(target/'progress.json')
        print(f'Waiting for existing capture PID {initial["pid"]}; finalization is offline only.', flush=True)
        while True:
            current = read_json(target/'progress.json')
            if current['state'] in ['complete', 'incomplete'] and not (run/'capture.lock').exists():
                break
            last = datetime.fromisoformat(current['updated_at_utc'])
            if (datetime.now(timezone.utc)-last).total_seconds() > 900:
                write_json(target/'finalization.json', {'state': 'stale_capture_heartbeat',
                    'last_capture_update': current['updated_at_utc'], 'note': 'No completion claimed; inspect the capture process before resuming.'})
                raise SystemExit('Capture heartbeat stale; no final result claimed.')
            time.sleep(15)
    try:
        result = finalize(args.run)
        print(f'Offline verification finished: {result["captured_chunks"]}/{result["total_chunks"]}; report={target/"REPORT.md"}', flush=True)
        raise SystemExit(0 if result['complete'] else 2)
    except (ValueError, OSError) as exc:
        write_json(target/'finalization.json', {'state': 'verification_failed', 'error_type': type(exc).__name__,
            'detail': str(exc), 'updated_at_utc': datetime.now(timezone.utc).isoformat()})
        raise
