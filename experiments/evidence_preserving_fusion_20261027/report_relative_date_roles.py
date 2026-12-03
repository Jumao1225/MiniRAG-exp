"""Present the completed two-repair answer-level experiment and score provenance."""
from __future__ import annotations
import csv
import sys
sys.dont_write_bytecode=True
from local_stage1 import BASE,read,sha


def main():
    out=BASE/'answer_verification_v4_1';v3=BASE/'answer_verification_v3'
    scores=read(out/'exploratory_full637_scores.json');verified=read(out/'completion_verification.json')
    packet=read(out/'source_review_packets/475.json')
    a=scores['paired_baseline'];b=scores['v4_1'];mid=scores['v3_same_paired_review_scope']
    md=['# 答案级闭环成果：两处源文确认修复与全637输出','',
        '## Material Passport','',
        '- 日期：2026-10-27；academic-research-suite / experiment-agent，本地执行与源文复核。',
        '- 输入：原Hybrid全637份已保存回答与实际Context；先运行v3，再运行相对日期绑定修复。',
        '- 状态：全量运行、两份原/新回答源文复核、637份预测导出与完整性检查已完成。',
        '- 本版基于已知开发漏检设计，非独立验证；复核为单个原生Codex AI，非独立人工双盲。',
        '- 远程API调用0、模型前向0；业务代码、原缓存、旧答案和旧评分文件均未改动。','',
        '## 1. 已取得的可核查成果','',
        '|案例|原错误|修复|性质|',
        '|---|---|---|---|',
        '|Q61|把2月25日订座通知与3月3日确认消息说反，结论No|根据两条实际Sources改为Yes，并提供精确引文和时间比较|任务正确性和完整支持同时改善|',
        '|Q475|将10月12日说“昨天收到”写成10月12日收货|明确写“10月12日发消息，报告10月11日收货”，保留图案评价在消息时点|任务核心答案原已正确，修复其支撑事实|',
        '',
        '**累计改变2份回答，另外635份逐字保留。净增加1道任务正确题、2道完整支持题；不是增加2道ACC正确题。**',
        '', '## 2. 全637分母的探索性汇总','',
        '**评分口径：635份未变回答复用旧同源自动评分；两份改变回答在原/新两组都按同一源文标准局部复核。'
        '这不是统一重新盲评得到的最终全量ACC。绝对分数仍受未重审旧标签的影响。**',
        '', '|方法（相同两题配对复核口径）|正确数|ACC|完整支持数|完整支持率|正确且完整支持数|联合率|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for label,m in [('原Hybrid',a),('Hybrid＋v3先后核验',mid),('Hybrid＋v3＋v4.1时间角色绑定',b)]:
        md.append(f"|{label}|{m['correct']}/637|{m['ACC']:.2%}|{m['fully_supported']}/637|{m['fully_supported_rate']:.2%}|{m['correct_and_fully_supported']}/637|{m['correct_and_fully_supported_rate']:.2%}|")
    md += ['',
        f"相对配对基线：ACC＋{100*(b['ACC']-a['ACC']):.2f}个百分点，完整支持率＋{100*(b['fully_supported_rate']-a['fully_supported_rate']):.2f}个百分点，联合率＋{100*(b['correct_and_fully_supported_rate']-a['correct_and_fully_supported_rate']):.2f}个百分点。",
        '',
        '评分基线为何从旧536份完整支持变成535份：旧评分把Q475的错误收货日期也判作fully_supported。'
        '本轮必须同时下调原回答和未修复该题的v3回答，再与修正版比较，不能只给新方案加分。原始旧成绩567/637、536/637、519/637仍保留在JSON的original_frozen字段，未覆盖旧文件。',
        '',
        '因此本表的v3支持率不能直接与先前只复核Q61的v3表混比；两表的局部复核范围不同。任务ACC计数未因此改变。',
        '', '## 3. 子集任务正确率','', '|题型|配对原基线|组合后处理|组合后处理ACC|', '|---|---:|---:|---:|']
    for kind in ['Multi','Single','Null']:
        x=scores['subgroups'][kind]['baseline'];y=scores['subgroups'][kind]['composed']
        md.append(f"|{kind}|{x['correct']}/{x['n']}|{y['correct']}/{y['n']}|{y['ACC']:.2%}|")
    md += ['',
        '分母始终是637：Multi66、Single506、Null65。Null忠实拒答的ACC与完整支持率遵循原Full LiHua协议。未拿可映射检索子集替代问答全量。',
        '', '## 4. 新增机制：时间角色与问答指代绑定','',
        '- 源文问句明确询问curtains，下一说话者答“I have received it yesterday”。保留问句与答句位置，建立局部单对象指代候选。',
        '- 以同一被召回Chunk自身可见的消息日期10月12日计算昨日10月11日；不使用未检索文档补证。',
        '- 只在回答将消息日期直接附着到收货谓词时提出编辑；确认/通知时间问题、不同对象、多对象、正确事件日期均不自动改写。',
        '- 如果原句为“When received...on12, they mentioned...”，只替换12→11会把后续发言也附着到11日。本版改为“In a message dated12, reported receiving on11; ...”，分离收货事件与消息/评价时点。',
        '- v4日期替换候选在源文复核阶段因这一附着问题被要求修订，产物保留；报告只使用通过复核的v4.1。',
        '', '## 5. 改写后的Q475','',packet['candidate_answer'],'',
        '## 6. 证据与复核','',
        '- Q61的修复只涉及两条实际消息的先后与Yes/No，不额外推断会面发生、同一会面或因果关系。',
        '- Q475源文的消息日期、yesterday、图案评价、10月19日满意评价均核对；原/新两组分别判为correct+partially_supported和correct+fully_supported。',
        '- 所有候选在读取旧评分前封存；新增Q475源文判断也在查看该题旧评分前保存。推断规则无qid分支，评价注释中的qid仅用于追溯病例。',
        '- 635份未变回答使用相同旧标签，所以两题局部复核确定的配对净增不受其他旧标签改变影响；但全量绝对分数依赖这些旧标签，仍是探索性值。',
        '', '## 7. 能说明什么','',
        '已经形成真实可运行的“检索来源 → 事件/时间角色绑定 → 回答核验 → 有界改写 → 源文复核”闭环，并产出两处实际答案修复。'
        '收益仍小，且使用了开发案例，不能据此证明广泛泛化、完整图谱融合独立优势或论文最终性能。',
        '',
        '这组答案沿用原Hybrid检索；没有把v2的39份新Context与当前后处理拼接成不存在的新模型回答。完整跨源实体消歧、跨文档同事件判定与统一盲评仍未完成。',
        '', '## 8. 交付与复现','',
        '- `approved_candidate_predictions.csv` / `.json`：全部637份组合后处理预测。',
        '- `exploratory_full637_scores.json`：原冻结标签、统一局部复核基线、v3和v4.1的全部计数及标签调整。',
        '- `relative_date_results.json`：逐题日期检查、字符编辑和源文见证。',
        '- `paired_source_review_475.json`：新增改写的原/新源文复核；Q61复核引用v3的固定记录。',
        '- `completion_verification.json`、输入清单、预测seal和代码快照：完整性与无评分输入检查。',
        '', '```powershell',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_relative_date_verifier.py -v',
        'python -m unittest discover -s experiments/evidence_preserving_fusion_20261027 -p test_relative_date_roles.py -v',
        'python experiments/evidence_preserving_fusion_20261027/run_relative_date_roles.py --run answer_verification_v4_1_repeat',
        '```','',
        '当前不是重新请求模型的实验；新目录不覆盖旧运行。本次本地源文复核不冒充自动生成的独立审阅。']
    (out/'RESULTS.md').write_text('\n'.join(md),encoding='utf-8')
    with (out/'scorecard.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['method','n','correct','ACC','fully_supported','fully_supported_rate','correct_and_fully_supported','correct_and_fully_supported_rate','scoring_provenance']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for label,m in [('paired_Hybrid_baseline',a),('v3_common_review_scope',mid),('v4_1_composed',b)]:
            writer.writerow(dict(method=label,**{k:m[k] for k in fields if k in m},scoring_provenance='EXPLORATORY_old635_labels_plus_two_paired_local_source_reviews'))
    assert verified['queries']==637
    print('Created v4.1 RESULTS.md and scorecard.csv; scoring scope is explicit.')


if __name__=='__main__':
    main()
