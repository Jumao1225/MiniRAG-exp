"""Frozen-candidate, all637 unified witness unit comparison; offline only."""
import hashlib,json,os,socket,sys,time
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];LI=ROOT/'experiments/evidence_preserving_fusion_20261027'
sys.path.insert(0,str(LI))
from local_stage1 import tokenizer_and_prompt
from unified_units import pack,schedule,render_units
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf-8')

def main():
    out=BASE/'runs/unifiedv1';out.mkdir(parents=True,exist_ok=False);inputs={};start=time.perf_counter()
    def offline(*a,**kw):raise RuntimeError('Network forbidden')
    socket.socket.connect=offline;socket.create_connection=offline
    def public(p):
        rel=p.relative_to(ROOT).as_posix();assert not any(t in '/'+rel for t in ['/qa/','probe','residual_audit','native_','/responses/','/reviews/','support_mapping'])
        inputs[rel]=sha(p);return read(p)
    files=[Path(__file__),BASE/'unified_units.py',BASE/'UNIFIED_PROTOCOL.md',LI/'local_stage1.py',ROOT/'minirag/prompt.py']
    write(out/'protocol_seal.json',dict(code_sha256={str(p.relative_to(ROOT)):sha(p) for p in files},network_calls=0,new_ACC=None))
    for p in files:
        dest=out/'source_snapshot'/p.name;dest.parent.mkdir(exist_ok=True);dest.write_bytes(p.read_bytes())
    queries=public(LI/'typed_join_acc_v1/queries.json');turns=public(LI/'turn_binding_v2/source_graph.json')['turns']
    encoder,prompt=tokenizer_and_prompt();rows=[]
    for n,q in enumerate(queries,1):
        qid=str(q['id']);saved=public(BASE/'runs/replyv2/contexts'/f'{qid}.json');b=saved['methods']['B'];ids=b['selected_chunk_ids']
        sources='-----Sources-----'+b['context'].split('-----Sources-----',1)[1]
        direct_trace=public(LI/'turn_binding_v2/traces'/f'{qid}.json');reply_trace=public(BASE/'runs/replyv2/traces'/f'{qid}.json')
        def member(turn_id,quote,start,end,chunks):
            t=turns[turn_id]
            return dict(turn_id=turn_id,doc_id=t['doc_id'],speaker=t['speaker'],speaker_status=t['speaker_status'],
                header_start=t['start'],header_end=t['header_end'],start=start,end=end,quote=quote,required_chunks=chunks)
        direct=[]
        for rank,r in enumerate(direct_trace['ranked_records'],1):
            members=[member(r['turn_id'],r['quote'],r['start'],r['end'],r['required_chunk_ids'])]
            previous=turns.get(r.get('adjacent_question_turn_id'))
            if previous:members.insert(0,member(previous['id'],previous['body'],previous['body_start'],previous['body_end'],r['required_chunk_ids']))
            direct.append(dict(id='direct-'+r['turn_id'],kind='direct',answer_turn_id=r['turn_id'],rank=rank,members=members))
        replies=[]
        for rank,r in enumerate(reply_trace['candidates'],1):
            chunks=r['required_chunks'];members=[]
            for a in r['topic_witness']['anchors']:members.append(member(a['turn_id'],a['quote'],a['span'][0],a['span'][1],chunks))
            members.extend([member(r['question_turn_id'],r['question_quote'],*r['question_span'],chunks),member(r['reply_turn_id'],r['reply_quote'],*r['reply_span'],chunks)])
            replies.append(dict(id=r['id'],kind='reply',answer_turn_id=r['reply_turn_id'],rank=rank,members=members))
        count=lambda s:len(encoder.encode(prompt.format(context_data=s,response_type='Multiple Paragraphs'),disallowed_special=()))+len(encoder.encode(q['question'],disallowed_special=()))
        render=lambda us:render_units(us,sources,ids)
        methods={'B':b,'SourceOnly':dict(context=sources,prompt_tokens=count(sources),selected_chunk_ids=ids)};traces={}
        for name,ordered in [('DirectOnly',direct),('ReplyOnly',replies),('Unified',schedule(direct,replies))]:
            result=pack(ordered,render,count,saved['budget'],b['context']);ctx=result['context'];tokens=count(ctx)
            assert tokens<=saved['budget'] and ctx.split('-----Sources-----',1)[1]==b['context'].split('-----Sources-----',1)[1]
            methods[name]=dict(context=ctx,prompt_tokens=tokens,selected_chunk_ids=ids,context_sha256=hashlib.sha256(ctx.encode()).hexdigest())
            traces[name]=result
        methods['FlatUnified']=dict(methods['Unified'])
        write(out/'contexts'/f'{qid}.json',dict(qid=qid,question=q['question'],type=q['type'],budget=saved['budget'],methods=methods))
        write(out/'traces'/f'{qid}.json',traces)
        rows.append(dict(qid=qid,type=q['type'],selected={m:len(v['selected']) for m,v in traces.items()},
            changed={m:methods[m]['context']!=b['context'] for m in traces},units_by_kind={k:sum(u['kind']==k for u in traces['Unified']['selected']) for k in ['direct','reply']}))
        if n%100==0:print(f'unified {n}/637',flush=True);write(out/'monitor_state.json',dict(pid=os.getpid(),stage='selecting',completed=n))
    assert len(rows)==637 and all(sha(ROOT/p)==h for p,h in inputs.items())
    write(out/'input_seal.json',dict(input_sha256=inputs,reference_reads=0))
    write(out/'selection_seal.json',dict(files_sha256={str(p.relative_to(out)):sha(p) for d in ['contexts','traces'] for p in (out/d).glob('*.json')}))
    result=dict(status='SEALED_NOT_NEW_ACC',queries=637,rows=rows,new_ACC=None,new_answers=0,network_calls=0,seconds=time.perf_counter()-start)
    write(out/'results.json',result);write(out/'monitor_state.json',dict(stage='completed',completed=637))
    print({k:v for k,v in result.items() if k!='rows'})

if __name__=='__main__':main()
