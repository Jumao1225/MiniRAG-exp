"""Explicitly authorized 66 query-only parsing requests; never sends corpus text."""
import argparse, ast, hashlib, json, os, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'research/graph_replay'))
from runtime import functions

def main(retry_id=None):
    from dotenv import dotenv_values
    import networkx as nx
    import json_repair
    cfg = dotenv_values(ROOT/'.env', encoding='utf-8-sig')
    assert cfg['MODEL_BASE_URL'].rstrip('/') == 'https://apihub.agnes-ai.com/v1'
    assert cfg['MODEL_NAME'] == 'agnes-2.5-flash'
    graph = nx.read_graphml(ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml')
    types = list({d['entity_type'].lower() for _,d in graph.nodes(data=True) if 'entity_type' in d})
    env = {}; exec(compile((ROOT/'minirag/prompt.py').read_text(encoding='utf-8'), 'prompt.py', 'exec'), env)
    queries = json.loads((ROOT/'dataset/LiHua-World/qa/query_set.json').read_text(encoding='utf-8'))
    qs = [(qid,q['question']) for qid,q in queries.items() if q['type']=='Multi']
    assert len(qs)==66
    if retry_id is not None:
        assert retry_id in dict(qs)
        qs=[(qid,q) for qid,q in qs if qid==retry_id]
    folder = OUT/'query_parsing_authorized'; folder.mkdir(parents=True, exist_ok=True)
    for i,(qid,question) in enumerate(qs):
        target = folder/f'{qid}.json'
        if target.exists():
            saved=json.loads(target.read_text(encoding='utf-8')); assert saved['question']==question
            if retry_id is None or saved['status']=='returned': continue
            assert saved['status']=='failed'
            backup=target.with_suffix('.failed_connection_attempt.json')
            assert not backup.exists(), 'Only one supervised connection retry is allowed.'
            target.rename(backup)
        prompt=env['PROMPTS']['minirag_query2kwd'].format(query=question, TYPE_POOL=types)
        payload={'model':cfg['MODEL_NAME'],'messages':[{'role':'user','content':prompt}]}
        receipt={'query_id':qid,'question':question,'provider':cfg['MODEL_BASE_URL'], 'model':cfg['MODEL_NAME'],
                 'payload':payload,'type_pool':types,'temperature':'provider default','seed':'not set',
                 'request_started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
        request=urllib.request.Request(cfg['MODEL_BASE_URL'].rstrip('/')+'/chat/completions',
                    data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+cfg['MODEL_API_KEY']})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                raw=response.read().decode('utf-8')
            receipt['raw_response']=raw
            parsed=json.loads(raw); content=parsed['choices'][0]['message']['content']
            data=json_repair.loads(content)
            receipt.update(status='returned', content=content, parsed=data, usage=parsed.get('usage'),
                           entities_from_query=data.get('entities_from_query',[])[:5],
                           answer_type_keywords=data.get('answer_type_keywords',[]))
        except Exception as exc:
            receipt.update(status='failed',error=repr(exc))
        target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
        print(f'parsing {i+1}/66 id={qid} {receipt["status"]}',flush=True)
        if receipt['status']=='failed':
            print('Stopped at first failure; no automatic retries.',flush=True)
            break
        time.sleep(float(cfg.get('LLM_REQUEST_INTERVAL') or 6))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--retry-id');args=parser.parse_args()
    main(args.retry_id)
