"""Conservative, independently inspectable NON-ID corroboration ledger.

Absence, a different QID, a missing gold pair, and a lone differing attribute
never suffice to confirm an error. This is automated triage, not human gold.
"""
from audit_hard import *
DB='http://dbpedia.org/ontology/';WD='http://www.wikidata.org/entity/'
ATTR=[('birthDate','P569','birth'),('deathDate','P570','death'),('birthName','P1477','name'),
      ('alias','aliases','name'),('releaseDate','P577','release'),('foundingDate','P571','inception'),
      ('dissolutionDate','P576','dissolution'),('runtime','P2047','duration'),
      ('episodeNumber','P1545','ordinal')]
RELS=[('director','P57'),('writer','P58'),('musicComposer','P86'),('cinematography','P344'),
      ('producer','P162'),('starring','P161'),('series','P179'),('country','P17'),('language','P364'),
      ('birthPlace','P19'),('deathPlace','P20'),('spouse','P26'),('capital','P36'),
      ('artist','P175'),('recordLabel','P264'),('genre','P136'),('location','P276')]

def entities():
    result=read(RUN/'evidence/cached_entities.json').get('entities',{})
    for p in (RUN/'evidence/raw').glob('*.json'):result.update(read(p).get('entities',{}))
    return result

def wd_values(e,p):
    if p=='aliases':return [x['value'] for x in e.get('aliases',{}).get('en',[])]+[e.get('labels',{}).get('en',{}).get('value','')]
    result=[]
    for x in e.get('claims',{}).get(p,[]):
        if x.get('rank')=='deprecated':continue
        v=x.get('mainsnak',{}).get('datavalue',{}).get('value')
        if isinstance(v,str):result.append(v)
        elif isinstance(v,dict):
            if 'time' in v and v.get('precision',0)>=11:result.append(v['time'].lstrip('+').split('T')[0])
            elif 'amount' in v:
                z=float(v['amount'])
                if p=='P2047':z*= {'Q7727':60,'Q11574':1,'Q25235':3600}.get(v.get('unit','').rsplit('/',1)[-1],float('nan'))
                result.append(str(z))
            elif 'text' in v:result.append(v['text'])
            elif 'id' in v:result.append(v['id'])
    # Episode ordinal may be a qualifier on part-of-series rather than P1545.
    if p=='P1545':
        for x in e.get('claims',{}).get('P179',[]):
            for q in x.get('qualifiers',{}).get('P1545',[]):
                v=q.get('datavalue',{}).get('value')
                if isinstance(v,str):result.append(v)
    return list(dict.fromkeys(v for v in result if v))

def compare(row,e,train):
    attributes=[];families=set();conflicts=[]
    for a,b,family in ATTR:
        av=row['source_attributes'].get(DB+a,[]);bv=wd_values(e,b)
        if not av or not bv:continue
        def equal(x,y):
            if family in ['duration','ordinal']:
                try:return abs(float(x)-float(y))<=max(1e-6,.002*abs(float(x)))
                except ValueError:return False
            return re.sub(r'\W+',' ',str(x)).strip().casefold()==re.sub(r'\W+',' ',str(y)).strip().casefold()
        matches=[(x,y) for x in av for y in bv if equal(x,y)]
        if matches:families.add(family)
        else:conflicts.append(family)
        attributes.append(dict(family=family,db_property=a,wd_property=b,source_values=av,target_values=bv,match=bool(matches)))
    neighborhoods=[]
    for a,b in RELS:
        mapped={train[o].rsplit('/',1)[-1] for p,o in row['source_neighborhood'] if p==DB+a and o in train}
        target=set(wd_values(e,b))
        if mapped and target:neighborhoods.append(dict(db_property=a,wd_property=b,source_neighbors=sorted(mapped),target_neighbors=sorted(target),shared=sorted(mapped&target)))
    return dict(attribute_evidence=attributes,matched_families=sorted(families),conflicting_families=sorted(set(conflicts)),
        neighborhood_evidence=neighborhoods,grounded_shared_neighbors=sum(bool(r['shared']) for r in neighborhoods))

def main():
    es=entities();train=read(OLD/'eval_only/train_reference.json');ledger=[]
    for row in read(RUN/'audit_sample.json'):
        roles={}
        for role in ['reference','predicted']:
            qid=row[role].rsplit('/',1)[-1];e=es.get(qid,{})
            roles[role]=dict(qid=qid,label=e.get('labels',{}).get('en',{}).get('value'),
                description=e.get('descriptions',{}).get('en',{}).get('value'),revision=e.get('lastrevid'),
                url=f'https://www.wikidata.org/wiki/{qid}',**compare(row,e,train))
        ref,pred=roles['reference'],roles['predicted']
        corroborated=len(ref['matched_families'])>=2 and ref['grounded_shared_neighbors']>=1
        # An identity disagreement needs positive evidence for the reference AND
        # a meaningful independently observed descriptive difference at predicted.
        different=bool(pred['conflicting_families'] and ref['label'] and pred['label'] and ref['label']!=pred['label'])
        if row['reference_status']=='reference_agreement' and corroborated:decision='corroborated_correct'
        elif row['reference_status']=='heldout_reference_disagreement' and corroborated and different:decision='corroborated_wrong'
        else:decision='uncertain'
        ledger.append(dict(row,external=roles,decision=decision,independent_human_adjudication=False,
            reason='Conservative pre-fixed multi-family plus training-grounded neighbor rule; reference disagreement alone never confirms identity.'))
    write(RUN/'truth_ledger.json',ledger)
    write(RUN/'truth_summary.json',dict(counts=dict(Counter(r['decision'] for r in ledger)),
        external_complete=sum(all(r['external'][s]['revision'] for s in ['reference','predicted']) for r in ledger),
        pilot_gate_met=sum(r['decision']=='corroborated_wrong' for r in ledger)>=10 and sum(r['decision']=='corroborated_correct' for r in ledger)>=10))
    print(Counter(r['decision'] for r in ledger))
    for r in ledger:
        if r['decision']!='uncertain':print(r['left'].split('/')[-1],r['decision'],r['external']['reference']['label'],r['external']['predicted']['label'],r['external']['reference']['matched_families'])

if __name__=='__main__':main()
