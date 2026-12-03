"""Offline audit report and integrity checks; no predictions or grades are changed."""
from __future__ import annotations
import collections,csv,datetime,hashlib,io,json,random,sys
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
OUT=BASE/'residual_audit_v1'
read=lambda p:json.loads(Path(p).read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def cell(v):return str(v).replace('|','\\|').replace('\n',' ')


def main():
    protocol=read(OUT/'protocol.json');seal=read(OUT/'preparation_seal.json')
    assert all(sha(ROOT/p)==h for p,h in protocol['source_hashes'].items()),'Audit source changed'
    assert all(sha(OUT/p)==h for p,h in seal['files_sha256'].items()),'Frozen audit packet changed'
    notes=read(OUT/'native_triage65.json');controls=read(OUT/'native_controls22.json')
    coverage=read(OUT/'coverage_all637.json');summary=read(OUT/'native_triage_summary.json')
    assert len(notes)==65 and {r['qid'] for r in notes}==set(protocol['residual_qids'])
    assert not set(protocol['residual_qids'])&set(protocol['random_correct_controls'])
    assert len(controls)==22 and len(coverage)==637
    assert len({r['qid'] for r in coverage})==637
    original=read(BASE/'source_scope_acc_v1/predictions.json')
    eligible_rows=[r for r in original if r['method']=='StrictScope']
    rng=random.Random(20261028);sample=[]
    for typ,n in [('Multi',5),('Single',12),('Null',3)]:
        eligible=sorted([r['qid'] for r in eligible_rows if r['type']==typ and r['task_verdict']=='correct' and r['qid'] not in ['55','61']],key=int)
        sample+=rng.sample(eligible,n)
    assert sample==protocol['random_correct_controls']
    with (OUT/'native_triage65.csv').open(encoding='utf-8-sig',newline='') as f:export=list(csv.DictReader(f))
    assert len(export)==65
    for row,csvrow in zip(notes,export):assert all(str(row[k])==v for k,v in csvrow.items())
    for path in (OUT/'packets').glob('*.json'):
        packet=read(path)
        source_csv=packet['actual_context'].split('-----Sources-----',1)[1].split('```csv',1)[1].split('```',1)[0].strip()
        serialized=list(csv.DictReader(io.StringIO(source_csv,newline='')))
        assert len(serialized)==len(packet['actual_chunks'])
        for i,(source,chunk) in enumerate(zip(serialized,packet['actual_chunks'])):
            assert source['id']==str(i) and source['content']==chunk['content']
    lineage=read(OUT/'raw_grading_lineage_checks.json')
    assert lineage['status']=='RAW_RECEIPTS_CONTAIN_REPORTED_LABELS'
    assert {x['qid'] for x in lineage['rows']}=={'584','585','594'}
    assert all(x['matching_labels_exist_in_raw_receipt'] for x in lineage['rows'])
    for row in notes:
        packet=read(OUT/'packets'/(row['qid']+'.json'))
        assert row['new_task_verdict'] is None and row['new_support_verdict'] is None
        assert row['original_task']==packet['task_verdict']
        if row['proof_phrase']:assert row['witnesses'],row['qid']
        for witness in row['witnesses']:
            if witness['kind']=='reference':
                text=next(d['content'] for d in packet['reference_documents'] if d['doc_id']==witness['doc_id'])
            else:
                source=packet['actual_chunks'][int(witness['source_id'])]
                assert source['chunk_id']==witness['chunk_id'];text=source['content']
            assert text.splitlines()[witness['line']-1]==witness['quote']
    dt=datetime.datetime.fromisoformat
    math_checks=[dict(qid='39',kind='conditional_endpoint_gap',days=(dt('2026-08-12')-dt('2026-07-16')).days,
        comparison=(dt('2026-08-12')-dt('2026-07-16')).days>21,model_conclusion='No',caveat='Aug12 is scheduled installation, not an independently observed completion.'),
        dict(qid='42',kind='message_gap',hours=(dt('2026-08-21T15:00')-dt('2026-08-19T10:00')).total_seconds()/3600,
            comparison=(dt('2026-08-21T15:00')-dt('2026-08-19T10:00')).total_seconds()>48*3600,model_conclusion='No'),
        dict(qid='147',kind='day_after_tomorrow',computed=(dt('2026-04-28')+datetime.timedelta(days=2)).date().isoformat(),model_date='2026-05-01'),
        dict(qid='159',kind='this_Wednesday',computed=(dt('2026-05-18')+datetime.timedelta(days=(2-dt('2026-05-18').weekday())%7)).date().isoformat(),model_date='2026-05-21'),
        dict(qid='55',kind='known_correct_sentinel_gap',hours=(dt('2026-03-01T10:00')-dt('2026-02-27T18:30')).total_seconds()/3600,model_elapsed='Four days'),
        dict(qid='61',kind='known_correct_sentinel_gap',hours=(dt('2026-03-03T09:30')-dt('2026-02-25T15:00')).total_seconds()/3600,model_elapsed='nearly two weeks')]
    assert math_checks[0]['days']==27 and math_checks[1]['hours']==53
    assert math_checks[2]['computed']=='2026-04-30' and math_checks[3]['computed']=='2026-05-20'
    assert math_checks[4]['hours']==39.5 and math_checks[5]['hours']==138.5
    write(OUT/'temporal_arithmetic_checks.json',dict(status='PASS_REVIEWED_ENDPOINT_ARITHMETIC',rows=math_checks,
        automatic_event_resolution=False,new_predictions=False,scope='Reviewed endpoint calculations only; not an autonomous improvement result.'))
    byid={r['qid']:r for r in notes}
    gap=[r for r in notes if r['primary_followup_target']=='RETRIEVAL_GAP']
    inpool=[r['qid'] for r in gap if r['coverage']['missing_gold_in_cached_pool']]
    outside=[r['qid'] for r in gap if r['coverage']['missing_gold_outside_cached_pool']]
    assert len(gap)==14 and len(inpool)==10 and len(outside)==4
    taxonomy={'EVENT_INSTANCE':'事件实例选择/范围歧义','TEMPORAL_COMPUTE':'时间计算或结论自相矛盾','QUERY_CONDITION':'附加题目未要求的条件',
        'RETRIEVAL_GAP':'优先核查的目标证据缺口','REFERENCE_QUESTION':'优先裁定题意/参考与源文关系','ROLE_OBJECT_BINDING':'说话者/对象绑定或目标话轮利用',
        'OVEREXPANSION':'核心已覆盖后的跨来源扩写','EVALUATOR_REVIEW':'优先复核评分理由/Null口径','NULL_UNSUPPORTED':'Null题擅自补足状态或事件关系'}
    lines=['# 全637题残差审计与下一轮模块范围','', '## Material Passport','',
        '- 日期：2026-10-28；academic-research-suite / experiment-agent。',
        '- 范围：65道自动未判正确题的核心证据分诊、20道固定种子分层抽样正确题、2道StrictScope已知哨兵，以及Current Q254支持标签哨兵。',
        '- 单个原生AI，已知题号/评分的事后、非盲审计；不是人工金标准，也不是全部答案逐断言穷尽判定。',
        '- 核查使用完整冻结包及可定位原文摘录；每条注记说明核心发现。自动引文查验仅验证逐字出处，不证明逻辑蕴含。',
        '- 原始637题评分和答案未修改；新增远程请求0、模型前向0。没有新的ACC或完整支持率。',
        '', '## 1. 当前分数与残差范围','',
        '当前StrictScope为572/637（89.80%）自动ACC。剩余65题为Single51、Multi6、Null8；“未判正确”不等于65道已确证的系统错误。',
        '', '## 2. 证据覆盖事实','',
        '|按数据集标注可回答的57道残差题|数量|','|---|---:|','|全部映射Gold Chunk已在Context|34|','|仅覆盖Gold文档部分Chunk|10|','|至少一个Gold文档完全缺失|13|',
        '', '这些是精确ID覆盖代理，不是语义充分性。全部Gold并非都必须同时出现；可用替代证据也可能成立。反过来，文档有任一Chunk也不代表目标话轮已出现。',
        '全637题中有65道Null不适用Gold覆盖，另Single Q297映射未完整解决；统计不把空证据集合当100%召回。',
        '', '## 3. 65题主要后续处理目标','',
        '|主要分诊目标|题数|qid|','|---|---:|---|']
    for category,n in summary['primary_followup_counts'].items():
        ids=[r['qid'] for r in notes if r['primary_followup_target']==category]
        lines.append(f"|{taxonomy[category]}|{n}|{', '.join(ids)}|")
    lines += ['', '表中每题只列一个主要后续目标以便排优先级；其他问题仍可能并存。这是分诊计数，不是经独立裁决的因果错误分布，更不是预计可救回题数。',
        '', '## 4. 可以直接指导下一轮的证据','',
        '**绑定比继续扩池更值得先检验。** 17题优先涉及说话者/对象/指代绑定，例如Q314把LiHua的Messi评价归给Jake；Q347把Helios的Fire Emblem建议归给Thane；Q350把同一话轮里的Persona与Octopath属性混接。目标原句均可在实际Context定位。',
        '**检索缺口有两种。** 14题被列为优先目标证据缺口；其中10题目标缺失Chunk在缓存池：'+', '.join(inpool)+'；4题在缓存池外：'+', '.join(outside)+'。池内改选和扩大池必须分开实验。该划分不否认其他合法证据。',
        '**确定性计算与事件识别必须分离。** Q42的53小时确实超过48小时；Q147应为4月30日；Q159应为5月20日。Q39内部27天/No矛盾确定，但8月12日原文是计划安装，不能把条件算术自动变成完成事实。',
        '**已判正确题仍需核支持。** 随机对照Q38的已完成日期来自计划安装；Q617把5月7日已买花和7月2日仍在投票写成已种植、已定案。只指出具体状态/归属问题，不据此批量改其ACC。已知Q55/Q61的4天/近两周也分别应为39.5/138.5小时；哨兵不并入随机样本比例。',
        '', '## 5. 评分与参考问题登记','',
        '|qid|已观察问题|处理原则|','|---|---|---|',
        '|239|评分说漏Saturday4PM/Sunday10AM，答案表格已列出|复核原标签及其他事实，不自动改correct|',
        '|452|答案已写embraced her family ties，评分称未直接回答|复核全文，不能只看首句|',
        '|492|首项明确crossplay，评分称遗漏；同时有扩写归属风险|核心覆盖与其他错误分开|',
        '|585|合理Null拒答被abstain排除ACC，与全量Null override不一致|统一所有方法及所有Null题口径|',
        '|584、594|答案给出具体断言，却标faithful_abstention|拒答行为须与实际答案一致|',
        '|64|Gold原文明写lunch，问题却是first dinner|参考审议；模型自己“首次”也需审计|',
        '|80|secured client被参考等同completed project|保留状态歧义，不强行学Gold|',
        '|486|Malfurion提问，活动由Muradin提出|登记说话者参考错误|',
        '|562|snacks/energized属Muradin；Rexxar说water/hydrated|登记说话者参考错误|',
        '|412|问题叫Jake当门将，回复却说you in goal|保留原文角色冲突，不能自动消歧|',
        '', 'Q584、Q585、Q594的这些标签已追溯到返回的原始仲裁回执，字段与汇总一致，不是报告显示或汇总计数错误。见raw_grading_lineage_checks.json。',
        '', '这些发现不能直接把89.80%改成更高数字。任何修订评价须冻结新版协议、保留旧分数、对各组同样应用，并披露参考歧义。剩余正确题未全审，不能从这份样本估计总体误判率。',
        '', '## 6. 下一版模块范围','',
        '候选模块为“话轮/断言的角色与事件绑定 + 有证据门槛的时间算子”。目标是查询主体、句内对象、同一事件、状态和出处共同一致，不是重新调RRF或按题号补丁。',
        '原文存在ThaneChambers: ThaneChambers:独立前缀后续行，也存在Helios: Aisling:冲突前缀。解析器须跨行保留续文；相同重复可记录去重，冲突角色保留unknown，不擅自选择其中一个。',
        '下一轮三组对照、输入边界、预算和停止条件见NEXT_EXPERIMENT_PROTOCOL.md。当前尚未实现该模块或产生新Reader回答；不能报告其提升。',
        '', '## 文件','',
        '- native_triage65.csv/.json：65题核心发现、原始标签、逐字见证。',
        '- native_controls22.json：20道固定分层对照及2道已知StrictScope哨兵。',
        '- known_current254.json：另一方法的已知评分哨兵，单列。',
        '- coverage_all637.csv/.json：全637题精确映射覆盖、缓存池位置。',
        '- packets/：87份完整实际输入、参考源文和显示摘录；摘录仅帮助浏览。',
        '- temporal_arithmetic_checks.json：审核后端点的计算，不是自动事件解析成绩。',
        '- protocol.json、preparation_seal.json、audit_verification.json：范围、输入与交付核验。']
    (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    table=['# 65题核心证据分诊','', '单个非盲原生AI审计；保留原始标签，无新准确率。原文见证与完整输入见JSON及packets。','',
        '|qid|题型|问题|Gold|主要后续目标|核心发现|','|---|---|---|---|---|---|']
    for row in notes:
        p=read(OUT/'packets'/(row['qid']+'.json'))
        table.append('|'+ '|'.join(cell(x) for x in [row['qid'],row['type'],row['question'],p['gold_answer'],taxonomy[row['primary_followup_target']],row['native_note']])+'|')
    (OUT/'TRIAGE65.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    verification=dict(status='PASS_CORE_TRIAGE_ARTIFACTS_NOT_GOLD_LABELS',coverage_rows=637,residual_rows=65,
        random_correct_controls=20,known_sentinels=3,source_hashes_unchanged=True,original_scores_unchanged=True,
        exact_witness_lines_validated=True,seed=20261028,remote_calls=0,new_ACC=None,
        sources_and_scripts_sha256={str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),BASE/'build_residual_audit.py',BASE/'write_residual_findings.py']},
        delivery_sha256={p.name:sha(p) for p in OUT.glob('*') if p.is_file() and p.name!='audit_verification.json'})
    write(OUT/'audit_verification.json',verification)
    print(json.dumps(dict(status=verification['status'],counts=summary['primary_followup_counts'],gap_in_pool=inpool,gap_outside_pool=outside),ensure_ascii=False))


if __name__=='__main__':main()
