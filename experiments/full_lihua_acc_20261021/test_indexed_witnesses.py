import copy
import json
import unittest
import evaluation as ev
import indexed_witnesses as iw


class IndexedWitnessTests(unittest.TestCase):
    def setUp(self):
        self.packet=dict(case_id='x',evaluation_type='Single',actual_sources=[dict(id='0',content='Time: 20260101_12:00\nLiHua: It’s scheduled, not completed.')],reference_documents=[dict(id='R1',content='Time: 20260101_12:00\nLiHua: It’s scheduled, not completed.')],actual_graph_context='Entity,location\nGarden,home')
        self.rating=dict(case_id='x',task_verdict='correct',support_verdict='fully_supported',rationale='The answer reports a plan.',reference_issue=None,confidence='high',evidence_span_ids=['A:0:1'],reference_span_ids=['R:R1:1'])

    def test_exact_same_source_spans_decode_with_unchanged_verdict(self):
        rec=iw.decode(dict(answer=json.dumps(self.rating)),dict(case_id='x'),self.packet)
        result=ev.parse_rating(rec,self.packet)
        self.assertEqual(result['evidence_quotes'],[dict(source_id='0',quote='LiHua: It’s scheduled, not completed.')])
        self.assertEqual(result['task_verdict'],self.rating['task_verdict'])
        self.assertEqual(result['support_verdict'],self.rating['support_verdict'])

    def test_reject_unknown_and_cross_namespace_ids(self):
        for ids in [['R:R1:1'],['A:0:99'],['GRAPH'],[1],'A:0:1']:
            rating=dict(self.rating,evidence_span_ids=ids)
            with self.assertRaises(ValueError):iw.decode(dict(answer=json.dumps(rating)),dict(case_id='x'),self.packet)

    def test_unambiguous_field_spelling_only(self):
        rating=dict(self.rating);rating[' Evidence_span_ids']=rating.pop('evidence_span_ids')
        decoded=iw.decode(dict(answer=json.dumps({'case':rating})),dict(case_id='x'),self.packet)
        self.assertEqual(ev.parse_rating(decoded,self.packet)['task_verdict'],'correct')
        rating['evidence_span_ids']=[]
        with self.assertRaises(ValueError):iw.decode(dict(answer=json.dumps(rating)),dict(case_id='x'),self.packet)

    def test_catalog_entries_are_exact_not_generated(self):
        result=iw.catalog(self.packet)
        self.assertIn('G:GRAPH:0',result)
        for entry in result.values():
            sources=self.packet['actual_sources']+self.packet['reference_documents']+[dict(id='GRAPH',content=self.packet['actual_graph_context'])]
            self.assertTrue(any(str(s['id'])==entry['source_id'] and entry['quote'] in s['content'] for s in sources))

    def test_no_missing_evidence_or_wrong_case_is_inferred(self):
        bad=dict(self.rating,case_id='wrong')
        with self.assertRaises(ValueError):iw.decode(dict(answer=json.dumps(bad)),dict(case_id='x'),self.packet)
        bad=dict(self.rating,evidence_span_ids=[])
        decoded=iw.decode(dict(answer=json.dumps(bad)),dict(case_id='x'),self.packet)
        with self.assertRaises(ValueError):ev.parse_rating(decoded,self.packet)

    def test_same_rubric_with_fresh_format_only(self):
        p=iw.payload(self.packet,dict(instructions='strict original rubric',evidence='No invented facts'), 'mock','A',1)
        self.assertIn('strict original rubric',p['messages'][0]['content'])
        self.assertIn('witness_catalog',json.loads(p['messages'][1]['content']))
        self.assertEqual(json.loads(p['messages'][1]['content'])['case'],self.packet)

if __name__=='__main__':unittest.main()
