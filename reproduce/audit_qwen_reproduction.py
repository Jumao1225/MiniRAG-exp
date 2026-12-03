"""Read-only diagnostics of the completed run; writes only a separate audit folder."""
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.request
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['LLM_PROFILE'] = 'qwen'
os.environ['EMBEDDING_PROFILE'] = 'bge_m3'
from model_config import create_rag, model_settings
from minirag import QueryParam
from minirag.operate import minirag_query

OUT = ROOT / 'logs/qwen_reproduction_audit'


async def main():
    OUT.mkdir(exist_ok=True)
    answers = list(csv.DictReader((ROOT/'logs/qwen3b_fp16_lihua.csv').open(encoding='utf-8-sig')))
    ratings = {v['id']: v for v in map(json.loads, (ROOT/'logs/qwen3b_fp16_lihua.semantic.jsonl').open(encoding='utf-8'))}
    queries = json.loads((ROOT/'dataset/LiHua-World/qa/query_set.json').read_text(encoding='utf-8'))
    groups = defaultdict(Counter)
    abstention_candidates = []
    for i, row in enumerate(answers):
        ident = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        rating = ratings[ident]
        groups[queries[str(i)]['type']][rating['score']] += 1
        if rating['score'] == -1 and re.search(r'no (specific |clear |direct |explicit )?(information|mention|evidence|indication)|cannot (determine|conclude|provide)|not (specified|mentioned)', row['minirag'], re.I):
            abstention_candidates.append({'row':i+1, **row, 'judge_reason':rating['reason']})
    summary = {'groups':{k:dict(v) for k,v in groups.items()},
               'possible_abstentions_scored_wrong': len(abstention_candidates),
               'note':'Regex screening only; no verdicts changed. Replay sample is illustrative, not random and not original input receipts.'}
    (OUT/'offline_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    (OUT/'possible_abstentions.json').write_text(json.dumps(abstention_candidates, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)
    rag = create_rag(str(ROOT/'LiHua-World-qwen3b-fp16'))
    settings = model_settings()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(prompt):
        payload = {'model':settings['MODEL_NAME'], 'messages':[{'role':'user','content':prompt}], 'temperature':0,'max_tokens':512}
        req = urllib.request.Request(settings['MODEL_BASE_URL']+'/chat/completions', data=json.dumps(payload).encode(), headers={'Authorization':'Bearer '+settings['MODEL_API_KEY'], 'Content-Type':'application/json'})
        with opener.open(req,timeout=60) as response:
            result=json.load(response)
        return result['choices'][0]['message']['content']
    async def parser(prompt, **kwargs):
        return await asyncio.to_thread(request,prompt)
    # Do not call rag.aquery: its completion callback persists stores. Call retrieval directly.
    config={'llm_model_func':parser}
    replay=[]
    for i in (0,10,100,200,500,600):
        row=answers[i]
        context=await minirag_query(row['Question'],rag.chunk_entity_relation_graph,rag.entities_vdb,rag.entity_name_vdb,rag.relationships_vdb,rag.chunks_vdb,rag.text_chunks,rag.embedding_func,QueryParam(mode='mini',only_need_context=True),config)
        source_section=(context or '').split('-----Sources-----')[-1]
        evidence=re.findall(r'\d{8}_\d{2}:\d{2}',queries[str(i)].get('evidence',''))
        item={'row':i+1,'question':row['Question'],'gold':row['Gold Answer'], 'evidence':evidence,
              'gold_timestamp_present':{e:e in source_section for e in evidence},
              'context_characters':len(context or ''), 'context':context,
              'provenance':'Fresh query-parser/retrieval replay with temperature=0 and max_tokens=512. Not the original generation context.'}
        replay.append(item)
        (OUT/'retrieval_replay.json').write_text(json.dumps(replay, ensure_ascii=False, indent=2),encoding='utf-8')
        print('Replay',i+1, 'context chars',item['context_characters'],'gold timestamps',item['gold_timestamp_present'],flush=True)


if __name__=='__main__':
    asyncio.run(main())
