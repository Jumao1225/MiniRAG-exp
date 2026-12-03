import unittest
from grounded_turn_graph_v1_2 import TurnGraph


class TestPossessiveParser(unittest.TestCase):
    def setUp(self):
        text='Time: 20300101_10:00\nJames: I love blue stars.'
        self.graph=TurnGraph({'d':{'content':text}},{'c':{'full_doc_id':'d','content':text}})

    def test_trailing_s_possessive_is_supported(self):
        parsed=self.graph.query("What is James' favorite color?")
        self.assertTrue(parsed['enabled']);self.assertEqual(parsed['actor_key'],'james')
        self.assertNotIn('s',parsed['terms'])

    def test_ordinary_possessive_has_no_contraction_keyword(self):
        parsed=self.graph.query("What is James's favorite color?")
        self.assertTrue(parsed['enabled']);self.assertNotIn('s',parsed['terms'])


if __name__=='__main__':unittest.main()
