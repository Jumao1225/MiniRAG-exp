"""Pre-fixed no-identifier cohort and bounded, stratified truth audit."""
import argparse,hashlib,json,re,random,sys
from collections import defaultdict,Counter
from pathlib import Path

BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[2]
sys.path.insert(0,str(BASE.parent/'real_alignment'))
import run_experiment as old
read,write,sha,load=old.read,old.write,old.sha,old.load
OLD=old.RUN;RUN=BASE/'runs/v1'
EXPLICIT={'imdbId','isbn','issn','oclc','lcc','dcc','viafId','individualisedGnd','meshId','omim','inseeCode','isoCodeRegion',
 'iso6391Code','iso6392Code','iso6393Code','municipalityCode','facilityId','nrhpReferenceNumber','iataAirlineCode',
 'icaoAirlineCode','iataLocationIdentifier','icaoLocationIdentifier','nutsCode','serviceNumber','agencyStationCode',
 'code','callSign','formerCallsign','icd10','icd9','icdo','gridReference','identificationSymbol','shareSource'}

def exclusion(attrs):
    reasons=[]
    for p,vs in attrs.items():
        local=p.rsplit('/',1)[-1]
        if local in EXPLICIT or re.search(r'Id$|ID$|Code$|Identifier$',local):reasons.append(p)
        if any(re.search(r'https?://|www\.',v) for v in vs):reasons.append('URL_LITERAL:'+p)
    return sorted(set(reasons))

def prepare():
    attrs,rels=load();rows=read(OLD/'paris/test_audit.json');cohort=[];excluded=[]
    for r in rows:
        if not r['right']:continue
        reasons=exclusion(r['source_attributes'])
        if reasons:excluded.append(dict(left=r['left'],status=r['status'],reasons=reasons));continue
        n=len(r['source_attributes']);stratum='0' if n==0 else '1' if n==1 else '2+'
        cohort.append(dict(left=r['left'],predicted=r['right'],reference=r['reference'],score=r['score'],
            reference_status=r['status'],stratum=stratum,source_attributes=r['source_attributes'],
            source_neighborhood=r['source_neighborhood'],predicted_attributes=r['target_attributes'],
            predicted_neighborhood=r['target_neighborhood'],reference_attributes=r['reference_attributes'],
            reference_neighborhood=rels[1].get(r['reference'],[])))
    sample=[]
    for status in ['heldout_reference_disagreement','reference_agreement']:
        for stratum in ['0','1','2+']:
            pool=sorted([r for r in cohort if r['reference_status']==status and r['stratum']==stratum],key=lambda r:r['left'])
            random.Random('hard61019:'+status+':'+stratum).shuffle(pool)
            sample+=pool[:12]
    write(RUN/'protocol.json',dict(date='2026-10-19',seed=61019,exclusion_properties=sorted(EXPLICIT),
        exclusion_rule='No source1 reliable catalog/code ID or URL literal, even when not currently comparable across KGs; all entity URIs remain opaque identifiers, never cross-KG identity proof.',
        cohort='ALL matched PARIS test predictions passing source-local exclusion, regardless of baseline success',
        audit_rule='12 per reference status x source-attribute-count 0/1/2+ =72; fixed before new method scores or external evidence',
        truth_rule='Reference alone not confirmation. At least two independent NON-ID descriptive attribute families plus grounded neighbor corroboration, or a documented manual source-level identity proof. Birth date/year count as one family. Names copied from reference WD are NOT source names.',
        pilot_gate='At least 10 externally corroborated wrong source entities and 10 corroborated correct controls before claiming a meaningful hard-case repair pilot; operational gate, not a power analysis.',
        no_new_llm=True,manual_injections=0,source_hashes={p:sha(ROOT/p) for p in [
            'minirag/operate.py','minirag/utils.py','minirag/kg/networkx_impl.py',
            'experiments/research_direction/REAL_ALIGNMENT_ERROR_GRAPHRAG_VALIDATION.md']},
        old_predictions_sha256=sha(OLD/'paris/test_predictions.json')))
    write(RUN/'cohort.json',cohort);write(RUN/'excluded.json',excluded);write(RUN/'audit_sample.json',sample)
    # Source-local data and the prediction are public to methods. Truth stays apart.
    write(RUN/'public_pairs.json',[{k:v for k,v in r.items() if k not in ['reference','reference_status','reference_attributes','reference_neighborhood']} for r in cohort])
    write(RUN/'eval_only/references.json',{r['left']:dict(reference=r['reference'],status=r['reference_status']) for r in cohort})
    print('Cohort',Counter(r['reference_status'] for r in cohort),'sample',Counter((r['reference_status'],r['stratum']) for r in sample))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare']);globals()[p.parse_args().stage]()
