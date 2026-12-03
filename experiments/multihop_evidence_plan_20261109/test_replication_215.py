import unittest
from replication_215_analysis import block_coverage, paired


class ReplicationAnalysisTest(unittest.TestCase):
    def test_paired_delta_and_groups(self):
        rows={str(i):{'A':{'primary':False},'v5':{'primary':i!=0}} for i in range(4)}
        result=paired(rows,'A','v5','primary',{'0':'x','1':'x','2':'y','3':'z'})
        self.assertEqual(result['delta_pp'],75)
        self.assertEqual((result['improved'],result['degraded'],result['tied']), (3,0,1))
        self.assertEqual(result['groups'],3)
        self.assertEqual(result['exact_mcnemar_p'],.25)

    def test_wrong_witness_block_is_separate_from_support(self):
        context='[Source doc_0001_000000_000384]\nUnrelated.\n\n[Source doc_0001_000320_000704]\nThe team won.'
        decision,fixes=block_coverage(dict(supported=True,citation='inaccurate',
            witnesses=[dict(id='doc_0001_000000_000384',quote='The team won.')]),context)
        self.assertTrue(decision)
        self.assertEqual(fixes['0']['verified_ids'],['doc_0001_000320_000704'])

    def test_unsupported_quote_is_unresolved(self):
        decision,_=block_coverage(dict(supported=True,citation='accurate',
            witnesses=[dict(id='doc_0001_000000_000384',quote='Invented.')]),
            '[Source doc_0001_000000_000384]\nThe team won.')
        self.assertIsNone(decision)
