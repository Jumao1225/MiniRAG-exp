import unittest
from relative_date_verifier import verify_relative_date


def fixture(day='20261012',event='20261011'):
    content=f'Time: {day}_10:00\nLeon: Have you received the curtains?\nMira: Yep, I have received it yesterday!'
    quote='Yep, I have received it yesterday!';start=content.index(quote)
    return [dict(source_id=0,chunk_id='c',content=content)],[dict(action_family='receive',status_hint='completed',
        event_time={'date':event},quote=quote,start=start,end=start+len(quote),chunk_id='c',speaker='Mira')]


class RelativeDateTests(unittest.TestCase):
    def test_wrong_receipt_date_is_minimally_replaced(self):
        sources,frames=fixture();text='Mira first received the curtains on October 12, 2026 and likes their patterns.'
        r=verify_relative_date('What does Mira like about the curtains?',text,sources,frames)
        self.assertTrue(r['changed']);self.assertEqual(r['answer'],text.replace('October 12','October 11'))

    def test_correct_event_date_and_message_date_are_preserved(self):
        sources,frames=fixture()
        for text in ['Mira received the curtains on October 11, 2026.',
                     'On October 12, 2026, Mira said she received the curtains yesterday.']:
            self.assertFalse(verify_relative_date('What does Mira like?',text,sources,frames)['changed'])

    def test_notification_time_query_is_not_rewritten(self):
        sources,frames=fixture()
        r=verify_relative_date('When did Mira confirm she had received the curtains?',
            'Mira received the curtains on October 12, 2026.',sources,frames)
        self.assertFalse(r['changed'])

    def test_notification_object_or_wrong_object_is_not_receipt(self):
        sources,frames=fixture()
        for text in ['Mira received a notification about curtains on October 12, 2026.',
                     'Mira received the fridge on October 12, 2026.']:
            self.assertFalse(verify_relative_date('What does Mira like?',text,sources,frames)['changed'])

    def test_year_boundary_and_leap_day(self):
        for day,event in [('20270101','20261231'),('20240301','20240229')]:
            sources,frames=fixture(day,event)
            r=verify_relative_date('What does Mira like?',f'Mira received the curtains on {day}.',sources,frames)
            self.assertTrue(r['changed']);self.assertIn(event,r['answer'])

    def test_multiple_objects_or_missing_visible_date_are_unknown(self):
        sources,frames=fixture();sources[0]['content']=sources[0]['content'].replace('the curtains?','the curtains and fridge?')
        frames[0]['start']=sources[0]['content'].index(frames[0]['quote'])
        frames[0]['end']=frames[0]['start']+len(frames[0]['quote'])
        self.assertFalse(verify_relative_date('Mira?', 'Mira received the curtains on October 12, 2026.',sources,frames)['changed'])
        sources,frames=fixture();sources[0]['content']=sources[0]['content'].split('\n',1)[1]
        self.assertFalse(verify_relative_date('Mira?', 'Mira received the curtains on October 12, 2026.',sources,frames)['changed'])


if __name__=='__main__':
    unittest.main()
