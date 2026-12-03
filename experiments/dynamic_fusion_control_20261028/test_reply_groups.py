import unittest
from reply_groups import eligible

def pair():
    a=dict(speaker_status='confirmed_raw_header',speaker_key='a',doc_id='doc',start=0,end=20,body='Which character?')
    b=dict(speaker_status='confirmed_raw_header',speaker_key='b',doc_id='doc',start=20,end=40,body='I like the hero.')
    return a,b

class ReplyGroups(unittest.TestCase):
    def test_adjacent_alternating_headers(self):self.assertTrue(eligible(*pair()))
    def test_ambiguous_speaker_not_admitted(self):
        a,b=pair();b['speaker_status']='ambiguous';self.assertFalse(eligible(a,b))
    def test_same_actor_not_response(self):
        a,b=pair();b['speaker_key']='a';self.assertFalse(eligible(a,b))
    def test_cross_source_not_admitted(self):
        a,b=pair();b['doc_id']='other';self.assertFalse(eligible(a,b))
    def test_skipped_turn_not_admitted(self):
        a,b=pair();b['start']=21;self.assertFalse(eligible(a,b))
    def test_statement_not_question(self):
        a,b=pair();a['body']='I like it.';self.assertFalse(eligible(a,b))

if __name__=='__main__':unittest.main()
