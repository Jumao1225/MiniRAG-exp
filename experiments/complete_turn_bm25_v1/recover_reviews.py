"""Resume frozen blind reviews and recover invalid quote formats with exact source IDs."""
import argparse
from pathlib import Path
import time

import paired
from paired import RUN, ROOT, LEGACY, ev, runner, read, sha, write
import finish_indexed_acc as indexed
import indexed_witnesses as iw

POLICY = RUN / 'paired_recovery_protocol.json'
REVIEW_NAMES = ('review_plan.json', 'adjudication_plan.json')


def install():
    paired.protocol(RUN)
    ev.freeze(POLICY, dict(
        code={p.relative_to(ROOT).as_posix(): sha(p) for p in
              [Path(__file__), LEGACY/'finish_indexed_acc.py', LEGACY/'indexed_witnesses.py']},
        decoder='indexed-source-lines-v1',
        scope='Only failed validation of returned receipts; original valid ratings take precedence.',
        max_indexed_attempts=2, rate_limit_cooldowns_seconds=[90, 180]))
    assert all(sha(ROOT / p) == h for p, h in read(POLICY)['code'].items())
    ev.freeze(RUN/'indexed_review_protocol.json', dict(decoder_sha256=sha(LEGACY/'indexed_witnesses.py')))
    indexed.install_decoder()
    runner.protocol = paired.protocol
    original = ev.review_payload

    def payload(*args, **kwargs):
        value = original(*args, **kwargs)
        value['max_tokens'] = 8192
        return value

    ev.review_payload = payload


def dispatch(name):
    for cooldown in (90, 180, None):
        try:
            paired.dispatch(name)
            return
        except runner.StageIncompleteError:
            return
        except RuntimeError as exc:
            if cooldown is None or 'Persistent HTTP429' not in str(exc):
                raise
            print(f'Rate limit, resuming remaining jobs after {cooldown}s.', flush=True)
            time.sleep(cooldown)


def recover(name, send):
    plan = read(RUN / name)
    index_file = RUN / 'review_repair_index.json'
    index = read(index_file) if index_file.exists() else {}
    rubric = read(ROOT/'experiments/qa_blind_review_20261018/rubric.json')
    for round_no in (1, 2):
        jobs = []
        for job in plan['jobs']:
            key = job['payload_sha256']
            receipt_path = RUN / job['response_subdir'] / (key+'.json')
            if not receipt_path.exists():
                continue
            packet = read(RUN/'masked_review/cases'/(job['case_id']+'.json'))
            try:
                if ev.load_rating(RUN, job, packet) is not None:
                    continue
            except (ValueError, KeyError, TypeError):
                pass
            history = index.setdefault(key, [])
            if len(history) < round_no:
                if round_no > 1:
                    previous = history[-1]
                    if not (RUN/previous['response_subdir']/(previous['payload_sha256']+'.json')).exists():
                        continue
                prior = None
                if job['reviewer'] == 'adjudication':
                    import json
                    prior = json.loads(job['payload']['messages'][1]['content'])['disputed_reviews']
                payload = iw.payload(packet, rubric, runner.MODEL, job['reviewer'], round_no, prior)
                history.append(dict(case_id=job['case_id'], reviewer=job['reviewer'],
                                    kind='indexed_repair', response_subdir='indexed_reviews',
                                    payload=payload, payload_sha256=ev.digest(payload),
                                    rating_format='indexed-source-lines-v1'))
            jobs.append(history[round_no-1])
        if not jobs:
            continue
        write(index_file, index)
        repair = f'{name.removesuffix(".json")}_indexed_{round_no}.json'
        write(RUN/repair, dict(jobs=jobs))
        print(f'{repair}: {len(jobs)} invalid-format cases to recover', flush=True)
        if send:
            dispatch(repair)
        else:
            break


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--send', action='store_true')
    args = p.parse_args()
    install()
    if args.send:
        dispatch(REVIEW_NAMES[0])
    recover(REVIEW_NAMES[0], args.send)
    ev.summarize(RUN)
    if args.send:
        dispatch(REVIEW_NAMES[1])
        recover(REVIEW_NAMES[1], True)
    paired.finish(ev.summarize(RUN))


if __name__ == '__main__':
    main()
