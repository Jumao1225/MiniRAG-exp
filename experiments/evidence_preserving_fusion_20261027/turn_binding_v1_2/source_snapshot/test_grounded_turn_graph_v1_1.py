import unittest
from grounded_turn_graph_v1_1 import TurnGraph


class TestAdjacentActor(unittest.TestCase):
    def make(self,head):
        doc=f'Time: 20300101_10:00\n{head} What makes the comet interesting?\nBob: Its blue tail is unusually long.'
        other='Time: 20300102_10:00\nBob: A separate first-speaker occurrence.'
        graph=TurnGraph({'d':{'content':doc},'e':{'content':other}},
            {'d':{'full_doc_id':'d','content':doc},'e':{'full_doc_id':'e','content':other}})
        return graph.retrieve('What does Bob say about the comet?',['d'],{},'graph')[0][0]

    def test_adjacent_question_has_its_own_speaker(self):
        row=self.make('Alice:')
        self.assertEqual(row['speaker'],'Bob');self.assertEqual(row['adjacent_speaker'],'Alice')
        self.assertEqual(row['adjacent_header_witness'],'Alice:')

    def test_conflicting_adjacent_speaker_remains_unknown(self):
        row=self.make('Alice: Carol:')
        self.assertIsNone(row['adjacent_speaker']);self.assertEqual(row['adjacent_speaker_status'],'ambiguous')
        self.assertEqual(row['adjacent_header_witness'],'Alice: Carol:')


if __name__=='__main__':unittest.main()
