import unittest

from selector_auto import validate


class AutomaticConditionTest(unittest.TestCase):
    def setUp(self):
        self.question = "Did Source X report that Company A did not pay in 2020?"
        self.value = dict(target="yes/no", binding="same company and event",
            conditions=[dict(claim="Company A did not pay in 2020",
                quote="Company A did not pay in 2020", source="Source X",
                groups=[["Company A"], ["pay", "paid"], ["2020"]])])

    def test_adapts_to_existing_lexical_selector(self):
        conditions, error = validate(self.question, self.value)
        self.assertIsNone(error)
        self.assertEqual(conditions[0][0], "Source X")
        self.assertEqual(conditions[0][-1], ["2020"])

    def test_missing_binding_falls_back(self):
        self.value["binding"] = ""
        self.assertEqual(validate(self.question, self.value), (None, "missing_target_or_binding"))

    def test_invented_excerpt_falls_back(self):
        self.value["conditions"][0]["quote"] = "Company A paid in 2020"
        self.assertEqual(validate(self.question, self.value), (None, "ungrounded_question_quote"))
