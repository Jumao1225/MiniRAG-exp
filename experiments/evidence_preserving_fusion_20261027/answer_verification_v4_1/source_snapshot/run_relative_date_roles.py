"""Compose frozen v3 outputs with the new relative-date guard; no score inputs."""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import os
import re
import socket
import sys
import time
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,FROZEN,read,write,sha,digest,render
from relative_date_verifier_v4_1 import VERSION,verify_relative_date


def main(name):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',name):
        raise ValueError('Unsafe run name')
    out=BASE/name;out.mkdir(exist_ok=False)
    state=dict(pid=os.getpid(),status='running',phase='load_frozen_v3',started_at=datetime.now(timezone.utc).isoformat())
    write(out/'monitor_state.json',state)
    def no_network(*a,**kw):
        raise RuntimeError('Network disabled')
    socket.socket.connect=no_network;socket.create_connection=no_network
    inputs={}
    def infer_read(path):
        rel=path.relative_to(ROOT).as_posix()
        assert not any(s in rel for s in ['evaluation_summary','exploratory_full637_scores','support_mapping','dataset/LiHua-World/qa','source_review','paired_source_review'])
        inputs[rel]=sha(path);return read(path)
    started=time.perf_counter()
    try:
        frozen=dict(version=VERSION,upstream='v3 automatic pre-evaluation candidate_predictions',
            code_sha256={str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),BASE/'relative_date_verifier.py',BASE/'relative_date_verifier_v4_1.py',BASE/'constraint_selector.py',BASE/'event_binding_selector.py']},
            protocol_sha256=sha(BASE/'RELATIVE_DATE_PROTOCOL_V4_1.md'),no_gold_or_old_rating_access=True,
            post_hoc_development=True,network_calls=0)
        write(out/'frozen_protocol.json',frozen)
        v3=BASE/'answer_verification_v3'
        seal=infer_read(v3/'prediction_seal.json')
        assert all(sha(v3/p)==h for p,h in seal['files_sha256'].items())
        upstream=infer_read(v3/'candidate_predictions.json')
        graph=infer_read(BASE/'event_binding_v2/source_record_graph.json')
        chunks=infer_read(CACHE/'kv_store_text_chunks.json')
        frames=defaultdict(list)
        for f in graph['records']:
            frames[f['chunk_id']].append(f)
        predictions=[];logs=[];added=[];changed_total=[]
        for n,row in enumerate(upstream,1):
            qid=row['qid'];ctx=infer_read(FROZEN/'contexts'/f'{qid}.json')['methods']['Hybrid']
            ids=ctx['selected_chunk_ids'];prefix=ctx['context'].split('-----Sources-----')[0]
            assert render(prefix,ids,chunks)==ctx['context'] and ctx['context_sha256']==row['context_sha256']
            sources=[dict(source_id=i,chunk_id=c,content=chunks[c]['content']) for i,c in enumerate(ids)]
            decision=verify_relative_date(row['question'],row['answer'],sources,[f for c in ids for f in frames[c]])
            combined=dict(row,answer=decision['answer'],changed=bool(row['changed'] or decision['changed']),
                          postprocessor='v3_temporal_polarity_plus_v4_relative_date')
            predictions.append(combined)
            logs.append(dict(qid=qid,type=row['type'],upstream_changed=row['changed'],new_date_change=decision['changed'],
                input_answer_sha256=digest(row['answer']),output_answer_sha256=digest(decision['answer']),**decision))
            if decision['changed']:
                added.append(qid)
                write(out/'source_review_packets'/f'{qid}.json',dict(qid=qid,type=row['type'],question=row['question'],
                    original_answer=row['answer'],candidate_answer=decision['answer'],actual_sources=sources,
                    actual_graph_context=prefix,decision=decision,
                    note='Developer source-review packet; no Gold or saved rating included.'))
            if combined['changed']:
                changed_total.append(qid)
        assert len(predictions)==637
        write(out/'candidate_predictions.json',predictions);write(out/'relative_date_results.json',dict(rows=logs))
        assert all(sha(ROOT/p)==h for p,h in inputs.items())
        assert all(sha(ROOT/p)==h for p,h in frozen['code_sha256'].items())
        write(out/'inference_inputs_manifest.json',dict(sha256=inputs,forbidden_reads=0))
        write(out/'prediction_seal.json',dict(status='SEALED_BEFORE_REFERENCE_OR_RATING_ACCESS',
            files_sha256={p.name:sha(p) for p in [out/'candidate_predictions.json',out/'relative_date_results.json']}))
        summary=dict(status='PASS_FULL637_COMPOSED_LOCAL_POSTPROCESSING',queries=637,
            new_relative_date_changes=added,changed_vs_original=changed_total,unchanged_vs_original=637-len(changed_total),
            no_gold_or_rating_access=True,network_calls=0,model_forward_passes=0,
            elapsed_seconds=time.perf_counter()-started)
        write(out/'verification_summary.json',summary)
        state.update(status='completed',phase='sealed_ready_for_paired_source_review')
        print(summary,flush=True)
    except Exception as exc:
        state.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        state['finished_at']=datetime.now(timezone.utc).isoformat();write(out/'monitor_state.json',state)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    main(p.parse_args().run)
