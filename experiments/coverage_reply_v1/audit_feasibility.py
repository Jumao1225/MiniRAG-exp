"""Audit frozen ReplyOnly candidates with single-slot substitutions."""

from collections import Counter
from random import Random
import socket

from run_offline import BASE, MARKER, read, render_units, tokenizer_and_prompt, write

SEED = 42


def main():
    def offline(*args, **kwargs):
        raise RuntimeError('Network forbidden')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
    encoder, prompt = tokenizer_and_prompt()

    def tokens(text):
        return len(encoder.encode(text, disallowed_special=()))

    distribution = Counter()
    rows = []
    samples = {}
    files = sorted((BASE / 'runs/v1/questions').glob('*.json'), key=lambda p: int(p.stem))
    assert len(files) == 637
    for path in files:
        row = read(path)
        groups = {c['group']['id']: c['group'] for c in row['candidates']}
        baseline = row['methods']['ReplyOnly']
        selected = [groups[gid] for gid in baseline['selected_ids']]
        bucket = '0' if not groups else '1-3' if len(groups) <= 3 else '>3'
        distribution[bucket, len(selected)] += 1
        unselected = [group for gid, group in groups.items() if gid not in baseline['selected_ids']]
        if not unselected:
            continue

        sources = MARKER + baseline['context'].split(MARKER, 1)[1]
        question_tokens = tokens(row['question'])

        def count(context):
            return tokens(prompt.format(context_data=context,
                                        response_type='Multiple Paragraphs')) + question_tokens

        assert count(baseline['context']) == baseline['prompt_tokens'] <= row['budget']
        if selected:
            assert render_units(selected, sources, row['selected_chunk_ids']) == baseline['context']
        attempts = []
        for group in unselected:
            for slot, removed in enumerate(selected):
                trial = selected.copy()
                trial[slot] = group
                attempt = dict(incoming=group['id'], outgoing=removed['id'], slot=slot + 1,
                               duplicate_reply=len({g['answer_turn_id'] for g in trial}) != len(trial))
                if not attempt['duplicate_reply']:
                    context = render_units(trial, sources, row['selected_chunk_ids'])
                    assert MARKER + context.split(MARKER, 1)[1] == sources
                    attempt['tokens'] = count(context)
                    attempt['fit'] = attempt['tokens'] <= row['budget']
                attempts.append(attempt)
        feasible = [attempt for attempt in attempts if attempt.get('fit')]
        rows.append(dict(qid=row['qid'], candidates=len(groups), selected=len(selected),
                         unselected=len(unselected), budget=row['budget'], attempts=attempts))
        if feasible:
            samples[row['qid']] = dict(
                question=row['question'], budget=row['budget'], baseline_tokens=baseline['prompt_tokens'],
                selected=selected, feasible=feasible,
                alternatives=[g for g in unselected if any(a['incoming'] == g['id'] for a in feasible)])

    ids = Random(SEED).sample(list(samples), min(10, len(samples)))
    result = dict(
        queries=len(files),
        distribution={b: [distribution[b, n] for n in range(4)] for b in ('0', '1-3', '>3')},
        with_unselected=len(rows), with_unselected_and_selected=sum(r['selected'] > 0 for r in rows),
        with_feasible_replacement=len(samples),
        feasible_by_candidate_bucket=dict(Counter('1-3' if r['candidates'] <= 3 else '>3'
                                                  for r in rows if r['qid'] in samples)),
        seed=SEED, sample_ids=ids)
    out = BASE / 'runs/feasibility'
    out.mkdir(parents=True, exist_ok=False)
    write(out / 'audit.json', dict(summary=result, questions=rows))
    write(out / 'sample.json', {qid: samples[qid] for qid in ids})
    print(result)


if __name__ == '__main__':
    main()
