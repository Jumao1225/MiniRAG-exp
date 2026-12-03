"""Real OpenEA predictions -> sealed retrieval -> separate reference evaluation.

No synthetic wrong links. A standard character TF-IDF/cosine NN fallback is
explicitly named, not presented as a reproduction of a published neural EA model.
"""
import argparse
from collections import defaultdict,Counter
import hashlib,json,re,sys,time,math
from pathlib import Path

BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[2]
DATA=BASE/'data/openea';RUN=BASE/'runs/v1'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def lines(name):
    return [x.split('\t',2) for x in (DATA/name).read_text(encoding='utf-8').splitlines() if x]
def literal(v):
    if v.startswith('"'):
        m=re.match(r'^"(.*)"(?:\^\^.*|@[\w-]+)?$',v,re.S)
        if m:return m.group(1)
    return v
def norm(v):return re.sub(r'\s+',' ',literal(v).casefold()).strip()
def load():
    attrs=[];rels=[]
    for side in [1,2]:
        a=defaultdict(lambda:defaultdict(list));rr=defaultdict(list)
        for s,p,v in lines(f'attr_triples_{side}'):a[s][p].append(literal(v))
        for s,p,o in lines(f'rel_triples_{side}'):rr[s].append([p,o])
        attrs.append(dict(a));rels.append(dict(rr))
    return attrs,rels

def prepare():
    protected=['minirag/operate.py','minirag/utils.py','minirag/kg/networkx_impl.py',
               'experiments/research_direction/STRUCTURAL_CONTAMINATION_VALIDATION.md']
    old=ROOT/'experiments/research_direction/false_bridge/data/openea'
    overlap={n:sha(old/n)==sha(DATA/n) for n in ['attr_triples_1','rel_triples_2']}
    for n in ['train_links','valid_links','test_links']:
        overlap[n]=set(map(tuple,lines(n)))==set(tuple(x.split('\t')) for x in (old/'721_5fold/1'/n).read_text().splitlines())
    assert all(overlap.values())
    write(RUN/'protocol.json',dict(date='2026-10-19',seed=61019,split='OpenEA 721 fold1: train3000/valid1500/test10500',
        primary='official PARIS if executable; char_wb TFIDF ngram3-5 cosine nearest-neighbor fallback and independent sensitivity baseline',
        candidate_scope='all source2 entities in triples, no test counterpart restriction',
        query_rule='all held-out source1 entities with exactly one IMDb value, aligned target exactly one P57 director in source snapshot',
        retrieval_budget=2,context_paths=1,context_facts=2,confidence_precision_target=.95,
        arbitrary_injected_links=0,source_sha256={p.name:sha(p) for p in DATA.iterdir() if p.is_file()},
        overlap_with_official_fragment=overlap,protected_sha256={p:sha(ROOT/p) for p in protected}))
    for split in ['train','valid','test']:
        links=lines(split+'_links')
        write(RUN/'public'/f'{split}_left.json',[x[0] for x in links])
        write(RUN/'eval_only'/f'{split}_reference.json',dict(links))
    # Syntax conversion only. Preserve literal lexical contents, do not add links.
    for side in [1,2]:
        dest=BASE/'data/paris'/f'kb{side}.nt';dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('w',encoding='utf-8',newline='\n') as out:
            for s,p,o in lines(f'rel_triples_{side}'):
                out.write(f'<{s}> <{p}> <{o}> .\n')
            for s,p,v in lines(f'attr_triples_{side}'):
                out.write(f'<{s}> <{p}> {json.dumps(literal(v),ensure_ascii=False)} .\n')
    print('Prepared; overlap matches official fragments and all splits.',flush=True)

def predict():
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    start=time.perf_counter();attrs,rels=load()
    entities=[];texts=[]
    for side in [0,1]:
        ids=set(attrs[side])|set(rels[side])|{o for rr in rels[side].values() for _,o in rr}
        ids=sorted(ids);entities.append(ids)
        texts.extend(' ; '.join(sorted({norm(v) for vs in attrs[side].get(e,{}).values() for v in vs})) for e in ids)
    vec=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),max_features=100000,min_df=2,sublinear_tf=True,dtype=np.float32)
    x=vec.fit_transform(texts);n=len(entities[0]);right=x[n:];leftpos={e:i for i,e in enumerate(entities[0])}
    result={}
    for split in ['valid','test']:
        ids=read(RUN/'public'/f'{split}_left.json');rows=[]
        for offset in range(0,len(ids),128):
            block=ids[offset:offset+128];s=(x[[leftpos[e] for e in block]]@right.T).toarray()
            for e,scores in zip(block,s):
                ix=np.argpartition(-scores,4)[:5];ix=sorted(ix,key=lambda i:(-float(scores[i]),entities[1][i]))
                top=[dict(right=entities[1][i],score=float(scores[i])) for i in ix]
                rows.append(dict(left=e,right=top[0]['right'],score=top[0]['score'],margin=top[0]['score']-top[1]['score'],top5=top))
            if offset%2048==0:print('TFIDF',split,offset,flush=True)
        write(RUN/'tfidf'/f'{split}_predictions.json',rows)
        write(RUN/'tfidf'/f'{split}_seal.json',dict(prediction_sha256=sha(RUN/'tfidf'/f'{split}_predictions.json'),test_gold_read=False))
    write(RUN/'tfidf/runtime.json',dict(seconds=time.perf_counter()-start,entity_counts=list(map(len,entities)),
        features=len(vec.vocabulary_),training_labels_used=0,test_gold_read=False,
        algorithm='scikit-learn character TF-IDF cosine NN; not PARIS/OpenEA trained model reproduction'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','predict'])
    globals()[p.parse_args().stage]()
