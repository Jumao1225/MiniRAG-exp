import unittest
from test_relative_date_verifier import fixture
from relative_date_verifier_v4_1 import verify_relative_date


class RelativeRoleTests(unittest.TestCase):
    def test_when_clause_keeps_reporting_date(self):
        sources,frames=fixture()
        text='When Mira first received the curtains on October 12, 2026, they mentioned liking the patterns.'
        result=verify_relative_date('What does Mira like about the curtains?',text,sources,frames)
        self.assertTrue(result['changed'])
        self.assertEqual(result['answer'],
            'In a message dated October 12, 2026, Mira reported receiving the curtains on October 11, 2026; they mentioned liking the patterns.')
        self.assertEqual(result['edits'][0]['mode'],'separate_message_time_and_receipt_event_time')

    def test_plain_receipt_date_has_no_unneeded_reporting_claim(self):
        sources,frames=fixture()
        result=verify_relative_date('What does Mira like?', 'Mira received the curtains on October 12, 2026.',sources,frames)
        self.assertEqual(result['answer'],'Mira received the curtains on October 11, 2026.')

    def test_correct_report_yesterday_stays_unchanged(self):
        sources,frames=fixture()
        text='On October 12, 2026, Mira said she had received the curtains yesterday.'
        self.assertFalse(verify_relative_date('What does Mira like?',text,sources,frames)['changed'])


if __name__=='__main__':
    unittest.main()
