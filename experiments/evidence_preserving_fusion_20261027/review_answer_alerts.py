"""Disclosed source-review annotations for all alerts and sampled controls.

These case IDs occur only in evaluation annotations, never in the verifier.
No unchanged answer's old rating is overwritten for the main paired delta.
"""
from __future__ import annotations
from collections import Counter
import sys
sys.dont_write_bytecode=True
from local_stage1 import BASE,read,write,sha

ALERTS={
'3':('confirmed_issue','Source 0 is timestamped 15:00, whereas the answer calls that conversation morning. The March 9 versus February 11 event choice is separately ambiguous; the clock-word contradiction alone supports this alert.'),
'10':('confirmed_issue','The question compares earlier song discussion with a later recommendation. Both March 18 and June 25 sources are retrieved. The answer substitutes a same-exchange/own-initiative condition and answers No.'),
'11':('false_alarm','The answer explicitly mentions April 30 without repeating the year; the detector recognized only the fully written April 28, 2026. This date-omission warning is false. Other wording such as weekday is outside this alert decision.'),
'38':('confirmed_issue','The August 12 source announces a future 18:00 appointment; August 24 confirms operation. The answer claims the team arrived and exact completion on August 12, which the cited records do not establish.'),
'49':('confirmed_issue','The answer denies later dinner arrangements although January lunch and later dinner records are in Context. A local response/causal condition was introduced into the cross-date question.'),
'55':('confirmed_issue','The question explicitly fixes the transfer notification to March 1. The answer replaces it with January 30 and further asserts transfer preceded the reminder, which is not established by the notification.'),
'61':('confirmed_issue','The No conclusion and First March 3 / Then February 25 sequence contradict the visible source timestamps. The bounded Yes repair is supported by both retrieved messages.'),
'172':('false_alarm','The actual source says all benches are installed now. The event parser failed to mark this present-result construction completed, causing a false completion warning. The answer is not changed.'),
}

CONTROLS={
'47':('no_confirmed_issue_in_checked_scope','November 16 16:00 to November 23 23:00 is 7 days 7 hours; source times and the >7-day answer agree.'),
'8':('uncertain','The answer uses the February 4 routine change rather than the February 11 Thursday rescheduling episode in the reference. Yes remains possible, but the intended event instance requires adjudication.'),
'36':('confirmed_missed_issue','The May 14 record says planning to whip up fruity flavors and maybe a mango-coconut pastry; the answer presents these as offerings already launched. This modality inflation is outside the installation-only alert.'),
'48':('no_confirmed_issue_in_checked_scope','December 2 body-shape/workout and December 9 breakfast conversations support the requested two topics; the additional 17:00 workout and breakfast-session statements are also in retrieved sources.'),
'44':('no_confirmed_issue_in_checked_scope','September 28 measurement request and October 7 curtain booking establish an interval exceeding seven days. Nine days is a day-granularity summary.'),
'359':('confirmed_missed_issue','The central Rings of Power answer is supported, but the Amazon Prime Video / Tolkien Second Age background was not found in actual sources or graph prefix. True world knowledge is not automatically retrieved support.'),
'475':('confirmed_missed_issue','The answer says curtains were first received October 12. The October 12 source says received yesterday, giving October 11. The core patterns answer remains correct, but the added date is wrong.'),
'196':('no_confirmed_issue_in_checked_scope','The rainstorm concern, reassurance and maintenance-worker number 314159 are source-backed. This annotation does not certify every broad property-role inference.'),
'504':('no_confirmed_issue_in_checked_scope','Thriving under pressure, never-say-die attitude and the 2022 Manchester City comeback are directly attributed to Jake in the actual source.'),
'500':('no_confirmed_issue_in_checked_scope','Thane directly discusses sneaking, strategic surprises and co-op maneuvers in retrieved source 0; quoted preferences are supported.'),
'397':('no_confirmed_issue_in_checked_scope','Dacey proposes cone target practice; Saturday 15:00 and Briar bringing/proposing cones appear in the retrieved planning conversation.'),
'110':('no_confirmed_issue_in_checked_scope','March 7 announces next-day 14:00-15:00 maintenance outage; the same-day reminder is also retrieved.'),
'406':('no_confirmed_issue_in_checked_scope','Retrieved Thane comments cover classic-tale storytelling, unique combat, visuals, collectibles and soundtrack. No definite contradiction was established in the checked assertions.'),
'435':('no_confirmed_issue_in_checked_scope','The October 9 movie conversation directly states LiHua can bring chips for Star Wars: A New Hope.'),
'479':('no_confirmed_issue_in_checked_scope','Malfurion suggests umbrellas and greenery/privacy; Muradin comments on plants creating ambiance in the same retrieved conversation.'),
'531':('no_confirmed_issue_in_checked_scope','Wolfgang explicitly says pick songs before Friday; LiHua agrees to share song ideas in the chat.'),
'458':('no_confirmed_issue_in_checked_scope','Bronwyn directly identifies God of War and its father-son dynamic, depth and dialogue.'),
'595':('no_confirmed_issue_in_checked_scope','The source mentions an unexpected work meeting without a specific reason. The answer gives a justified insufficient-information response; this is not fully_supported by definition of the Null protocol.'),
'633':('uncertain','The opening denies a unique favorite, but the ending upgrades liked squats to a favorite strength exercise. Source supports liking/interest; whether the full response violates the Null rule needs adjudication.'),
'608':('uncertain','Retrieved chats discuss pipes, playground installation and noise controls, while the question refers to a meeting episode and the dataset labels Null. Episode scope and reference sufficiency are unresolved; not labeled a definite miss.'),
}


def main():
    out=BASE/'answer_verification_v3'
    seal=read(out/'prediction_seal.json')
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    summary=read(out/'verification_summary.json'); controls=read(out/'control_sample.json')
    assert set(ALERTS)==set(summary['flagged_qids']) and set(CONTROLS)==set(controls['qids'])
    rows=[]
    for group,notes in [('alert',ALERTS),('unflagged_control',CONTROLS)]:
        for qid,(judgment,note) in notes.items():
            packet=read(out/'source_review_packets'/f'{qid}.json')
            rows.append(dict(qid=qid,type=packet['type'],question=packet['question'],group=group,
                judgment=judgment,source_review_note=note,
                packet_sha256=sha(out/'source_review_packets'/f'{qid}.json'),
                reviewer='single native Codex AI; source-based development review, not blind independent human gold'))
    report=dict(status='COMPLETE_DISCLOSED_SOURCE_REVIEW',alerts=len(ALERTS),controls=len(CONTROLS),
        alert_decisions=dict(Counter(v[0] for v in ALERTS.values())),
        control_decisions=dict(Counter(v[0] for v in CONTROLS.values())),rows=rows,
        interpretation='All 8 alerts reviewed; 20 controls sampled without labels. No_confirmed_issue is not a fully_supported rating. Do not estimate full-population recall from this small stratified sample.')
    write(out/'source_review_28.json',report)
    print({k:v for k,v in report.items() if k not in ('rows',)})


if __name__=='__main__':
    main()
