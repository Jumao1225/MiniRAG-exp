"""Keep receipt time and reporting time distinct when repairing a When clause."""
from __future__ import annotations
import re
from relative_date_verifier import verify_relative_date as base_verify,projected,display_date

VERSION='relative-receipt-date-v4.1-source-time-role-preserving'


def verify_relative_date(question,answer,actual_sources,source_frames):
    result=base_verify(question,answer,actual_sources,source_frames)
    if not result['changed']:
        return result
    projection,indices=projected(answer)
    inverse={raw:i for i,raw in enumerate(indices)}
    revised=[]
    for edit in result['edits']:
        pstart=inverse[edit['start']];pend=inverse[edit['end']-1]+1
        begin=max(0,pstart-120);prefix=projection[begin:pstart]
        clause=re.search(r'\bWhen\s+[^.!?\n]{1,65}?\breceived\b[^.!?\n]{0,65}\bon\s*$',prefix,re.I)
        if not clause:
            revised.append({**edit,'mode':'date_only_no_when_attachment'})
            continue
        start=indices[begin+clause.start()];end=edit['end']
        comma=re.match(r'\s*,',projection[pend:])
        if comma:
            end=indices[pend+comma.end()-1]+1
        proof=edit['proof']
        message_day=display_date(proof['message_day'],'Month 1, 2026')
        event_day=display_date(proof['event_day'],'Month 1, 2026')
        replacement=(f'In a message dated {message_day}, {proof["receiver"]} reported receiving '
                     f'the {proof["object_text"]} on {event_day};')
        revised.append(dict(start=start,end=end,old=answer[start:end],new=replacement,proof=proof,
                            mode='separate_message_time_and_receipt_event_time'))
    revised=sorted(revised,key=lambda e:e['start'])
    if any(a['end']>b['start'] for a,b in zip(revised,revised[1:])):
        return dict(answer=answer,changed=False,edits=[],warnings=result['warnings']+['Overlapping semantic edits; manual review required.'],proofs=result['proofs'])
    text=answer
    for edit in reversed(revised):
        assert text[edit['start']:edit['end']]==edit['old']
        text=text[:edit['start']]+edit['new']+text[edit['end']:]
    return {**result,'answer':text,'edits':revised,'changed':bool(revised)}
