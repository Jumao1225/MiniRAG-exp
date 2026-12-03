"""Bounded review-only completion after a length-truncated initial review."""
from __future__ import annotations
import argparse
import copy
import os
import sys
sys.dont_write_bytecode = True
import source_scope_acc as trial
import source_scope_io as io


def dispatch_bounded(run, name, total_cap=9):
    """Do not multiply a persistent transport failure by format-recovery rounds."""
    app = trial.app
    remaining = []
    for job in app.ev.read(run / name)['jobs']:
        if app.ev.valid_receipt(run / job.get('response_subdir', 'responses') /
                (job['payload_sha256'] + '.json'), job) is not None:
            continue
        count = app.runner.attempt_count(run, name, job['payload_sha256'])
        if count >= total_cap:
            raise RuntimeError(f'{total_cap} total attempts exhausted for a review payload; external recovery required')
        remaining.append(total_cap - count)
    if not remaining:
        return
    retries = min(2, min(remaining) - 1)
    app.state(run, 'dispatch', plan=name, transport_total_cap_per_payload=total_cap)
    try:
        app.runner.dispatch(run, name, True, retries, retries, retries, 12)
    except app.runner.StageIncompleteError:
        failures = app.ev.read(run / 'failures' / name)['jobs']
        for failure in failures:
            receipt = app.ev.read(run / failure['receipt'])
            if receipt.get('finish_reason') != 'length':
                raise RuntimeError('Review transport still failing after bounded attempts; no automatic outer-loop retry') from None
        # A definite length finish can advance to the next registered format round.
        return


def register_length_recovery(run):
    app = trial.app
    index = app.ev.read(run / 'review_repair_index.json')
    changed = []
    for job in app.ev.read(run / 'review_plan.json')['jobs']:
        packet = app.ev.read(run / 'masked_review/cases' / (job['case_id'] + '.json'))
        try:
            if app.ev.load_rating(run, job, packet) is not None:
                continue
        except (ValueError, KeyError, TypeError):
            pass
        history = index.get(job['payload_sha256'], [])
        formatted = [x for x in history if x.get('rating_format') == 'indexed-source-lines-v1']
        if not formatted or not formatted[-1].get('prospective_initial'):
            continue
        previous = formatted[-1]
        attempt = run / 'attempts/indexed_initial_plan' / (previous['payload_sha256'] + '.json')
        receipt = app.ev.read(attempt)
        assert receipt['status'] == 'failed' and receipt.get('finish_reason') == 'length'
        assert len(formatted) < 3
        payload = copy.deepcopy(previous['payload'])
        assert payload['max_tokens'] == 8192
        payload['max_tokens'] = 16384
        replacement = dict(case_id=job['case_id'], reviewer=job['reviewer'],
            kind='indexed_review_' + job['reviewer'], response_subdir='indexed_reviews',
            rating_format='indexed-source-lines-v1', original_payload_sha256=job['payload_sha256'],
            indexed_recovery_round=len(formatted) + 1, payload=payload,
            payload_sha256=app.ev.digest(payload))
        index[job['payload_sha256']].append(replacement)
        changed.append(dict(case_id=job['case_id'], previous_sha256=previous['payload_sha256'],
            replacement_sha256=replacement['payload_sha256'], messages_byte_identical=True,
            max_tokens_before=8192, max_tokens_after=16384))
    app.ev.write(run / 'review_repair_index.json', index)
    if changed:
        app.ev.freeze(run / 'protocol_history/initial_length_review_recovery_v1.json', dict(
            reason='Initial review transport stopped after bounded attempts with reasoning-only length finish.',
            policy='Existing indexed recovery raises review cap to16384 after a recorded length finish; at most3 indexed format rounds and2 validation format rounds. Transport retries remain separately recorded.',
            frozen_generation_and_rubric_unchanged=True, previous_receipts_preserved=True,
            reviewer_messages_unchanged=True, rows=changed,
            recovery_driver_sha256=app.runner.sha(__file__)))
    return changed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--send', action='store_true')
    parser.add_argument('--validation-only', action='store_true')
    args = parser.parse_args()
    app = trial.app
    io.install(app)
    trial.configure()
    app.indexed.install_decoder()
    run = trial.OUT
    lock = run / 'worker_lock.json'
    if lock.exists():
        prior = app.ev.read(lock)
        try:
            process = app.psutil.Process(prior['pid'])
            if abs(process.create_time() - prior['create_time']) < 0.01:
                raise RuntimeError('An existing source-scope worker is running')
        except app.psutil.NoSuchProcess:
            pass
    app.ev.write(lock, dict(pid=os.getpid(), create_time=app.psutil.Process().create_time()))
    try:
        app.protocol(run)
        for job in app.ev.read(run / 'generation_plan.json')['jobs']:
            assert app.ev.valid_receipt(run / 'responses' / (job['payload_sha256'] + '.json'), job) is not None
        changed = register_length_recovery(run)
        print(dict(review_cap_migrations=changed, generation_to_send=0, send=args.send), flush=True)
        for step in range(3 if args.validation_only else 9):
            result = app.summarize(run)
            if trial.publish(run, result):
                trial.finish(run)
                return
            if args.validation_only:
                if step == 2:
                    raise RuntimeError('Validation fallback incomplete after bounded attempts')
                jobs = app.recovery.prepare_validation_recovery(run)
                name = 'validation_repair_plan.json'
            else:
                done, jobs = app.indexed.prepare(run)
                if done:
                    trial.finish(run)
                    return
                name = 'indexed_repair_plan.json'
                if not jobs:
                    jobs = app.recovery.prepare_validation_recovery(run)
                    name = 'validation_repair_plan.json'
            if not jobs:
                raise RuntimeError('Bounded recovery exhausted; no fabricated final score')
            if not args.send:
                app.state(run, 'review_recovery_prepared_not_sent', pending_requests=len(jobs), plan=name)
                return
            dispatch_bounded(run, name, total_cap=2 if args.validation_only else 9)
        raise RuntimeError('Bounded recovery incomplete')
    except Exception as exc:
        app.state(run, 'stopped', error=str(exc), final_scores=None)
        raise
    finally:
        if lock.exists() and app.ev.read(lock).get('pid') == os.getpid():
            lock.unlink()


if __name__ == '__main__':
    main()
