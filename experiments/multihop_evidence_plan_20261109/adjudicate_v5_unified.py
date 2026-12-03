"""Resolve verifier quote-location errors separately from Reader citations."""
import json
from collections import Counter

from evaluate import read, write
from selector_v5_unified import BLOCK, CITE, FRESH, OUT, normalize, quote_present, summarize


def inputs():
    cases=read(OUT/'selection.json')
    plan=read(OUT/'reader_plan.json')['mapping']
    replies={}
    for key in {k for arms in plan.values() for k in arms.values()}:
        p=FRESH/'receipts/reader'/f'{key}.json'
        replies[key]=read(p if p.exists() else OUT/'receipts/reader'/f'{key}.json')
    single=OUT/'support_single.json'
    return cases,plan,replies,read(OUT/'correct.json'),read(single if single.exists() else OUT/'support.json')


def relocate(cases,raw):
    repairs={}
    for q,arms in raw['rows'].items():
        for arm,row in arms.items():
            if row['supported'] is not None or row['support_review'].get('supported') is not True:
                continue
            blocks=dict(BLOCK.findall(cases[q]['arms'][arm]['context']))
            witnesses=row['support_review'].get('witnesses') or []
            changes=[]
            if not witnesses or len(witnesses)!=len(row['witness_checks']):
                continue
            for ok,w in zip(row['witness_checks'],witnesses):
                if ok:
                    continue
                if not isinstance(w,dict):
                    break
                source=str(w.get('id') or '')
                ids=CITE.findall(source)
                if not ids:
                    break
                doc='_'.join(ids[0].split('_')[:2])
                quote=normalize(str(w.get('quote') or ''))
                nearby=[cid for cid,b in blocks.items() if cid.startswith(doc+'_')
                        and quote_present(quote,normalize(b))]
                if not nearby:
                    break
                changes.append(dict(reviewer_source=source,verified_sources=nearby,quote=w['quote']))
            else:
                if changes:
                    repairs[row['key']]=dict(values={'supported':True},
                        method='same_document_witness_relocation',witnesses=changes)
    return repairs


def main():
    cases,plan,replies,cr,sr=inputs()
    raw=read(OUT/'summary.json')
    fixes=relocate(cases,raw)
    write(OUT/'witness_relocations.json',fixes)
    manual=OUT/'review_adjudication.json'
    for key,edit in (read(manual).items() if manual.exists() else ()):
        original=fixes.get(key,{}).get('values',{})
        fixes[key]=dict(edit,values={**original,**edit['values']})
    print('revisions',Counter(r['method'] for r in fixes.values()))
    summarize(cases,plan,replies,cr,sr,fixes)


if __name__=='__main__':
    main()
