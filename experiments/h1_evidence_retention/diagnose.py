"""Offline evidence lineage. No retrieval, algorithm edits, API, or index writes.

Reconstructs counters/ranking from recorded paths solely to explain saved outputs.
All reconstructed selections must equal the original trace, otherwise fail.
"""
import ast
from collections import Counter
import copy
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
AUDIT = ROOT/'experiments/motivation_audit'
RUN = ROOT/'experiments/evidence_loss_ablation/runs/fix-v1'
sys.path.insert(0, str(AUDIT))
import run_audit as native


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    (OUT/name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def value_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':')).encode('utf-8')).hexdigest()


def trace(path):
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        return json.load(handle)


def csv_text(rows):
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    return buffer.getvalue()


def coverage(ids, gold, chunks):
    ids=set(ids)
    assert not ids-set(chunks), 'Unknown source Chunk'
    documents={chunks[c]['full_doc_id'] for c in ids}
    hits=documents & gold
    return dict(chunk_count=len(ids), document_count=len(documents),
        hits=sorted(hits), misses=sorted(gold-hits), recall=len(hits)/len(gold),
        complete=hits==gold)


def rank_chunks(candidate, saved, env):
    grouped={k:[r['entity_name'] for r in rows] for k,rows in candidate['entity_results'].items()}
    env['scorednode2chunk'](grouped, copy.deepcopy(saved['anchor_chunks']))
    function=env['kwd2chunk'];captured=[]
    def profile(frame, event, result):
        if event=='return' and frame.f_code is function.__code__:
            captured.append(Counter(frame.f_locals['final_chunk']))
    previous=sys.getprofile()
    try:
        sys.setprofile(profile)
        selected=function(grouped,[r['id'] for r in candidate['chunk_results']],30)
    finally:
        sys.setprofile(previous)
    assert selected==saved['selected_chunk_ids'], 'Original kwd2chunk ranking mismatch'
    return [dict(rank=i,chunk_id=cid,score=score)
        for i,(cid,score) in enumerate(captured[0].most_common(),1)]


def inspect_mapping(saved, graph, info, env):
    """Reconstruct only the effective final-path Counter; skip unused accumulation.

    Scan recorded paths in order to reproduce already_node state exactly. This is
    source lineage analysis, not another search or a repaired path2chunk run.
    """
    cache={};pairs={tuple(path):edges for path,edges in saved['pairs_append']}
    all_nodes=set(saved['scored_paths']);last_nodes=set(saved['last_paths'])
    effective=set();counter_details={};last_details={}
    for anchor,entry in saved['scored_paths'].items():
        paths=entry['Path'];last_counter=None;details=[]
        if not paths:
            last_counter=Counter(info[anchor][0]);details=[]
        for index,(path,scores) in enumerate(paths):
            final=index==len(paths)-1
            all_nodes.update(path)
            if final:
                last_nodes.update(path)
                voted=pairs.get(tuple(path),[])
                edge_ids=env['split_string_by_multi_markers'](
                    graph.edges[tuple(voted[0])]['source_id'],['<SEP>']) if voted else []
                units=edge_ids+info[path[0]][0]
                edge_details=dict(voted_edges=voted,used_edge=voted[0] if voted else None,
                    used_edge_source_ids=edge_ids)
            for node in path[1:]:
                sources,descriptions=info[node]
                key=descriptions[0];seen=key in cache
                if not seen:
                    cache[key]=None;included=sources
                    if len(sources)==len(descriptions) and len(sources)>5:
                        positions=env['calculate_similarity'](descriptions,saved['question'],
                            k=int(max(5,len(sources)/2)))
                        included=[sources[i] for i in positions];cache[key]=included
                    reason='description_similarity_filter' if included!=sources else 'first_encounter_all_sources'
                else:
                    included=cache[key]
                    reason='already_node_cache_none' if included is None else 'cached_description_source_filter'
                if final:
                    if included is not None:
                        units.extend(included)
                    details.append(dict(node=node,source_ids=sources,effective_source_ids=included or [],
                        reason=reason,source_count=len(sources),description_count=len(descriptions)))
            if final:
                last_counter=Counter(units)
                multiplier=scores[0]+scores[1]+1
                last_counter=Counter({cid:value*multiplier for cid,value in last_counter.items()})
        assert last_counter is not None
        assert [cid for cid,_ in last_counter.most_common(3)]==saved['anchor_chunks'][anchor]['Path'], anchor
        effective.update(last_counter)
        counter_details[anchor]=[dict(chunk_id=cid,rank=i,score=score)
            for i,(cid,score) in enumerate(last_counter.most_common(),1)]
        last_details[anchor]=dict(path=saved['last_paths'].get(anchor,[]),nodes=details,
            edge=edge_details if paths else None)
    source_union=lambda nodes:{cid for node in nodes for cid in info[node][0]}
    return dict(all_sources=source_union(all_nodes),last_sources=source_union(last_nodes),
        effective=effective,counters=counter_details,details=last_details)


def main():
    OUT.mkdir(exist_ok=True)
    baseline_hashes=read(AUDIT/'verification.json')['original_hashes']
    assert native.fingerprint()==baseline_hashes, 'Original experiment inputs changed'
    index=ROOT/'LiHua-World-bge-m3'
    chunks=read(index/'kv_store_text_chunks.json');docs=read(index/'kv_store_full_docs.json')
    graph=native.gload();gold=read(AUDIT/'support_mapping.json')
    questions=read(ROOT/'dataset/LiHua-World/qa/query_set.json')
    expected=[qid for qid,q in questions.items() if q['type']=='Multi']
    assert len(expected)==66
    diagnostic=read(AUDIT/'mechanism_diagnostics.json')
    diagnostic_rows={r['id']:r for r in diagnostic['trace_per_query']}
    assert set(diagnostic_rows)==set(expected)
    env=native.runtime()
    splitter=env['split_string_by_multi_markers']
    info={node:(splitter(attrs.get('source_id',''),['<SEP>']),
                splitter(attrs.get('description',''),['<SEP>'])) for node,attrs in graph.nodes(data=True)}
    tokenizer_dir=ROOT/'experiments/evidence_loss_ablation/cache/tiktoken'
    tokenizer_file=tokenizer_dir/hashlib.sha1(b'https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken').hexdigest()
    assert digest(tokenizer_file)=='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    os.environ['TIKTOKEN_CACHE_DIR']=str(tokenizer_dir)
    import tiktoken
    encoder=tiktoken.get_encoding('o200k_base')
    tokens=lambda text:len(encoder.encode(text,disallowed_special=()))
    prompt_env={}
    exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'),'trusted/prompt.py','exec'),prompt_env)
    template=prompt_env['PROMPTS']['rag_response']
    def system_prompt(context):
        return template.format(context_data=context,response_type='Multiple Paragraphs')
    def prompt_tokens(context,question):
        return tokens(system_prompt(context))+tokens(question)
    inputs={}
    def track(path):
        key=str(path.relative_to(ROOT));inputs[key]=digest(path);return inputs[key]
    for p in [index/'graph_chunk_entity_relation.graphml',index/'kv_store_text_chunks.json',
              index/'kv_store_full_docs.json',AUDIT/'support_mapping.json',AUDIT/'mechanism_diagnostics.json',
              ROOT/'dataset/LiHua-World/qa/query_set.json',ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',
              ROOT/'minirag/base.py',ROOT/'minirag/minirag.py',ROOT/'minirag/prompt.py',
              Path(native.__file__),ROOT/'reproduce/model_config.py',Path(__file__),tokenizer_file]:track(p)
    plan=read(RUN/'plans/reviewed_pilot.json');track(RUN/'plans/reviewed_pilot.json')
    plan_jobs={(str(j['query_id']),j['arm']):j for j in plan['jobs']}
    rows=[];lineage=[];rankings={};sent_rows=[];case_records={}
    for qid in expected:
        path=AUDIT/'traces/clean'/f'{qid}.json.gz'
        assert track(path)==diagnostic['input_sha256'][str(path.relative_to(ROOT))]
        saved=trace(path)
        cp=AUDIT/'candidates'/f'{qid}.json';candidate=read(cp);track(cp)
        assert candidate['question']==saved['question']==questions[qid]['question']==gold[qid]['question']
        assert candidate['entities_from_query']==saved['entities_from_query']
        assert candidate['answer_type_keywords']==saved['answer_type_keywords']
        supporting=set(gold[qid]['doc_ids'])
        assert len(supporting)>0 and all(u['status']=='mapped' for u in gold[qid]['evidence_units'])
        entity_nodes={r['entity_name'] for rr in candidate['entity_results'].values() for r in rr}
        entity_ids={cid for n in entity_nodes for cid in info[n][0]}
        relation_ids={cid for r in candidate['relationship_results']
            for cid in splitter(graph.edges[r['src_id'],r['tgt_id']]['source_id'],['<SEP>'])}
        direct_ids={r['id'] for r in candidate['chunk_results']}
        raw_union=entity_ids|relation_ids|direct_ids
        mapping=inspect_mapping(saved,graph,info,env)
        anchor_ids={cid for item in saved['anchor_chunks'].values() for cid in item['Path']}
        ranking=rank_chunks(candidate,saved,env);rankings[qid]=ranking
        ranked_ids={r['chunk_id'] for r in ranking}
        selected=saved['selected_chunk_ids']
        context=saved['final_context'];assert context is not None
        source_section=context.split('-----Sources-----\n```csv\n',1)[1].rsplit('\n```',1)[0]
        rendered=list(csv.reader(io.StringIO(source_section)))
        assert rendered[0]==['id','content']
        assert [r[1] for r in rendered[1:]]==[chunks[c]['content'] for c in selected]
        assert [r[0] for r in rendered[1:]]==list(map(str,range(len(selected))))
        pools=dict(raw_direct_chunks=direct_ids,raw_entity_source_envelope=entity_ids,
            raw_relationship_source_envelope=relation_ids,raw_combined_source_envelope=raw_union,
            graph_all_path_source_envelope=mapping['all_sources'],
            graph_last_path_source_envelope=mapping['last_sources'],
            effective_last_path_counter=mapping['effective'],anchor_top3=anchor_ids,
            final_ranking_pool=ranked_ids,selected_top30=set(selected),rendered_context=set(selected))
        stages={name:coverage(ids,supporting,chunks) for name,ids in pools.items()}
        previous=diagnostic_rows[qid]['stages']
        for ours,theirs in [('graph_all_path_source_envelope','all_candidate_path_node_sources'),
            ('graph_last_path_source_envelope','last_path_node_sources_with_fallback_anchors'),
            ('anchor_top3','anchor_chunks_before_final_ranking'),('selected_top30','selected_after_top30')]:
            assert stages[ours]['hits']==previous[theirs]['gold_document_hits']
        for earlier,later in [('effective_last_path_counter','anchor_top3'),('anchor_top3','final_ranking_pool'),
                               ('final_ranking_pool','selected_top30'),('selected_top30','rendered_context')]:
            assert pools[later]<=pools[earlier]
        assert abs(stages['selected_top30']['recall']-native.score(questions[qid],saved,chunks)['recall'])<1e-12
        prefix=context.split('-----Sources-----',1)[0]
        def context_for(ids):
            return prefix+'-----Sources-----\n```csv\n'+csv_text([['id','content']]+[[i,chunks[c]['content']] for i,c in enumerate(ids)])+'\n```\n'
        assert context_for(selected)==context
        all_gold_chunks=sorted({c for c,d in chunks.items() if d['full_doc_id'] in supporting},
            key=lambda c:(chunks[c]['full_doc_id'],chunks[c]['chunk_order_index']))
        cheapest=[min([c for c in all_gold_chunks if chunks[c]['full_doc_id']==d],
            key=lambda c:(tokens(chunks[c]['content']),c)) for d in sorted(supporting)]
        missing_docs=supporting-set(stages['selected_top30']['hits'])
        added=list(selected)+[c for c in all_gold_chunks if chunks[c]['full_doc_id'] in missing_docs and c not in selected]
        budget=dict(final_chunk_count=len(selected),final_source_tokens=tokens(source_section),
            final_context_tokens=tokens(context),final_prompt_tokens=prompt_tokens(context,saved['question']),
            gold_all_chunk_count=len(all_gold_chunks),gold_all_sources_tokens=tokens(csv_text([['id','content']]+[[i,chunks[c]['content']] for i,c in enumerate(all_gold_chunks)])),
            gold_all_prompt_tokens=prompt_tokens(context_for(all_gold_chunks),saved['question']),
            gold_cheapest_chunk_count=len(cheapest),gold_cheapest_prompt_tokens=prompt_tokens(context_for(cheapest),saved['question']),
            append_missing_gold_chunk_count=len(added),append_missing_gold_prompt_tokens=prompt_tokens(context_for(added),saved['question']))
        request_path=RUN/'requests/reviewed_pilot'/f'{qid}_A_001.json'
        sent=None
        if request_path.exists():
            receipt=read(request_path);track(request_path)
            job=plan_jobs[qid,'A'];assert receipt['status']=='returned'
            assert receipt['payload']==job['payload']
            # Preserve the original project's payload-hash convention.
            original_hash=lambda v:hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            assert receipt['payload_sha256']==original_hash(receipt['payload'])
            assert track(RUN/'traces/A'/f'{qid}.json.gz')==receipt['trace_sha256']==job['trace_sha256']
            assert receipt['payload']['messages']==[dict(role='system',content=system_prompt(context)),
                dict(role='user',content=saved['question'])]
            sent=dict(query_id=qid,status='returned',recall=stages['rendered_context']['recall'],
                complete=stages['rendered_context']['complete'],payload_context_equals_clean_trace=True,
                payload_sha256=receipt['payload_sha256'],usage=receipt['usage'],
                prompt_tokens_o200k_proxy=budget['final_prompt_tokens'],finish_reason=receipt['finish_reason'],
                response_truncated=receipt.get('response_truncated',receipt['finish_reason']=='length'),
                answer=receipt['answer'],request_path=str(request_path.relative_to(ROOT)))
            sent_rows.append(sent)
        row=dict(query_id=qid,question=saved['question'],gold_answer=questions[qid]['answer'] if 'answer' in questions[qid] else gold[qid]['gold_answer'],
            gold_doc_ids=sorted(supporting),stages=stages,budget=budget,
            actual_sent=sent is not None,actual_sent_recall=sent['recall'] if sent else None,
            selected_chunk_ids=selected,raw_candidate_entity_count=len(entity_nodes),
            raw_candidate_relation_count=len(candidate['relationship_results']))
        rows.append(row)
        by_chunk={r['chunk_id']:r for r in ranking}
        for document in sorted(supporting):
            document_chunks={cid for cid,c in chunks.items() if c['full_doc_id']==document}
            presence={name:document in item['hits'] for name,item in stages.items()}
            category=None;witnesses=[]
            if document in missing_docs:
                if not presence['raw_combined_source_envelope']:category='initial_source_unavailable'
                elif not presence['graph_all_path_source_envelope']:category='graph_path_exclusion'
                elif not presence['graph_last_path_source_envelope']:category='last_path_only_discards_source'
                elif not presence['effective_last_path_counter']:
                    category='path2chunk_effective_source_filter'
                    for anchor,details in mapping['details'].items():
                        for node in details['nodes']:
                            if set(node['source_ids'])&document_chunks:
                                witnesses.append(dict(anchor=anchor,node=node['node'],reason=node['reason'],
                                    source_count=node['source_count'],description_count=node['description_count'],
                                    gold_source_ids=sorted(set(node['source_ids'])&document_chunks),
                                    effective_gold_source_ids=sorted(set(node['effective_source_ids'])&document_chunks)))
                elif not presence['anchor_top3']:
                    category='path2chunk_per_anchor_top3'
                    for anchor,entries in mapping['counters'].items():
                        relevant=[r for r in entries if r['chunk_id'] in document_chunks]
                        if relevant:witnesses.append(dict(anchor=anchor,gold_candidates=relevant,selected=entries[:3]))
                elif not presence['final_ranking_pool']:category='query_anchor_grouping_exclusion'
                elif not presence['selected_top30']:
                    category='kwd2chunk_top30'
                    witnesses=[dict(gold_candidate=by_chunk[c],cutoff=ranking[29] if len(ranking)>=30 else None)
                        for c in sorted(document_chunks & ranked_ids)]
                else:category='context_serialization_loss'
            unit=next(u for u in gold[qid]['evidence_units'] if document in u['doc_ids'])
            lineage.append(dict(query_id=qid,doc_id=document,timestamp=unit['timestamp'],
                raw_paths=unit['raw_paths'],present=presence,final_missing=document in missing_docs,
                loss_mechanism=category,witnesses=witnesses))
        if qid in ['0','12','16','19','7']:
            case_records[qid]=dict(query=row,documents=[dict(doc_id=d,content=docs[d]['content'],
                raw_paths=[p for u in gold[qid]['evidence_units'] if d in u['doc_ids'] for p in u['raw_paths']]) for d in sorted(supporting)],
                gold_lineage=[r for r in lineage if r['query_id']==qid],
                original_generation_receipt=sent)
        print(f'Q{qid}: saved mapping/ranking/context verified; recall={stages["rendered_context"]["recall"]:.4f}',flush=True)
    assert len(rows)==66 and len(sent_rows)==6
    stage_summary={name:dict(n=66,macro_recall=statistics.mean(r['stages'][name]['recall'] for r in rows),
        gold_hits=sum(len(r['stages'][name]['hits']) for r in rows),gold_total=sum(len(r['gold_doc_ids']) for r in rows),
        complete_queries=sum(r['stages'][name]['complete'] for r in rows),
        average_chunk_count=statistics.mean(r['stages'][name]['chunk_count'] for r in rows),
        average_document_count=statistics.mean(r['stages'][name]['document_count'] for r in rows)) for name in rows[0]['stages']}
    transitions={}
    for stage in ['raw_direct_chunks','raw_combined_source_envelope','graph_all_path_source_envelope',
                  'effective_last_path_counter','anchor_top3','final_ranking_pool']:
        complete=[r for r in rows if r['stages'][stage]['complete']]
        damaged=[r['query_id'] for r in complete if not r['stages']['rendered_context']['complete']]
        transitions[stage]=dict(candidate_complete_queries=len(complete),complete_to_incomplete=len(damaged),
            fraction_all_queries=len(damaged)/66,fraction_candidate_complete=len(damaged)/len(complete) if complete else None,
            query_ids=damaged)
    failures=[r for r in rows if not r['stages']['rendered_context']['complete']]
    def budget_summary(rr):
        return dict(n=len(rr),gold_all_chunks_within_30=sum(r['budget']['gold_all_chunk_count']<=30 for r in rr),
            gold_all_sources_within_hypothetical_4000=sum(r['budget']['gold_all_sources_tokens']<=4000 for r in rr),
            gold_all_prompt_plus_4096_within_declared_32768=sum(r['budget']['gold_all_prompt_tokens']+4096<=32768 for r in rr),
            gold_all_prompt_no_larger_than_current=sum(r['budget']['gold_all_prompt_tokens']<=r['budget']['final_prompt_tokens'] for r in rr),
            append_missing_prompt_plus_4096_within_declared_32768=sum(r['budget']['append_missing_gold_prompt_tokens']+4096<=32768 for r in rr),
            final_sources_over_unused_4000=sum(r['budget']['final_source_tokens']>4000 for r in rr),
            final_prompt_plus_4096_over_declared_32768=sum(r['budget']['final_prompt_tokens']+4096>32768 for r in rr),
            final_prompt_token_min=min(r['budget']['final_prompt_tokens'] for r in rr),
            final_prompt_token_max=max(r['budget']['final_prompt_tokens'] for r in rr),
            full_gold_chunk_max=max(r['budget']['gold_all_chunk_count'] for r in rr),
            full_gold_prompt_token_min=min(r['budget']['gold_all_prompt_tokens'] for r in rr),
            full_gold_prompt_token_max=max(r['budget']['gold_all_prompt_tokens'] for r in rr))
    summary=dict(queries=66,gold_document_references=len(lineage),stages=stage_summary,
        candidate_complete_to_context_incomplete=transitions,
        loss_mechanisms=dict(Counter(r['loss_mechanism'] for r in lineage if r['final_missing'])),
        incomplete_final_queries=len(failures),incomplete_final_query_ids=[r['query_id'] for r in failures],
        budget_all=budget_summary(rows),budget_incomplete=budget_summary(failures),
        actual_sent=dict(n=len(sent_rows),query_ids=[r['query_id'] for r in sent_rows],
            macro_recall=statistics.mean(r['recall'] for r in sent_rows),complete_queries=sum(r['complete'] for r in sent_rows),
            additional_context_loss=0,unsent_or_unverified_queries=60),
        decision='B' if stage_summary['raw_combined_source_envelope']['gold_hits']==len(lineage)
            and stage_summary['graph_all_path_source_envelope']['gold_hits']==len(lineage)
            and stage_summary['rendered_context']['gold_hits']<len(lineage) else 'D',
        decision_scope='Gold document/source availability in the current frozen original MiniRAG pipeline; not semantic sufficiency or model-side attention.')
    assert native.fingerprint()==baseline_hashes
    assert all(digest(ROOT/p)==sha for p,sha in inputs.items())
    write('per_query.json',rows);write('evidence_lineage.json',lineage);write('rankings.json',rankings)
    write('cases.json',case_records);write('actual_sent.json',sent_rows);write('summary.json',summary)
    fields=['query_id','question','gold_doc_count','actual_sent','actual_sent_recall']
    fields += [f'{s}_{key}' for s in stage_summary for key in ['recall','complete']]
    fields += list(rows[0]['budget'])
    with (OUT/'per_query.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader()
        for r in rows:
            flat={k:r[k] for k in ['query_id','question','actual_sent','actual_sent_recall']}
            flat['gold_doc_count']=len(r['gold_doc_ids']);flat.update(r['budget'])
            flat.update({f'{s}_{key}':r['stages'][s][key] for s in stage_summary for key in ['recall','complete']})
            writer.writerow(flat)
    write('manifest.json',dict(status='VERIFIED_OFFLINE_DIAGNOSTIC',retrieval_runs=0,api_calls=0,
        algorithm_edits=0,input_sha256=inputs,original_experiment_input_sha256=baseline_hashes,
        verified_trace_queries=66,verified_native_mapping_queries=66,verified_native_ranking_queries=66,
        verified_context_serializations=66,verified_actual_A_requests=6,unverified_actual_requests=60,
        token_counter='local o200k_base proxy; no provider tokenization or context-window guarantee',
        script=str(Path(__file__).relative_to(ROOT))))
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':
    main()
