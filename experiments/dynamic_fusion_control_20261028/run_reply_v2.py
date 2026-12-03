"""All637 equal-information reply-group views, sealed before label inspection."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import time
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.path.insert(0,str(LI))
from grounded_turn_graph_v2 import TurnGraph
from grounded_turn_graph import cover
from local_stage1 import tokenizer_and_prompt
from reply_groups import eligible,relation_terms,score_pair
from topic_anchor import locate
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf-8')
def view(groups,sources,ids):
    buf=io.StringIO();w=csv.writer(buf);w.writerow(['candidate_group','question_speaker','question_quote','reply_speaker','reply_quote','source_ids'])
    for g in groups:
        for anchor in g['topic_witness']['anchors']:
            w.writerow([g['id']+'-object-anchor',anchor['speaker'],anchor['quote'],'','',','.join(str(ids.index(c)) for c in g['required_chunks'])])
        w.writerow([g['id'],g['question_speaker'],g['question_quote'],g['reply_speaker'],g['reply_quote'],','.join(str(ids.index(c)) for c in g['required_chunks'])])
    return '-----AdjacentReplyCandidates-----\nExact adjacent quotations; adjacency does not establish semantic entailment or event identity.\n```csv\n'+buf.getvalue()+'```\n'+sources


def main():
    out=BASE/'runs/replyv2';out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();inputs={}
    def offline(*a,**kw):raise RuntimeError('Network forbidden')
    socket.socket.connect=offline;socket.create_connection=offline
    def public(p):
        relative=p.relative_to(ROOT).as_posix()
        assert not any(t in '/'+relative for t in ['/qa/','/responses/','/reviews/','residual_audit','support_mapping'])
        inputs[relative]=sha(p);return read(p)
    files=[Path(__file__),BASE/'reply_groups.py',BASE/'REPLY_PROTOCOL.md',BASE/'REPLY_PROTOCOL_V2.md',BASE/'topic_anchor.py']+[LI/f for f in ['grounded_turn_graph.py','grounded_turn_graph_v1_1.py','grounded_turn_graph_v1_2.py','grounded_turn_graph_v2.py','local_stage1.py']]
    write(out/'protocol_seal.json',dict(code_sha256={str(f.relative_to(ROOT)):sha(f) for f in files},new_ACC=None,network_calls=0))
    for f in files:
        dest=out/'source_snapshot'/f.name;dest.parent.mkdir(exist_ok=True);dest.write_bytes(f.read_bytes())
    cache=ROOT/'LiHua-World-bge-m3';docs=public(cache/'kv_store_full_docs.json');chunks=public(cache/'kv_store_text_chunks.json')
    queries=public(LI/'typed_join_acc_v1/queries.json');graph=TurnGraph(docs,chunks);encoder,prompt=tokenizer_and_prompt()
    all_pairs=[];by_actor={}
    for reply in graph.turns.values():
        previous=graph.turns.get(reply['previous_turn_id'])
        if eligible(previous,reply):
            pair=(previous['id'],reply['id']);all_pairs.append(pair);by_actor.setdefault(reply['speaker_key'],[]).append(pair)
    stats=[]
    for n,q in enumerate(queries,1):
        qid=str(q['id']);saved=public(LI/'source_scope_v1/contexts'/f'{qid}.json');b=saved['methods']['StrictScope'];ids=b['selected_chunk_ids'];allowed=set(ids)
        sources='-----Sources-----'+b['context'].split('-----Sources-----',1)[1]
        count=lambda s:len(encoder.encode(prompt.format(context_data=s,response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q['question'],disallowed_special=()))
        parsed=graph.query(q['question']);terms=relation_terms(graph,q['question'],parsed) if parsed['enabled'] else []
        modes={}
        for mode,pairs in [('FlatPost',all_pairs),('QueryGraph',by_actor.get(parsed.get('actor_key'),[]))]:
            candidates=[]
            if terms:
                for p,r in pairs:
                    prev,reply=graph.turns[p],graph.turns[r]
                    if reply['speaker_key']!=parsed['actor_key']:continue
                    spans=[s for s in graph.doc_segments[reply['doc_id']] if s['chunk_id'] in allowed]
                    required=cover(spans,prev['start'],reply['body_end'])
                    if required is None:continue
                    topic=locate(graph,prev,reply,q['question'],ids)
                    if topic is None:continue
                    required=list(dict.fromkeys(required+topic['required_chunks']))
                    score=score_pair(graph,prev,reply,terms)
                    if score<=0:continue
                    candidates.append(dict(id='reply-'+reply['id'],doc_id=reply['doc_id'],question_turn_id=p,reply_turn_id=r,
                        question_speaker=prev['speaker'],reply_speaker=reply['speaker'],question_quote=prev['body'],reply_quote=reply['body'],
                        question_span=[prev['body_start'],prev['body_end']],reply_span=[reply['body_start'],reply['body_end']],
                        topic_witness=topic,required_chunks=required,score=score,status='adjacent_candidate_semantic_relation_unverified'))
            candidates.sort(key=lambda x:(-x['score'],x['id']));modes[mode]=candidates
        assert modes['FlatPost']==modes['QueryGraph']
        selected=[];ctx=b['context']
        for size in range(min(3,len(modes['QueryGraph'])),0,-1):
            trial=view(modes['QueryGraph'][:size],sources,ids)
            if count(trial)<=saved['budget']:selected=modes['QueryGraph'][:size];ctx=trial;break
        for g in selected:
            doc=docs[g['doc_id']]['content']
            assert doc[slice(*g['question_span'])]==g['question_quote'] and doc[slice(*g['reply_span'])]==g['reply_quote']
        assert count(ctx)<=saved['budget']
        methods={'B':b,'SourceOnly':dict(context=sources,prompt_tokens=count(sources))}
        for mode in modes:methods[mode]=dict(context=ctx,context_sha256=digest(ctx),prompt_tokens=count(ctx),selected_chunk_ids=ids)
        write(out/'contexts'/f'{qid}.json',dict(qid=qid,question=q['question'],type=q['type'],budget=saved['budget'],methods=methods))
        write(out/'traces'/f'{qid}.json',dict(parsed=parsed,relation_terms=terms,candidates=modes['QueryGraph'],selected=selected))
        stats.append(dict(qid=qid,type=q['type'],enabled=parsed['enabled'],candidates=len(modes['QueryGraph']),selected=len(selected),changed=bool(selected),token_count=count(ctx)))
        if n%100==0:print(f'reply groups {n}/637',flush=True)
    assert len(stats)==637 and all(sha(ROOT/p)==h for p,h in inputs.items())
    write(out/'input_seal.json',dict(input_sha256=inputs,forbidden_reference_reads=0))
    results=dict(status='SEALED_LOCAL_VIEWS_NOT_ACC',queries=637,source_adjacent_pairs=len(all_pairs),activated=sum(r['enabled'] for r in stats),changed=sum(r['changed'] for r in stats),groups=sum(r['selected'] for r in stats),
        graph_strongpost_equal=637,new_ACC=None,new_reader_answers=0,network_calls=0,semantic_event_identity=False,rows=stats,seconds=time.perf_counter()-start)
    write(out/'results.json',results)
    write(out/'selection_seal.json',dict(files_sha256={str(p.relative_to(out)):sha(p) for folder in ['contexts','traces'] for p in (out/folder).glob('*.json')}))
    print({k:v for k,v in results.items() if k!='rows'})


if __name__=='__main__':main()
