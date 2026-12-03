"""Run event-bound, Gold-free G0/G1/G2 selection on all 637 questions, then seal output.

Evaluation is a separate program and cannot influence this run's selections.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import itertools
import os
from pathlib import Path
import re
import socket
import sys
import time
sys.dont_write_bytecode=True
from event_binding_selector import POLICY, SourceGraph, query_slots
from local_stage1 import (ROOT, BASE, CACHE, FROZEN, MONTHS, MONTH_RE,
    canonical, read, sha, digest, write, render, csv_string, tokenizer_and_prompt)


FORBIDDEN=('dataset/LiHua-World/qa','support_mapping','source_audit','development_assertions',
           'evaluation_summary','private_review_key','/responses/','/reviews/')


def run(run_name):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',run_name):
        raise ValueError('Unsafe run name')
    out=BASE/run_name; out.mkdir(exist_ok=False)
    state=dict(pid=os.getpid(),status='running',phase='initialize',started_at=datetime.now(timezone.utc).isoformat(),
               network_calls=0,model_forward_passes=0)
    write(out/'monitor_state.json',state)
    consumed={}
    def public_read(path):
        relative=Path(path).relative_to(ROOT).as_posix()
        assert not any(text in relative for text in FORBIDDEN),f'Forbidden selection input: {relative}'
        consumed[relative]=sha(path)
        return read(path)
    def no_network(*args,**kwargs):
        raise RuntimeError('Network disabled for local selection')
    socket.socket.connect=no_network; socket.create_connection=no_network
    protected=[p for p in CACHE.iterdir() if p.is_file()]
    protected += [ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/prompt.py']
    protected += sorted((FROZEN/'contexts').glob('*.json'))
    before={str(p.relative_to(ROOT)):sha(p) for p in protected}
    wall=time.perf_counter()
    try:
        # Freeze implementation and protocol before any new selection is made.
        code_files=[Path(__file__),BASE/'constraint_selector.py',BASE/'event_binding_selector.py',BASE/'local_stage1.py',BASE/'EVENT_BINDING_PROTOCOL_V2.md']
        freeze=dict(policy=POLICY,code_sha256={str(p.relative_to(ROOT)):sha(p) for p in code_files},
            frozen_at=datetime.now(timezone.utc).isoformat(),post_hoc_development=True,
            no_gold_selection_inputs=True,network_calls=0)
        write(out/'frozen_protocol.json',freeze)
        chunks=public_read(CACHE/'kv_store_text_chunks.json'); docs=public_read(CACHE/'kv_store_full_docs.json')
        queries=public_read(FROZEN/'queries.json')
        assert len(queries)==637 and len({str(q['id']) for q in queries})==637
        graph_started=time.perf_counter(); graph=SourceGraph(chunks,docs)
        graph_seconds=time.perf_counter()-graph_started
        write(out/'source_record_graph.json',graph.export())
        old=public_read(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
        encoder,prompt=tokenizer_and_prompt()
        encode=lambda text:len(encoder.encode(text,disallowed_special=()))
        # Row token counts are globally cached, rather than re-encoding all pool
        # chunks for every query. Every final Prompt is still checked exactly.
        row_cost={cid:[encode(csv_string([[i,row['content']]])) for i in (0,10)] for cid,row in chunks.items()}
        months={cid:int(graph.doc_day[row['full_doc_id']][4:6]) if graph.doc_day[row['full_doc_id']] else None
                for cid,row in chunks.items()}
        rows=[]; phase_cpu={'G1_scan':0.0,'G2_index':0.0}; equality=0
        state.update(phase='selecting',completed=0); write(out/'monitor_state.json',state)
        for number,public in enumerate(queries,1):
            qid=str(public['id']); saved=public_read(FROZEN/'contexts'/f'{qid}.json')
            h3=ROOT/'experiments/h3_selectors/runs/v1/inputs'/f'{qid}.json'
            if h3.exists():
                source=public_read(h3); ce=old[qid]['tinybert']
            else:
                source=public_read(FROZEN/'retrieval_inputs'/f'{qid}.json')
                ce=public_read(FROZEN/'ce_scores'/f'{qid}.json')['scores']
            assert public['question']==saved['question']==source['question']
            pool=[r['chunk_id'] for r in source['global_rank']]
            assert len(pool)==len(set(pool)) and set(pool)==set(ce)
            tie={c:i for i,c in enumerate(pool)}
            tiny=sorted(pool,key=lambda c:(-ce[c],tie[c])); tr={c:i+1 for i,c in enumerate(tiny)}
            gr={c:i+1 for i,c in enumerate(pool)}
            order=sorted(pool,key=lambda c:(-(1/(10+tr[c])+1/(10+gr[c])),tie[c]))
            wanted={MONTHS.index(m.capitalize())+1 for m in MONTH_RE.findall(public['question'])}
            if wanted:
                order.sort(key=lambda c:-int(months[c] in wanted))
            prefix=source['prefix']; budget=saved['budget']
            token_memo={}
            def count(ids):
                key=tuple(ids)
                if key not in token_memo:
                    context=render(prefix,ids,chunks)
                    token_memo[key]=encode(prompt.format(context_data=context,response_type='Multiple Paragraphs'))+encode(public['question'])
                return token_memo[key]
            original=saved['methods']['Hybrid']
            assert digest(original['context'])==original['context_sha256']
            assert render(prefix,original['selected_chunk_ids'],chunks)==original['context']
            assert count(original['selected_chunk_ids'])==original['prompt_tokens']<=budget
            parsed=query_slots(public['question'])
            methods={'G0':dict(selected_chunk_ids=original['selected_chunk_ids'],context=original['context'],
                context_sha256=original['context_sha256'],prompt_tokens=original['prompt_tokens'],
                constraint_used=False,fallback_reason=None)}
            traces={}
            for method,mode in [('G1','scan'),('G2','index')]:
                t=time.process_time()
                if parsed['enabled']:
                    bundles,candidates=graph.bundles(parsed,pool,order,mode)
                else:
                    bundles,candidates=[],[]
                phase_cpu['G1_scan' if method=='G1' else 'G2_index']+=time.process_time()-t
                chosen_group=None
                for bundle in bundles:
                    if count(bundle['chunk_ids'])<=budget:
                        chosen_group=bundle; break
                if chosen_group is None:
                    selected=list(original['selected_chunk_ids'])
                    reason='not_activated' if not parsed['enabled'] else 'no_matched_or_feasible_complete_group'
                else:
                    selected=list(chosen_group['chunk_ids']); used=count(selected); reason=None
                    for cid in order:
                        if len(selected)>=30:
                            break
                        if cid in selected:
                            continue
                        estimate=used+row_cost[cid][int(len(selected)>=10)]
                        if estimate>budget+64:
                            continue
                        if estimate>budget-64:
                            exact=count(selected+[cid])
                            if exact>budget:
                                continue
                            used=exact
                        else:
                            used=estimate
                        selected.append(cid)
                    while count(selected)>budget:
                        assert len(selected)>len(chosen_group['chunk_ids'])
                        selected.pop()
                ctx=render(prefix,selected,chunks); nt=count(selected)
                assert set(selected)<=set(pool) and len(selected)==len(set(selected))<=30 and nt<=budget
                methods[method]=dict(selected_chunk_ids=selected,context=ctx,context_sha256=digest(ctx),
                    prompt_tokens=nt,constraint_used=chosen_group is not None,fallback_reason=reason)
                traces[method]=dict(query_constraints=parsed,slot_candidates=candidates,chosen_group=chosen_group,
                    candidate_access=mode,information='same_raw_source_records_and_frozen_pool',
                    semantic_validity='NOT_ESTABLISHED_BY_LEXICAL_OR_STATUS_HINTS')
            identical=methods['G1']['context_sha256']==methods['G2']['context_sha256']
            assert identical,(qid,'scan_index_disagreement')
            equality+=int(identical)
            record=dict(qid=qid,question=public['question'],type=public['type'],budget=budget,
                candidate_chunk_ids=pool,fallback_original=saved.get('fallback'),methods=methods)
            write(out/'contexts'/f'{qid}.json',record)
            write(out/'traces'/f'{qid}.json',traces)
            rows.append(dict(qid=qid,type=public['type'],budget=budget,activated=parsed['enabled'],
                constraint_used=methods['G2']['constraint_used'],fallback_reason=methods['G2']['fallback_reason'],
                changed=methods['G2']['context_sha256']!=methods['G0']['context_sha256'],
                chunk_set_changed=set(methods['G2']['selected_chunk_ids'])!=set(methods['G0']['selected_chunk_ids']),
                G1_G2_identical=identical,original_fallback=saved.get('fallback'),
                selected_counts={m:len(v['selected_chunk_ids']) for m,v in methods.items()},
                prompt_tokens={m:v['prompt_tokens'] for m,v in methods.items()}))
            if number%100==0:
                state['completed']=number; write(out/'monitor_state.json',state)
                print(f'constraints {number}/637; same-information G1/G2 identical',flush=True)
        assert all(sha(ROOT/p)==h for p,h in before.items()),'Protected input changed'
        assert all(sha(ROOT/p)==h for p,h in consumed.items()),'Selection input changed'
        assert all(sha(ROOT/p)==h for p,h in freeze['code_sha256'].items()),'Frozen implementation changed'
        write(out/'selection_input_manifest.json',dict(input_sha256=consumed,forbidden_paths=FORBIDDEN,
            forbidden_input_reads=0,selection_inputs_unchanged=True,
            direct_helper_reads=['minirag/prompt.py','cached local o200k tokenizer table'],
            note='Hashing protected files is integrity verification; no reference labels or answer files enter selection.'))
        sealed={str(p.relative_to(out)):sha(p) for folder in ['contexts','traces'] for p in sorted((out/folder).glob('*.json'))}
        write(out/'selection_seal.json',dict(status='SEALED_BEFORE_REFERENCE_EVALUATION',files_sha256=sealed,
            created_at=datetime.now(timezone.utc).isoformat()))
        summary=dict(status='PASS',queries=637,activated=sum(r['activated'] for r in rows),
            applied=sum(r['constraint_used'] for r in rows),changed=sum(r['changed'] for r in rows),
            chunk_set_changed=sum(r['chunk_set_changed'] for r in rows),G1_G2_identical=equality,
            source_records=graph.n,graph_build_seconds=graph_seconds,implementation_cpu_seconds=phase_cpu,
            timing_note='Scan versus inverted-index implementation only. A strong post-repair can reuse this index; no general efficiency advantage established.',
            all_candidate_membership_unique_chunk_limit_and_exact_budgets_valid=True,
            protected_inputs_unchanged=True,network_calls=0,model_forward_passes=0,new_answers=0,new_acc=None,
            elapsed_seconds=time.perf_counter()-wall,rows=rows)
        write(out/'selection_summary.json',summary)
        state.update(status='completed',phase='sealed_ready_for_separate_evaluation',completed=637,
                     elapsed_seconds=summary['elapsed_seconds'])
        print(canonical({k:v for k,v in summary.items() if k!='rows'}),flush=True)
    except Exception as exc:
        state.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        state['finished_at']=datetime.now(timezone.utc).isoformat(); write(out/'monitor_state.json',state)


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--run',required=True)
    run(parser.parse_args().run)
