from pathlib import Path
from collections import Counter
import base64,hashlib,json,os,subprocess,time,xml.etree.ElementTree as ET
import psutil,httpx
from dotenv import dotenv_values
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029');R=P/'repairs/20261120_context_floor_failure';I=P/'index';EXPECTED='e204d239421f45004852953679927fdf6733f236'
def ensure(x,m):
 if not x:raise RuntimeError(m)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def did(s):return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def atomic(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8');os.replace(t,p)
# Upstream provenance remains pristine.
repo=P/'repo';commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip();ensure(commit==EXPECTED,'Unexpected upstream commit')
tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines();source=json.loads((P/'source_sha256.json').read_text(encoding='utf-8'));ensure({p:sha(repo/p) for p in tracked if (repo/p).is_file()}==source,'Upstream source hashes changed')
expected={}
for f in sorted((P/'data').rglob('*.txt')):
 t=f.read_text(encoding='utf-8').strip().replace('\x00','');expected[did(t)]=(f.relative_to(P/'data').as_posix(),t)
ensure(len(expected)==442,'Expected corpus count mismatch')
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8'));st=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8'));chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
ensure(len(docs)==372 and all(k in expected and did(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),'Persisted docs invalid')
ensure(all(k in expected and v.get('content')==expected[k][1] and v.get('status')=='processed' for k,v in st.items()),'Status records invalid')
extras=set(st)-set(docs);ensure(len(extras)==1,'Unexpected status-only record')
ensure(st[next(iter(extras))].get('content')==expected[next(iter(extras))][1],'Status-only record content mismatch')
cc=Counter(v.get('full_doc_id') for v in chunks.values());ensure(set(cc)==set(docs) and all(st[k].get('chunks_count')==n for k,n in cc.items()),'Chunk checkpoint mismatch')
ensure(not any(v.get('full_doc_id') in extras for v in chunks.values()),'Status-only doc has chunk output')
# All MiniLM vector artifacts retain their dimensions and chunk identities.
for n in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
 v=json.loads((I/n).read_text(encoding='utf-8'));ids=[x['__id__'] for x in v['data']];mat=base64.b64decode(v['matrix']);ok=len(ids)==len(set(ids)) and v['embedding_dim']==384 and len(mat)==len(ids)*384*4
 if n=='vdb_chunks.json':ok=ok and set(ids)==set(chunks)
 ensure(ok,'Vector artifact failed: '+n)
# The graph's one unresolved source id is the pending, status-only document.
ns={'g':'http://graphml.graphdrawing.org/xmlns'};groot=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot();names={x.attrib['id']:x.attrib.get('attr.name') for x in groot.findall('g:key',ns)};g=groot.find('g:graph',ns);refs=set()
for e in list(g.findall('g:node',ns))+list(g.findall('g:edge',ns)):
 for x in e.findall('g:data',ns):
  if names.get(x.attrib.get('key'),x.attrib.get('key'))=='source_id':refs.update(y for y in (x.text or '').split('<SEP>') if y)
miss=refs-set(chunks);unresolved={'doc-'+x[len('chunk-'):] for x in miss if x.startswith('chunk-')};ensure(unresolved==extras and all(x.startswith('chunk-') for x in miss),'Graph unresolved references outside pending doc')

import shutil
missing=set(expected)-set(docs)
ensure(len(missing)==70,'Missing count')
# Retain original prior resume order, excluding only persisted documents.
rm=json.loads((P/'repairs/20261117_terminated_retry/resume_data_manifest_terminated.json').read_text(encoding='utf-8'))
rows=[x for x in rm['files'] if x['doc_id'] in missing]
ensure(len(rows)==70 and {x['doc_id'] for x in rows}==missing,'Resume coverage')
rd=P/'resume_data_20261120'
for row in rows:
 src=P/'resume_data_terminated'/row['path'];dst=rd/row['path'];ensure(sha(src)==row['sha256'],'Input changed');dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
ensure({did(x.read_text(encoding='utf-8')) for x in rd.rglob('*.txt')}==missing,'Resume copied coverage')
atomic(R/'removed_status_only.json',{k:st[k] for k in extras})
atomic(I/'kv_store_doc_status.json',{k:v for k,v in st.items() if k not in extras})
resume=json.loads((P/'resume.json').read_text(encoding='utf-8'));resume.update(data_path=str(rd),remaining_documents=70,checkpoint_validation=str(R/'validation.json'),cause='Context floor failure; validated 372 saved docs, exact remaining 70 in preserved order; serial transport repair')
atomic(P/'resume.json',resume)
receipt={'checks':'PASS','persisted_documents':len(docs),'pending_documents':70,'chunks':len(chunks),'source_commit':commit,'source_changed':False,'removed_status_only':sorted(extras),'graph_pending_references':sorted(miss),'resume_files':rows}
atomic(R/'validation.json',receipt)
print(json.dumps({k:v for k,v in receipt.items() if k!='resume_files'},indent=2))
