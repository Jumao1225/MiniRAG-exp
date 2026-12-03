"""Persist disclosed assistant review of the six diagnostic pairs; no network calls."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/fix-v1'
OUT = RUN / 'assistant_review_reviewed_pilot'

NOTES = {
 '19': ('correct', 'correct', 'unsupported_rationale', 'supported',
        'A输出No与Gold一致，但错误声称从未咨询The Last of Us；D恢复12月28日与10月1日的先后。该例是回答依据修复，不能计为二元答案由错变对。'),
 '4': ('incorrect', 'correct', 'missing_event_and_inconsistent_reasoning', 'supported',
       'A回答No，混用12月22日恢复状态，且其after论证与问题方向矛盾；D引用8月11日预防咨询和12月11日手臂酸痛，回答Yes。'),
 '16': ('uncertain', 'incorrect', 'substituted_event', 'missing_event_wrong_order',
        'A回答Yes，但将Gold对应10月1日赛中补水事件替换成10月23日赛后恢复建议；宽松二元匹配为对，严格事件级复核暂不判对。D缺8月4日提醒，回答No，方向错误。'),
 '46': ('correct', 'abstain', 'supported', 'missing_first_event',
        'A引用11月10日11:00与11月16日16:00，间隔6天5小时，Yes正确；D缺首次请求而无法确认，属于正确回答退化为弃答。'),
 '5': ('correct', 'correct', 'supported', 'supported',
       '两侧均保留2月14日补剂类型咨询与11月20日日用量咨询，回答Yes并正确排序。'),
 '0': ('abstain', 'abstain', 'missing_weather_event', 'missing_weather_event',
       '两侧均未提供天气导致施工延期的7月1日见证。A开头Yes只确认Adam发过维护消息，随后明确无法确认完整先后；整体按弃答，不将首个Yes当作答对。D亦弃答。')
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    evidence = read(RUN / 'reviewed_pilot/evaluation_only.json')
    rows = []
    for item in evidence:
        qid = item['query_id']
        a, d, sa, sd, note = NOTES[qid]
        row = {'query_id': qid, 'question': item['question'], 'gold_answer': item['gold_answer'],
               'A_task_verdict': a, 'D_task_verdict': d, 'A_grounding': sa, 'D_grounding': sd,
               'rationale_zh': note, 'arms': {}, 'witnesses': item['witnesses']}
        for arm in ['A', 'D']:
            path = RUN / 'answers/reviewed_pilot' / f'{qid}_{arm}.json'
            receipt = read(path)
            prompt = '\n'.join(m['content'] for m in receipt['payload']['messages'])
            hits = []
            for witness in item['witnesses']:
                # Search the complete sent prompt, including entity summaries.
                hits.append({'timestamp': witness['timestamp'], 'needle': witness['needle'],
                             'literal_witness_present_in_full_prompt': witness['needle'].lower() in prompt.lower(),
                             'chunk_ids': witness['chunk_ids']})
                for rel, digest in witness['source_sha256'].items():
                    assert hashlib.sha256((BASE.parents[1] / rel).read_bytes()).hexdigest() == digest
            row['arms'][arm] = {'answer': receipt['answer'], 'answer_receipt_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                'payload_sha256': receipt['payload_sha256'], 'witness_checks': hits}
        rows.append(row)
    OUT.mkdir(exist_ok=True)
    result = {'reviewer': 'Codex assistant; single unblinded model-assisted review; human adjudication pending',
              'scope': 'six post-hoc selected diagnostic pairs; not an accuracy estimate',
              'rubric': 'Task correctness, event alignment, grounding and abstention are separate. Literal absence is not proof of semantic absence. No human labels overwritten.',
              'api_calls_this_analysis': 0, 'cases': rows}
    (OUT / 'review.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 六题回答与证据复核（助手初审）', '',
             '这是单个助手、非盲、事后选题的初审，待人工确认；未填写人工复核表。仅用本地生成收据、实际发送的完整提示和原文见证。', '',
             '|题号|A任务判定|D任务判定|关键发现|', '|---|---|---|---|']
    for row in rows:
        lines.append(f"|{row['query_id']}|{row['A_task_verdict']}|{row['D_task_verdict']}|{row['rationale_zh']}|")
    lines += ['', '## 能支持的结论', '',
              'Q4展示错误回答→正确回答；Q46展示正确回答→弃答；Q19展示二元答案不变但解释由错误变为有据。Q16展示反向变化，但A存在事件替换，需单独裁决。Q5是稳定正确对照，Q0是稳定证据不足对照。', '',
              '这些实例支持“最终上下文中关键时间事件的可见性与回答质量相关”。现有A/D同时改变多个检索行为、文档排序及上下文内容，不能据此断言单条证据丢失是唯一原因，更不能据6题宣称总体准确率提升。', '',
              '## 下一步最小干预实验（尚未生成或发送）', '',
              '以Q46为首个案例：从已答对的A上下文仅删除11月10日首次请求，保持其余输入不变；从D仅补入同一原文，使用原提示格式。设置等长度无关文本替换对照，并保留实际token计数、位置与payload哈希。Q4可进行相同的删除/补回12月11日事件对照。', '',
              '对同一对照重复生成以检查随机性；temperature=0仍不保证服务完全确定。先固定事件级正确性、支持性、弃答三个判分维度，再评价结果。新调用须由用户运行；本次分析新增API调用为0。', '',
              '完整答案、收据哈希、原文见证及全提示字面检查见review.json；字面检查只作辅助，不等于完整语义判分。']
    (OUT / 'review.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(OUT / 'review.md')


if __name__ == '__main__':
    main()
