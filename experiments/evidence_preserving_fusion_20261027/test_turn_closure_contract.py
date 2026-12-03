import unittest
from grounded_turn_graph_v1_2 import TurnGraph as FragmentGraph
from grounded_turn_graph_v2 import TurnGraph


class TestDisplayAblation(unittest.TestCase):
    def test_same_rank_restores_later_attribute_before_next_speaker(self):
        text='Time: 20300101_10:00\nAlice: The blue comet is notable. Its tails divide into two.\nBob: A separate statement.'
        docs={'d':{'content':text}};chunks={'c':{'full_doc_id':'d','content':text}}
        args=('What does Alice say about the blue comet?',['c'],{})
        old,_=FragmentGraph(docs,chunks).retrieve(*args);new,_=TurnGraph(docs,chunks).retrieve(*args)
        self.assertEqual([r['clause_id'] for r in old],[r['clause_id'] for r in new])
        self.assertEqual([r['score'] for r in old],[r['score'] for r in new])
        self.assertNotIn('tails divide',old[0]['quote']);self.assertIn('tails divide',new[0]['quote'])
        self.assertNotIn('separate statement',new[0]['quote'])


if __name__=='__main__':unittest.main()
