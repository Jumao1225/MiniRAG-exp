"""Seal all637 source-scope contexts before any reference or answer is read."""
from __future__ import annotations
import os,socket,sys,time
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,read,write,sha,tokenizer_and_prompt
from source_scope_selector import METHODS,POLICY,restrict
from typed_join_selector import AddressGraph


def main():
    out=BASE/'source_scope_v1';out.mkdir(exist_ok=False);start=time.perf_counter();consumed={}
    def no_network(*args,**kwargs):raise RuntimeError('Source-scope selection is offline')
    socket.socket.connect=no_network;socket.create_connection=no_network
    state=dict(pid=os.getpid(),status='running',phase='selecting',completed=0)
    write(out/'monitor_state.json',state)
    forbidden=('/qa/','support_mapping','/responses/','/reviews/','evaluation_summary','private_review_key','native_','final_comparison')
    def public(path):
        rel=Path(path).relative_to(ROOT).as_posix()
        assert not any(x in '/'+rel for x in forbidden),rel
        consumed[rel]=sha(path);return read(path)
    try:
        code=[Path(__file__),BASE/'source_scope_selector.py',BASE/'typed_join_selector.py',BASE/'constraint_selector.py',
            BASE/'local_stage1.py',BASE/'SOURCE_SCOPE_PROTOCOL_V1.md']
        frozen=dict(policy=POLICY,code_sha256={str(p.relative_to(ROOT)):sha(p) for p in code},
            post_hoc_development=True,no_gold_answers_or_scores_read=True)
        write(out/'frozen_protocol.json',frozen)
        chunks=public(CACHE/'kv_store_text_chunks.json');docs=public(CACHE/'kv_store_full_docs.json')
        queries=public(BASE/'typed_join_acc_v1/queries.json');assert len(queries)==637
        graph=AddressGraph(chunks,docs);encoder,prompt=tokenizer_and_prompt();rows=[]
        for number,q in enumerate(queries,1):
            saved=public(BASE/'typed_join_acc_v1/contexts'/(q['id']+'.json'));current=saved['methods']['TypedJoin']
            count=lambda context:len(encoder.encode(prompt.format(context_data=context,response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q['question'],disallowed_special=()))
            methods,trace=restrict(q['question'],current,graph,count,saved['budget'])
            assert methods['Current']['context']==current['context']
            for value in methods.values():
                assert value['prompt_tokens']<=saved['budget'] and len(value['selected_chunk_ids'])<=30
            write(out/'contexts'/(q['id']+'.json'),dict(qid=q['id'],question=q['question'],type=q['type'],budget=saved['budget'],methods=methods))
            write(out/'traces'/(q['id']+'.json'),trace)
            rows.append(dict(qid=q['id'],type=q['type'],eligible=trace['eligible'],reason=trace['reason'],
                prompt_tokens={m:v['prompt_tokens'] for m,v in methods.items()}))
            if number%100==0:state['completed']=number;write(out/'monitor_state.json',state);print('source scope '+str(number)+'/637',flush=True)
        assert all(sha(ROOT/p)==h for p,h in consumed.items())
        assert all(sha(ROOT/p)==h for p,h in frozen['code_sha256'].items())
        seal={str(p.relative_to(out)):sha(p) for folder in ['contexts','traces'] for p in sorted((out/folder).glob('*.json'))}
        write(out/'selection_input_manifest.json',dict(input_sha256=consumed,forbidden_paths=forbidden,forbidden_reads=0))
        write(out/'selection_seal.json',dict(status='SEALED_BEFORE_REFERENCE_EVALUATION',files_sha256=seal))
        cohort=[r['qid'] for r in rows if r['eligible']]
        summary=dict(status='PASS',queries=637,methods=list(METHODS),cohort_qids=cohort,
            cohort_n=len(cohort),unchanged_queries=637-len(cohort),new_generation_logical=3*len(cohort),
            initial_review_logical=6*len(cohort),network_calls=0,model_forward_passes=0,
            prompt_token_totals={m:sum(r['prompt_tokens'][m] for r in rows if r['eligible']) for m in METHODS},
            elapsed_seconds=time.perf_counter()-start,rows=rows)
        write(out/'selection_summary.json',summary);state.update(status='completed',completed=637,phase='sealed')
        print({k:v for k,v in summary.items() if k!='rows'},flush=True)
    except Exception as exc:state.update(status='failed',error=str(exc));raise
    finally:write(out/'monitor_state.json',state)


if __name__=='__main__':main()
