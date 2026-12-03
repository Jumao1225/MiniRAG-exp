import json,unittest
from source_scope_review import fresh_packet,schema_payload,ROUND
import run_event_binding_acc as app


class ScopeReviewTests(unittest.TestCase):
    def packet(self):
        return dict(case_id='old',question='What was said?',answer='Hello',evaluation_type='Single',
            actual_sources=[{'id':'0','content':'Mira: Hello'}],actual_graph_context='',
            reference_answer='Hello',reference_documents=[{'id':'R1','content':'Mira: Hello'}],caution='Existing caution.')

    def test_namespace_changes_identity_but_preserves_evidence_and_is_idempotent(self):
        old=self.packet();new=fresh_packet(old)
        self.assertNotEqual(old['case_id'],new['case_id']);self.assertEqual(new,fresh_packet(new))
        for key in ['question','answer','actual_sources','actual_graph_context','reference_answer','reference_documents']:
            self.assertEqual(old[key],new[key])
        self.assertIn(ROUND,new['caution'])

    def test_schema_uses_exact_catalog_namespaces_and_unchanged_null_rule(self):
        packet=fresh_packet(self.packet());payload=schema_payload(packet,{'instructions':'Judge honestly','evidence':'Use sources'},app.runner.MODEL,'A',1)
        schema=json.loads(payload['messages'][1]['content'])['prospectively_registered_output_schema']
        self.assertEqual(schema['properties']['case_id']['const'],packet['case_id'])
        self.assertEqual(schema['properties']['evidence_span_ids']['items']['enum'],['A:0:0'])
        self.assertEqual(schema['properties']['reference_span_ids']['items']['enum'],['R:R1:0'])
        self.assertNotIn('correct',schema['allOf'][1]['then']['properties']['task_verdict']['enum'])
        self.assertEqual(payload['max_tokens'],8192)


if __name__=='__main__':unittest.main()
