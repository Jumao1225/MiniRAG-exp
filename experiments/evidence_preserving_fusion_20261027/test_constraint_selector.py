"""Adversarial checks for temporal role errors and scan/index parity."""
import unittest
from constraint_selector import SourceGraph, explicit_dates, query_slots, source_status


class ConstraintTests(unittest.TestCase):
    def test_comparison_and_ordinary_before_are_distinct(self):
        parsed=query_slots('Did Mira request rent before she confirmed a transfer on 20270103?')
        self.assertEqual(len(parsed['slots']),2)
        self.assertEqual(parsed['slots'][0]['dates'],[])
        self.assertEqual(parsed['slots'][1]['dates'],['20270103'])
        self.assertFalse(query_slots('Which stretches should I do before a workout?')['enabled'])

    def test_future_negation_and_question_do_not_assert_completion(self):
        self.assertEqual(source_status('I have not received the curtains.'),'unknown')
        self.assertNotEqual(source_status('I will have received the curtains next week.'),'completed')
        self.assertEqual(source_status('Have you received the curtains?'),'unknown')
        self.assertEqual(source_status('If I have received the curtains, I will tell you.'),'unknown')
        self.assertEqual(source_status('Yep, I have received it yesterday!'),'completed')

    def test_date_formats_and_invalid_date(self):
        self.assertEqual(explicit_dates('20270103, 2027-01-03, January 3, 2027'),['20270103'])
        self.assertEqual(explicit_dates('20270231'),[])

    def test_message_date_is_not_the_appointment_date(self):
        docs={'d1':{'content':'Time: 20270103_10:00\nMira: The installation is set for January 9, 2027.'}}
        chunks={'c1':{'content':docs['d1']['content'],'full_doc_id':'d1'}}
        g=SourceGraph(chunks,docs)
        r=g.records[0]
        self.assertEqual(r['message_day'],'20270103')
        self.assertEqual(r['literal_dates'],['20270109'])
        self.assertIsNone(r['event_time'])
        self.assertEqual(r['status_hint'],'planned')

    def test_scan_index_preserve_same_rare_event_candidates(self):
        docs={f'd{i}':{'content':f'Time: 202701{i+1:02d}_10:00\nSpeaker{i}: unrelated filler item {i}.'} for i in range(30)}
        docs['d7']={'content':'Time: 20270108_10:00\nMira: The rare telescope shipment has arrived.'}
        docs['d8']={'content':'Time: 20270109_10:00\nMira: I have received the telescope shipment.'}
        chunks={f'c{i}':dict(content=docs[f'd{i}']['content'],full_doc_id=f'd{i}') for i in range(30)}
        g=SourceGraph(chunks,docs); p=list(chunks); slot=query_slots('Has Mira received the telescope shipment?')['slots'][0]
        rank={c:i+1 for i,c in enumerate(p)}
        a=g.candidates(slot,p,rank,'scan'); b=g.candidates(slot,p,rank,'index')
        self.assertEqual(a,b)
        self.assertTrue(a)
        self.assertEqual(a[0]['chunk_id'],'c8')


if __name__=='__main__':
    unittest.main()
