import unittest

from run_offline import MARKER, pack, render_units
from selector import candidate_matches, question_objects, select


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.objects = question_objects('Compare “Game X” and "Game Y" and “game x”.')
        self.groups = []
        for rank, title in enumerate(['Game X'] * 3 + ['Game Y'], 1):
            members = [
                dict(turn_id=f'{rank}-{index}', doc_id='doc', start=rank * 100 + index * 30,
                     end=rank * 100 + index * 30 + len(quote), speaker='A',
                     required_chunks=['chunk'], quote=quote)
                for index, quote in enumerate(['Game X and Game Y', 'Which game?', title])
            ]
            self.groups.append(dict(id=str(rank), rank=rank, kind='reply', members=members,
                                    answer_turn_id=members[-1]['turn_id']))
        self.coverage = {
            group['id']: {hit['object'] for hit in candidate_matches(group, self.objects)}
            for group in self.groups
        }
        self.render = lambda groups: render_units(groups, MARKER, ['chunk'])

    def test_coverage_beats_rank_only(self):
        old = pack(self.groups, self.render, len, 10000, MARKER)
        new = select(self.groups, self.objects, self.coverage, self.render, len, 10000, MARKER)
        self.assertEqual([g['id'] for g in old['selected']], ['1', '2', '3'])
        self.assertEqual([g['id'] for g in new['selected']], ['1', '4', '2'])
        self.assertEqual(self.coverage['1'], {'Game X'})
        self.assertEqual(self.coverage['4'], {'Game Y'})
        self.assertEqual(len(self.objects[0]['mentions']), 2)
        self.assertEqual(self.objects[0]['mentions'][0]['span'], (9, 15))

    def test_inactive_uses_legacy_pack(self):
        old = pack(self.groups, self.render, len, 10000, MARKER)
        for objects, coverage in [(self.objects[:1], self.coverage), (self.objects, {})]:
            self.assertEqual(select(self.groups, objects, coverage, self.render, len, 10000, MARKER), old)

    def test_no_fit_preserves_fallback(self):
        old = pack(self.groups, self.render, len, len(MARKER), MARKER)
        new = select(self.groups, self.objects, self.coverage, self.render, len, len(MARKER), MARKER)
        self.assertEqual(new['selected'], old['selected'])
        self.assertEqual(new['context'], old['context'])
        self.assertTrue(all(not attempt['fit'] for attempt in new['attempts']))

    def test_duplicate_reply_is_skipped(self):
        self.groups[3]['answer_turn_id'] = self.groups[0]['answer_turn_id']
        new = select(self.groups, self.objects, self.coverage, self.render, len, 10000, MARKER)
        self.assertEqual([g['id'] for g in new['selected']], ['1', '2', '3'])


if __name__ == '__main__':
    unittest.main()
