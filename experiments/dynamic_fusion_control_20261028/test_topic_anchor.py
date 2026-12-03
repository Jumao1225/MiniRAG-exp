import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'evidence_preserving_fusion_20261027'))
from types import SimpleNamespace
from topic_anchor import locate

def graph():
    text='A: "Title" is fun.\nB: Your favorite?\nA: The hero.'
    turns=[]
    offset=0
    for i,line in enumerate(text.splitlines(keepends=True)):
        body=line[3:].rstrip();turns.append(dict(id=str(i),doc_id='d',position=i,start=offset,end=offset+len(line),body_start=offset+3,body_end=offset+3+len(body),body=body,speaker=line[0],speaker_status='confirmed_raw_header'))
        offset+=len(line)
    g=SimpleNamespace(docs={'d':{'content':text}},turns={t['id']:t for t in turns},doc_segments={'d':[dict(chunk_id='c',start=0,end=len(text))]})
    return g,turns[1],turns[2]

class Topics(unittest.TestCase):
    def test_visible_anchor(self):
        g,p,r=graph();self.assertIsNotNone(locate(g,p,r,'Who in "Title"?',['c']))
    def test_wrong_object_rejected(self):
        g,p,r=graph();self.assertIsNone(locate(g,p,r,'Who in "Other"?',['c']))
    def test_unselected_source_rejected(self):
        g,p,r=graph();self.assertIsNone(locate(g,p,r,'Who in "Title"?',[]))
    def test_no_quoted_object_not_invented(self):
        g,p,r=graph();self.assertFalse(locate(g,p,r,'Who is the favorite?',['c'])['required'])
    def test_future_anchor_not_allowed(self):
        g,p,r=graph();g.turns['0']['position']=10;self.assertIsNone(locate(g,p,r,'Who in "Title"?',['c']))
    def test_ambiguous_anchor_not_allowed(self):
        g,p,r=graph();g.turns['0']['speaker_status']='ambiguous';self.assertIsNone(locate(g,p,r,'Who in "Title"?',['c']))

if __name__=='__main__':unittest.main()
