import unittest
from datetime import datetime
from grounded_turn_graph import TurnGraph,parse_turns,align_chunk,cover,compare_time_bounds,relative_calendar


class TestGroundedTurns(unittest.TestCase):
    def test_multiline_repeated_and_conflicting_headers(self):
        text='Time: 20261001_10:00\nAlice: Alice:  \nThe first title is excellent.\nBob: Carol: \nA conflicting speaker.\n'
        turns=parse_turns('d',text,{'Alice','Bob','Carol'})
        self.assertEqual(len(turns),2);self.assertEqual(turns[0]['speaker'],'Alice')
        self.assertTrue(turns[0]['repeated_prefix']);self.assertIn('first title',turns[0]['body'])
        self.assertEqual(turns[1]['speaker_status'],'ambiguous');self.assertIsNone(turns[1]['speaker'])
        for t in turns:self.assertEqual(text[t['start']:t['end']],t['raw_quote'])

    def test_markdown_list_remains_in_same_speaker_turn(self):
        text='Time: 20261001_10:00\nAlice: Here are tips:\n1. **Hydration**: drink water.\n2. **Rest**: rest.\nBob: Thanks!\n'
        turns=parse_turns('d',text,{'Alice','Bob'})
        self.assertEqual(len(turns),2);self.assertIn('**Hydration**',turns[0]['body'])
        self.assertEqual(turns[0]['speaker'],'Alice')

    def test_replacement_boundary_never_silently_repaired(self):
        doc='Time: 20261001_10:00\nAlice: Great. 💪\nBob: Hello.'
        row=align_chunk('c',{'content':'\ufffd\nBob: Hello.','full_doc_id':'d'},doc)
        self.assertEqual(row['status'],'exact_interior_with_unmapped_replacement_boundary')
        self.assertEqual(row['unmapped_prefix'],'\ufffd');self.assertEqual(row['segments'][0]['chunk_start'],1)
        self.assertEqual(align_chunk('c',{'content':'not in document','full_doc_id':'d'},doc)['status'],'unaligned')

    def test_header_outside_allowed_chunk_does_not_create_speaker_proof(self):
        doc='Time: 20261001_10:00\nAlice: First paragraph.\nA later sentence about a clock.'
        chunks={'tail':{'full_doc_id':'d','content':'A later sentence about a clock.'}}
        g=TurnGraph({'d':{'content':doc}},chunks)
        found,_=g.retrieve('What does Alice say about a clock?',['tail'],{},'graph')
        self.assertEqual(found,[])

    def test_graph_scan_and_strong_text_index_agree(self):
        doc='Time: 20261001_10:00\nAlice: What makes the comet interesting?\nBob: Its blue tail is unusually long.\nAlice: Carol: An ambiguous comet story.'
        other='Time: 20261002_10:00\nBob: A separate first-speaker occurrence establishes this raw header surface.'
        g=TurnGraph({'d':{'content':doc},'e':{'content':other}},
            {'c':{'full_doc_id':'d','content':doc},'excluded':{'full_doc_id':'e','content':other}})
        results=[g.retrieve('What does Bob say about the comet?',['c'],{'c':1},mode)[0] for mode in ['scan','flat_index','graph']]
        self.assertEqual(results[0],results[1]);self.assertEqual(results[1],results[2])
        self.assertEqual(results[0][0]['speaker'],'Bob')
        self.assertIn('comet',results[0][0]['adjacent_question_quote'])
        self.assertEqual(results[0][0]['required_chunk_ids'],['c'])
        self.assertTrue(results[0][0]['document_time_visible'])

    def test_exact_interval_cover_rejects_gap(self):
        spans=[{'chunk_id':'a','start':0,'end':5},{'chunk_id':'b','start':6,'end':12}]
        self.assertIsNone(cover(spans,0,10))
        spans[1]['start']=4;self.assertEqual(cover(spans,0,10),['a','b'])

    def test_strict_time_comparison_and_unknown_status(self):
        make=lambda s,basis='message':dict(identity_confirmed=True,basis=basis,lower=datetime.fromisoformat(s),upper=datetime.fromisoformat(s))
        a=make('2030-01-01T10:00');b=make('2030-01-03T15:00')
        self.assertTrue(compare_time_bounds(a,b,'gap_more_than',48*3600)['decision'])
        self.assertFalse(compare_time_bounds(a,b,'gap_more_than',53*3600)['decision'])
        self.assertIsNone(compare_time_bounds(a,make('2030-01-03','planned'),'before',required_basis='observed_completed')['decision'])
        uncertain=dict(identity_confirmed=True,basis='message',lower=datetime(2030,1,2),upper=datetime(2030,1,5))
        self.assertIsNone(compare_time_bounds(a,uncertain,'gap_more_than',48*3600)['decision'])

    def test_relative_calendar_does_not_certify_occurrence(self):
        r=relative_calendar(datetime(2030,1,1),'day after tomorrow')
        self.assertEqual(r['value'],'2030-01-03');self.assertFalse(r['occurrence_confirmed'])
        # A Thursday 'this Wednesday' is genuinely ambiguous, not silently next Wednesday.
        self.assertIsNone(relative_calendar(datetime(2030,1,3),'this Wednesday')['value'])


if __name__=='__main__':unittest.main()
