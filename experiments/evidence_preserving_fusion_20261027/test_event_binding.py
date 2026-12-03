"""Negative controls for false cross-event joins; all examples are synthetic."""
import unittest
from event_binding_selector import SourceGraph,query_slots


def graph_for(lines):
    docs={f'd{i}':{'content':f'Time: 202701{i+1:02d}_10:00\n'+line} for i,line in enumerate(lines)}
    # Keep event tokens uncommon without relying on the LiHua corpus.
    for i in range(len(lines),40):
        docs[f'd{i}']={'content':f'Time: 202702{(i%27)+1:02d}_10:00\nUser{i}: unrelated filler number {i}.'}
    chunks={f'c{i}':dict(content=row['content'],full_doc_id=did) for i,(did,row) in enumerate(docs.items())}
    return SourceGraph(chunks,docs),chunks


class EventBindingTests(unittest.TestCase):
    def test_rent_and_power_reminders_share_actor_but_not_object(self):
        g,chunks=graph_for(['Mira: A quick reminder that there will be a power outage tomorrow.',
                            'Mira: A quick reminder that rent is due soon.'])
        slot=g.enrich_slots(query_slots('Did Mira send a rent reminder before she received a reply?'))['slots'][0]
        rent=next(r for r in g.records if r['chunk_id']=='c1' and r['action_family']=='remind')
        power=next(r for r in g.records if r['chunk_id']=='c0' and r['action_family']=='remind')
        self.assertTrue(g.check(slot,rent)['eligible'])
        self.assertFalse(g.check(slot,power)['eligible'])

    def test_speaker_and_acknowledgement_do_not_become_notification(self):
        g,_=graph_for(['Mira: I wanted to let you know there will be building maintenance soon.',
                       'Leon: I wanted to let you know there will be building maintenance soon.',
                       'Mira: Thanks for the building maintenance update.'])
        slot=g.enrich_slots(query_slots('Did Mira send a message about building maintenance before she left?'))['slots'][0]
        wanted=next(r for r in g.records if r['chunk_id']=='c0' and r['action_family']=='notify')
        wrong=next(r for r in g.records if r['chunk_id']=='c1' and r['action_family']=='notify')
        ack=next(r for r in g.records if r['chunk_id']=='c2' and r['action_family']=='thank')
        self.assertTrue(g.check(slot,wanted)['eligible'])
        self.assertIn('named_direct_speaker_mismatch',g.check(slot,wrong)['failed_checks'])
        self.assertIn('action_family_mismatch',g.check(slot,ack)['failed_checks'])

    def test_followup_is_not_initial_request(self):
        g,_=graph_for(['Mira: I was wondering if it is possible to add an air-conditioner?',
                       'Mira: I want to follow up on the air-conditioner we discussed.'])
        slot=g.enrich_slots(query_slots('How long from Mira planning on getting the air-conditioner to it been installed?'))['slots'][0]
        initial=next(r for r in g.records if r['chunk_id']=='c0' and r['action_family']=='request')
        later=next(r for r in g.records if r['chunk_id']=='c1' and r['action_family']=='follow_up')
        self.assertTrue(g.check(slot,initial)['eligible'])
        self.assertFalse(g.check(slot,later)['eligible'])

    def test_future_installation_and_working_state_do_not_supply_completion_date(self):
        g,_=graph_for(['Mira: The air-conditioner will be installed tomorrow.',
                       'Mira: The air-conditioner is working great.'])
        slot=g.enrich_slots(query_slots('How long from the air-conditioner request to the air-conditioner been installed?'))['slots'][1]
        for row in g.records:
            if row['chunk_id'] in ['c0','c1']:
                self.assertFalse(g.check(slot,row)['eligible'])
                self.assertIsNone(row['event_time'])

    def test_event_instances_on_different_dates_stay_separate(self):
        g,_=graph_for(['Mira: I have received the parcel.','Mira: I have received the parcel.'])
        ids=[r['event_observation_id'] for r in g.records if r['action_family']=='receive']
        self.assertEqual(len(ids),2)
        self.assertEqual(len(set(ids)),2)

    def test_literal_date_does_not_leak_across_sentences(self):
        g,_=graph_for(['Mira: Installation is on January 9, 2027. A quick rent reminder.'])
        reminder=next(r for r in g.records if r['action_family']=='remind')
        self.assertEqual(reminder['literal_dates'],[])
        self.assertIsNone(reminder['event_time'])

    def test_before_is_not_assumed_true_and_scan_index_match(self):
        g,chunks=graph_for(['Mira: A quick reminder that rent is due soon.',
                            'Mira: I have already transferred the rent.'])
        parsed=query_slots('Did Mira send a rent reminder after she transferred the rent?')
        self.assertEqual(parsed['relation'],'after')
        scan=g.bundles(parsed,list(chunks),list(chunks),'scan')
        index=g.bundles(parsed,list(chunks),list(chunks),'index')
        self.assertEqual(scan,index)
        self.assertTrue(scan[0])
        # No selection filter may force the requested after condition to be true.
        self.assertLess(scan[0][0]['witnesses'][0]['message_day'],scan[0][0]['witnesses'][1]['message_day'])


if __name__=='__main__':
    unittest.main()
