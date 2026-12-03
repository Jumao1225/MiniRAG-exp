import unittest

from action import judge


class ActionTests(unittest.TestCase):
    def test_states(self):
        for text, expected in [
            ("I've already transferred this month's rent through the bank.", 'completed'),
            ("I'll transfer the rent tomorrow.", 'commitment'),
            ("I plan to transfer the rent.", 'planned'),
            ("I haven't transferred the rent.", 'negated'),
            ("I'll get that sorted out ASAP.", 'unknown'),
            ("If I transferred the rent, please check your balance.", 'unknown'),
            ("I transferred the rent. I haven't transferred the rent.", 'unknown'),
        ]:
            with self.subTest(text=text):
                judgement = judge('When does Li Hua confirm the rent transfer to Adam?', text)
                self.assertEqual(judgement['state'], expected)
                self.assertEqual(judgement['matched'], expected == 'completed')
                self.assertIsNone(judgement['event_time'])
                for hit in judgement['evidence']:
                    self.assertEqual(text[slice(*hit['span'])], hit['text'])

    def test_unresolved_period(self):
        question = 'When did Li Hua inform Adam Smith that the rent for last month had been transferred?'
        judgement = judge(question, "I've already transferred this month's rent.")
        self.assertEqual(judgement['state'], 'completed')
        self.assertEqual(judgement['period_status'], 'unresolved')
        self.assertFalse(judgement['matched'])


if __name__ == '__main__':
    unittest.main()
