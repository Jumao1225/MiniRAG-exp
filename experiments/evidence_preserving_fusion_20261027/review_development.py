"""Save disclosed single-AI source reviews and exact witnesses for 20 development cases.

Annotations below were authored after reading local sources and saved answers.
They are exploratory review notes, not a model, new QA labels, or blind human gold.
"""
from __future__ import annotations
import json
from pathlib import Path
from collections import Counter
import sys
sys.dont_write_bytecode = True
from local_stage1 import ROOT, BASE, CACHE, FROZEN, read, write, jsonl, sha, digest

# qid, source timestamp, exact substring, event label, modality, optional event time
FACTS = [
('0','20260121_10:00','there will be some maintenance work in the building soon','maintenance_notice','planned',None),
('0','20260701_10:00','our construction has to be postponed','weather_postponement','announced',None),
('3','20260204_15:00','So do you think we can change a training plan?','training_schedule_negotiation','requested',None),
('3','20260204_16:00','Thanks so much for the new training schedule!','training_schedule_thanks','asserted',None),
('3','20260211_19:00','Can we reschedule our training session to Friday instead?','training_session_reschedule','requested',None),
('10','20260318_15:30','What do you think about playing "Wonderwall" this Sunday?','sunday_song_discussion','proposed',None),
('10','20260625_19:00','I just heard a song, "Viva la Vida" by Coldplay.','viva_la_vida_recommendation','proposed',None),
('22','20261010_10:10',"I was reviewing Cersei's journey in Game of Thrones this afternoon.",'cersei_discussion_october','asserted',None),
('22','20261026_20:00',"Jaime's journey is really something?",'jaime_discussion_october','asserted',None),
('22','20260915_12:00','I’m really intrigued by Jaime Lannister’s storyline','jaime_discussion_september','asserted',None),
('29','20261219_19:00',"I'm off to Hong Kong for a couple of days next week.",'hongkong_trip_plan','planned',None),
('29','20261223_23:00','Just touched down in Hong Kong!','hongkong_arrival','completed',None),
('29','20261228_10:00','pics I took in Hong Kong!','hongkong_photos_retrospective','completed',None),
('34','20260317_08:00','I left a fresh sourdough loaf at your doorstep!','first_bread_delivery','completed',None),
('34','20260317_08:00',"I've included a bottle of milk too!",'first_bread_delivery_milk','completed',None),
('34','20260318_15:00','Your bread and milk are seriously amazing!','bread_delivery_feedback','asserted',None),
('38','20260716_10:00','possible to add an air-conditioner in the basement?','ac_request','requested',None),
('38','20260812_11:00','coming to install the AC in the basement at 6 PM today.','ac_installation_appointment','scheduled','2026-08-12T18:00'),
('38','20260824_19:00','the air-conditioner is working great!','ac_working_confirmation','asserted',None),
('41','20260801_19:00',"There's a cool photography exhibition in town next week.",'photo_exhibition_invitation','proposed',None),
('41','20260805_16:00','we are going to the photography exhibition at 19:00 tonight!','photo_exhibition_appointment','scheduled','2026-08-05T19:00'),
('41','20260805_21:30','Just got back from the exhibition.','photo_exhibition_retrospective','completed',None),
('43','20260921_16:00','installing a curtain on the basement window?','curtain_help_request','requested',None),
('43','20260928_10:00','please measure the size of the window in the basement for me?','window_measurement_request','requested',None),
('43','20260928_10:00','The window is 150 cm wide and 120 cm high.','window_dimensions_report','asserted',None),
('49','20260105_11:00','grab lunch together on the day after tomorrow, the 8th?','lunch_arrangement','proposed',None),
('49','20260930_16:00','Wanna go have hot pot for dinner tonight?','hotpot_dinner_arrangement','proposed',None),
('49','20260930_16:00','Hot pot sounds perfect!','hotpot_dinner_acceptance','accepted',None),
('55','20260227_18:30','rent is due soon.','rent_reminder_february','announced',None),
('55','20260301_10:00','already transferred the rent through bank transfer.','rent_transfer_march_notification','completed',None),
('55','20260130_10:00','I’ve transferred the rent through bank transfer.','rent_transfer_january_notification','completed',None),
('61','20260225_15:00','I booked a seat at "Central Perk" café for tomorrow at 3pm.','central_perk_booking_message','completed',None),
('61','20260303_09:30','meeting on March 6th at 2:00 PM','homepage_meeting_confirmation_message','requested',None),
('63','20260108_11:00','our lunch at the cozy café downtown at 12:00.','january_lunch_appointment','scheduled',None),
('63','20260118_12:00','Got any plans for after dinner?','january_newyear_dinner_plan','planned',None),
('63','20260122_17:00','Dinner is at that new burger place near the cinema at 7.','january_movie_dinner_plan','scheduled',None),
('100','20260223_17:00','join me around 7 PM to check out the progress of the basement renovation.','basement_check_invitation_message','requested','2026-02-23T19:00'),
('172','20260604_18:00','the paint isn’t dry yet, so please don’t sit on them for now.','bench_paint_warning','asserted',None),
('218','20260809_12:00','It’s set for Wednesday next week.','ac_installation_schedule','scheduled',None),
('218','20260812_11:00','coming to install the AC in the basement at 6 PM today.','ac_installation_appointment','scheduled','2026-08-12T18:00'),
('474','20261012_10:00','Yep, I have received it yesterday!','curtains_received_report','completed','2026-10-11'),
('555','20261023_23:00','I usually go for a protein shake and a fruit smoothie after','usual_recovery_snacks','habitual',None),
('555','20261023_23:00','like a banana with peanut butter.','suggested_recovery_snack','suggested',None),
('615','20260812_11:00','coming to install the AC in the basement at 6 PM today.','ac_appointment_no_price_witness','scheduled','2026-08-12T18:00'),
('625','20260928_10:00','The window is 150 cm wide and 120 cm high.','window_dimensions_report','asserted',None),
]

# These are causal-attribution cautions, not automated replacement accuracy labels.
NOTES = {
'0':('candidate_selection_loss',False,'天气延期的核心 Chunk 在共同池内但未入选；仅凭当前 Context 无法回答完整时间比较。尚未证明损失由来源错配造成。'),
'3':('event_instance_and_time_wording',False,'谢谢新计划是 2月4日16:00；2月11日改期请求是另一事件。旧回答改用 3月9日的同类请求，并把 2月4日15:00 称为 morning。替代改期是否可接受取决于事件指向，但 morning 与源时间不符；不能把所有问题归为缺召回。'),
'10':('reader_adds_same_episode_condition',False,'3月18日讨论周日曲目，6月25日推荐 Viva la Vida。旧回答把 after 变成同一轮对话内部的先后条件而答 No；两份参考文档均已召回。'),
'22':('reference_event_ambiguity',True,'10月26日 Jaime 专题晚于 10月10日 Cersei 专题，但9月15日也明确讨论 Jaime。问题未指定哪次讨论，旧回答采用更早的有效实例；不能仅按 Yes/No 判定图谱融合失败。'),
'29':('plan_completion_control',False,'12月19日只有出行计划；12月23日明确已抵达，12月28日有旅行照片回顾。当前 Hybrid 还召回了参考集合外的实际抵达 Chunk，因此不是只有计划却答已去的样本。'),
'34':('delivery_instance_control',False,'3月17日新客户送 sourdough 与 milk，3月18日明确赞扬。应区分首次送货和后续每周送货；两份核心文档均已召回。'),
'38':('completion_timestamp_not_established',True,'7月16日提出申请，8月12日11:00原文只说18:00将安装；8月24日确认运行良好。27天是申请至预约安装日的间隔，不能据预约证明精确完成时间。旧回答把约定升级为已完成。'),
'41':('event_state_control',False,'8月1日邀请、8月5日16:00提醒、同日21:30回顾展览。邀约、赴约安排、回顾是不同状态；回顾是实际参加的额外证据。'),
'43':('temporal_interval_control',False,'9月21日请求安装窗帘，9月28日请求测量，相差约7天，超过3天。不能把测量请求和实际报尺寸合为同一事件；两核心文档均已召回。'),
'49':('reader_adds_causal_or_local_sequence',False,'1月5日午餐安排早于9月30日晚餐安排。旧回答将跨日期顺序限制成同一轮/同一安排的后续响应，且声称不存在随后晚餐；源文足以反驳这一总体否定。'),
'55':('explicit_date_target_substitution',False,'题目明确指定 20260301 的转账通知，旧回答使用1月30日通知。正确的3月1日记录已在 Context；应以2月27日提醒与3月1日通知核对。通知说已转账，也不证明实际转账早于提醒。'),
'61':('reader_chronology_contradiction',False,'2月25日订座通知早于3月3日确认消息。旧回答给出两日期却称先3月3日再2月25日；两核心文档均已召回。这首先是推理问题，不是来源绑定丢失的证据。'),
'63':('reference_meal_type_mismatch',True,'参考答案1月8日对应的源文明确写 lunch。1月18日与1月22日均有 dinner 安排；旧回答宣称1月22日最早也应核查1月18日。尚不重写 Gold 或给出独立确定的首次实际晚餐日期。'),
'100':('utterance_vs_event_time_ambiguity',True,'邀请消息时间是2月23日17:00，约定检查时间是19:00。旧回答区分两者；参考答案只有19:00。问题 When did invite 对两种时间角色存在歧义，不能把17:00直接当事实错误。'),
'172':('ordinary_source_control',False,'源文直接说明油漆未干，因此暂时不要坐。普通单跳对照；没有观察到本题需要融合修复。'),
'218':('schedule_vs_completion_control',False,'8月9日原文写 next Wednesday，8月12日再次提醒18:00安装。回答预约时间有原文支撑；不能进一步推成确定完成时间。'),
'474':('relative_event_time_control',False,'10月12日说 yesterday 已收到，收货日为10月11日；说话日期与事件日期必须分开，当前答案已正确区分。'),
'555':('habit_vs_recommendation_control',False,'LiHua惯常 protein shake/fruit smoothie，与Jake建议 banana/peanut butter 不同。当前答案已区分，不能将同一对话内多种食品视作事实冲突。'),
'615':('null_insufficient_price_control',False,'AC相关记录提供方案与预约，但当前源文核查未发现安装总价、人工材料费用或题设2000美元预算的直接见证。保留信息不足，不从无价格推导免费或未安装。'),
'625':('null_label_contradicted_by_source',True,'9月28日源文明示150 cm宽、120 cm高，当前回答也引用该内容。Null/Insufficient information 标签与这条直接证据冲突；保持旧结果不变，另列标注问题。'),
}


def main():
    out = BASE / 'stage1_v1'
    assert read(out/'verification.json')['status']=='PASS'
    chunks=read(CACHE/'kv_store_text_chunks.json'); docs=read(CACHE/'kv_store_full_docs.json')
    queries={str(q['id']):q for q in read(FROZEN/'queries.json')}
    selection=read(out/'development_selection.json')
    spans=[json.loads(line) for line in (out/'source_spans.jsonl').read_text(encoding='utf-8').splitlines()]
    by_chunk={}
    for span in spans:
        by_chunk.setdefault(span['source_chunk_id'],[]).append(span)
    facts=[]
    for index,(qid,stamp,fragment,label,modality,event_time) in enumerate(FACTS):
        matches=[]
        for cid,row in chunks.items():
            parent=docs[row['full_doc_id']]['content']
            if not parent.startswith('Time: '+stamp) or fragment not in row['content']:
                continue
            for span in by_chunk[cid]:
                if fragment in span['raw_quote']:
                    matches.append(span)
        assert matches, (qid,stamp,fragment)
        facts.append(dict(assertion_id=f'dev-fact-{index:03d}',qid=qid,event_label=label,
            modality=modality, event_time=event_time, utterance_time=stamp,
            event_time_basis='explicit_or_relative_source_expression_with_reviewer_interpretation' if event_time else 'not_inferred',
            fragment=fragment, witnesses=matches,
            annotation_origin='single_native_AI_source_review_development_only',
            not_claimed='Not independent human gold; not automatic corpus-wide extraction; not fed to a selector.'))
    key=read(FROZEN/'private_review_key.json'); answers={}
    for case,info in key.items():
        for job in info['logical_jobs']:
            if job['method']=='Hybrid' and job['query_id'] in NOTES:
                response_path=FROZEN/'responses'/(job['generation_payload_sha256']+'.json')
                rec=read(response_path)
                answers[job['query_id']]=dict(answer=rec['answer'],response_path=str(response_path.relative_to(ROOT)),
                    response_sha256=sha(response_path),payload_sha256=job['generation_payload_sha256'])
    result=[]
    for sample in selection['samples']:
        qid=sample['qid']; family,reference_issue,note=NOTES[qid]
        context=read(FROZEN/'contexts'/f'{qid}.json')
        chosen=set(context['methods']['Hybrid']['selected_chunk_ids'])
        relevant=[f for f in facts if f['qid']==qid]
        for fact in relevant:
            ids={w['source_chunk_id'] for w in fact['witnesses']}
            fact['present_in_hybrid_sources']=bool(ids & chosen)
            packet=read(out/'development_packets'/f'{qid}.json')
            fact['present_in_frozen_pool']=bool(ids & set(packet['pool']))
        result.append(dict(qid=qid,question=queries[qid]['question'],type=queries[qid]['type'],
            diagnosis_family=family,reference_issue_candidate=reference_issue,source_review_note=note,
            reference_document_coverage=sample['methods']['Hybrid'],facts=relevant,
            saved_hybrid_answer=answers[qid],
            graph_fusion_causal_attribution='not_established_by_this_source_review',
            G1_full_semantic_method='not_run',G2_full_semantic_method='not_run'))
    assert len(result)==20 and len(facts)==45
    summary=dict(status='COMPLETED_EXPLORATORY_SINGLE_AI_SOURCE_REVIEW',case_count=len(result),
        independent_human_or_blinded_review=False,
        reference_issue_candidates=[r['qid'] for r in result if r['reference_issue_candidate']],
        answerable_cases=sum(r['type']!='Null' for r in result),
        answerable_all_reference_documents_retrieved=sum(r['reference_document_coverage']['reference_complete'] is True for r in result),
        witness_facts=len(facts),source_quotes_and_offsets_verified=True,
        confirmed_natural_QA_errors_causally_attributed_to_fusion=0,
        warning='Zero confirmed causal cases means not established, not proven absent. No new accuracy labels or ACC are produced.',
        rows=result)
    jsonl(out/'development_assertions.jsonl',facts)
    write(out/'source_audit_20.json',summary)
    md=['# 20题开发性源文核查','',
        '## Material Passport','',
        '- 模式：本地源文与已有回答核查；2026-10-27。',
        '- 核验状态：精确引文与字符位置已程序校验；语义结论为单个原生AI的探索性复核。',
        '- 没有独立人工双盲评分，没有改写Gold、旧答案或旧评分，没有运行新的G1/G2问答方法。',
        '- 20个问题含12 Multi、6 Single、2 Null；并非20个独立事件簇，不能用于估计总体错误率。','',
        '|qid|类型|诊断|参考标注疑点|核心源文核查|',
        '|---|---|---|---|---|']
    for r in result:
        md.append(f"|{r['qid']}|{r['type']}|{r['diagnosis_family']}|{'待独立复核' if r['reference_issue_candidate'] else '未标记'}|{r['source_review_note']}|")
    for r in result:
        md += ['',f"## Q{r['qid']}：{r['question']}",'',r['source_review_note'],'']
        for f in r['facts']:
            w=f['witnesses'][0]
            md += [f"- `{f['event_label']}`；消息时间 `{f['utterance_time']}`；状态 `{f['modality']}`；"
                   f"Hybrid已召回：{f['present_in_hybrid_sources']}；共同池内：{f['present_in_frozen_pool']}。",
                   f"  - Chunk `{w['source_chunk_id']}`，字符 `{w['start']}:{w['end']}`：{w['raw_quote']}"]
        md += ['', '**已有Hybrid回答（原样）**','',r['saved_hybrid_answer']['answer'],'']
    (out/'SOURCE_AUDIT_20.md').write_text('\n'.join(md),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False))


if __name__=='__main__':
    main()
