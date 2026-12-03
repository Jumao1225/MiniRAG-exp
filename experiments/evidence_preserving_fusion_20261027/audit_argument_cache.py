"""Read-only source receipt audit of every ArgumentOnly cached prediction.

Only writes a new certificate/report under the already sealed typed_join_v1.
No new model/API calls; no missing prediction is imputed.
"""
from __future__ import annotations
import csv,copy,json,socket,sys
from pathlib import Path
sys.dont_write_bytecode=True
import run_event_binding_acc as app

RUN=app.BASE/'typed_join_v1'


def main():
    def no_network(*args,**kwargs):raise RuntimeError('Cache audit forbids requests')
    socket.socket.connect=no_network;socket.create_connection=no_network
    app.indexed.install_decoder();raw_loader=app.ev.load_rating;valid={}
    def load(parent,job,packet):
        key=(str(parent),job['payload_sha256'],packet['case_id'])
        if key not in valid:
            value=raw_loader(parent,job,packet)
            if value is None:raise ValueError('Missing cached source review')
            valid[key]=value
        return valid[key]
    seal=app.ev.read(RUN/'selection_seal.json')
    assert all(app.runner.sha(RUN/p)==h for p,h in seal['files_sha256'].items())
    replay=app.ev.read(RUN/'cached_replay_rows.json')['ArgumentOnly']
    assert len(replay)==637 and len({r['qid'] for r in replay})==637
    plans={};rows=[]
    for number,item in enumerate(replay,1):
        assert item['status']=='exact_input_cached_replay' and item['rating'] is not None
        context=app.ev.read(RUN/'contexts'/(item['qid']+'.json'))['methods']['ArgumentOnly']['context']
        path=app.ROOT/item['receipt_path'];parent=path.parent.parent
        assert app.runner.sha(path)==item['receipt_sha256']
        if parent not in plans:
            gp=app.ev.read(parent/'generation_plan.json')
            rp=app.ev.read(parent/'review_plan.json')
            ap=app.ev.read(parent/'adjudication_plan.json')
            plans[parent]=dict(generations={(j['query_id'],j['payload_sha256']):j for j in gp['jobs']},
                reviews={(j['case_id'],j['reviewer']):j for j in rp['jobs']},
                adjudications={j['case_id']:j for j in ap['jobs']})
        source=plans[parent];job=source['generations'][(item['qid'],item['payload_sha256'])]
        receipt=app.ev.valid_receipt(path,job);assert receipt is not None
        assert receipt['answer']==item['answer'] and any(context in m['content'] for m in job['payload']['messages'])
        assert job['payload']['messages'][-1]['content']==item['question']
        assert job['payload']['model']==app.runner.MODEL and job['payload']['temperature']==0 and job['payload']['max_tokens']==4096
        case=item['rating']['case_id'];packet=app.ev.read(parent/'masked_review/cases'/(case+'.json'))
        assert packet['answer']==receipt['answer'] and packet['question']==item['question']
        graph,sources=app.ev.sources_from_context(context)
        assert packet['actual_sources']==sources and packet['actual_graph_context']==graph
        a,b=[load(parent,source['reviews'][(case,role)],packet) for role in ['A','B']]
        if (a['task_verdict'],a['support_verdict'])==(b['task_verdict'],b['support_verdict']):rating=a
        else:rating=load(parent,source['adjudications'][case],packet)
        assert (rating['task_verdict'],rating['support_verdict'])==(item['rating']['task_verdict'],item['rating']['support_verdict'])
        rows.append(dict(qid=item['qid'],type=item['type'],question=item['question'],answer=item['answer'],
            task_verdict=rating['task_verdict'],support_verdict=rating['support_verdict'],
            generation_payload_sha256=item['payload_sha256'],source_receipt=item['receipt_path']))
        if number%100==0:print('argument cached receipt audit '+str(number)+'/637',flush=True)
    counts=dict(correct=sum(r['task_verdict']=='correct' for r in rows),
        fully_supported=sum(r['support_verdict']=='fully_supported' for r in rows),
        joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in rows))
    expected=app.ev.read(RUN/'evaluation_summary.json')['cached_replay']['ArgumentOnly']['counts_on_known']
    assert counts==expected
    assert all(app.runner.sha(RUN/p)==h for p,h in seal['files_sha256'].items())
    certificate=dict(status='PASS_FULL637_EXACT_INPUT_ARGUMENT_CACHE_AUDIT',queries=637,counts=counts,
        rates={k:100*v/637 for k,v in counts.items()},unique_valid_review_receipts=len(valid),
        source_review_decoder_unchanged=True,all_actual_contexts_questions_answers_and_witnesses_bound=True,
        new_generation_calls=0,new_review_calls=0,disclosure='Post-hoc development replay of exact inputs and previously resolved same-model AI labels; not new independent generations or human gold.',
        completed_at=app.now())
    app.ev.write(RUN/'argument_cache_verification.json',certificate)
    app.ev.write(RUN/'argument_cached_predictions.json',rows)
    with (RUN/'argument_cached_predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(certificate,flush=True)


if __name__=='__main__':main()
