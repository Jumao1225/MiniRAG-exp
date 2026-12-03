"""Gold-free two-channel reservation with atomic source-witness groups."""
import json

def schedule(direct,replies):
    rows=[]
    for index in range(max(len(direct),len(replies))):
        if index<len(direct):rows.append(direct[index])
        if index<len(replies):rows.append(replies[index])
    return rows

def pack(units,render,count,budget,fallback,limit=3):
    selected=[];used=set();attempts=[]
    for unit in units:
        if unit['answer_turn_id'] in used:continue
        trial=selected+[unit];context=render(trial);tokens=count(context)
        attempts.append(dict(id=unit['id'],tokens=tokens,fit=tokens<=budget))
        if tokens<=budget:
            selected=trial;used.add(unit['answer_turn_id'])
            if len(selected)==limit:break
    return dict(selected=selected,context=render(selected) if selected else fallback,attempts=attempts)

def render_units(units,sources,ids):
    atoms={};groups=[]
    for unit in units:
        refs=[]
        for member in unit['members']:
            key=(member['doc_id'],member['start'],member['end'],member['speaker'])
            if key not in atoms:
                atoms[key]=dict(id='w'+str(len(atoms)),speaker=member['speaker'],
                    sources=[ids.index(c) for c in member['required_chunks']],quote=member['quote'])
            refs.append(atoms[key]['id'])
        groups.append(dict(kind=unit['kind'],witnesses=refs))
    payload=json.dumps(dict(witnesses=list(atoms.values()),groups=groups),ensure_ascii=False,separators=(',',':'))
    return '-----SourceWitnessCandidates-----\nExact quotations; candidate grouping does not establish semantic entailment, event identity or event time.\n'+payload+'\n'+sources
