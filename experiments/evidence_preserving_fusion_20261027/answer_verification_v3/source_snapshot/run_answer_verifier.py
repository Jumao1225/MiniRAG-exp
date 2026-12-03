"""Run the answer-level intervention on all 637 frozen Hybrid answers.

Writes a new run only. Gold/scores are prohibited until predictions are sealed.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import random
import re
import socket
import sys
import time
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,FROZEN,read,write,sha,digest,canonical
from answer_verifier import VERSION,verify_answer


def payload_hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def main(name):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',name):
        raise ValueError('Unsafe run name')
    out=BASE/name;out.mkdir(exist_ok=False)
    state=dict(pid=os.getpid(),status='running',phase='load_original_inputs',started_at=datetime.now(timezone.utc).isoformat())
    write(out/'monitor_state.json',state)
    def no_network(*a,**kw):
        raise RuntimeError('No network permitted for local answer verification')
    socket.socket.connect=no_network;socket.create_connection=no_network
    input_hashes={}
    forbidden=('dataset/LiHua-World/qa','support_mapping','evaluation_summary','source_audit','development_assertions')
    def inference_read(path):
        path=Path(path);rel=path.relative_to(ROOT).as_posix()
        assert not any(x in rel for x in forbidden),f'Forbidden inference input {rel}'
        input_hashes[rel]=sha(path)
        return read(path)
    started=time.perf_counter()
    try:
        frozen=dict(version=VERSION,source_model_output_batch='full637_v2/Hybrid',
            protocol_sha256=sha(BASE/'ANSWER_VERIFICATION_PROTOCOL_V3.md'),
            code_sha256={str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),BASE/'answer_verifier.py',BASE/'constraint_selector.py']},
            rule_reads_gold_or_saved_ratings=False,remote_calls=0,model_forward_passes=0,
            methodology='Fixed original answers and original Context; deterministic bounded postprocessing only; exploratory development')
        write(out/'frozen_protocol.json',frozen)
        source_run=BASE/'event_binding_v2'
        graph=inference_read(source_run/'source_record_graph.json')
        frame_by_chunk=defaultdict(list)
        for row in graph['records']:
            frame_by_chunk[row['chunk_id']].append(row)
        chunks=inference_read(CACHE/'kv_store_text_chunks.json')
        queries=inference_read(FROZEN/'queries.json')
        generation=inference_read(FROZEN/'generation_plan.json')
        jobs={j['query_id']:j for j in generation['jobs'] if j['method']=='Hybrid'}
        assert len(queries)==len(jobs)==637
        results=[];predictions=[];packet_inputs={}
        state['phase']='verify_all_answers';write(out/'monitor_state.json',state)
        for number,q in enumerate(queries,1):
            qid=str(q['id']);job=jobs[qid]
            rec=inference_read(FROZEN/'responses'/(job['payload_sha256']+'.json'))
            assert payload_hash(job['payload'])==job['payload_sha256']
            assert rec['payload']==job['payload'] and rec['status'] in ('returned','success')
            assert rec.get('answer','').strip() and not rec.get('truncated') and rec.get('finish_reason')!='length'
            context=inference_read(FROZEN/'contexts'/f'{qid}.json')['methods']['Hybrid']
            assert digest(context['context'])==context['context_sha256']
            assert job['payload']['messages'][-1]==dict(role='user',content=q['question'])
            assert context['context'] in job['payload']['messages'][0]['content']
            packet=inference_read(source_run/'chain_audit_scoped/packets'/f'{qid}.json')
            assert packet['question']==q['question']
            ids=context['selected_chunk_ids']
            actual=[dict(source_id=i,chunk_id=cid,content=chunks[cid]['content']) for i,cid in enumerate(ids)]
            frames=[f for cid in ids for f in frame_by_chunk[cid]]
            output=verify_answer(q['question'],rec['answer'],packet,actual,frames)
            row=dict(qid=qid,type=q['type'],question=q['question'],**output,
                original_answer_sha256=digest(rec['answer']),candidate_answer_sha256=digest(output['candidate_answer']),
                original_context_sha256=context['context_sha256'],source_model=job['payload']['model'],
                original_response_path=str((FROZEN/'responses'/(job['payload_sha256']+'.json')).relative_to(ROOT)))
            results.append(row)
            predictions.append(dict(qid=qid,type=q['type'],question=q['question'],answer=output['candidate_answer'],
                changed=output['changed'],context_sha256=context['context_sha256'],
                original_response_path=row['original_response_path'],postprocessor=VERSION))
            packet_inputs[qid]=dict(qid=qid,type=q['type'],question=q['question'],original_answer=rec['answer'],
                candidate_answer=output['candidate_answer'],actual_sources=actual,
                actual_graph_context=context['context'].split('-----Sources-----')[0],
                warnings=output['warnings'],proposal=output['proposal'],
                note='Unblinded development source review. Reference/old ratings deliberately absent at inference.')
            if number%100==0:
                print(f'answer verification {number}/637',flush=True)
        flagged=[r['qid'] for r in results if r['warnings']]
        changed=[r['qid'] for r in results if r['changed']]
        rng=random.Random(20261027);controls=[]
        for kind,n in [('Multi',5),('Single',12),('Null',3)]:
            pool=[r['qid'] for r in results if r['type']==kind and not r['warnings']]
            rng.shuffle(pool);controls.extend(pool[:n])
        for qid in sorted(set(flagged+controls),key=int):
            write(out/'source_review_packets'/f'{qid}.json',packet_inputs[qid])
        write(out/'verifier_results.json',dict(rows=results))
        write(out/'candidate_predictions.json',predictions)
        write(out/'control_sample.json',dict(seed=20261027,qids=controls,
            type_counts=dict(Counter(packet_inputs[q]['type'] for q in controls)),selected_without_gold_or_ratings=True))
        write(out/'inference_inputs_manifest.json',dict(input_sha256=input_hashes,forbidden_inputs=forbidden,
            forbidden_reads=0,all_inputs_unchanged=all(sha(ROOT/p)==h for p,h in input_hashes.items())))
        assert all(sha(ROOT/p)==h for p,h in input_hashes.items())
        assert all(sha(ROOT/p)==h for p,h in frozen['code_sha256'].items())
        seal={str(p.relative_to(out)):sha(p) for p in [out/'verifier_results.json',out/'candidate_predictions.json',out/'control_sample.json']}
        write(out/'prediction_seal.json',dict(status='SEALED_BEFORE_RATING_OR_REFERENCE_ACCESS',files_sha256=seal))
        summary=dict(status='PASS_ALL637_ANSWER_VERIFICATION',queries=637,flagged=len(flagged),flagged_qids=flagged,
            changed=len(changed),changed_qids=changed,unchanged=637-len(changed),
            warning_counts=dict(Counter(w['kind'] for r in results for w in r['warnings'])),
            control_cases=len(controls),network_calls=0,model_forward_passes=0,
            new_model_generations=0,postprocessed_answer_candidates=len(changed),
            score_status='NOT_EVALUATED_REQUIRES_SEPARATE_PAIRED_SOURCE_REVIEW',
            elapsed_seconds=time.perf_counter()-started)
        write(out/'verification_summary.json',summary)
        state.update(status='completed',phase='sealed_ready_for_source_review')
        print(json.dumps(summary,ensure_ascii=False),flush=True)
    except Exception as exc:
        state.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        state['finished_at']=datetime.now(timezone.utc).isoformat();write(out/'monitor_state.json',state)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    main(p.parse_args().run)
