import unittest
from run_local import select


def item(name,conf=1,support=0,reject=False):
    return dict(id=name,confidence=conf,query_support=support,reject=reject)


class Controls(unittest.TestCase):
    def test_strong_post_can_refill_from_same_pool(self):
        pool=[item('bad',1,1,True),item('good',.9)]
        for b in [1,2,5]:
            dynamic=select(pool,.25,b,'QueryView');post=select(pool,.25,b,'StrongPost')
            self.assertEqual(dynamic['context'],post['context'])
            self.assertEqual(post['context'][0]['id'],'good')
            self.assertEqual(post['candidate_metadata_available'],2)
            self.assertEqual(post['guard_metadata_checks'],2)

    def test_filters_do_not_invent_replacement(self):
        self.assertEqual(select([item('bad',reject=True)],.25,2,'QueryView')['context'],[])

    def test_rejection_not_implicitly_applied_to_static(self):
        pool=[item('bad',reject=True),item('good',.8)]
        self.assertEqual(select(pool,.25,1,'Static')['context'][0]['id'],'bad')

    def test_threshold_boundary(self):
        self.assertEqual(len(select([item('x',.25)],.25,1,'Confidence')['context']),1)
        self.assertEqual(select([item('x',.249)],.25,1,'Confidence')['context'],[])

    def test_empty_alignment_keeps_empty_context(self):
        for method in ['Static','Confidence','PostRank','QueryView','StrongPost']:
            self.assertEqual(select([],.25,2,method)['context'],[])


if __name__=='__main__':unittest.main()
