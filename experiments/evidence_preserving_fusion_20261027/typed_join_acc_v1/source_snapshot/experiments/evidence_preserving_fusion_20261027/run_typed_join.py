"""Gold-free full637 typed-join selection. No API or model forward passes."""
from __future__ import annotations
import argparse,copy,os,socket,sys,time
from datetime import datetime,timezone
from pathlib import Path
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,CACHE,FROZEN,read,write,sha,digest,render,csv_string,tokenizer_and_prompt,MONTHS,MONTH_RE
from typed_join_selector import POLICY,AddressGraph,proposal_gate,source_address

PREVIOUS=BASE/'event_binding_v2'
METHODS=('Hybrid','EventBinding','ArgumentOnly','SourceOnly','Combined')
FORBIDDEN=('/qa/','support_mapping','/responses/','/reviews/','evaluation_summary','private_review_key','source_audit','native_','final_comparison')


def run(name):
    if not name.replace('_','').replace('-','').isalnum():raise ValueError('Unsafe run name')
    out=BASE/name;out.mkdir(exist_ok=False)
    state=dict(pid=os.getpid(),status='running',phase='initialize',started_at=datetime.now(timezone.utc).isoformat())
    write(out/'monitor_state.json',state);consumed={};wall=time.perf_counter()
    def public(path):
        rel=Path(path).relative_to(ROOT).as_posix()
        if any(word in '/'+rel for word in FORBIDDEN):raise ValueError('Forbidden selector input: '+rel)
        consumed[rel]=sha(path);return read(path)
    def no_network(*args,**kwargs):raise RuntimeError('Local selection forbids network')
    socket.socket.connect=no_network;socket.create_connection=no_network
    try:
        code=[Path(__file__),BASE/'typed_join_selector.py',BASE/'constraint_selector.py',BASE/'local_stage1.py',BASE/'TYPED_JOIN_PROTOCOL_V1.md']
        frozen=dict(policy=POLICY,code_sha256={str(p.relative_to(ROOT)):sha(p) for p in code},
            frozen_at=datetime.now(timezone.utc).isoformat(),post_hoc_development=True,no_gold_or_answer_selection_inputs=True)
        write(out/'frozen_protocol.json',frozen)
        previous_seal=public(PREVIOUS/'selection_seal.json')
        assert all(sha(PREVIOUS/p)==h for p,h in previous_seal['files_sha256'].items())
        protected={str(p.relative_to(ROOT)):sha(p) for p in [ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/prompt.py']+list(CACHE.glob('*')) if p.is_file()}
        chunks=public(CACHE/'kv_store_text_chunks.json');docs=public(CACHE/'kv_store_full_docs.json')
        queries=public(FROZEN/'queries.json');assert len(queries)==637
        graph=AddressGraph(chunks,docs);write(out/'source_address_graph.json',graph.export())
        encoder,prompt=tokenizer_and_prompt();encode=lambda text:len(encoder.encode(text,disallowed_special=()))
        costs={cid:[encode(csv_string([[i,row['content']]])) for i in (0,10)] for cid,row in chunks.items()}
        old_scores=public(ROOT/'experiments/research_direction/mechanism_validation/runs/v1/rankings.json')
        memo={};rows=[];gate_edges=[]
        for number,q in enumerate(queries,1):
            qid=str(q['id']);previous=public(PREVIOUS/'contexts'/(qid+'.json'))
            trace=public(PREVIOUS/'traces'/(qid+'.json'))['G2']
            assert q['question']==previous['question'];budget=previous['budget']
            baseline=previous['methods']['G0'];proposal=previous['methods']['G2']
            prefix=baseline['context'].split('-----Sources-----')[0]
            def count(ids):
                key=(tuple(ids),q['question'],digest(prefix))
                if key not in memo:memo[key]=encode(prompt.format(context_data=render(prefix,ids,chunks),response_type='Multiple Paragraphs'))+encode(q['question'])
                return memo[key]
            for value in [baseline,proposal]:
                assert render(prefix,value['selected_chunk_ids'],chunks)==value['context']
                memo[(tuple(value['selected_chunk_ids']),q['question'],digest(prefix))]=value['prompt_tokens']
            h3=ROOT/'experiments/h3_selectors/runs/v1/inputs'/(qid+'.json')
            if h3.exists():source=public(h3);ce=old_scores[qid]['tinybert']
            else:source=public(FROZEN/'retrieval_inputs'/(qid+'.json'));ce=public(FROZEN/'ce_scores'/(qid+'.json'))['scores']
            pool=[x['chunk_id'] for x in source['global_rank']];tie={c:i for i,c in enumerate(pool)}
            tiny=sorted(pool,key=lambda c:(-ce[c],tie[c]));tr={c:i+1 for i,c in enumerate(tiny)}
            order=sorted(pool,key=lambda c:(-(1/(10+tr[c])+1/(10+tie[c]+1)),tie[c]))
            wanted={MONTHS.index(m.capitalize())+1 for m in MONTH_RE.findall(q['question'])}
            if wanted:order.sort(key=lambda c:-int(int(graph.stamps[chunks[c]['full_doc_id']][0][4:6]) in wanted))
            guard=proposal_gate(trace,docs);address=source_address(q['question'])
            lookup=graph.lookup(address,'index');assert lookup==graph.lookup(address,'scan')
            reserved=lookup['chunk_ids']
            def address_override(base):
                if not reserved:return copy.deepcopy(base),lookup['status']
                if set(reserved)<=set(base['selected_chunk_ids']):return copy.deepcopy(base),'address_already_covered_preserve_order'
                if len(reserved)>30 or count(reserved)>budget:return copy.deepcopy(base),'address_group_exceeds_budget'
                ids=list(reserved);used=count(ids)
                for cid in order:
                    if len(ids)>=30:break
                    if cid in ids:continue
                    estimate=used+costs[cid][int(len(ids)>=10)]
                    if estimate>budget+64:continue
                    if estimate>budget-64:
                        exact=count(ids+[cid])
                        if exact>budget:continue
                        used=exact
                    else:used=estimate
                    ids.append(cid)
                while count(ids)>budget:
                    assert len(ids)>len(reserved);ids.pop()
                context=render(prefix,ids,chunks)
                return dict(selected_chunk_ids=ids,context=context,context_sha256=digest(context),prompt_tokens=count(ids),
                    constraint_used=True,fallback_reason=None),'reserved_missing_source_address'
            argument=copy.deepcopy(proposal if guard['eligible'] else baseline)
            source_only,source_reason=address_override(proposal)
            combined,combined_reason=address_override(argument)
            methods=dict(Hybrid=copy.deepcopy(baseline),EventBinding=copy.deepcopy(proposal),ArgumentOnly=argument,SourceOnly=source_only,Combined=combined)
            expanded=list(dict.fromkeys(pool+reserved))
            for method,value in methods.items():
                ids=value['selected_chunk_ids'];assert len(ids)==len(set(ids))<=30 and set(ids)<=set(expanded)
                assert value['prompt_tokens']<=budget and digest(value['context'])==value['context_sha256']
            record=dict(qid=qid,question=q['question'],type=q['type'],budget=budget,original_candidate_chunk_ids=pool,
                candidate_chunk_ids=expanded,methods=methods)
            write(out/'contexts'/(qid+'.json'),record)
            write(out/'traces'/(qid+'.json'),dict(argument_gate=guard,source_address=address,lookup=lookup,
                source_only_reason=source_reason,combined_reason=combined_reason,
                pool_expanded_chunks=[c for c in reserved if c not in pool],original_proposal_witnesses=trace.get('chosen_group')))
            for i,check in enumerate(guard['checks']):
                for group in check['checks']:
                    gate_edges.append(dict(qid=qid,slot=i,kind=group['kind'],surfaces=group['surfaces'],covered=group['covered'],
                        witness_record_id=trace['chosen_group']['witnesses'][i]['record_id'],status='query_bound_lexical_argument_check_not_global_entity_merge'))
            rows.append(dict(qid=qid,type=q['type'],argument_gate_rejected=not guard['eligible'],source_address_enabled=address['enabled'],
                source_status=lookup['status'],source_intervention=combined_reason=='reserved_missing_source_address',
                added_to_pool=[c for c in reserved if c not in pool],
                changed_vs_hybrid={m:v['context']!=baseline['context'] for m,v in methods.items()},
                changed_vs_event_binding={m:v['context']!=proposal['context'] for m,v in methods.items()}))
            if number%100==0:
                state.update(phase='selecting',completed=number);write(out/'monitor_state.json',state)
                print('typed joins '+str(number)+'/637',flush=True)
        assert all(sha(ROOT/p)==h for p,h in consumed.items())
        assert all(sha(ROOT/p)==h for p,h in protected.items())
        assert all(sha(ROOT/p)==h for p,h in frozen['code_sha256'].items())
        write(out/'argument_binding_views.json',dict(rows=gate_edges,semantic_entity_alignment=False))
        write(out/'selection_input_manifest.json',dict(input_sha256=consumed,protected_sha256=protected,forbidden_paths=FORBIDDEN,
            forbidden_input_reads=0,network_calls=0,model_forward_passes=0))
        sealed={str(p.relative_to(out)):sha(p) for folder in ['contexts','traces'] for p in sorted((out/folder).glob('*.json'))}
        write(out/'selection_seal.json',dict(status='SEALED_BEFORE_REFERENCE_EVALUATION',files_sha256=sealed))
        summary=dict(status='PASS',queries=637,methods=list(METHODS),argument_rejections=[r['qid'] for r in rows if r['argument_gate_rejected']],
            source_address_queries=[r['qid'] for r in rows if r['source_address_enabled']],
            source_intervention_queries=[r['qid'] for r in rows if r['source_intervention']],
            ambiguous_address_queries=[r['qid'] for r in rows if r['source_status']=='ambiguous_source_address'],
            changed_vs_hybrid={m:sum(r['changed_vs_hybrid'][m] for r in rows) for m in METHODS},
            changed_vs_event_binding={m:sum(r['changed_vs_event_binding'][m] for r in rows) for m in METHODS},
            elapsed_seconds=time.perf_counter()-wall,rows=rows,new_ACC=None,new_fully_supported_rate=None,
            network_calls=0,model_forward_passes=0)
        write(out/'selection_summary.json',summary)
        state.update(status='completed',phase='sealed',completed=637,elapsed_seconds=summary['elapsed_seconds'])
        print({k:v for k,v in summary.items() if k!='rows'},flush=True)
    except Exception as exc:
        state.update(status='failed',error=f'{type(exc).__name__}: {exc}');raise
    finally:write(out/'monitor_state.json',state)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='typed_join_v1');run(p.parse_args().run)
