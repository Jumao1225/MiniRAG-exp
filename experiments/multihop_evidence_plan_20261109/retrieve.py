"""Gold-free offline retrieval, source-coordinate chunks, and resumable local inference."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/v1'
EMBED = Path('D:/Assey/models/bge-m3')
RERANK = Path.home()/'.cache/huggingface/hub/models--cross-encoder--ms-marco-TinyBERT-L-2-v2/snapshots/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc'
CONFIG = dict(chunk_body_tokens=384, overlap_tokens=64, chunk_tokenizer='BGE-M3 fast tokenizer',
              embedding='normalized CLS; full text; no instruction; float32 CPU',
              top_k=100, rrf_k=60, bm25_k1=1.5, bm25_b=0.75,
              bm25_tokenization='lowercase ASCII alphanumeric runs',
              evidence_budget=6000, budget_tokenizer='o200k_base',
              cpu_threads=4, embed_batch=8, ce_batch=32,
              ce_max_tokens=512, ce_truncation='only_second',
              input_scope='raw corpus and dev_queries(qid,question) only; no answers or evidence')

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def write(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(tmp,path)

def freeze(path,value):
    if Path(path).exists():
        assert read(path)==value, f'Frozen artifact changed: {path}'
    else: write(path,value)

def status(stage,**kw):
    v=dict(stage=stage,pid=os.getpid(),utc=datetime.now(timezone.utc).isoformat(),**kw)
    write(RUN/'retrieval_status.json',v)
    print(json.dumps(v),flush=True)

def model_manifest(path):
    return {p.name:sha(p) for p in sorted(path.iterdir()) if p.is_file() and
            (p.suffix in ('.json','.safetensors','.bin') or p.name=='sentencepiece.bpe.model')}

def render(chunk):
    return f"[Source {chunk['id']}]\n"+chunk['text']

def pack(order,chunks,encoder,budget):
    selected=[]; texts=[]; trials=[]
    for idx in order:
        candidate='\n\n'.join(texts+[render(chunks[idx])])
        tokens=len(encoder.encode(candidate,disallowed_special=()))
        accepted=tokens<=budget
        trials.append(dict(id=chunks[idx]['id'],tokens_if_added=tokens,accepted=accepted))
        if accepted:
            selected.append(idx); texts.append(render(chunks[idx]))
    context='\n\n'.join(texts)
    return selected,context,trials

def prepare():
    from transformers import AutoTokenizer
    import tiktoken
    corpus=read(ROOT/'dataset/MultiHop-RAG/raw/corpus.json')
    docmap={r['url']:r['id'] for r in read(ROOT/'dataset/MultiHop-RAG/document_manifest.json')}
    tok=AutoTokenizer.from_pretrained(str(EMBED),local_files_only=True,trust_remote_code=False)
    enc=tiktoken.get_encoding('o200k_base')
    chunks=[]
    for doc in corpus:
        body=doc['body']; did=docmap[doc['url']]
        offsets=tok(body,add_special_tokens=False,return_offsets_mapping=True)['offset_mapping']
        assert offsets and all(b>=a for a,b in offsets)
        for pos in range(0,len(offsets),320):
            last=min(pos+384,len(offsets)); start=offsets[pos][0]; end=offsets[last-1][1]
            text=(f"Title: {doc['title']}\nSource: {doc['source']}\nPublished: {doc['published_at']}\n"
                  f"URL: {doc['url']}\nBody:\n"+body[start:end])
            cid=f'{did}_{pos:06d}_{last:06d}'
            chunks.append(dict(id=cid,doc_id=did,start=start,end=end,body=body[start:end],text=text,
                               body_tokens=last-pos,tokens=len(enc.encode(text,disallowed_special=()))))
            if last==len(offsets): break
    freeze(RUN/'chunks.json',chunks)
    manifest=dict(config=CONFIG,source_hashes={str(p.relative_to(ROOT)):sha(p) for p in [
        ROOT/'dataset/MultiHop-RAG/raw/corpus.json',ROOT/'dataset/MultiHop-RAG/document_manifest.json']},
        chunks_sha256=sha(RUN/'chunks.json'),code_sha256=sha(__file__),
        embedding_path=str(EMBED),reranker_path=str(RERANK),
        embedding_files=model_manifest(EMBED),reranker_files=model_manifest(RERANK),
        docs=len(corpus),chunks=len(chunks))
    freeze(RUN/'retrieval_manifest.json',manifest)
    status('prepared',documents=len(corpus),chunks=len(chunks))

def verify():
    m=read(RUN/'retrieval_manifest.json')
    assert m['config']==CONFIG and sha(RUN/'chunks.json')==m['chunks_sha256']
    assert sha(__file__)==m['code_sha256'], 'Code changed after preparation'
    for p,h in m['source_hashes'].items(): assert sha(ROOT/p)==h

def load_embed():
    import torch
    from transformers import AutoModel,AutoTokenizer
    torch.set_num_threads(CONFIG['cpu_threads'])
    tok=AutoTokenizer.from_pretrained(str(EMBED),local_files_only=True,trust_remote_code=False)
    model=AutoModel.from_pretrained(str(EMBED),local_files_only=True,trust_remote_code=False).cpu().eval()
    return tok,model

def encode(texts,tok,model):
    import torch
    batch=tok(texts,padding=True,truncation=False,return_tensors='pt')
    assert batch['input_ids'].shape[1]<=8192
    with torch.inference_mode():
        v=torch.nn.functional.normalize(model(**batch).last_hidden_state[:,0],p=2,dim=1)
    return v.numpy().astype('float32')

def embed():
    import numpy as np
    verify(); chunks=read(RUN/'chunks.json')
    tok,model=load_embed(); start=time.monotonic()
    batch_size=CONFIG['embed_batch']; directory=RUN/'embedding_batches'; directory.mkdir(exist_ok=True)
    arrays=[]
    for offset in range(0,len(chunks),batch_size):
        rows=chunks[offset:offset+batch_size]; p=directory/f'{offset:06d}.npz'
        ids=[r['id'] for r in rows]
        if p.exists():
            with np.load(p,allow_pickle=False) as z:
                assert z['ids'].tolist()==ids; v=z['vectors']
        else:
            v=encode([r['text'] for r in rows],tok,model)
            with p.with_suffix('.tmp').open('wb') as f: np.savez(f,ids=np.array(ids),vectors=v)
            os.replace(p.with_suffix('.tmp'),p)
        assert v.shape==(len(rows),1024) and np.isfinite(v).all()
        arrays.append(v)
        status('embedding',completed=min(offset+batch_size,len(chunks)),total=len(chunks),
               elapsed_seconds=round(time.monotonic()-start,1))
    with (RUN/'chunk_vectors.npy.tmp').open('wb') as f: np.save(f,np.vstack(arrays))
    os.replace(RUN/'chunk_vectors.npy.tmp',RUN/'chunk_vectors.npy')
    freeze(RUN/'embedding_seal.json',dict(chunks_sha256=sha(RUN/'chunks.json'),
           vectors_sha256=sha(RUN/'chunk_vectors.npy'),shape=[len(chunks),1024]))
    status('embedding_complete',chunks=len(chunks))

def words(text): return re.findall(r'[a-z0-9]+',text.lower())

class BM25:
    def __init__(self,texts):
        import numpy as np
        self.lengths=np.array([len(words(t)) for t in texts],dtype=float)
        self.avg=float(self.lengths.mean()); self.n=len(texts); self.postings=defaultdict(list)
        for i,text in enumerate(texts):
            for term,tf in Counter(words(text)).items(): self.postings[term].append((i,tf))
    def score(self,query):
        import numpy as np
        out=np.zeros(self.n,dtype=float)
        for term in set(words(query)):
            posts=self.postings.get(term,[])
            if not posts: continue
            ids=np.array([p[0] for p in posts]); tf=np.array([p[1] for p in posts])
            df=len(posts); idf=np.log1p((self.n-df+0.5)/(df+0.5))
            denom=tf+1.5*(1-0.75+0.75*self.lengths[ids]/self.avg)
            out[ids]+=idf*tf*2.5/denom
        return out

def ranked(scores,k=100):
    import numpy as np
    return np.argsort(-np.asarray(scores),kind='stable')[:k].tolist()

def retrieve():
    import numpy as np
    import torch
    import tiktoken
    from transformers import AutoTokenizer,AutoModelForSequenceClassification
    verify(); chunks=read(RUN/'chunks.json'); queries=read(RUN/'data/dev_queries.json')
    assert all(set(q)=={'qid','question'} for q in queries), 'Selector inputs must be gold-free'
    freeze(RUN/'query_input_seal.json',dict(dev_queries_sha256=sha(RUN/'data/dev_queries.json')))
    seal=read(RUN/'embedding_seal.json'); assert sha(RUN/'chunk_vectors.npy')==seal['vectors_sha256']
    vecs=np.load(RUN/'chunk_vectors.npy',allow_pickle=False)
    qpath=RUN/'query_vectors.npy'
    if not qpath.exists():
        tok,model=load_embed(); qvectors=[]
        for offset in range(0,len(queries),8):
            qvectors.append(encode([q['question'] for q in queries[offset:offset+8]],tok,model))
            status('query_embedding',completed=min(offset+8,len(queries)),total=len(queries))
        with qpath.with_suffix('.tmp').open('wb') as f: np.save(f,np.vstack(qvectors))
        os.replace(qpath.with_suffix('.tmp'),qpath)
        del model
    qvectors=np.load(qpath,allow_pickle=False)
    assert qvectors.shape==(len(queries),1024)
    torch.set_num_threads(CONFIG['cpu_threads'])
    tok=AutoTokenizer.from_pretrained(str(RERANK),local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(str(RERANK),local_files_only=True,trust_remote_code=False).cpu().eval()
    enc=tiktoken.get_encoding('o200k_base'); bm=BM25([c['text'] for c in chunks])
    for qi,q in enumerate(queries):
        path=RUN/'traces'/f"{q['qid']}.json"
        if path.exists():
            old=read(path); assert old['qid']==q['qid'] and old['question']==q['question']
            continue
        bscore=bm.score(q['question']); dscore=vecs@qvectors[qi]
        border=ranked(bscore); dorder=ranked(dscore)
        union=sorted(set(border)|set(dorder)); rrf=defaultdict(float)
        for order in [border,dorder]:
            for r,idx in enumerate(order,1): rrf[idx]+=1/(60+r)
        order=sorted(union,key=lambda i:(-rrf[i],i))[:100]
        ce={}; ce_visible={}; truncated=[]
        for offset in range(0,len(order),32):
            ids=order[offset:offset+32]; texts=[chunks[i]['text'] for i in ids]
            untruncated=tok([q['question']]*len(ids),texts,truncation=False)['input_ids']
            truncated.extend(chunks[i]['id'] for i,seq in zip(ids,untruncated) if len(seq)>512)
            batch=tok([q['question']]*len(ids),texts,padding=True,truncation='only_second',max_length=512,
                      return_tensors='pt',return_offsets_mapping=True)
            for j,idx in enumerate(ids):
                spans=[tuple(x) for x,seq in zip(batch['offset_mapping'][j].tolist(),batch.sequence_ids(j)) if seq==1]
                ce_visible[chunks[idx]['id']]=max((b for a,b in spans),default=0)
            batch.pop('offset_mapping')
            with torch.inference_mode(): scores=model(**batch).logits.squeeze(-1).tolist()
            ce.update(zip(ids,map(float,scores)))
        reordered=sorted(order,key=lambda i:(-ce[i],i))
        selected,context,trials=pack(reordered,chunks,enc,6000)
        ids=lambda seq:[chunks[i]['id'] for i in seq]
        stages=dict(bm25_top100=ids(border),dense_top100=ids(dorder),union=ids(union),
                    rrf_top100=ids(order),reranked100=ids(reordered),selected=ids(selected),serialized=ids(selected))
        value=dict(qid=q['qid'],question=q['question'],stages=stages,
            scores={chunks[i]['id']:dict(bm25=float(bscore[i]),dense=float(dscore[i]),rrf=rrf[i],
                    rerank=ce.get(i)) for i in union},
            ce_truncated_ids=truncated,ce_visible_text_end=ce_visible,packing_trials=trials,
            context=context,context_tokens=len(enc.encode(context,disallowed_special=())),
            context_sha256=hashlib.sha256(context.encode()).hexdigest(),budget=6000)
        write(path,value)
        status('retrieval',completed=qi+1,total=len(queries),qid=q['qid'],selected=len(selected))
    freeze(RUN/'retrieval_seal.json',dict(manifest_sha256=sha(RUN/'retrieval_manifest.json'),
        queries_sha256=sha(RUN/'data/dev_queries.json'),query_vectors_sha256=sha(qpath),
        trace_hashes={q['qid']:sha(RUN/'traces'/f"{q['qid']}.json") for q in queries}))
    status('retrieval_complete',queries=len(queries))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('stage',choices=['prepare','embed','retrieve'])
    args=parser.parse_args()
    try: globals()[args.stage]()
    except Exception as exc:
        status('failed',operation=args.stage,error=repr(exc)); raise
