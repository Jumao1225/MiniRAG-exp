"""Source-bounded correction of received-yesterday dates, without QA labels."""
from __future__ import annotations
from datetime import datetime,timedelta
import re
from constraint_selector import terms
from event_binding_selector import actor_key

VERSION='relative-receipt-date-v4'
MONTHS='January February March April May June July August September October November December'
DATE_RE=re.compile(r'\b(?:(?:'+ '|'.join(MONTHS.split()) +r')\s+\d{1,2},?\s+20\d{2}|20\d{2}-\d{2}-\d{2}|20\d{6})\b',re.I)


def projected(text):
    chars=[];indices=[]
    for i,c in enumerate(text):
        if c not in '*_`#':
            chars.append(c);indices.append(i)
    return ''.join(chars),indices


def parse_date(text):
    for fmt in ['%B %d, %Y','%B %d %Y','%Y-%m-%d','%Y%m%d']:
        try:
            return datetime.strptime(text,fmt).strftime('%Y%m%d')
        except ValueError:
            pass
    return None


def display_date(day,old):
    d=datetime.strptime(day,'%Y%m%d')
    if re.fullmatch(r'20\d{6}',old):
        return day
    if re.fullmatch(r'20\d{2}-\d{2}-\d{2}',old):
        return d.strftime('%Y-%m-%d')
    return d.strftime('%B ')+str(d.day)+d.strftime(', %Y')


def receipt_proofs(actual_sources,source_frames):
    by_id={s['chunk_id']:s for s in actual_sources};proofs=[]
    for frame in source_frames:
        if frame['action_family']!='receive' or frame['status_hint']!='completed' or not frame.get('event_time'):
            continue
        source=by_id.get(frame['chunk_id'])
        if not source:
            continue
        content=source['content']
        header=re.match(r'^Time:\s*(\d{8})_(\d{2}:\d{2})',content)
        if not header or not re.search(r'\byesterday\b',frame['quote'],re.I):
            continue
        if content[frame['start']:frame['end']]!=frame['quote']:
            raise ValueError('Receipt quote span mismatch')
        event_day=(datetime.strptime(header[1],'%Y%m%d')-timedelta(days=1)).strftime('%Y%m%d')
        if frame['event_time'].get('date')!=event_day:
            raise ValueError('Relative-date arithmetic mismatch')
        line_start=content.rfind('\n',0,frame['start'])+1
        previous=content[:line_start].rstrip('\r\n').splitlines()
        if not previous:
            continue
        previous=previous[-1]
        speaker=re.match(r'^([^:]{1,80}):',previous)
        obj=re.search(r'\breceiv(?:ed|e)\s+(?:(?:the|your|a|an)\s+)?([A-Za-z -]+?)[?!.,]?$' ,previous,re.I)
        if (not speaker or not obj or actor_key(speaker[1])==actor_key(frame['speaker'] or '') or
                not re.search(r'\b(?:ask|have you|did you)\b',previous,re.I)):
            continue
        object_text=obj[1].strip()
        if re.search(r'\b(?:and|or|not|never)\b',object_text,re.I):
            continue
        object_terms=set(terms(object_text))
        if not object_terms:
            continue
        prev_start=content.rfind(previous,0,line_start)
        assert prev_start>=0 and content[prev_start:prev_start+len(previous)]==previous
        proofs.append(dict(chunk_id=frame['chunk_id'],source_id=source['source_id'],
            receiver=frame['speaker'],message_day=header[1],event_day=event_day,object_text=object_text,
            object_terms=sorted(object_terms),antecedent_quote=previous,antecedent_start=prev_start,
            antecedent_end=prev_start+len(previous),reply_quote=frame['quote'],reply_start=frame['start'],reply_end=frame['end'],
            binding='adjacent_explicit_single_object_question_and_received_yesterday_reply'))
    return proofs


def verify_relative_date(question,answer,actual_sources,source_frames):
    proofs=receipt_proofs(actual_sources,source_frames)
    projection,indices=projected(answer);edits=[];warnings=[]
    if re.search(r'\b(?:confirm|confirmation|message|notify|notification|inform|tell)\b',question,re.I) and re.search(r'\b(?:receiv|receipt)',question,re.I):
        return dict(answer=answer,changed=False,edits=[],warnings=['Query may ask for notification time; no event-date substitution.'],proofs=proofs)
    for date in DATE_RE.finditer(projection):
        prefix=projection[max(0,date.start()-120):date.start()]
        match=re.search(r'\breceived\b([^.!?\n]{0,65})\bon\s*$',prefix,re.I)
        if not match:
            continue
        before=prefix[:match.start()]
        if re.search(r"(?:\bnot|\bnever|haven't|hadn't|hasn't)\s*$",before[-15:],re.I):
            continue
        attachment=match[1]
        if re.search(r'\b(?:message|notification|email|call|reminder|confirmation)\b',attachment,re.I):
            continue
        asserted=parse_date(date[0])
        for proof in proofs:
            if asserted!=proof['message_day'] or asserted==proof['event_day']:
                continue
            if not set(proof['object_terms']) & set(terms(attachment)):
                continue
            if actor_key(proof['receiver'] or '') not in actor_key(question+' '+prefix):
                continue
            same_object=[p for p in proofs if set(p['object_terms']) & set(proof['object_terms'])]
            if len({p['event_day'] for p in same_object})!=1:
                warnings.append('Multiple receipt dates for the object; no automatic substitution.')
                continue
            start=indices[date.start()];end=indices[date.end()-1]+1
            edits.append(dict(start=start,end=end,old=answer[start:end],new=display_date(proof['event_day'],date[0]),proof=proof))
            break
    unique={(e['start'],e['end']):e for e in edits}
    edits=sorted(unique.values(),key=lambda e:e['start'])
    result=answer
    for edit in reversed(edits):
        assert result[edit['start']:edit['end']]==edit['old']
        result=result[:edit['start']]+edit['new']+result[edit['end']:]
    return dict(answer=result,changed=bool(edits),edits=edits,warnings=warnings,proofs=proofs)
