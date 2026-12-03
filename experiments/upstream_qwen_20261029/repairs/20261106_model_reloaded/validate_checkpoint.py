import json,pathlib,hashlib,base64,collections,xml.etree.ElementTree as ET,os,time,sys
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); I=P/'index'; R=P/'repairs/20261106_model_reloaded'; EXTRA='doc-f47d4d9064343ec0d19c83b327f3a94f'
def docid(s): return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def load(name): return json.loads((I/name).read_text(encoding='utf-8'))
def record(name,passed,detail=None): checks[name]={'passed':bool(passed),'detail':detail}
checks={}; src=[]
for root,dirs,files in os.walk(P/'data'):
 dirs.sort()
 for n in sorted(files):
  if n.endswith('.txt'): src.append(pathlib.Path(root)/n)
contents=[x.read_text(encoding='utf-8').strip().replace('\x00','') for x in src]; ids=[docid(x) for x in contents]; expected=dict(zip(ids,contents))
docs=load('kv_store_full_docs.json'); status=load('kv_store_doc_status.json'); chunks=load('kv_store_text_chunks.json')
record('source_count_442',len(src)==442,len(src)); record('source_ids_unique',len(expected)==442,len(expected)); record('docs_count_226',len(docs)==226,len(docs)); record('all_docs_known',set(docs)<=set(expected),len(set(docs)-set(expected))); record('doc_ids_match_contents',all(docid(v.get('content',''))==k for k,v in docs.items())); record('full_doc_content_matches_source',all(v.get('content')==expected[k] for k,v in docs.items()))
extra=set(status)-set(docs); record('one_premature_status',extra=={EXTRA},sorted(extra)); record('status_keys_docs_plus_extra',set(status)==set(docs)|{EXTRA},len(status)); record('all_status_processed',all(v.get('status')=='processed' for v in status.values())); record('status_content_hashes',all(docid(v.get('content',''))==k for k,v in status.items())); record('status_matches_full_docs',all(status[k].get('content')==v.get('content') for k,v in docs.items())); record('premature_status_matches_source',EXTRA in expected and status[EXTRA].get('content')==expected.get(EXTRA))
cc=collections.Counter(v.get('full_doc_id') for v in chunks.values()); record('chunk_references_valid',set(cc)<=set(docs),len(set(cc)-set(docs))); record('chunk_counts_match_status',set(cc)==set(docs) and all(status[k].get('chunks_count')==v for k,v in cc.items()),{'chunks':len(chunks),'docs':len(cc)})
for name in ['vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json']:
 v=load(name); vids=[x['__id__'] for x in v['data']]; raw=base64.b64decode(v['matrix']); valid=len(vids)==len(set(vids)) and len(raw)==len(vids)*v['embedding_dim']*4; record(name+'_matrix_shape',valid,{'rows':len(vids),'dim':v['embedding_dim'],'float32_values':len(raw)//4})
 if name=='vdb_chunks.json': record('chunk_vector_ids_match',set(vids)==set(chunks),{'vectors':len(vids),'chunks':len(chunks)})
ns={'g':'http://graphml.graphdrawing.org/xmlns'}; root=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot(); names={x.attrib['id']:x.attrib.get('attr.name') for x in root.findall('g:key',ns)}; g=root.find('g:graph',ns); nodes={}; edges=set(); refs=set()
for x in g.findall('g:node',ns):
 a={names.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in x.findall('g:data',ns)}; nodes[x.attrib['id']]=a; refs.update(y for y in a.get('source_id','').split('<SEP>') if y)
for x in g.findall('g:edge',ns):
 a={names.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in x.findall('g:data',ns)}; edges.add(frozenset((x.attrib['source'],x.attrib['target']))); refs.update(y for y in a.get('source_id','').split('<SEP>') if y)
record('graph_source_refs_valid',refs<=set(chunks),{'refs':len(refs),'unknown':len(refs-set(chunks))}); ent=load('vdb_entities.json'); ename=load('vdb_entities_name.json'); rel=load('vdb_relationships.json'); record('entity_vectors_in_graph',set(x.get('entity_name') for x in ent['data'])<=set(nodes),len(ent['data'])); record('entity_name_vectors_in_graph',set(x.get('entity_name') for x in ename['data'])<=set(nodes),len(ename['data'])); record('relationship_vector_edges_match_undirected_graph',all(frozenset((x.get('src_id'),x.get('tgt_id'))) in edges for x in rel['data']),{'vectors':len(rel['data']),'graph_edges':len(edges),'unmatched':sum(frozenset((x.get('src_id'),x.get('tgt_id'))) not in edges for x in rel['data'])})
rpaths=[]
for root,dirs,files in os.walk(P/'resume_data_pruned_prefix43'):
 dirs.sort()
 for n in sorted(files):
  if n.endswith('.txt'): rpaths.append(pathlib.Path(root)/n)
rids=[docid(x.read_text(encoding='utf-8')) for x in rpaths]; completed=[i for i,k in enumerate(rids) if k in docs]; prefix=len(completed); record('resume_count_280',len(rpaths)==280,len(rpaths)); record('completed_resume_docs_prefix',completed==list(range(prefix)),{'completed':len(completed),'prefix':prefix}); record('extra_status_is_next_row',prefix<len(rids) and rids[prefix]==EXTRA,{'prefix':prefix,'next_id':rids[prefix] if prefix<len(rids) else None}); remain=[x for x,k in zip(rpaths,rids) if k not in docs]; record('remaining_count_216',len(remain)==216,len(remain)); record('resume_covers_all_missing_docs',set(rids)==((set(expected)-set(docs))|(set(docs)&set(rids))),{'missing':len((set(expected)-set(docs))-set(rids))}); record('remaining_has_no_done_ids',not ({docid(x.read_text(encoding='utf-8')) for x in remain}&set(docs)))
failed=[k for k,v in checks.items() if not v['passed']]; result={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'source_files':len(src),'documents':len(docs),'statuses':len(status),'chunks':len(chunks),'resume_source_files':len(rpaths),'processed_resume_prefix':prefix,'remaining_files':len(remain),'premature_status_id':EXTRA,'checks':checks,'failures':failed,'result':'PASS' if not failed else 'FAIL'};(R/'pre_recovery_validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print(json.dumps(result,indent=2)); sys.exit(0 if not failed else 2)