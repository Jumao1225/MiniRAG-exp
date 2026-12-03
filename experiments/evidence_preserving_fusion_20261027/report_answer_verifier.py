"""Render measured v3 results with explicit score provenance and source case."""
from __future__ import annotations
import csv
import sys
sys.dont_write_bytecode=True
from local_stage1 import BASE,read,sha,write


def main():
    out=BASE/'answer_verification_v3'
    scores=read(out/'exploratory_full637_scores.json');run=read(out/'verification_summary.json')
    review=read(out/'source_review_28.json');paired=read(out/'paired_source_review_61.json')
    packet=read(out/'source_review_packets/61.json');complete=read(out/'completion_verification.json')
    before=scores['locally_paired_baseline'];after=scores['postprocessed_exploratory']
    md=['# 答案级成果：固定Hybrid回答的证据核验与有界修复','',
        '## Material Passport','',
        '- 日期：2026-10-27；academic-research-suite / experiment-agent，本地执行与源文审计。',
        '- 实验对象：原Hybrid全637份已保存回答及各自实际Context。未混入v2变更Context的未生成回答。',
        '- 状态：全637核验、1份候选修复、原/新配对源文复核、8告警与20对照核查、全量预测导出已完成。',
        '- 远程调用0，模型前向0；原始回答、缓存、业务代码和既有评分保持不变。','',
        '## 1. 确认取得的成果','',
        '**自动规则产生并经源文复核接受的改正为Q61：No → Yes。其余636份回答逐字不变。**',
        '实际Sources明确显示：Yuriko于2026-02-25 15:00通知订座，LiHua于2026-03-03 09:30确认下一次会面。'
        '原回答写了这两个日期，却得出No，并把3月3日称作First、2月25日称作Then。新回答只保留Yes、两条精确引文和日期比较。',
        '',
        '这是确定性后处理得到的答案级结果，不是重新调用agnes生成的回答，也不是完整图谱融合框架的新端到端成绩。',
        '', '## 2. 全637分母的探索性评分','',
        '**评分来源必须与数字一起报告：636个未变案例共享旧同源自动评分；只对改变的Q61在两组均采用同一份本地配对源文复核。'
        '这不是统一重跑双评审得到的最终全量ACC。** 局部复核为单个原生Codex AI完成，未冒充独立人工双盲。',
        '', '|方法|正确数 / 637|ACC|完整支持数 / 637|完整支持率|正确且完整支持数 / 637|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for label,m in [('固定Hybrid（局部配对基线）',before),('固定Hybrid＋本地核验后处理',after)]:
        md.append(f"|{label}|{m['correct']}/637|{m['ACC']:.2%}|{m['fully_supported']}/637|{m['fully_supported_rate']:.2%}|{m['correct_and_fully_supported']}/637|{m['correct_and_fully_supported_rate']:.2%}|")
    md += ['',
        f"净变化：正确＋{scores['verdict_delta']['correct']}、完整支持＋{scores['verdict_delta']['fully_supported']}、正确且完整支持＋{scores['verdict_delta']['correct_and_fully_supported']}；ACC变化{100*(after['ACC']-before['ACC']):.2f}个百分点。",
        '',
        '原冻结成绩仍为567/637、536/637、519/637，没有覆盖原文件。Q61旧支持标签为unsupported，本地判partially_supported；两者均不计完整支持，因此基线的三个计数均未变化。',
        '',
        '其余636份回答完全相同，所以本轮配对净增只依赖Q61的局部判断；但全量绝对值仍受旧标签错误影响。'
        '此前已发现旧评分把部分事件替换/计划完成问题判得宽松，因此89.17%只能称此口径的探索性汇总，不能作为统一新盲评成绩。',
        '', '## 3. 子集','', '|题型|原正确数|后处理正确数|后处理ACC|', '|---|---:|---:|---:|']
    for kind in ['Multi','Single','Null']:
        a=scores['subgroups'][kind]['baseline'];b=scores['subgroups'][kind]['postprocessed']
        md.append(f"|{kind}|{a['correct']}/{a['n']}|{b['correct']}/{b['n']}|{b['ACC']:.2%}|")
    md += ['',
        'Null的正确且忠实拒答计入ACC，faithful_abstention不改记fully_supported。分母保留全部637，包括Q297等参考质量问题；未用检索可映射571题冒充问答全量。',
        '', '## 4. 核验器实际表现','',
        '- 全637份回答经过同一规则。8份告警、1份自动修复候选；该候选由源文确认，其他告警没有自动改答案。',
        '- 对全部8告警做单AI源文核查：6份存在所指出的问题，2份误报。这个6/8是当前开发审计结果，不是独立测试精度。',
        '- Q11误报来自年份省略：回答写April 30但没重复2026；Q172误报来自状态解析漏掉“are installed now”。两份回答均保持原样。',
        '- 固定seed按题型抽取20份未告警对照：3处明确漏检（Q36计划口味当已推出、Q359加入未检索背景、Q475收货日期误用消息日期），3处待判（Q8、Q608、Q633），14处在所核查范围内未确认问题。',
        '- 不能从20个对照估计全637真实漏检率；没有把“未告警”当“正确/完整支持”。',
        '', '## 5. 如何避免为分数改答案','',
        '- 推断阶段禁止读取Gold、旧评分和开发审计标签；读的是原问题、原回答、实际Sources和来源事件观察。',
        '- 只有实际召回中可见的命名主体、精确引文、时间戳及一致通信事件先后，才可提出极性修复。Q55多月份实例歧义只告警，不强行改成Yes。',
        '- 637份候选预测先做哈希封存，再读取旧评分；Q61配对源文判断也先于查看该题旧标签保存。',
        '- 修复规则没有qid分支。Q61编号只出现在事后审计和展示，不进入推断规则。',
        '', '## 6. 方法边界与可得结论','',
        '已形成一个可以复跑的窄范围闭环：实际检索证据 → 来源事件链 → 回答冲突检测 → 有界修正 → 源文配对核查。'
        '本轮确认的收益只有1题，数据也已经用于开发，不能声称广泛泛化或完整图谱融合独立优势。',
        '',
        '尚未把v2新检索Context与本版答案修复合并成新ACC；v2的39份变更输入仍没有新模型回答。'
        '完整跨源实体/事件同一性、广覆盖语义核验及统一盲评仍需后续验证。',
        '', '## 7. 交付文件','',
        '- `approved_candidate_predictions.csv`、`.json`：完整637份实验预测，只有Q61被改写。',
        '- `exploratory_full637_scores.json`：全分母三项指标、子集和评分来源。',
        '- `verifier_results.json`：逐题告警、修复门槛和引用见证。',
        '- `source_review_28.json`：所有告警及随机对照的源文复核说明。',
        '- `paired_source_review_61.json`、`Q61_BEFORE_AFTER.md`：原/新回答配对源文核查。',
        '- `prediction_seal.json`、`inference_inputs_manifest.json`、`completion_verification.json`：封存与完整性校验。',
        '', '## 8. 复现入口','', '```powershell',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_answer_verifier.py -v',
        '# 新目录，不覆盖本次结果；不含发送API的选项。',
        'python experiments/evidence_preserving_fusion_20261027/run_answer_verifier.py --run answer_verification_v3_repeat',
        '```','',
        '源文审阅注释是本次原生AI的人工式语义核查记录，不由脚本模拟独立评审。评分脚本指向本次v3封存产物。']
    (out/'RESULTS.md').write_text('\n'.join(md),encoding='utf-8')
    case=['# Q61：自动候选修复与源文配对复核','',packet['question'],'',
          '**原回答（原样）**','',packet['original_answer'],'',
          '**本地后处理回答（原样）**','',packet['candidate_answer'],'',
          '**源文依据**','']
    for witness in paired['evidence_quotes']:
        case.append(f"- Source {witness['source_id']}，`{witness['source_timestamp']}`，`{witness['chunk_id']}`：{witness['quote']}")
    case += ['',
        '配对判断：原回答incorrect、partially_supported；修正版correct、fully_supported。',
        '核查者为单个原生Codex AI，已知开发案例，非独立人工双盲。修复文本生成不读取Gold或旧评分。']
    (out/'Q61_BEFORE_AFTER.md').write_text('\n'.join(case),encoding='utf-8')
    audit=['# 8告警与20未告警对照的源文核查','',
        '单原生AI开发审计，未改变636份原回答的旧评分。no_confirmed_issue不代表完整支持认证。','',
        '|qid|组别|结论|源文核查说明|','|---|---|---|---|']
    for row in review['rows']:
        audit.append(f"|{row['qid']}|{row['group']}|{row['judgment']}|{row['source_review_note']}|")
    (out/'SOURCE_REVIEW_28.md').write_text('\n'.join(audit),encoding='utf-8')
    with (out/'scorecard.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['method','n','correct','ACC','fully_supported','fully_supported_rate','correct_and_fully_supported','correct_and_fully_supported_rate','scoring_provenance']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for label,m in [('FrozenHybrid_paired_local_baseline',before),('FrozenHybrid_local_verifier',after)]:
            writer.writerow(dict(method=label,**{k:m[k] for k in fields if k in m},scoring_provenance='EXPLORATORY_old636_labels_plus_one_paired_local_source_review'))
    assert complete['queries']==637 and complete['changed_answers']==1
    print('Created RESULTS.md, Q61_BEFORE_AFTER.md, SOURCE_REVIEW_28.md and scorecard.csv; no old files changed.')


if __name__=='__main__':
    main()
