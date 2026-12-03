"""Label-free same-source complete-turn selection and sample freeze."""
from collections import Counter
from pathlib import Path
import random
import re
import socket
import sys

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / 'coverage_reply_v1'))
from run_offline import ROOT, LI, LEGACY, MARKER, pack, read, render_units, sha, tokenizer_and_prompt, write
from grounded_turn_graph import cover
from grounded_turn_graph_v2 import TurnGraph

OUT = BASE / 'runs/v1'
SEED = 42
METHODS = ('ReplyOnly', 'CompleteTurn')


def main():
    def offline(*args, **kwargs):
        raise RuntimeError('Network forbidden')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
    source = ROOT / 'LiHua-World-bge-m3'
    graph = TurnGraph(read(source / 'kv_store_full_docs.json'),
                      read(source / 'kv_store_text_chunks.json'))
    queries = read(LI / 'typed_join_acc_v1/queries.json')
    encoder, prompt = tokenizer_and_prompt()
    OUT.mkdir(parents=True, exist_ok=False)
    rows, changed, hashes = {}, [], {}
    for q in queries:
        qid, question = str(q['id']), q['question']
        fixture = read(LEGACY / 'runs/unifiedv1/contexts' / f'{qid}.json')
        assert fixture['question'] == question
        b, baseline = (fixture['methods'][k] for k in ('B', 'ReplyOnly'))
        ids = b['selected_chunk_ids']
        allowed = set(ids)
        sources = MARKER + b['context'].split(MARKER, 1)[1]
        budget = fixture['budget']
        question_tokens = len(encoder.encode(question, disallowed_special=()))

        def count(context):
            text = prompt.format(context_data=context, response_type='Multiple Paragraphs')
            return len(encoder.encode(text, disallowed_special=())) + question_tokens

        assert ids == baseline['selected_chunk_ids']
        assert MARKER + baseline['context'].split(MARKER, 1)[1] == sources
        assert count(baseline['context']) == baseline['prompt_tokens'] <= budget
        parsed = graph.query(question)
        if parsed['reason'] == 'not_single_fact_role_question':
            normalized = re.sub(r'^(\s*)When(?=\s+(?:did|does)\b)', r'\1What', question, flags=re.I)
            if normalized != question:
                parsed = graph.query(normalized)
        ranked = []
        if parsed['enabled']:
            visible = {did: [s for s in spans if s['chunk_id'] in allowed]
                       for did, spans in graph.doc_segments.items()}
            for tid in graph.speaker_turns[parsed['actor_key']]:
                turn = graph.turns[tid]
                body = turn['body']
                if not body or len(body) > 900:
                    continue
                doc_id = turn['doc_id']
                chunks = cover(visible[doc_id], turn['start'], turn['body_end'])
                if not chunks:
                    continue
                assert graph.docs[doc_id]['content'][turn['body_start']:turn['body_end']] == body
                assert turn['speaker_status'] == 'confirmed_raw_header' and set(chunks) <= allowed
                member = dict(turn_id=tid, doc_id=doc_id, speaker=turn['speaker'],
                              start=turn['body_start'], end=turn['body_end'], quote=body,
                              required_chunks=chunks)
                unit = dict(id='direct-'+tid, kind='direct', answer_turn_id=tid, members=[member])
                ranked.append((graph.bm25(body, parsed['terms']), unit))
        ranked.sort(key=lambda item: (-item[0], item[1]['id']))
        result = pack([unit for _, unit in ranked], lambda units: render_units(units, sources, ids),
                      count, budget, b['context'] if parsed['enabled'] else baseline['context'])
        context = result['context']
        tokens = count(context)
        assert tokens <= budget and MARKER + context.split(MARKER, 1)[1] == sources
        selected = [u['answer_turn_id'] for u in result['selected']]
        assert len(selected) == len(set(selected)) <= 3
        different = context != baseline['context']
        if different:
            changed.append(qid)
        rows[qid] = dict(parsed=parsed, candidate_count=len(ranked), selected=selected,
                         context_changed=different, old_tokens=baseline['prompt_tokens'], tokens=tokens,
                         ranks=[dict(id=u['answer_turn_id'], score=score) for score, u in ranked],
                         attempts=result['attempts'])
        cp = OUT / 'contexts' / f'{qid}.json'
        write(cp, dict(qid=qid, question=question, type=q['type'], budget=budget,
                       methods=dict(ReplyOnly=baseline, CompleteTurn=dict(context=context,
                                    prompt_tokens=tokens, selected_chunk_ids=ids))))
        hashes[cp.relative_to(OUT).as_posix()] = sha(cp)
    assert len(rows) == 637
    sample = random.Random(SEED).sample(sorted(changed, key=int), min(30, len(changed)))
    write(OUT / 'audit.json', rows)
    summary = dict(questions=len(rows), parser_enabled=sum(r['parsed']['enabled'] for r in rows.values()),
                   with_candidates=sum(bool(r['candidate_count']) for r in rows.values()),
                   selected_distribution=dict(Counter(len(r['selected']) for r in rows.values())),
                   changed=len(changed), changed_ids=changed, seed=SEED, sample=sample)
    write(OUT / 'sample.json', summary)
    files = [Path(__file__), BASE / 'PROTOCOL.md', LEGACY / 'unified_units.py',
             ROOT / 'minirag/prompt.py', LI / 'local_stage1.py',
             BASE.parent / 'coverage_reply_v1/run_offline.py',
             source / 'kv_store_full_docs.json', source / 'kv_store_text_chunks.json',
             LI / 'typed_join_acc_v1/queries.json']
    files += [LI / f'grounded_turn_graph{suffix}.py' for suffix in ('', '_v1_1', '_v1_2', '_v2')]
    write(OUT / 'seal.json', dict(code_and_inputs={p.relative_to(ROOT).as_posix():sha(p) for p in files},
                                 outputs={**hashes, 'sample.json':sha(OUT/'sample.json'),
                                          'audit.json':sha(OUT/'audit.json')}))
    print({k:v for k,v in summary.items() if k != 'changed_ids'}, flush=True)


if __name__ == '__main__':
    main()
