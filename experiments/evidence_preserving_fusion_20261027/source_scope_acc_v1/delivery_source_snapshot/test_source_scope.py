import unittest
from source_scope_selector import restrict
from typed_join_selector import AddressGraph
from local_stage1 import render,digest


class ScopeTests(unittest.TestCase):
    def setup_graph(self,duplicate=False):
        docs={'d1':{'content':'Time: 20270102_17:00\nMira: Target topic.'},
              'd2':{'content':('Time: 20270102_17:00' if duplicate else 'Time: 20270103_17:00')+'\nLeon: Other topic.'}}
        chunks={'c1':{'full_doc_id':'d1','content':docs['d1']['content']},
                'c2':{'full_doc_id':'d2','content':docs['d2']['content']}}
        graph=AddressGraph(chunks,docs);prefix='Unaligned graph description from another source.\n'
        context=render(prefix,['c2','c1'],chunks)
        current=dict(context=context,selected_chunk_ids=['c2','c1'],context_sha256=digest(context),prompt_tokens=len(context))
        return graph,current,prefix

    def test_document_scope_keeps_graph_strict_scope_removes_it(self):
        graph,current,prefix=self.setup_graph()
        methods,trace=restrict('What is the conversation on 20270102 at 5 PM about?',current,graph,len,10000)
        self.assertTrue(trace['eligible'])
        self.assertEqual(methods['Current'],current)
        self.assertEqual(methods['DocScope']['selected_chunk_ids'],['c1'])
        self.assertEqual(methods['StrictScope']['selected_chunk_ids'],['c1'])
        self.assertTrue(methods['DocScope']['context'].startswith(prefix))
        self.assertTrue(methods['StrictScope']['context'].startswith('-----Sources-----'))
        self.assertNotIn('Other topic',methods['StrictScope']['context'])

    def test_ambiguous_source_keeps_all_arms_identical(self):
        graph,current,_=self.setup_graph(True)
        methods,trace=restrict('What is the conversation on 20270102 at 5 PM about?',current,graph,len,10000)
        self.assertFalse(trace['eligible']);self.assertTrue(all(v==current for v in methods.values()))

    def test_multihop_comparison_retains_cross_source_evidence(self):
        graph,current,_=self.setup_graph()
        methods,trace=restrict('Did Mira speak on 20270102 before Leon spoke?',current,graph,len,10000)
        self.assertFalse(trace['eligible']);self.assertTrue(all(v==current for v in methods.values()))

    def test_no_retrieval_expansion_and_no_partial_budget_truncation(self):
        graph,current,_=self.setup_graph();current={**current,'selected_chunk_ids':['c2']}
        methods,trace=restrict('What is the conversation on 20270102 at 5 PM about?',current,graph,len,10000)
        self.assertFalse(trace['eligible'])
        graph,current,_=self.setup_graph()
        methods,trace=restrict('What is the conversation on 20270102 at 5 PM about?',current,graph,len,1)
        self.assertFalse(trace['eligible']);self.assertTrue(all(v==current for v in methods.values()))


if __name__=='__main__':unittest.main()
