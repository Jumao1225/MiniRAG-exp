"""Six source-reviewed diagnostic pairs; planning is local, sending is explicit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

import experiment as e

PLAN='reviewed_pilot'
SPECS=[
    ('19','improved','两款游戏咨询的先后，12月在10月之后，原Gold为No。',[
        ('20261228_14:00','What do you think about The Last of Us?'),
        ('20261001_20:00','What do you think about Sekiro: Shadows Die Twice?')]),
    ('4','improved','一个可验证充分组合为8月预防酸痛咨询+12月本周手臂酸痛；不要求全部四份Gold均必要。',[
        ('20260811_11:00','What can I do to prevent muscle soreness after a tough workout?'),
        ('20261211_11:00',"I'm feeling some soreness in my arm muscles after the workout this week.")]),
    ('16','degraded','营养/补水提醒与比赛补水建议，两条独立有日期记录。',[
        ('20260804_14:00','proper nutrition and staying hydrated'),
        ('20261001_18:00','always drink water before and during the match')]),
    ('46','degraded','首次冰箱请求与尺寸询问；标注两日期相隔超过3天。first仍需留意是否有更早替代记录。',[
        ('20261110_11:00','get a small fridge for the basement'),
        ('20261116_16:00','what size fridge are you thinking of getting?')]),
    ('5','stable_complete','补剂意见咨询与日摄入量咨询，作为两侧原文均保留的稳定对照。',[
        ('20260214_16:00',"What's your opinion on the best type of protein supplement"),
        ('20261120_20:00','How much should I be consuming daily')]),
    ('0','stable_incomplete','维护通知与天气施工延期，作为标注见证组合不完整的稳定对照。',[
        ('20260121_10:00','there will be some maintenance work in the building soon'),
        ('20260701_10:00','As a result, our construction has to be postponed')]),
]


def norm(value):return re.sub(r'\s+',' ',value).casefold()


def tokenizer_cache():
    # Never silently fetch a tokenizer from a planning command.
    url='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
    folder=e.BASE/'cache/tiktoken';path=folder/hashlib.sha1(url.encode()).hexdigest()
    if not path.exists() or e.digest(path)!='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d':
        raise ValueError('Verified public tokenizer cache is missing. See reviewed-pilot README; no network request was attempted.')
    os.environ['TIKTOKEN_CACHE_DIR']=str(folder)


def prepare(args):
    tokenizer_cache()
    run=e.run_dir(args.run)
    with e.lock(run):
        m=e.get_manifest(run,e.input_hashes())
        if e.read(run/'summary.json')['paired_queries']!=66:
            raise ValueError('Expected all 66 factorial pairs before selecting this follow-up.')
        gold=e.read(e.ROOT/'dataset/LiHua-World/qa/query_set.json')
        support=e.read(e.AUDIT/'support_mapping.json')
        chunks=e.read(e.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
        results={(r['query_id'],r['arm']):r for r in e.read(run/'retrieval_results.json')}
        _,base,model=e.provider_config()
        jobs=[];reviews=[]
        for qid,stratum,reason,witnesses in SPECS:
            item={'query_id':qid,'question':gold[qid]['question'],'gold_answer':gold[qid]['answer'],
                'stratum':stratum,'selection_reason':reason,'review_status':'single-agent source review; human adjudication pending',
                'witnesses':[],'arms':{}}
            for timestamp,needle in witnesses:
                unit=next(u for u in support[qid]['evidence_units'] if u['timestamp']==timestamp)
                texts={p:(e.ROOT/p).read_text(encoding='utf-8-sig') for p in unit['raw_paths']}
                lines=[{'path':p,'line':i,'text':line} for p,text in texts.items() for i,line in enumerate(text.splitlines(),1) if norm(needle) in norm(line)]
                if not lines:raise ValueError(f'Source witness missing: {qid}/{timestamp}')
                item['witnesses'].append({'timestamp':timestamp,'needle':needle,'doc_ids':unit['doc_ids'],
                    'chunk_ids':unit['chunk_ids'],'source_lines':lines,'raw_texts':texts,
                    'source_sha256':{p:e.digest(e.ROOT/p) for p in texts}})
            for arm in ['A','D']:
                path=run/'traces'/arm/f'{qid}.json.gz';trace=e.read_trace(path)
                if trace['manifest_hash']!=e.value_hash(m):raise ValueError('Stale trace')
                payload=e.answer_payload(trace['question'],trace['final_context'],model,0,4096)
                jobs.append({'query_id':qid,'arm':arm,'trace_sha256':e.digest(path),
                    'payload':payload,'payload_sha256':e.value_hash(payload),
                    'prompt_tokens_o200k_proxy':sum(e.tokens(msg['content']) for msg in payload['messages']),
                    'local_fallback':None})
                selected=trace['selected_chunk_ids'];observations=[]
                for w in item['witnesses']:
                    related=[cid for cid in selected if chunks[cid]['full_doc_id'] in w['doc_ids']]
                    occurrences=[cid for cid in related if norm(w['needle']) in norm(chunks[cid]['content'])]
                    visible_date=any('Time: '+w['timestamp'] in chunks[cid]['content'] for cid in related)
                    observations.append({'timestamp':w['timestamp'],'matching_chunk_ids':occurrences,
                        'selected_chunks_from_marked_document':related,'header_date_visible':visible_date,
                        'marked_sentence_visible':bool(occurrences)})
                item['arms'][arm]={'gold_document_recall':results[qid,arm]['recall'],
                    'observations':observations,'all_marked_witnesses_and_dates_visible':all(o['marked_sentence_visible'] and o['header_date_visible'] for o in observations),
                    'full_context':trace['final_context'],'selected_chunk_ids':selected}
            reviews.append(item)
        plan={'manifest_hash':e.value_hash(m),'scope':PLAN,'query_ids':[s[0] for s in SPECS],
            'provider':base,'model':model,'temperature':0,'max_output_tokens':4096,
            'query_pairs':6,'planned_api_calls':12,
            'prompt_tokens_o200k_proxy_sum':sum(j['prompt_tokens_o200k_proxy'] for j in jobs),
            'output_token_upper_bound':12*4096,'monetary_cost':None,'jobs':jobs,
            'selection_note':'Post-hoc diagnostic: two improved, two degraded, one stable-complete and one stable-incomplete. Not overall benchmark accuracy.',
            'preparation_script_sha256':e.digest(Path(__file__))}
        path=run/'plans'/f'{PLAN}.json'
        if path.exists() and e.read(path)!=plan:raise ValueError('Existing reviewed plan differs; preserve it instead of overwriting.')
        e.write(path,plan)
        folder=run/'reviewed_pilot';folder.mkdir(exist_ok=True)
        e.write(folder/'evaluation_only.json',reviews)
        flag_ids=['1','2','11','33','56']
        flags={
            '1':'Actor reversal: Oct9 source is LiHua inviting Wolfgang to Star Wars, while question says Wolfgang asked LiHua.',
            '2':'Later source is LiHua initiating a different dinner, not explicit acceptance of the first Wolfgang invitation. Event interpretation needs adjudication.',
            '11':'April30 target dinner vs September30 hotpot Gold source mismatch; invitation and promotion already co-occur April28.',
            '33':'March19 introduction plus Sunday jam arrangement may already suffice; two Gold documents need not both be necessary. Not necessarily an incorrect answer label.',
            '56':'No explicit fitness-blog publication identified in annotated sources. Literal whole-corpus blog search points to Yuriko speech-therapy homepage; lexical screening is not exhaustive semantic proof.'}
        evidence={}
        for qid in flag_ids:
            evidence[qid]={'query':gold[qid],'concern':flags[qid],
                'raw_sources':{p:(e.ROOT/p).read_text(encoding='utf-8-sig') for u in support[qid]['evidence_units'] for p in u['raw_paths']},
                'status':'needs human adjudication; original labels and full-66 metrics unchanged'}
        e.write(folder/'annotation_flags.json',evidence)
        table=['|Query|诊断层|A中两侧见证及日期齐全|D中两侧见证及日期齐全|', '|---|---|---|---|']
        for item in reviews:
            table.append(f'|{item["query_id"]}|{item["stratum"]}|{item["arms"]["A"]["all_marked_witnesses_and_dates_visible"]}|{item["arms"]["D"]["all_marked_witnesses_and_dates_visible"]}|')
        text=['# 六题配对生成计划（尚未发送）','',f'服务：{base}；模型：{model}。共6题×A/D两组=12次生成请求。',
            f'输入o200k代理token合计：{plan["prompt_tokens_o200k_proxy_sum"]}；输出上限合计：49152 token。这些不是远端精确计费token，货币成本未知。',
            '',*table,'',
            '上述布尔值只检查指定原文句子及其日期是否出现在所选Sources中，不是回答正确标签。Entities摘要和其他文档可能提供替代证据；必须阅读实际完整context。所列见证是一个可核验组合，不宣称是全语料唯一最小必要集合。',
            '这是事后选择的机制诊断，不用于报告66题总体准确率。未改Gold、问题、已有指标、原索引或原实验脚本。',
            '', '## 运行', '', '在仓库根目录执行：', '```powershell',
            "& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/prepare_reviewed_pilot.py generate --run fix-v1 --send --max-calls 12", '```','',
            '只有这条带--send的命令会把计划中的完整A/D上下文与问题发送到上面的服务。不发送Gold、见证清单、分层标签或人工判定。调用遵循已有日志/断点/显式重试与预算控制。',
            '', '## 判读', '',
            '生成后查看answer_metrics_reviewed_pilot.csv与answer_review_reviewed_pilot.csv。人工填写A_correct/D_correct为correct、incorrect或uncertain，并记录上下文支持和实际Chunk ID。不能仅按是否匹配原Gold Yes/No判分。',
            '```powershell',"& 'D:/Anaconda3/envs/minirag/python.exe' experiments/evidence_loss_ablation/prepare_reviewed_pilot.py score --run fix-v1",'```','',
            '未生成答案时不应填写回答正确性。若一侧只有一条时间记录，应检查是否有其他来源补足，不得预设模型一定答错。保留A对/D错、两侧均对等反例。',
            '', '## 原标注复核提醒', '',
            'Q1角色反转、Q2跨邀请事件歧义、Q11日期/事件错配、Q33可能单文档已充分、Q56博客事件缺少明确原文。详见annotation_flags.json；它们仅暂不作为首轮干净因果演示，不从原66题统计中删除。',
            '', '评估材料evaluation_only.json含Gold与原文见证，只供人工复核；实际网络payload严格使用plans/reviewed_pilot.json。',
            '', '当前LLM调用数：0；生成回答与回答正确转移：N/A。']
        (folder/'README.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
        print(json.dumps({k:v for k,v in plan.items() if k not in ['jobs','manifest_hash','preparation_script_sha256']},ensure_ascii=False,indent=2))
        print('Prepared only. Review:',folder/'README.md')


def main():
    from review_csv_compat import install
    install(e)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['prepare','generate','score'])
    p.add_argument('--run',default='fix-v1');p.add_argument('--send',action='store_true');p.add_argument('--max-calls',type=int)
    p.add_argument('--retry-failed',action='store_true');p.add_argument('--timeout',type=float,default=90);args=p.parse_args()
    if args.command=='prepare':prepare(args)
    elif args.command=='generate':
        args.plan=PLAN;e.generate(args)
    else:
        run=e.run_dir(args.run)
        with e.lock(run):e.get_manifest(run,e.input_hashes());e.score_answers(run,PLAN)


if __name__=='__main__':main()
