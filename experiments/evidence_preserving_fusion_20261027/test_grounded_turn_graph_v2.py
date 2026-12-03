import unittest
from grounded_turn_graph_v1_2 import TurnGraph as FragmentGraph
from grounded_turn_graph_v2 import TurnGraph


class TestTurnClosure(unittest.TestCase):
    def test_closure_restores_attribute_without_crossing_speaker(self):
        text='Time: 20300101_10:00\nAlice: The blue comet is notable. It has two tails.\nBob: A separate fact.'
        docs={'d':{'content':text}};chunks={'c':{'full_doc_id':'d','content':text}}
        before,_=FragmentGraph(docs,chunks).retrieve('What does Alice say about the blue comet?',['c'],{})
        after,_=TurnGraph(docs,chunks).retrieve('What does Alice say about the blue comet?',['c'],{})
        self.assertEqual([r['clause_id'] for r in before],[r['clause_id'] for r in after])
        self.assertEqual([r['score'] for r in before],[r['score'] for r in after])
        self.assertIn('two tails',after[0]['quote']);self.assertNotIn('separate fact',after[0]['quote'])

    def test_closure_does_not_read_beyond_selected_chunk(self):
        doc='Time: 20300101_10:00\nAlice: A blue comet. A later unavailable property.'
        chunk='Time: 20300101_10:00\nAlice: A blue comet.'
        graph=TurnGraph({'d':{'content':doc}},{'c':{'full_doc_id':'d','content':chunk}})
        records,_=graph.retrieve('What does Alice say about the blue comet?',['c'],{})
        self.assertTrue(records);self.assertNotIn('unavailable',records[0]['quote'])
        self.assertEqual(records[0]['closure_reason'],'complete_turn_not_visible_in_allowed_chunks')


if __name__=='__main__':unittest.main()
