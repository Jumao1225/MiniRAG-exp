import unittest

from selector_v5 import bound_support, checked, locate, source_name


class MatcherV5Test(unittest.TestCase):
    def test_outlet_metadata_survives_normalization(self):
        self.assertEqual(source_name("'TechCrunch' article"),'techcrunch')
        pool=['other','right']
        chunks={
            'other':dict(body='Jane paid Apple in 2020.',text='Title: Search\nSource: Fortune\n'),
            'right':dict(body='Jane paid Apple in 2020.',text='Title: Search\nSource: TechCrunch\n')}
        found=locate([['TechCrunch article','The individual paid Apple',['individual','person'],
                       ['paid','pay'],['Apple']]],pool,chunks)
        self.assertEqual(found,{0:['right']})

    def test_only_grounded_substantive_verdicts_pass(self):
        self.assertTrue(checked({'relation':'refutes','quote':'Belgium won 3–2'},'Belgium won 3–2.'))
        self.assertFalse(checked({'relation':'insufficient','quote':'Belgium won 3–2'},'Belgium won 3–2.'))
        self.assertFalse(checked({'relation':'refutes','quote':'Belgium lost'},'Belgium won 3–2.'))

    def test_shared_entity_has_one_consistent_group(self):
        r=dict(adapted=[True],extraction=dict(binding='same company across all claims'))
        judgments={
            '0:a':dict(accepted=True,entity='PayPal'),
            '0:b':dict(accepted=True,entity='Google'),
            '1:c':dict(accepted=True,entity='Google')}
        self.assertEqual(set(bound_support(judgments,r,['a','b','c'])),{'0:b','1:c'})
