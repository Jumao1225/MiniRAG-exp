import unittest
from audit_review_receipts import exact_source_span,candidate

class ReviewAuditTests(unittest.TestCase):
    def test_typography_recovery_preserves_original_span(self):
        self.assertEqual(exact_source_span("It's\nready",'A: It’s  ready!'),'It’s  ready')
        self.assertIsNone(exact_source_span('It is ready','It’s ready'))
        self.assertIsNone(exact_source_span('plan finished','plan scheduled'))

    def test_key_and_quote_only(self):
        import json
        packet=dict(case_id='x',evaluation_type='Single',actual_sources=[dict(id='0',content='It’s ready')],reference_documents=[])
        rating=dict(case_id='x',task_verdict='correct',support_verdict='fully_supported',rationale='check',source_ids=['0'],reference_issue=None,confidence='high',reference_quotes=[])
        rating[' Evidence_quotes']=[dict(source_id='0',quote="It's ready")]
        result,actions=candidate({'answer':json.dumps(rating)},packet)
        self.assertEqual(result['task_verdict'],rating['task_verdict'])
        self.assertEqual(result['evidence_quotes'][0]['quote'],'It’s ready')
        rating[' Evidence_quotes'][0]['source_id']='R1'
        with self.assertRaises(ValueError):candidate({'answer':json.dumps(rating)},packet)

if __name__=='__main__':unittest.main()
