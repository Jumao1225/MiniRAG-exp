"""External current WD evidence is evaluation-only, never fed into repair methods."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import urllib.request
from urllib.parse import urlencode
from run_experiment import *

def fetch(revision_snapshots=False):
    rows=read(RUN/'audit/review_candidates.json')
    qids=sorted({r[k].rsplit('/',1)[-1] for r in rows for k in ['reference','predicted']})
    jobs=[]
    for offset in range(0,len(qids),12):
        params=dict(action='wbgetentities',ids='|'.join(qids[offset:offset+12]),props='info|labels|descriptions|claims|sitelinks',languages='en',format='json')
        jobs.append((offset//12,'https://www.wikidata.org/w/api.php?'+urlencode(params)))
    def one(job):
        n,url=job;dest=RUN/('audit/raw_revision' if revision_snapshots else 'audit/raw')/f'wd_batch_{n}.json'
        if dest.exists():return dict(batch=n,url=url,status='cached',sha256=sha(dest))
        now=datetime.now(timezone.utc).isoformat()
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'MiniRAG-Research-Entity-Audit/1.0','Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=35) as res:data=json.loads(res.read(12_000_000))
            write(dest,data)
            return dict(batch=n,url=url,status='ok',sha256=sha(dest),retrieved_at_utc=now)
        except Exception as e:return dict(batch=n,url=url,status='unavailable',error_type=type(e).__name__,http_status=getattr(e,'code',None),retrieved_at_utc=now)
    with ThreadPoolExecutor(max_workers=3) as pool:log=list(pool.map(one,jobs))
    write(RUN/('audit/revision_fetch_log.json' if revision_snapshots else 'audit/fetch_log.json'),log);print('Fetched',len(qids),'WD entities',Counter(x['status'] for x in log))

def fetch_revision_snapshots():fetch(revision_snapshots=True)

def adjudicate():
    entities={}
    for p in (RUN/'audit/raw').glob('wd_batch_*.json'):entities.update(read(p).get('entities',{}))
    for p in (RUN/'audit/raw_revision').glob('wd_batch_*.json'):entities.update(read(p).get('entities',{}))
    ledger=[]
    for r in read(RUN/'audit/review_candidates.json'):
        out=dict(r);snap={}
        for role in ['reference','predicted']:
            qid=r[role].rsplit('/',1)[-1];e=entities.get(qid,{})
            vals=[x.get('mainsnak',{}).get('datavalue',{}).get('value') for x in e.get('claims',{}).get('P345',[])]
            vals=[v for v in vals if isinstance(v,str)]
            snap[role]=dict(qid=qid,label=e.get('labels',{}).get('en',{}).get('value'),imdb=vals,
                revision=e.get('lastrevid'),url='https://www.wikidata.org/wiki/'+qid,
                entity_data_url='https://www.wikidata.org/wiki/Special:EntityData/'+qid+'.json',
                description=e.get('descriptions',{}).get('en',{}).get('value'))
        def normalized(v):return re.sub(r'^(tt|nm)','',v).lstrip('0')
        focus=normalized(r['source_imdb']);ref={normalized(v) for v in snap['reference']['imdb']};pred={normalized(v) for v in snap['predicted']['imdb']}
        verified=bool(focus in ref and pred and focus not in pred)
        out.update(external=snap,verification='reference_disagreement_with_external_identifier_corroboration' if verified else 'uncertain_external_evidence_insufficient',
            externally_corroborated_wrong_prediction=verified,independent_human_review=False,
            original_source_wrong_link=False,artificial_injection=False,
            evidence_rule='Source DBpedia IMDb matches current WD reference IMDb, differs from nonempty predicted WD IMDb; titles/descriptions retained for review. Shared upstream and external-ID errors remain possible.')
        ledger.append(out)
    write(RUN/'audit/review_ledger.json',ledger)
    print(Counter(r['verification'] for r in ledger))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['fetch','fetch_revision_snapshots','adjudicate']);globals()[p.parse_args().stage]()
