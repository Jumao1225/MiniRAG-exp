"""Bounded public-source audit. Mismatches are candidates, never automatic errors.

prepare: local OpenEA source rows. fetch: public WD/DBpedia/API metadata only.
summarize: conservative provisional audit statuses, no use in method inference.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import re
import urllib.request
from urllib.parse import urlencode

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
OLD=ROOT/'experiments/research_direction/false_bridge/data/openea'
RUN=BASE/'runs/v1/natural'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def prepare():
    links={}
    for split in ['train_links','valid_links','test_links']:
        links.update(line.split('\t') for line in (OLD/'721_5fold/1'/split).read_text().splitlines())
    attrs=defaultdict(lambda:defaultdict(list))
    for line in (OLD/'attr_triples_1').read_text().splitlines():
        s,p,o=line.split('\t',2)
        attrs[s][p].append(o)
    selected=[]
    for predicate,kind in [('http://dbpedia.org/ontology/imdbId','imdb'),('http://dbpedia.org/ontology/birthDate','birth_date')]:
        eligible=sorted(s for s in attrs if predicate in attrs[s] and s in links)
        random.Random(61019).shuffle(eligible)
        for s in eligible[:24]:
            selected.append(dict(id='N'+str(len(selected)).zfill(3),kind=kind,left=s,right=links[s],
                original_alignment=[s,links[s]],alignment_basis='OpenEA released benchmark link; not independently verified truth',
                properties=dict(attrs[s]),focus_property=predicate,focus_values=attrs[s][predicate],
                provenance='natural_released_alignment_not_injected'))
    write(RUN/'candidates.json',selected)
    write(RUN/'protocol.json',dict(date='2026-10-19',n=len(selected),seed=61019,
        selection='24 IMDb + 24 birthDate rows, selected before external comparison; not representative',
        decision_rules=['Identifier/date mismatch alone is not confirmed identity error.',
            'Current-vs-old disagreement can be version drift or source fact error.',
            'Confirmed error needs original sameAs/link snapshot AND independent evidence of distinct entities.',
            'Encoded E identifiers are benchmark-local, not live DBpedia resource titles.'],
        source_hashes={str(p.relative_to(ROOT)):sha(p) for p in [OLD/'attr_triples_1']+[OLD/'721_5fold/1'/s for s in ['train_links','valid_links','test_links']]}))
    print('Prepared',len(selected),'natural alignment candidates')


def fetch_url(item):
    name,url=item
    dest=RUN/'raw'/f'{name}.json'
    if dest.exists():return dict(name=name,status='cached',path=str(dest))
    started=datetime.now(timezone.utc).isoformat()
    req=urllib.request.Request(url,headers={'User-Agent':'MiniRAG-Research-Diagnostic/1.0 (public read-only research)',
                                           'Accept':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=25) as response:
            data=response.read(12_000_000)
            obj=json.loads(data)
        write(dest,obj)
        return dict(name=name,url=url,status='ok',retrieved_at_utc=started,sha256=sha(dest),bytes=len(data))
    except Exception as e:
        return dict(name=name,url=url,status='unavailable',error_type=type(e).__name__,http_status=getattr(e,'code',None),retrieved_at_utc=started)


def fetch():
    rows=read(RUN/'candidates.json')
    items=[]
    # Batches preserve IDs and all source claims for review. No local corpus upload.
    for i in range(0,len(rows),12):
        ids='|'.join(r['right'].rsplit('/',1)[-1] for r in rows[i:i+12])
        params=dict(action='wbgetentities',ids=ids,props='labels|descriptions|claims|sitelinks',languages='en',format='json')
        items.append((f'wd_batch_{i//12}','https://www.wikidata.org/w/api.php?'+urlencode(params)))
    for i,r in enumerate(rows[:8]):
        qid=r['right'].rsplit('/',1)[-1]
        items.append((f'wd_single_{qid}',f'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json'))
    items.extend([
        ('github_sameas_issues','https://api.github.com/search/issues?'+urlencode(dict(q='repo:dbpedia/extraction-framework sameAs'))),
        ('hf_mirror_tree','https://huggingface.co/api/datasets/matchbench/openea-d-w-15k-v1/tree/main?recursive=true'),
        ('dbpedia_obama','https://dbpedia.org/data/Barack_Obama.json'),
        ('dbpedia_us_government','https://dbpedia.org/data/Federal_government_of_the_United_States.json')])
    with ThreadPoolExecutor(max_workers=4) as executor:
        records=list(executor.map(fetch_url,items))
    write(RUN/'fetch_log.json',records)
    for r in records:print(r['name'],r['status'],r.get('http_status'),flush=True)


def summarize():
    entities={}
    for p in (RUN/'raw').glob('wd_*.json'):
        entities.update(read(p).get('entities',{}))
    reviews=[]
    for row in read(RUN/'candidates.json'):
        qid=row['right'].rsplit('/',1)[-1]
        entity=entities.get(qid)
        record=dict(row,decision='unverified_natural_candidate',confirmed_natural_error=False,
                    independent_review=False,reason='External entity evidence unavailable')
        if entity is not None:
            claim='P345' if row['kind']=='imdb' else 'P569'
            values=[]
            for statement in entity.get('claims',{}).get(claim,[]):
                v=statement.get('mainsnak',{}).get('datavalue',{}).get('value')
                if isinstance(v,str):values.append(v)
                elif isinstance(v,dict) and 'time' in v:values.append(v['time'])
            source_values=[re.sub(r'^"|"\^\^.*$','',v) for v in row['focus_values']]
            def normalize(v):
                if row['kind']=='imdb':return v.removeprefix('tt').removeprefix('nm').lstrip('0')
                return v.lstrip('+').split('T')[0]
            agreement=bool({normalize(v) for v in source_values}&{normalize(v) for v in values})
            record.update(wd_label=entity.get('labels',{}).get('en',{}).get('value'),
                          wd_lastrevid=entity.get('lastrevid'),wd_property=claim,wd_values=values,
                          enwiki_title=entity.get('sitelinks',{}).get('enwiki',{}).get('title'),
                          evidence_urls=[f'https://www.wikidata.org/wiki/{qid}',f'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json'],
                          decision='attribute_agreement_not_identity_proof' if agreement else 'uncertain_attribute_disagreement' if values else 'uncertain_missing_attribute',
                          reason='Agreement is corroboration, not full identity validation.' if agreement else 'Could be source error, drift, qualifier/version difference or wrong identity; not adjudicated.')
        reviews.append(record)
    write(RUN/'review_ledger.json',reviews)
    counts={k:sum(r['decision']==k for r in reviews) for k in sorted({r['decision'] for r in reviews})}
    write(RUN/'summary.json',dict(n=len(reviews),counts=counts,confirmed_natural_errors=0,
        verdict='No independently confirmed natural wrong alignment in this bounded audit; this does not establish absence.',
        natural_rows_never_used_as_error_labels_for_methods=True))
    print(counts)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','fetch','summarize'])
    a=parser.parse_args();globals()[a.stage]()
