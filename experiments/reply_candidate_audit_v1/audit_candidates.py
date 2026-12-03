"""Replay ReplyV2 candidate construction and audit single-gate alternatives offline."""

from collections import Counter, defaultdict
from functools import cache
from pathlib import Path
from random import Random
import re
import socket
import sys

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / 'coverage_reply_v1'))
from run_offline import (ROOT, LI, LEGACY, MARKER, pack, read, render_units,
                         reply_groups, tokenizer_and_prompt, write)
from grounded_turn_graph import STOP, cover, words
from grounded_turn_graph_v2 import TurnGraph
from reply_groups import eligible, relation_terms, score_pair
from topic_anchor import locate

STAGES = ('actor', 'adjacent_other_confirmed', 'question_mark', 'length_900',
          'sources', 'topic_anchor', 'positive_score')


def make_candidate(prev, reply, topic, required, score):
    return dict(id='reply-'+reply['id'], doc_id=reply['doc_id'],
                question_turn_id=prev['id'], reply_turn_id=reply['id'],
                question_speaker=prev['speaker'], reply_speaker=reply['speaker'],
                question_quote=prev['body'], reply_quote=reply['body'],
                question_span=[prev['body_start'], prev['body_end']],
                reply_span=[reply['body_start'], reply['body_end']],
                topic_witness=topic, required_chunks=required, score=score,
                status='adjacent_candidate_semantic_relation_unverified')


def inspect(graph, question, ids, allow_when_did=False):
    parsed = graph.query(question)
    if allow_when_did and parsed['reason'] == 'not_single_fact_role_question':
        # Reuse the existing did + explicit speaker parsing and stopword handling.
        normalized = re.sub(r'^(\s*)When(?=\s+did\b)', r'\1What', question, flags=re.I)
        if normalized != question:
            parsed = graph.query(normalized)
    terms = relation_terms(graph, question, parsed) if parsed['enabled'] else []
    # For parser-disabled questions, lexical overlap is diagnostic only.
    diagnostic_terms = terms or sorted(set(words(question)) - STOP)
    allowed = set(ids)
    by_doc = defaultdict(list)
    for cid in ids:
        by_doc[graph.chunks[cid]['full_doc_id']].append(cid)
    spans = {did: [s for s in graph.doc_segments[did] if s['chunk_id'] in allowed]
             for did in by_doc}
    funnel = Counter()
    old, visible = [], []
    for reply in graph.turns.values():
        prev = graph.turns.get(reply['previous_turn_id'])
        actor = bool(terms and reply['speaker_key'] == parsed['actor_key'])
        adjacent = bool(prev and prev['speaker_status'] == reply['speaker_status'] == 'confirmed_raw_header'
                        and prev['speaker_key'] != reply['speaker_key']
                        and prev['doc_id'] == reply['doc_id'] and prev['end'] == reply['start'])
        mark = bool(prev and '?' in prev['body'])
        length = bool(prev and len(prev['body']) <= 900 and len(reply['body']) <= 900)
        assert eligible(prev, reply) == (adjacent and mark and length)
        checks = (actor, adjacent, mark, length)
        for name, passed in zip(STAGES, checks):
            if not passed:
                break
            funnel[name] += 1
        span = spans.get(reply['doc_id'], [])
        full = cover(span, reply['start'], reply['body_end']) if span else None
        pair_cover = cover(span, prev['start'], reply['body_end']) if full and prev else None
        if all(checks) and pair_cover is not None:
            funnel['sources'] += 1
        if all(checks) and pair_cover is not None:
            topic = locate(graph, prev, reply, question, ids)
            if topic is not None:
                funnel['topic_anchor'] += 1
                score = score_pair(graph, prev, reply, terms)
                if score > 0:
                    required = list(dict.fromkeys(pair_cover + topic['required_chunks']))
                    candidate = make_candidate(prev, reply, topic, required, score)
                    funnel['positive_score'] += 1
                    old.append(candidate)
        if full and reply['speaker_status'] == 'confirmed_raw_header':
            if terms and not actor:
                continue
            score = graph.bm25(reply['body'], diagnostic_terms)
            if score <= 0:
                continue
            gate = next((stage for stage, ok in zip(STAGES, checks) if not ok), None)
            if not parsed['enabled']:
                gate = 'parse'
            elif not terms:
                gate = 'relation_terms'
            elif gate is None:
                gate = ('sources' if pair_cover is None else
                        'topic_anchor' if locate(graph, prev, reply, question, ids) is None else
                        'positive_score')
            visible.append(dict(gate=gate, score=score, reply=reply,
                                previous=prev if pair_cover is not None else None,
                                required_chunks=full))
    rank = lambda g: (-g['score'], g['id'])
    return parsed, terms, dict(funnel), sorted(old, key=rank), sorted(visible, key=lambda v: -v['score'])


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--expand-when-did', action='store_true')
    args = parser.parse_args()

    def offline(*args, **kwargs):
        raise RuntimeError('Network forbidden')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
    source = ROOT / 'LiHua-World-bge-m3'
    graph = TurnGraph(read(source / 'kv_store_full_docs.json'),
                      read(source / 'kv_store_text_chunks.json'))
    queries = read(LI / 'typed_join_acc_v1/queries.json')
    if args.expand_when_did:
        encoder, prompt = tokenizer_and_prompt()
    rows, pool, changes = {}, {}, {}
    for q in queries:
        qid, question = str(q['id']), q['question']
        historical = read(LEGACY / 'runs/replyv2/traces' / f'{qid}.json')
        fixed = read(BASE.parent / 'coverage_reply_v1/runs/v1/questions' / f'{qid}.json')
        ids = fixed['selected_chunk_ids']
        parsed, terms, funnel, old, visible = inspect(graph, question, ids)
        assert (parsed, terms, old) == (historical['parsed'], historical['relation_terms'],
                                        historical['candidates']), qid
        first_empty = ('parse' if not parsed['enabled'] else 'relation_terms' if not terms
                       else next((s for s in STAGES if not funnel.get(s)), None))
        rows[qid] = dict(parsed=parsed, terms=terms, funnel={s:funnel.get(s, 0) for s in STAGES},
                         old=len(old), first_empty=first_empty, visible_hits=len(visible))
        if not old and visible:
            pool[qid] = dict(question=question, first_empty=first_empty, top_hit=visible[0])
        if (not args.expand_when_did or parsed['reason'] != 'not_single_fact_role_question'
                or not re.match(r'^\s*When\s+did\b', question, re.I)):
            continue
        new_parsed, new_terms, new_funnel, additions, _ = inspect(graph, question, ids, allow_when_did=True)
        assert not old
        if not additions:
            continue
        baseline = fixed['methods']['ReplyOnly']
        sources = MARKER + baseline['context'].split(MARKER, 1)[1]
        render = lambda groups: render_units(groups, sources, ids)
        q_tokens = len(encoder.encode(question, disallowed_special=()))

        @cache
        def count(context):
            text = prompt.format(context_data=context, response_type='Multiple Paragraphs')
            return q_tokens + len(encoder.encode(text, disallowed_special=()))

        fallback = read(LEGACY / 'runs/replyv2/contexts' / f'{qid}.json')['methods']['B']['context']
        budget = fixed['budget']
        before = pack(reply_groups(old, graph.turns), render, count, budget, fallback)
        assert before['context'] == baseline['context']
        candidates = sorted(old + additions, key=lambda g: (-g['score'], g['id']))
        new = pack(reply_groups(candidates, graph.turns), render, count, budget, fallback)
        tokens = count(new['context'])
        assert tokens <= budget and MARKER + new['context'].split(MARKER, 1)[1] == sources
        assert len(new['selected']) == len({g['answer_turn_id'] for g in new['selected']}) <= 3
        for g in additions:
            doc = graph.docs[g['doc_id']]['content']
            assert doc[slice(*g['question_span'])] == g['question_quote']
            assert doc[slice(*g['reply_span'])] == g['reply_quote']
        added_ids = {g['id'] for g in additions}
        changes[qid] = dict(question=question, old_candidates=len(old), added=additions, parsed=new_parsed,
                            terms=new_terms, funnel=new_funnel,
                            old_selected=baseline['selected_ids'],
                            selected=[g['id'] for g in new['selected']],
                            selected_added=[g['id'] for g in new['selected'] if g['id'] in added_ids],
                            budget=budget, tokens=tokens, old_tokens=baseline['prompt_tokens'],
                            changed=new['context'] != baseline['context'], attempts=new['attempts'])

    assert len(rows) == 637
    out = BASE / 'runs' / ('when_did' if args.expand_when_did else 'diagnostic')
    out.mkdir(parents=True, exist_ok=False)
    summary = dict(queries=len(rows), empty=sum(not r['old'] for r in rows.values()),
                   first_empty=dict(Counter(r['first_empty'] for r in rows.values() if r['first_empty'])),
                   parse_reasons=dict(Counter(r['parsed']['reason'] for r in rows.values())),
                   funnel_totals={s:sum(r['funnel'][s] for r in rows.values()) for s in STAGES},
                   empty_with_visible_hits=len(pool), seed=42, network_calls=0)
    if args.expand_when_did:
        affected = [qid for qid, row in changes.items() if row['selected_added']]
        sample_ids = Random(42).sample(affected, min(10, len(affected)))
        summary.update(added_questions=len(changes), added_groups=sum(len(r['added']) for r in changes.values()),
                       rescued_empty=sum(not r['old_candidates'] for r in changes.values()),
                       context_changed=sum(r['changed'] for r in changes.values()),
                       selected_additions_questions=len(affected), sample_ids=sample_ids)
        write(out / 'changes.json', changes)
        write(out / 'sample.json', {qid:changes[qid] for qid in sample_ids})
    else:
        sample_ids = Random(42).sample(list(pool), min(10, len(pool)))
        summary['sample_ids'] = sample_ids
        write(out / 'sample.json', {qid:pool[qid] for qid in sample_ids})
        write(out / 'funnel.json', rows)
    write(out / 'summary.json', summary)
    print(summary)


if __name__ == '__main__':
    main()
