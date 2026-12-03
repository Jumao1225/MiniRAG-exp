"""Oracle feasibility only: exact-token full source witness packs, never sent."""
import csv
import io
import itertools
import os
import sys
import tiktoken
import run_generation as g

def main():
    sys.path.insert(0,str(g.ROOT/'experiments/h2_gold_restore'))
    import experiment as e
    os.environ['TIKTOKEN_CACHE_DIR']=str(g.ROOT/'experiments/evidence_loss_ablation/cache/tiktoken')
    enc=tiktoken.get_encoding('o200k_base'); source=g.read(g.RUN/'mechanism_source_inputs.json')
    jobs=g.read(g.PLAN)['jobs']; out=[]
    shared=g.read(g.ROOT/'experiments/h3_selectors/runs/v1/shared.json')
    for c in source['cases']:
        if not c['reference_sources']: continue
        q=g.read(g.ROOT/f"experiments/h3_selectors/runs/v1/inputs/{c['query_id']}.json")
        lookup={s['timestamp']:s['full_text'] for s in c['reference_sources']}
        payload=next(j['payload'] for j in jobs if j['query_id']==c['query_id'] and j['method']=='Original')
        original=next(j for j in jobs if j['query_id']==c['query_id'] and j['method']=='Original')
        origctx=q['prefix']+'-----Sources-----\n```csv\n'+e.csv_text([['id','content']]+[[i,shared['texts'][cid]] for i,cid in enumerate(q['original_ids'])])+'\n```\n'
        assert e.payload(q['question'],origctx,payload['model'])==payload
        # All possible witness row orders; report min/max (at most four rows).
        packs=[]
        for ts in c['reference_minimal_witness_sets']:
            counts=[]
            for order in itertools.permutations(ts):
                b=io.StringIO(); w=csv.writer(b,lineterminator='\r\n'); w.writerows([['id','content']]+[[i,lookup[t]] for i,t in enumerate(order)])
                ctx=q['prefix']+'-----Sources-----\n```csv\n'+b.getvalue()+'\n```\n'
                messages=e.payload(q['question'],ctx,payload['model'])['messages']
                counts.append(sum(len(enc.encode(m['content'],disallowed_special=())) for m in messages))
            packs.append(dict(timestamps=ts,min_prompt_tokens=min(counts),max_prompt_tokens=max(counts),
                within_original_cap_all_orders=max(counts)<=original['prompt_tokens_o200k']))
        out.append(dict(query_id=c['query_id'],original_cap=original['prompt_tokens_o200k'],witness_packs=packs,
            any_full_source_witness_fits=any(p['within_original_cap_all_orders'] for p in packs)))
    g.write(g.RUN/'budget_witness_audit.json',dict(scope='17 source-grounded common Gold-incomplete cases; excludes unverified blog premise',
        diagnostic='Oracle full-document packs with fixed prefix/template and exact o200k count; not a selector, not generated answers, no Gold used at inference.',
        feasible=sum(r['any_full_source_witness_fits'] for r in out),n=len(out),rows=out))
    print('Full-source witness feasibility:',sum(r['any_full_source_witness_fits'] for r in out),'/',len(out))

if __name__=='__main__': main()
