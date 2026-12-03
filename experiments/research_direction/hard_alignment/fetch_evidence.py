"""Evaluation-only current entity evidence; no identifier-based adjudication."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from urllib.parse import urlencode
import urllib.request
from audit_hard import *

def main():
    rows=read(RUN/'audit_sample.json');ids=sorted({r[k].rsplit('/',1)[-1] for r in rows for k in ['predicted','reference']})
    prior={}
    for folder in [BASE.parent/'real_alignment/runs/v1/audit/raw_revision',BASE.parent/'structural_contamination/runs/v1/natural/raw']:
        for p in folder.glob('wd_*.json'):
            for key,e in read(p).get('entities',{}).items():
                if e.get('lastrevid'):prior[key]=e
    cached={k:v for k,v in prior.items() if k in ids};write(RUN/'evidence/cached_entities.json',dict(entities=cached))
    missing=[q for q in ids if q not in cached];jobs=[]
    for offset in range(0,len(missing),10):
        params=dict(action='wbgetentities',ids='|'.join(missing[offset:offset+10]),props='info|labels|aliases|descriptions|claims|sitelinks',languages='en',format='json')
        jobs.append((offset//10,'https://www.wikidata.org/w/api.php?'+urlencode(params)))
    def one(job):
        i,url=job;dest=RUN/'evidence/raw'/f'wd_batch_{i}.json'
        if dest.exists():return dict(batch=i,url=url,status='cached',sha256=sha(dest))
        stamp=datetime.now(timezone.utc).isoformat()
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'MiniRAG-Hard-EA-Audit/1.0'}),timeout=35) as response:
                data=json.loads(response.read(12_000_000))
            write(dest,data);return dict(batch=i,url=url,status='ok',retrieved_at_utc=stamp,sha256=sha(dest))
        except Exception as e:return dict(batch=i,url=url,status='unavailable',error_type=type(e).__name__,http_status=getattr(e,'code',None))
    with ThreadPoolExecutor(max_workers=3) as pool:logs=list(pool.map(one,jobs))
    write(RUN/'evidence/fetch_log.json',dict(unique_entities=len(ids),prior_cache=len(cached),requests=logs))
    print('External evidence',len(ids),'unique,',len(cached),'cached;',Counter(r['status'] for r in logs))

if __name__=='__main__':main()
