import unittest
from answer_verifier import polarity,repair_gate,condition_warning,morning_warning,completion_warning,date_target_warning


def fixture():
    sources=[dict(chunk_id='c1',content='Time: 20270101_10:00\nMira: I booked the cafe.\nLeon: Thank you.'),
             dict(chunk_id='c2',content='Time: 20270102_10:00\nLeon: I confirm our meeting.\nMira: Great.')]
    packet=dict(context_relations={'G0':dict(state='UNIFORM_COMPATIBLE_MESSAGE_ORDER',possible_relation_values=[True])},
        slots=[dict(subject_surface_candidates=['mira']),dict(subject_surface_candidates=['leon'])],
        requested_relation='before',relation={},
        unknown_conditions=['Predicate/object entailment is only checked by limited rules.'],
        candidate_observations=[
            [dict(chunk_id='c1',quote='I booked the cafe.',source_timestamp='20270101_10:00',speaker='Mira',start=27,end=45,action_family='book')],
            [dict(chunk_id='c2',quote='I confirm our meeting.',source_timestamp='20270102_10:00',speaker='Leon',start=27,end=49,action_family='confirm')]])
    for options in packet['candidate_observations']:
        for row in options:
            source=next(s for s in sources if s['chunk_id']==row['chunk_id'])
            row['start']=source['content'].index(row['quote']);row['end']=row['start']+len(row['quote'])
    return sources,packet


class AnswerVerifierTests(unittest.TestCase):
    def test_polarity_is_explicit_conclusion_not_a_quoted_word(self):
        self.assertFalse(polarity('## No — these events were reversed.'))
        self.assertTrue(polarity('## Timeline\n\nYes. A quote later says No.'))
        self.assertIsNone(polarity('There is insufficient information.'))

    def test_source_bounded_repair_and_unchanged_correct_answer(self):
        sources,packet=fixture()
        warning,proposal=repair_gate('Did Mira book before Leon confirmed?','No.',packet,sources)
        self.assertTrue(warning['repairable'])
        self.assertTrue(proposal['answer'].startswith('Yes.'))
        self.assertIn('[Source 0]',proposal['answer'])
        self.assertEqual(repair_gate('Did Mira book before Leon confirmed?','Yes.',packet,sources),(None,None))

    def test_unknown_role_and_hidden_timestamp_block_repair(self):
        sources,packet=fixture()
        packet['unknown_conditions'].append('At least one query actor/role is unknown.')
        self.assertIsNone(repair_gate('Q','No.',packet,sources)[1])
        sources,packet=fixture();sources[0]['content']=sources[0]['content'].split('\n',1)[1]
        self.assertIsNone(repair_gate('Q','No.',packet,sources)[1])

    def test_ambiguous_instances_never_force_a_yes(self):
        sources,packet=fixture()
        packet['context_relations']['G0']=dict(state='AMBIGUOUS_EVENT_INSTANCES',possible_relation_values=[False,True])
        self.assertIsNone(repair_gate('Q','No.',packet,sources)[1])

    def test_wrong_quote_offset_blocks_repair(self):
        sources,packet=fixture()
        packet['candidate_observations'][0][0]['start']+=1
        self.assertIsNone(repair_gate('Q','No.',packet,sources)[1])

    def test_morning_check_is_message_specific(self):
        sources=[dict(chunk_id='c',content='Time: 20270101_15:00\nMira: Hello.')]
        self.assertIsNotNone(morning_warning('Their conversation that morning (Source 0) agreed on this.',sources))
        self.assertIsNone(morning_warning('Their appointment that morning (Source 0) was discussed later.',sources))

    def test_completion_warning_does_not_invent_nonoccurrence(self):
        frames=[dict(action_family='install',status_hint='planned')]
        w=completion_warning('How long until it had been installed?','The installation was completed on Monday.',frames)
        self.assertIsNotNone(w)
        self.assertFalse(w['repairable'])
        self.assertIsNone(completion_warning('How long until it had been installed?','It was scheduled for Monday.',frames))

    def test_extra_condition_and_explicit_date_target_are_warnings_only(self):
        _,packet=fixture()
        self.assertIsNotNone(condition_warning('Q','No instance follows in the same conversation.',packet))
        w=date_target_warning('Did the reminder precede the transfer on 20270105?',
            'On January 1, 2027 and January 2, 2027.',packet)
        self.assertIsNotNone(w);self.assertFalse(w['repairable'])


if __name__=='__main__':
    unittest.main()
