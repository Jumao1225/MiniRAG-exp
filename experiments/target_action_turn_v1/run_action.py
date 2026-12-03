"""Compare two orders over identical original-Sources complete-turn candidates."""
import argparse
from pathlib import Path
import socket
import sys

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / 'coverage_reply_v1'))
from run_offline import ROOT, LI, LEGACY, MARKER, pack, read, render_units, tokenizer_and_prompt, write
from grounded_turn_graph import STAMP, cover
from grounded_turn_graph_v2 import TurnGraph
from action import TASK, judge

DEV = {'89', '81', '105', '91', '474', '170', '104', '100'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('split', choices=['dev', 'check'])
    args = p.parse_args()

    def offline(*args, **kwargs):
        raise RuntimeError('Network forbidden')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
    cache = ROOT / 'LiHua-World-bge-m3'
    graph = TurnGraph(read(cache / 'kv_store_full_docs.json'),
                      read(cache / 'kv_store_text_chunks.json'))
    queries = read(LI / 'typed_join_acc_v1/queries.json')
    encoder, prompt = tokenizer_and_prompt()
    results = {}
    for q in queries:
        qid, question = str(q['id']), q['question']
        if (qid in DEV) != (args.split == 'dev'):
            continue
        if not TASK.match(question):
            if args.split == 'dev':
                results[qid] = dict(question=question, status='out_of_scope')
            continue
        # Use the legacy actor and lexical query terms. "When" is a task marker.
        normalized = 'What' + question.lstrip()[4:]
        parsed = graph.query(normalized)
        assert parsed['enabled'] and parsed['actor_key'] == 'lihua'
        legacy = read(LEGACY / 'runs/unifiedv1/contexts' / f'{qid}.json')
        original = read(LEGACY / 'runs/unifiedv1/traces' / f'{qid}.json')['DirectOnly']
        fallback = legacy['methods']['B']['context']
        ids = legacy['methods']['B']['selected_chunk_ids']
        sources = MARKER + fallback.split(MARKER, 1)[1]
        allowed = set(ids)
        visible = {did: [s for s in spans if s['chunk_id'] in allowed]
                   for did, spans in graph.doc_segments.items()}

        def render(units):
            return render_units(units, sources, ids)

        q_tokens = len(encoder.encode(question, disallowed_special=()))

        def count(context):
            formatted = prompt.format(context_data=context, response_type='Multiple Paragraphs')
            return q_tokens + len(encoder.encode(formatted, disallowed_special=()))

        def check(result):
            context, selected = result['context'], result['selected']
            assert MARKER + context.split(MARKER, 1)[1] == sources
            assert len(selected) == len({u['answer_turn_id'] for u in selected}) <= 3
            assert context == (render(selected) if selected else fallback)
            assert count(context) <= legacy['budget']

        ranked = []
        for tid in graph.speaker_turns[parsed['actor_key']]:
            t = graph.turns[tid]
            if not t['body'] or len(t['body']) > 900:
                continue
            chunks = cover(visible[t['doc_id']], t['start'], t['body_end'])
            if chunks is None:
                continue
            doc = graph.docs[t['doc_id']]['content']
            assert doc[t['body_start']:t['body_end']] == t['body']
            assert set(chunks) <= allowed
            member = dict(turn_id=tid, doc_id=t['doc_id'], speaker=t['speaker'],
                          start=t['body_start'], end=t['body_end'], quote=t['body'],
                          required_chunks=chunks)
            unit = dict(id='direct-'+tid, kind='direct', answer_turn_id=tid, members=[member])
            label = judge(question, t['body'])
            for hit in label['evidence']:
                start, end = hit['span']
                assert t['body'][start:end] == hit['text']
                hit['document_span'] = [t['body_start'] + start, t['body_start'] + end]
            time_header = STAMP.match(doc)
            time_visible = bool(time_header and cover(visible[t['doc_id']], 0, time_header.end()))
            ranked.append(dict(unit=unit, score=graph.bm25(t['body'], parsed['terms']),
                               judgement=label, utterance_time=t['utterance_time'] if time_visible else None,
                               time_basis='document_message_timestamp' if time_visible else None))
        ranked.sort(key=lambda r: (-r['score'], r['unit']['id']))
        action_rank = sorted(ranked, key=lambda r: not r['judgement']['matched'])

        def choose(order):
            result = pack([r['unit'] for r in order], render, count, legacy['budget'], fallback)
            check(result)
            selected = [u['id'] for u in result['selected']]
            return dict(selected=selected, context=result['context'], tokens=count(result['context']),
                        attempts=result['attempts'],
                        matched=sum(r['unit']['id'] in selected and r['judgement']['matched']
                                    for r in order))

        check(original)
        assert original['context'] == legacy['methods']['DirectOnly']['context']
        assert count(original['context']) == legacy['methods']['DirectOnly']['prompt_tokens']
        old, new = choose(ranked), choose(action_rank)
        results[qid] = dict(question=question, status='in_scope', sources=ids, budget=legacy['budget'],
                            terms=parsed['terms'], original_direct_selected=len(original['selected']),
                            candidates=ranked, relevance=old, action=new,
                            context_changed=old['context'] != new['context'])
    path = BASE / 'runs' / args.split
    path.mkdir(parents=True, exist_ok=False)
    write(path / 'results.json', results)
    print({qid: (r['status'] if r['status'] != 'in_scope' else
                 (len(r['candidates']), r['relevance']['matched'], r['action']['matched'], r['context_changed']))
           for qid, r in results.items()})


if __name__ == '__main__':
    main()
