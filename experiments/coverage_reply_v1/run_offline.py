"""Offline replay of frozen ReplyOnly inputs and CoverageReply comparison."""

import argparse
from collections import Counter
from functools import cache
import socket
import sys

from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
LEGACY = BASE.parent / 'dynamic_fusion_control_20261028'
sys.path.insert(0, str(LEGACY))

from run_unified import LI, read, sha, write, tokenizer_and_prompt
from grounded_turn_graph import align_chunk, cover
from unified_units import pack, render_units
from selector import candidate_matches, question_objects, select

MARKER = '-----Sources-----'


def reply_groups(candidates, turns):
    def member(turn_id, quote, start, end, chunks):
        turn = turns[turn_id]
        return dict(turn_id=turn_id, doc_id=turn['doc_id'], speaker=turn['speaker'],
                    speaker_status=turn['speaker_status'], header_start=turn['start'],
                    header_end=turn['header_end'], start=start, end=end,
                    quote=quote, required_chunks=chunks)

    groups = []
    for rank, row in enumerate(candidates, 1):
        chunks = row['required_chunks']
        members = [member(a['turn_id'], a['quote'], *a['span'], chunks)
                   for a in row['topic_witness']['anchors']]
        members.extend([
            member(row['question_turn_id'], row['question_quote'], *row['question_span'], chunks),
            member(row['reply_turn_id'], row['reply_quote'], *row['reply_span'], chunks),
        ])
        groups.append(dict(id=row['id'], kind='reply', answer_turn_id=row['reply_turn_id'],
                           rank=rank, members=members))
    assert len({group['id'] for group in groups}) == len(groups)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default='v1', choices=['v1', 'replay'])
    parser.add_argument('--baseline-only', action='store_true')
    args = parser.parse_args()

    def offline(*args, **kwargs):
        raise RuntimeError('Network forbidden')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
    inputs = {}

    def load(path):
        inputs[path.relative_to(ROOT).as_posix()] = sha(path)
        return read(path)

    # Explicit input inventory. Historical contexts and traces are baseline fixtures only.
    queries = load(LI / 'typed_join_acc_v1/queries.json')
    turns = load(LI / 'turn_binding_v2/source_graph.json')['turns']
    docs = load(ROOT / 'LiHua-World-bge-m3/kv_store_full_docs.json')
    chunks = load(ROOT / 'LiHua-World-bge-m3/kv_store_text_chunks.json')
    encoder, prompt = tokenizer_and_prompt()
    replyv2 = LEGACY / 'runs/replyv2'
    unified = LEGACY / 'runs/unifiedv1'

    @cache
    def chunk_spans(cid, doc_id):
        assert chunks[cid]['full_doc_id'] == doc_id
        return [dict(start=s['doc_start'], end=s['doc_end'], chunk_id=cid)
                for s in align_chunk(cid, chunks[cid], docs[doc_id]['content'])['segments']]

    def verify_members(groups, ids):
        for group in groups:
            for member in group['members']:
                doc_id = member['doc_id']
                doc = docs[doc_id]['content']
                assert doc[member['start']:member['end']] == member['quote']
                assert member['speaker_status'] == 'confirmed_raw_header'
                assert set(member['required_chunks']) <= set(ids)
                spans = [s for cid in member['required_chunks'] for s in chunk_spans(cid, doc_id)]
                end = max(member['end'], member['header_end'])
                assert cover(spans, member['header_start'], end) is not None

    out = BASE / 'runs' / args.run
    if not args.baseline_only:
        out.mkdir(parents=True, exist_ok=False)
    totals = Counter(queries=len(queries))
    assert len(queries) == len({q['id'] for q in queries}) == 637
    for q in queries:
        qid, question = str(q['id']), q['question']
        saved = load(replyv2 / 'contexts' / f'{qid}.json')
        fallback = saved['methods']['B']['context']
        budget = saved['budget']
        ids = saved['methods']['B']['selected_chunk_ids']
        sources = MARKER + fallback.split(MARKER, 1)[1]
        groups = reply_groups(load(replyv2 / 'traces' / f'{qid}.json')['candidates'], turns)
        historical = load(unified / 'contexts' / f'{qid}.json')
        historical_trace = load(unified / 'traces' / f'{qid}.json')['ReplyOnly']
        assert (question, budget) == (historical['question'], historical['budget'])
        question_tokens = len(encoder.encode(question, disallowed_special=()))

        def render(selected):
            return render_units(selected, sources, ids)

        @cache
        def count(context):
            formatted = prompt.format(context_data=context, response_type='Multiple Paragraphs')
            return len(encoder.encode(formatted, disallowed_special=())) + question_tokens

        baseline = pack(groups, render, count, budget, fallback)
        assert baseline == historical_trace, qid
        old = historical['methods']['ReplyOnly']
        assert baseline['context'] == old['context']
        assert count(old['context']) == old['prompt_tokens'] <= budget
        assert ids == old['selected_chunk_ids']
        totals['baseline_verified'] += 1
        if args.baseline_only:
            continue

        verify_members(groups, ids)
        objects = question_objects(question)
        matches = {g['id']: candidate_matches(g, objects) for g in groups}
        coverage = {gid: {m['object'] for m in hits} for gid, hits in matches.items()}
        enabled = len(objects) >= 2 and any(coverage.values())
        new = select(groups, objects, coverage, render, count, budget, fallback)
        if not enabled:
            assert new == baseline
        methods = {}
        for name, result in [('ReplyOnly', baseline), ('CoverageReply', new)]:
            selected, context = result['selected'], result['context']
            group_ids = [g['id'] for g in selected]
            assert len(selected) == len({g['answer_turn_id'] for g in selected}) <= 3
            assert all(g in groups for g in selected)
            assert context == (render(selected) if selected else fallback)
            assert MARKER + context.split(MARKER, 1)[1] == sources
            tokens = count(context)
            assert tokens <= budget
            covered = sorted(set().union(*(coverage[gid] for gid in group_ids)))
            methods[name] = dict(selected_ids=group_ids, context=context, prompt_tokens=tokens,
                                 covered_objects=covered, coverage_count=len(covered),
                                 attempts=result['attempts'], fallback=not selected)
        before, after = methods.values()
        delta = after['coverage_count'] - before['coverage_count']
        changed = set(before['selected_ids']) != set(after['selected_ids'])
        order_changed = before['selected_ids'] != after['selected_ids']
        context_changed = before['context'] != after['context']
        totals.update(dict(multi_object=len(objects) >= 2, enabled=enabled,
                           group_set_changed=changed, selection_order_changed=order_changed,
                           order_only=order_changed and not changed, context_changed=context_changed,
                           coverage_increased=delta > 0, coverage_decreased=delta < 0,
                           coverage_unchanged=delta == 0, fallback=after['fallback']))
        write(out / 'questions' / f'{qid}.json', dict(
            qid=qid, question=question, objects=objects, budget=budget,
            enabled=enabled, selected_chunk_ids=ids, group_set_changed=changed,
            selection_order_changed=order_changed, context_changed=context_changed, coverage_delta=delta,
            candidates=[dict(group=g, covered_objects=sorted(coverage[g['id']]),
                             matches=matches[g['id']]) for g in groups], methods=methods))

    assert all(sha(ROOT / path) == digest for path, digest in inputs.items())
    if not args.baseline_only:
        write(out / 'input_seal.json', dict(input_sha256=inputs))
        write(out / 'summary.json', dict(totals, network_calls=0, new_answers=0))
    print(dict(totals))


if __name__ == '__main__':
    main()
