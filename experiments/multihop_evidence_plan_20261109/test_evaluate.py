import copy
import hashlib
import unittest

import evaluate as ev


class LiteralCoverageTests(unittest.TestCase):
    def test_overlaps_and_whitespace_gaps_can_cover(self):
        body='alpha  beta gamma'
        self.assertTrue(ev.span_covered([0,11],[[0,5],[7,11]],body))
        self.assertTrue(ev.span_covered([0,11],[[0,8],[7,11]],body))

    def test_missing_nonwhitespace_cannot_be_bridged(self):
        self.assertFalse(ev.span_covered([0,16],[[0,5],[11,16]],'alpha beta gamma'))

    def test_partial_repeated_occurrences_do_not_form_a_fact(self):
        body='alpha beta; alpha beta'
        fact=dict(doc_id='d',spans=[[0,10],[12,22]])
        self.assertFalse(ev.fact_covered(fact,{'d':[[0,5],[18,22]]},{'d':body}))
        self.assertTrue(ev.fact_covered(fact,{'d':[[12,22]]},{'d':body}))

    def test_wrong_document_cannot_support_same_text(self):
        fact=dict(doc_id='d',spans=[[0,5]])
        self.assertFalse(ev.fact_covered(fact,{'other':[[0,5]]},{'d':'alpha','other':'alpha'}))

    def test_invalid_coordinates_fail(self):
        with self.assertRaises(ValueError):
            ev.span_covered([0,10],[[0,5]],'short')


class MetricsTests(unittest.TestCase):
    def fixture(self):
        bodies={'d':'alpha beta gamma','e':'other fact'}
        chunks={'a':dict(doc_id='d',start=0,end=5,body='alpha',text='alpha'),
                'b':dict(doc_id='d',start=6,end=16,body='beta gamma',text='beta gamma'),
                'c':dict(doc_id='e',start=0,end=10,body='other fact',text='other fact')}
        stages={s:['a','b','c'] for s in ev.STAGES}
        stages['selected']=stages['serialized']=['a','c']
        trace=dict(stages=stages,context_tokens=20,ce_truncated_ids=[],
                   ce_visible_text_end={'a':5,'b':10,'c':10})
        evidence=[dict(doc_id='d',fact='beta gamma',spans=[[6,16]],match_mode='exact'),
                  dict(doc_id='e',fact='other fact',spans=[[0,10]],match_mode='exact')]
        row=dict(qid='1',question_type='inference_query',evidence=evidence)
        return row,trace,chunks,bodies

    def test_document_hit_does_not_imply_fact_hit_and_gate(self):
        args=self.fixture(); result=ev.analyze_question(*args)
        self.assertEqual(result['stages']['serialized']['doc_recall'],1)
        self.assertEqual(result['stages']['serialized']['mapped_fact_recall'],.5)
        self.assertTrue(result['eligible_rrf_to_final'])
        self.assertEqual(result['facts'][0]['first_loss'],'budget_selection')
        summary=ev.aggregate([dict(result,qid=str(i)) for i in range(30)])
        self.assertTrue(summary['eligibility']['proceed_to_E2'])

    def test_null_never_counts_as_perfect_recall(self):
        row,trace,chunks,bodies=self.fixture()
        row.update(question_type='null_query',evidence=[])
        result=ev.analyze_question(row,trace,chunks,bodies)
        self.assertIsNone(result['stages']['union']['mapped_fact_recall'])
        self.assertFalse(result['eligible_rrf_to_final'])
        summary=ev.aggregate([result])
        self.assertEqual(summary['fully_mapped_nonnull_questions'],0)
        self.assertIsNone(summary['stage_metrics']['union']['all_annotated_facts_complete_rate'])

    def test_unmapped_fact_excludes_full_question_denominator(self):
        row,trace,chunks,bodies=self.fixture()
        row['evidence'][0]['spans']=[]
        result=ev.analyze_question(row,trace,chunks,bodies)
        self.assertFalse(result['fully_mapped'])
        self.assertFalse(result['eligible_rrf_to_final'])
        summary=ev.aggregate([result])
        self.assertEqual(summary['partially_mapped_nonnull_questions'],1)
        self.assertEqual(summary['mapped_fact_references'],1)
        self.assertEqual(summary['stage_metrics']['union']['all_annotated_facts_complete_denominator'],0)

    def test_first_loss_initial_and_rrf(self):
        hits={s:True for s in ev.STAGES}
        hits['union']=False
        self.assertEqual(ev.first_loss(True,hits),'initial_candidate_absence')
        hits['union']=True;hits['rrf_top100']=False
        self.assertEqual(ev.first_loss(True,hits),'rrf_top100_truncation')

    def test_ce_visibility_diagnostic_not_candidate_removal(self):
        row,trace,chunks,bodies=self.fixture()
        trace['ce_visible_text_end']['b']=4
        result=ev.analyze_question(row,trace,chunks,bodies)
        self.assertEqual(result['candidate_facts_not_fully_visible_to_ce'],[0])
        self.assertTrue(result['stages']['rrf_top100']['all_annotated_facts_complete'])


class SerializationTests(unittest.TestCase):
    class CharEncoder:
        def encode(self,text,**kwargs): return list(text)

    def fixture(self):
        chunks={'a':dict(text='source a')}
        context='[Source a]\nsource a'
        trace=dict(qid='q',question='question',stages={s:['a'] for s in ev.STAGES},
                   context=context,context_sha256=hashlib.sha256(context.encode()).hexdigest(),
                   context_tokens=len(context),budget=50,
                   packing_trials=[dict(id='a',tokens_if_added=len(context),accepted=True)])
        return trace,chunks,dict(qid='q',question='question'),self.CharEncoder(),50

    def test_exact_serialization_is_verified(self):
        ev.verify_trace(*self.fixture())

    def test_tampered_text_is_rejected_even_with_updated_hash(self):
        args=self.fixture(); args[0]['context']='tampered'
        args[0]['context_sha256']=hashlib.sha256(b'tampered').hexdigest()
        with self.assertRaises(AssertionError): ev.verify_trace(*args)

    def test_budget_trial_mismatch_rejected(self):
        args=self.fixture(); args[0]['packing_trials'][0]['tokens_if_added']=1
        with self.assertRaises(AssertionError): ev.verify_trace(*args)


if __name__=='__main__':
    unittest.main()
