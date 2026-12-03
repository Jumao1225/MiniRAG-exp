import unittest
from unittest.mock import patch

from selector_auto_v4 import repair, single_candidate, validate


class ExtractionV4Test(unittest.TestCase):
    def setUp(self):
        self.question = "Did Outlet X say Company A paid in 2020?"
        self.extraction = dict(target="", binding="same payment event",
            conditions=[dict(claim="Company A paid in 2020", quote="Company A paid in 2020",
                             source="Outlet X", groups=[["company a"], ["paid"], ["2020"]])])

    def test_polar_without_target(self):
        adapted, error = validate(self.question, self.extraction)
        self.assertIsNone(error)
        self.assertEqual(adapted[0][0], "Outlet X")

    def test_entity_question_requires_target(self):
        self.assertEqual(validate("Which company paid in 2020?", self.extraction)[1],
                         "missing_target_or_binding")

    def test_validation_feedback_identifies_bad_condition(self):
        self.extraction['conditions'][0]['quote'] = "Company A paid in 2021"
        _, error = validate(self.question, self.extraction)
        self.assertIn("conditions[0]", error)
        self.assertIn("2021", error)

    def test_flat_reply_from_single_question_is_validated(self):
        reply = dict(self.extraction, qid=7)
        candidate = single_candidate(reply, "7")
        self.assertEqual(candidate, self.extraction)
        self.assertIsNone(validate(self.question, candidate)[1])

    def test_flat_reply_with_wrong_id_is_rejected(self):
        self.assertIsNone(single_candidate(dict(self.extraction, qid=8), "7"))

    @patch("selector_auto_v4.request")
    def test_missing_item_gets_single_request_and_two_repairs(self, request):
        request.return_value = dict(key="7", status="returned", parsed={})
        _, result = repair(("7", dict(question=self.question, extraction=None, error="no_object"), {}))
        self.assertEqual(request.call_count, 3)
        self.assertEqual(result["error"], "no_object")

    @patch("selector_auto_v4.request")
    def test_existing_invalid_item_gets_at_most_two_repairs(self, request):
        request.return_value = dict(key="7", status="returned", parsed={})
        self.extraction['conditions'][0]['quote'] = "invented"
        _, result = repair(("7", dict(question=self.question, extraction=self.extraction,
                                     error="ungrounded_question_quote"), {}))
        self.assertEqual(request.call_count, 2)
        self.assertIsNone(result["adapted"])
