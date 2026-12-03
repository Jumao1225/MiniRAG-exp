import unittest
from event_chain_audit import temporal_range


class TemporalAuditTests(unittest.TestCase):
    def test_monthly_events_are_ambiguous_instead_of_forced_before(self):
        r=temporal_range(['20270127_10:00','20270327_10:00'],['20270301_10:00'],'before')
        self.assertEqual(r['state'],'AMBIGUOUS_EVENT_INSTANCES')
        self.assertEqual(r['possible_relation_values'],[False,True])

    def test_after_can_be_false(self):
        r=temporal_range(['20270101_10:00'],['20270102_10:00'],'after')
        self.assertEqual(r['possible_relation_values'],[False])

    def test_missing_time_or_evidence_cannot_prove_relation(self):
        self.assertEqual(temporal_range([],['20270102_10:00'],'before')['possible_relation_values'],[])
        self.assertEqual(temporal_range([None],['20270102_10:00'],'before')['state'],'UNKNOWN_SOURCE_TIME')

    def test_uniform_order_not_assumed_event_duration(self):
        r=temporal_range(['20270101_10:00'],['20270102_10:00'],'from_to')
        self.assertEqual(r['state'],'INTERVAL_REQUIRES_EVENT_TIME_AND_INSTANCE')


if __name__=='__main__':
    unittest.main()
