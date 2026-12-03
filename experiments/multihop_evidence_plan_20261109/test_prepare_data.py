import tempfile
from pathlib import Path
import unittest

from prepare_data import frozen_write, make_groups, match_fact, split_groups


class DataAuditTests(unittest.TestCase):
    def test_whitespace_coordinates_and_multiple_occurrences(self):
        text = "x Alpha\n beta y Alpha beta z"
        mode, spans = match_fact(text, "Alpha beta")
        self.assertEqual(mode, "exact")
        self.assertEqual([text[a:b] for a, b in spans], ["Alpha\n beta", "Alpha beta"])
        self.assertEqual(match_fact("A\nB", "A B"), ("whitespace_normalized", [[0, 3]]))
        self.assertEqual(match_fact("a b", "A B"), ("unmatched", []))
        self.assertEqual(match_fact("abc", "  "), ("unmatched", []))

    def test_same_documents_grouped_and_nulls_not_grouped(self):
        queries = [{"query": q, "question_type": "null_query"} for q in
                   ["alpha beta", "gamma delta", "epsilon zeta", "eta theta"]]
        groups, _, _ = make_groups(queries, [(), (), ("d1", "d2"), ("d1", "d2")])
        self.assertEqual(groups, [[0], [1], [2, 3]])

    def test_near_duplicate_grouping_and_forced_closure(self):
        queries = [{"query": q, "question_type": "inference_query"} for q in
                   ["who has alpha beta gamma delta epsilon zeta eta theta",
                    "who has alpha beta gamma delta epsilon zeta eta theta now",
                    "different unrelated words"]]
        groups, _, _ = make_groups(queries, [(), (), ()])
        self.assertIn([0, 1], groups)
        dev, test = split_groups(queries, groups, forced_ids=[0], targets={"inference_query": 1})
        self.assertEqual(dev, [0, 1])
        self.assertEqual(test, [2])

    def test_frozen_output_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            frozen_write(path, {"a": 1})
            frozen_write(path, {"a": 1})
            with self.assertRaises(RuntimeError):
                frozen_write(path, {"a": 2})


if __name__ == "__main__":
    unittest.main()
