"""Real DBpedia attribute KG + Wikidata relation KG: partial-source diagnostic.

Original rows are retained. The inverse-attribute edge is a view, not a new fact.
QA and injected merges are constructed; benchmark identity is evaluative truth.
No claim of natural errors, or verification of all real-world claims.
"""
from collections import defaultdict
import random
import hashlib
from run_validation import BASE, RUN, read, write, sha


def main():
    data=BASE/'data/openea'
    attrs=[line.split('\t',2) for line in (data/'attr_triples_1').read_text().splitlines()]
    rels=[line.split('\t') for line in (data/'rel_triples_2').read_text().splitlines()]
    links=[]
    for split in ['train_links','valid_links','test_links']:
        links.extend(line.split('\t') for line in (data/'721_5fold/1'/split).read_text().splitlines())
    assert len(links)==15000 and len({x[0] for x in links})==15000 and len({x[1] for x in links})==15000
    mapping=dict(links)
    directors=defaultdict(set)
    relation='http://www.wikidata.org/entity/P57'
    for s,p,o in rels:
        if p==relation:directors[s].add(o)
    imdb=defaultdict(set)
    for s,p,o in attrs:
        if p=='http://dbpedia.org/ontology/imdbId':imdb[s].add(o)
    eligible=[(s,next(iter(values)),mapping[s],next(iter(directors[mapping[s]])))
        for s,values in imdb.items() if s in mapping and len(values)==1 and len(directors[mapping[s]])==1]
    random.Random(61018).shuffle(eligible)
    chosen=[];used_wd=set();used_directors=set()
    for row in eligible:
        if row[2] in used_wd or row[3] in used_directors:continue
        chosen.append(row);used_wd.add(row[2]);used_directors.add(row[3])
        if len(chosen)==48:break
    assert len(chosen)==48
    donors=chosen[24:]
    chosen=chosen[:24]
    nodes={};facts=[];base=[];questions=[];gold={}
    def node(e,label,kind,keys=None):
        nodes[e]=dict(label=label,aliases=[label],kind=kind,keys=keys or {})
    for i,(dbp,value,wd,director) in enumerate(chosen):
        qid=f'R{i:02d}'
        anchor='literal:'+hashlib.sha256(value.encode()).hexdigest()[:16]
        node(anchor,'IMDb identifier '+value,'IMDB')
        node(dbp,dbp.rsplit('/',1)[-1],'FILM',{'imdb_id':[value]})
        node(wd,wd.rsplit('/',1)[-1],'FILM')
        node(director,director.rsplit('/',1)[-1],'DIRECTOR')
        a='f'+hashlib.sha256(('dbp'+dbp+value).encode()).hexdigest()[:16]
        b='f'+hashlib.sha256(('wd'+wd+director).encode()).hexdigest()[:16]
        facts.append(dict(id=a,s=anchor,p='inverse_imdbId',o=dbp,source='DBpedia',
                          original_triple=[dbp,'http://dbpedia.org/ontology/imdbId',value],inverse_view=True))
        facts.append(dict(id=b,s=wd,p='P57_director',o=director,source='Wikidata',
                          original_triple=[wd,relation,director]))
        base.append([dbp,wd])
        questions.append(dict(id=qid,anchor=anchor,question=f'For the entity identified by DBpedia IMDb identifier {value}, what is its Wikidata P57 director?',
                              relations=['inverse_imdbId','P57_director'],target_types=['DIRECTOR']))
        gold[qid]=dict(answer=director,proofs=[[a,b]],identity_group={dbp:wd,wd:wd})
    for i,q in enumerate(questions):
        dbp,_,wd,_=chosen[i]
        _,_,wrong,wrong_director=donors[i]
        node(wrong,wrong.rsplit('/',1)[-1],'FILM')
        node(wrong_director,wrong_director.rsplit('/',1)[-1],'DIRECTOR')
        fid='f'+hashlib.sha256(('wd'+wrong+wrong_director).encode()).hexdigest()[:16]
        facts.append(dict(id=fid,s=wrong,p='P57_director',o=wrong_director,source='Wikidata',
                          original_triple=[wrong,relation,wrong_director]))
        q['proposed_extra']=[dbp,wrong]
        # Matched disconnected relation subgraph for non-bridge noise control.
        offa='controlA:'+str(i);offb='controlB:'+str(i)
        node(offa,'Remote record '+str(i),'CONTROL');node(offb,'Remote record '+str(i),'CONTROL')
        facts.extend([dict(id=f'c{i}a',s=offa,p='control_self',o=offa,source='synthetic_control'),
                      dict(id=f'c{i}b',s=offb,p='control_self',o=offb,source='synthetic_control')])
        q['nonbridge']=[offa,offb]
        for a,b in base:gold[q['id']]['identity_group'].update({a:b,b:b})
    corpus=dict(track='real_partial_DBpedia_attributes_Wikidata_relations',nodes=nodes,facts=facts,base_links=base,questions=questions)
    write(RUN/'real/input.json',corpus)
    write(RUN/'eval_only/real_gold.json',gold)
    protected=[data/'attr_triples_1',data/'rel_triples_2']+[data/'721_5fold/1'/x for x in ['train_links','valid_links','test_links']]
    write(RUN/'real/data_audit.json',dict(source='OpenEA v2.0 D_W_15K_V1',
        download='https://ndownloader.figshare.com/files/34234391',
        attribute_rows=len(attrs),relation_rows=len(rels),identity_pairs=len(links),eligible_films=len(eligible),
        chosen_questions=len(chosen),real_original_facts=72,synthetic_control_facts=48,
        available='DBpedia attribute file, Wikidata relation file, official identity split; other source files unavailable after network failures',
        files_sha256={str(p.relative_to(BASE)):sha(p) for p in protected},
        limitations=['Generated inverse-attribute + relation queries, not original benchmark QA.',
                    'Injected links are synthetic interventions on real source excerpts.',
                    'Facts checked for exact snapshot membership; no external current truth audit.',
                    'Wikidata attributes and names unavailable; key baseline has no comparable fields.',
                    'Selection stratifies by IMDb identifier and unique P57 director, not representative full KG sampling.']))
    print('Eligible',len(eligible),'selected',len(chosen))


if __name__=='__main__':main()
