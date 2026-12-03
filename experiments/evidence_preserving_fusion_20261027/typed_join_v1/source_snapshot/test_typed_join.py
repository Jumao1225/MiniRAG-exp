"""Synthetic counterexamples outside the observed regression's names/topics."""
import unittest
from typed_join_selector import arguments,check_arguments,source_address,AddressGraph


class ArgumentJoinTests(unittest.TestCase):
    def test_pair_requires_both_arguments_in_one_clause(self):
        slot={'text':'Did Mira compare the match between Northside and Lakeside'}
        wrong={'quote':'The match between Westport and Lakeside was exciting.'}
        right={'quote':'The match between Northside and Lakeside was exciting.'}
        self.assertFalse(check_arguments(slot,wrong,'Mira: '+wrong['quote'])['eligible'])
        self.assertTrue(check_arguments(slot,right,'Mira: '+right['quote'])['eligible'])

    def test_other_sentence_cannot_complete_argument_tuple(self):
        slot={'text':'Did Mira compare games between River Town and Hill Town'}
        self.assertFalse(check_arguments(slot,{'quote':'Hill Town won its match.'},
            'Mira: Hill Town won its match. River Town was mentioned yesterday.')['eligible'])

    def test_shared_prefix_does_not_replace_distinctive_arguments(self):
        slot={'text':'Did Mira discuss matches between FC Eastport and FC Westport'}
        groups=arguments(slot)
        self.assertEqual(groups[0]['tokens'],[['eastport'],['westport']])
        self.assertFalse(check_arguments(slot,{'quote':'FC Southport versus FC Westport.'},'')['eligible'])

    def test_participants_are_checked_in_source_speakers(self):
        slot={'text':'What is the conversation between Mira and Leon on 20270101'}
        w={'quote':'The parcel has arrived.'}
        self.assertTrue(check_arguments(slot,w,'Mira: Hello\nLeon: Hello')['eligible'])
        self.assertFalse(check_arguments(slot,w,'Mira: Hello\nOther: Hello')['eligible'])

    def test_quoted_object_requires_exact_phrase_without_alias_invention(self):
        slot={'text':'Did Mira book a seat at "Blue Garden"'}
        self.assertTrue(check_arguments(slot,{'quote':'I booked Blue Garden.'},'')['eligible'])
        self.assertFalse(check_arguments(slot,{'quote':'Blue flowers grow in the garden.'},'')['eligible'])


class SourceAddressTests(unittest.TestCase):
    def test_iso_date_and_pm_are_exact_source_address(self):
        a=source_address('What is the topic of the conversation on 2027-02-08 at 5 PM?')
        self.assertTrue(a['enabled']);self.assertEqual((a['day'],a['clock']),('20270208','17:00'))

    def test_midnight_noon_and_embedded_24h(self):
        for text,clock in [('12 AM','00:00'),('12 PM','12:00'),('17:00','17:00')]:
            self.assertEqual(source_address('What is in the conversation on 20270208 at '+text+'?')['clock'],clock)
        self.assertEqual(source_address('What is the conversation on 20270208_17:00 about?')['clock'],'17:00')

    def test_event_date_and_ambiguous_clocks_do_not_become_message_time(self):
        self.assertFalse(source_address('What is scheduled for 20270208?')['enabled'])
        self.assertFalse(source_address('Did Mira receive a parcel on 20270208 before she left?')['enabled'])
        self.assertFalse(source_address('What is in the conversation on 20270208 at 5?')['enabled'])
        self.assertFalse(source_address('What is in the conversation on 20270208 at 15 PM?')['enabled'])

    def test_multiple_dates_are_not_forced_to_one(self):
        self.assertFalse(source_address('What changed in the conversation on 20270208 compared with 20270209?')['enabled'])

    def test_scan_index_equivalence_and_day_ambiguity(self):
        docs={'a':{'content':'Time: 20270208_09:00\nMira: Hello'},'b':{'content':'Time: 20270208_17:00\nLeon: Hello'}}
        chunks={'c1':{'full_doc_id':'a'},'c2':{'full_doc_id':'b'}}
        graph=AddressGraph(chunks,docs)
        day=source_address('Why does Mira reach out on 20270208?')
        self.assertEqual(graph.lookup(day)['status'],'ambiguous_source_address')
        exact=source_address('What is the conversation on 20270208 at 5 PM about?')
        self.assertEqual(graph.lookup(exact,'index'),graph.lookup(exact,'scan'))
        self.assertEqual(graph.lookup(exact)['chunk_ids'],['c2'])


if __name__=='__main__':unittest.main()
