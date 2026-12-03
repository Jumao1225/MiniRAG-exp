"""Literal object anchor witnesses, not semantic event/coreference labels."""
import re

def titles(question):return re.findall(r'["“]([^"”\n]{2,100})["”]',question)

def locate(graph,previous,reply,question,allowed):
    from grounded_turn_graph import cover
    wanted=titles(question)
    if not wanted:return dict(required=False,status='no_explicit_quoted_object',anchors=[],required_chunks=[])
    doc=graph.docs[reply['doc_id']]['content'];anchors=[];needed=[]
    history=[t for t in graph.turns.values() if t['doc_id']==reply['doc_id'] and 0<=reply['position']-t['position']<=8]
    spans=[s for s in graph.doc_segments[reply['doc_id']] if s['chunk_id'] in set(allowed)]
    for literal in wanted:
        found=[t for t in history if literal.casefold() in t['body'].casefold() and len(t['body'])<=900 and t['speaker_status']=='confirmed_raw_header']
        if not found:return None
        anchor=max(found,key=lambda t:t['position'])
        chunks=cover(spans,min(anchor['start'],previous['start']),reply['body_end'])
        if chunks is None:return None
        anchors.append(dict(literal=literal,turn_id=anchor['id'],speaker=anchor['speaker'],quote=anchor['body'],
            span=[anchor['body_start'],anchor['body_end']],doc_id=anchor['doc_id']))
        needed.extend(chunks)
    return dict(required=True,status='literal_object_in_visible_local_turn_window_not_confirmed_coreference',anchors=anchors,required_chunks=list(dict.fromkeys(needed)))
